# LingoFuse Server API

`src/hub_lf_server.py` exposes Z-AgentHub as a native LingoFuse IPC server. Multilingual clients call a stable JSON API through LingoFuse bindings without embedding Python.

## Default Contract

| Item | Default | Note |
| --- | --- | --- |
| Transport | `lingofuse-ipc` | Native LingoFuse IPC |
| Endpoint | `ipc:z_agenthub` | Override with `--endpoint` |
| App name | `ZAgentHub` | Override with `--app-name` |
| Config | `z_agenthub.json` | Override with `--config` |
| Protocol | `lf-json-call` | JSON object input and output |
| Auth | Bearer token | `--no-auth` for local debug only |
| Streaming | `task_events` polling | Poll by task ID |

## Start and Self-Check

```powershell
python src/hub_lf_server.py --config z_agenthub.json --once
python src/hub_lf_server.py --config z_agenthub.json
python src/hub_lf_server.py --config z_agenthub.json --endpoint ipc:z_agenthub --app-name ZAgentHub
```

## Response Envelope

```json
{
  "ok": true,
  "status": 200,
  "data": {},
  "error": null
}
```

On failure, `ok` is `false`, `error` is a string, and `status` carries a semantic status code. Authentication failures, validation failures, missing resources, and runtime errors all use this envelope.

## Client Example

```python
from lingofuse import AppTarget

target = AppTarget("ZAgentHub")
info = target.call("service_info", {})
health = target.call("health", {})
manifest = target.call("manifest", {})
```

With authentication enabled, pass the token in the payload:

```python
result = target.call("create_session", {"title": "demo", "token": admin_token})
```

Pascal, C++, and C# clients use their own LingoFuse bindings with the same app name, API names, and JSON shapes.

## Core and Task APIs

| API | Purpose | Key input |
| --- | --- | --- |
| `service_info` | Service metadata | None |
| `health` | Health check | None |
| `manifest` | Capability manifest | None |
| `tools` | Tool list | Optional filter |
| `call` | Generic hub API dispatch | `method`, `path`, `body` |
| `chat` | Chat call | `message`, `session_id` |
| `submit_task` | Submit async task | `prompt`, `agent`, `name` |
| `get_task` | Read task | `task_id` |
| `wait_task` | Wait for task | `task_id`, `timeout_s` |
| `cancel_task` | Cancel task | `task_id` |

## Session and Operations APIs

| API | Purpose | Key input |
| --- | --- | --- |
| `list_tasks` | List tasks | Optional `status`, `limit` |
| `resume_task` | Resume task | `task_id` |
| `task_events` | Poll task events | `task_id`, `after` |
| `list_sessions` | List sessions | None |
| `create_session` | Create session | Optional `title`, `agent` |
| `get_session` | Read session and messages | `session_id` |
| `delete_session` | Delete session | `session_id` |
| `session_messages` | Send message to session | `session_id`, `message` |
| `run_workflow` | Run workflow | `workflow`, `input` |
| `metrics` | Runtime metrics | None |
| `compat_matrix` | Compatibility matrix | None |
| `reload` | Hot reload config | Optional `config_path` |

## Payload Examples

```json
{
  "prompt": "Summarize the current workspace",
  "agent": "default",
  "name": "lf-demo",
  "token": ""
}
```

```json
{"task_id": "task-xxx", "after": 0, "token": ""}
```

```json
{"method": "GET", "path": "/api/tools", "body": {}, "token": ""}
```

Error envelope example:

```json
{
  "ok": false,
  "status": 404,
  "data": null,
  "error": "task not found: missing-task"
}
```

## MCP Provider Language Coverage

The `manifest` field `mcp_provider_generators` declares the current snapshot of the tool-side MCP tool provider generator: it comes from `src/pascal_c_to_mcp` in GitHub `PassByYou888/LingoFuse-Tools` (`main` commit `dbcf2a6a0373f00d1a138493e9bb9c3a6edcbbd3`, tree `566443e684c2b759844e8f4c29eec61a4be9daa0`, checked 2026-12-23) and covers 26 target languages.

- Original four: Pascal, Python, C++, C#.
- 22 added languages: Rust, Node.js, TypeScript, Go, Java, Kotlin, Ruby, Dart, Swift, Zig, Nim, VB.NET, Elixir, Erlang, Julia, R, Fortran, Lean 4, Gleam, MoonBit, V, Odin.
- `service_info` returns `mcp_provider_language_count: 26` and the full `mcp_provider_languages` list.
- `compat_matrix` reports 26 in `feature_support.mcp_provider_languages` and `pascal_c_to_mcp` in `feature_support.mcp_provider_generator`.
- Boundary: all 26 targets can generate providers; the 22 added languages pass their own syntax or compile checks (TypeScript, Julia, and R at syntax level); runtime end-to-end is verified only for Node.js, and other added languages are not runtime-tested yet.

## Security and Limits

- With `deployment.auth.enabled`, every LingoFuse request checks the payload `token`.
- `--no-auth` is only for trusted local debugging; never expose it to a network.
- Streaming uses `task_events` polling; HTTP additionally provides SSE.
- Native LingoFuse IPC requires the external LingoFuse runtime library.
- `tests/test_hub_lf_server.py` covers service info, health, manifest, session CRUD, generic call, and error envelope.
- The 26-language coverage comes from the LingoFuse-Tools `pascal_c_to_mcp` generator layer; runtime end-to-end is verified only for Node.js, while other added languages stop at syntax or compile checks.