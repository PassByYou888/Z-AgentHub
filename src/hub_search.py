#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Z-AgentHub AI Search subsystem / AI 搜索子系统.

A stdlib-only retrieval layer that fuses three things:

1. **Search plugins** (``src/search_plugins/``): self-developed plugins for
   Bing, 360, Quark/UC, Baidu (cookie-assisted), DuckDuckGo, GitHub, arXiv,
   Hacker News, Stack Overflow and magnet indexes (LimeTorrents + generic
   magnet mirrors).  Every engine normalises into one result schema.
2. **Query rewriting** (``rewrite_queries``): rule-based keyword / synonym /
   English variants plus an optional local-LLM planner that paraphrases the
   request into several different search phrasings ("多路改写召回"), so one
   literal keyword is never the only way in.
3. **Crawl-as-you-search** (``crawl`` / ``ai_search`` / ``site_search``):
   top search hits are fetched and cleaned, chunked, BM25(+embedding) ranked,
   and (optionally) summarised by the local LLM with numbered citations.
   ``site_search`` scopes discovery to one website (engine ``site:`` operator
   + sitemap + same-domain link crawl) and crawls it page by page.

Storage lives under ``search.store_dir`` (``sessions.jsonl`` for AI searches,
``feedback.jsonl`` for user feedback such as "我要找文档 / 文件 / 信息").

Wiring: ``web_search`` / ``fetch_page`` / ``ai_search`` / ``site_search`` /
``search_feedback`` / ``search_history`` / ``search_plugins`` agent tools,
``/api/search/*`` hub routes and ``/v1/search`` relay routes.
"""

from __future__ import annotations

import gzip
import ipaddress
import json
import math
import os
import re
import socket
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from search_plugins import (
    DEFAULT_UA,
    SearchPlugin,
    SearchPluginError,
    SearchPluginUnavailable,
    builtin_plugins,
)

DEFAULT_STORE_SUBDIR = ".z_agenthub/search"
DEFAULT_TIMEOUT_S = 20.0
DEFAULT_FETCH_TOP_N = 4
DEFAULT_MAX_RESULTS_PER_ENGINE = 10
DEFAULT_MAX_PAGE_BYTES = 1_500_000
DEFAULT_MAX_CHARS_PER_PAGE = 6000
DEFAULT_MIN_CHARS = 120
DEFAULT_MAX_VARIANTS = 3
DEFAULT_CHUNK_SIZE = 700
DEFAULT_CHUNK_OVERLAP = 80
DEFAULT_LLM_TIMEOUT_S = 180.0
DEFAULT_EMBED_TIMEOUT_S = 60.0
DEFAULT_DEFAULT_ENGINES = ("bing", "so360", "quark")
RRF_K = 60
BM25_K1 = 1.5
BM25_B = 0.75
SEARCH_SCHEMA_VERSION = 1

_TOKEN_RE = re.compile(r"[a-z0-9_]+|[\u4e00-\u9fff]+")
_WS_RE = re.compile(r"\s+")
_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200d\ufeff]")
_META_CHARSET_RE = re.compile(rb'charset\s*=\s*["\']?([A-Za-z0-9_\-]{2,20})', re.I)

_STOPWORDS = {
    "的", "了", "和", "与", "或", "在", "是", "我", "你", "他", "它", "们", "这", "那",
    "个", "请", "帮", "我", "要", "找", "一下", "怎么", "如何", "什么", "哪些", "哪里",
    "哪个", "以及", "关于", "有关", "一个", "一些", "可以", "能否", "有没有", "吗", "呢",
    "the", "a", "an", "of", "to", "in", "on", "for", "and", "or", "is", "are", "how",
    "what", "where", "which", "who", "can", "could", "please", "find", "search",
}

_SYNONYMS: Dict[str, str] = {
    "教程": "tutorial",
    "下载": "download",
    "文档": "documentation",
    "源码": "source code",
    "安装": "install",
    "报错": "error",
    "修复": "fix",
    "配置": "config",
    "示例": "example",
    "用法": "usage",
    "手册": "manual",
    "免费": "free",
    "在线": "online",
    "工具": "tool",
    "对比": "comparison",
    "评测": "review",
    "magnet": "磁力",
    "磁力": "magnet",
}

_BLOCKED_TAGS = {
    "script", "style", "noscript", "svg", "template", "iframe", "canvas",
    "nav", "footer", "header", "aside", "form", "button", "select",
}
_BLOCK_BREAK_TAGS = {
    "p", "div", "br", "li", "ul", "ol", "tr", "table", "section", "article",
    "blockquote", "pre", "h1", "h2", "h3", "h4", "h5", "h6", "dd", "dt", "hr",
}


class SearchError(RuntimeError):
    """Raised when the search subsystem cannot fulfil a request."""


class SearchRequestError(SearchError):
    """Raised when the caller supplied invalid search arguments."""


# --------------------------------------------------------------------------- helpers
def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _new_id(prefix: str = "srch") -> str:
    return f"{prefix}-{datetime.now().strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6]}"


def _clamp_int(value: Any, default: int, low: int, high: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = default
    return max(low, min(high, number))


def _clamp_float(value: Any, default: float, low: float, high: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = default
    return max(low, min(high, number))


def _parse_bool(value: Any, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() not in ("", "0", "false", "off", "no", "none")
    return bool(value)


def _env_first(env: Mapping[str, str], names: Sequence[str]) -> str:
    for name in names:
        value = str(env.get(name) or "").strip()
        if value:
            return value
    return ""


def _normalize_ws(text: Any) -> str:
    value = _ZERO_WIDTH_RE.sub("", str(text or ""))
    return _WS_RE.sub(" ", value).strip()


def tokenize(text: str) -> List[str]:
    """Tokenize mixed Chinese / Latin text (CJK bigrams + latin words)."""
    lowered = str(text or "").lower()
    tokens: List[str] = []
    for match in _TOKEN_RE.finditer(lowered):
        piece = match.group(0)
        if piece[0] >= "\u4e00":
            if len(piece) == 1:
                tokens.append(piece)
            else:
                tokens.extend(piece[i:i + 2] for i in range(len(piece) - 1))
        elif len(piece) >= 2:
            tokens.append(piece)
    return tokens


def normalize_url(url: str) -> str:
    """Canonicalise a URL for de-duplication (lower scheme/host, drop fragment)."""
    raw = str(url or "").strip()
    if not raw or raw.startswith("magnet:"):
        return raw
    try:
        parsed = urllib.parse.urlsplit(raw)
    except ValueError:
        return raw
    scheme = (parsed.scheme or "http").lower()
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    port = parsed.port
    netloc = host + (f":{port}" if port and port not in (80, 443) else "")
    path = re.sub(r"/+", "/", parsed.path or "/").rstrip("/") or "/"
    return urllib.parse.urlunsplit((scheme, netloc, path, parsed.query, ""))


# --------------------------------------------------------------------------- fetching
@dataclass
class FetchResponse:
    status: int
    url: str
    text: str
    content_type: str = ""
    elapsed_ms: int = 0
    final_url: str = ""
    bytes_read: int = 0
    tls_unverified: bool = False


def _is_private_host(host: str) -> bool:
    lowered = (host or "").strip().lower().rstrip(".")
    if not lowered:
        return True
    if lowered in ("localhost", "localhost.localdomain") or lowered.endswith(".local"):
        return True
    try:
        infos = socket.getaddrinfo(lowered, None)
    except socket.gaierror:
        return False
    for info in infos:
        try:
            address = ipaddress.ip_address(info[4][0])
        except ValueError:
            continue
        if (
            address.is_private
            or address.is_loopback
            or address.is_link_local
            or address.is_reserved
            or address.is_multicast
            or address.is_unspecified
        ):
            return True
    return False


class HttpFetcher:
    """Small stdlib HTTP client shared by every plugin and the page crawler."""

    def __init__(
        self,
        *,
        user_agent: str = DEFAULT_UA,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        max_bytes: int = DEFAULT_MAX_PAGE_BYTES,
        allow_private_net: bool = False,
    ) -> None:
        self.user_agent = user_agent or DEFAULT_UA
        self.timeout_s = max(2.0, float(timeout_s or DEFAULT_TIMEOUT_S))
        self.max_bytes = max(10_000, int(max_bytes or DEFAULT_MAX_PAGE_BYTES))
        self.allow_private_net = bool(allow_private_net)

    def _check_url(self, url: str) -> urllib.parse.SplitResult:
        parsed = urllib.parse.urlsplit(str(url or "").strip())
        if parsed.scheme not in ("http", "https"):
            raise SearchRequestError(f"只允许 http/https 地址：{url}")
        host = parsed.hostname or ""
        if not host:
            raise SearchRequestError(f"地址缺少主机名：{url}")
        if not self.allow_private_net and _is_private_host(host):
            raise SearchRequestError(f"拒绝访问内网/本机地址：{host}（可设置 allow_private_net=true）")
        return parsed

    @staticmethod
    def _decode(raw: bytes, content_type: str) -> str:
        charset = ""
        match = re.search(r"charset\s*=\s*[\"']?([A-Za-z0-9_\-]{2,20})", content_type or "", re.I)
        if match:
            charset = match.group(1)
        if not charset:
            head = raw[:4096]
            found = _META_CHARSET_RE.search(head)
            if found:
                charset = found.group(1).decode("ascii", errors="ignore")
        for candidate in [charset, "utf-8", "gb18030", "latin-1"]:
            if not candidate:
                continue
            try:
                return raw.decode(candidate)
            except (LookupError, UnicodeDecodeError):
                continue
        return raw.decode("utf-8", errors="replace")

    def get(
        self,
        url: str,
        *,
        headers: Optional[Dict[str, str]] = None,
        timeout: Optional[float] = None,
        max_bytes: Optional[int] = None,
        method: str = "GET",
        data: Optional[bytes] = None,
    ) -> FetchResponse:
        parsed = self._check_url(url)
        request_headers = {
            "User-Agent": self.user_agent,
            "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate",
        }
        if headers:
            request_headers.update({str(k): str(v) for k, v in headers.items() if v})
        timeout_s = max(2.0, float(timeout or self.timeout_s))
        cap = max(10_000, int(max_bytes or self.max_bytes))
        started = time.time()
        request = urllib.request.Request(str(url), data=data, method=method, headers=request_headers)
        tls_unverified = False
        ctx = None
        try:
            response = urllib.request.urlopen(request, timeout=timeout_s, context=ctx)
        except ssl.SSLCertVerificationError:
            tls_unverified = True
            ctx = ssl._create_unverified_context()
            try:
                response = urllib.request.urlopen(request, timeout=timeout_s, context=ctx)
            except Exception as exc:  # pragma: no cover - network dependent
                raise SearchError(f"TLS 握手失败：{url}（{exc}）") from exc
        except urllib.error.HTTPError as exc:
            # Keep HTTP error bodies: engines sometimes answer 4xx with a usable page.
            try:
                raw = exc.read() or b""
            except Exception:
                raw = b""
            return FetchResponse(
                status=int(exc.code),
                url=str(url),
                text=self._decode(raw[:cap], exc.headers.get("Content-Type", "") if exc.headers else ""),
                content_type=(exc.headers.get("Content-Type", "") if exc.headers else ""),
                elapsed_ms=int((time.time() - started) * 1000),
                final_url=str(url),
                bytes_read=len(raw),
            )
        except urllib.error.URLError as exc:
            reason = exc.reason
            if isinstance(reason, ssl.SSLCertVerificationError) or "CERTIFICATE_VERIFY_FAILED" in str(reason):
                tls_unverified = True
                try:
                    response = urllib.request.urlopen(
                        request, timeout=timeout_s, context=ssl._create_unverified_context()
                    )
                except Exception as exc2:
                    raise SearchError(f"请求失败：{parsed.hostname}（{exc2}）") from exc2
            else:
                raise SearchError(f"请求失败：{parsed.hostname}（{reason}）") from exc
        except (TimeoutError, socket.timeout) as exc:
            raise SearchError(f"请求超时：{parsed.hostname}（{timeout_s:.0f}s）") from exc
        except Exception as exc:  # pragma: no cover - defensive
            raise SearchError(f"请求异常：{parsed.hostname}（{exc}）") from exc

        with response:
            raw = response.read(cap + 1)
            if len(raw) > cap:
                raw = raw[:cap]
            status = int(getattr(response, "status", 200) or 200)
            final_url = str(response.geturl() or url)
            content_type = str(response.headers.get("Content-Type") or "")
            encoding = str(response.headers.get("Content-Encoding") or "").lower()
        if encoding == "gzip":
            try:
                raw = gzip.decompress(raw)
            except Exception:
                pass
        elif encoding == "deflate":
            try:
                raw = zlib.decompress(raw)
            except Exception:
                try:
                    raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                except Exception:
                    pass
        text = self._decode(raw, content_type)
        return FetchResponse(
            status=status,
            url=str(url),
            text=text,
            content_type=content_type,
            elapsed_ms=int((time.time() - started) * 1000),
            final_url=final_url,
            bytes_read=len(raw),
            tls_unverified=tls_unverified,
        )


# --------------------------------------------------------------------------- HTML extraction
class HTMLTextExtractor(HTMLParser):
    """Extract title / description / readable text from an HTML page."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_parts: List[str] = []
        self.description = ""
        self._text_parts: List[str] = []
        self._skip_depth = 0
        self._in_title = False
        self._in_head = False

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        tag = tag.lower()
        attr = {str(k).lower(): (v or "") for k, v in attrs}
        if tag == "head":
            self._in_head = True
        if tag == "title":
            self._in_title = True
        if tag == "meta" and not self.description:
            name = (attr.get("name") or attr.get("property") or "").lower()
            if name in ("description", "og:description"):
                self.description = _normalize_ws(attr.get("content") or "")
        if tag in _BLOCKED_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        if tag in _BLOCK_BREAK_TAGS:
            self._text_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag == "head":
            self._in_head = False
        if tag == "title":
            self._in_title = False
        if tag in _BLOCKED_TAGS:
            if self._skip_depth:
                self._skip_depth -= 1
            return
        if self._skip_depth:
            return
        if tag in _BLOCK_BREAK_TAGS:
            self._text_parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)
            return
        if self._in_head or self._skip_depth:
            return
        if data and data.strip():
            self._text_parts.append(data)

    def result(self) -> Tuple[str, str, str]:
        title = _normalize_ws("".join(self.title_parts))
        raw = "".join(self._text_parts)
        lines = [_normalize_ws(line) for line in raw.split("\n")]
        lines = [line for line in lines if line]
        # drop duplicated short navigation lines
        cleaned: List[str] = []
        for line in lines:
            if cleaned and cleaned[-1] == line:
                continue
            cleaned.append(line)
        text = "\n".join(cleaned)
        return title, self.description, text


def extract_page(html: str) -> Tuple[str, str, str]:
    """Return ``(title, description, text)`` for one HTML document."""
    parser = HTMLTextExtractor()
    try:
        parser.feed(str(html or ""))
        parser.close()
    except Exception:
        # Best-effort fallback when the document is malformed.
        stripped = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", str(html or ""), flags=re.S | re.I)
        text = _normalize_ws(re.sub(r"<[^>]+>", " ", stripped))
        return "", "", text
    return parser.result()


def extract_links(html: str, base_url: str) -> List[Tuple[str, str]]:
    """Return ``[(absolute_url, anchor_text)]`` for same-document links."""
    links: List[Tuple[str, str]] = []
    for match in re.finditer(
        r'<a\b[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', str(html or ""), re.S | re.I
    ):
        href = match.group(1).strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:", "data:")):
            continue
        absolute = urllib.parse.urljoin(base_url, href)
        if not absolute.startswith(("http://", "https://")):
            continue
        text = _normalize_ws(re.sub(r"<[^>]+>", " ", match.group(2)))
        links.append((absolute, text))
    return links


# --------------------------------------------------------------------------- chunking + ranking
def chunk_text(text: str, *, chunk_size: int = DEFAULT_CHUNK_SIZE, overlap: int = DEFAULT_CHUNK_OVERLAP) -> List[str]:
    """Split readable page text into paragraph-aware overlapping chunks."""
    value = str(text or "").strip()
    if not value:
        return []
    paragraphs = [p.strip() for p in re.split(r"\n+", value) if p.strip()]
    chunks: List[str] = []
    current = ""
    for para in paragraphs:
        if len(para) > chunk_size:
            if current:
                chunks.append(current)
                current = ""
            start = 0
            while start < len(para):
                chunks.append(para[start:start + chunk_size])
                start += max(1, chunk_size - overlap)
            continue
        if current and len(current) + 1 + len(para) > chunk_size:
            chunks.append(current)
            tail = current[-overlap:] if overlap > 0 else ""
            current = (tail + "\n" + para).strip() if tail else para
        else:
            current = (current + "\n" + para).strip() if current else para
    if current:
        chunks.append(current)
    return [c for c in chunks if c.strip()]


def rank_chunks(query: str, chunks: Sequence[Dict[str, Any]], *, top_k: int = 8) -> List[Dict[str, Any]]:
    """BM25-rank text chunks against a query.  Returns ranked hit dicts."""
    terms = tokenize(query)
    if not terms or not chunks:
        return []
    query_counts = Counter(terms)
    docs_tokens = [tokenize(str(item.get("text") or "")) for item in chunks]
    doc_count = len(docs_tokens)
    avg_len = sum(len(t) for t in docs_tokens) / max(1, doc_count) or 1.0
    df: Counter = Counter()
    for tokens in docs_tokens:
        for token in set(tokens):
            df[token] += 1
    scored: List[Tuple[float, int]] = []
    for idx, tokens in enumerate(docs_tokens):
        if not tokens:
            continue
        counts = Counter(tokens)
        length = len(tokens)
        score = 0.0
        for term, qcount in query_counts.items():
            freq = counts.get(term, 0)
            if not freq:
                continue
            idf = math.log(1.0 + (doc_count - df[term] + 0.5) / (df[term] + 0.5))
            denom = freq + BM25_K1 * (1.0 - BM25_B + BM25_B * length / avg_len)
            score += qcount * idf * (freq * (BM25_K1 + 1.0) / denom)
        if score > 0:
            scored.append((score, idx))
    if not scored:
        return []
    scored.sort(key=lambda pair: pair[0], reverse=True)
    best = scored[0][0] or 1.0
    hits: List[Dict[str, Any]] = []
    for score, idx in scored[: max(1, int(top_k))]:
        item = dict(chunks[idx])
        item["score"] = round(score / best, 4)
        item["raw_score"] = round(score, 4)
        hits.append(item)
    return hits


def _fuse_key(item: Dict[str, Any]) -> str:
    """De-duplication key: ignores http/https scheme so the same page merges."""
    norm = normalize_url(str(item.get("url") or ""))
    if norm.startswith(("http://", "https://")):
        return re.sub(r"^https?://", "", norm)
    return norm or str(item.get("magnet") or "")


def _rrf_fuse(named_lists: Sequence[Tuple[str, List[Dict[str, Any]]]], *, limit: int = 30) -> List[Dict[str, Any]]:
    """Reciprocal-rank fusion across engines/variants with URL de-duplication."""
    scores: Dict[str, float] = {}
    merged: Dict[str, Dict[str, Any]] = {}
    for source, results in named_lists:
        for position, item in enumerate(results, start=1):
            if not isinstance(item, dict):
                continue
            key = _fuse_key(item)
            if not key:
                continue
            rank = int(item.get("rank") or position)
            scores[key] = scores.get(key, 0.0) + 1.0 / (RRF_K + rank)
            existing = merged.get(key)
            if existing is None:
                entry = dict(item)
                entry["engines"] = [source]
                entry["variants"] = [item.get("variant") or ""]
                merged[key] = entry
            else:
                existing["engines"] = sorted(set(existing.get("engines") or []) | {source})
                # Prefer the https URL when the same page was seen over both schemes.
                if str(item.get("url") or "").startswith("https://") and str(existing.get("url") or "").startswith("http://"):
                    existing["url"] = item.get("url")
                variant = item.get("variant") or ""
                if variant and variant not in existing["variants"]:
                    existing["variants"].append(variant)
                if len(str(item.get("snippet") or "")) > len(str(existing.get("snippet") or "")):
                    existing["snippet"] = item.get("snippet") or ""
                for extra in ("magnet", "infohash", "size", "seeds", "leechers"):
                    if item.get(extra) and not existing.get(extra):
                        existing[extra] = item[extra]
    ordered = sorted(merged.items(), key=lambda kv: scores.get(kv[0], 0.0), reverse=True)[:limit]
    output: List[Dict[str, Any]] = []
    for idx, (key, item) in enumerate(ordered, start=1):
        item.pop("variant", None)
        item["rank"] = idx
        item["score"] = round(scores.get(key, 0.0), 5)
        item["id"] = idx
        output.append(item)
    return output


# --------------------------------------------------------------------------- config
class SearchConfig:
    """Configuration for the AI Search subsystem (``search`` block)."""

    def __init__(self) -> None:
        self.enabled: bool = False
        self.store_dir: str = ""
        self.default_engines: List[str] = list(DEFAULT_DEFAULT_ENGINES)
        self.disabled_plugins: List[str] = []
        self.timeout_s: float = DEFAULT_TIMEOUT_S
        self.fetch_timeout_s: float = DEFAULT_TIMEOUT_S
        self.max_results_per_engine: int = DEFAULT_MAX_RESULTS_PER_ENGINE
        self.fetch_top_n: int = DEFAULT_FETCH_TOP_N
        self.max_page_bytes: int = DEFAULT_MAX_PAGE_BYTES
        self.max_chars_per_page: int = DEFAULT_MAX_CHARS_PER_PAGE
        self.min_chars: int = DEFAULT_MIN_CHARS
        self.max_variants: int = DEFAULT_MAX_VARIANTS
        self.chunk_size: int = DEFAULT_CHUNK_SIZE
        self.chunk_overlap: int = DEFAULT_CHUNK_OVERLAP
        self.user_agent: str = DEFAULT_UA
        self.allow_private_net: bool = False
        self.baidu_cookie: str = ""
        self.github_token: str = ""
        self.bing_host: str = "www.bing.com"
        self.bing_market: str = ""
        self.magnet_fetch_details: int = 3
        self.magnet_mirrors: List[Dict[str, str]] = []
        self.llm_base_url: str = ""
        self.llm_model: str = ""
        self.llm_api_key: str = ""
        self.llm_timeout_s: float = DEFAULT_LLM_TIMEOUT_S
        self.embed_backend_url: str = ""
        self.embed_model: str = "text-embedding-nomic-embed-text-v1.5"
        self.embed_timeout_s: float = DEFAULT_EMBED_TIMEOUT_S
        self.embed_weight: float = 0.3
        self.max_answer_tokens: int = 700
        self.plugin_overrides: Dict[str, Any] = {}
        self.workspace: str = ""

    @classmethod
    def from_dict(
        cls,
        data: Optional[Mapping[str, Any]],
        *,
        base_dir: Optional[str | Path] = None,
        workspace: Optional[str | Path] = None,
        env: Optional[Mapping[str, str]] = None,
    ) -> "SearchConfig":
        raw: Dict[str, Any] = dict(data or {})
        env_map = os.environ if env is None else env
        cfg = cls()
        ws = Path(workspace or base_dir or os.getcwd()).expanduser().resolve()
        cfg.workspace = str(ws)
        cfg.enabled = _parse_bool(raw.get("enabled"), False)
        store = str(raw.get("store_dir") or DEFAULT_STORE_SUBDIR).strip()
        store = _env_first(env_map, ("Z_AGENTHUB_SEARCH_STORE_DIR",)) or store
        store_path = Path(store).expanduser()
        if not store_path.is_absolute():
            store_path = ws / store_path
        cfg.store_dir = str(store_path)
        engines = raw.get("default_engines")
        if isinstance(engines, list) and engines:
            cfg.default_engines = [str(e).strip() for e in engines if str(e).strip()]
        disabled = raw.get("disabled_plugins")
        if isinstance(disabled, list):
            cfg.disabled_plugins = [str(e).strip() for e in disabled if str(e).strip()]
        cfg.timeout_s = _clamp_float(raw.get("timeout_s"), DEFAULT_TIMEOUT_S, 2.0, 120.0)
        cfg.fetch_timeout_s = _clamp_float(raw.get("fetch_timeout_s"), DEFAULT_TIMEOUT_S, 2.0, 120.0)
        cfg.max_results_per_engine = _clamp_int(raw.get("max_results_per_engine"), DEFAULT_MAX_RESULTS_PER_ENGINE, 1, 30)
        cfg.fetch_top_n = _clamp_int(raw.get("fetch_top_n"), DEFAULT_FETCH_TOP_N, 0, 10)
        cfg.max_page_bytes = _clamp_int(raw.get("max_page_bytes"), DEFAULT_MAX_PAGE_BYTES, 20_000, 8_000_000)
        cfg.max_chars_per_page = _clamp_int(raw.get("max_chars_per_page"), DEFAULT_MAX_CHARS_PER_PAGE, 500, 40_000)
        cfg.min_chars = _clamp_int(raw.get("min_chars"), DEFAULT_MIN_CHARS, 20, 2000)
        cfg.max_variants = _clamp_int(raw.get("max_variants"), DEFAULT_MAX_VARIANTS, 1, 6)
        cfg.chunk_size = _clamp_int(raw.get("chunk_size"), DEFAULT_CHUNK_SIZE, 200, 4000)
        cfg.chunk_overlap = _clamp_int(raw.get("chunk_overlap"), DEFAULT_CHUNK_OVERLAP, 0, 800)
        cfg.user_agent = str(raw.get("user_agent") or DEFAULT_UA)
        allow_private = _env_first(env_map, ("Z_AGENTHUB_SEARCH_ALLOW_PRIVATE_NET",))
        cfg.allow_private_net = _parse_bool(
            allow_private if allow_private else raw.get("allow_private_net"), False
        )
        cfg.baidu_cookie = _env_first(env_map, ("Z_AGENTHUB_BAIDU_COOKIE",)) or str(raw.get("baidu_cookie") or "")
        cfg.github_token = _env_first(env_map, ("Z_AGENTHUB_GITHUB_TOKEN", "GITHUB_TOKEN")) or str(raw.get("github_token") or "")
        cfg.bing_host = str(raw.get("bing_host") or "www.bing.com")
        cfg.bing_market = str(raw.get("bing_market") or "")
        cfg.magnet_fetch_details = _clamp_int(raw.get("magnet_fetch_details"), 3, 0, 10)
        mirrors = raw.get("magnet_mirrors")
        if isinstance(mirrors, list):
            cfg.magnet_mirrors = [
                {"name": str(m.get("name") or ""), "url": str(m.get("url") or "")}
                for m in mirrors if isinstance(m, dict)
            ]
        llm = raw.get("llm") if isinstance(raw.get("llm"), dict) else {}
        cfg.llm_base_url = _env_first(env_map, ("Z_AGENTHUB_SEARCH_LLM_BASE_URL",)) or str(llm.get("base_url") or "")
        cfg.llm_model = _env_first(env_map, ("Z_AGENTHUB_SEARCH_LLM_MODEL",)) or str(llm.get("model") or "")
        cfg.llm_api_key = _env_first(env_map, ("Z_AGENTHUB_SEARCH_LLM_API_KEY",)) or str(llm.get("api_key") or "")
        cfg.llm_timeout_s = _clamp_float(llm.get("timeout_s"), DEFAULT_LLM_TIMEOUT_S, 5.0, 600.0)
        embed = raw.get("embed") if isinstance(raw.get("embed"), dict) else {}
        cfg.embed_backend_url = (
            _env_first(env_map, ("Z_AGENTHUB_SEARCH_EMBED_BACKEND_URL",))
            or str(embed.get("base_url") or "")
        )
        cfg.embed_model = (
            _env_first(env_map, ("Z_AGENTHUB_SEARCH_EMBED_MODEL",))
            or str(embed.get("model") or cfg.embed_model)
        )
        cfg.embed_timeout_s = _clamp_float(embed.get("timeout_s"), DEFAULT_EMBED_TIMEOUT_S, 3.0, 300.0)
        cfg.embed_weight = _clamp_float(embed.get("weight"), 0.3, 0.0, 1.0)
        cfg.max_answer_tokens = _clamp_int(raw.get("max_answer_tokens"), 700, 100, 4000)
        for key in (
            "so360_base", "quark_base", "baidu_base", "duckduckgo_base", "github_base",
            "arxiv_base", "hn_base", "stackexchange_base", "limetorrents_base",
        ):
            if raw.get(key):
                cfg.plugin_overrides[key] = str(raw[key])
        return cfg

    def to_safe_dict(self) -> Dict[str, Any]:
        """Return a JSON-friendly summary without credentials."""
        return {
            "enabled": self.enabled,
            "store_dir": self.store_dir,
            "default_engines": list(self.default_engines),
            "disabled_plugins": list(self.disabled_plugins),
            "timeout_s": self.timeout_s,
            "fetch_timeout_s": self.fetch_timeout_s,
            "max_results_per_engine": self.max_results_per_engine,
            "fetch_top_n": self.fetch_top_n,
            "max_chars_per_page": self.max_chars_per_page,
            "max_variants": self.max_variants,
            "allow_private_net": self.allow_private_net,
            "baidu_cookie_configured": bool(self.baidu_cookie),
            "github_token_configured": bool(self.github_token),
            "llm_configured": bool(self.llm_base_url and self.llm_model),
            "llm_base_url": self.llm_base_url,
            "llm_model": self.llm_model,
            "embed_configured": bool(self.embed_backend_url),
            "embed_backend_url": self.embed_backend_url,
            "embed_model": self.embed_model,
        }


# --------------------------------------------------------------------------- LLM / embedding clients
def _chat_completions_url(base_url: str) -> str:
    text = str(base_url or "").strip().rstrip("/")
    if not text:
        return ""
    parsed = urllib.parse.urlsplit(text)
    path = (parsed.path or "").rstrip("/")
    if path.endswith("/chat/completions"):
        return text
    if path.endswith("/v1"):
        return text + "/chat/completions"
    return text + "/v1/chat/completions"


class LLMChatClient:
    """Stdlib OpenAI-compatible chat client (LM Studio / DeepSeek / relay)."""

    def __init__(self, base_url: str, model: str, api_key: str = "", timeout_s: float = DEFAULT_LLM_TIMEOUT_S) -> None:
        self.base_url = str(base_url or "").strip().rstrip("/")
        self.model = str(model or "").strip()
        self.api_key = str(api_key or "").strip()
        self.timeout_s = max(5.0, float(timeout_s or DEFAULT_LLM_TIMEOUT_S))
        self.url = _chat_completions_url(self.base_url)

    @property
    def configured(self) -> bool:
        return bool(self.url and self.model)

    def chat(self, messages: List[Dict[str, str]], *, temperature: float = 0.2, max_tokens: int = 700) -> str:
        if not self.configured:
            raise SearchError("LLM 未配置（search.llm.base_url / model）")
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": float(temperature),
            "max_tokens": int(max_tokens),
            "stream": False,
        }
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = "Bearer " + self.api_key
        request = urllib.request.Request(
            self.url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            method="POST",
            headers=headers,
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_s) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", errors="replace")[:300]
            except Exception:
                pass
            raise SearchError(f"LLM 返回 HTTP {exc.code}：{detail or exc.reason}") from exc
        except (urllib.error.URLError, TimeoutError, socket.timeout) as exc:
            raise SearchError(f"无法连接 LLM 后端：{exc}") from exc
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            raise SearchError(f"LLM 响应不是合法 JSON：{exc}") from exc
        choices = parsed.get("choices") or []
        if not choices:
            raise SearchError("LLM 响应缺少 choices")
        message = (choices[0] or {}).get("message") or {}
        content = message.get("content")
        if isinstance(content, list):
            content = "".join(str(part.get("text") or "") for part in content if isinstance(part, dict))
        return str(content or "").strip()

    def __call__(self, messages: List[Dict[str, str]], **kwargs: Any) -> str:
        return self.chat(messages, **kwargs)


def _embeddings_url(base_url: str) -> str:
    text = str(base_url or "").strip().rstrip("/")
    if not text:
        return ""
    path = (urllib.parse.urlsplit(text).path or "").rstrip("/")
    if path.endswith("/embeddings"):
        return text
    if path.endswith("/v1"):
        return text + "/embeddings"
    return text + "/v1/embeddings"


class OpenAIEmbedder:
    """Stdlib OpenAI-compatible ``/v1/embeddings`` client used for chunk reranking."""

    def __init__(self, base_url: str, model: str, timeout_s: float = DEFAULT_EMBED_TIMEOUT_S) -> None:
        self.base_url = str(base_url or "").strip().rstrip("/")
        self.model = str(model or "").strip()
        self.timeout_s = max(5.0, float(timeout_s or DEFAULT_EMBED_TIMEOUT_S))
        self.url = _embeddings_url(self.base_url)

    def __call__(self, texts: List[str]) -> List[List[float]]:
        if not self.url or not self.model:
            raise SearchError("embedding 后端未配置")
        payload = {"model": self.model, "input": [str(t or "")[:4000] for t in texts]}
        request = urllib.request.Request(
            self.url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_s) as response:
                parsed = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise SearchError(f"embedding 后端返回 HTTP {exc.code}") from exc
        except Exception as exc:
            raise SearchError(f"embedding 后端请求失败：{exc}") from exc
        data = parsed.get("data") if isinstance(parsed, dict) else None
        if not isinstance(data, list):
            raise SearchError("embedding 后端响应缺少 data")
        ordered = sorted(data, key=lambda item: int(item.get("index") or 0) if isinstance(item, dict) else 0)
        return [list(item.get("embedding") or []) for item in ordered if isinstance(item, dict)]


# --------------------------------------------------------------------------- prompts
REWRITE_SYSTEM_PROMPT = (
    "你是搜索查询改写助手。把用户的原始需求改写成若干条互补的检索式，用于多引擎、多路召回。\n"
    "要求：\n"
    "1. 保留真实意图；使用同义替换、委婉/中性表述、中英文互译、关键词拆分等多种表达；\n"
    "2. 每条检索式不超过 40 个字，不要编号，不要解释；\n"
    "3. 只输出一个 JSON 字符串数组，例如 [\"python 教程 pdf\", \"python tutorial documentation\"]。"
)

ANSWER_SYSTEM_PROMPT = (
    "你是 Z-AgentHub 的 AI 搜索助手。请只根据下面编号的资料回答问题：\n"
    "- 用中文简洁作答，必要时分点；\n"
    "- 每个关键结论后用 [编号] 标注来源；\n"
    "- 如果资料不足，明确说明缺少什么，不要编造。"
)


def build_rewrite_messages(query: str, count: int) -> List[Dict[str, str]]:
    return [
        {"role": "system", "content": REWRITE_SYSTEM_PROMPT},
        {"role": "user", "content": f"原始需求：{query}\n请给出 {count} 条互补检索式（JSON 数组）。"},
    ]


def _parse_variant_json(text: str) -> List[str]:
    value = str(text or "").strip()
    if not value:
        return []
    start = value.find("[")
    end = value.rfind("]")
    if start >= 0 and end > start:
        try:
            parsed = json.loads(value[start:end + 1])
            if isinstance(parsed, list):
                return [str(item).strip() for item in parsed if str(item).strip()]
        except Exception:
            pass
    # Fallback: line based parsing
    lines: List[str] = []
    for line in value.splitlines():
        line = re.sub(r"^\s*(?:\d+[\.\)、]|[-*])\s*", "", line).strip().strip('",')
        if line and len(line) <= 80:
            lines.append(line)
    return lines


def build_answer_messages(
    query: str,
    hits: Sequence[Dict[str, Any]],
    *,
    max_context_chars: int = 6000,
) -> Tuple[List[Dict[str, str]], List[Dict[str, Any]]]:
    """Build the answer prompt + citation list from ranked hits."""
    blocks: List[str] = []
    citations: List[Dict[str, Any]] = []
    used = 0
    for idx, hit in enumerate(hits, start=1):
        text = _normalize_ws(hit.get("text") or "")
        if not text:
            continue
        room = max_context_chars - used
        if room <= 80:
            break
        excerpt = text[: min(len(text), room, 1400)]
        used += len(excerpt)
        title = _normalize_ws(hit.get("title") or hit.get("url") or "")
        url = str(hit.get("url") or "")
        blocks.append(f"[{idx}] {title}\nURL: {url}\n{excerpt}")
        citations.append({
            "id": idx,
            "title": title,
            "url": url,
            "score": hit.get("score"),
            "snippet": excerpt[:220],
        })
    context = "\n\n".join(blocks) if blocks else "（没有可用资料）"
    messages = [
        {"role": "system", "content": ANSWER_SYSTEM_PROMPT},
        {"role": "user", "content": f"问题：{query}\n\n资料：\n{context}"},
    ]
    return messages, citations


# --------------------------------------------------------------------------- engine
class SearchEngine:
    """Multi-plugin search + crawl + rank + answer engine."""

    def __init__(
        self,
        config: SearchConfig,
        *,
        fetcher: Optional[HttpFetcher] = None,
        chat_fn: Optional[Callable[..., str]] = None,
        plugins: Optional[Sequence[SearchPlugin]] = None,
        embed_fn: Optional[Callable[[List[str]], List[List[float]]]] = None,
        plugin_options: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.config = config
        self.plugin_options: Dict[str, Any] = dict(plugin_options or {})
        self.fetcher = fetcher or HttpFetcher(
            user_agent=config.user_agent,
            timeout_s=config.timeout_s,
            max_bytes=config.max_page_bytes,
            allow_private_net=config.allow_private_net,
        )
        if chat_fn is not None:
            self.chat_fn = chat_fn
        elif config.llm_base_url and config.llm_model:
            self.chat_fn = LLMChatClient(
                config.llm_base_url, config.llm_model, config.llm_api_key, config.llm_timeout_s
            )
        else:
            self.chat_fn = None
        if embed_fn is None and config.embed_backend_url and config.embed_model:
            embed_fn = OpenAIEmbedder(config.embed_backend_url, config.embed_model, config.embed_timeout_s)
        self.embed_fn = embed_fn
        all_plugins = list(plugins) if plugins is not None else builtin_plugins()
        self.plugins: Dict[str, SearchPlugin] = {}
        self.disabled_plugins: set = set(config.disabled_plugins)
        for plugin in all_plugins:
            if plugin.name in self.disabled_plugins:
                continue
            self.plugins[plugin.name] = plugin
        self._lock = threading.Lock()
        Path(self.config.store_dir).mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ storage
    def _store_path(self, filename: str) -> Path:
        return Path(self.config.store_dir) / filename

    def _append_jsonl(self, filename: str, record: Dict[str, Any]) -> None:
        path = self._store_path(filename)
        line = json.dumps(record, ensure_ascii=False)
        with self._lock:
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")

    def _read_jsonl(self, filename: str, limit: int = 0) -> List[Dict[str, Any]]:
        path = self._store_path(filename)
        if not path.exists():
            return []
        records: List[Dict[str, Any]] = []
        try:
            with open(path, "r", encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        item = json.loads(line)
                    except Exception:
                        continue
                    if isinstance(item, dict):
                        records.append(item)
        except OSError:
            return []
        if limit and limit > 0:
            return records[-limit:]
        return records

    def _count_lines(self, filename: str) -> int:
        path = self._store_path(filename)
        if not path.exists():
            return 0
        count = 0
        try:
            with open(path, "r", encoding="utf-8") as fh:
                for line in fh:
                    if line.strip():
                        count += 1
        except OSError:
            return 0
        return count

    # ------------------------------------------------------------------ plugins
    def _plugin_options(self) -> Dict[str, Any]:
        cfg = self.config
        options = {
            "baidu_cookie": cfg.baidu_cookie,
            "github_token": cfg.github_token,
            "bing_host": cfg.bing_host,
            "bing_market": cfg.bing_market,
            "magnet_fetch_details": cfg.magnet_fetch_details,
            "magnet_mirrors": cfg.magnet_mirrors,
        }
        options.update(cfg.plugin_overrides)
        options.update(self.plugin_options)
        return options

    def _resolve_engine_names(
        self,
        engines: Optional[Sequence[str]],
        kinds: Optional[Sequence[str]] = None,
    ) -> List[str]:
        names: List[str] = []
        if engines:
            for name in engines:
                name = str(name or "").strip()
                if name in self.plugins and name not in names:
                    names.append(name)
        else:
            for name in self.config.default_engines:
                if name in self.plugins and name not in names:
                    names.append(name)
            if not names:
                names = list(self.plugins.keys())
        if kinds:
            wanted = {str(k).strip().lower() for k in kinds if str(k).strip()}
            filtered = [n for n in names if self.plugins[n].kind.lower() in wanted]
            if filtered or engines:
                names = filtered
            else:
                # No default engine of the requested kind -> use every plugin of that kind.
                names = [n for n, p in self.plugins.items() if p.kind.lower() in wanted]
        return names

    def list_plugins(self) -> List[Dict[str, Any]]:
        output: List[Dict[str, Any]] = []
        for plugin in builtin_plugins():
            info = plugin.info()
            info["enabled"] = plugin.name in self.plugins
            info["default"] = plugin.name in self.config.default_engines
            output.append(info)
        return output

    # ------------------------------------------------------------------ query rewriting
    def rewrite_queries(
        self,
        query: str,
        *,
        mode: str = "rule",
        max_variants: Optional[int] = None,
        intent: str = "",
    ) -> Dict[str, Any]:
        """Generate complementary search phrasings (rule or LLM based)."""
        original = _normalize_ws(query)
        if not original:
            raise SearchRequestError("query 不能为空")
        count = _clamp_int(max_variants, self.config.max_variants, 1, 6)
        mode = str(mode or "rule").strip().lower()
        variants: List[Dict[str, str]] = [{"query": original, "strategy": "original"}]
        seen = {original.lower()}
        llm_error = ""

        def add(text: str, strategy: str) -> None:
            cleaned = _normalize_ws(text)
            if not cleaned or len(cleaned) > 120:
                return
            key = cleaned.lower()
            if key in seen:
                return
            seen.add(key)
            variants.append({"query": cleaned, "strategy": strategy})

        if mode in ("rule", "ai", "auto"):
            tokens = [t for t in re.split(r"[\s,，。；;、/|]+", original) if t and t.lower() not in _STOPWORDS]
            keywords = " ".join(t for t in tokens if t)
            if keywords and keywords.lower() != original.lower():
                add(keywords, "keywords")
            synonym_parts: List[str] = []
            for token in tokens:
                mapped = _SYNONYMS.get(token.lower())
                if mapped:
                    synonym_parts.append(mapped)
                else:
                    synonym_parts.append(token)
            if synonym_parts and synonym_parts != tokens:
                add(" ".join(synonym_parts), "synonym")
            if intent == "file":
                add(f"{keywords or original} filetype:pdf", "filetype")
            elif intent == "doc":
                add(f"{keywords or original} documentation", "doc")
            # English gloss for pure-Chinese queries using the synonym table
            gloss = [_SYNONYMS.get(t.lower(), t) for t in tokens]
            if any(t in _SYNONYMS for t in tokens) and gloss != tokens:
                add(" ".join(gloss), "bilingual")

        if mode in ("ai", "auto") and self.chat_fn is not None and count > 1:
            try:
                raw = self.chat_fn(
                    build_rewrite_messages(original, max(1, count - 1)),
                    temperature=0.4,
                    max_tokens=300,
                )
                for index, text in enumerate(_parse_variant_json(raw)):
                    if len(variants) >= count:
                        break
                    add(text, f"ai-{index + 1}")
            except Exception as exc:  # graceful fallback to rule variants
                llm_error = str(exc)

        variants = variants[: max(1, count)]
        return {
            "ok": True,
            "query": original,
            "mode": mode,
            "variants": variants,
            "llm_error": llm_error,
        }

    # ------------------------------------------------------------------ raw multi-engine search
    def search(
        self,
        query: str,
        *,
        engines: Optional[Sequence[str]] = None,
        kinds: Optional[Sequence[str]] = None,
        limit: Optional[int] = None,
        rewrite: str = "off",
        variants: Optional[Sequence[str]] = None,
        intent: str = "",
    ) -> Dict[str, Any]:
        """Run every selected plugin and fuse the results (no page crawling)."""
        started = time.time()
        original = _normalize_ws(query)
        if not original:
            raise SearchRequestError("query 不能为空")
        per_engine = _clamp_int(limit, self.config.max_results_per_engine, 1, 30)
        names = self._resolve_engine_names(engines, kinds)
        if not names:
            raise SearchRequestError("没有可用的搜索插件（检查 engines / kinds / disabled_plugins）")

        variant_list: List[Dict[str, str]]
        if variants:
            variant_list = [{"query": str(v).strip(), "strategy": "caller"} for v in variants if str(v).strip()]
        elif rewrite and str(rewrite).lower() not in ("off", "none", "false", "0"):
            variant_list = self.rewrite_queries(original, mode=str(rewrite), intent=intent)["variants"]
        else:
            variant_list = [{"query": original, "strategy": "original"}]
        if not variant_list:
            variant_list = [{"query": original, "strategy": "original"}]

        options = self._plugin_options()
        jobs: List[Tuple[str, str, SearchPlugin, str]] = []
        for variant in variant_list:
            for name in names:
                jobs.append((name, variant["query"], self.plugins[name], variant["strategy"]))

        named_lists: List[Tuple[str, List[Dict[str, Any]]]] = []
        errors: Dict[str, str] = {}
        engines_ok: set = set()
        results_by_engine: Dict[str, int] = {}

        def run_job(name: str, q: str, plugin: SearchPlugin, strategy: str) -> Tuple[str, str, List[Dict[str, Any]], str]:
            try:
                found = plugin.search(q, limit=per_engine, fetcher=self.fetcher, options=options) or []
                return name, q, found, ""
            except Exception as exc:
                return name, q, [], f"{type(exc).__name__}: {exc}"

        max_workers = min(8, max(1, len(jobs)))
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = [pool.submit(run_job, *job) for job in jobs]
            for future in as_completed(futures):
                name, q, found, error = future.result()
                if error:
                    key = name if len(variant_list) == 1 else f"{name}|{q}"
                    errors[key] = error
                    continue
                engines_ok.add(name)
                for rank, item in enumerate(found, start=1):
                    item = dict(item)
                    item["variant"] = q
                    item["rank"] = int(item.get("rank") or rank)
                    found[rank - 1] = item
                named_lists.append((name, found))
                results_by_engine[name] = results_by_engine.get(name, 0) + len(found)

        merged = _rrf_fuse(named_lists, limit=max(10, per_engine * max(1, len(names))))
        elapsed_ms = int((time.time() - started) * 1000)
        ok = bool(engines_ok)
        return {
            "ok": ok,
            "query": original,
            "intent": intent,
            "variants": [v["query"] for v in variant_list],
            "variant_details": variant_list,
            "engines_requested": names,
            "engines_ok": sorted(engines_ok),
            "results_by_engine": results_by_engine,
            "errors": errors,
            "count": len(merged),
            "results": merged,
            "elapsed_ms": elapsed_ms,
        }

    # ------------------------------------------------------------------ fetch page
    def fetch_page(self, url: str, *, max_chars: Optional[int] = None) -> Dict[str, Any]:
        """Fetch one URL, extract readable content and metadata."""
        started = time.time()
        target = str(url or "").strip()
        if not target.startswith(("http://", "https://")):
            raise SearchRequestError("url 必须是 http/https 地址")
        resp = self.fetcher.get(target, timeout=self.config.fetch_timeout_s)
        if resp.status >= 400:
            raise SearchError(f"页面返回 HTTP {resp.status}：{resp.final_url or target}")
        content_type = (resp.content_type or "").lower()
        if "html" not in content_type and "<html" not in resp.text[:500].lower():
            title = ""
            text = _normalize_ws(resp.text)
            description = ""
        else:
            title, description, text = extract_page(resp.text)
        limit = _clamp_int(max_chars, self.config.max_chars_per_page, 200, 60_000)
        full_len = len(text)
        text = text[:limit]
        return {
            "ok": True,
            "url": target,
            "final_url": resp.final_url or target,
            "status": resp.status,
            "title": title or target,
            "description": description,
            "text": text,
            "chars": full_len,
            "truncated": full_len > limit,
            "content_type": resp.content_type,
            "tls_unverified": resp.tls_unverified,
            "elapsed_ms": int((time.time() - started) * 1000),
        }

    # ------------------------------------------------------------------ crawl + rank
    def crawl(
        self,
        urls: Sequence[str],
        query: str,
        *,
        top_k: int = 8,
        include_pages: bool = False,
    ) -> Dict[str, Any]:
        """Fetch URLs in parallel, chunk the text and BM25-rank chunks vs query."""
        started = time.time()
        clean_urls: List[str] = []
        seen = set()
        for url in urls:
            value = str(url or "").strip()
            if not value.startswith(("http://", "https://")):
                continue
            key = normalize_url(value)
            if key in seen:
                continue
            seen.add(key)
            clean_urls.append(value)
        pages: List[Dict[str, Any]] = []
        chunks: List[Dict[str, Any]] = []

        def fetch_one(url: str) -> Dict[str, Any]:
            try:
                page = self.fetch_page(url)
                return page
            except Exception as exc:
                return {"ok": False, "url": url, "error": str(exc)}

        if clean_urls:
            with ThreadPoolExecutor(max_workers=min(4, len(clean_urls))) as pool:
                for page in pool.map(fetch_one, clean_urls):
                    pages.append(page)

        page_summaries: List[Dict[str, Any]] = []
        for page in pages:
            summary = {
                "url": page.get("url"),
                "final_url": page.get("final_url") or page.get("url"),
                "ok": bool(page.get("ok")),
                "title": page.get("title") or "",
                "chars": page.get("chars") or 0,
                "elapsed_ms": page.get("elapsed_ms") or 0,
            }
            if not page.get("ok"):
                summary["error"] = page.get("error") or ""
            page_summaries.append(summary)
            if not page.get("ok"):
                continue
            if int(page.get("chars") or 0) < self.config.min_chars:
                summary["skipped"] = "内容过短"
                continue
            pieces = chunk_text(
                page.get("text") or "",
                chunk_size=self.config.chunk_size,
                overlap=self.config.chunk_overlap,
            )
            for idx, piece in enumerate(pieces):
                chunks.append({
                    "url": page.get("final_url") or page.get("url"),
                    "title": page.get("title") or page.get("url"),
                    "chunk_index": idx,
                    "text": piece,
                })

        hits = rank_chunks(query, chunks, top_k=top_k)
        if self.embed_fn is not None and hits:
            hits = self._rerank_with_embeddings(query, hits)
        elapsed_ms = int((time.time() - started) * 1000)
        result: Dict[str, Any] = {
            "ok": True,
            "query": query,
            "pages_fetched": sum(1 for p in page_summaries if p.get("ok")),
            "pages_failed": sum(1 for p in page_summaries if not p.get("ok")),
            "chunk_count": len(chunks),
            "hits": hits,
            "elapsed_ms": elapsed_ms,
        }
        if include_pages:
            result["pages"] = page_summaries
        return result

    def _rerank_with_embeddings(self, query: str, hits: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Optionally blend dense cosine similarity into BM25 scores."""
        try:
            texts = [str(h.get("text") or "")[:1200] for h in hits]
            vectors = self.embed_fn([query] + texts)  # type: ignore[misc]
            if not vectors or len(vectors) != len(hits) + 1:
                return hits
            qvec = vectors[0]
            weight = self.config.embed_weight

            def cosine(a: List[float], b: List[float]) -> float:
                if not a or not b or len(a) != len(b):
                    return 0.0
                num = sum(x * y for x, y in zip(a, b))
                na = math.sqrt(sum(x * x for x in a)) or 1.0
                nb = math.sqrt(sum(y * y for y in b)) or 1.0
                return num / (na * nb)

            blended = []
            for hit, vec in zip(hits, vectors[1:]):
                dense = max(0.0, cosine(qvec, vec))
                score = (1.0 - weight) * float(hit.get("score") or 0.0) + weight * dense
                hit = dict(hit)
                hit["dense_score"] = round(dense, 4)
                hit["score"] = round(score, 4)
                blended.append(hit)
            blended.sort(key=lambda h: h.get("score") or 0.0, reverse=True)
            for rank, hit in enumerate(blended, start=1):
                hit["rank"] = rank
            return blended
        except Exception:
            return hits

    # ------------------------------------------------------------------ AI search
    def ai_search(
        self,
        query: str,
        *,
        engines: Optional[Sequence[str]] = None,
        kinds: Optional[Sequence[str]] = None,
        rewrite: str = "ai",
        limit: Optional[int] = None,
        fetch_top: Optional[int] = None,
        top_k: int = 8,
        site: str = "",
        answer: Optional[bool] = None,
        intent: str = "",
        max_tokens: Optional[int] = None,
        chat_fn: Optional[Callable[..., str]] = None,
        include_pages: bool = False,
    ) -> Dict[str, Any]:
        """Search → fetch top hits → rank chunks → (optional) cite-backed answer."""
        started = time.time()
        original = _normalize_ws(query)
        if not original and not site:
            raise SearchRequestError("query 不能为空")
        if site:
            return self.site_search(
                site,
                original,
                engines=engines,
                max_pages=None,
                answer=answer,
                max_tokens=max_tokens,
                chat_fn=chat_fn,
            )
        chat = chat_fn if chat_fn is not None else self.chat_fn
        do_answer = bool(answer) if answer is not None else bool(chat is not None)
        max_tokens = _clamp_int(max_tokens, self.config.max_answer_tokens, 100, 4000)
        raw = self.search(original, engines=engines, kinds=kinds, limit=limit, rewrite=rewrite, intent=intent)
        results = raw["results"]
        fetch_n = _clamp_int(fetch_top, self.config.fetch_top_n, 0, 10)
        fetch_urls = [r["url"] for r in results if r.get("kind") != "magnet" and str(r.get("url") or "").startswith("http")][:fetch_n]
        crawl_result = self.crawl(fetch_urls, original, top_k=top_k, include_pages=True) if fetch_urls else {
            "hits": [], "pages_fetched": 0, "pages_failed": 0, "chunk_count": 0, "pages": [], "elapsed_ms": 0,
        }
        hits = crawl_result.get("hits") or []
        context_items = hits
        if not context_items:
            # Fall back to engine snippets so an answer can still be produced.
            context_items = [
                {
                    "id": idx,
                    "title": r.get("title") or r.get("url"),
                    "url": r.get("url") or "",
                    "text": r.get("snippet") or r.get("title") or "",
                    "score": r.get("score") or 0.0,
                }
                for idx, r in enumerate(results[:top_k], start=1)
                if r.get("snippet")
            ]
        answer_text = ""
        citations: List[Dict[str, Any]] = []
        answer_error = ""
        if do_answer and context_items:
            messages, citations = build_answer_messages(original, context_items)
            if chat is None:
                answer_error = "未配置 LLM（search.llm.base_url / model），无法生成摘要"
            else:
                try:
                    answer_text = str(chat(messages, temperature=0.2, max_tokens=max_tokens) or "").strip()
                except Exception as exc:
                    answer_error = str(exc)
        elapsed_ms = int((time.time() - started) * 1000)
        session_id = _new_id()
        record = {
            "ts": _now_iso(),
            "session_id": session_id,
            "query": original,
            "intent": intent,
            "variants": raw["variants"],
            "engines_ok": raw["engines_ok"],
            "errors": raw["errors"],
            "result_count": raw["count"],
            "top_urls": [r.get("url") for r in results[:5]],
            "pages_fetched": crawl_result.get("pages_fetched", 0),
            "hit_count": len(hits),
            "answer_chars": len(answer_text),
            "answer": answer_text[:1500],
            "elapsed_ms": elapsed_ms,
        }
        self._append_jsonl("sessions.jsonl", record)
        response: Dict[str, Any] = {
            "ok": bool(raw["ok"]) or bool(hits),
            "mode": "ai",
            "session_id": session_id,
            "query": original,
            "intent": intent,
            "variants": raw["variants"],
            "engines_ok": raw["engines_ok"],
            "engines_requested": raw["engines_requested"],
            "errors": raw["errors"],
            "result_count": raw["count"],
            "results": results,
            "pages_fetched": crawl_result.get("pages_fetched", 0),
            "pages_failed": crawl_result.get("pages_failed", 0),
            "hits": hits,
            "citations": citations,
            "answer": answer_text,
            "answer_error": answer_error,
            "elapsed_ms": elapsed_ms,
        }
        if include_pages:
            response["pages"] = crawl_result.get("pages") or []
        return response

    # ------------------------------------------------------------------ site deep search
    def _sitemap_urls(self, base_url: str, domain: str, max_urls: int = 300) -> List[str]:
        urls: List[str] = []
        candidates = [urllib.parse.urljoin(base_url, "sitemap.xml")]
        try:
            robots = self.fetcher.get(urllib.parse.urljoin(base_url, "robots.txt"), timeout=min(10.0, self.config.fetch_timeout_s))
            if robots.status == 200:
                for line in robots.text.splitlines():
                    if line.lower().startswith("sitemap:"):
                        loc = line.split(":", 1)[1].strip()
                        if loc.startswith("http"):
                            candidates.append(loc)
        except Exception:
            pass
        seen = set()
        queue = list(dict.fromkeys(candidates))
        while queue and len(urls) < max_urls:
            sitemap_url = queue.pop(0)
            if sitemap_url in seen:
                continue
            seen.add(sitemap_url)
            try:
                resp = self.fetcher.get(sitemap_url, timeout=min(12.0, self.config.fetch_timeout_s))
                if resp.status != 200:
                    continue
            except Exception:
                continue
            text = resp.text
            locs = re.findall(r"<loc>\s*(.*?)\s*</loc>", text, re.S | re.I)
            for loc in locs[:1000]:
                loc = loc.strip().replace("&amp;", "&")
                if not loc.startswith(("http://", "https://")):
                    continue
                host = (urllib.parse.urlsplit(loc).hostname or "").lower()
                if host == domain or host.endswith("." + domain):
                    if loc.endswith(".xml") or loc.endswith(".xml.gz"):
                        if len(queue) < 10 and loc not in seen:
                            queue.append(loc)
                    elif loc not in urls:
                        urls.append(loc)
                        if len(urls) >= max_urls:
                            break
        return urls

    def site_search(
        self,
        site: str,
        query: str = "",
        *,
        engines: Optional[Sequence[str]] = None,
        max_pages: Optional[int] = None,
        depth: int = 1,
        top_k: int = 8,
        answer: Optional[bool] = None,
        max_tokens: Optional[int] = None,
        chat_fn: Optional[Callable[..., str]] = None,
        include_pages: bool = False,
    ) -> Dict[str, Any]:
        """Deep search scoped to one website: engine ``site:`` + sitemap + crawl."""
        started = time.time()
        raw_site = str(site or "").strip()
        if not raw_site:
            raise SearchRequestError("site 不能为空")
        if not raw_site.startswith(("http://", "https://")):
            raw_site = "https://" + raw_site
        parsed = urllib.parse.urlsplit(raw_site)
        host = (parsed.hostname or "").lower()
        if not host:
            raise SearchRequestError(f"无法解析站点地址：{site}")
        domain = host[4:] if host.startswith("www.") else host
        prefix = parsed.path or "/"
        if not prefix.endswith("/"):
            prefix = prefix.rsplit("/", 1)[0] + "/"
        # Keep the port (and any non-default netloc) — a stripped netloc would hit :80/:443.
        base_url = f"{parsed.scheme}://{parsed.netloc}{prefix}"
        q = _normalize_ws(query)
        page_budget = _clamp_int(max_pages, 12, 1, 40)
        chat = chat_fn if chat_fn is not None else self.chat_fn
        do_answer = bool(answer) if answer is not None else bool(chat is not None and q)
        max_tokens = _clamp_int(max_tokens, self.config.max_answer_tokens, 100, 4000)

        candidates: List[str] = []
        candidate_seen = set()
        sources: Dict[str, int] = {"engine": 0, "sitemap": 0, "links": 0}
        errors: Dict[str, str] = {}

        def add_candidate(url: str, source: str) -> None:
            url = str(url or "").split("#", 1)[0].strip()
            if not url.startswith(("http://", "https://")):
                return
            link_host = (urllib.parse.urlsplit(url).hostname or "").lower()
            if not (link_host == domain or link_host.endswith("." + domain)):
                return
            key = normalize_url(url)
            if key in candidate_seen:
                return
            candidate_seen.add(key)
            candidates.append(url)
            sources[source] = sources.get(source, 0) + 1

        # 1) site: operator through the regular engines (bing / so360 understand it)
        try:
            engine_query = f"site:{domain} {q}".strip()
            engine_res = self.search(engine_query, engines=engines or None, limit=10)
            for item in engine_res.get("results") or []:
                add_candidate(item.get("url") or "", "engine")
            errors.update({f"engine:{k}": v for k, v in (engine_res.get("errors") or {}).items()})
        except Exception as exc:
            errors["engine"] = str(exc)

        # 2) sitemap discovery
        try:
            for url in self._sitemap_urls(base_url, domain, max_urls=300):
                add_candidate(url, "sitemap")
        except Exception as exc:
            errors["sitemap"] = str(exc)

        # 3) home page + same-domain links
        try:
            home = self.fetcher.get(base_url, timeout=self.config.fetch_timeout_s)
            if home.status == 200:
                add_candidate(base_url, "links")
                home_links = extract_links(home.text, base_url)
                terms = [t.lower() for t in re.split(r"\s+", q) if t.strip()]
                scored_links: List[Tuple[int, str]] = []
                for link_url, anchor in home_links:
                    link_host = (urllib.parse.urlsplit(link_url).hostname or "").lower()
                    if not (link_host == domain or link_host.endswith("." + domain)):
                        continue
                    haystack = (link_url + " " + anchor).lower()
                    score = sum(1 for term in terms if term and term in haystack)
                    scored_links.append((score, link_url))
                scored_links.sort(key=lambda pair: pair[0], reverse=True)
                for _, link_url in scored_links[:120]:
                    add_candidate(link_url, "links")
        except Exception as exc:
            errors["links"] = str(exc)

        # Rank candidates by keyword overlap in URL (when a query exists)
        if q:
            terms = tokenize(q)
            term_set = set(terms)

            def url_score(url: str) -> int:
                tokens = set(tokenize(urllib.parse.unquote(url)))
                return len(term_set & tokens)

            candidates.sort(key=url_score, reverse=True)

        selected = candidates[:page_budget]
        crawl_result = self.crawl(selected, q or domain, top_k=top_k, include_pages=True) if selected else {
            "hits": [], "pages": [], "pages_fetched": 0, "pages_failed": 0, "chunk_count": 0,
        }
        hits = crawl_result.get("hits") or []

        # If nothing matched and we still have budget, follow one more hop of on-domain links.
        if not hits and depth > 1 and len(selected) < page_budget:
            extra: List[str] = []
            for page in crawl_result.get("pages") or []:
                url = page.get("final_url") or page.get("url") or ""
                try:
                    resp = self.fetcher.get(url, timeout=self.config.fetch_timeout_s)
                    for link_url, _ in extract_links(resp.text, url):
                        key = normalize_url(link_url)
                        link_host = (urllib.parse.urlsplit(link_url).hostname or "").lower()
                        if (link_host == domain or link_host.endswith("." + domain)) and key not in candidate_seen:
                            candidate_seen.add(key)
                            extra.append(link_url)
                        if len(extra) >= (page_budget - len(selected)):
                            break
                except Exception:
                    continue
            if extra:
                crawl_result = self.crawl(selected + extra, q or domain, top_k=top_k, include_pages=True)
                hits = crawl_result.get("hits") or []
                selected = selected + extra

        answer_text = ""
        citations: List[Dict[str, Any]] = []
        answer_error = ""
        if do_answer and hits:
            messages, citations = build_answer_messages(q or f"总结 {domain} 的相关内容", hits)
            if chat is None:
                answer_error = "未配置 LLM（search.llm.base_url / model），无法生成摘要"
            else:
                try:
                    answer_text = str(chat(messages, temperature=0.2, max_tokens=max_tokens) or "").strip()
                except Exception as exc:
                    answer_error = str(exc)
        elapsed_ms = int((time.time() - started) * 1000)
        session_id = _new_id("site")
        record = {
            "ts": _now_iso(),
            "session_id": session_id,
            "mode": "site",
            "site": base_url,
            "query": q,
            "candidate_count": len(candidates),
            "pages_requested": len(selected),
            "pages_fetched": crawl_result.get("pages_fetched", 0),
            "hit_count": len(hits),
            "answer_chars": len(answer_text),
            "answer": answer_text[:1500],
            "elapsed_ms": elapsed_ms,
        }
        self._append_jsonl("sessions.jsonl", record)
        response: Dict[str, Any] = {
            "ok": True,
            "mode": "site",
            "session_id": session_id,
            "site": base_url,
            "domain": domain,
            "query": q,
            "candidate_count": len(candidates),
            "candidate_sources": sources,
            "pages_requested": len(selected),
            "pages_fetched": crawl_result.get("pages_fetched", 0),
            "pages_failed": crawl_result.get("pages_failed", 0),
            "chunk_count": crawl_result.get("chunk_count", 0),
            "hits": hits,
            "citations": citations,
            "answer": answer_text,
            "answer_error": answer_error,
            "errors": errors,
            "elapsed_ms": elapsed_ms,
        }
        if include_pages:
            response["pages"] = crawl_result.get("pages") or []
        return response

    # ------------------------------------------------------------------ feedback + history
    def feedback(
        self,
        query: str = "",
        *,
        intent: str = "info",
        rating: int = 0,
        comment: str = "",
        result_url: str = "",
        engine: str = "",
        source: str = "cli",
    ) -> Dict[str, Any]:
        """Record user feedback about what they are looking for (info/doc/file)."""
        intent_value = str(intent or "info").strip().lower()
        if intent_value not in ("info", "doc", "file", "other"):
            intent_value = "other"
        try:
            rating_value = int(rating or 0)
        except (TypeError, ValueError):
            rating_value = 0
        record = {
            "ts": _now_iso(),
            "query": _normalize_ws(query)[:300],
            "intent": intent_value,
            "rating": max(-1, min(5, rating_value)),
            "comment": str(comment or "").strip()[:500],
            "result_url": str(result_url or "").strip()[:500],
            "engine": str(engine or "").strip()[:60],
            "source": str(source or "cli").strip()[:40],
        }
        self._append_jsonl("feedback.jsonl", record)
        return {"ok": True, "count": self._count_lines("feedback.jsonl"), "record": record}

    def feedback_stats(self) -> Dict[str, Any]:
        records = self._read_jsonl("feedback.jsonl")
        intents: Counter = Counter()
        ratings: Counter = Counter()
        engines: Counter = Counter()
        for item in records:
            intents[str(item.get("intent") or "info")] += 1
            if item.get("engine"):
                engines[str(item["engine"])] += 1
            try:
                ratings[int(item.get("rating") or 0)] += 1
            except (TypeError, ValueError):
                pass
        return {
            "total": len(records),
            "by_intent": dict(intents),
            "by_rating": {str(k): v for k, v in ratings.items()},
            "by_engine": dict(engines),
            "recent": records[-5:],
        }

    def history(self, *, limit: int = 20) -> Dict[str, Any]:
        count = _clamp_int(limit, 20, 1, 200)
        records = self._read_jsonl("sessions.jsonl", limit=count)
        sessions = []
        for item in reversed(records):
            sessions.append({
                "ts": item.get("ts") or "",
                "session_id": item.get("session_id") or "",
                "mode": item.get("mode") or "ai",
                "query": item.get("query") or "",
                "site": item.get("site") or "",
                "result_count": item.get("result_count") or item.get("hit_count") or 0,
                "answer": str(item.get("answer") or "")[:400],
                "elapsed_ms": item.get("elapsed_ms") or 0,
            })
        return {"ok": True, "count": len(sessions), "total": self._count_lines("sessions.jsonl"), "sessions": sessions}

    # ------------------------------------------------------------------ status
    def _probe_llm(self) -> Dict[str, Any]:
        if not self.chat_fn or not (self.config.llm_base_url and self.config.llm_model):
            # chat_fn may come from the hub agent; report generic readiness
            return {"configured": bool(self.chat_fn), "model": self.config.llm_model, "base_url": self.config.llm_base_url}
        base = self.config.llm_base_url.rstrip("/")
        url = base if base.lower().endswith("/v1") else base + "/v1"
        try:
            request = urllib.request.Request(url + "/models", headers={"Accept": "application/json"})
            with urllib.request.urlopen(request, timeout=3.0) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            models = [str(m.get("id")) for m in (payload.get("data") or []) if isinstance(m, dict)]
            return {
                "configured": True,
                "base_url": self.config.llm_base_url,
                "model": self.config.llm_model,
                "ok": True,
                "model_listed": self.config.llm_model in models,
            }
        except Exception as exc:
            return {"configured": True, "base_url": self.config.llm_base_url, "model": self.config.llm_model, "ok": False, "error": str(exc)}

    def status(self, *, probe: bool = False) -> Dict[str, Any]:
        plugins = self.list_plugins()
        payload: Dict[str, Any] = {
            "ok": True,
            "enabled": True,
            "schema_version": SEARCH_SCHEMA_VERSION,
            "config": self.config.to_safe_dict(),
            "plugins": plugins,
            "plugin_count": len(plugins),
            "enabled_plugin_count": sum(1 for p in plugins if p.get("enabled")),
            "stats": {
                "sessions": self._count_lines("sessions.jsonl"),
                "feedback": self._count_lines("feedback.jsonl"),
            },
        }
        if probe:
            payload["llm_probe"] = self._probe_llm()
        return payload


# --------------------------------------------------------------------------- factory
def search_engine_from_hub_config(config: Any) -> Optional[SearchEngine]:
    """Build a :class:`SearchEngine` from ``HubConfig.search`` (None when disabled)."""
    raw = getattr(config, "search", None) or {}
    if not _parse_bool(raw.get("enabled"), False):
        return None
    cfg = SearchConfig.from_dict(raw, workspace=str(getattr(config, "workspace", "") or os.getcwd()))
    embed_fn = None
    if cfg.embed_backend_url and cfg.embed_model:
        embed_fn = OpenAIEmbedder(cfg.embed_backend_url, cfg.embed_model, cfg.embed_timeout_s)
    return SearchEngine(cfg, embed_fn=embed_fn)


# --------------------------------------------------------------------------- agent tools
def register_search_tools(
    registry: Any,
    engine: SearchEngine,
    *,
    workspace: Optional[Path] = None,
) -> Dict[str, Any]:
    """Register the AI Search agent tools on the hub tool registry."""
    from agent_tools import ToolError, ToolSpec  # local import to avoid cycles

    registered: List[str] = []

    def _list_param(args: Dict[str, Any], key: str) -> Optional[List[str]]:
        value = args.get(key)
        if isinstance(value, list):
            return [str(v).strip() for v in value if str(v).strip()]
        if isinstance(value, str) and value.strip():
            return [v.strip() for v in re.split(r"[,，\s]+", value) if v.strip()]
        return None

    def web_search(args: Dict[str, Any]) -> Dict[str, Any]:
        query = str(args.get("query") or args.get("q") or "").strip()
        if not query:
            raise ToolError("query 不能为空")
        try:
            return engine.search(
                query,
                engines=_list_param(args, "engines"),
                kinds=_list_param(args, "kinds"),
                limit=args.get("limit"),
                rewrite=str(args.get("rewrite") or "off"),
                intent=str(args.get("intent") or ""),
            )
        except SearchRequestError as exc:
            raise ToolError(str(exc)) from exc
        except SearchError as exc:
            raise ToolError(str(exc)) from exc

    registry.register(ToolSpec(
        name="web_search",
        description=(
            "用自研搜索插件（bing/so360/quark/baidu/duckduckgo/github/arxiv/hackernews/"
            "stackoverflow/limetorrents 等）做多引擎聚合搜索，返回去重融合后的结果列表。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索关键词"},
                "engines": {"type": "array", "items": {"type": "string"}, "description": "指定引擎子集（可选）"},
                "kinds": {"type": "array", "items": {"type": "string"}, "description": "按类型过滤：web / api / magnet"},
                "limit": {"type": "integer", "description": "每个引擎返回条数"},
                "rewrite": {"type": "string", "description": "改写模式：off / rule / ai"},
                "intent": {"type": "string", "description": "意图提示：info / doc / file"},
            },
            "required": ["query"],
        },
        handler=web_search,
        source="search",
        risk="read",
        connector="search",
    ))
    registered.append("web_search")

    def fetch_page(args: Dict[str, Any]) -> Dict[str, Any]:
        url = str(args.get("url") or "").strip()
        if not url:
            raise ToolError("url 不能为空")
        try:
            return engine.fetch_page(url, max_chars=args.get("max_chars"))
        except SearchRequestError as exc:
            raise ToolError(str(exc)) from exc
        except SearchError as exc:
            raise ToolError(str(exc)) from exc

    registry.register(ToolSpec(
        name="fetch_page",
        description="抓取一个网页并抽取正文（标题、描述、纯文本），供读取/摘要使用。",
        parameters={
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "http/https 地址"},
                "max_chars": {"type": "integer", "description": "最多返回字符数"},
            },
            "required": ["url"],
        },
        handler=fetch_page,
        source="search",
        risk="read",
        connector="search",
    ))
    registered.append("fetch_page")

    def ai_search(args: Dict[str, Any]) -> Dict[str, Any]:
        query = str(args.get("query") or args.get("q") or "").strip()
        site = str(args.get("site") or "").strip()
        if not query and not site:
            raise ToolError("query 或 site 至少提供一个")
        try:
            return engine.ai_search(
                query,
                engines=_list_param(args, "engines"),
                kinds=_list_param(args, "kinds"),
                rewrite=str(args.get("rewrite") or "ai"),
                limit=args.get("limit"),
                fetch_top=args.get("fetch_top"),
                top_k=args.get("top_k") or 8,
                site=site,
                answer=args.get("answer") if isinstance(args.get("answer"), bool) else None,
                intent=str(args.get("intent") or ""),
                max_tokens=args.get("max_tokens"),
            )
        except SearchRequestError as exc:
            raise ToolError(str(exc)) from exc
        except SearchError as exc:
            raise ToolError(str(exc)) from exc

    registry.register(ToolSpec(
        name="ai_search",
        description=(
            "AI 搜索：多引擎 + 改写召回 → 抓取排名靠前网页正文（边搜边爬）→ 分块排序 → "
            "由本地/已配置 LLM 生成带 [编号] 出处的回答。传 site 时只爬指定网站。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索问题或需求"},
                "site": {"type": "string", "description": "只搜索/爬取指定网站（可选）"},
                "engines": {"type": "array", "items": {"type": "string"}, "description": "指定引擎子集（可选）"},
                "kinds": {"type": "array", "items": {"type": "string"}, "description": "按类型过滤：web / api / magnet"},
                "rewrite": {"type": "string", "description": "改写模式：ai / rule / off"},
                "limit": {"type": "integer", "description": "每个引擎返回条数"},
                "fetch_top": {"type": "integer", "description": "抓取前 N 个结果页正文"},
                "top_k": {"type": "integer", "description": "返回排序后的分块数量"},
                "answer": {"type": "boolean", "description": "是否生成摘要回答"},
                "intent": {"type": "string", "description": "意图提示：info / doc / file"},
            },
            "required": ["query"],
        },
        handler=ai_search,
        source="search",
        risk="read",
        connector="search",
    ))
    registered.append("ai_search")

    def site_search(args: Dict[str, Any]) -> Dict[str, Any]:
        site = str(args.get("site") or args.get("url") or "").strip()
        query = str(args.get("query") or args.get("q") or "").strip()
        if not site:
            raise ToolError("site 不能为空")
        try:
            return engine.site_search(
                site,
                query,
                engines=_list_param(args, "engines"),
                max_pages=args.get("max_pages"),
                depth=_clamp_int(args.get("depth"), 1, 1, 3),
                top_k=args.get("top_k") or 8,
                answer=args.get("answer") if isinstance(args.get("answer"), bool) else None,
                max_tokens=args.get("max_tokens"),
            )
        except SearchRequestError as exc:
            raise ToolError(str(exc)) from exc
        except SearchError as exc:
            raise ToolError(str(exc)) from exc

    registry.register(ToolSpec(
        name="site_search",
        description=(
            "站内深度搜索：针对指定网站，结合 site: 运算符、sitemap 与同域链接爬取，"
            "边爬边按关键词排序，并可选生成带出处的总结。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "site": {"type": "string", "description": "站点地址或域名，如 https://docs.python.org 或 example.com"},
                "query": {"type": "string", "description": "站内要找的内容关键词（可选）"},
                "max_pages": {"type": "integer", "description": "最多抓取页面数，默认 12"},
                "depth": {"type": "integer", "description": "同域链接跟爬深度 1-3"},
                "top_k": {"type": "integer", "description": "返回分块数量"},
            },
            "required": ["site"],
        },
        handler=site_search,
        source="search",
        risk="read",
        connector="search",
    ))
    registered.append("site_search")

    def search_feedback(args: Dict[str, Any]) -> Dict[str, Any]:
        try:
            return engine.feedback(
                str(args.get("query") or ""),
                intent=str(args.get("intent") or "info"),
                rating=args.get("rating") or 0,
                comment=str(args.get("comment") or ""),
                result_url=str(args.get("result_url") or ""),
                engine=str(args.get("engine") or ""),
                source=str(args.get("source") or "agent"),
            )
        except SearchError as exc:
            raise ToolError(str(exc)) from exc

    registry.register(ToolSpec(
        name="search_feedback",
        description="记录用户的搜索反馈/需求（想找信息 info、文档 doc、文件 file，打分或备注）。",
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "相关搜索词或需求"},
                "intent": {"type": "string", "description": "info / doc / file / other"},
                "rating": {"type": "integer", "description": "-1 到 5 的满意度"},
                "comment": {"type": "string", "description": "补充说明或反馈内容"},
                "result_url": {"type": "string", "description": "反馈针对的结果链接（可选）"},
                "engine": {"type": "string", "description": "反馈针对的引擎（可选）"},
            },
            "required": [],
        },
        handler=search_feedback,
        source="search",
        risk="write",
        connector="search",
    ))
    registered.append("search_feedback")

    def search_history(args: Dict[str, Any]) -> Dict[str, Any]:
        return engine.history(limit=args.get("limit") or 20)

    registry.register(ToolSpec(
        name="search_history",
        description="查看最近的 AI 搜索历史记录（查询词、模式、结果数、回答摘要）。",
        parameters={
            "type": "object",
            "properties": {"limit": {"type": "integer", "description": "返回最近 N 条，默认 20"}},
            "required": [],
        },
        handler=search_history,
        source="search",
        risk="read",
        connector="search",
    ))
    registered.append("search_history")

    def search_plugins(args: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "ok": True,
            "plugins": engine.list_plugins(),
            "default_engines": list(engine.config.default_engines),
        }

    registry.register(ToolSpec(
        name="search_plugins",
        description="列出 AI 搜索子系统已内置的自研搜索插件（引擎/类型/地区/是否启用/是否实测）。",
        parameters={"type": "object", "properties": {}, "required": []},
        handler=search_plugins,
        source="search",
        risk="read",
        connector="search",
    ))
    registered.append("search_plugins")

    return {"ok": True, "registered": registered, "count": len(registered)}