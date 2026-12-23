# Z-AgentHub Architecture

Z-AgentHub is a mature Python agent application hub and LingoFuse server. This document covers layers, agent loop, provider gateway, orchestration, sessions, storage, and extension boundaries.

## Design Goals

- Application hub first: unify models, tools, sessions, orchestration, auth, evaluation, and protocol exits.
- Stable protocol, decoupled languages: expose one JSON call contract over LingoFuse; Pascal, C++, and C# clients evolve separately.
- Offline by default: core runtime uses only the Python standard library.
- Observable and recoverable: checkpoints, persisted tasks, tracing, audit, and quality gates cover execution.

## Layered Architecture

```mermaid
flowchart TB
    subgraph EDGE["Entry layer"]
        CLI["CLI / TUI"]
        HTTP["HTTP / Web"]
        LF["LingoFuse server"]
        RELAY["Relay server"]
        MCP["MCP server"]
    end
    subgraph CORE["Hub core"]
        RT["hub_runtime.py"]
        CTX["hub_context.py"]
        POL["hub_policy.py"]
        AUTH["hub_auth.py"]
        EV["hub_events.py"]
    end
    subgraph AGENT["Agent and orchestration"]
        LA["local_agent.py"]
        TOOLS["agent_tools.py"]
        ORCH["hub_orchestrator.py"]
        SESS["hub_sessions.py"]
        TRIG["hub_triggers.py"]
        CHK["hub_checkpoint.py"]
    end
    subgraph MODEL["Models and tools"]
        PROV["providers.py"]
        GW["relay_gateway.py"]
        LANG["language_middleware.py"]
    end
    subgraph OPS["Operations"]
        EVAL["hub_eval.py"]
        SEC["hub_secrets.py"]
        EXEC["hub_execution.py"]
    end
    EDGE --> CORE
    CORE --> AGENT
    AGENT --> MODEL
    CORE --> OPS
```

## Module Responsibilities

| Module | Responsibility | Key point |
| --- | --- | --- |
| `z_agenthub.py` | CLI, interactive mode, tasks, workflows | Check, manifest, replay |
| `hub_runtime.py` | Runtime assembly | Registry, policy, orchestration |
| `local_agent.py` | Agent loop | Tools, memory, plan, images |
| `agent_tools.py` | Built-in and workspace tools | File, command, policy checks |
| `providers.py` | Provider adapters | Local, DeepSeek, OpenAI-compatible |
| `relay_server.py` | OpenAI-compatible relay | Routing, streaming, stats |
| `relay_gateway.py` | Gateway resilience | Retry, fallback, rate limit, tokens |
| `hub_lf_server.py` | Native LingoFuse server | Stable API surface, error envelope |
| `hub_contracts.py` | Stable contracts and capability manifest | 26-language MCP provider generator metadata |
| `hub_orchestrator.py` | DAG orchestration and sub-agents | Parallel nodes, cancel, resume |
| `hub_sessions.py` | Persistent sessions | History, clear, rename |
| `hub_server.py` | HTTP API, SSE, Web console | Auth, tenants, MCP HTTP |
| `hub_mcp_server.py` | MCP tools, resources, prompts | stdio and HTTP transports |
| `hub_eval.py` | Evaluation, tracing, reports, gates | Baselines and regression gates |

## Agent Loop

```mermaid
flowchart TB
    START["Task and context"] --> LOAD["Load rules, memory, plan, checkpoint"]
    LOAD --> LOOP["Model decision"]
    LOOP --> HAS{"Tool call"}
    HAS -->|"Yes"| CHECK["Policy and approval check"]
    CHECK --> RUN["Execute tool"]
    RUN --> OBS["Observation and audit"]
    OBS --> LIMIT{"Step or termination limit"}
    LIMIT -->|"No"| LOOP
    LIMIT -->|"Yes"| END["Checkpoint and final result"]
    HAS -->|"No"| END
```

## Providers and Multimodal

```mermaid
flowchart LR
    REQ["Unified request"] --> CAP["Capability probe"]
    CAP --> MSG{"Message shape"}
    MSG -->|"Text"| T["Text message"]
    MSG -->|"Images"| M["Multimodal message"]
    T --> GW["relay_gateway"]
    M --> GW
    GW --> LOCAL["Local model"]
    GW --> DS["DeepSeek"]
    GW --> OAI["OpenAI-compatible"]
    GW --> FB["Fallback and limits"]
```

## Orchestration and Sessions

```mermaid
flowchart LR
    TRIG["Time, event, or manual trigger"] --> PLAN["Workflow"]
    PLAN --> DAG["DAG scheduler"]
    DAG --> NODE["Node or sub-agent"]
    NODE --> EVT["Task events"]
    EVT --> STORE["Task store and audit"]
    STORE --> METRIC["Metrics, trace, gate"]
```

- Workflows support sequential, parallel, conditional nodes and variables.
- Sub-agents keep isolated context and can be started by the default agent or workflows.
- Sessions persist message history for HTTP, Web, CLI, and LingoFuse clients.
- HTTP exposes SSE task events; LingoFuse clients poll `task_events`.

## Storage Layout

| Item | Default location | Purpose |
| --- | --- | --- |
| Memory | `.z_agenthub/memory.jsonl` | Long-term memory entries |
| Plan | `.z_agenthub/plan.json` | Plan state |
| Audit | `.z_agenthub/audit.jsonl` | Tool and policy audit |
| Checkpoints | `.z_agenthub/checkpoints` | File rollback points |
| Tasks | `.z_agenthub/tasks` | Orchestration task state |
| Sessions | `.z_agenthub/sessions` | Multi-turn chat history |
| Triggers | `.z_agenthub/triggers.json` | Trigger state |
| Traces | `.z_agenthub/traces.jsonl` | Structured execution traces |
| Reports | `.z_agenthub/reports` | Evaluation and gate reports |

## Protocol Surfaces

| Surface | Use case | Auth | Events |
| --- | --- | --- | --- |
| CLI / TUI | Local automation and debugging | Local permissions | Terminal output |
| HTTP API | Web console and integrations | Bearer token | SSE or polling |
| OpenAI relay | Existing OpenAI clients | Provider config | Streaming |
| MCP Server | Agent tools and resources | Bearer token | MCP protocol |
| LingoFuse IPC | Pascal, C++, C# clients | Optional token | `task_events` polling |

## Extension Boundaries

- Add providers by implementing the unified request, response, capability, and stream contract.
- Add tools or MCP servers through the hub registry and policy checks.
- Add workflows or sub-agents through configuration without changing the scheduler.
- Add languages through the stable LingoFuse JSON call contract and independent client repositories.
- Connect MCP tool providers by generating one of the 26 target languages with LingoFuse-Tools `pascal_c_to_mcp` and registering through Beacon `ipc:agent`; the language ceiling is set by generator coverage without core changes.

## Non-Goals and Limits

- This repository does not include Pascal, C++, or C# client projects or a `zCore` implementation.
- No model weights or API keys are bundled; model quality is provider-dependent.
- The 26-language coverage is a generator-layer declaration; runtime end-to-end is verified only for Node.js, and other added languages stop at syntax or compile checks.
- Vision and tool capabilities depend on the configured provider and runtime environment.