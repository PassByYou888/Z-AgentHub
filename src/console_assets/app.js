/* Z-AgentHub Web console: dependency-free vanilla JS. */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);

  const state = {
    token: sessionStorage.getItem("z_agenthub_token") || "",
    pendingView: "",
    principal: null,
    view: "dashboard",
    health: null,
    manifest: null,
    tools: [],
    subagents: {},
    workflows: {},
    tasks: [],
    selectedTaskId: null,
    taskFilter: "",
    triggers: [],
    checkpoints: [],
    sessions: [],
    currentSessionId: null,
    rawTab: "health",
    weaver: null,
    weaverDocuments: [],
    weaverFiles: [],
    runtime: null,
    runtimeDraft: "",
    runtimeBusy: false,
    chatFollow: true,
    pendingTheme: "",
  };

  const THEME_KEY = "z_agenthub_theme";
  // Two skins only: light and dark. No "follow system" mode.
  const THEME_CHOICES = ["light", "dark"];

  function el(tag, attrs, ...children) {
    const node = document.createElement(tag);
    if (attrs) {
      for (const [key, value] of Object.entries(attrs)) {
        if (value === undefined || value === null) continue;
        if (key === "className") node.className = value;
        else if (key === "dataset") Object.assign(node.dataset, value);
        else if (key === "onClick") node.addEventListener("click", value);
        else if (key === "text") node.textContent = value;
        else if (key === "title") node.title = value;
        else if (key === "disabled") node.disabled = Boolean(value);
        else if (key === "value") node.value = value;
        else node.setAttribute(key, String(value));
      }
    }
    for (const child of children.flat()) {
      if (child === undefined || child === null) continue;
      if (child instanceof Node) node.appendChild(child);
      else node.appendChild(document.createTextNode(String(child)));
    }
    return node;
  }

  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
    return node;
  }

  function toast(message, isError) {
    const box = $("toast");
    box.textContent = message;
    box.className = "toast" + (isError ? " error" : "");
    box.setAttribute("role", isError ? "alert" : "status");
    box.hidden = false;
    window.clearTimeout(toast._timer);
    toast._timer = window.setTimeout(() => { box.hidden = true; }, isError ? 8000 : 3600);
  }

  function emptyState(title, desc, actionLabel, actionView) {
    const box = el("div", { className: "empty-state" });
    box.appendChild(el("div", { className: "empty-title", text: title }));
    if (desc) box.appendChild(el("div", { className: "empty-desc", text: desc }));
    if (actionLabel && actionView) {
      box.appendChild(el("button", {
        type: "button",
        className: "secondary small-btn",
        text: actionLabel,
        onClick: () => switchView(actionView),
      }));
    }
    return box;
  }

  function readThemePreference() {
    try {
      const saved = window.localStorage.getItem(THEME_KEY);
      if (THEME_CHOICES.includes(saved)) return saved;
    } catch (err) { /* storage may be unavailable */ }
    return "light";
  }

  function applyTheme(preference, preview) {
    const pref = THEME_CHOICES.includes(preference) ? preference : "light";
    document.documentElement.setAttribute("data-theme", pref);
    for (const btn of document.querySelectorAll(".theme-opt")) {
      btn.setAttribute("aria-checked", String(btn.dataset.themeChoice === pref));
    }
    if (!preview) {
      try { window.localStorage.setItem(THEME_KEY, pref); } catch (err) { /* ignore */ }
    }
  }

  function showBanner(message) {
    $("conn-banner-text").textContent = message || "";
    $("conn-banner").hidden = !message;
  }

  async function request(path, options, tokenOverride) {
    const opts = Object.assign({ method: "GET", headers: {} }, options || {});
    const token = tokenOverride !== undefined ? tokenOverride : state.token;
    const headers = Object.assign({ Accept: "application/json" }, opts.headers);
    if (token) headers.Authorization = "Bearer " + token;
    if (opts.body !== undefined && opts.body !== null) {
      headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(opts.body);
    }
    const response = await fetch(path, { method: opts.method, headers, body: opts.body });
    let data = null;
    try { data = await response.json(); } catch (err) { data = null; }
    if (!response.ok) {
      const message = (data && data.error) ? data.error : ("HTTP " + response.status);
      const error = new Error(message);
      error.status = response.status;
      throw error;
    }
    return data;
  }

  const STATUS_LABELS = {
    succeeded: "成功",
    failed: "失败",
    running: "运行中",
    pending: "排队中",
    cancelled: "已取消",
    up: "在线",
    down: "离线",
    error: "异常",
    ok: "正常",
    disabled: "已禁用",
  };

  function statusLabel(status) {
    return STATUS_LABELS[status] || status || "未知";
  }

  function badge(text, kind) {
    return el("span", { className: "badge " + (kind || ""), text: text });
  }

  function statusKind(status) {
    if (status === "succeeded" || status === "up" || status === "ok") return "ok";
    if (status === "failed" || status === "down" || status === "error") return "bad";
    if (status === "running" || status === "pending") return "info";
    if (status === "cancelled" || status === "disabled") return "warn";
    return "";
  }

  function showLogin(message) {
    $("app-shell").hidden = true;
    $("login-view").hidden = false;
    $("login-error").textContent = message || "";
    $("token-input").focus();
  }

  function showApp() {
    $("login-view").hidden = true;
    $("app-shell").hidden = false;
  }

  function renderUserChip() {
    const chip = clear($("user-chip"));
    if (!state.principal) return;
    chip.appendChild(el("strong", { text: state.principal.user || "anonymous" }));
    chip.appendChild(el("div", { text: "角色：" + state.principal.role }));
    chip.appendChild(el("div", { text: "租户：" + state.principal.tenant }));
    if (state.principal.anonymous) chip.appendChild(el("div", { className: "muted", text: "免鉴权本机模式" }));
  }

  function setConnection(ok, text) {
    const pill = $("connection-status");
    pill.textContent = text;
    pill.className = "status-pill " + (ok ? "ok" : "bad");
  }

  async function connect(token, silent) {
    const clean = (token || "").trim();
    try {
      const principal = await request("/api/whoami", { method: "GET" }, clean);
      state.token = clean;
      state.principal = principal;
      if (clean) sessionStorage.setItem("z_agenthub_token", clean);
      else sessionStorage.removeItem("z_agenthub_token");
      showApp();
      showBanner("");
      renderUserChip();
      setConnection(true, principal.anonymous ? "本机免鉴权" : "已连接");
      await loadAll();
      const pending = state.pendingView || "dashboard";
      state.pendingView = "";
      switchView(pending);
      return true;
    } catch (err) {
      if (!silent) {
        const reason = err.status === 401 ? "访问令牌无效或未提供" : (err.message || "无法连接服务");
        $("login-error").textContent = "无法进入控制台：" + reason + "。请检查令牌或服务地址后重试。";
      }
      return false;
    }
  }

  function logout(message) {
    state.token = "";
    state.principal = null;
    sessionStorage.removeItem("z_agenthub_token");
    setConnection(false, "未连接");
    closePalette(false);
    showBanner("");
    showLogin(message || "");
  }

  async function loadAll() {
    try {
      const [health, manifest, tools, subagents, workflows, tasks, triggers, checkpoints, sessions, runtime] = await Promise.all([
        request("/api/health"),
        request("/api/manifest"),
        request("/api/tools"),
        request("/api/subagents"),
        request("/api/workflows"),
        request("/api/tasks?limit=100"),
        request("/api/triggers"),
        request("/api/checkpoints"),
        request("/api/sessions?limit=100"),
        request("/api/runtime/backends"),
      ]);
      state.health = health;
      state.manifest = manifest;
      state.tools = (tools && tools.tools) || [];
      state.subagents = (subagents && subagents.subagents) || {};
      state.workflows = (workflows && workflows.workflows) || {};
      state.tasks = (tasks && tasks.tasks) || [];
      state.triggers = (triggers && triggers.triggers) || [];
      state.checkpoints = (checkpoints && checkpoints.checkpoints) || [];
      state.sessions = (sessions && sessions.sessions) || [];
      if (runtime) {
        if (state.runtime && state.runtime.services) state.runtime = Object.assign({}, state.runtime, runtime);
        else {
          state.runtime = runtime;
          state.runtimeDraft = runtime.selected || "auto";
        }
      }
      if (!state.currentSessionId || !state.sessions.some((s) => s.id === state.currentSessionId)) {
        state.currentSessionId = state.sessions.length ? state.sessions[0].id : null;
      }
      renderAgents();
      renderSessionSelect();
      renderCurrentView();
      setConnection(health && health.ok, health && health.ok ? "健康" : "存在告警");
      showBanner("");
    } catch (err) {
      if (err.status === 401) logout("登录已失效，请重新输入访问令牌。");
      else {
        setConnection(false, "连接异常");
        showBanner("无法读取控制台数据：" + (err.message || "服务未响应") + "。请确认 Hub 仍在运行，然后点右侧「重试连接」。");
        toast(err.message || "加载失败", true);
      }
    }
  }

  async function refreshTasks(silent) {
    try {
      const filter = state.taskFilter ? ("&status=" + encodeURIComponent(state.taskFilter)) : "";
      const data = await request("/api/tasks?limit=100" + filter);
      state.tasks = (data && data.tasks) || [];
      if (state.view === "tasks") renderTaskList();
      if (state.view === "dashboard") renderDashboard();
      if (state.selectedTaskId) await loadTaskDetail(state.selectedTaskId, true);
    } catch (err) {
      if (!silent) toast(err.message || "刷新任务失败", true);
    }
  }

  function renderAgents() {
    const selectChat = $("chat-agent");
    const selectTask = $("task-agent");
    const chatValue = selectChat.value || "default";
    const taskValue = selectTask.value || "default";
    for (const select of [selectChat, selectTask]) {
      clear(select);
      select.appendChild(el("option", { value: "default", text: "default · Hub 默认智能体" }));
      for (const [name, spec] of Object.entries(state.subagents || {})) {
        if (name === "default") continue;
        const desc = spec.description ? (" · " + spec.description) : "";
        select.appendChild(el("option", { value: name, text: name + desc }));
      }
    }
    selectChat.value = Array.from(selectChat.options).some((o) => o.value === chatValue) ? chatValue : "default";
    selectTask.value = Array.from(selectTask.options).some((o) => o.value === taskValue) ? taskValue : "default";
  }

  function statCard(label, value, sub) {
    return el("div", { className: "stat-card" },
      el("div", { className: "stat-label", text: label }),
      el("div", { className: "stat-value", text: String(value) }),
      el("div", { className: "stat-sub", text: sub || "" })
    );
  }

  function kv(key, value) {
    return el("div", { className: "kv" },
      el("div", { className: "k", text: key }),
      el("div", { className: "v", text: value === undefined || value === null || value === "" ? "—" : String(value) })
    );
  }

  function renderDashboard() {
    const health = state.health || {};
    const manifest = state.manifest || {};
    const orchestration = health.orchestration || {};
    const taskCounts = orchestration.tasks || {};
    const connectors = health.connectors || [];
    const upCount = connectors.filter((c) => c.status === "up").length;
    const stats = clear($("stat-grid"));
    stats.appendChild(statCard("Hub 版本", manifest.hub_version || "—", "manifest schema v" + (manifest.schema_version || "?")));
    stats.appendChild(statCard("工具数", health.tools ?? state.tools.length, "已注册 ToolSpec"));
    stats.appendChild(statCard("连接器在线", upCount + " / " + connectors.length, "内置 / LingoFuse / MCP"));
    stats.appendChild(statCard("任务", taskCounts.running || 0, "运行中；总计 " + (orchestration.total_tasks || 0)));
    stats.appendChild(statCard("工作流", (orchestration.workflows || []).length, "DAG 已配置"));
    stats.appendChild(statCard("子智能体", Math.max(0, (orchestration.subagents || []).length - 1), "不含 default"));
    stats.appendChild(statCard("触发器", (state.triggers || []).length, "interval / once / event"));
    stats.appendChild(statCard("检查点", (health.checkpoints && health.checkpoints.count) || 0, health.checkpoints && health.checkpoints.enabled ? "已启用" : "未启用"));

    const connBox = clear($("connector-list"));
    if (!connectors.length) {
      connBox.appendChild(emptyState("暂无连接器", "连接器由部署配置提供；内置 / LingoFuse / MCP 就绪后会显示在这里。"));
    }
    for (const connector of connectors) {
      connBox.appendChild(el("div", { className: "item-row" },
        el("div", { className: "item-main" },
          el("div", { className: "item-title" }, connector.id + " ", badge(statusLabel(connector.status), statusKind(connector.status))),
          el("div", { className: "item-sub", text: connector.kind + " · language=" + (connector.language || "agnostic") + (connector.error ? (" · " + connector.error) : "") })
        )
      ));
    }

    const recent = clear($("recent-tasks"));
    const recentTasks = (state.tasks || []).slice(0, 6);
    if (!recentTasks.length) {
      recent.appendChild(emptyState("还没有任务记录", "在「任务」或「对话」中提交第一条任务后，这里会列出最近 6 条及其状态。", "去创建任务", "tasks"));
    }
    for (const task of recentTasks) {
      recent.appendChild(el("div", { className: "item-row" },
        el("div", { className: "item-main" },
          el("div", { className: "item-title", text: task.name || task.id }),
          el("div", { className: "item-sub", text: task.kind + " · " + (task.agent || "workflow") + " · " + task.created_at })
        ),
        badge(statusLabel(task.status), statusKind(task.status))
      ));
    }

    const summary = clear($("manifest-summary"));
    summary.appendChild(kv("工作区", manifest.workspace));
    summary.appendChild(kv("语言", (manifest.languages || []).join(", ") || "—"));
    summary.appendChild(kv("模型", ((manifest.model || {}).provider || "—") + " / " + ((manifest.model || {}).model || "—")));
    summary.appendChild(kv("权限模式", (manifest.permission || {}).mode));
    summary.appendChild(kv("编排", manifest.orchestration && manifest.orchestration.enabled ? "启用" : "禁用"));
    summary.appendChild(kv("部署租户", ((manifest.deployment || {}).tenants || []).join(", ") || "default"));
  }

  function messageText(content) {
    if (typeof content === "string") return content;
    if (Array.isArray(content)) {
      return content
        .filter((item) => item && item.type === "text")
        .map((item) => item.text || "")
        .join("\n");
    }
    return content === undefined || content === null ? "" : String(content);
  }

  function renderSessionSelect() {
    const select = $("chat-session");
    clear(select);
    if (!state.sessions.length) {
      select.appendChild(el("option", { value: "", text: "暂无会话，发送消息时自动创建" }));
      select.disabled = true;
    } else {
      select.disabled = false;
      for (const session of state.sessions) {
        const title = session.title || session.id;
        select.appendChild(el("option", {
          value: session.id,
          text: title + " · " + (session.turn_count || 0) + " 轮",
        }));
      }
      if (state.currentSessionId) select.value = state.currentSessionId;
    }
  }

  async function loadChatHistory() {
    const log = clear($("chat-log"));
    if (!state.currentSessionId) {
      log.appendChild(el("div", { className: "chat-empty", text: "开始新的多轮会话。会话历史会持久化到工作区 .z_agenthub/sessions。" }));
      return;
    }
    const data = await request("/api/sessions/" + encodeURIComponent(state.currentSessionId));
    const session = (data && data.session) || {};
    const messages = session.messages || [];
    let rendered = 0;
    for (const message of messages) {
      if (!message || (message.role !== "user" && message.role !== "assistant")) continue;
      const text = messageText(message.content).trim();
      if (!text) continue;
      if (message.role === "user") addChat("user", text, "你 · " + (session.agent || "default"));
      else addChat("assistant", text, "assistant · 历史记录", { copy: true });
      rendered += 1;
    }
    if (!rendered) {
      log.appendChild(el("div", { className: "chat-empty", text: "这个会话还没有消息。在下方输入内容，或点一个示例问题开始对话。" }));
    }
    state.chatFollow = true;
    scrollChatToBottom(true);
    updateJumpButton();
  }

  async function refreshSessions(preferredId) {
    const data = await request("/api/sessions?limit=100");
    state.sessions = (data && data.sessions) || [];
    if (preferredId) state.currentSessionId = preferredId;
    if (!state.currentSessionId || !state.sessions.some((s) => s.id === state.currentSessionId)) {
      state.currentSessionId = state.sessions.length ? state.sessions[0].id : null;
    }
    renderSessionSelect();
    await loadChatHistory();
  }

  async function createSession() {
    try {
      const data = await request("/api/sessions", {
        method: "POST",
        body: { agent: $("chat-agent").value || "default" },
      });
      const session = data && data.session;
      await refreshSessions(session && session.id);
      $("chat-input").focus();
      return session;
    } catch (err) {
      toast(err.message || "新建会话失败", true);
      return null;
    }
  }

  function chatNearBottom() {
    const log = $("chat-log");
    return (log.scrollHeight - log.scrollTop - log.clientHeight) < 48;
  }

  function scrollChatToBottom(force) {
    const log = $("chat-log");
    if (!force && !state.chatFollow) return;
    log.scrollTop = log.scrollHeight;
  }

  function updateJumpButton() {
    const log = $("chat-log");
    const hasMessages = Boolean(log.querySelector(".chat-msg"));
    $("chat-jump-btn").hidden = !hasMessages || state.chatFollow;
  }

  function copyText(text) {
    if (!text || !String(text).trim()) { toast("没有可复制的内容", true); return; }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(
        () => toast("已复制到剪贴板"),
        () => toast("浏览器拒绝了剪贴板访问，请手动选择文本复制", true)
      );
      return;
    }
    toast("当前浏览器不支持一键复制，请手动选择文本复制", true);
  }

  function addChat(role, text, meta, options) {
    const log = $("chat-log");
    const empty = log.querySelector(".chat-empty");
    if (empty) empty.remove();
    const box = el("div", { className: "chat-msg " + role });
    if (meta) box.appendChild(el("div", { className: "chat-meta", text: meta }));
    const body = el("div", { className: "chat-body", text: text });
    box.appendChild(body);
    if (options && options.copy) {
      const actions = el("div", { className: "chat-actions" });
      actions.appendChild(el("button", {
        type: "button",
        className: "ghost small-btn",
        text: "复制回答",
        onClick: () => copyText(body.textContent),
      }));
      box.appendChild(actions);
    }
    log.appendChild(box);
    updateJumpButton();
    scrollChatToBottom(options && options.forceScroll);
    return box;
  }

  async function streamTaskEvents(taskId, onEvent, signal) {
    const headers = { Accept: "text/event-stream" };
    if (state.token) headers.Authorization = "Bearer " + state.token;
    const response = await fetch("/api/tasks/" + encodeURIComponent(taskId) + "/events", {
      method: "GET",
      headers,
      signal,
    });
    if (!response.ok) {
      let data = null;
      try { data = await response.json(); } catch (err) { data = null; }
      throw new Error((data && data.error) ? data.error : ("HTTP " + response.status));
    }
    if (!response.body) throw new Error("当前浏览器不支持流式响应");
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let completed = false;

    function consume(block) {
      let eventName = "message";
      let frameId = null;
      const dataLines = [];
      for (const rawLine of block.split(/\r?\n/)) {
        if (!rawLine || rawLine.startsWith(":")) continue;
        const colon = rawLine.indexOf(":");
        const field = colon >= 0 ? rawLine.slice(0, colon) : rawLine;
        let value = colon >= 0 ? rawLine.slice(colon + 1) : "";
        if (value.startsWith(" ")) value = value.slice(1);
        if (field === "event") eventName = value;
        else if (field === "data") dataLines.push(value);
        else if (field === "id") frameId = value;
      }
      if (!dataLines.length) return;
      let payload = null;
      try { payload = JSON.parse(dataLines.join("\n")); }
      catch (err) { return; }
      if (eventName === "stream_end") completed = true;
      onEvent(eventName, payload, frameId);
    }

    while (true) {
      const chunk = await reader.read();
      if (chunk.done) break;
      buffer += decoder.decode(chunk.value, { stream: true });
      let boundary = buffer.indexOf("\n\n");
      while (boundary >= 0) {
        const block = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        consume(block);
        boundary = buffer.indexOf("\n\n");
      }
    }
    if (buffer.trim()) consume(buffer);
    return completed;
  }

  async function waitForTask(taskId) {
    for (let i = 0; i < 180; i += 1) {
      const task = await request("/api/tasks/" + encodeURIComponent(taskId));
      if (["succeeded", "failed", "cancelled"].includes(task.status)) return task;
      await new Promise((resolve) => window.setTimeout(resolve, 1000));
    }
    throw new Error("等待任务超时");
  }

  let activeChat = null;

  async function stopChat() {
    if (!activeChat) return;
    activeChat.stopped = true;
    const taskId = activeChat.taskId;
    if (activeChat.metaNode) activeChat.metaNode.textContent = activeChat.agent + " · 正在停止…";
    if (taskId) {
      try { await request("/api/tasks/" + encodeURIComponent(taskId) + "/cancel", { method: "POST", body: {} }); }
      catch (err) { toast("取消请求未确认：" + (err.message || "服务未响应"), true); }
    }
    if (activeChat && activeChat.controller) {
      try { activeChat.controller.abort(); } catch (err) { /* ignore */ }
    }
  }

  async function sendChat(event) {
    event.preventDefault();
    if (activeChat) return;
    const input = $("chat-input");
    const message = input.value.trim();
    if (!message) { input.focus(); return; }
    const agent = $("chat-agent").value || "default";
    const wait = $("chat-wait").checked;
    const button = $("chat-send-btn");
    button.disabled = true;
    try {
      if (!state.currentSessionId) {
        const created = await request("/api/sessions", { method: "POST", body: { agent } });
        state.currentSessionId = created.session.id;
        await refreshSessions(state.currentSessionId);
      }
      const sessionId = state.currentSessionId;
      input.value = "";
      state.chatFollow = true;
      addChat("user", message, "你 · " + agent, { forceScroll: true });
      const placeholder = addChat("assistant", wait ? "正在连接模型…" : "任务已提交后台运行", agent + " · 等待响应", { forceScroll: true });
      placeholder.setAttribute("aria-busy", "true");
      const metaNode = placeholder.querySelector(".chat-meta");
      const bodyNode = placeholder.querySelector(".chat-body");
      let streamed = "";
      let hadContent = false;
      const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
      activeChat = { taskId: null, stopped: false, controller, placeholder, bodyNode, metaNode, agent };
      const finishPlaceholder = (statusText) => {
        placeholder.removeAttribute("aria-busy");
        if (metaNode) metaNode.textContent = agent + " · " + statusText;
      };
      const offerCopy = () => {
        if (placeholder.querySelector(".chat-actions") || !bodyNode.textContent.trim()) return;
        const actions = el("div", { className: "chat-actions" });
        actions.appendChild(el("button", {
          type: "button",
          className: "ghost small-btn",
          text: "复制回答",
          onClick: () => copyText(bodyNode.textContent),
        }));
        placeholder.appendChild(actions);
      };
      try {
        const data = await request("/api/sessions/" + encodeURIComponent(sessionId) + "/messages", {
          method: "POST",
          body: { message, agent, wait: false },
        });
        let task = data.task;
        activeChat.taskId = data.task_id;
        if (wait && !["succeeded", "failed", "cancelled"].includes(task.status)) {
          $("chat-send-btn").hidden = true;
          $("chat-stop-btn").hidden = false;
          await streamTaskEvents(data.task_id, (eventName, payload) => {
            if (activeChat && activeChat.stopped) return;
            if (eventName === "content") {
              streamed += String(payload.text || "");
              hadContent = true;
              bodyNode.textContent = streamed;
              scrollChatToBottom();
            } else if (eventName === "reasoning") {
              if (metaNode) metaNode.textContent = agent + " · 思考中…";
            } else if (eventName === "stage") {
              if (metaNode) metaNode.textContent = agent + " · 第 " + (payload.step || 1) + " 步";
            } else if (eventName === "tool_call") {
              if (metaNode) metaNode.textContent = agent + " · 调用工具 " + (payload.name || "");
            } else if (eventName === "tool_result") {
              if (metaNode) metaNode.textContent = agent + " · 工具 " + (payload.name || "") + (payload.ok ? " 完成" : " 失败");
            } else if (eventName === "task_finished" && payload.answer) {
              if (payload.answer.length > streamed.length) {
                streamed = String(payload.answer);
                hadContent = true;
                bodyNode.textContent = streamed;
                scrollChatToBottom();
              }
            }
          }, controller ? controller.signal : undefined);
          if (activeChat && activeChat.stopped) return;
          task = await request("/api/tasks/" + encodeURIComponent(data.task_id));
        } else if (!["succeeded", "failed", "cancelled"].includes(task.status)) {
          bodyNode.textContent = "任务已在后台运行：" + data.task_id + "\n可切换到「任务」查看进度与结果。";
          finishPlaceholder("后台运行");
          toast("任务已在后台运行：" + data.task_id);
        }
        if (activeChat && activeChat.stopped) return;
        if (task.status === "succeeded") {
          const answer = task.result && task.result.answer;
          if (answer && (!hadContent || answer.length > streamed.length)) bodyNode.textContent = answer;
          if (!bodyNode.textContent.trim()) bodyNode.textContent = "（子智能体没有返回回答内容）";
          finishPlaceholder("已完成");
          offerCopy();
          await refreshSessions(sessionId);
        } else if (task.status === "cancelled") {
          placeholder.remove();
          addChat("error", "任务已取消：" + (task.error || "未提供原因") + "。可以修改描述后重新发送。", task.id);
        } else if (task.status === "failed") {
          placeholder.remove();
          addChat("error", "任务失败：" + (task.error || "子智能体未返回错误详情") + "。可检查模型与工具配置后重试。", task.id);
        } else {
          finishPlaceholder(statusLabel(task.status));
        }
        refreshTasks(true);
      } catch (err) {
        if (activeChat && activeChat.stopped) {
          const kept = hadContent ? streamed : bodyNode.textContent;
          bodyNode.textContent = kept ? (kept + "\n\n（已停止，以上为已生成内容）") : "已停止，未生成内容。";
          finishPlaceholder("已停止");
          offerCopy();
          refreshTasks(true);
        } else {
          placeholder.remove();
          addChat("error", "请求失败：" + (err.message || "未知错误") + "。已输入的内容仍保留在页面中，可稍后重试。", agent);
        }
      }
    } catch (err) {
      toast("无法创建会话：" + (err.message || "服务未响应"), true);
    } finally {
      activeChat = null;
      button.disabled = false;
      $("chat-send-btn").hidden = false;
      $("chat-stop-btn").hidden = true;
      input.focus();
    }
  }

  function taskRow(task) {
    const selected = task.id === state.selectedTaskId;
    const meta = el("div", { className: "task-meta" },
      badge(statusLabel(task.status), statusKind(task.status)),
      el("span", { className: "muted small", text: task.kind + " · " + (task.agent || "workflow") }),
      el("span", { className: "muted small", text: "尝试 " + (task.attempts || 0) })
    );
    const actions = el("div", { className: "item-actions" });
    if (["pending", "running"].includes(task.status)) {
      actions.appendChild(el("button", {
        className: "danger small-btn", text: "取消",
        onClick: async (ev) => {
          ev.stopPropagation();
          try { await request("/api/tasks/" + encodeURIComponent(task.id) + "/cancel", { method: "POST", body: {} }); toast("已请求取消"); await refreshTasks(true); }
          catch (err) { toast(err.message, true); }
        },
      }));
    }
    if (["failed", "cancelled"].includes(task.status)) {
      actions.appendChild(el("button", {
        className: "secondary small-btn", text: "恢复",
        onClick: async (ev) => {
          ev.stopPropagation();
          try { await request("/api/tasks/" + encodeURIComponent(task.id) + "/resume", { method: "POST", body: {} }); toast("已恢复任务"); await refreshTasks(true); }
          catch (err) { toast(err.message, true); }
        },
      }));
    }
    return el("div", {
      className: "task-row" + (selected ? " selected" : ""),
      onClick: () => { state.selectedTaskId = task.id; renderTaskList(); loadTaskDetail(task.id); },
    },
      el("div", { className: "item-main" },
        el("div", { className: "item-title", text: task.name || task.id }),
        el("div", { className: "item-sub", text: task.id + " · " + (task.created_at || "") }),
        meta
      ),
      actions
    );
  }

  function renderTaskList() {
    const box = clear($("task-list"));
    if (!state.tasks.length) {
      if (state.taskFilter) {
        const clearBtn = el("button", {
          type: "button",
          className: "secondary small-btn",
          text: "清除筛选",
          onClick: async () => {
            $("task-filter").value = "";
            state.taskFilter = "";
            await refreshTasks();
          },
        });
        const stateBox = emptyState("没有匹配「" + statusLabel(state.taskFilter) + "」状态的任务", "当前筛选：状态=" + statusLabel(state.taskFilter) + "；共 0 条。");
        stateBox.appendChild(clearBtn);
        box.appendChild(stateBox);
      } else {
        box.appendChild(emptyState("暂无任务", "在上方填写任务描述并提交，或到「对话」里发送一条消息；任务进度与结果会出现在这里。", "去对话", "chat"));
      }
      return;
    }
    for (const task of state.tasks) box.appendChild(taskRow(task));
  }

  async function loadTaskDetail(taskId, silent) {
    try {
      const task = await request("/api/tasks/" + encodeURIComponent(taskId));
      if (state.selectedTaskId !== taskId) return;
      const box = clear($("task-detail"));
      const actions = el("div", { className: "item-actions" });
      if (["pending", "running"].includes(task.status)) {
        actions.appendChild(el("button", {
          className: "danger small-btn", text: "取消任务",
          onClick: async () => {
            try { await request("/api/tasks/" + encodeURIComponent(task.id) + "/cancel", { method: "POST", body: {} }); toast("已请求取消"); await refreshTasks(true); }
            catch (err) { toast(err.message, true); }
          },
        }));
      }
      if (["failed", "cancelled"].includes(task.status)) {
        actions.appendChild(el("button", {
          className: "secondary small-btn", text: "恢复任务",
          onClick: async () => {
            try { await request("/api/tasks/" + encodeURIComponent(task.id) + "/resume", { method: "POST", body: {} }); toast("已恢复任务"); await refreshTasks(true); }
            catch (err) { toast(err.message, true); }
          },
        }));
      }
      box.appendChild(el("div", { className: "item-row" },
        el("div", { className: "item-main" },
          el("div", { className: "item-title", text: task.name || task.id }),
          el("div", { className: "item-sub", text: task.id })
        ),
        badge(statusLabel(task.status), statusKind(task.status))
      ));
      const grid = el("div", { className: "kv-grid" });
      grid.appendChild(kv("类型", task.kind));
      grid.appendChild(kv("智能体 / 工作流", task.agent || (task.metadata && task.metadata.workflow) || "—"));
      grid.appendChild(kv("尝试次数", task.attempts));
      grid.appendChild(kv("父任务", task.parent_id));
      grid.appendChild(kv("创建时间", task.created_at));
      grid.appendChild(kv("开始时间", task.started_at));
      grid.appendChild(kv("结束时间", task.finished_at));
      grid.appendChild(kv("错误", task.error));
      box.appendChild(grid);
      if (actions.childNodes.length) box.appendChild(actions);
      if (task.result && task.result.answer) {
        box.appendChild(el("h4", { text: "回答" }));
        box.appendChild(el("pre", { className: "json-box", text: task.result.answer }));
      }
      box.appendChild(el("h4", { text: "原始结果" }));
      box.appendChild(el("pre", { className: "json-box", text: JSON.stringify(task.result, null, 2) }));
      if (task.metadata && task.metadata.nodes) {
        box.appendChild(el("h4", { text: "工作流节点状态" }));
        box.appendChild(el("pre", { className: "json-box", text: JSON.stringify(task.metadata.nodes, null, 2) }));
      }
    } catch (err) {
      if (!silent) toast(err.message || "读取任务详情失败", true);
    }
  }

  function renderWorkflows() {
    const box = clear($("workflow-list"));
    const entries = Object.entries(state.workflows || {});
    if (!entries.length) {
      box.appendChild(el("article", { className: "panel" },
        emptyState("尚未配置工作流", "在配置文件的 orchestration.workflows 中声明 DAG 节点后，这里会列出工作流、输入与运行按钮。")
      ));
      return;
    }
    for (const [name, wf] of entries) {
      const input = el("textarea", { rows: "2", placeholder: "工作流 input，例如：分析当前项目结构" });
      const vars = el("textarea", { rows: "2", placeholder: '可选 variables JSON，例如 {"topic":"demo"}' });
      const nodeList = el("div", { className: "node-list" });
      for (const node of (wf.nodes || [])) {
        const dep = (node.depends_on && node.depends_on.length) ? (" ← " + node.depends_on.join(", ")) : "";
        const detail = node.type === "tool" ? ("tool=" + node.tool) : ("agent=" + (node.agent || "default"));
        nodeList.appendChild(el("div", {
          className: "node-row",
          text: node.id + " [" + node.type + "] " + detail + dep + (node.type === "agent" ? (" · " + (node.prompt || "").slice(0, 90)) : ""),
        }));
      }
      const runBtn = el("button", { className: "primary", text: "运行工作流" });
      runBtn.addEventListener("click", async () => {
        let variables = {};
        if (vars.value.trim()) {
          try { variables = JSON.parse(vars.value); }
          catch (err) { toast("variables 不是合法 JSON", true); return; }
          if (typeof variables !== "object" || Array.isArray(variables)) { toast("variables 必须是 JSON 对象", true); return; }
        }
        runBtn.disabled = true;
        try {
          const data = await request("/api/workflows/" + encodeURIComponent(name) + "/run", {
            method: "POST",
            body: { input: input.value, variables, wait: false },
          });
          toast("已提交工作流任务：" + data.task_id);
          await refreshTasks(true);
        } catch (err) { toast(err.message, true); }
        finally { runBtn.disabled = false; }
      });
      box.appendChild(el("article", { className: "panel workflow-card" },
        el("div", { className: "workflow-actions" },
          el("div", {},
            el("h3", { text: name }),
            el("div", { className: "muted small", text: wf.description || "未填写描述" })
          ),
          badge((wf.nodes || []).length + " 节点", "info")
        ),
        nodeList,
        el("div", { className: "field" }, el("label", { text: "输入" }), input),
        el("div", { className: "field" }, el("label", { text: "变量 JSON（可选）" }), vars),
        el("div", { className: "workflow-actions" }, runBtn)
      ));
    }
  }

  function renderTriggers() {
    const box = clear($("trigger-list"));
    if (!state.triggers.length) {
      box.appendChild(emptyState("没有配置触发器", "在配置文件的 orchestration.triggers 中添加 interval / once / event 触发器；热重载配置后会显示在这里。"));
      return;
    }
    for (const trigger of state.triggers) {
      const action = trigger.action || {};
      const actionText = action.workflow ? ("workflow=" + action.workflow) : ("prompt=" + (action.prompt || "").slice(0, 80));
      const stateInfo = trigger.state || {};
      const condition = trigger.type === "interval" ? ("每 " + trigger.every_seconds + " 秒") : (trigger.type === "once" ? ("执行于 " + trigger.run_at) : ("事件 " + trigger.event));
      box.appendChild(el("div", { className: "item-row" },
        el("div", { className: "item-main" },
          el("div", { className: "item-title" },
            trigger.id + " ",
            badge(trigger.enabled ? "已启用" : "已禁用", trigger.enabled ? "ok" : ""),
            " ",
            badge(trigger.type || "trigger", "info")
          ),
          el("div", { className: "item-sub", text: condition + " · " + actionText }),
          el("div", { className: "item-sub", text: "运行 " + (stateInfo.run_count || 0) + " 次 · 上次 " + (stateInfo.last_run || "—") + " · 下次 " + (stateInfo.next_run || "—") + (stateInfo.last_error ? (" · 错误：" + stateInfo.last_error) : "") })
        )
      ));
    }
  }

  function renderSystem() {
    const manifest = state.manifest || {};
    const deployment = manifest.deployment || {};
    const box = clear($("deployment-info"));
    box.appendChild(kv("Hub 版本", manifest.hub_version));
    box.appendChild(kv("监听地址", (deployment.host || "—") + ":" + (deployment.port || "—")));
    box.appendChild(kv("鉴权", deployment.auth_enabled ? "已启用" : "已关闭"));
    box.appendChild(kv("令牌数量", deployment.token_count));
    box.appendChild(kv("角色", (deployment.roles || []).join(", ")));
    box.appendChild(kv("租户", (deployment.tenants || []).join(", ") || (state.principal && state.principal.tenant)));
    box.appendChild(kv("当前用户", state.principal ? (state.principal.user + " / " + state.principal.role + " / " + state.principal.tenant) : "—"));
    box.appendChild(kv("工作区", manifest.workspace));

    const cpBox = clear($("checkpoint-list"));
    if (!state.checkpoints.length) {
      cpBox.appendChild(emptyState("暂无检查点", "启用检查点后，工具改写文件前会自动保存恢复点，可在这里回滚。"));
    }
    for (const cp of state.checkpoints) {
      const actions = el("div", { className: "item-actions" });
      if (state.principal && state.principal.role === "admin") {
        actions.appendChild(el("button", {
          className: "danger small-btn", text: "回滚",
          onClick: async () => {
            try {
              const result = await request("/api/checkpoints/rollback", { method: "POST", body: { checkpoint_id: cp.id } });
              toast(result.ok ? "已回滚检查点" : (result.error || "回滚失败"), !result.ok);
              loadAll();
            } catch (err) { toast(err.message, true); }
          },
        }));
      }
      cpBox.appendChild(el("div", { className: "item-row" },
        el("div", { className: "item-main" },
          el("div", { className: "item-title", text: cp.id }),
          el("div", { className: "item-sub", text: (cp.tool || "") + " · " + (cp.relative_path || cp.path || "") + " · " + (cp.created_at || "") })
        ),
        actions
      ));
    }
    renderRawJson();
  }

  function renderRawJson() {
    let data = null;
    if (state.rawTab === "health") data = state.health;
    else if (state.rawTab === "manifest") data = state.manifest;
    else data = state.tools;
    $("raw-json").textContent = JSON.stringify(data, null, 2);
  }

  // ------------------------------------------------------------ Runtime backends
  const RUNTIME_PHASE = {
    running: "运行中",
    starting: "启动中",
    stopped: "未启动",
    failed: "启动失败",
    unresponsive: "无响应",
  };

  function runtimeBackendLabel(id) {
    const list = (state.runtime && state.runtime.backends) || [];
    const found = list.find((b) => b.id === id);
    return found ? found.label : (id || "—");
  }

  function setRuntimeBusy(busy, message) {
    state.runtimeBusy = Boolean(busy);
    for (const id of ["runtime-apply-btn", "runtime-start-btn", "runtime-stop-btn", "runtime-restart-btn", "runtime-refresh-btn", "runtime-logs-btn"]) {
      const node = $(id);
      if (!node) continue;
      node.disabled = Boolean(busy) || node.dataset.locked === "1";
    }
    const status = $("runtime-action-status");
    if (status) status.textContent = message || "";
  }

  function fillRuntimeVllmForm(vllm) {
    const cfg = vllm || {};
    const set = (id, value) => {
      const node = $(id);
      if (node) node.value = value === undefined || value === null ? "" : String(value);
    };
    set("runtime-vllm-model", cfg.model || "");
    set("runtime-vllm-port", cfg.port || 19210);
    set("runtime-vllm-tp", cfg.tensor_parallel_size || 1);
    set("runtime-vllm-mem", cfg.gpu_memory_utilization || 0);
    set("runtime-vllm-len", cfg.max_model_len || 0);
  }

  function renderRuntime(options) {
    const report = state.runtime || {};
    const fillForm = Boolean(options && options.fillForm);
    const backends = report.backends || [];
    const selected = state.runtimeDraft || report.selected || "auto";
    if (!state.runtimeDraft) state.runtimeDraft = selected;
    const canOperate = !state.principal || ["admin", "operator"].includes(state.principal.role);

    const summary = clear($("runtime-summary"));
    const services = report.services || {};
    const activeKey = selected === "vllm" ? "vllm" : "llama";
    const activeStatus = services[activeKey] || (report.active && report.active.status) || {};
    const phaseText = RUNTIME_PHASE[activeStatus.phase] || activeStatus.phase || "未启动";
    summary.appendChild(statCard("当前选择", runtimeBackendLabel(report.selected || selected), "runtime.backend"));
    summary.appendChild(statCard(
      "生效后端",
      report.effective ? runtimeBackendLabel(report.effective) : "无可用后端",
      report.selected === "auto" ? "自动探测：CUDA → Vulkan → vLLM → CPU" : "手动选择"
    ));
    summary.appendChild(statCard("运行状态", phaseText, activeStatus.base_url || "尚未启动"));
    summary.appendChild(statCard(
      "对话模型",
      (report.agent && report.agent.model) || "未设置",
      (report.agent && report.agent.backend_url) || "—"
    ));

    const grid = clear($("runtime-backends"));
    for (const b of backends) {
      const available = Boolean(b.available);
      const isSelected = b.id === selected;
      const kind = available ? "ok" : ((b.status === "needs_model" || b.status === "unverified") ? "warn" : "bad");
      const statusText = available ? "可用" : (b.status === "needs_model" ? "待配置模型" : (b.status === "unverified" ? "未探测" : "不可用"));
      const head = el("span", { className: "runtime-card-head" },
        el("span", { className: "runtime-card-tag", text: b.id === "auto" ? "AUTO" : String(b.id).toUpperCase() }),
        el("span", { className: "runtime-card-title", text: b.label }),
        el("span", { className: "runtime-card-badges" },
          badge(statusText, kind),
          b.selected ? badge("已保存", "info") : "",
          (report.effective === b.id && b.id !== "auto") ? badge("生效中", "ok") : ""
        )
      );
      const card = el("button", {
        type: "button",
        className: "runtime-card" + (isSelected ? " selected" : "") + (available ? "" : " unavailable"),
        role: "radio",
        "aria-checked": String(isSelected),
        dataset: { backend: b.id },
        onClick: () => {
          if (state.runtimeBusy) return;
          state.runtimeDraft = b.id;
          renderRuntime();
        },
      }, head,
        el("span", { className: "runtime-card-desc", text: b.desc || "" }),
        el("span", { className: "runtime-card-detail", text: b.detail || (available ? "" : "未检测到可用运行时") })
      );
      grid.appendChild(card);
    }

    $("runtime-vllm-note").hidden = selected !== "vllm";
    if (fillForm) fillRuntimeVllmForm(report.vllm || {});

    const statusBox = clear($("runtime-status"));
    const statusBackend = selected === "auto" ? (report.effective || "cpu") : selected;
    const isVllm = statusBackend === "vllm";
    const vllmCfg = report.vllm || {};
    statusBox.appendChild(kv("后端类型", isVllm ? "vLLM · OpenAI 兼容服务" : ("llama.cpp · " + (statusBackend === "cuda" ? "CUDA" : "CPU"))));
    statusBox.appendChild(kv("阶段", phaseText));
    statusBox.appendChild(kv("进程 PID", activeStatus.pid || "—"));
    statusBox.appendChild(kv("监听地址", activeStatus.host ? (activeStatus.host + ":" + (activeStatus.port || "—")) : "—"));
    statusBox.appendChild(kv("OpenAI 地址", activeStatus.base_url || "—"));
    statusBox.appendChild(kv("模型", activeStatus.model || (report.agent && report.agent.model) || "—"));
    statusBox.appendChild(kv(
      isVllm ? "别名 / 并行" : "预设",
      isVllm
        ? ((vllmCfg.served_model_name || activeStatus.alias || "默认") + " · TP" + (vllmCfg.tensor_parallel_size || 1) + "/PP" + (vllmCfg.pipeline_parallel_size || 1))
        : (activeStatus.profile || (report.llama && report.llama.profile) || "—")
    ));
    statusBox.appendChild(kv("已加载模型", (activeStatus.served_models || []).join("、") || "—"));
    statusBox.appendChild(kv("日志文件", activeStatus.log_file || "—"));
    statusBox.appendChild(kv("最近错误", activeStatus.last_error || "无"));

    for (const id of ["runtime-apply-btn", "runtime-start-btn", "runtime-stop-btn", "runtime-restart-btn"]) {
      const node = $(id);
      if (!node) continue;
      node.dataset.locked = canOperate ? "0" : "1";
      node.disabled = state.runtimeBusy || !canOperate;
    }
    if (!state.runtimeBusy) {
      $("runtime-action-status").textContent = canOperate ? "" : "当前角色只读：切换与启停需要 operator 及以上权限";
    }
  }

  async function loadRuntimeLogs() {
    try {
      const data = await request("/api/runtime/logs?lines=80");
      $("runtime-logs").textContent = (data && data.lines)
        ? data.lines
        : "（暂无日志：后端尚未启动过，或日志文件为空）";
    } catch (err) {
      $("runtime-logs").textContent = "读取日志失败：" + (err.message || "未知错误");
    }
  }

  async function loadRuntime(silent, refreshForm) {
    try {
      const data = await request("/api/runtime/status");
      state.runtime = data;
      if (refreshForm || !state.runtimeDraft) state.runtimeDraft = data.selected || "auto";
      renderRuntime({ fillForm: Boolean(refreshForm) });
      await loadRuntimeLogs();
    } catch (err) {
      if (!silent) toast(err.message || "读取运行时状态失败", true);
    }
  }

  async function runtimeApply() {
    if (state.runtimeBusy) return;
    const draft = state.runtimeDraft || "auto";
    const body = { backend: draft };
    if (draft === "vllm") {
      body.vllm = {
        model: $("runtime-vllm-model").value.trim(),
        port: Math.max(1, Number($("runtime-vllm-port").value || 19210) || 19210),
        tensor_parallel_size: Math.max(1, Number($("runtime-vllm-tp").value || 1) || 1),
        gpu_memory_utilization: Math.max(0, Math.min(1, Number($("runtime-vllm-mem").value || 0) || 0)),
        max_model_len: Math.max(0, Number($("runtime-vllm-len").value || 0) || 0),
      };
    }
    setRuntimeBusy(true, "正在保存并重载配置…");
    try {
      const data = await request("/api/runtime/select", { method: "POST", body });
      state.runtime = data;
      state.runtimeDraft = data.selected || draft;
      renderRuntime({ fillForm: true });
      await loadRuntimeLogs();
      const entry = (data.backends || []).find((b) => b.id === state.runtimeDraft);
      if (entry && !entry.available) {
        toast("后端已保存，但当前不可用：" + (entry.detail || entry.status), true);
      } else {
        toast("已保存推理运行时后端：" + runtimeBackendLabel(state.runtimeDraft));
      }
      await loadAll();
      if (state.view === "runtime") await loadRuntime(true, true);
    } catch (err) {
      toast(err.message || "保存运行时后端失败", true);
    } finally {
      setRuntimeBusy(false);
    }
  }

  async function runtimeAction(action) {
    if (state.runtimeBusy) return;
    const labels = { start: "正在启动后端…", stop: "正在停止后端…", restart: "正在重启后端…" };
    setRuntimeBusy(true, labels[action] || "正在处理…");
    try {
      const data = await request("/api/runtime/" + action, { method: "POST", body: {} });
      if (data && data.ok === false) {
        toast(data.error || (data.start && data.start.error) || "运行时操作失败", true);
      } else {
        toast(action === "start" ? "后端已启动" : (action === "stop" ? "后端已停止" : "后端已重启"));
      }
      await loadRuntime(true, false);
      await loadRuntimeLogs();
    } catch (err) {
      toast(err.message || "运行时操作失败", true);
    } finally {
      setRuntimeBusy(false);
    }
  }

  function initRuntimeEvents() {
    $("runtime-refresh-btn").addEventListener("click", async () => {
      if (state.runtimeBusy) return;
      setRuntimeBusy(true, "正在重新探测后端…");
      try {
        const data = await request("/api/runtime/status");
        state.runtime = data;
        state.runtimeDraft = data.selected || "auto";
        renderRuntime({ fillForm: true });
        await loadRuntimeLogs();
        toast("已重新探测运行时后端");
      } catch (err) {
        toast(err.message || "探测运行时后端失败", true);
      } finally {
        setRuntimeBusy(false);
      }
    });
    $("runtime-apply-btn").addEventListener("click", runtimeApply);
    $("runtime-start-btn").addEventListener("click", () => runtimeAction("start"));
    $("runtime-stop-btn").addEventListener("click", () => runtimeAction("stop"));
    $("runtime-restart-btn").addEventListener("click", () => runtimeAction("restart"));
    $("runtime-logs-btn").addEventListener("click", () => loadRuntimeLogs());
  }

  // ------------------------------------------------------------ Weaver (RAG)
  function parseTags(value) {
    return String(value || "").split(/[,，;；\s]+/).map((s) => s.trim()).filter(Boolean);
  }

  function formatBytes(n) {
    const value = Number(n || 0);
    if (!value) return "0 B";
    if (value >= 1024 * 1024) return (value / (1024 * 1024)).toFixed(1).replace(/\.0$/, "") + " MB";
    if (value >= 1024) return (value / 1024).toFixed(1).replace(/\.0$/, "") + " KB";
    return value + " B";
  }

  function readFileBase64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const text = String(reader.result || "");
        const idx = text.indexOf(",");
        resolve(idx >= 0 ? text.slice(idx + 1) : text);
      };
      reader.onerror = () => reject(new Error("读取文件失败：" + file.name));
      reader.readAsDataURL(file);
    });
  }

  async function loadWeaver(silent) {
    try {
      const [status, docs] = await Promise.all([
        request("/api/weaver/status"),
        request("/api/rag/documents"),
      ]);
      state.weaver = status;
      state.weaverDocuments = (docs && docs.documents) || [];
      renderWeaverStatus();
      renderWeaverDocs();
      renderWeaverFiles();
    } catch (err) {
      if (!silent) toast(err.message || "读取 Weaver 状态失败", true);
    }
  }

  function renderWeaverStatus() {
    const grid = clear($("weaver-status-grid"));
    const status = state.weaver || {};
    const rag = status.rag || {};
    const stats = rag.stats || {};
    const weaver = status.weaver || {};
    const wiki = weaver.wiki || {};
    grid.appendChild(statCard("RAG 文档", stats.documents ?? 0, "分块 " + (stats.chunks ?? 0)));
    grid.appendChild(statCard("向量维度", stats.embedding_dim ?? "—", stats.embedding_model || "未配置嵌入模型"));
    grid.appendChild(statCard("上传上限", formatBytes(weaver.upload_max_bytes || 0), "单文件 · 浏览器 Base64 上传"));
    grid.appendChild(statCard(
      "Wiki 页面",
      (wiki.stats && wiki.stats.pages !== undefined) ? wiki.stats.pages : "—",
      wiki.connected ? ("已连接 · 待审核 " + ((wiki.stats && wiki.stats.pending) || 0)) : (wiki.enabled ? "未连接" : "未配置")
    ));
    $("weaver-upload-hint").textContent =
      "上限 " + formatBytes(weaver.upload_max_bytes || 0) + " · 支持 " + ((weaver.supported_extensions || []).length) + " 种格式";

    const pill = $("weaver-wiki-pill");
    const info = clear($("weaver-wiki-info"));
    if (!wiki.enabled) {
      pill.textContent = "未配置";
      pill.className = "status-pill";
      info.appendChild(kv("Wiki 地址", "未配置"));
      info.appendChild(kv("说明", "在 rag.weaver.wiki_base_url 配置 zWiki-LF 地址后即可同步与回写。"));
    } else {
      pill.textContent = wiki.connected ? "已连接" : "不可用";
      pill.className = "status-pill " + (wiki.connected ? "ok" : "bad");
      info.appendChild(kv("Wiki 地址", wiki.base_url));
      info.appendChild(kv(
        "页面 / 修订",
        wiki.connected ? ((wiki.stats.pages ?? 0) + " / " + (wiki.stats.revisions ?? 0)) : (wiki.error || "连接失败")
      ));
      info.appendChild(kv("待审核提交", wiki.connected ? String(wiki.stats.pending ?? 0) : "—"));
      info.appendChild(kv("上次同步", wiki.last_sync_at ? (wiki.last_sync_at + " · " + (wiki.synced_pages || 0) + " 页") : "尚未同步"));
    }
    const disabled = !wiki.enabled || !wiki.connected;
    $("weaver-wiki-sync-btn").disabled = disabled;
    $("weaver-wiki-full-btn").disabled = disabled;
    $("weaver-wiki-search-btn").disabled = disabled;
  }

  function fileGlyph() {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", "M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8zM14 3v5h5");
    svg.appendChild(path);
    return svg;
  }

  function renderWeaverFiles() {
    const box = clear($("weaver-file-list"));
    const files = state.weaverFiles || [];
    for (const file of files) {
      box.appendChild(el("div", { className: "file-item" },
        el("span", { className: "file-icon", "aria-hidden": "true" }, fileGlyph()),
        el("div", { className: "file-main" },
          el("div", { className: "file-name", text: file.name }),
          el("div", { className: "file-size", text: formatBytes(file.size) })
        ),
        el("button", {
          type: "button",
          className: "ghost small-btn",
          text: "移除",
          "aria-label": "移除 " + file.name,
          onClick: () => {
            state.weaverFiles = (state.weaverFiles || []).filter((f) => f !== file);
            renderWeaverFiles();
          },
        })
      ));
    }
  }

  function setWeaverFiles(fileList) {
    const incoming = Array.from(fileList || []);
    const current = state.weaverFiles || [];
    for (const file of incoming) {
      if (!current.some((f) => f.name === file.name && f.size === file.size)) current.push(file);
    }
    state.weaverFiles = current;
    renderWeaverFiles();
  }

  function renderHits(box, hits, citations) {
    clear(box);
    const citationMap = {};
    for (const item of citations || []) citationMap[item.chunk_id] = item.ref;
    if (!hits.length) {
      box.appendChild(emptyState("没有命中任何分块", "请确认文档已入库，或换一个检索关键词；也可以点右侧「上传文档」把资料喂进知识库。"));
      return;
    }
    hits.forEach((hit, index) => {
      const ref = citationMap[hit.chunk_id];
      const title = hit.title || hit.doc_id || "未命名文档";
      const score = hit.score !== undefined && hit.score !== null ? Number(hit.score).toFixed(3) : "—";
      const source = [(hit.doc_id || ""), (hit.source || ""), (hit.heading ? ("› " + hit.heading) : "")].filter(Boolean).join(" · ");
      box.appendChild(el("div", { className: "hit-card" },
        el("div", { className: "hit-head" },
          el("span", { className: "hit-rank", text: ref ? ("[" + ref + "]") : String(index + 1) }),
          el("span", { className: "hit-title", text: title }),
          el("span", { className: "hit-score", text: "相关度 " + score })
        ),
        source ? el("div", { className: "hit-source", text: source }) : null,
        el("div", { className: "hit-snippet", text: hit.text || "" })
      ));
    });
  }

  function renderUploadResult(results, errors) {
    const box = $("weaver-upload-result");
    box.hidden = false;
    clear(box);
    for (const item of results) {
      const warnings = (item.warnings || []).length ? (" · 提示：" + item.warnings.join("；")) : "";
      box.appendChild(el("div", { className: "item-row weaver-row" },
        el("div", { className: "item-main" },
          el("div", { className: "item-title" }, (item.upload && item.upload.filename || item.source || "文档") + " ", badge(item.status === "ingested" ? "已入库" : "内容未变化", item.status === "ingested" ? "ok" : "warn")),
          el("div", { className: "item-sub", text: "doc_id=" + (item.doc_id || "—") + " · " + (item.converter || "") + " · " + (item.chunk_count ?? 0) + " 块 · " + (item.chars ?? 0) + " 字" + warnings })
        )
      ));
    }
    for (const item of errors) {
      box.appendChild(el("div", { className: "item-row weaver-row" },
        el("div", { className: "item-main" },
          el("div", { className: "item-title" }, (item.file || "文件") + " ", badge("失败", "bad")),
          el("div", { className: "item-sub", text: item.error || "上传失败" })
        )
      ));
    }
  }

  async function uploadWeaverFiles(event) {
    event.preventDefault();
    const files = state.weaverFiles || [];
    if (!files.length) { toast("请先选择要上传的文档", true); return; }
    const btn = $("weaver-upload-btn");
    btn.disabled = true;
    const box = $("weaver-upload-result");
    box.hidden = false;
    clear(box);
    const results = [];
    const errors = [];
    const tags = parseTags($("weaver-upload-tags").value);
    const titleInput = $("weaver-upload-title").value.trim();
    try {
      for (let i = 0; i < files.length; i += 1) {
        const file = files[i];
        clear(box);
        box.appendChild(el("p", { className: "muted", text: "正在上传并转换（" + (i + 1) + "/" + files.length + "）：" + file.name + "（" + formatBytes(file.size) + "）…" }));
        try {
          const contentBase64 = await readFileBase64(file);
          const payload = { filename: file.name, content_base64: contentBase64 };
          if (tags.length) payload.tags = tags;
          if (files.length === 1 && titleInput) payload.title = titleInput;
          const res = await request("/api/rag/upload", { method: "POST", body: payload });
          results.push(Object.assign({ file: file.name }, res));
        } catch (err) {
          errors.push({ file: file.name, error: err.message || "上传失败" });
        }
      }
    } catch (err) {
      errors.push({ file: "文件读取", error: err.message || "读取文件失败" });
    } finally {
      btn.disabled = false;
    }
    renderUploadResult(results, errors);
    if (results.length) {
      state.weaverFiles = [];
      $("weaver-file-input").value = "";
      $("weaver-upload-title").value = "";
      renderWeaverFiles();
    }
    toast("上传完成：成功 " + results.length + " 个" + (errors.length ? ("，失败 " + errors.length + " 个") : ""), errors.length > 0);
    await loadWeaver(true);
  }

  async function submitWeaverPath(event) {
    event.preventDefault();
    const pathValue = $("weaver-path-input").value.trim();
    if (!pathValue) return;
    const btn = $("weaver-path-btn");
    btn.disabled = true;
    const payload = { path: pathValue };
    const tags = parseTags($("weaver-path-tags").value);
    if (tags.length) payload.tags = tags;
    const titleValue = $("weaver-path-title").value.trim();
    if (titleValue) payload.title = titleValue;
    const box = $("weaver-path-result");
    try {
      const res = await request("/api/rag/ingest", { method: "POST", body: payload });
      renderPathResult(box, res);
      toast("本地文档摄取完成");
      await loadWeaver(true);
    } catch (err) {
      box.hidden = false;
      clear(box);
      box.appendChild(el("p", { className: "error-text", text: err.message || "摄取失败" }));
    } finally {
      btn.disabled = false;
    }
  }

  function renderPathResult(box, res) {
    box.hidden = false;
    clear(box);
    const items = res.results || [];
    if (res.count !== undefined) {
      const errs = (res.errors || []).length;
      box.appendChild(el("p", { className: "inline-note", text: "共 " + res.count + " 个文件：新入库 " + (res.ingested ?? 0) + "，未变化 " + (res.unchanged ?? 0) + "，失败 " + errs }));
    }
    if (res.directory) {
      box.appendChild(el("p", { className: "inline-note", text: "目录：" + res.directory }));
    }
    for (const item of (items.length ? items : [res])) {
      box.appendChild(el("div", { className: "item-row weaver-row" },
        el("div", { className: "item-main" },
          el("div", { className: "item-title" }, (item.title || item.source || "文档") + " ", badge(item.status === "ingested" ? "已入库" : "内容未变化", item.status === "ingested" ? "ok" : "warn")),
          el("div", { className: "item-sub", text: (item.source || "") + " · " + (item.converter || "") + " · " + (item.chunk_count ?? 0) + " 块" })
        )
      ));
    }
    for (const item of res.errors || []) {
      box.appendChild(el("p", { className: "error-text", text: (item.source || "") + "：" + (item.error || "失败") }));
    }
  }

  async function runWeaverSearch(ask) {
    const q = $("weaver-ask-input").value.trim();
    if (!q) { toast("请输入问题或关键词", true); return; }
    const btnAsk = $("weaver-ask-btn");
    const btnSearch = $("weaver-search-btn");
    btnAsk.disabled = true;
    btnSearch.disabled = true;
    const answerBox = $("weaver-answer");
    const hitsBox = $("weaver-hits");
    answerBox.hidden = false;
    clear(answerBox);
    answerBox.appendChild(el("p", { className: "muted", text: ask ? "检索知识库并生成回答中…" : "检索知识库中…" }));
    clear(hitsBox);
    try {
      if (ask) {
        const res = await request("/api/rag/ask", { method: "POST", body: { question: q } });
        const card = el("div", { className: "answer-card" },
          el("div", { className: "answer-head" }, el("span", { className: "answer-tag", text: "RAG 回答" }), el("span", { className: "muted small", text: q })),
          el("div", { className: "answer-text", text: res.answer || "（模型没有给出回答）" }),
          el("p", { className: "answer-meta", text: "模型：" + (res.model || "—") + " · 检索模式：" + (res.retrieval_mode || "—") + " · 引用分块 " + ((res.hits || []).length) + " 条" + (res.degraded ? (" · 降级：" + res.degraded) : "") })
        );
        clear(answerBox);
        answerBox.appendChild(card);
        renderHits(hitsBox, res.hits || [], res.citations || []);
      } else {
        const res = await request("/api/rag/search", { method: "POST", body: { query: q } });
        const card = el("div", { className: "answer-card" },
          el("div", { className: "answer-head" }, el("span", { className: "answer-tag", text: "检索结果" }), el("span", { className: "muted small", text: q })),
          el("p", { className: "answer-note", text: "命中 " + (res.count || 0) + " 条分块" })
        );
        card.appendChild(el("p", { className: "answer-meta", text: "检索模式：" + (res.retrieval_mode || "—") + " · 耗时 " + (res.elapsed_ms ?? "—") + " ms" + (res.degraded ? (" · 降级：" + res.degraded) : "") }));
        clear(answerBox);
        answerBox.appendChild(card);
        renderHits(hitsBox, res.hits || [], []);
      }
    } catch (err) {
      clear(answerBox);
      answerBox.appendChild(el("p", { className: "error-text", text: err.message || "检索失败" }));
    } finally {
      btnAsk.disabled = false;
      btnSearch.disabled = false;
    }
  }

  function renderWeaverDocs() {
    const box = clear($("weaver-doc-list"));
    const countEl = $("weaver-doc-count");
    const wiki = ((state.weaver || {}).weaver || {}).wiki || {};
    const wikiReady = Boolean(wiki.enabled && wiki.connected);
    const filter = ($("weaver-doc-filter").value || "").trim().toLowerCase();
    const allDocs = state.weaverDocuments || [];
    const docs = allDocs.filter((doc) => {
      if (!filter) return true;
      const haystack = [doc.title, doc.source, doc.doc_id, (doc.tags || []).join(" ")].join(" ").toLowerCase();
      return haystack.indexOf(filter) >= 0;
    });
    if (countEl) {
      countEl.textContent = filter
        ? ("共 " + allDocs.length + " 篇已入库 · 匹配 " + docs.length + " 篇")
        : ("共 " + allDocs.length + " 篇已入库");
    }
    if (!docs.length) {
      if (allDocs.length) {
        box.appendChild(emptyState("没有匹配的文档", "换个关键词，或清空上方的筛选框查看全部已入库文档。"));
      } else {
        box.appendChild(emptyState("知识库还是空的", "从右侧「上传文档」投入第一批资料，或用「本地路径摄取」批量导入已有文档；也可以先同步 Wiki 页面。"));
      }
      return;
    }
    for (const doc of docs) {
      const tags = (doc.tags || []).length
        ? el("div", { className: "tag-list" }, (doc.tags || []).map((tag) => el("span", { className: "tag", text: tag })))
        : null;
      box.appendChild(el("div", { className: "doc-card" },
        el("div", { className: "doc-main" },
          el("div", { className: "doc-title", text: doc.title || doc.doc_id }),
          el("div", { className: "doc-meta", text: [doc.source, doc.converter, (doc.chunk_count ?? 0) + " 块", (doc.chars ?? 0) + " 字"].filter(Boolean).join(" · ") }),
          tags
        ),
        el("div", { className: "doc-actions" },
          el("button", { type: "button", className: "ghost small-btn", text: "查看 MD", onClick: () => showWeaverDoc(doc.doc_id) }),
          el("button", {
            type: "button",
            className: "secondary small-btn",
            text: "提交到 Wiki",
            disabled: !wikiReady,
            title: wikiReady ? "提交到 zWiki-LF 审核队列" : "Wiki 未配置或未连接",
            onClick: () => submitWeaverDocToWiki(doc),
          }),
          el("button", { type: "button", className: "danger small-btn", text: "删除", onClick: () => deleteWeaverDoc(doc) })
        )
      ));
    }
  }

  async function showWeaverDoc(docId) {
    const box = $("weaver-doc-detail");
    box.hidden = false;
    clear(box);
    box.appendChild(el("p", { className: "muted", text: "读取转换后的 Markdown…" }));
    try {
      const res = await request("/api/rag/documents/" + encodeURIComponent(docId) + "?max_chars=6000");
      const doc = res.document || {};
      clear(box);
      box.appendChild(el("div", { className: "detail-head" },
        el("div", { className: "doc-main" },
          el("div", { className: "doc-title", text: doc.title || docId }),
          el("div", { className: "doc-meta", text: "doc_id=" + docId + " · " + (doc.converter || "") + " · 共 " + (res.markdown_chars ?? 0) + " 字符" + (res.truncated ? "（以下为前 6000 字符预览）" : "") })
        ),
        el("button", { type: "button", className: "ghost small-btn", text: "关闭", onClick: () => { box.hidden = true; clear(box); } })
      ));
      box.appendChild(el("pre", { className: "markdown-preview", text: res.markdown || "（没有可预览的 Markdown 内容）" }));
    } catch (err) {
      clear(box);
      box.appendChild(el("p", { className: "error-text", text: err.message || "读取文档失败" }));
    }
  }

  async function submitWeaverDocToWiki(doc) {
    if (!window.confirm("将《" + (doc.title || doc.doc_id) + "》提交到 Wiki 审核队列？")) return;
    const box = $("weaver-wiki-result");
    box.hidden = false;
    clear(box);
    box.appendChild(el("p", { className: "muted", text: "正在提交到 Wiki 审核队列…" }));
    try {
      const res = await request("/api/weaver/wiki/submit", { method: "POST", body: { doc_id: doc.doc_id } });
      const sub = res.submission || {};
      clear(box);
      box.appendChild(el("p", { className: "inline-note", text: "已提交《" + (res.title || doc.title) + "》到 Wiki 审核队列" + (sub.id ? ("（提交 ID " + sub.id + "，状态 " + (sub.status || "pending") + "）") : "") }));
      toast("已提交到 Wiki 审核队列");
      await loadWeaver(true);
    } catch (err) {
      clear(box);
      box.appendChild(el("p", { className: "error-text", text: err.message || "提交失败" }));
      toast(err.message || "提交失败", true);
    }
  }

  async function deleteWeaverDoc(doc) {
    if (!window.confirm("从 RAG 知识库删除《" + (doc.title || doc.doc_id) + "》？")) return;
    try {
      await request("/api/rag/documents/" + encodeURIComponent(doc.doc_id), { method: "DELETE" });
      toast("已删除文档");
      await loadWeaver(true);
    } catch (err) {
      toast(err.message || "删除失败", true);
    }
  }

  async function syncWeaverWiki(full) {
    const box = $("weaver-wiki-result");
    box.hidden = false;
    clear(box);
    box.appendChild(el("p", { className: "muted", text: full ? "正在全量同步 Wiki 页面到 RAG…" : "正在增量同步 Wiki 页面到 RAG…" }));
    const btn = full ? $("weaver-wiki-full-btn") : $("weaver-wiki-sync-btn");
    btn.disabled = true;
    try {
      const res = await request("/api/weaver/wiki/sync", { method: "POST", body: { full: Boolean(full) } });
      clear(box);
      box.appendChild(el("p", { className: "inline-note", text: "Wiki 页面共 " + (res.total ?? 0) + " 页：新入库 " + (res.ingested ?? 0) + "，未变化 " + (res.unchanged ?? 0) + "，失败 " + (res.failed ?? 0) + " · " + (res.synced_at || "") }));
      for (const item of res.documents || []) {
        box.appendChild(el("div", { className: "item-row weaver-row" },
          el("div", { className: "item-main" },
            el("div", { className: "item-title" }, (item.title || item.slug) + " ", badge(item.status === "ingested" ? "已入库" : "未变化", item.status === "ingested" ? "ok" : "warn")),
            el("div", { className: "item-sub", text: "wiki:" + item.slug + " · doc_id=" + (item.doc_id || "—") })
          )
        ));
      }
      for (const item of res.errors || []) {
        box.appendChild(el("p", { className: "error-text", text: item.slug + "：" + item.error }));
      }
      toast("Wiki 同步完成：新入库 " + (res.ingested ?? 0) + " 页");
      await loadWeaver(true);
    } catch (err) {
      clear(box);
      box.appendChild(el("p", { className: "error-text", text: err.message || "Wiki 同步失败" }));
      toast(err.message || "Wiki 同步失败", true);
    } finally {
      btn.disabled = false;
    }
  }

  async function searchWeaverWiki() {
    const current = $("weaver-ask-input").value.trim();
    const q = window.prompt("在 Wiki 中搜索什么关键词？", current || "");
    if (q === null || !q.trim()) return;
    const box = $("weaver-wiki-result");
    box.hidden = false;
    clear(box);
    box.appendChild(el("p", { className: "muted", text: "正在搜索 Wiki…" }));
    try {
      const res = await request("/api/weaver/wiki/search?q=" + encodeURIComponent(q.trim()) + "&limit=10");
      clear(box);
      box.appendChild(el("p", { className: "inline-note", text: "Wiki 搜索“" + res.query + "”命中 " + (res.count ?? 0) + " 条" }));
      if (!(res.results || []).length) {
        box.appendChild(el("p", { className: "muted", text: "没有匹配的 Wiki 页面。" }));
      }
      for (const item of res.results || []) {
        box.appendChild(el("div", { className: "item-row weaver-row" },
          el("div", { className: "item-main" },
            el("div", { className: "item-title", text: item.title || item.slug }),
            el("div", { className: "item-sub", text: "slug=" + item.slug + " · " + (item.category || "") + " · 更新于 " + (item.updated_at || "") }),
            el("div", { className: "hit-snippet", text: item.snippet || "" })
          )
        ));
      }
    } catch (err) {
      clear(box);
      box.appendChild(el("p", { className: "error-text", text: err.message || "Wiki 搜索失败" }));
    }
  }

  function initWeaverEvents() {
    const dropzone = $("weaver-dropzone");
    const fileInput = $("weaver-file-input");
    const openPicker = () => fileInput.click();
    dropzone.addEventListener("click", openPicker);
    dropzone.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        openPicker();
      }
    });
    fileInput.addEventListener("change", () => {
      setWeaverFiles(fileInput.files);
      fileInput.value = "";
    });
    dropzone.addEventListener("dragover", (event) => {
      event.preventDefault();
      dropzone.classList.add("drag-over");
    });
    ["dragleave", "dragend", "drop"].forEach((name) => {
      dropzone.addEventListener(name, () => dropzone.classList.remove("drag-over"));
    });
    dropzone.addEventListener("drop", (event) => {
      event.preventDefault();
      setWeaverFiles(event.dataTransfer ? event.dataTransfer.files : []);
    });
    $("weaver-upload-form").addEventListener("submit", uploadWeaverFiles);
    $("weaver-path-form").addEventListener("submit", submitWeaverPath);
    $("weaver-ask-form").addEventListener("submit", (event) => {
      event.preventDefault();
      runWeaverSearch(true);
    });
    $("weaver-search-btn").addEventListener("click", () => runWeaverSearch(false));
    $("weaver-doc-filter").addEventListener("input", renderWeaverDocs);
    $("weaver-docs-refresh").addEventListener("click", () => loadWeaver(false));
    $("weaver-wiki-sync-btn").addEventListener("click", () => syncWeaverWiki(false));
    $("weaver-wiki-full-btn").addEventListener("click", () => syncWeaverWiki(true));
    $("weaver-wiki-search-btn").addEventListener("click", searchWeaverWiki);
  }

  function renderCurrentView() {
    if (state.view === "dashboard") renderDashboard();
    else if (state.view === "chat") loadChatHistory().catch((err) => toast(err.message || "读取会话失败", true));
    else if (state.view === "weaver") loadWeaver();
    else if (state.view === "tasks") { renderTaskList(); if (state.selectedTaskId) loadTaskDetail(state.selectedTaskId, true); }
    else if (state.view === "workflows") renderWorkflows();
    else if (state.view === "triggers") renderTriggers();
    else if (state.view === "runtime") {
      renderRuntime({ fillForm: true });
      loadRuntime(true, true);
    }
    else if (state.view === "system") renderSystem();
  }

  const VIEW_META = {
    dashboard: ["总览", "连接器、任务与能力清单摘要"],
    chat: ["对话", "持久化多轮会话，保留上下文并可由 Hub 任务编排执行"],
    runtime: ["推理运行时", "选择 CPU / CUDA / Vulkan / vLLM 后端，查看进程状态与后端日志"],
    weaver: ["知识织机", "上传或摄取本地文档转 Markdown 入库；检索问答；与 zWiki-LF 双向互通"],
    tasks: ["任务", "后台任务、取消、恢复与工作流节点状态"],
    workflows: ["工作流", "配置好的 DAG 工作流与模板输入"],
    triggers: ["触发器", "interval / once / event 触发器与事件投递"],
    system: ["系统与安全", "部署、鉴权、检查点与原始健康数据"],
  };

  function switchView(view) {
    state.view = view;
    for (const button of document.querySelectorAll("#main-nav .nav-item")) {
      const active = button.dataset.view === view;
      button.classList.toggle("active", active);
      if (active) button.setAttribute("aria-current", "page");
      else button.removeAttribute("aria-current");
    }
    for (const section of document.querySelectorAll(".view")) {
      section.hidden = section.id !== ("view-" + view);
    }
    const meta = VIEW_META[view] || [view, ""];
    $("view-title").textContent = meta[0];
    $("view-subtitle").textContent = meta[1];
    document.title = meta[0] + " · Z-AgentHub 控制台";
    closePalette(false);
    renderCurrentView();
    if (view === "chat") {
      refreshSessions(state.currentSessionId).catch((err) => toast(err.message || "读取会话失败", true));
      $("chat-input").focus();
    }
  }

  const PALETTE_ACTIONS = [
    { id: "dashboard", label: "总览", hint: "连接器、任务与能力摘要", run: () => switchView("dashboard") },
    { id: "chat", label: "对话", hint: "与子智能体对话", run: () => switchView("chat") },
    { id: "tasks", label: "任务", hint: "查看、取消、恢复后台任务", run: () => switchView("tasks") },
    { id: "workflows", label: "工作流", hint: "运行 DAG 工作流", run: () => switchView("workflows") },
    { id: "triggers", label: "触发器", hint: "运行到期触发器、发送事件", run: () => switchView("triggers") },
    { id: "weaver", label: "知识织机", hint: "上传文档、RAG 检索与 Wiki 同步", run: () => switchView("weaver") },
    { id: "runtime", label: "推理运行时", hint: "选择 CPU / CUDA / Vulkan / vLLM 后端并启停", run: () => switchView("runtime") },
    { id: "system", label: "系统与安全", hint: "部署配置、检查点、原始数据", run: () => switchView("system") },
    { id: "refresh", label: "刷新数据", hint: "重新读取健康、清单、任务与会话", run: () => loadAll().then(() => toast("已刷新")) },
    { id: "theme-light", label: "主题：浅色", hint: "切换到浅色界面", run: () => setThemeFromUi("light") },
    { id: "theme-dark", label: "主题：深色", hint: "切换到深色界面", run: () => setThemeFromUi("dark") },
    { id: "logout", label: "退出登录", hint: "清除当前标签页的访问令牌", run: () => logout("") },
  ];
  const palette = { open: false, index: 0, items: [], returnFocus: null };

  function setThemeFromUi(choice) {
    state.pendingTheme = "";
    applyTheme(choice);
    toast(choice === "dark" ? "主题已切换为深色" : "主题已切换为浅色");
  }

  function renderPalette(query) {
    const list = clear($("palette-list"));
    const q = String(query || "").trim().toLowerCase();
    palette.items = PALETTE_ACTIONS.filter((item) => !q || (item.label + " " + item.hint + " " + item.id).toLowerCase().indexOf(q) >= 0);
    if (!palette.items.length) {
      list.appendChild(el("div", { className: "palette-empty", text: "没有匹配的命令，换个关键词试试。" }));
      return;
    }
    if (palette.index >= palette.items.length) palette.index = 0;
    palette.items.forEach((item, index) => {
      list.appendChild(el("button", {
        type: "button",
        className: "palette-item",
        role: "option",
        id: "palette-opt-" + index,
        "aria-selected": String(index === palette.index),
        onClick: () => runPaletteItem(item),
      },
        el("span", { text: item.label }),
        el("span", { className: "palette-hint", text: item.hint })
      ));
    });
  }

  function highlightPalette() {
    for (const [index, node] of Array.from($("palette-list").children).entries()) {
      if (node.classList && node.classList.contains("palette-item")) {
        node.setAttribute("aria-selected", String(index === palette.index));
      }
    }
    const current = $("palette-opt-" + palette.index);
    if (current && current.scrollIntoView) current.scrollIntoView({ block: "nearest" });
  }

  function openPalette() {
    if (!state.principal) return;
    palette.open = true;
    palette.index = 0;
    palette.returnFocus = document.activeElement;
    $("palette-overlay").hidden = false;
    $("palette-input").value = "";
    renderPalette("");
    $("palette-input").focus();
  }

  function closePalette(restoreFocus) {
    if (!palette.open) return;
    palette.open = false;
    $("palette-overlay").hidden = true;
    const target = palette.returnFocus;
    palette.returnFocus = null;
    if (restoreFocus !== false && target && target.focus) target.focus();
  }

  function runPaletteItem(item) {
    closePalette(false);
    if (item && item.run) item.run();
  }

  function initPalette() {
    $("palette-btn").addEventListener("click", openPalette);
    $("palette-overlay").addEventListener("mousedown", (event) => {
      if (event.target === $("palette-overlay")) closePalette(true);
    });
    $("palette-input").addEventListener("input", (event) => {
      palette.index = 0;
      renderPalette(event.target.value);
    });
    $("palette-input").addEventListener("keydown", (event) => {
      if (event.key === "Escape") { event.preventDefault(); closePalette(true); return; }
      if (event.key === "ArrowDown") {
        event.preventDefault();
        if (palette.items.length) { palette.index = (palette.index + 1) % palette.items.length; highlightPalette(); }
        return;
      }
      if (event.key === "ArrowUp") {
        event.preventDefault();
        if (palette.items.length) { palette.index = (palette.index - 1 + palette.items.length) % palette.items.length; highlightPalette(); }
        return;
      }
      if (event.key === "Enter") {
        event.preventDefault();
        const item = palette.items[palette.index];
        if (item) runPaletteItem(item);
      }
    });
    document.addEventListener("keydown", (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key && event.key.toLowerCase() === "k") {
        event.preventDefault();
        if (palette.open) closePalette(true);
        else openPalette();
      } else if (event.key === "Escape" && palette.open) {
        event.preventDefault();
        closePalette(true);
      }
    });
  }

  function initChatScrolling() {
    const log = $("chat-log");
    log.addEventListener("scroll", () => {
      state.chatFollow = chatNearBottom();
      updateJumpButton();
    });
    $("chat-jump-btn").addEventListener("click", () => {
      state.chatFollow = true;
      scrollChatToBottom(true);
      updateJumpButton();
    });
  }

  function initEvents() {
    $("login-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      $("login-error").textContent = "";
      const submit = $("login-submit");
      const label = submit.textContent;
      submit.disabled = true;
      submit.textContent = "正在连接…";
      try {
        const ok = await connect($("token-input").value);
        if (ok) $("token-input").value = "";
      } finally {
        submit.disabled = false;
        submit.textContent = label;
      }
    });
    $("local-connect-btn").addEventListener("click", async () => {
      $("login-error").textContent = "";
      const ok = await connect("", false);
      if (!ok) $("login-error").textContent = "服务端启用了鉴权，请输入部署配置中的访问令牌。";
    });
    for (const btn of document.querySelectorAll(".theme-opt")) {
      btn.addEventListener("click", () => setThemeFromUi(btn.dataset.themeChoice));
    }
    $("conn-retry-btn").addEventListener("click", async () => {
      await loadAll();
      if ($("conn-banner").hidden) toast("已重新连接");
    });
    $("chat-stop-btn").addEventListener("click", stopChat);
    $("chat-suggest").addEventListener("click", (event) => {
      const chip = event.target.closest(".suggest-chip");
      if (!chip) return;
      const input = $("chat-input");
      input.value = chip.dataset.suggest || "";
      input.focus();
      if (input.setSelectionRange) input.setSelectionRange(input.value.length, input.value.length);
    });
    document.addEventListener("click", (event) => {
      const jump = event.target.closest("[data-goto]");
      if (jump && jump.dataset.goto) switchView(jump.dataset.goto);
    });
    $("logout-btn").addEventListener("click", () => logout(""));
    $("main-nav").addEventListener("click", (event) => {
      const button = event.target.closest(".nav-item");
      if (button) switchView(button.dataset.view);
    });
    $("refresh-btn").addEventListener("click", async () => {
      await loadAll();
      toast("已刷新");
    });
    $("chat-form").addEventListener("submit", sendChat);
    $("chat-session").addEventListener("change", async (event) => {
      state.currentSessionId = event.target.value || null;
      try { await loadChatHistory(); }
      catch (err) { toast(err.message || "读取会话失败", true); }
    });
    $("chat-new-btn").addEventListener("click", createSession);
    $("chat-clear-btn").addEventListener("click", async () => {
      if (!state.currentSessionId) { toast("当前没有会话"); return; }
      try {
        await request("/api/sessions/" + encodeURIComponent(state.currentSessionId) + "/clear", { method: "POST", body: {} });
        await refreshSessions(state.currentSessionId);
        toast("已清空当前会话历史");
      } catch (err) { toast(err.message, true); }
    });
    $("chat-delete-btn").addEventListener("click", async () => {
      if (!state.currentSessionId) { toast("当前没有会话"); return; }
      if (!window.confirm("确定删除当前会话及其历史吗？")) return;
      try {
        await request("/api/sessions/" + encodeURIComponent(state.currentSessionId), { method: "DELETE" });
        state.currentSessionId = null;
        await refreshSessions(null);
        toast("已删除会话");
      } catch (err) { toast(err.message, true); }
    });
    $("chat-input").addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        $("chat-form").requestSubmit();
      }
    });
    $("task-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const prompt = $("task-prompt").value.trim();
      if (!prompt) return;
      const button = event.submitter || event.target.querySelector("button[type=submit]");
      button.disabled = true;
      try {
        const data = await request("/api/tasks", {
          method: "POST",
          body: { prompt, agent: $("task-agent").value || "default", name: $("task-name").value.trim(), wait: false },
        });
        $("task-prompt").value = "";
        $("task-name").value = "";
        toast("任务已提交：" + data.task_id);
        state.selectedTaskId = data.task_id;
        await refreshTasks(true);
      } catch (err) { toast(err.message, true); }
      finally { button.disabled = false; }
    });
    $("task-filter").addEventListener("change", async () => {
      state.taskFilter = $("task-filter").value;
      await refreshTasks();
    });
    $("task-detail-refresh").addEventListener("click", () => {
      if (state.selectedTaskId) loadTaskDetail(state.selectedTaskId);
      else toast("请先选择任务");
    });
    $("run-due-btn").addEventListener("click", async () => {
      try {
        const data = await request("/api/triggers/run-due", { method: "POST", body: {} });
        toast("已运行到期触发器，结果 " + ((data.results || []).length) + " 条");
        await loadAll();
      } catch (err) { toast(err.message, true); }
    });
    $("event-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      let payload = {};
      const raw = $("event-payload").value.trim();
      if (raw) {
        try { payload = JSON.parse(raw); }
        catch (err) { toast("事件负载不是合法 JSON", true); return; }
      }
      try {
        const data = await request("/api/events", {
          method: "POST",
          body: { event: $("event-name").value.trim(), payload },
        });
        toast("事件已发送，命中触发器结果 " + ((data.results || []).length) + " 条");
        $("event-payload").value = "";
        await loadAll();
      } catch (err) { toast(err.message, true); }
    });
    $("reload-btn").addEventListener("click", async () => {
      try {
        await request("/api/reload", { method: "POST", body: {} });
        toast("配置已重载");
        await loadAll();
      } catch (err) { toast(err.message, true); }
    });
    for (const tab of document.querySelectorAll(".tab-btn")) {
      tab.addEventListener("click", () => {
        state.rawTab = tab.dataset.raw;
        for (const other of document.querySelectorAll(".tab-btn")) {
          other.classList.toggle("active", other === tab);
          other.setAttribute("aria-selected", String(other === tab));
        }
        renderRawJson();
      });
    }
  }

  function consumeLaunchHash() {
    const raw = (window.location.hash || "").replace(/^#/, "");
    if (!raw) return;
    let params;
    try { params = new URLSearchParams(raw); } catch (err) { return; }
    const token = (params.get("token") || "").trim();
    const view = (params.get("view") || "").trim();
    const theme = (params.get("theme") || "").trim();
    const allowedViews = ["dashboard", "chat", "runtime", "weaver", "tasks", "workflows", "triggers", "system"];
    if (token) {
      state.token = token;
      sessionStorage.setItem("z_agenthub_token", token);
    }
    if (allowedViews.includes(view)) state.pendingView = view;
    if (THEME_CHOICES.includes(theme)) state.pendingTheme = theme;
    if (window.history && window.history.replaceState) {
      window.history.replaceState(null, "", window.location.pathname + window.location.search);
    }
  }

  async function boot() {
    consumeLaunchHash();
    applyTheme(state.pendingTheme || readThemePreference(), Boolean(state.pendingTheme));
    initEvents();
    initWeaverEvents();
    initRuntimeEvents();
    initPalette();
    initChatScrolling();
    $("chat-log").appendChild(el("div", { className: "chat-empty", text: "开始和 Z-AgentHub 对话。回答会作为任务记录落入编排存储；不清楚怎么开始，可以点上面的示例问题。" }));
    if (state.token) {
      const ok = await connect(state.token, true);
      if (!ok) showLogin("");
    } else {
      showLogin("");
    }
    window.setInterval(() => {
      if (!state.principal) return;
      if (state.view === "tasks" || state.view === "workflows" || state.view === "dashboard") {
        refreshTasks(true);
      }
    }, 3000);
  }

  document.addEventListener("DOMContentLoaded", boot);
})();