# Z-AgentHub 使用手册（1.1.3）

> 完整图文版：打开 `docs/USER_MANUAL_zh.pdf` 或 `docs/USER_MANUAL_zh.html`。
>
> **一句话：** 一个桌面，管好本地模型、工具、知识与智能体 —— 用 Lazarus + FPC 原生桌面控制台一键部署并启动本地 HTTP 服务，统一管理 MCP 网关、会话与任务 API，内置 RAG 知识库让回答有据可查。

![Z-AgentHub 主视觉](../assets/branding/z-agenthub-hero-1600x900.png)

## 1. 核心能力

- **原生桌面控制台**：Lazarus + FPC LCL 界面，概览 / 智能对话 / 服务日志 / 设置四个页面；一键部署并启动、停止服务、刷新状态、打开 Web 控制台与仓库目录。
- **完整智能体运行时**：主循环、多模型 Provider、多模态、会话持久化、DAG 编排、子智能体、触发器、审计、评测与指标。
- **多协议出口**：HTTP / OpenAI 兼容 API、MCP Server、LingoFuse 原生 IPC 服务端；`pascal_c_to_mcp` 覆盖 26 种目标语言的 MCP 工具提供者生成。
- **RAG 信息支持**：Word / PDF / HTML 等经 MarkItDown 转为 Markdown 后切块入库；BM25 + 向量混合检索；回答带 `[1]`、`[2]` 编号出处。
- **Web 控制台与知识织机**：浏览器访问 `http://<host>:<port>/`，可管理工具、会话、任务、日志与 RAG；知识织机支持拖拽上传、本地路径摄取、在线检索问答与查看 Markdown 原文。
- **品牌资产与图标**：桌面 exe 通过 `desktop\zagenthub.res` 编译内嵌多尺寸图标与版本信息；标题栏品牌标识、Web favicon、`assets\branding\` 中的 ICO/PNG/宣传图保持统一视觉。

## 2. 运行前准备与启动

- Windows x64，Python 3.10+（桌面端优先查找环境变量 `Z_AGENTHUB_PYTHON`，其次常见 Python 目录与 `PATH`）。
- 获取仓库：`git clone https://github.com/PassByYou888/Z-AgentHub.git`。
- 启动：运行 `bin\ZAgentHub.Desktop.exe`（或 PowerShell 中 `.\bin\ZAgentHub.Desktop.exe`）。程序会从自身位置及当前工作目录逐级向上查找 `src\hub_server.py` 识别仓库根目录。
- 首次运行若不存在 `z_agenthub.json`，会从 `z_agenthub.example.json` 生成，并写入本地演示令牌 `zah-local-admin-token` / `zah-local-operator-token` / `zah-local-viewer-token`。**这些令牌仅用于本机演示，对外部署前必须改为强令牌。**
- 创建快捷方式：可右键 `bin\ZAgentHub.Desktop.exe` 发送到桌面；exe 内嵌图标，也可在快捷方式属性把图标位置指向 `assets\branding\z-agenthub.ico`。

## 3. 桌面控制台导览

![概览页](images/desktop-gui-overview.png)

- **概览**：左侧「概览」：默认页；展示 Hub 版本、MCP 目标语言、HTTP 服务状态、已注册工具数、运行状态与快速开始。
- **一键部署并启动**：左侧「一键部署并启动」：检查配置、启动本地 HTTP 服务并等待 `/healthz`。
- **停止 HTTP 服务**：左侧「停止 HTTP 服务」：结束桌面端启动的服务进程并刷新状态。
- **打开 Web 控制台**：服务运行中点左侧「打开 Web 控制台」：浏览器打开 `http://<host>:<port>/`。
- **刷新状态**：左侧「刷新状态」：立即重查 `/healthz` 并刷新概览。
- **打开仓库目录**：左侧「打开仓库目录」：用文件管理器打开仓库根目录。
- **智能对话**：左侧「智能对话」，输入后点「发送」：自动创建会话、提交任务并约每 0.9 秒轮询结果。
- **新会话**：对话页右上角「新会话」：创建新会话 ID 并清空当前展示。
- **服务日志**：左侧「服务日志」：实时显示配置检查、进程 PID、`/healthz` 与服务输出。
- **设置**：左侧「设置」：直接编辑 `z_agenthub.json`，点「保存并应用配置」或「重新载入配置文件」。
- **退出控制台**：左下角「退出控制台」或关闭窗口：停止服务后退出。

![服务运行中](images/desktop-gui-running.png)

![智能对话](images/desktop-gui-chat.png)

## 4. 快速上手

1. **一键部署并启动**：打开桌面控制台 → 点「一键部署并启动」→ 等 `/healthz` 通过，状态胶囊变绿 → 点「打开 Web 控制台」。
2. **与智能体对话**：左侧「智能对话」→ 输入消息 → 点「发送」。默认模型后端为本地 OpenAI 兼容服务 `http://127.0.0.1:1234/v1`（例如 LM Studio）；若后端未启动会显示服务端返回的连接错误，说明会话链路本身正常。
3. **查看日志**：左侧「服务日志」查看部署检查、`z_agenthub.py --check` 结果、进程 PID 与异常输出。
4. **修改配置**：左侧「设置」编辑 `z_agenthub.json` → 保存并应用。修改 `deployment.host`、`deployment.port` 或 `auth.tokens` 后需停止服务再重新启动才生效。
5. **停止与退出**：点「停止 HTTP 服务」只结束桌面端启动的进程；点「退出控制台」会先停服务再退出。

## 5. Web 控制台、HTTP 服务与 MCP

```powershell
python src/z_agenthub.py --config z_agenthub.json --check
python src/z_agenthub.py --config z_agenthub.json --manifest
python src/hub_server.py --config z_agenthub.json --host 127.0.0.1 --port 19200 --quiet
curl http://127.0.0.1:19200/healthz
```

- Web 控制台：`http://<host>:<port>/`，可查看服务状态、已注册工具、会话、任务、日志、RAG 知识库与对话。
- `GET /healthz` 返回 `{"ok": true, "service": "z-agenthub"}`。
- 鉴权角色：配置的 `auth.tokens` 支持 admin / operator / viewer；`env:` 引用在环境变量存在时优先使用环境变量值。
- MCP Server 与 LingoFuse 原生 IPC 服务端供多语言 Agent 客户端接入；`pascal_c_to_mcp` 覆盖 26 种目标语言。

## 6. RAG 知识库

![RAG 概览](images/rag-ui/ragui-01-overview-light.png)

1. 文档（PDF / Word / HTML 等）经 MarkItDown 转为 Markdown，切块保留标题路径与重叠上下文，按 sha 指纹去重后写入本地 `.z_agenthub/rag`。
2. 检索：BM25 + 向量混合检索；问答接口先检索再生成，回答中的 `[1]`、`[2]` 对应 `citations` 出处与标题路径。
3. 入口：Hub `/api/rag/*`、中转站 `/v1/rag/*`、MCP 工具 `rag_search` / `rag_ingest` / `rag_list_documents` / `rag_convert_document`、命令行 `src/rag_cli.py`、Web 控制台「知识织机」。

| 接口 | 权限 | 说明 |
| --- | --- | --- |
| `/api/rag/status`、`/api/rag/documents` | viewer · GET | 知识库状态与文档清单 |
| `/api/rag/search` | viewer · POST | 混合检索 |
| `/api/rag/ingest`、`/api/rag/convert` | operator · POST | 文档入库、仅转换 |
| `/api/rag/ask` | operator · POST | 检索并生成带引用回答 |
| `/api/rag/reindex`、`/api/rag/reset` | operator / admin | 重建向量索引、清空知识库 |
| `/v1/rag/search`、`/v1/rag/status` | Relay | OpenAI 兼容中转站检索出口 |

完整设计与接口见 `docs/RAG_GUIDE.md`；`demo/rag/` 提供 8 个可离线运行的演示脚本。

![RAG 带引用问答](images/rag-deepseek-qa.jpg)

## 7. 配置文件、令牌与数据目录

| 路径 | 说明 |
| --- | --- |
| `z_agenthub.json` | 本地运行配置（已 gitignore）；首次运行从模板生成，设置页可直接编辑保存。 |
| `z_agenthub.example.json` | 配置模板；不要把真实密钥写入模板。 |
| `.z_agenthub/rag/` | RAG 本地知识库：切块文本、向量与索引。 |
| `assets/branding/` | 品牌资产：多尺寸 ico、PNG、图标展示图、宣传图。 |
| `docs/` | 使用手册（PDF / HTML / Markdown）、桌面 GUI 文档、RAG 指南与截图。 |

- 默认本地演示令牌：`zah-local-admin-token` / `zah-local-operator-token` / `zah-local-viewer-token`，仅用于本机演示。
- 可用 `env:变量名` 在配置中引用环境变量；`Z_AGENTHUB_PYTHON` 可指定 Python 解释器。
- 桌面端通过 `TProcess` 启动 `python.exe -X utf8 src\hub_server.py --config z_agenthub.json --host <host> --port <port> --quiet`，停止/退出时结束该进程。

## 8. 构建与品牌资产

```powershell
# 生成图标与版本资源
powershell -ExecutionPolicy Bypass -File desktop\tools\build_resources.ps1

# 由 pmmake.pms 生成工程并 Release 构建，产物 bin\ZAgentHub.Desktop.exe
pmmake pmmake.pms --build --mode=Release

# 重新生成品牌图标与宣传图（纯代码绘制，不使用 AI 生图模型）
python desktop\tools\make_brand_assets.py
python desktop\tools\make_brand_promo.py
```

源码结构：

- `desktop\ZAgentHub.Desktop.Main.lfm` / `.pas`：Form Designer 布局与运行时绘制、页面切换、部署启动、状态刷新、对话轮询与标题栏品牌标识。
- `desktop\ZAgentHub.Desktop.Core.pas`：配置读取/生成、HTTP 客户端、会话与任务 API、`--check` 调用。
- `desktop\ZAgentHub.Desktop.lpr`：程序入口，包含 `{$R 'zagenthub.res'}` 图标资源指令。
- `desktop\ZAgentHub.Desktop.lpi`：由 `pmmake.pms` 生成，不要手工改写；`pmmake.pms` 需保持单一有效 project 块。

## 9. 常见问题

- **找不到 Python 或仓库**：从仓库目录运行，或设置 `Z_AGENTHUB_PYTHON`；不要把 exe 单独拷到找不到 `src\hub_server.py` 的位置。
- **一键部署并启动失败**：查看「服务日志」中的 `--check` 输出与异常栈；检查端口占用与 JSON 合法性。
- **对话显示连接错误**：检查本地模型后端 `http://127.0.0.1:1234/v1` 是否已启动，或在配置中切换模型 Provider。
- **修改配置不生效**：host / port / tokens 需停止服务后重启；其他设置按设置页提示保存并应用。
- **RAG 检索不到内容**：确认文档已入库（`.z_agenthub\rag` 或知识织机），必要时重建索引；先运行 `demo\rag` 离线样例。
- **如何验证安装完整**：运行仓库测试；README 记录 199/199 测试通过，其中 33 项覆盖 RAG、45 项覆盖 llama.cpp 运行时。

- 仓库：<https://github.com/PassByYou888/Z-AgentHub>
- 版本：1.1.3
- 许可证：MIT