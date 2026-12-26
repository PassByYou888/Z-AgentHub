#!/usr/bin/env python3
"""Z-AgentHub 安装初始化、模型配置向导与系统诊断工具。

本模块只依赖标准库（provider 预设解析优先复用 src/providers.py），可以在
一体化安装包内置的 Embedded Python 中直接运行。

子命令：
  init-install   生成首次安装所需的 Hub 配置与 zWiki-LF 配置（含随机令牌）
  configure      非交互 / 交互式配置模型、Embedding 与 Wiki 联动
  doctor         系统自检：配置、目录、RAG、模型端点、Wiki 服务与转换器
  models         查询 OpenAI 兼容端点的模型列表
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import secrets
import socket
import sys
import tempfile
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

DEFAULT_HUB_PORT = 19200
DEFAULT_WIKI_PORT = 8790
DEFAULT_HOST = "127.0.0.1"
DEFAULT_WIKI_BASE = "http://127.0.0.1:8790"
DEFAULT_EMBED_MODEL = "text-embedding-nomic-embed-text-v1.5"


# --------------------------------------------------------------------- helpers
def _load_json(path: Path, *, missing_ok: bool = False) -> Dict[str, Any]:
    if not path.exists():
        if missing_ok:
            return {}
        raise FileNotFoundError(f"文件不存在：{path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON 解析失败（{path.name}）：{exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"JSON 顶层必须是对象：{path}")
    return data


def _write_json(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _new_token(prefix: str) -> str:
    return f"{prefix}-{secrets.token_hex(16)}"


def _mask_secret(value: str) -> str:
    text = str(value or "").strip()
    if not text:
        return "（未设置）"
    if text.startswith("env:"):
        return text
    if len(text) <= 8:
        return "*" * len(text)
    return text[:4] + "…" + text[-4:]


def _is_local_url(url: str) -> bool:
    low = str(url or "").lower()
    return any(host in low for host in ("127.0.0.1", "localhost", "0.0.0.0", "[::1]"))


def _models_url(base_url: str) -> str:
    text = str(base_url or "").strip().rstrip("/")
    if not text:
        return ""
    if text.lower().endswith("/v1"):
        return text + "/models"
    return text + "/v1/models"


def _http_json(
    method: str,
    url: str,
    *,
    api_key: str = "",
    payload: Optional[Dict[str, Any]] = None,
    timeout: float = 4.0,
) -> Tuple[bool, int, Any, str]:
    """Minimal JSON HTTP helper that never routes localhost through system proxies."""
    headers = {"Accept": "application/json"}
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
    try:
        if _is_local_url(url):
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            response_ctx = opener.open(request, timeout=timeout)
        else:
            response_ctx = urllib.request.urlopen(request, timeout=timeout)
        with response_ctx as response:
            raw = response.read().decode("utf-8", errors="replace")
            status = getattr(response, "status", 200)
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", errors="replace")[:400]
        except Exception:  # noqa: BLE001
            body = ""
        return False, int(exc.code), None, body or str(exc.reason)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        return False, 0, None, str(reason)
    if not raw.strip():
        return True, status, {}, ""
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return False, status, None, "响应不是合法 JSON"
    return True, status, parsed, ""


def _port_in_use(host: str, port: int) -> bool:
    target = "127.0.0.1" if host in ("", "0.0.0.0", "::") else host
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.4)
        return sock.connect_ex((target, int(port))) == 0


def _resolve_provider_spec(name: str) -> Tuple[str, Dict[str, Any]]:
    """Return normalized provider name plus base_url/key/model defaults."""
    try:
        import providers as providers_mod  # type: ignore

        normalized = providers_mod.normalize_provider_name(name)
        spec = providers_mod.PROVIDER_SPECS[normalized]
        return normalized, {
            "label": spec.label,
            "base_url": spec.base_url,
            "default_api_key": spec.default_api_key,
            "default_model": spec.default_model,
            "requires_key": bool(getattr(spec, "requires_key", False)),
            "base_url_envs": tuple(getattr(spec, "base_url_envs", ())),
            "api_key_envs": tuple(getattr(spec, "api_key_envs", ())),
            "model_envs": tuple(getattr(spec, "model_envs", ())),
        }
    except Exception:  # noqa: BLE001
        fallback = {
            "local": {
                "label": "本地 OpenAI 兼容模型（LM Studio / Ollama / vLLM 等）",
                "base_url": "http://127.0.0.1:1234/v1",
                "default_api_key": "lm-studio",
                "default_model": "",
                "requires_key": False,
            },
            "deepseek": {
                "label": "DeepSeek 官方 OpenAI 兼容 API",
                "base_url": "https://api.deepseek.com/v1",
                "default_api_key": "",
                "default_model": "deepseek-chat",
                "requires_key": True,
            },
            "openai": {
                "label": "OpenAI 官方 API",
                "base_url": "https://api.openai.com/v1",
                "default_api_key": "",
                "default_model": "gpt-4o-mini",
                "requires_key": True,
            },
            "custom": {
                "label": "自定义 OpenAI 兼容端点",
                "base_url": "",
                "default_api_key": "",
                "default_model": "",
                "requires_key": False,
            },
        }
        normal = (name or "local").strip().lower()
        aliases = {"lmstudio": "local", "lm-studio": "local", "ollama": "local", "vllm": "local",
                   "openai-compatible": "custom", "openai_compatible": "custom", "ds": "deepseek"}
        normal = aliases.get(normal, normal)
        return normal, fallback.get(normal, fallback["custom"])


def _first_env(names: Tuple[str, ...]) -> str:
    for name in names:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return ""


def _resolve_provider_connection(agent: Dict[str, Any]) -> Dict[str, Any]:
    raw_name = str(agent.get("provider") or "local")
    name, spec = _resolve_provider_spec(raw_name)
    base_url = str(agent.get("backend_url") or "").strip() or _first_env(spec.get("base_url_envs", ())) or str(spec.get("base_url") or "")
    api_key = str(agent.get("api_key") or "").strip()
    if api_key.startswith("env:"):
        api_key = os.environ.get(api_key[4:].strip(), "").strip()
    if not api_key:
        api_key = _first_env(spec.get("api_key_envs", ())) or str(spec.get("default_api_key") or "")
    model = str(agent.get("model") or "").strip() or _first_env(spec.get("model_envs", ())) or str(spec.get("default_model") or "")
    return {"name": name, "label": spec.get("label", name), "base_url": base_url.rstrip("/"),
            "api_key": api_key, "model": model, "spec": spec}


def list_models(base_url: str, api_key: str = "", timeout: float = 4.0) -> Tuple[bool, List[str], str]:
    url = _models_url(base_url)
    if not url:
        return False, [], "缺少后端地址"
    ok, status, data, err = _http_json("GET", url, api_key=api_key, timeout=timeout)
    if not ok:
        detail = f"HTTP {status}" if status else "连接失败"
        if err:
            detail += f"：{err[:160]}"
        return False, [], detail
    items = data.get("data") if isinstance(data, dict) else None
    models: List[str] = []
    if isinstance(items, list):
        for item in items:
            if isinstance(item, dict) and item.get("id"):
                models.append(str(item["id"]))
    return True, models, ""


# ------------------------------------------------------------------ init-install
def init_install(
    app_root: Path,
    data_root: Path,
    *,
    hub_template: Optional[Path] = None,
    wiki_template: Optional[Path] = None,
    version: str = "1.1.3",
) -> Dict[str, Any]:
    """Create first-run Hub + Wiki configs under app_root and data dirs under data_root."""
    app_root = app_root.expanduser().resolve()
    data_root = data_root.expanduser().resolve()
    hub_template = (hub_template or (app_root / "z_agenthub.example.json")).resolve()
    wiki_template = (wiki_template or (app_root / "wiki" / "app" / "config" / "service.json")).resolve()

    hub_path = app_root / "z_agenthub.json"
    wiki_config_path = app_root / "config" / "wiki-service.json"

    workspace_dir = data_root / "data" / "workspace"
    rag_dir = data_root / "data" / "rag"
    wiki_data_dir = data_root / "data" / "wiki"
    logs_dir = data_root / "logs"
    for directory in (workspace_dir, rag_dir, wiki_data_dir, logs_dir / "hub", logs_dir / "wiki", data_root / "run", data_root / "config"):
        directory.mkdir(parents=True, exist_ok=True)

    existing_hub = _load_json(hub_path, missing_ok=True) if hub_path.exists() else {}
    existing_wiki = _load_json(wiki_config_path, missing_ok=True) if wiki_config_path.exists() else {}
    created = not bool(existing_hub)

    if existing_hub:
        hub_data = existing_hub
    else:
        hub_data = _load_json(hub_template)

    # -- deployment tokens: reuse existing when upgrading, otherwise generate
    tokens: Dict[str, str] = {}
    auth = hub_data.get("deployment", {}).get("auth", {}) if isinstance(hub_data.get("deployment"), dict) else {}
    for item in auth.get("tokens", []) if isinstance(auth.get("tokens"), list) else []:
        if isinstance(item, dict) and item.get("role") and item.get("token"):
            tokens[str(item["role"])] = str(item["token"])
    if not tokens or created:
        tokens = {
            "admin": _new_token("zah-admin"),
            "operator": _new_token("zah-op"),
            "viewer": _new_token("zah-view"),
        }

    wiki_tokens: Dict[str, str] = {}
    for key, prefix in (("submit_token", "zwk-submit"), ("admin_token", "zwk-admin")):
        value = str(existing_wiki.get(key) or "").strip()
        wiki_tokens[key] = value or _new_token(prefix)

    # -- Hub config
    hub_data.setdefault("version", 1)
    hub_data["workspace"] = str(workspace_dir)
    hub_data["install_version"] = str(version)

    agent = hub_data.get("agent") if isinstance(hub_data.get("agent"), dict) else {}
    agent.setdefault("provider", "local")
    agent.setdefault("model", "")
    agent.setdefault("profile", "general")
    agent.setdefault("permission_mode", "standard")
    hub_data["agent"] = agent

    deployment = hub_data.get("deployment") if isinstance(hub_data.get("deployment"), dict) else {}
    deployment["host"] = DEFAULT_HOST
    deployment["port"] = int(deployment.get("port") or DEFAULT_HUB_PORT)
    deployment["auth"] = {
        "enabled": True,
        "tokens": [
            {"token": tokens["admin"], "user": "admin", "role": "admin", "tenant": "default"},
            {"token": tokens["operator"], "user": "operator", "role": "operator", "tenant": "default"},
            {"token": tokens["viewer"], "user": "viewer", "role": "viewer", "tenant": "default"},
        ],
        "tenants": {},
    }
    hub_data["deployment"] = deployment

    rag = hub_data.get("rag") if isinstance(hub_data.get("rag"), dict) else {}
    rag["enabled"] = True
    rag["store_dir"] = str(rag_dir)
    rag.setdefault("embed_backend_url", "")
    rag.setdefault("embed_model", DEFAULT_EMBED_MODEL)
    rag.setdefault("embed_mode", "auto")
    rag.setdefault("embed_timeout_s", 120)
    rag.setdefault("embed_batch_size", 16)
    rag.setdefault("chunk_size", 800)
    rag.setdefault("chunk_overlap", 120)
    rag.setdefault("top_k", 5)
    rag.setdefault("alpha", 0.65)
    rag.setdefault("hybrid", True)
    rag.setdefault("max_context_chars", 6000)
    rag["allow_outside_workspace"] = True
    rag["use_markitdown"] = True
    weaver = rag.get("weaver") if isinstance(rag.get("weaver"), dict) else {}
    weaver.setdefault("upload_max_bytes", 16 * 1024 * 1024)
    weaver["wiki_enabled"] = True
    weaver["wiki_base_url"] = str(weaver.get("wiki_base_url") or DEFAULT_WIKI_BASE).rstrip("/")
    # Always keep Hub's wiki token in sync with the installed Wiki service.
    weaver["wiki_token"] = wiki_tokens["submit_token"]
    weaver.setdefault("wiki_timeout_s", 10)
    weaver.setdefault("wiki_category", "z-agenthub")
    rag["weaver"] = weaver
    hub_data["rag"] = rag

    # 推理运行时后端默认段（auto / cpu / cuda / vllm）：升级安装时保留已有选择，只补缺省键
    runtime = hub_data.get("runtime") if isinstance(hub_data.get("runtime"), dict) else {}
    try:
        from hub_runtime_backends import default_runtime_settings  # type: ignore
        runtime_defaults = default_runtime_settings()
    except Exception:  # noqa: BLE001
        runtime_defaults = {"backend": "auto", "cpu_binary": "", "cuda_binary": "", "vulkan_binary": "", "apply_agent": True, "vllm": {}}
    for key, value in runtime_defaults.items():
        if key == "vllm":
            continue
        runtime.setdefault(key, value)
    vllm_raw = runtime.get("vllm") if isinstance(runtime.get("vllm"), dict) else {}
    for key, value in (runtime_defaults.get("vllm") or {}).items():
        if isinstance(value, (list, dict)) and key in vllm_raw and isinstance(vllm_raw.get(key), type(value)):
            continue
        vllm_raw.setdefault(key, value)
    runtime["vllm"] = vllm_raw
    hub_data["runtime"] = runtime

    # -- zWiki-LF config
    if existing_wiki:
        wiki_data = existing_wiki
    else:
        wiki_data = _load_json(wiki_template)
    wiki_data["host"] = DEFAULT_HOST
    wiki_data["port"] = int(wiki_data.get("port") or DEFAULT_WIKI_PORT)
    wiki_data["data_dir"] = str(wiki_data_dir)
    wiki_data["log_dir"] = str(logs_dir / "wiki")
    wiki_data["submit_token"] = wiki_tokens["submit_token"]
    wiki_data["admin_token"] = wiki_tokens["admin_token"]
    wiki_data["allow_direct_put"] = True
    wiki_data["demo_on_start"] = ""
    hub_base = f"http://{DEFAULT_HOST}:{int(deployment['port'])}"
    wiki_data["agenthub"] = {
        **(wiki_data.get("agenthub") if isinstance(wiki_data.get("agenthub"), dict) else {}),
        "base_url": hub_base,
        "token": tokens["operator"],
        "timeout_s": 8,
    }
    rag_cfg = wiki_data.get("rag") if isinstance(wiki_data.get("rag"), dict) else {}
    rag_cfg.update({
        "base_url": hub_base,
        "token": tokens["operator"],
        "timeout_s": 8,
        "auto_push": False,
        "wiki_url": str(weaver["wiki_base_url"]),
        "category": str(weaver["wiki_category"]),
    })
    wiki_data["rag"] = rag_cfg

    _write_json(hub_path, hub_data)
    _write_json(wiki_config_path, wiki_data)

    summary = {
        "ok": True,
        "app_root": str(app_root),
        "data_root": str(data_root),
        "hub_config": str(hub_path),
        "wiki_config": str(wiki_config_path),
        "workspace": str(workspace_dir),
        "rag_store": str(rag_dir),
        "wiki_data": str(wiki_data_dir),
        "created": bool(created or not existing_wiki),
        "version": str(version),
    }
    return summary


# -------------------------------------------------------------------- configure
def configure_config(
    config_path: Path,
    *,
    provider: Optional[str] = None,
    backend_url: Optional[str] = None,
    api_key: Optional[str] = None,
    model: Optional[str] = None,
    embed_backend_url: Optional[str] = None,
    embed_model: Optional[str] = None,
    no_embed: bool = False,
    wiki_base_url: Optional[str] = None,
    wiki_token: Optional[str] = None,
    wiki_enabled: Optional[bool] = None,
    runtime_backend: Optional[str] = None,
    cpu_binary: Optional[str] = None,
    cuda_binary: Optional[str] = None,
    vulkan_binary: Optional[str] = None,
    vllm_model: Optional[str] = None,
    vllm_python: Optional[str] = None,
    vllm_binary: Optional[str] = None,
    vllm_port: Optional[int] = None,
    vllm_served_model_name: Optional[str] = None,
    vllm_dtype: Optional[str] = None,
    vllm_tensor_parallel_size: Optional[int] = None,
    vllm_pipeline_parallel_size: Optional[int] = None,
    vllm_gpu_memory_utilization: Optional[float] = None,
    vllm_max_model_len: Optional[int] = None,
    vllm_max_num_seqs: Optional[int] = None,
    vllm_trust_remote_code: Optional[bool] = None,
    vllm_enforce_eager: Optional[bool] = None,
    vllm_api_key: Optional[str] = None,
    vllm_extra_args: Optional[List[str]] = None,
) -> Dict[str, Any]:
    config_path = config_path.expanduser().resolve()
    data = _load_json(config_path)

    agent = data.get("agent") if isinstance(data.get("agent"), dict) else {}
    if provider is not None and str(provider).strip():
        normalized, _spec = _resolve_provider_spec(provider)
        agent["provider"] = normalized
    if backend_url is not None:
        value = str(backend_url).strip().rstrip("/")
        if value:
            agent["backend_url"] = value
        else:
            agent.pop("backend_url", None)
    if api_key is not None:
        value = str(api_key).strip()
        if value:
            agent["api_key"] = value
        else:
            agent.pop("api_key", None)
    if model is not None:
        agent["model"] = str(model).strip()
    data["agent"] = agent

    # ---- 推理运行时后端（auto / cpu / cuda / vllm）
    vllm_updates: Dict[str, Any] = {}
    for key, value in (
        ("model", vllm_model),
        ("python", vllm_python),
        ("binary", vllm_binary),
        ("served_model_name", vllm_served_model_name),
        ("dtype", vllm_dtype),
        ("tensor_parallel_size", vllm_tensor_parallel_size),
        ("pipeline_parallel_size", vllm_pipeline_parallel_size),
        ("gpu_memory_utilization", vllm_gpu_memory_utilization),
        ("max_model_len", vllm_max_model_len),
        ("max_num_seqs", vllm_max_num_seqs),
        ("trust_remote_code", vllm_trust_remote_code),
        ("enforce_eager", vllm_enforce_eager),
        ("api_key", vllm_api_key),
        ("extra_args", vllm_extra_args),
        ("port", vllm_port),
    ):
        if value is not None:
            vllm_updates[key] = value
    if runtime_backend is not None and str(runtime_backend).strip():
        try:
            from hub_runtime_backends import apply_backend_selection  # type: ignore
            apply_backend_selection(
                data,
                str(runtime_backend).strip(),
                vllm_updates=vllm_updates or None,
                base_dir=str(config_path.parent),
            )
        except ValueError as exc:
            raise ValueError(str(exc)) from exc
    elif vllm_updates:
        runtime = data.get("runtime") if isinstance(data.get("runtime"), dict) else {}
        vllm_raw = runtime.get("vllm") if isinstance(runtime.get("vllm"), dict) else {}
        vllm_raw.update(vllm_updates)
        runtime["vllm"] = vllm_raw
        data["runtime"] = runtime
    runtime_raw = data.get("runtime") if isinstance(data.get("runtime"), dict) else None
    if runtime_raw is not None:
        if cpu_binary is not None:
            runtime_raw["cpu_binary"] = str(cpu_binary).strip()
        if cuda_binary is not None:
            runtime_raw["cuda_binary"] = str(cuda_binary).strip()
        if vulkan_binary is not None:
            runtime_raw["vulkan_binary"] = str(vulkan_binary).strip()
        data["runtime"] = runtime_raw

    rag = data.get("rag") if isinstance(data.get("rag"), dict) else {}
    if no_embed:
        rag["embed_backend_url"] = ""
        rag["enabled"] = True
    else:
        if embed_backend_url is not None:
            rag["embed_backend_url"] = str(embed_backend_url).strip().rstrip("/")
            if rag["embed_backend_url"]:
                rag["enabled"] = True
        if embed_model is not None and str(embed_model).strip():
            rag["embed_model"] = str(embed_model).strip()
    weaver = rag.get("weaver") if isinstance(rag.get("weaver"), dict) else {}
    if wiki_enabled is not None:
        weaver["wiki_enabled"] = bool(wiki_enabled)
    if wiki_base_url is not None:
        weaver["wiki_base_url"] = str(wiki_base_url).strip().rstrip("/")
    if wiki_token is not None:
        value = str(wiki_token).strip()
        if value:
            weaver["wiki_token"] = value
        else:
            weaver.pop("wiki_token", None)
    rag["weaver"] = weaver
    data["rag"] = rag

    _write_json(config_path, data)
    return data


def _prompt(text: str, default: str = "") -> str:
    suffix = f"（默认：{default}）" if default else ""
    try:
        value = input(f"{text}{suffix}：").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise SystemExit(130)
    return value or default


def _prompt_yes(text: str, default: bool = True) -> bool:
    mark = "Y/n" if default else "y/N"
    try:
        value = input(f"{text} [{mark}]：").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        raise SystemExit(130)
    if not value:
        return default
    return value in ("y", "yes", "是", "1")


def _interactive_configure(config_path: Path) -> None:
    config_path = config_path.expanduser().resolve()
    data = _load_json(config_path)
    agent = data.get("agent") if isinstance(data.get("agent"), dict) else {}
    rag = data.get("rag") if isinstance(data.get("rag"), dict) else {}
    weaver = rag.get("weaver") if isinstance(rag.get("weaver"), dict) else {}
    conn = _resolve_provider_connection(agent)

    print("=" * 64)
    print("Z-AgentHub 模型与系统配置向导")
    print("=" * 64)
    print(f"配置文件：{config_path}")
    print(f"当前模型：{conn['name']} / {conn['model'] or '（未选择）'} @ {conn['base_url'] or '（未设置）'}")
    print(f"当前 Wiki：{'启用' if weaver.get('wiki_enabled') else '停用'} {weaver.get('wiki_base_url') or ''}")
    print()

    providers = [
        ("local", "本地 OpenAI 兼容模型（LM Studio / Ollama / vLLM / llama.cpp）"),
        ("deepseek", "DeepSeek 官方 API（文本模型，需 API Key）"),
        ("openai", "OpenAI 官方 API（需 API Key）"),
        ("custom", "自定义 OpenAI 兼容端点（例如公司网关 / 其他云厂商）"),
        ("skip", "不改动模型配置"),
    ]
    print("请选择模型后端：")
    for idx, (_, label) in enumerate(providers, start=1):
        print(f"  {idx}. {label}")
    current_idx = next((i for i, (key, _) in enumerate(providers, start=1) if key == conn["name"]), 1)
    choice = _prompt("输入序号", str(current_idx))
    try:
        selected = providers[int(choice) - 1][0]
    except Exception:  # noqa: BLE001
        selected = "skip"

    if selected != "skip":
        name, spec = _resolve_provider_spec(selected)
        default_url = conn["base_url"] if name == conn["name"] and conn["base_url"] else str(spec.get("base_url") or "")
        if name == "local" and not default_url:
            default_url = "http://127.0.0.1:1234/v1"
        base_url = _prompt("模型服务地址（OpenAI 兼容 base URL）", default_url).rstrip("/")
        key_default = conn["api_key"] if name == conn["name"] else str(spec.get("default_api_key") or "")
        key_hint = _mask_secret(key_default)
        if name in ("deepseek", "openai") or not _is_local_url(base_url):
            if key_default:
                raw_key = getpass.getpass(f"API Key（留空沿用当前：{key_hint}）：").strip()
                api_key = raw_key or key_default
            else:
                api_key = getpass.getpass("API Key（输入不回显）：").strip()
        else:
            raw_key = _prompt(f"API Key（本地服务通常可留空，当前：{key_hint}）", "")
            api_key = raw_key or key_default

        print("正在查询可用模型…")
        ok, models, err = list_models(base_url, api_key, timeout=5.0)
        model_default = conn["model"] if name == conn["name"] else str(spec.get("default_model") or "")
        if ok and models:
            print(f"发现 {len(models)} 个模型：")
            for idx, model_id in enumerate(models[:40], start=1):
                print(f"  {idx}. {model_id}")
            if len(models) > 40:
                print(f"  … 其余 {len(models) - 40} 个未显示，可直接输入模型名")
            pick = _prompt("输入序号或直接填写模型名", "")
            model_value = model_default
            if pick:
                if pick.isdigit() and 1 <= int(pick) <= len(models):
                    model_value = models[int(pick) - 1]
                else:
                    model_value = pick
            if not model_value:
                model_value = _prompt("模型名称", "")
        else:
            print(f"[提醒] 无法获取模型列表：{err}")
            print("       可以稍后再配；也可以先手动填写模型名。")
            model_value = _prompt("模型名称（可留空）", model_default)

        configure_config(
            config_path,
            provider=name,
            backend_url=base_url,
            api_key=api_key,
            model=model_value,
        )

        # Embedding
        print()
        embed_current = str(rag.get("embed_backend_url") or "")
        embed_model_current = str(rag.get("embed_model") or DEFAULT_EMBED_MODEL)
        default_use_embed = _is_local_url(base_url) or bool(embed_current)
        if _prompt_yes("是否使用该端点做文档 Embedding（语义检索）？不使用则采用内置离线检索", default_use_embed):
            embed_url = base_url
            embed_model = _prompt("Embedding 模型名（须为该端点已加载模型）", embed_model_current)
            configure_config(config_path, embed_backend_url=embed_url, embed_model=embed_model)
        else:
            if _prompt_yes("是否清空现有 Embedding 配置并改用内置离线检索？", False):
                configure_config(config_path, no_embed=True)
    else:
        print("模型配置保持不变。")

    # 推理运行时后端
    print()
    print("推理运行时后端（后台运行模型的引擎）：")
    try:
        from hub_runtime_backends import detect_backends  # type: ignore

        rt_report = detect_backends(data, probe=True, base_dir=str(config_path.parent))
    except Exception as exc:  # noqa: BLE001
        rt_report = None
        print(f"[提醒] 运行时探测失败：{exc}")
    if rt_report:
        by_id = {b.get("id"): b for b in (rt_report.get("backends") or [])}
        rt_options = [
            ("auto", "自动选择（按 CUDA → Vulkan → vLLM → CPU 探测）"),
            ("cpu", "CPU · llama.cpp（cpu-only 预设，无需显卡）"),
            ("cuda", "CUDA · llama.cpp（balanced 预设，NVIDIA 显卡）"),
            ("vulkan", "Vulkan · llama.cpp（balanced 预设，各家显卡 / 核显）"),
            ("vllm", "vLLM（OpenAI 兼容服务，可多卡并行）"),
            ("skip", "不改动运行时选择"),
        ]
        for idx, (bid, label) in enumerate(rt_options, start=1):
            extra = ""
            if bid != "skip" and bid in by_id:
                b = by_id[bid]
                mark = "可用" if b.get("available") else "不可用"
                extra = f"  [{mark}] {b.get('detail') or ''}".rstrip()
            print(f"  {idx}. {label}{extra}")
        current_backend = str((data.get("runtime") or {}).get("backend") or rt_report.get("selected") or "auto")
        current_idx = next((i for i, (bid, _) in enumerate(rt_options, start=1) if bid == current_backend), 1)
        pick = _prompt("输入序号", str(current_idx))
        try:
            chosen = rt_options[int(pick) - 1][0]
        except Exception:  # noqa: BLE001
            chosen = "skip"
        if chosen != "skip":
            rt_kwargs: Dict[str, Any] = {"runtime_backend": chosen}
            rt_cfg = data.get("runtime") if isinstance(data.get("runtime"), dict) else {}
            vllm_cfg = rt_cfg.get("vllm") if isinstance(rt_cfg.get("vllm"), dict) else {}
            if chosen == "vllm":
                rt_kwargs["vllm_model"] = _prompt(
                    "vLLM 模型（Hugging Face 模型 id 或本地路径）", str(vllm_cfg.get("model") or "")
                )
                rt_kwargs["vllm_python"] = _prompt(
                    "已安装 vLLM 的 Python 路径（留空自动探测）", str(vllm_cfg.get("python") or "")
                )
                port_text = _prompt("vLLM 端口", str(vllm_cfg.get("port") or 19210))
                try:
                    rt_kwargs["vllm_port"] = int(port_text)
                except ValueError:
                    pass
                tp_text = _prompt("张量并行卡数（单卡填 1）", str(vllm_cfg.get("tensor_parallel_size") or 1))
                try:
                    rt_kwargs["vllm_tensor_parallel_size"] = max(1, int(tp_text))
                except ValueError:
                    pass
            if chosen in ("cpu", "cuda", "vulkan"):
                current_bin = str(rt_cfg.get(f"{chosen}_binary") or "")
                label = {"cpu": "CPU 版 llama-server 路径", "cuda": "CUDA 版 llama-server 路径", "vulkan": "Vulkan 版 llama-server 路径"}[chosen]
                rt_kwargs[f"{chosen}_binary"] = _prompt(label + "（留空自动探测内置运行时）", current_bin)
            configure_config(config_path, **rt_kwargs)
            data = _load_json(config_path)
            print(f"已保存推理运行时后端：{chosen}")
        else:
            print("运行时后端保持当前选择。")

    # Wiki
    print()
    print("zWiki-LF Wiki 联动：")
    wiki_was = bool(weaver.get("wiki_enabled", True))
    if _prompt_yes("是否启用与本地 zWiki-LF Wiki 的同步/检索/提交流？", wiki_was):
        wiki_url = _prompt("Wiki 服务地址", str(weaver.get("wiki_base_url") or DEFAULT_WIKI_BASE)).rstrip("/")
        configure_config(config_path, wiki_enabled=True, wiki_base_url=wiki_url)
    else:
        configure_config(config_path, wiki_enabled=False)

    print()
    print("配置已保存：", config_path)
    print()

    report = build_doctor_report(config_path)
    print(format_doctor_report(report))


# ----------------------------------------------------------------------- doctor
def _add_check(checks: List[Dict[str, str]], check_id: str, title: str, status: str, detail: str) -> None:
    checks.append({"id": check_id, "title": title, "status": status, "detail": detail})


def build_doctor_report(config_path: Path, *, skip_probe: bool = False) -> Dict[str, Any]:
    config_path = config_path.expanduser().resolve()
    checks: List[Dict[str, str]] = []

    py_ver = sys.version_info
    py_text = f"{py_ver.major}.{py_ver.minor}.{py_ver.micro}"
    _add_check(checks, "python", "Python 运行时", "ok" if py_ver >= (3, 10) else "fail", py_text)

    if not config_path.exists():
        _add_check(checks, "config", "配置文件", "fail", f"未找到：{config_path}")
        return {"ok": False, "config": str(config_path), "checks": checks, "summary": _summarize(checks)}

    try:
        from hub_config import HubConfig  # type: ignore

        hub_cfg = HubConfig.load(config_path)
    except Exception as exc:  # noqa: BLE001
        _add_check(checks, "config", "配置文件", "fail", str(exc))
        return {"ok": False, "config": str(config_path), "checks": checks, "summary": _summarize(checks)}
    _add_check(checks, "config", "配置文件", "ok", str(config_path.name))

    # workspace writable
    try:
        hub_cfg.workspace.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".write_test_", dir=str(hub_cfg.workspace))
        os.close(fd)
        os.unlink(tmp_name)
        _add_check(checks, "workspace", "工作目录可写", "ok", str(hub_cfg.workspace))
    except Exception as exc:  # noqa: BLE001
        _add_check(checks, "workspace", "工作目录可写", "fail", f"{hub_cfg.workspace}：{exc}")

    # deployment port / running state
    host = str(getattr(hub_cfg, "deployment_host", DEFAULT_HOST) or DEFAULT_HOST)
    port = int(getattr(hub_cfg, "deployment_port", DEFAULT_HUB_PORT) or DEFAULT_HUB_PORT)
    probe_host = "127.0.0.1" if host in ("", "0.0.0.0", "::") else host
    if _port_in_use(probe_host, port):
        ok, status, payload, _err = _http_json("GET", f"http://{probe_host}:{port}/healthz", timeout=1.5)
        if ok and isinstance(payload, dict) and payload.get("ok"):
            _add_check(checks, "hub_port", "Hub 服务端口", "ok", f"{probe_host}:{port} 正在运行（健康检查通过）")
        else:
            _add_check(checks, "hub_port", "Hub 服务端口", "warn", f"{probe_host}:{port} 已被其他进程占用（HTTP {status}）")
    else:
        _add_check(checks, "hub_port", "Hub 服务端口", "ok", f"{probe_host}:{port} 可用（服务尚未启动）")

    # RAG / Weaver
    rag_raw = dict(getattr(hub_cfg, "rag", {}) or {})
    rag_enabled = bool(rag_raw.get("enabled"))
    if not rag_enabled:
        _add_check(checks, "rag", "RAG / 知识织机", "warn", "rag.enabled=false，知识织机未启用")
    else:
        try:
            from hub_rag import RagConfig, RagIndex  # type: ignore

            rag_cfg = RagConfig.from_dict(rag_raw, base_dir=hub_cfg.workspace, workspace=hub_cfg.workspace)
            index = RagIndex(rag_cfg)
            status_payload = index.status(probe=not skip_probe and rag_cfg.embed_mode != "hash")
            stats = status_payload.get("stats") or {}
            emb = status_payload.get("embedding") or {}
            conv = status_payload.get("converter") or {}
            md = conv.get("markitdown") or {}
            mode_desc = f"{stats.get('embedding_model') or '未建索引'} / {stats.get('embedding_dim') or 0} 维"
            detail = (f"{stats.get('documents', 0)} 篇文档 / {stats.get('chunks', 0)} 个分块；"
                      f"索引向量：{mode_desc}；存储：{Path(str(status_payload.get('store_dir') or rag_cfg.store_dir)).name}")
            _add_check(checks, "rag", "RAG / 知识织机", "ok", detail)
            if not conv.get("use_markitdown", True):
                _add_check(checks, "converter", "文档转换", "warn", "use_markitdown=false，使用内置转换器")
            elif md.get("available"):
                _add_check(checks, "converter", "文档转换", "ok",
                           f"MarkItDown {md.get('version') or ''}".strip() + "（另含内置回退转换）")
            else:
                _add_check(checks, "converter", "文档转换", "warn",
                           "未安装 MarkItDown，使用内置 HTML/DOCX/PDF/TXT 转换器")
            if not emb.get("configured"):
                # 未配置外部 Embedding 时按设计使用内置离线向量；
                # 即使索引里的 hash-lexical-v1 与默认 embed_model 字段名不同，也不应判为不一致。
                _add_check(checks, "embedding", "Embedding 配置", "ok",
                           "未配置外部 Embedding，采用内置离线 hash-lexical-v1（无需网络）")
            elif emb.get("compatible") is False:
                warn = emb.get("warning") or "embedding 配置与索引不一致"
                _add_check(checks, "embedding", "Embedding 配置", "fail", str(warn))
            else:
                probe = status_payload.get("embedding_probe") or {}
                if probe.get("ok"):
                    listed = probe.get("model_listed")
                    msg = f"{emb.get('base_url')} / {emb.get('model')} 可达"
                    if listed is False:
                        _add_check(checks, "embedding", "Embedding 配置", "warn",
                                   msg + "，但模型列表中未发现该 Embedding 模型")
                    else:
                        _add_check(checks, "embedding", "Embedding 配置", "ok", msg)
                else:
                    _add_check(checks, "embedding", "Embedding 配置", "warn",
                               f"{emb.get('base_url')} 暂不可达（{probe.get('error') or '连接失败'}），"
                               "入库/检索会自动回退内置离线向量")
        except Exception as exc:  # noqa: BLE001
            _add_check(checks, "rag", "RAG / 知识织机", "fail", str(exc))

    # Agent model endpoint
    agent = dict(getattr(hub_cfg, "agent", {}) or {})
    conn = _resolve_provider_connection(agent)
    model_name = conn["model"]
    if not model_name:
        _add_check(checks, "model", "对话模型", "warn",
                   f"尚未选择模型（provider={conn['name']}，base_url={conn['base_url'] or '未设置'}）；"
                   "RAG 检索可独立工作，对话/问答需先在“模型与系统配置”中选择模型")
    if conn["base_url"] and not skip_probe:
        ok, models, err = list_models(conn["base_url"], conn["api_key"], timeout=3.5)
        if ok:
            listed = model_name in models if model_name else False
            detail = f"{conn['name']} @ {conn['base_url']} 可达（发现 {len(models)} 个模型）"
            if model_name and not listed:
                _add_check(checks, "model_endpoint", "模型端点", "warn",
                           detail + f"，但未在列表中发现已选模型 {model_name}")
            elif model_name:
                _add_check(checks, "model_endpoint", "模型端点", "ok",
                           detail + f"；已选模型 {model_name} 可用")
            else:
                _add_check(checks, "model_endpoint", "模型端点", "ok", detail)
        else:
            level = "fail" if model_name else "warn"
            _add_check(checks, "model_endpoint", "模型端点", level,
                       f"{conn['name']} @ {conn['base_url']} 不可达：{err}")
    elif skip_probe and conn["base_url"]:
        _add_check(checks, "model_endpoint", "模型端点", "ok", f"{conn['base_url']}（已跳过连通性探测）")

    # Wiki bridge
    weaver = (rag_raw.get("weaver") or {}) if isinstance(rag_raw.get("weaver"), dict) else {}
    wiki_enabled = bool(weaver.get("wiki_enabled", False))
    wiki_base = str(weaver.get("wiki_base_url") or "").strip().rstrip("/")
    if not wiki_enabled:
        _add_check(checks, "wiki", "zWiki-LF Wiki 联动", "ok", "未启用（可在配置向导中开启）")
    elif not wiki_base:
        _add_check(checks, "wiki", "zWiki-LF Wiki 联动", "warn", "已启用但未配置 wiki_base_url")
    elif skip_probe:
        _add_check(checks, "wiki", "zWiki-LF Wiki 联动", "ok", f"{wiki_base}（已跳过连通性探测）")
    else:
        ok, status, payload, err = _http_json("GET", f"{wiki_base}/api/health", timeout=2.5)
        if ok and isinstance(payload, dict) and payload.get("ok"):
            pages = None
            ok2, _s2, stats_payload, _e2 = _http_json("GET", f"{wiki_base}/api/stats", timeout=2.5)
            if ok2 and isinstance(stats_payload, dict) and stats_payload.get("ok"):
                data = stats_payload.get("data") or {}
                pages = data.get("pages")
            detail = f"{wiki_base} 已连接"
            if pages is not None:
                detail += f"（{pages} 页）"
            _add_check(checks, "wiki", "zWiki-LF Wiki 联动", "ok", detail)
        else:
            hint = f"HTTP {status}：{err}" if status else (err or "连接失败")
            _add_check(checks, "wiki", "zWiki-LF Wiki 联动", "warn",
                       f"{wiki_base} 暂不可达（{hint}）；启动一体化控制台会自动拉起本地 Wiki，"
                       "也可使用“zWiki-LF Wiki”快捷方式")

    # 推理运行时后端（auto / cpu / cuda / vllm）：缺失只提醒，不阻塞诊断
    try:
        from hub_runtime_backends import detect_backends  # type: ignore

        rt_report = detect_backends(hub_cfg, probe=not skip_probe)
        selected_id = str(rt_report.get("selected") or "auto")
        effective = str(rt_report.get("effective") or "")
        by_id = {b.get("id"): b for b in (rt_report.get("backends") or [])}
        if rt_report.get("usable") and effective:
            chosen = by_id.get(effective) or {}
            detail = f"已选择 {selected_id}，生效 {effective}"
            if chosen.get("detail"):
                detail += f"（{chosen.get('detail')}）"
            _add_check(checks, "runtime_backend", "推理运行时后端", "ok", detail)
        else:
            chosen = by_id.get(selected_id) or {}
            detail = f"已选择 {selected_id}，但当前没有可用后端"
            if chosen.get("detail"):
                detail += f"：{chosen.get('detail')}"
            detail += "；可在控制台“推理运行时”页或配置向导中切换 CPU/CUDA/vLLM 并指定可执行文件"
            _add_check(checks, "runtime_backend", "推理运行时后端", "warn", detail)
    except Exception as exc:  # noqa: BLE001
        _add_check(checks, "runtime_backend", "推理运行时后端", "warn", f"探测失败：{exc}")

    summary = _summarize(checks)
    return {"ok": summary["fail"] == 0, "config": str(config_path), "checks": checks, "summary": summary}


def _summarize(checks: List[Dict[str, str]]) -> Dict[str, int]:
    return {
        "ok": sum(1 for c in checks if c["status"] == "ok"),
        "warn": sum(1 for c in checks if c["status"] == "warn"),
        "fail": sum(1 for c in checks if c["status"] == "fail"),
        "total": len(checks),
    }


def format_doctor_report(report: Dict[str, Any]) -> str:
    icons = {"ok": "OK  ", "warn": "提醒", "fail": "失败"}
    lines = ["Z-AgentHub 系统诊断", "=" * 60]
    for item in report.get("checks", []):
        icon = icons.get(item["status"], item["status"])
        lines.append(f"[{icon}] {item['title']}：{item['detail']}")
    summary = report.get("summary", {})
    lines.append("-" * 60)
    if summary.get("fail"):
        lines.append(f"结论：存在 {summary['fail']} 项失败，{summary.get('warn', 0)} 项提醒")
    elif summary.get("warn"):
        lines.append(f"结论：核心功能可用（{summary.get('warn', 0)} 项提醒）")
    else:
        lines.append("结论：全部检查通过")
    return "\n".join(lines)


# --------------------------------------------------------------------- CLI main
def _config_path_from_args(args: argparse.Namespace, app_root: Optional[Path] = None) -> Path:
    if getattr(args, "config", None):
        return Path(args.config)
    root = app_root or Path(__file__).resolve().parent.parent
    return root / "z_agenthub.json"


def cmd_init_install(args: argparse.Namespace) -> int:
    app_root = Path(args.app_root) if args.app_root else Path(__file__).resolve().parent.parent
    data_root = Path(args.data_root) if args.data_root else Path.home() / "AppData" / "Local" / "Z-AgentHub"
    summary = init_install(
        app_root,
        data_root,
        hub_template=Path(args.hub_template) if args.hub_template else None,
        wiki_template=Path(args.wiki_template) if args.wiki_template else None,
        version=args.version,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def cmd_configure(args: argparse.Namespace) -> int:
    config_path = _config_path_from_args(args)
    if args.interactive:
        _interactive_configure(config_path)
        return 0
    if not config_path.exists():
        print(f"配置文件不存在：{config_path}", file=sys.stderr)
        return 2
    configure_config(
        config_path,
        provider=args.provider,
        backend_url=args.backend_url,
        api_key=args.api_key,
        model=args.model,
        embed_backend_url=args.embed_backend_url,
        embed_model=args.embed_model,
        no_embed=args.no_embed,
        wiki_base_url=args.wiki_base_url,
        wiki_token=args.wiki_token,
        wiki_enabled=args.wiki_enabled,
        runtime_backend=args.runtime_backend,
        cpu_binary=args.cpu_binary,
        cuda_binary=args.cuda_binary,
        vulkan_binary=args.vulkan_binary,
        vllm_model=args.vllm_model,
        vllm_python=args.vllm_python,
        vllm_binary=args.vllm_binary,
        vllm_port=args.vllm_port,
        vllm_served_model_name=args.vllm_served_model_name,
        vllm_dtype=args.vllm_dtype,
        vllm_tensor_parallel_size=args.vllm_tensor_parallel_size,
        vllm_pipeline_parallel_size=args.vllm_pipeline_parallel_size,
        vllm_gpu_memory_utilization=args.vllm_gpu_memory_utilization,
        vllm_max_model_len=args.vllm_max_model_len,
        vllm_max_num_seqs=args.vllm_max_num_seqs,
        vllm_trust_remote_code=True if args.vllm_trust_remote_code else None,
        vllm_enforce_eager=True if args.vllm_enforce_eager else None,
        vllm_api_key=args.vllm_api_key,
        vllm_extra_args=args.vllm_extra_args or None,
    )
    data = _load_json(config_path)
    agent = data.get("agent", {})
    rag = data.get("rag", {})
    weaver = (rag.get("weaver") or {}) if isinstance(rag, dict) else {}
    runtime = data.get("runtime") if isinstance(data.get("runtime"), dict) else {}
    print("配置已更新：")
    print(f"  模型：{agent.get('provider', 'local')} / {agent.get('model') or '（未选择）'}"
          f" @ {agent.get('backend_url') or '（使用预设默认）'}")
    print(f"  推理运行时：{runtime.get('backend') or 'auto'}")
    print(f"  Embedding：{rag.get('embed_backend_url') or '（内置离线 hash-lexical-v1）'}")
    print(f"  Wiki：{'启用' if weaver.get('wiki_enabled') else '停用'} {weaver.get('wiki_base_url') or ''}")
    return 0


def cmd_backends(args: argparse.Namespace) -> int:
    config_path = _config_path_from_args(args)
    if not config_path.exists():
        print(f"配置文件不存在：{config_path}", file=sys.stderr)
        return 2
    try:
        from hub_runtime_backends import detect_backends  # type: ignore
        from hub_config import HubConfig  # type: ignore

        hub_cfg = HubConfig.load(config_path)
        report = detect_backends(hub_cfg, probe=not args.no_probe)
    except Exception as exc:  # noqa: BLE001
        print(f"探测运行时后端失败：{exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    print(f"当前选择：{report.get('selected')}    生效后端：{report.get('effective') or '（无）'}")
    for b in report.get("backends") or []:
        mark = "[x]" if b.get("selected") else "[ ]"
        print(f"  {mark} {b.get('id', ''):<5} {'可用' if b.get('available') else '不可用'}  {b.get('detail') or ''}")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    config_path = _config_path_from_args(args)
    report = build_doctor_report(config_path, skip_probe=args.skip_probe)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(format_doctor_report(report))
    return 0 if report.get("ok") else 1


def cmd_models(args: argparse.Namespace) -> int:
    provider = args.provider or "local"
    name, spec = _resolve_provider_spec(provider)
    base_url = (args.base_url or "").strip().rstrip("/") or _first_env(spec.get("base_url_envs", ())) or str(spec.get("base_url") or "")
    api_key = (args.api_key or "").strip()
    if not api_key:
        api_key = _first_env(spec.get("api_key_envs", ())) or str(spec.get("default_api_key") or "")
    if not base_url:
        print("缺少后端地址；请传入 --base-url", file=sys.stderr)
        return 2
    ok, models, err = list_models(base_url, api_key, timeout=args.timeout)
    if args.json:
        print(json.dumps({"ok": ok, "provider": name, "base_url": base_url, "models": models, "error": err},
                         ensure_ascii=False, indent=2))
    elif ok:
        if not models:
            print(f"{base_url} 可达，但返回的模型列表为空")
        else:
            for model_id in models:
                print(model_id)
    else:
        print(f"查询模型列表失败：{err}", file=sys.stderr)
    return 0 if ok else 1


def main(argv: Optional[List[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    parser = argparse.ArgumentParser(description="Z-AgentHub 配置与诊断工具")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init-install", help="初始化安装配置与数据目录")
    p_init.add_argument("--app-root", default="")
    p_init.add_argument("--data-root", default="")
    p_init.add_argument("--hub-template", default="")
    p_init.add_argument("--wiki-template", default="")
    p_init.add_argument("--version", default="1.1.3")
    p_init.set_defaults(func=cmd_init_install)

    p_conf = sub.add_parser("configure", help="配置模型 / Embedding / Wiki / 推理运行时后端")
    p_conf.add_argument("--config", default="")
    p_conf.add_argument("--interactive", action="store_true")
    p_conf.add_argument("--provider", default=None)
    p_conf.add_argument("--backend-url", default=None)
    p_conf.add_argument("--api-key", default=None)
    p_conf.add_argument("--model", default=None)
    p_conf.add_argument("--embed-backend-url", default=None)
    p_conf.add_argument("--embed-model", default=None)
    p_conf.add_argument("--no-embed", action="store_true")
    p_conf.add_argument("--wiki-base-url", default=None)
    p_conf.add_argument("--wiki-token", default=None)
    p_conf.add_argument("--wiki-enabled", dest="wiki_enabled", action="store_true", default=None)
    p_conf.add_argument("--no-wiki", dest="wiki_enabled", action="store_false")
    # 推理运行时后端（auto / cpu / cuda / vllm）
    p_conf.add_argument("--runtime-backend", default=None, help="auto / cpu / cuda / vulkan / vllm")
    p_conf.add_argument("--cpu-binary", default=None, help="CPU 版 llama-server 路径")
    p_conf.add_argument("--cuda-binary", default=None, help="CUDA 版 llama-server 路径")
    p_conf.add_argument("--vulkan-binary", default=None, help="Vulkan 版 llama-server 路径")
    p_conf.add_argument("--vllm-model", default=None, help="vLLM 模型 id 或本地路径")
    p_conf.add_argument("--vllm-python", default=None, help="已安装 vLLM 的 Python 路径")
    p_conf.add_argument("--vllm-binary", default=None, help="vllm 可执行文件路径")
    p_conf.add_argument("--vllm-port", type=int, default=None)
    p_conf.add_argument("--vllm-served-model-name", default=None)
    p_conf.add_argument("--vllm-dtype", default=None)
    p_conf.add_argument("--vllm-tensor-parallel-size", type=int, default=None)
    p_conf.add_argument("--vllm-pipeline-parallel-size", type=int, default=None)
    p_conf.add_argument("--vllm-gpu-memory-utilization", type=float, default=None)
    p_conf.add_argument("--vllm-max-model-len", type=int, default=None)
    p_conf.add_argument("--vllm-max-num-seqs", type=int, default=None)
    p_conf.add_argument("--vllm-trust-remote-code", action="store_true")
    p_conf.add_argument("--vllm-enforce-eager", action="store_true")
    p_conf.add_argument("--vllm-api-key", default=None)
    p_conf.add_argument("--vllm-extra-args", nargs="*", default=None, help="追加给 vLLM 的原始参数")
    p_conf.set_defaults(func=cmd_configure)

    p_backends = sub.add_parser("backends", help="探测推理运行时后端（CPU / CUDA / Vulkan / vLLM）可用性")
    p_backends.add_argument("--config", default="")
    p_backends.add_argument("--json", action="store_true")
    p_backends.add_argument("--no-probe", action="store_true")
    p_backends.set_defaults(func=cmd_backends)

    p_doc = sub.add_parser("doctor", help="运行系统诊断")
    p_doc.add_argument("--config", default="")
    p_doc.add_argument("--json", action="store_true")
    p_doc.add_argument("--skip-probe", action="store_true")
    p_doc.set_defaults(func=cmd_doctor)

    p_models = sub.add_parser("models", help="列出 OpenAI 兼容端点模型")
    p_models.add_argument("--provider", default="local")
    p_models.add_argument("--base-url", default="")
    p_models.add_argument("--api-key", default="")
    p_models.add_argument("--timeout", type=float, default=4.0)
    p_models.add_argument("--json", action="store_true")
    p_models.set_defaults(func=cmd_models)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())