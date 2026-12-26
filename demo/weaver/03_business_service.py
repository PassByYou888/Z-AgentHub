# -*- coding: utf-8 -*-
"""Weaver Demo 03 · 业务办理：企业开办与员工社保办事指南问答。

用法：
    python -X utf8 demo/weaver/03_business_service.py
    python -X utf8 demo/weaver/03_business_service.py --search-only
"""

from __future__ import annotations

import argparse

from _common import SAMPLE_DOCS, run_scenario


def main() -> None:
    parser = argparse.ArgumentParser(description="Weaver Demo 03 业务办理")
    parser.add_argument("--search-only", action="store_true", help="只做检索，不调用问答模型")
    args = parser.parse_args()
    docs = [
        (SAMPLE_DOCS / "business_service" / "01_企业开办一件事指南.md", ["业务办理", "企业开办"]),
        (SAMPLE_DOCS / "business_service" / "02_员工社保参保指南.md", ["业务办理", "社保"]),
    ]
    questions = [
        "我想在本地开一家有限责任公司，具体办理步骤有哪些？多久能拿到营业执照？",
        "新员工入职后多久要办理社保？需要准备什么材料？",
        "首套印章收费吗？去银行开户要携带哪些东西？",
        "社保费每月什么时候申报缴费？逾期会有什么后果？",
    ]
    run_scenario("Weaver Demo 03 · 业务办理（企业开办 / 员工社保）", docs, questions, search_only=args.search_only)


if __name__ == "__main__":
    main()