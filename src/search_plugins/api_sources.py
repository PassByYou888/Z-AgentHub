#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Open-API search source plugins (self-developed, stdlib only).

- ``github``        GitHub REST API repository search
- ``arxiv``         arXiv Atom API (academic papers)
- ``hackernews``    Hacker News Algolia API (tech community)
- ``stackoverflow`` StackExchange API (programming Q&A)
"""

from __future__ import annotations

import json
import re
import urllib.parse
import xml.etree.ElementTree as ET
from typing import Any, Dict, List

from search_plugins import SearchPlugin, SearchPluginError, make_result, query_quote


class GitHubRepoPlugin(SearchPlugin):
    name = "github"
    kind = "api"
    region = "global"
    description = "GitHub 仓库搜索（REST API /search/repositories，支持 github_token 提高配额）"
    homepage = "https://github.com/"
    verified = True

    def search(self, query, *, limit=10, fetcher=None, options=None):
        options = options or {}
        params = {
            "q": str(query),
            "per_page": str(max(1, min(30, int(limit)))),
            "sort": "best-match",
        }
        base = str(options.get("github_base") or "https://api.github.com").rstrip("/")
        url = base + "/search/repositories?" + urllib.parse.urlencode(params)
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        token = str(options.get("github_token") or "").strip()
        if token:
            headers["Authorization"] = "Bearer " + token
        resp = fetcher.get(url, headers=headers)
        if resp.status != 200:
            raise SearchPluginError(f"GitHub API 返回 HTTP {resp.status}")
        try:
            payload = json.loads(resp.text)
        except Exception as exc:
            raise SearchPluginError(f"GitHub API 响应不是合法 JSON：{exc}") from exc
        out: List[Dict[str, Any]] = []
        for item in (payload.get("items") or [])[:limit]:
            if not isinstance(item, dict):
                continue
            desc = item.get("description") or ""
            stars = item.get("stargazers_count")
            language = item.get("language") or ""
            snippet_parts = [p for p in (desc, f"★{stars}" if stars is not None else "", language) if p]
            out.append(make_result(
                title=item.get("full_name") or item.get("name") or "",
                url=item.get("html_url") or "",
                snippet=" · ".join(str(p) for p in snippet_parts),
                engine="github",
                kind="api",
                rank=len(out) + 1,
                stars=stars,
                language=language,
                updated_at=item.get("updated_at") or "",
            ))
        return out


class ArxivPlugin(SearchPlugin):
    name = "arxiv"
    kind = "api"
    region = "global"
    description = "arXiv 论文搜索（Atom API，学术文献）"
    homepage = "https://arxiv.org/"
    verified = True

    _ATOM = "{http://www.w3.org/2005/Atom}"

    def search(self, query, *, limit=10, fetcher=None, options=None):
        options = options or {}
        text = str(query or "").strip()
        # arXiv query syntax: wrap the free text in quotes when it contains spaces.
        terms = " AND ".join(f'all:"{part}"' for part in re.split(r"\s+", text) if part)
        if not terms:
            terms = f'all:"{text}"'
        base = str(options.get("arxiv_base") or "https://export.arxiv.org").rstrip("/")
        url = base + "/api/query?" + urllib.parse.urlencode({
            "search_query": terms,
            "start": "0",
            "max_results": str(max(1, min(30, int(limit)))),
        })
        resp = fetcher.get(url, headers={"Accept": "application/atom+xml"})
        if resp.status != 200:
            raise SearchPluginError(f"arXiv API 返回 HTTP {resp.status}")
        return parse_arxiv(resp.text, limit=limit)


def parse_arxiv(xml_text: str, *, limit: int = 10) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    try:
        root = ET.fromstring(xml_text.encode("utf-8") if isinstance(xml_text, str) else xml_text)
    except Exception as exc:
        raise SearchPluginError(f"arXiv Atom 解析失败：{exc}") from exc
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    for entry in root.findall("atom:entry", ns)[:limit]:
        title = " ".join((entry.findtext("atom:title", default="", namespaces=ns) or "").split())
        summary = " ".join((entry.findtext("atom:summary", default="", namespaces=ns) or "").split())
        link = entry.findtext("atom:id", default="", namespaces=ns)
        published = entry.findtext("atom:published", default="", namespaces=ns)
        authors = [
            (a.findtext("atom:name", default="", namespaces=ns) or "").strip()
            for a in entry.findall("atom:author", ns)
        ]
        authors = [a for a in authors if a]
        snippet = summary[:400]
        if authors:
            snippet = f"{', '.join(authors[:3])} · {published[:10]} · {snippet}"
        out.append(make_result(
            title=title,
            url=link,
            snippet=snippet,
            engine="arxiv",
            kind="api",
            rank=len(out) + 1,
            published_at=published,
        ))
    return out


class HackerNewsPlugin(SearchPlugin):
    name = "hackernews"
    kind = "api"
    region = "global"
    description = "Hacker News 搜索（Algolia API，技术社区讨论）"
    homepage = "https://hn.algolia.com/"
    verified = True

    def search(self, query, *, limit=10, fetcher=None, options=None):
        options = options or {}
        base = str(options.get("hn_base") or "https://hn.algolia.com").rstrip("/")
        url = base + "/api/v1/search?" + urllib.parse.urlencode({
            "query": str(query),
            "hitsPerPage": str(max(1, min(30, int(limit)))),
        })
        resp = fetcher.get(url, headers={"Accept": "application/json"})
        if resp.status != 200:
            raise SearchPluginError(f"Hacker News API 返回 HTTP {resp.status}")
        try:
            payload = json.loads(resp.text)
        except Exception as exc:
            raise SearchPluginError(f"Hacker News API 响应不是合法 JSON：{exc}") from exc
        out: List[Dict[str, Any]] = []
        for hit in (payload.get("hits") or [])[:limit]:
            if not isinstance(hit, dict):
                continue
            title = hit.get("title") or hit.get("story_title") or ""
            url = hit.get("url") or hit.get("story_url") or ""
            object_id = hit.get("objectID") or ""
            if not url and object_id:
                url = f"https://news.ycombinator.com/item?id={object_id}"
            points = hit.get("points")
            comments = hit.get("num_comments")
            snippet_parts = []
            if hit.get("comment_text"):
                snippet_parts.append(re.sub(r"<[^>]+>", " ", str(hit["comment_text"]))[:220])
            if points is not None:
                snippet_parts.append(f"{points} points")
            if comments is not None:
                snippet_parts.append(f"{comments} comments")
            out.append(make_result(
                title=title,
                url=url,
                snippet=" · ".join(snippet_parts),
                engine="hackernews",
                kind="api",
                rank=len(out) + 1,
                points=points,
                comments=comments,
            ))
        return out


class StackOverflowPlugin(SearchPlugin):
    name = "stackoverflow"
    kind = "api"
    region = "global"
    description = "Stack Overflow 问答搜索（StackExchange API）"
    homepage = "https://stackoverflow.com/"
    verified = True

    def search(self, query, *, limit=10, fetcher=None, options=None):
        options = options or {}
        base = str(options.get("stackexchange_base") or "https://api.stackexchange.com").rstrip("/")
        url = base + "/2.3/search/advanced?" + urllib.parse.urlencode({
            "order": "desc",
            "sort": "relevance",
            "q": str(query),
            "site": "stackoverflow",
            "pagesize": str(max(1, min(30, int(limit)))),
            "filter": "default",
        })
        resp = fetcher.get(url, headers={"Accept": "application/json"})
        if resp.status != 200:
            raise SearchPluginError(f"StackExchange API 返回 HTTP {resp.status}")
        try:
            payload = json.loads(resp.text)
        except Exception as exc:
            raise SearchPluginError(f"StackExchange API 响应不是合法 JSON：{exc}") from exc
        out: List[Dict[str, Any]] = []
        for item in (payload.get("items") or [])[:limit]:
            if not isinstance(item, dict):
                continue
            tags = [str(t) for t in (item.get("tags") or []) if t]
            snippet = f"score={item.get('score')} answers={item.get('answer_count')} "
            snippet += ("tags=" + ",".join(tags[:6])) if tags else ""
            out.append(make_result(
                title=item.get("title") or "",
                url=item.get("link") or "",
                snippet=snippet.strip(),
                engine="stackoverflow",
                kind="api",
                rank=len(out) + 1,
                answered=bool(item.get("is_answered")),
                score=item.get("score"),
                tags=tags,
            ))
        return out


API_SOURCES: List[SearchPlugin] = [
    GitHubRepoPlugin(),
    ArxivPlugin(),
    HackerNewsPlugin(),
    StackOverflowPlugin(),
]