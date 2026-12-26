# Z-AgentHub Web Console UI Design

This page documents the rebuilt browser console (`src/console_assets/`): information architecture, click paths, states, and the live verification record. Design tokens and component rules live in [DESIGN (Chinese)](DESIGN.md); the native desktop console lives in [DESKTOP_GUI](DESKTOP_GUI_en.md).

- Entry: start the Hub and open `http://127.0.0.1:<port>/` (default port from `deployment.port`).
- Files: `index.html` (structure), `styles.css` (semantic tokens first, then components), `app.js` (state, requests, interactions).
- CSP is `default-src 'self'`: no inline scripts, no inline styles, no external fonts or icon CDNs. Icons are inline SVG and every color/font-size comes from a token.

## 1. Layout

- **Login page**: token input + primary "连接中枢" + local `--no-auth` entry; error text under the form; token kept in `sessionStorage` for the tab only.
- **App shell**: left sidebar (brand, grouped nav, user chip, system/light/dark theme switch, logout), top bar (page title + subtitle, command palette button, connection pill, refresh), single content area with 7 views.
- **Nav groups**: 运行 (Dashboard, Chat, Tasks, Workflows, Triggers), 知识 (Knowledge Weaver), 管理 (System & Security). Active item uses `aria-current="page"`.
- **Metric strip**: one bordered surface with hairline dividers instead of a wall of identical KPI cards.
- **Empty states**: every empty list says what is empty, why, and where to click next.

![Dashboard, light](images/console/dashboard-light.png)

## 2. Views and click paths

- **Login** (`/`): token submit shows "正在连接…"; 401 explains invalid token vs unreachable service.
- **Dashboard** (sidebar 总览): 8 real metrics, connector health, 6 recent tasks, capability summary.
- **Chat** (sidebar 对话): sessions, example prompts, streaming cursor, stop keeps partial text, copy answer, jump-to-latest.
- **Tasks** (sidebar 任务 / 去创建任务 / 查看全部): create task, status filter with clear action, detail pane with cancel / resume / rollback.
- **Workflows** (sidebar 工作流): DAG node list, input, variables JSON, run button.
- **Triggers** (sidebar 触发器): run due triggers, trigger list with enabled badges, send event form.
- **Knowledge Weaver** (sidebar 知识织机): drag-drop upload, local path ingest, Wiki sync, RAG ask/search, document list and Markdown.
- **System & Security** (sidebar 系统与安全): deployment info, hot reload, checkpoints, raw health/manifest/tools tabs.
- **Command palette** (top bar button or `Ctrl+K` / `⌘K`): jump views, refresh, switch theme, logout; `↑` `↓` `Enter` `Esc`.

![Chat conversation, light](images/console/chat-conversation-light.png)

Stopped generation keeps the partial answer and restores the send button:

![Chat stopped](images/console/chat-stopped-light.png)

Task detail after selecting a row:

![Tasks detail](images/console/tasks-detail-light.png)

Knowledge Weaver in dark theme:

![Weaver dark](images/console/weaver-dark.png)

![Command palette, light](images/console/palette-light.png)

![Dashboard, dark](images/console/dashboard-dark.png)

## 3. States and feedback

- Loading: connection pill starts as "连接中…" then switches to healthy / warning / error.
- Connection failure: inline banner above the page with reason and "重试连接", plus error toast.
- Streaming: caret cursor on the assistant bubble and live meta ("思考中 / 第 N 步 / 调用工具 / 工具完成").
- Stop: cancels the task, aborts the event stream, keeps generated text with a "已停止" note, restores the send button.
- Disabled: gray background and text, `cursor: not-allowed`; login button also changes label while connecting.
- Errors persist 8 s with `role="alert"`; normal toasts 3.6 s with `role="status"`.
- Dangerous buttons (cancel task, restore, clear history, delete session, rollback) always carry text and use soft red until hover.

## 4. Accessibility and responsiveness

- Skip link to main content; 2px `:focus-visible` ring with offset on every interactive element.
- `role="log" aria-live="polite"` on the chat log; `role="tablist"` with `aria-selected`; command palette is a modal `dialog` with `listbox` options; decorative SVG is `aria-hidden`.
- Theme: system / light / dark persisted in `localStorage` (`z_agenthub_theme`); the dark token block exists twice (media query for first paint, `[data-theme="dark"]` for manual switch).
- Breakpoints: ≤1100px single-column workflows; ≤900px sidebar becomes a top bar, panels single column, metric strip two columns, form controls full width; ≤560px stacked composer.
- 390×844 check shows zero horizontal overflow:

![Mobile dashboard](images/console/mobile-dashboard-light.png)

## 5. Live verification (2026-12-27)

- Environment: local temporary Hub (`--no-auth`, isolated workspace, 2 triggers, 1 workflow), driven by headless Edge via DevTools protocol at 1440×900 and 390×844.
- Coverage: login, 7 views × light/dark, task detail selected, palette × light/dark, real streaming chat with copy, stop generation, narrow dashboard and chat — 23 screenshots; every run reported `jsErrors=0` and `hOverflow=0`.
- Data: tasks, chat, stop, and task detail all exercised real `/api/*` endpoints; no fake data or placeholder art.
- Known limits: only Edge (Chromium) on Windows was tested; no print stylesheet; UI copy is Chinese only.