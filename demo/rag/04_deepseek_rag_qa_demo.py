# -*- coding: utf-8 -*-
"""Demo 04 — RAG + DeepSeek: retrieve through the relay, answer with citations.

Requires:
  * the Hub with RAG enabled (docs already ingested — run demo 03 first), and
  * the Z-AgentHub relay (default http://127.0.0.1:19100) started with the
    ``deepseek`` provider (``--providers local,deepseek``).

Flow per question:
  1. ``POST {relay}/v1/rag/search``                     → ranked chunks
  2. build a numbered context block ([1] 《title》 › heading …)
  3. ``POST {relay}/v1/chat/completions`` with DeepSeek → answer with [n] citations
  4. print answer, upstream model, token usage and the citation list

Usage::

    python demo/rag/04_deepseek_rag_qa_demo.py [--relay URL] [--model deepseek/deepseek-flash]
                                               [--token TOKEN] [--question Q ...]
"""

from __future__ import annotations

import argparse
import sys

from _common import (
    DEFAULT_DEEPSEEK_MODEL,
    DEFAULT_RELAY_URL,
    banner,
    http_json,
    local_token,
    short,
    step,
)

QUESTIONS = [
    "Z-AgentHub RAG 的检索评分是怎么计算的？alpha 代表什么？",
    "Word 和 PDF 文档怎么进知识库？",
    "本地 GPU 在 RAG 里承担什么角色？",
]

SYSTEM_PROMPT = (
    "你是 Z-AgentHub 的 RAG 信息支持助手。只能依据给出的检索资料回答，"
    "引用资料时在句末标注 [编号]，例如 [1]。资料不足时明确说明，不要编造。"
)


def build_context(hits, max_chars: int = 3000):
    parts, citations, used = [], [], 0
    for index, hit in enumerate(hits, start=1):
        heading = f" › {hit['heading']}" if hit.get("heading") else ""
        block = f"[{index}] 《{hit['title']}》{heading}\n{hit['text']}"
        if used + len(block) > max_chars and parts:
            break
        parts.append(block)
        used += len(block) + 2
        citations.append((index, hit["title"], hit.get("heading") or "", hit["chunk_id"], hit["score"]))
    return "\n\n".join(parts), citations


def main() -> int:
    parser = argparse.ArgumentParser(description="RAG + DeepSeek 带引用问答 demo")
    parser.add_argument("--relay", default=DEFAULT_RELAY_URL)
    parser.add_argument("--model", default=DEFAULT_DEEPSEEK_MODEL)
    parser.add_argument("--token", default="")
    parser.add_argument("--top-k", type=int, default=4)
    parser.add_argument("--question", action="append", default=None)
    args = parser.parse_args()
    relay = args.relay.rstrip("/")
    token = args.token or local_token("operator")
    questions = args.question or QUESTIONS

    banner("Demo 04 · 中转站检索 + DeepSeek 带引用回答")
    status, health = http_json("GET", relay + "/health")
    providers = health.get("providers") or {}
    deepseek = providers.get("deepseek") or {}
    print(
        f"relay={relay}  health={status}  deepseek.configured={deepseek.get('configured')}  "
        f"default_model={deepseek.get('default_model')}"
    )
    if not deepseek.get("configured"):
        print("提示：中转站未接入 deepseek provider；请用 --providers local,deepseek 重启中转站。")
        print("      也可以改用 --model local/qwen3-vl-4b-instruct 做本地模型对照。")

    for question in questions:
        step(f"问题：{question}")
        status, result = http_json(
            "POST", relay + "/v1/rag/search", {"query": question, "top_k": args.top_k}, token=token
        )
        if status != 200 or not result.get("ok"):
            print(f"检索失败 HTTP {status}：{result}")
            continue
        hits = result.get("hits") or []
        print(
            f"检索: mode={result.get('retrieval_mode')} hits={result.get('count')} "
            f"elapsed={result.get('elapsed_ms')}ms"
        )
        for rank, hit in enumerate(hits, start=1):
            print(f"   候选 #{rank} score={hit['score']:.4f} 《{hit['title']}》› {hit['heading']}")
        if not hits:
            print("    没有检索到资料，跳过生成。")
            continue

        context, citations = build_context(hits)
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"【检索资料】\n{context}\n\n【问题】\n{question}"},
        ]
        status, completion = http_json(
            "POST",
            relay + "/v1/chat/completions",
            {"model": args.model, "messages": messages, "temperature": 0.2, "stream": False},
            token=token,
            timeout=300,
        )
        if status != 200:
            print(f"生成失败 HTTP {status}：{str(completion)[:300]}")
            continue
        choice = (completion.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        answer = str(message.get("content") or "").strip()
        meta = completion.get("z_agenthub") or {}
        usage = completion.get("usage") or {}
        print(f"模型: {meta.get('upstream_model') or completion.get('model')}   finish: {choice.get('finish_reason')}")
        print(f"tokens: prompt={usage.get('prompt_tokens')} completion={usage.get('completion_tokens')} total={usage.get('total_tokens')}")
        print("回答:")
        for line in answer.split("\n"):
            print("   " + line)
        print("引用:")
        for ref, title, heading, chunk_id, score in citations:
            print(f"   [{ref}] 《{title}》› {heading}  [{chunk_id}] score={float(score):.4f}")

    print("\nDemo 04 完成。下一步：python demo/rag/05_rag_eval_demo.py（检索效果量化评测）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())