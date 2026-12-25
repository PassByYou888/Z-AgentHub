# -*- coding: utf-8 -*-
"""Regenerate the bundled RAG demo sample documents.

The generated files under ``demo/rag/sample_docs`` are committed to the repo,
so running this script is optional. It needs only the standard library for the
Markdown / HTML / Word outputs; the PDF output additionally uses ``fpdf2`` and
a CJK TrueType font from the operating system (skipped with a notice when
unavailable).

Usage::

    python demo/rag/tools/make_sample_docs.py
"""

from __future__ import annotations

import os
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT_DIR = HERE.parent / "sample_docs"


def _xml_escape(text: str) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def write_docx(path: Path, blocks) -> None:
    """Write a minimal Word document; blocks are (heading_level, text) tuples."""
    body_parts = []
    for level, text in blocks:
        style = f'<w:pPr><w:pStyle w:val="Heading{level}"/></w:pPr>' if level else ""
        body_parts.append(
            f"<w:p>{style}<w:r><w:t xml:space=\"preserve\">{_xml_escape(text)}</w:t></w:r></w:p>"
        )
    ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:document xmlns:w="{ns}"><w:body>{"".join(body_parts)}</w:body></w:document>'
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
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", rels)
        archive.writestr("word/document.xml", document)


def write_pdf(path: Path, title: str, paragraphs) -> bool:
    try:
        from fpdf import FPDF
    except Exception as exc:  # pragma: no cover - depends on optional package
        print(f"skip PDF（未安装 fpdf2）：{exc}")
        return False
    system_root = os.environ.get("SystemRoot") or os.environ.get("WINDIR") or ""
    fonts_dir = Path(system_root) / "Fonts" if system_root else None
    candidates = []
    if fonts_dir is not None:
        candidates.extend([
            fonts_dir / "msyh.ttc",
            fonts_dir / "simsun.ttc",
            fonts_dir / "simhei.ttf",
        ])
    candidates.extend([
        Path("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"),
        Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
    ])
    font_candidates = candidates
    font = next((item for item in font_candidates if item.exists()), None)
    if font is None:  # pragma: no cover - depends on host fonts
        print("skip PDF（未找到中文字体）")
        return False
    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()
    pdf.add_font("cjk", "", str(font))
    pdf.set_font("cjk", size=18)
    pdf.multi_cell(0, 12, title)
    pdf.ln(2)
    pdf.set_font("cjk", size=12)
    for paragraph in paragraphs:
        pdf.multi_cell(0, 8, paragraph)
        pdf.ln(2)
    pdf.output(str(path))
    return True


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    (OUT_DIR / "01_rag_intro.md").write_text(
        "# Z-AgentHub RAG 信息支持系统\n\n"
        "Z-AgentHub 在智能体中枢之上新增 RAG（检索增强生成）信息支持子系统：把文档转换成 Markdown、"
        "切块并写入本地向量索引，回答问题时先检索资料再生成答案，并为每个结论标注出处编号。\n\n"
        "## 工作流程\n\n"
        "1. 摄取：支持 Markdown、文本、Word、PDF、HTML、表格与演示文稿等格式。\n"
        "2. 转换：非 Markdown 文档优先使用微软开源的 MarkItDown 转换成 Markdown。\n"
        "3. 切块：按标题层级切分并保留标题路径，相邻分块之间保留重叠上下文。\n"
        "4. 向量化：调用 OpenAI 兼容的 /v1/embeddings 接口，可由本地 GPU 上的 embedding 模型提供。\n"
        "5. 检索：BM25 关键词评分与向量余弦评分加权融合。\n"
        "6. 生成：把带编号的检索资料与问题一起交给模型，输出带引用的回答。\n\n"
        "## 检索参数\n\n"
        "- alpha 是向量权重，默认 0.65；alpha 等于 1 表示只用向量，alpha 等于 0 表示只用 BM25。\n"
        "- top_k 默认 5，返回最相关的若干个分块。\n"
        "- embedding 后端不可用时，检索会自动降级为 BM25，并在返回结果里注明 degraded 原因。\n\n"
        "## 接口入口\n\n"
        "- Hub：GET /api/rag/status、POST /api/rag/ingest、POST /api/rag/search、POST /api/rag/ask。\n"
        "- Relay：GET /v1/rag/status、POST /v1/rag/search。\n"
        "- Agent 工具：rag_search、rag_ingest、rag_list_documents、rag_convert_document。\n",
        encoding="utf-8",
        newline="\n",
    )

    write_docx(
        OUT_DIR / "02_local_gpu_support.docx",
        [
            (1, "本地 GPU 能力说明"),
            (0, "本机的 GPU 为 Z-AgentHub 提供了三类本地能力：图像生成、视觉理解与文本向量化。"),
            (2, "图像生成"),
            (0, "通过 /v1/images/generations 接口生成图片，适合做 Demo 配图与素材草图。"),
            (2, "视觉理解"),
            (0, "通过视觉语言模型描述图片内容，回答“这张图里有什么”一类的问题。"),
            (2, "文本向量化"),
            (0, "通过 /v1/embeddings 接口把文本转换成向量，为 RAG 检索提供语义相似度。"),
        ],
    )

    write_pdf(
        OUT_DIR / "03_markitdown_guide.pdf",
        "文档转 Markdown 指南",
        [
            "MarkItDown 是微软开源的一款文档转换工具（MIT 许可），可以把 Word、PDF、PowerPoint、Excel、HTML 等格式转换成 Markdown。",
            "Markdown 结构清晰、体积小、便于切块，是进入 RAG 知识库前最合适的中间格式。",
            "Z-AgentHub 的 RAG 子系统在摄取非 Markdown 文档时优先调用 MarkItDown；如果运行环境没有安装它，会自动改用内置的轻量转换器。",
            "安装方式：pip install markitdown[all]；转换入口：POST /api/rag/convert 或 rag_convert_document 工具。",
        ],
    )

    (OUT_DIR / "04_faq.html").write_text(
        "<!doctype html>\n<html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
        "<title>RAG 常见问题</title></head><body>\n"
        "<h1>RAG 常见问题</h1>\n"
        "<h2>知识库支持哪些文件格式？</h2>\n"
        "<p>支持 Markdown、TXT、DOCX、PDF、HTML、CSV、XLSX、PPTX、JSON 等常见格式。</p>\n"
        "<h2>文档更新后需要手动删除旧版本吗？</h2>\n"
        "<p>不需要。同一来源路径的新文档入库时会自动替换旧版本，内容完全相同的文档会去重。</p>\n"
        "<h2>可以用命令行管理知识库吗？</h2>\n"
        "<p>可以。rag_cli 提供 status、convert、ingest、search、ask、docs、delete、reindex、reset 子命令。</p>\n"
        "<h2>问答结果里的引用编号是什么意思？</h2>\n"
        "<p>引用编号对应检索资料块，回答中的 [1]、[2] 可以在返回的 citations 列表里找到出处。</p>\n"
        "</body></html>\n",
        encoding="utf-8",
        newline="\n",
    )

    (HERE.parent / "eval_questions.json").write_text(
        "[\n"
        '  {"question": "Z-AgentHub RAG 的检索评分是怎么计算的？", "expect_doc": "01_rag_intro", "expect_keywords": ["BM25", "alpha"]},\n'
        '  {"question": "alpha 的默认值是多少，代表什么含义？", "expect_doc": "01_rag_intro", "expect_keywords": ["0.65"]},\n'
        '  {"question": "Word 和 PDF 文档怎样转换成 Markdown？", "expect_doc": "03_markitdown_guide", "expect_keywords": ["MarkItDown"]},\n'
        '  {"question": "本地 GPU 可以做哪些事情？", "expect_doc": "02_local_gpu_support", "expect_keywords": ["图像生成", "视觉"]},\n'
        '  {"question": "embedding 后端不可用时还能检索吗？", "expect_doc": "01_rag_intro", "expect_keywords": ["BM25"]},\n'
        '  {"question": "RAG 提供了哪些 Agent 工具？", "expect_doc": "01_rag_intro", "expect_keywords": ["rag_search"]},\n'
        '  {"question": "文档内容更新后需要手动删除旧版本吗？", "expect_doc": "04_faq", "expect_keywords": ["自动替换"]}\n'
        "]\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"sample docs written to {OUT_DIR}")


if __name__ == "__main__":
    main()