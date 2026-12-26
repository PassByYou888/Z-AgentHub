#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Z-AgentHub RAG information support subsystem / RAG 信息支持子系统.

A stdlib-first retrieval-augmented generation (RAG) layer that plugs into the
hub runtime and the OpenAI-compatible relay:

- Ingestion: converts Word / PDF / HTML / CSV / Excel / PowerPoint / plain text
  into Markdown (Microsoft MarkItDown when installed, builtin fallbacks
  otherwise), chunks Markdown sections with overlap, and stores documents,
  chunks and vectors under the hub store directory.
- Embedding: an OpenAI-compatible ``/v1/embeddings`` backend (for example a
  local LM Studio embedding model running on GPU). When the backend is
  unreachable, ``embed_mode="auto"`` falls back to a deterministic hashed
  lexical embedding so the pipeline still works offline; searches degrade to
  BM25 when the dense vector cannot be computed.
- Retrieval: hybrid Chinese/English BM25 + dense cosine scoring with
  configurable ``alpha`` weight, plus a context formatter used for RAG answers.
- Wiring: ``rag_search`` / ``rag_ingest`` / ``rag_list_documents`` /
  ``rag_convert_document`` agent tools, ``/api/rag/*`` hub routes and
  ``/v1/rag/*`` relay routes.

Only the Python standard library is required. MarkItDown is an optional
dependency; install it with ``pip install "markitdown[all]"``.
"""

from __future__ import annotations

import hashlib
import html as html_lib
import json
import math
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple
from xml.etree import ElementTree

DEFAULT_STORE_SUBDIR = ".z_agenthub/rag"
DEFAULT_EMBED_MODEL = "text-embedding-nomic-embed-text-v1.5"
DEFAULT_EMBED_TIMEOUT_S = 120.0
DEFAULT_EMBED_BATCH_SIZE = 16
DEFAULT_CHUNK_SIZE = 800
DEFAULT_CHUNK_OVERLAP = 120
DEFAULT_TOP_K = 5
DEFAULT_ALPHA = 0.65
DEFAULT_MAX_CONTEXT_CHARS = 6000
DEFAULT_MAX_FILE_BYTES = 20 * 1024 * 1024
HASH_EMBED_MODEL = "hash-lexical-v1"
HASH_EMBED_DIM = 384
SCHEMA_VERSION = 1

TEXT_EXTENSIONS = (".md", ".markdown", ".txt", ".text", ".rst", ".log")
SUPPORTED_DOC_EXTENSIONS = (
    ".md", ".markdown", ".txt", ".text", ".rst", ".log",
    ".docx", ".doc", ".pdf", ".html", ".htm", ".csv", ".tsv",
    ".xlsx", ".xls", ".pptx", ".json", ".xml", ".epub",
)
SKIP_DIR_NAMES = {".git", ".z_agenthub", "__pycache__", "node_modules", "bin", "build", ".pytest_cache"}

_HEADING_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$")
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")
_TOKEN_RE = re.compile(r"[a-z0-9_]+|[\u4e00-\u9fff]+")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[。！？；.!?;])\s*|\n+")
_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200d\ufeff]")
_WS_RE = re.compile(r"[ \t]+")

BM25_K1 = 1.5
BM25_B = 0.75


class RagError(RuntimeError):
    """Raised when the RAG subsystem cannot fulfil a request."""


class RagRequestError(RagError):
    """Raised when the caller supplied invalid RAG arguments."""


# --------------------------------------------------------------------------- helpers
def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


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


def _env_first(env: Mapping[str, str], names: Tuple[str, ...]) -> str:
    for name in names:
        value = str(env.get(name) or "").strip()
        if value:
            return value
    return ""


def _resolve_path(anchor: Optional[Path], value: str) -> Optional[Path]:
    text = str(value or "").strip()
    if not text:
        return None
    path = Path(text).expanduser()
    if not path.is_absolute() and anchor is not None:
        path = anchor / path
    try:
        return path.resolve()
    except OSError:
        return path


def _is_within(path: Path, root: Optional[Path]) -> bool:
    if root is None:
        return False
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except (ValueError, OSError):
        return False


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def _read_text_file(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "gb18030", "utf-16"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _normalize_text(text: str) -> str:
    value = _ZERO_WIDTH_RE.sub("", str(text or ""))
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    lines = []
    for line in value.split("\n"):
        lines.append(_WS_RE.sub(" ", line).rstrip())
    # collapse 3+ blank lines
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


# ------------------------------------------------------------------- markdown convert
class _HtmlTextExtractor(HTMLParser):
    """Very small HTML -> Markdown-ish text extractor used as a stdlib fallback."""

    _BLOCK_TAGS = {"p", "div", "section", "article", "main", "header", "footer", "tr", "li", "table"}
    _HEADINGS = {"h1": "# ", "h2": "## ", "h3": "### ", "h4": "#### ", "h5": "##### ", "h6": "###### "}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: List[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        tag = tag.lower()
        if tag in ("script", "style", "noscript"):
            self._skip_depth += 1
            return
        if tag in self._HEADINGS:
            self.parts.append("\n\n" + self._HEADINGS[tag])
        elif tag in ("br",):
            self.parts.append("\n")
        elif tag in ("p", "div", "section", "article", "li", "tr", "blockquote"):
            self.parts.append("\n\n")
        elif tag == "td" or tag == "th":
            self.parts.append(" | ")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in ("script", "style", "noscript"):
            self._skip_depth = max(0, self._skip_depth - 1)
        elif tag in self._HEADINGS or tag in self._BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0 and data:
            self.parts.append(data)


def _builtin_html_to_markdown(text: str) -> str:
    parser = _HtmlTextExtractor()
    parser.feed(text)
    out = "".join(parser.parts)
    out = re.sub(r"[ \t]+\n", "\n", out)
    out = re.sub(r"\n{3,}", "\n\n", out)
    return html_lib.unescape(out).strip()


def _builtin_docx_to_markdown(path: Path) -> str:
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with zipfile.ZipFile(path) as archive:
        try:
            xml_bytes = archive.read("word/document.xml")
        except KeyError as exc:
            raise RagError("docx 缺少 word/document.xml，无法解析") from exc
    root = ElementTree.fromstring(xml_bytes)
    lines: List[str] = []
    for para in root.iter(ns + "p"):
        style = ""
        ppr = para.find(ns + "pPr")
        if ppr is not None:
            pstyle = ppr.find(ns + "pStyle")
            if pstyle is not None:
                style = str(pstyle.attrib.get(ns + "val") or "")
        chunks: List[str] = []
        for node in para.iter():
            if node.tag == ns + "t" and node.text:
                chunks.append(node.text)
            elif node.tag == ns + "tab":
                chunks.append("\t")
            elif node.tag == ns + "br":
                chunks.append("\n")
        text = "".join(chunks).strip()
        if not text:
            continue
        lowered = style.lower()
        match = re.search(r"heading\s*(\d+)", lowered) or re.fullmatch(r"h(\d)", lowered)
        if match:
            level = max(1, min(6, int(match.group(1))))
            lines.append("#" * level + " " + text)
        elif lowered in ("title",):
            lines.append("# " + text)
        else:
            lines.append(text)
        lines.append("")
    return "\n".join(lines).strip()


def _builtin_pdf_to_text(path: Path) -> str:
    """Last-resort literal-string extraction from simple text PDFs."""
    raw = path.read_bytes()
    parts: List[str] = []
    for match in re.finditer(rb"\((?:\\.|[^()\\])*\)\s*Tj", raw):
        literal = match.group(0)
        inner = literal[1:literal.rfind(b")")]
        inner = inner.replace(b"\\(", b"(").replace(b"\\)", b")").replace(b"\\\\", b"\\")
        try:
            parts.append(inner.decode("latin-1", errors="replace"))
        except Exception:
            continue
    return " ".join(parts).strip()


def _builtin_json_to_markdown(text: str) -> str:
    try:
        data = json.loads(text)
    except Exception:
        return "```json\n" + text.strip() + "\n```"
    pretty = json.dumps(data, ensure_ascii=False, indent=2)
    return "```json\n" + pretty + "\n```"


def _builtin_convert(path: Path) -> Tuple[str, str]:
    """Builtin fallback converter; returns (markdown, converter_name)."""
    suffix = path.suffix.lower()
    if suffix in TEXT_EXTENSIONS:
        return _read_text_file(path), "text-passthrough"
    if suffix in (".html", ".htm"):
        return _builtin_html_to_markdown(_read_text_file(path)), "builtin-html"
    if suffix == ".docx":
        return _builtin_docx_to_markdown(path), "builtin-docx"
    if suffix == ".pdf":
        return _builtin_pdf_to_text(path), "builtin-pdf"
    if suffix == ".json":
        return _builtin_json_to_markdown(_read_text_file(path)), "builtin-json"
    if suffix in (".csv", ".tsv"):
        return _read_text_file(path), "text-passthrough"
    if suffix in (".xml",):
        return "```xml\n" + _read_text_file(path).strip() + "\n```", "text-passthrough"
    # try text decode for unknown formats
    try:
        return _read_text_file(path), "text-best-effort"
    except Exception as exc:
        raise RagError(f"不支持的文件类型：{suffix or '无扩展名'}（{exc}）") from exc


_markitdown_state: Dict[str, Any] = {"checked": False, "available": False, "version": "", "error": ""}


def markitdown_info(refresh: bool = False) -> Dict[str, Any]:
    """Return MarkItDown availability information (imported lazily and cached)."""
    if _markitdown_state["checked"] and not refresh:
        return dict(_markitdown_state)
    state: Dict[str, Any] = {"checked": True, "available": False, "version": "", "error": ""}
    try:
        import markitdown  # type: ignore

        version = ""
        try:
            from importlib.metadata import version as _pkg_version

            version = _pkg_version("markitdown")
        except Exception:
            version = str(getattr(markitdown, "__version__", "") or "")
        state["available"] = True
        state["version"] = version
    except Exception as exc:  # pragma: no cover - depends on environment
        state["error"] = str(exc)
    _markitdown_state.update(state)
    return dict(state)


def _markitdown_convert(path: Path) -> str:
    from markitdown import MarkItDown  # type: ignore

    try:
        converter = MarkItDown(enable_plugins=False)
    except TypeError:  # older releases
        converter = MarkItDown()
    result = converter.convert(str(path))
    text = getattr(result, "text_content", None)
    if text is None:
        text = str(result or "")
    return str(text)


def convert_to_markdown(path: Any, *, use_markitdown: bool = True) -> Dict[str, Any]:
    """Convert one document into Markdown.

    Markdown / plain text files pass through unchanged. Office / PDF / HTML
    formats go through Microsoft MarkItDown when available, falling back to the
    builtin converters otherwise. Returns a dict with ``markdown``, ``converter``,
    ``title``, ``chars`` and ``warnings``.
    """
    p = Path(str(path)).expanduser()
    if not p.exists() or not p.is_file():
        raise RagRequestError(f"文档不存在：{path}")
    size = p.stat().st_size
    if size <= 0:
        raise RagRequestError(f"文档为空：{path}")
    suffix = p.suffix.lower()
    warnings: List[str] = []
    converter = ""

    if suffix in (".md", ".markdown"):
        markdown = _read_text_file(p)
        converter = "markdown-passthrough"
    elif suffix in (".txt", ".text", ".rst", ".log"):
        markdown = _read_text_file(p)
        converter = "text-passthrough"
    elif use_markitdown and markitdown_info().get("available"):
        try:
            markdown = _markitdown_convert(p)
            version = markitdown_info().get("version") or ""
            converter = f"markitdown {version}".strip()
        except Exception as exc:
            warnings.append(f"MarkItDown 转换失败，改用内置转换器：{exc}")
            markdown, converter = _builtin_convert(p)
    else:
        if use_markitdown:
            warnings.append("未安装 MarkItDown，使用内置转换器")
        markdown, converter = _builtin_convert(p)

    markdown = _normalize_text(markdown)
    if not markdown:
        raise RagRequestError(f"转换结果为空：{path}")
    return {
        "ok": True,
        "markdown": markdown,
        "converter": converter,
        "title": extract_title(markdown, p.stem),
        "chars": len(markdown),
        "bytes": len(markdown.encode("utf-8")),
        "warnings": warnings,
    }


def extract_title(markdown: str, fallback: str = "Untitled") -> str:
    for line in str(markdown or "").split("\n"):
        match = _HEADING_RE.match(line)
        if match and len(match.group(1)) == 1:
            title = _clean_inline(match.group(2))
            if title:
                return title[:120]
    for line in str(markdown or "").split("\n"):
        stripped = _clean_inline(line)
        if stripped:
            return stripped[:80]
    return fallback


def _clean_inline(text: str) -> str:
    value = str(text or "").strip()
    value = re.sub(r"[`*_~]+", "", value)
    return value.strip()


# -------------------------------------------------------------------------- chunking
def _split_fragments(body: str, chunk_size: int) -> List[str]:
    """Split a section body into fragments each <= chunk_size characters."""
    fragments: List[str] = []
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
    for para in paragraphs:
        if len(para) <= chunk_size:
            fragments.append(para)
            continue
        for sentence in _SENTENCE_SPLIT_RE.split(para):
            sentence = sentence.strip()
            if not sentence:
                continue
            if len(sentence) <= chunk_size:
                fragments.append(sentence)
                continue
            step = max(1, chunk_size)
            for start in range(0, len(sentence), step):
                piece = sentence[start:start + step].strip()
                if piece:
                    fragments.append(piece)
    return fragments


def _pack_fragments(fragments: List[str], chunk_size: int, overlap: int) -> List[str]:
    chunks: List[str] = []
    current = ""
    for fragment in fragments:
        if not current:
            current = fragment
            continue
        if len(current) + 1 + len(fragment) <= chunk_size:
            current = current + "\n" + fragment
            continue
        chunks.append(current)
        tail = ""
        if overlap > 0 and len(current) > overlap:
            tail = current[-overlap:]
            boundary = tail.find("\n")
            if 0 <= boundary < len(tail) - 1:
                tail = tail[boundary + 1:]
            tail = tail.strip()
        current = (tail + "\n" + fragment).strip() if tail else fragment
        if len(current) > chunk_size:
            current = current[-chunk_size:].strip()
    if current:
        chunks.append(current)
    return chunks


def chunk_markdown(
    markdown: str,
    *,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> List[Dict[str, Any]]:
    """Split Markdown into overlapping chunks that keep their heading path."""
    text = _normalize_text(markdown)
    if not text:
        return []
    chunk_size = _clamp_int(chunk_size, DEFAULT_CHUNK_SIZE, 100, 8000)
    chunk_overlap = _clamp_int(chunk_overlap, DEFAULT_CHUNK_OVERLAP, 0, max(0, chunk_size - 50))

    lines = text.split("\n")
    sections: List[Tuple[str, str]] = []
    stack: List[Tuple[int, str]] = []
    heading_path = ""
    buffer: List[str] = []

    def flush() -> None:
        body = "\n".join(buffer).strip()
        if body:
            sections.append((heading_path, body))

    for line in lines:
        match = _HEADING_RE.match(line)
        if match:
            flush()
            buffer = []
            level = len(match.group(1))
            title = _clean_inline(match.group(2))
            while stack and stack[-1][0] >= level:
                stack.pop()
            if title:
                stack.append((level, title))
            heading_path = " > ".join(item[1] for item in stack)
        else:
            buffer.append(line)
    flush()

    chunks: List[Dict[str, Any]] = []
    seq = 0
    for heading, body in sections:
        # strip a duplicated leading H1 line inside the first section body
        pieces = _pack_fragments(_split_fragments(body, chunk_size), chunk_size, chunk_overlap)
        for piece in pieces:
            piece = piece.strip()
            if len(piece) < 2:
                continue
            chunks.append({
                "seq": seq,
                "heading": heading,
                "text": piece,
                "chars": len(piece),
            })
            seq += 1
    return chunks


# ------------------------------------------------------------------- embedding layer
def tokenize(text: str) -> List[str]:
    """Tokenize mixed Chinese / Latin text into BM25 terms."""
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


def hash_embed(text: str, dim: int = HASH_EMBED_DIM) -> List[float]:
    """Deterministic hashed lexical embedding used when no embed backend exists."""
    vector = [0.0] * dim
    counts = Counter(tokenize(text))
    if not counts:
        counts = Counter({str(text or "").strip().lower()[:1] or "_": 1})
    for token, count in counts.items():
        digest = hashlib.md5(token.encode("utf-8")).digest()
        bucket = int.from_bytes(digest[:4], "little") % dim
        sign = 1.0 if digest[4] & 1 else -1.0
        vector[bucket] += sign * (1.0 + math.log(count))
    norm = math.sqrt(sum(v * v for v in vector)) or 1.0
    return [v / norm for v in vector]


def _normalize_vector(vector: Iterable[float]) -> List[float]:
    values = [float(v) for v in vector]
    norm = math.sqrt(sum(v * v for v in values)) or 1.0
    return [v / norm for v in values]


def _dot(a: List[float], b: List[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    return float(sum(x * y for x, y in zip(a, b)))


def _embedding_url(base_url: str) -> str:
    text = str(base_url or "").strip().rstrip("/")
    if not text:
        return ""
    parsed = urllib.parse.urlsplit(text)
    path = (parsed.path or "").rstrip("/")
    if path.endswith("/v1"):
        return text + "/embeddings"
    if path.endswith("/embeddings"):
        return text
    return text + "/v1/embeddings"


class EmbeddingClient:
    """Minimal stdlib OpenAI-compatible ``/v1/embeddings`` client."""

    def __init__(self, base_url: str, model: str, timeout_s: float = DEFAULT_EMBED_TIMEOUT_S) -> None:
        self.base_url = str(base_url or "").strip().rstrip("/")
        self.model = str(model or "").strip() or DEFAULT_EMBED_MODEL
        self.timeout_s = max(5.0, float(timeout_s or DEFAULT_EMBED_TIMEOUT_S))
        self.url = _embedding_url(self.base_url)

    @property
    def configured(self) -> bool:
        return bool(self.url)

    @staticmethod
    def _models_url(base_url: str) -> str:
        text = str(base_url or "").strip().rstrip("/")
        if not text:
            return ""
        return text if text.lower().endswith("/v1") else text + "/v1"

    def _request(self, method: str, url: str, payload: Optional[Dict[str, Any]], timeout: float) -> Dict[str, Any]:
        data = None
        headers = {"Accept": "application/json"}
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        request = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", errors="replace")[:300]
            except Exception:
                detail = ""
            raise RagError(f"embedding 后端返回 HTTP {exc.code}：{detail or exc.reason}") from exc
        except urllib.error.URLError as exc:
            raise RagError(f"无法连接 embedding 后端：{exc.reason}") from exc
        except TimeoutError as exc:
            raise RagError(f"embedding 后端请求超时（{self.timeout_s}s）") from exc
        if not raw:
            return {}
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            raise RagError(f"embedding 后端返回的不是合法 JSON：{exc}") from exc
        if not isinstance(parsed, dict):
            raise RagError("embedding 后端返回的 JSON 顶层必须是对象")
        return parsed

    def probe(self) -> Dict[str, Any]:
        if not self.configured:
            return {"ok": False, "configured": False, "error": "未配置 embed_backend_url"}
        url = self._models_url(self.base_url) + "/models"
        try:
            data = self._request("GET", url, None, 3.0)
        except RagError as exc:
            return {"ok": False, "configured": True, "model": self.model, "error": str(exc)}
        models = [str(item.get("id")) for item in (data.get("data") or []) if isinstance(item, dict) and item.get("id")]
        return {
            "ok": True,
            "configured": True,
            "model": self.model,
            "models": models,
            "model_listed": self.model in models,
        }

    def embed(self, texts: List[str], *, batch_size: int = DEFAULT_EMBED_BATCH_SIZE) -> List[List[float]]:
        if not self.configured:
            raise RagError("embedding 后端未配置（rag.embed_backend_url 为空）")
        items = [str(t or "") for t in texts]
        if not items:
            return []
        vectors: List[List[float]] = []
        size = max(1, min(64, int(batch_size or DEFAULT_EMBED_BATCH_SIZE)))
        for start in range(0, len(items), size):
            batch = items[start:start + size]
            payload = {"model": self.model, "input": batch}
            data = self._request("POST", self.url, payload, self.timeout_s)
            rows = data.get("data") or []
            if not isinstance(rows, list) or len(rows) != len(batch):
                raise RagError(
                    f"embedding 后端返回条数不匹配：请求 {len(batch)} 条，返回 {len(rows) if isinstance(rows, list) else 0} 条"
                )
            ordered: List[Optional[List[float]]] = [None] * len(batch)
            for row in rows:
                if not isinstance(row, dict) or "embedding" not in row:
                    raise RagError("embedding 响应缺少 embedding 字段")
                index = row.get("index")
                if not isinstance(index, int) or index < 0 or index >= len(batch):
                    index = ordered.index(None) if None in ordered else 0
                ordered[index] = _normalize_vector(row["embedding"])
            if any(item is None for item in ordered):
                raise RagError("embedding 响应缺少部分 index 结果")
            vectors.extend([item for item in ordered if item is not None])
        return vectors


# ------------------------------------------------------------------------- config
@dataclass
class RagConfig:
    enabled: bool = False
    store_dir: str = ""
    embed_backend_url: str = ""
    embed_model: str = DEFAULT_EMBED_MODEL
    embed_mode: str = "auto"  # auto | openai | hash
    embed_timeout_s: float = DEFAULT_EMBED_TIMEOUT_S
    embed_batch_size: int = DEFAULT_EMBED_BATCH_SIZE
    chunk_size: int = DEFAULT_CHUNK_SIZE
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP
    top_k: int = DEFAULT_TOP_K
    alpha: float = DEFAULT_ALPHA
    hybrid: bool = True
    max_context_chars: int = DEFAULT_MAX_CONTEXT_CHARS
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES
    allow_outside_workspace: bool = False
    use_markitdown: bool = True
    workspace: str = ""

    @classmethod
    def from_dict(
        cls,
        data: Optional[Dict[str, Any]],
        *,
        base_dir: Optional[Path] = None,
        workspace: Optional[Path] = None,
        env: Optional[Mapping[str, str]] = None,
    ) -> "RagConfig":
        raw: Dict[str, Any] = dict(data or {})
        env_map = env if env is not None else os.environ

        embed_url = str(raw.get("embed_backend_url") or "").strip() or _env_first(
            env_map, ("Z_AGENTHUB_RAG_EMBED_BACKEND_URL",)
        )
        embed_model = str(raw.get("embed_model") or "").strip() or _env_first(
            env_map, ("Z_AGENTHUB_RAG_EMBED_MODEL",)
        ) or DEFAULT_EMBED_MODEL
        embed_mode = str(raw.get("embed_mode") or "auto").strip().lower()
        if embed_mode not in ("auto", "openai", "hash"):
            embed_mode = "auto"

        store_dir = str(raw.get("store_dir") or "").strip() or _env_first(
            env_map, ("Z_AGENTHUB_RAG_STORE_DIR",)
        ) or DEFAULT_STORE_SUBDIR
        anchor = workspace or base_dir or Path.cwd()
        resolved_store = _resolve_path(anchor, store_dir) or (anchor / DEFAULT_STORE_SUBDIR)
        anchor_workspace = workspace if workspace is not None else base_dir

        if "enabled" in raw:
            enabled = _parse_bool(raw.get("enabled"), False)
        else:
            enabled = bool(embed_url or raw.get("store_dir"))

        chunk_size = _clamp_int(raw.get("chunk_size"), DEFAULT_CHUNK_SIZE, 100, 8000)
        chunk_overlap = _clamp_int(raw.get("chunk_overlap"), DEFAULT_CHUNK_OVERLAP, 0, max(0, chunk_size - 50))

        return cls(
            enabled=enabled,
            store_dir=str(resolved_store),
            embed_backend_url=embed_url,
            embed_model=embed_model,
            embed_mode=embed_mode,
            embed_timeout_s=float(raw.get("embed_timeout_s") or DEFAULT_EMBED_TIMEOUT_S),
            embed_batch_size=_clamp_int(raw.get("embed_batch_size"), DEFAULT_EMBED_BATCH_SIZE, 1, 64),
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            top_k=_clamp_int(raw.get("top_k"), DEFAULT_TOP_K, 1, 50),
            alpha=_clamp_float(raw.get("alpha"), DEFAULT_ALPHA, 0.0, 1.0),
            hybrid=_parse_bool(raw.get("hybrid"), True),
            max_context_chars=_clamp_int(raw.get("max_context_chars"), DEFAULT_MAX_CONTEXT_CHARS, 500, 60000),
            max_file_bytes=_clamp_int(raw.get("max_file_bytes"), DEFAULT_MAX_FILE_BYTES, 1024, 200 * 1024 * 1024),
            allow_outside_workspace=_parse_bool(raw.get("allow_outside_workspace"), False),
            use_markitdown=_parse_bool(raw.get("use_markitdown"), True),
            workspace=str(anchor_workspace) if anchor_workspace is not None else "",
        )


# ---------------------------------------------------------------------- RAG index
class RagIndex:
    """File-backed RAG store: documents + chunks + vectors + hybrid search."""

    def __init__(self, config: RagConfig) -> None:
        self.config = config
        self.store_dir = Path(config.store_dir).expanduser()
        self.workspace = Path(config.workspace).expanduser() if config.workspace else None
        self.documents_path = self.store_dir / "documents.json"
        self.chunks_path = self.store_dir / "chunks.jsonl"
        self.embeddings_path = self.store_dir / "embeddings.jsonl"
        self.meta_path = self.store_dir / "meta.json"
        self.converted_dir = self.store_dir / "converted"
        self.embedder = EmbeddingClient(
            config.embed_backend_url, config.embed_model, config.embed_timeout_s
        )
        self._lock = threading.RLock()
        self._loaded = False
        self._docs: Dict[str, Dict[str, Any]] = {}
        self._doc_order: List[str] = []
        self._chunks: List[Dict[str, Any]] = []
        self._vectors: Dict[str, List[float]] = {}
        self._meta: Dict[str, Any] = {}
        self._sparse_cache: Dict[str, Any] = {"ready": False}
        self._file_stamp: Tuple[Any, ...] = ()

    # ------------------------------------------------------------------ storage
    def _empty_meta(self) -> Dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "embedding": {"model": "", "dim": 0, "mode": ""},
            "chunk_size": self.config.chunk_size,
            "chunk_overlap": self.config.chunk_overlap,
            "created_at": "",
            "updated_at": "",
        }

    def _disk_stamp(self) -> Tuple[Any, ...]:
        """Cheap fingerprint of the store files, used to detect writes from other processes."""
        stamp: List[Any] = []
        for path in (self.documents_path, self.chunks_path, self.embeddings_path, self.meta_path):
            try:
                info = path.stat()
                stamp.append((info.st_mtime_ns, info.st_size))
            except OSError:
                stamp.append(None)
        return tuple(stamp)

    def _ensure_loaded(self) -> None:
        with self._lock:
            if self._loaded:
                if self._disk_stamp() == self._file_stamp:
                    return
                # Another process (Hub / relay) wrote the store: reload from disk.
                self._loaded = False
            docs: Dict[str, Dict[str, Any]] = {}
            order: List[str] = []
            chunks: List[Dict[str, Any]] = []
            vectors: Dict[str, List[float]] = {}
            meta = self._empty_meta()
            if self.documents_path.exists():
                try:
                    raw_docs = json.loads(self.documents_path.read_text(encoding="utf-8"))
                except Exception as exc:
                    raise RagError(f"读取 documents.json 失败：{exc}") from exc
                for item in raw_docs if isinstance(raw_docs, list) else []:
                    if isinstance(item, dict) and item.get("doc_id"):
                        doc_id = str(item["doc_id"])
                        docs[doc_id] = item
                        order.append(doc_id)
            if self.chunks_path.exists():
                for line in self.chunks_path.read_text(encoding="utf-8").splitlines():
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        item = json.loads(line)
                    except Exception:
                        continue
                    if isinstance(item, dict) and item.get("id"):
                        chunks.append(item)
            if self.embeddings_path.exists():
                for line in self.embeddings_path.read_text(encoding="utf-8").splitlines():
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        item = json.loads(line)
                    except Exception:
                        continue
                    if isinstance(item, dict) and item.get("id") and isinstance(item.get("v"), list):
                        vectors[str(item["id"])] = [float(x) for x in item["v"]]
            if self.meta_path.exists():
                try:
                    stored = json.loads(self.meta_path.read_text(encoding="utf-8"))
                    if isinstance(stored, dict):
                        meta.update(stored)
                except Exception:
                    pass
            self._docs = docs
            self._doc_order = order
            self._chunks = chunks
            self._vectors = vectors
            self._meta = meta
            self._sparse_cache = {"ready": False}
            self._loaded = True
            self._file_stamp = self._disk_stamp()

    def _save(self) -> None:
        self.store_dir.mkdir(parents=True, exist_ok=True)
        docs_list = [self._docs[doc_id] for doc_id in self._doc_order if doc_id in self._docs]
        _atomic_write_text(self.documents_path, json.dumps(docs_list, ensure_ascii=False, indent=2) + "\n")
        chunk_lines = [json.dumps(item, ensure_ascii=False) for item in self._chunks]
        _atomic_write_text(self.chunks_path, "\n".join(chunk_lines) + ("\n" if chunk_lines else ""))
        vector_lines = []
        for item in self._chunks:
            chunk_id = item.get("id")
            if chunk_id in self._vectors:
                vector_lines.append(json.dumps({"id": chunk_id, "v": self._vectors[chunk_id]}, ensure_ascii=False))
        _atomic_write_text(self.embeddings_path, "\n".join(vector_lines) + ("\n" if vector_lines else ""))
        self._meta["chunk_size"] = self.config.chunk_size
        self._meta["chunk_overlap"] = self.config.chunk_overlap
        self._meta["updated_at"] = _now_iso()
        if not self._meta.get("created_at"):
            self._meta["created_at"] = self._meta["updated_at"]
        _atomic_write_text(self.meta_path, json.dumps(self._meta, ensure_ascii=False, indent=2) + "\n")
        self._file_stamp = self._disk_stamp()

    def _invalidate(self) -> None:
        self._sparse_cache = {"ready": False}

    # ------------------------------------------------------------------ embedding
    def current_embedding(self) -> Tuple[str, int, str]:
        """Return the (model_tag, dim, mode) that new vectors would use now."""
        mode = self.config.embed_mode
        if mode == "hash" or (mode == "auto" and not self.embedder.configured):
            return HASH_EMBED_MODEL, HASH_EMBED_DIM, "hash"
        return self.config.embed_model, 0, "openai"

    def _embed_texts(self, texts: List[str]) -> Tuple[List[List[float]], str, int, List[str]]:
        """Embed texts with the configured strategy; returns (vectors, model, dim, warnings)."""
        warnings: List[str] = []
        if not texts:
            return [], "", 0, warnings
        mode = self.config.embed_mode
        if mode != "hash" and self.embedder.configured:
            try:
                vectors = self.embedder.embed(texts, batch_size=self.config.embed_batch_size)
                dim = len(vectors[0]) if vectors else 0
                return vectors, self.config.embed_model, dim, warnings
            except RagError as exc:
                if mode == "openai":
                    raise
                warnings.append(f"embedding 后端不可用，改用本地哈希向量：{exc}")
        if mode == "openai":
            raise RagError("embed_mode=openai 但 embed_backend_url 未配置")
        vectors = [hash_embed(text, HASH_EMBED_DIM) for text in texts]
        return vectors, HASH_EMBED_MODEL, HASH_EMBED_DIM, warnings

    def _index_embedding(self) -> Tuple[str, int]:
        meta = self._meta.get("embedding") or {}
        return str(meta.get("model") or ""), int(meta.get("dim") or 0)

    def _check_embedding_compatible(self) -> Tuple[str, int, str]:
        """Return (model, dim, mode) to use for ingestion, refusing a model switch."""
        existing_model, existing_dim = self._index_embedding()
        mode = self.config.embed_mode
        if existing_model:
            # A stored index exists; the current config must produce the same space.
            if existing_model == HASH_EMBED_MODEL:
                if mode == "hash" or (mode == "auto" and not self.embedder.configured):
                    return HASH_EMBED_MODEL, existing_dim or HASH_EMBED_DIM, "hash"
                raise RagRequestError(
                    "索引当前使用哈希向量（embedding 后端不可用时的降级结果），"
                    "现配置了 embedding 后端；请先调用 /api/rag/reindex 重建向量"
                )
            if mode == "hash":
                raise RagRequestError(
                    "索引使用 embedding 模型向量，当前配置 embed_mode=hash；"
                    "请先调用 /api/rag/reindex 或把 embed_mode 改回 auto/openai"
                )
            if not self.embedder.configured:
                raise RagRequestError("索引使用 embedding 模型向量，但当前未配置 embed_backend_url")
            if self.config.embed_model != existing_model:
                raise RagRequestError(
                    f"embedding 模型已从 {existing_model} 变为 {self.config.embed_model}；"
                    "请先调用 /api/rag/reindex 重建向量"
                )
            return existing_model, existing_dim, "openai"
        # No index yet: detect the space by a probe embedding in ingest.
        return "", 0, ""

    # ---------------------------------------------------------------------- status
    def stats(self) -> Dict[str, Any]:
        with self._lock:
            self._ensure_loaded()
            total_chars = sum(int(item.get("chars") or 0) for item in self._chunks)
            model, dim = self._index_embedding()
            return {
                "documents": len(self._docs),
                "chunks": len(self._chunks),
                "chars": total_chars,
                "vectors": len(self._vectors),
                "embedding_model": model,
                "embedding_dim": dim,
                "embedding_mode": str((self._meta.get("embedding") or {}).get("mode") or ""),
                "created_at": str(self._meta.get("created_at") or ""),
                "updated_at": str(self._meta.get("updated_at") or ""),
            }

    def status(self, *, probe: bool = True) -> Dict[str, Any]:
        stats = self.stats()
        info = markitdown_info()
        indexed_model, indexed_dim = stats["embedding_model"], stats["embedding_dim"]
        configured_model = self.config.embed_model if self.config.embed_mode != "hash" else HASH_EMBED_MODEL
        compatible = True
        if indexed_model:
            if self.config.embed_mode == "hash":
                compatible = indexed_model == HASH_EMBED_MODEL
            else:
                compatible = indexed_model == self.config.embed_model
        payload: Dict[str, Any] = {
            "ok": True,
            "enabled": True,
            "store_dir": str(self.store_dir),
            "chunk_size": self.config.chunk_size,
            "chunk_overlap": self.config.chunk_overlap,
            "top_k": self.config.top_k,
            "alpha": self.config.alpha,
            "hybrid": self.config.hybrid,
            "allow_outside_workspace": self.config.allow_outside_workspace,
            "stats": stats,
            "embedding": {
                "configured": self.embedder.configured,
                "base_url": self.embedder.base_url,
                "model": self.config.embed_model,
                "mode": self.config.embed_mode,
                "index_model": indexed_model,
                "dim": indexed_dim,
                "compatible": compatible,
                "warning": "" if compatible else "embedding 配置与索引不一致，需要 reindex",
            },
            "converter": {
                "markitdown": {"available": bool(info.get("available")), "version": info.get("version") or ""},
                "use_markitdown": self.config.use_markitdown,
                "formats": list(SUPPORTED_DOC_EXTENSIONS),
            },
        }
        if probe:
            payload["embedding_probe"] = self.embedder.probe() if self.config.embed_mode != "hash" else {
                "ok": True, "configured": False, "mode": "hash"
            }
        return payload

    # ------------------------------------------------------------------- documents
    def list_documents(self) -> List[Dict[str, Any]]:
        with self._lock:
            self._ensure_loaded()
            items = []
            for doc_id in self._doc_order:
                doc = self._docs.get(doc_id)
                if not doc:
                    continue
                items.append({
                    "doc_id": doc.get("doc_id"),
                    "title": doc.get("title"),
                    "source": doc.get("source"),
                    "converter": doc.get("converter"),
                    "chars": int(doc.get("chars") or 0),
                    "chunk_count": int(doc.get("chunk_count") or 0),
                    "tags": list(doc.get("tags") or []),
                    "ingested_at": doc.get("ingested_at"),
                })
            return items

    def get_document(self, doc_id: str) -> Dict[str, Any]:
        with self._lock:
            self._ensure_loaded()
            doc = self._docs.get(str(doc_id or ""))
            if doc is None:
                raise RagRequestError(f"文档不存在：{doc_id}")
            return dict(doc)

    def convert_document(
        self,
        path: Any,
        *,
        output: Optional[str] = None,
        max_chars: int = 1500,
    ) -> Dict[str, Any]:
        """Convert one document to Markdown without touching the index."""
        resolved = self._resolve_ingest_path(path)
        if resolved.is_dir():
            raise RagRequestError("convert 需要单个文件路径，不能是目录")
        converted = convert_to_markdown(resolved, use_markitdown=self.config.use_markitdown)
        preview = _clamp_int(max_chars, 1500, 200, 50000)
        saved = ""
        if output:
            target = Path(str(output)).expanduser()
            if not target.is_absolute():
                target = (self.workspace or Path.cwd()) / target
            target = target.resolve()
            anchor = self.workspace or Path.cwd()
            if not _is_within(target, anchor):
                raise RagRequestError("output 只能写入工作区内")
            _atomic_write_text(target, converted["markdown"] + "\n")
            saved = str(target)
        return {
            "ok": True,
            "source": self._display_source(resolved),
            "title": converted["title"],
            "converter": converted["converter"],
            "chars": converted["chars"],
            "saved": saved,
            "markdown": converted["markdown"][:preview],
            "truncated": len(converted["markdown"]) > preview,
            "warnings": converted.get("warnings") or [],
        }

    # ---------------------------------------------------------------------- delete
    def _remove_doc_locked(self, doc_id: str) -> None:
        doc = self._docs.pop(doc_id, None)
        if doc_id in self._doc_order:
            self._doc_order = [d for d in self._doc_order if d != doc_id]
        self._chunks = [c for c in self._chunks if c.get("doc_id") != doc_id]
        self._vectors = {k: v for k, v in self._vectors.items() if not str(k).startswith(doc_id + "#")}
        md_file = str((doc or {}).get("markdown_file") or "")
        if md_file:
            try:
                candidate = (self.store_dir / md_file).resolve()
                if _is_within(candidate, self.converted_dir) and candidate.exists():
                    candidate.unlink()
            except OSError:
                pass

    def delete_document(self, doc_id: str) -> Dict[str, Any]:
        with self._lock:
            self._ensure_loaded()
            target = str(doc_id or "").strip()
            if target not in self._docs:
                raise RagRequestError(f"文档不存在：{doc_id}")
            self._remove_doc_locked(target)
            self._save()
            self._invalidate()
            return {"ok": True, "deleted": target, "documents": len(self._docs), "chunks": len(self._chunks)}

    def reset(self) -> Dict[str, Any]:
        with self._lock:
            self._ensure_loaded()
            self._docs = {}
            self._doc_order = []
            self._chunks = []
            self._vectors = {}
            self._meta = self._empty_meta()
            self._save()
            self._invalidate()
            return {"ok": True, "reset": True, "documents": 0, "chunks": 0}

    # ------------------------------------------------------------------- ingestion
    def _resolve_ingest_path(self, path: Any) -> Path:
        text = str(path or "").strip()
        if not text:
            raise RagRequestError("path 不能为空")
        candidate = Path(text).expanduser()
        if not candidate.is_absolute():
            anchor = self.workspace or Path.cwd()
            candidate = anchor / candidate
        try:
            resolved = candidate.resolve()
        except OSError as exc:
            raise RagRequestError(f"无法解析路径：{exc}") from exc
        if not resolved.exists():
            raise RagRequestError(f"文档或目录不存在：{path}")
        if not self.config.allow_outside_workspace:
            allowed = _is_within(resolved, self.workspace) or _is_within(resolved, self.store_dir)
            if not allowed:
                raise RagRequestError(
                    "路径不在工作区或 RAG 存储目录内；如需摄取外部路径，请设置 rag.allow_outside_workspace=true"
                )
        return resolved

    def _display_source(self, path: Path) -> str:
        if self.workspace is not None and _is_within(path, self.workspace):
            try:
                return path.resolve().relative_to(self.workspace.resolve()).as_posix()
            except ValueError:
                pass
        return path.name

    def _find_doc_by_source(self, source: str) -> Optional[str]:
        for doc_id in self._doc_order:
            doc = self._docs.get(doc_id)
            if doc and doc.get("source") == source:
                return doc_id
        return None

    def _store_new_document(
        self,
        *,
        markdown: str,
        title: str,
        source: str,
        converter: str,
        tags: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        digest = _sha256_text(markdown)
        doc_id = "doc_" + digest[:12]
        existing = self._docs.get(doc_id)
        if existing is not None:
            return {
                "ok": True,
                "status": "unchanged",
                "deduplicated": True,
                "doc_id": doc_id,
                "title": existing.get("title"),
                "source": existing.get("source"),
                "chunk_count": int(existing.get("chunk_count") or 0),
                "converter": existing.get("converter"),
            }

        chunks = chunk_markdown(
            markdown, chunk_size=self.config.chunk_size, chunk_overlap=self.config.chunk_overlap
        )
        if not chunks:
            raise RagRequestError(f"文档没有可索引的文本内容：{source}")

        embed_inputs = []
        for chunk in chunks:
            parts = []
            if title:
                parts.append(str(title))
            if chunk.get("heading"):
                parts.append(str(chunk["heading"]))
            parts.append(str(chunk["text"]))
            embed_inputs.append("\n".join(parts))
        vectors, model_tag, dim, warnings = self._embed_texts(embed_inputs)
        if not dim and vectors:
            dim = len(vectors[0])
        if not vectors or not dim:
            raise RagError("embedding 结果为空的，无法写入索引")

        index_model, index_dim = self._index_embedding()
        if not index_model:
            self._meta["embedding"] = {
                "model": model_tag,
                "dim": dim,
                "mode": "hash" if model_tag == HASH_EMBED_MODEL else "openai",
            }
        elif index_model != model_tag or (index_dim and index_dim != dim):
            raise RagRequestError(
                f"新向量空间 {model_tag}/{dim} 与索引 {index_model}/{index_dim} 不一致；请先 reindex 或 reset"
            )

        # Replace an older version of the same source (same path, different content)
        old_doc_id = self._find_doc_by_source(source)
        if old_doc_id and old_doc_id != doc_id:
            self._remove_doc_locked(old_doc_id)

        self.converted_dir.mkdir(parents=True, exist_ok=True)
        md_filename = f"{doc_id}.md"
        _atomic_write_text(self.converted_dir / md_filename, markdown + "\n")

        for chunk in chunks:
            chunk_id = f"{doc_id}#{int(chunk['seq']):03d}"
            record = {
                "id": chunk_id,
                "doc_id": doc_id,
                "seq": int(chunk["seq"]),
                "heading": chunk.get("heading") or "",
                "text": chunk["text"],
                "chars": int(chunk.get("chars") or len(chunk["text"])),
            }
            chunk["id"] = chunk_id
            self._chunks.append(record)
        for offset, chunk in enumerate(chunks):
            self._vectors[chunk["id"]] = _normalize_vector(vectors[offset])

        now = _now_iso()
        doc_record = {
            "doc_id": doc_id,
            "title": title,
            "source": source,
            "sha256": digest,
            "converter": converter,
            "markdown_file": f"converted/{md_filename}",
            "chars": len(markdown),
            "chunk_count": len(chunks),
            "tags": list(tags or []),
            "ingested_at": now,
            "updated_at": now,
        }
        self._docs[doc_id] = doc_record
        self._doc_order.append(doc_id)
        self._save()
        self._invalidate()
        result = {
            "ok": True,
            "status": "ingested",
            "deduplicated": False,
            "doc_id": doc_id,
            "title": title,
            "source": source,
            "converter": converter,
            "chars": len(markdown),
            "chunk_count": len(chunks),
            "embedding_model": model_tag,
            "embedding_dim": dim,
            "warnings": warnings,
        }
        return result

    def ingest_text(
        self,
        text: str,
        *,
        title: Optional[str] = None,
        source: str = "inline",
        tags: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        markdown = _normalize_text(text)
        if not markdown:
            raise RagRequestError("text 不能为空")
        resolved_title = str(title or "").strip() or extract_title(markdown, source or "Inline Document")
        with self._lock:
            self._ensure_loaded()
            self._check_embedding_compatible()
            return self._store_new_document(
                markdown=markdown,
                title=resolved_title,
                source=str(source or "inline"),
                converter="inline-text",
                tags=tags,
            )

    def ingest_file(
        self,
        path: Any,
        *,
        title: Optional[str] = None,
        tags: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        resolved = self._resolve_ingest_path(path)
        if resolved.is_dir():
            return self.ingest_path(path, title=title, tags=tags)
        size = resolved.stat().st_size
        if size > self.config.max_file_bytes:
            raise RagRequestError(
                f"文件超过大小上限（{size} > {self.config.max_file_bytes} 字节）：{resolved.name}"
            )
        converted = convert_to_markdown(resolved, use_markitdown=self.config.use_markitdown)
        markdown = converted["markdown"]
        resolved_title = str(title or "").strip() or converted.get("title") or resolved.stem
        source = self._display_source(resolved)
        with self._lock:
            self._ensure_loaded()
            self._check_embedding_compatible()
            result = self._store_new_document(
                markdown=markdown,
                title=resolved_title,
                source=source,
                converter=converted["converter"],
                tags=tags,
            )
            if converted.get("warnings"):
                result["warnings"] = list(converted["warnings"]) + list(result.get("warnings") or [])
            return result

    def _iter_supported_files(self, directory: Path) -> List[Path]:
        files: List[Path] = []
        for path in sorted(directory.rglob("*")):
            if not path.is_file():
                continue
            if any(part in SKIP_DIR_NAMES for part in path.parts):
                continue
            if path.suffix.lower() in SUPPORTED_DOC_EXTENSIONS:
                files.append(path)
        return files

    def ingest_path(
        self,
        path: Any,
        *,
        title: Optional[str] = None,
        tags: Optional[List[str]] = None,
        recursive: bool = True,
    ) -> Dict[str, Any]:
        """Ingest a single file or every supported file under a directory."""
        resolved = self._resolve_ingest_path(path)
        if not resolved.is_dir():
            result = self.ingest_file(resolved, title=title, tags=tags)
            # Keep the per-file result separate from the summary envelope so the
            # JSON payload printed by rag_cli never contains a circular reference.
            summary = dict(result)
            summary["results"] = [result]
            summary["count"] = 1
            return summary
        files: List[Path] = []
        if recursive:
            files = self._iter_supported_files(resolved)
        else:
            files = [
                p for p in sorted(resolved.iterdir())
                if p.is_file() and p.suffix.lower() in SUPPORTED_DOC_EXTENSIONS
            ]
        results: List[Dict[str, Any]] = []
        errors: List[Dict[str, str]] = []
        ingested = unchanged = 0
        for file_path in files:
            try:
                item = self.ingest_file(file_path, tags=tags)
                results.append(item)
                if item.get("status") == "ingested":
                    ingested += 1
                else:
                    unchanged += 1
            except RagError as exc:
                errors.append({"source": self._display_source(file_path), "error": str(exc)})
        return {
            "ok": True,
            "directory": self._display_source(resolved),
            "count": len(results),
            "ingested": ingested,
            "unchanged": unchanged,
            "errors": errors,
            "results": results,
        }

    # --------------------------------------------------------------------- reindex
    def reindex(self) -> Dict[str, Any]:
        """Recompute every chunk vector with the current embedding configuration."""
        with self._lock:
            self._ensure_loaded()
            if not self._chunks:
                self._meta["embedding"] = {"model": "", "dim": 0, "mode": ""}
                self._save()
                return {"ok": True, "reindexed": 0, "embedding_model": "", "embedding_dim": 0}
            docs = self._docs
            inputs = []
            for chunk in self._chunks:
                doc = docs.get(str(chunk.get("doc_id")) or "") or {}
                parts = []
                title = str(doc.get("title") or "")
                if title:
                    parts.append(title)
                if chunk.get("heading"):
                    parts.append(str(chunk["heading"]))
                parts.append(str(chunk.get("text") or ""))
                inputs.append("\n".join(parts))
            vectors, model_tag, dim, warnings = self._embed_texts(inputs)
            if len(vectors) != len(self._chunks):
                raise RagError("reindex 失败：向量条数与分块数不一致")
            self._vectors = {
                str(chunk["id"]): _normalize_vector(vector)
                for chunk, vector in zip(self._chunks, vectors)
            }
            self._meta["embedding"] = {
                "model": model_tag,
                "dim": dim,
                "mode": "hash" if model_tag == HASH_EMBED_MODEL else "openai",
            }
            self._save()
            self._invalidate()
            return {
                "ok": True,
                "reindexed": len(self._chunks),
                "embedding_model": model_tag,
                "embedding_dim": dim,
                "warnings": warnings,
            }

    # ---------------------------------------------------------------------- search
    def _build_sparse(self) -> Dict[str, Any]:
        cache = self._sparse_cache
        if cache.get("ready"):
            return cache
        token_counts: List[Counter] = []
        doc_len: List[int] = []
        df: Counter = Counter()
        for chunk in self._chunks:
            tokens = tokenize(
                f"{chunk.get('heading') or ''}\n{chunk.get('text') or ''}"
            )
            counts = Counter(tokens)
            token_counts.append(counts)
            doc_len.append(len(tokens))
            for term in counts:
                df[term] += 1
        total = len(self._chunks)
        avgdl = (sum(doc_len) / total) if total else 0.0
        cache = {
            "ready": True,
            "token_counts": token_counts,
            "doc_len": doc_len,
            "df": df,
            "total": total,
            "avgdl": avgdl,
        }
        self._sparse_cache = cache
        return cache

    def _bm25_scores(self, query: str) -> Dict[str, float]:
        sparse = self._build_sparse()
        total = int(sparse.get("total") or 0)
        if total == 0:
            return {}
        terms = [t for t in tokenize(query) if t]
        if not terms:
            return {}
        df: Counter = sparse["df"]
        avgdl = float(sparse["avgdl"] or 1.0)
        token_counts: List[Counter] = sparse["token_counts"]
        doc_len: List[int] = sparse["doc_len"]
        scores: Dict[str, float] = {}
        for index, chunk in enumerate(self._chunks):
            counts = token_counts[index]
            length = doc_len[index]
            score = 0.0
            for term in terms:
                tf = counts.get(term, 0)
                if not tf:
                    continue
                n_q = df.get(term, 0)
                idf = math.log(1.0 + (total - n_q + 0.5) / (n_q + 0.5))
                denom = tf + BM25_K1 * (1.0 - BM25_B + BM25_B * (length / avgdl))
                score += idf * (tf * (BM25_K1 + 1.0)) / (denom or 1.0)
            if score > 0:
                scores[str(chunk["id"])] = score
        return scores

    def search(
        self,
        query: str,
        *,
        top_k: Optional[int] = None,
        alpha: Optional[float] = None,
        hybrid: Optional[bool] = None,
        doc_id: Optional[str] = None,
        min_score: float = 0.0,
    ) -> Dict[str, Any]:
        text = str(query or "").strip()
        if not text:
            raise RagRequestError("query 不能为空")
        top_k = _clamp_int(top_k if top_k is not None else self.config.top_k, self.config.top_k, 1, 50)
        alpha = _clamp_float(alpha if alpha is not None else self.config.alpha, self.config.alpha, 0.0, 1.0)
        use_hybrid = self.config.hybrid if hybrid is None else _parse_bool(hybrid, True)

        with self._lock:
            self._ensure_loaded()
            if not self._chunks:
                return {
                    "ok": True,
                    "query": text,
                    "count": 0,
                    "top_k": top_k,
                    "hybrid": use_hybrid,
                    "alpha": alpha,
                    "degraded": "",
                    "hits": [],
                    "elapsed_ms": 0.0,
                }
            started = time.perf_counter()
            chunk_by_id = {str(c["id"]): c for c in self._chunks}
            index_model, index_dim = self._index_embedding()

            dense: Dict[str, float] = {}
            degraded = ""
            if use_hybrid or alpha >= 1.0:
                if index_model == HASH_EMBED_MODEL:
                    dense = {cid: _dot(hash_embed(text, index_dim or HASH_EMBED_DIM), vec)
                             for cid, vec in self._vectors.items() if cid in chunk_by_id}
                elif not self.embedder.configured:
                    degraded = "未配置 embedding 后端，降级为 BM25 检索"
                else:
                    try:
                        vectors = self.embedder.embed([text], batch_size=1)
                        qvec = vectors[0] if vectors else []
                        if qvec and len(qvec) == index_dim:
                            dense = {cid: _dot(qvec, vec) for cid, vec in self._vectors.items() if cid in chunk_by_id}
                        else:
                            degraded = "embedding 维度与索引不一致，降级为 BM25 检索"
                    except RagError as exc:
                        degraded = f"embedding 后端不可用，降级为 BM25 检索：{exc}"

            use_dense = bool(dense)
            bm25 = self._bm25_scores(text) if (use_hybrid or not use_dense) else {}
            max_bm25 = max(bm25.values()) if bm25 else 0.0

            candidates = set(dense) | set(bm25)
            if doc_id:
                candidates = {cid for cid in candidates if str(chunk_by_id[cid].get("doc_id")) == str(doc_id)}
            scored: List[Tuple[float, str, float, float]] = []
            for cid in candidates:
                dense_score = max(0.0, float(dense.get(cid, 0.0))) if use_dense else 0.0
                bm25_raw = float(bm25.get(cid, 0.0))
                bm25_norm = (bm25_raw / max_bm25) if max_bm25 > 0 else 0.0
                if use_hybrid and use_dense:
                    score = alpha * dense_score + (1.0 - alpha) * bm25_norm
                elif use_dense:
                    score = dense_score
                else:
                    score = bm25_norm
                if score > 0:
                    scored.append((score, cid, dense_score, bm25_raw))
            scored.sort(key=lambda item: (-item[0], item[1]))
            threshold = _clamp_float(min_score, 0.0, 0.0, 10.0)
            hits: List[Dict[str, Any]] = []
            for score, cid, dense_score, bm25_raw in scored:
                if score < threshold:
                    continue
                chunk = chunk_by_id.get(cid) or {}
                doc = self._docs.get(str(chunk.get("doc_id")) or "") or {}
                hits.append({
                    "chunk_id": cid,
                    "doc_id": chunk.get("doc_id"),
                    "title": doc.get("title") or "",
                    "source": doc.get("source") or "",
                    "heading": chunk.get("heading") or "",
                    "text": chunk.get("text") or "",
                    "chars": int(chunk.get("chars") or 0),
                    "score": round(float(score), 6),
                    "dense_score": round(float(dense_score), 6),
                    "bm25_score": round(float(bm25_raw), 6),
                })
                if len(hits) >= top_k:
                    break
            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
            return {
                "ok": True,
                "query": text,
                "count": len(hits),
                "top_k": top_k,
                "hybrid": use_hybrid,
                "alpha": alpha,
                "retrieval_mode": (
                    "hybrid" if (use_dense and use_hybrid and alpha < 1.0)
                    else ("dense" if use_dense else "bm25")
                ),
                "embedding_model": index_model,
                "degraded": degraded,
                "elapsed_ms": elapsed_ms,
                "hits": hits,
            }

    # ------------------------------------------------------------------- context
    def build_context(self, hits: List[Dict[str, Any]], max_chars: Optional[int] = None) -> Tuple[str, List[Dict[str, Any]]]:
        """Format search hits into a numbered citation context block."""
        limit = int(max_chars or self.config.max_context_chars)
        parts: List[str] = []
        citations: List[Dict[str, Any]] = []
        used = 0
        for index, hit in enumerate(hits or [], start=1):
            title = str(hit.get("title") or "未命名文档")
            heading = str(hit.get("heading") or "").strip()
            text = str(hit.get("text") or "").strip()
            if not text:
                continue
            header = f"[{index}] 《{title}》" + (f" › {heading}" if heading else "")
            block = header + "\n" + text
            if used + len(block) > limit and parts:
                break
            if len(block) > limit and not parts:
                block = block[:limit]
            parts.append(block)
            used += len(block) + 2
            citations.append({
                "ref": index,
                "chunk_id": hit.get("chunk_id"),
                "doc_id": hit.get("doc_id"),
                "title": title,
                "heading": heading,
                "score": hit.get("score"),
            })
        return "\n\n".join(parts), citations

    def build_answer_messages(
        self,
        question: str,
        hits: List[Dict[str, Any]],
        *,
        max_chars: Optional[int] = None,
    ) -> Tuple[List[Dict[str, str]], List[Dict[str, Any]]]:
        context, citations = self.build_context(hits, max_chars=max_chars)
        system = (
            "你是 Z-AgentHub 的 RAG 信息支持助手。只能依据下面给出的检索资料回答问题，"
            "并在引用资料处标注 [编号]（如 [1]）。资料不足以回答时，请明确说明需要补充哪些资料，"
            "不要编造资料中没有的事实。回答使用与问题相同的语言，简洁、有条理。"
        )
        user = (
            "【检索资料】\n"
            + (context or "（没有检索到相关资料）")
            + "\n\n【问题】\n"
            + str(question or "").strip()
        )
        return [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ], citations


# ------------------------------------------------------------------ hub wiring
def rag_index_from_hub_config(config: Any) -> Optional[RagIndex]:
    """Build a RagIndex from a HubConfig, returning None when disabled."""
    raw = getattr(config, "rag", None) or {}
    if not isinstance(raw, dict):
        return None
    rag_cfg = RagConfig.from_dict(
        raw,
        base_dir=getattr(config, "base_dir", None),
        workspace=getattr(config, "workspace", None),
    )
    if not rag_cfg.enabled:
        return None
    return RagIndex(rag_cfg)


def register_rag_tools(
    registry: Any,
    index: RagIndex,
    *,
    workspace: Optional[Path] = None,
) -> Dict[str, Any]:
    """Register the RAG agent tools on the hub tool registry."""
    from agent_tools import ToolError, ToolSpec  # local import to avoid cycles

    registered: List[str] = []

    def search(args: Dict[str, Any]) -> Dict[str, Any]:
        query = str(args.get("query") or args.get("q") or "").strip()
        if not query:
            raise ToolError("query 不能为空")
        try:
            return index.search(
                query,
                top_k=args.get("top_k"),
                alpha=args.get("alpha"),
                hybrid=args.get("hybrid"),
                doc_id=args.get("doc_id"),
            )
        except RagRequestError as exc:
            raise ToolError(str(exc)) from exc
        except RagError as exc:
            raise ToolError(str(exc)) from exc

    registry.register(ToolSpec(
        name="rag_search",
        description=(
            "在 Z-AgentHub RAG 知识库中检索与问题最相关的文档分块（BM25 + 向量混合检索），"
            "返回带出处、标题、标题路径与分块文本的结果列表。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "检索问题或关键词"},
                "top_k": {"type": "integer", "description": "返回条数，默认使用配置值"},
                "alpha": {"type": "number", "description": "向量权重 0-1，默认使用配置值"},
                "hybrid": {"type": "boolean", "description": "是否混合检索，默认 true"},
            },
            "required": ["query"],
        },
        handler=search,
        source="rag",
        risk="read",
        connector="rag",
    ))
    registered.append("rag_search")

    def ingest(args: Dict[str, Any]) -> Dict[str, Any]:
        path = args.get("path")
        text = args.get("text")
        title = args.get("title")
        tags = args.get("tags") if isinstance(args.get("tags"), list) else None
        try:
            if path is not None and str(path).strip():
                return index.ingest_path(str(path), title=title, tags=tags)
            if text is not None and str(text).strip():
                return index.ingest_text(
                    str(text), title=title, source=str(args.get("source") or "inline"), tags=tags
                )
        except RagRequestError as exc:
            raise ToolError(str(exc)) from exc
        except RagError as exc:
            raise ToolError(str(exc)) from exc
        raise ToolError("path 或 text 至少提供一个")

    registry.register(ToolSpec(
        name="rag_ingest",
        description=(
            "把一个本地文档（Word/PDF/HTML/Excel/PowerPoint/Markdown/文本，或目录）"
            "用 MarkItDown 转成 Markdown 后切块、向量化并写入 RAG 知识库。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "文档或目录路径（相对工作区或绝对路径）"},
                "text": {"type": "string", "description": "直接写入的 Markdown/文本内容（与 path 二选一）"},
                "title": {"type": "string", "description": "可选文档标题"},
                "tags": {"type": "array", "items": {"type": "string"}, "description": "可选标签"},
            },
            "required": [],
        },
        handler=ingest,
        source="rag",
        risk="write",
        connector="rag",
    ))
    registered.append("rag_ingest")

    def list_documents(args: Dict[str, Any]) -> Dict[str, Any]:
        documents = index.list_documents()
        return {"ok": True, "count": len(documents), "documents": documents}

    registry.register(ToolSpec(
        name="rag_list_documents",
        description="列出 Z-AgentHub RAG 知识库中的全部文档（标题、来源、分块数、转换器）。",
        parameters={"type": "object", "properties": {}, "required": []},
        handler=list_documents,
        source="rag",
        risk="read",
        connector="rag",
    ))
    registered.append("rag_list_documents")

    def convert_document(args: Dict[str, Any]) -> Dict[str, Any]:
        path = str(args.get("path") or "").strip()
        if not path:
            raise ToolError("path 不能为空")
        try:
            result = index.convert_document(
                path,
                output=args.get("output"),
                max_chars=_clamp_int(args.get("max_chars"), 1500, 200, 20000),
            )
        except RagRequestError as exc:
            raise ToolError(str(exc)) from exc
        except RagError as exc:
            raise ToolError(str(exc)) from exc
        return result

    registry.register(ToolSpec(
        name="rag_convert_document",
        description=(
            "只做文档转 Markdown（Microsoft MarkItDown，未安装时用内置转换器），"
            "可用于人工查看转换结果，也可把 .md 保存到工作区后再 rag_ingest。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "待转换文档路径"},
                "max_chars": {"type": "integer", "description": "返回的 Markdown 预览字符数"},
                "output": {"type": "string", "description": "可选：保存 .md 的工作区相对路径"},
            },
            "required": ["path"],
        },
        handler=convert_document,
        source="rag",
        risk="read",
        connector="rag",
    ))
    registered.append("rag_convert_document")

    return {"ok": True, "registered": registered, "warning": ""}