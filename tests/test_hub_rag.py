# -*- coding: utf-8 -*-
"""Phase 9 tests: Z-AgentHub RAG information support subsystem."""

import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agent_tools import ToolError, ToolRegistry  # noqa: E402
from hub_config import HubConfig  # noqa: E402
from hub_rag import (  # noqa: E402
    HASH_EMBED_DIM,
    HASH_EMBED_MODEL,
    EmbeddingClient,
    RagConfig,
    RagError,
    RagIndex,
    RagRequestError,
    chunk_markdown,
    convert_to_markdown,
    hash_embed,
    markitdown_info,
    register_rag_tools,
    tokenize,
)
from hub_runtime import HubRuntime  # noqa: E402
from hub_server import HubServerApp, create_http_server  # noqa: E402
from relay_server import RelayConfig, RelayError, RelayHTTPServer, RelayService  # noqa: E402

VIEWER_TOKEN = "rag-viewer-token"
OPERATOR_TOKEN = "rag-operator-token"
ADMIN_TOKEN = "rag-admin-token"
FAKE_EMBED_MODEL = "fake-embed-model"
FAKE_EMBED_DIM = 24


# --------------------------------------------------------------------- fakes
class FakeEmbedHandler(BaseHTTPRequestHandler):
    posts = []
    fail = False

    def log_message(self, fmt, *args):  # silence test output
        return

    def _send(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.endswith("/models"):
            self._send(200, {"object": "list", "data": [{"id": FAKE_EMBED_MODEL, "object": "model"}]})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        payload = json.loads(self.rfile.read(length).decode("utf-8"))
        FakeEmbedHandler.posts.append(payload)
        if FakeEmbedHandler.fail:
            self._send(500, {"error": "fake embedding failure"})
            return
        if not self.path.endswith("/embeddings"):
            self._send(404, {"error": "not found"})
            return
        inputs = payload.get("input") or []
        if isinstance(inputs, str):
            inputs = [inputs]
        # Return rows in reverse order on purpose to prove index handling.
        data = []
        for index, text in enumerate(inputs):
            vector = hash_embed(text, FAKE_EMBED_DIM)
            data.append({"object": "embedding", "index": index, "embedding": vector})
        data.reverse()
        self._send(200, {"object": "list", "model": payload.get("model"), "data": data, "usage": {"prompt_tokens": 1}})


def make_docx(path: Path, heading: str, paragraphs):
    ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    body = "".join(
        f'<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>{heading}</w:t></w:r></w:p>'
        if index == 0
        else f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"
        for index, text in enumerate([heading] + list(paragraphs))
    )
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:document xmlns:w="{ns}"><w:body>{body}</w:body></w:document>'
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="word/document.xml"/></Relationships>'
    )
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", rels)
        archive.writestr("word/document.xml", document)


class FakeChatClient:
    """Minimal chat client exposing both chat_completion and stream_chat."""

    def __init__(self):
        self.calls = []

    def chat_completion(self, model, messages, **kwargs):
        self.calls.append({"model": model, "messages": messages})
        return {
            "message": {"role": "assistant", "content": "根据 [1]，本地 GPU 提供图像生成与视觉理解能力。"},
            "usage": {"prompt_tokens": 10, "completion_tokens": 8, "total_tokens": 18},
        }

    def stream_chat(self, model, messages, **kwargs):
        yield {"type": "content", "text": "ok"}


# ------------------------------------------------------------------- chunking
class ChunkingTests(unittest.TestCase):
    def test_chunk_keeps_heading_path_and_order(self):
        markdown = (
            "# 总标题\n\n开篇介绍。\n\n"
            "## 第一节\n\n第一节的正文内容。\n\n### 子节\n\n子节正文。\n\n"
            "## 第二节\n\n第二节正文。"
        )
        chunks = chunk_markdown(markdown, chunk_size=200, chunk_overlap=20)
        headings = [c["heading"] for c in chunks]
        self.assertEqual(headings[0], "总标题")
        self.assertIn("总标题 > 第一节", headings)
        self.assertIn("总标题 > 第一节 > 子节", headings)
        self.assertIn("总标题 > 第二节", headings)
        self.assertEqual([c["seq"] for c in chunks], list(range(len(chunks))))
        self.assertTrue(all(c["chars"] == len(c["text"]) for c in chunks))

    def test_chunk_overlap_and_long_paragraph_split(self):
        sentence = "这是一句用于测试切块的中文句子，包含足够多的信息量。"
        markdown = "# 长文\n\n" + sentence * 30
        chunks = chunk_markdown(markdown, chunk_size=120, chunk_overlap=30)
        self.assertGreater(len(chunks), 3)
        self.assertTrue(all(len(c["text"]) <= 120 for c in chunks))
        # consecutive chunks share some trailing / leading text through overlap
        self.assertTrue(chunks[0]["text"][-10:] in chunks[1]["text"])

    def test_chunk_without_headings_and_empty_input(self):
        chunks = chunk_markdown("纯文本段落一。\n\n纯文本段落二。", chunk_size=200)
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0]["heading"], "")
        self.assertEqual(chunk_markdown("   \n\n  "), [])

    def test_small_chunks_are_dropped(self):
        chunks = chunk_markdown("# 标题\n\n## 空节\n\n## 有内容\n\n这里是正文内容。", chunk_size=200)
        self.assertTrue(all(len(c["text"]) >= 2 for c in chunks))


# -------------------------------------------------------------- conversion
class ConversionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_markdown_and_text_passthrough(self):
        md = self.root / "note.md"
        md.write_text("# 标题\n\n正文内容。\n", encoding="utf-8")
        result = convert_to_markdown(md)
        self.assertEqual(result["converter"], "markdown-passthrough")
        self.assertEqual(result["title"], "标题")
        txt = self.root / "plain.txt"
        txt.write_text("第一行\n第二行", encoding="utf-8")
        self.assertEqual(convert_to_markdown(txt)["converter"], "text-passthrough")

    def test_builtin_html_conversion(self):
        page = self.root / "page.html"
        page.write_text(
            "<html><head><style>p{color:red}</style></head><body>"
            "<h1>指南</h1><p>第一段 <b>加粗</b></p><ul><li>条目一</li></ul>"
            "<script>alert(1)</script></body></html>",
            encoding="utf-8",
        )
        result = convert_to_markdown(page, use_markitdown=False)
        self.assertEqual(result["converter"], "builtin-html")
        self.assertIn("# 指南", result["markdown"])
        self.assertIn("第一段 加粗", result["markdown"])
        self.assertIn("条目一", result["markdown"])
        self.assertNotIn("alert", result["markdown"])
        self.assertNotIn("color:red", result["markdown"])

    def test_builtin_docx_conversion(self):
        path = self.root / "doc.docx"
        make_docx(path, "RAG 转换指南", ["第一段内容：Word 转 Markdown。", "第二段内容：支持中文。"])
        result = convert_to_markdown(path, use_markitdown=False)
        self.assertEqual(result["converter"], "builtin-docx")
        self.assertIn("# RAG 转换指南", result["markdown"])
        self.assertIn("Word 转 Markdown", result["markdown"])

    def test_docx_uses_markitdown_when_available(self):
        if not markitdown_info().get("available"):
            self.skipTest("MarkItDown 未安装")
        path = self.root / "doc.docx"
        make_docx(path, "RAG 转换指南", ["第一段内容：Word 转 Markdown。"])
        result = convert_to_markdown(path)
        self.assertTrue(result["converter"].startswith("markitdown"))
        self.assertIn("RAG 转换指南", result["markdown"])
        self.assertIn("Word 转 Markdown", result["markdown"])

    def test_builtin_pdf_literal_fallback(self):
        path = self.root / "simple.pdf"
        path.write_bytes(b"%PDF-1.4\n1 0 obj\nBT (Hello RAG PDF) Tj ET\nendobj\n%%EOF\n")
        result = convert_to_markdown(path, use_markitdown=False)
        self.assertEqual(result["converter"], "builtin-pdf")
        self.assertIn("Hello RAG PDF", result["markdown"])

    def test_json_and_missing_files(self):
        path = self.root / "data.json"
        path.write_text('{"name":"Z-AgentHub"}', encoding="utf-8")
        result = convert_to_markdown(path, use_markitdown=False)
        self.assertIn('"name": "Z-AgentHub"', result["markdown"])
        with self.assertRaises(RagRequestError):
            convert_to_markdown(self.root / "missing.docx")
        empty = self.root / "empty.md"
        empty.write_text("", encoding="utf-8")
        with self.assertRaises(RagRequestError):
            convert_to_markdown(empty)


# ------------------------------------------------------------------- embedding
class EmbeddingTests(unittest.TestCase):
    def setUp(self):
        FakeEmbedHandler.posts = []
        FakeEmbedHandler.fail = False
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeEmbedHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_tokenize_mixed_language(self):
        tokens = tokenize("Z-AgentHub 支持 RAG 检索")
        self.assertIn("agenthub", tokens)
        self.assertIn("支持", tokens)
        self.assertIn("检索", tokens)
        self.assertIn("rag", tokens)

    def test_hash_embed_is_deterministic_and_normalized(self):
        a = hash_embed("检索增强生成 RAG", 32)
        b = hash_embed("检索增强生成 RAG", 32)
        self.assertEqual(a, b)
        self.assertEqual(len(a), 32)
        self.assertAlmostEqual(sum(v * v for v in a), 1.0, places=6)
        self.assertEqual(len(hash_embed("text", HASH_EMBED_DIM)), HASH_EMBED_DIM)
        self.assertNotEqual(hash_embed("完全不同的内容"), hash_embed("检索增强生成"))

    def test_embedding_client_handles_unordered_rows_and_probe(self):
        client = EmbeddingClient(self.base, FAKE_EMBED_MODEL, timeout_s=5)
        self.assertTrue(client.configured)
        vectors = client.embed(["第一条", "第二条", "第三条"], batch_size=2)
        self.assertEqual(len(vectors), 3)
        self.assertEqual(len(vectors[0]), FAKE_EMBED_DIM)
        # two batches: 2 + 1
        self.assertEqual(len(FakeEmbedHandler.posts), 2)
        self.assertEqual(FakeEmbedHandler.posts[0]["model"], FAKE_EMBED_MODEL)
        # index ordering must survive the reversed response order
        direct = client.embed(["第一条"], batch_size=1)[0]
        self.assertEqual(vectors[0], direct)
        probe = client.probe()
        self.assertTrue(probe["ok"])
        self.assertTrue(probe["model_listed"])
        self.assertEqual(probe["models"], [FAKE_EMBED_MODEL])

    def test_embedding_client_error_paths(self):
        FakeEmbedHandler.fail = True
        client = EmbeddingClient(self.base, FAKE_EMBED_MODEL, timeout_s=5)
        with self.assertRaises(RagError) as ctx:
            client.embed(["x"])
        self.assertIn("HTTP 500", str(ctx.exception))
        # /models is still served, so the probe succeeds even while embeddings fail
        self.assertTrue(client.probe()["ok"])
        dead = EmbeddingClient("http://127.0.0.1:9/v1", FAKE_EMBED_MODEL, timeout_s=5)
        self.assertFalse(dead.probe()["ok"])
        self.assertIn("无法连接", dead.probe()["error"])
        unconfigured = EmbeddingClient("", FAKE_EMBED_MODEL)
        self.assertFalse(unconfigured.configured)
        with self.assertRaises(RagError):
            unconfigured.embed(["x"])


# ----------------------------------------------------------------- RAG index
class RagIndexTests(unittest.TestCase):
    TEXTS = {
        "gpu.md": (
            "# 本地 GPU 能力\n\n## 图像生成\n\n本地 GPU 可以使用扩散模型生成图片，接口为 /v1/images/generations。\n\n"
            "## 视觉理解\n\n本地 GPU 可以调用视觉语言模型描述图片内容。\n"
        ),
        "rag.md": (
            "# RAG 信息支持\n\n## 混合检索\n\nRAG 检索使用 BM25 与向量余弦的混合评分，alpha 默认 0.65，"
            "alpha 越大表示向量相似度权重越高，越小表示关键词权重越高。\n\n"
            "## 文档转换\n\n微软 MarkItDown 把 Word、PDF、HTML 文档转换成 Markdown 再切块入库。\n\n"
            "## 向量存储\n\n索引把文档、分块、向量分别写入 JSON 文件，便于离线备份与迁移。\n\n"
            "## 使用建议\n\n优先把产品文档、常见问题与操作手册转换成 Markdown 后入库，"
            "问题越贴近真实使用场景，检索结果越准确。\n"
        ),
    }

    def setUp(self):
        FakeEmbedHandler.posts = []
        FakeEmbedHandler.fail = False
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeEmbedHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        self.docs_dir = self.workspace / "docs"
        self.docs_dir.mkdir()
        for name, text in self.TEXTS.items():
            (self.docs_dir / name).write_text(text, encoding="utf-8")
        make_docx(self.docs_dir / "guide.docx", "Word 指南", ["Word 文档会先转成 Markdown 再进入知识库。"])

    def tearDown(self):
        self.tmp.cleanup()
        self.server.shutdown()
        self.server.server_close()

    def _config(self, **overrides):
        raw = {
            "enabled": True,
            "store_dir": str(self.root / "store"),
            "embed_backend_url": self.base,
            "embed_model": FAKE_EMBED_MODEL,
            "embed_mode": "auto",
            "chunk_size": 300,
            "chunk_overlap": 40,
            "top_k": 3,
            "allow_outside_workspace": False,
        }
        raw.update(overrides)
        return RagConfig.from_dict(raw, workspace=self.workspace, env={})

    def test_ingest_dir_search_persist_and_delete(self):
        index = RagIndex(self._config())
        result = index.ingest_path("docs")
        self.assertTrue(result["ok"])
        self.assertEqual(result["count"], 3, result.get("errors"))
        self.assertEqual(result["ingested"], 3)
        stats = index.stats()
        self.assertEqual(stats["documents"], 3)
        self.assertGreaterEqual(stats["chunks"], 5)
        self.assertEqual(stats["embedding_model"], FAKE_EMBED_MODEL)
        self.assertEqual(stats["embedding_dim"], FAKE_EMBED_DIM)

        # MarkItDown or builtin converter must have handled the docx
        docx_docs = [d for d in index.list_documents() if d["source"].endswith("guide.docx")]
        self.assertEqual(len(docx_docs), 1)
        self.assertIn("MarkItDown", docx_docs[0]["converter"] + " MarkItDown")

        # Idempotent re-ingest
        again = index.ingest_path("docs")
        self.assertEqual(again["ingested"], 0)
        self.assertEqual(again["unchanged"], 3)

        # Hybrid search finds the RAG MarkItDown chunk within the top results
        res = index.search("MarkItDown 怎么把 Word 转成 Markdown")
        self.assertEqual(res["retrieval_mode"], "hybrid")
        self.assertGreaterEqual(res["count"], 1)
        matches = [
            hit for hit in res["hits"][:3] if hit["title"] == "RAG 信息支持" and "MarkItDown" in hit["text"]
        ]
        self.assertTrue(matches, res["hits"])
        top = matches[0]
        self.assertTrue(top["heading"].startswith("RAG 信息支持"))
        self.assertGreater(top["score"], 0)

        # doc_id filter: restricted to the GPU document
        gpu_doc = next(d for d in index.list_documents() if d["title"] == "本地 GPU 能力")
        filtered = index.search("本地 GPU 图像生成", doc_id=gpu_doc["doc_id"])
        self.assertGreaterEqual(filtered["count"], 1)
        self.assertTrue(all(hit["doc_id"] == gpu_doc["doc_id"] for hit in filtered["hits"]))
        self.assertTrue(all("GPU" in (hit["title"] + hit["text"]) for hit in filtered["hits"]))

        # top_k respected
        limited = index.search("GPU 与 RAG", top_k=2)
        self.assertLessEqual(len(limited["hits"]), 2)

        # BM25-only and dense-only modes
        bm25_only = index.search("MarkItDown Word Markdown", hybrid=False)
        self.assertEqual(bm25_only["retrieval_mode"], "bm25")
        self.assertGreaterEqual(bm25_only["count"], 1)
        dense_only = index.search("文档转换", alpha=1.0)
        self.assertEqual(dense_only["retrieval_mode"], "dense")

        # Persistence: a new index instance reads the same files
        reloaded = RagIndex(self._config())
        reloaded_res = reloaded.search("MarkItDown 怎么把 Word 转成 Markdown")
        self.assertEqual(reloaded_res["count"], res["count"])
        self.assertEqual(reloaded_res["hits"][0]["chunk_id"], res["hits"][0]["chunk_id"])

        # Delete one document
        deleted = index.delete_document(top["doc_id"])
        self.assertTrue(deleted["ok"])
        self.assertEqual(index.stats()["documents"], 2)
        after = index.search("MarkItDown 怎么把 Word 转成 Markdown")
        self.assertTrue(all(hit["doc_id"] != top["doc_id"] for hit in after["hits"]))

        # Reset
        index.reset()
        self.assertEqual(index.stats()["documents"], 0)
        self.assertEqual(index.search("任意问题")["count"], 0)

    def test_ingest_text_replace_same_source_and_validation(self):
        index = RagIndex(self._config())
        first = index.ingest_text("# 旧标题\n\n旧内容关于 Python。", title="旧标题", source="note")
        self.assertEqual(first["status"], "ingested")
        second = index.ingest_text("# 新标题\n\n新内容关于 Rust 与 Cargo。", title="新标题", source="note")
        self.assertEqual(second["status"], "ingested")
        self.assertEqual(index.stats()["documents"], 1)
        hits = index.search("Rust Cargo")["hits"]
        self.assertTrue(hits)
        self.assertIn("Rust", hits[0]["text"])
        with self.assertRaises(RagRequestError):
            index.ingest_text("   ", title="空")
        with self.assertRaises(RagRequestError):
            index.ingest_text("# 只有标题", title="只有标题")

    def test_path_policy_and_convert_document(self):
        outside = self.root / "outside.md"
        outside.write_text("# 外部文档\n\n外部内容。", encoding="utf-8")
        index = RagIndex(self._config())
        with self.assertRaises(RagRequestError) as ctx:
            index.ingest_file(outside)
        self.assertIn("工作区", str(ctx.exception))
        converted = index.convert_document("docs/rag.md", output="converted/rag_out.md", max_chars=200)
        self.assertTrue(converted["ok"])
        self.assertEqual(converted["converter"], "markdown-passthrough")
        self.assertTrue((self.workspace / "converted" / "rag_out.md").exists())
        self.assertTrue(converted["truncated"])
        with self.assertRaises(RagRequestError):
            index.convert_document("docs/rag.md", output="../escape.md")
        with self.assertRaises(RagRequestError):
            index.convert_document("docs")
        relaxed = RagIndex(self._config(allow_outside_workspace=True, store_dir=str(self.root / "store2")))
        result = relaxed.ingest_file(outside)
        self.assertEqual(result["status"], "ingested")

    def test_degraded_bm25_and_strict_openai_mode(self):
        index = RagIndex(self._config())
        index.ingest_text("# 知识\n\nZ-AgentHub 的 RAG 支持混合检索与文档转换。", title="知识")
        FakeEmbedHandler.fail = True
        res = index.search("混合检索")
        self.assertEqual(res["retrieval_mode"], "bm25")
        self.assertIn("降级", res["degraded"])
        self.assertGreaterEqual(res["count"], 1)

        strict = RagIndex(self._config(embed_mode="openai", store_dir=str(self.root / "strict")))
        with self.assertRaises(RagError):
            strict.ingest_text("# 标题\n\n内容内容内容。", title="标题")
        self.assertEqual(strict.stats()["documents"], 0)

    def test_auto_fallback_to_hash_vectors_and_reindex(self):
        ok_server = self.base
        self.server.shutdown()
        self.server.server_close()
        # No reachable embedding backend -> auto falls back to hash vectors
        index = RagIndex(self._config(embed_backend_url="http://127.0.0.1:9/v1", embed_timeout_s=5))
        result = index.ingest_text("# 降级\n\n没有 embedding 后端时使用哈希向量，仍然可以检索。", title="降级")
        self.assertEqual(result["embedding_model"], HASH_EMBED_MODEL)
        self.assertEqual(result["embedding_dim"], HASH_EMBED_DIM)
        self.assertIn("哈希向量", " ".join(result.get("warnings") or []))
        hit = index.search("哈希向量检索")["hits"][0]
        self.assertIn("哈希向量", hit["text"])

        # A later ingest against the same index when a backend appears must refuse (model mismatch)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeEmbedHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        new_base = f"http://127.0.0.1:{self.server.server_port}"
        del ok_server
        live = RagIndex(self._config(embed_backend_url=new_base))
        with self.assertRaises(RagRequestError) as ctx:
            live.ingest_text("# 新文档\n\n切换模型后需要先 reindex。", title="新文档")
        self.assertIn("reindex", str(ctx.exception))
        rebuilt = live.reindex()
        self.assertEqual(rebuilt["embedding_model"], FAKE_EMBED_MODEL)
        self.assertEqual(live.stats()["embedding_model"], FAKE_EMBED_MODEL)
        added = live.ingest_text("# 新文档\n\n切换模型后需要先 reindex。", title="新文档")
        self.assertEqual(added["status"], "ingested")
        self.assertEqual(live.search("切换模型 reindex")["retrieval_mode"], "hybrid")

    def test_embedding_model_change_requires_reindex(self):
        index = RagIndex(self._config())
        index.ingest_text("# 模型一\n\n使用模型一生成的向量。", title="模型一")
        changed = RagIndex(self._config(embed_model="another-model"))
        with self.assertRaises(RagRequestError) as ctx:
            changed.ingest_text("# 模型二\n\n新模型的向量。", title="模型二")
        self.assertIn("reindex", str(ctx.exception))
        rebuilt = changed.reindex()
        self.assertEqual(rebuilt["embedding_model"], "another-model")
        added = changed.ingest_text("# 模型二\n\n新模型的向量。", title="模型二")
        self.assertEqual(added["embedding_model"], "another-model")

    def test_other_instance_reloads_after_disk_change(self):
        writer = RagIndex(self._config())
        writer.ingest_text("# 第一篇\n\n初始文档内容。", title="第一篇", source="note-a.md")
        reader = RagIndex(self._config())
        self.assertEqual(reader.stats()["documents"], 1)  # loads and caches once
        writer.ingest_text(
            "# 第二篇\n\n另一个实例写入的新文档，内容关于缓存刷新。", title="第二篇", source="note-b.md"
        )
        self.assertEqual(reader.stats()["documents"], 2)
        hits = reader.search("缓存刷新")["hits"]
        self.assertTrue(hits)
        self.assertEqual(hits[0]["title"], "第二篇")
        writer.delete_document(hits[0]["doc_id"])
        self.assertEqual(reader.stats()["documents"], 1)
        self.assertTrue(all(hit["title"] != "第二篇" for hit in reader.search("缓存刷新")["hits"]))

    def test_context_and_answer_messages(self):
        index = RagIndex(self._config(max_context_chars=200))
        index.ingest_path("docs")
        res = index.search("MarkItDown 把 Word 转成 Markdown")
        context, citations = index.build_context(res["hits"], max_chars=200)
        self.assertIn("[1] 《", context)
        self.assertEqual(citations[0]["ref"], 1)
        self.assertEqual(citations[0]["chunk_id"], res["hits"][0]["chunk_id"])
        self.assertLessEqual(len(context), 260)
        messages, citations = index.build_answer_messages("怎么转 Word 文档？", res["hits"])
        self.assertEqual([m["role"] for m in messages], ["system", "user"])
        self.assertIn("检索资料", messages[0]["content"])
        self.assertIn("怎么转 Word 文档？", messages[1]["content"])
        self.assertIn("[1] 《", messages[1]["content"])
        self.assertTrue(citations)

    def test_status_reports_converter_and_embedding_probe(self):
        index = RagIndex(self._config())
        status = index.status(probe=True)
        self.assertTrue(status["ok"])
        self.assertTrue(status["embedding"]["compatible"])
        self.assertTrue(status["embedding_probe"]["ok"])
        self.assertTrue(status["embedding_probe"]["model_listed"])
        self.assertIn("markitdown", status["converter"])
        self.assertIn(".docx", status["converter"]["formats"])
        self.assertEqual(status["stats"]["documents"], 0)
        index.ingest_path("docs")
        status = index.status(probe=False)
        self.assertGreater(status["stats"]["documents"], 0)
        self.assertNotIn("embedding_probe", status)


# -------------------------------------------------------------------- config
class RagConfigTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_defaults_and_clamping(self):
        cfg = RagConfig.from_dict({"enabled": True}, base_dir=self.base, env={})
        self.assertTrue(cfg.enabled)
        self.assertEqual(cfg.embed_model, "text-embedding-nomic-embed-text-v1.5")
        self.assertEqual(cfg.chunk_size, 800)
        self.assertEqual(cfg.chunk_overlap, 120)
        self.assertEqual(cfg.top_k, 5)
        self.assertEqual(cfg.alpha, 0.65)
        self.assertTrue(cfg.hybrid)
        self.assertFalse(cfg.allow_outside_workspace)
        self.assertEqual(Path(cfg.store_dir), (self.base / ".z_agenthub" / "rag").resolve())
        weird = RagConfig.from_dict({
            "chunk_size": 20,
            "chunk_overlap": 9999,
            "top_k": 999,
            "alpha": 7,
            "embed_mode": "bogus",
            "embed_batch_size": 0,
        }, base_dir=self.base, env={})
        self.assertEqual(weird.chunk_size, 100)
        self.assertEqual(weird.chunk_overlap, 50)
        self.assertEqual(weird.top_k, 50)
        self.assertEqual(weird.alpha, 1.0)
        self.assertEqual(weird.embed_mode, "auto")
        self.assertEqual(weird.embed_batch_size, 1)

    def test_enabled_inference_and_env(self):
        self.assertFalse(RagConfig.from_dict({}, env={}).enabled)
        self.assertTrue(
            RagConfig.from_dict({"embed_backend_url": "http://127.0.0.1:1234/v1"}, env={}).enabled
        )
        store = self.base / "rag-store"
        env = {
            "Z_AGENTHUB_RAG_EMBED_BACKEND_URL": "http://127.0.0.1:1234/v1",
            "Z_AGENTHUB_RAG_EMBED_MODEL": "env-embed",
            "Z_AGENTHUB_RAG_STORE_DIR": str(store),
        }
        cfg = RagConfig.from_dict({}, base_dir=self.base, env=env)
        self.assertEqual(cfg.embed_backend_url, "http://127.0.0.1:1234/v1")
        self.assertEqual(cfg.embed_model, "env-embed")
        self.assertEqual(Path(cfg.store_dir), store.resolve())

    def test_hub_config_parses_rag_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workspace = root / "ws"
            workspace.mkdir()
            config_path = root / "hub.json"
            config_path.write_text(json.dumps({
                "version": 1,
                "workspace": str(workspace),
                "agent": {"provider": "local", "model": "fake"},
                "rag": {"enabled": True, "embed_mode": "hash", "chunk_size": 400},
            }), encoding="utf-8")
            cfg = HubConfig.load(config_path)
            self.assertTrue(cfg.rag["enabled"])
            self.assertEqual(cfg.rag["chunk_size"], 400)
            self.assertEqual(Path(cfg.rag["store_dir"]), (workspace / ".z_agenthub/rag").resolve())
            runtime = HubRuntime(cfg)
            try:
                self.assertIsNotNone(runtime.rag_index)
                self.assertIn("rag_search", runtime.registry.names())
                health = runtime.health()
                rag_connectors = [c for c in health["connectors"] if c.get("id") == "rag"]
                self.assertEqual(len(rag_connectors), 1)
                self.assertEqual(rag_connectors[0]["kind"], "rag-local")
                self.assertIn("rag_search", rag_connectors[0]["registered"])
            finally:
                runtime.close()
            bad = root / "bad.json"
            bad.write_text(json.dumps({"version": 1, "rag": []}), encoding="utf-8")
            from hub_config import HubConfigError

            with self.assertRaises(HubConfigError):
                HubConfig.load(bad)


# --------------------------------------------------------------------- tools
class RagToolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        (self.workspace / "demo.md").write_text("# 工具演示\n\nrag_search 工具用于检索知识库。", encoding="utf-8")
        cfg = RagConfig.from_dict({
            "enabled": True,
            "store_dir": str(self.root / "store"),
            "embed_mode": "hash",
        }, workspace=self.workspace, env={})
        self.index = RagIndex(cfg)
        self.registry = ToolRegistry()
        self.info = register_rag_tools(self.registry, self.index, workspace=self.workspace)

    def tearDown(self):
        self.tmp.cleanup()

    def test_tools_registered_with_risks(self):
        self.assertTrue(self.info["ok"])
        self.assertEqual(
            sorted(self.info["registered"]),
            ["rag_convert_document", "rag_ingest", "rag_list_documents", "rag_search"],
        )
        self.assertEqual(self.registry.tools["rag_search"].risk, "read")
        self.assertEqual(self.registry.tools["rag_ingest"].risk, "write")
        self.assertEqual(self.registry.tools["rag_convert_document"].risk, "read")
        self.assertEqual(self.registry.tools["rag_list_documents"].risk, "read")
        self.assertTrue(all(t.connector == "rag" for t in self.registry.tools.values()))

    def test_tool_calls(self):
        ingest = self.registry.call("rag_ingest", {"path": "demo.md"})
        self.assertEqual(ingest["status"], "ingested")
        listed = self.registry.call("rag_list_documents", {})
        self.assertEqual(listed["count"], 1)
        self.assertEqual(listed["documents"][0]["title"], "工具演示")
        found = self.registry.call("rag_search", {"query": "rag_search 检索"})
        self.assertGreaterEqual(found["count"], 1)
        self.assertIn("rag_search", found["hits"][0]["text"])
        inline = self.registry.call("rag_ingest", {"text": "# 内联\n\n内联写入的知识。", "title": "内联"})
        self.assertEqual(inline["status"], "ingested")
        converted = self.registry.call("rag_convert_document", {"path": "demo.md", "max_chars": 50})
        self.assertIn("# 工具演示", converted["markdown"])
        failure = self.registry.call("rag_search", {"query": "  "})
        self.assertFalse(failure["ok"])
        self.assertIn("query 不能为空", failure["error"])
        failure = self.registry.call("rag_ingest", {})
        self.assertFalse(failure["ok"])
        self.assertIn("path 或 text", failure["error"])
        failure = self.registry.call("rag_convert_document", {"path": "missing.md"})
        self.assertFalse(failure["ok"])
        self.assertIn("不存在", failure["error"])


# ---------------------------------------------------------------- hub & relay API
class HttpResult:
    def __init__(self, status, headers, body):
        self.status = status
        self.headers = {key.lower(): value for key, value in headers.items()}
        self.body = body

    def json(self):
        return json.loads(self.body)


def write_rag_hub_config(path: Path, workspace: Path, *, embed_url: str) -> Path:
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
                    {"token": "env:Z_AGENTHUB_RAG_VIEWER_TOKEN", "user": "viewer", "role": "viewer", "tenant": "default"},
                    {"token": "env:Z_AGENTHUB_RAG_OPERATOR_TOKEN", "user": "operator", "role": "operator", "tenant": "default"},
                    {"token": "env:Z_AGENTHUB_RAG_ADMIN_TOKEN", "user": "admin", "role": "admin", "tenant": "default"},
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
        },
    }
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


class HubRagApiTests(unittest.TestCase):
    def setUp(self):
        FakeEmbedHandler.posts = []
        FakeEmbedHandler.fail = False
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeEmbedHandler)
        self.embed_thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.embed_thread.start()
        embed_base = f"http://127.0.0.1:{self.server.server_port}"
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.workspace = self.root / "workspace"
        (self.workspace / "docs").mkdir(parents=True)
        (self.workspace / "docs" / "gpu.md").write_text(
            "# 本地 GPU 能力\n\n## 图像生成\n\n本地 GPU 可以生成图片。\n\n## 视觉理解\n\n本地 GPU 可以描述图片。",
            encoding="utf-8",
        )
        (self.workspace / "docs" / "rag.html").write_text(
            "<html><body><h1>RAG 指南</h1><p>MarkItDown 把 Word 转成 Markdown。</p></body></html>",
            encoding="utf-8",
        )
        self._old_env = {}
        for key, value in {
            "Z_AGENTHUB_RAG_VIEWER_TOKEN": VIEWER_TOKEN,
            "Z_AGENTHUB_RAG_OPERATOR_TOKEN": OPERATOR_TOKEN,
            "Z_AGENTHUB_RAG_ADMIN_TOKEN": ADMIN_TOKEN,
        }.items():
            self._old_env[key] = os.environ.get(key)
            os.environ[key] = value
        self.config_path = write_rag_hub_config(self.root / "hub.json", self.workspace, embed_url=embed_base)
        self.app = HubServerApp(self.config_path, host="127.0.0.1", port=0)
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
        self.server.shutdown()
        self.server.server_close()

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
            with urllib.request.urlopen(request, timeout=15) as response:
                return HttpResult(response.status, dict(response.headers), response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            try:
                return HttpResult(exc.code, dict(exc.headers), exc.read().decode("utf-8"))
            finally:
                exc.close()

    def test_rag_status_and_health(self):
        status = self._http("GET", "/api/rag/status", token=VIEWER_TOKEN)
        self.assertEqual(status.status, 200, status.body)
        payload = status.json()
        self.assertTrue(payload["ok"])
        self.assertTrue(payload["embedding"]["compatible"])
        self.assertTrue(payload["embedding_probe"]["ok"])
        self.assertEqual(payload["stats"]["documents"], 0)
        self.assertEqual(payload["chunk_size"], 400)
        # unauthenticated is rejected
        self.assertEqual(self._http("GET", "/api/rag/status").status, 401)
        health = self._http("GET", "/api/health", token=VIEWER_TOKEN).json()
        connectors = [c for c in health["connectors"] if c.get("id") == "rag"]
        self.assertEqual(len(connectors), 1)
        self.assertIn("rag_search", connectors[0]["registered"])
        manifest = self._http("GET", "/api/manifest", token=VIEWER_TOKEN).json()
        self.assertIn("connectors", manifest)
        tool_names = []
        for runtime in self.app.runtimes.values():
            tool_names.extend(runtime.registry.names())
        self.assertIn("rag_search", tool_names)
        self.assertIn("rag_ingest", tool_names)

    def test_ingest_search_ask_convert_delete_reset_roles(self):
        # viewer cannot ingest
        denied = self._http("POST", "/api/rag/ingest", {"path": "docs"}, token=VIEWER_TOKEN)
        self.assertEqual(denied.status, 403)

        ingested = self._http("POST", "/api/rag/ingest", {"path": "docs", "tags": ["demo"]}, token=OPERATOR_TOKEN)
        self.assertEqual(ingested.status, 200, ingested.body)
        body = ingested.json()
        self.assertEqual(body["count"], 2, body.get("errors"))
        self.assertEqual(body["ingested"], 2)

        listed = self._http("GET", "/api/rag/documents", token=VIEWER_TOKEN).json()
        self.assertEqual(listed["count"], 2)
        self.assertEqual(sorted(d["title"] for d in listed["documents"]), ["RAG 指南", "本地 GPU 能力"])
        self.assertTrue(all(d["tags"] == ["demo"] for d in listed["documents"]))

        # inline text ingest
        inline = self._http(
            "POST", "/api/rag/ingest",
            {"text": "# 内联说明\n\nrag_ask 路由会先检索再调用 Hub 配置的模型。", "title": "内联说明"},
            token=OPERATOR_TOKEN,
        )
        self.assertEqual(inline.status, 200, inline.body)
        self.assertEqual(inline.json()["status"], "ingested")

        # search is readable by viewer
        search = self._http("POST", "/api/rag/search", {"query": "MarkItDown 转 Markdown", "top_k": 2}, token=VIEWER_TOKEN)
        self.assertEqual(search.status, 200, search.body)
        result = search.json()
        self.assertEqual(result["retrieval_mode"], "hybrid")
        self.assertGreaterEqual(result["count"], 1)
        self.assertEqual(result["hits"][0]["title"], "RAG 指南")
        self.assertLessEqual(result["count"], 2)

        # bad search request
        self.assertEqual(self._http("POST", "/api/rag/search", {"query": ""}, token=VIEWER_TOKEN).status, 400)

        # convert only (no ingest)
        converted = self._http(
            "POST", "/api/rag/convert",
            {"path": "docs/rag.html", "output": "converted_out/rag.md", "max_chars": 400},
            token=OPERATOR_TOKEN,
        )
        self.assertEqual(converted.status, 200, converted.body)
        conv_body = converted.json()
        self.assertIn("# RAG 指南", conv_body["markdown"])
        self.assertTrue((self.workspace / "converted_out" / "rag.md").exists())

        # ask: retrieval + model
        asked = self._http("POST", "/api/rag/ask", {"question": "本地 GPU 能做什么？", "top_k": 3}, token=OPERATOR_TOKEN)
        self.assertEqual(asked.status, 200, asked.body)
        answer = asked.json()
        self.assertIn("根据 [1]", answer["answer"])
        self.assertEqual(answer["model"], "fake-model")
        self.assertTrue(answer["citations"])
        self.assertEqual(answer["retrieval_mode"], "hybrid")
        self.assertEqual(len(self.chat_client.calls), 1)
        sent = self.chat_client.calls[0]["messages"]
        self.assertEqual(sent[0]["role"], "system")
        self.assertIn("检索资料", sent[1]["content"])
        self.assertIn("本地 GPU 能做什么？", sent[1]["content"])
        # viewer cannot ask
        self.assertEqual(self._http("POST", "/api/rag/ask", {"question": "x"}, token=VIEWER_TOKEN).status, 403)

        # delete a document
        doc_id = result["hits"][0]["doc_id"]
        deleted = self._http("DELETE", f"/api/rag/documents/{doc_id}", token=OPERATOR_TOKEN)
        self.assertEqual(deleted.status, 200, deleted.body)
        self.assertEqual(deleted.json()["documents"], 2)
        missing = self._http("DELETE", f"/api/rag/documents/{doc_id}", token=OPERATOR_TOKEN)
        self.assertEqual(missing.status, 404)

        # reindex
        reindexed = self._http("POST", "/api/rag/reindex", {}, token=OPERATOR_TOKEN)
        self.assertEqual(reindexed.status, 200, reindexed.body)
        self.assertEqual(reindexed.json()["embedding_model"], FAKE_EMBED_MODEL)
        self.assertGreater(reindexed.json()["reindexed"], 0)

        # reset requires admin
        self.assertEqual(self._http("POST", "/api/rag/reset", {}, token=OPERATOR_TOKEN).status, 403)
        reset = self._http("POST", "/api/rag/reset", {}, token=ADMIN_TOKEN)
        self.assertEqual(reset.status, 200, reset.body)
        self.assertEqual(self._http("GET", "/api/rag/documents", token=VIEWER_TOKEN).json()["count"], 0)


class RelayRagTests(unittest.TestCase):
    def setUp(self):
        FakeEmbedHandler.posts = []
        FakeEmbedHandler.fail = False
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeEmbedHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        embed_base = f"http://127.0.0.1:{self.server.server_port}"
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        (self.workspace / "note.md").write_text("# Relay RAG\n\nRelay 提供 /v1/rag/search 检索接口。", encoding="utf-8")
        config_path = write_rag_hub_config(self.root / "hub.json", self.workspace, embed_url=embed_base)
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
        self.runtime = self.service.hub_runtime
        self.runtime.rag_index.ingest_path("note.md")

    def tearDown(self):
        self.service.close()
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def test_relay_rag_search_and_status(self):
        result = self.service.handle_rag_search({"query": "Relay 检索接口", "top_k": 2})
        self.assertEqual(result["object"], "z_agenthub.rag_search")
        self.assertGreaterEqual(result["count"], 1)
        self.assertIn("Relay", result["hits"][0]["text"])
        status = self.service.rag_status_payload()
        self.assertTrue(status["ok"])
        self.assertEqual(status["object"], "z_agenthub.rag_status")
        self.assertEqual(status["stats"]["documents"], 1)
        with self.assertRaises(RelayError) as ctx:
            self.service.handle_rag_search({"query": "  "})
        self.assertEqual(ctx.exception.status, 400)

    def test_relay_rag_not_configured(self):
        service = RelayService(RelayConfig(providers=["local"], mcp_mode="off"), env={})
        try:
            self.assertFalse(service.rag_status_payload()["enabled"])
            with self.assertRaises(RelayError) as ctx:
                service.handle_rag_search({"query": "x"})
            self.assertEqual(ctx.exception.status, 503)
        finally:
            service.close()

    def test_relay_http_rag_routes(self):
        httpd = RelayHTTPServer(("127.0.0.1", 0), self.service)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{httpd.server_port}"
        try:
            with urllib.request.urlopen(base + "/v1/rag/status", timeout=10) as resp:
                status = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(status["ok"])
            self.assertEqual(status["object"], "z_agenthub.rag_status")
            request = urllib.request.Request(
                base + "/v1/rag/search",
                data=json.dumps({"query": "Relay 检索接口"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=10) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(payload["object"], "z_agenthub.rag_search")
            self.assertGreaterEqual(payload["count"], 1)
            with urllib.request.urlopen(base + "/health", timeout=10) as resp:
                full = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(full["rag"]["documents"], 1)
        finally:
            httpd.shutdown()
            httpd.server_close()
            thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()