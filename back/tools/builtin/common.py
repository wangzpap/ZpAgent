"""本地计算工具共用的 JSON 结果与错误处理。"""

import json
from functools import wraps

from langchain.tools import tool
from langchain_core.tools import ToolException


def _error(message):
    return json.dumps({"error": message}, ensure_ascii=False)


def _validation_error(exc):
    fields = [".".join(map(str, e["loc"])) for e in exc.errors()]
    return _error("请检查必填参数、类型和取值范围：" + "、".join(fields))


def local_tool(func):
    @wraps(func)
    def invoke(*args, **kwargs):
        try:
            result = func(*args, **kwargs)
            return json.dumps({"result": result}, ensure_ascii=False, allow_nan=False)
        except json.JSONDecodeError as exc:
            raise ToolException(f"JSON 语法错误，第 {exc.lineno} 行第 {exc.colno} 列") from exc
        except RecursionError as exc:
            raise ToolException("嵌套层级过深") from exc
        except (ValueError, OverflowError) as exc:
            raise ToolException("数值或日期超出支持范围") from exc

    wrapped = tool(invoke)
    wrapped.handle_tool_error = lambda exc: _error(str(exc))
    wrapped.handle_validation_error = _validation_error
    return wrapped
