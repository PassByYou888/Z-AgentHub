# -*- coding: utf-8 -*-
"""Demo 07 — Magnet / torrent search plugins.

Two built-in magnet plugins are exercised:

* ``limetorrents`` — parses the LimeTorrents result table (title / size / seeds /
  leeches), then opens each detail page to pull the real ``magnet:?xt=urn:btih:``
  link and infohash;
* ``magnet_meta``  — scans a list of mirror sites configured in
  ``search.magnet_mirrors`` for raw magnet links in their result pages.

Selecting them is done with ``kinds=["magnet"]`` (or ``engines=[...]``), so the
same AI Search pipeline (dedupe → RRF → JSON) handles magnet results too.

Usage::

    python demo/search/07_magnet_search.py [--query "ubuntu iso"] [--limit 5]
"""

from __future__ import annotations

import argparse
import sys

from _common import banner, local_search_engine, short, step


def main() -> int:
    parser = argparse.ArgumentParser(description="Z-AgentHub 磁力搜索插件 demo")
    parser.add_argument("--query", default="ubuntu iso")
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--engines", default="limetorrents",
                        help="逗号分隔：limetorrents（默认，实测可用）或 limetorrents,magnet_meta")
    args = parser.parse_args()
    engines = [e.strip() for e in args.engines.split(",") if e.strip()]

    banner("Demo 07 · 磁力搜索插件（limetorrents + magnet_meta）")
    engine = local_search_engine()

    step(f"1. kinds=['magnet'] 聚合搜索：{args.query!r}（engines={','.join(engines)}）")
    result = engine.search(args.query, engines=engines, kinds=["magnet"], limit=args.limit)
    print(
        f"engines_requested={result.get('engines_requested')}  engines_ok={result['engines_ok']}  "
        f"count={result['count']}  elapsed={result['elapsed_ms']}ms"
    )
    for name, message in (result.get("errors") or {}).items():
        print(f"  [error] {name}: {short(message, 110)}")

    step("2. 结果（magnet 链接 / infohash / 文件大小 / 做种数）")
    for item in result["results"]:
        print(f"\n[{item['rank']}] 《{short(item.get('title'), 64)}》  score={item['score']}")
        print(f"    infohash : {item.get('infohash') or '-'}")
        print(f"    size     : {item.get('size') or '-'}   seeds: {item.get('seeds', '-')}   leeches: {item.get('leechers', '-')}")
        magnet = str(item.get("magnet") or "")
        print(f"    magnet   : {short(magnet, 120)}")
        if item.get("url"):
            print(f"    page     : {item.get('url')}")

    step("3. 镜像可配置")
    print(
        "  limetorrents 是当前网络实测可用的磁力插件（结果表 + 详情页提取 magnet/infohash）；\n"
        "  magnet_meta 是通用镜像扫描器，镜像列表来自 search.magnet_mirrors，本机网络下默认的\n"
        "  bt4g / btdig / solidtorrents 均超时，所以默认不启用（可加 --engines limetorrents,magnet_meta 观察降级）。\n"
        "  某个插件报错只影响它自己，其余插件结果照常返回。"
    )
    print("\n下一步：python demo/search/08_hub_search_api_demo.py 体验 Hub / Relay 的 HTTP 搜索接口。")
    return 0


if __name__ == "__main__":
    sys.exit(main())