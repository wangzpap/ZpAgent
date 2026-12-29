# Proposal

## Why

排查工具异常时，成功调用可能占满前几页。用户需要直接翻阅所选工具在当前时间范围内的失败记录。

## What Changes

- 工具调用明细增加“只看失败”开关，默认关闭。
- 开启后按失败记录分页，关闭后恢复全部状态。每次切换都回到第一页。

## Capabilities

### New Capabilities

- `tool-run-history`：按执行状态筛选并分页浏览工具调用明细。

### Modified Capabilities

## Impact

涉及工具明细页面、前端请求函数及后端明细查询接口。查询复用已保存的调用状态，无需迁移历史数据。
