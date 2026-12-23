# Z-AgentHub 架构设计

Z-AgentHub 是成熟的 Python 智能体应用中枢与 LingoFuse 服务端。本文说明核心分层、智能体主循环、Provider 网关、任务编排、会话事件、存储布局与后续扩展边界。

## 设计目标

- **应用中枢优先**：把模型、工具、会话、编排、鉴权、评测和协议出口统一在一个运行时内。
- **协议稳定、语言解耦**：LingoFuse 服务端只暴露稳定 JSON call 契约，Pascal、C++、C# 等客户端独立演进。
- **默认离线可运行**：核心运行时零第三方 Python 依赖；真实模型与工具按配置接入。
- **可观测与可恢复**：检查点、任务持久化、追踪、审计与质量门贯穿执行链路。
- **扩展留白**：Provider、工具、MCP 服务、子智能体、工作流和语言绑定均可增量扩展。

## 分层架构

```mermaid
flowchart TB
    subgraph EDGE["接入层"]
        CLI["z_agenthub.py CLI / TUI"]
        HTTP["hub_server.py HTTP / Web"]
        LF["hub_lf_server.py"]
        RELAY["relay_server.py"]
        MCP["hub_mcp_server.py"]
    end
    subgraph CORE["中枢核心"]
        RT["hub_runtime.py"]
        CTX["hub_context.py"]
        POL["hub_policy.py"]
        AUTH["hub_auth.py"]
        EV["hub_events.py"]
    end
    subgraph AGENT["智能体与编排"]
        LA["local_agent.py"]
        TOOLS["agent_tools.py"]
        ORCH["hub_orchestrator.py"]
        SESS["hub_sessions.py"]
        TRIG["hub_triggers.py"]
        CHK["hub_checkpoint.py"]
    end
    subgraph MODEL["模型与工具"]
        PROV["providers.py"]
        GW["relay_gateway.py"]
        LANG["language_middleware.py"]
    end
    subgraph OPS["运营与治理"]
        EVAL["hub_eval.py"]
        SEC["hub_secrets.py"]
        EXEC["hub_execution.py"]
    end
    EDGE --> CORE
    CORE --> AGENT
    AGENT --> MODEL
    CORE --> OPS
```

## 模块职责

| 模块 | 职责 | 关键点 |
| --- | --- | --- |
| `z_agenthub.py` | CLI、交互模式、工作流与任务入口 | 支持检查、清单、回放 |
| `hub_runtime.py` | 中枢运行时装配 | 注册表、策略、编排、会话 |
| `local_agent.py` | 智能体主循环 | 工具调用、记忆、计划、图片 |
| `agent_tools.py` | 内置工具与工作区工具 | 文件、命令与策略检查 |
| `providers.py` | 多 Provider 适配 | 本地、DeepSeek、OpenAI 兼容 |
| `relay_server.py` | OpenAI 兼容中转站 | 路由、流式、统计、工具 |
| `relay_gateway.py` | 模型网关韧性 | 重试、回退、限流、令牌 |
| `hub_lf_server.py` | LingoFuse 原生服务端 | 稳定 API 面与错误信封 |
| `hub_contracts.py` | 稳定契约与能力清单 | 26 语言 MCP provider 生成器元数据 |
| `hub_orchestrator.py` | DAG 编排与子智能体 | 并行节点、取消、恢复 |
| `hub_sessions.py` | 多轮会话持久化 | 消息历史、清空、重命名 |
| `hub_server.py` | HTTP API、SSE、Web 控制台 | 鉴权、租户、MCP HTTP |
| `hub_mcp_server.py` | MCP 工具、资源与提示 | stdio 与 HTTP 传输 |
| `hub_eval.py` | 评测、追踪、报告与质量门 | 基准比较、回归门禁 |

## 智能体主循环

```mermaid
flowchart TB
    START["接收任务与上下文"] --> LOAD["加载规则、记忆、计划与检查点"]
    LOAD --> LOOP["模型决策"]
    LOOP --> HAS{"是否调用工具"}
    HAS -->|"是"| CHECK["权限、审批与策略检查"]
    CHECK --> RUN["执行工具"]
    RUN --> OBS["记录观察与审计"]
    OBS --> LIMIT{"达到步数或终止条件"}
    LIMIT -->|"否"| LOOP
    LIMIT -->|"是"| END["保存检查点并输出结果"]
    HAS -->|"否"| END
```

- 主循环支持文本与图片消息；图片路径经工具或请求上下文转换为多模态输入。
- 工具执行前经过权限模式、命令白名单、工作区边界与审批规则检查。
- 记忆、计划、审计与检查点分别持久化，便于恢复与追踪。

## Provider、网关与多模态

```mermaid
flowchart LR
    REQ["统一请求"] --> CAP["能力探测"]
    CAP --> MSG{"消息形态"}
    MSG -->|"纯文本"| T["文本消息"]
    MSG -->|"含图片"| M["多模态消息"]
    T --> GW["relay_gateway"]
    M --> GW
    GW --> LOCAL["本地模型"]
    GW --> DS["DeepSeek"]
    GW --> OAI["OpenAI 兼容"]
    GW --> FB["回退与限流统计"]
```

- `providers.py` 统一不同服务商的请求、响应、流式与结构化输出格式。
- `relay_gateway.py` 负责重试、回退顺序、限流与令牌统计。
- 视觉能力由 Provider 能力声明决定；图片支持 URL 与 Base64。
- `relay_server.py` 提供独立的 OpenAI 兼容入口，便于现有客户端接入。

## 编排、子智能体与触发器

```mermaid
flowchart LR
    TRIG["定时、事件或手工触发"] --> PLAN["工作流定义"]
    PLAN --> DAG["DAG 调度"]
    DAG --> NODE["节点或子智能体"]
    NODE --> EVT["任务事件"]
    EVT --> STORE["任务存储与审计"]
    STORE --> METRIC["指标、追踪与质量门"]
```

- 工作流由节点组成，支持顺序、并行、条件与变量传递。
- 子智能体拥有独立上下文与提示，可由默认 Agent 发起或由工作流调度。
- 触发器支持定时与事件触发，任务可取消、恢复并读取事件。
- 编排审计、任务存储和追踪记录位于配置工作区内。

## 会话与实时事件

```mermaid
sequenceDiagram
    participant C as 客户端
    participant H as HTTP 或 LF 服务
    participant O as 编排器
    participant S as 会话存储
    participant E as 事件队列
    C->>H: 创建会话
    H->>S: 保存会话元数据
    C->>H: 发送消息
    H->>O: submit_chat
    O->>E: 发布增量事件
    O->>S: 写入消息历史
    H-->>C: 任务 ID
    C->>H: 订阅 SSE 或轮询 task_events
    H-->>C: 事件与最终状态
    C->>H: 读取会话消息
    H-->>C: 多轮历史
```

- HTTP 提供 `/api/tasks/{task_id}/events` 的 SSE 事件流。
- LingoFuse 服务端提供 `task_events` 轮询接口。
- 会话持久化位于配置的会话目录，支持列表、创建、读取、重命名、清空与删除。

## 存储与工作区

| 存储项 | 默认位置 | 说明 |
| --- | --- | --- |
| 记忆 | `.z_agenthub/memory.jsonl` | 长期记忆条目 |
| 计划 | `.z_agenthub/plan.json` | 计划状态 |
| 审计 | `.z_agenthub/audit.jsonl` | 工具与策略审计 |
| 检查点 | `.z_agenthub/checkpoints` | 文件状态回滚点 |
| 任务 | `.z_agenthub/tasks` | 编排任务状态 |
| 会话 | `.z_agenthub/sessions` | 多轮消息历史 |
| 触发器 | `.z_agenthub/triggers.json` | 触发器状态 |
| 追踪 | `.z_agenthub/traces.jsonl` | 结构化执行追踪 |
| 报告 | `.z_agenthub/reports` | 评测与质量门报告 |

上述路径均相对于配置工作区，可在 `z_agenthub.json` 中覆盖。

## 协议出口对比

| 出口 | 适用场景 | 鉴权 | 事件方式 |
| --- | --- | --- | --- |
| CLI / TUI | 本机调试与自动化 | 本机权限 | 终端输出 |
| HTTP API | Web 控制台与业务集成 | Bearer Token | SSE 或轮询 |
| OpenAI 兼容中转 | 现有 OpenAI 客户端 | Provider 配置 | 流式响应 |
| MCP Server | 智能体工具与资源 | Bearer Token | MCP 协议 |
| LingoFuse IPC | Pascal、C++、C# 客户端 | 可选 Token | `task_events` 轮询 |

## 扩展边界

- **新增 Provider**：实现统一请求、响应、能力声明与流式适配，不改智能体主循环。
- **新增工具或 MCP**：注册到中枢工具表，遵循策略与权限检查。
- **新增工作流或子智能体**：用配置声明，不侵入核心调度代码。
- **新增语言客户端**：坚持 LingoFuse JSON call 契约，客户端独立仓库维护。
- **接入 MCP 工具提供者**：使用 LingoFuse-Tools `pascal_c_to_mcp` 生成 26 种目标语言之一的 provider，经 Beacon `ipc:agent` 注册；语言上限由生成器覆盖决定，无需修改中枢核心。
- **新增协议出口**：复用 `HubServerApp.dispatch_api` 或 `HubRuntime`，保持统一错误信封。

## 非目标与限制

- 本仓库不包含 Pascal、C++、C# 客户端工程，也不包含 `zCore` 语言实现。
- 不携带模型权重与 API Key，不承诺特定模型效果。
- 26 语言覆盖是 MCP 工具提供者生成层的声明；运行期端到端仅实测 Node.js，其余新增语言只到语法或编译检查。
- 视觉与工具能力依赖具体 Provider 和运行时环境。
- 生产安全依赖部署方启用鉴权、TLS、最小权限与外部审查。