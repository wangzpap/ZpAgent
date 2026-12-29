import json
import re
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from langchain.tools import tool
from langchain_core.tools import ToolException
from pydantic import StrictInt

from .common import local_tool


@tool
def get_datetime(timezone_offset: int = 8) -> str:
    """
    获取当前的日期和时间信息。

    返回格式化的日期、时间、星期、时间戳等完整时间信息。
    默认返回北京时间（UTC+8），可通过 timezone_offset 参数调整时区。

    Args:
        timezone_offset: 时区偏移量（小时），默认 8（北京时间/东八区）。
            常用值：0=UTC, 8=北京/新加坡, 9=东京, -5=纽约, -8=洛杉矶
    """
    # timezone(timedelta(hours=...)): 创建指定偏移量的时区对象
    tz = timezone(timedelta(hours=timezone_offset))
    now = datetime.now(tz)

    # weekday() 返回 0-6（0=周一，6=周日），用字典映射为中文
    weekday_map = {
        0: "星期一", 1: "星期二", 2: "星期三",
        3: "星期四", 4: "星期五", 5: "星期六", 6: "星期日",
    }

    # 构造时区显示名称，如 "UTC+8"、"UTC-5"
    tz_sign = "+" if timezone_offset >= 0 else ""
    tz_name = f"UTC{tz_sign}{timezone_offset}"

    return json.dumps(
        {
            "date": now.strftime("%Y年%m月%d日"),
            "time": now.strftime("%H:%M:%S"),
            "weekday": weekday_map[now.weekday()],
            "timezone": tz_name,
            "iso_format": now.isoformat(),
            "timestamp": int(now.timestamp()),
        },
        ensure_ascii=False,
    )


def _zone(offset: str) -> timezone:
    if not re.fullmatch(r"[+-](?:[01]\d|2[0-3]):[0-5]\d", offset):
        raise ToolException("时区偏移应为 ±HH:MM，绝对值小于 24 小时")
    delta = timedelta(hours=int(offset[1:3]), minutes=int(offset[4:]))
    return timezone(delta if offset[0] == "+" else -delta)


def _date(value: str) -> date:
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    raise ToolException("请输入有效的 YYYY-MM-DD 日期")


@local_tool
def datetime_tool(
    operation: Literal["add_days", "diff_days", "to_timestamp", "from_timestamp", "convert_timezone"],
    value: str | StrictInt,
    days: StrictInt | None = None,
    end_date: str = "",
    source_offset: str = "+08:00",
    target_offset: str = "+08:00",
) -> str | int:
    """对指定日期或时间做运算。查询当前时间请用 get_datetime。

    add_days 将 YYYY-MM-DD 格式的 value 加上整数 days（可为负）。
    diff_days 返回 end_date 减 value 的天数，格式均为 YYYY-MM-DD。
    from_timestamp 将 Unix 整秒 value 转为目标时区时间。
    to_timestamp 和 convert_timezone 接收 ISO 8601 时间字符串 value（精确到秒），
    分别返回 Unix 整秒和目标时区时间。无偏移时使用 source_offset，
    目标为 target_offset，均为 ±HH:MM，默认 +08:00。
    """
    if operation == "from_timestamp":
        if not isinstance(value, int):
            raise ToolException("时间戳必须为整数秒")
        epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
        return (epoch + timedelta(seconds=value)).astimezone(_zone(target_offset)).isoformat()
    if not isinstance(value, str):
        raise ToolException("日期或时间应为字符串")
    if operation == "add_days":
        if days is None:
            raise ToolException("请提供整数天数 days")
        return (_date(value) + timedelta(days=days)).isoformat()
    if operation == "diff_days":
        return (_date(end_date) - _date(value)).days

    match = re.fullmatch(r"(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2})(Z|[+-]\d{2}:\d{2})?", value)
    if not match:
        raise ToolException("时间格式应为 YYYY-MM-DDTHH:MM:SS，可附 Z 或 ±HH:MM")
    offset = match[2] or source_offset
    zone = timezone.utc if offset == "Z" else _zone(offset)
    try:
        moment = datetime.fromisoformat(match[1]).replace(tzinfo=zone)
    except ValueError as exc:
        raise ToolException("无效的日期或时间") from exc
    if operation == "to_timestamp":
        return int(moment.timestamp())
    return moment.astimezone(_zone(target_offset)).isoformat()
