# -*- coding: utf-8 -*-
"""Demo 06 — Site-scoped deep search: ``site:`` operator + sitemap + on-site crawl.

``engine.site_search(site, query)`` collects candidate URLs of one website from
three independent sources and then crawls them:

1. ``site:<domain> <query>`` through the regular engines (Bing / 360 / Quark);
2. ``sitemap.xml`` (plus any extra sitemaps advertised in ``robots.txt``);
3. the homepage and same-domain links (URLs/anchors matching query terms rank first).

Candidate URLs are capped by ``max_pages`` and then go through the same
fetch → chunk → rank → cited answer pipeline as AI Search.

Usage::

    python demo/search/06_site_deep_search.py [--site URL] [--query "..."] [--max-pages 6]
"""

from __future__ import annotations

import argparse
import sys

from _common import banner, local_search_engine, short, step


def main() -> int:
    parser = argparse.ArgumentParser(description="Z-AgentHub 指定站点深搜 demo")
    parser.add_argument("--site", default="https://docs.python.org/3/library/")
    parser.add_argument("--query", default="asyncio event loop")
    parser.add_argument("--max-pages", type=int, default=6)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--no-answer", action="store_true")
    args = parser.parse_args()

    banner("Demo 06 · 站点深搜：site: 检索 + sitemap + 站内链接爬取")
    engine = local_search_engine()
    print(f"站点：{args.site}\n问题：{args.query}\n")

    result = engine.site_search(args.site, args.query, max_pages=args.max_pages, top_k=args.top_k,
                                answer=False if args.no_answer else None)

    step("1. 候选 URL 发现（三路合并去重）")
    sources = result.get("candidate_sources") or {}
    print(
        f"candidate_count={result['candidate_count']}  engine={sources.get('engine', 0)}  "
        f"sitemap={sources.get('sitemap', 0)}  links={sources.get('links', 0)}"
    )
    print(f"pages_requested={result['pages_requested']}  pages_fetched={result['pages_fetched']}  pages_failed={result['pages_failed']}")
    for key, value in (result.get("errors") or {}).items():
        print(f"  [error] {key}: {short(value, 110)}")

    step(f"2. 抓取 {result['pages_requested']} 页并排序（{result['chunk_count']} 个文本块 → {len(result['hits'])} 条命中）")
    for hit in result["hits"]:
        print(f"\n  #{hit.get('id', hit.get('rank'))} score={hit.get('score')}  《{short(hit.get('title'), 56)}》")
        print(f"      {hit.get('url')}")
        print(f"      {short(hit.get('text'), 160)}")

    step("3. 基于站内资料的回答")
    if args.no_answer:
        print("  （已用 --no-answer 跳过）")
    elif result.get("answer_error"):
        print(f"  [answer_error] {result['answer_error']}")
    else:
        print(result.get("answer") or "（模型没有返回内容）")
    for item in result.get("citations") or []:
        print(f"  [{item['id']}] 《{short(item.get('title'), 50)}》  {item.get('url')}")

    print(f"\nsession_id={result['session_id']}  elapsed={result['elapsed_ms']}ms")
    print("\n下一步：python demo/search/07_magnet_search.py 体验磁力类插件搜索。")
    return 0


if __name__ == "__main__":
    sys.exit(main())