#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Z-AgentHub 推理运行时后端：CPU / CUDA / Vulkan (llama.cpp) / vLLM 选择、探测与托管。

设计要点
--------
* ``runtime.backend`` 取值 ``auto`` / ``cpu`` / ``cuda`` / ``vulkan`` / ``vllm``，默认 ``auto``，
  自动顺序为 ``cuda -> vulkan -> vllm -> cpu``（可用性探测结果决定）。
* 安装包内置的 llama.cpp 运行时放在 ``<app>/runtime/llama/<cpu|vulkan|cuda>/``，
  解析器优先使用用户显式二进制与环境变量，其次自动发现内置运行时。
* CPU 与 CUDA 后端复用 :mod:`hub_llama` 的 llama.cpp 参数体系（282 个参数目录、
  11 个预设、生态翻译与兼容性检测），本模块只负责按后端挑选可执行文件与默认
  预设（CPU -> ``cpu-only``，CUDA -> ``balanced``）。
* vLLM 后端由本模块的 :class:`VllmServerManager` 托管：``vllm serve <model>`` 或
  ``python -m vllm.entrypoints.openai.api_server --model <model>``，暴露
  ``http://<host>:<port>/v1`` 的 OpenAI 兼容接口，与 llama.cpp 后端共用同一个
  Agent 路由（``agent.provider=local`` + ``agent.backend_url``）。
* ``RuntimeBackendService.select`` 会把选择写回 ``z_agenthub.json``，并按需把
  ``agent`` 的 ``backend_url`` / ``model`` / ``api_key`` 指向所选后端，用户保存后
  即可直接用控制台或 CLI 与模型对话。
"""

from __future__ import annotations

import dataclasses
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import hub_llama as hl

BACKEND_IDS: Tuple[str, ...] = ("auto", "cpu", "cuda", "vulkan", "vllm")
AUTO_ORDER: Tuple[str, ...] = ("cuda", "vulkan", "vllm", "cpu")
BUNDLED_LLAMA_VARIANTS: Tuple[str, ...] = ("cpu", "vulkan", "cuda")

DEFAULT_VLLM_HOST = "127.0.0.1"
DEFAULT_VLLM_PORT = 19210
DEFAULT_VLLM_STARTUP_TIMEOUT_S = 900
DEFAULT_VLLM_STOP_TIMEOUT_S = 40

BACKEND_INFO: Dict[str, Dict[str, Any]] = {
    "auto": {
        "label": "自动选择",
        "label_en": "Auto",
        "desc": "按 CUDA → Vulkan → vLLM → CPU 顺序挑选第一个可用后端，不用手动判断当前机器适合哪种构建。",
        "desc_en": "Pick the first usable backend in CUDA -> Vulkan -> vLLM -> CPU order.",
        "family": "auto",
    },
    "cpu": {
        "label": "CPU · llama.cpp",
        "label_en": "CPU · llama.cpp",
        "desc": "纯 CPU 运行 llama.cpp（cpu-only 预设），无需显卡；笔记本、无独显的办公机最稳妥。",
        "desc_en": "Run llama.cpp on CPU only (cpu-only preset); works on laptops and machines without a GPU.",
        "family": "llama",
    },
    "cuda": {
        "label": "CUDA · llama.cpp",
        "label_en": "CUDA · llama.cpp",
        "desc": "使用 CUDA 版 llama-server（balanced 预设），把模型全部层卸载到 NVIDIA 显卡，可配合多卡与显存拆分参数。",
        "desc_en": "Use the CUDA llama-server build (balanced preset) with full GPU offload, multi-GPU aware.",
        "family": "llama",
    },
    "vulkan": {
        "label": "Vulkan · llama.cpp",
        "label_en": "Vulkan · llama.cpp",
        "desc": "使用 Vulkan 版 llama-server（balanced 预设），兼容各家显卡与核显，Windows / Linux 通用。",
        "desc_en": "Use the Vulkan llama-server build (balanced preset); works across GPUs and integrated graphics on Windows and Linux.",
        "family": "llama",
    },
    "vllm": {
        "label": "vLLM 服务",
        "label_en": "vLLM server",
        "desc": "以 vLLM 托管 OpenAI 兼容服务（tensor/pipeline 并行、显存占用、最大长度、最大并发均可配），适合多卡与高并发。",
        "desc_en": "Host an OpenAI-compatible vLLM server with tensor/pipeline parallelism, memory and concurrency controls.",
        "family": "vllm",
    },
}

_ACCEL_TOKENS = ("cuda", "vulkan", "rocm", "metal", "sycl", "opencl", "hip", "openvino", "dml")
_SECRET_TOKENS = ("token", "key", "secret", "password", "passwd")


# ---------------------------------------------------------------------------
# 小工具
# ---------------------------------------------------------------------------


def _as_bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    if text in ("1", "true", "yes", "on", "y"):
        return True
    if text in ("0", "false", "no", "off", "n", ""):
        return False
    return default


def _as_int(value: Any, default: int) -> int:
    try:
        if value is None or value == "":
            return default
        return int(value)
    except (TypeError, ValueError):
        return default


def _as_float(value: Any, default: float) -> float:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _mask_env(env: Dict[str, str]) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for key, value in (env or {}).items():
        low = str(key).lower()
        if any(tok in low for tok in _SECRET_TOKENS):
            out[str(key)] = "***" if str(value) else ""
        else:
            out[str(key)] = str(value)
    return out


def _http_get_json(url: str, *, api_key: str = "", timeout: float = 3.0) -> Dict[str, Any]:
    headers = {"Accept": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:  # type: ignore[attr-defined]
            raw = resp.read(1024 * 1024)
            data: Any
            try:
                data = json.loads(raw.decode("utf-8", errors="replace"))
            except (ValueError, UnicodeDecodeError):
                data = {}
            return {"reachable": True, "http_status": int(getattr(resp, "status", 200) or 200), "data": data}
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read(2048).decode("utf-8", errors="replace")
        except Exception:
            body = ""
        return {"reachable": True, "http_status": int(exc.code), "data": {}, "error": body[:300]}
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        return {"reachable": False, "http_status": 0, "data": {}, "error": str(exc)[:300]}


def _pid_alive(pid: int) -> bool:
    if not pid or pid <= 0:
        return False
    fn = getattr(hl, "_pid_alive", None)
    if callable(fn):
        try:
            return bool(fn(int(pid)))
        except Exception:
            pass
    try:
        os.kill(int(pid), 0)
        return True
    except OSError:
        return False


def _terminate_pid(pid: int, timeout: float = 15.0) -> bool:
    if not pid or pid <= 0:
        return True
    fn = getattr(hl, "_terminate_pid", None)
    if callable(fn):
        try:
            return bool(fn(int(pid), float(timeout)))
        except Exception:
            pass
    try:
        os.kill(int(pid), 15)
    except OSError:
        return True
    return not _pid_alive(pid)


def _tail_file(path: Path, lines: int = 200) -> str:
    fn = getattr(hl, "_tail_file", None)
    if callable(fn):
        try:
            return str(fn(path, int(lines)))
        except Exception:
            pass
    try:
        content = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    return "\n".join(content[-int(lines):])


# ---------------------------------------------------------------------------
# 配置对象
# ---------------------------------------------------------------------------


@dataclass
class VllmConfig:
    """``runtime.vllm`` 段：vLLM 服务端配置。"""

    enabled: bool = False
    python: str = ""
    binary: str = ""
    model: str = ""
    host: str = DEFAULT_VLLM_HOST
    port: int = DEFAULT_VLLM_PORT
    api_key: str = ""
    served_model_name: str = ""
    dtype: str = "auto"
    tensor_parallel_size: int = 1
    pipeline_parallel_size: int = 1
    gpu_memory_utilization: float = 0.0  # 0 = 不传，交给 vLLM 默认
    max_model_len: int = 0
    max_num_seqs: int = 0
    trust_remote_code: bool = False
    enforce_eager: bool = False
    quantization: str = ""
    download_dir: str = ""
    extra_args: List[str] = field(default_factory=list)
    env: Dict[str, str] = field(default_factory=dict)
    log_dir: str = ".z_agenthub/vllm"
    startup_timeout_s: int = DEFAULT_VLLM_STARTUP_TIMEOUT_S
    stop_timeout_s: int = DEFAULT_VLLM_STOP_TIMEOUT_S
    auto_restart: bool = False

    @classmethod
    def from_dict(
        cls,
        raw: Optional[Dict[str, Any]],
        *,
        base_dir: Optional[str] = None,
        workspace: Optional[str] = None,
    ) -> "VllmConfig":
        data = dict(raw or {})
        base = Path(base_dir or workspace or ".").expanduser()

        def _resolve(value: str) -> str:
            if not value:
                return ""
            p = Path(str(value)).expanduser()
            return str(p if p.is_absolute() else (base / p).resolve())

        model = str(data.get("model") or "").strip()
        if model and (os.sep in model or "/" in model or model.lower().endswith(".gguf")):
            p = Path(model).expanduser()
            # 仅对显式路径做解析；Hugging Face 仓库 id（如 "Qwen/Qwen2.5-7B-Instruct"）保持原样
            if p.is_absolute() or model.startswith("."):
                model = _resolve(model)
        cfg = cls(
            enabled=_as_bool(data.get("enabled"), False),
            python=_resolve(str(data.get("python") or "")),
            binary=_resolve(str(data.get("binary") or "")),
            model=model,
            host=str(data.get("host") or DEFAULT_VLLM_HOST),
            port=_as_int(data.get("port"), DEFAULT_VLLM_PORT) or DEFAULT_VLLM_PORT,
            api_key=str(data.get("api_key") or ""),
            served_model_name=str(data.get("served_model_name") or ""),
            dtype=str(data.get("dtype") or "auto"),
            tensor_parallel_size=max(1, _as_int(data.get("tensor_parallel_size"), 1)),
            pipeline_parallel_size=max(1, _as_int(data.get("pipeline_parallel_size"), 1)),
            gpu_memory_utilization=_as_float(data.get("gpu_memory_utilization"), 0.0),
            max_model_len=max(0, _as_int(data.get("max_model_len"), 0)),
            max_num_seqs=max(0, _as_int(data.get("max_num_seqs"), 0)),
            trust_remote_code=_as_bool(data.get("trust_remote_code"), False),
            enforce_eager=_as_bool(data.get("enforce_eager"), False),
            quantization=str(data.get("quantization") or ""),
            download_dir=_resolve(str(data.get("download_dir") or "")),
            extra_args=[str(a) for a in (data.get("extra_args") or []) if str(a).strip()],
            env={str(k): str(v) for k, v in (data.get("env") or {}).items()},
            log_dir=_resolve(str(data.get("log_dir") or ".z_agenthub/vllm")),
            startup_timeout_s=max(10, _as_int(data.get("startup_timeout_s"), DEFAULT_VLLM_STARTUP_TIMEOUT_S)),
            stop_timeout_s=max(3, _as_int(data.get("stop_timeout_s"), DEFAULT_VLLM_STOP_TIMEOUT_S)),
            auto_restart=_as_bool(data.get("auto_restart"), False),
        )
        return cfg

    def base_url(self, host: Optional[str] = None, port: Optional[int] = None) -> str:
        h = hl._probe_host(host or self.host) or (host or self.host)
        return f"http://{h}:{int(port or self.port)}/v1"

    def public_model_name(self) -> str:
        if self.served_model_name:
            return self.served_model_name
        m = self.model or ""
        if "/" in m and not Path(m).exists():
            return m
        return Path(m).name or m

    def to_public(self) -> Dict[str, Any]:
        return {
            "enabled": self.enabled,
            "python": self.python,
            "binary": self.binary,
            "model": self.model,
            "host": self.host,
            "port": self.port,
            "api_key_set": bool(self.api_key),
            "served_model_name": self.served_model_name,
            "dtype": self.dtype,
            "tensor_parallel_size": self.tensor_parallel_size,
            "pipeline_parallel_size": self.pipeline_parallel_size,
            "gpu_memory_utilization": self.gpu_memory_utilization,
            "max_model_len": self.max_model_len,
            "max_num_seqs": self.max_num_seqs,
            "trust_remote_code": self.trust_remote_code,
            "enforce_eager": self.enforce_eager,
            "quantization": self.quantization,
            "download_dir": self.download_dir,
            "extra_args": list(self.extra_args),
            "env": _mask_env(self.env),
            "log_dir": self.log_dir,
            "startup_timeout_s": self.startup_timeout_s,
            "stop_timeout_s": self.stop_timeout_s,
            "auto_restart": self.auto_restart,
            "base_url": self.base_url(),
        }


@dataclass
class RuntimeConfig:
    """``runtime`` 段：选择哪个推理后端以及各后端的可执行文件覆盖。"""

    backend: str = "auto"
    cpu_binary: str = ""
    cuda_binary: str = ""
    vulkan_binary: str = ""
    apply_agent: bool = True
    vllm: VllmConfig = field(default_factory=VllmConfig)

    @classmethod
    def from_dict(
        cls,
        raw: Optional[Dict[str, Any]],
        *,
        base_dir: Optional[str] = None,
        workspace: Optional[str] = None,
    ) -> "RuntimeConfig":
        data = dict(raw or {})
        base = Path(base_dir or workspace or ".").expanduser()

        def _resolve(value: str) -> str:
            if not value:
                return ""
            p = Path(str(value)).expanduser()
            return str(p if p.is_absolute() else (base / p).resolve())

        backend = str(data.get("backend") or "auto").strip().lower()
        if backend in ("gpu", "cuda-llama"):
            backend = "cuda"
        if backend in ("llama", "llama.cpp", "llama_cpp"):
            backend = "cpu"
        if backend in ("vk", "vulkan-llama", "vulkan_llama"):
            backend = "vulkan"
        if backend not in BACKEND_IDS:
            backend = "auto"
        vllm_raw = data.get("vllm")
        if not isinstance(vllm_raw, dict):
            vllm_raw = {}
        return cls(
            backend=backend,
            cpu_binary=_resolve(str(data.get("cpu_binary") or "")),
            cuda_binary=_resolve(str(data.get("cuda_binary") or "")),
            vulkan_binary=_resolve(str(data.get("vulkan_binary") or "")),
            apply_agent=_as_bool(data.get("apply_agent"), True),
            vllm=VllmConfig.from_dict(vllm_raw, base_dir=base_dir, workspace=workspace),
        )

    def to_public(self) -> Dict[str, Any]:
        return {
            "backend": self.backend,
            "cpu_binary": self.cpu_binary,
            "cuda_binary": self.cuda_binary,
            "vulkan_binary": self.vulkan_binary,
            "apply_agent": self.apply_agent,
            "vllm": self.vllm.to_public(),
        }


def default_runtime_settings() -> Dict[str, Any]:
    """写入 ``z_agenthub.example.json`` / 安装向导的 ``runtime`` 默认段。"""
    return {
        "backend": "auto",
        "cpu_binary": "",
        "cuda_binary": "",
        "vulkan_binary": "",
        "apply_agent": True,
        "vllm": {
            "enabled": False,
            "python": "",
            "binary": "",
            "model": "",
            "host": DEFAULT_VLLM_HOST,
            "port": DEFAULT_VLLM_PORT,
            "api_key": "",
            "served_model_name": "",
            "dtype": "auto",
            "tensor_parallel_size": 1,
            "pipeline_parallel_size": 1,
            "gpu_memory_utilization": 0.9,
            "max_model_len": 0,
            "max_num_seqs": 0,
            "trust_remote_code": False,
            "enforce_eager": False,
            "quantization": "",
            "download_dir": "",
            "extra_args": [],
            "env": {},
            "log_dir": ".z_agenthub/vllm",
            "startup_timeout_s": DEFAULT_VLLM_STARTUP_TIMEOUT_S,
            "stop_timeout_s": DEFAULT_VLLM_STOP_TIMEOUT_S,
            "auto_restart": False,
        },
    }


# ---------------------------------------------------------------------------
# llama.cpp 可执行文件分类（CPU / CUDA）
# ---------------------------------------------------------------------------


def _looks_accelerated(path: str) -> bool:
    low = str(path).lower()
    return any(tok in low for tok in _ACCEL_TOKENS)


def _looks_cuda(path: str) -> bool:
    low = str(path).lower()
    return "cuda" in low or "nvidia" in low


def _looks_vulkan(path: str) -> bool:
    low = str(path).lower()
    return "vulkan" in low


def _llama_exe_name() -> str:
    return "llama-server.exe" if os.name == "nt" else "llama-server"


def _bundled_runtime_roots(base_dir: Optional[str] = None, workspace: Optional[str] = None) -> List[Path]:
    """安装包内置运行时可能所在的根目录（配置目录、工作区、源码所在应用根目录）。"""
    roots: List[Path] = []
    for raw in (base_dir, workspace):
        if raw:
            try:
                roots.append(Path(str(raw)).expanduser().resolve())
            except OSError:
                pass
    try:
        roots.append(Path(__file__).resolve().parent.parent)
    except OSError:
        pass
    seen: List[Path] = []
    for root in roots:
        if root not in seen:
            seen.append(root)
    return seen


def find_bundled_llama_binary(
    variant: str,
    *,
    base_dir: Optional[str] = None,
    workspace: Optional[str] = None,
) -> str:
    """返回安装包内置的 ``runtime/llama/<variant>/llama-server[.exe]``，不存在时返回空串。"""
    variant = str(variant or "").strip().lower()
    if variant not in BUNDLED_LLAMA_VARIANTS:
        return ""
    exe = _llama_exe_name()
    for root in _bundled_runtime_roots(base_dir, workspace):
        cand = root / "runtime" / "llama" / variant / exe
        if cand.is_file():
            return str(cand.resolve())
    return ""


def collect_llama_binaries(llama_raw: Dict[str, Any], *, base_dir: Optional[str] = None, workspace: Optional[str] = None) -> List[str]:
    """列出全部候选 llama-server 可执行文件（已存在者），保持优先级顺序。"""
    try:
        llama_cfg = hl.LlamaRuntimeConfig.from_dict(llama_raw or {}, base_dir=base_dir, workspace=workspace)
    except Exception:
        llama_cfg = hl.LlamaRuntimeConfig()
    out: List[str] = []
    for cand in hl._candidate_binary_paths(llama_cfg):
        p = Path(str(cand)).expanduser()
        if p.is_file():
            resolved = str(p.resolve())
            if resolved not in out:
                out.append(resolved)
        else:
            found = shutil.which(str(cand))
            if found and found not in out:
                out.append(found)
    return out


def resolve_cpu_binary(runtime_cfg: RuntimeConfig, llama_raw: Dict[str, Any], *, base_dir: Optional[str] = None, workspace: Optional[str] = None) -> Tuple[str, str]:
    """返回 (可执行文件路径, 来源说明)。"""
    if runtime_cfg.cpu_binary:
        p = Path(runtime_cfg.cpu_binary).expanduser()
        if p.is_file():
            return str(p), "runtime.cpu_binary"
    env_bin = os.environ.get("Z_AGENTHUB_CPU_LLAMA_BINARY", "").strip()
    if env_bin:
        p = Path(env_bin).expanduser()
        if p.is_file():
            return str(p), "env:Z_AGENTHUB_CPU_LLAMA_BINARY"
    bundled = find_bundled_llama_binary("cpu", base_dir=base_dir, workspace=workspace)
    if bundled:
        return bundled, "bundled:runtime/llama/cpu"
    binaries = collect_llama_binaries(llama_raw, base_dir=base_dir, workspace=workspace)
    for cand in binaries:
        if not _looks_accelerated(cand):
            return cand, "auto:cpu-build"
    which = shutil.which("llama-server")
    if which:
        return which, "PATH"
    if binaries:
        return binaries[0], "fallback:first-candidate"
    return "", ""


def resolve_cuda_binary(
    runtime_cfg: RuntimeConfig,
    llama_raw: Dict[str, Any],
    *,
    base_dir: Optional[str] = None,
    workspace: Optional[str] = None,
    probe: bool = False,
) -> Tuple[str, str]:
    if runtime_cfg.cuda_binary:
        p = Path(runtime_cfg.cuda_binary).expanduser()
        if p.is_file():
            return str(p), "runtime.cuda_binary"
    env_bin = os.environ.get("Z_AGENTHUB_CUDA_LLAMA_BINARY", "").strip()
    if env_bin:
        p = Path(env_bin).expanduser()
        if p.is_file():
            return str(p), "env:Z_AGENTHUB_CUDA_LLAMA_BINARY"
    bundled = find_bundled_llama_binary("cuda", base_dir=base_dir, workspace=workspace)
    if bundled:
        return bundled, "bundled:runtime/llama/cuda"
    binaries = collect_llama_binaries(llama_raw, base_dir=base_dir, workspace=workspace)
    cuda_candidates = sorted([b for b in binaries if _looks_cuda(b)], reverse=True)
    if cuda_candidates:
        return cuda_candidates[0], "auto:cuda-build"
    if probe:
        for cand in binaries:
            if _looks_accelerated(cand):
                continue
            info = hl.probe_binary(cand)
            devices = " ".join(str(d) for d in (info.get("devices") or [])).lower()
            build = str(info.get("build") or "").lower()
            if "cuda" in devices or "cuda" in build:
                return cand, "auto:probe"
    return "", ""


def resolve_vulkan_binary(
    runtime_cfg: RuntimeConfig,
    llama_raw: Dict[str, Any],
    *,
    base_dir: Optional[str] = None,
    workspace: Optional[str] = None,
    probe: bool = False,
) -> Tuple[str, str]:
    """返回 Vulkan 版 llama-server 的 (路径, 来源)。"""
    if runtime_cfg.vulkan_binary:
        p = Path(runtime_cfg.vulkan_binary).expanduser()
        if p.is_file():
            return str(p), "runtime.vulkan_binary"
    env_bin = os.environ.get("Z_AGENTHUB_VULKAN_LLAMA_BINARY", "").strip()
    if env_bin:
        p = Path(env_bin).expanduser()
        if p.is_file():
            return str(p), "env:Z_AGENTHUB_VULKAN_LLAMA_BINARY"
    bundled = find_bundled_llama_binary("vulkan", base_dir=base_dir, workspace=workspace)
    if bundled:
        return bundled, "bundled:runtime/llama/vulkan"
    binaries = collect_llama_binaries(llama_raw, base_dir=base_dir, workspace=workspace)
    vk_candidates = sorted([b for b in binaries if _looks_vulkan(b)], reverse=True)
    if vk_candidates:
        return vk_candidates[0], "auto:vulkan-build"
    if probe:
        for cand in binaries:
            if _looks_accelerated(cand):
                continue
            info = hl.probe_binary(cand)
            devices = " ".join(str(d) for d in (info.get("devices") or [])).lower()
            build = str(info.get("build") or "").lower()
            if "vulkan" in devices or "vulkan" in build:
                return cand, "auto:probe"
    return "", ""


def _pick_llama_backend_for_auto(
    runtime_cfg: RuntimeConfig,
    llama_raw: Dict[str, Any],
    *,
    base_dir: Optional[str] = None,
    workspace: Optional[str] = None,
    probe: bool = False,
) -> str:
    cuda_bin, _ = resolve_cuda_binary(runtime_cfg, llama_raw, base_dir=base_dir, workspace=workspace, probe=probe)
    if cuda_bin:
        return "cuda"
    vk_bin, _ = resolve_vulkan_binary(runtime_cfg, llama_raw, base_dir=base_dir, workspace=workspace, probe=probe)
    if vk_bin:
        return "vulkan"
    return "cpu"


def apply_runtime_to_llama_config(
    llama_cfg: hl.LlamaRuntimeConfig,
    llama_raw: Dict[str, Any],
    runtime_raw: Dict[str, Any],
    *,
    base_dir: Optional[str] = None,
    workspace: Optional[str] = None,
) -> hl.LlamaRuntimeConfig:
    """让 ``/api/llama/*`` 的 Manager 也遵循 ``runtime.backend`` 的文件与预设选择。"""
    runtime_cfg = RuntimeConfig.from_dict(runtime_raw, base_dir=base_dir, workspace=workspace)
    backend = runtime_cfg.backend
    if backend == "auto":
        backend = _pick_llama_backend_for_auto(runtime_cfg, llama_raw, base_dir=base_dir, workspace=workspace, probe=False)
    if backend == "vulkan":
        vk_bin, _ = resolve_vulkan_binary(runtime_cfg, llama_raw, base_dir=base_dir, workspace=workspace, probe=False)
        if vk_bin:
            llama_cfg.binary = vk_bin
        if llama_cfg.profile in ("", "cpu-only"):
            llama_cfg.profile = "balanced"
        return llama_cfg
    if backend == "cpu":
        cpu_bin, _ = resolve_cpu_binary(runtime_cfg, llama_raw, base_dir=base_dir, workspace=workspace)
        if cpu_bin:
            llama_cfg.binary = cpu_bin
        if llama_cfg.profile not in llama_cfg.profiles:
            llama_cfg.profile = "cpu-only"
        return llama_cfg
    if backend == "cuda":
        cuda_bin, _ = resolve_cuda_binary(runtime_cfg, llama_raw, base_dir=base_dir, workspace=workspace, probe=False)
        if cuda_bin:
            llama_cfg.binary = cuda_bin
        if llama_cfg.profile in ("", "cpu-only"):
            llama_cfg.profile = "balanced"
        return llama_cfg
    if backend == "auto":
        cpu_bin, _ = resolve_cpu_binary(runtime_cfg, llama_raw, base_dir=base_dir, workspace=workspace)
        if cpu_bin:
            llama_cfg.binary = cpu_bin
        if llama_cfg.profile not in llama_cfg.profiles:
            llama_cfg.profile = "cpu-only"
        return llama_cfg
    return llama_cfg


# ---------------------------------------------------------------------------
# vLLM 探测
# ---------------------------------------------------------------------------

_VLLM_PROBE_CACHE: Dict[Tuple[str, str], Tuple[float, Dict[str, Any]]] = {}
_VLLM_PROBE_TTL_S = 60.0
_VLLM_PROBE_LOCK = threading.Lock()


def _probe_vllm_candidate(kind: str, target: str, *, timeout: float = 30.0) -> Dict[str, Any]:
    if kind == "binary":
        argv = [target, "--version"]
    else:
        argv = [target, "-c", "import vllm; print(getattr(vllm, '__version__', 'unknown'))"]
    try:
        proc = subprocess.run(
            argv,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            timeout=timeout,
            env=os.environ.copy(),
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "探测超时"}
    except OSError as exc:
        return {"ok": False, "error": str(exc)[:300]}
    text = (proc.stdout or b"").decode("utf-8", errors="replace").strip()
    if proc.returncode == 0:
        version = ""
        for line in text.splitlines():
            s = line.strip()
            if s and ("vllm" in s.lower() or s[:1].isdigit() or s.lower().startswith("v")):
                version = s
        return {"ok": True, "version": version[:120], "error": ""}
    return {"ok": False, "error": (text.splitlines()[-1] if text else f"退出码 {proc.returncode}")[:300]}


def probe_vllm_runtime(cfg: VllmConfig, *, probe: bool = True) -> Dict[str, Any]:
    """探测 vLLM 是否可用：返回 {installed, kind, python, binary, version, error, candidates_tried}。"""
    candidates: List[Tuple[str, str]] = []
    if cfg.binary:
        p = Path(cfg.binary).expanduser()
        if p.is_file():
            candidates.append(("binary", str(p)))
        else:
            found = shutil.which(cfg.binary)
            if found:
                candidates.append(("binary", found))
    if cfg.python:
        p = Path(cfg.python).expanduser()
        if p.is_file():
            candidates.append(("python", str(p)))
        else:
            found = shutil.which(cfg.python)
            if found:
                candidates.append(("python", found))
    env_py = os.environ.get("Z_AGENTHUB_VLLM_PYTHON", "").strip()
    if env_py:
        p = Path(env_py).expanduser()
        if p.is_file():
            candidates.append(("python", str(p)))
    seen = {c[1] for c in candidates}
    for name in ("vllm",):
        found = shutil.which(name)
        if found and found not in seen:
            candidates.append(("binary", found))
            seen.add(found)
    exe = sys.executable or ""
    if exe and exe not in seen:
        candidates.append(("python", exe))
        seen.add(exe)
    for name in ("python3", "python"):
        found = shutil.which(name)
        if found and found not in seen:
            candidates.append(("python", found))
            seen.add(found)
    if not candidates:
        return {
            "installed": False, "kind": "", "python": cfg.python, "binary": cfg.binary,
            "version": "", "error": "未找到 Python / vLLM 可执行文件", "candidates_tried": [],
        }
    if not probe:
        return {
            "installed": False, "kind": "", "python": cfg.python, "binary": cfg.binary,
            "version": "", "error": "已跳过 vLLM 探测", "candidates_tried": [], "probed": False,
        }
    tried: List[str] = []
    last_error = ""
    for kind, target in candidates:
        tried.append(target)
        cache_key = (kind, target)
        now = time.time()
        with _VLLM_PROBE_LOCK:
            cached = _VLLM_PROBE_CACHE.get(cache_key)
        if cached and (now - cached[0]) < _VLLM_PROBE_TTL_S:
            res = cached[1]
        else:
            res = _probe_vllm_candidate(kind, target)
            with _VLLM_PROBE_LOCK:
                _VLLM_PROBE_CACHE[cache_key] = (now, res)
        if res.get("ok"):
            return {
                "installed": True,
                "kind": kind,
                "python": target if kind == "python" else cfg.python,
                "binary": target if kind == "binary" else cfg.binary,
                "version": str(res.get("version") or ""),
                "error": "",
                "candidates_tried": tried,
                "probed": True,
            }
        last_error = str(res.get("error") or "")
    return {
        "installed": False,
        "kind": "",
        "python": cfg.python,
        "binary": cfg.binary,
        "version": "",
        "error": last_error or "未安装 vLLM（可 pip install vllm，或在 runtime.vllm.python 指定已安装 vLLM 的 Python）",
        "candidates_tried": tried,
        "probed": True,
    }


def _run_vllm_command(probe_info: Dict[str, Any], cfg: VllmConfig) -> Tuple[str, str]:
    """返回 ("binary"|"python", 可执行路径)。"""
    if cfg.binary:
        p = Path(cfg.binary).expanduser()
        if p.is_file():
            return "binary", str(p)
        found = shutil.which(cfg.binary)
        if found:
            return "binary", found
    if cfg.python:
        p = Path(cfg.python).expanduser()
        if p.is_file():
            return "python", str(p)
        found = shutil.which(cfg.python)
        if found:
            return "python", found
    kind = str(probe_info.get("kind") or "")
    if kind == "binary" and probe_info.get("binary"):
        return "binary", str(probe_info["binary"])
    if kind == "python" and probe_info.get("python"):
        return "python", str(probe_info["python"])
    if probe_info.get("python"):
        return "python", str(probe_info["python"])
    if probe_info.get("binary"):
        return "binary", str(probe_info["binary"])
    return "", ""


def build_vllm_argv(cfg: VllmConfig, probe_info: Optional[Dict[str, Any]] = None) -> Tuple[List[str], List[str]]:
    """构造 vLLM 启动命令，返回 (argv, warnings)。"""
    warnings: List[str] = []
    kind, exe = _run_vllm_command(probe_info or {}, cfg)
    if not exe:
        exe = "python"
        kind = "python"
        warnings.append("未探测到 vLLM 可执行文件，回退到 python")
    model = cfg.model or ""
    if kind == "binary":
        argv: List[str] = [exe, "serve", model]
    else:
        argv = [exe, "-m", "vllm.entrypoints.openai.api_server", "--model", model]
    argv += ["--host", str(cfg.host or DEFAULT_VLLM_HOST), "--port", str(int(cfg.port or DEFAULT_VLLM_PORT))]
    if kind == "binary" and cfg.served_model_name:
        argv += ["--served-model-name", cfg.served_model_name]
    if kind == "python" and cfg.served_model_name:
        argv += ["--served-model-name", cfg.served_model_name]
    if cfg.dtype and cfg.dtype != "auto":
        argv += ["--dtype", cfg.dtype]
    if cfg.tensor_parallel_size and cfg.tensor_parallel_size > 1:
        argv += ["--tensor-parallel-size", str(cfg.tensor_parallel_size)]
    if cfg.pipeline_parallel_size and cfg.pipeline_parallel_size > 1:
        argv += ["--pipeline-parallel-size", str(cfg.pipeline_parallel_size)]
    if cfg.gpu_memory_utilization and cfg.gpu_memory_utilization > 0:
        argv += ["--gpu-memory-utilization", str(cfg.gpu_memory_utilization)]
    if cfg.max_model_len and cfg.max_model_len > 0:
        argv += ["--max-model-len", str(cfg.max_model_len)]
    if cfg.max_num_seqs and cfg.max_num_seqs > 0:
        argv += ["--max-num-seqs", str(cfg.max_num_seqs)]
    if cfg.trust_remote_code:
        argv.append("--trust-remote-code")
    if cfg.enforce_eager:
        argv.append("--enforce-eager")
    if cfg.quantization:
        argv += ["--quantization", cfg.quantization]
    if cfg.download_dir:
        argv += ["--download-dir", cfg.download_dir]
    if cfg.api_key:
        argv += ["--api-key", cfg.api_key]
    argv.extend(cfg.extra_args)
    return argv, warnings


def redact_vllm_argv(argv: Sequence[str]) -> List[str]:
    out: List[str] = []
    redact_next = False
    for item in argv:
        if redact_next:
            out.append("***")
            redact_next = False
            continue
        out.append(item)
        if item in ("--api-key",):
            redact_next = True
    return out


# ---------------------------------------------------------------------------
# 后端探测汇总
# ---------------------------------------------------------------------------


def detect_backends(
    config: Any,
    *,
    probe: bool = True,
    base_dir: Optional[str] = None,
    workspace: Optional[str] = None,
) -> Dict[str, Any]:
    """探测各运行时后端的可用性，返回给 /api/runtime/backends 与安装向导。"""
    raw_all: Dict[str, Any] = {}
    bdir = base_dir or ""
    ws = workspace or ""
    if isinstance(config, dict):
        raw_all = config
    else:
        try:
            raw_all = dict(getattr(config, "raw", None) or {})
            bdir = bdir or str(getattr(config, "base_dir", "") or "")
            ws = ws or str(getattr(config, "workspace", "") or "")
        except Exception:
            raw_all = {}
    rt_raw = raw_all.get("runtime") if isinstance(raw_all.get("runtime"), dict) else {}
    llama_raw = raw_all.get("llama") if isinstance(raw_all.get("llama"), dict) else {}
    rt = RuntimeConfig.from_dict(rt_raw, base_dir=bdir or None, workspace=ws or None)
    llama_cfg = hl.LlamaRuntimeConfig.from_dict(llama_raw, base_dir=bdir or None, workspace=ws or None)
    hardware = hl.probe_hardware()

    statuses: Dict[str, Dict[str, Any]] = {}

    # ---- CPU ----
    cpu_bin, cpu_source = resolve_cpu_binary(rt, llama_raw, base_dir=bdir or None, workspace=ws or None)
    cpu_info: Dict[str, Any] = {"binary": cpu_bin, "source": cpu_source, "profile": "cpu-only"}
    if cpu_bin:
        if probe:
            pb = hl.probe_binary(cpu_bin, config=None)
            cpu_info.update({
                "version": pb.get("version", ""),
                "build": pb.get("build", ""),
                "devices": pb.get("devices", []),
            })
        statuses["cpu"] = {
            "id": "cpu", "available": True, "status": "available",
            "detail": f"llama-server · {Path(cpu_bin).name}" + (f" · {cpu_info.get('version')}" if cpu_info.get("version") else ""),
            "detail_en": f"llama-server · {Path(cpu_bin).name}",
            **cpu_info,
        }
    else:
        statuses["cpu"] = {
            "id": "cpu", "available": False, "status": "missing",
            "detail": "未找到 llama-server：请配置 runtime.cpu_binary 或安装 llama.cpp",
            "detail_en": "llama-server not found: set runtime.cpu_binary or install llama.cpp",
            **cpu_info,
        }

    # ---- CUDA ----
    cuda_bin, cuda_source = resolve_cuda_binary(rt, llama_raw, base_dir=bdir or None, workspace=ws or None, probe=probe)
    cuda_info: Dict[str, Any] = {"binary": cuda_bin, "source": cuda_source, "profile": "balanced"}
    if not cuda_bin:
        statuses["cuda"] = {
            "id": "cuda", "available": False, "status": "missing",
            "detail": "未找到 CUDA 版 llama-server：请配置 runtime.cuda_binary 或安装带 CUDA 的 llama.cpp",
            "detail_en": "CUDA llama-server not found: set runtime.cuda_binary or install a CUDA llama.cpp build",
            **cuda_info,
        }
    else:
        pb = hl.probe_binary(cuda_bin, config=None) if probe else {"version": "", "build": "", "devices": []}
        devices = list(pb.get("devices") or [])
        cuda_devices = [d for d in devices if "cuda" in str(d).lower()]
        has_cuda_capable = bool(cuda_devices) or "cuda" in str(pb.get("build") or "").lower() or _looks_cuda(cuda_bin)
        gpu_names = [str(g.get("name") or "") for g in (hardware.get("gpus") or []) if isinstance(g, dict)]
        cuda_info.update({
            "version": pb.get("version", ""),
            "build": pb.get("build", ""),
            "devices": devices,
            "cuda_devices": cuda_devices,
        })
        if not probe:
            ok = has_cuda_capable
            statuses["cuda"] = {
                "id": "cuda", "available": ok, "status": "available" if ok else "unverified",
                "detail": f"CUDA llama-server · {Path(cuda_bin).name}",
                "detail_en": f"CUDA llama-server · {Path(cuda_bin).name}",
                **cuda_info,
            }
        elif not has_cuda_capable:
            statuses["cuda"] = {
                "id": "cuda", "available": False, "status": "not_cuda_build",
                "detail": "所选 llama-server 不是 CUDA 构建，也没有探测到 CUDA 设备",
                "detail_en": "The selected llama-server is not a CUDA build and no CUDA device was detected",
                **cuda_info,
            }
        elif not cuda_devices and not gpu_names:
            statuses["cuda"] = {
                "id": "cuda", "available": False, "status": "no_gpu",
                "detail": "CUDA 构建已就绪，但未探测到可用 NVIDIA 显卡或驱动",
                "detail_en": "CUDA build found, but no usable NVIDIA GPU/driver was detected",
                **cuda_info,
            }
        else:
            gpu_count = max(len(gpu_names), len(cuda_devices))
            dev_label = f"{gpu_count} GPU" if gpu_count else ""
            statuses["cuda"] = {
                "id": "cuda", "available": True, "status": "available",
                "detail": "CUDA llama-server" + (f" · {cuda_info.get('version')}" if cuda_info.get("version") else "") + (f" · {dev_label}" if dev_label else ""),
                "detail_en": "CUDA llama-server" + (f" · {cuda_info.get('version')}" if cuda_info.get("version") else ""),
                **cuda_info,
            }

    # ---- Vulkan ----
    vk_bin, vk_source = resolve_vulkan_binary(rt, llama_raw, base_dir=bdir or None, workspace=ws or None, probe=probe)
    vk_info: Dict[str, Any] = {"binary": vk_bin, "source": vk_source, "profile": "balanced"}
    if not vk_bin:
        statuses["vulkan"] = {
            "id": "vulkan", "available": False, "status": "missing",
            "detail": "未找到 Vulkan 版 llama-server：请配置 runtime.vulkan_binary 或安装带 Vulkan 的 llama.cpp",
            "detail_en": "Vulkan llama-server not found: set runtime.vulkan_binary or install a Vulkan llama.cpp build",
            **vk_info,
        }
    else:
        pb = hl.probe_binary(vk_bin, config=None) if probe else {"version": "", "build": "", "devices": []}
        devices = list(pb.get("devices") or [])
        vk_devices = [d for d in devices if "vulkan" in str(d).lower()]
        has_vk_build = "vulkan" in str(pb.get("build") or "").lower() or _looks_vulkan(vk_bin)
        vk_info.update({
            "version": pb.get("version", ""),
            "build": pb.get("build", ""),
            "devices": devices,
            "vulkan_devices": vk_devices,
        })
        if not probe:
            statuses["vulkan"] = {
                "id": "vulkan", "available": True, "status": "available",
                "detail": f"Vulkan llama-server · {Path(vk_bin).name}",
                "detail_en": f"Vulkan llama-server · {Path(vk_bin).name}",
                **vk_info,
            }
        elif not has_vk_build:
            statuses["vulkan"] = {
                "id": "vulkan", "available": False, "status": "not_vulkan_build",
                "detail": "所选 llama-server 不是 Vulkan 构建，也没有探测到 Vulkan 设备",
                "detail_en": "The selected llama-server is not a Vulkan build and no Vulkan device was detected",
                **vk_info,
            }
        elif not vk_devices:
            statuses["vulkan"] = {
                "id": "vulkan", "available": False, "status": "no_gpu",
                "detail": "Vulkan 构建已就绪，但未探测到可用 Vulkan 显卡或驱动（可先安装显卡驱动）",
                "detail_en": "Vulkan build found, but no usable Vulkan GPU/driver was detected",
                **vk_info,
            }
        else:
            vk_label = f"{len(vk_devices)} GPU"
            statuses["vulkan"] = {
                "id": "vulkan", "available": True, "status": "available",
                "detail": "Vulkan llama-server" + (f" · {vk_info.get('version')}" if vk_info.get("version") else "") + f" · {vk_label}",
                "detail_en": "Vulkan llama-server" + (f" · {vk_info.get('version')}" if vk_info.get("version") else ""),
                **vk_info,
            }

    # ---- vLLM ----
    vinfo = probe_vllm_runtime(rt.vllm, probe=probe)
    vllm_status: Dict[str, Any] = {
        "id": "vllm",
        "installed": bool(vinfo.get("installed")),
        "version": vinfo.get("version", ""),
        "python": vinfo.get("python", ""),
        "binary": vinfo.get("binary", ""),
        "model": rt.vllm.model,
        "served_model_name": rt.vllm.served_model_name,
        "port": rt.vllm.port,
        "base_url": rt.vllm.base_url(),
        "tensor_parallel_size": rt.vllm.tensor_parallel_size,
        "pipeline_parallel_size": rt.vllm.pipeline_parallel_size,
        "error": vinfo.get("error", ""),
    }
    if not vinfo.get("installed"):
        if vinfo.get("probed") is False:
            vllm_status.update({
                "available": False, "status": "unverified",
                "detail": "已跳过 vLLM 探测（点击“重新探测”查看真实可用性）",
                "detail_en": "vLLM probe skipped",
            })
        else:
            vllm_status.update({
                "available": False, "status": "missing",
                "detail": "未检测到 vLLM：" + (str(vinfo.get("error") or "")[:160] or "配置 runtime.vllm.python 或安装 vllm"),
                "detail_en": "vLLM not detected: configure runtime.vllm.python or install vllm",
            })
    elif not rt.vllm.model:
        vllm_status.update({
            "available": False, "status": "needs_model",
            "detail": "vLLM 已安装，但未配置模型（runtime.vllm.model）",
            "detail_en": "vLLM is installed but runtime.vllm.model is empty",
        })
    else:
        detail = f"vLLM {vinfo.get('version') or ''}".strip() + f" · {rt.vllm.public_model_name() or rt.vllm.model}"
        if rt.vllm.tensor_parallel_size > 1 or rt.vllm.pipeline_parallel_size > 1:
            detail += f" · TP{rt.vllm.tensor_parallel_size}·PP{rt.vllm.pipeline_parallel_size}"
        vllm_status.update({
            "available": True, "status": "available",
            "detail": detail,
            "detail_en": f"vLLM {vinfo.get('version') or ''} · {rt.vllm.public_model_name() or rt.vllm.model}".strip(),
        })
    statuses["vllm"] = vllm_status

    # ---- 汇总 ----
    selected = rt.backend
    auto_pick = ""
    for bid in AUTO_ORDER:
        if statuses.get(bid, {}).get("available"):
            auto_pick = bid
            break
    effective = auto_pick if selected == "auto" else selected
    auto_available = bool(auto_pick)
    usable = bool(auto_available if selected == "auto" else statuses.get(selected, {}).get("available"))
    auto_status: Dict[str, Any] = {
        "id": "auto", "available": auto_available,
        "status": "available" if auto_available else "missing",
        "detail": ("自动选择 → " + auto_pick) if auto_available else "没有检测到任何可用后端",
        "detail_en": ("Auto -> " + auto_pick) if auto_available else "No usable backend detected",
        "resolved": auto_pick,
    }
    statuses["auto"] = auto_status

    backends: List[Dict[str, Any]] = []
    for bid in BACKEND_IDS:
        info = BACKEND_INFO[bid]
        st = statuses.get(bid, {})
        entry = {
            "id": bid,
            "label": info["label"],
            "label_en": info["label_en"],
            "desc": info["desc"],
            "desc_en": info["desc_en"],
            "family": info["family"],
            "available": bool(st.get("available")),
            "status": str(st.get("status") or "unknown"),
            "detail": str(st.get("detail") or ""),
            "detail_en": str(st.get("detail_en") or ""),
            "selected": bid == selected,
            "active": bid == effective,
        }
        for extra in ("binary", "source", "version", "build", "devices", "cuda_devices", "vulkan_devices", "model", "served_model_name", "python", "installed", "port", "base_url", "resolved"):
            if extra in st:
                entry[extra] = st[extra]
        backends.append(entry)

    return {
        "ok": True,
        "selected": selected,
        "effective": effective,
        "usable": usable,
        "auto_order": list(AUTO_ORDER),
        "backend_ids": list(BACKEND_IDS),
        "backends": backends,
        "hardware": hardware,
        "llama": {
            "enabled": bool(llama_cfg.enabled),
            "host": llama_cfg.host,
            "port": llama_cfg.port,
            "base_url": f"http://{hl._probe_host(llama_cfg.host) or llama_cfg.host}:{llama_cfg.port}/v1",
            "profile": llama_cfg.profile,
            "default_model": llama_cfg.default_model,
        },
        "vllm": rt.vllm.to_public(),
        "agent": {
            "provider": str((raw_all.get("agent") or {}).get("provider") or ""),
            "backend_url": str((raw_all.get("agent") or {}).get("backend_url") or ""),
            "model": str((raw_all.get("agent") or {}).get("model") or ""),
        },
        "apply_agent": rt.apply_agent,
    }


# ---------------------------------------------------------------------------
# 选择写回
# ---------------------------------------------------------------------------


def _pick_default_llama_model(llama_cfg: hl.LlamaRuntimeConfig, backend: str) -> str:
    if llama_cfg.default_model:
        return llama_cfg.default_model
    # 先看 llama.models 里配置好的条目
    for name, entry in (llama_cfg.models or {}).items():
        if isinstance(entry, dict) and entry.get("model"):
            if backend == "cpu" and entry.get("profile") not in (None, "", "cpu-only"):
                continue
            return str(entry.get("model"))
    for name, entry in (llama_cfg.models or {}).items():
        if isinstance(entry, dict) and entry.get("model"):
            return str(entry.get("model"))
    try:
        scanned = hl.scan_models(llama_cfg.model_dirs, include_metadata=False, max_files=20)
    except Exception:
        scanned = {"models": []}
    for entry in scanned.get("models") or []:
        if entry.get("is_mmproj"):
            continue
        path = str(entry.get("path") or "")
        if path:
            return path
    return ""


def _apply_agent_for_backend(
    data: Dict[str, Any],
    backend: str,
    *,
    llama_cfg: hl.LlamaRuntimeConfig,
    runtime_cfg: RuntimeConfig,
) -> Dict[str, Any]:
    """把 agent 指向所选后端，返回写回的信息摘要。"""
    if backend == "vllm":
        base_url = runtime_cfg.vllm.base_url()
        model = runtime_cfg.vllm.public_model_name()
        api_key = runtime_cfg.vllm.api_key or "local"
        service = "vllm"
    elif backend in ("cpu", "cuda", "vulkan"):
        base_url = f"http://{hl._probe_host(llama_cfg.host) or llama_cfg.host}:{llama_cfg.port}/v1"
        model = _pick_default_llama_model(llama_cfg, backend)
        api_key = llama_cfg.api_key or "local"
        service = "llama"
    else:
        return {"applied": False, "reason": "auto 模式不覆盖 agent 路由"}
    agent = data.setdefault("agent", {})
    if not isinstance(agent, dict):
        agent = {}
        data["agent"] = agent
    agent["provider"] = "local"
    agent["backend_url"] = base_url
    if model:
        agent["model"] = model
    agent["api_key"] = api_key
    return {"applied": True, "service": service, "backend_url": base_url, "model": agent.get("model", ""), "model_found": bool(model)}


def apply_backend_selection(
    config_data: Dict[str, Any],
    backend: str,
    *,
    vllm_updates: Optional[Dict[str, Any]] = None,
    base_dir: Optional[str] = None,
    workspace: Optional[str] = None,
) -> Dict[str, Any]:
    """原地修改配置字典：设置 runtime.backend，并按需更新 llama / vllm / agent 段。"""
    if not isinstance(config_data, dict):
        raise ValueError("配置根节点必须是 JSON 对象")
    backend_norm = str(backend or "").strip().lower()
    if backend_norm not in BACKEND_IDS:
        raise ValueError(f"不支持的运行时后端：{backend}；可选 {'/'.join(BACKEND_IDS)}")
    runtime = config_data.setdefault("runtime", {})
    if not isinstance(runtime, dict):
        runtime = {}
        config_data["runtime"] = runtime
    runtime["backend"] = backend_norm
    vllm_raw = runtime.setdefault("vllm", {})
    if not isinstance(vllm_raw, dict):
        vllm_raw = {}
        runtime["vllm"] = vllm_raw
    if vllm_updates:
        allowed = {
            "python", "binary", "model", "host", "port", "api_key", "served_model_name", "dtype",
            "tensor_parallel_size", "pipeline_parallel_size", "gpu_memory_utilization",
            "max_model_len", "max_num_seqs", "trust_remote_code", "enforce_eager",
            "quantization", "download_dir", "extra_args", "env", "log_dir",
            "startup_timeout_s", "stop_timeout_s", "auto_restart", "enabled",
        }
        for key, value in vllm_updates.items():
            if key in allowed and value is not None:
                vllm_raw[key] = value

    llama_raw = config_data.setdefault("llama", {})
    if not isinstance(llama_raw, dict):
        llama_raw = {}
        config_data["llama"] = llama_raw
    if backend_norm == "cpu":
        llama_raw["profile"] = "cpu-only"
        llama_raw["enabled"] = True
    elif backend_norm in ("cuda", "vulkan"):
        if str(llama_raw.get("profile") or "") in ("", "cpu-only"):
            llama_raw["profile"] = "balanced"
        llama_raw["enabled"] = True
    elif backend_norm == "vllm":
        vllm_raw["enabled"] = True

    runtime_cfg = RuntimeConfig.from_dict(runtime, base_dir=base_dir, workspace=workspace)
    llama_cfg = hl.LlamaRuntimeConfig.from_dict(llama_raw, base_dir=base_dir, workspace=workspace)

    applied: Dict[str, Any] = {"applied": False, "reason": "apply_agent 已关闭"}
    if runtime_cfg.apply_agent and backend_norm != "auto":
        applied = _apply_agent_for_backend(config_data, backend_norm, llama_cfg=llama_cfg, runtime_cfg=runtime_cfg)
    return {
        "backend": backend_norm,
        "profile": str(llama_raw.get("profile") or ""),
        "agent": applied,
    }


def _write_config_file(config_path: Path, data: Dict[str, Any]) -> None:
    tmp = config_path.with_suffix(config_path.suffix + ".tmp")
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, config_path)


# ---------------------------------------------------------------------------
# vLLM 服务管理
# ---------------------------------------------------------------------------


class VllmError(RuntimeError):
    pass


class VllmServerManager:
    """托管 ``vllm serve`` 子进程，并按 llama-server 状态机风格暴露 status/start/stop/logs。"""

    def __init__(self, config: VllmConfig, *, probe_info: Optional[Dict[str, Any]] = None) -> None:
        self.config = config
        self._lock = threading.RLock()
        self._proc: Optional[subprocess.Popen] = None
        self._probe_info = probe_info or {}
        self.log_dir = Path(config.log_dir).expanduser()
        self.log_file = self.log_dir / "vllm-server.log"
        self.state_file = self.log_dir / "state.json"
        self._restarts = 0

    # ---- 状态读写 ----
    def _ensure_dir(self) -> None:
        try:
            self.log_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass

    def _read_state(self) -> Dict[str, Any]:
        try:
            data = json.loads(self.state_file.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write_state(self, state: Dict[str, Any]) -> None:
        self._ensure_dir()
        tmp = self.state_file.with_suffix(".json.tmp")
        try:
            tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, self.state_file)
        except OSError:
            pass

    def _clear_state(self) -> None:
        try:
            self.state_file.unlink()
        except OSError:
            pass

    def _current_pid(self) -> int:
        state = self._read_state()
        pid = _as_int(state.get("pid"), 0)
        if pid and _pid_alive(pid):
            return pid
        return 0

    # ---- 健康检查 ----
    def _health(self, host: str, port: int, timeout: float = 2.0) -> Dict[str, Any]:
        probe_host = hl._probe_host(host) or host
        base = f"http://{probe_host}:{int(port)}"
        health = _http_get_json(base + "/health", timeout=timeout)
        if health.get("http_status") == 200:
            return {"reachable": True, "http_status": 200, "url": base + "/health", "data": health.get("data") or {}}
        models = _http_get_json(base + "/v1/models", api_key=self.config.api_key, timeout=timeout)
        if models.get("http_status") == 200:
            return {"reachable": True, "http_status": 200, "url": base + "/v1/models", "data": models.get("data") or {}}
        return {
            "reachable": bool(health.get("reachable") or models.get("reachable")),
            "http_status": int(health.get("http_status") or 0),
            "url": base + "/health",
            "error": health.get("error") or models.get("error") or "",
        }

    def _served_models(self, host: str, port: int, timeout: float = 2.0) -> List[str]:
        probe_host = hl._probe_host(host) or host
        data = _http_get_json(f"http://{probe_host}:{int(port)}/v1/models", api_key=self.config.api_key, timeout=timeout)
        out: List[str] = []
        for item in ((data.get("data") or {}).get("data") or []):
            if isinstance(item, dict) and item.get("id"):
                out.append(str(item["id"]))
        return out

    def status(self, *, probe: bool = True) -> Dict[str, Any]:
        state = self._read_state()
        pid = self._current_pid()
        running = bool(pid)
        host = str(state.get("host") or self.config.host)
        port = _as_int(state.get("port"), self.config.port) or self.config.port
        health: Dict[str, Any] = {}
        served: List[str] = []
        if running and probe:
            health = self._health(host, port, timeout=2.0)
            if health.get("http_status") == 200:
                served = self._served_models(host, port, timeout=2.0)
        if not running:
            phase = "failed" if state.get("last_error") else "stopped"
        elif not probe:
            phase = "running"
        elif health.get("http_status") == 200:
            phase = "running"
        elif health.get("reachable"):
            phase = "starting"
        else:
            phase = "unresponsive"
        started_at = state.get("started_at")
        return {
            "ok": True,
            "backend": "vllm",
            "phase": phase,
            "running": running,
            "pid": pid or None,
            "host": host,
            "port": port,
            "base_url": f"http://{hl._probe_host(host) or host}:{port}/v1",
            "model": state.get("model") or self.config.model,
            "alias": state.get("alias") or self.config.served_model_name or self.config.public_model_name(),
            "profile": "vllm",
            "served_models": served,
            "health": health,
            "started_at": started_at,
            "uptime_s": round(time.time() - float(started_at or time.time()), 1) if running else 0,
            "command": state.get("command") or "",
            "log_file": str(self.log_file),
            "restarts": self._restarts,
            "auto_restart": self.config.auto_restart,
            "last_error": state.get("last_error") or "",
            "config": self.config.to_public(),
        }

    def _wait_ready(self, proc: subprocess.Popen, host: str, port: int, deadline: float) -> str:
        while time.time() < deadline:
            if proc.poll() is not None:
                return "exited"
            health = self._health(host, port, timeout=1.5)
            if health.get("http_status") == 200:
                return "running"
            time.sleep(0.5)
        if proc.poll() is not None:
            return "exited"
        return "timeout"

    def _popen_env(self) -> Dict[str, str]:
        env = os.environ.copy()
        env.update({str(k): str(v) for k, v in (self.config.env or {}).items()})
        env.setdefault("PYTHONUNBUFFERED", "1")
        return env

    def start(
        self,
        *,
        model: Optional[str] = None,
        host: Optional[str] = None,
        port: Optional[int] = None,
        wait: bool = True,
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        with self._lock:
            existing_pid = self._current_pid()
            if existing_pid:
                state = self.status(probe=True)
                state["already_running"] = True
                return state
            cfg = self.config
            if model:
                cfg.model = str(model)
            if host:
                cfg.host = str(host)
            if port:
                cfg.port = int(port)
            if not cfg.model:
                raise VllmError("未配置 vLLM 模型：请设置 runtime.vllm.model（Hugging Face 模型 id 或本地模型路径）")
            if not self._probe_info:
                self._probe_info = probe_vllm_runtime(cfg, probe=True)
            if self._probe_info.get("installed"):
                if cfg.python == "" and self._probe_info.get("kind") == "python":
                    cfg.python = str(self._probe_info.get("python") or "")
                if cfg.binary == "" and self._probe_info.get("kind") == "binary":
                    cfg.binary = str(self._probe_info.get("binary") or "")
            argv, warnings = build_vllm_argv(cfg, self._probe_info)
            use_host = str(cfg.host or DEFAULT_VLLM_HOST)
            use_port = int(cfg.port or DEFAULT_VLLM_PORT)
            self._ensure_dir()
            now = time.time()
            command = " ".join(redact_vllm_argv(argv))
            header = f"\n===== Z-AgentHub vllm start {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n$ {command}\n"
            try:
                with self.log_file.open("a", encoding="utf-8", errors="replace") as log_fp:
                    log_fp.write(header)
                    log_fp.flush()
                    creationflags = 0
                    if os.name == "nt":
                        creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
                    proc = subprocess.Popen(
                        argv,
                        stdin=subprocess.DEVNULL,
                        stdout=log_fp,
                        stderr=subprocess.STDOUT,
                        cwd=str(self.log_dir),
                        env=self._popen_env(),
                        creationflags=creationflags,
                    )
            except OSError as exc:
                raise VllmError(f"启动 vLLM 失败：{exc}") from exc
            self._proc = proc
            state = {
                "pid": proc.pid,
                "host": use_host,
                "port": use_port,
                "model": cfg.model,
                "alias": cfg.public_model_name(),
                "profile": "vllm",
                "command": command,
                "argv": redact_vllm_argv(argv),
                "started_at": now,
                "status": "starting",
                "last_error": "",
            }
            self._write_state(state)
            if not wait:
                result = self.status(probe=False)
                result["warnings"] = warnings
                result["command"] = command
                return result
            ready_timeout = float(timeout if timeout is not None else cfg.startup_timeout_s)
            deadline = time.time() + max(1.0, ready_timeout)
            phase = self._wait_ready(proc, use_host, use_port, deadline)
            if phase == "running":
                state["status"] = "running"
                self._write_state(state)
                result = self.status(probe=True)
                result["already_running"] = False
                result["warnings"] = warnings
                result["command"] = command
                return result
            code = proc.poll()
            if code is None:
                _terminate_pid(proc.pid, cfg.stop_timeout_s)
                code = proc.poll()
            tail = _tail_file(self.log_file, 30)
            error = f"vLLM 启动失败（退出码 {code}，等待 {ready_timeout:.0f}s 未通过 /health）"
            state.update({"status": "failed", "pid": 0, "last_error": error, "exit_code": code, "log_tail": tail[-12:]})
            self._write_state(state)
            self._proc = None
            return {
                "ok": False,
                "backend": "vllm",
                "phase": "failed",
                "running": False,
                "error": error,
                "exit_code": code,
                "log_tail": tail[-20:],
                "command": command,
                "warnings": warnings,
            }

    def stop(self, *, timeout: Optional[float] = None) -> Dict[str, Any]:
        with self._lock:
            state = self._read_state()
            pid = self._current_pid() or _as_int(state.get("pid"), 0)
            was_running = bool(pid and _pid_alive(pid))
            if not was_running:
                self._proc = None
                if state.get("status") == "failed":
                    return {"ok": True, "stopped": False, "message": "vLLM 当前未在运行", "status": self.status(probe=False)}
                self._clear_state()
                return {"ok": True, "stopped": False, "message": "vLLM 当前未在运行", "status": self.status(probe=False)}
            stop_timeout = float(timeout if timeout is not None else self.config.stop_timeout_s)
            terminated = _terminate_pid(pid, stop_timeout)
            if terminated:
                self._proc = None
                self._clear_state()
            return {
                "ok": terminated,
                "stopped": terminated,
                "pid": pid,
                "message": "已停止" if terminated else f"无法在 {stop_timeout:.0f}s 内结束进程 {pid}",
                "status": self.status(probe=False),
            }

    def restart(self, *, model: Optional[str] = None, wait: bool = True, timeout: Optional[float] = None) -> Dict[str, Any]:
        self.stop()
        self._restarts += 1
        return self.start(model=model, wait=wait, timeout=timeout)

    def logs(self, lines: int = 200) -> Dict[str, Any]:
        try:
            total = self.log_file.stat().st_size
        except OSError:
            total = 0
        return {
            "ok": True,
            "backend": "vllm",
            "log_file": str(self.log_file),
            "bytes": total,
            "lines": _tail_file(self.log_file, max(1, min(int(lines or 200), 5000))),
        }


# ---------------------------------------------------------------------------
# 服务层：串联配置、探测与两个 Manager
# ---------------------------------------------------------------------------


class RuntimeBackendService:
    """控制台 / API / 安装向导共用的运行时后端服务对象。"""

    def __init__(self, config: Any, *, config_path: Optional[Path] = None) -> None:
        self.config_path: Optional[Path] = None
        self.base_dir: Optional[str] = None
        self.workspace: Optional[str] = None
        self._raw: Dict[str, Any] = {}
        self.runtime: RuntimeConfig = RuntimeConfig()
        self._load_from(config, config_path=config_path)
        self._managers: Dict[str, Any] = {}

    # ---- 配置 ----
    def _load_from(self, config: Any, *, config_path: Optional[Path] = None) -> None:
        raw: Dict[str, Any] = {}
        base_dir: Optional[str] = None
        workspace: Optional[str] = None
        if isinstance(config, dict):
            raw = config
        else:
            try:
                raw = dict(getattr(config, "raw", None) or {})
                base_dir = str(getattr(config, "base_dir", "") or "") or None
                workspace = str(getattr(config, "workspace", "") or "") or None
                cfg_path = getattr(config, "path", None)
                if config_path is None and cfg_path:
                    config_path = Path(str(cfg_path))
            except Exception:
                raw = {}
        self._raw = raw
        self.base_dir = base_dir
        self.workspace = workspace
        if config_path is not None:
            self.config_path = Path(str(config_path))
        rt_raw = raw.get("runtime") if isinstance(raw.get("runtime"), dict) else {}
        self.runtime = RuntimeConfig.from_dict(rt_raw, base_dir=base_dir, workspace=workspace)
        self._managers = {}

    def reload_from_config(self, config: Any, *, config_path: Optional[Path] = None) -> None:
        self._load_from(config, config_path=config_path)

    def _llama_raw(self) -> Dict[str, Any]:
        raw = self._raw.get("llama")
        return dict(raw) if isinstance(raw, dict) else {}

    def _runtime_raw(self) -> Dict[str, Any]:
        raw = self._raw.get("runtime")
        return dict(raw) if isinstance(raw, dict) else {}

    def llama_manager(self, backend: Optional[str] = None) -> hl.LlamaServerManager:
        backend = str(backend or self.runtime.backend or "auto")
        if backend == "auto":
            backend = _pick_llama_backend_for_auto(
                self.runtime, self._llama_raw(), base_dir=self.base_dir, workspace=self.workspace, probe=False
            )
        key = f"llama:{backend}"
        mgr = self._managers.get(key)
        if mgr is not None:
            return mgr
        llama_cfg = hl.LlamaRuntimeConfig.from_dict(self._llama_raw(), base_dir=self.base_dir, workspace=self.workspace)
        if backend == "cpu":
            cpu_bin, _ = resolve_cpu_binary(self.runtime, self._llama_raw(), base_dir=self.base_dir, workspace=self.workspace)
            if cpu_bin:
                llama_cfg.binary = cpu_bin
            if llama_cfg.profile not in llama_cfg.profiles:
                llama_cfg.profile = "cpu-only"
        elif backend == "cuda":
            cuda_bin, _ = resolve_cuda_binary(self.runtime, self._llama_raw(), base_dir=self.base_dir, workspace=self.workspace, probe=False)
            if cuda_bin:
                llama_cfg.binary = cuda_bin
            if llama_cfg.profile in ("", "cpu-only"):
                llama_cfg.profile = "balanced"
        elif backend == "vulkan":
            vk_bin, _ = resolve_vulkan_binary(self.runtime, self._llama_raw(), base_dir=self.base_dir, workspace=self.workspace, probe=False)
            if vk_bin:
                llama_cfg.binary = vk_bin
            if llama_cfg.profile in ("", "cpu-only"):
                llama_cfg.profile = "balanced"
        mgr = hl.LlamaServerManager(llama_cfg)
        self._managers[key] = mgr
        return mgr

    def vllm_manager(self, *, probe: bool = False) -> VllmServerManager:
        key = "vllm"
        mgr = self._managers.get(key)
        if mgr is not None:
            return mgr
        probe_info = None
        if probe:
            probe_info = probe_vllm_runtime(self.runtime.vllm, probe=True)
        mgr = VllmServerManager(self.runtime.vllm, probe_info=probe_info)
        self._managers[key] = mgr
        return mgr

    # ---- 查询 ----
    def backends(self, *, probe: bool = True) -> Dict[str, Any]:
        return detect_backends(
            self._raw,
            probe=probe,
            base_dir=self.base_dir,
            workspace=self.workspace,
        )

    def status(self, *, probe: bool = True) -> Dict[str, Any]:
        report = self.backends(probe=probe)
        selected = report.get("selected") or "auto"
        effective = report.get("effective") or ""
        llama_backend = effective if effective in ("cpu", "cuda", "vulkan") else "cpu"
        llama_status = self.llama_manager(llama_backend).status(probe=probe)
        llama_status["backend"] = llama_backend
        vllm_status = self.vllm_manager().status(probe=probe)
        active_status = vllm_status if selected == "vllm" else llama_status
        running = any(bool(st.get("running")) for st in (llama_status, vllm_status))
        return {
            **report,
            "running": running,
            "phase": active_status.get("phase", "stopped"),
            "active": {
                "backend": selected,
                "effective": effective,
                "status": active_status,
            },
            "services": {
                "llama": llama_status,
                "vllm": vllm_status,
            },
        }

    # ---- 写配置 ----
    def _persist(self, mutate) -> Dict[str, Any]:
        if self.config_path is None:
            raise VllmError("当前运行时没有绑定配置文件，无法保存后端选择")
        if self.config_path.exists():
            try:
                disk = json.loads(self.config_path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise VllmError(f"读取 Hub 配置失败：{exc}") from exc
            if not isinstance(disk, dict):
                raise VllmError("Hub 配置根节点必须是 JSON 对象")
        else:
            disk = {}
        info = mutate(disk)
        _write_config_file(self.config_path, disk)
        self._raw = disk
        rt_raw = disk.get("runtime") if isinstance(disk.get("runtime"), dict) else {}
        self.runtime = RuntimeConfig.from_dict(rt_raw, base_dir=self.base_dir, workspace=self.workspace)
        self._managers = {}
        return info

    def select(self, backend: str, *, vllm: Optional[Dict[str, Any]] = None, probe: bool = True) -> Dict[str, Any]:
        backend_norm = str(backend or "").strip().lower()
        if backend_norm not in BACKEND_IDS:
            raise ValueError(f"不支持的运行时后端：{backend}；可选 {'/'.join(BACKEND_IDS)}")

        def _mutate(disk: Dict[str, Any]) -> Dict[str, Any]:
            return apply_backend_selection(
                disk,
                backend_norm,
                vllm_updates=vllm,
                base_dir=self.base_dir,
                workspace=self.workspace,
            )

        info = self._persist(_mutate)
        result = self.status(probe=probe)
        result["selection"] = info
        result["saved"] = True
        return result

    # ---- 生命周期 ----
    def start(
        self,
        *,
        backend: Optional[str] = None,
        model: Optional[str] = None,
        wait: bool = True,
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        report = self.backends(probe=True)
        effective = str(backend or "").strip().lower() or report.get("effective") or ""
        if effective not in ("cpu", "cuda", "vulkan", "vllm"):
            raise VllmError("没有可用的运行时后端：请先安装 llama.cpp 或 vLLM，或检查 runtime 配置")
        entry = next((b for b in report.get("backends") or [] if b.get("id") == effective), None)
        if entry is not None and not entry.get("available"):
            if effective == "cuda":
                raise VllmError(f"CUDA 后端不可用：{entry.get('detail') or entry.get('status')}")
            raise VllmError(f"{effective} 后端不可用：{entry.get('detail') or entry.get('status')}")
        if effective == "vllm":
            mgr = self.vllm_manager(probe=True)
            try:
                result = mgr.start(model=model, wait=wait, timeout=timeout)
            except VllmError:
                raise
            except Exception as exc:  # pragma: no cover - 兜底
                raise VllmError(f"启动 vLLM 失败：{exc}") from exc
        else:
            mgr = self.llama_manager(effective)
            try:
                result = mgr.start(model=model, wait=wait, timeout=timeout)
            except Exception as exc:
                raise VllmError(str(exc)) from exc
        if isinstance(result, dict) and result.get("phase") == "failed":
            result.setdefault("ok", False)
            result.setdefault("error", result.get("last_error") or "启动失败")
        status = self.status(probe=bool(wait and result.get("phase") == "running"))
        return {"ok": bool(result.get("ok", True)) and result.get("phase") != "failed", "backend": effective, "start": result, "status": status}

    def stop(self, *, backend: Optional[str] = None, timeout: Optional[float] = None) -> Dict[str, Any]:
        selected = str(backend or "").strip().lower() or self.runtime.backend
        stopped: Dict[str, Any] = {}
        # llama.cpp 的 CPU / CUDA / Vulkan 共用同一状态文件，停一次即可；vLLM 单独停。
        llama_mgr = self.llama_manager(selected if selected in ("cuda", "vulkan") else "cpu")
        stopped["llama"] = llama_mgr.stop(timeout=timeout)
        stopped["vllm"] = self.vllm_manager().stop(timeout=timeout)
        ok = True
        for res in stopped.values():
            if isinstance(res, dict) and res.get("ok") is False:
                ok = False
        return {"ok": ok, "backend": selected, "stopped": stopped, "status": self.status(probe=True)}

    def restart(self, *, model: Optional[str] = None, wait: bool = True, timeout: Optional[float] = None) -> Dict[str, Any]:
        self.stop()
        return self.start(model=model, wait=wait, timeout=timeout)

    def logs(self, *, lines: int = 200, backend: Optional[str] = None) -> Dict[str, Any]:
        selected = str(backend or "").strip().lower() or self.runtime.backend
        if selected == "vllm":
            return self.vllm_manager().logs(lines=lines)
        return self.llama_manager("cuda" if selected == "cuda" else "cpu").logs(lines=lines)


# ---------------------------------------------------------------------------
# API 路由
# ---------------------------------------------------------------------------


def _query_bool(query: Dict[str, List[str]], key: str, default: bool) -> bool:
    values = query.get(key)
    if not values:
        return default
    return _as_bool(values[0], default)


def _query_int(query: Dict[str, List[str]], key: str, default: int) -> int:
    values = query.get(key)
    if not values:
        return default
    return _as_int(values[0], default)


def handle_runtime_api(
    service: Any,
    method: str,
    subparts: Sequence[str],
    query: Dict[str, List[str]],
    body: Optional[Dict[str, Any]],
) -> Tuple[int, Dict[str, Any]]:
    """处理 ``/api/runtime/*``：GET backends|status|logs|config；POST select|start|stop|restart。"""
    if not isinstance(service, RuntimeBackendService):
        service = RuntimeBackendService(service)
    method = str(method or "GET").upper()
    sub = str(subparts[0]).lower() if subparts else ""
    payload = body if isinstance(body, dict) else {}

    if method == "GET":
        if sub == "backends":
            return 200, service.backends(probe=_query_bool(query, "probe", True))
        if sub == "status":
            return 200, service.status(probe=_query_bool(query, "probe", True))
        if sub == "logs":
            lines = _query_int(query, "lines", 160)
            return 200, service.logs(lines=lines)
        if sub == "config":
            return 200, {"ok": True, "runtime": service.runtime.to_public()}
        return 404, {"ok": False, "error": f"未知的 runtime 接口：GET /api/runtime/{sub}"}

    if method == "POST":
        try:
            if sub == "select":
                backend = payload.get("backend")
                if not backend:
                    return 400, {"ok": False, "error": "缺少参数 backend（auto/cpu/cuda/vllm）"}
                vllm_updates = payload.get("vllm") if isinstance(payload.get("vllm"), dict) else None
                probe = bool(payload.get("probe", True))
                data = service.select(str(backend), vllm=vllm_updates, probe=probe)
                return 200, data
            if sub == "start":
                backend = payload.get("backend")
                model = payload.get("model") or None
                wait = bool(payload.get("wait", True))
                timeout = payload.get("timeout")
                timeout_f = float(timeout) if timeout not in (None, "") else None
                return 200, service.start(backend=backend, model=model, wait=wait, timeout=timeout_f)
            if sub == "stop":
                backend = payload.get("backend")
                timeout = payload.get("timeout")
                timeout_f = float(timeout) if timeout not in (None, "") else None
                return 200, service.stop(backend=backend, timeout=timeout_f)
            if sub == "restart":
                model = payload.get("model") or None
                wait = bool(payload.get("wait", True))
                timeout = payload.get("timeout")
                timeout_f = float(timeout) if timeout not in (None, "") else None
                return 200, service.restart(model=model, wait=wait, timeout=timeout_f)
        except ValueError as exc:
            return 400, {"ok": False, "error": str(exc)}
        except VllmError as exc:
            return 409, {"ok": False, "error": str(exc)}
        except Exception as exc:
            return 500, {"ok": False, "error": str(exc)}
        return 404, {"ok": False, "error": f"未知的 runtime 接口：POST /api/runtime/{sub}"}

    return 405, {"ok": False, "error": "Method Not Allowed"}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _load_hub_config(config_path: str):
    import hub_config  # 延迟导入，避免 hub_config <-> hub_runtime_backends 循环
    return hub_config.HubConfig.load(config_path)


def _cli_main(argv: Optional[Sequence[str]] = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Z-AgentHub 推理运行时后端（auto / cpu / cuda / vulkan / vllm）")
    parser.add_argument("--config", default="z_agenthub.json", help="Hub 配置文件路径")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    # 允许 --config / --json 放在子命令之后（default=SUPPRESS 避免覆盖子命令之前的值）
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="command")

    p_backends = sub.add_parser("backends", parents=[common], help="探测各后端可用性")
    p_backends.add_argument("--no-probe", action="store_true", help="跳过可执行文件探测")

    p_select = sub.add_parser("select", parents=[common], help="选择并写回运行时后端")
    p_select.add_argument("backend", choices=list(BACKEND_IDS))
    p_select.add_argument("--vllm-model", default="")
    p_select.add_argument("--vllm-python", default="")
    p_select.add_argument("--vllm-port", type=int, default=0)
    p_select.add_argument("--cuda-binary", default="")
    p_select.add_argument("--cpu-binary", default="")
    p_select.add_argument("--vulkan-binary", default="")
    p_select.add_argument("--no-probe", action="store_true")

    p_status = sub.add_parser("status", parents=[common], help="查看运行时状态")
    p_status.add_argument("--no-probe", action="store_true")

    p_start = sub.add_parser("start", parents=[common], help="启动当前后端")
    p_start.add_argument("--model", default="")
    p_start.add_argument("--no-wait", action="store_true")

    sub.add_parser("stop", parents=[common], help="停止当前后端")
    sub.add_parser("restart", parents=[common], help="重启当前后端")
    p_logs = sub.add_parser("logs", parents=[common], help="查看后端日志")
    p_logs.add_argument("--lines", type=int, default=160)

    args = parser.parse_args(argv)
    command = args.command or "status"
    try:
        cfg = _load_hub_config(args.config)
    except Exception as exc:
        print(f"读取配置失败：{exc}", file=sys.stderr)
        return 2
    service = RuntimeBackendService(cfg, config_path=Path(args.config))
    code = 0
    result: Dict[str, Any]
    try:
        if command == "backends":
            result = service.backends(probe=not args.no_probe)
        elif command == "select":
            vllm_updates: Dict[str, Any] = {}
            if args.vllm_model:
                vllm_updates["model"] = args.vllm_model
            if args.vllm_python:
                vllm_updates["python"] = args.vllm_python
            if args.vllm_port:
                vllm_updates["port"] = args.vllm_port
            result = service.select(args.backend, vllm=vllm_updates or None, probe=not args.no_probe)
            if args.cuda_binary or args.cpu_binary or args.vulkan_binary:
                disk = json.loads(Path(args.config).read_text(encoding="utf-8"))
                rt = disk.setdefault("runtime", {})
                if args.cuda_binary:
                    rt["cuda_binary"] = args.cuda_binary
                if args.cpu_binary:
                    rt["cpu_binary"] = args.cpu_binary
                if args.vulkan_binary:
                    rt["vulkan_binary"] = args.vulkan_binary
                _write_config_file(Path(args.config), disk)
                service.reload_from_config(_load_hub_config(args.config), config_path=Path(args.config))
                result = service.status(probe=not args.no_probe)
        elif command == "status":
            result = service.status(probe=not args.no_probe)
        elif command == "start":
            result = service.start(model=args.model or None, wait=not args.no_wait)
            if not result.get("ok", True):
                code = 1
        elif command == "stop":
            result = service.stop()
        elif command == "restart":
            result = service.restart()
            if not result.get("ok", True):
                code = 1
        elif command == "logs":
            result = service.logs(lines=args.lines)
        else:
            parser.print_help()
            return 2
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False) if args.json else f"错误：{exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        if command == "backends":
            print(f"当前选择：{result.get('selected')}    生效后端：{result.get('effective') or '（无）'}")
            for b in result.get("backends") or []:
                mark = "[x]" if b.get("selected") else "[ ]"
                avail = "可用" if b.get("available") else ("不可用")
                print(f"  {mark} {b['id']:<5} {avail:<4} {b.get('detail') or ''}")
        elif command in ("status",):
            print(f"选择：{result.get('selected')}    生效：{result.get('effective') or '（无）'}    运行：{'是' if result.get('running') else '否'}    阶段：{result.get('phase')}")
            for name, st in (result.get("services") or {}).items():
                print(f"  [{name}] {st.get('phase')} {st.get('base_url') or ''} {st.get('last_error') or ''}")
        elif command == "logs":
            print(result.get("lines") or "")
        else:
            status = result.get("status") if isinstance(result.get("status"), dict) else {}
            print(f"后端：{result.get('backend') or status.get('selected')}    阶段：{status.get('phase') or result.get('phase') or 'ok'}")
            if result.get("error"):
                print(f"错误：{result['error']}")
    return code


if __name__ == "__main__":  # pragma: no cover
    sys.exit(_cli_main())