# Z-AgentHub

> **Z-series open-source navigation**: this project is part of the Z-series open-source ecosystem. Project entry [github.com/PassByYou888/Z-AgentHub](https://github.com/PassByYou888/Z-AgentHub) · Capability and download overview [zpascal.net](https://zpascal.net/) · Desktop workbench [Z-Studio](https://zpascal.net/zstudio.html) · GitHub [@PassByYou888](https://github.com/PassByYou888) · Feedback [Issues](https://github.com/PassByYou888/Z-AgentHub/issues)

> Chinese version: [README.md](README.md) | English version: [README_en.md](README_en.md)

![Z-AgentHub](assets/z-agenthub-banner-v111.svg)

**Mature Python Agent Hub & LingoFuse Agent Server**

Z-AgentHub is a mature, directly runnable Python agent runtime delivered through nine completed engineering stages. It includes a full agent loop, unified model providers and relay gateway, image multimodal input, persistent chat sessions, DAG orchestration, sub-agents, triggers, MCP server, authentication and audit, evaluation and operations. It is also a native LingoFuse server that exposes one stable JSON call surface to independent Pascal, C++, C#, TypeScript, Go, Rust, Java, Python, Ruby, Dart, Nim, Elixir, Julia, Zig, Kotlin, R, and other agent clients, and it ships a native Lazarus + FPC desktop console for one-click deploy/start/stop, status and logs, live chat, and configuration editing. **On the tool-integration side, LingoFuse-Tools `pascal_c_to_mcp` covers MCP tool provider generation for 26 target languages**: Pascal, Python, C++, C#, Rust, Node.js, TypeScript, Go, Java, Kotlin, Ruby, Dart, Swift, Zig, Nim, VB.NET, Elixir, Erlang, Julia, R, Fortran, Lean 4, Gleam, MoonBit, V, and Odin.

![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB)
![Version 1.1.1](https://img.shields.io/badge/version-1.1.1-0b6bcb)
![Tests 110/110](https://img.shields.io/badge/tests-110%2F110-2e7d32)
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
- **Verified engineering**: 110 tests pass, including a real LingoFuse IPC round trip.

![Z-AgentHub maturity overview](assets/z-agenthub-maturity-v111.svg)

### Capability Matrix

| Domain | Core capability | Main module | Status |
| --- | --- | --- | --- |
| Agent core | Tool loop, memory, plan, checkpoints | `local_agent.py` | Done |
| Providers | Local, DeepSeek, OpenAI-compatible | `providers.py` | Done |
| Relay | Unified entry, routing, retries, stats | `relay_server.py` | Done |
| Multimodal | Text, image URL, Base64 image | `providers.py` | Done |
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

- `src/`: 26 Python core modules for the agent, providers, relay, hub, and LingoFuse server.
- `src/lingofuse/`: bundled LingoFuse Python runtime bindings and JSON repair utility.
- `src/console_assets/`: Web console static assets.
- `desktop/`: native Lazarus + FPC desktop console sources (Form Designer `.lfm` plus `.pas` logic) and the `pmmake.pms`-generated project file.
- `tests/`: 12 test modules covering core, gateway, orchestration, sessions, security, MCP, and LF IPC.
- `benchmarks/`: repeatable smoke benchmark inputs.
- `docs/`: architecture, LingoFuse server, client integration, deployment, and navigation docs.
- `assets/`: project banner, maturity snapshot, and 26-language MCP provider coverage diagram.
- `LICENSES/`: license texts and third-party notices.

## Documentation

- [Architecture](docs/ARCHITECTURE_en.md)
- [LingoFuse Server API](docs/LINGOFUSE_SERVER_en.md)
- [Multilingual Client Integration](docs/CLIENT_INTEGRATION_en.md)
- [Deployment and Security](docs/DEPLOYMENT_en.md)
- [Native Desktop Console](docs/DESKTOP_GUI_en.md)
- [Documentation Index](docs/README.md)
- [Chinese README](README.md)

## Verification and Evidence

- Unit and integration tests: `python -X utf8 -m unittest discover -s tests`, **110 / 110 passed**.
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

## License and Legal Risk Self-Assessment (Read Before Use)

- License: MIT. Commercial use, modification, and redistribution are allowed with copyright and license notices preserved.
- Third-party code: `src/lingofuse/` comes from the LingoFuse project; `json_repair` is an MIT third-party implementation. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and `LICENSES/`.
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
- The repository bundles no model weights, API keys, or third-party service accounts.

## Project Statistics

### Technical Composition

- Python agent runtime: loop, tools, memory, plan, checkpoints, multimodal input, provider gateway, and relay.
- Application hub: registry, permissions, audit, orchestration, sessions, triggers, evaluation, HTTP/TUI console, and MCP server.
- LingoFuse server: native IPC adapter, stable API surface, and multilingual client protocol.
- Multilingual MCP tool providers: LingoFuse-Tools `pascal_c_to_mcp` covers 26 target languages and registers through Beacon `ipc:agent`.
- Ecosystem boundary: client projects and language runtimes remain independent for future extension.

### Code Size

- Core source: 26 Python files, about 16,857 lines.
- Tests: 12 Python files, about 5,839 lines.
- LingoFuse Python bindings: 37 files, about 649 KB, with about 16,701 Python lines.
- Documentation and diagrams: bilingual README, eight topic docs, Mermaid diagrams, and three static SVG images.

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
