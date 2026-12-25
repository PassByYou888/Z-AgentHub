#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Command line interface for the Z-AgentHub RAG information support subsystem.

Examples (run from the repository root)::

    python src/rag_cli.py --config z_agenthub.json status
    python src/rag_cli.py --config z_agenthub.json convert docs/GPU_CAPABILITIES.md -o out.md
    python src/rag_cli.py --config z_agenthub.json ingest demo/rag/sample_docs
    python src/rag_cli.py --config z_agenthub.json search "本地 GPU 支持哪些能力" --top-k 3
    python src/rag_cli.py --config z_agenthub.json ask "本地 GPU 支持哪些能力"
    python src/rag_cli.py --config z_agenthub.json docs
    python src/rag_cli.py --config z_agenthub.json reindex
    python src/rag_cli.py --config z_agenthub.json delete doc_xxxxxxxxxxxx
    python src/rag_cli.py --config z_agenthub.json reset --yes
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
from hub_rag import (  # noqa: E402
    RagError,
    RagIndex,
    RagRequestError,
    convert_to_markdown,
    rag_index_from_hub_config,
)


def _load_index(config_path: str) -> "RagIndex":
    config = HubConfig.load(config_path)
    index = rag_index_from_hub_config(config)
    if index is None:
        raise RagError("RAG 未启用：请在配置文件中设置 rag.enabled=true")
    return index


def _print_json(payload: Any) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _print_hits(payload: Dict[str, Any]) -> None:
    print(f"query: {payload.get('query')}")
    print(
        "mode: {mode}  top_k: {top_k}  hits: {count}  elapsed: {ms} ms".format(
            mode=payload.get("retrieval_mode", ""),
            top_k=payload.get("top_k"),
            count=payload.get("count"),
            ms=payload.get("elapsed_ms"),
        )
    )
    if payload.get("degraded"):
        print(f"degraded: {payload['degraded']}")
    for rank, hit in enumerate(payload.get("hits") or [], start=1):
        heading = f" › {hit['heading']}" if hit.get("heading") else ""
        print(
            f"\n[{rank}] score={hit.get('score')} (dense={hit.get('dense_score')}, bm25={hit.get('bm25_score')})"
            f"\n    《{hit.get('title')}》{heading}  [{hit.get('chunk_id')}]"
        )
        text = str(hit.get("text") or "").replace("\n", " ")
        print("    " + (text[:260] + ("…" if len(text) > 260 else "")))


def _ask(index: "RagIndex", config_path: str, question: str, *, top_k: Optional[int], as_json: bool) -> int:
    result = index.search(question, top_k=top_k)
    messages, citations = index.build_answer_messages(question, result["hits"])
    # Build the hub runtime lazily so CLI ask uses the same model configuration as /api/chat.
    from hub_config import HubConfig as _HubConfig
    from hub_runtime import HubRuntime

    runtime = HubRuntime(_HubConfig.load(config_path))
    model = ""
    try:
        agent = runtime.build_agent()
        model = agent.resolve_model()
        response = agent.client.chat_completion(
            model, messages, temperature=0.2, max_tokens=800
        )
        answer = str(((response.get("message") or {}).get("content")) or "").strip()
        usage = response.get("usage") or {}
    finally:
        runtime.close()
    payload = {
        "ok": True,
        "question": question,
        "answer": answer,
        "model": model,
        "citations": citations,
        "hits": result["hits"],
        "retrieval_mode": result.get("retrieval_mode"),
        "usage": usage,
    }
    if as_json:
        _print_json(payload)
    else:
        print(f"问题：{question}\n模型：{model}\n")
        print(answer or "（模型没有返回内容）")
        if citations:
            print("\n引用：")
            for item in citations:
                heading = f" › {item['heading']}" if item.get("heading") else ""
                print(f"  [{item['ref']}] 《{item['title']}》{heading}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rag_cli",
        description="Z-AgentHub RAG 信息支持子系统命令行（摄取 / 转换 / 检索 / 问答 / 维护）",
    )
    parser.add_argument("--config", default=str(ROOT / "z_agenthub.json"), help="Hub 配置文件路径")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("status", help="查看 RAG 索引状态与 embedding 后端探活")

    p_convert = sub.add_parser("convert", help="只把文档转换为 Markdown 并打印/保存")
    p_convert.add_argument("path")
    p_convert.add_argument("-o", "--output", default="")
    p_convert.add_argument("--max-chars", type=int, default=1500)

    p_ingest = sub.add_parser("ingest", help="摄取文档或目录到 RAG 知识库")
    p_ingest.add_argument("path")
    p_ingest.add_argument("--title", default=None)
    p_ingest.add_argument("--tags", default="")

    p_search = sub.add_parser("search", help="检索 RAG 知识库")
    p_search.add_argument("query")
    p_search.add_argument("--top-k", type=int, default=None)
    p_search.add_argument("--alpha", type=float, default=None)
    p_search.add_argument("--no-hybrid", action="store_true")

    p_ask = sub.add_parser("ask", help="检索并调用 Hub 配置的模型生成带引用回答")
    p_ask.add_argument("question")
    p_ask.add_argument("--top-k", type=int, default=None)

    sub.add_parser("docs", help="列出已入库文档")

    p_delete = sub.add_parser("delete", help="按 doc_id 删除文档")
    p_delete.add_argument("doc_id")

    sub.add_parser("reindex", help="按当前 embedding 配置重建全部向量")

    p_reset = sub.add_parser("reset", help="清空 RAG 索引")
    p_reset.add_argument("--yes", action="store_true", help="确认清空")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    as_json = bool(args.json)
    try:
        if args.command == "convert":
            converted = convert_to_markdown(args.path)
            if args.output:
                target = Path(args.output).expanduser()
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(converted["markdown"] + "\n", encoding="utf-8", newline="\n")
                converted["saved"] = str(target)
            if as_json:
                _print_json({k: v for k, v in converted.items() if k != "markdown"})
            else:
                print(
                    f"converter: {converted['converter']}  title: {converted['title']}  chars: {converted['chars']}"
                )
                if converted.get("saved"):
                    print(f"saved: {converted['saved']}")
                for warning in converted.get("warnings") or []:
                    print(f"warning: {warning}")
                print("\n----- markdown preview -----\n")
                print(converted["markdown"][: args.max_chars])
            return 0

        index = _load_index(args.config)

        if args.command == "status":
            payload = index.status(probe=True)
            if as_json:
                _print_json(payload)
            else:
                stats = payload["stats"]
                emb = payload["embedding"]
                print(f"store_dir: {payload['store_dir']}")
                print(
                    f"documents: {stats['documents']}  chunks: {stats['chunks']}  "
                    f"chars: {stats['chars']}  vectors: {stats['vectors']}"
                )
                print(
                    f"embedding: mode={emb['mode']} model={emb['model']} "
                    f"index={emb['index_model'] or '(empty)'} dim={emb['dim'] or '-'} compatible={emb['compatible']}"
                )
                probe = payload.get("embedding_probe") or {}
                print(
                    f"embedding_probe: ok={probe.get('ok')} "
                    f"model_listed={probe.get('model_listed')} error={probe.get('error', '')}"
                )
                conv = payload["converter"]
                md = conv["markitdown"]
                print(f"markitdown: available={md['available']} version={md['version'] or '-'}")
            return 0

        if args.command == "ingest":
            tags = [t.strip() for t in str(args.tags or "").split(",") if t.strip()]
            payload = index.ingest_path(args.path, title=args.title, tags=tags or None)
            if as_json:
                _print_json(payload)
            else:
                print(
                    f"ok: {payload.get('ok')}  count: {payload.get('count')}  "
                    f"ingested: {payload.get('ingested', '-')}  unchanged: {payload.get('unchanged', '-')}"
                )
                for item in payload.get("results") or []:
                    print(
                        f"  [{item.get('status')}] {item.get('doc_id')}  《{item.get('title')}》  "
                        f"chunks={item.get('chunk_count')}  converter={item.get('converter')}  source={item.get('source')}"
                    )
                for err in payload.get("errors") or []:
                    print(f"  [error] {err.get('source')}: {err.get('error')}")
            return 0

        if args.command == "search":
            payload = index.search(
                args.query,
                top_k=args.top_k,
                alpha=args.alpha,
                hybrid=False if args.no_hybrid else None,
            )
            if as_json:
                _print_json(payload)
            else:
                _print_hits(payload)
            return 0

        if args.command == "ask":
            return _ask(index, args.config, args.question, top_k=args.top_k, as_json=as_json)

        if args.command == "docs":
            documents = index.list_documents()
            if as_json:
                _print_json({"count": len(documents), "documents": documents})
            else:
                print(f"documents: {len(documents)}")
                for doc in documents:
                    print(
                        f"  {doc['doc_id']}  《{doc['title']}》  chunks={doc['chunk_count']}  "
                        f"chars={doc['chars']}  {doc['converter']}  {doc['source']}"
                    )
            return 0

        if args.command == "delete":
            payload = index.delete_document(args.doc_id)
            _print_json(payload) if as_json else print(
                f"deleted: {payload['deleted']}  remaining documents={payload['documents']} chunks={payload['chunks']}"
            )
            return 0

        if args.command == "reindex":
            payload = index.reindex()
            _print_json(payload) if as_json else print(
                f"reindexed: {payload['reindexed']}  model={payload.get('embedding_model')} dim={payload.get('embedding_dim')}"
            )
            return 0

        if args.command == "reset":
            if not args.yes:
                print("reset 需要加 --yes 确认")
                return 2
            payload = index.reset()
            _print_json(payload) if as_json else print("reset done")
            return 0

    except RagRequestError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
    except RagError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())