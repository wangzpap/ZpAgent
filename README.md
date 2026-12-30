# ZpAgent · ReAct 对话智能体

ZpAgent 是一个可在本地运行的通用对话智能体。你可以为每次对话选择内置工具或 MCP 工具，在执行前审批参数，在执行后查看耗时、成功率和错误类型。会话和调用记录默认保存在本地 SQLite 中，模型通过兼容 OpenAI 的 API 调用。

[快速启动](#快速启动) · [内置工具](#内置工具) · [工具调用统计](#工具调用统计) · [配置与存储](#配置与存储) · [项目架构](#项目架构) · [API 接口](#api-接口一览) · [开发与测试](#开发与测试) · [OpenSpec](#openspec-开发流程)

## 快速启动

以下命令适用于 macOS 和 Linux，在仓库根目录执行。准备 Python 3.10+、Node.js 20+ 和 npm。需要使用 OpenSpec 时，选择 Node.js 22.20.0 或更高版本。

### 1. 安装依赖

```bash
cp -n back/.env.example back/.env
python3 -m venv back/venv
back/venv/bin/python -m pip install -r back/requirements.txt
npm --prefix front ci
```

### 2. 配置模型并启动

编辑 `back/.env`，填入模型服务的 `API_KEY`，核对 `BASE_URL` 和 `MODEL_NAME`。要使用工具，请选择支持工具调用的模型。配置项见 [环境变量模板](back/.env.example)。

```bash
./zpagent.sh start
./zpagent.sh status
```

打开[对话页面](http://localhost:5173)。后端默认监听 8000 端口，可访问[健康检查](http://localhost:8000/api/health)和 [Swagger API 文档](http://localhost:8000/docs)。

### 3. 试用工具和审批

1. 在对话框的工具栏选中「日期时间处理」，发送“请用工具计算 2024 年 2 月 28 日加两天是几号”。工具自动执行，预期结果为 `2024-03-01`。
2. 选中「当前时间」（`get_datetime`），发送“请调用工具查询当前时间”。审批面板出现后，选择「同意」并点击「提交决策」。也可以编辑参数或拒绝调用。
3. 打开顶部导航的「工具调用统计」，点击工具名，查看刚才的执行记录。审批被拒绝的调用不会产生执行记录。

![对话页面中的流式回答和工具调用过程](README.assets/image-20260704111526233.png)

<details>
<summary>查看工具选择、人工审批、会话管理和设置截图</summary>

**工具选择与审批**　可按需启用内置工具和 MCP 工具，查看工具说明，并在审批面板逐项处理待执行的调用。

![选择内置工具与 MCP 工具](README.assets/image-20260704113715397.png)
![工具详情](README.assets/image-20260708172159089.png)
![人工审批面板](README.assets/image-20260704111700417.png)

**会话管理**　从会话菜单可重命名、置顶或删除会话。删除一条用户消息也会删除后续消息。选择「回退」还会把原文放回输入框，方便修改后重新发送。

![回退与删除用户消息](README.assets/image-20260720234554243.png)

**设置**　从左下角打开设置面板，修改模型连接或对话压缩参数。保存后，后端重新加载配置，后续请求使用新设置。

![模型配置](README.assets/image-20260801233706250.png)
![对话压缩配置](README.assets/image-20260801233726328.png)

</details>

### 服务管理

```bash
./zpagent.sh stop              # 停止前后端
./zpagent.sh restart           # 重启前后端
./zpagent.sh restart backend   # 仅重启后端
./zpagent.sh status frontend   # 仅检查前端
```

脚本支持 `start`、`stop`、`restart`、`status`，第二个参数可选 `backend`、`frontend` 或 `all`（默认）。启动失败时查看 `log/backend.log` 和 `log/frontend.log`。

<details>
<summary>手动启动与自定义端口</summary>

完成依赖安装与模型配置后，在两个终端中分别从仓库根目录执行以下命令。

```bash
# 终端一
cd back
venv/bin/python main.py
```

```bash
# 终端二
npm --prefix front run dev
```

直接运行 [main.py](back/main.py) 时，后端读取 `HOST` 和 `PORT`。[启动脚本](zpagent.sh) 使用固定地址 `0.0.0.0:8000`。若手动更换后端端口，请同步修改 [Vite 代理](front/vite.config.js) 中的 `/api` 目标地址。

</details>

## 内置工具

在聊天工具栏勾选需要的工具，再发送问题。六个内置工具均在本地执行，无需额外配置工具服务。

| 工具 | 能力 | 试用提示词 | 执行方式 |
| --- | --- | --- | --- |
| 当前时间 `get_datetime` | 查询指定 UTC 偏移下的当前时间 | 请查询当前的北京时间 | 人工审批 |
| Base64编解码 `base64_tool` | 文本与 Base64 互转 | 把 hello 编码为 Base64 | 自动执行 |
| 日期时间处理 `datetime_tool` | 日期加减、日期差、Unix 整秒互转、固定 UTC 偏移换算，默认 +08:00 | 把时间戳 0 转为北京时间 | 自动执行 |
| 数据统计 `statistics_tool` | 数量、总和、最小值、最大值、平均值、中位数、总体标准差 | 计算 3、1、3、1 的平均值和总体标准差 | 自动执行 |
| JSON 处理 `json_tool` | 校验、格式化、压缩，按对象键和从零开始的数组下标提取 | 提取 `{"a":[7]}` 中 a 的第一个元素 | 自动执行 |
| 进制转换 `number_converter` | 二、八、十、十六进制整数互转，输入可带正负号 | 把十六进制整数 `-00ff` 转为二进制 | 自动执行 |

工具参数可通过 [工具列表接口](http://localhost:8000/api/tools) 查询。日期时间处理、数据统计、JSON 处理和进制转换以 JSON 返回，成功时使用 `result`，失败时使用 `error`。扩展工具时可参考[注册方法](#添加内置工具)。

## 工具调用统计

从顶部导航进入[工具调用统计](http://localhost:5173/#tool-metrics)。选择最近 24 小时、7 天或 30 天，按来源筛选内置工具或指定 MCP 服务。排查异常时，可选择「按失败次数」排序，点击工具名查看调用明细。

![工具调用统计页面，显示调用次数、成功率和逐工具耗时](README.assets/tool-metrics-overview.png)

*截图来自独立演示数据库，记录了 8 次内置工具调用，其中 1 次失败。*

### 排查失败调用

明细默认按时间从新到旧展示全部状态，每页最多 25 条。勾选 **只看失败** 后，可以逐条查看失败调用的开始时间、执行耗时和错误类型。已取消、结果待确认的调用不计入失败。

筛选覆盖当前工具和时间范围内的全部记录。即使最近 25 次调用都成功，开启筛选也能直接看到更早的失败记录。开启或关闭筛选都会回到第一页，并保留工具来源和时间范围。

### 采集与计算

普通对话和审批恢复都会注册 LangChain 的 [ToolMetricsCallback](back/tools/metrics.py)。工具开始时向 `tool_runs` 写入一行，结束时按 `run_id` 更新状态与毫秒耗时。汇总时按 MCP 服务器名和工具原名分组，内置工具的服务器名为空。

| 指标 | 计算口径 |
|---|---|
| 调用次数 | 工具每次进入执行流程计一次，审批拒绝计零次 |
| 成功率 | 成功次数 ÷（成功次数 + 失败次数）。取消和结果待确认可在明细中查看 |
| 平均耗时、P95 | 基于有耗时的执行记录，包含 MCP 网络往返，排除人工审批时间。P95 取耗时升序排列后的第 `ceil(0.95 × 样本数)` 项 |

## 配置与存储

[后端配置](back/config.py) 优先读取系统环境变量，其次读取 `back/.env`，最后使用下表中的代码默认值。手动修改文件后重启后端。模型连接和对话压缩也可在页面设置中修改。

### 会话与工具记录

会话记忆分两层存储。两层都可在 `back/.env` 中独立选择 `sqlite`、`memory` 或 `mysql`。

| 存储层 | 内容与用途 | 配置项 |
|---|---|---|
| [会话元数据](back/conversation/) | 会话列表、标题、置顶状态与更新时间 | `CONVERSATION_BACKEND` |
| [LangGraph 检查点](back/checkpoint/) | 按 `thread_id` 保存消息、图执行状态和待审批操作，用于恢复会话 | `CHECKPOINT_BACKEND` |
| [工具调用记录](back/tools/metrics.py) | 每次执行的状态、开始时间、耗时和错误类型 | 始终使用 SQLite |

默认配置将三类数据写入同一个数据库，可用 DBeaver 等 SQLite 客户端打开 `back/data/zpagent.db`。选择 `memory` 的存储层会在进程退出后丢失数据。选择 `mysql` 的存储层共用下表中的 MySQL 连接配置。切换后端时，已有历史数据需要另行迁移。

### 对话压缩

开启 `SUMMARY_ENABLED` 后，[摘要中间件](back/middleware/summarization.py) 在模型调用前检查消息历史。达到 token 阈值时，中间件对早期消息生成摘要，并保留最近的消息。可通过 `SUMMARY_MODEL` 指定摘要模型，留空时复用主模型。

### 环境变量

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `API_KEY` | 调用模型所需的 API 密钥 | — |
| `BASE_URL` | API 基础地址 | `https://api.deepseek.com` |
| `MODEL_NAME` | 模型名称 | `deepseek-v4-flash` |
| `TEMPERATURE` | 生成温度（0~2） | `0.7` |
| `MAX_COMPLETION_TOKENS` | 最大生成 token 数 | `2048` |
| `REQUEST_TIMEOUT` | LLM 请求超时（秒） | `60` |
| `MAX_RETRIES` | LLM 请求重试次数 | `2` |
| `MAX_ITERATIONS` | 用于计算图递归上限（迭代次数 × 2 + 5） | `10` |
| `MCP_CONFIG_PATH` | MCP 服务配置文件，相对 `back/` 解析 | `mcp_servers.json` |
| `SUMMARY_ENABLED` | 是否启用摘要压缩中间件 | `false` |
| `SUMMARY_MODEL` | 摘要专用模型名称（空=复用主模型） | — |
| `SUMMARY_MAX_TOKENS` | 触发摘要的 token 阈值 | `4000` |
| `SUMMARY_MESSAGES_TO_KEEP` | 摘要后保留最近消息条数 | `20` |
| `HOST` | 服务监听地址 | `0.0.0.0` |
| `PORT` | 服务端口 | `8000` |
| `CONVERSATION_BACKEND` | 会话元数据存储后端 | `sqlite` |
| `CHECKPOINT_BACKEND` | 对话状态存储后端 | `sqlite` |
| `SQLITE_PATH` | 本地数据库路径（相对 back 或绝对路径） | `data/zpagent.db` |
| `MYSQL_HOST` | MySQL 主机地址 | `localhost` |
| `MYSQL_PORT` | MySQL 端口 | `3306` |
| `MYSQL_USER` | MySQL 用户名 | `root` |
| `MYSQL_PASSWORD` | MySQL 密码 | — |
| `MYSQL_DATABASE` | MySQL 数据库名 | `zpagent` |

## 项目架构

Vue 3 前端通过 FastAPI 的 SSE 接口接收流式文本和工具事件。后端用 LangChain 的 `create_agent` 构建 ReAct 循环，LangGraph 通过检查点保存执行状态，以便在审批后恢复同一会话。

```mermaid
flowchart TD
    A["发送消息 · POST /api/chat"] --> B["模型生成回答或请求工具"]
    B -->|直接回答| C["流式返回回答并结束"]
    B -->|请求工具| D{"需要审批？"}
    D -->|否| E["执行工具并记录统计"]
    D -->|是| F["暂停并等待 POST /api/chat/decide"]
    F -->|同意或编辑参数| E
    F -->|拒绝或人工回复| G["将决策反馈给模型"]
    E -->|工具结果| B
    G --> B
```

| 从哪里开始读 | 主要职责 |
|---|---|
| [App.vue](front/src/App.vue) · [前端 API](front/src/api/index.js) | 会话状态、页面切换、请求和 SSE 事件处理 |
| [应用入口](back/main.py) · [接口路由](back/routers/api.py) | 管理应用生命周期，接收聊天、审批和配置请求 |
| [Agent 编排](back/agent/core.py) · [图构建](back/agent/graph.py) · [流式事件](back/agent/stream.py) | 按请求选择工具、装配中间件、执行或恢复对话 |
| [内置工具](back/tools/builtin/) · [统一注册入口](back/tools/builtin_tools.py) | 按功能组织内置工具并集中导出 |
| [工具注册表](back/tools/registry.py) · [MCP 加载器](back/tools/mcp_loader.py) | 维护工具来源、名称和审批策略 |
| [调用统计](back/tools/metrics.py) · [统计接口](back/routers/tool_metrics_api.py) · [统计页面](front/src/views/ToolMetrics.vue) | 采集工具事件、查询 SQLite、展示汇总和明细 |

依赖版本见 [Python 依赖](back/requirements.txt) 和 [前端依赖](front/package.json)。

### 项目目录结构

```text
ZpAgent/
├── back/                       # FastAPI 后端
│   ├── main.py                 # 应用入口
│   ├── config.py               # 环境变量与配置
│   ├── agent/                  # ReAct 编排、SSE 事件与审批恢复
│   ├── routers/                # API 路由
│   ├── entity/                 # 请求与响应模型
│   ├── conversation/           # 会话元数据存储
│   ├── checkpoint/             # LangGraph 状态存储
│   ├── tools/
│   │   ├── builtin/            # 按功能划分的内置工具
│   │   │   ├── datetime_tools.py
│   │   │   ├── encoding_tools.py
│   │   │   ├── json_tools.py
│   │   │   └── math_tools.py
│   │   ├── builtin_tools.py    # 内置工具统一导出
│   │   ├── registry.py         # 工具注册与审批策略
│   │   ├── mcp_loader.py       # MCP 工具加载
│   │   └── metrics.py          # 调用统计
│   └── tests/                  # 后端回归测试
├── front/                      # Vue 3 + Vite 前端
│   └── src/
│       ├── App.vue             # 聊天与会话状态
│       ├── api/                # REST 和 SSE 请求封装
│       ├── components/         # 聊天、审批和设置组件
│       └── views/              # 聊天和工具统计页面
├── openspec/
│   ├── specs/                  # 主规格
│   └── changes/                # 活动变更及 archive/ 归档
└── zpagent.sh                  # 本地服务启停与状态检查
```

## API 接口一览

### 流式对话

```bash
curl -N http://localhost:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"message":"请调用工具将 hello 编码为 Base64","selected_tools":["base64_tool"]}'
```

首次请求省略 `conversation_id` 即可创建会话。后续请求传入 `start` 事件返回的会话 ID 可继续对话。收到 `approval_required` 后，通过 `/api/chat/decide` 提交决策并继续接收 SSE 事件。

### 路由速查

聊天和审批通过 SSE 返回事件。其他接口使用 [ApiResponse](back/entity/common/api_response.py)，其中 `code` 为 0 表示成功，`data` 为业务数据。下面是健康检查的响应示例。

```json
{"code":0,"msg":"ok","data":{"status":"ok","service":"ZpAgent","version":"1.0.0"},"extra":null}
```

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/health` | 服务状态和版本 |
| `POST` | `/api/chat` | 聊天（SSE 流式输出） |
| `POST` | `/api/chat/decide` | HITL 审批决策（批准/拒绝/编辑/自行回复） |
| `GET` | `/api/messages/{conversation_id}` | 获取会话消息历史 |
| `GET` | `/api/conversations` | 获取所有会话列表 |
| `GET` | `/api/conversations/{conversation_id}` | 获取会话详情 |
| `POST` | `/api/conversations/{conversation_id}/rename` | 重命名会话 |
| `POST` | `/api/conversations/{conversation_id}/pin` | 置顶会话（排到列表最前面） |
| `POST` | `/api/conversations/{conversation_id}/unpin` | 取消置顶会话 |
| `POST` | `/api/conversations/{conversation_id}/delete` | 删除会话 |
| `POST` | `/api/conversations/{conversation_id}/messages/clear` | 清空会话消息 |
| `POST` | `/api/conversations/{conversation_id}/messages/batch-delete` | 批量删除消息（级联删除最早匹配消息及其后所有消息） |
| `GET` | `/api/tools` | 获取可用工具列表（含 tool_type、server_name） |
| `POST` | `/api/tools/reload` | 热重载 MCP 工具 |
| `GET` | `/api/config/mcp` | 本机读取脱敏配置和各服务的已加载工具数 |
| `POST` | `/api/config/mcp` | 本机保存整份服务配置，返回逐台加载结果 |
| `GET` | `/api/tool-metrics` | 按时间范围查询逐工具汇总（`hours`） |
| `GET` | `/api/tool-metrics/runs` | 分页查询指定工具的调用明细（`name`、`server`、`hours`、`offset`、`failed_only`） |
| `GET` | `/api/config/llm` | 获取当前 LLM 配置（密钥脱敏） |
| `POST` | `/api/config/llm` | 保存 LLM 配置到 .env（热重载立即生效） |
| `GET` | `/api/config/middleware` | 获取当前中间件配置（摘要压缩等） |
| `POST` | `/api/config/middleware` | 保存中间件配置到 .env（热重载立即生效） |

### 查询失败调用

以下请求查询内置工具 `base64_tool` 最近 24 小时的失败记录。

```bash
curl 'http://localhost:8000/api/tool-metrics/runs?name=base64_tool&hours=24&failed_only=true&offset=0'
```

- `name` 为工具原名。查询 MCP 工具时还需传入 `server` 指定服务名。
- `failed_only` 默认为 `false`，返回全部状态。设为 `true` 时仅返回 `status=failed` 的记录。
- `data.items` 每页最多 25 条。若 `data.has_more` 为 `true`，将 `offset` 增加 25 即可读取下一页。切换筛选时将 `offset` 重置为 0。

## 开发与测试

### 接入 MCP 工具

在本机打开 [ZpAgent](http://localhost:5173)，进入「系统设置 → MCP 服务」。用表单添加服务，或切换到 JSON 编辑完整的 `mcpServers`。保存后面板会列出每台服务的工具数或失败原因。加载失败的配置也会保存，可修改后重试。工具选择器自动更新。

| 连接方式 | 配置要点 |
| --- | --- |
| `stdio` | 填写命令，每行一个参数，可设置 `env`。**保存时发现工具就会启动本机进程**，只使用可信命令。聊天中调用 MCP 工具仍默认需要人工审批。 |
| `sse`、`streamable_http` | 填写 HTTP 或 HTTPS 地址，按需设置 `headers` |
| `websocket` | 填写 WS 或 WSS 地址，不支持 `headers` |

`env` 和 `headers` 的值回显为 `******`。同一服务的同一凭据键留空或保留掩码可沿用原值，删除键会移除凭据，服务改名后需重新填写。URL、命令参数和扩展字段不会脱敏。**磁盘配置为明文**，默认的 `back/mcp_servers.json` 已纳入 Git。使用真实凭据前，建议在 `back/.env` 将 `MCP_CONFIG_PATH` 指向仓库外的私有文件并重启后端。

配置接口只接受可信本机来源，无需令牌，仍可配置远程服务。Vite 和后端都检查回环连接、Host 和来源，默认使用本机 5173 和 8000 端口。升级时先重启 Vite 再启动新后端。自建代理请勿向外转发这两个接口。本机命令行可显式带上可信来源读取配置。

```bash
curl -H 'Origin: http://localhost:5173' http://localhost:8000/api/config/mcp
```

GET 返回 `data.mcpServers` 和 `extra.tool_counts`。POST 使用同一来源和 `Content-Type: application/json`，仅提交完整的 `data` 对象，提交空的 `mcpServers` 会移除所有服务。业务码 `code=0` 表示写入成功，`extra.applied=true` 时查看 `extra.servers` 中的 `server_name`、`status`、`tool_count` 和 `error`。若为 `false`，旧工具仍可用，可手动刷新。访问受限返回 403，文件损坏返回 409，校验失败返回 422 和 `data.errors`，文件读写失败返回 500。以上均为响应体中的业务码。

也可参考 [MCP 配置模板](back/mcp_servers.example.json) 手工编辑文件，保存后通过工具选择器的刷新按钮或以下命令重新加载。

```bash
curl -X POST http://localhost:8000/api/tools/reload
curl http://localhost:8000/api/tools
```

### 添加内置工具

在 [builtin/](back/tools/builtin/) 下按功能划分模块，定义带类型注解和说明的工具。以下示例用于统计文本长度。

```python
from langchain.tools import tool

@tool
def count_characters(text: str) -> int:
    """统计输入文本的字符数，包含空格。"""
    return len(text)
```

例如将上面的函数写入 `back/tools/builtin/text_tools.py`，在 [builtin_tools.py](back/tools/builtin_tools.py) 中用 `from .builtin.text_tools import count_characters` 导入，并加入 `BUILTIN_TOOLS` 列表。在 [工具注册表](back/tools/registry.py) 的 `register_builtin_tools` 中可配置中文显示名和审批策略。重启后端并刷新页面，在工具栏检查新增工具。

### 扩展会话存储

在 [conversation](back/conversation/) 或 [checkpoint](back/checkpoint/) 下实现对应的存储接口，在该目录的 `__init__.py` 工厂函数中注册，并在 [config.py](back/config.py) 中声明所需配置。

### 回归验证

在仓库根目录运行后端测试、前端测试和生产构建。

```bash
(cd back && venv/bin/python -m unittest discover -s tests -v)
node --test front/tests/*.test.js
npm --prefix front run build
```

[内置工具测试](back/tests/test_builtin_tools.py) 覆盖工具参数、正常与异常响应及工具列表接口。[工具统计测试](back/tests/test_tool_metrics.py) 使用临时 SQLite 数据库和模拟模型，覆盖并行调用、审批恢复、MCP 异常及失败记录分页。

## OpenSpec 开发流程

项目使用 [OpenSpec 配置](openspec/config.yaml) 中的 `spec-driven` 流程。以「只看失败」为例，[工具调用明细规格](openspec/specs/tool-run-history/spec.md) 描述当前行为和验收场景，[变更归档](openspec/changes/archive/2026-12-29-filter-failed-tool-runs/) 保留提案、技术设计、规格增量和任务清单。

### 安装与检查

仓库根目录的 `npm ci` 安装 OpenSpec CLI 2.5.0，前端依赖由 `npm --prefix front ci` 单独安装。仅运行应用时可跳过以下命令。

```bash
npm ci
npm run openspec -- list                 # 查看进行中的变更
npm run openspec -- list --specs         # 查看已同步的规格
npm run openspec -- validate --specs --strict
```

### 在 Codex 中开发新功能

在对话中依次使用[项目技能](.agents/skills/)，将 `<变更名>` 替换为同一个小写英文短横线名称。每一步都可以补充具体要求。

| 阶段 | 在 Codex 中输入 |
|---|---|
| 提出需求 | `$openspec-propose 创建变更 <变更名>。需求为 <功能描述>，验收条件为 <预期行为>，先生成规格与任务清单，等我确认后再开发。` |
| 实现与验证 | `$openspec-apply-change 实现 <变更名>，按 tasks.md 完成开发并运行相关测试。` |
| 同步与归档 | `$openspec-archive-change 归档 <变更名>，同步规格。` |

审阅提案时，重点检查 `openspec/changes/<变更名>/specs/` 中的验收场景。比如「只看失败」要求能找到后续页的失败记录，因此[技术设计](openspec/changes/archive/2026-12-29-filter-failed-tool-runs/design.md)将筛选放在数据库分页之前。[回归测试](back/tests/test_tool_metrics.py) 用连续 25 条成功记录和更早的 26 条失败记录验证了这一点。

开发分支按 `<type>/yyyyMMdd-<name>` 命名，Git 提交标题和正文使用简体中文，详见[开发指南](AGENTS.md)。

## 许可证

[MIT](LICENSE)
