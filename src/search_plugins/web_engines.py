#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Web search engine plugins (self-developed, stdlib only).

Every parser below was written against live HTML captured from the engine on
2026-12-26 (see ``docs/SEARCH_GUIDE.md`` for the verification matrix).

- ``bing``      www.bing.com / cn.bing.com            HTML, verified
- ``so360``     360 搜索 www.so.com                    HTML, verified
- ``quark``     夸克/UC 搜索 m.sm.cn                   HTML, verified
- ``duckduckgo`` html.duckduckgo.com                   HTML, global (timeout in CN)
- ``baidu``     www.baidu.com                          HTML, cookie-assisted;
                                                        from the build host Baidu
                                                        answered with a security
                                                        verification page, which
                                                        the plugin detects and
                                                        reports explicitly
"""

from __future__ import annotations

import re
import urllib.parse
from typing import Any, Dict, List, Optional

from search_plugins import (
    SearchPlugin,
    SearchPluginError,
    clean,
    cut_open_tag,
    first_group,
    make_result,
    query_quote,
    strip_tags,
    unescape,
)

_DEFAULT_LIMIT = 10


class BingPlugin(SearchPlugin):
    name = "bing"
    kind = "web"
    region = "any"
    description = "必应网页搜索（www.bing.com；可切 cn.bing.com 或 ensearch=1）"
    homepage = "https://www.bing.com/"
    verified = True

    def search(self, query, *, limit=_DEFAULT_LIMIT, fetcher=None, options=None):
        options = options or {}
        host = str(options.get("bing_host") or "www.bing.com").strip().rstrip("/")
        if not host.startswith("http"):
            host = "https://" + host
        params: Dict[str, str] = {
            "q": str(query),
            "count": str(max(10, min(30, int(limit)))),
            "setlang": str(options.get("bing_lang") or "zh-Hans"),
        }
        if options.get("bing_market"):
            params["mkt"] = str(options["bing_market"])
        url = host + "/search?" + urllib.parse.urlencode(params)
        resp = fetcher.get(
            url,
            headers={
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                "Cookie": "SRCHHPGUSR=SRCHLANG=zh-Hans",
            },
        )
        if resp.status != 200:
            raise SearchPluginError(f"Bing 返回 HTTP {resp.status}")
        if "cns.cnh.eastasia" in resp.text and "b_algo" not in resp.text:
            raise SearchPluginError("Bing 返回了地区提示页（未包含结果）")
        return parse_bing(resp.text, limit=limit)


def parse_bing(html: str, *, limit: int = 10) -> List[Dict[str, Any]]:
    """Parse a Bing SERP (``li.b_algo`` blocks) into result dicts."""
    out: List[Dict[str, Any]] = []
    blocks = re.split(r'<li[^>]+class="[^"]*\bb_algo\b', html)
    for block in blocks[1:]:
        block = cut_open_tag(block)
        anchor = re.search(
            r'<h2[^>]*>\s*<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', block, re.S | re.I
        )
        if not anchor:
            continue
        url = unescape(anchor.group(1)).strip()
        if not url.startswith("http") or "bing.com/aclick" in url or "bing.com/ck/a" in url:
            continue
        title = strip_tags(anchor.group(2))
        snippet = ""
        for pattern in (
            r'<p[^>]+class="[^"]*b_lineclamp[^"]*"[^>]*>(.*?)</p>',
            r'<div[^>]+class="[^"]*b_caption[^"]*"[^>]*>.*?<p[^>]*>(.*?)</p>',
            r'<p[^>]*>(.*?)</p>',
        ):
            found = first_group(pattern, block, default="")
            if found:
                snippet = strip_tags(found)
                break
        if not snippet:
            tail = block[anchor.end():]
            snippet = strip_tags(tail)[:360]
        out.append(make_result(
            title=title, url=url, snippet=snippet, engine="bing", kind="web", rank=len(out) + 1,
        ))
        if len(out) >= limit:
            break
    return out


class So360Plugin(SearchPlugin):
    name = "so360"
    kind = "web"
    region = "cn"
    description = "360 搜索（www.so.com，桌面版结果页，读取 data-mdurl 真实地址）"
    homepage = "https://www.so.com/"
    verified = True

    def search(self, query, *, limit=_DEFAULT_LIMIT, fetcher=None, options=None):
        options = options or {}
        base = str(options.get("so360_base") or "https://www.so.com").rstrip("/")
        url = base + "/s?" + urllib.parse.urlencode({
            "q": str(query),
            "pn": "1",
            "rn": str(max(10, min(30, int(limit)))),
        })
        resp = fetcher.get(url, headers={"Accept-Language": "zh-CN,zh;q=0.9"})
        if resp.status != 200:
            raise SearchPluginError(f"360 搜索返回 HTTP {resp.status}")
        results = parse_so360(resp.text, limit=limit)
        if not results and "安全验证" in resp.text:
            raise SearchPluginError("360 搜索触发安全验证")
        return results


def parse_so360(html: str, *, limit: int = 10) -> List[Dict[str, Any]]:
    """Parse a 360 SERP (``li.res-list`` blocks with ``data-mdurl``)."""
    out: List[Dict[str, Any]] = []
    blocks = re.split(r'<li[^>]+class="[^"]*\bres-list\b', html)
    for block in blocks[1:]:
        block = cut_open_tag(block)
        url = ""
        md = re.search(r'data-mdurl="([^"]+)"', block)
        if md:
            url = unescape(md.group(1)).strip()
        if not url:
            href = re.search(r'<h3[^>]*>.*?<a[^>]+href="([^"]+)"', block, re.S | re.I)
            if href:
                url = unescape(href.group(1)).strip()
        if not url.startswith("http"):
            continue
        title = strip_tags(first_group(r'<h3[^>]*>(.*?)</h3>', block, default=""))
        snippet = ""
        for pattern in (
            r'<p[^>]+class="[^"]*res-desc[^"]*"[^>]*>(.*?)</p>',
            r'<div[^>]+class="[^"]*res-rich[^"]*"[^>]*>(.*?)</div>\s*</div>',
        ):
            found = first_group(pattern, block, default="")
            if found:
                snippet = strip_tags(found)
                break
        if not snippet:
            snippet = strip_tags(block)[:360]
        out.append(make_result(
            title=title, url=url, snippet=snippet, engine="so360", kind="web", rank=len(out) + 1,
        ))
        if len(out) >= limit:
            break
    return out


class QuarkPlugin(SearchPlugin):
    name = "quark"
    kind = "web"
    region = "cn"
    description = "夸克/UC 搜索（m.sm.cn 移动结果页，qk-card 结构）"
    homepage = "https://m.sm.cn/"
    verified = True

    def search(self, query, *, limit=_DEFAULT_LIMIT, fetcher=None, options=None):
        options = options or {}
        base = str(options.get("quark_base") or "https://m.sm.cn").rstrip("/")
        url = base + "/s?" + urllib.parse.urlencode({"q": str(query)})
        resp = fetcher.get(url, headers={
            "Accept-Language": "zh-CN,zh;q=0.9",
            "User-Agent": (
                "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
            ),
        })
        if resp.status != 200:
            raise SearchPluginError(f"夸克搜索返回 HTTP {resp.status}")
        return parse_quark(resp.text, limit=limit)


def parse_quark(html: str, *, limit: int = 10) -> List[Dict[str, Any]]:
    """Parse a m.sm.cn SERP (``div.qk-card`` blocks)."""
    out: List[Dict[str, Any]] = []
    blocks = re.split(r'<div[^>]+class="qk-card\b', html)
    for block in blocks[1:]:
        block = cut_open_tag(block)
        anchor = re.search(r'<a[^>]+href="(https?://[^"]+)"[^>]*class="[^"]*qk-link-wrapper', block)
        if not anchor:
            anchor = re.search(r'<a[^>]+href="(https?://[^"]+)"', block)
        if not anchor:
            continue
        url = unescape(anchor.group(1)).strip()
        if "sm.cn" in url or "quark.cn" in url:
            continue
        title = strip_tags(first_group(r'<div[^>]+class="qk-title-text[^"]*"[^>]*>(.*?)</div>', block, default=""))
        snippet = strip_tags(first_group(
            r'<div[^>]+class="qk-paragraph-value[^"]*"[^>]*>(.*?)</div>', block, default=""
        ))
        if not snippet:
            snippet = strip_tags(block)[:320]
        out.append(make_result(
            title=title, url=url, snippet=snippet, engine="quark", kind="web", rank=len(out) + 1,
        ))
        if len(out) >= limit:
            break
    return out


class DuckDuckGoPlugin(SearchPlugin):
    name = "duckduckgo"
    kind = "web"
    region = "global"
    description = "DuckDuckGo HTML 版（html.duckduckgo.com，国内网络可能超时，届时自动降级）"
    homepage = "https://html.duckduckgo.com/"
    verified = False

    def search(self, query, *, limit=_DEFAULT_LIMIT, fetcher=None, options=None):
        options = options or {}
        base = str(options.get("duckduckgo_base") or "https://html.duckduckgo.com").rstrip("/")
        url = base + "/html/?" + urllib.parse.urlencode({"q": str(query)})
        resp = fetcher.get(url, headers={"Accept-Language": "en-US,en;q=0.8"})
        if resp.status != 200:
            raise SearchPluginError(f"DuckDuckGo 返回 HTTP {resp.status}")
        return parse_duckduckgo(resp.text, limit=limit)


def _ddg_real_url(href: str) -> str:
    href = unescape(href).strip()
    if href.startswith("//"):
        href = "https:" + href
    parsed = urllib.parse.urlsplit(href)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        query = urllib.parse.parse_qs(parsed.query)
        target = (query.get("uddg") or [""])[0]
        if target:
            return urllib.parse.unquote(target)
    return href


def parse_duckduckgo(html: str, *, limit: int = 10) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    blocks = re.split(r'class="[^"]*\bresult__body\b', html)
    for block in blocks[1:]:
        block = cut_open_tag(block)
        anchor = re.search(r'<a[^>]+class="[^"]*\bresult__a\b[^"]*"[^>]*>(.*?)</a>', block, re.S | re.I)
        href = ""
        title = ""
        if anchor:
            title = strip_tags(anchor.group(1))
            href = first_group(r'href="([^"]+)"', anchor.group(0), default="")
        if not href:
            link = re.search(r'<a[^>]+href="([^"]+)"[^>]+class="[^"]*\bresult__a\b', block, re.S | re.I)
            if link:
                href = link.group(1)
                title = strip_tags(link.group(0))
        if not href:
            continue
        url = _ddg_real_url(href)
        if not url.startswith("http"):
            continue
        snippet = strip_tags(first_group(
            r'<(?:a|div)[^>]+class="[^"]*\bresult__snippet\b[^"]*"[^>]*>(.*?)</(?:a|div)>', block, default=""
        ))
        out.append(make_result(
            title=title, url=url, snippet=snippet, engine="duckduckgo", kind="web", rank=len(out) + 1,
        ))
        if len(out) >= limit:
            break
    return out


class BaiduPlugin(SearchPlugin):
    name = "baidu"
    kind = "web"
    region = "cn"
    description = "百度网页搜索（www.baidu.com/s；遇安全验证自动报告，可配置 baidu_cookie 后使用）"
    homepage = "https://www.baidu.com/"
    verified = False

    def search(self, query, *, limit=_DEFAULT_LIMIT, fetcher=None, options=None):
        options = options or {}
        cookie = str(options.get("baidu_cookie") or "").strip()
        base = str(options.get("baidu_base") or "https://www.baidu.com").rstrip("/")
        url = base + "/s?" + urllib.parse.urlencode({
            "ie": "utf-8",
            "wd": str(query),
            "rn": str(max(10, min(30, int(limit)))),
        })
        headers = {"Accept-Language": "zh-CN,zh;q=0.9"}
        if cookie:
            headers["Cookie"] = cookie
        resp = fetcher.get(url, headers=headers)
        text = resp.text
        verification = (
            "百度安全验证" in text
            or "安全验证码" in text
            or "wappass.baidu.com" in text
            or "seccaptcha" in text
            or "BiocFacade" in text
            or (len(text) < 8000 and "c-container" not in text)
        )
        if verification:
            raise SearchPluginError(
                "百度返回安全验证页，无法直接解析；可在配置 search.baidu_cookie "
                "（或环境变量 Z_AGENTHUB_BAIDU_COOKIE）填入浏览器 Cookie 后重试"
            )
        if resp.status != 200:
            raise SearchPluginError(f"百度返回 HTTP {resp.status}")
        results = parse_baidu(text, limit=limit)
        if not results:
            raise SearchPluginError("百度结果页未解析到条目（页面结构可能变化）")
        return results


def parse_baidu(html: str, *, limit: int = 10) -> List[Dict[str, Any]]:
    """Best-effort parser for Baidu SERP ``div.result.c-container`` blocks."""
    out: List[Dict[str, Any]] = []
    blocks = re.split(r'<div[^>]+class="[^"]*\bresult\b[^"]*\bc-container\b', html)
    if len(blocks) <= 1:
        blocks = re.split(r'<div[^>]+class="[^"]*\bc-container\b', html)
    for block in blocks[1:]:
        # ``mu`` (real target) sits in the remaining attribute part of the opening tag,
        # which is exactly what ``cut_open_tag`` discards — read it before cutting.
        head, sep, rest = block.partition(">")
        if not sep:
            continue
        mu = re.search(r'\bmu="([^"]+)"', head)
        mu_url = unescape(mu.group(1)).strip() if mu else ""
        block = rest
        anchor = re.search(
            r'<h3[^>]*>.*?<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', block, re.S | re.I
        )
        if not anchor:
            continue
        href = unescape(anchor.group(1)).strip()
        url = mu_url or href
        title = strip_tags(anchor.group(2))
        snippet = ""
        for pattern in (
            r'<span[^>]+class="[^"]*content-right_[^"]*"[^>]*>(.*?)</span>',
            r'<div[^>]+class="[^"]*c-abstract[^"]*"[^>]*>(.*?)</div>',
            r'<span[^>]+class="[^"]*c-span-last[^"]*"[^>]*>(.*?)</span>',
        ):
            found = first_group(pattern, block, default="")
            if found:
                snippet = strip_tags(found)
                break
        if not snippet:
            snippet = strip_tags(block)[:320]
        out.append(make_result(
            title=title, url=url, snippet=snippet, engine="baidu", kind="web", rank=len(out) + 1,
        ))
        if len(out) >= limit:
            break
    return out


WEB_ENGINES: List[SearchPlugin] = [
    BingPlugin(),
    So360Plugin(),
    QuarkPlugin(),
    BaiduPlugin(),
    DuckDuckGoPlugin(),
]