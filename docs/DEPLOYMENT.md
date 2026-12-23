# 部署与安全

本文面向运维与部署人员，说明 Z-AgentHub 的本地运行、HTTP 服务、LingoFuse 服务端、MCP 入口、鉴权、网络边界、备份与排错。

## 部署拓扑

```mermaid
flowchart TB
    subgraph TRUSTED["受控本机或内网"]
        CLI["CLI / TUI"]
        LFC["LingoFuse 客户端"]
        WEB["Web 控制台 / HTTP 客户端"]
        LFS["hub_lf_server"]
        HS["hub_server"]
        RS["relay_server"]
        HUB["Z-AgentHub 运行时"]
        WS["工作区与 .z_agenthub 数据"]
    end
    subgraph MODEL["模型服务"]
        LOCAL["本地模型"]
        REMOTE["DeepSeek / OpenAI 兼容"]
    end
    CLI --> HUB
    LFC --> LFS --> HUB
    WEB --> HS --> HUB
    WEB --> RS --> HUB
    HUB --> WS
    HUB --> LOCAL
    HUB --> REMOTE
```

- `hub_lf_server.py`：供多语言客户端通过 LingoFuse IPC 接入。
- `hub_server.py`：HTTP API、SSE 事件流、Web 控制台与 MCP HTTP。
- `relay_server.py`：OpenAI 兼容中转入口，可挂接 Hub 配置。
- `z_agenthub.py`：CLI、诊断、会话与任务管理入口。

## 本地快速部署

```powershell
Copy-Item z_agenthub.example.json z_agenthub.json
$env:Z_AGENTHUB_ADMIN_TOKEN = "change-me-admin"
$env:Z_AGENTHUB_OPERATOR_TOKEN = "change-me-operator"
$env:Z_AGENTHUB_VIEWER_TOKEN = "change-me-viewer"
python src/z_agenthub.py --config z_agenthub.json --check
python src/hub_server.py --config z_agenthub.json --host 127.0.0.1 --port 8765
```

LingoFuse 服务端：

```powershell
python src/hub_lf_server.py --config z_agenthub.json --once
python src/hub_lf_server.py --config z_agenthub.json
```

OpenAI 兼容中转：

```powershell
python src/relay_server.py --hub-config z_agenthub.json --check
python src/relay_server.py --hub-config z_agenthub.json
```

## 配置要点

| 配置段 | 关键项 | 建议 |
| --- | --- | --- |
| `workspace` | 工作区目录 | 使用独立目录并限制权限 |
| `agent` | 模型、权限模式、API Key 引用 | 用环境变量引用密钥 |
| `deployment` | 主机、端口、鉴权与租户 | 默认只监听本机 |
| `orchestration` | 编排、会话、触发器 | 按业务启用 |
| `evaluation` | 基准与质量门 | 用于回归而非宣传 |
| `sources` | 内置工具、LingoFuse、MCP | 保持最小权限 |
| `permission` | 审批规则与命令白名单 | 生产环境收紧 |

## 鉴权与密钥

- 通过 `Z_AGENTHUB_ADMIN_TOKEN`、`Z_AGENTHUB_OPERATOR_TOKEN`、`Z_AGENTHUB_VIEWER_TOKEN` 提供令牌。
- 配置中的 `env:` 前缀表示从环境变量解析，不要把明文密钥写入仓库。
- `--no-auth` 只用于本机可信调试，禁止配合公网监听使用。
- 令牌应定期轮换，并在客户端日志中脱敏。
- 多租户配置时，每个租户拥有独立运行时与工作区。

## 网络与 TLS

- 默认仅监听 `127.0.0.1`，避免直接暴露到不可信网络。
- 需要远程访问时，放在受控反向代理或内网网关之后，并启用 TLS。
- 只开放必要端口；LingoFuse IPC 端点仅限本机或受控主机。
- 限制请求体大小与超时，防止大载荷与慢连接消耗资源。
- 对 `/api/`、`/mcp` 与 OpenAI 兼容入口分别配置访问控制策略。

## 存储与备份

- 工作区、`.z_agenthub/` 数据目录与外部模型服务共同构成运行状态。
- 定期备份记忆、计划、审计、检查点、任务、会话、追踪与报告。
- 不要把包含敏感数据的 `.z_agenthub/` 提交到版本库。
- 清理或迁移工作区前先停止服务，避免并发写入损坏状态文件。
- 日志与审计文件应设置保留周期并限制访问权限。

## 可观测性

- HTTP 健康检查：`GET /healthz`；业务健康：`GET /api/health`。
- 能力清单：`GET /api/manifest`；运行指标：`GET /api/metrics`。
- 任务事件流：`GET /api/tasks/{task_id}/events`。
- 追踪与回放：读取追踪接口或使用 CLI 的 `--trace-task`、`--replay-task`。
- 评测报告与质量门输出位于配置的报告目录。

## 安全清单

- 已修改示例令牌并启用鉴权。
- 服务只监听受控地址，远程访问经过 TLS。
- 工具权限、命令白名单与工作区边界已收紧。
- 外部 MCP 服务与 LingoFuse 工具来源已审查。
- 会话、审计、日志中不保存明文密钥与敏感个人信息。
- 定期备份并验证恢复流程。
- 模型服务的数据处理与跨境合规已确认。

## 常见问题

| 现象 | 可能原因 | 处理方式 |
| --- | --- | --- |
| 服务启动失败 | 端口占用或配置错误 | 先运行 `--check` 并换端口 |
| 401 或 403 | 令牌缺失、错误或角色不足 | 检查环境变量与角色 |
| LingoFuse 启动失败 | 运行库缺失或端点冲突 | 确认运行库并更换端点 |
| 模型请求失败 | API Key、地址或网络问题 | 检查 Provider 配置与日志 |
| 任务一直排队 | 编排未启用或并发已满 | 查看配置与任务状态 |
| 会话为空 | 未通过会话发送消息 | 使用 `chat` 或会话消息接口 |
| 事件不更新 | 轮询游标未更新或任务已结束 | 使用最新 `seq`，检查 `closed` |

## 升级建议

- 升级前备份工作区与 `.z_agenthub/` 数据目录。
- 先运行全量测试与 `--check`，再启动服务。
- 客户端升级前读取 `manifest` 与兼容矩阵。
- 涉及协议变更时保留旧版本回滚路径，并记录迁移说明。