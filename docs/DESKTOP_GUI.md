# Z-AgentHub 原生桌面控制台（Lazarus + FPC LCL）

Z-AgentHub 除命令行、TUI 与 Web 控制台外，提供一个原生 Windows 桌面控制台 `ZAgentHub.Desktop.exe`。界面采用 **Lazarus 4.8 Form Designer + Free Pascal 3.2.2（LCL）** 开发，并已重做为自有的深色视觉（深海军蓝背景、分层卡片、琥珀色主操作、状态胶囊、KPI 指标卡、26 语言徽章、无边框标题栏与深色滚动条；Web 控制台已在 2026-12-27 按 [DESIGN](DESIGN.md) 改为浅/深双主题与蓝色主操作，桌面端界面暂未跟随改版）；不依赖浏览器即可完成“部署检查、启动服务、查看状态与日志、实时对话、编辑配置、打开 Web 控制台”这些日常操作。

![Z-AgentHub 桌面控制台概览](images/desktop-gui-overview.png)

## 1. 功能与点击路径

- **概览**（点“概览”）：默认显示；展示服务状态、路径、会话与 26 语言。
- **一键部署并启动**（点“一键部署并启动”）：检查配置、启动服务并等待 `/healthz`。
- **停止 HTTP 服务**（点“停止 HTTP 服务”）：结束桌面端启动的服务进程并刷新状态。
- **打开 Web 控制台**（运行中点“打开 Web 控制台”）：浏览器打开 `http://<host>:<port>/`。
- **刷新状态**（点“刷新状态”）：立即重查 `/healthz` 并刷新概览。
- **打开仓库目录**（点“打开仓库目录”）：系统文件管理器打开仓库根目录。
- **智能对话**（点“智能对话”，输入后点“发送”）：发送消息、轮询任务并显示回答。
- **新会话**（对话页点“新会话”）：创建新会话并清空当前展示。
- **服务日志**（点“服务日志”）：实时显示控制台事件与服务输出。
- **设置**（点“设置”）：编辑 `z_agenthub.json`，点“保存并应用配置”或“重新载入配置文件”。
- **退出**（点“退出”或关闭窗口）：停止服务后退出。

![服务运行中的概览](images/desktop-gui-running.png)

## 2. 智能对话与演示模型

智能对话页按 Web 控制台相同的 API 流程工作：

1. 首次发送时自动创建会话（`POST /api/sessions`）。
2. 发送消息（`POST /api/sessions/{id}/messages`，`wait: false`）。
3. 桌面程序用定时器约每 0.9 秒轮询 `GET /api/tasks/{id}`，任务进入 `succeeded`/`failed`/`cancelled` 后显示回答或错误。
4. 点击“新会话”会创建新的会话 ID；再次发送时沿用当前会话，实现多轮上下文。

![智能对话页实跑截图](images/desktop-gui-chat.png)

> 上图为连接本地 OpenAI 兼容演示后端后的真实桌面运行截图。若没有启动本地模型后端（默认 `http://127.0.0.1:1234/v1`，例如 LM Studio），任务会显示服务端返回的连接错误；这是模型后端未就绪的真实提示，不影响桌面界面与 Hub 会话链路本身。

## 3. 服务日志与配置

![服务日志实时输出](images/desktop-gui-log.png)

点击“一键部署并启动”后，控制台依次记录：配置路径检查、`z_agenthub.py --check` 结果、启动的进程 PID、`/healthz` 健康检查结果；服务进程输出由定时器持续读取到日志页。

![运行设置与配置文件](images/desktop-gui-settings.png)

设置页直接编辑本地 `z_agenthub.json`（该文件已在 `.gitignore` 中忽略）。保存后会重新解析 `deployment.host`、`deployment.port` 与 `auth.tokens`，如果服务正在运行，新配置在停止并重新启动服务后生效。

## 4. 配置、令牌与路径策略

- **仓库根目录**：程序从自身所在目录及当前工作目录逐级向上查找 `src/hub_server.py`，因此位于 `<repo>\bin\ZAgentHub.Desktop.exe` 时会自动识别仓库根目录。
- **Python 解释器**：优先使用环境变量 `Z_AGENTHUB_PYTHON`；其次在系统盘的常见 Python 目录（3.14 / 3.13）与 `PATH` 中查找 `python.exe`，最后回退 `python.exe`。
- **本地配置生成**：若 `z_agenthub.json` 不存在，启动部署时会从 `z_agenthub.example.json` 复制，并把 `env:Z_AGENTHUB_{ADMIN,OPERATOR,VIEWER}_TOKEN` 替换为本地开发令牌 `zah-local-admin-token` / `zah-local-operator-token` / `zah-local-viewer-token`。这些令牌**仅用于本机演示**，对外部署前必须改为你自己的强令牌。
- **已有配置**：若 `env:` 引用对应的环境变量已设置，则优先使用环境变量值；未设置时回退本地开发令牌，保证桌面演示可用。
- **服务进程**：通过 FPC `TProcess` 启动 `python.exe -X utf8 src\hub_server.py --config ... --host ... --port ... --quiet`；停止、退出时由控制台终止该进程。若你从命令行单独启动服务，桌面端健康检查同样能识别它，但“停止 HTTP 服务”只负责结束由桌面端启动的进程。

## 5. 构建与界面源码

```powershell
# 由 pmmake.pms 生成 desktop\ZAgentHub.Desktop.lpi
pmmake pmmake.pms

# Release 构建，产物：bin\ZAgentHub.Desktop.exe
pmmake pmmake.pms --build --mode=Release

# 启动桌面控制台
.\bin\ZAgentHub.Desktop.exe
```

界面源码全部位于 `desktop/`：

- `desktop\ZAgentHub.Desktop.Main.lfm`：Lazarus Form Designer 保存的窗口、面板、按钮、输入框、定时器等控件布局与属性。
- `desktop\ZAgentHub.Desktop.Main.pas`：窗口类字段、事件绑定、页面切换、部署启动、状态刷新与对话轮询逻辑。
- `desktop\ZAgentHub.Desktop.Core.pas`：配置读取/生成、HTTP 客户端、会话与任务 API、`--check` 调用等核心逻辑。
- `desktop\ZAgentHub.Desktop.lpr`：程序入口，注册 `OnShow`/`OnClose` 后运行 LCL 应用。
- `desktop\ZAgentHub.Desktop.lpi`：由 `pmmake.pms` 生成，不要手工改写。

界面控件全部来自 Form Designer 的 `.lfm` 设计文件，`.pas` 不创建整页控件，只应用运行时状态/样式并绑定事件；正文与标签字号不小于 12pt。

界面实现采用 **“Form Designer 原生骨架 + FormPaint 深色主题”**：`.lfm` 继续作为窗口与原生 Memo 编辑器、定时器的设计器来源；`FormPaint` 按 2026-12 改版前的 Web 控制台 token（`--bg #0b1220`、`--panel #131f35`、`--border #243657`、`--accent #fca311`、`--accent-2 #4cc9f0`、`--ok #35d07f`；当前 Web token 见 [DESIGN](DESIGN.md)）自绘圆角卡片、状态胶囊、导航高亮、KPI 卡、26 语言徽章和快速开始区；Memo 使用原生 LCL 文本控件承载输入与输出，在 Windows 上应用 `DarkMode_Explorer` 主题获得深色滚动条。页面切换通过 Form Designer 控件与绘制状态联动完成，不在运行期用代码批量创建 LCL 控件。

## 6. 实跑验证记录

- `pmmake pmmake.pms --build --mode=Release`：构建成功，0 警告，产物 `bin\ZAgentHub.Desktop.exe`。
- 启动桌面程序：深色无边框窗口默认进入概览页，显示 4 张 KPI 卡、运行状态、26 个 MCP 目标语言徽章和快速开始；缺失配置时自动生成 `z_agenthub.json`。
- 点击“一键部署并启动”：配置检查通过，启动 `hub_server.py`，`GET /healthz` 返回 `200 {"ok": true, "service": "z-agenthub"}`；顶部与侧栏状态胶囊同步变为“服务健康”。
- 点击“智能对话”发送消息：自动创建会话，任务轮询成功并在界面显示智能体回答（使用本地 OpenAI 兼容演示后端验证成功路径，也验证了后端未启动时的失败提示）。
- 点击“设置”可编辑并保存 `z_agenthub.json`；点击“服务日志”可查看启动过程与实时输出。
- 点击“停止 HTTP 服务”与“退出”：服务进程被终止，无残留服务进程。

## 7. 品牌图标与使用手册

- **编译期资源**：`desktop/tools/build_resources.ps1` 用 Lazarus 自带 `windres` 把 `assets/branding/z-agenthub.ico` 与 VERSIONINFO（ProductName=Z-AgentHub、FileDescription=Z-AgentHub Desktop Console）编译成 `desktop/zagenthub.res`；`desktop/ZAgentHub.Desktop.lpr` 增加 `{$R 'zagenthub.res'}`，编译后的 `bin\ZAgentHub.Desktop.exe` 在资源管理器、任务栏、Alt+Tab 与快捷方式中都显示自有图标。
- **界面标识**：`DrawTitleBar` 左上角改为深蓝圆角底 + 青色节点 + 琥珀中心圆与深色 Z，与 `.ico`、`assets/branding/z-agenthub-512.png` 及 Web `src/console_assets/favicon.svg` 保持一致。
- **品牌与宣传物料**：`assets/branding/` 提供多尺寸 `.ico`、512/256 PNG、尺寸展示图、`z-agenthub-hero-1600x900.png` 与 `z-agenthub-promo-1200x630.png`；生成脚本为 `desktop/tools/make_brand_assets.py` 与 `desktop/tools/make_brand_promo.py`（纯代码绘制，不使用 AI 生图模型，宣传图界面来自真实桌面截图）。
- **使用手册**：`docs/USER_MANUAL_zh.pdf`、`docs/USER_MANUAL_zh.html`、`docs/USER_MANUAL_zh.md`，涵盖桌面控制台点击路径、快速上手、Web/HTTP/MCP、RAG、配置与构建。
- **工程映射修复**：`pmmake.pms` 仅保留一个有效的 `ZAgentHubDesktop` project 块，避免重复残留内容导致解析错误。
