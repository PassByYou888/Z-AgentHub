# -*- coding: utf-8 -*-
"""RAG 实跑报告 v3 UI：设计文件、双皮肤令牌、渲染结构与脱敏口径。"""

import importlib.util
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO_RAG = ROOT / "demo" / "rag"
if str(DEMO_RAG) not in sys.path:
    sys.path.insert(0, str(DEMO_RAG))

_SPEC = importlib.util.spec_from_file_location(
    "rag_report_demo", DEMO_RAG / "08_rag_report_html.py"
)
assert _SPEC and _SPEC.loader
rag_report = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(rag_report)

ASSETS = DEMO_RAG / "report_assets"
# 测试用假 UNC 存储目录：拼接构造，避免在源码里出现真实机器名或完整 UNC 字面量
_FAKE_UNC = chr(92) * 2 + "fileserver" + chr(92) + "share" + chr(92) + "secret" + chr(92) + "rag"


def _sample_payload() -> dict:
    hits = [
        {
            "chunk_id": "doc_a#0",
            "doc_id": "doc_a",
            "title": "Z-AgentHub RAG 信息支持系统",
            "source": "demo/rag/sample_docs/01_rag_intro.md",
            "heading": "工作流程",
            "text": "score = alpha * dense + (1 - alpha) * bm25",
            "chars": 42,
            "score": 0.8765,
            "dense_score": 0.7000,
            "bm25_score": 4.25,
        },
        {
            "chunk_id": "doc_b#1",
            "doc_id": "doc_b",
            "title": "本地 GPU 能力说明",
            "source": "demo/rag/sample_docs/02_local_gpu_support.docx",
            "heading": "文本向量化",
            "text": "本地 GPU 提供文本向量化能力",
            "chars": 18,
            "score": 0.4383,
            "dense_score": 0.4000,
            "bm25_score": 1.10,
        },
    ]
    return {
        "status": {
            "ok": True,
            "enabled": True,
            "store_dir": _FAKE_UNC,
            "chunk_size": 800,
            "chunk_overlap": 120,
            "top_k": 5,
            "alpha": 0.65,
            "hybrid": True,
            "stats": {
                "documents": 2,
                "chunks": 8,
                "chars": 800,
                "vectors": 8,
                "embedding_model": "text-embedding-nomic-embed-text-v1.5",
                "embedding_dim": 768,
                "embedding_mode": "openai",
                "updated_at": "2026-12-27T07:00:00+08:00",
            },
            "embedding": {
                "configured": True,
                "base_url": "http://10.0.0.5:1234/v1",
                "model": "text-embedding-nomic-embed-text-v1.5",
                "mode": "auto",
                "dim": 768,
                "compatible": True,
            },
            "converter": {
                "markitdown": {"available": True, "version": "0.1.10"},
                "use_markitdown": True,
                "formats": [".md", ".docx", ".pdf", ".html"],
            },
        },
        "documents": [
            {
                "doc_id": "doc_a",
                "title": "A <B> & \"C\"",
                "source": "demo/rag/sample_docs/01_rag_intro.md",
                "converter": "markdown-passthrough",
                "chars": 774,
                "chunk_count": 4,
                "tags": ["demo", "rag"],
                "ingested_at": "2026-12-27T07:00:00+08:00",
            },
            {
                "doc_id": "doc_b",
                "title": "本地 GPU 能力说明",
                "source": "demo/rag/sample_docs/02_local_gpu_support.docx",
                "converter": "markitdown 0.1.10",
                "chars": 223,
                "chunk_count": 4,
                "tags": ["demo"],
                "ingested_at": "2026-12-27T07:00:01+08:00",
            },
        ],
        "searches": [
            {
                "query": "RAG 的检索评分是怎么计算的？",
                "result": {
                    "ok": True,
                    "count": 2,
                    "top_k": 3,
                    "retrieval_mode": "hybrid",
                    "embedding_model": "text-embedding-nomic-embed-text-v1.5",
                    "elapsed_ms": 18.3,
                    "hits": hits,
                },
            }
        ],
        "ask": {
            "ok": True,
            "question": "本地 GPU 在 RAG 里承担什么角色？",
            "answer": "本地 GPU 承担**向量化**，调用 ` /v1/embeddings `。\n\n- 检索\n- 生成\n\n<script>alert(1)</script>",
            "model": "qwen3-vl-4b-instruct",
            "retrieval_mode": "hybrid",
            "citations": [
                {"ref": 1, "chunk_id": "doc_a#0", "doc_id": "doc_a", "title": "Z-AgentHub RAG 信息支持系统", "heading": "工作流程", "score": 0.8765},
                {"ref": 2, "chunk_id": "doc_b#1", "doc_id": "doc_b", "title": "本地 GPU 能力说明", "heading": "文本向量化", "score": 0.4383},
            ],
            "usage": {"prompt_tokens": 300, "completion_tokens": 80, "total_tokens": 380},
        },
        "ingest": {"code": 200, "count": 4, "ingested": 0, "unchanged": 4},
        "run": {"status_code": 200, "ingest_code": 200},
        "generated_at": "2026-12-27 07:00",
    }


class RagReportAssetsTests(unittest.TestCase):
    def test_design_files_exist(self):
        for name in ("report.html", "report.tokens.css", "report.css", "report.js"):
            path = ASSETS / name
            self.assertTrue(path.is_file(), name)
            self.assertTrue(path.read_text(encoding="utf-8").strip(), name)

    def test_two_skin_tokens_only(self):
        tokens = (ASSETS / "report.tokens.css").read_text(encoding="utf-8")
        self.assertIn(":root {", tokens)
        self.assertIn(':root[data-theme="dark"] {', tokens)
        light, dark = tokens.split(':root[data-theme="dark"]')
        color_roles = [
            "--bg", "--surface", "--surface-2", "--border", "--border-control",
            "--text", "--text-2", "--muted", "--placeholder", "--accent",
            "--accent-soft", "--on-accent", "--success", "--success-soft",
            "--warning", "--warning-soft", "--danger", "--danger-soft",
            "--info", "--info-soft", "--focus", "--hover", "--selection",
        ]
        for name in color_roles:
            self.assertIn(name + ":", light, name)
            self.assertIn(name + ":", dark, name)
        # 字阶、间距、圆角与动效只定义一次，由两套皮肤共用
        for name in ("--fs-xs", "--fs-sm", "--fs-base", "--fs-title", "--fs-page", "--fs-metric"):
            self.assertIn(name + ":", light, name)
            self.assertNotIn(name + ":", dark, name)
        self.assertNotIn("prefers-color-scheme", tokens)

    def test_no_raw_colors_or_pixel_font_outside_token_file(self):
        hex_re = re.compile(r"#[0-9A-Fa-f]{3,8}\b")
        for name in ("report.css", "report.js", "report.html"):
            text = (ASSETS / name).read_text(encoding="utf-8")
            self.assertEqual(hex_re.findall(text), [], name)
            self.assertNotIn("prefers-color-scheme", text, name)
        css = (ASSETS / "report.css").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"font-size\s*:\s*\d+px", css), [])
        self.assertEqual(re.findall(r"font\s*:\s*\d+px", css), [])

    def test_template_is_offline_and_placeholder_driven(self):
        tpl = (ASSETS / "report.html").read_text(encoding="utf-8")
        for key in (
            "__REPORT_TITLE__", "__REPORT_TOKENS__", "__REPORT_STYLES__",
            "__REPORT_SCRIPT__", "__REPORT_CONTENT__", "__STATUS_PILL__",
            "__GENERATED_AT__", "__DOC_COUNT__",
        ):
            self.assertIn(key, tpl, key)
        self.assertNotRegex(tpl, r"<script[^>]+src=")
        self.assertNotRegex(tpl, r"<link[^>]+stylesheet")
        self.assertNotIn("http://", tpl)
        self.assertNotIn("https://", tpl)


class RagReportRenderTests(unittest.TestCase):
    def setUp(self):
        self.html = rag_report.render(_sample_payload())

    def test_five_views_with_overview_active(self):
        for view in ("overview", "search", "answer", "docs", "pipeline"):
            self.assertIn(f'id="view-{view}"', self.html)
            self.assertIn(f'data-view="{view}"', self.html)
        self.assertIn('id="view-overview" aria-label="总览"', self.html)
        for view in ("search", "answer", "docs", "pipeline"):
            self.assertRegex(self.html, rf'id="view-{view}"[^>]*hidden')
        for view in ("overview", "search", "answer", "docs", "pipeline"):
            self.assertIn(f'data-title="{rag_report.esc({"overview": "总览", "search": "检索命中", "answer": "引用问答", "docs": "知识库文档", "pipeline": "链路与口径"}[view])}"', self.html)

    def test_two_skin_switch_and_no_external_assets(self):
        self.assertIn('role="radiogroup"', self.html)
        self.assertIn('data-theme-choice="light"', self.html)
        self.assertIn('data-theme-choice="dark"', self.html)
        self.assertNotIn("data-theme-choice=\"system\"", self.html)
        self.assertNotIn("prefers-color-scheme", self.html)
        self.assertNotIn("http://", self.html)
        self.assertNotIn("https://", self.html)
        self.assertNotIn("<script src", self.html)
        self.assertEqual(re.findall(r"\sstyle=", self.html), [])
        self.assertIn('<span class="status-pill ok">RAG 已启用</span>', self.html)
        self.assertIn("生成于 2026-12-27 07:00", self.html)

    def test_overview_metrics_and_flow(self):
        self.assertIn('<span class="status-pill ok">RAG 已启用</span>', self.html)
        self.assertIn('<div class="stat-value">768</div>', self.html)
        self.assertIn('<div class="stat-value">0.65</div>', self.html)
        self.assertIn("MarkItDown 0.1.10", self.html)
        self.assertIn("索引与模型一致", self.html)
        for step in ("Word / PDF / HTML / MD", "MarkItDown 转 Markdown", "按标题切块 + 重叠", "BM25 + 余弦混合检索", "带引用回答"):
            self.assertIn(step, self.html)
        self.assertIn('class="flow-num">6</span>', self.html)

    def test_search_hits_show_score_breakdown(self):
        self.assertIn('class="hit-card"', self.html)
        self.assertIn("score 0.8765", self.html)
        self.assertIn("dense 0.7000 · bm25 4.25", self.html)
        self.assertIn('<progress class="score-meter" max="100" value="100"', self.html)
        self.assertIn("相对相关度 50%", self.html)
        self.assertIn("top_k 3", self.html)

    def test_answer_markdown_citations_and_copy(self):
        self.assertIn("<strong>向量化</strong>", self.html)
        self.assertIn("<code> /v1/embeddings </code>", self.html)
        self.assertIn("<ul><li>检索</li><li>生成</li></ul>", self.html)
        self.assertNotIn("<script>alert(1)</script>", self.html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", self.html)
        self.assertIn('id="copy-answer"', self.html)
        self.assertIn("引用来源（2 条）", self.html)
        self.assertIn("score 0.8765", self.html)
        self.assertIn("tokens 300 + 80 = 380", self.html)
        self.assertIn('id="answer-plain" class="hidden"', self.html)

    def test_docs_filter_metadata(self):
        self.assertIn('id="doc-filter"', self.html)
        self.assertIn('id="doc-count" data-total-label="共 2 篇已入库"', self.html)
        self.assertIn('class="doc-card" data-search=', self.html)
        self.assertIn("A &lt;B&gt; &amp; &quot;C&quot;", self.html)
        self.assertIn("markitdown 0.1.10", self.html)
        self.assertIn("markdown-passthrough", self.html)
        self.assertIn('id="doc-empty" hidden', self.html)

    def test_privacy_fields_are_not_rendered(self):
        for secret in ("fileserver", "10.0.0.5", "secret" + chr(92) + "rag", "127.0.0.1"):
            self.assertNotIn(secret, self.html, secret)

    def test_render_without_ask_shows_empty_state(self):
        payload = _sample_payload()
        payload.pop("ask")
        html = rag_report.render(payload)
        self.assertIn("本次报告未包含问答结果", html)
        self.assertNotIn('id="copy-answer"', html)
        self.assertIn("未包含", html)
        self.assertIn("本次检索没有命中记录" if False else "查看检索命中", html)

    def test_render_without_searches_or_docs(self):
        payload = _sample_payload()
        payload["searches"] = []
        payload["documents"] = []
        html = rag_report.render(payload)
        self.assertIn("本次报告没有检索记录", html)
        self.assertIn("知识库还没有文档", html)

    def test_md_lite_handles_code_fence(self):
        rendered = rag_report.md_lite("前文\n```python\nx = 1 < 2\n```\n后文 `y`")
        self.assertIn("<pre><code>x = 1 &lt; 2</code></pre>", rendered)
        self.assertIn("<code>y</code>", rendered)
        self.assertIn("<p>前文</p>", rendered)
        self.assertIn("<p>后文 <code>y</code></p>", rendered)

    def test_placeholder_like_content_is_not_substituted(self):
        payload = _sample_payload()
        payload["documents"][0]["title"] = "__REPORT_STYLES__ in doc"
        html = rag_report.render(payload)
        self.assertIn("__REPORT_STYLES__ in doc", html)
        self.assertLess(len(html), 120000)


if __name__ == "__main__":
    unittest.main()