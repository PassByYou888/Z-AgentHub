# 多语言客户端接入

Z-AgentHub 是 LingoFuse 服务端，不是客户端集合。PasAgent、CppAgent、CsharpAgent、TsAgent、GoAgent、RustAgent、JavaAgent、PythonAgent、RubyAgent、DartAgent、NimAgent、ElixirAgent、JuliaAgent、ZigAgent、KotlinAgent、RAgent 等多语言客户端作为独立项目维护，通过相同协议连接同一个 Z-AgentHub 实例。

## 官方客户端仓库

- Pascal v1：[LingoFuse-pasAgent](https://github.com/PassByYou888/LingoFuse-pasAgent)
- Pascal v3：[LingoFuse-pasAgent-v3](https://github.com/PassByYou888/LingoFuse-pasAgent-v3)
- C++：[LingoFuse-cppAgent](https://github.com/PassByYou888/LingoFuse-cppAgent)
- C# / .NET：[LingoFuse-csharpAgent](https://github.com/PassByYou888/LingoFuse-csharpAgent)
- TypeScript：[LingoFuse-tsAgent](https://github.com/PassByYou888/LingoFuse-tsAgent)
- Go：[LingoFuse-goAgent](https://github.com/PassByYou888/LingoFuse-goAgent)
- Rust：[LingoFuse-rustAgent](https://github.com/PassByYou888/LingoFuse-rustAgent)
- Java：[LingoFuse-javaAgent](https://github.com/PassByYou888/LingoFuse-javaAgent)
- Python：[LingoFuse-pythonAgent](https://github.com/PassByYou888/LingoFuse-pythonAgent)
- Ruby：[LingoFuse-rubyAgent](https://github.com/PassByYou888/LingoFuse-rubyAgent)
- Dart：[LingoFuse-dartAgent](https://github.com/PassByYou888/LingoFuse-dartAgent)
- Nim：[LingoFuse-nimAgent](https://github.com/PassByYou888/LingoFuse-nimAgent)
- Elixir：[LingoFuse-elixirAgent](https://github.com/PassByYou888/LingoFuse-elixirAgent)
- Julia：[LingoFuse-juliaAgent](https://github.com/PassByYou888/LingoFuse-juliaAgent)
- Zig：[LingoFuse-zigAgent](https://github.com/PassByYou888/LingoFuse-zigAgent)
- Kotlin：[LingoFuse-kotlinAgent](https://github.com/PassByYou888/LingoFuse-kotlinAgent)
- R：[LingoFuse-rAgent](https://github.com/PassByYou888/LingoFuse-rAgent)

以上客户端都不再自建 Python LLM/Agent 服务，只通过统一的 `ipc:z_agenthub` / `ZAgentHub` LingoFuse JSON 契约接入；任一语言创建的会话与任务可被其他语言客户端共享。

## 接入拓扑

```mermaid
flowchart TB
    subgraph REPOS["独立客户端仓库"]
        PA["PasAgent"]
        CPP["CppAgent"]
        CS["CsharpAgent"]
        TS["TsAgent"]
        GO["GoAgent"]
        RU["RustAgent"]
        JA["JavaAgent"]
        PY["PythonAgent"]
        RB["RubyAgent"]
        DA["DartAgent"]
        NA["NimAgent"]
        EX["ElixirAgent"]
        JU["JuliaAgent"]
        ZI["ZigAgent"]
        KO["KotlinAgent"]
        RA["RAgent"]
    end
    subgraph BIND["客户端 LingoFuse 绑定"]
        P1["Pascal 绑定"]
        P2["C++ 绑定"]
        P3["C# 绑定"]
        P4["TypeScript 绑定"]
        P5["Go 绑定"]
        P6["Rust 绑定"]
        P7["Java 绑定"]
        P8["Python 绑定"]
        P9["Ruby 绑定"]
        P10["Dart 绑定"]
        P11["Nim 绑定"]
        P12["Elixir 绑定"]
        P13["Julia 绑定"]
        P14["Zig 绑定"]
        P15["Kotlin 绑定"]
        P16["R 绑定"]
    end
    subgraph SERVER["Z-AgentHub 服务端"]
        EP["ipc:z_agenthub"]
        APP["ZAgentHub"]
        HUB["HubRuntime"]
    end
    PA --> P1 --> EP
    CPP --> P2 --> EP
    CS --> P3 --> EP
    TS --> P4 --> EP
    GO --> P5 --> EP
    RU --> P6 --> EP
    JA --> P7 --> EP
    PY --> P8 --> EP
    RB --> P9 --> EP
    DA --> P10 --> EP
    NA --> P11 --> EP
    EX --> P12 --> EP
    JU --> P13 --> EP
    ZI --> P14 --> EP
    KO --> P15 --> EP
    RA --> P16 --> EP
    EP --> APP --> HUB
```

## 客户端职责

- 负责界面、交互、本地工具封装与语言侧的多模态消息组装。
- 负责加载 LingoFuse 客户端绑定，按应用名 `ZAgentHub` 调用 JSON API。
- 负责把用户输入转换为服务端约定字段，展示任务事件与最终结果。
- 负责自身平台的构建、发布、版本管理与许可证声明。
- 不复制 Z-AgentHub 的 Python 运行时，不依赖 Python 解释器。

## 服务端职责

- 负责智能体主循环、Provider 网关、多模态转换、会话、编排与审计。
- 负责稳定 JSON call 契约与统一错误信封。
- 负责鉴权、租户、策略、工作区访问与事件队列。
- 负责兼容矩阵与能力清单，供客户端在启动时探测。

## MCP 工具提供者路径（26 语言）

除原生 LingoFuse JSON call 客户端外，Z-AgentHub 还可接入由 LingoFuse-Tools `pascal_c_to_mcp` 生成的 MCP 工具提供者：

1. 准备 Pascal 单元或 C 头文件声明，选择目标语言输出扩展名。
2. 运行 `code_decl_to_mcp` 生成该语言的 MCP 工具提供者与 README。
3. 启动提供者并连接 Beacon `ipc:agent`，注册工具。
4. Z-AgentHub 通过 `ipc:agent` 发现并调用这些工具。

当前 GitHub 线上 `pascal_c_to_mcp` 覆盖 26 种目标语言；26/26 通过生成冒烟，22 种新增语言通过各自语法或编译检查，运行期端到端仅实测 Node.js 生成的 provider。生成器源码与完整语言表在独立仓库 LingoFuse-Tools 维护，本仓库只声明接入元数据。

## 连接时序

```mermaid
sequenceDiagram
    participant C as 多语言客户端
    participant LF as LingoFuse IPC
    participant S as Z-AgentHub
    C->>LF: AppTarget("ZAgentHub")
    C->>S: service_info
    S-->>C: 版本、API 列表、鉴权状态
    C->>S: health
    S-->>C: 运行时健康状态
    C->>S: create_session
    S-->>C: session_id
    C->>S: chat(message, session_id)
    S-->>C: task_id
    loop 事件轮询
        C->>S: task_events(task_id, after)
        S-->>C: events, closed
    end
    C->>S: get_session(session_id)
    S-->>C: 消息历史与摘要
```

## 最小接入步骤

1. 启动 Z-AgentHub 的 LingoFuse 服务端并确认 `--once` 自检成功。
2. 在客户端项目中引入 LingoFuse 绑定与运行库。
3. 连接应用名 `ZAgentHub` 的 IPC 端点，先调用 `service_info` 与 `health`。
4. 调用 `manifest` 读取版本、接口和兼容矩阵，检查客户端所需能力。
5. 创建会话并用 `chat` 发送消息，或用 `submit_task` 提交独立任务。
6. 通过 `task_events` 轮询任务事件，任务结束后用 `get_session` 读取历史。
7. 对错误信封做统一处理：`ok` 为假时读取 `status` 与 `error`。

## 关键调用示例

以下为 JSON 载荷示意，具体调用语法由各语言 LingoFuse 绑定提供。

```json
{"title": "desktop-chat", "agent": "default", "token": ""}
```

```json
{"prompt": "分析当前项目并给出摘要", "agent": "default", "name": "desktop-task", "token": ""}
```

```json
{"task_id": "task-xxx", "after": 12, "token": ""}
```

```json
{"session_id": "session-xxx", "token": ""}
```

## 角色与权限

| 角色 | 查看状态 | 会话读写 | 提交任务 | 管理配置 |
| --- | --- | --- | --- | --- |
| viewer | 允许 | 只读 | 否 | 否 |
| operator | 允许 | 允许 | 允许 | 否 |
| admin | 允许 | 允许 | 允许 | 允许 |

- 未启用鉴权时，所有请求落到匿名管理员身份，仅适合本机调试。
- 启用鉴权时，客户端在每个请求 payload 中携带 `token`。
- 客户端不得在日志中打印完整 token，应使用脱敏显示。

## 事件轮询建议

- 首次调用 `task_events` 时 `after` 设为 `0`。
- 后续使用上一条事件的 `seq` 作为 `after`，避免重复处理。
- `closed` 为真表示任务事件流已关闭，可停止轮询。
- 轮询间隔建议 100 至 500 毫秒，并设置总超时与取消逻辑。
- 任务取消后仍可查询最终状态与已有事件。

## 错误处理约定

| 场景 | 信封状态 | 客户端动作 |
| --- | --- | --- |
| 参数缺失 | 400 | 修正请求，不重试 |
| 鉴权失败 | 401/403 | 提示登录或检查 token |
| 资源不存在 | 404 | 清理本地会话或任务引用 |
| 服务内部错误 | 500 | 记录日志，有限重试 |
| 服务未启动 | 连接错误 | 提示启动 LF 服务端 |

## 兼容与版本策略

- 服务端版本通过 `service_info` 与 `manifest` 返回，客户端应在启动时校验。
- API 名称保持稳定；新增字段向后兼容，客户端忽略未知字段。
- 需要删除或改变语义的接口必须提升主版本并提供迁移说明。
- 不同语言客户端独立发版，不要求同步升级；以协议兼容矩阵为准。
- 语言客户端不得依赖服务端内部文件结构或私有函数。

## 客户端验收清单

- `service_info`、`health`、`manifest` 均可正常返回。
- 会话创建、提交任务、轮询事件、读取历史形成闭环。
- 错误信封可正确展示，不会崩溃或卡死。
- 图片消息可按服务端约定字段传递，文本模式不受影响。
- 断线重连后可重新查询任务与会话状态。
- 客户端仓库包含自身构建说明、许可证与风险声明。