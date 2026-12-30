"""只用于 MCP 配置管理接口，在读取请求体之前检查本机来源。"""

from ipaddress import ip_address

from fastapi import Request

from config import settings
from entity.common.api_response import ApiResponse

LOCAL_HOSTS = ("localhost", "127.0.0.1", "[::1]")
DENIED = "请从本机打开设置以管理 MCP 服务"


def is_local_mcp_request(request: Request) -> bool:
    if request.client is None:
        return False
    try:
        peer = ip_address(request.client.host)
    except ValueError:
        return False
    if not (getattr(peer, "ipv4_mapped", None) or peer).is_loopback:
        return False

    # Vite 会剥离客户端提供的转发头，直连不需要它们。
    headers = request.headers
    if "forwarded" in headers or "x-forwarded-for" in headers:
        return False
    port = (request.scope.get("server") or (None, None))[1] or settings.PORT
    hosts = headers.getlist("host")
    if len(hosts) != 1 or hosts[0].lower() not in {f"{host}:{port}" for host in LOCAL_HOSTS}:
        return False
    origins = headers.getlist("origin")
    if not origins:
        return request.method == "GET" and headers.getlist("sec-fetch-site") == ["same-origin"]
    return len(origins) == 1 and origins[0] in {
        f"http://{host}:{p}" for host in LOCAL_HOSTS for p in (5173, port)
    }


def deny_mcp_access() -> ApiResponse:
    return ApiResponse.fail(403, DENIED)
