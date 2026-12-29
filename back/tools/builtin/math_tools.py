import math
import statistics
from typing import Literal

from langchain_core.tools import ToolException
from pydantic import StrictFloat, StrictInt

from .common import local_tool


@local_tool
def statistics_tool(numbers: list[StrictInt | StrictFloat]) -> dict:
    """统计非空有限数值数组 numbers，返回数量、总和、最小值、最大值、平均值、中位数和总体标准差。"""
    if not numbers:
        raise ToolException("数值数组不能为空")
    if any(isinstance(n, float) and not math.isfinite(n) for n in numbers):
        raise ToolException("数组只能包含有限数值")
    return {
        "count": len(numbers),
        "sum": math.fsum(numbers) if any(isinstance(n, float) for n in numbers) else sum(numbers),
        "min": min(numbers),
        "max": max(numbers),
        "mean": statistics.mean(numbers),
        "median": statistics.median(numbers),
        "pstdev": statistics.pstdev(numbers),
    }


@local_tool
def number_converter(
    value: str,
    from_base: Literal[2, 8, 10, 16],
    to_base: Literal[2, 8, 10, 16],
) -> str:
    """将整数字符串 value 从 from_base 转为 to_base，支持 2、8、10、16 进制。
    输入可带正负号，不带进制前缀。返回无前缀大写字符串，去除多余前导零。
    """
    digits = value[1:] if value.startswith(("+", "-")) else value
    alphabet = "0123456789ABCDEF"[:from_base]
    if not digits or not digits.isascii() or any(c not in alphabet for c in digits.upper()):
        raise ToolException(f"请输入有效的 {from_base} 进制整数，不含前缀或分隔符")
    formats = {2: "b", 8: "o", 10: "d", 16: "X"}
    return format(int(value, from_base), formats[to_base])
