# Z-AgentHub Web Console UI Design

This page documents the rebuilt browser console (`src/console_assets/`, v3): information architecture, click paths, states, and the live verification record. Design tokens and component rules live in [DESIGN (Chinese)](DESIGN.md); the native desktop console lives in [DESKTOP_GUI](DESKTOP_GUI_en.md).

- Entry: start the Hub and open `http://127.0.0.1:<port>/` (default port from `deployment.port`).
- Files: `index.html` (structure), `styles.css` (two semantic token sets first, then components), `app.js` (state, requests, interactions).
- CSP is `default-src 'self'`: no inline scripts, no inline styles, no external fonts or icon CDNs. Icons are inline SVG and every color/font-size comes from a token.

## 1. Layout

- **Login page**: token input + primary "连接中枢" + local `--no-auth` entry; error text under the form; token kept in `sessionStorage` for the tab only. Both light and dark skins apply.
- **App shell**: left sidebar (brand, grouped nav, user chip, two-skin light/dark switch, logout), sticky top bar (page title + subtitle, connection pill, refresh, command palette button), single content area with 7 views.
- **Nav groups**: 运行 (Dashboard, Chat, Tasks, Workflows, Triggers), 知识 (Knowledge Weaver), 管理 (System & Security). Active item uses `aria-current="page"` plus a 3px accent bar and soft accent background.
- **Panel header**: 30px icon tile + title + optional one-line description on the left, actions on the right.
- **Metric strip**: one bordered surface with hairline dividers instead of a wall of identical KPI cards.
- **Empty states**: every empty list says what is empty, why, and where to click next.

![Dashboard, light](images/console/dashboard-light.png)

## 2. Views and click paths

- **Login** (`/`): token submit shows "正在连接…"; 401 explains invalid token vs unreachable service.
- **Dashboard** (sidebar 总览): 8 real metrics, connector health, 6 recent tasks, capability summary.
- **Chat** (sidebar 对话): sessions, example prompt chips, single rounded composer (textarea + bot select + wait checkbox + send/stop), streaming cursor, stop keeps partial text, copy answer, jump-to-latest.
- **Tasks** (sidebar 任务 / 去创建任务 / 查看全部): create task, status filter with clear action, detail pane with cancel / resume / rollback.
- **Workflows** (sidebar 工作流): DAG node list, input, variables JSON, run button.
- **Triggers** (sidebar 触发器): run due triggers, trigger list with enabled badges, send event form.
- **Knowledge Weaver** (sidebar 知识织机): workbench layout — main column for ask/search (search bar with RAG ask / search-only, answer card, hit cards) and the document library (count line, filter, document cards, inline Markdown preview); 384px side column for upload (dropzone, file queue, title/tags, ingest), local path ingest, and Wiki sync.
- **System & Security** (sidebar 系统与安全): deployment info, hot reload, checkpoints, raw health/manifest/tools tabs.
- **Command palette** (top bar button or `Ctrl+K` / `⌘K`): jump views, refresh, switch light/dark UI, logout; `↑` `↓` `Enter` `Esc`.

![Chat conversation, light](images/console/chat-conversation-light.png)

Stopped generation keeps the partial answer and restores the send button:

![Chat stopped](images/console/chat-stopped-light.png)

Task list and task detail after selecting a row:

![Tasks, light](images/console/tasks-light.png)

![Tasks detail](images/console/tasks-detail-light.png)

Knowledge Weaver search result (light) and the same workbench in dark:

![Weaver search, light](images/console/weaver-search-light.png)

![Weaver, dark](images/console/weaver-dark.png)

![Weaver search, dark](images/console/weaver-search-dark.png)

![Weaver document preview, light](images/console/weaver-docdetail-light.png)

![Command palette, light](images/console/palette-light.png)

![Command palette, dark](images/console/palette-dark.png)

![Dashboard, dark](images/console/dashboard-dark.png)

## 3. States and feedback

- Loading: connection pill starts as "连接中…" then switches to healthy / warning / error.
- Connection failure: inline banner above the page with reason and "重试连接", plus error toast.
- Streaming: caret cursor on the assistant bubble and live meta ("思考中 / 第 N 步 / 调用工具 / 工具完成").
- Stop: cancels the task, aborts the event stream, keeps generated text with a "已停止" note, restores the send button.
- Disabled: gray background and text, `cursor: not-allowed`; login button also changes label while connecting.
- Errors persist 8 s with `role="alert"`; normal toasts 3.6 s with `role="status"`.
- Dangerous buttons (cancel task, restore, clear history, delete session, rollback) always carry text and use soft red until hover.
- Theme switch: the segmented control applies the chosen skin instantly, saves it to `localStorage`, and confirms with a toast.

## 4. Accessibility and responsiveness

- Skip link to main content; 2px `:focus-visible` ring with offset on every interactive element (1px on inputs and the ask bar).
- `role="log" aria-live="polite"` on the chat log; `role="tablist"` with `aria-selected`; theme switch is a `radiogroup` with `aria-checked`; command palette is a modal `dialog` with `listbox` options; decorative SVG is `aria-hidden`.
- Theme: exactly two skins, light (default) and dark, persisted in `localStorage` (`z_agenthub_theme`); there is no "follow system" mode and no `prefers-color-scheme` block — only `:root` and `:root[data-theme="dark"]`.
- Breakpoints: ≤1280px narrower weaver side column; ≤1100px single-column workflows, single-column weaver with the side panels forming an auto-fit grid, ask-bar buttons wrap to their own row; ≤900px sidebar becomes a top bar, panels single column, metric strip two columns, form controls full width; ≤640px document-card actions wrap under the title; ≤560px top-bar actions wrap.
- 390×844 checks show zero horizontal overflow:

![Mobile dashboard](images/console/mobile-dashboard-light.png)

![Mobile chat](images/console/mobile-chat-light.png)

![Mobile weaver, light](images/console/mobile-weaver-light.png)

![Mobile weaver, dark](images/console/mobile-weaver-dark.png)

## 5. Live verification (2026-12-27, v3)

- Environment: local temporary Hub (`--no-auth`, isolated workspace, 2 triggers, 1 workflow, RAG enabled with 3 real repository documents ingested), driven by headless Edge via DevTools protocol at 1440×900 and 390×844.
- Coverage: login × light/dark, 7 views × light/dark, weaver search × light/dark, weaver document preview, task detail selected, palette × light/dark, real streaming chat with copy, stop generation, narrow dashboard / chat / weaver × light/dark — 28 screenshots; every run reported `jsErrors=0`, `hOverflow=0`, exactly 2 theme options, and the expected `data-theme`.
- Contrast: `ui_audit.py contrast --strict` passed 34 key pairs across both skins (0 failures); `ui_audit.py scan` found no raw colors or pixel font sizes outside the token blocks.
- Data: tasks, chat, stop, task detail, weaver search and document preview all exercised real `/api/*` endpoints; no fake data or placeholder art.
- Regression: all 227 `unittest` cases pass.
- Known limits: only Edge (Chromium) on Windows was tested; no print stylesheet; UI copy is Chinese only.

### RAG live report page (v6, 2026-12-27)

- The offline single-file report from `demo/rag/08_rag_report_html.py` was rebuilt on the v3 design system; design files live in `demo/rag/report_assets/` (`report.html`, `report.tokens.css`, `report.css`, `report.js`) and reuse the same semantic tokens as the console.
- Five sidebar views: overview (metric strip, retrieval config, run log, six-step pipeline tiles), search hits (top 3 per question with dense / bm25 breakdown and relative relevance bar), cited answer (answer card, citations, copy-answer), knowledge-base documents (metadata cards, live filter, empty state), pipeline and conventions (endpoints, scoring formula, sanitization notes).
- Flows: sidebar / `data-goto` buttons switch views and sync `#search` / `#answer` / `#docs` / `#pipeline`; light and dark skins persist in `localStorage` (`zah-rag-report-theme`), arrow keys switch the radiogroup; `?theme=dark#docs` deep-links a skin and a view; the document filter shows matched / total counts; copy-answer uses the Clipboard API with an off-screen fallback and inline status feedback.
- Verification: 14 screenshots under `docs/images/rag-ui/` (desktop 1440 × 5 views × two skins + four 390×844 mobile shots), each `over=0`; 14 CDP interaction checks passed (theme persistence, view/hash sync, filter and empty state, copy answer, 4 widths × 5 views overflow scan, deep link, 0 JS errors); `ui_audit.py scan` reports 0 raw values, `contrast --strict` passes 54 pairs; `tests/test_rag_report_ui.py` adds 15 passing tests (full suite 267 / 268; the unrelated `test_vulkan_backend_and_bundled_runtime` expects `vulkan` on a host that reports `cuda`).