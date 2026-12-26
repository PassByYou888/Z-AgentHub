# -*- coding: utf-8 -*-
"""Generate the Word (.docx) sample for the enterprise advisor Weaver demo.

The file is a real minimal Office Open XML package (no python-docx needed), so
Weaver/MarkItDown converts it like any Word document.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "sample_docs" / "enterprise_advisor" / "03_差旅报销制度.docx"
PARAGRAPHS = [
    ("员工差旅报销制度（Word 版）", True),
    ("一、出差申请：出差前须在 OA 提交出差申请，写明目的地、天数、事由与预计费用，经直属上级审批；紧急出差须在出发后 24 小时内补提。", False),
    ("二、交通标准：高铁/动车乘坐二等座；飞机经济舱；市内交通优先公共交通，加班晚于 22:00 可报销网约车费用。", False),
    ("三、住宿标准：北京、上海、广州、深圳每晚上限 600 元；省会及计划单列市 500 元；其他城市 450 元。", False),
    ("四、餐费补贴：一线城市每天 100 元，省会及计划单列市每天 80 元，其他城市每天 60 元，按实际出差天数计算。", False),
    ("五、报销时限：出差结束后 15 天内在 OA 提交报销单，附发票、行程单与出差审批单编号；财务 5 个工作日内审核打款。", False),
]


def _para(text: str, bold: bool) -> str:
    run_props = "<w:rPr><w:b/></w:rPr>" if bold else ""
    safe = (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
    return (
        '<w:p><w:r>' + run_props +
        '<w:t xml:space="preserve">' + safe + "</w:t></w:r></w:p>"
    )


def make_docx(path: Path, paragraphs) -> None:
    body = "".join(_para(text, bold) for text, bold in paragraphs)
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body>" + body + "</w:body></w:document>"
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
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", rels)
        archive.writestr("word/document.xml", document)


def main() -> None:
    make_docx(OUT, PARAGRAPHS)
    print(f"已生成 {OUT}（{OUT.stat().st_size} 字节）")


if __name__ == "__main__":
    main()