import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import httpx
from fastapi import FastAPI, Request

from agent import ReActAgent
from config import settings
from routers.api import router
from routers.mcp_access import is_local_mcp_request


class LocalAccessTest(unittest.TestCase):
    def allowed(self, *, method="POST", host="localhost:8000", origin="http://localhost:5173",
                peer="127.0.0.1", **headers):
        headers["host"] = host
        if origin is not None:
            headers["origin"] = origin
        request = Request({
            "type": "http", "method": method, "server": ("0.0.0.0", 8000),
            "client": (peer, 1234),
            "headers": [(k.encode(), v.encode()) for k, v in headers.items()],
        })
        return is_local_mcp_request(request)

    def test_local_access(self):
        for peer in ("127.0.0.1", "::1", "::ffff:127.0.0.1"):
            self.assertTrue(self.allowed(peer=peer))
        self.assertTrue(self.allowed(method="GET", origin=None, **{"sec-fetch-site": "same-origin"}))
        self.assertTrue(self.allowed(host="[::1]:8000", origin="http://[::1]:8000"))
        self.assertFalse(self.allowed(origin=None, **{"sec-fetch-site": "same-origin"}))
        self.assertFalse(self.allowed(method="GET", origin=None))
        for options in [
            {"host": "localhost:5173"}, {"host": "example.org:8000"}, {"origin": "null"},
            {"peer": "192.0.2.1"}, {"peer": "::ffff:192.0.2.1"}, {"origin": "http://localhost:1234"},
            {"origin": "https://example.org"}, {"x-forwarded-for": "127.0.0.1"},
        ]:
            with self.subTest(options=options):
                self.assertFalse(self.allowed(**options))


class McpApiTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "mcp.json"
        config = patch.multiple(settings, MCP_CONFIG_PATH=str(self.path), SQLITE_PATH=str(self.path.with_suffix(".db")))
        config.start()
        self.addCleanup(config.stop)
        self.app = FastAPI()
        self.app.include_router(router)
        self.agent = self.app.state.agent = ReActAgent()

    async def request(self, method="GET", url="/api/config/mcp", peer="127.0.0.1", **kwargs):
        transport = httpx.ASGITransport(app=self.app, client=(peer, 1234))
        async with httpx.AsyncClient(transport=transport, base_url="http://localhost:8000") as client:
            kwargs.setdefault("headers", {"Origin": "http://localhost:5173"})
            response = await client.request(method, url, **kwargs)
            self.assertEqual(response.status_code, 200)
            return response.json()

    async def test_access_before_body_or_file(self):
        with patch("routers.api.parse_json") as parse, \
                patch.object(self.agent, "get_mcp_config") as read, \
                patch.object(self.agent, "save_mcp_config") as save:
            for method in ("GET", "POST"):
                for options in ({"peer": "192.0.2.1"}, {"headers": {}}, {"headers": {"Origin": "null"}}):
                    result = await self.request(method, "/api/config/%6dcp?q=1", content=b"{", **options)
                    self.assertEqual(result["code"], 403)
                    self.assertIsNone(result["data"])
            parse.assert_not_called()
            read.assert_not_called()
            save.assert_not_called()

    async def test_read_uses_live_counts_only(self):
        from tools.builtin_tools import BUILTIN_TOOLS

        self.agent.tool_registry.register_mcp_tools([(BUILTIN_TOOLS[0], "loaded")])
        with patch("agent.core.discover_mcp_tools") as load:
            self.assertEqual((await self.request())["data"], {"mcpServers": {}})
            self.assertFalse(self.path.exists())
            data = {"mcpServers": {"loaded": {"env": {"key": "test-secret"}}, "new": {}}}
            self.path.write_text(json.dumps(data))
            result = await self.request(headers={"Sec-Fetch-Site": "same-origin"})
            self.assertEqual(result["extra"], {"tool_counts": {"loaded": 1, "new": 0}})
            self.assertEqual(result["data"]["mcpServers"]["loaded"]["env"]["key"], "******")
            self.assertNotIn("test-secret", str(result))
            self.path.write_text("{")
            self.assertEqual((await self.request())["code"], 409)
            with patch.object(Path, "read_bytes", side_effect=PermissionError):
                self.assertEqual((await self.request())["code"], 500)
            load.assert_not_called()

    async def test_save_reload_and_failures(self):
        item = {"transport": "sse", "url": "https://example.org", "headers": {"Auth": "test-secret"}}
        body = {"mcpServers": {"a": item}}
        with patch("agent.core.discover_mcp_tools", return_value=([], [])) as load:
            self.assertEqual((await self.request("POST", json={}))["code"], 422)
            with patch("os.replace", side_effect=OSError):
                self.assertEqual((await self.request("POST", json=body))["code"], 500)
            self.assertFalse(self.path.exists())
            load.assert_not_called()
            result = await self.request("POST", json=body)
            load.assert_awaited_once_with(body["mcpServers"])
            self.assertTrue(result["extra"]["applied"])
            self.assertNotIn("test-secret", str(result))
            self.assertEqual(json.loads(self.path.read_text()), body)
            manual = await self.request("POST", "/api/tools/reload")
            self.assertEqual(manual["extra"], {"cleared": 0, "loaded": 0, "total": 6})
            load.side_effect = RuntimeError("test-secret")
            with self.assertLogs("agent.core", level="ERROR") as logs:
                result = await self.request("POST", json={"mcpServers": {}})
            self.assertEqual(result["code"], 0)
            self.assertEqual(result["extra"], {"applied": False})
            self.assertNotIn("test-secret", str(logs.output))
            self.assertEqual(json.loads(self.path.read_text()), {"mcpServers": {}})

    async def test_safe_errors_and_partial_load(self):
        secret = "test-secret"
        headers = {"Origin": "http://localhost:5173", "Content-Type": "application/json"}
        with self.assertLogs(level="WARNING") as logs:
            for raw in [b'{"mcpServers":{"bad":"test-secret"', b'{"mcpServers":{},"mcpServers":{"test-secret":{}}}']:
                result = await self.request("POST", content=raw, headers=headers)
                self.assertEqual(result["code"], 422)
                self.assertNotIn(secret, str(result))
            bad = {"a.b": {"transport": "stdio", "args": [1], "env": {"key": [secret]}},
                   "b": {"transport": "sse", "url": "ws://localhost", "headers": secret},
                   "c": {"transport": secret}}
            result = await self.request("POST", json={"mcpServers": bad})
            self.assertNotIn(secret, str(result))
            self.assertEqual(result["code"], 422)
            paths = [e["path"] for e in result["data"]["errors"]]
            for path in [["a.b", "command"], ["a.b", "args", 0], ["a.b", "env", "key"],
                         ["b", "url"], ["b", "headers"], ["c", "transport"]]:
                self.assertIn(["mcpServers", *path], paths)
            self.assertFalse(self.path.exists())
            client = Mock(get_tools=AsyncMock(return_value=[]))
            item = {"transport": "sse", "url": "http://localhost", "headers": {"Auth": secret}}
            with patch("langchain_mcp_adapters.client.MultiServerMCPClient", side_effect=[RuntimeError(secret), client]):
                result = await self.request("POST", json={"mcpServers": {"a": item, "b": item}})
            self.assertEqual(result["code"], 0)
            self.assertTrue(result["extra"]["applied"])
            self.assertEqual([r["status"] for r in result["extra"]["servers"]], ["error", "ok"])
            self.assertNotIn(secret, str(result))
        self.assertNotIn(secret, str(logs.output))
