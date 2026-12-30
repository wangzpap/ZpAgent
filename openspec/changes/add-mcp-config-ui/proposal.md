# Proposal

## Why

目前用户要手工编辑 `mcp_servers.json`，回到工具选择器刷新，再从后端日志判断哪台服务器加载失败。设置页需要让用户在保存前找到字段错误，保存后直接看到哪些工具已可用。

## What Changes

- 在「系统设置 → MCP 服务」中查看、新增、编辑和删除服务器。表单与 JSON 共用草稿，保留表单未管理的扩展字段。
- 两个新配置接口仅向本机可信来源开放，默认无需令牌。后端直连和前端代理都执行检查，其他接口维持现有访问方式。
- 新增 `GET /api/config/mcp`，返回脱敏配置和各服务器当前已注册的工具数。首次使用可从空配置开始，读取失败时保护原文件。
- 新增 `POST /api/config/mcp`，校验整份配置，按字段报告错误。原子写入成功后立即重载一次，分别展示文件保存结果和各服务器的加载结果。
- 重载期间继续提供原工具，完成后更新工具选择器并清理失效的选择。保留手工编辑文件和现有刷新按钮。
- `env`、`headers` 的值在响应中脱敏，支持沿用、替换和删除。磁盘仍使用原 JSON 格式保存明文。

## Capabilities

### New Capabilities

- `mcp-server-config` 支持在设置页维护 MCP 服务器、查看加载结果并使用已加载的工具。

### Modified Capabilities

## Impact

- 后端涉及配置模型与服务、API 路由及校验错误处理、MCP 加载器、Agent 重载和工具注册表。沿用 `MCP_CONFIG_PATH`，无需迁移数据。
- 前端涉及 Vite 代理、请求封装、新增的 `McpSettings.vue` 以及 `SettingsDialog.vue`、`ConversationList.vue` 和 `App.vue` 的事件传递。
- 补充配置服务、接口、并发重载和界面验收，更新 README 的接入步骤和接口说明。
- 保持 `GET /api/tools`、`POST /api/tools/reload` 的响应、工具审批和统计规则不变。本次不增加独立测试连接、配置历史或自动回滚。
