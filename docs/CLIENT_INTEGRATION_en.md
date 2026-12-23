# Multilingual Client Integration

Z-AgentHub is a LingoFuse server, not a client bundle. PasAgent, CppAgent, CsharpAgent, and other clients are independent projects that connect to one Z-AgentHub instance through the same protocol.

## Topology

```mermaid
flowchart TB
    subgraph REPOS["Independent client repositories"]
        PA["PasAgent"]
        CPP["CppAgent"]
        CS["CsharpAgent"]
    end
    subgraph BIND["Client LingoFuse bindings"]
        P1["Pascal binding"]
        P2["C++ binding"]
        P3["C# binding"]
    end
    subgraph SERVER["Z-AgentHub server"]
        EP["ipc:z_agenthub"]
        APP["ZAgentHub"]
        HUB["HubRuntime"]
    end
    PA --> P1 --> EP
    CPP --> P2 --> EP
    CS --> P3 --> EP
    EP --> APP --> HUB
```

## Responsibilities

- Clients own UI, interaction, local tool wrappers, and language-side message assembly.
- Clients load LingoFuse bindings and call app `ZAgentHub` over JSON APIs.
- Clients render task events and final results according to the shared contract.
- Clients maintain their own build, release, versioning, and license files.
- Clients do not embed the Python runtime or depend on private server files.

## Minimal Integration Flow

1. Start the Z-AgentHub LingoFuse server and verify `--once` succeeds.
2. Add the LingoFuse binding and runtime library to the client project.
3. Connect to `ZAgentHub`, then call `service_info`, `health`, and `manifest`.
4. Create a session and send a message with `chat`, or submit an independent task.
5. Poll `task_events` with the latest `seq` until the task closes.
6. Read history with `get_session` and render the result.
7. Handle the error envelope whenever `ok` is false.

## Sequence

```mermaid
sequenceDiagram
    participant C as Multilingual client
    participant LF as LingoFuse IPC
    participant S as Z-AgentHub
    C->>LF: AppTarget("ZAgentHub")
    C->>S: service_info
    S-->>C: version, APIs, auth state
    C->>S: health
    S-->>C: runtime health
    C->>S: create_session
    S-->>C: session_id
    C->>S: chat(message, session_id)
    S-->>C: task_id
    loop Event polling
        C->>S: task_events(task_id, after)
        S-->>C: events, closed
    end
    C->>S: get_session(session_id)
    S-->>C: history and summary
```

## Role Matrix

| Role | View state | Session access | Submit tasks | Manage config |
| --- | --- | --- | --- | --- |
| viewer | Yes | Read only | No | No |
| operator | Yes | Yes | Yes | No |
| admin | Yes | Yes | Yes | Yes |

## Event Polling Guidance

- Start with `after` set to `0`.
- Use the last event `seq` as the next `after` value.
- Stop polling when `closed` is true.
- Use a 100 to 500 millisecond interval with an overall timeout and cancel path.
- Cancelled tasks still expose final status and existing events.

## Error Handling

| Case | Envelope status | Client action |
| --- | --- | --- |
| Missing parameter | 400 | Fix request, do not retry |
| Auth failure | 401/403 | Prompt login or check token |
| Missing resource | 404 | Clear local session or task ref |
| Internal error | 500 | Log and retry with a limit |
| Server unavailable | Connection error | Ask user to start LF server |

## Version Policy

- Read `service_info` and `manifest` on startup and verify compatibility.
- API names stay stable; new fields are additive and clients ignore unknown fields.
- Breaking semantic changes require a major version and migration notes.
- Client languages release independently and follow the compatibility matrix.
- Clients must not depend on server internal files or private functions.

## Acceptance Checklist

- `service_info`, `health`, and `manifest` return successfully.
- Session create, chat, event polling, and history read form a closed loop.
- Error envelopes render without crashing or hanging.
- Image fields pass through when supported; text mode stays unaffected.
- Reconnect can query task and session state again.
- Client repository includes build docs, license, and risk notes.