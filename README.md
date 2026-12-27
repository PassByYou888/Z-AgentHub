![Z-AgentHub](assets/z-agenthub-banner-v111.svg)

![Z-AgentHub 主视觉](assets/branding/z-agenthub-hero-1600x900.png)

# Z-AgentHub

> **Z 系开源项目导航**：本项目属于 Z 系开源生态。项目入口 [github.com/PassByYou888/Z-AgentHub](https://github.com/PassByYou888/Z-AgentHub) · 能力与下载总览 [zpascal.net](https://zpascal.net/) · 桌面工作台 [Z-Studio](https://zpascal.net/zstudio.html) · 开源主页 [GitHub @PassByYou888](https://github.com/PassByYou888) · 问题反馈 [Issues](https://github.com/PassByYou888/Z-AgentHub/issues)


**Z 智能体应用中枢（LingoFuse Agent Server & Python Agent Hub）**

一个已经完成九阶段建设、可直接运行的成熟 Python 智能体运行时：内置完整智能体主循环、多模型 Provider 与中转站、图像多模态、多轮会话、任务编排、多智能体协作、MCP Server、鉴权与审计、评测与运营能力，同时原生提供 LingoFuse 服务端接口，供 Pascal、C++、C#、TypeScript、Go、Rust、Java、Python、Ruby、Dart、Nim、Elixir、Julia、Zig、Kotlin、R 等官方 Agent 客户端统一接入；并提供 Lazarus + FPC 原生桌面控制台，一键完成部署、启停、状态日志、实时对话与配置编辑。**工具接入语言侧，经 LingoFuse-Tools 的 `pascal_c_to_mcp` 已覆盖 26 种目标语言的 MCP 工具提供者生成**：Pascal、Python、C++、C#、Rust、Node.js、TypeScript、Go、Java、Kotlin、Ruby、Dart、Swift、Zig、Nim、VB.NET、Elixir、Erlang、Julia、R、Fortran、Lean 4、Gleam、MoonBit、V、Odin。内置 **RAG 信息支持子系统**：Word / PDF / HTML 等文档经微软开源 MarkItDown 转成 Markdown 后切块入库，以 BM25 + 向量混合检索为模型提供带编号出处的资料。

![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB)
![Version 1.1.3](https://img.shields.io/badge/version-1.1.3-0b6bcb)
![Tests 252/252](https://img.shields.io/badge/tests-252%2F252-2e7d32)
![License MIT](https://img.shields.io/badge/license-MIT-yellow)
![MCP Languages 26](https://img.shields.io/badge/MCP%20languages-26-0b6bcb)

> **26 种 MCP 目标语言一屏可见**：Pascal、Python、C++、C#、Rust、Node.js、TypeScript、Go、Java、Kotlin、Ruby、Dart、Swift、Zig、Nim、VB.NET、Elixir、Erlang、Julia、R、Fortran、Lean 4、Gleam、MoonBit、V、Odin。

![Z-AgentHub 26 语言 MCP 工具提供者覆盖](assets/z-agenthub-languages-v111.svg)

> **成熟度声明**：Z-AgentHub 不是概念 Demo，也不是单轮聊天壳。它把智能体应用从“调用模型”推进到“可承载多端业务的运行时”：九个建设阶段全部落地，核心路径有契约、集成与 LingoFuse 原生 IPC 测试覆盖，默认配置无外部 Python 依赖即可运行。

## 为什么说它是成熟智能体

- **完整主循环**：模型决策、工具调用、观察回流、步数上限、终止条件、错误恢复和检查点形成闭环。
- **多模态原生接入**：文本、图片 URL、Base64 图片可进入本地 Agent 与统一 Provider，兼容视觉模型。
- **统一模型接入**：本地 LM Studio、DeepSeek、OpenAI 以及任意 OpenAI 兼容服务走同一套 Provider 层。
- **完整应用中枢**：会话持久化、任务编排、子智能体、工作流 DAG、触发器、评测、审计、指标与 HTTP/TUI 控制台齐备。
- **双协议出口**：对外同时提供 HTTP/OpenAI 兼容 API 与 MCP Server，并新增原生 LingoFuse IPC 服务端。
- **可验证工程**：199 项测试全部通过，其中 33 项覆盖 RAG 子系统、45 项覆盖 llama.cpp 运行时，包含真实 LingoFuse 原生 IPC 往返测试，不依赖演示型假数据。

![Z-AgentHub 成熟度总览](assets/z-agenthub-maturity-v111.svg)

### 能力矩阵

| 能力域 | 核心能力 | 主要模块 | 状态 |
| --- | --- | --- | --- |
| 智能体核心 | 工具循环、记忆、计划、检查点 | `local_agent.py` | 已落地 |
| 多模型 Provider | 本地模型、DeepSeek、OpenAI 兼容 | `providers.py` | 已落地 |
| 中转站 | 统一入口、路由、重试、统计 | `relay_server.py` | 已落地 |
| 多模态 | 文本、图片 URL、Base64 图片 | `providers.py` | 已落地 |
| RAG 信息支持 | MarkItDown 转 MD、切块、混合检索、带引用问答 | `hub_rag.py`、`rag_cli.py` | 已落地 |
| 本地 GPU 能力 | 绘画 `/v1/images/generations`、图片判断、状态探活 | `hub_gpu.py`、`relay_server.py` | 已落地 |
| 应用中枢 | 工具注册、权限、审计、热重载 | `hub_*.py` | 已落地 |
| 任务编排 | DAG 工作流、子智能体、触发器 | `hub_orchestrator.py` | 已落地 |
| 会话与事件 | 多轮会话、SSE、任务事件轮询 | `hub_sessions.py` | 已落地 |
| 协议出口 | HTTP、OpenAI 兼容、MCP、LingoFuse | `relay_server.py`、`hub_lf_server.py` | 已落地 |
| 运营与评测 | 指标、追踪、报告、质量门 | `hub_eval.py` | 已落地 |
| 多语言与 MCP | 26 种语言可经 pascal_c_to_mcp 生成 MCP 工具提供者 | `pascal_c_to_mcp`、独立客户端仓 | 26 语言生成覆盖 |
| 原生桌面控制台 | Lazarus + FPC LCL 图形界面，一键部署/对话/日志/配置 | `desktop/` | 已落地 |

### 九阶段建设记录

| 阶段 | 落地内容 | 对外形态 | 状态 |
| --- | --- | --- | --- |
| 1 | 智能体主循环、工具与检查点 | Python 运行时 | 完成 |
| 2 | 统一 Provider、中转站、结构化输出 | HTTP/OpenAI 兼容 | 完成 |
| 3 | Hub 工具注册、权限、审计、热重载 | 中枢核心 | 完成 |
| 4 | 模型网关重试、回退、限流、令牌统计 | 网关层 | 完成 |
| 5 | DAG 编排、子智能体、触发器 | 编排 API | 完成 |
| 6 | TUI、Web 控制台、原生桌面控制台、鉴权服务 | 多端交互 | 完成 |
| 7 | 评测、追踪、报告、质量门 | 运营 API | 完成 |
| 8 | 多轮会话持久化 | 会话 API | 完成 |
| 9 | 实时事件流、MCP 资源与提示 | SSE/RPC | 完成 |

在九阶段之上，后续增量交付了本地 GPU 能力（绘画 / 图片判断）与 RAG 信息支持子系统，并配套可独立运行的 Demo 套件。

## 架构总览

```mermaid
flowchart TB
    subgraph Clients["Agent 客户端（独立仓库示例）"]
        A["pasAgent 客户端"]
        B["C++ Agent 客户端"]
        C["C# Agent 客户端"]
        E["TypeScript / Go / Rust / Java / Python / Ruby / Dart / Nim / Elixir / Julia / Zig / Kotlin / R 客户端"]
        D["HTTP / Web 控制台"]
    end
    subgraph ZAH["Z-AgentHub 中枢"]
        LF["hub_lf_server.py"]
        HTTP["HTTP 服务 / OpenAI 兼容"]
        MCP["MCP Server"]
        RT["HubRuntime"]
        LOOP["LocalAgent 主循环"]
        ORCH["编排 / 会话 / 触发器"]
        PROV["Provider 网关"]
        EVAL["评测 / 指标 / 审计"]
    end
    subgraph Models["模型与外部能力"]
        LOCAL["本地模型"]
        DS["DeepSeek"]
        OAI["OpenAI 兼容服务"]
        TOOLS["工具 / MCP 客户端"]
    end
    LANG["26 语言 MCP 工具提供者<br/>pascal_c_to_mcp → Beacon ipc:agent"]
    A --> LF
    B --> LF
    C --> LF
    E --> LF
    D --> HTTP
    LF --> RT
    HTTP --> RT
    MCP --> RT
    RT --> LOOP
    RT --> ORCH
    RT --> EVAL
    LOOP --> PROV
    PROV --> LOCAL
    PROV --> DS
    PROV --> OAI
    LOOP --> TOOLS
    LANG --> TOOLS
```

- Agent 客户端（PasAgent、CppAgent、CsharpAgent、TsAgent、GoAgent、RustAgent、JavaAgent、PythonAgent、RubyAgent、DartAgent、NimAgent、ElixirAgent、JuliaAgent、ZigAgent、KotlinAgent、RAgent）是消费 Z-AgentHub 服务的独立仓库；工具提供者侧由 `pascal_c_to_mcp` 覆盖 26 种目标语言，两者不是同一维度。

## 智能体运行闭环

```mermaid
flowchart LR
    U["用户输入或多语言客户端请求"] --> S["会话与任务上下文"]
    S --> M["模型决策"]
    M -->|"文本或图片"| V["多模态消息组装"]
    V --> M
    M -->|"工具调用"| T["工具执行与权限检查"]
    T --> O["观察结果回流"]
    O --> M
    M -->|"最终答案"| R["结构化结果与事件"]
    R --> C["检查点 / 审计 / 指标"]
```

## 统一 Provider 与多模态

```mermaid
flowchart LR
    IN["统一请求"] --> CAP["能力探测"]
    CAP --> V{"是否含图片"}
    V -->|"是"| MM["多模态消息转换"]
    V -->|"否"| TXT["文本消息"]
    MM --> GW["Provider 网关"]
    TXT --> GW
    GW --> P1["本地 Provider"]
    GW --> P2["DeepSeek Provider"]
    GW --> P3["OpenAI 兼容 Provider"]
    P1 --> OUT["统一响应 / 工具轨迹"]
    P2 --> OUT
    P3 --> OUT
```

- 统一请求格式屏蔽不同服务商的消息结构差异。
- 图片支持 URL 与 Base64；是否启用视觉能力由 Provider 能力声明决定。
- 结构化输出、工具调用、流式返回、错误归一化和网关重试位于同一层。

## LingoFuse 服务端

Z-AgentHub 本身就是 LingoFuse 服务端：`src/hub_lf_server.py` 将中枢能力包装为稳定的 LingoFuse 原生 IPC 接口。具体 Pascal、C++、C#、TypeScript、Go、Rust、Java、Python、Ruby、Dart、Nim、Elixir、Julia、Zig、Kotlin、R 客户端工程不在本仓库内，它们作为独立仓库按同一协议接入。

```mermaid
flowchart LR
    subgraph ECO["独立客户端仓库"]
        PA["PasAgent"]
        CP["CppAgent"]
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
    subgraph LF["LingoFuse 原生 IPC"]
        EP["endpoint: ipc:z_agenthub"]
        APP["app: ZAgentHub"]
    end
    subgraph HUB["Z-AgentHub"]
        API["JSON call API"]
        RT["HubRuntime"]
        TASK["任务 / 会话 / 工作流"]
    end
    PA --> EP
    CP --> EP
    CS --> EP
    TS --> EP
    GO --> EP
    RU --> EP
    JA --> EP
    PY --> EP
    RB --> EP
    DA --> EP
    NA --> EP
    EX --> EP
    JU --> EP
    ZI --> EP
    KO --> EP
    RA --> EP
    EP --> APP
    APP --> API
    API --> RT
    RT --> TASK
```

- 默认端点：`ipc:z_agenthub`；默认应用名：`ZAgentHub`；配置默认读取 `z_agenthub.json`。
- 统一信封：`{"ok", "status", "data", "error"}`；失败也返回结构化错误，不抛裸异常。
- 流式事件通过任务事件轮询 `task_events` 获取，与 HTTP SSE 能力互补。

### LingoFuse 核心与任务 API

| API | 用途 | 关键输入 |
| --- | --- | --- |
| `service_info` | 服务元信息与能力 | 无 |
| `health` | 健康检查 | 无 |
| `manifest` | 能力清单 | 无 |
| `tools` | 工具列表 | 可选过滤 |
| `call` | 通用中枢 API 分发 | `method`、`path`、`body` |
| `chat` | 对话调用 | `message`、`session_id` |
| `submit_task` | 提交异步任务 | `prompt`、`agent`、`name` |
| `get_task` | 查询任务 | `task_id` |
| `wait_task` | 等待任务完成 | `task_id`、`timeout_s` |
| `cancel_task` | 取消任务 | `task_id` |

### LingoFuse 会话与运维 API

| API | 用途 | 关键输入 |
| --- | --- | --- |
| `list_tasks` | 列出任务 | 可选状态 |
| `resume_task` | 恢复任务 | `task_id` |
| `task_events` | 拉取任务事件 | `task_id`、`after` |
| `list_sessions` | 列出会话 | 无 |
| `create_session` | 创建会话 | 可选标题 |
| `get_session` | 读取会话与消息 | `session_id` |
| `delete_session` | 删除会话 | `session_id` |
| `session_messages` | 向会话发送消息 | `session_id`、`message` |
| `run_workflow` | 运行工作流 | `workflow`、`input` |
| `metrics` | 运行指标 | 无 |
| `compat_matrix` | 兼容矩阵 | 无 |
| `reload` | 热重载配置 | 可选配置路径 |

## 26 语言 MCP 工具提供者生态

Z-AgentHub 的工具接入语言上限由 [LingoFuse-Tools](https://github.com/PassByYou888/LingoFuse-Tools) 的 `src/pascal_c_to_mcp` 生成器决定：一份 Pascal 单元或 C 头文件声明，可生成目标语言的 MCP 工具提供者；提供者连接 Beacon 端点 `ipc:agent` 注册工具后，由 Z-AgentHub 统一调用。当前 GitHub 线上 `main` 已覆盖 **26 种目标语言**。

```mermaid
flowchart LR
    DECL["Pascal / C header declaration"] --> GEN["LingoFuse-Tools pascal_c_to_mcp"]
    GEN --> G1["Pascal · Python · C++ · C#"]
    GEN --> G2["Rust · Node.js · TypeScript · Go · Java · Kotlin · Ruby"]
    GEN --> G3["Dart · Swift · Zig · Nim · VB.NET · Elixir · Erlang · Julia"]
    GEN --> G4["R · Fortran · Lean 4 · Gleam · MoonBit · V · Odin"]
    G1 --> PROV["Generated MCP providers"]
    G2 --> PROV
    G3 --> PROV
    G4 --> PROV
    PROV --> BEACON["Beacon ipc:agent"]
    BEACON --> HUB["Z-AgentHub runtime"]
```

- **原有四语言**：Pascal、Python、C++、C#。
- **新增 22 语言**：Rust、Node.js、TypeScript、Go、Java、Kotlin、Ruby、Dart、Swift、Zig、Nim、VB.NET、Elixir、Erlang、Julia、R、Fortran、Lean 4、Gleam、MoonBit、V、Odin。
- **生成与验证边界**：26/26 语言均通过 CLI 生成冒烟；22 种新增语言均通过各自语法或编译检查（TypeScript、Julia、R 为语法级检查）；运行期端到端仅实测 Node.js 生成的 calculator provider（`Add(5,7)=12`），其余新增语言未做运行期联调。
- **机器可读声明**：`manifest` 的 `mcp_provider_generators` 字段列出 26 种语言、扩展名、生成器单元与来源快照；`service_info` 返回语言数量与完整列表；`compat_matrix` 的 `feature_support.mcp_provider_languages` 返回 26。

## 多轮会话与实时事件

```mermaid
sequenceDiagram
    participant C as LingoFuse 客户端
    participant LF as hub_lf_server
    participant RT as HubRuntime
    participant S as 会话存储
    participant T as 任务执行器
    C->>LF: create_session
    LF->>RT: 创建会话
    RT->>S: 持久化
    C->>LF: submit_task
    LF->>T: 异步执行
    loop 事件轮询
        C->>LF: task_events(task_id)
        LF-->>C: 增量事件
    end
    LF-->>C: 最终结果
    C->>LF: get_session
    LF-->>C: 多轮消息历史
```

## 任务编排与多智能体

```mermaid
flowchart TB
    G["目标 / 触发器"] --> PLAN["工作流规划"]
    PLAN --> N1["节点 A"]
    PLAN --> N2["节点 B"]
    N1 --> N3["汇总节点"]
    N2 --> N3
    N3 --> SUB{"是否需要子智能体"}
    SUB -->|"是"| SA["子智能体并行执行"]
    SUB -->|"否"| DONE["输出与审计"]
    SA --> DONE
    DONE --> GATE["质量门与报告"]
```

- 支持顺序、并行、条件节点和子智能体会话隔离。
- 支持触发器、任务持久化、取消、恢复与事件流。
- 编排审计与运行追踪可独立落盘，便于回放与问题定位。

## 品牌资产与使用手册

- **使用手册**：中文 PDF [docs/USER_MANUAL_zh.pdf](docs/USER_MANUAL_zh.pdf) · 可编辑 HTML [docs/USER_MANUAL_zh.html](docs/USER_MANUAL_zh.html) · Markdown [docs/USER_MANUAL_zh.md](docs/USER_MANUAL_zh.md)。内容覆盖桌面控制台所有点击路径、快速上手、Web 控制台/HTTP/MCP、RAG 入库检索与引用问答、配置令牌与常见问题。
- **独立品牌图标**：`assets/branding/z-agenthub.ico`（16/20/24/32/40/48/64/128/256）、`z-agenthub-512.png`、`z-agenthub-256.png`、`z-agenthub-icon-sheet.png`，由 `desktop/tools/make_brand_assets.py` 用 Pillow + numpy 纯代码绘制（不使用 AI 生图模型）。
- **编译期嵌入**：`desktop/tools/build_resources.ps1` 生成 `desktop/zagenthub.res`（图标 + VERSIONINFO），`desktop/ZAgentHub.Desktop.lpr` 通过 `{$R 'zagenthub.res'}` 将品牌图标与版本信息编译进 `bin/ZAgentHub.Desktop.exe`；桌面标题栏左上角标识同步为深蓝底 + 青色节点 + 琥珀中心 Z，Web 控制台 `src/console_assets/favicon.svg` 使用同一图形。
- **宣传图**：`assets/branding/z-agenthub-hero-1600x900.png`（主视觉）与 `assets/branding/z-agenthub-promo-1200x630.png`（分享卡），由 `desktop/tools/make_brand_promo.py` 生成，界面部分来自真实桌面截图。

## RAG 信息支持系统

在智能体中枢之上内置 RAG（检索增强生成）信息支持子系统：把文档变成可检索、可引用、可追溯的本地知识库，让模型回答有据可查。完整设计与接口见 [RAG 指南](docs/RAG_GUIDE.md)。

```mermaid
flowchart LR
    DOC["Word / PDF / HTML / MD"] --> MD["MarkItDown 转 Markdown"]
    MD --> CH["按标题切块 + 重叠"]
    CH --> VEC["/v1/embeddings 向量化"]
    VEC --> KB[".z_agenthub/rag"]
    Q["问题"] --> HY["BM25 + 向量混合检索"]
    KB --> HY
    HY --> ANS["带 [n] 引用回答"]
```

- **文档转 Markdown**：优先调用微软开源 MarkItDown（MIT），未安装时回退内置转换器；支持 Word、PDF、HTML、Excel、PowerPoint、Markdown 与纯文本。
- **本地知识库**：文档按 sha 指纹去重，分块保留标题路径与重叠上下文，向量与原文全部落在本地 `.z_agenthub/rag`。
- **混合检索**：`score = α·dense + (1-α)·bm25_norm`，默认 `α=0.65`；向量后端不可用时自动降级 BM25 并注明原因。
- **多种出口**：Hub `/api/rag/*`、中转站 `/v1/rag/*`、MCP 工具 `rag_search` / `rag_ingest` / `rag_list_documents` / `rag_convert_document`，以及命令行 `src/rag_cli.py`。
- **带引用问答**：`/api/rag/ask` 先检索再生成，回答中的 `[1]`、`[2]` 对应 `citations` 里的出处与标题路径。
- **Weaver 知识织机**：浏览器控制台「知识织机」支持拖拽/点选上传文件、填本地路径摄取、在线检索问答与查看 Markdown 原文；命令行 `src/weaver_cli.py` 提供同一套能力。内置 zWiki-LF 桥：Wiki 页面可增量同步进 RAG，RAG 文档可提交到 Wiki 审核队列，并注册 `wiki_search` / `wiki_get` / `wiki_submit` 三个 Agent/MCP 工具。

| 接口 | 权限 / 方式 | 用途 |
| --- | --- | --- |
| `/api/rag/status`、`/api/rag/documents` | viewer · GET | 状态、文档清单 |
| `/api/rag/search` | viewer · POST | 混合检索 |
| `/api/rag/ingest`、`/api/rag/convert` | operator · POST | 入库、只转换 |
| `/api/rag/ask` | operator · POST | 检索并生成带引用回答 |
| `/api/rag/reindex`、`/api/rag/reset` | operator / admin | 重建向量、清空 |
| `/v1/rag/search`、`/v1/rag/status` | Relay · GET/POST | OpenAI 兼容中转站检索出口 |

Demo 套件位于 `demo/rag/`（8 个脚本 + 样例文档 + 评测集），默认离线可跑，接入本机 GPU embedding 与 DeepSeek 后完成语义检索与带引用问答：

![Z-AgentHub RAG 报告页总览（v3 双皮肤）](docs/images/rag-ui/ragui-01-overview-light.png)

| 编号 | Demo | 展示内容 |
| --- | --- | --- |
| 01 | `01_markitdown_convert.py` | MarkItDown 转 md / docx / pdf / html |
| 02 | `02_ingest_and_hybrid_search.py` | 入库去重 + 三种检索模式对比 |
| 03 | `03_hub_rag_api_demo.py` | Hub `/api/rag/*` 全链路 |
| 04 | `04_deepseek_rag_qa_demo.py` | 中转站检索 + DeepSeek 带引用回答 |
| 05 | `05_rag_eval_demo.py` | Hit@1 / Hit@3 / MRR 检索评测 |
| 06 | `06_mcp_rag_tool_demo.py` | MCP JSON-RPC 调用 4 个 RAG 工具 |
| 07 | `07_agent_uses_rag_demo.py` | Agent 自主调用 `rag_search` |
| 08 | `08_rag_report_html.py` | 生成 v3 双皮肤 HTML 实跑报告（五视图、筛选、复制） |

Weaver 场景 Demo 位于 `demo/weaver/`（4 个场景 + 样例文档 + 说明），演示真实可落地用法：

| 编号 | Demo | 场景 |
| --- | --- | --- |
| 01 | `01_smart_customer_service.py` | 智能客服：退换货、物流、发票带引用问答 |
| 02 | `02_enterprise_advisor.py` | 企业咨询：HTML/Word 制度文档转换，差旅与合同问答 |
| 03 | `03_business_service.py` | 业务办理：企业开办、员工社保办事指南 |
| 04 | `04_wiki_bridge_demo.py` | Wiki 互联：同步、搜索、问答与回写审核队列 |

## llama.cpp 运行时托管与参数体系

Z-AgentHub 内置对 llama.cpp（`llama-server`）的托管：把 282 个启动选项整理成可查询、可校验的参数目录，支持规划先行、生态参数翻译与进程托管，并补齐 OpenAI 扩展参数的请求侧兼容层。

- 参数目录：`src/llama_options.py` 覆盖 282 个选项、360 个长选项与短别名、174 个环境变量，含类型、枚举、默认值、分类、中英文摘要与弃用/移除/敏感/可重复标记。
- 运行时托管：`src/hub_llama.py` 负责 GGUF 元数据解析、模型目录扫描与分片/mmproj 配对、硬件探测、显存与 KV 缓存估算、11 个内置预设、合并优先级与互斥校验、命令行脱敏、进程启动/停止/重启/状态/日志与可选自动重启。
- 兼容翻译：`translate_compat` 支持 LM Studio、Ollama、llama-cpp-python、vLLM 四种生态的参数名翻译，无法对应的字段在 `unmapped` 中给出原因。
- 请求侧兼容：`src/llama_request_params.py` 建立 OpenAI 扩展字段白名单，统一改写 `repetition_penalty`、`max_completion_tokens`、`id_slot`、`reasoning_effort` 等别名，并透传到 Hub、Relay、LocalAgent 与 GPU 视觉桥接。
- 接口与 CLI：`/api/llama/*` 提供 options/compat/presets/status/devices/models/logs/inspect/plan/translate/start/stop/restart；`src/llama_cli.py` 提供同名命令行子命令。
- 验证：45 项专项单测覆盖参数目录、生态翻译、请求兼容、GGUF 解析、显存估算、规划校验、进程生命周期与 HTTP 路由；在 CPU 环境用真实 `llama-server` 完成规划、启动、健康检查、模型列表、非流式与流式对话、停止的全链路实测。

配置段 `llama` 的完整字段、预设、合并优先级、兼容映射与接口细节见 [llama.cpp 运行时指南](docs/LLAMA_CPP_RUNTIME.md)。

### 推理运行时后端（CPU / CUDA / Vulkan / vLLM）

同一套 Hub、Agent 路由与控制台可在多种引擎间切换，配置在 `runtime` 段，保存即写回配置并原地重载：

- **CPU / CUDA / Vulkan · llama.cpp**：复用 282 参数目录与 11 个预设，CPU 默认 `cpu-only`、CUDA 与 Vulkan 默认 `balanced`；支持 `runtime.cpu_binary` / `runtime.cuda_binary` / `runtime.vulkan_binary` 显式指定，并优先自动发现安装包内置的 `runtime/llama/<cpu|vulkan|cuda>/` 运行时。
- **vLLM**：`src/hub_runtime_backends.py` 托管 `vllm serve` 或 `python -m vllm.entrypoints.openai.api_server`，支持模型 id / 本地路径、端口、`served_model_name`、`dtype`、张量并行 `tensor_parallel_size`、流水线并行 `pipeline_parallel_size`、`gpu_memory_utilization`、`max_model_len`、`max_num_seqs`、`trust_remote_code`、`enforce_eager`、`quantization`、`extra_args`、`env` 与启动超时。
- **自动选择**：`runtime.backend=auto` 按 `cuda → vulkan → vllm → cpu` 取第一个可用后端；保存任一后端时自动把 `agent.backend_url`、`agent.model`、`agent.api_key` 指向所选后端。
- **控制台「推理运行时」视图**：五张后端卡片（AUTO / CPU / CUDA / VULKAN / VLLM）带可用性徽标与真实探测详情，vLLM 参数表单，保存并应用、启动 / 停止 / 重启、状态与日志面板，浅色与深色两套皮肤。
- **接口与 CLI**：`/api/runtime/*`（backends / status / logs / config / select / start / stop / restart，写入类需 operator 权限）；`src/hub_runtime_backends.py` 与 `src/hub_setup.py backends|configure` 提供命令行入口；交互式配置向导与 `doctor` 均覆盖运行时后端。
- **安装程序**：Windows 与 Linux 各提供 **CPU / Vulkan / CUDA 三种内置运行时变体**（文件后缀 `-win-cpu/-win-vulkan/-win-cuda` 与 `-linux-cpu/-linux-vulkan/-linux-cuda`）。每个安装包已内置对应 llama.cpp `llama-server` 与依赖库（Windows CUDA 为 12.4，Linux CUDA 为 12.8），用户装完不用再下载接口，只需自行准备模型文件；安装后仍可在向导或控制台切换后端。

完整字段、API、CLI、安装与排错见 [推理运行时后端指南](docs/RUNTIME_BACKENDS.md)。

## 快速开始

要求 Python 3.10 及以上。核心运行时只使用标准库；如需 LingoFuse 原生 IPC，请先安装或放置可用的 LingoFuse 运行库。

```powershell
Copy-Item z_agenthub.example.json z_agenthub.json
$env:Z_AGENTHUB_ADMIN_TOKEN = "change-me-admin"
$env:Z_AGENTHUB_OPERATOR_TOKEN = "change-me-operator"
$env:Z_AGENTHUB_VIEWER_TOKEN = "change-me-viewer"
python src/z_agenthub.py --config z_agenthub.json --check
python src/z_agenthub.py --config z_agenthub.json --manifest
python src/z_agenthub.py --config z_agenthub.json --prompt "你好，介绍一下你的能力"
```

启动 HTTP 服务与 LingoFuse 服务端：

```powershell
python src/hub_server.py --config z_agenthub.json --host 127.0.0.1 --port 8765
python src/hub_lf_server.py --config z_agenthub.json --once
python src/hub_lf_server.py --config z_agenthub.json
```

运行测试：

```powershell
python -X utf8 -m unittest discover -s tests
```

### 原生桌面控制台（Lazarus + FPC）

`desktop/` 提供原生 LCL 图形界面，采用自有的深色视觉（深海军蓝、卡片、琥珀主操作、状态胶囊、26 语言徽章；Web 控制台已按 [DESIGN](docs/DESIGN.md) 升级为浅/深双主题与蓝色主操作），适合不想敲命令的日常使用：启动后点“一键部署并启动”即可检查和启动本地服务，在“智能对话”中直接发送消息并查看智能体回答，在“服务日志”和“设置”中查看实时输出与编辑 `z_agenthub.json`。

![Z-AgentHub 原生桌面控制台](docs/images/desktop-gui-overview.png)

构建与运行：

```powershell
pmmake pmmake.pms --build --mode=Release
.\bin\ZAgentHub.Desktop.exe
```

详细按钮路径、配置策略与实跑截图见 [原生桌面控制台](docs/DESKTOP_GUI.md)。

### Windows 一体化安装程序（RAG / Weaver + zWiki-LF）

仓库提供 `installer/` 用于构建 **Z-AgentHub 一体化离线安装程序**（Inno Setup 7，按当前用户安装，无需管理员权限）：

- 安装包自带内置 Python 运行时、桌面控制台、Hub、RAG / Weaver 知识织机、zWiki-LF Wiki 与示例文档；
- **不预置模型**：首次启动可打开“模型与系统配置”向导，自行选择本地 OpenAI 兼容端点（LM Studio / Ollama / vLLM / llama.cpp）或 DeepSeek / OpenAI / 自定义云端 API，并选择是否配置 Embedding；
- 桌面端自动拉起本地 Hub 与 zWiki-LF，退出时一并停止；Web 控制台自动完成本机令牌登录并可直接进入知识织机；
- 配套独立图标：主控制台、知识织机、模型配置、系统诊断、Wiki、停止服务、使用说明、安装程序与卸载入口；
- 安装、模型配置、日常使用、数据目录、诊断命令、卸载保留策略与构建步骤详见 [Windows 一体化安装与使用指南](docs/INSTALL_GUIDE.md)。

```powershell
# Windows 构建（需要已编译的 bin\ZAgentHub.Desktop.exe、内置 Python 运行时与 Inno Setup 6/7）
powershell -ExecutionPolicy Bypass -File installer\build_installer.ps1 -Variant cpu    # 或 vulkan / cuda
powershell -ExecutionPolicy Bypass -File installer\build_installer.ps1 -AllVariants   # 一次构建三包
# 输出：dist\Z-AgentHub-Setup-1.1.3-win-cpu.exe（另有 -win-vulkan.exe / -win-cuda.exe）

# Linux 构建（在 Linux 主机执行，输出自解压安装脚本）
bash installer/build_linux.sh --variant cpu    # 或 vulkan / cuda
bash installer/build_linux.sh --all-variants   # 一次构建三包
# 输出：dist/Z-AgentHub-Setup-1.1.3-linux-cpu.run（另有 -linux-vulkan.run / -linux-cuda.run）
```

## 目录结构

- `src/`：33 个 Python 核心模块，含智能体核心、Provider、中转站、应用中枢、RAG 子系统（`hub_rag.py`、`rag_cli.py`）与 LingoFuse 服务端。
- `src/lingofuse/`：随仓库提供的 LingoFuse Python 运行时绑定与 JSON 修复工具。
- `src/console_assets/`：Web 控制台静态资源。
- `desktop/`：Lazarus + FPC 原生桌面控制台源码（Form Designer `.lfm` 与业务 `.pas`）及 `pmmake.pms` 生成的工程文件。
- `demo/rag/`：8 个 RAG 可复现 Demo、样例文档、评测集与说明文档。
- `tests/`：15 个测试模块，覆盖核心、网关、编排、会话、安全、MCP、RAG 与 LingoFuse IPC。
- `benchmarks/`：可重复的烟雾测试基准输入。
- `docs/`：架构、LingoFuse 服务端、客户端接入、部署、GPU 能力、RAG 指南与导航文档。
- `assets/`：项目 Banner、成熟度总览图与 26 语言 MCP 工具提供者覆盖图。
- `LICENSES/`：许可正文与第三方许可说明。

## 文档导航

- [架构设计](docs/ARCHITECTURE.md)
- [LingoFuse 服务端接口](docs/LINGOFUSE_SERVER.md)
- [多语言客户端接入](docs/CLIENT_INTEGRATION.md)
- [部署与安全](docs/DEPLOYMENT.md)
- [原生桌面控制台](docs/DESKTOP_GUI.md)
- [Web 控制台界面说明](docs/UI_DESIGN.md)
- [控制台设计系统](docs/DESIGN.md)
- [本地 GPU 能力（绘画 / 图片判断）](docs/GPU_CAPABILITIES.md)
- [RAG 信息支持系统指南](docs/RAG_GUIDE.md)
- [推理运行时后端指南（CPU / CUDA / Vulkan / vLLM）](docs/RUNTIME_BACKENDS.md)
- [一体化安装与使用指南（Windows / Linux）](docs/INSTALL_GUIDE.md)
- [文档总目录](docs/README.md)
- [English README](README_en.md)

## 验证与实测

- 单元与集成测试：`python -X utf8 -m unittest discover -s tests`，共 252 项，其中 `tests/test_hub_llama.py` 45 项、`tests/test_hub_runtime_backends.py` 25 项、`tests/test_hub_rag.py` 33 项覆盖切块、混合评分、降级、去重、工具、Hub API 鉴权、中转站与跨实例刷新。
- RAG 实测：本机 GPU embedding 模型（768 维）完成入库与混合检索，评测集 Hit@1 达 1.000；本地模型与 DeepSeek 均完成带引用问答，DeepSeek 经中转站自主调用 `rag_search` 工具后作答；详见 [RAG 指南](docs/RAG_GUIDE.md)。
- LingoFuse 原生 IPC：`tests/test_hub_lf_server.py` 通过真实 LingoFuse IPC 验证服务信息、健康检查、能力清单、会话 CRUD、通用 call 与错误信封。
- 配置与 manifest：`hub_contracts.py` 与 `hub_config.py` 已声明 `lingofuse_server` 段与 `lingofuse-server` 接口。
- 模型说明：仓库不携带模型权重与 API Key；真实模型效果取决于所接入的本地或远程 Provider。

## 使用边界与已知限制

- 本仓库不包含 LingoFuse-Tools 的 MCP 生成器源码；26 语言支持声明来自独立仓库 LingoFuse-Tools 的 `pascal_c_to_mcp` 快照。
- 26 语言覆盖指 MCP 工具提供者生成层；22 种新增语言通过各自语法或编译检查，运行期端到端仅实测 Node.js 生成的 provider。
- 本仓库不包含各语言官方客户端的具体工程，也不包含 `zCore` 语言实现。
- LingoFuse 原生 IPC 依赖外部 LingoFuse 运行库；未安装时 HTTP、MCP、CLI 与测试主体仍可运行。
- 视觉能力、上下文长度、工具调用质量由具体模型决定，本项目只负责协议与运行时编排。
- 生产环境必须启用鉴权、令牌轮换和反向代理 TLS；`--no-auth` 仅用于本机可信网络调试。
- 评测报告与质量门用于回归比较，不构成任何业务效果或投资收益承诺。
- RAG 的检索与回答质量取决于所接 embedding 与对话模型；未安装 MarkItDown 时 Office / PDF 只能回退为纯文本提取；远程向量或对话服务会收到命中的分块文本，请按数据敏感级别选择后端。

## 授权与法律风险自评清单（使用前必读）

- 许可证：本项目以 MIT 许可证发布，允许商用、修改、再分发，需保留版权与许可声明。
- 第三方代码：`src/lingofuse/` 来自 LingoFuse 项目，`json_repair` 为 MIT 第三方实现，详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) 与 `LICENSES/`。
- 可选第三方工具：源码运行时 RAG 的文档转换优先调用微软开源的 MarkItDown（MIT），未安装时使用内置转换器；一体化安装程序会尝试离线内置 MarkItDown 常用格式依赖，需遵守其许可。
- 模型合规：接入本地或远程模型前，请自行确认模型许可证、服务条款、数据出境和内容安全要求。
- 数据与隐私：会话、记忆、审计、任务、追踪文件均保存在配置的工作区内；部署前请配置访问控制、备份与脱敏策略。
- 生成内容：模型输出与工具执行结果需由使用方审核，重要决策不得未经人工复核直接使用。
- 安全执行：工具命令、工作区外访问、MCP 外部服务均受策略约束；生产环境请保持最小权限并审查外部工具。
- 风险自评：使用方应结合自身行业要求评估法律、安全、隐私与运维风险，作者不承担由此产生的间接责任。

## 项目依赖关系

- 核心运行时依赖 Python 标准库，支持 Python 3.10 及以上版本。
- 模型接入层依赖本地或远程的 OpenAI 兼容、DeepSeek 等 HTTP 服务。
- LingoFuse 服务端依赖 LingoFuse 原生运行库与 Python 绑定，协议为 LingoFuse 原生 JSON call。
- 多语言客户端（PasAgent、CppAgent、CsharpAgent、TsAgent、GoAgent、RustAgent、JavaAgent、PythonAgent、RubyAgent、DartAgent、NimAgent、ElixirAgent、JuliaAgent、ZigAgent、KotlinAgent、RAgent 等）是独立仓库，复用 LingoFuse 协议，不随本仓库分发。
- MCP 工具提供者生成依赖独立仓库 LingoFuse-Tools 的 `pascal_c_to_mcp`；本仓库只声明并消费其生成结果与元数据。
- RAG 文档转换可选依赖 MarkItDown（`pip install "markitdown[all]"`）；不安装时使用内置转换器，核心运行时仍只依赖标准库。
- 本仓库不携带模型权重、API Key 与第三方服务账号。

## Z 系工具体系与仓库互链

- 工具体系底座：Z-AgentHub（含 Z-AgentHub RAG 信息支持子系统）。
- 依赖 Z-AgentHub 的工具：Z-AgentHub RAG、Z-AgentChat、ZSearch Studio、zWiki-LF。
- 层级关系：Z-AgentChat 是最高层应用；其下为中间层 ZSearch Studio；底座为 Z-AgentHub（含 RAG）。
- 检索链路：Z-AgentChat 触发搜索时，把搜索请求转给 ZSearch Studio；ZSearch Studio 按当前环境决定是否检索 zWiki-LF，并同时把查询转给 Z-AgentHub RAG。
- 本仓库定位：本仓库是 Z 系工具体系的总底座；Z-AgentHub RAG 信息支持子系统位于本仓库内，Z-AgentChat、ZSearch Studio、zWiki-LF 均依赖本仓库。

### 其他 Z 系工具仓库

- Z-Studio Desktop：https://github.com/PassByYou888/Z-Studio
- Z-AgentChat：https://github.com/PassByYou888/Z-AgentChat
- ZSearch Studio：https://github.com/PassByYou888/ZSearch-Studio
- Z-MediaStudio：https://github.com/PassByYou888/Z-MediaStudio
- Z.ImLang Studio：https://github.com/PassByYou888/Z-ImLang
- zCaption Studio（zCaption-LF）：https://github.com/PassByYou888/zCaption-LF
- zWiki-LF：https://github.com/PassByYou888/zWiki-LF
- zFileTunnel-LF：https://github.com/PassByYou888/zFileTunnel-LF
- Z-Snap：https://github.com/PassByYou888/Z-Snap
- zSDCPP-LF（zSDStudio）：https://github.com/PassByYou888/zSDCPP-LF
- zShell（远程执行工作室）：https://github.com/PassByYou888/zShell

## 项目统计

### 技术体系构成

- Python 智能体运行时：主循环、工具、记忆、计划、检查点、多模态、Provider 网关与中转站。
- 应用中枢：注册表、权限、审计、编排、会话、触发器、评测、HTTP/TUI 控制台与 MCP Server。
- RAG 信息支持：MarkItDown 文档转 Markdown、标题感知切块、BM25 + 向量混合检索、带引用问答与 4 个 Agent 工具。
- LingoFuse 服务端：原生 IPC 适配器、稳定 API 面与多语言客户端接入协议。
- 多语言 MCP 工具提供者：LingoFuse-Tools `pascal_c_to_mcp` 覆盖 26 种目标语言，经 Beacon `ipc:agent` 接入。
- 生态边界：客户端工程与语言运行时独立维护，中心协议保持向后扩展空间。

### 代码量统计

- 核心源码：33 个顶层 Python 文件约 22,338 行。
- 测试代码：15 个 Python 文件，约 7,167 行。
- Demo 套件：`demo/rag/` 9 个 Python 文件约 1,262 行。
- LingoFuse Python 绑定：37 个文件，约 649 KB，其中 Python 约 16,701 行。
- 文档与图示：中英文 README、专题与索引文档、Mermaid 图示、SVG 图与 JPG 截图。

### AI 重生成成本假设估算

以下仅为粗略假设，用于评估重建工作量，不代表报价或承诺。

- 按核心源码与测试约 2.27 万行估算，生成输出约 27 万至 38 万 token。
- 考虑多轮审查、修复、测试与文档，输入 token 约为输出 token 的 4 至 8 倍。
- 在代理编排与自动测试辅助下，纯代码重建约需 7 至 13 小时有效交互；真实模型联调另计。
- 若由人工逐行编写并测试，同等规模通常以人日计，成本显著更高。

## 关于作者

**老张（PassByYou888）** — Pascal 与 C++ 工具链、LingoFuse 跨语言接口及 Z 系开源项目作者。关注跨语言互操作、智能体运行时与工程自动化。

- GitHub：[PassByYou888](https://github.com/PassByYou888)
- Gitee：[passbyyou888](https://gitee.com/passbyyou888)
- 联系邮箱：passbyyou888@outlook.com

如果 Z-AgentHub 对你的智能体应用或多语言接入有帮助，欢迎 Star、Issue 与 Pull Request。

<!-- ZMODELS:START -->
## 可用大模型（ModelScope PassByYou888）

本项目的本地大模型由 [PassByYou888](https://www.modelscope.cn/organization/PassByYou888) 托管在 ModelScope，共 17 个适用模型；每个模型在本项目中的作用、原始发源地（上游）、许可与下载命令见 [MODELS.md](MODELS.md)，网站存档见 [zpascal.net/models.html](https://zpascal.net/models.html)。

适用模型：`qwen3-4b-instruct-2507-gguf`、`qwen3.5-9b-gguf`、`qwen3-vl-4b-instruct-gguf`、`qwen3-vl-8b-instruct-gguf`、`qwen2.5-vl-7b-instruct-gguf`、`nomic-embed-text-v1.5-gguf`、`bge-m3-gguf`、`bge-reranker-v2-m3-gguf`、`bge-large-zh-v1.5-gguf`、`qwen3-embedding-0.6b-gguf`、`chinese-clip-vit-base-patch16`、`qwen3-8b-gguf`、`qwen3-0.6b-gguf`、`qwen2.5-vl-3b-instruct-gguf`、`emotion2vec-plus-large`、`qwen2.5-coder-7b-instruct-gguf`、`qwen3-reranker-0.6b-gguf`
<!-- ZMODELS:END -->
