# -*- coding: utf-8 -*-
"""Demo 08 — Hub HTTP API + Relay gateway for AI Search (live service demo).

Talks to a running Z-AgentHub (default ``http://127.0.0.1:19200``) and Relay
(``http://127.0.0.1:19100``):

* ``GET  /api/search/status``      viewer
* ``GET  /api/search/plugins``     viewer
* ``POST /api/search/run``         viewer
* ``POST /api/search/ai``          operator —— viewer 会被 403 拒绝（顺带演示角色鉴权）
* ``POST /api/search/feedback``    viewer
* ``GET  /api/search/history``     viewer
* ``GET  /v1/search/status``       relay（无需令牌，仅本机回环）
* ``POST /v1/search``              relay，mode=raw/site/ai，统一 object=z_agenthub.search

Usage::

    python demo/search/08_hub_search_api_demo.py [--hub URL] [--relay URL]
"""

from __future__ import annotations

import argparse
import sys

from _common import DEFAULT_HUB_URL, DEFAULT_RELAY_URL, banner, http_json, local_token, short, step


def main() -> int:
    parser = argparse.ArgumentParser(description="Z-AgentHub AI 搜索 HTTP 接口 demo")
    parser.add_argument("--hub", default=DEFAULT_HUB_URL)
    parser.add_argument("--relay", default=DEFAULT_RELAY_URL)
    parser.add_argument("--query", default="Python GIL 是什么")
    args = parser.parse_args()

    viewer = local_token("viewer")
    operator = local_token("operator")
    if not viewer or not operator:
        raise SystemExit("z_agenthub.json 里没有找到明文 viewer / operator 令牌，无法演示 Hub API。")

    banner("Demo 08 · Hub API 与 Relay 网关的 AI 搜索接口")

    step("1. GET /api/search/status（viewer）")
    status, payload = http_json("GET", args.hub + "/api/search/status", token=viewer)
    probe = payload.get("llm_probe") or {}
    print(f"HTTP {status}  plugin_count={payload.get('plugin_count')}  llm_model={probe.get('model')}  llm_ok={probe.get('ok')}")

    step("2. GET /api/search/plugins（viewer）")
    status, payload = http_json("GET", args.hub + "/api/search/plugins", token=viewer)
    names = [p["name"] for p in payload.get("plugins") or []]
    print(f"HTTP {status}  plugins({len(names)})={', '.join(names)}")

    step("3. POST /api/search/run（viewer，多引擎聚合搜索）")
    status, payload = http_json("POST", args.hub + "/api/search/run", {
        "query": "python 教程", "engines": ["bing", "so360", "quark"], "limit": 4,
    }, token=viewer)
    print(f"HTTP {status}  ok={payload.get('ok')}  count={payload.get('count')}  engines_ok={payload.get('engines_ok')}  elapsed={payload.get('elapsed_ms')}ms")
    for item in (payload.get("results") or [])[:3]:
        print(f"  [{item['rank']}] 《{short(item.get('title'), 50)}》  {short(item.get('url'), 70)}")

    step("4. POST /api/search/ai（viewer 应被 403 拒绝，operator 才放行）")
    status, payload = http_json("POST", args.hub + "/api/search/ai", {"query": args.query}, token=viewer)
    print(f"  viewer   → HTTP {status}  error={payload.get('error') or short(payload.get('message'), 60)}")
    status, payload = http_json("POST", args.hub + "/api/search/ai", {
        "query": args.query, "rewrite": "rule", "fetch_top": 2, "top_k": 4,
    }, token=operator)
    print(
        f"  operator → HTTP {status}  ok={payload.get('ok')}  pages_fetched={payload.get('pages_fetched')}  "
        f"hits={len(payload.get('hits') or [])}  citations={len(payload.get('citations') or [])}  elapsed={payload.get('elapsed_ms')}ms"
    )
    print("  answer:", short(payload.get("answer"), 220))
    if payload.get("answer_error"):
        print("  [answer_error]", short(payload["answer_error"], 160))

    step("5. POST /api/search/feedback + GET /api/search/history（viewer）")
    status, payload = http_json("POST", args.hub + "/api/search/feedback", {
        "query": args.query, "intent": "info", "rating": 5, "comment": "demo: 回答带引用，很有用",
    }, token=viewer)
    print(f"  feedback → HTTP {status}  ok={payload.get('ok')}  total={payload.get('count')}")
    status, payload = http_json("GET", args.hub + "/api/search/history?limit=3", token=viewer)
    print(f"  history  → HTTP {status}  sessions={payload.get('total')}")
    for item in payload.get("sessions") or []:
        print(f"    [{item.get('mode')}] {short(item.get('query') or item.get('site'), 46)}  results={item.get('result_count')}")

    step("6. Relay 网关：GET /v1/search/status 与 POST /v1/search")
    status, payload = http_json("GET", args.relay + "/v1/search/status")
    print(f"  relay status → HTTP {status}  enabled={payload.get('enabled')}  plugins={payload.get('plugin_count')}  default_engines={payload.get('default_engines')}")
    status, payload = http_json("POST", args.relay + "/v1/search", {
        "query": "python 教程", "mode": "raw", "engines": ["bing", "so360"], "limit": 3,
    })
    print(f"  relay raw    → HTTP {status}  object={payload.get('object')}  ok={payload.get('ok')}  count={payload.get('count')}  elapsed={payload.get('elapsed_ms')}ms")

    print("\n全部接口演示完成：/api/search/* 面向 Hub 控制台与本地客户端，/v1/search 面向 Relay 网关统一出口。")
    return 0


if __name__ == "__main__":
    sys.exit(main())