# -*- coding: utf-8 -*-
"""Shared helpers for the Z-AgentHub Weaver demo scripts (stdlib only)."""

from __future__ import annotations

import base64
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

DEMO_DIR = Path(__file__).resolve().parent
ROOT = DEMO_DIR.parents[1]
SRC = ROOT / "src"
SAMPLE_DOCS = DEMO_DIR / "sample_docs"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

DEFAULT_HUB_URL = (
    os.environ.get("Z_AGENTHUB_HUB_URL", "").strip()
    or os.environ.get("Z_AGENTHUB_URL", "").strip()
    or "http://127.0.0.1:19200"
)


def banner(title: str) -> None:
    print("\n" + "=" * 72)
    print(title)
    print("=" * 72)


def step(label: str) -> None:
    print(f"\n--- {label} ---")


def local_token() -> str:
    """Read a literal operator token from env or z_agenthub.json (if present)."""
    env_token = os.environ.get("Z_AGENTHUB_TOKEN", "").strip()
    if env_token:
        return env_token
    for candidate in (ROOT / "z_agenthub.json", ROOT / "z_agenthub.example.json"):
        if not candidate.exists():
            continue
        try:
            data = json.loads(candidate.read_text(encoding="utf-8"))
        except Exception:
            continue
        tokens = ((data.get("deployment") or {}).get("auth") or {}).get("tokens") or []
        for item in tokens:
            if not isinstance(item, dict):
                continue
            token = str(item.get("token") or "")
            if item.get("role") == "operator" and token and not token.startswith("env:"):
                return token
    return ""


class WeaverClient:
    """Tiny Hub API client used by the Weaver demos."""

    def __init__(self, base_url: str = "", token: Optional[str] = None, timeout: float = 300.0) -> None:
        self.base_url = (base_url or DEFAULT_HUB_URL).rstrip("/")
        self.token = token if token is not None else local_token()
        self.timeout = timeout

    def request(self, method: str, path: str, body: Optional[Dict[str, Any]] = None, *, timeout: Optional[float] = None, retries: int = 0) -> Dict[str, Any]:
        url = self.base_url + path
        data = None
        headers = {"Accept": "application/json"}
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        attempt = 0
        while True:
            req = urllib.request.Request(url, data=data, method=method.upper(), headers=headers)
            try:
                with opener.open(req, timeout=timeout or self.timeout) as resp:
                    raw = resp.read().decode("utf-8", errors="replace")
                    status = resp.status
                break
            except urllib.error.HTTPError as exc:
                raw = exc.read().decode("utf-8", errors="replace")
                status = exc.code
                break
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                attempt += 1
                if attempt <= retries:
                    import time as _time
                    _time.sleep(1.5 * attempt)
                    continue
                raise SystemExit(f"无法连接 Hub（{self.base_url}）：{exc}（请确认 hub_server 已启动）") from exc
        try:
            parsed = json.loads(raw) if raw else {}
        except Exception:
            parsed = {"raw": raw}
        if not isinstance(parsed, dict):
            parsed = {"data": parsed}
        if status >= 400 or parsed.get("ok") is False:
            raise SystemExit(f"Hub 接口失败（HTTP {status}）：{parsed.get('error') or parsed}")
        return parsed

    def upload_file(self, path: Path, *, title: Optional[str] = None, tags: Optional[List[str]] = None) -> Dict[str, Any]:
        data = path.read_bytes()
        payload: Dict[str, Any] = {
            "filename": path.name,
            "content_base64": base64.b64encode(data).decode("ascii"),
        }
        if title:
            payload["title"] = title
        if tags:
            payload["tags"] = tags
        return self.request("POST", "/api/rag/upload", payload, timeout=600, retries=2)

    def ask(self, question: str, *, top_k: int = 4) -> Dict[str, Any]:
        return self.request("POST", "/api/rag/ask", {"question": question, "top_k": top_k})

    def search(self, query: str, *, top_k: int = 4) -> Dict[str, Any]:
        return self.request("POST", "/api/rag/search", {"query": query, "top_k": top_k})


def run_scenario(
    title: str,
    docs: List[Tuple[Path, List[str]]],
    questions: List[str],
    *,
    search_only: bool = False,
) -> None:
    """Upload sample docs through Weaver and answer scenario questions with citations."""
    client = WeaverClient()
    banner(title)
    step("1. Weaver 上传文档（转 Markdown → 切块 → 向量化 → 写入 RAG）")
    uploaded_docs: List[Dict[str, Any]] = []
    for path, tags in docs:
        if not path.exists():
            raise SystemExit(f"样例文档不存在：{path}")
        result = client.upload_file(path, tags=tags)
        uploaded_docs.append(result)
        status = "新入库" if result.get("status") == "ingested" else "内容未变化"
        print(f"  [{status}] {path.name} → doc_id={result.get('doc_id')} · {result.get('converter')} · {result.get('chunk_count')} 块 · {result.get('chars')} 字")
    status = client.request("GET", "/api/weaver/status?probe=0", timeout=60)
    stats = (status.get("rag") or {}).get("stats") or {}
    print(f"  知识库现状：{stats.get('documents', 0)} 篇文档 / {stats.get('chunks', 0)} 个分块")

    step("2. 典型问题问答（基于 RAG 知识库，带引用）")
    for idx, question in enumerate(questions, start=1):
        print(f"\n[问题 {idx}] {question}")
        if search_only:
            result = client.search(question)
            print(f"  （仅检索模式）命中 {result.get('count', 0)} 条：")
            for hit in result.get("hits", [])[:3]:
                snippet = " ".join(str(hit.get("text") or "").split())
                print(f"   - 《{hit.get('title')}》 › {hit.get('heading') or '正文'}：{snippet[:90]}…")
            continue
        try:
            result = client.ask(question, top_k=4)
        except SystemExit as exc:
            print(f"  问答接口失败（{exc}），降级为检索结果：")
            fallback = client.search(question)
            for hit in fallback.get("hits", [])[:3]:
                snippet = " ".join(str(hit.get("text") or "").split())
                print(f"   - 《{hit.get('title')}》：{snippet[:90]}…")
            continue
        answer = str(result.get("answer") or "").strip()
        print("  回答：" + (answer.replace("\n", "\n        ") if answer else "（模型没有返回内容）"))
        citations = result.get("citations") or []
        if citations:
            print("  引用：")
            for item in citations:
                print(f"   [{item.get('ref')}] 《{item.get('title')}》› {item.get('heading') or '正文'}（score {item.get('score')}）")
        print(f"  模型：{result.get('model')} · 检索模式：{result.get('retrieval_mode')}")
    print("\n提示：同样内容可以在 Hub 控制台 http://127.0.0.1:19200 的“知识织机”页面用浏览器完成上传与问答。")