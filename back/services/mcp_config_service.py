"""MCP 文件和请求共用严格 JSON 解析，读取时允许用户修正缺失的连接字段。"""

import json
import math
import os
import tempfile
from copy import deepcopy
from pathlib import Path

from entity.common.mcp_config import McpConfig, McpConfigError, McpFieldError

BACK_DIR = Path(__file__).resolve().parents[1]
MASK = "******"
CREDENTIALS = ("env", "headers")


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("重复键")
        result[key] = value
    return result


def _finite_number(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("无效数值")
    return number


def parse_json(raw: bytes):
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object,
                          parse_constant=_finite_number, parse_float=_finite_number)
        # 拒绝孤立代理字符，防止提交后响应无法编码。
        json.dumps(data, ensure_ascii=False).encode("utf-8")
        return data
    except (ValueError, RecursionError):
        raise McpConfigError.invalid([
            McpFieldError(path=[], message="JSON 格式错误或包含重复键")
        ]) from None


def read_document(path: str | Path) -> dict:
    """启动与刷新保留逐台容错，文件本身损坏时禁止覆盖。"""
    try:
        raw = (BACK_DIR / path).read_bytes()
    except FileNotFoundError:
        return {"mcpServers": {}}
    except OSError:
        raise McpConfigError(500, "无法读取 MCP 配置，请检查文件权限") from None

    damaged = McpConfigError(409, "MCP 配置文件有误，请修复文件后重试")
    try:
        data = parse_json(raw)
    except McpConfigError:
        raise damaged from None
    if not isinstance(data, dict) or not isinstance(data.get("mcpServers"), dict):
        raise damaged
    return data


def read_config(path: str | Path) -> dict:
    """编辑前还要确保每一项都能安全脱敏及还原。"""
    data = read_document(path)
    damaged = McpConfigError(409, "MCP 服务或凭据格式有误，请修复文件后重试")
    for server in data["mcpServers"].values():
        if not isinstance(server, dict):
            raise damaged
        for field in CREDENTIALS:
            values = server.get(field, {})
            if not isinstance(values, dict) or not all(isinstance(v, str) for v in values.values()):
                raise damaged
    return data


def masked_config(servers: dict) -> dict:
    result = deepcopy(servers)
    for server in result.values():
        for field in CREDENTIALS:
            if field in server:
                server[field] = dict.fromkeys(server[field], MASK)
    return {"mcpServers": result}


def restore_credentials(servers: dict, previous: dict) -> None:
    """只填回提交中的占位符，不能深度合并，否则用户无法删除密钥。"""
    errors = []
    for name, server in servers.items():
        for field in CREDENTIALS:
            old = previous.get(name, {}).get(field, {})
            for key, value in server.get(field, {}).items():
                if value in ("", MASK):
                    if key in old:
                        server[field][key] = old[key]
                    else:
                        errors.append(McpFieldError(
                            path=["mcpServers", name, field, key],
                            message="没有可沿用的凭据，请填写新值或删除该键",
                        ))
    if errors:
        raise McpConfigError.invalid(errors)


def save_config(path: str | Path, data: object) -> dict:
    """返回本次已提交的服务器快照，外层持有 Agent 的重载锁。"""
    target = BACK_DIR / path
    document = read_config(target)
    servers = McpConfig.parse_servers(data)
    restore_credentials(servers, document["mcpServers"])
    document["mcpServers"] = servers
    temporary = None
    try:
        mode = (target.stat().st_mode & 0o600) if target.exists() else 0o600
        with tempfile.NamedTemporaryFile(
            dir=target.parent, prefix=".mcp-", mode="w", encoding="utf-8", delete=False,
        ) as file:
            temporary = Path(file.name)
            os.chmod(temporary, mode)
            json.dump(document, file, ensure_ascii=False, indent=2, allow_nan=False)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, target)
    except (OSError, ValueError, RecursionError):
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        raise McpConfigError(500, "无法写入 MCP 配置，请检查目录和文件权限") from None
    return servers
