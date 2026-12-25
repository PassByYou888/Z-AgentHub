# -*- coding: utf-8 -*-
"""Demo 03 — Query rewriting: rule-based vs local-LLM based multi-recall.

Shows the two rewrite modes of the search engine:

* ``rule`` — deterministic variants built from keyword splitting / intent hints
  (``filetype:`` / ``文档`` / ``下载``), works with zero model dependency.
* ``ai``   — calls the local OpenAI-compatible model (``search.llm`` in
  ``z_agenthub.json``) and asks for complementary phrasings: synonyms, neutral
  wording, bilingual translations and keyword splits, so a query that a single
  engine refuses or misses can still be recalled through several detours.

Usage::

    python demo/search/03_query_rewrite.py [--query ...] [--no-ai]
"""

from __future__ import annotations

import argparse
import sys

from _common import banner, local_search_engine, short, step


def show(payload: dict) -> None:
    print(
        f"mode={payload.get('mode')}  variants={len(payload.get('variants') or [])}  "
        f"elapsed={payload.get('elapsed_ms', '-')}ms"
    )
    if payload.get("llm_error"):
        print(f"  [llm_error] {short(payload['llm_error'], 120)}")
    for item in payload.get("variants") or []:
        print(f"  [{item['strategy']:<9}] {item['query']}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Z-AgentHub AI 查询改写 demo（规则 vs 本地 LLM）")
    parser.add_argument("--query", default="哪里能找到免费的 Python 编程书 电子版 PDF 下载")
    parser.add_argument("--intent", default="file", choices=["info", "doc", "file", "other"])
    parser.add_argument("--max-variants", type=int, default=5)
    parser.add_argument("--no-ai", action="store_true", help="跳过本地 LLM，只跑规则改写")
    args = parser.parse_args()

    banner("Demo 03 · 查询改写：规则改写 vs 本地 LLM 多路召回")
    print(f"原始需求：{args.query}\n意图标注：{args.intent}")

    step("1. 规则改写（离线、确定性）")
    engine = local_search_engine()
    show(engine.rewrite_queries(args.query, mode="rule", max_variants=args.max_variants, intent=args.intent))

    step("2. 本地 LLM 改写（同义 / 中性表述 / 中英互译 / 关键词拆分）")
    if args.no_ai:
        print("已加 --no-ai，跳过本地 LLM 改写。")
    else:
        # engine 已经按 z_agenthub.json 的 search.llm 配好本地模型客户端
        if engine.chat_fn is None:
            print("search.llm 未配置，无法调用本地模型；可用规则改写结果继续。")
        else:
            ai = engine.rewrite_queries(args.query, mode="ai", max_variants=args.max_variants, intent=args.intent)
            show(ai)

    step("3. 说明")
    print(
        "规则改写给的是稳定的关键词变体；LLM 改写会把“不好直接搜”的诉求换成多种互补表达"
        "（例如换同义词、去掉敏感措辞用中性词、中英互译），随后交给多个引擎并行召回，"
        "再由 AI 搜索对抓取到的正文统一排序并给出带引用的回答。"
    )
    print("\n下一步：python demo/search/04_fetch_chunk_rank.py 看网页抓取、分块与 BM25 排序。")
    return 0


if __name__ == "__main__":
    sys.exit(main())