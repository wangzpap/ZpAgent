"""MCP 配置输入、可公开的字段错误和加载结果。"""

from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError, field_validator

NonBlank = Annotated[str, StringConstraints(pattern=r"\S")]
TRANSPORTS = ("stdio", "sse", "streamable_http", "websocket")
CONNECTION_FIELDS = {"command", "args", "env", "url", "headers"}


class McpFieldError(BaseModel):
    path: list[str | int]
    message: str


class McpConfigError(Exception):
    """仅携带允许传给客户端的信息，避免回显输入。"""

    def __init__(self, code: int, message: str, errors: list[McpFieldError] | None = None):
        super().__init__(message)
        self.code = code
        self.errors = errors or []

    @classmethod
    def invalid(cls, errors: list[McpFieldError]):
        return cls(422, "请检查 MCP 配置", errors)


class McpServerResult(BaseModel):
    server_name: str
    status: Literal["ok", "error"]
    tool_count: int = 0
    error: str | None = None


class Connection(BaseModel):
    model_config = ConfigDict(extra="allow", strict=True)


class Stdio(Connection):
    transport: Literal["stdio"]
    command: NonBlank
    args: list[str] = Field(default_factory=list)
    env: dict[NonBlank, str] = Field(default_factory=dict)


class Remote(Connection):
    url: str

    @field_validator("url")
    @classmethod
    def check_url(cls, value: str) -> str:
        parsed = urlsplit(value)
        schemes = ("ws", "wss") if cls is WebSocket else ("http", "https")
        if (parsed.scheme not in schemes or not parsed.hostname or parsed.port == 0
                or any(c.isspace() or ord(c) < 32 for c in value)):
            raise ValueError("地址格式有误")
        return value


class WebSocket(Remote):
    transport: Literal["websocket"]


class Http(Remote):
    transport: Literal["sse", "streamable_http"]
    headers: dict[NonBlank, str] = Field(default_factory=dict)


Server = Annotated[Stdio | Http | WebSocket, Field(discriminator="transport")]


class McpConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    mcpServers: dict[NonBlank, Server]

    @classmethod
    def parse_servers(cls, data: object) -> dict:
        """整份校验，保留未知扩展参数和显式空值，不写入可选字段的默认值。"""
        try:
            config = cls.model_validate(data)
        except ValidationError as exc:
            raise McpConfigError.invalid([
                _field_error(e["loc"], e["type"])
                for e in exc.errors(include_input=False, include_context=False, include_url=False)
            ]) from None

        errors = []
        servers = {}
        for name, server in config.mcpServers.items():
            for field in CONNECTION_FIELDS.intersection(server.model_extra):
                errors.append(McpFieldError(
                    path=["mcpServers", name, field], message="当前连接方式不支持此字段"
                ))
            item = server.model_dump(exclude_unset=True)
            if isinstance(server, Stdio):
                item.setdefault("args", [])
            servers[name] = item
        if errors:
            raise McpConfigError.invalid(errors)
        return servers


def _field_error(loc: tuple, kind: str) -> McpFieldError:
    # Pydantic 的判别联合在实际字段路径中插入了 transport 标签。
    path = list(loc)
    if len(path) > 2 and path[2] in TRANSPORTS:
        del path[2]
    if path and path[-1] == "[key]":
        path.pop()
    if kind in ("union_tag_invalid", "union_tag_not_found"):
        path.append("transport")
        message = "请选择支持的连接方式"
    elif path[-1:] == ["url"]:
        message = "请填写与连接方式匹配、包含主机名的完整地址"
    else:
        message = {
            "missing": "缺少必填字段", "string_type": "必须是字符串",
            "string_pattern_mismatch": "不能留空", "list_type": "必须是字符串数组",
            "extra_forbidden": "仅允许提交 mcpServers",
        }.get(kind, "必须是对象")
    return McpFieldError(path=path, message=message)
