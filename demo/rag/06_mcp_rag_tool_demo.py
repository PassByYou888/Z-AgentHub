# -*- coding: utf-8 -*-
"""Demo 06 — Call the RAG tools through the Hub MCP endpoint (``POST /mcp``).

Shows that the RAG capabilities are exposed as MCP tools
(``rag_search`` / ``rag_ingest`` / ``rag_list_documents`` / ``rag_convert_document``),
so any MCP-compatible client (including LingoFuse based agents) can use them.

Requires the Hub running with RAG enabled. Operator token from ``--token``,
``Z_AGENTHUB_TOKEN`` or the local ``z_agenthub.json``.

Usage::

    python demo/rag/06_mcp_rag_tool_demo.py [--hub URL] [--token TOKEN]
"""

from __future__ import annotations

import argparse
import json
import sys

from _common import (
    DEFAULT_HUB_URL,
    SAMPLE_DOCS,
    banner,
    http_json,
    local_token,
    short,
    step,
)


class McpClient:
    def __init__(self, hub: str, token: str) -> None:
        self.url = hub.rstrip("/") + "/mcp"
        self.token = token
        self.next_id = 1

    def call(self, method: str, params: dict | None = None) -> dict:
        payload = {"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params or {}}
        self.next_id += 1
        status, body = http_json("POST", self.url, payload, token=self.token, timeout=300)
        if status >= 400 or "error" in body:
            raise SystemExit(f"MCP {method} 失败：HTTP {status} {json.dumps(body, ensure_ascii=False)[:300]}")
        return body.get("result") or {}

    def tool(self, name: str, arguments: dict) -> dict:
        result = self.call("tools/call", {"name": name, "arguments": arguments})
        return result


def main() -> int:
    parser = argparse.ArgumentParser(description="通过 Hub MCP 端点调用 RAG 工具")
    parser.add_argument("--hub", default=DEFAULT_HUB_URL)
    parser.add_argument("--token", default="")
    args = parser.parse_args()
    token = args.token or local_token("operator")
    if not token:
        print("需要 operator 角色令牌：--token 或环境变量 Z_AGENTHUB_TOKEN")
        return 2
    client = McpClient(args.hub, token)

    banner("Demo 06 · 通过 MCP 端点调用 RAG 工具（JSON-RPC over HTTP）")
    step("1. initialize + tools/list（筛选 rag_* 工具）")
    client.call("initialize", {})
    listed = client.call("tools/list", {})
    rag_tools = [tool for tool in listed.get("tools") or [] if str(tool.get("name", "")).startswith("rag_")]
    print(f"tools 总数: {len(listed.get('tools') or [])}   rag_* 工具: {[t['name'] for t in rag_tools]}")
    for tool in rag_tools:
        print(f"  - {tool['name']}: {short(tool.get('description', ''), 76)}")

    step("2. tools/call rag_list_documents")
    result = client.tool("rag_list_documents", {})
    data = result.get("structuredContent") or {}
    print(f"isError={result.get('isError')}  count={data.get('count')}")
    for doc in (data.get("documents") or [])[:6]:
        print(f"  {doc['doc_id']}  《{doc['title']}》  chunks={doc['chunk_count']}")

    step("3. tools/call rag_search（top_k=2）")
    result = client.tool("rag_search", {"query": "MarkItDown 把哪些文档转成 Markdown", "top_k": 2})
    data = result.get("structuredContent") or {}
    print(f"isError={result.get('isError')}  retrieval_mode={data.get('retrieval_mode')}  count={data.get('count')}")
    for rank, hit in enumerate(data.get("hits") or [], start=1):
        print(
            f"  #{rank} score={hit['score']:.4f} 《{hit['title']}》› {hit['heading']} [{hit['chunk_id']}]"
        )
        print(f"      {short(hit['text'], 96)}")

    step("4. tools/call rag_ingest（内联文本写入）")
    result = client.tool("rag_ingest", {
        "title": "MCP 演示文档",
        "text": "# MCP 演示文档\n\n这是通过 MCP 工具 rag_ingest 写入知识库的一条内联文档，用于验证写入链路。",
        "tags": ["mcp-demo"],
    })
    data = result.get("structuredContent") or {}
    print(f"isError={result.get('isError')}  status={data.get('status')}  doc_id={data.get('doc_id')}  chunks={data.get('chunk_count')}")

    step("5. tools/call rag_convert_document（PDF → Markdown 预览）")
    doc_rel = SAMPLE_DOCS.joinpath("03_markitdown_guide.pdf").relative_to(SAMPLE_DOCS.parents[2]).as_posix()
    result = client.tool("rag_convert_document", {"path": doc_rel, "max_chars": 240})
    data = result.get("structuredContent") or {}
    print(f"isError={result.get('isError')}  converter={data.get('converter')}  chars={data.get('chars')}  truncated={data.get('truncated')}")
    for line in str(data.get("markdown") or "").split("\n")[:5]:
        print("    " + line)

    print("\nDemo 06 完成。下一步：python demo/rag/07_agent_uses_rag_demo.py（模型自动调用 RAG 工具）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())