# Z-AgentHub Native Desktop Console (Lazarus + FPC LCL)

In addition to the CLI, TUI, and Web console, Z-AgentHub ships a native Windows desktop console, `ZAgentHub.Desktop.exe`. The UI is built with the **Lazarus 4.8 Form Designer and Free Pascal 3.2.2 (LCL)** and now uses its own dark visual language (deep navy background, layered cards, amber primary actions, status pills, KPI cards, 26 language badges, a borderless title bar, and dark scrollbars). The Web console was redesigned on 2026-12-27 following [DESIGN](DESIGN.md) (light/dark themes, blue accent); the desktop UI has not been migrated yet. Day-to-day operations—configuration check, service start/stop, status and log viewing, live chat, configuration editing, and opening the Web console—work without a browser.

![Z-AgentHub desktop console overview](images/desktop-gui-overview.png)

## 1. Features and Click Paths

- **Overview** (click “概览”): default page; state, paths, session, 26 languages.
- **One-click deploy/start** (click “一键部署并启动”): config check, starts service, waits for `/healthz`.
- **Stop HTTP service** (click “停止 HTTP 服务”): stops the desktop-started service and refreshes state.
- **Open Web console** (click “打开 Web 控制台”): opens `http://<host>:<port>/` in the browser.
- **Refresh status** (click “刷新状态”): re-checks `/healthz` and refreshes the overview.
- **Open repository folder** (click “打开仓库目录”): opens the repository root in the file manager.
- **Agent chat** (click “智能对话”): type a message and click “发送”; polls the task and shows the answer.
- **New session** (click “新会话”): creates a new session and clears the transcript.
- **Service log** (click “服务日志”): shows console events and live service output.
- **Settings** (click “设置”): edits `z_agenthub.json`; click save or reload.
- **Quit** (click “退出” or close the window): stops the service and exits.

![Overview with service running](images/desktop-gui-running.png)

## 2. Agent Chat and Demo Model

The chat page uses the same API flow as the Web console:

1. The first send creates a session (`POST /api/sessions`).
2. A message is submitted (`POST /api/sessions/{id}/messages`, `wait: false`).
3. A desktop timer polls `GET /api/tasks/{id}` about every 0.9 seconds and renders the answer or error once the task reaches `succeeded`/`failed`/`cancelled`.
4. “新会话” creates a new session ID; subsequent sends in the same session keep multi-turn context.

![Agent chat page from a real desktop run](images/desktop-gui-chat.png)

> The screenshot above is a real run against a local OpenAI-compatible demo backend. Without a local model backend (the default is `http://127.0.0.1:1234/v1`, e.g. LM Studio), the task displays the server’s connection error. That is the real backend-not-ready message; the desktop UI and Hub session chain still work.

## 3. Service Log and Configuration

![Live service log output](images/desktop-gui-log.png)

After clicking “一键部署并启动”, the console logs the configuration path check, `z_agenthub.py --check` result, started process PID, and `/healthz` health-check result. Service output is continuously drained into the log page by the timer.

![Runtime settings and configuration file](images/desktop-gui-settings.png)

The settings page edits the local `z_agenthub.json` file directly (already ignored by `.gitignore`). Saving re-parses `deployment.host`, `deployment.port`, and `auth.tokens`; when the service is already running, the new configuration takes effect after stopping and restarting it.

## 4. Configuration, Tokens, and Path Policy

- **Repository root**: the executable walks upward from its own directory and the current working directory looking for `src/hub_server.py`, so `<repo>\bin\ZAgentHub.Desktop.exe` finds the repository automatically.
- **Python interpreter**: uses `Z_AGENTHUB_PYTHON` first; otherwise looks for `python.exe` in common Python 3.14 / 3.13 directories on the system drive and on `PATH`, then falls back to `python.exe`.
- **Local config generation**: when `z_agenthub.json` is missing, deployment copies `z_agenthub.example.json` and replaces `env:Z_AGENTHUB_{ADMIN,OPERATOR,VIEWER}_TOKEN` with local development tokens `zah-local-admin-token` / `zah-local-operator-token` / `zah-local-viewer-token`. These tokens are **for local demo only**; replace them with strong tokens before any networked deployment.
- **Existing config**: if an `env:` reference points to an environment variable that is set, its value is used; otherwise it falls back to the local development token so the desktop demo still works.
- **Service process**: launched via FPC `TProcess` as `python.exe -X utf8 src\hub_server.py --config ... --host ... --port ... --quiet`. Stop/Quit terminates that process. A service started separately from the CLI is still detected by health checks, but “停止 HTTP 服务” only terminates the process started by the desktop console.

## 5. Build and UI Source Files

```powershell
# Generate desktop\ZAgentHub.Desktop.lpi from pmmake.pms
pmmake pmmake.pms

# Release build; output: bin\ZAgentHub.Desktop.exe
pmmake pmmake.pms --build --mode=Release

# Start the desktop console
.\bin\ZAgentHub.Desktop.exe
```

All UI source files live under `desktop/`:

- `desktop\ZAgentHub.Desktop.Main.lfm`: window, panels, buttons, inputs, timers, layout, and properties saved by the Lazarus Form Designer.
- `desktop\ZAgentHub.Desktop.Main.pas`: form fields, event wiring, page switching, deploy/start, status refresh, and chat polling logic.
- `desktop\ZAgentHub.Desktop.Core.pas`: config load/generate, HTTP client, session/task APIs, and `--check` execution.
- `desktop\ZAgentHub.Desktop.lpr`: entry point that registers `OnShow`/`OnClose` and runs the LCL application.
- `desktop\ZAgentHub.Desktop.lpi`: generated by `pmmake.pms`; do not edit manually.

Every visual control comes from the Form Designer `.lfm` file. The `.pas` code never creates page widgets; it only applies runtime state/styles and binds events. Body and label text is at least 12pt.

The UI uses a **Form Designer skeleton + FormPaint dark theme**: the `.lfm` remains the designer source for the window, native Memo editors, and timers; `FormPaint` draws rounded cards, status pills, active navigation, KPI cards, 26 language badges, and the quick-start block using the pre-2026-12 Web console tokens (`--bg #0b1220`, `--panel #131f35`, `--border #243657`, `--accent #fca311`, `--accent-2 #4cc9f0`, `--ok #35d07f`; see [DESIGN](DESIGN.md) for the current Web tokens). Native LCL Memo controls hold editable/scrollable text and use the `DarkMode_Explorer` theme on Windows for dark scrollbars. Page switching combines designer controls with paint state; LCL controls are never bulk-created at runtime.

## 6. Real-Run Verification

- `pmmake pmmake.pms --build --mode=Release`: build succeeded with 0 warnings; output `bin\ZAgentHub.Desktop.exe`.
- Starting the desktop app: the dark borderless window opens on the overview page with 4 KPI cards, runtime state, all 26 MCP target language badges, and quick start; creates `z_agenthub.json` automatically when missing.
- Clicking “一键部署并启动”: configuration check passes, `hub_server.py` starts, and `GET /healthz` returns `200 {"ok": true, "service": "z-agenthub"}`; title-bar and sidebar pills switch to healthy.
- Clicking “智能对话” and sending a message: session creation, task polling, and agent answer rendering all succeed (verified with a local OpenAI-compatible demo backend, and the backend-unavailable failure path was also verified).
- The Settings page edits and saves `z_agenthub.json`; the Service Log page shows startup events and live output.
- Clicking “停止 HTTP 服务” and “退出”: the service process terminates with no leftover service process.