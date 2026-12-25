# -*- coding: utf-8 -*-
"""Demo 07 — Agentic RAG: let the model decide to call ``rag_search`` itself.

Sends one natural-language request to the Z-AgentHub relay; because the relay
mounts the Hub (``--hub-config``), the Hub's RAG tools are injected into the
chat completion. DeepSeek decides to call ``rag_search``, the relay executes
the tool and feeds the result back, then the model answers with citations.
``z_agenthub.tool_trace`` in the response proves which tools ran.

Requires the relay (default http://127.0.0.1:19100) started with the
``deepseek`` provider and Hub RAG docs ingested (run demo 03 first).

Usage::

    python demo/rag/07_agent_uses_rag_demo.py [--relay URL] [--model deepseek/deepseek-flash]
                                              [--token TOKEN] [--question Q]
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

DEFAULT_QUESTION = (
    "请先调用 rag_search 工具检索「alpha 的默认值是多少，代表什么含义」，"
    "然后根据检索结果用两句话回答，并注明来源文档标题。"
)


def main() -> int:
    parser = argparse.ArgumentParser(description="模型自动调用 RAG 工具的 Agentic RAG demo")
    parser.add_argument("--relay", default=DEFAULT_RELAY_URL)
    parser.add_argument("--model", default=DEFAULT_DEEPSEEK_MODEL)
    parser.add_argument("--token", default="")
    parser.add_argument("--question", default=DEFAULT_QUESTION)
    args = parser.parse_args()
    token = args.token or local_token("operator")
    relay = args.relay.rstrip("/")

    banner("Demo 07 · Agentic RAG：模型自主调用 rag_search 工具")
    status, health = http_json("GET", relay + "/health")
    providers = health.get("providers") or {}
    print(f"relay={relay}  health={status}  deepseek.configured={(providers.get('deepseek') or {}).get('configured')}")
    print("提示：若中转站未挂载 Hub（--hub-config），模型将看不到 rag_* 工具。")

    step(f"请求: {args.question}")
    status, completion = http_json(
        "POST",
        relay + "/v1/chat/completions",
        {
            "model": args.model,
            "messages": [{"role": "user", "content": args.question}],
            "temperature": 0.2,
            "stream": False,
        },
        token=token,
        timeout=300,
    )
    if status != 200:
        print(f"请求失败 HTTP {status}：{str(completion)[:400]}")
        return 1
    meta = completion.get("z_agenthub") or {}
    choice = (completion.get("choices") or [{}])[0]
    message = choice.get("message") or {}
    trace = meta.get("tool_trace") or []
    usage = completion.get("usage") or {}

    step("工具调用轨迹 z_agenthub.tool_trace")
    if not trace:
        print("  未发生工具调用（模型直接回答）。可重试或换用更强的模型。")
    for item in trace:
        args_text = item.get("arguments")
        if not isinstance(args_text, str):
            args_text = short(str(args_text), 100)
        print(f"  step={item.get('step')}  tool={item.get('name')}  ok={item.get('ok')}  args={args_text}")
        print(f"      result: {short(item.get('result_preview') or '', 130)}")

    step("模型最终回答")
    print(f"上游模型: {meta.get('upstream_model') or completion.get('model')}  finish: {choice.get('finish_reason')}")
    print(f"tokens: total={usage.get('total_tokens')}")
    for line in str(message.get("content") or "").strip().split("\n"):
        print("   " + line)

    print("\nDemo 07 完成。下一步：python demo/rag/08_rag_report_html.py 生成实跑报告页（用于截图）。")
    return 0 if trace else 0


if __name__ == "__main__":
    sys.exit(main())