import asyncio
import json
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

from langchain_core.messages import AIMessage
from langchain_core.tools import tool

from agent import ReActAgent
from config import settings
from entity.common.mcp_config import McpServerResult
from tests.test_tool_metrics import ScriptedModel, collect
from tools.mcp_loader import discover_mcp_tools, load_mcp_tools


@tool
def lookup() -> str:
    """查找示例。"""
    return "示例"


class DiscoveryTest(unittest.IsolatedAsyncioTestCase):
    async def test_startup_isolates_malformed_entries(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text(json.dumps({"mcpServers": {
                "broken": None, "ok": {"transport": "sse", "url": "http://localhost"},
            }}))
            with patch("langchain_mcp_adapters.client.MultiServerMCPClient") as client:
                client.return_value.get_tools = AsyncMock(return_value=[lookup])
                self.assertEqual(await load_mcp_tools(path), [(lookup, "ok")])
                client.assert_called_once()

    async def test_failure_timeout_empty_and_success(self):
        secret = "synthetic-password"

        def connect(servers):
            name = next(iter(servers))
            if name == "invalid":
                raise ValueError(secret)
            if name == "slow":
                return Mock(get_tools=lambda: asyncio.sleep(10))
            if name == "offline":
                return Mock(get_tools=AsyncMock(side_effect=RuntimeError(secret)))
            return Mock(get_tools=AsyncMock(return_value=[] if name == "empty" else [lookup, lookup]))

        servers = dict.fromkeys(["invalid", "slow", "offline", "empty", "ok"], {"transport": "sse"})
        with patch("langchain_mcp_adapters.client.MultiServerMCPClient", connect), \
                patch("tools.mcp_loader.DISCOVERY_TIMEOUT", 0.05), \
                self.assertLogs("tools.mcp_loader", level="WARNING") as logs:
            tools, reports = await discover_mcp_tools(servers)
        self.assertEqual([s for _, s in tools], ["ok", "ok"])
        self.assertEqual([r.status for r in reports], ["error"] * 3 + ["ok"] * 2)
        self.assertIn("超时", reports[1].error)
        self.assertEqual([r.tool_count for r in reports], [0, 0, 0, 0, 2])
        self.assertNotIn(secret, str(reports) + str(logs.output))


class ReloadTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        folder = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.path = folder / "servers.json"
        stack.enter_context(patch.multiple(
            settings, MCP_CONFIG_PATH=str(self.path), SQLITE_PATH=str(folder / "test.db"),
            CHECKPOINT_BACKEND="sqlite", CONVERSATION_BACKEND="sqlite", SUMMARY_ENABLED=False,
        ))
        self.agent = ReActAgent()
        self.agent.tool_registry.register_mcp_tools([(lookup, "old")])
        self.config = {"mcpServers": {"new": {"transport": "sse", "url": "http://localhost"}}}

    async def test_save_and_manual_reload_serialize_without_empty_window(self):
        self.agent.tool_registry.set_approval("base64_tool", True)
        entered = asyncio.Event()
        release = asyncio.Event()

        async def load(servers):
            entered.set()
            await release.wait()
            return [(lookup, "new")], [McpServerResult(server_name="new", status="ok")]

        with patch("agent.core.discover_mcp_tools", side_effect=load) as discover:
            saving = asyncio.create_task(self.agent.save_mcp_config(self.config))
            await asyncio.wait_for(entered.wait(), 2)
            manual = asyncio.create_task(self.agent.reload_mcp_tools())
            await asyncio.sleep(0)
            self.assertEqual(discover.await_count, 1)
            self.assertEqual(self.agent.tool_registry.tool_sources()["lookup"], ("lookup", "old"))
            release.set()
            (_, report), refreshed = await asyncio.gather(saving, manual)
            self.assertEqual(discover.await_count, 2)
            self.assertEqual(refreshed, report)
        self.assertEqual(json.loads(self.path.read_text()), self.config)
        self.assertEqual(report["servers"][0]["tool_count"], 1)
        self.assertEqual(await self.agent.get_mcp_config(), (self.config, {"new": 1}))
        self.assertEqual(self.agent.tool_registry.tool_sources()["lookup"], ("lookup", "new"))
        self.assertTrue(self.agent.tool_registry.get_interrupt_on_map()["base64_tool"])

    async def test_partial_all_failed_and_empty(self):
        server = self.config["mcpServers"]["new"]

        def connect(servers):
            if "offline" in servers:
                raise RuntimeError("offline")
            return Mock(get_tools=AsyncMock(return_value=[lookup]))

        with patch("langchain_mcp_adapters.client.MultiServerMCPClient", connect):
            for names, expected in [(("a", "b", "offline"), 2), (("offline",), 0), ((), 0)]:
                data = {"mcpServers": dict.fromkeys(names, server)}
                _, result = await self.agent.save_mcp_config(data)
                self.assertTrue(result["applied"])
                self.assertEqual(result["loaded"], expected)
                self.assertEqual(result["total"], 6 + expected)
                self.assertEqual(len(result["servers"]), len(names))
                entries = self.agent.get_tool_info_list()
                self.assertEqual(len(set(t.name for t in entries)), 6 + expected)
                self.assertEqual({t.server_name for t in entries if t.tool_type == "mcp"},
                                 set(names) - {"offline"})
                for t in entries:
                    self.assertEqual(t.requires_approval, t.name == "get_datetime" or t.tool_type == "mcp")

    async def test_batch_failure_keeps_previous_registry(self):
        previous = self.agent.tool_registry
        with patch("agent.core.discover_mcp_tools", return_value=([], [])), \
                patch("agent.core.ToolRegistry.register_mcp_tools", side_effect=RuntimeError):
            data, report = await self.agent.save_mcp_config(self.config)
        self.assertEqual(report, {"applied": False})
        self.assertIs(previous, self.agent.tool_registry)
        self.assertEqual(data, self.config)
        self.assertEqual(json.loads(self.path.read_text()), data)

    async def test_chat_and_approval_during_reload(self):
        await self.agent.initialize()
        self.addAsyncCleanup(self.agent.close)
        waiting = asyncio.Event()
        release = asyncio.Event()

        async def discover(servers):
            waiting.set()
            await release.wait()
            return [], []

        with patch("agent.core.discover_mcp_tools", side_effect=discover):
            reload = asyncio.create_task(self.agent.reload_mcp_tools())
            await asyncio.wait_for(waiting.wait(), 2)
            for decision in ("reject", "approve"):
                model = ScriptedModel(responses=[
                    AIMessage(content="", tool_calls=[{"name": "lookup", "args": {}, "id": decision}]),
                    AIMessage(content="完成"),
                ])
                with patch("agent.graph.create_llm", return_value=model):
                    events = await collect(self.agent.run({"message": "查询", "selected_tools": ["lookup"]}))
                    self.assertEqual(events[-1]["type"], "approval_required")
                    conversation = events[0]["data"]["conversation_id"]
                    stream = self.agent.resume(conversation, [{"type": decision}])
                    first = await anext(stream)
                    if decision == "approve":
                        release.set()
                        await reload
                    resumed = [first, *await collect(stream)]
                    self.assertEqual(resumed[-1]["type"], "done")
                history = await self.agent.metrics.history("lookup", "old", 24, 0)
                self.assertEqual([r["status"] for r in history["items"]],
                                 ["success"] if decision == "approve" else [])
        self.assertNotIn("lookup", self.agent.tool_registry.tool_sources())
