import json
import math
from typing import Literal

from langchain_core.tools import ToolException
from pydantic import StrictInt

from .common import local_tool


def _finite_number(text: str) -> float:
    number = float(text)
    if not math.isfinite(number):
        raise ToolException("JSON 数值必须是有限数")
    return number


@local_tool
def json_tool(
    text: str,
    operation: Literal["validate", "format", "compact", "extract"] = "format",
    path: list[str | StrictInt] | None = None,
):
    """校验(validate)、两空格格式化(format)、压缩(compact)或提取(extract) JSON 文本 text。
    提取时 path 为对象键和从零开始的数组下标列表，如 ["items", 0, "name"]，空列表表示根节点。
    """
    data = json.loads(text, parse_constant=_finite_number, parse_float=_finite_number)
    if operation == "validate":
        return True
    if operation == "format":
        return json.dumps(data, ensure_ascii=False, indent=2)
    if operation == "compact":
        return json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    if path is None:
        raise ToolException("提取字段需要提供路径 path")
    for index, key in enumerate(path, 1):
        if isinstance(key, int):
            if not isinstance(data, list):
                raise ToolException(f"路径第 {index} 步需要数组")
            if not 0 <= key < len(data):
                raise ToolException(f"路径第 {index} 步数组下标越界")
        elif not isinstance(data, dict) or key not in data:
            raise ToolException(f"路径第 {index} 步未找到对象键")
        data = data[key]
    return data
