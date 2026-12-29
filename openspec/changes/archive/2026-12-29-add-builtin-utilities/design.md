# Design

## Context

注册表从 `tools.builtin_tools` 导入 `BUILTIN_TOOLS`，集中设置中文名和审批策略。现有统计回归测试依赖 Base64 的成功与失败调用，以及当前时间的审批恢复。前端按接口返回的工具名选择工具。

## Goals / Non-Goals

**Goals**

让每类工具可以独立测试，保持注册入口和原工具调用兼容，确保结果不随服务器本地时区改变。

**Non-Goals**

不引入动态插件发现、前端分类、联网搜索、命名时区夏令时规则、表达式求值或完整 JSONPath 语法。

## Decisions

1. **显式汇总工具。** 在 `back/tools/builtin/` 建立带 `__init__.py` 的包。`datetime_tools.py` 放置当前时间与日期处理，`encoding_tools.py` 放置 Base64，`math_tools.py` 放置统计和进制转换，`json_tools.py` 放置 JSON 处理。`builtin_tools.py` 重导出原对象并显式列出六个工具，保留原两项顺序。相比扫描模块，显式列表便于检查重复注册和意外暴露。中文名与审批仍由注册表维护。
2. **保留独立的时间入口。** 扩展原工具会让日期计算触发查询当前时间的审批。新增工具用 operation 选择 add_days、diff_days、to_timestamp、from_timestamp 或 convert_timezone。日期使用 YYYY-MM-DD，时间精确到秒，源和目标偏移用 ±HH:MM，显式构造时区，兼容 Python 3.10 的解析行为。
3. **明确参数类型。** 使用带类型注解和中文说明的 @tool。统计使用严格数值校验及标准库 statistics.pstdev，避免样本标准差在单值时无定义。进制转换先按源进制校验字符，再用 int 和 format，避免宽松解析接受下划线或前缀。JSON 的 validate、format、compact、extract 操作共用严格解析，拒绝 NaN 和 Infinity。用字符串键和非负整数下标列表替代点分路径，保留含点的键。
4. **复用错误通道。** 成功结果以含 result 的 JSON 对象返回，保留中文。参数校验失败由工具校验处理器返回中文 JSON，执行期的解析、范围和路径错误转为 ToolException 并启用 handle_tool_error，以便模型修正参数。非法 JSON 校验按失败处理，附可用的行列位置。避免把失败当成普通成功字符串。

## Risks / Trade-offs

- 参数自动转换可能让布尔值变成整数 → 在类型转换前严格校验，用真实工具调用测试。
- 深层 JSON 与极大数值可能触发递归或溢出异常 → 捕获并给出可读错误，禁止返回非有限数值。
- 模块迁移可能丢失审批或错误处理配置 → 对照旧导入、工具列表和统计测试验证。

## Migration Plan

先迁移两个已有工具并通过回归，再注册四个新工具。部署时重启后端并刷新工具列表。回滚时恢复原模块与注册表并重启，保留已有会话和统计数据。
