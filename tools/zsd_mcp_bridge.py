#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""stdio MCP bridge for zSDCPP-LF (stable-diffusion.cpp).

Z-AgentHub spawns this script as a stdio MCP server. It starts zSDCPP's
LingoFuse backend service (`zsd_lf_service.exe`) on a private IPC endpoint and
then proxies the MCP protocol to `zsd_mcp.exe --stdio`.

    python tools/zsd_mcp_bridge.py --zsd-dir <ZSDCPP-LF> [--backend auto|cpu|vulkan|cuda] [--models-root <dir>]
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
import uuid


def _pick_service(zsd_dir: str, backend: str) -> str:
    deploy = os.path.join(zsd_dir, "deploy")
    if backend in ("auto", ""):
        cands = [os.path.join(deploy, "gpu", "zsd_lf_service.exe"),
                 os.path.join(deploy, "cuda", "zsd_lf_service.exe"),
                 os.path.join(deploy, "vulkan", "zsd_lf_service.exe"),
                 os.path.join(deploy, "cpu", "zsd_lf_service.exe")]
    else:
        cands = [os.path.join(deploy, backend, "zsd_lf_service.exe")] + (
            [os.path.join(deploy, "gpu", "zsd_lf_service.exe")] if backend == "vulkan" else []
        )
    for c in cands:
        if os.path.isfile(c):
            return c
    return ""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="zsd-mcp-bridge")
    ap.add_argument("--zsd-dir", default=os.environ.get("ZSDCPP_DIR", ""))
    ap.add_argument("--backend", default=os.environ.get("ZSDCPP_BACKEND", "auto"))
    ap.add_argument("--models-root", default=os.environ.get("ZSDCPP_MODELS", ""))
    ap.add_argument("--workspace", default=os.environ.get("ZSDCPP_WORKSPACE", ""))
    args, passthru = ap.parse_known_args(argv)
    zsd_dir = os.path.abspath(args.zsd_dir) if args.zsd_dir else ""
    if not zsd_dir or not os.path.isdir(zsd_dir):
        sys.stderr.write("zsd_mcp_bridge: --zsd-dir is required\n")
        return 2
    deploy = os.path.join(zsd_dir, "deploy")
    gw = os.path.join(deploy, "zsd_mcp.exe")
    svc = _pick_service(zsd_dir, args.backend)
    if not os.path.isfile(gw):
        sys.stderr.write("zsd_mcp_bridge: zsd_mcp.exe not found\n")
        return 2
    if not os.path.isfile(svc):
        sys.stderr.write("zsd_mcp_bridge: zsd_lf_service.exe not found\n")
        return 2
    models = args.models_root or os.path.join(deploy, "model_packages")
    out_dir = args.workspace or os.path.join(zsd_dir, ".z_agenthub_output")
    os.makedirs(out_dir, exist_ok=True)
    endpoint = "ipc:zsd_mcp_" + uuid.uuid4().hex[:12]
    app = "ZSD"
    flags = 0
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    svc_proc = subprocess.Popen(
        [svc, "--backend", "cpu" if args.backend == "cpu" else "auto",
         "--endpoint", endpoint, "--app", app, "--models", models, "--output-dir", out_dir],
        cwd=deploy, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, creationflags=flags,
    )
    gw_cmd = [gw, "--endpoint", endpoint, "--app", app,
              "--models-root", models, "--base-dir", zsd_dir,
              "--python", sys.executable, "--stdio"] + list(passthru)
    try:
        gw_proc = subprocess.Popen(gw_cmd, cwd=deploy, creationflags=flags)
        while True:
            rc = gw_proc.poll()
            if rc is not None:
                break
            if svc_proc.poll() is not None:
                # backend service died during startup: stop gateway instead of hanging
                try:
                    gw_proc.terminate()
                except Exception:
                    pass
                sys.stderr.write(
                    "zsd_mcp_bridge: zsd_lf_service exited with code %s; check --models-root\n"
                    % svc_proc.returncode
                )
                return int(svc_proc.returncode or 1)
            time.sleep(0.2)
    except KeyboardInterrupt:
        rc = 0
    finally:
        try:
            svc_proc.terminate()
            svc_proc.wait(timeout=5)
        except Exception:
            try:
                svc_proc.kill()
            except Exception:
                pass
    return rc


if __name__ == "__main__":
    raise SystemExit(main())