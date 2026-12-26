# -*- coding: utf-8 -*-
"""Demo 08 — Generate a single-file HTML report of a live RAG run (v3 UI).

Reads the running Hub (status → ingest sample docs → documents → search ×3 →
ask), then renders a self-contained HTML report: the v3 two-skin design system
(light / dark, one semantic token table), a sidebar with five views (overview,
search hits, cited answer, documents, pipeline), document filtering and a
copy-answer action.

The page shell, styles and script live in ``report_assets/`` (design files,
lint-able and review-able on their own) and are inlined at render time — the
output has no external assets, no tokens and no local paths. Open it in any
browser; append ``?theme=dark`` or ``#search`` to deep-link a skin or view.

Usage::

    python demo/rag/08_rag_report_html.py [--hub URL] [--token TOKEN]
                                          [--out PATH] [--no-ask]
"""

from __future__ import annotations

import argparse
import datetime as _dt
import html
import re as _re
import sys
from functools import lru_cache
from pathlib import Path

from _common import (
    DEFAULT_HUB_URL,
    ROOT,
    SAMPLE_DOCS,
    http_json,
    local_token,
    short,
)

SEARCH_QUERIES = [
    "RAG 的检索评分是怎么计算的？",
    "Word 和 PDF 文档怎样转换成 Markdown？",
    "本地 GPU 可以做哪些事情？",
]
ASK_QUESTION = "本地 GPU 在 RAG 里承担什么角色？embedding 后端不可用时怎么办？"

ASSETS_DIR = Path(__file__).resolve().parent / "report_assets"
ASSET_NAMES = ("report.html", "report.tokens.css", "report.css", "report.js")

ICONS = {
    "grid": (
        '<rect x="3" y="3" width="7" height="7" rx="1.5"/>'
        '<rect x="14" y="3" width="7" height="7" rx="1.5"/>'
        '<rect x="3" y="14" width="7" height="7" rx="1.5"/>'
        '<rect x="14" y="14" width="7" height="7" rx="1.5"/>'
    ),
    "search": '<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.8-3.8"/>',
    "chat": '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20.5l1.2-4.9A8 8 0 1 1 21 12z"/>',
    "file": (
        '<path d="M6 3h8l5 5v13H6z"/><path d="M14 3v5h5"/>'
        '<path d="M9 13h6M9 17h6"/>'
    ),
    "flow": (
        '<circle cx="5" cy="6" r="2.2"/><circle cx="19" cy="6" r="2.2"/>'
        '<circle cx="12" cy="18" r="2.2"/>'
        '<path d="M7.2 6h9.6M6.2 8l4.6 8M17.8 8l-4.6 8"/>'
    ),
    "sliders": (
        '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/>'
        '<circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>'
    ),
    "checklist": (
        '<path d="M9 6h11M9 12h11M9 18h11"/>'
        '<path d="M4 6l1.4 1.4L7.5 5M4 12l1.4 1.4L7.5 11M4 18l1.4 1.4L7.5 17"/>'
    ),
    "shield": (
        '<path d="M12 3l7 3v5.5c0 4.3-2.9 7.6-7 9.5-4.1-1.9-7-5.2-7-9.5V6z"/>'
        '<path d="M9 12l2 2 4-4"/>'
    ),
    "spark": '<path d="M13 3L5 13h5l-1 8 8-10h-5z"/>',
}


def icon(name: str) -> str:
    """Inline stroke icon on the shared 24-grid (stroke set in CSS)."""
    body = ICONS.get(name, ICONS["file"])
    return '<svg viewBox="0 0 24 24" aria-hidden="true">' + body + "</svg>"


def esc(value: object) -> str:
    return html.escape(str(value if value is not None else ""))


def md_lite(value: object) -> str:
    """Escape HTML, then render fenced code, lists, **bold** and `code`."""
    text = esc(value)
    blocks: list[str] = []

    def _stash(match: "_re.Match[str]") -> str:
        blocks.append("<pre><code>" + match.group(1).rstrip("\n") + "</code></pre>")
        return "\x00" + str(len(blocks) - 1) + "\x00"

    text = _re.sub(r"```[a-zA-Z0-9_+.-]*\n?(.*?)```", _stash, text, flags=_re.S)
    text = _re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = _re.sub(r"`([^`\n]+)`", r"<code>\1</code>", text)

    parts: list[str] = []
    in_list = False
    for raw_line in text.split("\n"):
        line = raw_line.strip()
        if not line:
            if in_list:
                parts.append("</ul>")
                in_list = False
            continue
        marker = _re.fullmatch(r"\x00(\d+)\x00", line)
        if marker:
            if in_list:
                parts.append("</ul>")
                in_list = False
            parts.append(blocks[int(marker.group(1))])
            continue
        if (line.startswith("- ") or line.startswith("* ")) and not line.startswith("**"):
            if not in_list:
                parts.append("<ul>")
                in_list = True
            parts.append("<li>" + line[2:].strip() + "</li>")
            continue
        if in_list:
            parts.append("</ul>")
            in_list = False
        parts.append("<p>" + line + "</p>")
    if in_list:
        parts.append("</ul>")
    return "".join(parts)


@lru_cache(maxsize=1)
def load_assets() -> dict:
    """Read the report design files (template, tokens CSS, interaction JS)."""
    assets = {}
    for name in ASSET_NAMES:
        path = ASSETS_DIR / name
        if not path.is_file():
            raise FileNotFoundError(f"缺少报告设计文件：{path}")
        assets[name] = path.read_text(encoding="utf-8")
    return assets


def _fill(template: str, values: dict) -> str:
    pattern = _re.compile(r"__(" + "|".join(_re.escape(key) for key in values) + r")__")
    return pattern.sub(lambda match: values[match.group(1)], template)


def _num(value: object, digits: int = 2) -> str:
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return "-"


def _int(value: object, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _panel_head(icon_name: str, title: str, desc: str, actions: str = "") -> str:
    actions_html = f'<div class="panel-actions">{actions}</div>' if actions else ""
    return (
        '<header class="panel-head">'
        '<div class="panel-title">'
        f'<span class="panel-icon" aria-hidden="true">{icon(icon_name)}</span>'
        f'<div><h3>{esc(title)}</h3><p class="panel-desc">{esc(desc)}</p></div>'
        "</div>"
        f"{actions_html}"
        "</header>"
    )


def _kv(key: str, value_html: str) -> str:
    return f'<div class="kv"><div class="k">{esc(key)}</div><div class="v">{value_html}</div></div>'


def _flow_html() -> str:
    steps = [
        ("file", "Word / PDF / HTML / MD"),
        ("file", "MarkItDown 转 Markdown"),
        ("sliders", "按标题切块 + 重叠"),
        ("spark", "本地 GPU embedding /v1/embeddings"),
        ("search", "BM25 + 余弦混合检索"),
        ("chat", "带引用回答"),
    ]
    boxes: list[str] = []
    last = len(steps) - 1
    for index, (icon_name, label) in enumerate(steps):
        klass = "flow-node"
        if index == 0:
            klass += " is-start"
        if index == last:
            klass += " is-end"
        boxes.append(
            '<li class="flow-step">'
            f'<div class="{klass}">'
            f'<span class="flow-num">{index + 1}</span>'
            f'<span class="flow-label"><span class="flow-icon" aria-hidden="true">{icon(icon_name)}</span>'
            f"{esc(label)}</span>"
            "</div></li>"
        )
    return '<ol class="flow" aria-label="端到端链路">' + "".join(boxes) + "</ol>"


def _short_time(value: object) -> str:
    text = str(value or "").strip()
    if len(text) >= 16 and text[10] == "T":
        return text[:16].replace("T", " ")
    return text


def _render_overview(payload: dict) -> str:
    status = payload.get("status") or {}
    stats = status.get("stats") or {}
    emb = status.get("embedding") or {}
    conv = status.get("converter") or {}
    md = conv.get("markitdown") or {}
    searches = payload.get("searches") or []
    ask = payload.get("ask") or {}
    ingest = payload.get("ingest") or {}
    run = payload.get("run") or {}
    docs = payload.get("documents") or []
    formats = conv.get("formats") or []

    enabled = bool(status.get("enabled"))
    hybrid = bool(status.get("hybrid"))
    alpha = status.get("alpha")
    top_k = status.get("top_k")
    chunk_size = status.get("chunk_size")
    chunk_overlap = status.get("chunk_overlap")
    doc_count = _int(stats.get("documents"), len(docs))
    chunk_count = _int(stats.get("chunks"), 0)
    dim = _int(stats.get("embedding_dim"), _int(emb.get("dim"), 0))
    vectors = _int(stats.get("vectors"), 0)

    total_hits = sum(_int((item.get("result") or {}).get("count"), 0) for item in searches)
    total_ms = sum(float((item.get("result") or {}).get("elapsed_ms") or 0.0) for item in searches)

    mode_badge = (
        '<span class="badge info">混合检索 · dense + BM25</span>'
        if hybrid
        else '<span class="badge">仅 dense（未启用 BM25）</span>'
    )

    stat_cells = [
        ("知识库文档", esc(doc_count), "已入库并去重"),
        ("分块", esc(chunk_count), f"块大小 {esc(chunk_size)} · 重叠 {esc(chunk_overlap)}"),
        ("向量维度", esc(dim), f"调用模式 {esc(stats.get('embedding_mode') or emb.get('mode') or '-')}"),
        ("向量条数", esc(vectors), f"默认 top_k = {esc(top_k)}"),
        ("融合权重 α", esc(_num(alpha, 2)), "dense 占比，其余为 BM25"),
        ("本次检索命中", esc(total_hits), f"{len(searches)} 个问题 · 合计 {total_ms:.1f} ms"),
    ]
    stat_html = "".join(
        '<div class="stat-card">'
        f'<div class="stat-label">{esc(label)}</div>'
        f'<div class="stat-value">{value_html}</div>'
        f'<div class="stat-sub">{esc(sub)}</div>'
        "</div>"
        for label, value_html, sub in stat_cells
    )

    compatible = emb.get("compatible")
    compat_badge = (
        '<span class="badge ok">索引与模型一致</span>'
        if compatible
        else '<span class="badge warn">维度或模型不一致</span>'
    )
    markit_ok = bool(md.get("available"))
    converter_badge = (
        f'<span class="badge ok">MarkItDown {esc(md.get("version") or "-")}</span>'
        if markit_ok
        else '<span class="badge bad">MarkItDown 不可用</span>'
    )
    alpha_num = float(alpha) if isinstance(alpha, (int, float)) else 0.65
    kv_items = [
        _kv(
            "RAG 开关",
            '<span class="badge ok">已启用</span>' if enabled else '<span class="badge bad">未启用</span>',
        ),
        _kv("检索模式", mode_badge),
        _kv(
            "融合权重 α",
            f'<span class="mono">{esc(_num(alpha, 2))}</span>'
            f' <span class="muted small">dense {esc(_num(alpha, 2))} + BM25 {esc(_num(1.0 - alpha_num, 2))}</span>',
        ),
        _kv(
            "分块策略",
            f'<span class="mono">{esc(chunk_size)}</span> 字符 · 重叠 '
            f'<span class="mono">{esc(chunk_overlap)}</span> 字符',
        ),
        _kv("默认 top_k", f'<span class="mono">{esc(top_k)}</span>'),
        _kv("embedding 模型", f'<span class="mono">{esc(emb.get("model") or stats.get("embedding_model") or "-")}</span>'),
        _kv(
            "嵌入调用模式",
            f'<span class="badge info mono">{esc(stats.get("embedding_mode") or "-")}</span>'
            f' <span class="muted small">配置 {esc(emb.get("mode") or "-")}</span>',
        ),
        _kv("向量维度", f'<span class="mono">{esc(dim)}</span> 维 · {compat_badge}'),
        _kv(
            "文档转换器",
            f'{converter_badge} <span class="muted small">{len(formats)} 种格式</span>',
        ),
        _kv("向量库最近更新", f'<span class="mono">{esc(_short_time(stats.get("updated_at")) or "-")}</span>'),
    ]
    formats_note = ""
    if formats:
        shown = " ".join(str(item) for item in formats)
        formats_note = (
            '<div class="panel-divider"></div>'
            f'<p class="answer-note">支持格式（{len(formats)} 种）：<span class="mono">{esc(shown)}</span>。'
            "非纯文本容器统一经 MarkItDown 转为 Markdown，再按标题切块、向量化入库。</p>"
        )
    config_panel = (
        f'<article class="panel">{_panel_head("sliders", "检索配置", "来自 GET /api/rag/status，报告不展示令牌与存储路径", mode_badge)}'
        f'<div class="kv-grid">{"".join(kv_items)}</div>{formats_note}</article>'
    )

    # Run log: what this report actually did against the live Hub
    citations = ask.get("citations") or [] if ask.get("ok") else []
    steps = []

    status_code = run.get("status_code")
    steps.append(
        (
            "读取知识库状态",
            "GET /api/rag/status",
            f'<span class="badge ok">HTTP {esc(status_code or 200)}</span>',
        )
    )
    if ingest:
        steps.append(
            (
                "同步样例文档",
                "POST /api/rag/ingest · demo/rag/sample_docs",
                f'<span class="badge info">新增 {esc(ingest.get("ingested", 0))} · '
                f'跳过 {esc(ingest.get("unchanged", 0))}</span>',
            )
        )
    steps.append(
        (
            f"混合检索 × {len(searches)}" if searches else "混合检索",
            f"POST /api/rag/search · top_k=3 · 命中 {total_hits} 条 · {total_ms:.1f} ms",
            '<span class="badge info">hybrid</span>' if hybrid else '<span class="badge">dense</span>',
        )
    )
    if ask.get("ok"):
        steps.append(
            (
                "引用问答",
                f'POST /api/rag/ask · 模型 {esc(ask.get("model") or "-")} · 引用 {len(citations)} 条',
                '<span class="badge ok">已回答</span>',
            )
        )
    else:
        steps.append(
            (
                "引用问答",
                "POST /api/rag/ask · 本次未执行或模型调用失败",
                '<span class="badge warn">未包含</span>',
            )
        )
    steps.append(
        (
            "渲染单文件报告",
            "report_assets 模板 + 双皮肤令牌内联 · 无外部请求",
            '<span class="badge ok">已生成</span>',
        )
    )
    step_rows = "".join(
        '<div class="item-row"><div class="item-main">'
        f'<div class="item-title">{esc(title)}</div><div class="item-sub">{esc(sub)}</div>'
        f'</div><div class="item-actions">{badge}</div></div>'
        for title, sub, badge in steps
    )
    quick_links = (
        '<div class="panel-foot-actions">'
        '<button type="button" class="secondary small-btn" data-goto="search">查看检索命中 →</button>'
        '<button type="button" class="secondary small-btn" data-goto="answer">阅读引用问答 →</button>'
        '<button type="button" class="ghost small-btn" data-goto="docs">浏览知识库文档 →</button>'
        "</div>"
    )
    run_panel = (
        f'<article class="panel">{_panel_head("checklist", "本次实跑记录", "报告生成时按顺序调用 Hub 的真实步骤")}'
        f'<div class="list-stack">{step_rows}</div>{quick_links}</article>'
    )

    flow_panel = (
        f'<article class="panel">{_panel_head("flow", "端到端链路", "文档如何变成可检索、可引用、可追溯的回答")}'
        f"{_flow_html()}</article>"
    )

    return (
        '<section class="view" id="view-overview" aria-label="总览">'
        f'<div class="stat-grid">{stat_html}</div>'
        f'<div class="panel-grid wide-left">{config_panel}{run_panel}</div>'
        f"{flow_panel}"
        "</section>"
    )


def _render_hit(rank: int, hit: dict, max_score: float) -> str:
    title = str(hit.get("title") or "未命名文档")
    heading = str(hit.get("heading") or "").strip()
    title_text = f"《{title}》" + (f" › {heading}" if heading else "")
    score = float(hit.get("score") or 0.0)
    relative = max(6, min(100, int(round(100.0 * score / max_score)))) if max_score > 0 else 0
    dense = float(hit.get("dense_score") or 0.0)
    bm25 = float(hit.get("bm25_score") or 0.0)
    chunk_id = str(hit.get("chunk_id") or "-")
    snippet = str(short(hit.get("text"), 170) or "")
    return (
        '<article class="hit-card">'
        '<div class="hit-head">'
        f'<span class="hit-rank">#{rank}</span>'
        f'<span class="hit-title">{esc(title_text)}</span>'
        f'<span class="hit-score">score {score:.4f}</span>'
        "</div>"
        '<div class="score-row">'
        f'<progress class="score-meter" max="100" value="{relative}" '
        f'aria-label="相对相关度 {relative}%"></progress>'
        f'<span class="score-meter-label">相对相关度 {relative}%</span>'
        "</div>"
        f'<div class="hit-snippet">{esc(snippet)}</div>'
        f'<div class="hit-source">dense {dense:.4f} · bm25 {bm25:.2f} · chunk '
        f'<span class="mono">{esc(chunk_id)}</span></div>'
        "</article>"
    )


def _render_search_view(payload: dict) -> str:
    search_payload = payload.get("searches") or []
    blocks: list[str] = []
    for index, item in enumerate(search_payload, start=1):
        query = str(item.get("query") or "")
        result = item.get("result") or {}
        hits = result.get("hits") or []
        retrieval_mode = str(result.get("retrieval_mode") or "-")
        metas = [
            f'<span class="badge info mono">{esc(retrieval_mode)}</span>',
            f'<span class="badge">top_k {esc(result.get("top_k"))}</span>',
            f'<span class="badge">命中 {esc(result.get("count"))}</span>',
            f'<span class="badge mono">{esc(result.get("elapsed_ms"))} ms</span>',
            f'<span class="badge mono">{esc(result.get("embedding_model") or "-")}</span>',
        ]
        if result.get("degraded"):
            metas.append(f'<span class="badge warn">降级：{esc(result.get("degraded"))}</span>')
        if hits:
            max_score = max([float(hit.get("score") or 0.0) for hit in hits] or [1.0]) or 1.0
            hits_html = "".join(
                _render_hit(rank, hit, max_score) for rank, hit in enumerate(hits[:3], start=1)
            )
            body = f'<div class="hit-list">{hits_html}</div>'
        else:
            body = (
                '<div class="empty-state">'
                '<div class="empty-title">这个问题没有命中任何分块</div>'
                '<div class="empty-desc">调大 top_k 或降低 min_score 后重试；也可以先在“知识库文档”里确认相关文档已入库。</div>'
                "</div>"
            )
        blocks.append(
            '<div class="q-block">'
            '<div class="q-head">'
            f'<span class="q-index">Q{index}</span>'
            f'<div class="q-title">{esc(query)}</div>'
            "</div>"
            f'<p class="q-meta">{"".join(metas)}</p>'
            f"{body}"
            "</div>"
        )

    if not blocks:
        blocks.append(
            '<div class="empty-state">'
            '<div class="empty-title">本次报告没有检索记录</div>'
            '<div class="empty-desc">重新运行 08_rag_report_html.py 且不加 --no-ask，脚本会对 3 个固定问题各检索一次并写入这里。</div>'
            "</div>"
        )
    return (
        '<section class="view" id="view-search" aria-label="检索命中" hidden>'
        f'<article class="panel">{_panel_head("search", "混合检索命中", "每个问题取 top_k=3 · 命中按 score 降序 · 相关度为同一问题内的相对最高分")}'
        f'{"".join(blocks)}</article>'
        "</section>"
    )


def _render_answer_view(payload: dict) -> str:
    ask = payload.get("ask") or {}
    if not ask.get("ok"):
        return (
            '<section class="view" id="view-answer" aria-label="引用问答" hidden>'
            f'<article class="panel">{_panel_head("chat", "引用问答", "检索 → 编号资料 → 模型生成 → 引用溯源")}'
            '<div class="empty-state">'
            '<div class="empty-title">本次报告未包含问答结果</div>'
            '<div class="empty-desc">生成时带了 --no-ask，或模型调用未成功。去掉 --no-ask 重新运行 '
            '<span class="mono">python demo/rag/08_rag_report_html.py</span>，即可得到带引用的回答。</div>'
            "</div>"
            "</article></section>"
        )

    question = str(ask.get("question") or "")
    answer = str(ask.get("answer") or "")
    citations = ask.get("citations") or []
    usage = ask.get("usage") or {}
    meta_bits = [
        f'模型 {esc(ask.get("model") or "-")}',
        f'检索模式 {esc(ask.get("retrieval_mode") or "-")}',
        f"引用 {len(citations)} 条",
    ]
    total_tokens = usage.get("total_tokens")
    if total_tokens:
        prompt_tokens = usage.get("prompt_tokens", "-")
        completion_tokens = usage.get("completion_tokens", "-")
        meta_bits.append(f"tokens {esc(prompt_tokens)} + {esc(completion_tokens)} = {esc(total_tokens)}")
    if ask.get("degraded"):
        meta_bits.append(f'<span class="badge warn">降级：{esc(ask.get("degraded"))}</span>')
    meta_html = " · ".join(meta_bits)

    answer_body = (
        f'<div class="answer-text">{md_lite(answer)}</div>'
        if answer.strip()
        else '<p class="answer-note">模型返回了空正文。可查看下方引用来源，或检查模型连接后重新生成。</p>'
    )

    if citations:
        cite_rows = []
        for item in citations:
            heading = str(item.get("heading") or "").strip()
            title_text = f"《{item.get('title')}》" + (f" › {heading}" if heading else "")
            cite_rows.append(
                '<li class="cite-row">'
                f'<span class="hit-rank">[{esc(item.get("ref"))}]</span>'
                f'<div class="cite-main"><div class="cite-title">{esc(title_text)}</div>'
                f'<div class="cite-sub">chunk <span class="mono">{esc(item.get("chunk_id") or "-")}</span></div></div>'
                f'<span class="badge ok mono">score {_num(item.get("score"), 4)}</span>'
                "</li>"
            )
        cites_html = f'<ol class="cite-list">{"".join(cite_rows)}</ol>'
    else:
        cites_html = (
            '<div class="empty-state"><div class="empty-title">没有可展示的引用</div>'
            '<div class="empty-desc">本次检索没有命中可用分块，回答可能缺少依据；请先确认文档已入库。</div></div>'
        )

    actions = (
        '<span class="copy-status" id="copy-status" role="status" aria-live="polite"></span>'
        '<button type="button" class="secondary small-btn" id="copy-answer">复制回答</button>'
    )
    return (
        '<section class="view" id="view-answer" aria-label="引用问答" hidden>'
        f'<article class="panel">{_panel_head("chat", "引用问答", "检索 → 编号资料 → 模型生成 → 引用溯源", actions)}'
        '<div class="answer-box">'
        '<div class="answer-card">'
        '<div class="answer-head"><span class="answer-tag">RAG 回答</span>'
        f'<span class="answer-question">Q：{esc(question)}</span></div>'
        f"{answer_body}"
        f'<p class="answer-meta">{meta_html}</p>'
        "</div>"
        '<div class="panel-divider"></div>'
        f'<h4>引用来源（{len(citations)} 条）</h4>'
        f"{cites_html}"
        "</div>"
        f'<pre id="answer-plain" class="hidden">{esc(answer)}</pre>'
        "</article>"
        "</section>"
    )


def _render_docs_view(payload: dict) -> str:
    docs = payload.get("documents") or []
    cards: list[str] = []
    for doc in docs:
        title = str(doc.get("title") or "未命名文档")
        source = str(doc.get("source") or "-")
        converter = str(doc.get("converter") or "-")
        tags = [str(tag) for tag in (doc.get("tags") or [])]
        suffix = Path(source).suffix.lower().lstrip(".") or "txt"
        converter_cls = "info" if "markitdown" in converter.lower() else ""
        tags_html = ""
        if tags:
            tags_html = '<div class="tag-list">' + "".join(
                f'<span class="tag">{esc(tag)}</span>' for tag in tags
            ) + "</div>"
        meta = (
            f"{esc(source)} · {esc(_int(doc.get('chunk_count'), 0))} 块 · "
            f"{esc(_int(doc.get('chars'), 0))} 字 · {esc(_short_time(doc.get('ingested_at')))}"
        )
        search_key = " ".join([title, source, converter, suffix, " ".join(tags)]).lower()
        cards.append(
            f'<article class="doc-card" data-search="{esc(search_key)}">'
            '<div class="doc-main">'
            f'<div class="doc-title">{esc(title)}</div>'
            f'<div class="doc-meta">{meta}</div>'
            f"{tags_html}"
            "</div>"
            '<div class="doc-actions">'
            f'<span class="badge {converter_cls}">{esc(converter)}</span>'
            f'<span class="badge mono">.{esc(suffix)}</span>'
            "</div>"
            "</article>"
        )

    total_label = f"共 {len(docs)} 篇已入库"
    actions = (
        f'<span class="badge" id="doc-count" data-total-label="{esc(total_label)}">{esc(total_label)}</span>'
        '<div class="search-field">'
        f'<span class="search-icon" aria-hidden="true">{icon("search")}</span>'
        '<input id="doc-filter" type="search" placeholder="筛选标题 / 来源 / 转换器" '
        'aria-label="筛选文档" autocomplete="off">'
        "</div>"
    )

    if cards:
        body = (
            f'<div class="doc-list" id="doc-list">{"".join(cards)}</div>'
            '<div class="empty-state" id="doc-empty" hidden>'
            '<div class="empty-title">没有匹配的文档</div>'
            '<div class="empty-desc">换个关键词，或清空筛选查看全部已入库文档。</div>'
            '<button type="button" class="secondary small-btn" id="doc-clear">清空筛选</button>'
            "</div>"
        )
    else:
        body = (
            '<div class="empty-state">'
            '<div class="empty-title">知识库还没有文档</div>'
            '<div class="empty-desc">先运行 demo/rag/01～03，或调用 POST /api/rag/ingest 入库样例文档，再重新生成本报告。</div>'
            "</div>"
        )

    return (
        '<section class="view" id="view-docs" aria-label="知识库文档" hidden>'
        f'<article class="panel">{_panel_head("file", "已入库文档", "GET /api/rag/documents · 标题、来源、转换器、分块与标签均来自入库元数据", actions)}'
        f"{body}</article>"
        "</section>"
    )


def _render_pipeline_view(payload: dict) -> str:
    status = payload.get("status") or {}
    emb = status.get("embedding") or {}
    alpha = _num(status.get("alpha"), 2)
    top_k = status.get("top_k")

    endpoints = [
        ("get", "GET /api/rag/status", "知识库状态、统计与转换器探测"),
        ("get", "GET /api/rag/documents", "已入库文档清单"),
        ("post", "POST /api/rag/ingest", "文档 / 目录转 Markdown 并入库（按内容哈希去重）"),
        ("post", "POST /api/rag/search", "dense + BM25 混合检索，返回命中与分值拆解"),
        ("post", "POST /api/rag/ask", "检索增强问答，返回回答、引用与 token 用量"),
        ("post", "POST /v1/rag/search", "Relay 转发入口；MCP 工具：rag_search / rag_ingest / rag_list_documents / rag_convert_document"),
    ]
    rows = "".join(
        f'<div class="item-row"><span class="method {method}">{method.upper()}</span>'
        f'<div class="item-main"><div class="item-title endpoint">{esc(path)}</div>'
        f'<div class="item-sub">{esc(desc)}</div></div></div>'
        for method, path, desc in endpoints
    )
    endpoints_panel = (
        f'<article class="panel">{_panel_head("sliders", "接口与工具", "Hub 控制面、Relay 转发与 MCP 工具共用同一套 RAG 索引")}'
        f'<div class="list-stack">{rows}</div></article>'
    )

    formula = (
        "score = α · dense + (1 − α) · bm25_norm\n"
        "命中按 score 降序取 top_k；相关度 = 该命中 score ÷ 同问题最高分"
    )
    notes = [
        f"本次 α = {alpha}，默认 top_k = {top_k}，embedding 模型 {emb.get('model') or '-'}（{emb.get('dim') or '-'} 维）。",
        "报告只读 Hub 的 /api/rag/* 接口，回答正文、检索分值与耗时均为实测返回，未手工改写。",
        "脱敏口径：不展示令牌、本机绝对路径、内网地址与向量存储目录；文档来源只保留仓库相对路径。",
        "交付形态：单文件 HTML，样式与脚本在生成时内联，无外部 CDN、字体或脚本请求，可离线打开与归档。",
    ]
    notes_html = "".join(f'<p class="answer-note">{esc(note)}</p>' for note in notes)
    rules_panel = (
        f'<article class="panel">{_panel_head("shield", "评分与口径", "混合检索公式、数据来源与脱敏约定")}'
        f'<pre class="formula">{esc(formula)}</pre>'
        '<div class="panel-divider"></div>'
        f'<div class="stack-gap">{notes_html}</div>'
        "</article>"
    )

    return (
        '<section class="view" id="view-pipeline" aria-label="链路与口径" hidden>'
        f'<div class="panel-stack">'
        f'<article class="panel">{_panel_head("flow", "端到端数据流", "从原始文档到带引用回答的六个环节")}{_flow_html()}</article>'
        f'<div class="panel-grid">{endpoints_panel}{rules_panel}</div>'
        "</div>"
        "</section>"
    )


def render(payload: dict) -> str:
    """Render the report HTML for a payload collected from the Hub."""
    assets = load_assets()
    status = payload.get("status") or {}
    docs = payload.get("documents") or []
    generated_at = payload.get("generated_at") or _dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    enabled = bool(status.get("enabled"))
    pill = (
        '<span class="status-pill ok">RAG 已启用</span>'
        if enabled
        else '<span class="status-pill bad">RAG 未启用</span>'
    )

    content = "".join(
        [
            _render_overview(payload),
            _render_search_view(payload),
            _render_answer_view(payload),
            _render_docs_view(payload),
            _render_pipeline_view(payload),
        ]
    )
    values = {
        "REPORT_TITLE": "Z-AgentHub RAG 实跑报告",
        "REPORT_TOKENS": assets["report.tokens.css"],
        "REPORT_STYLES": assets["report.css"],
        "REPORT_SCRIPT": assets["report.js"],
        "REPORT_CONTENT": content,
        "STATUS_PILL": pill,
        "GENERATED_AT": esc(generated_at),
        "DOC_COUNT": esc(len(docs)),
    }
    return _fill(assets["report.html"], values)


def main() -> int:
    parser = argparse.ArgumentParser(description="生成 Z-AgentHub RAG 实跑报告 HTML（v3 双皮肤）")
    parser.add_argument("--hub", default=DEFAULT_HUB_URL)
    parser.add_argument("--token", default="")
    parser.add_argument("--out", default=str(ROOT / ".z_agenthub" / "rag-demo-report.html"))
    parser.add_argument("--no-ask", action="store_true")
    parser.add_argument("--ask-timeout", type=float, default=300.0)
    args = parser.parse_args()
    token = args.token or local_token("operator")
    if not token:
        print("需要 operator 角色令牌：--token 或环境变量 Z_AGENTHUB_TOKEN")
        return 2
    hub = args.hub.rstrip("/")

    status_code, status = http_json("GET", hub + "/api/rag/status", token=token)
    if status_code != 200 or not status.get("ok"):
        print(f"Hub RAG 状态获取失败：HTTP {status_code} {str(status)[:200]}")
        return 1

    # ensure the sample docs are ingested
    rel_dir = SAMPLE_DOCS.relative_to(SAMPLE_DOCS.parents[2]).as_posix()
    ingest_code, ingest = http_json(
        "POST", hub + "/api/rag/ingest", {"path": rel_dir, "tags": ["demo"]}, token=token
    )
    print(
        f"ingest HTTP {ingest_code}: count={ingest.get('count')} "
        f"ingested={ingest.get('ingested')} unchanged={ingest.get('unchanged')}"
    )
    status_code, status = http_json("GET", hub + "/api/rag/status?probe=0", token=token)
    _, documents = http_json("GET", hub + "/api/rag/documents", token=token)

    searches = []
    for query in SEARCH_QUERIES:
        code, result = http_json("POST", hub + "/api/rag/search", {"query": query, "top_k": 3}, token=token)
        print(f"search HTTP {code}: hits={result.get('count')} mode={result.get('retrieval_mode')} ({query})")
        searches.append({"query": query, "result": result})

    payload = {
        "status": status,
        "documents": documents.get("documents") or [],
        "searches": searches,
        "ingest": {
            "code": ingest_code,
            "count": ingest.get("count"),
            "ingested": ingest.get("ingested"),
            "unchanged": ingest.get("unchanged"),
        },
        "run": {"status_code": status_code, "ingest_code": ingest_code},
        "generated_at": _dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    if not args.no_ask:
        code, ask = http_json(
            "POST", hub + "/api/rag/ask", {"question": ASK_QUESTION, "top_k": 3}, token=token, timeout=args.ask_timeout
        )
        print(f"ask HTTP {code}: ok={ask.get('ok')} model={ask.get('model')}")
        payload["run"]["ask_code"] = code
        if code == 200 and ask.get("ok"):
            payload["ask"] = ask
        else:
            print("  ask 失败，报告将不包含问答章节：" + str(ask)[:200])

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(payload), encoding="utf-8", newline="\n")
    print(f"报告已生成：{out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())