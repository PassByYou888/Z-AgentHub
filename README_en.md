![Z-AgentHub](assets/z-agenthub-banner-v111.svg)

# Z-AgentHub

**Mature Python Agent Hub & LingoFuse Agent Server**

Z-AgentHub is a mature, directly runnable Python agent runtime delivered through nine completed engineering stages. It includes a full agent loop, unified model providers and relay gateway, image multimodal input, persistent chat sessions, DAG orchestration, sub-agents, triggers, MCP server, authentication and audit, evaluation and operations. It is also a native LingoFuse server that exposes one stable JSON call surface to independent Pascal, C++, C#, TypeScript, Go, Rust, Java, Python, Ruby, Dart, Nim, Elixir, Julia, Zig, Kotlin, R, and other agent clients, and it ships a native Lazarus + FPC desktop console for one-click deploy/start/stop, status and logs, live chat, and configuration editing. **On the tool-integration side, LingoFuse-Tools `pascal_c_to_mcp` covers MCP tool provider generation for 26 target languages**: Pascal, Python, C++, C#, Rust, Node.js, TypeScript, Go, Java, Kotlin, Ruby, Dart, Swift, Zig, Nim, VB.NET, Elixir, Erlang, Julia, R, Fortran, Lean 4, Gleam, MoonBit, V, and Odin. It also includes a built-in **RAG information support subsystem**: Word, PDF, and HTML documents are converted to Markdown with Microsoft's open-source MarkItDown, chunked into a local store, and served to models through BM25 + dense hybrid retrieval with numbered citations.

![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB)
![Version 1.1.1](https://img.shields.io/badge/version-1.1.1-0b6bcb)
![Tests 239/239](https://img.shields.io/badge/tests-239%2F239-2e7d32)
![License MIT](https://img.shields.io/badge/license-MIT-yellow)
![MCP Languages 26](https://img.shields.io/badge/MCP%20languages-26-0b6bcb)

> **All 26 MCP target languages at a glance**: Pascal, Python, C++, C#, Rust, Node.js, TypeScript, Go, Java, Kotlin, Ruby, Dart, Swift, Zig, Nim, VB.NET, Elixir, Erlang, Julia, R, Fortran, Lean 4, Gleam, MoonBit, V, Odin.

![Z-AgentHub 26-language MCP provider coverage](assets/z-agenthub-languages-v111.svg)

> **Maturity statement**: Z-AgentHub is not a toy demo or a single-turn chat shell. It turns model calls into a runtime that can host multi-client workloads: nine stages are implemented, core paths are covered by contract, integration, and native LingoFuse IPC tests, and the default runtime needs no third-party Python packages.

## Why It Is a Mature Agent

- **Complete agent loop**: model decision, tool call, observation, step limits, termination, recovery, and checkpoints form a closed loop.
- **Native multimodal**: text, image URLs, and Base64 images flow through local and remote providers.
- **Unified providers**: LM Studio, DeepSeek, OpenAI, and any OpenAI-compatible endpoint share one provider layer.
- **Full application hub**: sessions, orchestration, sub-agents, workflows, triggers, evaluation, audit, metrics, HTTP API, TUI, and Web console.
- **Two protocol exits**: HTTP/OpenAI-compatible API and MCP Server, plus the new native LingoFuse IPC server.
- **Verified engineering**: 239 tests pass, including 45 llama.cpp runtime tests, 33 RAG tests, 40 AI Search tests and a real LingoFuse IPC round trip.

![Z-AgentHub maturity overview](assets/z-agenthub-maturity-v111.svg)

### Capability Matrix

| Domain | Core capability | Main module | Status |
| --- | --- | --- | --- |
| Agent core | Tool loop, memory, plan, checkpoints | `local_agent.py` | Done |
| Providers | Local, DeepSeek, OpenAI-compatible | `providers.py` | Done |
| Relay | Unified entry, routing, retries, stats | `relay_server.py` | Done |
| Multimodal | Text, image URL, Base64 image | `providers.py` | Done |
| RAG support | MarkItDown, chunking, hybrid search, cited QA | `hub_rag.py`, `rag_cli.py` | Done |
| AI Search | 11 plugins, AI rewrite, crawl, cited answers | `hub_search.py`, `search_cli.py` | Done |
| Hub control | Tool registry, permission, audit, reload | `hub_*.py` | Done |
| Orchestration | DAG workflow, sub-agents, triggers | `hub_orchestrator.py` | Done |
| Sessions/events | Persistent sessions, SSE, task events | `hub_sessions.py` | Done |
| Protocol exits | HTTP, OpenAI-compatible, MCP, LingoFuse | `relay_server.py`, `hub_lf_server.py` | Done |
| Evaluation | Metrics, tracing, reports, quality gate | `hub_eval.py` | Done |
| Multilingual and MCP | 26 languages via pascal_c_to_mcp generator | `pascal_c_to_mcp`, separate clients | 26-language generation |
| Native desktop console | Lazarus + FPC LCL GUI | `desktop/` | Done |

### Nine-Stage Delivery Record

| Stage | Delivered capability | Surface | Status |
| --- | --- | --- | --- |
| 1 | Agent loop, tools, checkpoints | Python runtime | Done |
| 2 | Providers, relay, structured output | HTTP/OpenAI-compatible | Done |
| 3 | Hub tools, permission, audit, reload | Hub core | Done |
| 4 | Gateway retry, fallback, rate limit, tokens | Gateway | Done |
| 5 | DAG orchestration, sub-agents, triggers | Orchestration API | Done |
| 6 | TUI, Web, desktop console, auth | Multi-client UI | Done |
| 7 | Evaluation, tracing, reports, gates | Operations API | Done |
| 8 | Persistent multi-turn sessions | Session API | Done |
| 9 | Real-time events, MCP resources and prompts | SSE/RPC | Done |

## Architecture Overview

```mermaid
flowchart TB
    subgraph Clients["Agent clients (independent repos)"]
        A["PasAgent client"]
        B["C++ Agent client"]
        C["C# Agent client"]
        E["TypeScript / Go / Rust / Java / Python / Ruby / Dart / Nim / Elixir / Julia / Zig / Kotlin / R clients"]
        D["HTTP / Web console"]
    end
    subgraph ZAH["Z-AgentHub"]
        LF["hub_lf_server.py"]
        HTTP["HTTP / OpenAI-compatible"]
        MCP["MCP Server"]
        RT["HubRuntime"]
        LOOP["LocalAgent loop"]
        ORCH["Orchestration / sessions"]
        PROV["Provider gateway"]
        EVAL["Evaluation / audit"]
    end
    subgraph Models["Models and external tools"]
        LOCAL["Local model"]
        DS["DeepSeek"]
        OAI["OpenAI-compatible"]
        TOOLS["Tools / MCP client"]
    end
    LANG["26-language MCP providers<br/>pascal_c_to_mcp → Beacon ipc:agent"]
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

- Agent clients such as PasAgent, CppAgent, CsharpAgent, TsAgent, GoAgent, RustAgent, JavaAgent, PythonAgent, RubyAgent, DartAgent, NimAgent, ElixirAgent, JuliaAgent, ZigAgent, KotlinAgent, and RAgent are independent repositories consuming Z-AgentHub; on the tooling side, `pascal_c_to_mcp` covers 26 target languages. These are different dimensions.

## Agent Loop

```mermaid
flowchart LR
    U["User or client request"] --> S["Session and task context"]
    S --> M["Model decision"]
    M -->|"Text or image"| V["Multimodal assembly"]
    V --> M
    M -->|"Tool call"| T["Tool execution and policy"]
    T --> O["Observation"]
    O --> M
    M -->|"Final answer"| R["Structured result and events"]
    R --> C["Checkpoint / audit / metrics"]
```

## Providers and Multimodal

```mermaid
flowchart LR
    IN["Unified request"] --> CAP["Capability probe"]
    CAP --> V{"Has image"}
    V -->|"Yes"| MM["Multimodal message adapter"]
    V -->|"No"| TXT["Text message"]
    MM --> GW["Provider gateway"]
    TXT --> GW
    GW --> P1["Local provider"]
    GW --> P2["DeepSeek provider"]
    GW --> P3["OpenAI-compatible provider"]
    P1 --> OUT["Unified response / tool trace"]
    P2 --> OUT
    P3 --> OUT
```

## LingoFuse Server

Z-AgentHub itself is a LingoFuse server. `src/hub_lf_server.py` wraps the hub as a native LingoFuse IPC service. Concrete Pascal, C++, C#, TypeScript, Go, Rust, Java, Python, Ruby, Dart, Nim, Elixir, Julia, Zig, Kotlin, and R client projects stay outside this repository and connect through the same protocol.

```mermaid
flowchart LR
    subgraph ECO["Independent client repositories"]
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
    subgraph LF["LingoFuse native IPC"]
        EP["endpoint: ipc:z_agenthub"]
        APP["app: ZAgentHub"]
    end
    subgraph HUB["Z-AgentHub"]
        API["JSON call API"]
        RT["HubRuntime"]
        TASK["Tasks / sessions / workflows"]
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

- Default endpoint: `ipc:z_agenthub`; default app name: `ZAgentHub`; default config: `z_agenthub.json`.
- Common envelope: `{"ok", "status", "data", "error"}`; failures return structured errors instead of raw exceptions.
- Streaming events are fetched through `task_events` polling, complementing HTTP SSE.

### LingoFuse Core and Task APIs

| API | Purpose | Key input |
| --- | --- | --- |
| `service_info` | Service metadata and capabilities | None |
| `health` | Health check | None |
| `manifest` | Capability manifest | None |
| `tools` | Tool list | Optional filter |
| `call` | Generic hub API dispatch | `method`, `path`, `body` |
| `chat` | Chat call | `message`, `session_id` |
| `submit_task` | Submit async task | `prompt`, `agent`, `name` |
| `get_task` | Read task | `task_id` |
| `wait_task` | Wait for task | `task_id`, `timeout_s` |
| `cancel_task` | Cancel task | `task_id` |

### LingoFuse Session and Operations APIs

| API | Purpose | Key input |
| --- | --- | --- |
| `list_tasks` | List tasks | Optional status |
| `resume_task` | Resume task | `task_id` |
| `task_events` | Poll task events | `task_id`, `after` |
| `list_sessions` | List sessions | None |
| `create_session` | Create session | Optional title |
| `get_session` | Read session and messages | `session_id` |
| `delete_session` | Delete session | `session_id` |
| `session_messages` | Send message to session | `session_id`, `message` |
| `run_workflow` | Run workflow | `workflow`, `input` |
| `metrics` | Runtime metrics | None |
| `compat_matrix` | Compatibility matrix | None |
| `reload` | Hot reload config | Optional config path |

## 26-Language MCP Provider Ecosystem

The tool-integration language ceiling of Z-AgentHub is set by the `src/pascal_c_to_mcp` generator in [LingoFuse-Tools](https://github.com/PassByYou888/LingoFuse-Tools): one Pascal unit or C header declaration can emit MCP tool providers in any supported target language; providers register their tools through Beacon endpoint `ipc:agent` and are called by Z-AgentHub. The current GitHub `main` covers **26 target languages**.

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

- **Original four languages**: Pascal, Python, C++, C#.
- **22 added languages**: Rust, Node.js, TypeScript, Go, Java, Kotlin, Ruby, Dart, Swift, Zig, Nim, VB.NET, Elixir, Erlang, Julia, R, Fortran, Lean 4, Gleam, MoonBit, V, Odin.
- **Generation and verification boundary**: all 26 languages pass CLI generation smoke; the 22 added languages pass their own syntax or compile checks (TypeScript, Julia, and R at syntax level); runtime end-to-end is verified only for the Node.js calculator provider (`Add(5,7)=12`), and other added languages are not runtime-tested yet.
- **Machine-readable declaration**: the `manifest` field `mcp_provider_generators` lists the 26 languages, extensions, generator units, and source snapshot; `service_info` returns the language count and full list; `compat_matrix` reports 26 in `feature_support.mcp_provider_languages`.

## Sessions and Real-Time Events

```mermaid
sequenceDiagram
    participant C as LingoFuse client
    participant LF as hub_lf_server
    participant RT as HubRuntime
    participant S as Session store
    participant T as Task runner
    C->>LF: create_session
    LF->>RT: Create session
    RT->>S: Persist
    C->>LF: submit_task
    LF->>T: Run asynchronously
    loop Event polling
        C->>LF: task_events(task_id)
        LF-->>C: Incremental events
    end
    LF-->>C: Final result
    C->>LF: get_session
    LF-->>C: Multi-turn history
```

## Orchestration and Sub-Agents

```mermaid
flowchart TB
    G["Goal or trigger"] --> PLAN["Workflow plan"]
    PLAN --> N1["Node A"]
    PLAN --> N2["Node B"]
    N1 --> N3["Merge node"]
    N2 --> N3
    N3 --> SUB{"Need sub-agent"}
    SUB -->|"Yes"| SA["Parallel sub-agents"]
    SUB -->|"No"| DONE["Output and audit"]
    SA --> DONE
    DONE --> GATE["Quality gate and report"]
```

## RAG Information Support System

A built-in RAG (Retrieval-Augmented Generation) subsystem turns documents into a local, searchable, citable knowledge base. See the [RAG guide](docs/RAG_GUIDE_en.md) for full design and API details.

```mermaid
flowchart LR
    DOC["Word / PDF / HTML / MD"] --> MD["MarkItDown to Markdown"]
    MD --> CH["Heading-aware chunks + overlap"]
    CH --> VEC["/v1/embeddings vectors"]
    VEC --> KB[".z_agenthub/rag"]
    Q["Question"] --> HY["BM25 + dense hybrid search"]
    KB --> HY
    HY --> ANS["Answer with [n] citations"]
```

- **Markdown conversion**: prefers Microsoft's open-source MarkItDown (MIT) and falls back to a built-in converter; supports Word, PDF, HTML, Excel, PowerPoint, Markdown, and plain text.
- **Local store**: documents are deduplicated by SHA fingerprint; chunks keep heading paths and overlap; vectors and text stay under `.z_agenthub/rag`.
- **Hybrid retrieval**: `score = α·dense + (1-α)·bm25_norm`, default `α=0.65`; falls back to BM25 with a `degraded` note when embeddings are unavailable.
- **Multiple exits**: Hub `/api/rag/*`, relay `/v1/rag/*`, MCP tools `rag_search` / `rag_ingest` / `rag_list_documents` / `rag_convert_document`, and the `src/rag_cli.py` CLI.
- **Cited answers**: `/api/rag/ask` retrieves first, then answers with `[1]`, `[2]` mapping to titles and heading paths in `citations`.

| Endpoint | Role / Method | Purpose |
| --- | --- | --- |
| `/api/rag/status`, `/api/rag/documents` | viewer · GET | status and document list |
| `/api/rag/search` | viewer · POST | hybrid search |
| `/api/rag/ingest`, `/api/rag/convert` | operator · POST | ingest or convert only |
| `/api/rag/ask` | operator · POST | retrieve and generate a cited answer |
| `/api/rag/reindex`, `/api/rag/reset` | operator / admin | rebuild vectors, clear store |
| `/v1/rag/search`, `/v1/rag/status` | relay · GET/POST | relay retrieval for OpenAI-style clients |

The demo suite in `demo/rag/` ships 8 scripts, sample documents, and an evaluation set; it runs fully offline by default and reaches semantic retrieval plus cited answers once a local GPU embedding model and DeepSeek are connected:

![Z-AgentHub RAG report overview](docs/images/rag-overview.jpg)

| No. | Demo | What it shows |
| --- | --- | --- |
| 01 | `01_markitdown_convert.py` | MarkItDown on md, docx, pdf, html |
| 02 | `02_ingest_and_hybrid_search.py` | ingest, dedup, three retrieval modes |
| 03 | `03_hub_rag_api_demo.py` | full `/api/rag/*` flow |
| 04 | `04_deepseek_rag_qa_demo.py` | relay search plus DeepSeek cited answer |
| 05 | `05_rag_eval_demo.py` | Hit@1, Hit@3, MRR evaluation |
| 06 | `06_mcp_rag_tool_demo.py` | four `rag_*` tools over MCP JSON-RPC |
| 07 | `07_agent_uses_rag_demo.py` | agent decides to call `rag_search` |
| 08 | `08_rag_report_html.py` | one-page HTML report generator |

## AI Search Subsystem

A fully self-developed AI Search subsystem sits on top of the agent hub: 11 self-built plugins (Bing, 360, Quark, Baidu, DuckDuckGo, GitHub, arXiv, Hacker News, Stack Overflow, LimeTorrents magnet search and a generic magnet mirror scanner) run through one engine, AI query rewriting drives multi-recall, top hits are crawled while searching, and the final answer carries citations. Full design and API reference: [AI Search guide](docs/SEARCH_GUIDE_en.md).

```mermaid
flowchart LR
    Q["User request"] --> RW["Rewrite: rule / local LLM"]
    RW --> AGG["Parallel recall + RRF fusion"]
    AGG --> FETCH["Fetch top-N pages and extract text"]
    FETCH --> RANK["Chunk · BM25 · optional dense rerank"]
    RANK --> ANS["Cited answer with [n]"]
    SITE["Target site"] --> DISC["site: + sitemap + site links"]
    DISC --> FETCH
```

- **Self-built plugins**: `src/search_plugins/` uses only stdlib `urllib` and regex parsing, registered by kind (`web` / `api` / `magnet`); one failing engine only lands in `errors`.
- **Query rewriting**: rule mode (keyword split, synonyms, `filetype:`, bilingual gloss) and local-LLM mode (synonyms, neutral phrasing, complementary phrasings); a dead model falls back to rules.
- **Search and crawl**: fetcher with gzip, charset detection, TLS fallback and SSRF guard; readable-text extraction; paragraph-aware chunking; CJK bigram + English BM25 optionally blended with local embedding cosine similarity.
- **Site-scoped deep search**: `site:` operator + `sitemap.xml` / `robots.txt` + homepage same-domain links, then budgeted crawling, ranking and a cited answer.
- **Magnet search**: `limetorrents` parses result rows and detail pages for magnet links and infohashes; `magnet_meta` scans configurable mirrors.
- **Feedback**: records whether users look for info / doc / file / other, rating and comment, with per-intent, per-rating and per-engine statistics.
- **Many exits**: Hub `/api/search/*`, relay `/v1/search*`, seven Agent / MCP tools (`web_search`, `fetch_page`, `ai_search`, `site_search`, `search_plugins`, `search_history`, `search_feedback`) and `src/search_cli.py`.

| Endpoint | Role / method | Purpose |
| --- | --- | --- |
| `/api/search/status`, `/api/search/plugins` | viewer · GET | status, config, plugins, LLM probe |
| `/api/search/run` | viewer · POST | aggregated multi-engine search |
| `/api/search/fetch` | viewer · POST | fetch one page and extract text |
| `/api/search/feedback` | viewer · GET/POST | submit feedback, view statistics |
| `/api/search/history` | viewer · GET | recent search sessions |
| `/api/search/ai` | operator · POST | rewrite, crawl, rank, cited answer |
| `/api/search/site` | operator · POST | site-scoped deep search |
| `/v1/search/status`, `/v1/search` | relay · GET/POST | unified exit, `mode=raw/ai/site` |

The demo suite in `demo/search/` (8 scripts + shared helper + README) has been run end to end:

![Z-AgentHub AI search cited answer](docs/images/search-ai-answer.jpg)

| No. | Demo | What it shows |
| --- | --- | --- |
| 01 | `01_plugins_catalog.py` | 11 plugins by kind and LLM probe |
| 02 | `02_multi_engine_search.py` | parallel engines, dedupe, RRF, error isolation |
| 03 | `03_query_rewrite.py` | rule rewrite vs local-LLM rewrite |
| 04 | `04_fetch_chunk_rank.py` | fetch, extract, chunk, BM25 ranking |
| 05 | `05_ai_search_answer.py` | full AI search with cited answer |
| 06 | `06_site_deep_search.py` | site-scoped deep search |
| 07 | `07_magnet_search.py` | magnet search plugins |
| 08 | `08_hub_search_api_demo.py` | Hub routes, 403 role check, relay gateway |

## llama.cpp Runtime Hosting and Parameter System

Z-AgentHub hosts llama.cpp (`llama-server`) natively: 282 startup options are normalized into a queryable, validated catalog; every launch goes through planning, ecosystem translation and a managed process; and OpenAI-extension request fields are rewritten by a request-side compatibility layer.

- Catalog: `src/llama_options.py` covers 282 options, 360 long names and short aliases, and 174 environment variables, with type, enum choices, default, category, Chinese/English summary and deprecated/removed/sensitive/repeatable flags.
- Runtime hosting: `src/hub_llama.py` handles GGUF metadata parsing, model scanning with shard/mmproj pairing, hardware probing, VRAM and KV-cache estimation, 11 built-in presets, merge priority and exclusion checks, command redaction, process start/stop/restart/status/logs and optional auto-restart.
- Ecosystem translation: `translate_compat` maps parameter names from LM Studio, Ollama, llama-cpp-python and vLLM; fields with no direct equivalent are listed in `unmapped` with reasons.
- Request compatibility: `src/llama_request_params.py` whitelists OpenAI-extension fields, rewrites aliases such as `repetition_penalty`, `max_completion_tokens`, `id_slot` and `reasoning_effort`, and forwards them through Hub, Relay, LocalAgent and the GPU vision bridge.
- API and CLI: `/api/llama/*` exposes options/compat/presets/status/devices/models/logs/inspect/plan/translate/start/stop/restart; `src/llama_cli.py` offers matching subcommands.
- Verification: 45 dedicated unit tests cover the catalog, translation, request compatibility, GGUF parsing, memory estimation, plan validation, process lifecycle and HTTP routes; a live CPU-environment check with a real `llama-server` covered plan, start, health, model list, non-streaming and streaming chat, and stop.

See the [llama.cpp runtime guide](docs/LLAMA_CPP_RUNTIME_en.md) for the full `llama` config section, presets, merge priority, compatibility maps and endpoints.

## Quick Start

Python 3.10 or newer is required. The core runtime uses only the standard library; native LingoFuse IPC also requires the LingoFuse runtime library.

```powershell
Copy-Item z_agenthub.example.json z_agenthub.json
$env:Z_AGENTHUB_ADMIN_TOKEN = "change-me-admin"
$env:Z_AGENTHUB_OPERATOR_TOKEN = "change-me-operator"
$env:Z_AGENTHUB_VIEWER_TOKEN = "change-me-viewer"
python src/z_agenthub.py --config z_agenthub.json --check
python src/z_agenthub.py --config z_agenthub.json --manifest
python src/z_agenthub.py --config z_agenthub.json --prompt "Hello, describe your capabilities"
```

Start the HTTP service and LingoFuse server:

```powershell
python src/hub_server.py --config z_agenthub.json --host 127.0.0.1 --port 8765
python src/hub_lf_server.py --config z_agenthub.json --once
python src/hub_lf_server.py --config z_agenthub.json
```

Run tests:

```powershell
python -X utf8 -m unittest discover -s tests
```

### Native Desktop Console (Lazarus + FPC)

`desktop/` provides a native LCL desktop console with the same dark visual language as the Web admin console (deep navy, layered cards, amber primary actions, status pills, and 26 language badges). It is built for daily use without typing commands: click “一键部署并启动” to check and start the local service, chat with the agent on “智能对话”, and inspect live logs or edit `z_agenthub.json` on “服务日志” / “设置”.

![Z-AgentHub native desktop console](docs/images/desktop-gui-overview.png)

Build and run:

```powershell
pmmake pmmake.pms --build --mode=Release
.\bin\ZAgentHub.Desktop.exe
```

See [Native Desktop Console](docs/DESKTOP_GUI_en.md) for click paths, configuration policy, and real-run screenshots.

## Repository Layout

- `src/`: 35 top-level Python core modules for the agent, providers, relay, hub, RAG (`hub_rag.py`, `rag_cli.py`), AI Search (`hub_search.py`, `search_cli.py`, `search_plugins/`), and LingoFuse server.
- `src/lingofuse/`: bundled LingoFuse Python runtime bindings and JSON repair utility.
- `src/console_assets/`: Web console static assets.
- `desktop/`: native Lazarus + FPC desktop console sources (Form Designer `.lfm` plus `.pas` logic) and the `pmmake.pms`-generated project file.
- `demo/rag/`: 8 reproducible RAG demos, sample documents, evaluation set, and README.
- `demo/search/`: 8 reproducible AI Search demos, shared helper `_common.py`, and README.
- `tests/`: 16 test modules covering core, gateway, orchestration, sessions, security, MCP, RAG, AI Search, and LF IPC.
- `benchmarks/`: repeatable smoke benchmark inputs.
- `docs/`: architecture, LingoFuse server, client integration, deployment, GPU, RAG guide, AI Search guide, and navigation docs.
- `assets/`: project banner, maturity snapshot, and 26-language MCP provider coverage diagram.
- `LICENSES/`: license texts and third-party notices.

## Documentation

- [Architecture](docs/ARCHITECTURE_en.md)
- [LingoFuse Server API](docs/LINGOFUSE_SERVER_en.md)
- [Multilingual Client Integration](docs/CLIENT_INTEGRATION_en.md)
- [Deployment and Security](docs/DEPLOYMENT_en.md)
- [Native Desktop Console](docs/DESKTOP_GUI_en.md)
- [RAG Information Support Guide](docs/RAG_GUIDE_en.md)
- [AI Search Subsystem Guide](docs/SEARCH_GUIDE_en.md)
- [Documentation Index](docs/README.md)
- [Chinese README](README.md)

## Verification and Evidence

- Unit and integration tests: `python -X utf8 -m unittest discover -s tests`, 239 tests, including 45 llama.cpp runtime tests in `tests/test_hub_llama.py`, 33 RAG tests in `tests/test_hub_rag.py` and 40 offline AI Search tests in `tests/test_hub_search.py` (plugin parsers, multi-engine dedupe and RRF, rewriting, crawl and ranking, SSRF guard, site deep search, API roles).
- RAG field run: a local GPU embedding model (768 dimensions) completed ingestion and hybrid retrieval with Hit@1 = 1.000 on the evaluation set; both the local model and DeepSeek produced cited answers, and DeepSeek autonomously called `rag_search` through the relay; see the [RAG guide](docs/RAG_GUIDE_en.md).
- AI Search field run: Bing, 360, Quark, LimeTorrents and four API sources answered live; the local model produced AI rewrites, dense reranking and cited answers; site deep search crawled 6 Python documentation pages and returned 5 hits; Hub `/api/search/*` and relay `/v1/search*` were exercised end to end; see the [AI Search guide](docs/SEARCH_GUIDE_en.md).
- Native LingoFuse IPC: `tests/test_hub_lf_server.py` verifies service info, health, manifest, session CRUD, generic call, and error envelope.
- Manifest contract: `hub_contracts.py` and `hub_config.py` declare the `lingofuse_server` section and the `lingofuse-server` interface.
- Model note: no model weights or API keys are bundled; real quality depends on the configured local or remote provider.

## Boundaries and Known Limits

- This repository does not include the LingoFuse-Tools MCP generator source; the 26-language support declaration comes from the `pascal_c_to_mcp` snapshot in the separate LingoFuse-Tools repository.
- The 26-language coverage is a generator-layer claim; the 22 added languages pass their own syntax or compile checks, and runtime end-to-end is measured only for the Node.js generated provider.
- This repository does not include the concrete projects of each official client, nor a `zCore` language implementation.
- Native LingoFuse IPC requires an external LingoFuse runtime library; HTTP, MCP, CLI, and core tests still work without it.
- Vision quality, context length, and tool calling quality depend on the selected model; this project owns protocol and runtime orchestration.
- Production deployments must enable authentication, token rotation, and TLS reverse proxying; `--no-auth` is for trusted local debugging only.
- Evaluation reports and quality gates compare regressions; they make no business outcome or investment promise.
- RAG retrieval and answer quality depend on the connected embedding and chat models; without MarkItDown, Office and PDF files fall back to plain-text extraction; remote embedding or chat services receive retrieved chunk text, so choose backends by data sensitivity.
- AI Search depends on search-engine result page layouts; layout changes surface as plugin errors or fewer hits; Baidu without cookies often hits a verification wall; loopback and private addresses are refused by default (`allow_private_net` is for local tests only); respect target sites' `robots.txt` and terms and do not scrape at high frequency.

## License and Legal Risk Self-Assessment (Read Before Use)

- License: MIT. Commercial use, modification, and redistribution are allowed with copyright and license notices preserved.
- Third-party code: `src/lingofuse/` comes from the LingoFuse project; `json_repair` is an MIT third-party implementation. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and `LICENSES/`.
- Optional third-party tool: RAG document conversion prefers Microsoft's open-source MarkItDown (MIT); it is not bundled here and must be installed separately under its own license.
- Model compliance: verify model licenses, terms of service, cross-border data rules, and content safety requirements before connecting any local or remote model.
- Data and privacy: sessions, memory, audit, tasks, and traces stay in the configured workspace; configure access control, backups, and redaction before deployment.
- Generated content: review model output and tool execution results; do not use high-impact decisions without human review.
- Secure execution: tool commands, out-of-workspace access, and external MCP services are policy-governed; keep least privilege in production.
- Risk assessment: users must evaluate legal, security, privacy, and operational risks for their own domain; the author accepts no indirect liability.

## Project Dependencies

- Core runtime depends on the Python standard library, Python 3.10 or newer.
- Model access depends on local or remote OpenAI-compatible, DeepSeek, or other HTTP model services.
- LingoFuse server depends on the LingoFuse native runtime library and Python bindings; protocol is native LingoFuse JSON call.
- Multilingual clients (PasAgent, CppAgent, CsharpAgent, TsAgent, GoAgent, RustAgent, JavaAgent, PythonAgent, RubyAgent, DartAgent, NimAgent, ElixirAgent, JuliaAgent, ZigAgent, KotlinAgent, RAgent, etc.) are independent repositories and are not distributed here.
- MCP tool provider generation depends on `pascal_c_to_mcp` in the separate LingoFuse-Tools repository; this repository only declares and consumes its generated output and metadata.
- RAG document conversion optionally depends on MarkItDown (`pip install "markitdown[all]"`); without it the built-in converter is used and the core runtime stays standard-library only.
- The repository bundles no model weights, API keys, or third-party service accounts.

## Project Statistics

### Technical Composition

- Python agent runtime: loop, tools, memory, plan, checkpoints, multimodal input, provider gateway, and relay.
- Application hub: registry, permissions, audit, orchestration, sessions, triggers, evaluation, HTTP/TUI console, and MCP server.
- RAG support: MarkItDown document conversion, heading-aware chunking, BM25 + dense hybrid retrieval, cited answers, and 4 agent tools.
- AI Search: 11 self-built plugins (Bing, 360, Quark, Baidu, DuckDuckGo, GitHub, arXiv, HN, Stack Overflow, magnets), AI query rewriting, search-plus-crawl, cited answers, site deep search, feedback, and 7 agent tools.
- LingoFuse server: native IPC adapter, stable API surface, and multilingual client protocol.
- Multilingual MCP tool providers: LingoFuse-Tools `pascal_c_to_mcp` covers 26 target languages and registers through Beacon `ipc:agent`.
- Ecosystem boundary: client projects and language runtimes remain independent for future extension.

### Code Size

- Core source: 35 top-level Python files, about 26,724 lines (plus 4 files / 1,029 lines in `src/search_plugins/`).
- Tests: 16 Python files, about 9,017 lines.
- Demo suites: `demo/rag/` 9 Python files about 1,262 lines; `demo/search/` 9 Python files, 763 lines.
- LingoFuse Python bindings: 37 files, about 649 KB, with about 16,701 Python lines.
- Documentation and diagrams: bilingual README, topic and index docs, Mermaid diagrams, SVG diagrams, and JPG screenshots.

### Assumed AI Regeneration Cost

This is a rough reconstruction estimate, not a quote or commitment.

- About 22,700 lines of core and test code correspond to roughly 270k to 380k output tokens.
- Including reviews, fixes, tests, and docs, input tokens are roughly 4 to 8 times output tokens.
- With agent orchestration and automated tests, pure code reconstruction takes about 7 to 13 effective hours; real model integration is extra.
- Manual line-by-line development and testing for the same scope takes substantially more person-days.

## About the Author

**Lao Zhang (PassByYou888)** — author of Pascal and C++ toolchains, LingoFuse cross-language interfaces, and Z-series open-source projects. Focused on cross-language interoperability, agent runtimes, and engineering automation.

- GitHub: [PassByYou888](https://github.com/PassByYou888)
- Gitee: [passbyyou888](https://gitee.com/passbyyou888)
- Email: passbyyou888@outlook.com

If Z-AgentHub helps your agent application or multilingual integration, Stars, Issues, and Pull Requests are welcome.

<!-- ZMODELS:START -->
## Available Models (ModelScope PassByYou888)

The local models used by this project are hosted by [PassByYou888](https://www.modelscope.cn/organization/PassByYou888) on ModelScope (17 applicable models). See [MODELS.md](MODELS.md) for each model's role in this project, upstream origin, license and download command. Web archive: [zpascal.net/models.html](https://zpascal.net/models.html).

Applicable models: `qwen3-4b-instruct-2507-gguf`, `qwen3.5-9b-gguf`, `qwen3-vl-4b-instruct-gguf`, `qwen3-vl-8b-instruct-gguf`, `qwen2.5-vl-7b-instruct-gguf`, `nomic-embed-text-v1.5-gguf`, `bge-m3-gguf`, `bge-reranker-v2-m3-gguf`, `bge-large-zh-v1.5-gguf`, `qwen3-embedding-0.6b-gguf`, `chinese-clip-vit-base-patch16`, `qwen3-8b-gguf`, `qwen3-0.6b-gguf`, `qwen2.5-vl-3b-instruct-gguf`, `emotion2vec-plus-large`, `qwen2.5-coder-7b-instruct-gguf`, `qwen3-reranker-0.6b-gguf`
<!-- ZMODELS:END -->
