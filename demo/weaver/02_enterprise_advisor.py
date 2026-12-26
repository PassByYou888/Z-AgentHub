# -*- coding: utf-8 -*-
"""Weaver Demo 02 · 企业咨询：制度问答（差旅报销 Word/HTML/制度、合同用印流程）。

用法：
    python -X utf8 demo/weaver/02_enterprise_advisor.py
    python -X utf8 demo/weaver/02_enterprise_advisor.py --search-only
"""

from __future__ import annotations

import argparse

from _common import SAMPLE_DOCS, run_scenario


def main() -> None:
    parser = argparse.ArgumentParser(description="Weaver Demo 02 企业咨询")
    parser.add_argument("--search-only", action="store_true", help="只做检索，不调用问答模型")
    args = parser.parse_args()
    docs = [
        (SAMPLE_DOCS / "enterprise_advisor" / "01_差旅报销制度.html", ["企业咨询", "差旅", "报销"]),
        (SAMPLE_DOCS / "enterprise_advisor" / "03_差旅报销制度.docx", ["企业咨询", "差旅", "Word"]),
        (SAMPLE_DOCS / "enterprise_advisor" / "02_合同用印流程.md", ["企业咨询", "合同", "用印"]),
    ]
    questions = [
        "员工去上海出差 3 天，住宿和餐费补贴标准是多少？",
        "出差结束后多久必须提交报销？需要准备哪些材料？",
        "一份 30 万元的销售合同需要谁审批？盖章完成后还要做什么？",
        "合同预付款一般不超过合同总额的多少？",
    ]
    run_scenario("Weaver Demo 02 · 企业咨询（制度 / 差旅 / 合同）", docs, questions, search_only=args.search_only)


if __name__ == "__main__":
    main()