# -*- coding: utf-8 -*-
"""Demo 02 — Ingest the sample documents and compare hybrid / BM25 / dense retrieval.

Runs fully offline: builds a throwaway RAG store at
``.z_agenthub/demo-rag-store`` (reset on every run), converts the sample docs,
chunks + embeds them, then runs the same questions in three retrieval modes.

Embedding backend: uses the ``rag`` section of ``z_agenthub.json`` when it
points at a reachable OpenAI-compatible ``/v1/embeddings`` service (for example
a local GPU embedding model); otherwise it falls back to the built-in hashed
lexical embedding so the demo still works.

Usage::

    python demo/rag/02_ingest_and_hybrid_search.py [--keep] [--hash]
"""

from __future__ import annotations

import argparse
import sys
import time

from _common import ROOT, SAMPLE_DOCS, banner, local_rag_config, short, step

from hub_rag import RagIndex


QUESTIONS = [
    "Z-AgentHub RAG 的检索评分是怎么计算的？",
    "Word 和 PDF 文档怎样转换成 Markdown？",
    "本地 GPU 可以做哪些事情？",
    "embedding 后端不可用时还能检索吗？",
]


def _run(index: RagIndex, question: str, label: str, **kwargs) -> None:
    result = index.search(question, top_k=3, **kwargs)
    mode = result["retrieval_mode"]
    elapsed = result["elapsed_ms"]
    print(f"[{label}] mode={mode}  hits={result['count']}  elapsed={elapsed}ms")
    if result.get("degraded"):
        print(f"    degraded: {result['degraded']}")
    for rank, hit in enumerate(result["hits"], start=1):
        heading = f" › {hit['heading']}" if hit.get("heading") else ""
        print(
            f"  #{rank} score={hit['score']:.4f} (dense={hit['dense_score']:.4f}, bm25={hit['bm25_score']:.2f}) "
            f"《{hit['title']}》{heading}"
        )
        print(f"      {short(hit['text'], 96)}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Z-AgentHub RAG 入库 + 混合检索对比 demo")
    parser.add_argument("--keep", action="store_true", help="运行结束后保留 demo 索引")
    parser.add_argument("--hash", action="store_true", help="强制使用内置哈希向量（不调用 embedding 后端）")
    args = parser.parse_args()

    banner("Demo 02 · 样例文档入库 + 混合检索对比")
    store_dir = ROOT / ".z_agenthub" / "demo-rag-store"
    cfg = local_rag_config(hash_only=args.hash)
    cfg.store_dir = str(store_dir)
    index = RagIndex(cfg)

    step("0. 索引状态（清空旧的 demo 索引）")
    index.reset()
    print(f"store: {store_dir.relative_to(ROOT)}")

    step("1. 摄取 demo/rag/sample_docs（md / docx / pdf / html）")
    started = time.time()
    ingested = index.ingest_path(SAMPLE_DOCS, tags=["demo"])
    elapsed = time.time() - started
    print(
        f"files={ingested['count']}  ingested={ingested['ingested']}  unchanged={ingested['unchanged']}  "
        f"errors={len(ingested.get('errors') or [])}  time={elapsed:.2f}s"
    )
    for item in ingested["results"]:
        print(
            f"  [{item['status']}] {item['doc_id']}  《{item['title']}》  converter={item['converter']}  "
            f"chunks={item['chunk_count']}  chars={item['chars']}"
        )
    for err in ingested.get("errors") or []:
        print(f"  [error] {err['source']}: {err['error']}")

    step("2. 再次摄取同一目录（验证幂等去重）")
    again = index.ingest_path(SAMPLE_DOCS)
    print(f"ingested={again['ingested']}  unchanged={again['unchanged']}  （内容未变，不会重复向量化）")

    step("3. 索引统计")
    stats = index.stats()
    print(
        f"documents={stats['documents']}  chunks={stats['chunks']}  vectors={stats['vectors']}  "
        f"embedding_model={stats['embedding_model']}  dim={stats['embedding_dim']}  mode={stats['embedding_mode']}"
    )

    step("4. 同一问题 × 三种检索模式（hybrid α=0.65 ｜ BM25 ｜ dense α=1.0）")
    for question in QUESTIONS:
        print(f"\n问题：{question}")
        _run(index, question, "hybrid ")
        _run(index, question, "bm25   ", hybrid=False)
        _run(index, question, "dense  ", alpha=1.0)

    step("5. 生成带编号引用的 RAG 问答消息（不调用模型）")
    result = index.search(QUESTIONS[0], top_k=2)
    messages, citations = index.build_answer_messages(QUESTIONS[0], result["hits"])
    print(f"system: {short(messages[0]['content'], 80)}")
    print(f"user  : {short(messages[1]['content'], 160)}")
    for item in citations:
        print(f"  [{item['ref']}] 《{item['title']}》 › {item['heading']}  score={item['score']}")

    if not args.keep:
        index.reset()
        print("\n已清理 demo 索引（加 --keep 可保留，供 demo 05 / 06 参考）。")
    else:
        print(f"\n已保留 demo 索引：{store_dir.relative_to(ROOT)}")
    print("\n下一步：启动 Hub 后运行 python demo/rag/03_hub_rag_api_demo.py 体验在线接口。")
    return 0


if __name__ == "__main__":
    sys.exit(main())