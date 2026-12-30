import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services import mcp_config_service as service

from entity.common.mcp_config import McpConfig, McpConfigError


class ConfigValidationTest(unittest.TestCase):
    def test_transports_and_extensions(self):
        self.assertEqual(McpConfig.parse_servers({"mcpServers": {}}), {})
        for item in [
            {"transport": "stdio", "command": "demo", "args": ["a b", "", "c"]},
            {"transport": "sse", "url": "https://example.org", "timeout": 2},
            {"transport": "streamable_http", "url": "http://localhost:8001/mcp"},
            {"transport": "websocket", "url": "wss://example.org"},
        ]:
            with self.subTest(item=item):
                servers = {"service": item}
                self.assertEqual(McpConfig.parse_servers({"mcpServers": servers}), servers)
        item = {"transport": "stdio", "command": "demo"}
        self.assertEqual(McpConfig.parse_servers({"mcpServers": {"s": item}})["s"]["args"], [])

    def test_invalid_fields(self):
        for item, field in [
            ({}, "transport"), ({"transport": "bad"}, "transport"),
            ({"transport": "stdio"}, "command"),
            ({"transport": "stdio", "command": "  "}, "command"),
            ({"transport": "stdio", "command": "a", "args": "b"}, "args"),
            ({"transport": "stdio", "command": "a", "env": {"key": 3}}, "env"),
            ({"transport": "stdio", "command": "a", "url": "https://a"}, "url"),
            ({"transport": "sse", "url": "http://"}, "url"),
            ({"transport": "streamable_http", "url": "http://a:bad"}, "url"),
            ({"transport": "sse", "url": "https://a", "env": {}}, "env"),
            ({"transport": "sse", "url": "https://a", "headers": {" ": "v"}}, "headers"),
            ({"transport": "websocket", "url": "https://a"}, "url"),
            ({"transport": "websocket", "url": "ws://a", "headers": {}}, "headers"),
        ]:
            with self.subTest(item=item), self.assertRaises(McpConfigError) as error:
                McpConfig.parse_servers({"mcpServers": {"s": item}})
            self.assertEqual(error.exception.errors[0].path[:3], ["mcpServers", "s", field])
        for invalid in [None, {}, {"mcpServers": []}, {"mcpServers": {" ": {}}}]:
            with self.assertRaises(McpConfigError):
                McpConfig.parse_servers(invalid)


class ConfigFileTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "servers.json"

    def test_paths_and_missing_file(self):
        self.assertEqual(service.BACK_DIR, Path(__file__).resolve().parents[1])
        with patch.object(service, "BACK_DIR", self.path.parent):
            self.assertEqual(service.read_config(self.path.name), {"mcpServers": {}})
            self.assertFalse(self.path.exists())
            self.path.write_text('{"mcpServers":{"fixable":{}}}')
            self.assertEqual(service.read_config(self.path.name), service.read_config(self.path))

    def test_corrupt_or_unreadable(self):
        for raw in ["", "{", "[]", "{}", '{"mcpServers": null}', '{"mcpServers":{"a":null}}',
                    '{"mcpServers":{"a":{},"a":{}}}', '{"mcpServers":{"a":{"env":[]}}}',
                    '{"mcpServers":{"x":{"timeout":NaN}}}']:
            self.path.write_text(raw)
            with self.subTest(raw=raw), self.assertRaises(McpConfigError) as error:
                service.read_config(self.path)
            self.assertEqual(error.exception.code, 409)
            with self.assertRaises(McpConfigError):
                service.save_config(self.path, {"mcpServers": {}})
            self.assertEqual(self.path.read_text(), raw)
        with patch.object(Path, "read_bytes", side_effect=PermissionError):
            with self.assertRaises(McpConfigError) as error:
                service.read_config(self.path)
            self.assertEqual(error.exception.code, 500)

    def test_credentials_scoped_to_server_and_field(self):
        old = {
            "one": {"env": {"key": "first", "delete": "gone", "changed": "old"}},
            "two": {"env": {"key": "second"}},
            "api": {"headers": {"Authorization": "token"}},
        }
        new = service.masked_config(old)["mcpServers"]
        self.assertEqual(new["api"]["headers"]["Authorization"], "******")
        self.assertEqual(new["two"]["env"]["key"], "******")
        new["one"]["env"] = {"key": "", "changed": " replacement "}
        service.restore_credentials(new, old)
        self.assertEqual(new["one"]["env"], {"key": "first", "changed": " replacement "})
        self.assertEqual(new["two"], old["two"])
        self.assertEqual(new["api"], old["api"])
        with self.assertRaises(McpConfigError) as error:
            service.restore_credentials({
                "renamed": {"env": {"key": "******"}},
                "one": {"headers": {"key": ""}, "env": {"renamed": ""}},
            }, old)
        self.assertEqual(len(error.exception.errors), 3)

    def test_atomic_save_and_clear(self):
        item = {"transport": "sse", "url": "http://localhost/sse",
                "timeout": 5, "headers": {"Auth": "token"}}
        servers = {"示例": item}
        self.assertEqual(service.save_config(self.path, {"mcpServers": servers}), servers)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.path.write_text(json.dumps({"other": [1], "mcpServers": servers}))
        self.path.chmod(0o400)
        service.save_config(self.path, service.masked_config(servers))
        self.assertEqual(json.loads(self.path.read_text()), {"other": [1], "mcpServers": servers})
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o400)
        service.save_config(self.path, {"mcpServers": {}})
        self.assertEqual(json.loads(self.path.read_text()), {"other": [1], "mcpServers": {}})

    def test_failures_do_not_replace(self):
        old = b'{"mcpServers":{"keep":{}}}'
        self.path.write_bytes(old)
        for target in ("os.replace", "os.fsync", "json.dump"):
            with patch(target, side_effect=OSError), self.assertRaises(McpConfigError):
                service.save_config(self.path, {"mcpServers": {}})
            self.assertEqual(self.path.read_bytes(), old)
            self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        with self.assertRaises(McpConfigError):
            service.save_config(self.path, {"mcpServers": {"bad": {}}})
        self.assertEqual(self.path.read_bytes(), old)
        with patch.object(Path, "read_bytes", side_effect=PermissionError), self.assertRaises(McpConfigError):
            service.save_config(self.path, {"mcpServers": {}})
        self.assertEqual(self.path.read_bytes(), old)
