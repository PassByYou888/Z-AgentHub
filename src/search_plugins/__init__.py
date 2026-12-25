#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Self-developed search plugins for the Z-AgentHub AI Search subsystem.

Every plugin is a small stdlib-only class that knows how to query one public
search source (web engine, open API or magnet index) and normalise its HTML /
JSON / Atom response into the shared :class:`SearchResult` dictionary shape:

    {
        "title": str, "url": str, "snippet": str,
        "engine": str, "kind": "web" | "api" | "magnet",
        "rank": int, ...                 # optional extras
        "magnet": "magnet:?xt=...",      # magnet plugins only
        "infohash": "..."                # magnet plugins only
    }

Plugins never import third-party packages.  They receive a shared ``fetcher``
object (``hub_search.HttpFetcher``) so timeouts, TLS fallback, size caps and
SSRF guards live in one place.
"""

from __future__ import annotations

import html as html_lib
import re
import urllib.parse
from typing import Any, Dict, Iterable, List, Optional

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)

_SCRIPT_STYLE_RE = re.compile(r"<(script|style|noscript)\b[^>]*>.*?</\1>", re.S | re.I)
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_ENTITY_RE = re.compile(r"&(#x?[0-9a-fA-F]+|[a-zA-Z]+);")


class SearchPluginError(RuntimeError):
    """Raised when one plugin cannot complete its own search."""


class SearchPluginUnavailable(SearchPluginError):
    """Raised when a plugin is intentionally disabled (missing key / cookie)."""


# --------------------------------------------------------------------------- text helpers
def unescape(value: Any) -> str:
    """HTML-unescape a string (tolerates ``None``)."""
    return html_lib.unescape(str(value or ""))


def strip_tags(fragment: Any) -> str:
    """Strip tags/scripts from an HTML fragment and collapse whitespace."""
    text = _SCRIPT_STYLE_RE.sub(" ", str(fragment or ""))
    text = _TAG_RE.sub(" ", text)
    text = unescape(text)
    return _WS_RE.sub(" ", text).strip()


def clean(value: Any) -> str:
    """Collapse whitespace and strip a plain text value."""
    return _WS_RE.sub(" ", unescape(value)).strip()


def first_group(pattern: str, text: str, flags: int = re.S | re.I, default: str = "") -> str:
    match = re.search(pattern, text, flags)
    if not match:
        return default
    return match.group(1) if match.groups() else match.group(0)


def query_quote(value: str) -> str:
    return urllib.parse.quote_plus(str(value or "").strip())


def cut_open_tag(fragment: str) -> str:
    """Drop the remainder of an opening tag after a regex split point."""
    index = fragment.find(">")
    return fragment[index + 1:] if index >= 0 else fragment


def absolute_url(base: str, href: str) -> str:
    href = unescape(href).strip()
    if not href:
        return ""
    return urllib.parse.urljoin(base, href)


def make_result(
    *,
    title: Any,
    url: str,
    snippet: Any = "",
    engine: str,
    kind: str = "web",
    rank: int = 0,
    **extra: Any,
) -> Dict[str, Any]:
    result: Dict[str, Any] = {
        "title": clean(title) or clean(url),
        "url": str(url or "").strip(),
        "snippet": clean(snippet),
        "engine": engine,
        "kind": kind,
        "rank": int(rank or 0),
    }
    for key, value in extra.items():
        if value is not None and value != "":
            result[key] = value
    return result


def dedupe_results(results: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen = set()
    output: List[Dict[str, Any]] = []
    for item in results:
        url = str(item.get("url") or "").strip()
        magnet = str(item.get("magnet") or "").strip()
        key = magnet.lower() if magnet else url
        if not key or key in seen:
            continue
        seen.add(key)
        output.append(item)
    return output


# --------------------------------------------------------------------------- plugin base
class SearchPlugin:
    """Base class for one self-developed search plugin."""

    name: str = ""
    kind: str = "web"           # web | api | magnet
    description: str = ""
    region: str = "global"      # cn | global | any
    homepage: str = ""
    verified: bool = False      # whether the maintainers verified it live

    def search(
        self,
        query: str,
        *,
        limit: int = 10,
        fetcher: Any = None,
        options: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:  # pragma: no cover - interface
        raise NotImplementedError

    def info(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "description": self.description,
            "region": self.region,
            "homepage": self.homepage,
            "verified": self.verified,
        }


# --------------------------------------------------------------------------- builtin registry
def builtin_plugins() -> List[SearchPlugin]:
    """Import all bundled plugins lazily and return instances."""
    from search_plugins.api_sources import API_SOURCES
    from search_plugins.magnet import MAGNET_PLUGINS
    from search_plugins.web_engines import WEB_ENGINES

    plugins: List[SearchPlugin] = []
    plugins.extend(WEB_ENGINES)
    plugins.extend(API_SOURCES)
    plugins.extend(MAGNET_PLUGINS)
    return plugins


def plugin_map() -> Dict[str, SearchPlugin]:
    """Return ``{name: plugin}`` for every bundled plugin."""
    return {plugin.name: plugin for plugin in builtin_plugins()}