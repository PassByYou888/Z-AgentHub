#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Weaver: document weaving layer on top of Z-AgentHub RAG.

Weaver gives Z-AgentHub RAG a first-class ingestion front:
  * upload documents from the browser/HTTP API (base64 JSON) -> convert to
    Markdown (MarkItDown or builtin fallback) -> chunk -> embed -> store;
  * ingest local files/directories by path (already served by /api/rag/ingest);
  * preview the converted Markdown of any stored document;
  * bridge with zWiki-LF: sync Wiki pages into RAG, search/get Wiki pages live
    from agent tools, and submit RAG documents back to the Wiki review queue.

The module is deliberately stdlib-only (urllib) so the Hub keeps its
dependency-free runtime and unit tests stay fast.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from hub_rag import (
    DEFAULT_MAX_FILE_BYTES,
    SUPPORTED_DOC_EXTENSIONS,
    TEXT_EXTENSIONS,
    RagError,
    RagIndex,
    RagRequestError,
)

DEFAULT_UPLOAD_MAX_BYTES = 16 * 1024 * 1024
DEFAULT_WIKI_TIMEOUT_S = 10.0
DEFAULT_WIKI_CATEGORY = "z-agenthub"
WIKI_SYNC_STATE_FILE = "wiki_sync.json"
UPLOAD_SUBDIR = "uploads"


class WeaverError(RagError):
    """Raised when the Weaver layer cannot fulfil a request."""


class WeaverRequestError(WeaverError):
    """Raised when the caller supplied invalid Weaver arguments."""


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _clamp_int(value: Any, default: int, low: int, high: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = int(default)
    return max(low, min(high, parsed))


def _clamp_float(value: Any, default: float, low: float, high: float) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        parsed = float(default)
    return max(low, min(high, parsed))


def normalize_tags(value: Any) -> Optional[List[str]]:
    """Accept a list or comma/space separated string; return clean unique tags."""
    if value is None:
        return None
    items: List[str] = []
    if isinstance(value, str):
        items = [part for part in re.split(r"[,，;；\s]+", value) if part]
    elif isinstance(value, (list, tuple, set)):
        for entry in value:
            if isinstance(entry, str):
                items.extend(part for part in re.split(r"[,，;；]+", entry) if part)
    else:
        items = [str(value)]
    cleaned: List[str] = []
    for item in items:
        tag = str(item).strip()
        if tag and tag not in cleaned:
            cleaned.append(tag)
    return cleaned or None


def safe_upload_filename(name: Any) -> str:
    """Return a basename safe to store under the uploads directory."""
    raw = str(name or "").replace("\\", "/").strip()
    base = Path(raw).name.strip() if raw else ""
    base = re.sub(r'[\x00-\x1f<>:"|?*]+', "_", base).strip(" .")
    if not base:
        raise WeaverRequestError("filename 不能为空")
    if len(base) > 180:
        suffix = Path(base).suffix[:20]
        base = base[: 180 - len(suffix)] + suffix
    return base


def _decode_base64(value: str) -> bytes:
    text = str(value or "").strip()
    if text.startswith("data:") and "," in text:
        text = text.split(",", 1)[1]
    text = re.sub(r"\s+", "", text)
    try:
        return base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise WeaverRequestError("content_base64 不是合法 Base64") from exc


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def _atomic_write_json(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _is_within(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except (ValueError, OSError):
        return False


@dataclass
class WeaverConfig:
    upload_max_bytes: int = DEFAULT_UPLOAD_MAX_BYTES
    wiki_base_url: str = ""
    wiki_token: str = ""
    wiki_timeout_s: float = DEFAULT_WIKI_TIMEOUT_S
    wiki_category: str = DEFAULT_WIKI_CATEGORY
    wiki_enabled: bool = True

    @property
    def wiki_configured(self) -> bool:
        return bool(self.wiki_enabled and self.wiki_base_url.strip())


def _resolve_token(value: Any) -> str:
    text = str(value or "").strip()
    if text.startswith("env:"):
        return os.environ.get(text[4:].strip(), "").strip()
    return text


def weaver_config_from_hub_config(config: Any, index: Optional[RagIndex] = None) -> WeaverConfig:
    raw = getattr(config, "rag", None) or {}
    if not isinstance(raw, dict):
        raw = {}
    nested = raw.get("weaver")
    section: Dict[str, Any] = nested if isinstance(nested, dict) else {}

    def pick(key: str, default: Any = None) -> Any:
        if key in section:
            return section[key]
        if key in raw:
            return raw[key]
        return default

    max_file = index.config.max_file_bytes if index is not None else DEFAULT_MAX_FILE_BYTES
    upload_max = _clamp_int(pick("upload_max_bytes"), DEFAULT_UPLOAD_MAX_BYTES, 1024, 64 * 1024 * 1024)
    upload_max = max(1024, min(upload_max, int(max_file)))
    wiki_base = str(pick("wiki_base_url") or os.environ.get("Z_AGENTHUB_WIKI_URL") or "").strip().rstrip("/")
    wiki_token = _resolve_token(pick("wiki_token") or os.environ.get("Z_AGENTHUB_WIKI_TOKEN") or "")
    enabled = pick("wiki_enabled", True)
    if isinstance(enabled, str):
        enabled = enabled.strip().lower() not in ("", "0", "false", "off", "no")
    return WeaverConfig(
        upload_max_bytes=upload_max,
        wiki_base_url=wiki_base,
        wiki_token=wiki_token,
        wiki_timeout_s=_clamp_float(pick("wiki_timeout_s"), DEFAULT_WIKI_TIMEOUT_S, 0.5, 120.0),
        wiki_category=str(pick("wiki_category") or DEFAULT_WIKI_CATEGORY).strip() or DEFAULT_WIKI_CATEGORY,
        wiki_enabled=bool(enabled),
    )


class Weaver:
    """Document weaving (upload/preview) and zWiki-LF bridge for a RagIndex."""

    def __init__(self, index: RagIndex, config: Optional[WeaverConfig] = None) -> None:
        self.index = index
        self.config = config or WeaverConfig()
        self.upload_dir = index.store_dir / UPLOAD_SUBDIR
        self.wiki_state_path = index.store_dir / WIKI_SYNC_STATE_FILE

    # ------------------------------------------------------------ status
    @property
    def wiki_enabled(self) -> bool:
        return self.config.wiki_configured

    def status(self, *, probe: bool = True) -> Dict[str, Any]:
        rag_status = self.index.status(probe=probe)
        uploads = 0
        if self.upload_dir.exists():
            uploads = sum(1 for p in self.upload_dir.iterdir() if p.is_file())
        state = self._load_wiki_state()
        wiki = self.wiki_status(probe=probe)
        if state.get("last_sync_at"):
            wiki["last_sync_at"] = state.get("last_sync_at")
            wiki["synced_pages"] = len(state.get("pages") or {})
            wiki["last_result"] = state.get("last_result") or {}
        return {
            "ok": True,
            "enabled": True,
            "rag": rag_status,
            "weaver": {
                "name": "Weaver",
                "upload_max_bytes": self.config.upload_max_bytes,
                "supported_extensions": list(SUPPORTED_DOC_EXTENSIONS),
                "uploads_count": uploads,
                "wiki": wiki,
            },
        }

    # ------------------------------------------------------------ upload / ingest
    def _safe_target(self, filename: str) -> Path:
        safe = safe_upload_filename(filename)
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        target = (self.upload_dir / safe).resolve()
        if not _is_within(target, self.upload_dir):
            raise WeaverRequestError("filename 非法")
        return target

    def ingest_upload(
        self,
        filename: str,
        data: bytes,
        *,
        title: Optional[str] = None,
        tags: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Store uploaded bytes under the uploads dir, convert to Markdown and index."""
        if not isinstance(data, (bytes, bytearray)):
            raise WeaverRequestError("上传内容必须是字节")
        payload = bytes(data)
        if not payload:
            raise WeaverRequestError("上传文件为空")
        limit = int(self.config.upload_max_bytes)
        if len(payload) > limit:
            raise WeaverRequestError(
                f"文件超过上传上限（{len(payload)} > {limit} 字节，约 {limit // (1024 * 1024)} MB）"
            )
        target = self._safe_target(filename)
        suffix = target.suffix.lower()
        if suffix not in SUPPORTED_DOC_EXTENSIONS:
            raise WeaverRequestError(
                "不支持的文档类型：%s（支持：%s）" % (suffix or "(无扩展名)", ", ".join(SUPPORTED_DOC_EXTENSIONS))
            )
        replaced = target.exists()
        _atomic_write_bytes(target, payload)
        clean_tags = normalize_tags(tags)
        try:
            result = self.index.ingest_file(target, title=title, tags=clean_tags)
        except RagError:
            raise
        result = dict(result)
        result["tags"] = list(clean_tags or [])
        result["upload"] = {
            "filename": target.name,
            "bytes": len(payload),
            "replaced": replaced,
        }
        return result

    def ingest_upload_base64(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Accept JSON payload from /api/rag/upload and ingest the decoded file."""
        if not isinstance(payload, dict):
            raise WeaverRequestError("请求体必须是 JSON 对象")
        filename = str(payload.get("filename") or payload.get("name") or "").strip()
        if not filename:
            raise WeaverRequestError("filename 不能为空")
        b64 = payload.get("content_base64")
        if b64 is None:
            b64 = payload.get("data_base64")
        encoding = str(payload.get("encoding") or "").strip().lower()
        if b64 is None and isinstance(payload.get("content"), str):
            content = payload["content"]
            if encoding == "base64" or content.startswith("data:"):
                b64 = content
            else:
                suffix = Path(safe_upload_filename(filename)).suffix.lower()
                if suffix not in TEXT_EXTENSIONS:
                    raise WeaverRequestError("二进制文档必须用 content_base64 以 Base64 上传")
                data = content.encode("utf-8")
                return self.ingest_upload(
                    filename,
                    data,
                    title=payload.get("title"),
                    tags=payload.get("tags"),
                )
        if b64 is None:
            raise WeaverRequestError("content_base64 不能为空")
        data = _decode_base64(str(b64))
        return self.ingest_upload(
            filename,
            data,
            title=payload.get("title"),
            tags=payload.get("tags"),
        )

    def ingest_local_path(
        self,
        path: str,
        *,
        title: Optional[str] = None,
        tags: Optional[List[str]] = None,
        recursive: bool = True,
    ) -> Dict[str, Any]:
        if not str(path or "").strip():
            raise WeaverRequestError("path 不能为空")
        try:
            return self.index.ingest_path(
                str(path),
                title=title,
                tags=normalize_tags(tags),
                recursive=recursive,
            )
        except RagError:
            raise

    # ------------------------------------------------------------ documents
    def _document_meta(self, doc: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "doc_id": doc.get("doc_id"),
            "title": doc.get("title"),
            "source": doc.get("source"),
            "converter": doc.get("converter"),
            "chars": int(doc.get("chars") or 0),
            "chunk_count": int(doc.get("chunk_count") or 0),
            "tags": list(doc.get("tags") or []),
            "ingested_at": doc.get("ingested_at"),
            "updated_at": doc.get("updated_at"),
        }

    def _read_markdown(self, doc: Dict[str, Any]) -> str:
        md_file = str(doc.get("markdown_file") or "")
        if not md_file:
            return ""
        candidate = (self.index.store_dir / md_file).resolve()
        if not _is_within(candidate, self.index.converted_dir):
            raise WeaverError("文档 Markdown 路径非法")
        if not candidate.exists():
            return ""
        try:
            return candidate.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            raise WeaverError(f"读取文档 Markdown 失败：{exc}") from exc

    def document_detail(self, doc_id: str, *, max_chars: int = 4000) -> Dict[str, Any]:
        """Return document metadata plus a Markdown preview of the converted file."""
        target = str(doc_id or "").strip()
        if not target:
            raise WeaverRequestError("doc_id 不能为空")
        try:
            doc = self.index.get_document(target)
        except RagRequestError as exc:
            raise WeaverRequestError(str(exc)) from exc
        markdown = self._read_markdown(doc)
        limit = _clamp_int(max_chars, 4000, 50, 50000)
        return {
            "ok": True,
            "document": self._document_meta(doc),
            "markdown": markdown[:limit],
            "markdown_chars": len(markdown),
            "truncated": len(markdown) > limit,
        }

    # ------------------------------------------------------------ zWiki-LF bridge
    def _wiki_request(
        self,
        method: str,
        path: str,
        payload: Optional[Dict[str, Any]] = None,
        *,
        token: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        base = self.config.wiki_base_url.strip().rstrip("/")
        if not base:
            raise WeaverRequestError("尚未配置 Wiki 服务地址（rag.weaver.wiki_base_url）")
        if not path.startswith("/"):
            path = "/" + path
        url = base + path
        data = None
        headers = {"Accept": "application/json"}
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        if token:
            headers["X-Wiki-Token"] = token
        request = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(request, timeout=timeout or self.config.wiki_timeout_s) as response:
                raw = response.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                err_body = json.loads(exc.read().decode("utf-8", errors="replace"))
                err = err_body.get("error")
                if isinstance(err, dict):
                    detail = str(err.get("message") or err.get("code") or "")
                elif err:
                    detail = str(err)
            except Exception:  # noqa: BLE001
                detail = ""
            raise WeaverError(f"Wiki 请求失败（HTTP {exc.code}）" + (f"：{detail}" if detail else "")) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise WeaverError(
                f"无法连接 Wiki 服务（{base}）：{exc}。"
                "请确认 zWiki-LF 已启动（一体化控制台会自动拉起本地 Wiki）"
            ) from exc
        try:
            body = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise WeaverError("Wiki 返回的不是合法 JSON") from exc
        if not isinstance(body, dict) or not body.get("ok"):
            err = body.get("error") if isinstance(body, dict) else None
            message = err.get("message") if isinstance(err, dict) else str(err or "未知错误")
            raise WeaverError(f"Wiki 返回错误：{message}")
        data_out = body.get("data")
        return data_out if isinstance(data_out, (dict, list)) else {}

    def wiki_status(self, *, probe: bool = True) -> Dict[str, Any]:
        info: Dict[str, Any] = {
            "enabled": self.wiki_enabled,
            "base_url": self.config.wiki_base_url,
            "category": self.config.wiki_category,
            "connected": False,
        }
        if not self.wiki_enabled:
            return info
        if not probe:
            info["connected"] = None
            return info
        try:
            health = self._wiki_request("GET", "/api/health", timeout=min(3.0, self.config.wiki_timeout_s))
            stats = self._wiki_request("GET", "/api/stats", timeout=min(3.0, self.config.wiki_timeout_s))
            info.update({
                "connected": True,
                "health": health,
                "stats": {
                    "pages": stats.get("pages"),
                    "revisions": stats.get("revisions"),
                    "pending": stats.get("pending"),
                    "approved": stats.get("approved"),
                    "rejected": stats.get("rejected"),
                },
            })
        except WeaverError as exc:
            info["connected"] = False
            info["error"] = str(exc)
        return info

    def wiki_markdown(self, page: Dict[str, Any]) -> str:
        """Render one zWiki-LF page as a Markdown document for RAG."""
        title = str(page.get("title") or page.get("slug") or "未命名 Wiki 页面").strip()
        slug = str(page.get("slug") or "").strip()
        lines: List[str] = [f"# {title}", ""]
        meta: List[str] = []
        if slug:
            meta.append(f"- Wiki 页面：`{slug}`")
            if self.config.wiki_base_url:
                meta.append(f"- 链接：{self.config.wiki_base_url.rstrip('/')}/wiki/{urllib.parse.quote(slug)}")
        if page.get("category"):
            meta.append(f"- 分类：{page.get('category')}")
        if page.get("updated_at"):
            meta.append(f"- 更新时间：{page.get('updated_at')}")
        if page.get("author"):
            meta.append(f"- 作者：{page.get('author')}")
        if meta:
            lines.extend(meta)
            lines.append("")
        summary = str(page.get("summary") or "").strip()
        if summary:
            lines.extend([f"> 摘要：{summary}", ""])
        body = str(page.get("content") or "").strip()
        body_lines = body.splitlines()
        if body_lines and re.match(r"^#\s+", body_lines[0]):
            heading = body_lines[0].lstrip("#").strip()
            if heading == title or heading.lower() == title.lower():
                body = "\n".join(body_lines[1:]).lstrip("\n")
        if body:
            lines.append(body)
        return "\n".join(lines).rstrip() + "\n"

    def _load_wiki_state(self) -> Dict[str, Any]:
        if not self.wiki_state_path.exists():
            return {}
        try:
            data = json.loads(self.wiki_state_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}

    def _wiki_list_all(self, *, category: Optional[str] = None, max_pages: int = 2000) -> List[Dict[str, Any]]:
        listed: List[Dict[str, Any]] = []
        offset = 0
        page_size = 200
        while offset < max_pages:
            params = {"limit": str(page_size), "offset": str(offset)}
            if category:
                params["category"] = category
            data = self._wiki_request("GET", "/api/pages?" + urllib.parse.urlencode(params))
            items = data.get("pages") if isinstance(data, dict) else None
            if not isinstance(items, list) or not items:
                break
            listed.extend(item for item in items if isinstance(item, dict))
            total = int(data.get("total") or 0)
            offset += len(items)
            if offset >= total or len(items) < page_size:
                break
        return listed

    def wiki_sync(
        self,
        *,
        full: bool = False,
        category: Optional[str] = None,
        max_pages: int = 2000,
    ) -> Dict[str, Any]:
        """Pull zWiki-LF pages into the RAG store (incremental by content hash)."""
        if not self.wiki_enabled:
            raise WeaverRequestError("尚未配置 Wiki 服务地址（rag.weaver.wiki_base_url）")
        started = _now_iso()
        listed = self._wiki_list_all(category=category, max_pages=max_pages)
        state = self._load_wiki_state()
        pages_state: Dict[str, Any] = dict(state.get("pages") or {})
        existing_docs = {str(d.get("doc_id")) for d in self.index.list_documents()}
        ingested = 0
        unchanged = 0
        failed = 0
        errors: List[Dict[str, str]] = []
        synced_docs: List[Dict[str, Any]] = []
        for item in listed:
            slug = str(item.get("slug") or "").strip()
            if not slug:
                continue
            try:
                page = self._wiki_request("GET", "/api/page/" + urllib.parse.quote(slug, safe=""))
                if not isinstance(page, dict):
                    raise WeaverError("Wiki 页面数据为空")
                markdown = self.wiki_markdown(page)
                digest = hashlib.sha256(markdown.encode("utf-8")).hexdigest()[:16]
                prev = pages_state.get(slug) if isinstance(pages_state.get(slug), dict) else None
                if (not full) and prev and prev.get("hash") == digest and str(prev.get("doc_id")) in existing_docs:
                    unchanged += 1
                    synced_docs.append({
                        "slug": slug,
                        "title": page.get("title") or item.get("title"),
                        "doc_id": prev.get("doc_id"),
                        "status": "unchanged",
                    })
                    continue
                raw_tags = page.get("tags") or item.get("tags") or []
                if isinstance(raw_tags, str):
                    raw_tags = [t.strip() for t in raw_tags.split(",") if t.strip()]
                tags = ["wiki"]
                for extra in list(raw_tags) + ([page.get("category")] if page.get("category") else []):
                    tag = str(extra).strip()
                    if tag and tag not in tags:
                        tags.append(tag)
                result = self.index.ingest_text(
                    markdown,
                    title=str(page.get("title") or item.get("title") or slug),
                    source=f"wiki:{slug}",
                    tags=tags,
                )
                doc_id = str(result.get("doc_id") or "")
                pages_state[slug] = {
                    "doc_id": doc_id,
                    "hash": digest,
                    "title": page.get("title") or item.get("title"),
                    "updated_at": page.get("updated_at") or item.get("updated_at"),
                    "current_rev": page.get("current_rev") or item.get("current_rev"),
                    "synced_at": started,
                }
                if result.get("status") == "ingested":
                    ingested += 1
                else:
                    unchanged += 1
                if doc_id:
                    existing_docs.add(doc_id)
                synced_docs.append({
                    "slug": slug,
                    "title": page.get("title") or item.get("title"),
                    "doc_id": doc_id,
                    "status": result.get("status") or "ingested",
                })
            except (RagError, WeaverError) as exc:
                failed += 1
                if len(errors) < 50:
                    errors.append({"slug": slug, "error": str(exc)})
        summary = {
            "ok": failed == 0,
            "wiki": self.config.wiki_base_url,
            "total": len(listed),
            "ingested": ingested,
            "unchanged": unchanged,
            "failed": failed,
            "synced_at": started,
            "errors": errors,
            "documents": synced_docs[:100],
        }
        state = {
            "base_url": self.config.wiki_base_url,
            "last_sync_at": started,
            "pages": pages_state,
            "last_result": {
                "total": len(listed),
                "ingested": ingested,
                "unchanged": unchanged,
                "failed": failed,
                "category": category or "",
            },
        }
        try:
            _atomic_write_json(self.wiki_state_path, state)
        except OSError:
            pass
        return summary

    def wiki_search(self, query: str, *, limit: int = 10) -> Dict[str, Any]:
        text = str(query or "").strip()
        if not text:
            raise WeaverRequestError("query 不能为空")
        lim = _clamp_int(limit, 10, 1, 50)
        data = self._wiki_request(
            "GET",
            "/api/search?" + urllib.parse.urlencode({"q": text, "limit": str(lim)}),
        )
        results = data.get("results") if isinstance(data, dict) else []
        return {
            "ok": True,
            "query": text,
            "count": len(results or []),
            "total": (data.get("total") if isinstance(data, dict) else None) or len(results or []),
            "results": results or [],
        }

    def wiki_get(self, slug: str) -> Dict[str, Any]:
        target = str(slug or "").strip()
        if not target:
            raise WeaverRequestError("slug 不能为空")
        page = self._wiki_request("GET", "/api/page/" + urllib.parse.quote(target, safe=""))
        if not isinstance(page, dict):
            raise WeaverError("Wiki 页面不存在")
        return {"ok": True, "page": page}

    def wiki_submit_document(
        self,
        doc_id: str,
        *,
        category: Optional[str] = None,
        tags: Optional[Any] = None,
        summary: Optional[str] = None,
        target_slug: str = "",
    ) -> Dict[str, Any]:
        """Submit a stored RAG document to the zWiki-LF review queue."""
        if not self.wiki_enabled:
            raise WeaverRequestError("尚未配置 Wiki 服务地址（rag.weaver.wiki_base_url）")
        detail = self.document_detail(doc_id, max_chars=50000)
        doc = detail["document"]
        doc_key = str(doc.get("doc_id") or "")
        markdown = detail["markdown"]
        # Re-read full markdown when preview got truncated.
        if detail.get("truncated"):
            try:
                full_doc = self.index.get_document(doc_key)
                markdown = self._read_markdown(full_doc)
            except RagError as exc:
                raise WeaverError(f"读取文档失败：{exc}") from exc
        if not markdown.strip():
            raise WeaverRequestError("文档内容为空，无法提交到 Wiki")
        tag_list = normalize_tags(tags)
        if not tag_list:
            tag_list = ["z-agenthub", "rag"]
        payload = {
            "title": str(doc.get("title") or doc_key),
            "content": markdown,
            "source": "z-agenthub-weaver",
            "author": "Z-AgentHub Weaver",
            "summary": str(summary or f"来自 Z-AgentHub RAG 文档 {doc_key}（来源：{doc.get('source') or 'upload'}）"),
            "category": str(category or self.config.wiki_category),
            "tags": ", ".join(tag_list),
            "dedupe_key": f"z-agenthub:rag:{doc_key}",
            "target_slug": target_slug or "",
        }
        data = self._wiki_request(
            "POST",
            "/api/submit",
            payload,
            token=self.config.wiki_token or None,
        )
        return {
            "ok": True,
            "doc_id": doc_key,
            "title": payload["title"],
            "category": payload["category"],
            "tags": tag_list,
            "wiki": self.config.wiki_base_url,
            "submission": data,
        }

    def wiki_submit_text(
        self,
        title: str,
        content: str,
        *,
        category: Optional[str] = None,
        tags: Optional[Any] = None,
        summary: Optional[str] = None,
        target_slug: str = "",
    ) -> Dict[str, Any]:
        if not self.wiki_enabled:
            raise WeaverRequestError("尚未配置 Wiki 服务地址（rag.weaver.wiki_base_url）")
        clean_title = str(title or "").strip()
        body = str(content or "").strip()
        if not clean_title:
            raise WeaverRequestError("title 不能为空")
        if not body:
            raise WeaverRequestError("content 不能为空")
        tag_list = normalize_tags(tags) or ["z-agenthub"]
        payload = {
            "title": clean_title,
            "content": body,
            "source": "z-agenthub-weaver",
            "author": "Z-AgentHub Weaver",
            "summary": str(summary or ""),
            "category": str(category or self.config.wiki_category),
            "tags": ", ".join(tag_list),
            "dedupe_key": f"z-agenthub:text:{hashlib.sha256((clean_title + body).encode('utf-8')).hexdigest()[:16]}",
            "target_slug": target_slug or "",
        }
        data = self._wiki_request("POST", "/api/submit", payload, token=self.config.wiki_token or None)
        return {
            "ok": True,
            "title": clean_title,
            "category": payload["category"],
            "tags": tag_list,
            "wiki": self.config.wiki_base_url,
            "submission": data,
        }


# ------------------------------------------------------------------ hub wiring
def weaver_from_hub_config(config: Any, index: Optional[RagIndex]) -> Optional[Weaver]:
    """Build a Weaver bound to the runtime RagIndex, or None when RAG is off."""
    if index is None:
        return None
    return Weaver(index, weaver_config_from_hub_config(config, index))


def register_weaver_tools(registry: Any, weaver: Weaver) -> Dict[str, Any]:
    """Register wiki bridge tools (wiki_search/wiki_get/wiki_submit) on the hub registry."""
    from agent_tools import ToolError, ToolSpec  # local import to avoid cycles

    registered: List[str] = []
    if not weaver.wiki_enabled:
        return {"ok": True, "registered": registered, "warning": "Wiki 服务未配置"}

    def _wrap(fn: Any) -> Any:
        def handler(args: Dict[str, Any]) -> Dict[str, Any]:
            try:
                return fn(args or {})
            except (RagError, WeaverError) as exc:
                raise ToolError(str(exc)) from exc
        return handler

    def search(args: Dict[str, Any]) -> Dict[str, Any]:
        query = str(args.get("query") or args.get("q") or "").strip()
        if not query:
            raise WeaverError("query 不能为空")
        return weaver.wiki_search(query, limit=args.get("limit") or 10)

    registry.register(ToolSpec(
        name="wiki_search",
        description=(
            "在 zWiki-LF Wiki 知识库中实时搜索页面（按标题、正文、标签、摘要匹配），"
            "返回 slug、标题、片段与更新时间。Wiki 与 RAG 相辅相成：RAG 负责文档混合检索，Wiki 负责结构化页面。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索关键词"},
                "limit": {"type": "integer", "description": "返回条数，默认 10，最大 50"},
            },
            "required": ["query"],
        },
        handler=_wrap(search),
        source="weaver",
        risk="read",
        connector="rag",
    ))
    registered.append("wiki_search")

    def get(args: Dict[str, Any]) -> Dict[str, Any]:
        slug = str(args.get("slug") or "").strip()
        if not slug:
            raise WeaverError("slug 不能为空")
        return weaver.wiki_get(slug)

    registry.register(ToolSpec(
        name="wiki_get",
        description="按 slug 读取 zWiki-LF Wiki 的完整页面（Markdown 正文、摘要、分类、标签与修订信息）。",
        parameters={
            "type": "object",
            "properties": {
                "slug": {"type": "string", "description": "Wiki 页面 slug"},
            },
            "required": ["slug"],
        },
        handler=_wrap(get),
        source="weaver",
        risk="read",
        connector="rag",
    ))
    registered.append("wiki_get")

    def submit(args: Dict[str, Any]) -> Dict[str, Any]:
        doc_id = str(args.get("doc_id") or "").strip()
        try:
            if doc_id:
                return weaver.wiki_submit_document(
                    doc_id,
                    category=args.get("category"),
                    tags=args.get("tags"),
                    summary=args.get("summary"),
                    target_slug=str(args.get("target_slug") or ""),
                )
            title = str(args.get("title") or "").strip()
            content = str(args.get("content") or "").strip()
            if not title or not content:
                raise WeaverError("doc_id 或 title+content 至少提供一组")
            return weaver.wiki_submit_text(
                title,
                content,
                category=args.get("category"),
                tags=args.get("tags"),
                summary=args.get("summary"),
                target_slug=str(args.get("target_slug") or ""),
            )
        except (RagError, WeaverError) as exc:
            raise ToolError(str(exc)) from exc

    registry.register(ToolSpec(
        name="wiki_submit",
        description=(
            "把 RAG 文档（doc_id）或一段 Markdown 内容提交到 zWiki-LF Wiki 审核队列"
            "（wiki.submit），由 Wiki 审核后发布为页面，实现 RAG -> Wiki 的知识回流。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "doc_id": {"type": "string", "description": "RAG 文档 ID（与 title+content 二选一）"},
                "title": {"type": "string", "description": "Wiki 页面标题"},
                "content": {"type": "string", "description": "Wiki 页面 Markdown 正文"},
                "category": {"type": "string", "description": "Wiki 分类，默认 rag.weaver.wiki_category"},
                "tags": {"type": "array", "items": {"type": "string"}, "description": "标签"},
                "summary": {"type": "string", "description": "摘要"},
                "target_slug": {"type": "string", "description": "可选目标 slug"},
            },
            "required": [],
        },
        handler=_wrap(submit),
        source="weaver",
        risk="write",
        connector="rag",
    ))
    registered.append("wiki_submit")

    return {"ok": True, "registered": registered, "warning": ""}