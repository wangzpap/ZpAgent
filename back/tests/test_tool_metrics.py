import json
import sys
import tempfile
import time
from contextlib import ExitStack
import unittest
from pathlib import Path
from unittest.mock import patch

from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage

from agent import ReActAgent
from config import settings
from tools.metrics import ToolMetricsStore


class ScriptedModel(FakeMessagesListChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


async def collect(stream):
    events = [event async for event in stream]
    errors = [event for event in events if event["type"] == "error"]
    if errors:
        raise AssertionError(errors)
    return events


class SQLiteMetricsTest(unittest.IsolatedAsyncioTestCase):
    async def test_failed_history_paginates_matching_runs(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(settings, "SQLITE_PATH", str(Path(folder) / "metrics.db")):
            store = ToolMetricsStore()
            await store.initialize()
            try:
                now = time.time()
                rows = [(f"success-{i}", "lookup", "mcp", now - i, "success") for i in range(25)]
                rows.extend((f"failure-{i}", "lookup", "mcp", now - 100 - i, "failed") for i in range(26))
                rows.extend([
                    ("other-tool", "search", "mcp", now, "failed"),
                    ("other-source", "lookup", "", now, "failed"),
                    ("expired", "lookup", "mcp", now - 86401, "failed"),
                    ("cancelled", "lookup", "mcp", now - 30, "cancelled"),
                    ("pending", "lookup", "mcp", now - 31, "unconfirmed"),
                ])
                await store.db.executemany(
                    "INSERT INTO tool_runs(run_id,name,server,started_at,status) VALUES (?,?,?,?,?)", rows
                )
                all_runs = await store.history("lookup", "mcp", 24, 0)
                self.assertEqual([r["status"] for r in all_runs["items"]], ["success"] * 25)
                first = await store.history("lookup", "mcp", 24, 0, failed_only=True)
                self.assertEqual([r["run_id"] for r in first["items"]], [f"failure-{i}" for i in range(25)])
                self.assertTrue(first["has_more"])
                last = await store.history("lookup", "mcp", 24, 25, failed_only=True)
                self.assertEqual([r["run_id"] for r in last["items"]], ["failure-25"])
                self.assertFalse(last["has_more"])
                empty = await store.history("unknown", "mcp", 24, 0, failed_only=True)
                self.assertEqual(empty, {"items": [], "has_more": False})
            finally:
                await store.close()

    async def test_parallel_results_and_approval_across_restart(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        folder = stack.enter_context(tempfile.TemporaryDirectory())
        for field, value in {
            "SQLITE_PATH": str(Path(folder) / "test.db"),
            "CONVERSATION_BACKEND": "sqlite",
            "CHECKPOINT_BACKEND": "sqlite",
            "MCP_CONFIG_PATH": str(Path(folder) / "unused.json"),
            "SUMMARY_ENABLED": False,
        }.items():
            stack.enter_context(patch.object(settings, field, value))
        responses = [
            AIMessage(content="", tool_calls=[
                {"name": "base64_tool", "args": {"text": "test"}, "id": "valid"},
                {"name": "base64_tool", "args": {"text": "a", "operation": "decode"}, "id": "invalid"},
            ]),
            AIMessage(content="", tool_calls=[{"name": "get_datetime", "args": {}, "id": "time"}]),
            AIMessage(content="完成"),
        ]
        model = ScriptedModel(responses=responses)
        stack.enter_context(patch("agent.graph.create_llm", return_value=model))
        agent = ReActAgent()
        await agent.initialize()
        try:
            events = await collect(agent.run({"message": "执行", "selected_tools": ["get_datetime", "base64_tool"]}))
            conversation = events[0]["data"]["conversation_id"]
            self.assertIn("approval_required", [event["type"] for event in events])
            await agent.registry.pin(conversation)
            summary = {r["name"]: r for r in await agent.metrics.summary(24, agent.get_tool_info_list(), agent.tool_registry.tool_sources())}
            self.assertEqual(summary["get_datetime"]["calls"], 0)
            row = summary["base64_tool"]
            self.assertEqual((row["calls"], row["successes"], row["failures"]), (2, 1, 1))
            runs = await agent.metrics.history("base64_tool", "", 24, 0)
            self.assertEqual(runs, await agent.metrics.history("base64_tool", "", 24, 0, failed_only=False))
            self.assertEqual(row["p95_ms"], max(r["duration_ms"] for r in runs["items"]))
        finally:
            await agent.close()

        agent = ReActAgent()
        await agent.initialize()
        try:
            history = await agent.get_history(conversation)
            self.assertTrue(history["pinned_at"])
            self.assertTrue(history["pending_actions"])
            await collect(agent.resume(conversation, [{"type": "approve"}]))
            runs = await agent.metrics.history("get_datetime", "", 24, 0)
            self.assertEqual([r["status"] for r in runs["items"]], ["success"])
            self.assertTrue(await agent.delete_conversation(conversation))
            self.assertIsNone(await agent.get_history(conversation))
        finally:
            await agent.close()

    async def test_mcp_approval_rejection_and_server_error(self):
        with ExitStack() as stack:
            folder = Path(stack.enter_context(tempfile.TemporaryDirectory()))
            server = folder / "metrics_example.py"
            server.write_text(
                'from mcp.server.fastmcp import FastMCP\n'
                'mcp = FastMCP("example")\n'
                '@mcp.tool()\n'
                'def lookup() -> str:\n'
                '    """Look up a sample."""\n'
                '    raise ValueError("sample missing")\n'
                'mcp.run()\n'
            )
            config_file = folder / "mcp.json"
            config_file.write_text(json.dumps({"mcpServers": {"local-example": {
                "transport": "stdio", "command": sys.executable, "args": [str(server)]
            }}}))
            for field, value in {
                "SQLITE_PATH": str(folder / "test.db"), "MCP_CONFIG_PATH": str(config_file),
                "CONVERSATION_BACKEND": "sqlite", "CHECKPOINT_BACKEND": "sqlite", "SUMMARY_ENABLED": False,
            }.items():
                stack.enter_context(patch.object(settings, field, value))
            agent = ReActAgent()
            await agent.initialize()
            try:
                for decision in ["reject", "approve"]:
                    model = ScriptedModel(responses=[
                        AIMessage(content="", tool_calls=[{"name": "lookup", "args": {}, "id": "lookup1"}]),
                        AIMessage(content="完成"),
                    ])
                    with patch("agent.graph.create_llm", return_value=model):
                        events = await collect(agent.run({"message": "查询", "selected_tools": ["lookup"]}))
                        self.assertIn("approval_required", [event["type"] for event in events])
                        conversation = events[0]["data"]["conversation_id"]
                        # The adapter may propagate the tool exception to the graph.
                        resumed = [e async for e in agent.resume(conversation, [{"type": decision}])]
                        self.assertTrue(resumed)
                    rows = await agent.metrics.history("lookup", "local-example", 24, 0)
                    expected = [] if decision == "reject" else ["failed"]
                    self.assertEqual([r["status"] for r in rows["items"]], expected)
            finally:
                await agent.close()

    async def test_builtin_utilities_before_and_after_rejection(self):
        with ExitStack() as stack:
            folder = Path(stack.enter_context(tempfile.TemporaryDirectory()))
            for field, value in {
                "SQLITE_PATH": str(folder / "test.db"),
                "MCP_CONFIG_PATH": str(folder / "unused.json"),
                "CONVERSATION_BACKEND": "sqlite",
                "CHECKPOINT_BACKEND": "sqlite",
                "SUMMARY_ENABLED": False,
            }.items():
                stack.enter_context(patch.object(settings, field, value))

            def call(name, **args):
                return {"name": name, "args": args, "id": name}

            model = ScriptedModel(responses=[
                AIMessage(content="", tool_calls=[
                    call("statistics_tool", numbers=[1, 2]),
                    call("json_tool", text="{"),
                ]),
                AIMessage(content="", tool_calls=[call("get_datetime")]),
                AIMessage(content="", tool_calls=[
                    call("datetime_tool", operation="from_timestamp", value=0),
                    call("number_converter", value="2", from_base=2, to_base=10),
                ]),
                AIMessage(content="完成"),
            ])
            stack.enter_context(patch("agent.graph.create_llm", return_value=model))
            agent = ReActAgent()
            await agent.initialize()
            try:
                expected = {
                    "statistics_tool": ["success"], "json_tool": ["failed"],
                    "get_datetime": [], "datetime_tool": ["success"],
                    "number_converter": ["failed"],
                }
                events = await collect(agent.run({"message": "计算", "selected_tools": list(expected)}))
                self.assertIn("approval_required", [event["type"] for event in events])
                conversation = events[0]["data"]["conversation_id"]
                await collect(agent.resume(conversation, [{"type": "reject"}]))
                for name, statuses in expected.items():
                    runs = await agent.metrics.history(name, "", 24, 0)
                    self.assertEqual([row["status"] for row in runs["items"]], statuses, name)
            finally:
                await agent.close()
