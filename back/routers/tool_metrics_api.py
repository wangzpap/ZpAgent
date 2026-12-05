"""工具调用统计的汇总与明细接口。"""

from fastapi import APIRouter, Query, Request

from entity.common.api_response import ApiResponse

router = APIRouter(prefix="/api/tool-metrics", tags=["工具调用统计"])


@router.get("")
async def tool_metrics(request: Request, hours: int = Query(24, ge=1, le=720)):
    agent = request.app.state.agent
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
):
    metrics = request.app.state.agent.metrics
    return ApiResponse.ok(await metrics.history(name, server, hours, offset))
