# LingoFuse 服务端接口

`src/hub_lf_server.py` 将 Z-AgentHub 暴露为 LingoFuse 原生 IPC 服务端。多语言客户端通过 LingoFuse 绑定调用稳定的 JSON API，无需嵌入 Python 运行时。

## 默认契约

| 项目 | 默认值 | 说明 |
| --- | --- | --- |
| 传输 | `lingofuse-ipc` | LingoFuse 原生 IPC |
| 端点 | `ipc:z_agenthub` | 可用 `--endpoint` 覆盖 |
| 应用名 | `ZAgentHub` | 可用 `--app-name` 覆盖 |
| 默认配置 | `z_agenthub.json` | 可用 `--config` 覆盖 |
| 协议 | `lf-json-call` | JSON 对象入参与出参 |
| 鉴权 | Bearer Token | `--no-auth` 仅本机调试 |
| 流式 | `task_events` 轮询 | 配合任务 ID 拉取增量事件 |

## 启动与自检

```powershell
python src/hub_lf_server.py --config z_agenthub.json --once
python src/hub_lf_server.py --config z_agenthub.json
python src/hub_lf_server.py --config z_agenthub.json --endpoint ipc:z_agenthub --app-name ZAgentHub
```

- `--once` 启动、读取服务信息并立即退出，用于配置与运行库自检。
- 服务启动时创建 `HubServerApp`，按配置启用鉴权、租户与策略。
- 停止时关闭运行时与 LingoFuse 服务句柄。

## 统一响应信封

所有 API 返回同一层信封：

```json
{
  "ok": true,
  "status": 200,
  "data": {},
  "error": null
}
```

失败时 `ok` 为 `false`，`error` 为字符串，`status` 对应语义状态码。参数错误、资源不存在、鉴权失败和运行时异常都会被转换为信封，不向客户端抛出裸异常。

## 客户端调用示例

Python 侧可直接使用随仓库提供的 LingoFuse 绑定验证服务：

```python
from lingofuse import AppTarget

target = AppTarget("ZAgentHub")
info = target.call("service_info", {})
health = target.call("health", {})
manifest = target.call("manifest", {})
```

带鉴权的调用在 payload 中传入 `token` 字段：

```python
result = target.call("create_session", {"title": "demo", "token": admin_token})
```

Pascal、C++、C# 客户端使用各自语言的 LingoFuse 客户端绑定，以同样的应用名、API 名与 JSON 结构调用。具体客户端工程独立维护。

## 核心与任务 API

| API | 用途 | 关键输入 | 返回重点 |
| --- | --- | --- | --- |
| `service_info` | 服务元信息 | 无 | 名称、版本、API 列表 |
| `health` | 健康检查 | 无 | 状态与运行时摘要 |
| `manifest` | 能力清单 | 无 | 接口与能力声明 |
| `tools` | 工具列表 | 可选过滤 | 注册工具清单 |
| `call` | 通用中枢 API 分发 | `method`、`path`、`body` | 中枢 API 响应 |
| `chat` | 对话调用 | `message`、`session_id` | 任务与结果 |
| `submit_task` | 提交异步任务 | `prompt`、`agent`、`name` | 任务对象与 ID |
| `get_task` | 查询任务 | `task_id` | 任务状态 |
| `wait_task` | 等待任务结束 | `task_id`、`timeout_s` | 任务最终状态 |
| `cancel_task` | 取消任务 | `task_id` | 取消结果 |

## 会话与运维 API

| API | 用途 | 关键输入 | 返回重点 |
| --- | --- | --- | --- |
| `list_tasks` | 列出任务 | 可选 `status`、`limit` | 任务列表 |
| `resume_task` | 恢复任务 | `task_id` | 恢复后的任务 |
| `task_events` | 拉取增量事件 | `task_id`、`after` | 事件列表 |
| `list_sessions` | 列出会话 | 无 | 会话列表 |
| `create_session` | 创建会话 | 可选 `title`、`agent` | 会话对象 |
| `get_session` | 读取会话与消息 | `session_id` | 会话元数据与消息 |
| `delete_session` | 删除会话 | `session_id` | 删除结果 |
| `session_messages` | 向会话发送消息 | `session_id`、`message` | 任务对象与 ID |
| `run_workflow` | 运行工作流 | `workflow`、`input` | 任务对象与 ID |
| `metrics` | 运行指标 | 无 | 指标摘要 |
| `compat_matrix` | 兼容矩阵 | 无 | 连接器兼容矩阵 |
| `reload` | 热重载配置 | 可选 `config_path` | 重载结果 |

## 请求与响应示例

提交任务：

```json
{
  "prompt": "总结当前工作区结构",
  "agent": "default",
  "name": "lf-demo",
  "token": ""
}
```

任务事件轮询：

```json
{
  "task_id": "task-xxx",
  "after": 0,
  "token": ""
}
```

通用中枢 API 调用：

```json
{
  "method": "GET",
  "path": "/api/tools",
  "body": {},
  "token": ""
}
```

错误信封示例：

```json
{
  "ok": false,
  "status": 404,
  "data": null,
  "error": "任务不存在：missing-task"
}
```

## MCP 工具提供者语言覆盖

`manifest` 的 `mcp_provider_generators` 字段声明工具侧 MCP 工具提供者生成器的当前快照：来源为 GitHub `PassByYou888/LingoFuse-Tools` 的 `src/pascal_c_to_mcp`（`main` 提交 `dbcf2a6a0373f00d1a138493e9bb9c3a6edcbbd3`，tree `566443e684c2b759844e8f4c29eec61a4be9daa0`，核对日期 2026-12-23），覆盖 26 种目标语言。

- 原有四语言：Pascal、Python、C++、C#。
- 新增 22 语言：Rust、Node.js、TypeScript、Go、Java、Kotlin、Ruby、Dart、Swift、Zig、Nim、VB.NET、Elixir、Erlang、Julia、R、Fortran、Lean 4、Gleam、MoonBit、V、Odin。
- `service_info` 返回 `mcp_provider_language_count: 26` 与完整的 `mcp_provider_languages` 列表。
- `compat_matrix` 的 `feature_support.mcp_provider_languages` 返回 26，`feature_support.mcp_provider_generator` 返回 `pascal_c_to_mcp`。
- 边界：26/26 语言可生成 provider；22 种新增语言通过各自语法或编译检查（TypeScript、Julia、R 为语法级）；运行期端到端仅实测 Node.js，其余新增语言未实测。

## 鉴权与安全

- 配置 `deployment.auth.enabled` 为 `true` 时，LingoFuse API 校验 payload 中的 `token`。
- 管理员可创建会话、提交任务、运行工作流与热重载；查看类接口按角色收紧。
- `--no-auth` 仅用于本机可信调试，不要暴露到网络环境。
- 客户端与服务端应运行在同一台可信主机或受控内网；跨机访问应增加隧道与访问控制。

## 兼容性与边界

- 本服务端只承诺 JSON call 契约稳定，不承诺具体客户端语言实现随仓分发。
- 流式能力当前通过 `task_events` 轮询实现；HTTP 侧同时提供 SSE。
- LingoFuse 原生 IPC 依赖外部 LingoFuse 运行库；运行库缺失时返回明确启动错误。
- 真实模型调用、工具执行与工作区权限由 Hub 配置决定。
- `tests/test_hub_lf_server.py` 已覆盖服务信息、健康检查、能力清单、会话 CRUD、通用 call 与错误信封。
- 26 语言覆盖来自 LingoFuse-Tools `pascal_c_to_mcp` 生成层；运行期端到端仅实测 Node.js，其他新增语言只到语法或编译检查。