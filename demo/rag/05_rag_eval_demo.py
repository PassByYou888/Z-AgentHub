# -*- coding: utf-8 -*-
"""Demo 05 — Quantitative retrieval evaluation on the bundled QA set.

Evaluates retrieval quality of the RAG subsystem on
``demo/rag/eval_questions.json`` across chunk sizes and
retrieval modes. Metrics per configuration:

  * Hit@1   — the correct chunk ranks first
  * Hit@3   — the correct chunk appears in the top 3
  * MRR     — mean reciprocal rank of the first correct chunk
  * KW@3    — the expected keyword appears in the top 3 chunk texts
  * avg_ms  — average search latency

A hit is "correct" when its source file matches ``expect_doc`` and its text
contains one of ``expect_keywords``.

Usage::

    python demo/rag/05_rag_eval_demo.py [--hash]
"""

from __future__ import annotations

import argparse
import json
import sys
import time

from _common import ROOT, SAMPLE_DOCS, banner, local_rag_config, short, step

from hub_rag import RagIndex

CONFIGS = [
    {"slug": "c300_hybrid", "label": "chunk=300 · hybrid α=0.65", "chunk_size": 300, "overlap": 45, "hybrid": True, "alpha": 0.65},
    {"slug": "c800_hybrid", "label": "chunk=800 · hybrid α=0.65", "chunk_size": 800, "overlap": 120, "hybrid": True, "alpha": 0.65},
    {"slug": "c800_bm25", "label": "chunk=800 · BM25 only", "chunk_size": 800, "overlap": 120, "hybrid": False, "alpha": 0.0},
    {"slug": "c800_dense", "label": "chunk=800 · dense α=1.0", "chunk_size": 800, "overlap": 120, "hybrid": True, "alpha": 1.0},
]


def is_relevant(hit: dict, question: dict) -> bool:
    expect_doc = str(question.get("expect_doc") or "")
    keywords = [str(k) for k in (question.get("expect_keywords") or [])]
    if expect_doc and expect_doc not in str(hit.get("source") or ""):
        return False
    if keywords:
        text = f"{hit.get('title') or ''} {hit.get('text') or ''}"
        return any(keyword in text for keyword in keywords)
    return True


def evaluate(index: RagIndex, questions: list, config: dict, top_k: int = 3) -> dict:
    hit1 = hit3 = kw3 = 0
    mrr = 0.0
    latencies = []
    details = []
    for question in questions:
        result = index.search(
            question["question"],
            top_k=top_k,
            hybrid=config["hybrid"],
            alpha=config["alpha"],
        )
        hits = result.get("hits") or []
        latencies.append(float(result.get("elapsed_ms") or 0.0))
        rank = None
        for position, hit in enumerate(hits, start=1):
            if is_relevant(hit, question):
                rank = position
                break
        keyword_hit = any(
            any(str(keyword) in str(hit.get("text") or "") for keyword in question.get("expect_keywords") or [])
            for hit in hits
        ) if question.get("expect_keywords") else bool(hits)
        if rank == 1:
            hit1 += 1
        if rank is not None:
            hit3 += 1
            mrr += 1.0 / rank
        if keyword_hit:
            kw3 += 1
        details.append({
            "question": question["question"],
            "expect_doc": question.get("expect_doc", ""),
            "rank": rank,
            "keyword_hit": bool(keyword_hit),
            "top_source": hits[0].get("source") if hits else "",
            "top_title": hits[0].get("title") if hits else "",
            "top_score": hits[0].get("score") if hits else None,
        })
    total = max(1, len(questions))
    return {
        "config": config["slug"],
        "label": config["label"],
        "chunks": index.stats()["chunks"],
        "hit@1": round(hit1 / total, 3),
        "hit@3": round(hit3 / total, 3),
        "mrr": round(mrr / total, 3),
        "kw@3": round(kw3 / total, 3),
        "avg_ms": round(sum(latencies) / total, 2),
        "details": details,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="RAG 检索效果评测 demo")
    parser.add_argument("--hash", action="store_true", help="强制使用内置哈希向量")
    parser.add_argument("--top-k", type=int, default=3)
    args = parser.parse_args()

    banner("Demo 05 · RAG 检索评测（Recall / MRR / 关键词命中）")
    questions = json.loads((ROOT / "demo" / "rag" / "eval_questions.json").read_text(encoding="utf-8"))
    doc_count = len([p for p in SAMPLE_DOCS.iterdir() if p.is_file()])
    print(f"评测问题数: {len(questions)}   文档数: {doc_count}   评测: demo/rag/eval_questions.json")

    eval_root = ROOT / ".z_agenthub" / "demo-rag-eval"
    reports = []
    for config in CONFIGS:
        step(f"构建索引并评测：{config['label']}")
        cfg = local_rag_config(hash_only=args.hash)
        cfg.store_dir = str(eval_root / config["slug"])
        cfg.chunk_size = config["chunk_size"]
        cfg.chunk_overlap = config["overlap"]
        index = RagIndex(cfg)
        index.reset()
        started = time.time()
        ingest = index.ingest_path(SAMPLE_DOCS)
        print(
            f"  入库 {ingest['ingested']} 篇 / {index.stats()['chunks']} 块，"
            f"embedding={index.stats()['embedding_model']}，耗时 {time.time() - started:.2f}s"
        )
        report = evaluate(index, questions, config, top_k=args.top_k)
        reports.append(report)
        print(
            f"  Hit@1={report['hit@1']:.3f}  Hit@3={report['hit@3']:.3f}  "
            f"MRR={report['mrr']:.3f}  KW@3={report['kw@3']:.3f}  avg={report['avg_ms']}ms"
        )

    step("评测汇总")
    header = f"{'配置':<26}{'块数':>5}{'Hit@1':>8}{'Hit@3':>8}{'MRR':>8}{'KW@3':>8}{'avg_ms':>9}"
    print(header)
    print("-" * len(header))
    for report in reports:
        print(
            f"{report['label']:<26}{report['chunks']:>5}{report['hit@1']:>8.3f}{report['hit@3']:>8.3f}"
            f"{report['mrr']:>8.3f}{report['kw@3']:>8.3f}{report['avg_ms']:>9.2f}"
        )

    best = max(reports, key=lambda item: (item["mrr"], item["hit@1"], item["kw@3"]))
    step(f"最佳配置逐题明细：{best['label']}")
    for number, item in enumerate(best["details"], start=1):
        flag = "✓" if item["rank"] else "✗"
        print(
            f"  {number}. {flag} rank={item['rank']}  top=《{short(item['top_title'], 28)}》 "
            f"score={item['top_score']}  q={short(item['question'], 44)}"
        )

    eval_root.mkdir(parents=True, exist_ok=True)
    out_file = eval_root / "result.json"
    out_file.write_text(json.dumps(reports, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n评测结果已写入 {out_file.relative_to(ROOT)}")
    print("下一步：python demo/rag/06_mcp_rag_tool_demo.py（通过 MCP 调用 RAG 工具）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())