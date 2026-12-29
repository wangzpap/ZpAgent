# ZpAgent 开发指南

ZpAgent 是一个 ReAct 聊天智能体。后端使用 FastAPI、LangChain 和 LangGraph，前端使用 Vue 3 和 Vite。项目同时支持 SSE 聊天、MCP 工具、人工审批和持久化会话。

## 代码入口

- `back/main.py` 创建 FastAPI 应用。路由在 `back/routers/`，请求和响应模型在 `back/entity/`。
- `back/agent/core.py` 编排聊天与审批恢复。`back/agent/graph.py` 构建 Agent，`back/agent/stream.py` 转换流式事件，`back/agent/interrupt.py` 处理人工审批。
- `back/conversation/` 保存会话元数据，`back/checkpoint/` 保存 LangGraph 状态。`back/tools/` 管理工具注册、MCP 加载和调用统计。
- `front/src/App.vue` 持有聊天和会话状态。`front/src/api/index.js` 封装 REST 和 SSE 请求，页面和组件分别在 `front/src/views/` 和 `front/src/components/`。

## 本地开发

后端使用 Python 3.10+，前端使用 Node.js 20+。运行仓库根目录的 OpenSpec 2.5.0 时，使用其声明支持的 Node.js 22.20.0 或更高版本。根目录和 `front/` 的 npm 依赖分别安装。

以下命令从仓库根目录执行。

```bash
# 首次安装后端和前端依赖
python3 -m venv back/venv
back/venv/bin/python -m pip install -r back/requirements.txt
npm --prefix front ci

# 启动前后端并查看状态
./zpagent.sh start
./zpagent.sh status

# 验证后端和前端
(cd back && venv/bin/python -m unittest discover -s tests -v)
npm --prefix front run build
```

首次配置时，若 `back/.env` 不存在，从 `back/.env.example` 复制并填写自己的模型参数。前端默认监听 `5173`，Vite 将 `/api` 代理到后端 `8000`。后端的健康检查路径为 `/api/health`。

## Git 分支命名

开发分支统一使用 `<type>/yyyyMMdd-<name>`。日期取创建分支当天，使用八位数字。`name` 用简短的英文描述改动，使用小写字母和数字，单词之间用连字符连接。

| 改动类型 | 命名格式 | 示例 |
| --- | --- | --- |
| 新功能 | `feature/yyyyMMdd-name` | `feature/20261205-tool-metrics` |
| 缺陷修复 | `fix/yyyyMMdd-name` | `fix/20261205-sse-reconnect` |
| 代码重构 | `refactor/yyyyMMdd-name` | `refactor/20261205-agent-stream` |
| 文档更新 | `docs/yyyyMMdd-name` | `docs/20261205-local-setup` |
| 测试补充 | `test/yyyyMMdd-name` | `test/20261205-approval-resume` |
| 依赖、构建或其他维护 | `chore/yyyyMMdd-name` | `chore/20261205-upgrade-vite` |

## Git 提交信息

提交标题和正文使用简体中文。使用 `feat`、`fix`、`docs` 等类型前缀时，前缀可保留英文，例如 `docs: 补充 Git 提交规范`。

### 标题格式

统一写成 `<type>(<scope>): <subject>`，`scope` 可省略，取模块名（`chat`、`agent`、`tools`、`conversation`、`settings`、`ui`、`deps`）。标题不超过 50 个字符，句末不加句号，`subject` 用动宾短语说明做了什么，不写"更新代码""修复问题"这类无信息量的描述。

`type` 按改动性质选择：`feat` 新功能、`fix` 修复、`refactor` 重构、`perf` 性能、`docs` 文档、`test` 测试、`style` 格式、`build` 依赖与构建、`chore` 杂项、`ci` 集成部署。

### 正文与脚注

小改动不写正文。涉及多处改动或取舍时，空一行写正文说明动机和影响，不重复标题，每行 72 字符内。破坏性变更在 type 后加 `!`，脚注用 `BREAKING CHANGE:` 说明不兼容点；关联 issue 写 `Refs: #12` 或 `Closes: #12`。

```text
fix(tools): 修正审批拒绝时执行次数统计偏多

审批拒绝复用了成功分支的计数逻辑，改为在拒绝分支显式计零次。

Refs: #18
```

一次提交只做一件事，无关的格式化或重命名单独提交。禁止提交 `.env`、数据库、日志和依赖或构建产物。

## 修改时注意

- API 改动沿用现有 Pydantic 模型、`ApiResponse` 和前端请求封装。调整 SSE 时同时检查事件名、载荷和结束行为，覆盖 `/api/chat` 和 `/api/chat/decide`，并核对 `App.vue` 的事件处理。
- 会话元数据与检查点可独立选择 SQLite、内存或 MySQL。修改删除、回退或审批恢复时，检查两层状态是否一致，以及已有会话能否继续读取。
- 工具审批和执行统计涉及同一条调用链。审批拒绝计零次，耗时从执行开始计算。统计始终写入 SQLite。修改时检查普通聊天和审批恢复两条路径。
- 修改模型或摘要配置时，检查 `back/config.py`、`back/services/config_service.py`、示例配置和相应设置表单，覆盖保存后热重载的路径。
- 保持现有 Python 异步接口、Vue Composition API 和 `<script setup>` 写法。沿用已有组件、存储工厂和工具注册接口。
- 后端回归测试可参考 `back/tests/test_tool_metrics.py`，用模拟模型和临时数据库覆盖相关流程。涉及聊天或审批界面时，构建后再按改动范围检查流式显示、审批和恢复。
- 保留本地 `.env` 和运行数据。提交中排除实际密钥、数据库、日志和依赖或构建产物。

## OpenSpec

- 在根目录运行 `npm ci` 安装 CLI，再运行 `npm run openspec -- list` 查看活动变更。
- 涉及已有 OpenSpec 变更时，按 `openspec/changes/` 下对应的规格和任务开展实现，验证后更新任务进度。稳定规格位于 `openspec/specs/`。
- 按 `openspec/config.yaml` 编写产物。正文使用简体中文，OpenSpec 结构标题和 `SHALL`、`MUST` 等关键字保留英文。项目内的工作流技能位于 `.agents/skills/`。
