# -*- coding: utf-8 -*-
"""Weaver Demo 01 · 智能客服：售后与物流知识库，自动回答并给出引用。

用法（需 Hub 控制台已启动，RAG 已按 docs/RAG_GUIDE.md 配置）：
    python -X utf8 demo/weaver/01_smart_customer_service.py
    python -X utf8 demo/weaver/01_smart_customer_service.py --search-only
"""

from __future__ import annotations

import argparse

from _common import SAMPLE_DOCS, run_scenario


def main() -> None:
    parser = argparse.ArgumentParser(description="Weaver Demo 01 智能客服")
    parser.add_argument("--search-only", action="store_true", help="只做检索，不调用问答模型")
    args = parser.parse_args()
    docs = [
        (SAMPLE_DOCS / "customer_service" / "01_退换货政策.md", ["客服", "退换货"]),
        (SAMPLE_DOCS / "customer_service" / "02_物流签收与发票FAQ.md", ["客服", "物流", "发票"]),
    ]
    questions = [
        "我买的衣服不合适，签收 3 天了，怎么申请退货？退款多久能到账？",
        "物流显示已经签收，但我没有收到包裹，应该怎么办？",
        "订单完成后怎么开发票？开增值税专用发票需要提供哪些资料？",
        "已经拆封的化妆品还能七天无理由退货吗？",
    ]
    run_scenario("Weaver Demo 01 · 智能客服（售后 / 物流 / 发票）", docs, questions, search_only=args.search_only)


if __name__ == "__main__":
    main()