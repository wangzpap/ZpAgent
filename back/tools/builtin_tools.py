"""内置工具统一入口，保留原有导入路径。"""

from .builtin.datetime_tools import datetime_tool, get_datetime
from .builtin.encoding_tools import base64_tool
from .builtin.json_tools import json_tool
from .builtin.math_tools import number_converter, statistics_tool

BUILTIN_TOOLS = [
    get_datetime,
    base64_tool,
    datetime_tool,
    statistics_tool,
    json_tool,
    number_converter,
]
