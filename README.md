![Z-AgentHub](assets/z-agenthub-banner-v111.svg)

# Z-AgentHub

> **Z 系开源项目导航**：本项目属于 Z 系开源生态。项目入口 [github.com/PassByYou888/Z-AgentHub](https://github.com/PassByYou888/Z-AgentHub) · 能力与下载总览 [zpascal.net](https://zpascal.net/) · 桌面工作台 [Z-Studio](https://zpascal.net/zstudio.html) · 开源主页 [GitHub @PassByYou888](https://github.com/PassByYou888) · 问题反馈 [Issues](https://github.com/PassByYou888/Z-AgentHub/issues)


**Z 智能体应用中枢（LingoFuse Agent Server & Python Agent Hub）**

一个已经完成九阶段建设、可直接运行的成熟 Python 智能体运行时：内置完整智能体主循环、多模型 Provider 与中转站、图像多模态、多轮会话、任务编排、多智能体协作、MCP Server、鉴权与审计、评测与运营能力，同时原生提供 LingoFuse 服务端接口，供 Pascal、C++、C#、TypeScript、Go、Rust、Java、Python、Ruby、Dart、Nim、Elixir、Julia、Zig、Kotlin、R 等官方 Agent 客户端统一接入；并提供 Lazarus + FPC 原生桌面控制台，一键完成部署、启停、状态日志、实时对话与配置编辑。**工具接入语言侧，经 LingoFuse-Tools 的 `pascal_c_to_mcp` 已覆盖 26 种目标语言的 MCP 工具提供者生成**：Pascal、Python、C++、C#、Rust、Node.js、TypeScript、Go、Java、Kotlin、Ruby、Dart、Swift、Zig、Nim、VB.NET、Elixir、Erlang、Julia、R、Fortran、Lean 4、Gleam、MoonBit、V、Odin。内置 **RAG 信息支持子系统**：Word / PDF / HTML 等文档经微软开源 MarkItDown 转成 Markdown 后切块入库，以 BM25 + 向量混合检索为模型提供带编号出处的资料。

![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB)
![Version 1.1.1](https://img.shields.io/badge/version-1.1.1-0b6bcb)
![Tests 239/239](https://img.shields.io/badge/tests-239%2F239-2e7d32)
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
- **可验证工程**：239 项测试全部通过，其中 33 项覆盖 RAG 子系统、45 项覆盖 llama.cpp 运行时、40 项覆盖 AI 搜索子系统，包含真实 LingoFuse 原生 IPC 往返测试，不依赖演示型假数据。

![Z-AgentHub 成熟度总览](assets/z-agenthub-maturity-v111.svg)

### 能力矩阵

| 能力域 | 核心能力 | 主要模块 | 状态 |
| --- | --- | --- | --- |
| 智能体核心 | 工具循环、记忆、计划、检查点 | `local_agent.py` | 已落地 |
| 多模型 Provider | 本地模型、DeepSeek、OpenAI 兼容 | `providers.py` | 已落地 |
| 中转站 | 统一入口、路由、重试、统计 | `relay_server.py` | 已落地 |
| 多模态 | 文本、图片 URL、Base64 图片 | `providers.py` | 已落地 |
| RAG 信息支持 | MarkItDown 转 MD、切块、混合检索、带引用问答 | `hub_rag.py`、`rag_cli.py` | 已落地 |
| AI 搜索 | 自研聚合插件、AI 改写、边搜边爬、带引用回答 | `hub_search.py`、`search_cli.py` | 已落地 |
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

在九阶段之上，后续增量交付了本地 GPU 能力（绘画 / 图片判断）、RAG 信息支持子系统与 AI 搜索子系统，并配套可独立运行的 Demo 套件。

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

| 接口 | 权限 / 方式 | 用途 |
| --- | --- | --- |
| `/api/rag/status`、`/api/rag/documents` | viewer · GET | 状态、文档清单 |
| `/api/rag/search` | viewer · POST | 混合检索 |
| `/api/rag/ingest`、`/api/rag/convert` | operator · POST | 入库、只转换 |
| `/api/rag/ask` | operator · POST | 检索并生成带引用回答 |
| `/api/rag/reindex`、`/api/rag/reset` | operator / admin | 重建向量、清空 |
| `/v1/rag/search`、`/v1/rag/status` | Relay · GET/POST | OpenAI 兼容中转站检索出口 |

Demo 套件位于 `demo/rag/`（8 个脚本 + 样例文档 + 评测集），默认离线可跑，接入本机 GPU embedding 与 DeepSeek 后完成语义检索与带引用问答：

![Z-AgentHub RAG 报告页总览](docs/images/rag-overview.jpg)

| 编号 | Demo | 展示内容 |
| --- | --- | --- |
| 01 | `01_markitdown_convert.py` | MarkItDown 转 md / docx / pdf / html |
| 02 | `02_ingest_and_hybrid_search.py` | 入库去重 + 三种检索模式对比 |
| 03 | `03_hub_rag_api_demo.py` | Hub `/api/rag/*` 全链路 |
| 04 | `04_deepseek_rag_qa_demo.py` | 中转站检索 + DeepSeek 带引用回答 |
| 05 | `05_rag_eval_demo.py` | Hit@1 / Hit@3 / MRR 检索评测 |
| 06 | `06_mcp_rag_tool_demo.py` | MCP JSON-RPC 调用 4 个 RAG 工具 |
| 07 | `07_agent_uses_rag_demo.py` | Agent 自主调用 `rag_search` |
| 08 | `08_rag_report_html.py` | 生成一页式 HTML 报告 |

## AI 搜索子系统

在智能体中枢之上内置全自研的 AI 搜索子系统：把必应、360、夸克、百度、DuckDuckGo、GitHub、arXiv、Hacker News、Stack Overflow 与磁力搜索共 11 个自研插件集中到一个引擎，用 AI 改写检索式做多路召回，一边搜一边爬，最后生成带引用的回答。完整设计与接口见 [AI 搜索指南](docs/SEARCH_GUIDE.md)。

```mermaid
flowchart LR
    Q["用户需求"] --> RW["AI 改写：规则 / 本地 LLM"]
    RW --> AGG["多引擎并发召回 + RRF 融合"]
    AGG --> FETCH["抓取 Top-N 网页并抽取正文"]
    FETCH --> RANK["分块 · BM25 · 可选向量重排"]
    RANK --> ANS["带 [n] 引用回答"]
    SITE["指定站点"] --> DISC["site: + sitemap + 站内链接"]
    DISC --> FETCH
```

- **自研插件**：`src/search_plugins/` 只用标准库 `urllib` 与正则解析，按 `web` / `api` / `magnet` 三类注册；单引擎失败只进 `errors`，不影响其他引擎。
- **查询改写**：规则改写（关键词拆分、同义词、`filetype:`、中英互译）与本地 LLM 改写（同义替换、中性表述、多路互补检索式）双模式，模型不可用时自动退回规则。
- **一边搜一边爬**：内置抓取器（gzip、编码识别、TLS 回退、SSRF 防护）、正文抽取、段落感知分块与中文 bigram BM25，可选叠加本地 embedding 余弦相似度。
- **指定站点深搜**：`site:` 运算符 + `sitemap.xml` / `robots.txt` + 首页同域链接三路候选发现，按页预算抓取排序作答。
- **磁力搜索**：`limetorrents` 结果页加详情页提取 magnet 链接与 infohash，`magnet_meta` 可在可配置镜像里扫描磁力链接。
- **用户反馈**：记录想找的是信息 / 文档 / 文件与其他、评分与评语，提供按意图、评分、引擎的统计。
- **多种出口**：Hub `/api/search/*`、中转站 `/v1/search*`、7 个 Agent / MCP 工具（`web_search`、`fetch_page`、`ai_search`、`site_search`、`search_plugins`、`search_history`、`search_feedback`）与命令行 `src/search_cli.py`。

| 接口 | 权限 / 方式 | 用途 |
| --- | --- | --- |
| `/api/search/status`、`/api/search/plugins` | viewer · GET | 状态、配置、插件目录、LLM 探活 |
| `/api/search/run` | viewer · POST | 多引擎聚合搜索 |
| `/api/search/fetch` | viewer · POST | 抓取单个网页并抽取正文 |
| `/api/search/feedback` | viewer · GET/POST | 提交反馈与查看统计 |
| `/api/search/history` | viewer · GET | 最近搜索会话 |
| `/api/search/ai` | operator · POST | 改写、抓取、排序、带引用回答 |
| `/api/search/site` | operator · POST | 指定站点深搜 |
| `/v1/search/status`、`/v1/search` | Relay · GET/POST | 统一搜索出口，`mode=raw/ai/site` |

Demo 套件位于 `demo/search/`（8 个脚本 + 共用助手 + 说明），全部实跑通过：

![Z-AgentHub AI 搜索带引用回答](docs/images/search-ai-answer.jpg)

| 编号 | Demo | 展示内容 |
| --- | --- | --- |
| 01 | `01_plugins_catalog.py` | 11 个插件按类型分组与 LLM 探活 |
| 02 | `02_multi_engine_search.py` | 多引擎并发、去重、RRF、错误隔离 |
| 03 | `03_query_rewrite.py` | 规则改写 vs 本地 LLM 改写 |
| 04 | `04_fetch_chunk_rank.py` | 抓取、正文抽取、分块、BM25 排序 |
| 05 | `05_ai_search_answer.py` | 全链路 AI 搜索与带引用回答 |
| 06 | `06_site_deep_search.py` | 指定站点深搜 |
| 07 | `07_magnet_search.py` | 磁力搜索插件 |
| 08 | `08_hub_search_api_demo.py` | Hub 接口、403 鉴权与 Relay 网关 |

## llama.cpp 运行时托管与参数体系

Z-AgentHub 内置对 llama.cpp（`llama-server`）的托管：把 282 个启动选项整理成可查询、可校验的参数目录，支持规划先行、生态参数翻译与进程托管，并补齐 OpenAI 扩展参数的请求侧兼容层。

- 参数目录：`src/llama_options.py` 覆盖 282 个选项、360 个长选项与短别名、174 个环境变量，含类型、枚举、默认值、分类、中英文摘要与弃用/移除/敏感/可重复标记。
- 运行时托管：`src/hub_llama.py` 负责 GGUF 元数据解析、模型目录扫描与分片/mmproj 配对、硬件探测、显存与 KV 缓存估算、11 个内置预设、合并优先级与互斥校验、命令行脱敏、进程启动/停止/重启/状态/日志与可选自动重启。
- 兼容翻译：`translate_compat` 支持 LM Studio、Ollama、llama-cpp-python、vLLM 四种生态的参数名翻译，无法对应的字段在 `unmapped` 中给出原因。
- 请求侧兼容：`src/llama_request_params.py` 建立 OpenAI 扩展字段白名单，统一改写 `repetition_penalty`、`max_completion_tokens`、`id_slot`、`reasoning_effort` 等别名，并透传到 Hub、Relay、LocalAgent 与 GPU 视觉桥接。
- 接口与 CLI：`/api/llama/*` 提供 options/compat/presets/status/devices/models/logs/inspect/plan/translate/start/stop/restart；`src/llama_cli.py` 提供同名命令行子命令。
- 验证：45 项专项单测覆盖参数目录、生态翻译、请求兼容、GGUF 解析、显存估算、规划校验、进程生命周期与 HTTP 路由；在 CPU 环境用真实 `llama-server` 完成规划、启动、健康检查、模型列表、非流式与流式对话、停止的全链路实测。

配置段 `llama` 的完整字段、预设、合并优先级、兼容映射与接口细节见 [llama.cpp 运行时指南](docs/LLAMA_CPP_RUNTIME.md)。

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

`desktop/` 提供原生 LCL 图形界面，采用与 Web 管理后台一致的深色视觉（深海军蓝、卡片、琥珀主操作、状态胶囊、26 语言徽章），适合不想敲命令的日常使用：启动后点“一键部署并启动”即可检查和启动本地服务，在“智能对话”中直接发送消息并查看智能体回答，在“服务日志”和“设置”中查看实时输出与编辑 `z_agenthub.json`。

![Z-AgentHub 原生桌面控制台](docs/images/desktop-gui-overview.png)

构建与运行：

```powershell
pmmake pmmake.pms --build --mode=Release
.\bin\ZAgentHub.Desktop.exe
```

详细按钮路径、配置策略与实跑截图见 [原生桌面控制台](docs/DESKTOP_GUI.md)。

## 目录结构

- `src/`：35 个 Python 核心模块，含智能体核心、Provider、中转站、应用中枢、RAG 子系统（`hub_rag.py`、`rag_cli.py`）、AI 搜索子系统（`hub_search.py`、`search_cli.py`、`search_plugins/`）与 LingoFuse 服务端。
- `src/lingofuse/`：随仓库提供的 LingoFuse Python 运行时绑定与 JSON 修复工具。
- `src/console_assets/`：Web 控制台静态资源。
- `desktop/`：Lazarus + FPC 原生桌面控制台源码（Form Designer `.lfm` 与业务 `.pas`）及 `pmmake.pms` 生成的工程文件。
- `demo/rag/`：8 个 RAG 可复现 Demo、样例文档、评测集与说明文档。
- `demo/search/`：8 个 AI 搜索可复现 Demo、共用助手 `_common.py` 与说明文档。
- `tests/`：16 个测试模块，覆盖核心、网关、编排、会话、安全、MCP、RAG、AI 搜索与 LingoFuse IPC。
- `benchmarks/`：可重复的烟雾测试基准输入。
- `docs/`：架构、LingoFuse 服务端、客户端接入、部署、GPU 能力、RAG 指南、AI 搜索指南与导航文档。
- `assets/`：项目 Banner、成熟度总览图与 26 语言 MCP 工具提供者覆盖图。
- `LICENSES/`：许可正文与第三方许可说明。

## 文档导航

- [架构设计](docs/ARCHITECTURE.md)
- [LingoFuse 服务端接口](docs/LINGOFUSE_SERVER.md)
- [多语言客户端接入](docs/CLIENT_INTEGRATION.md)
- [部署与安全](docs/DEPLOYMENT.md)
- [原生桌面控制台](docs/DESKTOP_GUI.md)
- [本地 GPU 能力（绘画 / 图片判断）](docs/GPU_CAPABILITIES.md)
- [RAG 信息支持系统指南](docs/RAG_GUIDE.md)
- [AI 搜索子系统指南](docs/SEARCH_GUIDE.md)
- [文档总目录](docs/README.md)
- [English README](README_en.md)

## 验证与实测

- 单元与集成测试：`python -X utf8 -m unittest discover -s tests`，共 239 项，其中 `tests/test_hub_llama.py` 45 项、`tests/test_hub_rag.py` 33 项覆盖切块、混合评分、降级、去重、工具、Hub API 鉴权、中转站与跨实例刷新；`tests/test_hub_search.py` 40 项离线覆盖插件解析、多引擎去重与 RRF、改写、抓取排序、SSRF 防护、站点深搜与接口鉴权。
- RAG 实测：本机 GPU embedding 模型（768 维）完成入库与混合检索，评测集 Hit@1 达 1.000；本地模型与 DeepSeek 均完成带引用问答，DeepSeek 经中转站自主调用 `rag_search` 工具后作答；详见 [RAG 指南](docs/RAG_GUIDE.md)。
- AI 搜索实测：必应、360、夸克、LimeTorrents 与 4 个 API 源直接可达；本地模型完成 AI 改写、向量重排与带引用回答；站点深搜在 Python 官方文档抓到 6 页出 5 条命中；Hub `/api/search/*` 与 Relay `/v1/search*` 全部实跑通过；详见 [AI 搜索指南](docs/SEARCH_GUIDE.md)。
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
- AI 搜索依赖各搜索引擎结果页结构，页面改版会导致对应插件报错或条数下降；百度无 Cookie 常触发安全验证；默认拒绝抓取回环与内网地址（`allow_private_net` 仅用于本地测试）；请遵守目标站点 `robots.txt` 与使用条款，不要高频抓取。

## 授权与法律风险自评清单（使用前必读）

- 许可证：本项目以 MIT 许可证发布，允许商用、修改、再分发，需保留版权与许可声明。
- 第三方代码：`src/lingofuse/` 来自 LingoFuse 项目，`json_repair` 为 MIT 第三方实现，详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) 与 `LICENSES/`。
- 可选第三方工具：RAG 的文档转换优先调用微软开源的 MarkItDown（MIT），它不随本仓库分发，需自行安装并遵守其许可。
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

## 项目统计

### 技术体系构成

- Python 智能体运行时：主循环、工具、记忆、计划、检查点、多模态、Provider 网关与中转站。
- 应用中枢：注册表、权限、审计、编排、会话、触发器、评测、HTTP/TUI 控制台与 MCP Server。
- RAG 信息支持：MarkItDown 文档转 Markdown、标题感知切块、BM25 + 向量混合检索、带引用问答与 4 个 Agent 工具。
- AI 搜索：11 个自研插件（必应、360、夸克、百度、DuckDuckGo、GitHub、arXiv、HN、Stack Overflow、磁力）、AI 查询改写、边搜边爬、带引用回答、站点深搜、用户反馈与 7 个 Agent 工具。
- LingoFuse 服务端：原生 IPC 适配器、稳定 API 面与多语言客户端接入协议。
- 多语言 MCP 工具提供者：LingoFuse-Tools `pascal_c_to_mcp` 覆盖 26 种目标语言，经 Beacon `ipc:agent` 接入。
- 生态边界：客户端工程与语言运行时独立维护，中心协议保持向后扩展空间。

### 代码量统计

- 核心源码：35 个顶层 Python 文件约 26,724 行（另含 `src/search_plugins/` 4 个文件 1,029 行）。
- 测试代码：16 个 Python 文件，约 9,017 行。
- Demo 套件：`demo/rag/` 9 个 Python 文件约 1,262 行；`demo/search/` 9 个 Python 文件 763 行。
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
