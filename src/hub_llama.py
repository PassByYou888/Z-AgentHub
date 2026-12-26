# -*- coding: utf-8 -*-
"""llama.cpp 本地运行时托管与参数规划（Z-AgentHub 后台子系统）。

本模块把「用命令行启动 llama.cpp 的 llama-server」这件事拆成可验证、可规划、
可复用的几层，全部只依赖 Python 标准库：

1. 参数目录：完整沿用 :mod:`llama_options` 的 282 个 llama-server 选项（类型、
   枚举、环境变量、默认值、中文摘要、弃用/已移除/敏感标记），并支持
   LM Studio / Ollama / llama-cpp-python / vLLM 生态参数名翻译。
2. 模型识别：纯 Python 解析 GGUF 头部与元数据（层数、注意力头、KV 头、上下文、
   MoE 专家数、量化类型、视觉投影等），不依赖 llama.cpp 进程。
3. 资源估算：按权重体积与 KV 缓存公式估算显存/内存占用，给出可全量卸载、
   最大上下文、MoE 专家放 CPU 等建议。
4. 命令规划：默认配置 < 预设档位 < 模型条目 < 显式覆盖，逐层合并后做类型校验、
   互斥检查与版本兼容检查（对照本机 llama-server --help 判断不支持的选项），
   输出 argv、可读命令（敏感值打码）、估算与警告。
5. 进程托管：启动 / 停止 / 重启 / 健康检查 / 状态持久化 / 日志尾部 / 可选自动拉起，
   进程与 Hub 解耦（Hub 重启后可接管正在运行的 llama-server）。
6. 后台 API：:func:`handle_llama_api` 提供给 hub_server 的 ``/api/llama/*`` 路由。
"""
from __future__ import annotations

import atexit
import json
import os
import platform
import re
import shlex
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

try:  # 包内导入
    from llama_options import (
        CATALOG,
        CATEGORY_LABELS,
        CATEGORY_ORDER,
        COMPAT_ALIASES,
        COMPAT_NOTES,
        ENV_INDEX,
        HELP_BASELINE,
        LlamaOption,
        catalog_public,
        get_option,
        resolve_option_name,
    )
    from llama_request_params import compat_table
except ImportError:  # 脚本目录直接运行
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from llama_options import (  # type: ignore
        CATALOG,
        CATEGORY_LABELS,
        CATEGORY_ORDER,
        COMPAT_ALIASES,
        COMPAT_NOTES,
        ENV_INDEX,
        HELP_BASELINE,
        LlamaOption,
        catalog_public,
        get_option,
        resolve_option_name,
    )
    from llama_request_params import compat_table  # type: ignore

__all__ = [
    "LlamaError",
    "LlamaConfigError",
    "GgufError",
    "GgufModelInfo",
    "LlamaRuntimeConfig",
    "PRESETS",
    "PRESET_LABELS",
    "read_gguf_metadata",
    "scan_models",
    "resolve_model_target",
    "probe_hardware",
    "probe_binary",
    "resolve_binary",
    "translate_compat",
    "estimate_memory",
    "build_plan",
    "build_argv",
    "render_command",
    "LlamaServerManager",
    "manager_from_hub_config",
    "handle_llama_api",
]

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8080
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", "0:0:0:0:0:0:0:1"}
DEFAULT_STARTUP_TIMEOUT_S = 120
DEFAULT_STOP_TIMEOUT_S = 10
MIB = 1024 * 1024
GIB = 1024 * MIB

# KV 缓存元素字节数（按 llama.cpp 量化块折算成每元素平均字节）
KV_TYPE_BYTES: Dict[str, float] = {
    "f32": 4.0,
    "f16": 2.0,
    "bf16": 2.0,
    "f8_e4m3": 1.0,
    "q8_0": 34 / 32,
    "q4_0": 18 / 32,
    "q4_1": 20 / 32,
    "iq4_nl": 18 / 32,
    "q5_0": 22 / 32,
    "q5_1": 24 / 32,
}

# GGUF general.file_type 到可读量化名
GGUF_FILE_TYPES: Dict[int, str] = {
    0: "F32", 1: "F16", 2: "Q4_0", 3: "Q4_1", 7: "Q8_0", 8: "Q5_0", 9: "Q5_1",
    10: "Q2_K", 11: "Q3_K_S", 12: "Q3_K_M", 13: "Q3_K_L", 14: "Q4_K_S",
    15: "Q4_K_M", 16: "Q5_K_S", 17: "Q5_K_M", 18: "Q6_K", 19: "IQ2_XXS",
    20: "IQ2_XS", 21: "Q2_K_S", 22: "IQ3_XS", 23: "IQ3_XXS", 24: "IQ1_S",
    25: "IQ4_NL", 26: "IQ3_S", 27: "IQ3_M", 28: "IQ2_S", 29: "IQ2_M",
    30: "IQ4_XS", 31: "IQ1_M", 32: "BF16", 36: "TQ1_0", 37: "TQ2_0",
}

# 预设档位：值使用 llama.cpp 规范选项名（去掉 -- 也可，builder 会解析）
PRESETS: Dict[str, Dict[str, Any]] = {
    "balanced": {
        "--flash-attn": "auto",
        "--fit": "on",
        "--gpu-layers": "auto",
    },
    "max-speed": {
        "--flash-attn": "on",
        "--fit": "on",
        "--gpu-layers": "auto",
        "--batch-size": 4096,
        "--ubatch-size": 1024,
        "--cache-prompt": True,
        "--cache-reuse": 256,
        "--parallel": 1,
    },
    "low-vram": {
        "--fit": "on",
        "--fit-target": 1024,
        "--gpu-layers": "auto",
        "--flash-attn": "auto",
        "--ctx-size": 4096,
        "--batch-size": 1024,
        "--ubatch-size": 256,
        "--cache-type-k": "q8_0",
        "--cache-type-v": "q8_0",
        "--kv-unified": True,
    },
    "cpu-only": {
        "--device": "none",
        "--gpu-layers": 0,
        "--flash-attn": "off",
        "--mmproj-offload": False,
        "--threads": "auto",
        "--threads-batch": "auto",
    },
    "long-context": {
        "--flash-attn": "on",
        "--cache-type-k": "q8_0",
        "--cache-type-v": "q8_0",
        "--ctx-size": 32768,
    },
    "vision": {
        "--mmproj-auto": True,
        "--mmproj-offload": True,
        "--image-min-tokens": 1024,
        "--image-max-tokens": 4096,
    },
    "embedding": {
        "--embedding": True,
        "--pooling": "mean",
        "--batch-size": 2048,
        "--ubatch-size": 2048,
        "--embd-normalize": 2,
    },
    "rerank": {
        "--rerank": True,
        "--batch-size": 2048,
        "--ubatch-size": 2048,
    },
    "thinking-off": {
        "--jinja": True,
        "--chat-template-kwargs": '{"enable_thinking": false}',
    },
    "router": {
        "--models-dir": "auto",
        "--models-max": 3,
        "--models-autoload": True,
    },
    "hardened": {
        "--cors-origins": "localhost",
        "--ui": False,
        "--ui-mcp-proxy": False,
    },
}

PRESET_LABELS: Dict[str, str] = {
    "balanced": "均衡：Flash Attention 自动 + 自动适配显存 + 自动 GPU 层数（默认）",
    "max-speed": "速度优先：更大批处理、开启提示词缓存与 KV 复用",
    "low-vram": "低显存：自动适配 + 预留 1 GiB + q8_0 KV + 4K 上下文",
    "cpu-only": "纯 CPU：不卸载任何层、关闭 Flash Attention、按核数开线程",
    "long-context": "长上下文：Flash Attention + q8_0 KV + 32K 上下文",
    "vision": "视觉：自动加载 mmproj 并卸载到 GPU，设置图片 token 数",
    "embedding": "向量：--embedding + mean 池化 + 大批处理",
    "rerank": "重排：--rerank + 大批处理",
    "thinking-off": "关闭思考：通过 Jinja 模板变量 enable_thinking=false",
    "router": "路由模式：扫描 models-dir，按需加载多个模型",
    "hardened": "安全收敛：CORS 仅本机、关闭内置 Web UI 与 MCP 代理",
}


class LlamaError(RuntimeError):
    """llama 子系统通用异常。"""

    def __init__(self, message: str, *, detail: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(message)
        self.detail = detail or {}


class LlamaConfigError(LlamaError, ValueError):
    """参数/配置错误（HTTP 层映射为 400）。"""


class GgufError(LlamaError):
    """GGUF 文件解析错误。"""


def _dedupe(items: Iterable[str]) -> List[str]:
    seen = set()
    out: List[str] = []
    for item in items:
        key = str(item).lower()
        if key and key not in seen:
            seen.add(key)
            out.append(str(item))
    return out


@dataclass
class LlamaRuntimeConfig:
    """``z_agenthub.json`` 的 ``llama`` 段。"""

    enabled: bool = False
    binary: str = ""
    binary_candidates: List[str] = field(default_factory=list)
    model_dirs: List[str] = field(default_factory=list)
    host: str = DEFAULT_HOST
    port: int = DEFAULT_PORT
    api_key: str = ""
    default_model: str = ""
    profile: str = "balanced"
    profiles: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    models: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    extra_args: List[str] = field(default_factory=list)
    env: Dict[str, str] = field(default_factory=dict)
    path_env: List[str] = field(default_factory=list)
    log_dir: str = ".z_agenthub/llama"
    startup_timeout_s: int = DEFAULT_STARTUP_TIMEOUT_S
    stop_timeout_s: int = DEFAULT_STOP_TIMEOUT_S
    auto_restart: bool = False
    watch_interval_s: float = 5.0

    @classmethod
    def from_dict(
        cls,
        raw: Optional[Dict[str, Any]],
        *,
        base_dir: Optional[str] = None,
        workspace: Optional[str] = None,
    ) -> "LlamaRuntimeConfig":
        data = dict(raw or {})
        base = Path(base_dir or workspace or ".").expanduser()

        def _resolve_path(value: str) -> str:
            if not value:
                return ""
            p = Path(str(value)).expanduser()
            return str(p if p.is_absolute() else (base / p).resolve())

        model_dirs = data.get("model_dirs") or []
        if isinstance(model_dirs, str):
            model_dirs = [model_dirs]
        model_dirs = [_resolve_path(d) for d in model_dirs if str(d).strip()]

        profiles: Dict[str, Dict[str, Any]] = {}
        for name, overrides in (data.get("profiles") or {}).items():
            if isinstance(overrides, dict):
                profiles[str(name)] = dict(overrides)

        models: Dict[str, Dict[str, Any]] = {}
        for name, entry in (data.get("models") or {}).items():
            if isinstance(entry, str):
                entry = {"model": entry}
            if not isinstance(entry, dict):
                continue
            fixed = dict(entry)
            # 兼容 "path" 写法（与模型条目里的 path 一致）
            if not fixed.get("model") and fixed.get("path"):
                fixed["model"] = fixed["path"]
            if fixed.get("model"):
                fixed["model"] = _resolve_path(str(fixed["model"]))
            if fixed.get("mmproj"):
                fixed["mmproj"] = _resolve_path(str(fixed["mmproj"]))
            if fixed.get("shard"):
                fixed["shard"] = _resolve_path(str(fixed["shard"]))
            models[str(name)] = fixed

        env = {str(k): str(v) for k, v in (data.get("env") or {}).items()}
        path_env = [_resolve_path(p) for p in (data.get("path_env") or [])]

        cfg = cls(
            enabled=bool(data.get("enabled", False)),
            binary=_resolve_path(str(data.get("binary") or "")),
            binary_candidates=[_resolve_path(str(p)) for p in (data.get("binary_candidates") or [])],
            model_dirs=model_dirs,
            host=str(data.get("host") or DEFAULT_HOST),
            port=int(data.get("port") or DEFAULT_PORT),
            api_key=str(data.get("api_key") or ""),
            default_model=str(data.get("default_model") or ""),
            profile=str(data.get("profile") or "balanced"),
            profiles=profiles,
            models=models,
            extra_args=[str(a) for a in (data.get("extra_args") or [])],
            env=env,
            path_env=path_env,
            log_dir=_resolve_path(str(data.get("log_dir") or ".z_agenthub/llama")),
            startup_timeout_s=int(data.get("startup_timeout_s") or DEFAULT_STARTUP_TIMEOUT_S),
            stop_timeout_s=int(data.get("stop_timeout_s") or DEFAULT_STOP_TIMEOUT_S),
            auto_restart=bool(data.get("auto_restart", False)),
            watch_interval_s=float(data.get("watch_interval_s") or 5.0),
        )
        if not cfg.default_model and cfg.models:
            cfg.default_model = next(iter(cfg.models))
        # 环境变量覆盖（便于测试与临时切换）
        env_bin = os.environ.get("Z_AGENTHUB_LLAMA_BINARY", "")
        if env_bin and not cfg.binary:
            cfg.binary = env_bin
        env_port = os.environ.get("Z_AGENTHUB_LLAMA_PORT", "")
        if env_port.isdigit():
            cfg.port = int(env_port)
        env_dirs = os.environ.get("Z_AGENTHUB_LLAMA_MODEL_DIRS", "")
        if env_dirs:
            for d in env_dirs.split(os.pathsep):
                if d.strip() and d not in cfg.model_dirs:
                    cfg.model_dirs.append(str(Path(d).expanduser()))
        env_key = os.environ.get("Z_AGENTHUB_LLAMA_API_KEY", "")
        if env_key and not cfg.api_key:
            cfg.api_key = env_key
        return cfg

    def to_public(self) -> Dict[str, Any]:
        return {
            "enabled": self.enabled,
            "binary": self.binary,
            "binary_candidates": list(self.binary_candidates),
            "model_dirs": list(self.model_dirs),
            "host": self.host,
            "port": self.port,
            "api_key": "***" if self.api_key else "",
            "default_model": self.default_model,
            "profile": self.profile,
            "profiles": sorted(self.profiles),
            "models": sorted(self.models),
            "extra_args": list(self.extra_args),
            "env": sorted(self.env),
            "log_dir": self.log_dir,
            "startup_timeout_s": self.startup_timeout_s,
            "stop_timeout_s": self.stop_timeout_s,
            "auto_restart": self.auto_restart,
            "watch_interval_s": self.watch_interval_s,
        }


# ---------------------------------------------------------------------------
# 可执行文件发现与能力探测
# ---------------------------------------------------------------------------

def _candidate_binary_paths(config: LlamaRuntimeConfig) -> List[str]:
    out: List[str] = []
    if config.binary:
        out.append(config.binary)
    out.extend(config.binary_candidates)
    env_bin = os.environ.get("Z_AGENTHUB_LLAMA_BINARY", "")
    if env_bin:
        out.append(env_bin)
    names = ("llama-server.exe", "llama-server") if os.name == "nt" else ("llama-server", "llama-server.exe")
    for name in names:
        found = shutil.which(name)
        if found:
            out.append(found)
    # LM Studio 内置 llama.cpp 运行时（可选兜底，找到即用）
    home = Path.home()
    for base in (home / ".lmstudio" / "extensions" / "backends", home / "Library" / "Application Support" / "LM Studio" / "extensions" / "backends"):
        if base.is_dir():
            for build in sorted(base.iterdir(), reverse=True):
                for name in names:
                    cand = build / name
                    if cand.is_file():
                        out.append(str(cand))
    return _dedupe(out)


def resolve_binary(config: LlamaRuntimeConfig) -> str:
    """按配置、环境变量、PATH、LM Studio 运行时顺序找到 llama-server 可执行文件。"""
    for cand in _candidate_binary_paths(config):
        p = Path(cand).expanduser()
        if p.is_file():
            return str(p)
        found = shutil.which(str(cand))
        if found:
            return found
    return ""


def _binary_path_env(binary: str, config: LlamaRuntimeConfig) -> List[str]:
    """给子进程准备的 PATH 前缀：二进制所在目录 + 配置的 path_env。

    LM Studio 的 CUDA 构建把 cudart/cublas 放在 ``extensions/backends/vendor/*``，
    若检测到该目录结构则一并加入 PATH，避免 0xC0000135（缺 DLL）启动失败。
    """
    paths: List[str] = []
    if binary:
        bdir = Path(binary).resolve().parent
        paths.append(str(bdir))
        backends = bdir.parent
        vendor = backends / "vendor"
        if backends.name == "backends" and vendor.is_dir():
            for sub in sorted(vendor.iterdir()):
                if sub.is_dir():
                    paths.append(str(sub))
    paths.extend(config.path_env)
    return _dedupe(paths)


_BINARY_PROBE_CACHE: Dict[Tuple[str, float, int], Dict[str, Any]] = {}


def _run_capture(argv: Sequence[str], *, env: Optional[Dict[str, str]] = None, timeout: float = 20.0) -> Tuple[int, str]:
    try:
        proc = subprocess.run(
            list(argv),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            timeout=timeout,
            env=env,
        )
        return proc.returncode, (proc.stdout or b"").decode("utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        return -9, "timeout"
    except OSError as exc:
        return -1, str(exc)


def _extract_help_flag_names(help_text: str) -> List[str]:
    """从 --help 文本里提取全部选项名（长短选项、别名与否定形式）。

    帮助文本格式形如 ``-c,    --ctx-size N    description``：选项区与描述区通常由
    两个以上空格或逗号分隔，这里按空白块切分，逐个取前导的 ``-`` 开头 token。
    """
    names: List[str] = []
    for line in help_text.splitlines():
        if not line.startswith("-"):
            continue
        tokens = [t for t in re.split(r"\s{2,}", line.strip()) if t]
        spec_tokens: List[str] = []
        for token in tokens:
            if token.startswith("-"):
                spec_tokens.append(token)
            else:
                break
        for spec in spec_tokens:
            for chunk in spec.split(","):
                word = chunk.strip().split(" ", 1)[0].strip()
                if word.startswith("-") and len(word) > 1:
                    names.append(word)
    return _dedupe(names)


def probe_binary(binary: str, *, config: Optional[LlamaRuntimeConfig] = None) -> Dict[str, Any]:
    """探测 llama-server 版本、支持的选项与设备列表，用于参数版本兼容判断。"""
    if not binary:
        return {"ok": False, "binary": "", "error": "未找到 llama-server 可执行文件"}
    p = Path(binary)
    try:
        stat = p.stat()
        cache_key = (str(p.resolve()), stat.st_mtime, stat.st_size)
    except OSError:
        return {"ok": False, "binary": binary, "error": "可执行文件不存在"}
    if cache_key in _BINARY_PROBE_CACHE:
        return dict(_BINARY_PROBE_CACHE[cache_key])

    env = os.environ.copy()
    extra_path = _binary_path_env(binary, config) if config is not None else [str(p.parent)]
    if extra_path:
        env["PATH"] = os.pathsep.join(extra_path + [env.get("PATH", "")])
        if os.name != "nt":
            # Linux 上内置 CUDA / Vulkan 运行时把 .so 与 llama-server 放在同一目录。
            old_ld = env.get("LD_LIBRARY_PATH", "")
            env["LD_LIBRARY_PATH"] = os.pathsep.join(extra_path + ([old_ld] if old_ld else []))

    code, version_out = _run_capture([binary, "--version"], env=env, timeout=15)
    version = ""
    build = ""
    for line in version_out.splitlines():
        low = line.lower()
        if "version:" in low:
            version = line.split(":", 1)[1].strip()
        elif "built with" in low:
            build = line.strip()
    hcode, help_out = _run_capture([binary, "--help"], env=env, timeout=20)
    help_names = _extract_help_flag_names(help_out) if hcode == 0 else []

    dcode, dev_out = _run_capture([binary, "--list-devices"], env=env, timeout=20)
    devices: List[str] = []
    in_devices = False
    for line in dev_out.splitlines():
        s = line.strip()
        if not s:
            continue
        if "available devices" in s.lower():
            in_devices = True
            continue
        if in_devices:
            if s.startswith(".") or s.startswith("rm") or s.startswith("load_backend") or s.startswith("ggml"):
                continue
            devices.append(s)
    info = {
        "ok": code == 0 and hcode == 0,
        "binary": binary,
        "version": version,
        "build": build,
        "help_option_count": len(help_names),
        "help_options": help_names,
        "devices": devices if dcode == 0 else [],
        "devices_raw": dev_out.strip()[:4000] if dcode != 0 else "",
        "error": "" if (code == 0 and hcode == 0) else (version_out.strip()[:500] or help_out.strip()[:500] or "版本探测失败"),
    }
    _BINARY_PROBE_CACHE[cache_key] = dict(info)
    return info


def _unsupported_for_binary(plan_keys: Sequence[str], probe: Dict[str, Any]) -> List[Dict[str, str]]:
    """对照探测到的 --help 名称，找出当前 llama-server 不认识的选项。"""
    help_names = set(probe.get("help_options") or [])
    if not help_names:
        return []
    out: List[Dict[str, str]] = []
    for key in plan_keys:
        opt = get_option(key)
        if opt is None or opt.deprecated:
            continue
        forms = [opt.name, *opt.aliases]
        if opt.kind == "flag" and opt.negations:
            forms.extend(opt.negations[:1])
        if not any(f in help_names for f in forms):
            out.append({
                "option": opt.name,
                "summary": opt.summary,
                "reason": "当前 llama-server 版本的 --help 未列出该选项，可能被忽略或报错",
            })
    return out


# ---------------------------------------------------------------------------
# GGUF 解析
# ---------------------------------------------------------------------------

_GGUF_VALUE_NAMES = {
    0: "u8", 1: "i8", 2: "u16", 3: "i16", 4: "u32", 5: "i32", 6: "f32",
    7: "bool", 8: "str", 9: "array", 10: "u64", 11: "i64", 12: "f64",
}
_GGUF_STRUCT = {
    "u8": "<B", "i8": "<b", "u16": "<H", "i16": "<h", "u32": "<I", "i32": "<i",
    "f32": "<f", "bool": "<?", "u64": "<Q", "i64": "<q", "f64": "<d",
}


class _SkippedArray:
    __slots__ = ("length", "elem_type")

    def __init__(self, length: int, elem_type: str) -> None:
        self.length = length
        self.elem_type = elem_type

    def __repr__(self) -> str:  # pragma: no cover - 调试用
        return f"<array {self.elem_type}[{self.length}]>"


class _GgufReader:
    def __init__(self, fh: Any) -> None:
        self.fh = fh

    def read(self, n: int) -> bytes:
        data = self.fh.read(n)
        if len(data) != n:
            raise GgufError("GGUF 文件意外结束（文件可能被截断）")
        return data

    def scalar(self, fmt: str) -> Any:
        return struct.unpack(fmt, self.read(struct.calcsize(fmt)))[0]

    def string(self, v1: bool) -> str:
        n = self.scalar("<I" if v1 else "<Q")
        if n > 64 * 1024 * 1024:
            raise GgufError(f"GGUF 字符串长度异常：{n}")
        return self.read(n).decode("utf-8", errors="replace")

    def skip_value(self, typ: int, v1: bool) -> None:
        name = _GGUF_VALUE_NAMES.get(typ)
        if name is None:
            raise GgufError(f"未知 GGUF 值类型 {typ}")
        if name == "str":
            n = self.scalar("<I" if v1 else "<Q")
            self.fh.seek(n, 1)
            return
        if name == "array":
            etyp = self.scalar("<I")
            n = self.scalar("<I" if v1 else "<Q")
            ename = _GGUF_VALUE_NAMES.get(etyp)
            if ename is None:
                raise GgufError(f"未知 GGUF 数组元素类型 {etyp}")
            if ename == "str":
                for _ in range(n):
                    length = self.scalar("<I" if v1 else "<Q")
                    self.fh.seek(length, 1)
                return
            if ename == "array":
                for _ in range(n):
                    self.skip_value(9, v1)
                return
            self.fh.seek(struct.calcsize(_GGUF_STRUCT[ename]) * n, 1)
            return
        self.fh.seek(struct.calcsize(_GGUF_STRUCT[name]), 1)

    def value(self, typ: int, v1: bool, *, max_array: int = 64) -> Any:
        name = _GGUF_VALUE_NAMES.get(typ)
        if name is None:
            raise GgufError(f"未知 GGUF 值类型 {typ}")
        if name == "str":
            return self.string(v1)
        if name == "array":
            etyp = self.scalar("<I")
            n = self.scalar("<I" if v1 else "<Q")
            ename = _GGUF_VALUE_NAMES.get(etyp)
            if ename is None:
                raise GgufError(f"未知 GGUF 数组元素类型 {etyp}")
            if ename == "array":
                if n > max_array:
                    for _ in range(n):
                        self.skip_value(9, v1)
                    return _SkippedArray(n, "array")
                return [self.value(etyp, v1, max_array=max_array) for _ in range(n)]
            if ename == "str":
                if n > max_array:
                    for _ in range(n):
                        length = self.scalar("<I" if v1 else "<Q")
                        self.fh.seek(length, 1)
                    return _SkippedArray(n, "str")
                return [self.string(v1) for _ in range(n)]
            if n > max_array:
                self.fh.seek(struct.calcsize(_GGUF_STRUCT[ename]) * n, 1)
                return _SkippedArray(n, ename)
            fmt = _GGUF_STRUCT[ename]
            size = struct.calcsize(fmt)
            raw = self.read(size * n)
            return list(struct.unpack("<" + fmt[1:] * n, raw))
        return self.scalar(_GGUF_STRUCT[name])


@dataclass
class GgufModelInfo:
    path: str
    file_size: int
    gguf_version: int = 0
    architecture: str = ""
    name: str = ""
    quant: str = ""
    quant_file_type: int = -1
    tensor_count: int = 0
    param_count: int = 0
    block_count: int = 0
    embedding_length: int = 0
    head_count: int = 0
    head_count_kv: int = 0
    head_count_kv_layers: Optional[List[int]] = None
    key_length: int = 0
    value_length: int = 0
    context_length: int = 0
    expert_count: int = 0
    expert_used_count: int = 0
    vocab_size: int = 0
    rope_scaling_type: str = ""
    rope_scaling_factor: float = 0.0
    rope_freq_base: float = 0.0
    sliding_window: int = 0
    has_chat_template: bool = False
    has_vision_tensors: bool = False
    is_mmproj: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def size_gib(self) -> float:
        return round(self.file_size / GIB, 3)

    @property
    def is_moe(self) -> bool:
        return self.expert_count > 1

    def to_public(self) -> Dict[str, Any]:
        return {
            "path": self.path,
            "file_size": self.file_size,
            "size_gib": self.size_gib,
            "gguf_version": self.gguf_version,
            "architecture": self.architecture,
            "name": self.name,
            "quant": self.quant,
            "quant_file_type": self.quant_file_type,
            "tensor_count": self.tensor_count,
            "param_count": self.param_count,
            "params_label": (f"{self.param_count / 1e9:.1f}B" if self.param_count >= 1e9 else f"{self.param_count / 1e6:.0f}M") if self.param_count else "",
            "block_count": self.block_count,
            "embedding_length": self.embedding_length,
            "head_count": self.head_count,
            "head_count_kv": self.head_count_kv,
            "key_length": self.key_length,
            "value_length": self.value_length,
            "context_length": self.context_length,
            "expert_count": self.expert_count,
            "expert_used_count": self.expert_used_count,
            "vocab_size": self.vocab_size,
            "rope_scaling_type": self.rope_scaling_type,
            "rope_scaling_factor": self.rope_scaling_factor,
            "rope_freq_base": self.rope_freq_base,
            "sliding_window": self.sliding_window,
            "has_chat_template": self.has_chat_template,
            "has_vision_tensors": self.has_vision_tensors,
            "is_mmproj": self.is_mmproj,
            "is_moe": self.is_moe,
            "metadata": self.metadata,
        }


_GGUF_INFO_CACHE: Dict[Tuple[str, int, int], GgufModelInfo] = {}


def read_gguf_metadata(path: str, *, max_tensors: int = 200000) -> GgufModelInfo:
    """只读取 GGUF 头部与元数据，不读取权重数据，返回模型关键结构信息。"""
    p = Path(path)
    if not p.is_file():
        raise GgufError(f"GGUF 文件不存在：{path}")
    stat = p.stat()
    cache_key = (str(p.resolve()), stat.st_mtime, stat.st_size)
    if cache_key in _GGUF_INFO_CACHE:
        return _GGUF_INFO_CACHE[cache_key]

    metadata: Dict[str, Any] = {}
    tensor_names: List[str] = []
    param_count = 0
    tensor_count_declared = 0
    with p.open("rb") as fh:
        reader = _GgufReader(fh)
        magic = reader.read(4)
        if magic != b"GGUF":
            raise GgufError(f"不是 GGUF 文件（magic={magic!r}）：{path}")
        version = reader.scalar("<I")
        v1 = version == 1
        tensor_count_declared = reader.scalar("<I" if v1 else "<Q")
        kv_count = reader.scalar("<I" if v1 else "<Q")
        for _ in range(kv_count):
            key = reader.string(v1)
            typ = reader.scalar("<I")
            metadata[key] = reader.value(typ, v1)
        for idx in range(min(tensor_count_declared, max_tensors)):
            name = reader.string(v1)
            n_dims = reader.scalar("<I")
            dims = [reader.scalar("<I" if v1 else "<Q") for _ in range(n_dims)]
            _ggml_type = reader.scalar("<I")
            _offset = reader.scalar("<I" if v1 else "<Q")
            if idx < 4096:
                tensor_names.append(name)
            elems = 1
            for d in dims:
                elems *= int(d)
            param_count += elems

    arch = str(metadata.get("general.architecture") or "")
    prefix = f"{arch}."

    def _meta(suffix: str, default: Any = None) -> Any:
        return metadata.get(prefix + suffix, metadata.get(suffix, default))

    def _int(value: Any, default: int = 0) -> int:
        try:
            if isinstance(value, bool):
                return int(value)
            if isinstance(value, (list, tuple)):
                return int(value[0]) if value else default
            return int(value)
        except (TypeError, ValueError):
            return default

    def _float(value: Any, default: float = 0.0) -> float:
        try:
            return float(value)
        except (TypeError, ValueError):
            return default

    head_count = _int(_meta("attention.head_count", 0))
    hkv_raw = _meta("attention.head_count_kv", 0)
    hkv_layers: Optional[List[int]] = None
    if isinstance(hkv_raw, (list, tuple)):
        hkv_layers = [int(v) for v in hkv_raw]
        head_count_kv = max(hkv_layers) if hkv_layers else 0
    else:
        head_count_kv = _int(hkv_raw, 0) or head_count
    embed = _int(_meta("embedding_length", 0))
    key_len = _int(_meta("attention.key_length", 0)) or (embed // head_count if head_count and embed else 0)
    val_len = _int(_meta("attention.value_length", 0)) or (embed // head_count if head_count and embed else 0)
    file_type = _int(metadata.get("general.file_type", -1), -1)
    ropes_type = str(_meta("rope.scaling.type", "") or "")
    vision_hit = any(
        n.startswith(("v.", "mm.", "vision.", "mmproj.", "clip.")) or "vision" in n.lower() for n in tensor_names
    )
    clip_keys = any(k.startswith(("clip.", "mtmd.")) for k in metadata)
    has_vision = vision_hit or clip_keys
    block_count = _int(_meta("block_count", 0))
    info = GgufModelInfo(
        path=str(p),
        file_size=stat.st_size,
        gguf_version=version,
        architecture=arch,
        name=str(metadata.get("general.name") or p.stem),
        quant=GGUF_FILE_TYPES.get(file_type, f"file_type={file_type}" if file_type >= 0 else ""),
        quant_file_type=file_type,
        tensor_count=tensor_count_declared,
        param_count=param_count,
        block_count=block_count,
        embedding_length=embed,
        head_count=head_count,
        head_count_kv=head_count_kv,
        head_count_kv_layers=hkv_layers,
        key_length=key_len,
        value_length=val_len,
        context_length=_int(_meta("context_length", 0)),
        expert_count=_int(_meta("expert_count", 0)),
        expert_used_count=_int(_meta("expert_used_count", 0)),
        vocab_size=_int(_meta("vocab_size", 0)),
        rope_scaling_type=ropes_type,
        rope_scaling_factor=_float(_meta("rope.scaling.factor", 0)),
        rope_freq_base=_float(_meta("rope.freq_base", 0)),
        sliding_window=_int(_meta("attention.sliding_window", 0) or _meta("sliding_window", 0)),
        has_chat_template=bool(_meta("chat_template", None)),
        has_vision_tensors=vision_hit,
        is_mmproj=bool(has_vision and block_count == 0),
        metadata={
            "general.architecture": arch,
            "general.name": metadata.get("general.name", ""),
            "general.file_type": file_type,
            "has_chat_template": bool(_meta("chat_template", None)),
            "has_tokenizer": bool(metadata.get("tokenizer.ggml.model") or metadata.get("tokenizer.ggml.tokens")),
            "has_vision": has_vision,
        },
    )
    _GGUF_INFO_CACHE[cache_key] = info
    return info


# ---------------------------------------------------------------------------
# 模型扫描与定位
# ---------------------------------------------------------------------------

def _looks_like_mmproj(name: str) -> bool:
    low = name.lower()
    return "mmproj" in low or "projector" in low


def _detect_shards(path: Path) -> List[Path]:
    """识别分片 GGUF（-00001-of-0000N.gguf），返回按序号排序的全部分片。"""
    m = re.search(r"^(.*)-(\d{5})-of-(\d{5})(\.gguf)$", path.name, re.IGNORECASE)
    if not m:
        return [path]
    stem, start, total, ext = m.group(1), int(m.group(2)), int(m.group(3)), m.group(4)
    files: List[Path] = []
    for idx in range(1, total + 1):
        cand = path.with_name(f"{stem}-{idx:05d}-of-{total:05d}{ext}")
        if not cand.is_file():
            return [path]
        files.append(cand)
    return files


def _find_mmproj_for(model_path: Path) -> str:
    parent = model_path.parent
    try:
        candidates = sorted(p for p in parent.glob("*.gguf") if _looks_like_mmproj(p.name))
    except OSError:
        return ""
    if not candidates:
        return ""
    # 优先与模型同名前缀的 mmproj
    stem = model_path.name.lower()
    for c in candidates:
        if c.name.lower().split("mmproj")[0] in stem or stem.split("-")[0] in c.name.lower():
            return str(c)
    return str(candidates[0])


def resolve_model_target(model: Optional[str], *, model_dirs: Sequence[str] = ()) -> Dict[str, Any]:
    """把用户给的模型参数解析为具体文件。

    支持：GGUF 文件路径、分片首文件、包含模型的目录、模型目录下的文件名片段。
    返回 {"model": 主文件路径, "shards": [...], "mmproj": 同目录自动发现的 mmproj 或 ""}。
    """
    text = str(model or "").strip()
    if not text:
        raise LlamaConfigError("缺少模型：请提供 GGUF 路径或模型名")
    direct = Path(text).expanduser()
    if direct.is_file():
        shards = _detect_shards(direct)
        return {"model": str(direct), "shards": [str(s) for s in shards], "mmproj": _find_mmproj_for(direct)}
    if direct.is_dir():
        ggufs = sorted(p for p in direct.glob("*.gguf") if not _looks_like_mmproj(p.name))
        if not ggufs:
            raise LlamaConfigError(f"目录里没有找到模型 GGUF：{direct}")
        if len(ggufs) > 1:
            exact = [p for p in ggufs if p.stem.lower() == direct.name.lower()]
            ggufs = exact or ggufs
        first = ggufs[0]
        shards = _detect_shards(first)
        mmproj = next((str(p) for p in direct.glob("*.gguf") if _looks_like_mmproj(p.name)), "")
        return {"model": str(first), "shards": [str(s) for s in shards], "mmproj": mmproj}

    # 在模型目录里按文件名/目录名片段查找
    needles = text.lower()
    for d in model_dirs:
        root = Path(d).expanduser()
        if not root.is_dir():
            continue
        matches: List[Path] = []
        for p in root.rglob("*.gguf"):
            if _looks_like_mmproj(p.name):
                continue
            rel = str(p.relative_to(root)).lower()
            if needles in rel or needles in p.stem.lower():
                matches.append(p)
        if matches:
            matches.sort(key=lambda x: (len(str(x)), str(x).lower()))
            first = matches[0]
            return {
                "model": str(first),
                "shards": [str(s) for s in _detect_shards(first)],
                "mmproj": _find_mmproj_for(first),
            }
    raise LlamaConfigError(f"找不到模型：{text}（已检查路径与 model_dirs）")


def scan_models(model_dirs: Sequence[str], *, include_metadata: bool = True, max_files: int = 200) -> Dict[str, Any]:
    """扫描模型目录，列出 GGUF 模型与 mmproj，附带 GGUF 元数据摘要。"""
    entries: List[Dict[str, Any]] = []
    dirs_info: List[Dict[str, Any]] = []
    seen: set = set()
    for d in model_dirs:
        root = Path(d).expanduser()
        if not root.exists():
            dirs_info.append({"dir": str(root), "exists": False, "models": 0})
            continue
        files: List[Path] = []
        if root.is_file() and root.suffix.lower() == ".gguf":
            files = [root]
        else:
            try:
                files = [p for p in root.rglob("*.gguf") if p.is_file()]
            except OSError:
                files = []
        count = 0
        for p in sorted(files):
            key = str(p.resolve()).lower()
            if key in seen:
                continue
            if re.search(r"-(\d{5})-of-\d{5}\.gguf$", p.name, re.IGNORECASE) and not p.name.lower().endswith(("-00001-of-" + re.search(r"-(\d{5})-of-(\d{5})", p.name).group(2) + ".gguf")):
                # 只列出分片的第一片
                continue
            seen.add(key)
            try:
                size = p.stat().st_size
            except OSError:
                size = 0
            is_mmproj = _looks_like_mmproj(p.name)
            entry: Dict[str, Any] = {
                "path": str(p),
                "name": p.name,
                "stem": p.stem,
                "dir": str(p.parent),
                "size_bytes": size,
                "size_gib": round(size / GIB, 3),
                "is_mmproj": is_mmproj,
                "mmproj": "" if is_mmproj else _find_mmproj_for(p),
            }
            if include_metadata and not is_mmproj:
                try:
                    entry["gguf"] = read_gguf_metadata(str(p)).to_public()
                except GgufError as exc:
                    entry["gguf_error"] = str(exc)
            elif include_metadata and is_mmproj:
                try:
                    entry["gguf"] = read_gguf_metadata(str(p)).to_public()
                except GgufError as exc:
                    entry["gguf_error"] = str(exc)
            entries.append(entry)
            count += 1
            if len(entries) >= max_files:
                break
        dirs_info.append({"dir": str(root), "exists": True, "models": count})
        if len(entries) >= max_files:
            break
    return {"dirs": dirs_info, "count": len(entries), "models": entries}


# ---------------------------------------------------------------------------
# 硬件探测
# ---------------------------------------------------------------------------

def _ram_info_mib() -> Tuple[int, int]:
    """返回 (总内存 MiB, 可用内存 MiB)，跨平台尽力而为，失败返回 (0, 0)。"""
    try:
        if os.name == "nt":
            import ctypes

            class _MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_uint64),
                    ("ullAvailPhys", ctypes.c_uint64),
                    ("ullTotalPageFile", ctypes.c_uint64),
                    ("ullAvailPageFile", ctypes.c_uint64),
                    ("ullTotalVirtual", ctypes.c_uint64),
                    ("ullAvailVirtual", ctypes.c_uint64),
                    ("ullAvailExtendedVirtual", ctypes.c_uint64),
                ]

            status = _MEMORYSTATUSEX()
            status.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return int(status.ullTotalPhys // MIB), int(status.ullAvailPhys // MIB)
        elif sys.platform.startswith("linux"):
            total = avail = 0
            with open("/proc/meminfo", "r", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    if line.startswith("MemTotal:"):
                        total = int(line.split()[1]) // 1024
                    elif line.startswith("MemAvailable:"):
                        avail = int(line.split()[1]) // 1024
            return total, avail
        elif sys.platform == "darwin":
            total = 0
            code, out = _run_capture(["sysctl", "-n", "hw.memsize"], timeout=5)
            if code == 0 and out.strip().isdigit():
                total = int(out.strip()) // MIB
            return total, 0
    except Exception:
        pass
    return 0, 0


def _probe_nvidia_gpus() -> List[Dict[str, Any]]:
    smi = shutil.which("nvidia-smi")
    if not smi:
        candidates: List[str] = []
        win_root = os.environ.get("SystemRoot") or os.environ.get("WINDIR") or ""
        if win_root:
            candidates.append(str(Path(win_root) / "System32" / "nvidia-smi.exe"))
        candidates.extend(["/usr/bin/nvidia-smi", "/usr/local/bin/nvidia-smi"])
        for cand in candidates:
            if Path(cand).is_file():
                smi = cand
                break
    if not smi:
        return []
    code, out = _run_capture(
        [smi, "--query-gpu=index,name,memory.total,memory.free,driver_version", "--format=csv,noheader,nounits"],
        timeout=10,
    )
    if code != 0:
        return []
    gpus: List[Dict[str, Any]] = []
    for line in out.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 4:
            continue
        try:
            gpus.append({
                "index": int(parts[0]),
                "name": parts[1],
                "vram_total_mib": int(float(parts[2])),
                "vram_free_mib": int(float(parts[3])),
                "driver": parts[4] if len(parts) > 4 else "",
            })
        except ValueError:
            continue
    return gpus


def probe_hardware() -> Dict[str, Any]:
    """探测 CPU 核数、内存与 NVIDIA GPU（nvidia-smi 可用时）。"""
    ram_total, ram_free = _ram_info_mib()
    gpus = _probe_nvidia_gpus()
    return {
        "platform": platform.system().lower(),
        "machine": platform.machine(),
        "cpu_count": os.cpu_count() or 0,
        "ram_total_mib": ram_total,
        "ram_free_mib": ram_free,
        "gpus": gpus,
        "gpu_source": "nvidia-smi" if gpus else "",
    }


# ---------------------------------------------------------------------------
# 生态兼容参数翻译
# ---------------------------------------------------------------------------

def _as_bool(value: Any, *, default: Optional[bool] = None) -> Optional[bool]:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ("1", "true", "on", "yes", "y", "enable", "enabled"):
            return True
        if text in ("0", "false", "off", "no", "n", "disable", "disabled"):
            return False
    return default


def _fold_mmap_mlock(mapping: Dict[str, Any]) -> Dict[str, Any]:
    """把 LM Studio / Ollama / llama-cpp-python 的 use_mmap/use_mlock 折叠成 --load-mode。"""
    mmap_keys = [k for k in mapping if str(k) in ("use_mmap", "useMmap")]
    mlock_keys = [k for k in mapping if str(k) in ("use_mlock", "useMLock")]
    if not mmap_keys and not mlock_keys:
        return dict(mapping)
    mmap = _as_bool(mapping[mmap_keys[0]], default=True) if mmap_keys else True
    mlock = _as_bool(mapping[mlock_keys[0]], default=False) if mlock_keys else False
    drop = set(mmap_keys) | set(mlock_keys)
    out = {k: v for k, v in mapping.items() if k not in drop}
    if mlock:
        out["--load-mode"] = "mmap+mlock" if mmap else "mlock"
    elif mmap is False:
        out["--load-mode"] = "none"
    return out


def _apply_compat_mode(mode: str, value: Any) -> Any:
    if mode == "bool_on_off":
        flag = _as_bool(value, default=True)
        return "on" if flag else "off"
    if mode == "lmstudio_gpu_offload":
        if isinstance(value, bool):
            return "auto" if value else 0
        if isinstance(value, (int, float)):
            return int(value)
        text = str(value).strip().lower()
        if text in ("max", "auto", "all", "full"):
            return "auto"
        if text in ("off", "none", "none", ""):
            return 0
        return value
    if mode == "python_verbose":
        flag = _as_bool(value, default=True)
        return 4 if flag else None
    return value


def detect_ecosystem(params: Dict[str, Any]) -> str:
    """粗略判断一组参数名来自哪个生态（用于 translate_compat 未显式指定时）。"""
    hits: Dict[str, int] = {}
    for eco, table in COMPAT_ALIASES.items():
        score = sum(1 for k in params if k in table)
        if score:
            hits[eco] = score
    if not hits:
        return ""
    return max(hits.items(), key=lambda kv: kv[1])[0]


def translate_compat(ecosystem: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """把其它生态的参数翻译为 llama.cpp 规范选项名。

    返回 {"ecosystem", "translated": {规范名: 值}, "notes": [...], "unmapped": [...]}。
    无法一一对应的字段进入 unmapped 并附中文说明。
    """
    eco = (ecosystem or "").strip().lower()
    if eco not in COMPAT_ALIASES:
        raise LlamaConfigError(
            f"未知的兼容生态：{ecosystem}；可选：{', '.join(COMPAT_ALIASES)}"
        )
    table = COMPAT_ALIASES[eco]
    mapping = _fold_mmap_mlock(dict(params or {}))
    translated: Dict[str, Any] = {}
    notes: List[str] = []
    unmapped: List[Dict[str, str]] = []
    for key, value in mapping.items():
        if key.startswith("-") or resolve_option_name(str(key)) is not None:
            opt = get_option(str(key))
            if opt is not None:
                translated[opt.name] = value
            continue
        spec = table.get(key)
        if spec is None:
            # 也可能已经是 llama.cpp 的 snake_case 写法（ctx_size 等）
            opt = get_option(str(key))
            if opt is not None:
                translated[opt.name] = value
                continue
            notes.append(f"参数 {key} 不在 {eco} 兼容表中，已按未知参数忽略")
            unmapped.append({"key": str(key), "value": str(value), "note": "不在兼容表中"})
            continue
        if spec is None:
            note = COMPAT_NOTES.get(str(key), "该生态参数在 llama.cpp 中没有对应项")
            unmapped.append({"key": str(key), "value": str(value), "note": note})
            notes.append(f"{key}：{note}")
            continue
        if isinstance(spec, tuple):
            canonical, mode = spec
            converted = _apply_compat_mode(mode, value)
            if converted is None:
                notes.append(f"{key} → {canonical}：值 {value!r} 无需传递，已跳过")
                continue
            translated[canonical] = converted
            continue
        translated[str(spec)] = value
    return {"ecosystem": eco, "translated": translated, "notes": notes, "unmapped": unmapped}


def _compat_lookup(key: str) -> Optional[Tuple[str, str, Optional[str]]]:
    """在任何生态里查别名，返回 (生态, 规范名, 转换模式)。"""
    for eco, table in COMPAT_ALIASES.items():
        if key in table:
            spec = table[key]
            if spec is None:
                return eco, key, "unsupported"
            if isinstance(spec, tuple):
                return eco, spec[0], spec[1]
            return eco, str(spec), None
    return None


# ---------------------------------------------------------------------------
# 参数类型校验与取值
# ---------------------------------------------------------------------------

_TRUE_WORDS = {"1", "true", "on", "yes", "y", "enable", "enabled"}
_FALSE_WORDS = {"0", "false", "off", "no", "n", "disable", "disabled", ""}
_INT_FREE_STRINGS: Dict[str, set] = {"--gpu-layers": {"auto", "all"}, "--threads": {"auto"}, "--threads-batch": {"auto"}}
_AUTO_STRINGS: Dict[str, set] = {
    "--threads": {"auto"},
    "--threads-batch": {"auto"},
    "--models-dir": {"auto"},
}


def _coerce_value(opt: LlamaOption, raw: Any, *, source: str) -> Any:
    """把用户值转成规范类型；非法值抛 LlamaConfigError。"""
    if isinstance(raw, dict):
        raise LlamaConfigError(f"{opt.name} 的取值不能是对象（来自 {source}）")
    kind = opt.kind
    if kind == "flag":
        if isinstance(raw, bool):
            return raw
        if isinstance(raw, (int, float)) and raw in (0, 1):
            return bool(raw)
        if isinstance(raw, str):
            low = raw.strip().lower()
            if low in _TRUE_WORDS:
                return True
            if low in _FALSE_WORDS:
                return False
        raise LlamaConfigError(f"{opt.name} 是开关选项，需要布尔值（true/false/on/off/1/0），收到：{raw!r}")
    if kind == "enum":
        text = str(raw).strip()
        if opt.choices:
            low_map = {c.lower(): c for c in opt.choices}
            hit = low_map.get(text.lower())
            if hit is None:
                raise LlamaConfigError(
                    f"{opt.name} 取值非法：{raw!r}；可选 {', '.join(opt.choices)}"
                )
            return hit
        return text
    if kind == "int":
        if isinstance(raw, bool):
            return int(raw)
        if isinstance(raw, int):
            return raw
        if isinstance(raw, float) and raw.is_integer():
            return int(raw)
        text = str(raw).strip()
        if text.lower() in _INT_FREE_STRINGS.get(opt.name, set()):
            return text.lower()
        try:
            return int(text, 10)
        except ValueError:
            raise LlamaConfigError(f"{opt.name} 需要整数，收到：{raw!r}") from None
    if kind == "float":
        if isinstance(raw, bool):
            raise LlamaConfigError(f"{opt.name} 需要数字，收到布尔值")
        try:
            return float(raw)
        except (TypeError, ValueError):
            raise LlamaConfigError(f"{opt.name} 需要数字，收到：{raw!r}") from None
    if kind == "json":
        if isinstance(raw, (dict, list)):
            return dict(raw) if isinstance(raw, dict) else list(raw)
        text = str(raw).strip()
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise LlamaConfigError(f"{opt.name} 需要合法 JSON：{exc}") from None
        return parsed
    if kind == "csv":
        if isinstance(raw, (list, tuple)):
            return [str(v) for v in raw]
        if isinstance(raw, bool):
            return "1" if raw else "0"
        return str(raw)
    if kind == "list":
        if isinstance(raw, (list, tuple)):
            return [str(v) for v in raw]
        return [str(raw)]
    # str
    if isinstance(raw, bool):
        return "true" if raw else "false"
    return str(raw)


# ---------------------------------------------------------------------------
# 显存 / 内存估算
# ---------------------------------------------------------------------------

def _kv_bytes_per_token(info: GgufModelInfo, k_type: str, v_type: str) -> float:
    """返回整模型（全部层）每 1 个上下文 token 的 KV 缓存字节数。"""
    k_bytes = KV_TYPE_BYTES.get(str(k_type).lower(), 2.0)
    v_bytes = KV_TYPE_BYTES.get(str(v_type).lower(), 2.0)
    n_head = info.head_count or 1
    k_len = info.key_length or (info.embedding_length // n_head if info.embedding_length else 0)
    v_len = info.value_length or k_len
    layers = info.block_count or 0
    if not layers or not n_head:
        return 0.0
    if info.head_count_kv_layers and len(info.head_count_kv_layers) >= 2:
        per = 0.0
        for hkv in info.head_count_kv_layers:
            per += hkv * k_len * k_bytes + hkv * v_len * v_bytes
        return per
    n_kv = info.head_count_kv or n_head
    per_layer = n_kv * k_len * k_bytes + n_kv * v_len * v_bytes
    return per_layer * layers


def estimate_memory(
    model_info: Optional[GgufModelInfo],
    values: Dict[str, Any],
    hardware: Optional[Dict[str, Any]] = None,
    *,
    mmproj_bytes: int = 0,
    total_weight_bytes: Optional[int] = None,
) -> Dict[str, Any]:
    """估算运行所需显存/内存（粗略估算，用于规划参数而非精确保证）。"""
    hw = hardware or {}
    info = model_info
    weight_bytes = int(total_weight_bytes if total_weight_bytes is not None else (info.file_size if info else 0))
    weight_mib = weight_bytes / MIB
    mmproj_mib = mmproj_bytes / MIB

    layers = int(info.block_count) if info else 0
    embed = int(info.embedding_length) if info else 0
    k_type = str(values.get("--cache-type-k") or "f16")
    v_type = str(values.get("--cache-type-v") or "f16")
    ctx = 0
    try:
        ctx = int(values.get("--ctx-size") or 0)
    except (TypeError, ValueError):
        ctx = 0
    ctx_source = "explicit"
    if ctx <= 0:
        ctx = int(info.context_length) if info and info.context_length else 4096
        ctx_source = "model_default" if info and info.context_length else "assumed"

    kv_per_token = _kv_bytes_per_token(info, k_type, v_type) if info else 0.0
    kv_mib = kv_per_token * ctx / MIB if kv_per_token else 0.0
    if info and info.sliding_window and ctx > info.sliding_window and not values.get("--swa-full"):
        # 滑窗注意力层只需窗口大小 KV，这里不做逐层判断，仅提示估算偏保守
        kv_note = f"模型含 {info.sliding_window} 的滑动窗口注意力，实际 KV 可能明显低于估算（估算偏保守）"
    else:
        kv_note = ""

    try:
        batch = int(values.get("--batch-size") or 2048)
    except (TypeError, ValueError):
        batch = 2048
    try:
        ubatch = int(values.get("--ubatch-size") or 512)
    except (TypeError, ValueError):
        ubatch = 512
    compute_mib = max(32.0, (ubatch * max(embed, 512) * 4 * 4) / MIB)

    gpu_layers = values.get("--gpu-layers", "auto")
    device = str(values.get("--device") or "")
    cpu_only = str(device).lower() == "none" or str(gpu_layers).lower() == "0"
    n_cpu_moe = 0
    try:
        n_cpu_moe = int(values.get("--n-cpu-moe") or 0)
    except (TypeError, ValueError):
        n_cpu_moe = 0
    moe_cpu_share = 0.0
    if info and info.is_moe and layers:
        if values.get("--cpu-moe"):
            moe_cpu_share = 0.85
        elif n_cpu_moe > 0:
            moe_cpu_share = min(1.0, 0.85 * n_cpu_moe / layers)
    total_gpu_layers = False
    if isinstance(gpu_layers, str) and gpu_layers.lower() in ("auto", "all"):
        total_gpu_layers = True
    elif isinstance(gpu_layers, (int, float)) and layers and gpu_layers >= layers:
        total_gpu_layers = True
    if cpu_only:
        gpu_weight_mib = 0.0
        gpu_layers_effective = 0
    elif total_gpu_layers:
        gpu_weight_mib = weight_mib * (1 - moe_cpu_share)
        gpu_layers_effective = layers
    elif isinstance(gpu_layers, (int, float)) and layers:
        ratio = max(0.0, min(1.0, float(gpu_layers) / layers))
        gpu_weight_mib = weight_mib * ratio * (1 - moe_cpu_share * ratio)
        gpu_layers_effective = int(gpu_layers)
    else:
        gpu_weight_mib = weight_mib * (1 - moe_cpu_share)
        gpu_layers_effective = layers

    kv_offload = bool(values.get("--kv-offload", True)) and not cpu_only
    mmproj_offload = bool(values.get("--mmproj-offload", True)) and not cpu_only
    gpu_total_mib = gpu_weight_mib + (kv_mib if kv_offload else 0.0) + (compute_mib if not cpu_only else 0.0) + (mmproj_mib if mmproj_offload else 0.0)

    gpus = hw.get("gpus") or []
    free_mib = 0
    vram_total_mib = 0
    gpu_name = ""
    if gpus:
        best = max(gpus, key=lambda g: int(g.get("vram_free_mib") or 0))
        free_mib = int(best.get("vram_free_mib") or 0)
        vram_total_mib = int(best.get("vram_total_mib") or 0)
        gpu_name = str(best.get("name") or "")
    reserve_default = 1024
    try:
        reserve_mib = int(values.get("--fit-target") or reserve_default) if isinstance(values.get("--fit-target"), (int, str)) else reserve_default
    except (TypeError, ValueError):
        reserve_mib = reserve_default
    usable_free_mib = max(0, free_mib - reserve_mib) if free_mib else 0

    fits = None
    if gpus and not cpu_only:
        fits = gpu_total_mib <= usable_free_mib if usable_free_mib else (gpu_total_mib <= free_mib)

    cpu_total_mib = weight_mib + kv_mib + compute_mib + mmproj_mib
    suggestions: List[str] = []
    summary = ""
    if info:
        detail = (
            f"权重 {weight_mib / 1024:.2f} GiB + KV(上下文 {ctx}, K={k_type}, V={v_type}) {kv_mib:.0f} MiB"
            f" + 计算缓冲 {compute_mib:.0f} MiB"
            + (f" + mmproj {mmproj_mib:.0f} MiB" if mmproj_mib else "")
        )
        if cpu_only:
            summary = f"{detail} ≈ 内存需求 {cpu_total_mib:.0f} MiB（CPU 模式）"
        else:
            summary = f"{detail} ≈ 显存需求 {gpu_total_mib:.0f} MiB"
    else:
        summary = "未提供模型 GGUF，无法估算 KV 与计算缓冲，仅给出权重估算"
    if gpus:
        if cpu_only:
            suggestions.append(f"当前为纯 CPU 模式，模型与 KV 缓存将占用约 {cpu_total_mib:.0f} MiB 内存（{summary}）")
        elif fits:
            suggestions.append(
                f"显存可容纳全量卸载：GPU 空闲 {free_mib} MiB（预留 {reserve_mib}），需求 {gpu_total_mib:.0f} MiB"
            )
        else:
            suggestions.append(
                f"显存可能不足：GPU 空闲 {free_mib} MiB（预留 {reserve_mib}），需求约 {gpu_total_mib:.0f} MiB，缺口 {gpu_total_mib - max(usable_free_mib, 0):.0f} MiB"
            )
            if info and layers:
                per_layer = weight_mib / layers if layers else 0
                fixed = (kv_mib if kv_offload else 0.0) + compute_mib + (mmproj_mib if mmproj_offload else 0.0)
                remain = max(0.0, usable_free_mib - fixed - (compute_mib if cpu_only else 0.0))
                if per_layer > 0 and not (info.is_moe):
                    ngl = int(remain * (1 - moe_cpu_share) / per_layer)
                    ngl = max(0, min(layers, ngl))
                    suggestions.append(f"建议减小 --gpu-layers 到 {ngl}（或使用 --fit on 自动适配）")
                if info.is_moe and layers:
                    need = max(0.0, gpu_total_mib - usable_free_mib)
                    experts_mib = weight_mib * 0.85
                    per_layer_expert = experts_mib / layers if layers else 0
                    if per_layer_expert > 0:
                        n = min(layers, int(need / per_layer_expert) + 1)
                        suggestions.append(f"MoE 模型可把部分专家放 CPU：试试 --n-cpu-moe {n}")
                if k_type == "f16" or v_type == "f16":
                    suggestions.append("可尝试 --cache-type-k q8_0 --cache-type-v q8_0 把 KV 缓存减半")
        # 最大上下文估算
        if info and kv_per_token > 0 and gpus and not cpu_only:
            avail = usable_free_mib - gpu_weight_mib - compute_mib - (mmproj_mib if mmproj_offload else 0.0)
            if kv_offload:
                max_ctx = int(avail * MIB / kv_per_token)
            else:
                max_ctx = int(int(hw.get("ram_free_mib") or 0) * MIB / kv_per_token) if hw.get("ram_free_mib") else 0
            if max_ctx > 0:
                max_ctx = (max_ctx // 512) * 512
                suggestions.append(f"按剩余显存估算可用上下文上限约 {max_ctx} token")
    else:
        suggestions.append("未检测到 NVIDIA GPU（或 nvidia-smi 不可用），将按 CPU / 未知显存规划")
    if kv_note:
        suggestions.append(kv_note)

    return {
        "model_weight_mib": round(weight_mib, 1),
        "kv_cache_mib": round(kv_mib, 1),
        "compute_buffer_mib": round(compute_mib, 1),
        "mmproj_mib": round(mmproj_mib, 1),
        "cpu_total_mib": round(cpu_total_mib, 1),
        "cpu_only": cpu_only,
        "gpu_required_mib": round(gpu_total_mib, 1),
        "gpu_free_mib": free_mib,
        "vram_total_mib": vram_total_mib,
        "gpu_name": gpu_name,
        "reserve_mib": reserve_mib,
        "ctx": ctx,
        "ctx_source": ctx_source,
        "kv_per_token_bytes": round(kv_per_token, 1),
        "kv_cache_type_k": k_type,
        "kv_cache_type_v": v_type,
        "gpu_layers_effective": gpu_layers_effective,
        "fits_full_gpu": fits,
        "summary": summary,
        "suggestions": suggestions,
        "confidence": "粗略估算（权重按文件体积、KV 按层数×KV头×头维度×上下文，不含框架额外开销）",
    }


# ---------------------------------------------------------------------------
# 命令规划
# ---------------------------------------------------------------------------

_SOURCE_PRIORITY = {"profile": 1, "model": 2, "config": 3, "paths": 4, "overrides": 5, "compat": 2.5}


class _PlanState:
    """收集每一层的参数，记录来源，最终做强制校验。"""

    def __init__(self) -> None:
        self.items: Dict[str, Dict[str, Any]] = {}  # canonical -> {value, negated, source}

    def apply(self, mapping: Dict[str, Any], source: str, *, allow_compat: bool = True) -> List[str]:
        notes: List[str] = []
        for raw_key, raw_value in _fold_mmap_mlock(dict(mapping)).items():
            key = str(raw_key)
            opt: Optional[LlamaOption] = None
            negated = False
            resolved = resolve_option_name(key)
            if resolved is not None:
                opt, negated = resolved
            elif allow_compat:
                compat = _compat_lookup(key)
                if compat is not None:
                    eco, canonical, mode = compat
                    if mode == "unsupported":
                        note = COMPAT_NOTES.get(key, "该生态参数在 llama.cpp 中没有对应项")
                        notes.append(f"{key}（{eco}）：{note}")
                        continue
                    opt = get_option(canonical)
                    if opt is not None:
                        notes.append(f"{key}（{eco}）→ {opt.name}")
                        if mode:
                            raw_value = _apply_compat_mode(mode, raw_value)
                            if raw_value is None:
                                continue
                        source = f"{source}[compat:{eco}]"
            if opt is None:
                raise LlamaConfigError(f"未知的 llama.cpp 选项：{key}（来源 {source}）")
            if opt.removed:
                raise LlamaConfigError(f"{opt.name} 已被 llama.cpp 移除：{opt.summary}")
            value = _coerce_value(opt, raw_value, source=source)
            self.items[opt.name] = {"value": value, "negated": negated, "source": source}
        return notes

    def set(self, key: str, value: Any, source: str) -> None:
        opt = get_option(key)
        if opt is None:
            raise LlamaConfigError(f"未知选项：{key}")
        self.items[opt.name] = {"value": value, "negated": False, "source": source}

    def values(self) -> Dict[str, Any]:
        return {k: v["value"] for k, v in self.items.items()}

    def public_items(self) -> List[Dict[str, Any]]:
        out = []
        for name, item in self.items.items():
            opt = get_option(name)
            value = item["value"]
            display = "***" if opt and opt.sensitive and value not in (None, "", False) else value
            out.append({
                "name": name,
                "value": display,
                "source": item["source"],
                "summary": opt.summary if opt else "",
                "negated": bool(item["negated"]),
            })
        return out


def _format_scalar(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        text = f"{value:.6f}".rstrip("0").rstrip(".")
        return text or "0"
    return str(value)


def build_argv(values: Dict[str, Any], *, binary: str = "llama-server", extra_args: Sequence[str] = ()) -> List[str]:
    """把 {规范选项名: 值} 组装为 argv。顺序：模型 → 显存/上下文 → …… → 服务 → 日志。"""
    argv: List[str] = [binary]
    order = {name: idx for idx, name in enumerate(CATEGORY_ORDER)}
    ordered = sorted(
        ((name, val) for name, val in values.items() if get_option(name) is not None),
        key=lambda kv: (order.get(get_option(kv[0]).category, 999), list(CATALOG).index(kv[0])),
    )
    for name, item in ordered:
        opt = get_option(name)
        if opt is None:
            continue
        if isinstance(item, dict) and "value" in item:
            value = item["value"]
            negated = bool(item.get("negated"))
        else:
            value = item
            negated = False
        if opt.kind == "flag":
            active = bool(value)
            if negated:
                if active:
                    argv.append(opt.negations[0] if opt.negations else opt.name)
                else:
                    argv.append(opt.name)
                continue
            if active:
                argv.append(opt.name)
            elif opt.negations:
                argv.append(opt.negations[0])
            # 没有否定形式的开关传 False：直接不写
            continue
        if negated:
            # 非开关选项被写成 --no-xxx：按原值使用规范名
            pass
        if opt.kind == "list":
            items = value if isinstance(value, (list, tuple)) else [value]
            for one in items:
                argv.extend([opt.name, _format_scalar(one)])
            continue
        if opt.kind == "csv":
            if isinstance(value, (list, tuple)):
                argv.extend([opt.name, ",".join(_format_scalar(v) for v in value)])
            else:
                argv.extend([opt.name, _format_scalar(value)])
            continue
        if opt.kind == "json":
            argv.extend([opt.name, json.dumps(value, ensure_ascii=False, separators=(",", ":"))])
            continue
        argv.extend([opt.name, _format_scalar(value)])
    argv.extend(str(a) for a in extra_args)
    return argv


def redact_argv(argv: Sequence[str]) -> List[str]:
    """把敏感选项的值替换成 ***。"""
    out: List[str] = []
    mask_next = False
    for token in argv:
        if mask_next:
            out.append("***")
            mask_next = False
            continue
        out.append(token)
        resolved = resolve_option_name(token) if str(token).startswith("-") else None
        if resolved is not None and resolved[0].sensitive and resolved[0].kind != "flag":
            mask_next = True
    return out


def render_command(argv: Sequence[str]) -> str:
    safe = redact_argv(argv)
    if os.name == "nt":
        return subprocess.list2cmdline(safe)
    return shlex.join(safe)


def _default_alias_for(model_path: str) -> str:
    stem = Path(model_path).stem
    stem = re.sub(r"(-\d{5}-of-\d{5}|-00001-of-\d+)$", "", stem, flags=re.IGNORECASE)
    return stem


def _validate_plan(
    items: Dict[str, Dict[str, Any]],
    *,
    model_info: Optional[GgufModelInfo],
    host: str,
    api_key_present: bool,
) -> Tuple[List[str], List[str]]:
    """做取值区间、互斥与安全校验，返回 (warnings, notes)。"""
    warnings: List[str] = []
    notes: List[str] = []

    def val(name: str, default: Any = None) -> Any:
        item = items.get(name)
        if item is None:
            return default
        value = item["value"]
        if get_option(name).kind == "flag":
            # 处理否定形式
            if item.get("negated"):
                return not bool(value)
            return bool(value)
        return value

    # 端口范围
    port_item = items.get("--port")
    if port_item is not None and isinstance(port_item["value"], int):
        if not (1 <= port_item["value"] <= 65535):
            raise LlamaConfigError(f"--port 超出范围：{port_item['value']}")

    # 非回环监听安全提醒
    host_tokens = [h.strip().lower() for h in str(host or "127.0.0.1").split(",") if h.strip()]
    if any(h not in LOOPBACK_HOSTS and not h.startswith("/") and not h.endswith(".sock") for h in host_tokens):
        if not api_key_present:
            warnings.append(
                f"监听地址 {host} 不是回环地址且未设置 --api-key / --api-key-file，任何能访问该端口的客户端都可以调用模型"
            )
        if val("--tools") or val("--agent") or val("--mcp-servers-json") or val("--mcp-servers-config"):
            warnings.append("在非回环地址上启用了内置工具 / Agent，且未强制鉴权，存在远程命令执行风险（可用 --allow-unauthenticated-tools 前的 api-key 收敛）")

    # 开关组合
    if val("--embedding") and val("--rerank"):
        warnings.append("同时启用 --embedding 与 --rerank：llama-server 只能选择其中一种用途，建议二选一")
    if val("--cpu-moe") and val("--n-cpu-moe"):
        warnings.append("--cpu-moe 与 --n-cpu-moe 同时存在，n-cpu-moe 的层数设置会被 cpu-moe 覆盖，建议只保留一个")
    split_mode = str(val("--split-mode") or "")
    if split_mode == "none" and val("--tensor-split"):
        warnings.append("--split-mode none 时 --tensor-split 不生效")
    fa = str(val("--flash-attn") or "").lower()
    ktype = str(val("--cache-type-k") or "f16").lower()
    vtype = str(val("--cache-type-v") or "f16").lower()
    if fa == "off" and (ktype not in ("f16", "bf16", "f32") or vtype not in ("f16", "bf16", "f32")):
        warnings.append("量化 KV 缓存（--cache-type-k/v）通常需要 Flash Attention，--flash-attn off 可能启动失败或退回 f16")
    if val("--grammar") and val("--json-schema"):
        warnings.append("--grammar 与 --json-schema 同时设置，后者可能覆盖前者，建议只用一个")
    if val("--chat-template") and val("--chat-template-file"):
        raise LlamaConfigError("--chat-template 与 --chat-template-file 不能同时设置")
    spec_type = str(val("--spec-type") or "").lower()
    draft_model = val("--spec-draft-model") or val("--spec-draft-hf")
    if spec_type and spec_type != "none":
        draft_kinds = [t for t in spec_type.split(",") if t.startswith("draft-")]
        if draft_kinds and not draft_model:
            warnings.append("--spec-type 指定了需要草稿模型的类型，但没有设置 --spec-draft-model / --spec-draft-hf")
    elif val("--spec-draft-n-max") is not None and not draft_model:
        warnings.append("设置了 --spec-draft-n-max 但没有草稿模型或 --spec-type，投机解码不会生效")
    device = str(val("--device") or "")
    ngl = val("--gpu-layers")
    if device.lower() == "none" and isinstance(ngl, int) and ngl > 0:
        warnings.append("--device none 表示不卸载到 GPU，但 --gpu-layers 又指定了正数，两者冲突")
    # 上下文与模型训练长度
    if model_info and model_info.context_length:
        try:
            ctx = int(val("--ctx-size") or 0)
        except (TypeError, ValueError):
            ctx = 0
        if ctx > model_info.context_length and str(val("--rope-scaling") or "none").lower() == "none" and not (val("--rope-scale") or val("--rope-freq-scale")):
            warnings.append(
                f"--ctx-size {ctx} 超出模型训练上下文 {model_info.context_length}，且未设置 --rope-scaling/--rope-scale，超出部分可能失效或报错"
            )
    # 批大小
    try:
        b = int(val("--batch-size") or 0)
        ub = int(val("--ubatch-size") or 0)
        if b and ub and ub > b:
            warnings.append(f"--ubatch-size ({ub}) 大于 --batch-size ({b})，llama.cpp 会按较小值处理或报错")
    except (TypeError, ValueError):
        pass
    # 并行槽位与上下文
    try:
        parallel = int(val("--parallel") or 1)
    except (TypeError, ValueError):
        parallel = 1
    if parallel > 1 and val("--ctx-size"):
        notes.append(f"并行 {parallel} 个槽位时 --ctx-size {val('--ctx-size')} 为总上下文，每个槽平均分配；需要每槽独占时加 --kv-unified")
    # 弃用项
    for name, item in items.items():
        opt = get_option(name)
        if opt and opt.deprecated:
            notes.append(f"{name} 已被 llama.cpp 标记为弃用：{opt.summary}")
    # 关键字提醒
    fit_val = val("--fit")
    fit_on = fit_val not in (None, False) and str(fit_val).lower() not in ("off", "false", "0")
    if fit_on and val("--gpu-layers") not in (None, "auto", "all"):
        notes.append("--fit on 时显式指定的 --gpu-layers 可能被自动适配结果覆盖")
    return warnings, notes


def build_plan(
    config: LlamaRuntimeConfig,
    *,
    model: Optional[str] = None,
    entry: Optional[Dict[str, Any]] = None,
    profile: Optional[str] = None,
    overrides: Optional[Dict[str, Any]] = None,
    compat: Optional[str] = None,
    host: Optional[str] = None,
    port: Optional[int] = None,
    alias: Optional[str] = None,
    api_key: Optional[str] = None,
    hardware: Optional[Dict[str, Any]] = None,
    binary: Optional[str] = None,
    probe: Optional[Dict[str, Any]] = None,
    extra_args: Sequence[str] = (),
    redact: bool = True,
) -> Dict[str, Any]:
    """生成 llama-server 启动规划（不启动进程）。

    参数优先级（低→高）：预设档位 → 模型条目的 ``args`` → 托管配置（host/port/alias/
    api-key）→ 模型路径/mmproj/分片 → 显式 overrides。overrides 里的键既支持
    llama.cpp 选项名（``--ctx-size`` / ``ctx_size`` / ``-c``），也支持 LM Studio、
    Ollama、llama-cpp-python、vLLM 的参数名（自动翻译并记录来源）。
    """
    model_key = model if (model and model in config.models) else ""
    model_entry: Dict[str, Any] = dict(entry or {})
    if not model_entry and model_key:
        model_entry = dict(config.models[model_key])
    if not model_entry and not model and config.default_model in config.models:
        model_key = config.default_model
        model_entry = dict(config.models[model_key])
    model_hint = model_entry.get("model") or (model if model and not model_key else "") or model_entry.get("path") or ""
    mmproj_hint = str(model_entry.get("mmproj") or "")
    shard_hint = str(model_entry.get("shard") or "")

    state = _PlanState()
    all_notes: List[str] = []

    # 1) 预设档位
    selected_profile = profile or model_entry.get("profile") or config.profile or None
    profile_dict: Optional[Dict[str, Any]] = None
    if selected_profile:
        if selected_profile in config.profiles:
            profile_dict = config.profiles[selected_profile]
        elif selected_profile in PRESETS:
            profile_dict = PRESETS[selected_profile]
        else:
            raise LlamaConfigError(
                f"未知预设档位：{selected_profile}；内置档位：{', '.join(PRESETS)}"
            )
        all_notes.extend(state.apply(profile_dict, f"profile:{selected_profile}"))
    else:
        all_notes.append("未指定预设档位：除显式参数外全部使用 llama-server 自身默认值")

    # 2) 模型条目自带的 args
    if model_entry.get("args"):
        all_notes.extend(state.apply(model_entry["args"], f"model:{model_key or model or 'entry'}"))

    # 3) 托管配置提供的固定参数
    managed: Dict[str, Any] = {}
    managed["--host"] = host if host is not None else config.host
    if port is not None:
        managed["--port"] = port
    elif config.port:
        managed["--port"] = config.port
    effective_alias = alias or model_entry.get("alias") or ""
    if effective_alias:
        managed["--alias"] = effective_alias
    effective_key = api_key if api_key is not None else config.api_key
    if effective_key:
        managed["--api-key"] = effective_key
    all_notes.extend(state.apply(managed, "config"))

    # 4) 模型文件层
    model_info: Optional[GgufModelInfo] = None
    mmproj_info: Optional[GgufModelInfo] = None
    paths_layer: Dict[str, Any] = {}
    model_path = ""
    shards: List[str] = []
    mmproj_path = mmproj_hint
    if model_hint:
        target = resolve_model_target(str(model_hint), model_dirs=config.model_dirs)
        model_path = target["model"]
        shards = list(target["shards"])
        if shard_hint:
            sp = Path(shard_hint)
            if sp.is_file():
                shards = sorted(set(shards + [str(sp)]))
        if not mmproj_path and config.profile != "cpu-only":
            if selected_profile == "vision" or model_entry.get("auto_mmproj"):
                mmproj_path = target.get("mmproj") or ""
        paths_layer["--model"] = model_path
        if len(shards) > 1:
            paths_layer["--ple"] = shards[1:]
            all_notes.append(f"检测到 {len(shards)} 个 GGUF 分片，已把后续分片写入 --ple")
        if mmproj_path:
            paths_layer["--mmproj"] = mmproj_path
    elif not (model_entry.get("args", {}).get("--models-dir") or model_entry.get("args", {}).get("models_dir")):
        # 允许纯路由模式 / 下载模式：只要参数里已经出现 --models-dir / --models-preset / *-default 即可
        pass
    if paths_layer:
        all_notes.extend(state.apply(paths_layer, "paths"))

    # 5) 显式 overrides（最高优先级）
    if overrides:
        if compat:
            compat_result = translate_compat(compat, overrides)
            all_notes.extend(f"兼容[{compat_result['ecosystem']}]：{n}" for n in compat_result["notes"])
            overrides = compat_result["translated"]
        all_notes.extend(state.apply(overrides, "overrides"))

    # 模型信息与缺失检查
    values = state.values()
    has_model_source = bool(values.get("--model") or values.get("--models-dir") or values.get("--models-preset")
                            or values.get("--hf-repo") or values.get("--docker-repo") or values.get("--model-url")
                            or any(str(k).endswith("-default") or str(k).endswith("-spec") for k in values))
    if not has_model_source:
        raise LlamaConfigError(
            "缺少模型：请在 llama.models / default_model 里配置模型，或在 overrides 里提供 model / --models-dir"
        )

    if not values.get("--alias"):
        if model_key:
            state.set("--alias", model_key, "config")
        elif model_path:
            state.set("--alias", _default_alias_for(model_path), "paths")

    # 特殊自动值
    hw = hardware if hardware is not None else probe_hardware()
    for name, item in list(state.items.items()):
        value = item["value"]
        if isinstance(value, str):
            low = value.lower()
            if name in _AUTO_STRINGS and low == "auto":
                if name in ("--threads", "--threads-batch"):
                    cpus = int(hw.get("cpu_count") or 4)
                    state.set(name, max(1, cpus), "auto")
                    all_notes.append(f"{name} auto → {max(1, cpus)}（按 CPU 逻辑核数）")
                elif name == "--models-dir":
                    if not config.model_dirs:
                        raise LlamaConfigError("--models-dir auto 需要先配置 llama.model_dirs")
                    state.set(name, config.model_dirs[0], "auto")
                    all_notes.append(f"--models-dir auto → {config.model_dirs[0]}")

    values = state.values()

    # GGUF 解析
    if values.get("--mmproj"):
        try:
            mmproj_info = read_gguf_metadata(str(values["--mmproj"]))
        except GgufError as exc:
            all_notes.append(f"mmproj 解析失败（不影响启动）：{exc}")
    if values.get("--model"):
        try:
            model_info = read_gguf_metadata(str(values["--model"]))
        except GgufError as exc:
            all_notes.append(f"模型 GGUF 解析失败（不影响启动）：{exc}")
    weight_bytes = 0
    if model_info:
        weight_bytes = model_info.file_size
        for s in shards[1:]:
            try:
                weight_bytes += os.path.getsize(s)
            except OSError:
                pass
    mmproj_bytes = 0
    if mmproj_info:
        mmproj_bytes = mmproj_info.file_size
    elif values.get("--mmproj"):
        try:
            mmproj_bytes = os.path.getsize(str(values["--mmproj"]))
        except OSError:
            pass

    # 二进制与能力探测
    binary_path = binary if binary is not None else resolve_binary(config)
    probe_info = dict(probe) if probe is not None else (probe_binary(binary_path, config=config) if binary_path else {"ok": False, "error": "未找到 llama-server"})
    unsupported = _unsupported_for_binary(list(state.items), probe_info) if probe_info.get("ok") else []

    # 估算
    estimate = estimate_memory(
        model_info, values, hw, total_weight_bytes=weight_bytes or None, mmproj_bytes=mmproj_bytes
    )

    # 校验
    host_value = str(values.get("--host") or config.host or DEFAULT_HOST)
    api_key_present = bool(values.get("--api-key") or values.get("--api-key-file"))
    warnings, val_notes = _validate_plan(
        state.items,
        model_info=model_info,
        host=host_value,
        api_key_present=api_key_present,
    )
    all_notes.extend(val_notes)
    if unsupported:
        warnings.append(
            "当前 llama-server 版本不支持以下选项："
            + "、".join(u["option"] for u in unsupported)
        )

    argv = build_argv(state.items, binary=binary_path or "llama-server", extra_args=extra_args or config.extra_args)
    public_values = {
        name: ("***" if (get_option(name) and get_option(name).sensitive and item["value"] not in (None, "", False)) else item["value"])
        for name, item in state.items.items()
    }
    plan = {
        "ok": True,
        "config": config.to_public(),
        "profile": selected_profile or "",
        "model": model_path or str(values.get("--model") or ""),
        "model_key": model_key,
        "mmproj": str(values.get("--mmproj") or ""),
        "alias": str(values.get("--alias") or ""),
        "host": host_value,
        "port": int(values.get("--port") or config.port or DEFAULT_PORT),
        "values": state.values() if not redact else public_values,
        "items": state.public_items(),
        "argv": (redact_argv(argv) if redact else list(argv)),
        "command": render_command(argv),
        "estimate": estimate,
        "model_info": model_info.to_public() if model_info else None,
        "mmproj_info": mmproj_info.to_public() if mmproj_info else None,
        "binary": {
            "path": binary_path,
            "ok": bool(probe_info.get("ok")),
            "version": probe_info.get("version", ""),
            "build": probe_info.get("build", ""),
            "devices": probe_info.get("devices", []),
            "help_option_count": probe_info.get("help_option_count", 0),
            "error": probe_info.get("error", ""),
        },
        "hardware": {
            "cpu_count": hw.get("cpu_count", 0),
            "ram_total_mib": hw.get("ram_total_mib", 0),
            "ram_free_mib": hw.get("ram_free_mib", 0),
            "gpus": hw.get("gpus", []),
        },
        "unsupported": unsupported,
        "warnings": warnings,
        "notes": [n for n in dict.fromkeys(all_notes) if n],
    }
    return plan


# ---------------------------------------------------------------------------
# 进程托管
# ---------------------------------------------------------------------------

def _pid_alive(pid: int) -> bool:
    if not pid or pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes

            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            handle = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
            if not handle:
                return False
            code = ctypes.c_ulong()
            ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
            ctypes.windll.kernel32.CloseHandle(handle)
            return code.value == 259  # STILL_ACTIVE
        except Exception:
            return False
    try:
        os.kill(int(pid), 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def _terminate_pid(pid: int, timeout: float = 8.0) -> bool:
    """先优雅退出、再强杀；返回进程是否已结束。"""
    if not _pid_alive(pid):
        return True
    deadline = time.time() + max(0.5, timeout)
    if os.name == "nt":
        _run_capture(["taskkill", "/PID", str(pid), "/T"], timeout=5)
        while time.time() < deadline and _pid_alive(pid):
            time.sleep(0.2)
        if _pid_alive(pid):
            _run_capture(["taskkill", "/PID", str(pid), "/T", "/F"], timeout=5)
    else:
        try:
            os.kill(pid, 15)
        except OSError:
            pass
        while time.time() < deadline and _pid_alive(pid):
            time.sleep(0.2)
        if _pid_alive(pid):
            try:
                os.kill(pid, 9)
            except OSError:
                pass
            time.sleep(0.3)
    return not _pid_alive(pid)


def _probe_host(host: str) -> str:
    first = str(host or DEFAULT_HOST).split(",")[0].strip()
    if not first or first.startswith("/") or first.endswith(".sock"):
        return ""
    if first in ("0.0.0.0", "::", "[::]"):
        return "127.0.0.1"
    return first


def _http_json(
    method: str,
    url: str,
    *,
    body: Optional[Dict[str, Any]] = None,
    timeout: float = 3.0,
    headers: Optional[Dict[str, str]] = None,
) -> Tuple[int, Any]:
    data = None
    req_headers = {"Accept": "application/json"}
    if headers:
        req_headers.update(headers)
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        req_headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=req_headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                return resp.status, json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                return resp.status, raw
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace") if hasattr(exc, "read") else ""
        try:
            parsed: Any = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            parsed = raw
        return int(exc.code), parsed
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return 0, {"error": str(exc)}


def _tail_file(path: Path, lines: int = 200, max_bytes: int = 256 * 1024) -> List[str]:
    try:
        size = path.stat().st_size
        with path.open("rb") as fh:
            if size > max_bytes:
                fh.seek(size - max_bytes)
            raw = fh.read()
        text = raw.decode("utf-8", errors="replace")
        all_lines = text.splitlines()
        return all_lines[-lines:] if lines > 0 else all_lines
    except OSError:
        return []


class LlamaServerManager:
    """管理一个 llama-server 实例（状态持久化在 ``<log_dir>/state.json``）。

    设计为 Hub 重启后可接管：状态文件里保存 pid、host/port、启动请求参数与临时命令；
    若当前进程仍在且健康检查通过，则新 Manager 直接沿用，不重复拉起。
    """

    def __init__(self, config: LlamaRuntimeConfig) -> None:
        self.config = config
        self.log_dir = Path(config.log_dir).expanduser()
        self.state_file = self.log_dir / "state.json"
        self.log_file = self.log_dir / "llama-server.log"
        self._lock = threading.RLock()
        self._proc: Optional[subprocess.Popen] = None
        self._watch_thread: Optional[threading.Thread] = None
        self._watch_stop = threading.Event()
        self._restarts = 0

    # ---- 状态文件 ----

    def _ensure_dir(self) -> None:
        try:
            self.log_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass

    def _read_state(self) -> Dict[str, Any]:
        try:
            if self.state_file.is_file():
                data = json.loads(self.state_file.read_text(encoding="utf-8"))
                return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError):
            pass
        return {}

    def _write_state(self, state: Dict[str, Any]) -> None:
        self._ensure_dir()
        tmp = self.state_file.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, self.state_file)
        except OSError:
            pass

    def _clear_state(self) -> None:
        try:
            if self.state_file.is_file():
                self.state_file.unlink()
        except OSError:
            pass

    # ---- 健康检查 ----

    @staticmethod
    def _health(host: str, port: int, timeout: float = 2.0) -> Dict[str, Any]:
        h = _probe_host(host)
        if not h:
            return {"reachable": False, "http_status": 0, "status": "unsupported_host", "body": {}}
        code, body = _http_json("GET", f"http://{h}:{port}/health", timeout=timeout)
        status = "ok"
        if isinstance(body, dict) and body.get("status"):
            status = str(body["status"])
        elif code == 0:
            status = "unreachable"
        elif code != 200:
            status = f"http_{code}"
        return {"reachable": code != 0, "http_status": code, "status": status, "body": body if isinstance(body, dict) else {}}

    @staticmethod
    def _models_probe(host: str, port: int, api_key: str = "", timeout: float = 2.0) -> List[str]:
        h = _probe_host(host)
        if not h:
            return []
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else None
        code, body = _http_json("GET", f"http://{h}:{port}/v1/models", timeout=timeout, headers=headers)
        if code != 200 or not isinstance(body, dict):
            return []
        out: List[str] = []
        for m in body.get("data") or []:
            if isinstance(m, dict) and m.get("id"):
                out.append(str(m["id"]))
        return out

    def _current_pid(self) -> int:
        if self._proc is not None and self._proc.poll() is None:
            return int(self._proc.pid)
        state = self._read_state()
        try:
            pid = int(state.get("pid") or 0)
        except (TypeError, ValueError):
            pid = 0
        return pid if pid and _pid_alive(pid) else 0

    # ---- 查询类 ----

    def status(self, *, probe: bool = True) -> Dict[str, Any]:
        state = self._read_state()
        pid = self._current_pid()
        running = bool(pid)
        host = str(state.get("host") or self.config.host)
        try:
            port = int(state.get("port") or self.config.port)
        except (TypeError, ValueError):
            port = self.config.port
        health: Dict[str, Any] = {}
        served_models: List[str] = []
        if running and probe:
            health = self._health(host, port, timeout=2.0)
            if health.get("http_status") == 200:
                served_models = self._models_probe(host, port, self.config.api_key, timeout=2.0)
        if not running:
            phase = "stopped"
            if state.get("last_error"):
                phase = "failed"
        elif not probe:
            phase = "running"
        elif health.get("http_status") == 200:
            phase = "running"
        elif health.get("reachable"):
            phase = "starting"
        else:
            phase = "unresponsive"
        return {
            "ok": True,
            "phase": phase,
            "running": running,
            "pid": pid or None,
            "host": host,
            "port": port,
            "base_url": f"http://{_probe_host(host) or host}:{port}/v1",
            "model": state.get("model") or "",
            "alias": state.get("alias") or "",
            "profile": state.get("profile") or "",
            "served_models": served_models,
            "health": health,
            "started_at": state.get("started_at"),
            "uptime_s": round(time.time() - float(state.get("started_at") or time.time()), 1) if running else 0,
            "command": state.get("command") or "",
            "log_file": str(self.log_file),
            "restarts": self._restarts,
            "auto_restart": self.config.auto_restart,
            "last_error": state.get("last_error") or "",
            "config": self.config.to_public(),
        }

    def devices(self) -> Dict[str, Any]:
        hardware = probe_hardware()
        binary = resolve_binary(self.config)
        probe = probe_binary(binary, config=self.config) if binary else {"ok": False, "devices": []}
        return {
            "ok": True,
            "hardware": hardware,
            "binary": binary,
            "version": probe.get("version", ""),
            "build": probe.get("build", ""),
            "devices": probe.get("devices", []),
            "nvidia_smi": hardware.get("gpus", []),
            "error": probe.get("error", ""),
        }

    def models(self) -> Dict[str, Any]:
        result = scan_models(self.config.model_dirs)
        result["ok"] = True
        result["default_model"] = self.config.default_model
        result["configured"] = {
            name: {"model": e.get("model", ""), "profile": e.get("profile", ""), "alias": e.get("alias", ""), "has_mmproj": bool(e.get("mmproj"))}
            for name, e in self.config.models.items()
        }
        return result

    def inspect(self, path: str) -> Dict[str, Any]:
        target = resolve_model_target(path, model_dirs=self.config.model_dirs)
        info = read_gguf_metadata(target["model"])
        out: Dict[str, Any] = {
            "ok": True,
            "model": target["model"],
            "shards": target["shards"],
            "mmproj": target["mmproj"],
            "gguf": info.to_public(),
        }
        if target.get("mmproj"):
            try:
                out["mmproj_info"] = read_gguf_metadata(target["mmproj"]).to_public()
            except GgufError as exc:
                out["mmproj_error"] = str(exc)
        return out

    def plan(self, **kwargs: Any) -> Dict[str, Any]:
        return build_plan(self.config, **kwargs)

    def logs(self, lines: int = 200) -> Dict[str, Any]:
        try:
            total = self.log_file.stat().st_size
        except OSError:
            total = 0
        return {
            "ok": True,
            "log_file": str(self.log_file),
            "bytes": total,
            "lines": _tail_file(self.log_file, max(1, min(int(lines or 200), 5000))),
        }

    # ---- 启动 / 停止 ----

    def _build_popen_env(self, binary: str) -> Dict[str, str]:
        env = os.environ.copy()
        env.update({str(k): str(v) for k, v in self.config.env.items()})
        path_parts = _binary_path_env(binary, self.config)
        if path_parts:
            env["PATH"] = os.pathsep.join(path_parts + [env.get("PATH", "")])
            if os.name != "nt":
                old_ld = env.get("LD_LIBRARY_PATH", "")
                env["LD_LIBRARY_PATH"] = os.pathsep.join(path_parts + ([old_ld] if old_ld else []))
        return env

    def start(
        self,
        *,
        model: Optional[str] = None,
        profile: Optional[str] = None,
        overrides: Optional[Dict[str, Any]] = None,
        compat: Optional[str] = None,
        host: Optional[str] = None,
        port: Optional[int] = None,
        wait: bool = True,
        timeout: Optional[float] = None,
        allow_unsupported: bool = False,
    ) -> Dict[str, Any]:
        with self._lock:
            existing_pid = self._current_pid()
            if existing_pid:
                state = self.status(probe=True)
                state["already_running"] = True
                return state

            plan = build_plan(
                self.config,
                model=model,
                profile=profile,
                overrides=overrides,
                compat=compat,
                host=host,
                port=port,
                redact=False,
            )
            binary = str(plan["binary"]["path"] or "")
            if not binary:
                raise LlamaConfigError(
                    "未找到 llama-server 可执行文件：请配置 llama.binary，或把 llama-server 加入 PATH，"
                    "或设置环境变量 Z_AGENTHUB_LLAMA_BINARY"
                )
            if plan.get("unsupported") and not allow_unsupported:
                names = "、".join(u["option"] for u in plan["unsupported"])
                raise LlamaConfigError(
                    f"当前 llama-server（{plan['binary'].get('version') or '未知版本'}）不支持参数：{names}；"
                    "请升级 llama.cpp 或移除这些参数后重试"
                )
            argv: List[str] = list(plan["argv"])
            self._ensure_dir()
            now = time.time()
            header = (
                f"\n===== Z-AgentHub llama-server start {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n"
                f"$ {plan['command']}\n"
            )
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
                        env=self._build_popen_env(binary),
                        creationflags=creationflags,
                    )
            except OSError as exc:
                raise LlamaError(f"启动 llama-server 失败：{exc}") from exc

            self._proc = proc
            request_payload: Dict[str, Any] = {}
            if model is not None:
                request_payload["model"] = model
            if profile is not None:
                request_payload["profile"] = profile
            if compat is not None:
                request_payload["compat"] = compat
            if overrides:
                # 不把敏感字段（api-key 等）写入状态文件
                safe_overrides = {
                    k: v for k, v in overrides.items()
                    if not (get_option(str(k)) and get_option(str(k)).sensitive)
                    and not str(k).lower().endswith("api_key")
                }
                if safe_overrides:
                    request_payload["overrides"] = safe_overrides
            state = {
                "pid": proc.pid,
                "host": plan["host"],
                "port": plan["port"],
                "model": plan["model"],
                "alias": plan["alias"],
                "profile": plan["profile"],
                "request": request_payload,
                "command": plan["command"],
                "argv": redact_argv(argv),
                "binary": binary,
                "started_at": now,
                "status": "starting",
                "last_error": "",
            }
            self._write_state(state)
            if not wait:
                result = self.status(probe=False)
                result["plan"] = {k: plan[k] for k in ("profile", "model", "alias", "command", "warnings", "notes", "estimate", "unsupported")}
                return result

            ready_timeout = float(timeout if timeout is not None else self.config.startup_timeout_s)
            deadline = time.time() + max(1.0, ready_timeout)
            phase = self._wait_ready(proc, plan["host"], plan["port"], deadline)
            if phase == "running":
                state["status"] = "running"
                self._write_state(state)
                self._ensure_watchdog()
                result = self.status(probe=True)
                result["already_running"] = False
                result["plan"] = {k: plan[k] for k in ("profile", "model", "alias", "command", "warnings", "notes", "estimate", "unsupported")}
                return result
            # 启动失败：收集日志尾部并写状态
            code = proc.poll()
            if code is None:
                _terminate_pid(proc.pid, self.config.stop_timeout_s)
                code = proc.poll()
            tail = _tail_file(self.log_file, 30)
            error = f"llama-server 启动失败（退出码 {code}，等待 {ready_timeout:.0f}s 未通过 /health）"
            state.update({"status": "failed", "pid": 0, "last_error": error, "exit_code": code, "log_tail": tail[-12:]})
            self._write_state(state)
            self._proc = None
            return {
                "ok": False,
                "phase": "failed",
                "running": False,
                "error": error,
                "exit_code": code,
                "log_tail": tail[-20:],
                "command": plan["command"],
                "warnings": plan["warnings"],
                "notes": plan["notes"],
            }

    def _wait_ready(self, proc: subprocess.Popen, host: str, port: int, deadline: float) -> str:
        while time.time() < deadline:
            if proc.poll() is not None:
                return "exited"
            health = self._health(host, port, timeout=1.5)
            if health.get("http_status") == 200:
                return "running"
            time.sleep(0.4)
        if proc.poll() is not None:
            return "exited"
        return "timeout"

    def stop(self, *, timeout: Optional[float] = None) -> Dict[str, Any]:
        with self._lock:
            self._stop_watchdog()
            state = self._read_state()
            pid = self._current_pid() or int(state.get("pid") or 0)
            was_running = bool(pid and _pid_alive(pid))
            if not was_running:
                self._proc = None
                if state.get("status") == "failed":
                    # 保留失败信息，不抹掉 last_error
                    return {"ok": True, "stopped": False, "message": "llama-server 当前未在运行", "status": self.status(probe=False)}
                self._clear_state()
                return {"ok": True, "stopped": False, "message": "llama-server 当前未在运行", "status": self.status(probe=False)}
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

    def restart(
        self,
        *,
        model: Optional[str] = None,
        profile: Optional[str] = None,
        overrides: Optional[Dict[str, Any]] = None,
        compat: Optional[str] = None,
        wait: bool = True,
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        with self._lock:
            state = self._read_state()
            req = dict(state.get("request") or {})
            self.stop()
            if model is None and profile is None and overrides is None and compat is None and req:
                model = req.get("model")
                profile = req.get("profile")
                overrides = req.get("overrides")
                compat = req.get("compat")
            return self.start(model=model, profile=profile, overrides=overrides, compat=compat, wait=wait, timeout=timeout)

    # ---- 自动拉起 ----

    def _ensure_watchdog(self) -> None:
        if not self.config.auto_restart:
            return
        if self._watch_thread is not None and self._watch_thread.is_alive():
            return
        self._watch_stop.clear()
        t = threading.Thread(target=self._watch_loop, name="zah-llama-watchdog", daemon=True)
        self._watch_thread = t
        t.start()

    def _stop_watchdog(self) -> None:
        self._watch_stop.set()

    def _watch_loop(self) -> None:  # pragma: no cover - 需真实守护场景
        interval = max(1.0, float(self.config.watch_interval_s or 5.0))
        while not self._watch_stop.wait(interval):
            try:
                with self._lock:
                    state = self._read_state()
                    if not state or state.get("status") != "running":
                        continue
                    if self._current_pid():
                        continue
                    req = dict(state.get("request") or {})
                    self._restarts += 1
                    self.start(
                        model=req.get("model"),
                        profile=req.get("profile"),
                        overrides=req.get("overrides"),
                        compat=req.get("compat"),
                        wait=True,
                    )
            except Exception:
                continue


# ---------------------------------------------------------------------------
# 与 Hub 集成
# ---------------------------------------------------------------------------

def manager_from_hub_config(config: Any, *, workspace: Optional[str] = None) -> LlamaServerManager:
    """从 HubConfig（或普通 dict）构造 Manager。读取 ``llama`` 段并遵循 ``runtime`` 选择。

    ``runtime.backend`` 为 cpu/cuda/auto 时，会按其选择可执行文件与默认预设
    （CPU -> ``cpu-only``，CUDA -> ``balanced``），保证 /api/llama/* 的 plan/start
    与运行时后端选择一致。
    """
    raw: Dict[str, Any] = {}
    runtime_raw: Dict[str, Any] = {}
    base_dir = ""
    ws = workspace or ""
    if isinstance(config, dict):
        raw = dict(config.get("llama") or {})
        if isinstance(config.get("runtime"), dict):
            runtime_raw = dict(config.get("runtime") or {})
    else:
        try:
            all_raw = getattr(config, "raw", None) or {}
            raw = dict(all_raw.get("llama") or {})
            if isinstance(all_raw.get("runtime"), dict):
                runtime_raw = dict(all_raw.get("runtime") or {})
            base_dir = str(getattr(config, "base_dir", "") or "")
            if not ws:
                ws = str(getattr(config, "workspace", "") or "")
        except Exception:
            raw = {}
    runtime_cfg = LlamaRuntimeConfig.from_dict(raw, base_dir=base_dir or None, workspace=ws or None)
    if runtime_raw:
        try:
            from hub_runtime_backends import apply_runtime_to_llama_config
            runtime_cfg = apply_runtime_to_llama_config(
                runtime_cfg, raw, runtime_raw, base_dir=base_dir or None, workspace=ws or None
            )
        except Exception:
            pass
    return LlamaServerManager(runtime_cfg)


def _manager_for(manager: Any) -> LlamaServerManager:
    if isinstance(manager, LlamaServerManager):
        return manager
    return manager_from_hub_config(manager)


def handle_llama_api(
    manager: Any,
    method: str,
    subparts: Sequence[str],
    query: Dict[str, List[str]],
    body: Optional[Dict[str, Any]],
) -> Tuple[int, Dict[str, Any]]:
    """处理 ``/api/llama/*`` 路由，返回 (HTTP 状态码, JSON 字典)。

    GET  /api/llama/options?category=gpu&include_deprecated=1
    GET  /api/llama/compat
    GET  /api/llama/presets
    GET  /api/llama/status
    GET  /api/llama/devices
    GET  /api/llama/models
    GET  /api/llama/logs?lines=200
    POST /api/llama/inspect        {"model": "..."} 或 {"path": "..."}
    POST /api/llama/plan           {"model","profile","overrides","compat","host","port"}
    POST /api/llama/translate      {"ecosystem": "ollama", "params": {...}}
    POST /api/llama/start          {"model","profile","overrides","compat","wait","timeout"}
    POST /api/llama/stop           {}
    POST /api/llama/restart        {...同 start}
    """
    mgr = _manager_for(manager)
    parts = [str(p).lower() for p in subparts if str(p)]
    body = body if isinstance(body, dict) else {}
    try:
        if method == "GET":
            if parts == ["options"]:
                category = (query.get("category") or [""])[0] or None
                include_dep = (query.get("include_deprecated") or ["1"])[0] not in ("0", "false", "no")
                return 200, catalog_public(category=category, include_deprecated=include_dep)
            if parts == ["compat"]:
                return 200, {
                    "ok": True,
                    "request": compat_table(),
                    "ecosystems": {
                        eco: {"params": sorted(table), "notes": {k: COMPAT_NOTES[k] for k in table if k in COMPAT_NOTES}}
                        for eco, table in COMPAT_ALIASES.items()
                    },
                    "server_option_notes": COMPAT_NOTES,
                    "baseline": HELP_BASELINE,
                }
            if parts == ["presets"]:
                return 200, {
                    "ok": True,
                    "presets": [
                        {"name": name, "label": PRESET_LABELS.get(name, ""), "options": dict(PRESETS[name])}
                        for name in PRESETS
                    ],
                    "custom_profiles": sorted(mgr.config.profiles),
                }
            if parts == ["status"]:
                return 200, mgr.status()
            if parts == ["devices"]:
                return 200, mgr.devices()
            if parts == ["models"]:
                return 200, mgr.models()
            if parts == ["logs"]:
                lines = int((query.get("lines") or ["200"])[0] or 200)
                return 200, mgr.logs(lines)
            return 404, {"ok": False, "error": f"未知接口：GET /api/llama/{'/'.join(parts)}"}

        if method == "POST":
            if parts == ["inspect"]:
                target = body.get("model") or body.get("path") or ""
                if not target:
                    return 400, {"ok": False, "error": "缺少 model/path"}
                return 200, mgr.inspect(str(target))
            if parts == ["plan"]:
                plan = mgr.plan(
                    model=body.get("model"),
                    profile=body.get("profile"),
                    overrides=body.get("overrides"),
                    compat=body.get("compat"),
                    host=body.get("host"),
                    port=int(body["port"]) if body.get("port") not in (None, "") else None,
                )
                return 200, plan
            if parts == ["translate"]:
                eco = str(body.get("ecosystem") or "")
                params = body.get("params") or {}
                if not eco:
                    eco = detect_ecosystem(params)
                if not eco:
                    return 400, {"ok": False, "error": "请提供 ecosystem 或可识别的参数名"}
                return 200, {"ok": True, **translate_compat(eco, params)}
            if parts == ["start"]:
                wait = body.get("wait", True)
                timeout = body.get("timeout")
                return 200, mgr.start(
                    model=body.get("model"),
                    profile=body.get("profile"),
                    overrides=body.get("overrides"),
                    compat=body.get("compat"),
                    host=body.get("host"),
                    port=int(body["port"]) if body.get("port") not in (None, "") else None,
                    wait=bool(wait),
                    timeout=float(timeout) if timeout not in (None, "") else None,
                )
            if parts == ["stop"]:
                return 200, mgr.stop()
            if parts == ["restart"]:
                timeout = body.get("timeout")
                return 200, mgr.restart(
                    model=body.get("model"),
                    profile=body.get("profile"),
                    overrides=body.get("overrides"),
                    compat=body.get("compat"),
                    wait=bool(body.get("wait", True)),
                    timeout=float(timeout) if timeout not in (None, "") else None,
                )
            return 404, {"ok": False, "error": f"未知接口：POST /api/llama/{'/'.join(parts)}"}
        return 405, {"ok": False, "error": "仅支持 GET/POST"}
    except LlamaConfigError as exc:
        return 400, {"ok": False, "error": str(exc)}
    except LlamaError as exc:
        return 500, {"ok": False, "error": str(exc)}
    except Exception as exc:  # pragma: no cover - 兜底
        return 500, {"ok": False, "error": f"llama 子系统异常：{exc}"}
