import base64
import json

from langchain.tools import tool
from langchain_core.tools import ToolException


@tool
def base64_tool(text: str, operation: str = "encode") -> str:
    """
    对文本进行 Base64 编码或解码。

    Base64 是一种将二进制数据转换为 ASCII 字符的编码方式，
    常用于数据传输、图片内嵌、URL 参数编码等场景。

    Args:
        text: 要处理的文本内容。编码时传入原始文本，解码时传入 Base64 字符串。
        operation: 操作类型。"encode" 表示编码（文本→Base64），"decode" 表示解码（Base64→文本）。默认 "encode"。
    """
    try:
        if operation == "encode":
            # 编码流程：字符串 → UTF-8 字节 → Base64 字节 → ASCII 字符串
            encoded = base64.b64encode(text.encode("utf-8")).decode("ascii")
            return json.dumps(
                {"operation": "encode", "input": text, "output": encoded},
                ensure_ascii=False,
            )
        elif operation == "decode":
            # 解码流程：Base64 字符串 → Base64 字节 → UTF-8 字节 → 字符串
            decoded = base64.b64decode(text.encode("ascii")).decode("utf-8")
            return json.dumps(
                {"operation": "decode", "input": text, "output": decoded},
                ensure_ascii=False,
            )
        else:
            raise ValueError(f"不支持的操作类型: {operation}，请使用 encode 或 decode")
    except Exception as e:
        raise ToolException(json.dumps({"error": f"操作失败：{e}"}, ensure_ascii=False)) from e


base64_tool.handle_tool_error = True
