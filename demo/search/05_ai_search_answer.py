# -*- coding: utf-8 -*-
"""Demo 05 — Full AI Search pipeline: rewrite → multi-engine → crawl → rerank → cited answer.

One call to ``engine.ai_search`` does everything:

1. AI query rewriting (``rewrite="ai"``, local LLM; falls back to rule variants);
2. parallel multi-engine recall (Bing / 360 / Quark by default) + RRF fusion;
3. crawl the top ``fetch_top`` pages and extract readable text;
4. chunk + BM25 rank, optionally blended with local embedding cosine similarity;
5. build a numbered context and ask the local model for a Chinese answer with
   ``[1] [2]`` citations that point back to real URLs.

Usage::

    python demo/search/05_ai_search_answer.py [--rewrite ai|rule|off] [--fetch-top 3] [--no-answer]
"""

from __future__ import annotations

import argparse
import sys

from _common import banner, local_search_engine, short, step


def main() -> int:
    parser = argparse.ArgumentParser(description="Z-AgentHub AI 搜索（多路召回 + 抓取 + 排序 + 带引用回答）demo")
    parser.add_argument("--query", default="Python 的 GIL 是什么，为什么它影响多线程性能")
    parser.add_argument("--engines", default="bing,so360,quark")
    parser.add_argument("--rewrite", default="ai", choices=["ai", "rule", "off"])
    parser.add_argument("--fetch-top", type=int, default=3)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--no-answer", action="store_true", help="不调用 LLM 生成回答，只看资料排序")
    args = parser.parse_args()

    banner("Demo 05 · AI 搜索全链路：改写 → 多引擎 → 抓取 → 排序 → 带引用回答")
    engine = local_search_engine()
    engines = [e.strip() for e in args.engines.split(",") if e.strip()]
    print(f"问题：{args.query}\n引擎：{', '.join(engines)}  改写模式：{args.rewrite}\n")

    result = engine.ai_search(
        args.query,
        engines=engines,
        rewrite=args.rewrite,
        fetch_top=args.fetch_top,
        top_k=args.top_k,
        answer=False if args.no_answer else None,
    )

    step("1. 查询改写（多路召回检索式）")
    for item in result.get("variant_details") or result.get("variants") or []:
        if isinstance(item, dict):
            print(f"  [{item.get('strategy', ''):<9}] {item.get('query')}")
        else:
            print(f"  {item}")

    step("2. 多引擎召回 + 融合")
    print(
        f"engines_ok={result['engines_ok']}  result_count={result['result_count']}  "
        f"errors={list((result.get('errors') or {}).keys())}"
    )

    step("3. 抓取与正文排序")
    print(
        f"pages_fetched={result['pages_fetched']}  pages_failed={result['pages_failed']}  hits={len(result['hits'])}"
    )
    for hit in result["hits"]:
        dense = f"  dense={hit['dense_score']}" if "dense_score" in hit else ""
        print(f"\n  #{hit.get('id', hit.get('rank'))} score={hit.get('score')}{dense}  《{short(hit.get('title'), 56)}》")
        print(f"      {hit.get('url')}")
        print(f"      {short(hit.get('text'), 160)}")

    step("4. 带引用回答" if not args.no_answer else "4. 回答生成（已用 --no-answer 跳过）")
    if args.no_answer:
        print("  （跳过）")
    elif result.get("answer_error"):
        print(f"  [answer_error] {result['answer_error']}")
    else:
        print(result.get("answer") or "（模型没有返回内容）")

    citations = result.get("citations") or []
    if citations:
        step("5. 引用来源（与回答里的 [编号] 一一对应）")
        for item in citations:
            print(f"  [{item['id']}] 《{short(item.get('title'), 50)}》  {item.get('url')}")

    print(
        f"\nsession_id={result['session_id']}  elapsed={result['elapsed_ms']}ms  "
        "（本次会话已写入 .z_agenthub/demo-search-store/sessions.jsonl，可用 search_cli history 回看）"
    )
    print("\n下一步：python demo/search/06_site_deep_search.py 体验指定站点深搜。")
    return 0


if __name__ == "__main__":
    sys.exit(main())