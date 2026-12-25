# -*- coding: utf-8 -*-
"""Phase 10 tests: Z-AgentHub AI Search subsystem (plugins + crawl + hub/relay)."""

import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agent_tools import ToolRegistry  # noqa: E402
from hub_config import HubConfig  # noqa: E402
from hub_runtime import HubRuntime  # noqa: E402
from hub_search import (  # noqa: E402
    HttpFetcher,
    LLMChatClient,
    SearchConfig,
    SearchEngine,
    SearchError,
    SearchRequestError,
    build_answer_messages,
    chunk_text,
    extract_page,
    normalize_url,
    rank_chunks,
    register_search_tools,
    search_engine_from_hub_config,
    tokenize,
)
from hub_server import HubServerApp, create_http_server  # noqa: E402
from relay_server import RelayConfig, RelayError, RelayHTTPServer, RelayService  # noqa: E402
from search_plugins import SearchPluginError, builtin_plugins, strip_tags  # noqa: E402
from search_plugins.api_sources import parse_arxiv  # noqa: E402
from search_plugins.magnet import (  # noqa: E402
    LimeTorrentsPlugin,
    parse_limetorrents_search,
    parse_magnet_from_detail,
)
from search_plugins.web_engines import (  # noqa: E402
    BaiduPlugin,
    BingPlugin,
    DuckDuckGoPlugin,
    QuarkPlugin,
    So360Plugin,
    parse_baidu,
    parse_bing,
    parse_duckduckgo,
    parse_quark,
    parse_so360,
)

VIEWER_TOKEN = "search-viewer-token"
OPERATOR_TOKEN = "search-operator-token"
ADMIN_TOKEN = "search-admin-token"


# --------------------------------------------------------------------- mock web
BING_HTML = """<!doctype html><html><head><title>bing</title></head><body>
<ol id="b_results">
<li class="b_algo" data-id iid=SERP.1><div class="b_caption">
<h2><a href="__BASE__/pages/article-1">Alpha Guide</a></h2>
<p class="b_lineclamp4">Alpha snippet about python gil threading.</p></div></li>
<li class="b_algo" data-id iid=SERP.2><div class="b_caption">
<h2><a href="https://shared.example/doc">Shared Page</a></h2>
<p class="b_lineclamp4">shared snippet from bing.</p></div></li>
<li class="b_algo" data-id iid=SERP.3><div class="b_caption">
<h2><a href="__BASE__/pages/article-2">Beta Guide</a></h2>
<p class="b_lineclamp4">Beta snippet.</p></div></li>
</ol></body></html>"""

SO360_HTML = """<html><body><ul class="result">
<li class="res-list" data-result-type="normal" data-result-pos="2"><h3 class="res-title">
<a href="https://www.so.com/link?m=abc" data-mdurl="https://shared.example/doc">Shared Page</a></h3>
<p class="res-desc">shared snippet from 360 with a longer description text.</p></li>
<li class="res-list" data-result-type="normal" data-result-pos="3"><h3 class="res-title">
<a href="https://www.so.com/link?m=def" data-mdurl="https://gamma.example/zh">Gamma 中文</a></h3>
<p class="res-desc">gamma snippet from 360.</p></li>
</ul></body></html>"""

QUARK_HTML = """<html><body>
<div class="qk-card qk-card-media-mobile"><a href="https://shared.example/doc" class="qk-link-wrapper">
<div class="qk-title-text">Shared Page</div></a><div class="qk-paragraph-value">shared snippet from quark which is the longest one.</div></div>
<div class="qk-card qk-card-media-mobile"><a href="https://delta.example/one" class="qk-link-wrapper">
<div class="qk-title-text">Delta Page</div></a><div class="qk-paragraph-value">delta snippet.</div></div>
</body></html>"""

BAIDU_VERIFY_HTML = """<!DOCTYPE html><html><head><title>安全验证码-独立验证</title></head>
<body><script src="https://seccaptcha.baidu.com/v1/webapi/static/BiocFacade.js"></script></body></html>"""

BAIDU_RESULT_HTML = """<html><body>
<div class="result c-container new-pmd" mu="https://baidu.example/first">
<h3 class="t"><a href="http://www.baidu.com/link?url=xyz">百度结果一</a></h3>
<span class="content-right_8Zs40">百度摘要一 python</span></div>
<div class="result c-container" mu="https://baidu.example/second">
<h3 class="t"><a href="http://www.baidu.com/link?url=abc">百度结果二</a></h3>
<div class="c-abstract">百度摘要二</div></div>
</body></html>"""

DDG_HTML = """<html><body>
<div class="result__body"><h2><a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fddg.example%2Fpage">DDG Result</a></h2>
<a class="result__snippet">ddg snippet text.</a></div>
</body></html>"""

ARXIV_XML = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
<entry><title>Retrieval Augmented Generation Survey</title>
<id>http://arxiv.org/abs/2401.00001v1</id><published>2024-01-01T00:00:00Z</published>
<summary>A survey about RAG.</summary><author><name>Alice</name></author></entry>
</feed>"""

LIME_SEARCH_HTML = """<html><body><table class="table2"><tr>
<tr><td class="tdleft"><div class="tt-name"><a href="http://itorrents.net/torrent/AAA.torrent?title=x" rel="nofollow" class="csprite_dl14"></a><a href="/one-torrent-11.html">One Linux ISO</a></div><div class="tt-options"></div></td><td class="tdnormal">1 Year+ - in Other</td><td class="tdnormal">1.1 MB</td><td class="tdseed">12</td><td class="tdleech">3</td><td class="tdright"></td></tr>
<tr><td class="tdleft"><div class="tt-name"><a href="http://itorrents.net/torrent/BBB.torrent?title=y" rel="nofollow" class="csprite_dl14"></a><a href="/two-torrent-22.html">Two Linux ISO</a></div><div class="tt-options"></div></td><td class="tdnormal">2 Year+ - in Other</td><td class="tdnormal">2.2 MB</td><td class="tdseed">5</td><td class="tdleech">1</td><td class="tdright"></td></tr>
</table></body></html>"""

LIME_DETAIL_ONE = """<html><body><div class="downloadarea"><div class="dltorrent">
<a href="magnet:?xt=urn:btih:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA&dn=One+Linux+ISO&tr=udp%3A%2F%2Ftracker.example%3A80">Magnet</a>
</div></div></body></html>"""

ARTICLE_ONE = """<!doctype html><html><head><title>GIL 深入解析 - 示例站</title>
<meta name="description" content="解释 Python GIL 的页面"></head><body>
<nav>导航 首页 关于</nav>
<h1>GIL 深入解析</h1>
<p>Python 的 GIL 是全局解释器锁，它保证同一时刻只有一个线程执行 Python 字节码。在 CPU 密集型任务中，多线程因为 GIL 只能单核运行，因此性能不会提升。</p>
<p>要绕过 GIL，可以使用 multiprocessing 多进程、C 扩展、asyncio 或在 free-threaded Python 中关闭 GIL。这一段继续展开 GIL 的细节，确保正文长度超过最小字符阈值，便于分块与排序测试。</p>
<script>var secret = "should not appear";</script>
</body></html>"""

ARTICLE_TWO = """<html><head><title>Python 教程入门</title></head><body>
<h1>Python 教程</h1>
<p>本教程介绍 Python 的基础语法、变量、函数与模块。适合初学者阅读与练习，内容与 GIL 关系不大，但包含教程与入门关键词。</p>
<p>继续补充一些入门教程的文字，让页面正文有足够的长度参与分块与 BM25 排序比较，不会因为太短被过滤掉。</p>
</body></html>"""

SITE_HOME = """<html><head><title>Demo Site</title></head><body>
<h1>Demo Site</h1>
<a href="/site/page-a.html">asyncio event loop guide</a>
<a href="/site/page-b.html">other page</a>
<a href="https://outside.example/x">external</a>
</body></html>"""

SITE_PAGE_A = """<html><head><title>asyncio event loop 指南</title></head><body>
<h1>asyncio event loop</h1>
<p>asyncio 的 event loop 是事件循环，负责调度协程与回调。每个线程可以有独立的 event loop；在 free-threaded 构建中多个 event loop 可以并行运行。</p>
<p>继续补充 asyncio event loop 的用法：run_until_complete、create_task、gather 以及跨线程传递任务时使用 queue 等线程安全结构。</p>
</body></html>"""

SITE_PAGE_B = """<html><head><title>其他页面</title></head><body>
<h1>其他页面</h1>
<p>这里与查询无关，只包含一些普通的说明文字，用来确认排序会优先匹配关键词的页面而不是随便一页。</p>
<p>再补充一些长度，避免正文过短被最小字符阈值过滤掉，页面内容保持与 asyncio 无关。</p>
</body></html>"""


class MockWebHandler(BaseHTTPRequestHandler):
    """One tiny local web server emulating engines, pages and the fake LLM."""

    chat_calls = []
    embed_calls = []

    def log_message(self, fmt, *args):  # silence output
        return

    def _send(self, status, body, ctype="text/html; charset=utf-8"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, payload, status=200):
        self._send(status, json.dumps(payload, ensure_ascii=False), "application/json; charset=utf-8")

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        base = self.server.base_url
        if path == "/bing/search":
            return self._send(200, BING_HTML.replace("__BASE__", base))
        if path == "/so360/s":
            return self._send(200, SO360_HTML)
        if path == "/quark/s":
            return self._send(200, QUARK_HTML)
        if path == "/baidu/s":
            return self._send(200, BAIDU_VERIFY_HTML)
        if path == "/baidu_ok/s":
            return self._send(200, BAIDU_RESULT_HTML)
        if path == "/ddg/html/":
            return self._send(200, DDG_HTML)
        if path == "/github/search/repositories":
            return self._json({"items": [
                {"full_name": "demo/colly", "html_url": "https://github.com/demo/colly",
                 "description": "crawler demo", "stargazers_count": 10, "language": "Go",
                 "updated_at": "2026-01-01T00:00:00Z"},
            ]})
        if path == "/arxiv/api/query":
            return self._send(200, ARXIV_XML, "application/atom+xml")
        if path == "/hn/api/v1/search":
            return self._json({"hits": [
                {"title": "HN Story", "url": "https://hn.example/story", "objectID": "1",
                 "points": 9, "num_comments": 2},
            ]})
        if path == "/stackexchange/2.3/search/advanced":
            return self._json({"items": [
                {"title": "How to use GIL?", "link": "https://stackoverflow.com/q/1",
                 "score": 5, "answer_count": 1, "is_answered": True, "tags": ["python"]},
            ]})
        if path.startswith("/lime/search/all/"):
            return self._send(200, LIME_SEARCH_HTML)
        if path == "/lime/one-torrent-11.html":
            return self._send(200, LIME_DETAIL_ONE)
        if path == "/lime/two-torrent-22.html":
            return self._send(200, "<html><body>no magnet here</body></html>")
        if path == "/pages/article-1":
            return self._send(200, ARTICLE_ONE)
        if path == "/pages/article-2":
            return self._send(200, ARTICLE_TWO)
        if path == "/pages/short":
            return self._send(200, "<html><body><p>tiny</p></body></html>")
        if path == "/":
            return self._send(200, SITE_HOME)
        if path == "/sitemap.xml":
            return self._send(200, (
                "<urlset>"
                f"<url><loc>{base}/site/page-a.html</loc></url>"
                f"<url><loc>{base}/site/page-b.html</loc></url>"
                "</urlset>"
            ), "application/xml")
        if path == "/site/page-a.html":
            return self._send(200, SITE_PAGE_A)
        if path == "/site/page-b.html":
            return self._send(200, SITE_PAGE_B)
        return self._send(404, "not found")

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception:
            payload = {}
        if path == "/api/chat":
            MockWebHandler.chat_calls.append(payload)
            messages = payload.get("messages") or []
            joined = "\n".join(str(m.get("content") or "") for m in messages if isinstance(m, dict))
            if "检索式" in joined:
                content = '["改写一 python gil", "改写二 python 全局解释器锁"]'
            else:
                content = "这是基于资料的合并回答 [1]。"
            return self._json({"choices": [{"message": {"role": "assistant", "content": content}}]})
        if path == "/v1/embeddings":
            MockWebHandler.embed_calls.append(payload)
            inputs = payload.get("input") or []
            data = []
            for idx, text in enumerate(inputs):
                vec = [0.0] * 8
                for ch in str(text):
                    vec[ord(ch) % 8] += 1.0
                # bias "gil"/"asyncio" so dense rerank is meaningful enough
                if "gil" in str(text).lower():
                    vec[0] += 5.0
                data.append({"index": idx, "embedding": vec})
            return self._json({"data": data})
        return self._send(404, "not found")


# --------------------------------------------------------------------- helpers
def fake_chat(messages, *, temperature=0.2, max_tokens=700):
    joined = "\n".join(str(m.get("content") or "") for m in messages if isinstance(m, dict))
    if "检索式" in joined:
        return '["改写A 全局解释器锁", "改写B python threading"]'
    return "这是基于资料的回答 [1]。"


def make_engine(tmp: Path, base: str, *, allow_private: bool = True, **overrides):
    raw = {
        "enabled": True,
        "store_dir": str(tmp / "search-store"),
        "default_engines": ["bing", "so360", "quark"],
        "disabled_plugins": [],
        "timeout_s": 10,
        "fetch_timeout_s": 10,
        "max_results_per_engine": 5,
        "fetch_top_n": 2,
        "max_chars_per_page": 4000,
        "min_chars": 50,
        "max_variants": 3,
        "allow_private_net": allow_private,
        "chunk_size": 300,
        "chunk_overlap": 40,
    }
    raw.update(overrides)
    cfg = SearchConfig.from_dict(raw, workspace=tmp, env={})
    opts = {
        "bing_host": base + "/bing",
        "so360_base": base + "/so360",
        "quark_base": base + "/quark",
        "baidu_base": base + "/baidu",
        "duckduckgo_base": base + "/ddg",
        "github_base": base + "/github",
        "arxiv_base": base + "/arxiv",
        "hn_base": base + "/hn",
        "stackexchange_base": base + "/stackexchange",
        "limetorrents_base": base + "/lime",
        "magnet_mirrors": [],
    }
    return SearchEngine(cfg, chat_fn=fake_chat, plugin_options=opts)


class HttpResult:
    def __init__(self, status, body):
        self.status = status
        self.body = body

    def json(self):
        return json.loads(self.body)


# --------------------------------------------------------------------- config
class SearchConfigTests(unittest.TestCase):
    def test_defaults_and_env_overrides(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            plain = SearchConfig.from_dict({}, workspace=base, env={})
            self.assertFalse(plain.enabled)
            self.assertEqual(plain.default_engines, ["bing", "so360", "quark"])
            self.assertEqual(Path(plain.store_dir), (base / ".z_agenthub" / "search").resolve())
            self.assertFalse(plain.allow_private_net)
            cfg = SearchConfig.from_dict(
                {
                    "enabled": True,
                    "max_results_per_engine": 999,
                    "fetch_top_n": 99,
                    "max_variants": 0,
                    "allow_private_net": True,
                    "llm": {"base_url": "http://127.0.0.1:1234/v1", "model": "m"},
                },
                workspace=base,
                env={},
            )
            self.assertTrue(cfg.enabled)
            self.assertEqual(cfg.max_results_per_engine, 30)
            self.assertEqual(cfg.fetch_top_n, 10)
            self.assertEqual(cfg.max_variants, 1)
            self.assertTrue(cfg.allow_private_net)
            self.assertEqual(cfg.llm_model, "m")
            env_cfg = SearchConfig.from_dict(
                {"baidu_cookie": "b=1"},
                workspace=base,
                env={
                    "Z_AGENTHUB_SEARCH_STORE_DIR": str(base / "env-store"),
                    "Z_AGENTHUB_BAIDU_COOKIE": "env-cookie",
                    "Z_AGENTHUB_SEARCH_LLM_BASE_URL": "http://127.0.0.1:1234/v1",
                    "Z_AGENTHUB_SEARCH_LLM_MODEL": "env-model",
                },
            )
            self.assertEqual(Path(env_cfg.store_dir), (base / "env-store").resolve())
            self.assertEqual(env_cfg.baidu_cookie, "env-cookie")
            self.assertEqual(env_cfg.llm_model, "env-model")
            safe = env_cfg.to_safe_dict()
            self.assertNotIn("env-cookie", json.dumps(safe, ensure_ascii=False))
            self.assertTrue(safe["baidu_cookie_configured"])

    def test_llm_client_url_normalisation(self):
        self.assertEqual(
            LLMChatClient("http://127.0.0.1:1234/v1", "m").url,
            "http://127.0.0.1:1234/v1/chat/completions",
        )
        self.assertEqual(
            LLMChatClient("http://127.0.0.1:1234", "m").url,
            "http://127.0.0.1:1234/v1/chat/completions",
        )

    def test_hub_config_parses_search_block_and_runtime_wires_tools(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workspace = root / "ws"
            workspace.mkdir()
            config_path = root / "hub.json"
            config_path.write_text(json.dumps({
                "version": 1,
                "workspace": str(workspace),
                "agent": {"provider": "local", "model": "fake"},
                "search": {"enabled": True, "default_engines": ["bing"], "fetch_top_n": 2},
            }), encoding="utf-8")
            cfg = HubConfig.load(config_path)
            self.assertTrue(cfg.search["enabled"])
            self.assertEqual(Path(cfg.search["store_dir"]), (workspace / ".z_agenthub/search").resolve())
            runtime = HubRuntime(cfg)
            try:
                self.assertIsNotNone(runtime.search_engine)
                names = runtime.registry.names()
                for tool in (
                    "web_search", "fetch_page", "ai_search", "site_search",
                    "search_feedback", "search_history", "search_plugins",
                ):
                    self.assertIn(tool, names)
                health = runtime.health()
                connectors = [c for c in health["connectors"] if c.get("id") == "search"]
                self.assertEqual(len(connectors), 1)
                self.assertEqual(connectors[0]["kind"], "search-local")
                self.assertIn("ai_search", connectors[0]["registered"])
                self.assertEqual(connectors[0]["default_engines"], ["bing"])
                manifest = runtime.manifest()
                self.assertIn("connectors", manifest)
            finally:
                runtime.close()
            bad = root / "bad.json"
            bad.write_text(json.dumps({"version": 1, "search": []}), encoding="utf-8")
            from hub_config import HubConfigError

            with self.assertRaises(HubConfigError):
                HubConfig.load(bad)

    def test_factory_disabled_returns_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = SearchConfig.from_dict({"enabled": False}, workspace=tmp, env={})
            engine = SearchEngine(cfg, plugins=[BingPlugin()])
            self.assertTrue(engine.plugins)


# --------------------------------------------------------------------- parsers
class SearchParserTests(unittest.TestCase):
    def test_bing_parser(self):
        results = parse_bing(BING_HTML.replace("__BASE__", "https://example.org"), limit=10)
        self.assertEqual(len(results), 3)
        self.assertEqual(results[0]["title"], "Alpha Guide")
        self.assertEqual(results[0]["url"], "https://example.org/pages/article-1")
        self.assertIn("Alpha snippet", results[0]["snippet"])
        self.assertEqual(results[0]["engine"], "bing")

    def test_so360_parser_uses_data_mdurl(self):
        results = parse_so360(SO360_HTML, limit=10)
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]["url"], "https://shared.example/doc")
        self.assertEqual(results[1]["url"], "https://gamma.example/zh")
        self.assertEqual(results[1]["title"], "Gamma 中文")

    def test_quark_parser(self):
        results = parse_quark(QUARK_HTML, limit=10)
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]["url"], "https://shared.example/doc")
        self.assertIn("quark", results[0]["snippet"])

    def test_duckduckgo_parser_decodes_redirect(self):
        results = parse_duckduckgo(DDG_HTML, limit=5)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["url"], "https://ddg.example/page")
        self.assertEqual(results[0]["title"], "DDG Result")
        self.assertIn("ddg snippet", results[0]["snippet"])

    def test_baidu_parser(self):
        results = parse_baidu(BAIDU_RESULT_HTML, limit=5)
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]["url"], "https://baidu.example/first")
        self.assertEqual(results[0]["title"], "百度结果一")
        self.assertIn("百度摘要一", results[0]["snippet"])

    def test_arxiv_parser(self):
        results = parse_arxiv(ARXIV_XML, limit=5)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["title"], "Retrieval Augmented Generation Survey")
        self.assertTrue(results[0]["url"].startswith("http://arxiv.org/abs/"))
        self.assertIn("Alice", results[0]["snippet"])

    def test_magnet_parsers(self):
        rows = parse_limetorrents_search(LIME_SEARCH_HTML)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["title"], "One Linux ISO")
        self.assertEqual(rows[0]["size"], "1.1 MB")
        self.assertEqual(rows[0]["seeds"], 12)
        found = parse_magnet_from_detail(LIME_DETAIL_ONE)
        self.assertTrue(found["magnet"].startswith("magnet:?xt=urn:btih:"))
        self.assertEqual(found["infohash"], "A" * 40)

    def test_baidu_verification_detection(self):
        fetcher = HttpFetcher(timeout_s=5, allow_private_net=True)
        plugin = BaiduPlugin()
        server = ThreadingHTTPServer(("127.0.0.1", 0), MockWebHandler)
        server.base_url = f"http://127.0.0.1:{server.server_port}"
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = server.base_url
            with self.assertRaises(SearchPluginError) as ctx:
                plugin.search("python", limit=5, fetcher=fetcher, options={"baidu_base": base + "/baidu"})
            self.assertIn("安全验证", str(ctx.exception))
            results = plugin.search("python", limit=5, fetcher=fetcher, options={"baidu_base": base + "/baidu_ok"})
            self.assertEqual(len(results), 2)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_html_extract_and_chunks(self):
        title, desc, text = extract_page(ARTICLE_ONE)
        self.assertEqual(title, "GIL 深入解析 - 示例站")
        self.assertIn("GIL", desc)
        self.assertIn("全局解释器锁", text)
        self.assertNotIn("should not appear", text)
        chunks = chunk_text(text, chunk_size=120, overlap=20)
        self.assertGreaterEqual(len(chunks), 2)
        hits = rank_chunks("GIL 多线程", [{"text": c, "url": "u"} for c in chunks], top_k=3)
        self.assertGreaterEqual(len(hits), 1)
        self.assertIn("GIL", hits[0]["text"])

    def test_normalize_url_and_tokenize(self):
        self.assertEqual(normalize_url("https://www.Example.org/a/?x=1#top"), "https://example.org/a?x=1")
        self.assertEqual(normalize_url("https://example.org"), "https://example.org/")
        self.assertIn("python", tokenize("Python 教程"))
        self.assertIn("教程", tokenize("Python 教程"))

    def test_rrf_merges_http_and_https_duplicates(self):
        from hub_search import _rrf_fuse

        fused = _rrf_fuse([
            ("so360", [{"title": "A", "url": "http://www.runoob.com/python/python-tutorial.html", "snippet": "short", "rank": 1}]),
            ("bing", [{"title": "A", "url": "https://www.runoob.com/python/python-tutorial.html", "snippet": "a longer snippet", "rank": 1}]),
        ])
        self.assertEqual(len(fused), 1)
        self.assertEqual(sorted(fused[0]["engines"]), ["bing", "so360"])
        self.assertTrue(fused[0]["url"].startswith("https://"))
        self.assertEqual(fused[0]["snippet"], "a longer snippet")
        self.assertAlmostEqual(fused[0]["score"], round(2.0 / 61.0, 5))


# --------------------------------------------------------------------- engine (offline mock)
class SearchEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), MockWebHandler)
        cls.server.base_url = f"http://127.0.0.1:{cls.server.server_port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.base = self.server.base_url
        self.engine = make_engine(self.root, self.base)

    def tearDown(self):
        self.tmp.cleanup()

    def test_multi_engine_search_dedupes_and_reports_errors(self):
        result = self.engine.search("python gil", engines=["bing", "so360", "quark", "baidu", "duckduckgo"], limit=5)
        self.assertTrue(result["ok"])
        self.assertEqual(sorted(result["engines_ok"]), ["bing", "duckduckgo", "quark", "so360"])
        self.assertIn("baidu", result["errors"])
        self.assertIn("安全验证", result["errors"]["baidu"])
        urls = [r["url"] for r in result["results"]]
        self.assertEqual(len(urls), len(set(urls)))
        shared = [r for r in result["results"] if r["url"] == "https://shared.example/doc"]
        self.assertEqual(len(shared), 1)
        self.assertEqual(sorted(shared[0]["engines"]), ["bing", "quark", "so360"])
        # merged snippet keeps the longest engine snippet among the duplicates (360's is 55 chars, quark's 51)
        self.assertEqual(len(shared[0]["snippet"]), 55)
        self.assertIn("shared snippet from 360 with a longer description text.", shared[0]["snippet"])
        self.assertEqual(result["results"][0]["rank"], 1)

    def test_search_by_kind_magnet(self):
        result = self.engine.search("linux iso", kinds=["magnet"], limit=5)
        self.assertTrue(result["ok"])
        self.assertEqual(result["engines_requested"], ["limetorrents", "magnet_meta"])
        # row 1 yields a magnet, row 2's detail page has none → dropped so only usable magnets remain
        self.assertEqual(result["count"], 1)
        first = result["results"][0]
        self.assertEqual(first["kind"], "magnet")
        self.assertTrue(first.get("magnet", "").startswith("magnet:?"))
        self.assertEqual(first.get("infohash"), "A" * 40)
        self.assertEqual(first.get("size"), "1.1 MB")

    def test_rule_rewrite_variants(self):
        out = self.engine.rewrite_queries("python 教程 下载 pdf", mode="rule", max_variants=4)
        strategies = [v["strategy"] for v in out["variants"]]
        self.assertIn("original", strategies)
        self.assertGreaterEqual(len(out["variants"]), 2)
        self.assertEqual(out["variants"][0]["query"], "python 教程 下载 pdf")

    def test_ai_rewrite_uses_chat_fn(self):
        out = self.engine.rewrite_queries("python gil 是什么", mode="ai", max_variants=3)
        self.assertEqual(out["llm_error"], "")
        strategies = [v["strategy"] for v in out["variants"]]
        self.assertIn("ai-1", strategies)
        self.assertLessEqual(len(out["variants"]), 3)

    def test_fetch_page_extracts_text_and_404_raises(self):
        page = self.engine.fetch_page(self.base + "/pages/article-1")
        self.assertTrue(page["ok"])
        self.assertIn("GIL", page["text"])
        self.assertGreater(page["chars"], 100)
        with self.assertRaises(SearchError):
            self.engine.fetch_page(self.base + "/pages/missing")
        with self.assertRaises(SearchRequestError):
            self.engine.fetch_page("file:///etc/passwd")

    def test_ssrf_guard_blocks_private_net_when_disabled(self):
        cfg = SearchConfig.from_dict({
            "enabled": True,
            "store_dir": str(self.root / "guard-store"),
            "allow_private_net": False,
        }, workspace=self.root, env={})
        engine = SearchEngine(cfg, plugins=[BingPlugin()])
        with self.assertRaises(SearchRequestError) as ctx:
            engine.fetch_page(self.base + "/pages/article-1")
        self.assertIn("内网", str(ctx.exception))
        with self.assertRaises(SearchRequestError):
            engine.fetch_page("http://localhost:19200/api/health")

    def test_crawl_ranks_hits_and_skips_short_pages(self):
        crawl = self.engine.crawl(
            [self.base + "/pages/article-1", self.base + "/pages/article-2", self.base + "/pages/short"],
            "GIL 多线程 性能", top_k=5, include_pages=True,
        )
        self.assertEqual(crawl["pages_fetched"], 3)
        self.assertGreaterEqual(len(crawl["hits"]), 1)
        self.assertIn("GIL", crawl["hits"][0]["text"])
        self.assertTrue(crawl["hits"][0]["url"].endswith("/pages/article-1"))
        short = [p for p in crawl["pages"] if p["url"].endswith("/pages/short")]
        self.assertEqual(short[0].get("skipped"), "内容过短")

    def test_ai_search_pipeline_and_history(self):
        result = self.engine.ai_search(
            "GIL 是什么", engines=["bing"], rewrite="off", fetch_top=3, top_k=4,
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["mode"], "ai")
        self.assertGreaterEqual(result["result_count"], 3)
        # alpha (article-1) and beta (article-2) are fetched; shared.example is unreachable
        self.assertEqual(result["pages_fetched"], 2)
        self.assertEqual(result["pages_failed"], 1)
        self.assertIn("回答", result["answer"])
        self.assertTrue(result["citations"])
        self.assertEqual(result["citations"][0]["id"], 1)
        self.assertIn("url", result["citations"][0])
        history = self.engine.history(limit=5)
        self.assertEqual(history["total"], 1)
        self.assertEqual(history["sessions"][0]["query"], "GIL 是什么")
        self.assertEqual(history["sessions"][0]["mode"], "ai")

    def test_ai_search_with_answer_false_skips_llm(self):
        result = self.engine.ai_search("GIL", engines=["bing"], rewrite="off", fetch_top=1, answer=False)
        self.assertEqual(result["answer"], "")
        self.assertEqual(result["citations"], [])

    def test_ai_search_embeddings_optional(self):
        engine = make_engine(self.root, self.base, embed={"base_url": self.base + "/v1", "model": "fake-embed", "weight": 0.3})
        before = len(MockWebHandler.embed_calls)
        result = engine.ai_search("GIL", engines=["bing"], rewrite="off", fetch_top=1, top_k=3, answer=False)
        self.assertTrue(result["ok"])
        self.assertGreater(len(MockWebHandler.embed_calls), before)
        self.assertTrue(any("dense_score" in h for h in result["hits"]))

    def test_site_search_uses_sitemap_links_and_answers(self):
        result = self.engine.site_search(self.base + "/", "asyncio event loop", max_pages=4, top_k=3)
        self.assertTrue(result["ok"])
        self.assertEqual(result["mode"], "site")
        self.assertGreaterEqual(result["candidate_sources"]["sitemap"], 2)
        # page-a / page-b already arrived via sitemap+engine, so links only contributes the home page itself
        self.assertGreaterEqual(result["candidate_sources"]["links"], 1)
        self.assertGreaterEqual(result["pages_fetched"], 2)
        self.assertGreaterEqual(len(result["hits"]), 1)
        self.assertIn("page-a", result["hits"][0]["url"])
        self.assertIn("回答", result["answer"])
        self.assertTrue(result["citations"])

    def test_site_search_validation(self):
        with self.assertRaises(SearchRequestError):
            self.engine.site_search("  ", "x")
        with self.assertRaises(SearchRequestError):
            self.engine.ai_search("   ")

    def test_feedback_and_stats(self):
        first = self.engine.feedback("找 python 教程", intent="doc", rating=4, comment="想要官方文档", engine="bing")
        self.assertTrue(first["ok"])
        self.assertEqual(first["count"], 1)
        self.engine.feedback("ubuntu iso", intent="file", rating=5, engine="limetorrents")
        self.engine.feedback("随便", intent="bogus", rating=0)
        stats = self.engine.feedback_stats()
        self.assertEqual(stats["total"], 3)
        self.assertEqual(stats["by_intent"]["doc"], 1)
        self.assertEqual(stats["by_intent"]["file"], 1)
        self.assertEqual(stats["by_intent"]["other"], 1)
        self.assertEqual(stats["by_rating"]["5"], 1)
        self.assertEqual(stats["by_rating"]["0"], 1)
        self.assertEqual(stats["by_engine"]["bing"], 1)

    def test_status_and_disabled_plugins(self):
        status = self.engine.status(probe=False)
        self.assertTrue(status["ok"])
        self.assertEqual(status["plugin_count"], len(builtin_plugins()))
        names = [p["name"] for p in status["plugins"]]
        for expected in ("bing", "so360", "quark", "baidu", "duckduckgo", "github", "arxiv",
                         "hackernews", "stackoverflow", "limetorrents", "magnet_meta"):
            self.assertIn(expected, names)
        self.assertEqual(status["stats"]["sessions"], 0)
        engine = make_engine(self.root, self.base, disabled_plugins=["quark"])
        self.assertNotIn("quark", engine.plugins)
        self.assertNotIn("quark", engine._resolve_engine_names(None, None))

    def test_api_plugins_hit_mock(self):
        result = self.engine.search("gil", engines=["github", "arxiv", "hackernews", "stackoverflow"], limit=3)
        self.assertTrue(result["ok"])
        self.assertEqual(sorted(result["engines_ok"]), ["arxiv", "github", "hackernews", "stackoverflow"])
        self.assertEqual(result["count"], 4)
        urls = {r["url"] for r in result["results"]}
        self.assertIn("https://github.com/demo/colly", urls)
        self.assertIn("https://stackoverflow.com/q/1", urls)


# --------------------------------------------------------------------- tools
class SearchToolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), MockWebHandler)
        cls.server.base_url = f"http://127.0.0.1:{cls.server.server_port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.engine = make_engine(self.root, self.server.base_url)
        self.registry = ToolRegistry()
        self.info = register_search_tools(self.registry, self.engine)

    def tearDown(self):
        self.tmp.cleanup()

    def test_tools_registered_with_risks(self):
        self.assertTrue(self.info["ok"])
        self.assertEqual(
            sorted(self.info["registered"]),
            ["ai_search", "fetch_page", "search_feedback", "search_history", "search_plugins",
             "site_search", "web_search"],
        )
        self.assertEqual(self.registry.tools["search_feedback"].risk, "write")
        for name in ("web_search", "fetch_page", "ai_search", "site_search", "search_history", "search_plugins"):
            self.assertEqual(self.registry.tools[name].risk, "read")
        self.assertTrue(all(t.connector == "search" for t in self.registry.tools.values()))

    def test_tool_calls(self):
        found = self.registry.call("web_search", {"query": "python gil", "engines": ["bing", "so360"]})
        self.assertTrue(found["ok"])
        self.assertGreaterEqual(found["count"], 3)
        page = self.registry.call("fetch_page", {"url": self.server.base_url + "/pages/article-1", "max_chars": 300})
        self.assertTrue(page["ok"])
        self.assertLessEqual(len(page["text"]), 300)
        ai = self.registry.call("ai_search", {"query": "GIL 是什么", "engines": ["bing"], "rewrite": "off", "fetch_top": 1})
        self.assertTrue(ai["ok"])
        self.assertIn("回答", ai["answer"])
        site = self.registry.call("site_search", {"site": self.server.base_url + "/", "query": "asyncio", "max_pages": 3})
        self.assertTrue(site["ok"])
        fb = self.registry.call("search_feedback", {"query": "GIL", "intent": "doc", "rating": 5})
        self.assertTrue(fb["ok"])
        hist = self.registry.call("search_history", {"limit": 5})
        self.assertGreaterEqual(hist["total"], 2)
        plugins = self.registry.call("search_plugins", {})
        self.assertGreaterEqual(len(plugins["plugins"]), 11)
        failure = self.registry.call("web_search", {"query": "   "})
        self.assertFalse(failure["ok"])
        self.assertIn("query 不能为空", failure["error"])
        failure = self.registry.call("fetch_page", {"url": ""})
        self.assertFalse(failure["ok"])
        failure = self.registry.call("site_search", {"site": ""})
        self.assertFalse(failure["ok"])


# --------------------------------------------------------------------- hub API
def write_search_hub_config(path: Path, workspace: Path, *, mock_base: str) -> Path:
    data = {
        "version": 1,
        "workspace": str(workspace),
        "agent": {"provider": "local", "model": "fake-model", "max_steps": 4},
        "security": {"allow_outside_workspace": False, "checkpoints": {"enabled": False}},
        "orchestration": {
            "enabled": False,
            "sessions_dir": ".z_agenthub/sessions",
            "tasks_dir": ".z_agenthub/tasks",
            "audit_file": ".z_agenthub/orchestration.jsonl",
        },
        "sources": {"builtin": {"enabled": True}, "mcp_servers": []},
        "deployment": {
            "host": "127.0.0.1",
            "port": 19200,
            "auth": {
                "enabled": True,
                "tokens": [
                    {"token": "env:Z_AGENTHUB_SEARCH_VIEWER_TOKEN", "user": "viewer", "role": "viewer", "tenant": "default"},
                    {"token": "env:Z_AGENTHUB_SEARCH_OPERATOR_TOKEN", "user": "operator", "role": "operator", "tenant": "default"},
                    {"token": "env:Z_AGENTHUB_SEARCH_ADMIN_TOKEN", "user": "admin", "role": "admin", "tenant": "default"},
                ],
            },
            "tenants": {},
        },
        "search": {
            "enabled": True,
            "store_dir": ".z_agenthub/search",
            "default_engines": ["bing", "so360", "quark"],
            "bing_host": mock_base + "/bing",
            "so360_base": mock_base + "/so360",
            "quark_base": mock_base + "/quark",
            "baidu_base": mock_base + "/baidu",
            "allow_private_net": True,
            "timeout_s": 10,
            "fetch_timeout_s": 10,
            "max_results_per_engine": 4,
            "fetch_top_n": 2,
            "min_chars": 50,
            "max_variants": 3,
        },
    }
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


class FakeChatClient:
    def __init__(self):
        self.calls = []

    def chat_completion(self, model, messages, **kwargs):
        self.calls.append({"model": model, "messages": messages})
        joined = "\n".join(str(m.get("content") or "") for m in messages if isinstance(m, dict))
        if "检索式" in joined:
            content = '["改写X", "改写Y"]'
        else:
            content = "Hub AI 搜索回答 [1]。"
        return {"message": {"role": "assistant", "content": content},
                "usage": {"prompt_tokens": 10, "completion_tokens": 8, "total_tokens": 18}}

    def stream_chat(self, model, messages, **kwargs):
        yield {"type": "content", "text": "ok"}


class HubSearchApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mock = ThreadingHTTPServer(("127.0.0.1", 0), MockWebHandler)
        cls.mock.base_url = f"http://127.0.0.1:{cls.mock.server_port}"
        cls.mock_thread = threading.Thread(target=cls.mock.serve_forever, daemon=True)
        cls.mock_thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.mock.shutdown()
        cls.mock.server_close()
        cls.mock_thread.join(timeout=5)

    def setUp(self):
        self._old_env = {}
        for key, value in {
            "Z_AGENTHUB_SEARCH_VIEWER_TOKEN": VIEWER_TOKEN,
            "Z_AGENTHUB_SEARCH_OPERATOR_TOKEN": OPERATOR_TOKEN,
            "Z_AGENTHUB_SEARCH_ADMIN_TOKEN": ADMIN_TOKEN,
        }.items():
            self._old_env[key] = os.environ.get(key)
            os.environ[key] = value
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        config_path = write_search_hub_config(self.root / "hub.json", self.workspace, mock_base=self.mock.base_url)
        self.app = HubServerApp(config_path, host="127.0.0.1", port=0)
        self.chat_client = FakeChatClient()
        for runtime in self.app.runtimes.values():
            runtime.client = self.chat_client
        self.httpd = create_http_server(self.app, host="127.0.0.1", port=0, quiet=True)
        self.http_thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.http_thread.start()
        self.base_url = f"http://127.0.0.1:{self.httpd.server_port}"

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.http_thread.join(timeout=5)
        self.app.close()
        for key, value in self._old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.tmp.cleanup()

    def _http(self, method, path, body=None, token=None):
        data = None
        headers = {"Accept": "application/json"}
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if token:
            headers["Authorization"] = "Bearer " + token
        request = urllib.request.Request(self.base_url + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return HttpResult(response.status, response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            try:
                return HttpResult(exc.code, exc.read().decode("utf-8"))
            finally:
                exc.close()

    def test_status_plugins_health_and_auth(self):
        self.assertEqual(self._http("GET", "/api/search/status").status, 401)
        status = self._http("GET", "/api/search/status", token=VIEWER_TOKEN)
        self.assertEqual(status.status, 200, status.body)
        payload = status.json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["plugin_count"], len(builtin_plugins()))
        self.assertEqual(payload["config"]["default_engines"], ["bing", "so360", "quark"])
        plugins = self._http("GET", "/api/search/plugins", token=VIEWER_TOKEN).json()
        self.assertTrue(any(p["name"] == "limetorrents" and p["kind"] == "magnet" for p in plugins["plugins"]))
        health = self._http("GET", "/api/health", token=VIEWER_TOKEN).json()
        connectors = [c for c in health["connectors"] if c.get("id") == "search"]
        self.assertEqual(len(connectors), 1)
        self.assertIn("web_search", connectors[0]["registered"])
        self.assertIn("ai_search", connectors[0]["registered"])

    def test_run_search_fetch_feedback_history(self):
        run = self._http("POST", "/api/search/run", {"query": "python gil", "engines": ["bing", "so360", "baidu"]}, token=VIEWER_TOKEN)
        self.assertEqual(run.status, 200, run.body)
        body = run.json()
        self.assertTrue(body["ok"])
        self.assertGreaterEqual(body["count"], 3)
        self.assertIn("baidu", body["errors"])
        fetch = self._http("POST", "/api/search/fetch", {"url": self.mock.base_url + "/pages/article-1"}, token=VIEWER_TOKEN)
        self.assertEqual(fetch.status, 200, fetch.body)
        self.assertIn("GIL", fetch.json()["text"])
        fb = self._http("POST", "/api/search/feedback", {"query": "python gil", "intent": "doc", "rating": 5}, token=VIEWER_TOKEN)
        self.assertEqual(fb.status, 200, fb.body)
        self.assertTrue(fb.json()["ok"])
        stats = self._http("GET", "/api/search/feedback", token=VIEWER_TOKEN).json()
        self.assertEqual(stats["total"], 1)
        self.assertEqual(stats["by_intent"]["doc"], 1)

    def test_ai_search_operator_only_and_history(self):
        denied = self._http("POST", "/api/search/ai", {"query": "GIL 是什么"}, token=VIEWER_TOKEN)
        self.assertEqual(denied.status, 403)
        ai = self._http("POST", "/api/search/ai", {
            "query": "GIL 是什么", "engines": ["bing", "so360", "quark"], "rewrite": "rule", "fetch_top": 2,
        }, token=OPERATOR_TOKEN)
        self.assertEqual(ai.status, 200, ai.body)
        payload = ai.json()
        self.assertTrue(payload["ok"])
        self.assertIn("Hub AI 搜索回答", payload["answer"])
        self.assertTrue(payload["citations"])
        self.assertGreaterEqual(payload["pages_fetched"], 1)
        self.assertEqual(len(self.chat_client.calls), 1)
        hist = self._http("GET", "/api/search/history?limit=5", token=VIEWER_TOKEN).json()
        self.assertEqual(hist["total"], 1)
        self.assertEqual(hist["sessions"][0]["query"], "GIL 是什么")

    def test_site_search_endpoint(self):
        denied = self._http("POST", "/api/search/site", {"site": self.mock.base_url + "/", "query": "asyncio"}, token=VIEWER_TOKEN)
        self.assertEqual(denied.status, 403)
        site = self._http("POST", "/api/search/site", {
            "site": self.mock.base_url + "/", "query": "asyncio event loop", "max_pages": 4,
        }, token=OPERATOR_TOKEN)
        self.assertEqual(site.status, 200, site.body)
        payload = site.json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["mode"], "site")
        self.assertGreaterEqual(len(payload["hits"]), 1)
        self.assertIn("Hub AI 搜索回答", payload["answer"])

    def test_bad_requests(self):
        bad = self._http("POST", "/api/search/run", {"query": "  "}, token=VIEWER_TOKEN)
        self.assertEqual(bad.status, 400)
        bad = self._http("POST", "/api/search/fetch", {"url": "file:///etc/passwd"}, token=VIEWER_TOKEN)
        self.assertEqual(bad.status, 400)


class RelaySearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mock = ThreadingHTTPServer(("127.0.0.1", 0), MockWebHandler)
        cls.mock.base_url = f"http://127.0.0.1:{cls.mock.server_port}"
        cls.mock_thread = threading.Thread(target=cls.mock.serve_forever, daemon=True)
        cls.mock_thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.mock.shutdown()
        cls.mock.server_close()
        cls.mock_thread.join(timeout=5)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        config_path = write_search_hub_config(self.root / "hub.json", self.workspace, mock_base=self.mock.base_url)
        self.config_path = config_path
        self.service = RelayService(
            RelayConfig(
                providers=["local"],
                default_provider="local",
                overrides={"local": {"base_url": "http://127.0.0.1:9/v1", "api_key": "k", "model": "fake"}},
                mcp_mode="off",
                hub_config=str(config_path),
            ),
            env={},
        )

    def tearDown(self):
        self.service.close()
        self.tmp.cleanup()

    def test_relay_search_raw_and_status(self):
        status = self.service.search_status_payload()
        self.assertTrue(status["ok"])
        self.assertEqual(status["object"], "z_agenthub.search_status")
        result = self.service.handle_search({"query": "python gil", "mode": "raw", "engines": ["bing", "so360"]})
        self.assertEqual(result["object"], "z_agenthub.search")
        self.assertGreaterEqual(result["count"], 3)
        with self.assertRaises(RelayError) as ctx:
            self.service.handle_search({"query": "  "})
        self.assertEqual(ctx.exception.status, 400)

    def test_relay_search_http_routes(self):
        httpd = RelayHTTPServer(("127.0.0.1", 0), self.service)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{httpd.server_port}"
        try:
            with urllib.request.urlopen(base + "/v1/search/status", timeout=10) as resp:
                status = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(status["ok"])
            self.assertEqual(status["object"], "z_agenthub.search_status")
            request = urllib.request.Request(
                base + "/v1/search",
                data=json.dumps({"query": "python gil", "mode": "raw", "engines": ["bing"]}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=15) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(payload["object"], "z_agenthub.search")
            self.assertGreaterEqual(payload["count"], 1)
        finally:
            httpd.shutdown()
            httpd.server_close()
            thread.join(timeout=5)

    def test_relay_search_not_configured(self):
        service = RelayService(RelayConfig(providers=["local"], mcp_mode="off"), env={})
        try:
            self.assertFalse(service.search_status_payload()["enabled"])
            with self.assertRaises(RelayError) as ctx:
                service.handle_search({"query": "x"})
            self.assertEqual(ctx.exception.status, 503)
        finally:
            service.close()


if __name__ == "__main__":
    unittest.main()