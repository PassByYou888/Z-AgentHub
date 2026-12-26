#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Weaver CLI: a small command-line tool to weave local documents into RAG.

It talks to a running Z-AgentHub Hub server over HTTP (default
http://127.0.0.1:19200) so every write goes through the Hub's auth and audit
path.  Typical usage:

    python -X utf8 src/weaver_cli.py status
    python -X utf8 src/weaver_cli.py upload report.docx --tags 报告,2026
    python -X utf8 src/weaver_cli.py ingest-path D:\\docs\\handbook --tags 手册
    python -X utf8 src/weaver_cli.py search "退款流程"
    python -X utf8 src/weaver_cli.py ask "退款需要几天到账？"
    python -X utf8 src/weaver_cli.py docs
    python -X utf8 src/weaver_cli.py show <doc_id>
    python -X utf8 src/weaver_cli.py wiki sync
    python -X utf8 src/weaver_cli.py wiki submit <doc_id>

Credentials come from --token or the Z_AGENTHUB_TOKEN environment variable;
the Hub address comes from --base-url or Z_AGENTHUB_URL.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

DEFAULT_BASE_URL = "http://127.0.0.1:19200"


class WeaverCliError(RuntimeError):
    """Raised for CLI-side or Hub-side failures."""


class HubClient:
    """Minimal JSON-over-HTTP client for the Z-AgentHub Hub API."""

    def __init__(self, base_url: str = "", token: str = "", timeout: float = 300.0) -> None:
        self.base_url = (base_url or os.environ.get("Z_AGENTHUB_URL") or DEFAULT_BASE_URL).rstrip("/")
        self.token = token if token is not None else os.environ.get("Z_AGENTHUB_TOKEN", "")
        self.timeout = timeout

    def request(
        self,
        method: str,
        path: str,
        body: Optional[Dict[str, Any]] = None,
        *,
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        url = self.base_url + path
        data = None
        headers = {"Accept": "application/json"}
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        req = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(req, timeout=timeout or self.timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            message = f"HTTP {exc.code}"
            try:
                payload = json.loads(exc.read().decode("utf-8", errors="replace"))
                if isinstance(payload, dict) and payload.get("error"):
                    message = f"{message}: {payload['error']}"
            except Exception:  # noqa: BLE001
                pass
            raise WeaverCliError(message) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise WeaverCliError(f"无法连接 Hub（{self.base_url}）：{exc}") from exc
        try:
            parsed = json.loads(raw) if raw else {}
        except json.JSONDecodeError as exc:
            raise WeaverCliError("Hub 返回的不是合法 JSON") from exc
        if not isinstance(parsed, dict):
            raise WeaverCliError("Hub 返回的 JSON 不是对象")
        return parsed


def _parse_tags(value: Optional[str]) -> List[str]:
    if not value:
        return []
    out: List[str] = []
    for part in value.replace("，", ",").replace(" ", ",").split(","):
        item = part.strip()
        if item and item not in out:
            out.append(item)
    return out


def _print_json(data: Any) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2, default=str))


def cmd_status(client: HubClient, args: argparse.Namespace) -> Dict[str, Any]:
    probe = "0" if args.no_probe else "1"
    return client.request("GET", f"/api/weaver/status?probe={probe}", timeout=60)


def cmd_upload(client: HubClient, args: argparse.Namespace) -> Dict[str, Any]:
    results: List[Dict[str, Any]] = []
    errors: List[Dict[str, str]] = []
    for raw in args.files:
        path = Path(raw).expanduser()
        if not path.is_file():
            errors.append({"file": str(path), "error": "文件不存在或不是普通文件"})
            continue
        try:
            data = path.read_bytes()
        except OSError as exc:
            errors.append({"file": str(path), "error": f"读取失败：{exc}"})
            continue
        payload: Dict[str, Any] = {
            "filename": path.name,
            "content_base64": base64.b64encode(data).decode("ascii"),
        }
        title = args.title if (args.title and len(args.files) == 1) else None
        if title:
            payload["title"] = title
        tags = _parse_tags(args.tags)
        if tags:
            payload["tags"] = tags
        try:
            res = client.request("POST", "/api/rag/upload", payload, timeout=600)
            results.append(res)
        except WeaverCliError as exc:
            errors.append({"file": str(path), "error": str(exc)})
    return {
        "ok": len(results) > 0 and not errors,
        "uploaded": len(results),
        "failed": len(errors),
        "results": results,
        "errors": errors,
    }


def cmd_ingest_path(client: HubClient, args: argparse.Namespace) -> Dict[str, Any]:
    payload: Dict[str, Any] = {"path": args.path}
    if args.title:
        payload["title"] = args.title
    tags = _parse_tags(args.tags)
    if tags:
        payload["tags"] = tags
    if args.no_recursive:
        payload["recursive"] = False
    return client.request("POST", "/api/rag/ingest", payload, timeout=600)


def cmd_convert(client: HubClient, args: argparse.Namespace) -> Dict[str, Any]:
    payload: Dict[str, Any] = {"path": args.path, "max_chars": args.max_chars}
    if args.out:
        payload["output"] = args.out
    return client.request("POST", "/api/rag/convert", payload, timeout=300)


def cmd_search(client: HubClient, args: argparse.Namespace) -> Dict[str, Any]:
    payload: Dict[str, Any] = {"query": args.query}
    if args.top_k:
        payload["top_k"] = args.top_k
    if args.alpha is not None:
        payload["alpha"] = args.alpha
    return client.request("POST", "/api/rag/search", payload, timeout=120)


def cmd_ask(client: HubClient, args: argparse.Namespace) -> Dict[str, Any]:
    payload: Dict[str, Any] = {"question": args.question}
    if args.top_k:
        payload["top_k"] = args.top_k
    if args.max_context_chars:
        payload["max_context_chars"] = args.max_context_chars
    return client.request("POST", "/api/rag/ask", payload, timeout=300)


def cmd_docs(client: HubClient, args: argparse.Namespace) -> Dict[str, Any]:
    return client.request("GET", "/api/rag/documents", timeout=60)


def cmd_show(client: HubClient, args: argparse.Namespace) -> Dict[str, Any]:
    doc_id = urllib.parse.quote(args.doc_id, safe="")
    return client.request("GET", f"/api/rag/documents/{doc_id}?max_chars={args.max_chars}", timeout=60)


def cmd_delete(client: HubClient, args: argparse.Namespace) -> Dict[str, Any]:
    doc_id = urllib.parse.quote(args.doc_id, safe="")
    return client.request("DELETE", f"/api/rag/documents/{doc_id}", timeout=60)


def cmd_wiki_status(client: HubClient, args: argparse.Namespace) -> Dict[str, Any]:
    status = client.request("GET", "/api/weaver/status?probe=1", timeout=60)
    return {"ok": status.get("ok", False), "wiki": (status.get("weaver") or {}).get("wiki") or {}}


def cmd_wiki_sync(client: HubClient, args: argparse.Namespace) -> Dict[str, Any]:
    payload: Dict[str, Any] = {"full": bool(args.full)}
    if args.category:
        payload["category"] = args.category
    if args.max_pages:
        payload["max_pages"] = args.max_pages
    return client.request("POST", "/api/weaver/wiki/sync", payload, timeout=600)


def cmd_wiki_search(client: HubClient, args: argparse.Namespace) -> Dict[str, Any]:
    params = urllib.parse.urlencode({"q": args.query, "limit": str(args.limit or 10)})
    return client.request("GET", "/api/weaver/wiki/search?" + params, timeout=60)


def cmd_wiki_get(client: HubClient, args: argparse.Namespace) -> Dict[str, Any]:
    params = urllib.parse.urlencode({"slug": args.slug})
    return client.request("GET", "/api/weaver/wiki/get?" + params, timeout=60)


def cmd_wiki_submit(client: HubClient, args: argparse.Namespace) -> Dict[str, Any]:
    payload: Dict[str, Any] = {"doc_id": args.doc_id}
    if args.category:
        payload["category"] = args.category
    tags = _parse_tags(args.tags)
    if tags:
        payload["tags"] = tags
    if args.summary:
        payload["summary"] = args.summary
    if args.target_slug:
        payload["target_slug"] = args.target_slug
    return client.request("POST", "/api/weaver/wiki/submit", payload, timeout=120)


def cmd_wiki_submit_text(client: HubClient, args: argparse.Namespace) -> Dict[str, Any]:
    if args.content_file:
        try:
            content = Path(args.content_file).expanduser().read_text(encoding="utf-8")
        except OSError as exc:
            raise WeaverCliError(f"读取 content 文件失败：{exc}") from exc
    else:
        content = args.content or ""
    payload: Dict[str, Any] = {"title": args.title, "content": content}
    if args.category:
        payload["category"] = args.category
    tags = _parse_tags(args.tags)
    if tags:
        payload["tags"] = tags
    if args.summary:
        payload["summary"] = args.summary
    return client.request("POST", "/api/weaver/wiki/submit", payload, timeout=120)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="weaver_cli",
        description="Z-AgentHub Weaver CLI：把本地文档转换成 Markdown 并织入 RAG，或与 zWiki-LF 互通",
    )
    parser.add_argument("--base-url", default="", help="Hub 地址（默认环境变量 Z_AGENTHUB_URL 或 http://127.0.0.1:19200）")
    parser.add_argument("--token", default=None, help="Hub 访问令牌（默认环境变量 Z_AGENTHUB_TOKEN）")
    parser.add_argument("--timeout", type=float, default=300.0, help="HTTP 超时秒数")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("status", help="查看 Weaver / RAG / Wiki 状态")
    p.add_argument("--no-probe", action="store_true", help="跳过嵌入与 Wiki 连通性探测")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("upload", help="上传一个或多个本地文档（转 Markdown 后入库）")
    p.add_argument("files", nargs="+", help="本地文件路径")
    p.add_argument("--title", default="", help="文档标题（仅单文件时生效）")
    p.add_argument("--tags", default="", help="逗号分隔标签，如：报告,2026")
    p.set_defaults(func=cmd_upload)

    p = sub.add_parser("ingest-path", help="让 Hub 直接读取本机路径（文件或目录）并入库")
    p.add_argument("path", help="文件或目录路径")
    p.add_argument("--title", default="", help="可选标题（单文件时生效）")
    p.add_argument("--tags", default="", help="逗号分隔标签")
    p.add_argument("--no-recursive", action="store_true", help="目录不递归")
    p.set_defaults(func=cmd_ingest_path)

    p = sub.add_parser("convert", help="只转换文档为 Markdown 预览（不入库）")
    p.add_argument("path", help="文档路径")
    p.add_argument("--out", default="", help="可选：保存到工作区内的相对路径")
    p.add_argument("--max-chars", type=int, default=1500, help="预览字符数")
    p.set_defaults(func=cmd_convert)

    p = sub.add_parser("search", help="在 RAG 知识库中检索")
    p.add_argument("query", help="检索问题或关键词")
    p.add_argument("--top-k", type=int, default=0, help="返回条数")
    p.add_argument("--alpha", type=float, default=None, help="向量权重 0-1")
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("ask", help="基于 RAG 知识库问答（带引用）")
    p.add_argument("question", help="问题")
    p.add_argument("--top-k", type=int, default=0, help="检索条数")
    p.add_argument("--max-context-chars", type=int, default=0, help="上下文最大字符数")
    p.set_defaults(func=cmd_ask)

    p = sub.add_parser("docs", help="列出 RAG 知识库文档")
    p.set_defaults(func=cmd_docs)

    p = sub.add_parser("show", help="查看文档元数据与转换后的 Markdown 预览")
    p.add_argument("doc_id", help="RAG 文档 ID")
    p.add_argument("--max-chars", type=int, default=4000, help="预览字符数")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("delete", help="从 RAG 知识库删除文档")
    p.add_argument("doc_id", help="RAG 文档 ID")
    p.set_defaults(func=cmd_delete)

    wiki = sub.add_parser("wiki", help="与 zWiki-LF Wiki 互通（状态/同步/搜索/读取/提交）")
    wsub = wiki.add_subparsers(dest="wiki_command", required=True)

    p = wsub.add_parser("status", help="查看 Wiki 服务状态")
    p.set_defaults(func=cmd_wiki_status)

    p = wsub.add_parser("sync", help="把 Wiki 页面同步进 RAG 知识库")
    p.add_argument("--full", action="store_true", help="忽略增量状态，全量重同步")
    p.add_argument("--category", default="", help="只同步某个 Wiki 分类")
    p.add_argument("--max-pages", type=int, default=2000, help="最多同步页面数")
    p.set_defaults(func=cmd_wiki_sync)

    p = wsub.add_parser("search", help="在 Wiki 中实时搜索")
    p.add_argument("query", help="搜索关键词")
    p.add_argument("--limit", type=int, default=10, help="返回条数")
    p.set_defaults(func=cmd_wiki_search)

    p = wsub.add_parser("get", help="读取 Wiki 页面")
    p.add_argument("slug", help="页面 slug")
    p.set_defaults(func=cmd_wiki_get)

    p = wsub.add_parser("submit", help="把 RAG 文档提交到 Wiki 审核队列")
    p.add_argument("doc_id", help="RAG 文档 ID")
    p.add_argument("--category", default="", help="Wiki 分类")
    p.add_argument("--tags", default="", help="逗号分隔标签")
    p.add_argument("--summary", default="", help="摘要")
    p.add_argument("--target-slug", default="", help="目标 slug")
    p.set_defaults(func=cmd_wiki_submit)

    p = wsub.add_parser("submit-text", help="把一段 Markdown 直接提交到 Wiki 审核队列")
    p.add_argument("title", help="页面标题")
    p.add_argument("--content", default="", help="Markdown 正文")
    p.add_argument("--content-file", default="", help="从 UTF-8 文件读取正文")
    p.add_argument("--category", default="", help="Wiki 分类")
    p.add_argument("--tags", default="", help="逗号分隔标签")
    p.add_argument("--summary", default="", help="摘要")
    p.set_defaults(func=cmd_wiki_submit_text)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    token = args.token if args.token is not None else os.environ.get("Z_AGENTHUB_TOKEN", "")
    client = HubClient(args.base_url, token, timeout=args.timeout)
    try:
        result = args.func(client, args)
    except WeaverCliError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    except KeyboardInterrupt:  # pragma: no cover
        print(json.dumps({"ok": False, "error": "已中断"}, ensure_ascii=False), file=sys.stderr)
        return 130
    _print_json(result)
    if isinstance(result, dict) and result.get("ok") is False:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())