/* Z-AgentHub RAG 实跑报告 · interaction script (no dependencies, file:// safe)
   - two-skin theme switch (light | dark only), persisted in localStorage,
     optional initial skin via ?theme=dark (used by the screenshot pipeline)
   - view switching (overview / search / answer / docs / pipeline) from the
     sidebar; mirrors the active view into location.hash
   - client-side document filter with match count and an inline empty state
   - copy-answer action with inline feedback (no alert/confirm)
*/
(function () {
  "use strict";

  var THEME_CHOICES = ["light", "dark"];
  var THEME_KEY = "zah-rag-report-theme";
  var VIEW_IDS = ["overview", "search", "answer", "docs", "pipeline"];

  function $(id) { return document.getElementById(id); }
  function each(list, fn) { Array.prototype.forEach.call(list, fn); }

  /* ---------------------------------------------------------------- theme */
  function readThemePreference() {
    var fromQuery = null;
    try {
      fromQuery = new URLSearchParams(window.location.search).get("theme");
    } catch (err) { fromQuery = null; }
    if (THEME_CHOICES.indexOf(fromQuery) !== -1) { return fromQuery; }
    var saved = null;
    try { saved = window.localStorage.getItem(THEME_KEY); } catch (err) { saved = null; }
    return THEME_CHOICES.indexOf(saved) !== -1 ? saved : "light";
  }

  function applyTheme(pref, persist) {
    var theme = THEME_CHOICES.indexOf(pref) !== -1 ? pref : "light";
    document.documentElement.setAttribute("data-theme", theme);
    each(document.querySelectorAll(".theme-opt"), function (btn) {
      btn.setAttribute("aria-checked", btn.getAttribute("data-theme-choice") === theme ? "true" : "false");
    });
    if (persist) {
      try { window.localStorage.setItem(THEME_KEY, theme); } catch (err) { /* private mode */ }
    }
  }

  function initTheme() {
    applyTheme(readThemePreference(), false);
    each(document.querySelectorAll(".theme-opt"), function (btn) {
      btn.addEventListener("click", function () {
        applyTheme(btn.getAttribute("data-theme-choice"), true);
      });
      btn.addEventListener("keydown", function (ev) {
        if (ev.key !== "ArrowLeft" && ev.key !== "ArrowRight") { return; }
        ev.preventDefault();
        var next = btn.getAttribute("data-theme-choice") === "dark" ? "light" : "dark";
        applyTheme(next, true);
        var target = document.querySelector('.theme-opt[data-theme-choice="' + next + '"]');
        if (target) { target.focus(); }
      });
    });
  }

  /* ----------------------------------------------------------------- views */
  var pageTitle = document.title;

  function normalizeView(raw) {
    var id = String(raw || "").replace(/^#/, "");
    return VIEW_IDS.indexOf(id) !== -1 ? id : "overview";
  }

  function showView(raw) {
    var id = normalizeView(raw);
    each(document.querySelectorAll(".view"), function (view) {
      var isActive = view.id === "view-" + id;
      view.hidden = !isActive;
    });
    var activeBtn = null;
    each(document.querySelectorAll(".nav-item[data-view]"), function (btn) {
      var isActive = btn.getAttribute("data-view") === id;
      btn.classList.toggle("active", isActive);
      if (isActive) {
        btn.setAttribute("aria-current", "page");
        activeBtn = btn;
      } else {
        btn.removeAttribute("aria-current");
      }
    });
    if (activeBtn) {
      var title = activeBtn.getAttribute("data-title") || "";
      var subtitle = activeBtn.getAttribute("data-subtitle") || "";
      var titleEl = $("view-title");
      var subEl = $("view-subtitle");
      if (titleEl && title) { titleEl.textContent = title; }
      if (subEl) { subEl.textContent = subtitle; }
      document.title = title ? title + " · " + pageTitle : pageTitle;
    }
    try {
      var nextHash = id === "overview" ? "" : "#" + id;
      if (nextHash) {
        if (window.location.hash !== nextHash) { window.history.replaceState(null, "", nextHash); }
      } else if (window.location.hash) {
        window.history.replaceState(null, "", window.location.pathname + window.location.search);
      }
    } catch (err) { /* file:// in strict browsers: navigation still works in-page */ }
  }

  function initViews() {
    each(document.querySelectorAll(".nav-item[data-view]"), function (btn) {
      btn.addEventListener("click", function () {
        showView(btn.getAttribute("data-view"));
        var main = $("main-content");
        if (main && typeof main.focus === "function") { main.focus({ preventScroll: true }); }
      });
    });
    each(document.querySelectorAll("[data-goto]"), function (el) {
      el.addEventListener("click", function () { showView(el.getAttribute("data-goto")); });
    });
    window.addEventListener("hashchange", function () { showView(window.location.hash); });
    showView(window.location.hash);
  }

  /* ---------------------------------------------------------- doc filtering */
  function initDocFilter() {
    var input = $("doc-filter");
    var list = $("doc-list");
    var empty = $("doc-empty");
    var countEl = $("doc-count");
    if (!input || !list) { return; }
    var cards = Array.prototype.slice.call(list.querySelectorAll(".doc-card"));
    var total = cards.length;
    var totalLabel = countEl ? countEl.getAttribute("data-total-label") || "" : "";

    function apply() {
      var needle = input.value.trim().toLowerCase();
      var matched = 0;
      cards.forEach(function (card) {
        var hay = (card.getAttribute("data-search") || card.textContent || "").toLowerCase();
        var hit = !needle || hay.indexOf(needle) !== -1;
        card.hidden = !hit;
        if (hit) { matched += 1; }
      });
      if (countEl) {
        if (!needle) {
          countEl.textContent = totalLabel || ("共 " + total + " 篇已入库");
        } else {
          countEl.textContent = "匹配 " + matched + " / 共 " + total + " 篇";
        }
      }
      if (empty) { empty.hidden = !(needle && matched === 0); }
    }

    input.addEventListener("input", apply);
    var clearBtn = $("doc-clear");
    if (clearBtn) {
      clearBtn.addEventListener("click", function () {
        input.value = "";
        apply();
        input.focus();
      });
    }
    apply();
  }

  /* ------------------------------------------------------------ copy answer */
  function initCopyAnswer() {
    var btn = $("copy-answer");
    var plain = $("answer-plain");
    var status = $("copy-status");
    if (!btn || !plain) { return; }
    var resetTimer = null;
    var baseLabel = btn.textContent;

    function report(message) {
      if (status) { status.textContent = message; }
      btn.textContent = message;
      if (resetTimer) { window.clearTimeout(resetTimer); }
      resetTimer = window.setTimeout(function () {
        btn.textContent = baseLabel;
        if (status) { status.textContent = ""; }
      }, 1800);
    }

    function fallbackCopy(text) {
      var area = document.createElement("textarea");
      area.value = text;
      area.setAttribute("readonly", "readonly");
      area.setAttribute("aria-hidden", "true");
      area.setAttribute("tabindex", "-1");
      area.className = "copy-buffer";
      document.body.appendChild(area);
      area.focus({ preventScroll: true });
      area.select();
      area.setSelectionRange(0, text.length);
      var ok = false;
      try { ok = document.execCommand("copy"); } catch (err) { ok = false; }
      document.body.removeChild(area);
      return ok;
    }

    btn.addEventListener("click", function () {
      var text = plain.textContent || "";
      if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
        navigator.clipboard.writeText(text).then(function () {
          report("已复制");
        }, function () {
          report(fallbackCopy(text) ? "已复制" : "复制失败，请手动选择");
        });
      } else {
        report(fallbackCopy(text) ? "已复制" : "复制失败，请手动选择");
      }
    });
  }

  function boot() {
    initTheme();
    initViews();
    initDocFilter();
    initCopyAnswer();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();