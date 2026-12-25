# -*- coding: utf-8 -*-
"""Demo 01 — Microsoft MarkItDown: convert Word / PDF / HTML documents to Markdown.

Runs fully offline (no Hub / relay required). It converts every sample document
under ``demo/rag/sample_docs`` and prints the converter, character count, title
and a short preview. Converted Markdown files are written to
``.z_agenthub/demo-rag-output/converted`` (gitignored).

Usage::

    python demo/rag/01_markitdown_convert.py
"""

from __future__ import annotations

import sys
from pathlib import Path

from _common import ROOT, SAMPLE_DOCS, banner, step

import hub_rag

OUT_DIR = ROOT / ".z_agenthub" / "demo-rag-output" / "converted"


def main() -> int:
    banner("Demo 01 · MarkItDown 文档转 Markdown")
    info = hub_rag.markitdown_info()
    print(f"MarkItDown 可用: {info.get('available')}  版本: {info.get('version') or '-'}")
    if not info.get("available"):
        print("提示：未安装 MarkItDown，本 demo 会使用内置转换器。安装：pip install markitdown[all]")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    files = [
        path for path in sorted(SAMPLE_DOCS.iterdir())
        if path.is_file() and path.suffix.lower() in hub_rag.SUPPORTED_DOC_EXTENSIONS
    ]
    if not files:
        print(f"没有找到样例文档：{SAMPLE_DOCS}")
        return 1

    rows = []
    for path in files:
        converted = hub_rag.convert_to_markdown(path)
        out_file = OUT_DIR / (path.stem + ".md")
        out_file.write_text(converted["markdown"] + "\n", encoding="utf-8", newline="\n")
        rows.append((path.name, converted["converter"], converted["chars"], converted["title"]))
        step(f"{path.name}  →  {out_file.name}")
        print(f"转换器: {converted['converter']}   字数: {converted['chars']}   标题: {converted['title']}")
        for warning in converted.get("warnings") or []:
            print(f"warning: {warning}")
        preview = "\n".join(converted["markdown"].split("\n")[:6])
        print("Markdown 预览:")
        print("\n".join("    " + line for line in preview.split("\n")))

    step("转换汇总")
    print(f"{'源文件':<34}{'转换器':<24}{'字数':>6}")
    for name, converter, chars, _title in rows:
        print(f"{name:<34}{converter:<24}{chars:>6}")
    print(f"\n已保存 {len(rows)} 个 Markdown 到 {OUT_DIR.relative_to(ROOT)}")
    print("下一步：python demo/rag/02_ingest_and_hybrid_search.py 把 .md 切块、向量化并检索。")
    return 0


if __name__ == "__main__":
    sys.exit(main())