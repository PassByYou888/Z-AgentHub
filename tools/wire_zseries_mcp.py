#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Wire the Z-series tool system into a Z-AgentHub configuration.

The Hub is the base (engine) of the Z-series tool layer. This tool merges the
standard Z-series MCP servers into ``sources.mcp_servers``:

    zsearch  ZSearch-Studio   multi-engine search + Z-series six-crawler bridge
    zwiki    zWiki-LF         knowledge lookup / ingest (own Wiki knowledge base)
    imlang   Z.ImLang         image-generation language, cards / posters / diagrams
    zsd      zSDCPP-LF        stable-diffusion.cpp image generation (CPU/Vulkan/CUDA)

Usage:
    python tools/wire_zseries_mcp.py --config z_agenthub.json            # print merged JSON
    python tools/wire_zseries_mcp.py --config z_agenthub.json --apply    # write it back
    python tools/wire_zseries_mcp.py --apply --disable-imlang            # keep a server out (enabled=false)

Directories default to the environment variables ZSEARCH_DIR / ZWIKI_DIR /
IMLANG_DIR / ZSDCPP_DIR, then to sibling checkouts next to this repository.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
HUB_ROOT = os.path.dirname(HERE)
SIBLING_ROOT = os.path.dirname(HUB_ROOT)
Z_IDS = ("zsearch", "zwiki", "imlang", "zsd")


def _find(root: str, *rel: str) -> str:
    for r in rel:
        p = os.path.join(root, r)
        if os.path.exists(p):
            return os.path.abspath(p)
    return ""


def _resolve_dir(explicit: str, env: str, sibling: str, marker: str, extra=()) -> str:
    cands = [explicit, os.environ.get(env, ""), os.path.join(SIBLING_ROOT, sibling)] + list(extra)
    for cand in cands:
        if cand and os.path.exists(os.path.join(cand, marker)):
            return os.path.abspath(cand)
    return ""


def _zsd_models_valid(root: str) -> bool:
    """True when <root>/<package>/zsd_model.json exists and its model file is present."""
    if not root or not os.path.isdir(root):
        return False
    try:
        names = os.listdir(root)
    except OSError:
        return False
    for name in names:
        manifest = os.path.join(root, name, "zsd_model.json")
        if not os.path.isfile(manifest):
            continue
        try:
            with open(manifest, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
        except Exception:
            continue
        rel = str(data.get("model") or "").replace("\\", "/")
        if not rel:
            continue
        for base in (root, os.path.join(root, name)):
            if os.path.isfile(os.path.join(base, rel)):
                return True
    return False


def build_servers(args) -> tuple[dict, list]:
    warnings = []
    py = os.path.abspath(args.python or sys.executable)
    servers = {}

    zsearch_dir = _resolve_dir(args.zsearch_dir, "ZSEARCH_DIR", "ZSearch-Studio",
                               os.path.join("core", "zsearch_mcp.py"))
    if zsearch_dir:
        servers["zsearch"] = {
            "id": "zsearch", "enabled": not args.disable_zsearch, "transport": "stdio",
            "command": py,
            "args": ["-X", "utf8", _find(zsearch_dir, os.path.join("core", "zsearch_mcp.py")), "--stdio"],
            "cwd": zsearch_dir, "env": {"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"},
            "risk": "read", "timeout_s": 180,
        }
    else:
        warnings.append("ZSearch-Studio not found; skipped zsearch")

    wiki_dir = _resolve_dir(args.wiki_dir, "ZWIKI_DIR", "zWiki-LF", "wiki_mcp.py")
    wiki_cfg = os.path.join(wiki_dir, "service.json") if wiki_dir else ""
    if wiki_dir:
        wargs = ["-X", "utf8", _find(wiki_dir, "wiki_mcp.py"), "--stdio"]
        if os.path.isfile(wiki_cfg):
            wargs += ["--config", wiki_cfg]
        servers["zwiki"] = {
            "id": "zwiki", "enabled": not args.disable_zwiki, "transport": "stdio",
            "command": py, "args": wargs,
            "cwd": wiki_dir, "env": {"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"},
            "risk": "write", "timeout_s": 90,
        }
    else:
        warnings.append("zWiki-LF not found; skipped zwiki")

    imlang_dir = _resolve_dir(args.imlang_dir, "IMLANG_DIR", "Z-ImLang", "demos",
                              extra=("G:/Z-ImLang",))
    imlang_exe = _find(imlang_dir, os.path.join("demos", "lazarus", "Binary", "imlang-mcp.exe"),
                       os.path.join("bin", "imlang-mcp.exe")) if imlang_dir else ""
    if imlang_dir and imlang_exe:
        out_ws = args.workspace or os.path.join(HUB_ROOT, ".z_agenthub", "imlang-out")
        servers["imlang"] = {
            "id": "imlang", "enabled": not args.disable_imlang, "transport": "stdio",
            "command": imlang_exe, "args": ["--stdio", "--workspace", out_ws],
            "cwd": os.path.dirname(imlang_exe), "risk": "write", "timeout_s": 180,
        }
    else:
        warnings.append("Z.ImLang imlang-mcp.exe not found; skipped imlang")

    zsd_dir = _resolve_dir(args.zsd_dir, "ZSDCPP_DIR", "zSDCPP-LF", os.path.join("deploy", "zsd_mcp.exe"))
    if zsd_dir:
        bridge = os.path.join(HERE, "zsd_mcp_bridge.py")
        zargs = ["-X", "utf8", bridge, "--zsd-dir", zsd_dir, "--backend", args.zsd_backend]
        models = args.zsd_models or os.environ.get("ZSDCPP_MODELS", "")
        if not models:
            for cand in ("T:/SD_Models/_zsd_packages",
                         _find(zsd_dir, os.path.join("deploy", "model_packages"), "models")):
                if cand and _zsd_models_valid(cand):
                    models = cand
                    break
        zsd_ok = bool(models) and _zsd_models_valid(models)
        if not zsd_ok:
            warnings.append("zSDCPP model package root not usable; zsd registered as enabled=false (set ZSDCPP_MODELS then re-run)")
        if models:
            zargs += ["--models-root", models]
        if args.workspace:
            zargs += ["--workspace", os.path.join(args.workspace, "zsd")]
        servers["zsd"] = {
            "id": "zsd", "enabled": (not args.disable_zsd) and zsd_ok, "transport": "stdio",
            "command": py, "args": zargs, "cwd": HUB_ROOT,
            "env": {"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"},
            "risk": "write", "timeout_s": 120,
        }
    else:
        warnings.append("zSDCPP-LF deploy/zsd_mcp.exe not found; skipped zsd")

    return servers, warnings


def merge_config(cfg: dict, servers: dict) -> dict:
    sources = cfg.get("sources")
    if not isinstance(sources, dict):
        sources = {}
    existing = sources.get("mcp_servers")
    existing = list(existing) if isinstance(existing, list) else []
    kept = [s for s in existing if not (isinstance(s, dict) and s.get("id") in Z_IDS)]
    sources["mcp_servers"] = kept + [servers[k] for k in Z_IDS if k in servers]
    cfg["sources"] = sources
    return cfg


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="wire_zseries_mcp", description="Wire Z-series MCP servers into Z-AgentHub")
    ap.add_argument("--config", default=os.path.join(HUB_ROOT, "z_agenthub.json"))
    ap.add_argument("--workspace", default="", help="directory for generated images (imlang / zsd)")
    ap.add_argument("--python", default="")
    ap.add_argument("--zsearch-dir", default="")
    ap.add_argument("--wiki-dir", default="")
    ap.add_argument("--imlang-dir", default="")
    ap.add_argument("--zsd-dir", default="")
    ap.add_argument("--zsd-models", default="")
    ap.add_argument("--zsd-backend", default="auto", choices=["auto", "cpu", "vulkan", "cuda"])
    ap.add_argument("--disable-zsearch", action="store_true")
    ap.add_argument("--disable-zwiki", action="store_true")
    ap.add_argument("--disable-imlang", action="store_true")
    ap.add_argument("--disable-zsd", action="store_true")
    ap.add_argument("--apply", action="store_true", help="write the merged config back to --config")
    ap.add_argument("--json", action="store_true", help="print merged config JSON")
    args = ap.parse_args(argv)

    cfg = {}
    if args.config and os.path.isfile(args.config):
        with open(args.config, "r", encoding="utf-8-sig") as f:
            cfg = json.load(f)
    servers, warnings = build_servers(args)
    merged = merge_config(cfg, servers)
    for w in warnings:
        sys.stderr.write("WARN: " + w + "\n")
    if args.apply:
        os.makedirs(os.path.dirname(os.path.abspath(args.config)), exist_ok=True)
        with open(args.config, "w", encoding="utf-8", newline="\n") as f:
            json.dump(merged, f, ensure_ascii=False, indent=2)
            f.write("\n")
    if args.json:
        print(json.dumps(merged, ensure_ascii=False, indent=2))
    else:
        mode = "applied to" if args.apply else "dry-run for"
        print(f"{mode} {args.config}")
        for sid in Z_IDS:
            s = servers.get(sid)
            if s:
                print(f"  {sid:8s} enabled={str(s.get('enabled')).lower():5s} transport={s.get('transport')} cmd={s.get('command')} args={s.get('args')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())