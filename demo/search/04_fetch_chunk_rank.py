# -*- coding: utf-8 -*-
"""Demo 04 — Fetch, clean, chunk and BM25-rank real web pages.

Shows the crawling half of AI Search without calling any model:

1. ``fetch_page`` on real documentation pages (stdlib HTML text extractor);
2. ``extract_page`` metadata (title / description / chars / content type);
3. ``crawl`` → ``chunk_text`` → ``rank_chunks`` (BM25, CJK bigram + English words).

Usage::

    python demo/search/04_fetch_chunk_rank.py
"""

from __future__ import annotations

import sys

from _common import banner, local_search_engine, short, step

URLS = [
    "https://docs.python.org/3/library/asyncio-eventloop.html",
    "https://docs.python.org/3/library/threading.html",
]
QUERY = "event loop run_until_complete 协程 调度"


def main() -> int:
    banner("Demo 04 · 网页抓取 → 正文提取 → 分块 → BM25 排序")
    engine = local_search_engine()

    step("1. fetch_page：抓取两个 Python 官方文档页面并提取正文")
    for url in URLS:
        try:
            page = engine.fetch_page(url, max_chars=800)
        except Exception as exc:
            print(f"  [跳过] {url} → {short(exc, 90)}")
            continue
        print(
            f"  OK  status={page['status']}  chars={page['chars']}  content_type={page['content_type']}  "
            f"elapsed={page['elapsed_ms']}ms\n      《{short(page['title'], 70)}》\n      {short(page['text'], 150)}"
        )

    step(f"2. crawl + chunk_text + rank_chunks：问题 = {QUERY!r}")
    result = engine.crawl(URLS, QUERY, top_k=5)
    print(
        f"pages_fetched={result['pages_fetched']}  pages_failed={result['pages_failed']}  "
        f"chunks={result['chunk_count']}  hits={len(result['hits'])}  elapsed={result['elapsed_ms']}ms"
    )
    for hit in result["hits"]:
        print(f"\n  #{hit['rank']} score={hit['score']}  《{short(hit.get('title'), 60)}》")
        print(f"      {hit.get('url')}")
        print(f"      {short(hit.get('text'), 170)}")

    step("3. 排序是怎么算的")
    print(
        "  · 文本被按段落切成带重叠的块（chunk_size / chunk_overlap 可配）；\n"
        "  · 中文按 bigram、英文按词切分后做 BM25，score 以本次最高分归一化到 0~1；\n"
        "  · 如果配置了 embedding 后端（search.embed），还会叠加余弦相似度并按 embed.weight 融合。\n"
        "  · 打分只在本地做，不依赖任何搜索平台的排名。"
    )
    print("\n下一步：python demo/search/05_ai_search_answer.py 体验完整 AI 搜索并生成带引用回答。")
    return 0


if __name__ == "__main__":
    sys.exit(main())