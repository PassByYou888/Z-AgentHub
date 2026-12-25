#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Z-AgentHub local GPU capability bridge / 本地 GPU 能力桥.

The hub and the OpenAI-compatible relay can both drive GPU-backed local models
through this small adapter:

- Image generation: forwards ``/v1/images/generations`` style requests to a
  local ``stable-diffusion.cpp`` ``sd-server`` (CUDA) and decodes the returned
  base64 images to disk.
- Image understanding: sends an image plus a question to a local
  OpenAI-compatible vision model (LM Studio / llama.cpp / vLLM) through
  ``/v1/chat/completions``.

Only the Python standard library is used. Both backends stay optional: when a
backend URL is empty the matching capability reports ``configured: false``.
"""

from __future__ import annotations

import base64
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

try:
    from llama_request_params import apply_request_compat, strip_internal_fields
except ImportError:  # pragma: no cover - package import fallback
    from .llama_request_params import apply_request_compat, strip_internal_fields  # type: ignore

DEFAULT_IMAGE_MODEL = "sdxl-turbo"
DEFAULT_IMAGE_STEPS = 2
DEFAULT_IMAGE_CFG_SCALE = 1.0
DEFAULT_IMAGE_SAMPLER = "euler_a"
DEFAULT_IMAGE_TIMEOUT_S = 600.0
DEFAULT_VISION_MODEL = "qwen3-vl-4b-instruct"
DEFAULT_VISION_TIMEOUT_S = 300.0
DEFAULT_OUTPUT_SUBDIR = ".z_agenthub/gpu-output"
DEFAULT_QUESTION = "请用中文详细描述这张图片的内容。"

_IMAGE_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
    ".gif": "image/gif",
}
_SIZE_RE = re.compile(r"^\s*(\d{2,4})\s*[xX×]\s*(\d{2,4})\s*$")


class GpuError(RuntimeError):
    """Raised when a GPU backend is unavailable or rejects a request."""


class GpuRequestError(GpuError):
    """Raised when the caller supplied invalid GPU request arguments."""


def api_base(url: str) -> str:
    """Normalize a backend URL to its OpenAI-compatible API base (``.../v1``)."""
    text = str(url or "").strip().rstrip("/")
    if not text:
        return ""
    parsed = urllib.parse.urlsplit(text)
    path = (parsed.path or "").rstrip("/")
    if path.endswith("/v1") or path == "/v1":
        return text
    return text + "/v1"


def parse_size(size: Any) -> Tuple[int, int]:
    """Parse ``WIDTHxHEIGHT`` and clamp into the supported 64..2048 range."""
    match = _SIZE_RE.match(str(size or ""))
    if not match:
        raise GpuRequestError("size 必须形如 512x512")
    width = max(64, min(2048, int(match.group(1))))
    height = max(64, min(2048, int(match.group(2))))
    return width, height


def _env_first(env: Mapping[str, str], names: Tuple[str, ...]) -> str:
    for name in names:
        value = str(env.get(name) or "").strip()
        if value:
            return value
    return ""


@dataclass
class GpuConfig:
    enabled: bool = False
    image_backend_url: str = ""
    image_model: str = DEFAULT_IMAGE_MODEL
    image_steps: int = DEFAULT_IMAGE_STEPS
    image_cfg_scale: float = DEFAULT_IMAGE_CFG_SCALE
    image_sampler: str = DEFAULT_IMAGE_SAMPLER
    image_timeout_s: float = DEFAULT_IMAGE_TIMEOUT_S
    vision_backend_url: str = ""
    vision_model: str = DEFAULT_VISION_MODEL
    vision_timeout_s: float = DEFAULT_VISION_TIMEOUT_S
    output_dir: str = ""

    @classmethod
    def from_dict(
        cls,
        data: Optional[Dict[str, Any]],
        *,
        base_dir: Optional[Path] = None,
        workspace: Optional[Path] = None,
        env: Optional[Mapping[str, str]] = None,
    ) -> "GpuConfig":
        raw: Dict[str, Any] = dict(data or {})
        env_map = env if env is not None else os.environ

        image_url = str(raw.get("image_backend_url") or "").strip() or _env_first(
            env_map, ("Z_AGENTHUB_IMAGE_BACKEND_URL",)
        )
        vision_url = str(raw.get("vision_backend_url") or "").strip() or _env_first(
            env_map, ("Z_AGENTHUB_VISION_BACKEND_URL",)
        )
        image_model = str(raw.get("image_model") or "").strip() or _env_first(
            env_map, ("Z_AGENTHUB_IMAGE_MODEL",)
        ) or DEFAULT_IMAGE_MODEL
        vision_model = str(raw.get("vision_model") or "").strip() or _env_first(
            env_map, ("Z_AGENTHUB_VISION_MODEL",)
        ) or DEFAULT_VISION_MODEL

        raw_enabled = raw.get("enabled")
        if raw_enabled is None:
            enabled = bool(image_url or vision_url)
        elif isinstance(raw_enabled, str):
            enabled = raw_enabled.strip().lower() not in ("", "false", "off", "no", "none", "0")
        else:
            enabled = bool(raw_enabled)

        output_dir = str(raw.get("output_dir") or "").strip() or _env_first(
            env_map, ("Z_AGENTHUB_GPU_OUTPUT_DIR",)
        )
        resolved_output = ""
        if output_dir:
            path = Path(output_dir).expanduser()
            if not path.is_absolute():
                anchor = workspace or base_dir or Path.cwd()
                path = anchor / path
            resolved_output = str(path)
        elif workspace is not None:
            resolved_output = str((workspace / DEFAULT_OUTPUT_SUBDIR).resolve())

        try:
            image_steps = int(raw.get("image_steps", DEFAULT_IMAGE_STEPS))
        except (TypeError, ValueError):
            image_steps = DEFAULT_IMAGE_STEPS
        try:
            image_cfg = float(raw.get("image_cfg_scale", DEFAULT_IMAGE_CFG_SCALE))
        except (TypeError, ValueError):
            image_cfg = DEFAULT_IMAGE_CFG_SCALE
        try:
            image_timeout = float(raw.get("image_timeout_s", DEFAULT_IMAGE_TIMEOUT_S))
        except (TypeError, ValueError):
            image_timeout = DEFAULT_IMAGE_TIMEOUT_S
        try:
            vision_timeout = float(raw.get("vision_timeout_s", DEFAULT_VISION_TIMEOUT_S))
        except (TypeError, ValueError):
            vision_timeout = DEFAULT_VISION_TIMEOUT_S

        return cls(
            enabled=enabled,
            image_backend_url=image_url,
            image_model=image_model,
            image_steps=max(1, min(100, image_steps)),
            image_cfg_scale=image_cfg,
            image_sampler=str(raw.get("image_sampler") or DEFAULT_IMAGE_SAMPLER).strip() or DEFAULT_IMAGE_SAMPLER,
            image_timeout_s=max(5.0, image_timeout),
            vision_backend_url=vision_url,
            vision_model=vision_model,
            vision_timeout_s=max(5.0, vision_timeout),
            output_dir=resolved_output,
        )


class GpuBridge:
    """Thin stdlib-only client for the local GPU image/vision backends."""

    def __init__(self, config: GpuConfig) -> None:
        self.config = config
        self.image_base = api_base(config.image_backend_url)
        self.vision_base = api_base(config.vision_backend_url)
        self.output_dir: Optional[Path] = (
            Path(config.output_dir).expanduser() if config.output_dir else None
        )

    @property
    def image_enabled(self) -> bool:
        return bool(self.config.enabled and self.image_base)

    @property
    def vision_enabled(self) -> bool:
        return bool(self.config.enabled and self.vision_base)

    @property
    def enabled(self) -> bool:
        return self.image_enabled or self.vision_enabled

    # ------------------------------------------------------------- HTTP helpers
    @staticmethod
    def _request(method: str, url: str, payload: Optional[Dict[str, Any]], timeout: float) -> Dict[str, Any]:
        data = None
        headers = {"Accept": "application/json"}
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        request = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", errors="replace")[:500]
            except Exception:
                detail = ""
            raise GpuError(f"GPU 后端返回 HTTP {exc.code}：{detail or exc.reason}") from exc
        except urllib.error.URLError as exc:
            raise GpuError(f"无法连接 GPU 后端 {url}：{exc.reason}") from exc
        except TimeoutError as exc:
            raise GpuError(f"GPU 后端请求超时（{timeout}s）：{url}") from exc
        if not raw:
            return {}
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            raise GpuError(f"GPU 后端返回的不是合法 JSON：{exc}") from exc
        if not isinstance(parsed, dict):
            raise GpuError("GPU 后端返回的 JSON 顶层必须是对象")
        return parsed

    def _probe_models(self, base: str, timeout: float = 3.0) -> Dict[str, Any]:
        if not base:
            return {"ok": False, "configured": False, "error": "未配置"}
        try:
            data = self._request("GET", base + "/models", None, timeout)
        except GpuError as exc:
            return {"ok": False, "configured": True, "base_url": base, "error": str(exc)}
        models: List[str] = []
        for item in data.get("data") or []:
            if isinstance(item, dict) and item.get("id"):
                models.append(str(item["id"]))
        return {"ok": True, "configured": True, "base_url": base, "models": models}

    # ------------------------------------------------------------------ status
    def summary(self) -> Dict[str, Any]:
        """Cheap configuration summary without touching the network."""
        return {
            "enabled": self.enabled,
            "image": {
                "configured": self.image_enabled,
                "base_url": self.image_base,
                "model": self.config.image_model,
                "default_steps": self.config.image_steps,
                "default_cfg_scale": self.config.image_cfg_scale,
                "default_sampler": self.config.image_sampler,
            },
            "vision": {
                "configured": self.vision_enabled,
                "base_url": self.vision_base,
                "model": self.config.vision_model,
            },
            "output_dir": str(self.output_dir) if self.output_dir else "",
        }

    def status(self, timeout: float = 3.0) -> Dict[str, Any]:
        """Probe both backends and report reachability plus model lists."""
        image_probe = self._probe_models(self.image_base if self.image_enabled else "", timeout)
        if self.image_base and not self.image_enabled:
            image_probe = {"ok": False, "configured": False, "base_url": self.image_base, "error": "gpu.enabled=false"}
        vision_probe = self._probe_models(self.vision_base if self.vision_enabled else "", timeout)
        if self.vision_base and not self.vision_enabled:
            vision_probe = {"ok": False, "configured": False, "base_url": self.vision_base, "error": "gpu.enabled=false"}
        image_probe.update({
            "model": self.config.image_model,
            "default_steps": self.config.image_steps,
            "default_cfg_scale": self.config.image_cfg_scale,
            "default_sampler": self.config.image_sampler,
        })
        vision_probe.update({"model": self.config.vision_model})
        ok = bool(image_probe.get("ok") or vision_probe.get("ok"))
        return {
            "ok": ok,
            "enabled": self.enabled,
            "image": image_probe,
            "vision": vision_probe,
            "output_dir": str(self.output_dir) if self.output_dir else "",
        }

    # ---------------------------------------------------------- image generate
    def generate_image(
        self,
        prompt: str,
        *,
        size: Any = "512x512",
        n: int = 1,
        steps: Optional[int] = None,
        cfg_scale: Optional[float] = None,
        sampler: Optional[str] = None,
        seed: Optional[int] = None,
        negative_prompt: str = "",
        output_format: str = "png",
        model: Optional[str] = None,
        save_dir: Optional[str] = None,
        filename: Optional[str] = None,
        include_b64: bool = False,
    ) -> Dict[str, Any]:
        if not self.image_enabled:
            raise GpuError(
                "图像生成后端未配置或未启用；请设置 gpu.image_backend_url 或 Z_AGENTHUB_IMAGE_BACKEND_URL"
            )
        text = str(prompt or "").strip()
        if not text:
            raise GpuRequestError("prompt 不能为空")
        width, height = parse_size(size)
        count = max(1, min(4, int(n or 1)))
        steps = int(steps if steps is not None else self.config.image_steps)
        steps = max(1, min(100, steps))
        cfg = float(cfg_scale if cfg_scale is not None else self.config.image_cfg_scale)
        sampler_name = str(sampler or self.config.image_sampler).strip() or self.config.image_sampler
        fmt = str(output_format or "png").strip().lower()
        if fmt not in ("png", "jpeg", "jpg", "webp"):
            raise GpuRequestError("output_format 仅支持 png/jpeg/webp")
        ext = "jpg" if fmt == "jpeg" else fmt

        extra: Dict[str, Any] = {
            "sample_params": {
                "sample_steps": steps,
                "sample_method": sampler_name,
                "guidance": {"txt_cfg": cfg},
            }
        }
        if seed is not None:
            extra["seed"] = int(seed)
        if negative_prompt:
            extra["negative_prompt"] = str(negative_prompt)
        full_prompt = (
            text
            + " <sd_cpp_extra_args>"
            + json.dumps(extra, ensure_ascii=False, separators=(",", ":"))
            + "</sd_cpp_extra_args>"
        )
        payload = {
            "prompt": full_prompt,
            "size": f"{width}x{height}",
            "n": count,
            "output_format": "jpeg" if ext == "jpg" else ext,
        }
        t0 = time.time()
        data = self._request(
            "POST", self.image_base + "/images/generations", payload, self.config.image_timeout_s
        )
        elapsed = time.time() - t0
        items = data.get("data") or []
        if not isinstance(items, list) or not items:
            raise GpuError("GPU 图像后端没有返回任何图片")

        target_dir = Path(save_dir).expanduser() if save_dir else self.output_dir
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        images: List[Dict[str, Any]] = []
        for index, item in enumerate(items):
            if not isinstance(item, dict) or not item.get("b64_json"):
                continue
            b64 = str(item["b64_json"])
            try:
                raw = base64.b64decode(b64)
            except Exception as exc:
                raise GpuError(f"GPU 图像后端返回的 base64 无法解码：{exc}") from exc
            entry: Dict[str, Any] = {"index": index, "bytes": len(raw)}
            if include_b64:
                entry["b64_json"] = b64
            if target_dir is not None:
                target_dir.mkdir(parents=True, exist_ok=True)
                if filename:
                    name = filename if count == 1 or index == 0 else f"{Path(filename).stem}_{index}{Path(filename).suffix}"
                else:
                    name = f"gen_{stamp}_{uuid.uuid4().hex[:8]}_{index}.{ext}"
                path = target_dir / name
                path.write_bytes(raw)
                entry["path"] = str(path)
            images.append(entry)
        if not images:
            raise GpuError("GPU 图像后端返回的 data 中没有 b64_json 图片")
        return {
            "ok": True,
            "model": str(model or self.config.image_model),
            "size": f"{width}x{height}",
            "width": width,
            "height": height,
            "steps": steps,
            "cfg_scale": cfg,
            "sampler": sampler_name,
            "seed": extra.get("seed"),
            "elapsed_s": round(elapsed, 3),
            "created": int(data.get("created") or time.time()),
            "images": images,
        }

    # ----------------------------------------------------------- image reading
    @staticmethod
    def _image_to_url(image: Any) -> str:
        text = str(image or "").strip()
        if not text:
            raise GpuRequestError("image 不能为空（本地图片路径、data URL 或 http URL）")
        lowered = text.lower()
        if lowered.startswith("data:image/") or lowered.startswith("http://") or lowered.startswith("https://"):
            return text
        path = Path(text).expanduser()
        if not path.exists() or not path.is_file():
            raise GpuRequestError(f"图片文件不存在：{text}")
        mime = _IMAGE_MIME.get(path.suffix.lower(), "image/png")
        raw = path.read_bytes()
        if not raw:
            raise GpuRequestError(f"图片文件为空：{text}")
        return f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")

    def describe_image(
        self,
        image: Any,
        *,
        question: Optional[str] = None,
        max_tokens: int = 512,
        temperature: float = 0.2,
        model: Optional[str] = None,
        reasoning_effort: Optional[str] = None,
        extra_params: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        if not self.vision_enabled:
            raise GpuError(
                "视觉后端未配置或未启用；请设置 gpu.vision_backend_url 或 Z_AGENTHUB_VISION_BACKEND_URL"
            )
        image_url = self._image_to_url(image)
        prompt = str(question or DEFAULT_QUESTION).strip() or DEFAULT_QUESTION
        model_name = str(model or self.config.vision_model)
        payload = {
            "model": model_name,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": image_url}},
                    ],
                }
            ],
            "max_tokens": max(16, min(4096, int(max_tokens or 512))),
            "temperature": float(temperature),
        }
        extra: Dict[str, Any] = dict(extra_params) if isinstance(extra_params, dict) else {}
        if reasoning_effort:
            extra["reasoning_effort"] = reasoning_effort
        ignored_params: List[str] = []
        if extra:
            payload = apply_request_compat(payload, extra)
            ignored_params = list(payload.get("_ignored_extra") or [])
            payload = strip_internal_fields(payload)
            payload["model"] = model_name
            payload["messages"] = [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": image_url}},
                    ],
                }
            ]
        t0 = time.time()
        data = self._request(
            "POST", self.vision_base + "/chat/completions", payload, self.config.vision_timeout_s
        )
        elapsed = time.time() - t0
        choices = data.get("choices") or []
        message = (choices[0].get("message") if choices and isinstance(choices[0], dict) else {}) or {}
        answer = message.get("content")
        if isinstance(answer, list):
            answer = "".join(
                str(part.get("text") or "")
                for part in answer
                if isinstance(part, dict)
            )
        return {
            "ok": True,
            "model": model_name,
            "answer": str(answer or "").strip(),
            "elapsed_s": round(elapsed, 3),
            "usage": data.get("usage") or {},
            "ignored_params": ignored_params,
        }


# ------------------------------------------------------------------ hub wiring
def gpu_bridge_from_hub_config(config: Any) -> Optional[GpuBridge]:
    """Build a GpuBridge from a HubConfig, returning None when disabled."""
    raw = getattr(config, "gpu", None) or {}
    if not isinstance(raw, dict):
        return None
    gpu_cfg = GpuConfig.from_dict(
        raw,
        base_dir=getattr(config, "base_dir", None),
        workspace=getattr(config, "workspace", None),
    )
    bridge = GpuBridge(gpu_cfg)
    return bridge if bridge.enabled else None


def register_gpu_tools(
    registry: Any,
    bridge: GpuBridge,
    *,
    workspace: Optional[Path] = None,
) -> Dict[str, Any]:
    """Register ``gpu_generate_image`` and ``gpu_describe_image`` tools."""
    from agent_tools import ToolError, ToolSpec  # local import to avoid cycles

    registered: List[str] = []
    if not bridge.image_enabled and not bridge.vision_enabled:
        return {"ok": False, "registered": [], "warning": "GPU 图像/视觉后端均未配置"}

    if bridge.image_enabled:
        def generate(args: Dict[str, Any]) -> Dict[str, Any]:
            prompt = str(args.get("prompt") or "").strip()
            if not prompt:
                raise ToolError("prompt 不能为空")
            save_dir = None
            filename = None
            raw_path = str(args.get("path") or "").strip()
            if raw_path:
                candidate = Path(raw_path).expanduser()
                if not candidate.is_absolute():
                    candidate = (workspace or Path.cwd()) / candidate
                save_dir = str(candidate.parent)
                filename = candidate.name
            return bridge.generate_image(
                prompt,
                size=args.get("size") or "512x512",
                n=int(args.get("n") or 1),
                steps=args.get("steps"),
                cfg_scale=args.get("cfg_scale"),
                sampler=args.get("sampler"),
                seed=args.get("seed"),
                negative_prompt=str(args.get("negative_prompt") or ""),
                output_format=str(args.get("output_format") or "png"),
                save_dir=save_dir,
                filename=filename,
                include_b64=False,
            )

        registry.register(ToolSpec(
            name="gpu_generate_image",
            description=(
                "调用本机 GPU 图像生成后端（stable-diffusion.cpp sd-server）按文字提示生成图片，"
                "返回保存后的本地图片路径。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "prompt": {"type": "string", "description": "图片描述（必填）"},
                    "negative_prompt": {"type": "string", "description": "反向提示词（可选）"},
                    "size": {"type": "string", "description": "WIDTHxHEIGHT，默认 512x512"},
                    "steps": {"type": "integer", "description": "采样步数，默认使用配置值（turbo 模型为 2）"},
                    "seed": {"type": "integer", "description": "随机种子（可选）"},
                    "path": {"type": "string", "description": "可选输出文件路径（相对工作区或绝对路径）"},
                },
                "required": ["prompt"],
            },
            handler=generate,
            source="gpu",
            risk="write",
            connector="gpu",
        ))
        registered.append("gpu_generate_image")

    if bridge.vision_enabled:
        def describe(args: Dict[str, Any]) -> Dict[str, Any]:
            image = args.get("image") or args.get("image_path") or args.get("image_url")
            if not str(image or "").strip():
                raise ToolError("image 不能为空")
            return bridge.describe_image(
                image,
                question=args.get("question") or args.get("prompt"),
                max_tokens=int(args.get("max_tokens") or 512),
                temperature=float(args.get("temperature") if args.get("temperature") is not None else 0.2),
                reasoning_effort=args.get("reasoning_effort"),
                extra_params=args.get("params") if isinstance(args.get("params"), dict) else None,
            )

        registry.register(ToolSpec(
            name="gpu_describe_image",
            description=(
                "调用本机 GPU 视觉模型（Qwen3-VL 等 OpenAI 兼容视觉服务）看图并回答问题；"
                "image 可为本地图片路径、data URL 或 http URL。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "image": {"type": "string", "description": "图片路径 / data URL / http URL"},
                    "question": {"type": "string", "description": "向视觉模型提出的问题（可选）"},
                    "max_tokens": {"type": "integer", "description": "最大输出 token，默认 512"},
                    "reasoning_effort": {
                        "type": "string",
                        "description": "思考强度（none/low/medium/high 等，可选；none 会同时关闭模板思考）",
                    },
                    "params": {
                        "type": "object",
                        "description": "透传给视觉后端的扩展参数（top_k/min_p/repeat_penalty/chat_template_kwargs 等，可选）",
                    },
                },
                "required": ["image"],
            },
            handler=describe,
            source="gpu",
            risk="read",
            connector="gpu",
        ))
        registered.append("gpu_describe_image")

    return {"ok": True, "registered": registered, "warning": ""}