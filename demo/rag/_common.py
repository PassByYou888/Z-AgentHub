# -*- coding: utf-8 -*-
"""Shared helpers for the Z-AgentHub RAG demo scripts (standard library only)."""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

DEMO_DIR = Path(__file__).resolve().parent
ROOT = DEMO_DIR.parents[1]
SRC = ROOT / "src"
SAMPLE_DOCS = DEMO_DIR / "sample_docs"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

DEFAULT_HUB_URL = os.environ.get("Z_AGENTHUB_HUB_URL", "").strip() or "http://127.0.0.1:19200"
DEFAULT_RELAY_URL = os.environ.get("Z_AGENTHUB_RELAY_URL", "").strip() or "http://127.0.0.1:19100"
DEFAULT_DEEPSEEK_MODEL = os.environ.get("Z_AGENTHUB_MODEL", "").strip() or "deepseek/deepseek-flash"


def banner(title: str) -> None:
    print("\n" + "=" * 72)
    print(title)
    print("=" * 72)


def step(label: str) -> None:
    print(f"\n--- {label} ---")


def local_token(role: str = "operator") -> str:
    """Read a literal token for the local hub from z_agenthub.json (if present)."""
    env_token = os.environ.get("Z_AGENTHUB_TOKEN", "").strip()
    if env_token:
        return env_token
    for candidate in (ROOT / "z_agenthub.json", ROOT / "z_agenthub.example.json"):
        if not candidate.exists():
            continue
        try:
            data = json.loads(candidate.read_text(encoding="utf-8"))
        except Exception:
            continue
        tokens = ((data.get("deployment") or {}).get("auth") or {}).get("tokens") or []
        for item in tokens:
            if not isinstance(item, dict):
                continue
            token = str(item.get("token") or "")
            if item.get("role") == role and token and not token.startswith("env:"):
                return token
    return ""


def http_json(
    method: str,
    url: str,
    payload: Optional[Dict[str, Any]] = None,
    *,
    token: str = "",
    timeout: float = 120.0,
) -> Tuple[int, Dict[str, Any]]:
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    if token:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", errors="replace")
            status = response.status
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        status = exc.code
    except urllib.error.URLError as exc:
        raise SystemExit(f"无法连接 {url}：{exc.reason}（请确认服务已启动）") from exc
    try:
        parsed = json.loads(raw) if raw else {}
    except Exception:
        parsed = {"raw": raw}
    if not isinstance(parsed, dict):
        parsed = {"data": parsed}
    return status, parsed


def local_rag_config(*, hash_only: bool = False):
    """Build a RagConfig for local demos from the repo config, with safe fallbacks."""
    from hub_rag import RagConfig

    raw: Dict[str, Any] = {}
    for candidate in (ROOT / "z_agenthub.json", ROOT / "z_agenthub.example.json"):
        if candidate.exists():
            try:
                data = json.loads(candidate.read_text(encoding="utf-8"))
                if isinstance(data.get("rag"), dict):
                    raw = dict(data["rag"])
                    break
            except Exception:
                continue
    env_url = os.environ.get("Z_AGENTHUB_RAG_EMBED_BACKEND_URL", "").strip()
    if env_url:
        raw["embed_backend_url"] = env_url
    if hash_only:
        raw["embed_mode"] = "hash"
    raw["enabled"] = True
    if not raw.get("embed_backend_url") and not hash_only:
        raw["embed_mode"] = "hash"
    raw["allow_outside_workspace"] = True  # demo may read repo sample docs from any cwd
    return RagConfig.from_dict(raw, base_dir=ROOT, workspace=ROOT, env={})


def print_kv(pairs: List[Tuple[str, Any]]) -> None:
    width = max((len(str(k)) for k, _ in pairs), default=0)
    for key, value in pairs:
        print(f"  {str(key).ljust(width)} : {value}")


def short(text: str, limit: int = 120) -> str:
    value = " ".join(str(text or "").split())
    return value if len(value) <= limit else value[: limit - 1] + "…"