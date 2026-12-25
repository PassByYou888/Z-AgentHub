# -*- coding: utf-8 -*-
"""Demo 01 — Search plugin catalog and subsystem status.

Prints the whole AI Search subsystem state straight from ``z_agenthub.json``:
config summary, local LLM / embedding probe, and all 11 built-in plugins grouped
by kind (web / api / magnet).

Usage::

    python demo/search/01_plugins_catalog.py
"""

from __future__ import annotations

import sys

from _common import ROOT, banner, local_search_engine, print_kv, step


def main() -> int:
    banner("Demo 01 · AI 搜索子系统状态与插件目录")
    engine = local_search_engine()
    status = engine.status(probe=True)
    cfg = status["config"]

    step("1. 子系统配置（z_agenthub.json → search 段）")
    print_kv([
        ("store_dir", Path_relative(cfg.get("store_dir"))),
        ("default_engines", ",".join(cfg.get("default_engines") or [])),
        ("disabled_plugins", ",".join(cfg.get("disabled_plugins") or []) or "(none)"),
        ("max_results_per_engine", cfg.get("max_results_per_engine")),
        ("fetch_top_n", cfg.get("fetch_top_n")),
        ("max_variants", cfg.get("max_variants")),
        ("baidu_cookie_configured", cfg.get("baidu_cookie_configured")),
        ("llm_model", cfg.get("llm_model") or "(not configured)"),
        ("embed_model", cfg.get("embed_model") or "(not configured)"),
    ])

    step("2. 本地 LLM 探活（OpenAI 兼容 /v1/models）")
    probe = status.get("llm_probe") or {}
    print_kv([
        ("configured", probe.get("configured")),
        ("base_url", probe.get("base_url")),
        ("model", probe.get("model")),
        ("ok", probe.get("ok")),
        ("model_listed", probe.get("model_listed")),
        ("error", probe.get("error", "")),
    ])

    step("3. 插件目录（按 kind 分组）")
    plugins = status["plugins"]
    for kind in ("web", "api", "magnet"):
        group = [p for p in plugins if p.get("kind") == kind]
        print(f"\n[{kind}] {len(group)} 个插件")
        for item in group:
            flags = []
            if item.get("enabled"):
                flags.append("enabled")
            if item.get("default"):
                flags.append("default")
            if not item.get("verified", True):
                flags.append("unverified")
            print(
                f"  - {item['name']:<14} {' '.join(flags):<26} {item.get('description') or item.get('title') or ''}"
            )
    print(f"\n插件总数：{status['plugin_count']}，启用：{status['enabled_plugin_count']}")
    print(f"会话累计：{status['stats']['sessions']}  反馈累计：{status['stats']['feedback']}")
    print("\n下一步：python demo/search/02_multi_engine_search.py 体验多引擎实时聚合搜索。")
    return 0


def Path_relative(path: str) -> str:
    from pathlib import Path

    try:
        return str(Path(str(path)).relative_to(ROOT))
    except Exception:
        return str(path)


if __name__ == "__main__":
    sys.exit(main())