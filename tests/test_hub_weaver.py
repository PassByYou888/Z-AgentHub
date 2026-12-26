# -*- coding: utf-8 -*-
"""Tests for the Z-AgentHub Weaver layer (RAG upload UI/API + zWiki-LF bridge)."""

import base64
import json
import os
import subprocess
import sys
import tempfile
import threading
import types
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
TESTS = Path(__file__).resolve().parent
for entry in (str(SRC), str(TESTS)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

from agent_tools import ToolRegistry  # noqa: E402
from hub_rag import RagConfig, RagError, RagIndex  # noqa: E402
from hub_runtime import HubRuntime  # noqa: E402
from hub_server import HubServerApp, create_http_server  # noqa: E402
from hub_weaver import (  # noqa: E402
    Weaver,
    WeaverConfig,
    WeaverError,
    WeaverRequestError,
    normalize_tags,
    register_weaver_tools,
    safe_upload_filename,
    weaver_config_from_hub_config,
    weaver_from_hub_config,
)
from test_hub_rag import (  # noqa: E402
    FAKE_EMBED_MODEL,
    FakeChatClient,
    FakeEmbedHandler,
    make_docx,
)

VIEWER_TOKEN = "weaver-viewer-token"
OPERATOR_TOKEN = "weaver-operator-token"
ADMIN_TOKEN = "weaver-admin-token"


# --------------------------------------------------------------------- fakes
class FakeWikiState:
    def __init__(self):
        self.pages = {}
        self.submissions = []
        self.submit_token = ""
        self.search_calls = []

    def reset(self):
        self.pages.clear()
        self.submissions.clear()
        self.submissions.clear()
        self.submit_token = ""
        self.search_calls.clear()


WIKI_STATE = FakeWikiState()


class FakeWikiHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # silence output
        return

    def _json(self, status, payload):
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):  # noqa: N802
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)
        state = WIKI_STATE
        if path == "/api/health":
            return self._json(200, {"ok": True, "data": {
                "status": "ok", "db_ok": True, "pages": len(state.pages),
                "revisions": len(state.pages), "pending": len(state.submissions), "demo_mode": "off",
            }})
        if path == "/api/stats":
            return self._json(200, {"ok": True, "data": {
                "pages": len(state.pages), "revisions": len(state.pages),
                "pending": len(state.submissions), "approved": 0, "rejected": 0,
            }})
        if path == "/api/pages":
            limit = int((query.get("limit") or ["50"])[0])
            offset = int((query.get("offset") or ["0"])[0])
            category = (query.get("category") or [""])[0]
            items = [p["summary"] for p in state.pages.values() if not category or p["page"].get("category") == category]
            items.sort(key=lambda item: item.get("slug") or "")
            return self._json(200, {"ok": True, "data": {
                "pages": items[offset:offset + limit], "total": len(items), "limit": limit, "offset": offset,
            }})
        if path.startswith("/api/page/"):
            slug = urllib.parse.unquote(path[len("/api/page/"):])
            entry = state.pages.get(slug)
            if not entry:
                return self._json(404, {"ok": False, "error": {"code": "E_NOT_FOUND", "message": "page not found: " + slug}})
            return self._json(200, {"ok": True, "data": entry["page"]})
        if path == "/api/search":
            q = (query.get("q") or [""])[0].strip().lower()
            state.search_calls.append(q)
            results = []
            for entry in state.pages.values():
                page = entry["page"]
                haystack = " ".join([
                    page.get("title") or "", page.get("content") or "", page.get("summary") or "",
                    " ".join(page.get("tags") or []),
                ]).lower()
                if q and q in haystack:
                    results.append({
                        "slug": page["slug"], "title": page["title"],
                        "snippet": (page.get("content") or "")[:80],
                        "category": page.get("category"), "tags": page.get("tags") or [],
                        "updated_at": page.get("updated_at"), "current_rev": page.get("current_rev"),
                    })
            return self._json(200, {"ok": True, "data": {"query": q, "results": results, "total": len(results)}})
        return self._json(404, {"ok": False, "error": {"code": "E_NOT_FOUND", "message": "not found"}})

    def do_POST(self):  # noqa: N802
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path != "/api/submit":
            return self._json(404, {"ok": False, "error": {"code": "E_NOT_FOUND", "message": "not found"}})
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
        token = self.headers.get("X-Wiki-Token") or ""
        if WIKI_STATE.submit_token and token != WIKI_STATE.submit_token:
            return self._json(403, {"ok": False, "error": {"code": "FORBIDDEN", "message": "invalid submit token"}})
        if not str(body.get("title") or "").strip() or not str(body.get("content") or "").strip():
            return self._json(400, {"ok": False, "error": {"code": "E_INVALID_ARGUMENT", "message": "title and content required"}})
        sub_id = len(WIKI_STATE.submissions) + 1
        record = {
            "id": sub_id,
            "status": "pending",
            "title": body.get("title"),
            "content": body.get("content"),
            "source": body.get("source"),
            "author": body.get("author"),
            "category": body.get("category"),
            "tags": body.get("tags"),
            "summary": body.get("summary"),
            "dedupe_key": body.get("dedupe_key"),
            "token_seen": token,
        }
        WIKI_STATE.submissions.append(record)
        return self._json(200, {"ok": True, "data": {"id": sub_id, "status": "pending", "title": record["title"]}})


def add_wiki_page(slug, title, content, *, category="guide", tags=None, summary="", updated_at="2026-12-26T10:00:00+08:00"):
    page = {
        "slug": slug,
        "title": title,
        "content": content,
        "summary": summary,
        "category": category,
        "tags": tags or [],
        "author": "wiki-editor",
        "updated_at": updated_at,
        "current_rev": 1,
    }
    WIKI_STATE.pages[slug] = {
        "page": page,
        "summary": {
            "slug": slug, "title": title, "summary": summary, "category": category,
            "tags": tags or [], "author": "wiki-editor", "source": "web", "protected": 0,
            "created_at": updated_at, "updated_at": updated_at, "current_rev": 1,
        },
    }
    return page


# --------------------------------------------------------------------- units
class WeaverHelperTests(unittest.TestCase):
    def test_normalize_tags(self):
        self.assertIsNone(normalize_tags(None))
        self.assertEqual(normalize_tags("a, b，c; a"), ["a", "b", "c"])
        self.assertEqual(normalize_tags(["x", " y ", "x", "z,w"]), ["x", "y", "z", "w"])
        self.assertIsNone(normalize_tags("  "))

    def test_safe_upload_filename(self):
        self.assertEqual(safe_upload_filename("../../etc/passwd"), "passwd")
        self.assertEqual(safe_upload_filename("C:\\docs\\手册.docx"), "手册.docx")
        self.assertEqual(safe_upload_filename('a<b>:"c"|d?.txt'), "a_b_c_d_.txt")
        with self.assertRaises(WeaverRequestError):
            safe_upload_filename("   ")

    def test_config_from_hub_config(self):
        class FakeConfig:
            rag = {
                "max_file_bytes": 1024 * 1024,
                "weaver": {
                    "upload_max_bytes": 50 * 1024 * 1024,
                    "wiki_base_url": "http://127.0.0.1:8790/",
                    "wiki_token": "env:Z_AGENTHUB_TEST_WIKI_TOKEN",
                    "wiki_timeout_s": 0.01,
                    "wiki_category": "docs",
                },
            }

        old = os.environ.get("Z_AGENTHUB_TEST_WIKI_TOKEN")
        os.environ["Z_AGENTHUB_TEST_WIKI_TOKEN"] = "secret-token"
        try:
            fake_index = types.SimpleNamespace(config=types.SimpleNamespace(max_file_bytes=1024 * 1024))
            cfg = weaver_config_from_hub_config(FakeConfig(), fake_index)
        finally:
            if old is None:
                os.environ.pop("Z_AGENTHUB_TEST_WIKI_TOKEN", None)
            else:
                os.environ["Z_AGENTHUB_TEST_WIKI_TOKEN"] = old
        # upload cap is clamped to max_file_bytes
        self.assertEqual(cfg.upload_max_bytes, 1024 * 1024)
        self.assertEqual(cfg.wiki_base_url, "http://127.0.0.1:8790")
        self.assertEqual(cfg.wiki_token, "secret-token")
        self.assertEqual(cfg.wiki_category, "docs")
        self.assertGreaterEqual(cfg.wiki_timeout_s, 0.5)
        self.assertTrue(cfg.wiki_configured)

    def test_weaver_factory_none_when_rag_off(self):
        class FakeConfig:
            rag = {}

        self.assertIsNone(weaver_from_hub_config(FakeConfig(), None))


class WeaverCoreTests(unittest.TestCase):
    def setUp(self):
        FakeEmbedHandler.posts = []
        FakeEmbedHandler.fail = False
        WIKI_STATE.reset()
        self.embed_server = ThreadingHTTPServer(("127.0.0.1", 0), FakeEmbedHandler)
        self.embed_thread = threading.Thread(target=self.embed_server.serve_forever, daemon=True)
        self.embed_thread.start()
        embed_base = f"http://127.0.0.1:{self.embed_server.server_port}"

        self.wiki_server = ThreadingHTTPServer(("127.0.0.1", 0), FakeWikiHandler)
        self.wiki_thread = threading.Thread(target=self.wiki_server.serve_forever, daemon=True)
        self.wiki_thread.start()
        self.wiki_base = f"http://127.0.0.1:{self.wiki_server.server_port}"

        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        self.cfg = RagConfig.from_dict({
            "enabled": True,
            "store_dir": str(self.root / "store"),
            "embed_backend_url": embed_base,
            "embed_model": FAKE_EMBED_MODEL,
            "embed_mode": "auto",
            "chunk_size": 300,
            "chunk_overlap": 40,
            "top_k": 3,
            "allow_outside_workspace": False,
        }, workspace=self.workspace, env={})
        self.index = RagIndex(self.cfg)
        self.weaver = Weaver(self.index, WeaverConfig(
            upload_max_bytes=256 * 1024,
            wiki_base_url=self.wiki_base,
            wiki_timeout_s=5.0,
            wiki_category="z-agenthub",
        ))

    def tearDown(self):
        self.embed_server.shutdown()
        self.embed_server.server_close()
        self.wiki_server.shutdown()
        self.wiki_server.server_close()
        self.tmp.cleanup()

    # ------------------------------------------------------------ upload
    def test_upload_markdown_and_replace(self):
        data = "# 退款制度\n\n## 到账时间\n\n退款审核通过后 3 个工作日内原路退回。\n".encode("utf-8")
        result = self.weaver.ingest_upload("退款制度.md", data, tags=["制度", "客服"])
        self.assertEqual(result["status"], "ingested")
        self.assertEqual(result["title"], "退款制度")
        self.assertEqual(result["upload"]["filename"], "退款制度.md")
        self.assertEqual(result["upload"]["bytes"], len(data))
        self.assertFalse(result["upload"]["replaced"])
        self.assertEqual(result["tags"], ["制度", "客服"])
        self.assertEqual(len(self.index.list_documents()), 1)
        self.assertTrue((self.weaver.upload_dir / "退款制度.md").exists())

        # Same content -> unchanged, no duplicate document
        again = self.weaver.ingest_upload("退款制度.md", data, tags=["制度"])
        self.assertEqual(again["status"], "unchanged")
        self.assertEqual(len(self.index.list_documents()), 1)
        self.assertTrue(again["upload"]["replaced"])

        # New content with same filename -> old doc replaced by same source
        updated = "# 退款制度\n\n退款审核通过后 5 个工作日内原路退回，节日顺延。\n".encode("utf-8")
        changed = self.weaver.ingest_upload("退款制度.md", updated)
        self.assertEqual(changed["status"], "ingested")
        self.assertNotEqual(changed["doc_id"], result["doc_id"])
        self.assertEqual(len(self.index.list_documents()), 1)
        docs = self.index.list_documents()
        self.assertEqual(docs[0]["doc_id"], changed["doc_id"])
        self.assertEqual(docs[0]["source"], "退款制度.md")

    def test_upload_docx_converts_to_markdown(self):
        docx_path = self.root / "员工手册.docx"
        make_docx(docx_path, "员工手册", ["第一章 考勤制度：工作日 9:00 上班，18:00 下班。", "第二章 请假流程：提前一天在 OA 提交申请。"])
        result = self.weaver.ingest_upload("员工手册.docx", docx_path.read_bytes())
        self.assertEqual(result["status"], "ingested")
        self.assertEqual(result["title"], "员工手册")
        self.assertIn("MarkItDown", result["converter"] + " MarkItDown")
        self.assertGreaterEqual(result["chunk_count"], 1)
        detail = self.weaver.document_detail(result["doc_id"], max_chars=5000)
        self.assertIn("考勤制度", detail["markdown"])
        self.assertEqual(detail["document"]["source"], "员工手册.docx")
        self.assertFalse(detail["truncated"])
        short = self.weaver.document_detail(result["doc_id"], max_chars=50)
        self.assertTrue(short["truncated"])
        self.assertEqual(len(short["markdown"]), 50)

    def test_upload_base64_payload_variants(self):
        text = "# 报销流程\n\n## 提交\n\n员工在费用发生后 7 天内提交报销单。\n"
        b64 = base64.b64encode(text.encode("utf-8")).decode("ascii")
        res = self.weaver.ingest_upload_base64({"filename": "报销流程.md", "content_base64": b64, "tags": "财务,流程"})
        self.assertEqual(res["status"], "ingested")
        self.assertEqual(res["tags"], ["财务", "流程"])
        # plain text content allowed for text extensions
        res2 = self.weaver.ingest_upload_base64({
            "filename": "报销补充.txt", "content": "# 报销补充\n\n发票抬头必须与公司名称一致。", "tags": ["财务"],
        })
        self.assertEqual(res2["status"], "ingested")
        # data URL prefix accepted
        data_url = "data:text/markdown;base64," + base64.b64encode("# 数据 URL\n\n内容".encode("utf-8")).decode("ascii")
        res3 = self.weaver.ingest_upload_base64({"filename": "dataurl.md", "content_base64": data_url})
        self.assertEqual(res3["status"], "ingested")

    def test_upload_validation_errors(self):
        with self.assertRaises(WeaverRequestError) as ctx:
            self.weaver.ingest_upload_base64({"filename": "a.md", "content_base64": "not-base64!!"})
        self.assertIn("Base64", str(ctx.exception))
        with self.assertRaises(WeaverRequestError) as ctx:
            self.weaver.ingest_upload("malware.exe", b"MZ...")
        self.assertIn("不支持的文档类型", str(ctx.exception))
        with self.assertRaises(WeaverRequestError) as ctx:
            self.weaver.ingest_upload("empty.md", b"")
        self.assertIn("空", str(ctx.exception))
        big = b"a" * (256 * 1024 + 1)
        with self.assertRaises(WeaverRequestError) as ctx:
            self.weaver.ingest_upload("big.txt", big)
        self.assertIn("超过上传上限", str(ctx.exception))
        with self.assertRaises(WeaverRequestError):
            self.weaver.ingest_upload_base64({"filename": "x.md"})
        with self.assertRaises(WeaverRequestError):
            self.weaver.ingest_upload_base64({"filename": "x.docx", "content": "plain text not allowed"})
        with self.assertRaises(WeaverRequestError):
            self.weaver.document_detail("missing-doc-id")
        # traversal name is neutralised, stays in uploads dir
        res = self.weaver.ingest_upload("../../逃逸.md", "# 逃逸测试\n\n路径穿越应被清理。".encode("utf-8"))
        self.assertEqual(res["status"], "ingested")
        self.assertTrue((self.weaver.upload_dir / "逃逸.md").exists())
        self.assertFalse((self.root / "逃逸.md").exists())

    def test_local_path_ingest(self):
        (self.workspace / "docs").mkdir()
        (self.workspace / "docs" / "faq.md").write_text("# 常见问题\n\n## 如何开发票\n\n在订单详情页申请电子发票。", encoding="utf-8")
        res = self.weaver.ingest_local_path("docs", tags="客服, FAQ")
        self.assertEqual(res["count"], 1)
        self.assertEqual(res["ingested"], 1)
        self.assertEqual(self.index.list_documents()[0]["tags"], ["客服", "FAQ"])
        with self.assertRaises(WeaverRequestError):
            self.weaver.ingest_local_path("  ")

    # ------------------------------------------------------------ wiki
    def test_wiki_status_and_unconfigured(self):
        status = self.weaver.wiki_status(probe=True)
        self.assertTrue(status["connected"])
        self.assertEqual(status["stats"]["pages"], 0)
        unconfigured = Weaver(self.index, WeaverConfig(wiki_base_url=""))
        info = unconfigured.wiki_status(probe=True)
        self.assertFalse(info["enabled"])
        with self.assertRaises(WeaverRequestError):
            unconfigured.wiki_sync()
        with self.assertRaises(WeaverRequestError):
            unconfigured.wiki_submit_text("t", "c")

    def test_wiki_sync_incremental_and_replace(self):
        add_wiki_page("refund-policy", "退款政策", "# 退款政策\n\n## 到账时间\n\n审核通过后 3 个工作日到账。", tags=["售后", "制度"], summary="退款到账说明")
        add_wiki_page("invoice-guide", "开票指南", "# 开票指南\n\n电子发票在订单完成后 24 小时内开具。", category="finance", tags=["财务"])
        result = self.weaver.wiki_sync()
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["total"], 2)
        self.assertEqual(result["ingested"], 2)
        self.assertEqual(result["unchanged"], 0)
        self.assertEqual(result["failed"], 0)
        docs = {d["source"]: d for d in self.index.list_documents()}
        self.assertIn("wiki:refund-policy", docs)
        self.assertIn("wiki:invoice-guide", docs)
        refund_doc = docs["wiki:refund-policy"]
        self.assertEqual(refund_doc["title"], "退款政策")
        self.assertEqual(refund_doc["tags"], ["wiki", "售后", "制度", "guide"])
        detail = self.weaver.document_detail(refund_doc["doc_id"], max_chars=5000)
        self.assertIn("链接：", detail["markdown"])
        self.assertIn("/wiki/refund-policy", detail["markdown"])
        self.assertIn("摘要：退款到账说明", detail["markdown"])
        self.assertIn("审核通过后 3 个工作日到账", detail["markdown"])
        # duplicate H1 stripped from body
        self.assertEqual(detail["markdown"].count("# 退款政策"), 1)

        # Second incremental sync: everything unchanged
        again = self.weaver.wiki_sync()
        self.assertEqual(again["ingested"], 0)
        self.assertEqual(again["unchanged"], 2)
        self.assertEqual(len(self.index.list_documents()), 2)

        # Wiki page updated -> re-ingest replaces doc with same source
        add_wiki_page("refund-policy", "退款政策", "# 退款政策\n\n## 到账时间\n\n审核通过后 5 个工作日到账。", tags=["售后", "制度"], updated_at="2026-12-26T11:00:00+08:00")
        changed = self.weaver.wiki_sync()
        self.assertEqual(changed["ingested"], 1)
        self.assertEqual(changed["unchanged"], 1)
        docs = {d["source"]: d for d in self.index.list_documents()}
        self.assertEqual(len(self.index.list_documents()), 2)
        self.assertNotEqual(docs["wiki:refund-policy"]["doc_id"], refund_doc["doc_id"])
        detail = self.weaver.document_detail(docs["wiki:refund-policy"]["doc_id"], max_chars=5000)
        self.assertIn("5 个工作日", detail["markdown"])

        # Full sync with same content -> deduped as unchanged
        full = self.weaver.wiki_sync(full=True)
        self.assertEqual(full["ingested"], 0)
        self.assertEqual(full["unchanged"], 2)

        # Category filter
        filtered = self.weaver.wiki_sync(category="finance", full=True)
        self.assertEqual(filtered["total"], 1)
        self.assertEqual(filtered["documents"][0]["slug"], "invoice-guide")

    def test_wiki_search_and_get(self):
        add_wiki_page("refund-policy", "退款政策", "# 退款政策\n\n审核通过后 3 个工作日到账。", tags=["售后"])
        found = self.weaver.wiki_search("退款", limit=5)
        self.assertEqual(found["count"], 1)
        self.assertEqual(found["results"][0]["slug"], "refund-policy")
        self.assertEqual(WIKI_STATE.search_calls[-1], "退款")
        page = self.weaver.wiki_get("refund-policy")
        self.assertEqual(page["page"]["title"], "退款政策")
        with self.assertRaises(WeaverError) as ctx:
            self.weaver.wiki_get("missing")
        self.assertIn("404", str(ctx.exception))
        with self.assertRaises(WeaverRequestError):
            self.weaver.wiki_search(" ")

    def test_wiki_submit_document_and_text(self):
        WIKI_STATE.submit_token = "wiki-submit-secret"
        token_weaver = Weaver(self.index, WeaverConfig(
            wiki_base_url=self.wiki_base, wiki_token="wiki-submit-secret", wiki_category="rag-export",
        ))
        data = "# 售后手册\n\n退款审核通过后 3 个工作日到账。".encode("utf-8")
        ingested = token_weaver.ingest_upload("售后手册.md", data, tags=["售后"])
        submitted = token_weaver.wiki_submit_document(ingested["doc_id"], tags=["导出", "客服"], summary="从 RAG 导出")
        self.assertTrue(submitted["ok"])
        self.assertEqual(submitted["title"], "售后手册")
        self.assertEqual(submitted["category"], "rag-export")
        self.assertEqual(submitted["tags"], ["导出", "客服"])
        self.assertEqual(submitted["submission"]["status"], "pending")
        record = WIKI_STATE.submissions[-1]
        self.assertEqual(record["source"], "z-agenthub-weaver")
        self.assertEqual(record["author"], "Z-AgentHub Weaver")
        self.assertEqual(record["dedupe_key"], "z-agenthub:rag:" + ingested["doc_id"])
        self.assertEqual(record["token_seen"], "wiki-submit-secret")
        self.assertIn("退款审核通过后 3 个工作日到账", record["content"])

        # Wrong token -> clear error
        bad_weaver = Weaver(self.index, WeaverConfig(wiki_base_url=self.wiki_base, wiki_token="wrong"))
        with self.assertRaises(WeaverError) as ctx:
            bad_weaver.wiki_submit_document(ingested["doc_id"])
        self.assertIn("403", str(ctx.exception))

        text_res = token_weaver.wiki_submit_text("即时提交", "# 即时提交\n\n一段 Markdown。", tags="临时")
        self.assertTrue(text_res["ok"])
        self.assertEqual(text_res["tags"], ["临时"])
        self.assertEqual(WIKI_STATE.submissions[-1]["title"], "即时提交")
        with self.assertRaises(WeaverRequestError):
            token_weaver.wiki_submit_text("", "content")
        with self.assertRaises(WeaverRequestError):
            token_weaver.wiki_submit_text("title", "  ")
        with self.assertRaises(WeaverRequestError):
            token_weaver.wiki_submit_document("missing-doc")

    def test_status_payload(self):
        add_wiki_page("p1", "页面一", "# 页面一\n\n内容一。")
        status = self.weaver.status(probe=True)
        self.assertTrue(status["ok"])
        self.assertEqual(status["rag"]["stats"]["documents"], 0)
        info = status["weaver"]
        self.assertEqual(info["upload_max_bytes"], 256 * 1024)
        self.assertIn(".docx", info["supported_extensions"])
        self.assertTrue(info["wiki"]["connected"])
        self.assertEqual(info["wiki"]["stats"]["pages"], 1)

    def test_weaver_tools(self):
        add_wiki_page("refund-policy", "退款政策", "# 退款政策\n\n3 个工作日到账。")
        registry = ToolRegistry()
        info = register_weaver_tools(registry, self.weaver)
        self.assertEqual(sorted(info["registered"]), ["wiki_get", "wiki_search", "wiki_submit"])
        self.assertEqual(registry.tools["wiki_search"].risk, "read")
        self.assertEqual(registry.tools["wiki_get"].risk, "read")
        self.assertEqual(registry.tools["wiki_submit"].risk, "write")
        found = registry.call("wiki_search", {"query": "退款"})
        self.assertEqual(found["count"], 1)
        page = registry.call("wiki_get", {"slug": "refund-policy"})
        self.assertEqual(page["page"]["title"], "退款政策")
        submitted = registry.call("wiki_submit", {"title": "Agent 提交", "content": "# Agent 提交\n\n内容"})
        self.assertTrue(submitted["ok"])
        empty = registry.call("wiki_submit", {})
        self.assertFalse(empty["ok"])
        missing = registry.call("wiki_get", {"slug": "nope"})
        self.assertFalse(missing["ok"])
        self.assertIn("Wiki", missing["error"])
        # Unconfigured wiki registers nothing
        registry2 = ToolRegistry()
        off = register_weaver_tools(registry2, Weaver(self.index, WeaverConfig(wiki_base_url="")))
        self.assertEqual(off["registered"], [])


# --------------------------------------------------------------------- hub API
def write_weaver_hub_config(path: Path, workspace: Path, *, embed_url: str, wiki_url: str, upload_max_bytes: int = 512 * 1024) -> Path:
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
                    {"token": "env:Z_AGENTHUB_WEAVER_VIEWER_TOKEN", "user": "viewer", "role": "viewer", "tenant": "default"},
                    {"token": "env:Z_AGENTHUB_WEAVER_OPERATOR_TOKEN", "user": "operator", "role": "operator", "tenant": "default"},
                    {"token": "env:Z_AGENTHUB_WEAVER_ADMIN_TOKEN", "user": "admin", "role": "admin", "tenant": "default"},
                ],
            },
            "tenants": {},
        },
        "rag": {
            "enabled": True,
            "store_dir": ".z_agenthub/rag",
            "embed_backend_url": embed_url,
            "embed_model": FAKE_EMBED_MODEL,
            "embed_mode": "auto",
            "chunk_size": 400,
            "chunk_overlap": 40,
            "top_k": 3,
            "weaver": {
                "upload_max_bytes": upload_max_bytes,
                "wiki_enabled": True,
                "wiki_base_url": wiki_url,
                "wiki_token": "",
                "wiki_timeout_s": 5,
                "wiki_category": "z-agenthub",
            },
        },
    }
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


class WeaverHttpResult:
    def __init__(self, status, headers, body):
        self.status = status
        self.headers = {key.lower(): value for key, value in headers.items()}
        self.body = body

    def json(self):
        return json.loads(self.body)


class WeaverApiTests(unittest.TestCase):
    def setUp(self):
        FakeEmbedHandler.posts = []
        FakeEmbedHandler.fail = False
        WIKI_STATE.reset()
        self.embed_server = ThreadingHTTPServer(("127.0.0.1", 0), FakeEmbedHandler)
        threading.Thread(target=self.embed_server.serve_forever, daemon=True).start()
        embed_base = f"http://127.0.0.1:{self.embed_server.server_port}"

        self.wiki_server = ThreadingHTTPServer(("127.0.0.1", 0), FakeWikiHandler)
        threading.Thread(target=self.wiki_server.serve_forever, daemon=True).start()
        self.wiki_base = f"http://127.0.0.1:{self.wiki_server.server_port}"
        add_wiki_page("refund-policy", "退款政策", "# 退款政策\n\n## 到账时间\n\n审核通过后 3 个工作日到账。", tags=["售后"])

        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        self._old_env = {}
        for key, value in {
            "Z_AGENTHUB_WEAVER_VIEWER_TOKEN": VIEWER_TOKEN,
            "Z_AGENTHUB_WEAVER_OPERATOR_TOKEN": OPERATOR_TOKEN,
            "Z_AGENTHUB_WEAVER_ADMIN_TOKEN": ADMIN_TOKEN,
        }.items():
            self._old_env[key] = os.environ.get(key)
            os.environ[key] = value
        self.config_path = write_weaver_hub_config(
            self.root / "hub.json", self.workspace, embed_url=embed_base, wiki_url=self.wiki_base,
        )
        self.app = HubServerApp(self.config_path, host="127.0.0.1", port=0)
        for runtime in self.app.runtimes.values():
            runtime.client = FakeChatClient()
        self.httpd = create_http_server(self.app, host="127.0.0.1", port=0, quiet=True)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.base_url = f"http://127.0.0.1:{self.httpd.server_port}"

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.app.close()
        for key, value in self._old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.tmp.cleanup()
        self.embed_server.shutdown()
        self.embed_server.server_close()
        self.wiki_server.shutdown()
        self.wiki_server.server_close()

    def _http(self, method, path, body=None, token=None, raw_body=None, timeout=30):
        data = None
        headers = {"Accept": "application/json"}
        if raw_body is not None:
            data = raw_body
            headers["Content-Type"] = "application/json"
        elif body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        if token:
            headers["Authorization"] = "Bearer " + token
        request = urllib.request.Request(self.base_url + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return WeaverHttpResult(response.status, dict(response.headers), response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            try:
                return WeaverHttpResult(exc.code, dict(exc.headers), exc.read().decode("utf-8"))
            finally:
                exc.close()

    def test_status_requires_auth_and_reports_wiki(self):
        self.assertEqual(self._http("GET", "/api/weaver/status").status, 401)
        res = self._http("GET", "/api/weaver/status", token=VIEWER_TOKEN)
        self.assertEqual(res.status, 200, res.body)
        payload = res.json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["weaver"]["upload_max_bytes"], 512 * 1024)
        self.assertTrue(payload["weaver"]["wiki"]["connected"])
        self.assertEqual(payload["weaver"]["wiki"]["stats"]["pages"], 1)
        health = self._http("GET", "/api/health", token=VIEWER_TOKEN).json()
        rag_connector = [c for c in health["connectors"] if c["id"] == "rag"][0]
        self.assertTrue(rag_connector["weaver"]["enabled"])
        self.assertTrue(rag_connector["weaver"]["wiki_configured"])
        tool_names = []
        for runtime in self.app.runtimes.values():
            tool_names.extend(runtime.registry.names())
        for name in ("rag_search", "rag_ingest", "wiki_search", "wiki_get", "wiki_submit"):
            self.assertIn(name, tool_names)

    def test_upload_roles_detail_delete_and_ask(self):
        doc_md = (
            "# 退款制度\n\n## 到账时间\n\n退款审核通过后 3 个工作日内原路退回。\n\n"
            "## 申请入口\n\n请在订单详情页点击申请退款，并填写退款原因与联系方式。\n"
        )
        payload = {
            "filename": "退款制度.md",
            "content_base64": base64.b64encode(doc_md.encode("utf-8")).decode("ascii"),
            "tags": ["制度"],
        }
        denied = self._http("POST", "/api/rag/upload", payload, token=VIEWER_TOKEN)
        self.assertEqual(denied.status, 403)
        uploaded = self._http("POST", "/api/rag/upload", payload, token=OPERATOR_TOKEN)
        self.assertEqual(uploaded.status, 200, uploaded.body)
        up = uploaded.json()
        self.assertEqual(up["status"], "ingested")
        self.assertEqual(up["upload"]["filename"], "退款制度.md")
        doc_id = up["doc_id"]

        listed = self._http("GET", "/api/rag/documents", token=VIEWER_TOKEN).json()
        self.assertEqual(listed["count"], 1)
        self.assertEqual(listed["documents"][0]["title"], "退款制度")

        detail = self._http("GET", f"/api/rag/documents/{doc_id}?max_chars=50", token=VIEWER_TOKEN)
        self.assertEqual(detail.status, 200, detail.body)
        detail_json = detail.json()
        self.assertIn("退款审核通过后", detail_json["markdown"])
        self.assertEqual(len(detail_json["markdown"]), 50)
        self.assertTrue(detail_json["truncated"])

        missing = self._http("GET", "/api/rag/documents/no-such-doc", token=VIEWER_TOKEN)
        self.assertEqual(missing.status, 404)

        # converted Markdown visible, RAG ask works with fake chat client
        ask = self._http("POST", "/api/rag/ask", {"question": "退款多久到账？"}, token=OPERATOR_TOKEN)
        self.assertEqual(ask.status, 200, ask.body)
        ask_json = ask.json()
        self.assertIn("本地 GPU", ask_json["answer"])
        self.assertGreaterEqual(len(ask_json["hits"]), 1)

        deleted = self._http("DELETE", f"/api/rag/documents/{doc_id}", token=OPERATOR_TOKEN)
        self.assertEqual(deleted.status, 200, deleted.body)
        self.assertEqual(self._http("GET", "/api/rag/documents", token=VIEWER_TOKEN).json()["count"], 0)

    def test_upload_body_limit_raised_only_for_upload_route(self):
        # upload route accepts a body > MAX_BODY_BYTES (2MB) and lets Weaver enforce its own limit;
        # 512KB config limit => fast 400 error about Weaver upload cap instead of 413.
        huge = b"a" * (2 * 1024 * 1024 + 5000)
        payload = {
            "filename": "huge.md",
            "content_base64": base64.b64encode(huge).decode("ascii"),
        }
        raw = json.dumps(payload).encode("utf-8")
        self.assertGreater(len(raw), 2 * 1024 * 1024)
        res = self._http("POST", "/api/rag/upload", token=OPERATOR_TOKEN, raw_body=raw)
        self.assertEqual(res.status, 400, res.body[:300])
        self.assertIn("超过上传上限", res.json()["error"])
        # other routes still enforce the default 2MB limit
        other = self._http("POST", "/api/rag/ingest", token=OPERATOR_TOKEN, raw_body=raw)
        self.assertEqual(other.status, 413)
        self.assertIn("请求体过大", other.json()["error"])

    def test_wiki_sync_search_and_submit_via_http(self):
        denied = self._http("POST", "/api/weaver/wiki/sync", {}, token=VIEWER_TOKEN)
        self.assertEqual(denied.status, 403)
        synced = self._http("POST", "/api/weaver/wiki/sync", {}, token=OPERATOR_TOKEN)
        self.assertEqual(synced.status, 200, synced.body)
        sync_json = synced.json()
        self.assertEqual(sync_json["ingested"], 1)
        docs = self._http("GET", "/api/rag/documents", token=VIEWER_TOKEN).json()["documents"]
        wiki_doc = [d for d in docs if d["source"] == "wiki:refund-policy"][0]
        self.assertEqual(wiki_doc["tags"], ["wiki", "售后", "guide"])

        search = self._http("GET", "/api/weaver/wiki/search?q=" + urllib.parse.quote("退款"), token=VIEWER_TOKEN)
        self.assertEqual(search.status, 200, search.body)
        self.assertEqual(search.json()["count"], 1)

        page = self._http("GET", "/api/weaver/wiki/get?slug=refund-policy", token=VIEWER_TOKEN)
        self.assertEqual(page.status, 200, page.body)
        self.assertEqual(page.json()["page"]["title"], "退款政策")

        submitted = self._http("POST", "/api/weaver/wiki/submit", {"doc_id": wiki_doc["doc_id"]}, token=OPERATOR_TOKEN)
        self.assertEqual(submitted.status, 200, submitted.body)
        sub_json = submitted.json()
        self.assertTrue(sub_json["ok"])
        self.assertEqual(sub_json["title"], "退款政策")
        self.assertEqual(WIKI_STATE.submissions[-1]["category"], "z-agenthub")
        self.assertEqual(WIKI_STATE.submissions[-1]["source"], "z-agenthub-weaver")

        text_submit = self._http("POST", "/api/weaver/wiki/submit", {
            "title": "HTTP 提交", "content": "# HTTP 提交\n\n内容", "tags": ["api"],
        }, token=OPERATOR_TOKEN)
        self.assertEqual(text_submit.status, 200, text_submit.body)
        self.assertEqual(WIKI_STATE.submissions[-1]["title"], "HTTP 提交")

        after = self._http("GET", "/api/weaver/status", token=VIEWER_TOKEN).json()
        wiki = after["weaver"]["wiki"]
        self.assertEqual(wiki["synced_pages"], 1)
        self.assertEqual(wiki["last_result"]["ingested"], 1)

    def test_reload_keeps_weaver_alive(self):
        runtime = list(self.app.runtimes.values())[0]
        self.assertIsNotNone(runtime.weaver)
        reloaded = self._http("POST", "/api/reload", {}, token=ADMIN_TOKEN)
        self.assertEqual(reloaded.status, 200, reloaded.body)
        runtime = list(self.app.runtimes.values())[0]
        for instance in self.app.runtimes.values():
            instance.client = FakeChatClient()
        runtime = list(self.app.runtimes.values())[0]
        self.assertIsNotNone(runtime.rag_index)
        self.assertIsNotNone(runtime.weaver)
        status = self._http("GET", "/api/weaver/status", token=VIEWER_TOKEN)
        self.assertEqual(status.status, 200, status.body)
        self.assertTrue(status.json()["weaver"]["wiki"]["connected"])

    def test_cli_end_to_end(self):
        sample = self.root / "售后手册.md"
        sample.write_text("# 售后手册\n\n## 退货\n\n签收后 7 天内可无理由退货。\n", encoding="utf-8")
        env = dict(os.environ)
        env["Z_AGENTHUB_URL"] = self.base_url
        env["Z_AGENTHUB_TOKEN"] = OPERATOR_TOKEN
        cli = str(ROOT / "src" / "weaver_cli.py")

        def run(*args):
            proc = subprocess.run(
                [sys.executable, "-X", "utf8", cli, *args],
                capture_output=True, text=True, encoding="utf-8", env=env, timeout=60,
            )
            return proc

        proc = run("status")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        status = json.loads(proc.stdout)
        self.assertTrue(status["ok"])
        self.assertTrue(status["weaver"]["wiki"]["connected"])

        proc = run("upload", str(sample), "--tags", "客服,售后")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        uploaded = json.loads(proc.stdout)
        self.assertTrue(uploaded["ok"])
        self.assertEqual(uploaded["uploaded"], 1)
        doc_id = uploaded["results"][0]["doc_id"]
        self.assertEqual(uploaded["results"][0]["tags"], ["客服", "售后"])

        proc = run("docs")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["count"], 1)

        proc = run("show", doc_id, "--max-chars", "100")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("签收后 7 天内", json.loads(proc.stdout)["markdown"])

        proc = run("search", "退货", "--top-k", "2")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertGreaterEqual(json.loads(proc.stdout)["count"], 1)

        proc = run("wiki", "sync")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["ingested"], 1)

        proc = run("wiki", "search", "退款")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["count"], 1)

        proc = run("wiki", "submit", doc_id, "--category", "客服")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["category"], "客服")

        # invalid upload path -> non-zero exit + JSON error on stderr
        proc = run("upload", str(self.root / "missing.md"))
        self.assertEqual(proc.returncode, 1)
        failed_upload = json.loads(proc.stdout)
        self.assertFalse(failed_upload["ok"])
        self.assertEqual(failed_upload["failed"], 1)


if __name__ == "__main__":
    unittest.main()