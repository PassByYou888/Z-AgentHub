# -*- coding: utf-8 -*-
"""Demo 08 — Generate a single-file HTML report of a live RAG run (for review / screenshots).

Calls the running Hub: status → documents → convert → search ×3 → ask, then
renders everything into a self-contained HTML page with inline CSS
(no external assets, no paths, no tokens). Open the file in any browser.

Usage::

    python demo/rag/08_rag_report_html.py [--hub URL] [--token TOKEN]
                                          [--out PATH] [--no-ask]
"""

from __future__ import annotations

import argparse
import datetime as _dt
import html
import sys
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

CSS = """
:root { --bg:#f4f6fb; --card:#ffffff; --ink:#141a26; --muted:#5b6678; --line:#e2e7f0;
        --brand:#2f5bea; --brand2:#14b892; --warn:#c77800; }
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--ink);
       font-family:"Microsoft YaHei","PingFang SC","Segoe UI",system-ui,sans-serif; padding:32px 40px 48px; }
.wrap { max-width: 1180px; margin: 0 auto; }
.hero { background:linear-gradient(120deg,#1d2a5e 0%,#2f5bea 55%,#14b892 100%); color:#fff;
        border-radius:18px; padding:26px 32px; box-shadow:0 12px 30px rgba(30,60,150,.25); }
.hero h1 { margin:0 0 6px; font-size:28px; letter-spacing:.5px; }
.hero p { margin:0; opacity:.92; font-size:14px; }
.badges { margin-top:14px; display:flex; gap:10px; flex-wrap:wrap; }
.badge { background:rgba(255,255,255,.16); border:1px solid rgba(255,255,255,.35); padding:4px 12px;
         border-radius:999px; font-size:12.5px; }
.stats { display:grid; grid-template-columns:repeat(5,1fr); gap:14px; margin:18px 0 6px; }
.stat { background:var(--card); border:1px solid var(--line); border-radius:14px; padding:14px 16px; }
.stat .v { font-size:24px; font-weight:700; color:var(--brand); }
.stat .k { font-size:12.5px; color:var(--muted); margin-top:2px; }
section { margin-top:22px; background:var(--card); border:1px solid var(--line); border-radius:16px; padding:20px 24px; }
h2 { margin:0 0 14px; font-size:18px; display:flex; align-items:center; gap:10px; }
h2 .no { display:inline-flex; width:26px; height:26px; border-radius:8px; background:var(--brand); color:#fff;
         align-items:center; justify-content:center; font-size:13px; }
table { width:100%; border-collapse:collapse; font-size:13.5px; }
th { text-align:left; color:var(--muted); font-weight:600; border-bottom:1px solid var(--line); padding:8px 8px; }
td { border-bottom:1px solid #eef1f7; padding:9px 8px; vertical-align:top; }
tr:last-child td { border-bottom:none; }
.tag { display:inline-block; padding:2px 9px; border-radius:999px; background:#eaf0ff; color:#2749b8; font-size:12px; }
.tag.green { background:#e3f8f1; color:#0b7a5f; }
.tag.orange { background:#fff3dd; color:#9a5c00; }
.q { margin-top:16px; padding-top:14px; border-top:1px dashed var(--line); }
.q:first-of-type { margin-top:0; padding-top:0; border-top:none; }
.q .title { font-weight:700; font-size:15px; }
.q .meta { color:var(--muted); font-size:12.5px; margin:2px 0 8px; }
.hit { display:grid; grid-template-columns:38px 1fr 120px; gap:12px; padding:9px 0; border-bottom:1px dashed #eef1f7; }
.hit:last-child { border-bottom:none; }
.hit .rank { font-weight:700; color:var(--brand); }
.hit .doc { font-weight:600; font-size:13.5px; }
.hit .src { color:var(--muted); font-size:12px; }
.hit .body { font-size:13px; color:#2b3445; margin-top:3px; line-height:1.55; }
.bar { height:8px; background:#eef1f7; border-radius:999px; overflow:hidden; margin-top:6px; }
.bar > i { display:block; height:100%; background:linear-gradient(90deg,#2f5bea,#14b892); }
.score { font-size:12px; color:var(--muted); text-align:right; }
.answer { background:#f7f9fe; border:1px solid #e3e9fb; border-left:4px solid var(--brand); border-radius:10px;
          padding:14px 16px; font-size:14px; line-height:1.75; white-space:pre-wrap; }
.answer code { background:#e9eefb; padding:1px 5px; border-radius:4px; font-size:13px; }
.cite { margin:10px 0 0; padding-left:0; list-style:none; }
.cite li { font-size:12.8px; color:var(--muted); margin:4px 0; }
.cite b { color:var(--brand); }
.flow { display:flex; flex-wrap:wrap; gap:8px; align-items:center; font-size:12.5px; }
.flow .node { background:#eef3ff; color:#23408f; border-radius:10px; padding:6px 12px; }
.flow .arrow { color:#9aa6bb; }
.foot { color:var(--muted); font-size:12px; margin-top:18px; text-align:center; }
"""


def esc(value) -> str:
    return html.escape(str(value if value is not None else ""))


def md_lite(value) -> str:
    """Escape HTML, then render **bold** and `code` spans from model answers."""
    import re as _re

    text = esc(value)
    text = _re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = _re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    return text


def render(payload: dict) -> str:
    status = payload["status"]
    stats = status.get("stats") or {}
    emb = status.get("embedding") or {}
    conv = status.get("converter") or {}
    md = conv.get("markitdown") or {}
    docs = payload["documents"]
    searches = payload["searches"]
    ask = payload.get("ask") or {}
    now = _dt.datetime.now().strftime("%Y-%m-%d %H:%M")

    parts = []
    parts.append("<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>"
                 "<title>Z-AgentHub RAG 实跑报告</title><style>" + CSS + "</style></head><body><div class='wrap'>")

    parts.append(
        "<div class='hero'><h1>Z-AgentHub · RAG 信息支持系统</h1>"
        f"<p>实跑报告 · {esc(now)} · 数据全部来自 Hub 实时接口（/api/rag/*），未手工改动</p>"
        "<div class='badges'>"
        "<span class='badge'>RAG enabled</span>"
        "<span class='badge'>混合检索 BM25 + 向量余弦</span>"
        f"<span class='badge'>embedding: {esc(emb.get('model'))}</span>"
        f"<span class='badge'>MarkItDown {esc(md.get('version') or '-')}</span>"
        "<span class='badge'>文档转 MD → 切块 → 向量化 → 检索 → 带引用回答</span>"
        "</div></div>"
    )

    parts.append(
        "<div class='stats'>"
        f"<div class='stat'><div class='v'>{esc(stats.get('documents', 0))}</div><div class='k'>知识库文档</div></div>"
        f"<div class='stat'><div class='v'>{esc(stats.get('chunks', 0))}</div><div class='k'>分块</div></div>"
        f"<div class='stat'><div class='v'>{esc(stats.get('embedding_dim', 0))}</div><div class='k'>向量维度</div></div>"
        f"<div class='stat'><div class='v'>{esc(stats.get('vectors', 0))}</div><div class='k'>向量条数</div></div>"
        f"<div class='stat'><div class='v'>{esc(status.get('alpha'))}</div><div class='k'>alpha（向量权重）</div></div>"
        "</div>"
    )

    parts.append(
        "<section><h2><span class='no'>1</span>知识库文档（MarkItDown 转换 → 切块 → 向量化）</h2>"
        "<table><thead><tr><th>标题</th><th>来源</th><th>转换器</th><th>分块</th><th>字数</th></tr></thead><tbody>"
    )
    for doc in docs:
        parts.append(
            "<tr>"
            f"<td><b>{esc(doc.get('title'))}</b></td>"
            f"<td>{esc(doc.get('source'))}</td>"
            f"<td><span class='tag'>{esc(doc.get('converter'))}</span></td>"
            f"<td>{esc(doc.get('chunk_count'))}</td>"
            f"<td>{esc(doc.get('chars'))}</td>"
            "</tr>"
        )
    parts.append("</tbody></table></section>")

    parts.append("<section><h2><span class='no'>2</span>混合检索结果（同一问题：BM25 × 向量余弦加权）</h2>")
    for item in searches:
        result = item["result"]
        hits = result.get("hits") or []
        max_score = max([float(h.get("score") or 0) for h in hits] or [1.0]) or 1.0
        parts.append(
            "<div class='q'>"
            f"<div class='title'>Q：{esc(item['query'])}</div>"
            f"<div class='meta'>mode={esc(result.get('retrieval_mode'))} · "
            f"top_k={esc(result.get('top_k'))} · 命中 {esc(result.get('count'))} · "
            f"{esc(result.get('elapsed_ms'))} ms · 模型 {esc(result.get('embedding_model'))}</div>"
        )
        for rank, hit in enumerate(hits[:3], start=1):
            width = max(6, int(100 * float(hit.get("score") or 0) / max_score))
            heading = f" › {hit.get('heading')}" if hit.get("heading") else ""
            parts.append(
                "<div class='hit'>"
                f"<div class='rank'>#{rank}</div>"
                "<div>"
                f"<div class='doc'>《{esc(hit.get('title'))}》{esc(heading)}</div>"
                f"<div class='body'>{esc(short(hit.get('text'), 150))}</div>"
                f"<div class='src'>dense={float(hit.get('dense_score') or 0):.4f} · bm25={float(hit.get('bm25_score') or 0):.2f} · "
                f"{esc(hit.get('chunk_id'))}</div>"
                "</div>"
                f"<div class='score'>{float(hit.get('score') or 0):.4f}<div class='bar'><i style='width:{width}%'></i></div></div>"
                "</div>"
            )
        parts.append("</div>")
    parts.append("</section>")

    if ask.get("ok"):
        citations = ask.get("citations") or []
        parts.append(
            "<section><h2><span class='no'>3</span>RAG 问答（检索 → 拼装带编号资料 → 模型生成）</h2>"
            f"<div class='q'><div class='title'>Q：{esc(ask.get('question'))}</div>"
            f"<div class='meta'>模型 {esc(ask.get('model'))} · 检索模式 {esc(ask.get('retrieval_mode'))} · "
            f"引用 {len(citations)} 条</div>"
            f"<div class='answer'>{md_lite(ask.get('answer'))}</div><ul class='cite'>"
        )
        for item in citations:
            heading = f" › {item.get('heading')}" if item.get("heading") else ""
            parts.append(
                f"<li><b>[{item.get('ref')}]</b> 《{esc(item.get('title'))}》{esc(heading)} "
                f"<span class='tag green'>score {float(item.get('score') or 0):.4f}</span></li>"
            )
        parts.append("</ul></div></section>")

    parts.append(
        "<section><h2><span class='no'>4</span>端到端链路</h2>"
        "<div class='flow'>"
        "<span class='node'>Word / PDF / HTML / MD</span><span class='arrow'>→</span>"
        "<span class='node'>MarkItDown 转 Markdown</span><span class='arrow'>→</span>"
        "<span class='node'>按标题切块 + 重叠</span><span class='arrow'>→</span>"
        "<span class='node'>本地 GPU embedding（/v1/embeddings）</span><span class='arrow'>→</span>"
        "<span class='node'>BM25 + 余弦混合检索</span><span class='arrow'>→</span>"
        "<span class='node'>带引用回答</span>"
        "</div>"
        "<div class='foot'>Z-AgentHub RAG 信息支持子系统 · Hub /api/rag/* · Relay /v1/rag/* · MCP 工具 rag_search / rag_ingest / "
        "rag_list_documents / rag_convert_document</div>"
        "</section>"
    )
    parts.append("</div></body></html>")
    return "".join(parts)


def main() -> int:
    parser = argparse.ArgumentParser(description="生成 Z-AgentHub RAG 实跑报告 HTML")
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
    print(f"ingest HTTP {ingest_code}: count={ingest.get('count')} ingested={ingest.get('ingested')} unchanged={ingest.get('unchanged')}")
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
    }
    if not args.no_ask:
        code, ask = http_json(
            "POST", hub + "/api/rag/ask", {"question": ASK_QUESTION, "top_k": 3}, token=token, timeout=args.ask_timeout
        )
        print(f"ask HTTP {code}: ok={ask.get('ok')} model={ask.get('model')}")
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