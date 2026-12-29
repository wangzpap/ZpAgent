"""工具调用统计的汇总与明细接口。"""

from fastapi import APIRouter, Query, Request

from entity.common.api_response import ApiResponse

# 统一设置 URL 前缀和 Swagger 分组，在 main.py 中注册。
router = APIRouter(prefix="/api/tool-metrics", tags=["工具调用统计"])


@router.get("")
async def tool_metrics(request: Request, hours: int = Query(24, ge=1, le=720)):
    """查询工具调用汇总。

    hours 表示从当前时间向前查询的小时数，默认 24，范围为 1～720。
    data 是按工具来源和原始名称分组的列表，每项包含调用次数、成功次数、
    失败次数、平均耗时和 P95 耗时。耗时单位为毫秒，前端用成功与失败次数计算成功率。
    """
    agent = request.app.state.agent
    # 合并 SQLite 中的统计结果与工具注册表，让尚未调用的工具也能显示为 0 次。
    summary = await agent.metrics.summary(
        hours, agent.get_tool_info_list(), agent.tool_registry.tool_sources()
    )
    return ApiResponse.ok(summary)


@router.get("/runs")
async def tool_metric_runs(
    request: Request,
    name: str,
    server: str = "",
    hours: int = Query(24, ge=1, le=720),
    offset: int = Query(0, ge=0),
    failed_only: bool = False,
):
    """按开始时间从新到旧查询指定工具的调用明细。

    name 是工具原始名称。server 为 MCP 服务器名称，留空时查询内置工具。
    hours 默认查询最近 24 小时，范围为 1～720。offset 表示跳过的记录数，
    默认从第 0 条开始，每页最多返回 25 条。failed_only 为 true 时仅对失败记录分页。
    data.items 包含执行 ID、开始时间、耗时、状态和错误类型。
    data.has_more 表示是否还有下一页。
    """
    metrics = request.app.state.agent.metrics
    return ApiResponse.ok(await metrics.history(name, server, hours, offset, failed_only=failed_only))
