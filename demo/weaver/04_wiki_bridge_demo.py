# -*- coding: utf-8 -*-
"""Weaver Demo 04 · 与 zWiki-LF 相辅相成：Wiki → RAG 同步、实时搜索、回写审核队列。

前提：zWiki-LF 服务已启动（默认 http://127.0.0.1:8790），并在 Hub 配置
rag.weaver.wiki_base_url 指向它。

用法：
    python -X utf8 demo/weaver/04_wiki_bridge_demo.py
    python -X utf8 demo/weaver/04_wiki_bridge_demo.py --query "退款流程是什么？"
    python -X utf8 demo/weaver/04_wiki_bridge_demo.py --submit-sample
"""

from __future__ import annotations

import argparse
import urllib.parse

from _common import SAMPLE_DOCS, WeaverClient, banner, step


def main() -> None:
    parser = argparse.ArgumentParser(description="Weaver Demo 04 Wiki 互联")
    parser.add_argument("--query", default="", help="向 RAG 提问的自定义问题")
    parser.add_argument("--search-wiki", default="Wiki", help="在 Wiki 中实时搜索的关键词")
    parser.add_argument("--full", action="store_true", help="全量重同步 Wiki 页面到 RAG")
    parser.add_argument("--submit-sample", action="store_true", help="上传一份样例并提交到 Wiki 审核队列")
    parser.add_argument("--search-only", action="store_true", help="只检索，不调用问答模型")
    args = parser.parse_args()

    client = WeaverClient()
    banner("Weaver Demo 04 · zWiki-LF 互联（Wiki ⇄ RAG）")

    step("1. 检查 Wiki 与 Weaver 状态")
    status = client.request("GET", "/api/weaver/status?probe=1", timeout=60)
    info = (status.get("weaver") or {}).get("wiki") or {}
    if not info.get("enabled"):
        raise SystemExit("尚未配置 rag.weaver.wiki_base_url，跳过本 Demo。")
    if not info.get("connected"):
        raise SystemExit(f"Wiki 服务未连接：{info.get('error') or info.get('base_url')}，请先启动 zWiki-LF。")
    stats = info.get("stats") or {}
    print(f"  Wiki 地址：{info.get('base_url')}")
    print(f"  Wiki 页面：{stats.get('pages', 0)} 页 · 修订 {stats.get('revisions', 0)} · 待审核 {stats.get('pending', 0)}")

    step("2. 同步 Wiki 页面到 RAG（增量：按内容哈希跳过未变更页面）")
    sync = client.request("POST", "/api/weaver/wiki/sync", {"full": args.full}, timeout=600)
    print(f"  共 {sync.get('total', 0)} 页：新入库 {sync.get('ingested', 0)}，未变化 {sync.get('unchanged', 0)}，失败 {sync.get('failed', 0)}")
    for item in (sync.get("documents") or [])[:8]:
        print(f"   - [{item.get('status')}] {item.get('title')}（wiki:{item.get('slug')} → {item.get('doc_id')}）")
    if sync.get("errors"):
        for err in sync["errors"][:5]:
            print(f"   ! {err.get('slug')}：{err.get('error')}")

    step(f"3. 在 Wiki 中实时搜索：{args.search_wiki}")
    found = client.request("GET", "/api/weaver/wiki/search?q=" + urllib.parse.quote(args.search_wiki) + "&limit=5", timeout=60)
    print(f"  命中 {found.get('count', 0)} 条")
    for item in (found.get("results") or [])[:5]:
        print(f"   - {item.get('title')}（slug={item.get('slug')}，更新于 {item.get('updated_at')}）")

    step("4. 用 RAG 回答来自 Wiki 知识的问题")
    question = args.query.strip()
    if not question:
        docs = sync.get("documents") or []
        if docs:
            question = f"请简要介绍 Wiki 页面《{docs[0].get('title')}》的主要内容与要点。"
        else:
            question = "Wiki 中有哪些内容？"
    print(f"  问题：{question}")
    if args.search_only:
        hits = client.search(question, top_k=4)
        for hit in hits.get("hits", []):
            snippet = " ".join(str(hit.get("text") or "").split())
            print(f"   - 《{hit.get('title')}》：{snippet[:100]}…")
    else:
        try:
            answer = client.ask(question, top_k=4)
            print("  回答：" + str(answer.get("answer") or "").replace("\n", "\n        "))
            for item in (answer.get("citations") or []):
                print(f"   [{item.get('ref')}] 《{item.get('title')}》› {item.get('heading') or '正文'}（score {item.get('score')}）")
        except SystemExit as exc:
            print(f"  问答接口失败（{exc}），降级为检索结果：")
            hits = client.search(question, top_k=4)
            for hit in hits.get("hits", []):
                snippet = " ".join(str(hit.get("text") or "").split())
                print(f"   - 《{hit.get('title')}》：{snippet[:100]}…")

    if args.submit_sample:
        step("5. RAG → Wiki 回写：上传样例并提交到 Wiki 审核队列")
        sample = SAMPLE_DOCS / "customer_service" / "01_退换货政策.md"
        uploaded = client.upload_file(sample, tags=["weaver", "wiki-demo"])
        submitted = client.request("POST", "/api/weaver/wiki/submit", {
            "doc_id": uploaded.get("doc_id"),
            "category": "z-agenthub",
            "tags": ["weaver", "rag", "demo"],
            "summary": "由 Z-AgentHub Weaver 从 RAG 文档提交的示例页面",
        })
        payload = submitted.get("submission") or {}
        sub = payload.get("submission") if isinstance(payload.get("submission"), dict) else payload
        sub = sub or {}
        duplicate = "（内容重复，已存在同一条待审）" if payload.get("duplicate") else ""
        print(f"  已提交《{submitted.get('title')}》→ 提交 ID {sub.get('id')}，状态 {sub.get('status')}{duplicate}（等待 Wiki 审核）")
        print("  审核入口：打开 Wiki 的「审核」页面或调用 POST /api/review。")
    else:
        print("\n提示：追加 --submit-sample 可演示 RAG → Wiki 审核队列的回写；默认只做只读同步与搜索。")
    banner("Demo 04 完成")


if __name__ == "__main__":
    main()