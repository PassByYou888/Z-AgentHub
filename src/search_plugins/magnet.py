#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Magnet (BT) search plugins (self-developed, stdlib only).

- ``limetorrents``  LimeTorrents search page + detail-page magnet extraction
                    (verified live on 2026-12-26 from the build host)
- ``magnet_meta``   Generic magnet-link scanner over configurable mirrors
                    (bt4g / btdig / solidtorrents ...).  Mirrors are only
                    default suggestions; every mirror fails independently and
                    the plugin degrades gracefully when a mirror is blocked.
"""

from __future__ import annotations

import re
import urllib.parse
from typing import Any, Dict, List, Optional

from search_plugins import (
    SearchPlugin,
    SearchPluginError,
    clean,
    first_group,
    make_result,
    strip_tags,
    unescape,
)

LIMETORRENTS_BASE = "https://www.limetorrents.fun"
_ROW_SPLIT_RE = re.compile(r'<div[^>]+class="tt-name"', re.I)
_DETAIL_HREF_RE = re.compile(r'<a[^>]+href="(/[^"]+?-torrent-\d+\.html)"[^>]*>(.*?)</a>', re.S | re.I)
_STATS_RE = re.compile(
    r'<td[^>]+class="tdnormal"[^>]*>(.*?)</td>\s*'
    r'<td[^>]+class="tdnormal"[^>]*>(.*?)</td>\s*'
    r'<td[^>]+class="tdseed"[^>]*>(\d+)</td>\s*'
    r'<td[^>]+class="tdleech"[^>]*>(\d+)</td>',
    re.S | re.I,
)
_MAGNET_RE = re.compile(r'href="(magnet:\?[^"]+)"', re.I)
_BTIH_RE = re.compile(r"urn:btih:([0-9A-Za-z]{32,40})", re.I)
_MAGNET_ANY_RE = re.compile(r"magnet:\?xt=urn:btih:[0-9A-Za-z]{32,40}[^\"'<>\s]*", re.I)

DEFAULT_MAGNET_MIRRORS: List[Dict[str, str]] = [
    {"name": "bt4g", "url": "https://bt4gprx.com/search?q={q}"},
    {"name": "btdig", "url": "https://btdig.com/search?q={q}"},
    {"name": "solidtorrents", "url": "https://solidtorrents.to/search?q={q}"},
]


def _magnet_title(magnet: str) -> str:
    try:
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(magnet).query)
        return clean((query.get("dn") or [""])[0])
    except Exception:
        return ""


def parse_limetorrents_search(html: str) -> List[Dict[str, Any]]:
    """Parse the LimeTorrents result table into rows (without magnet yet)."""
    rows: List[Dict[str, Any]] = []
    for block in _ROW_SPLIT_RE.split(html)[1:]:
        href = _DETAIL_HREF_RE.search(block)
        if not href:
            continue
        path = unescape(href.group(1)).strip()
        title = strip_tags(href.group(2))
        stats = _STATS_RE.search(block)
        added = size = ""
        seeds = leechers = 0
        if stats:
            added = strip_tags(stats.group(1))
            size = strip_tags(stats.group(2))
            try:
                seeds = int(stats.group(3))
                leechers = int(stats.group(4))
            except (TypeError, ValueError):
                seeds = leechers = 0
        rows.append({
            "title": title,
            "url": LIMETORRENTS_BASE + path,
            "added": added,
            "size": size,
            "seeds": seeds,
            "leechers": leechers,
        })
    return rows


def parse_magnet_from_detail(html: str) -> Dict[str, str]:
    """Extract the first magnet link / infohash from a detail page."""
    for candidate in _MAGNET_RE.findall(html) or _MAGNET_ANY_RE.findall(html):
        magnet = unescape(candidate).strip()
        btih = _BTIH_RE.search(magnet)
        return {
            "magnet": magnet,
            "infohash": (btih.group(1) if btih else "").upper(),
        }
    return {"magnet": "", "infohash": ""}


class LimeTorrentsPlugin(SearchPlugin):
    name = "limetorrents"
    kind = "magnet"
    region = "global"
    description = "LimeTorrents 磁力搜索（结果页 + 详情页提取 magnet 链接与 infohash）"
    homepage = "https://www.limetorrents.fun/"
    verified = True

    def search(self, query, *, limit=10, fetcher=None, options=None):
        options = options or {}
        detail_count = max(0, min(10, int(options.get("magnet_fetch_details") or 3)))
        base = str(options.get("limetorrents_base") or LIMETORRENTS_BASE).rstrip("/")
        q = urllib.parse.quote(str(query).strip(), safe="")
        url = f"{base}/search/all/{q}/"
        resp = fetcher.get(url, headers={"Accept-Language": "en-US,en;q=0.9"})
        if resp.status != 200:
            raise SearchPluginError(f"LimeTorrents 返回 HTTP {resp.status}")
        rows = parse_limetorrents_search(resp.text)[: max(limit, 0) or 10]
        if not rows:
            return []
        # Relative detail links are resolved against the (possibly overridden) base.
        fixed_rows: List[Dict[str, Any]] = []
        for row in rows:
            fixed = dict(row)
            if fixed["url"].startswith(LIMETORRENTS_BASE):
                fixed["url"] = base + fixed["url"][len(LIMETORRENTS_BASE):]
            fixed_rows.append(fixed)
        rows = fixed_rows
        out: List[Dict[str, Any]] = []
        for idx, row in enumerate(rows):
            magnet = infohash = ""
            if idx < detail_count:
                try:
                    detail = fetcher.get(row["url"], headers={"Accept-Language": "en-US,en;q=0.9"})
                    if detail.status == 200:
                        found = parse_magnet_from_detail(detail.text)
                        magnet = found["magnet"]
                        infohash = found["infohash"]
                except Exception:
                    magnet = infohash = ""
            snippet = " · ".join(p for p in (
                row.get("size") or "",
                f"种子 {row.get('seeds')} / 下载 {row.get('leechers')}" if row.get("seeds") or row.get("leechers") else "",
                row.get("added") or "",
                ("magnet ✓" if magnet else "未提取到 magnet（仅详情页）"),
            ) if p)
            out.append(make_result(
                title=row["title"],
                url=row["url"],
                snippet=snippet,
                engine="limetorrents",
                kind="magnet",
                rank=idx + 1,
                magnet=magnet,
                infohash=infohash,
                size=row.get("size") or "",
                seeds=row.get("seeds") or 0,
                leechers=row.get("leechers") or 0,
            ))
        # Rows whose detail page could not be opened carry no magnet link; when at
        # least one real magnet was extracted, drop the empty ones so every result
        # returned by a magnet plugin is directly usable.
        with_magnet = [item for item in out if item.get("magnet")]
        if with_magnet:
            for rank, item in enumerate(with_magnet, start=1):
                item["rank"] = rank
            return with_magnet
        return out


class MagnetMetaPlugin(SearchPlugin):
    name = "magnet_meta"
    kind = "magnet"
    region = "global"
    description = "通用磁力镜像扫描器（在可配置的磁力站结果页里扫描 magnet 链接）"
    homepage = ""
    verified = False

    def search(self, query, *, limit=10, fetcher=None, options=None):
        options = options or {}
        mirrors = options.get("magnet_mirrors")
        if not isinstance(mirrors, list) or not mirrors:
            mirrors = DEFAULT_MAGNET_MIRRORS
        q = urllib.parse.quote_plus(str(query).strip())
        out: List[Dict[str, Any]] = []
        errors: List[str] = []
        for mirror in mirrors:
            if not isinstance(mirror, dict):
                continue
            name = str(mirror.get("name") or "mirror")
            template = str(mirror.get("url") or "")
            if "{q}" not in template:
                continue
            try:
                resp = fetcher.get(template.replace("{q}", q), headers={"Accept-Language": "en-US,en;q=0.8"})
                if resp.status != 200:
                    errors.append(f"{name}: HTTP {resp.status}")
                    continue
                found = _MAGNET_ANY_RE.findall(resp.text)
            except Exception as exc:  # mirror down / blocked -> keep trying others
                errors.append(f"{name}: {exc}")
                continue
            seen = set()
            for magnet in found:
                magnet = unescape(magnet).strip()
                btih = _BTIH_RE.search(magnet)
                infohash = (btih.group(1) if btih else "").upper()
                if not infohash or infohash in seen:
                    continue
                seen.add(infohash)
                out.append(make_result(
                    title=_magnet_title(magnet) or infohash,
                    url="magnet:" + magnet.split("magnet:", 1)[-1],
                    snippet=f"来源 {name} · infohash {infohash}",
                    engine=f"magnet:{name}",
                    kind="magnet",
                    rank=len(out) + 1,
                    magnet=magnet,
                    infohash=infohash,
                ))
                if len(out) >= limit:
                    break
        if not out and errors:
            raise SearchPluginError("所有磁力镜像均不可用：" + "；".join(errors[:3]))
        return out[:limit]


MAGNET_PLUGINS: List[SearchPlugin] = [
    LimeTorrentsPlugin(),
    MagnetMetaPlugin(),
]