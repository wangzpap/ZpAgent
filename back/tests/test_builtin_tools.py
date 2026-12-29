import json
import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from agent import ReActAgent
from routers.api import router

from tools.builtin.datetime_tools import datetime_tool
from tools.builtin.json_tools import json_tool
from tools.builtin.math_tools import number_converter, statistics_tool
from tools.builtin_tools import BUILTIN_TOOLS, base64_tool, get_datetime


class BuiltinToolsTest(unittest.TestCase):
    def test_legacy_exports(self):
        self.assertEqual(BUILTIN_TOOLS[:2], [get_datetime, base64_tool])
        self.assertEqual(len({t.name for t in BUILTIN_TOOLS}), len(BUILTIN_TOOLS))

    def result(self, tool, **args):
        return json.loads(tool.invoke(args))["result"]

    def test_datetime(self):
        def run(operation, value, **args):
            return self.result(datetime_tool, operation=operation, value=value, **args)

        self.assertEqual(run("add_days", "2024-02-28", days=2), "2024-03-01")
        self.assertEqual(run("diff_days", "2024-03-01", end_date="2024-02-28"), -2)
        start = run("from_timestamp", 0)
        self.assertEqual(start, "1970-01-01T08:00:00+08:00")
        self.assertEqual(run("to_timestamp", start, source_offset="-02:00"), 0)
        self.assertEqual(run("convert_timezone", start, target_offset="+05:30"),
                         "1970-01-01T05:30:00+05:30")
        self.assertIn("日期", datetime_tool.invoke(dict(operation="add_days", value="2023-02-29", days=1)))

    def test_statistics(self):
        self.assertEqual(self.result(statistics_tool, numbers=[3, 1, 3, 1]), {
            "count": 4, "sum": 8, "min": 1, "max": 3, "mean": 2, "median": 2, "pstdev": 1,
        })
        self.assertEqual(self.result(statistics_tool, numbers=[7])["pstdev"], 0)
        for values in ([], [True], ["1"], [float("nan")], [float("inf")]):
            with self.subTest(values=values):
                self.assertIn("error", json.loads(statistics_tool.invoke({"numbers": values})))

    def test_json(self):
        text = '{"城市":"北京"}'
        self.assertIs(self.result(json_tool, operation="validate", text=text), True)
        pretty = self.result(json_tool, text=text)
        self.assertEqual(pretty, '{\n  "城市": "北京"\n}')
        self.assertEqual(self.result(json_tool, operation="compact", text=pretty), text)
        args = dict(text='{"a.b":[null]}', operation="extract")
        self.assertIsNone(self.result(json_tool, **args, path=["a.b", 0]))
        for path in (["missing"], ["a.b", 1], ["a.b", -1], ["a.b", True]):
            self.assertIn("error", json.loads(json_tool.invoke(dict(args, path=path))))
        for bad in ("{", "NaN", "Infinity", "1e500"):
            self.assertIn("error", json.loads(json_tool.invoke(dict(text=bad, operation="validate"))))

    def test_conversion(self):
        values = {2: "11111111", 8: "377", 10: "255", 16: "FF"}
        for source, value in values.items():
            for target, expected in values.items():
                self.assertEqual(self.result(number_converter, value="-00" + value.lower(),
                                             from_base=source, to_base=target), "-" + expected)
        self.assertEqual(self.result(number_converter, value="-0", from_base=8, to_base=10), "0")
        for value, base in [("2", 2), ("1_0", 10), ("0xF", 16), ("1", 3), ("+", 8)]:
            args = dict(value=value, from_base=base, to_base=10)
            self.assertIn("error", json.loads(number_converter.invoke(args)))

    def test_tool_messages_and_retry(self):
        cases = [
            (datetime_tool, dict(operation="add_days", value="2024-01-01", days=1), {"value": "bad"}),
            (statistics_tool, {"numbers": [1, 2]}, {"numbers": []}),
            (json_tool, {"text": "[]"}, {"text": "["}),
            (number_converter, dict(value="11", from_base=2, to_base=10), {"value": "2"}),
        ]
        for tool, valid, invalid in cases:
            for args in ({}, valid | invalid, valid):
                with self.subTest(name=tool.name, args=args):
                    message = tool.invoke(dict(type="tool_call", id="test", name=tool.name, args=args))
                    body = json.loads(message.content)
                    if args == valid:
                        self.assertEqual(message.status, "success")
                        self.assertIn("result", body)
                    else:
                        self.assertEqual(message.status, "error")
                        self.assertRegex(body["error"], r"[\u4e00-\u9fff]")

    def test_tools_api(self):
        app = FastAPI()
        app.include_router(router)
        agent = app.state.agent = ReActAgent()
        with TestClient(app) as client:
            items = client.get("/api/tools").json()["data"]
        labels = {
            "get_datetime": "当前时间", "base64_tool": "Base64编解码",
            "datetime_tool": "日期时间处理", "statistics_tool": "数据统计",
            "json_tool": "JSON 处理", "number_converter": "进制转换",
        }
        self.assertEqual(len(items), 6)
        self.assertEqual({item["name"]: item["display_name"] for item in items}, labels)
        for item in items:
            name = item["name"]
            self.assertEqual(item["tool_type"], "inner_tool")
            self.assertEqual(item["requires_approval"], name == "get_datetime")
            self.assertTrue(item["parameters"]["properties"])
            selected = agent.tool_registry.get_langchain_tools([name])
            self.assertEqual([tool.name for tool in selected], [name])
