#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Command line interface for the Z-AgentHub AI Search subsystem.

Examples (run from the repository root)::

    python src/search_cli.py --config z_agenthub.json status
    python src/search_cli.py --config z_agenthub.json plugins
    python src/search_cli.py --config z_agenthub.json rewrite "Python GIL 是什么" --mode ai
    python src/search_cli.py --config z_agenthub.json search "python 教程" --engines bing,so360,quark --limit 5
    python src/search_cli.py --config z_agenthub.json search "ubuntu iso" --kinds magnet --limit 5
    python src/search_cli.py --config z_agenthub.json fetch https://docs.python.org/3/library/asyncio.html
    python src/search_cli.py --config z_agenthub.json ai "Python 的 GIL 是什么" --fetch-top 3 --top-k 6
    python src/search_cli.py --config z_agenthub.json site https://docs.python.org "asyncio event loop" --max-pages 8
    python src/search_cli.py --config z_agenthub.json feedback "python 教程" --intent doc --rating 5 --comment "想要官方文档"
    python src/search_cli.py --config z_agenthub.json feedback-stats
    python src/search_cli.py --config z_agenthub.json history --limit 10
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from hub_config import HubConfig  # noqa: E402
from hub_search import (  # noqa: E402
    SearchEngine,
    SearchError,
    SearchRequestError,
    search_engine_from_hub_config,
)


def _load_engine(config_path: str) -> SearchEngine:
    config = HubConfig.load(config_path)
    engine = search_engine_from_hub_config(config)
    if engine is None:
        raise SearchError("搜索子系统未启用：请在配置文件中设置 search.enabled=true")
    return engine


def _print_json(payload: Any) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _split_list(value: str) -> Optional[List[str]]:
    items = [item.strip() for item in str(value or "").replace("，", ",").split(",") if item.strip()]
    return items or None


def _print_results(payload: Dict[str, Any], *, show_snippet: bool = True) -> None:
    print(f"query: {payload.get('query')}")
    print(
        "ok: {ok}  engines_ok: {ok_engines}  count: {count}  elapsed: {ms} ms".format(
            ok=payload.get("ok"),
            ok_engines=",".join(payload.get("engines_ok") or []) or "-",
            count=payload.get("count"),
            ms=payload.get("elapsed_ms"),
        )
    )
    for engine, error in sorted((payload.get("errors") or {}).items()):
        print(f"  [error] {engine}: {error}")
    for item in payload.get("results") or []:
        print(f"\n[{item.get('rank')}] 《{item.get('title') or item.get('url')}》  score={item.get('score')}")
        print(f"    {item.get('url')}")
        engines = ",".join(item.get("engines") or []) or item.get("engine") or "-"
        print(f"    engines: {engines}  kind: {item.get('kind') or 'web'}")
        if item.get("infohash"):
            print(f"    infohash: {item['infohash']}  size: {item.get('size') or '-'}  seeds: {item.get('seeds', '-')}")
        if item.get("magnet"):
            print(f"    magnet: {item['magnet']}")
        if show_snippet and item.get("snippet"):
            text = str(item["snippet"]).replace("\n", " ")
            print("    " + (text[:240] + ("…" if len(text) > 240 else "")))


def _print_answer(payload: Dict[str, Any]) -> None:
    print(f"mode: {payload.get('mode')}  session: {payload.get('session_id')}  elapsed: {payload.get('elapsed_ms')} ms")
    if payload.get("site"):
        sources = payload.get("candidate_sources") or {}
        print(
            f"site: {payload['site']}  candidates: {payload.get('candidate_count')} "
            f"(engine={sources.get('engine', 0)} sitemap={sources.get('sitemap', 0)} links={sources.get('links', 0)})"
        )
    print(
        f"engines_ok: {','.join(payload.get('engines_ok') or []) or '-'}  "
        f"pages_fetched: {payload.get('pages_fetched')}  hits: {len(payload.get('hits') or [])}"
    )
    for engine, error in sorted((payload.get("errors") or {}).items()):
        print(f"  [error] {engine}: {error}")
    if payload.get("answer_error"):
        print(f"  [answer_error] {payload['answer_error']}")
    print("\n----- answer -----\n")
    print(payload.get("answer") or "（没有生成回答）")
    citations = payload.get("citations") or []
    if citations:
        print("\n引用：")
        for item in citations:
            print(f"  [{item.get('id')}] 《{item.get('title') or item.get('url')}》  {item.get('url')}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="search_cli",
        description="Z-AgentHub AI 搜索子系统命令行（聚合搜索 / 查询改写 / 爬取 / AI 搜索 / 站点深搜 / 反馈）",
    )
    parser.add_argument("--config", default=str(ROOT / "z_agenthub.json"), help="Hub 配置文件路径")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    sub = parser.add_subparsers(dest="command", required=True)

    p_status = sub.add_parser("status", help="查看搜索子系统状态与插件")
    p_status.add_argument("--no-probe", action="store_true", help="不探测 LLM 后端")

    sub.add_parser("plugins", help="列出全部搜索插件")

    p_rewrite = sub.add_parser("rewrite", help="查看查询改写结果")
    p_rewrite.add_argument("query")
    p_rewrite.add_argument("--mode", default="rule", choices=["rule", "ai", "off"])
    p_rewrite.add_argument("--max-variants", type=int, default=None)
    p_rewrite.add_argument("--intent", default="")

    p_search = sub.add_parser("search", help="多引擎聚合搜索（不抓取网页）")
    p_search.add_argument("query")
    p_search.add_argument("--engines", default="", help="逗号分隔插件名，留空用默认引擎")
    p_search.add_argument("--kinds", default="", help="web,api,magnet 过滤")
    p_search.add_argument("--limit", type=int, default=None)
    p_search.add_argument("--rewrite", default="off", choices=["off", "rule", "ai"])
    p_search.add_argument("--intent", default="")

    p_fetch = sub.add_parser("fetch", help="抓取单个网页并提取正文")
    p_fetch.add_argument("url")
    p_fetch.add_argument("--max-chars", type=int, default=None)

    p_ai = sub.add_parser("ai", help="AI 搜索：多路召回 → 抓取 → 排序 → 带引用回答")
    p_ai.add_argument("query")
    p_ai.add_argument("--engines", default="")
    p_ai.add_argument("--kinds", default="")
    p_ai.add_argument("--rewrite", default="ai", choices=["off", "rule", "ai"])
    p_ai.add_argument("--limit", type=int, default=None)
    p_ai.add_argument("--fetch-top", type=int, default=None)
    p_ai.add_argument("--top-k", type=int, default=8)
    p_ai.add_argument("--site", default="", help="指定站点时改走 site 深搜")
    p_ai.add_argument("--no-answer", action="store_true", help="只返回排序后的资料片段，不调用 LLM")
    p_ai.add_argument("--intent", default="")
    p_ai.add_argument("--include-pages", action="store_true")

    p_site = sub.add_parser("site", help="指定站点深搜：site: 检索 + sitemap + 站内链接爬取")
    p_site.add_argument("site")
    p_site.add_argument("query", nargs="?", default="")
    p_site.add_argument("--engines", default="")
    p_site.add_argument("--max-pages", type=int, default=None)
    p_site.add_argument("--depth", type=int, default=1)
    p_site.add_argument("--top-k", type=int, default=8)
    p_site.add_argument("--no-answer", action="store_true")
    p_site.add_argument("--include-pages", action="store_true")

    p_feedback = sub.add_parser("feedback", help="提交用户反馈（想找的是信息/文档/文件）")
    p_feedback.add_argument("query", nargs="?", default="")
    p_feedback.add_argument("--intent", default="info", choices=["info", "doc", "file", "other"])
    p_feedback.add_argument("--rating", type=int, default=0)
    p_feedback.add_argument("--comment", default="")
    p_feedback.add_argument("--engine", default="")
    p_feedback.add_argument("--url", default="")

    sub.add_parser("feedback-stats", help="查看反馈统计")

    p_history = sub.add_parser("history", help="查看最近搜索会话")
    p_history.add_argument("--limit", type=int, default=20)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    as_json = bool(args.json)
    try:
        engine = _load_engine(args.config)

        if args.command == "status":
            payload = engine.status(probe=not args.no_probe)
            if as_json:
                _print_json(payload)
            else:
                cfg = payload["config"]
                print(f"store_dir: {cfg.get('store_dir')}")
                print(
                    f"plugins: {payload['enabled_plugin_count']}/{payload['plugin_count']} enabled  "
                    f"default_engines: {','.join(cfg.get('default_engines') or [])}"
                )
                print(f"stats: sessions={payload['stats']['sessions']} feedback={payload['stats']['feedback']}")
                probe = payload.get("llm_probe") or {}
                print(f"llm: configured={probe.get('configured')} model={probe.get('model') or '-'} ok={probe.get('ok')} {probe.get('error', '')}")
            return 0

        if args.command == "plugins":
            plugins = engine.list_plugins()
            if as_json:
                _print_json({"count": len(plugins), "plugins": plugins})
            else:
                print(f"plugins: {len(plugins)}")
                for item in plugins:
                    flags = f"{'*' if item.get('enabled') else '-'} {'default' if item.get('default') else ''}".strip()
                    print(f"  {item['name']:<14} kind={item.get('kind'):<6} {flags:<12} {item.get('title') or ''}")
            return 0

        if args.command == "rewrite":
            payload = engine.rewrite_queries(
                args.query, mode=args.mode, max_variants=args.max_variants, intent=args.intent
            )
            if as_json:
                _print_json(payload)
            else:
                print(f"query: {payload.get('query')}  mode: {payload.get('mode')}")
                if payload.get("llm_error"):
                    print(f"  [llm_error] {payload['llm_error']}")
                for item in payload.get("variants") or []:
                    print(f"  [{item.get('strategy')}] {item.get('query')}")
            return 0

        if args.command == "search":
            payload = engine.search(
                args.query,
                engines=_split_list(args.engines),
                kinds=_split_list(args.kinds),
                limit=args.limit,
                rewrite=args.rewrite,
                intent=args.intent,
            )
            if as_json:
                _print_json(payload)
            else:
                _print_results(payload)
            return 0

        if args.command == "fetch":
            payload = engine.fetch_page(args.url, max_chars=args.max_chars)
            if as_json:
                _print_json(payload)
            else:
                print(f"url: {payload.get('url')}  ok: {payload.get('ok')}  status: {payload.get('status')}  chars: {payload.get('chars')}")
                print(f"title: {payload.get('title')}")
                print("\n" + str(payload.get("text") or "")[:2000])
            return 0

        if args.command == "ai":
            payload = engine.ai_search(
                args.query,
                engines=_split_list(args.engines),
                kinds=_split_list(args.kinds),
                rewrite=args.rewrite,
                limit=args.limit,
                fetch_top=args.fetch_top,
                top_k=args.top_k,
                site=args.site,
                answer=False if args.no_answer else None,
                intent=args.intent,
                include_pages=args.include_pages,
            )
            if as_json:
                _print_json(payload)
            else:
                _print_answer(payload)
            return 0

        if args.command == "site":
            payload = engine.site_search(
                args.site,
                args.query,
                engines=_split_list(args.engines),
                max_pages=args.max_pages,
                depth=args.depth,
                top_k=args.top_k,
                answer=False if args.no_answer else None,
                include_pages=args.include_pages,
            )
            if as_json:
                _print_json(payload)
            else:
                _print_answer(payload)
            return 0

        if args.command == "feedback":
            payload = engine.feedback(
                args.query,
                intent=args.intent,
                rating=args.rating,
                comment=args.comment,
                result_url=args.url,
                engine=args.engine,
            )
            if as_json:
                _print_json(payload)
            else:
                print(f"feedback recorded: count={payload['count']}  intent={payload['record']['intent']}  rating={payload['record']['rating']}")
            return 0

        if args.command == "feedback-stats":
            payload = engine.feedback_stats()
            if as_json:
                _print_json(payload)
            else:
                print(
                    f"total: {payload['total']}  by_intent: {payload['by_intent']}  "
                    f"by_rating: {payload['by_rating']}  by_engine: {payload['by_engine']}"
                )
            return 0

        if args.command == "history":
            payload = engine.history(limit=args.limit)
            if as_json:
                _print_json(payload)
            else:
                print(f"sessions: {payload['total']}")
                for item in payload.get("sessions") or []:
                    label = item.get("query") or item.get("site")
                    print(f"  [{item.get('mode')}] {item.get('ts')}  {label}  results={item.get('result_count')}")
            return 0

    except SearchRequestError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
    except SearchError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())