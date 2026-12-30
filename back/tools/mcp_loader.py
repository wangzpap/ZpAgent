"""按服务器发现 MCP 工具。连接和错误均与其他服务器隔离。"""

import asyncio
import logging
from copy import deepcopy

from langchain.tools import BaseTool

from entity.common.mcp_config import McpConfigError, McpServerResult
from services.mcp_config_service import read_document

logger = logging.getLogger(__name__)
DISCOVERY_TIMEOUT = 30
McpTool = tuple[BaseTool, str]


async def discover_mcp_tools(servers: dict) -> tuple[list[McpTool], list[McpServerResult]]:
    from langchain_mcp_adapters.client import MultiServerMCPClient

    tools = []
    results = []
    for name, config in servers.items():
        try:
            if not isinstance(config, dict) or "transport" not in config:
                raise ValueError("缺少连接方式")
            # 适配器会往 session_kwargs 内写回调，不能共享将要返回的文件快照。
            client = MultiServerMCPClient({name: deepcopy(config)})
            found = await asyncio.wait_for(client.get_tools(), timeout=DISCOVERY_TIMEOUT)
        except asyncio.TimeoutError:
            reason = "发现工具超时"
        except (TypeError, ValueError):
            reason = "连接参数不受支持，请检查配置"
        except Exception:
            reason = "连接失败，请检查地址、命令或凭据"
        else:
            tools.extend((tool, name) for tool in found)
            results.append(McpServerResult(server_name=name, status="ok", tool_count=len(found)))
            continue

        # 原始异常可能包含请求头、命令行或服务端回显。
        logger.warning("MCP 服务 %r 加载失败，%s", name, reason)
        results.append(McpServerResult(server_name=name, status="error", error=reason))
    return tools, results


async def load_mcp_tools(config_path: str) -> list[McpTool]:
    """启动入口保留原返回值，配置无法读取时仍可使用内置工具。"""
    try:
        servers = read_document(config_path)["mcpServers"]
    except McpConfigError as exc:
        logger.warning("%s", exc)
        return []
    tools, _ = await discover_mcp_tools(servers)
    return tools
