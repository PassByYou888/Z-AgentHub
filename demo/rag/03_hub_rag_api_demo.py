# -*- coding: utf-8 -*-
"""Demo 03 — Walk through the live Hub RAG HTTP API (``/api/rag/*``).

Requires a running Z-AgentHub Hub (default http://127.0.0.1:19200) with a
``rag`` section enabled. The operator token is taken from ``--token``, the
``Z_AGENTHUB_TOKEN`` env var, or the local ``z_agenthub.json``.

Steps: status → ingest → documents → convert → search → ask → (optional) delete.

Usage::

    python demo/rag/03_hub_rag_api_demo.py [--hub URL] [--token TOKEN] [--clean]
"""

from __future__ import annotations

import argparse
import json
import sys

from _common import (
    DEFAULT_HUB_URL,
    SAMPLE_DOCS,
    banner,
    http_json,
    local_token,
    short,
    step,
)


def _show(response, label: str) -> dict:
    status, payload = response
    print(f"HTTP {status} — {label}")
    if status >= 400:
        print("  错误：" + json.dumps(payload, ensure_ascii=False)[:300])
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description="Hub RAG HTTP API 演示")
    parser.add_argument("--hub", default=DEFAULT_HUB_URL)
    parser.add_argument("--token", default="")
    parser.add_argument("--question", default="本地 GPU 可以做哪些事情？")
    parser.add_argument("--clean", action="store_true", help="结束后删除本次入库的样例文档")
    args = parser.parse_args()
    token = args.token or local_token("operator")
    if not token:
        print("需要 operator 角色令牌：--token 或环境变量 Z_AGENTHUB_TOKEN")
        return 2
    hub = args.hub.rstrip("/")
    print(f"Hub: {hub}   token: {'已提供' if token else '缺失'}")

    banner("Demo 03 · Hub RAG API：状态 → 入库 → 文档 → 转换 → 检索 → 问答")
    step("1. GET /api/rag/status")
    status_payload = _show(http_json("GET", hub + "/api/rag/status", token=token), "RAG 状态")
    stats = status_payload.get("stats") or {}
    print(
        f"  documents={stats.get('documents')}  chunks={stats.get('chunks')}  "
        f"embedding_model={stats.get('embedding_model') or '(空索引)'}  "
        f"dim={stats.get('embedding_dim')}"
    )
    emb = status_payload.get("embedding") or {}
    probe = status_payload.get("embedding_probe") or {}
    print(
        f"  embedding_backend={emb.get('base_url')}  configured={emb.get('configured')}  "
        f"probe_ok={probe.get('ok')}  model_listed={probe.get('model_listed')}"
    )
    converter = (status_payload.get("converter") or {})
    md = converter.get("markitdown") or {}
    print(f"  markitdown_available={md.get('available')}  version={md.get('version') or '-'}")

    step("2. POST /api/rag/ingest（样例目录，相对工作区）")
    rel_dir = SAMPLE_DOCS.relative_to(SAMPLE_DOCS.parents[2]).as_posix()
    ingested = _show(
        http_json("POST", hub + "/api/rag/ingest", {"path": rel_dir, "tags": ["demo"]}, token=token),
        f"ingest {rel_dir}",
    )
    print(f"  count={ingested.get('count')}  ingested={ingested.get('ingested')}  unchanged={ingested.get('unchanged')}")
    doc_ids = []
    for item in ingested.get("results") or []:
        doc_ids.append(item.get("doc_id"))
        print(
            f"  [{item.get('status')}] {item.get('doc_id')}  《{item.get('title')}》  "
            f"chunks={item.get('chunk_count')}  converter={item.get('converter')}"
        )
    for err in ingested.get("errors") or []:
        print(f"  [error] {err}")

    step("3. GET /api/rag/documents")
    listed = _show(http_json("GET", hub + "/api/rag/documents", token=token), "文档列表")
    print(f"  total={listed.get('count')}")
    for doc in listed.get("documents") or []:
        print(f"  {doc['doc_id']}  《{doc['title']}》  chunks={doc['chunk_count']}  tags={doc.get('tags')}")

    step("4. POST /api/rag/convert（只转换不入库，Word → Markdown 预览）")
    docx_rel = (SAMPLE_DOCS / "02_local_gpu_support.docx").relative_to(SAMPLE_DOCS.parents[2]).as_posix()
    converted = _show(
        http_json("POST", hub + "/api/rag/convert", {"path": docx_rel, "max_chars": 400}, token=token),
        f"convert {docx_rel}",
    )
    print(f"  converter={converted.get('converter')}  title={converted.get('title')}  chars={converted.get('chars')}")
    for line in str(converted.get("markdown") or "").split("\n")[:8]:
        print("    " + line)

    step("5. POST /api/rag/search（混合检索，top_k=3）")
    found = _show(
        http_json("POST", hub + "/api/rag/search", {"query": "文档怎样从 Word、PDF 转成 Markdown", "top_k": 3}, token=token),
        "search",
    )
    print(
        f"  retrieval_mode={found.get('retrieval_mode')}  count={found.get('count')}  "
        f"elapsed={found.get('elapsed_ms')}ms  degraded={found.get('degraded') or '无'}"
    )
    for rank, hit in enumerate(found.get("hits") or [], start=1):
        print(
            f"  #{rank} score={hit.get('score')} 《{hit.get('title')}》› {hit.get('heading')} "
            f"[{hit.get('chunk_id')}]"
        )
        print(f"      {short(hit.get('text'), 100)}")

    step(f"6. POST /api/rag/ask（检索 + Hub 配置的模型生成带引用回答）")
    asked = _show(
        http_json("POST", hub + "/api/rag/ask", {"question": args.question, "top_k": 3}, token=token, timeout=300),
        "ask",
    )
    if asked.get("ok"):
        print(f"  模型: {asked.get('model')}")
        print("  回答:")
        for line in str(asked.get("answer") or "").split("\n"):
            print("    " + line)
        print("  引用:")
        for item in asked.get("citations") or []:
            print(f"    [{item['ref']}] 《{item['title']}》 › {item.get('heading')}  score={item.get('score')}")

    if args.clean:
        step("7. DELETE /api/rag/documents/{doc_id}（清理本次样例文档）")
        for doc_id in doc_ids:
            if not doc_id:
                continue
            deleted = _show(
                http_json("DELETE", hub + f"/api/rag/documents/{doc_id}", token=token),
                f"delete {doc_id}",
            )
            print(f"  remaining_documents={deleted.get('documents')}  remaining_chunks={deleted.get('chunks')}")

    print("\nDemo 03 完成。下一步：python demo/rag/04_deepseek_rag_qa_demo.py（走中转站 + DeepSeek）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())