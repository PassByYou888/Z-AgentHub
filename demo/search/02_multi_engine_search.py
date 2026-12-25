# -*- coding: utf-8 -*-
"""Demo 02 — Live multi-engine aggregation search (Bing / 360 / Quark / Baidu).

Runs one real query against several search plugins in parallel, then shows how
results are de-duplicated by normalized URL and fused with RRF (Reciprocal Rank
Fusion).  Baidu is included on purpose: without a cookie it usually hits the
"百度安全验证" wall and is reported under ``errors`` while other engines still
return results.

Usage::

    python demo/search/02_multi_engine_search.py [--query "python 教程"] [--limit 5]
"""

from __future__ import annotations

import argparse
import sys

from _common import banner, local_search_engine, short, step


def main() -> int:
    parser = argparse.ArgumentParser(description="Z-AgentHub 多引擎聚合搜索 demo")
    parser.add_argument("--query", default="python 教程")
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--engines", default="bing,so360,quark,baidu")
    args = parser.parse_args()

    banner("Demo 02 · 多引擎实时聚合搜索（去重 + RRF 融合）")
    engine = local_search_engine()
    engines = [e.strip() for e in args.engines.split(",") if e.strip()]

    step(f"1. 并发请求 {len(engines)} 个引擎：{', '.join(engines)}")
    result = engine.search(args.query, engines=engines, limit=args.limit)
    per_engine = result.get("results_by_engine") or {}
    raw_total = sum(int(v) for v in per_engine.values())
    print(
        f"query={result['query']!r}  ok={result['ok']}  elapsed={result['elapsed_ms']}ms  "
        f"engines_ok={result['engines_ok']}"
    )
    for name, count in per_engine.items():
        print(f"  engine {name:<8} raw_results={count}")
    if result.get("errors"):
        print("  引擎错误（不影响其他引擎）：")
        for name, message in result["errors"].items():
            print(f"    - {name}: {short(message, 110)}")

    step(f"2. 原始 {raw_total} 条 → URL 归一化去重 + RRF 融合后 {result['count']} 条")
    for item in result["results"]:
        tag = ",".join(item.get("engines") or []) or item.get("engine") or "-"
        print(f"\n[{item['rank']}] 《{short(item.get('title'), 60)}》  score={item['score']}  engines={tag}")
        print(f"    {item['url']}")
        if item.get("snippet"):
            print(f"    {short(item['snippet'], 140)}")

    step("3. 结论")
    print(
        f"这次查询有 {len(result['engines_ok'])} 个引擎成功返回；同一个 URL 被多个引擎同时命中时只保留一条，"
        "并把命中的引擎记在 engines 字段里，score 由各引擎排名倒数相加（RRF, k=60）得到。"
    )
    print("\n下一步：python demo/search/03_query_rewrite.py 看 AI 如何“绕着弯子”改写检索式。")
    return 0


if __name__ == "__main__":
    sys.exit(main())