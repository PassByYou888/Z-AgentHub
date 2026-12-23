# Deployment and Security

This guide covers local setup, HTTP service, LingoFuse server, MCP endpoint, authentication, network boundaries, backup, and troubleshooting.

## Topology

```mermaid
flowchart TB
    subgraph TRUSTED["Controlled host or private network"]
        CLI["CLI / TUI"]
        LFC["LingoFuse client"]
        WEB["Web console / HTTP client"]
        LFS["hub_lf_server"]
        HS["hub_server"]
        RS["relay_server"]
        HUB["Z-AgentHub runtime"]
        WS["Workspace and .z_agenthub data"]
    end
    subgraph MODEL["Model services"]
        LOCAL["Local model"]
        REMOTE["DeepSeek / OpenAI-compatible"]
    end
    CLI --> HUB
    LFC --> LFS --> HUB
    WEB --> HS --> HUB
    WEB --> RS --> HUB
    HUB --> WS
    HUB --> LOCAL
    HUB --> REMOTE
```

## Local Quick Deployment

```powershell
Copy-Item z_agenthub.example.json z_agenthub.json
$env:Z_AGENTHUB_ADMIN_TOKEN = "change-me-admin"
$env:Z_AGENTHUB_OPERATOR_TOKEN = "change-me-operator"
$env:Z_AGENTHUB_VIEWER_TOKEN = "change-me-viewer"
python src/z_agenthub.py --config z_agenthub.json --check
python src/hub_server.py --config z_agenthub.json --host 127.0.0.1 --port 8765
```

LingoFuse server:

```powershell
python src/hub_lf_server.py --config z_agenthub.json --once
python src/hub_lf_server.py --config z_agenthub.json
```

OpenAI-compatible relay:

```powershell
python src/relay_server.py --hub-config z_agenthub.json --check
python src/relay_server.py --hub-config z_agenthub.json
```

## Configuration

| Section | Key item | Recommendation |
| --- | --- | --- |
| `workspace` | Workspace directory | Dedicated directory with restricted ACL |
| `agent` | Model, permission, API key ref | Reference secrets via env vars |
| `deployment` | Host, port, auth, tenants | Listen on localhost by default |
| `orchestration` | Orchestration, sessions, triggers | Enable per workload |
| `evaluation` | Benchmarks and gates | Use for regression checks |
| `sources` | Built-in tools, LingoFuse, MCP | Keep least privilege |
| `permission` | Approval rules and allowlist | Tighten for production |

## Auth and Secrets

- Set `Z_AGENTHUB_ADMIN_TOKEN`, `Z_AGENTHUB_OPERATOR_TOKEN`, and `Z_AGENTHUB_VIEWER_TOKEN`.
- The `env:` prefix resolves secrets from environment variables; never commit plaintext keys.
- Use `--no-auth` only for trusted local debugging, never with public listeners.
- Rotate tokens regularly and redact them in client logs.
- Multi-tenant deployments isolate runtimes and workspaces per tenant.

## Network and TLS

- Bind to `127.0.0.1` by default and avoid exposing directly to untrusted networks.
- Put remote access behind a controlled reverse proxy or gateway with TLS.
- Keep only required ports open; restrict the LingoFuse IPC endpoint to local or trusted hosts.
- Enforce request size and timeout limits.
- Apply separate access rules to `/api/`, `/mcp`, and OpenAI-compatible entry points.

## Storage and Backup

- Runtime state lives in the workspace and `.z_agenthub/` directories.
- Back up memory, plan, audit, checkpoints, tasks, sessions, traces, and reports regularly.
- Never commit `.z_agenthub/` with sensitive data to version control.
- Stop services before migrating or cleaning the workspace.
- Set retention and access controls on logs and audit files.

## Observability

- HTTP liveness: `GET /healthz`; runtime health: `GET /api/health`.
- Capability manifest: `GET /api/manifest`; metrics: `GET /api/metrics`.
- Task events: `GET /api/tasks/{task_id}/events`.
- Use trace and replay CLI options for execution analysis.
- Evaluation reports and quality gates are written to the configured report directory.

## Security Checklist

- Replace sample tokens and enable authentication.
- Bind to a controlled address and use TLS for remote access.
- Tighten tool permissions, command allowlist, and workspace boundaries.
- Review external MCP servers and LingoFuse tool providers.
- Do not store plaintext keys or sensitive personal data in sessions or logs.
- Back up regularly and test restore.
- Confirm model data handling and cross-border compliance.

## Troubleshooting

| Symptom | Likely cause | Action |
| --- | --- | --- |
| Startup fails | Port in use or bad config | Run `--check` and change port |
| 401 or 403 | Missing or insufficient token | Check env vars and role |
| LingoFuse start fails | Missing runtime or endpoint conflict | Verify library and endpoint |
| Model request fails | Key, URL, or network issue | Check provider config and logs |
| Task stays queued | Orchestration disabled or full | Check config and task state |
| Session looks empty | Message not sent in session | Use `chat` or session endpoint |
| Events stop updating | Stale cursor or task finished | Use latest `seq`, check `closed` |

## Upgrade Advice

- Back up workspace and `.z_agenthub/` before upgrading.
- Run full tests and `--check` before restarting services.
- Read `manifest` and the compatibility matrix before upgrading clients.
- Keep a rollback path for protocol changes and record migration notes.