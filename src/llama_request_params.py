# -*- coding: utf-8 -*-
"""OpenAI 请求侧参数兼容层（面向 llama.cpp server 与通用 OpenAI 兼容后端）。

Z-AgentHub 在调用本地 llama-server（或 LM Studio 等兼容后端）时，常常需要透传
OpenAI 协议之外的采样 / 思考 / 缓存控制参数。本模块定义：

- ``REQUEST_EXTRA_FIELDS``：允许透传的扩展字段白名单及中文说明（同时供后台 API
  与文档生成兼容表）。
- ``apply_request_compat(payload, extra)``：把扩展参数安全地合并进 chat/completions
  请求体，处理别名（repetition_penalty→repeat_penalty、max_completion_tokens→max_tokens、
  enable_thinking→chat_template_kwargs.enable_thinking）与 reasoning_effort="none"
  的思考关闭语义，绝不覆盖 model/messages/stream 等核心字段。
- ``extract_extra_params(payload)``：从中转站收到的请求体里挑出可透传的扩展字段。
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Tuple

# 核心字段不允许被扩展参数覆盖
RESERVED_FIELDS = frozenset({"model", "messages", "stream", "stream_options", "tools"})

# 扩展字段白名单：字段名 -> (类型说明, 中文说明, 备注)
REQUEST_EXTRA_FIELDS: Dict[str, Tuple[str, str, str]] = {
    "temperature": ("float", "采样温度", "已在基础请求中，允许覆盖"),
    "top_p": ("float", "top-p 核采样", "已在基础请求中，允许覆盖"),
    "top_k": ("int", "top-k 采样（llama.cpp 原生支持）", "OpenAI 无此字段，llama-server 支持"),
    "min_p": ("float", "min-p 采样", "llama-server 支持"),
    "typical_p": ("float", "locally typical 采样", "对应 llama-server --typical"),
    "top_n_sigma": ("float", "top-n-sigma 采样", "llama-server 支持"),
    "repeat_penalty": ("float", "重复惩罚", "llama-server 原生字段（1.0=关）"),
    "repetition_penalty": ("float", "重复惩罚（HF 风格别名）", "自动改写为 repeat_penalty"),
    "repeat_last_n": ("int", "重复惩罚回看 token 数", "llama-server 支持"),
    "presence_penalty": ("float", "存在惩罚", "OpenAI 标准字段，透传"),
    "frequency_penalty": ("float", "频率惩罚", "OpenAI 标准字段，透传"),
    "seed": ("int", "随机种子（-1=随机）", "llama-server 支持"),
    "stop": ("str|list", "停止词", "OpenAI 标准，llama-server 支持"),
    "logit_bias": ("dict", "按 token 调整对数概率", "OpenAI 标准字段"),
    "logprobs": ("bool", "返回对数概率", "OpenAI 标准字段"),
    "top_logprobs": ("int", "返回概率最高的 N 个 token", "OpenAI 标准字段"),
    "max_completion_tokens": ("int", "最大输出 token（新字段名）", "自动改写为 max_tokens"),
    "n_predict": ("int", "最大输出 token（llama.cpp 原生名）", "与 max_tokens 等价，llama-server 支持"),
    "n_keep": ("int", "保留的初始提示 token 数", "llama-server 支持"),
    "n_discard": ("int", "丢弃的 KV token 数", "llama-server 支持"),
    "cache_prompt": ("bool", "复用提示词 KV 缓存", "llama-server 支持"),
    "slot_id": ("int", "固定到指定槽位", "llama-server 支持（别名 id_slot）"),
    "id_slot": ("int", "固定到指定槽位（别名）", "自动改写为 slot_id"),
    "ignore_eos": ("bool", "忽略 EOS 继续生成", "llama-server 支持"),
    "mirostat": ("int", "Mirostat 版本（0/1/2）", "llama-server 支持"),
    "mirostat_tau": ("float", "Mirostat 目标熵", "llama-server 支持"),
    "mirostat_eta": ("float", "Mirostat 学习率", "llama-server 支持"),
    "grammar": ("str", "BNF 语法约束", "llama-server 支持"),
    "json_schema": ("dict", "JSON Schema 约束", "llama-server 支持（response_format 的底层字段）"),
    "chat_template_kwargs": ("dict", "传给 Jinja 模板的额外变量", "llama-server / vLLM / SGLang 通用"),
    "reasoning_effort": ("str", "思考强度：none/minimal/low/medium/high/xhigh/max", "透传；none 时自动补 enable_thinking=false"),
    "reasoning_budget": ("int", "思考 token 预算（-1 不限/0 立即结束）", "llama.cpp 请求字段"),
    "reasoning_format": ("str", "思考内容返回格式", "none/deepseek/deepseek-legacy/auto"),
    "enable_thinking": ("bool", "是否启用思考（模板变量快捷方式）", "自动写入 chat_template_kwargs.enable_thinking"),
    "thinking_budget": ("int", "思考预算（模板变量快捷方式）", "自动写入 chat_template_kwargs.thinking_budget"),
    "parallel_tool_calls": ("bool", "允许并行工具调用", "OpenAI 标准字段"),
    "tool_choice": ("str|dict", "工具选择策略", "OpenAI 标准字段"),
    "response_format": ("dict", "结构化输出格式", "OpenAI 标准字段"),
}

# 请求兼容表（供 API / 文档展示）
REQUEST_COMPAT_TABLE: List[Dict[str, str]] = [
    {
        "field": name,
        "type": spec[0],
        "summary": spec[1],
        "notes": spec[2],
    }
    for name, spec in REQUEST_EXTRA_FIELDS.items()
]


def _merge_template_kwargs(payload: Dict[str, Any], updates: Dict[str, Any]) -> None:
    current = payload.get("chat_template_kwargs")
    merged = dict(current) if isinstance(current, dict) else {}
    for key, value in updates.items():
        if value is not None:
            merged[key] = value
    if merged:
        payload["chat_template_kwargs"] = merged


def normalize_reasoning_effort(value: Any) -> Optional[str]:
    """规范化思考强度取值；无法识别返回 None。"""
    if value is None:
        return None
    text = str(value).strip().lower()
    if not text:
        return None
    aliases = {
        "off": "none",
        "false": "none",
        "0": "none",
        "no": "none",
        "disabled": "none",
        "disable": "none",
        "on": "medium",
        "true": "medium",
        "1": "medium",
        "min": "minimal",
        "med": "medium",
        "max": "max",
    }
    text = aliases.get(text, text)
    allowed = {"none", "minimal", "low", "medium", "high", "xhigh", "max", "default"}
    return text if text in allowed else None


def sanitize_extra_params(extra: Optional[Dict[str, Any]]) -> Tuple[Dict[str, Any], List[str]]:
    """过滤扩展参数：只保留白名单字段，返回 (干净字典, 被忽略的字段列表)。"""
    clean: Dict[str, Any] = {}
    ignored: List[str] = []
    if not extra:
        return clean, ignored
    if not isinstance(extra, dict):
        raise ValueError("extra_params 必须是字典")
    for key, value in extra.items():
        if key in RESERVED_FIELDS or key not in REQUEST_EXTRA_FIELDS:
            ignored.append(str(key))
            continue
        if value is None:
            continue
        clean[key] = value
    return clean, ignored


def apply_request_compat(
    payload: Dict[str, Any],
    extra: Optional[Dict[str, Any]] = None,
    *,
    allow_override_core_fields: bool = False,
) -> Dict[str, Any]:
    """把扩展参数合并进 chat/completions 请求体（原地修改并返回 payload）。

    - 白名单之外的字段会被忽略并写入 payload["_ignored_extra"]（不发给上游）。
    - ``repetition_penalty`` → ``repeat_penalty``；``max_completion_tokens`` → ``max_tokens``；
      ``id_slot`` → ``slot_id``。
    - ``enable_thinking`` / ``thinking_budget`` 写入 ``chat_template_kwargs``。
    - ``reasoning_effort`` 为 none/off/0/false 时，自动补充
      ``chat_template_kwargs.enable_thinking = False``，保证 Qwen/DeepSeek 等模板真的关闭思考。
    """
    clean, ignored = sanitize_extra_params(extra)
    for key, value in clean.items():
        if key in RESERVED_FIELDS and not allow_override_core_fields:
            ignored.append(key)
            continue
        if key == "repetition_penalty":
            payload.setdefault("repeat_penalty", value)
            continue
        if key == "max_completion_tokens":
            payload.setdefault("max_tokens", value)
            continue
        if key == "id_slot":
            payload.setdefault("slot_id", value)
            continue
        if key == "enable_thinking":
            _merge_template_kwargs(payload, {"enable_thinking": bool(value)})
            continue
        if key == "thinking_budget":
            _merge_template_kwargs(payload, {"thinking_budget": int(value)})
            continue
        if key == "chat_template_kwargs":
            if isinstance(value, dict):
                _merge_template_kwargs(payload, value)
            continue
        if key == "reasoning_effort":
            effort = normalize_reasoning_effort(value)
            if effort is None:
                ignored.append("reasoning_effort")
                continue
            payload["reasoning_effort"] = effort
            if effort == "none":
                _merge_template_kwargs(payload, {"enable_thinking": False})
            continue
        payload[key] = value
    # 顶层 enable_thinking / thinking_budget（来自 agent 配置直接构造的 extra）
    if "enable_thinking" in payload:
        _merge_template_kwargs(payload, {"enable_thinking": bool(payload.pop("enable_thinking"))})
    if "thinking_budget" in payload:
        _merge_template_kwargs(payload, {"thinking_budget": int(payload.pop("thinking_budget"))})
    if ignored:
        payload["_ignored_extra"] = sorted(set(ignored))
    return payload


def strip_internal_fields(payload: Dict[str, Any]) -> Dict[str, Any]:
    """移除下划线开头的内部字段（如 _ignored_extra），得到可发往上游的纯净请求体。"""
    return {k: v for k, v in payload.items() if not str(k).startswith("_")}


def extract_extra_params(payload: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """从收到的 OpenAI 请求体中提取可透传给上游的扩展字段。"""
    if not isinstance(payload, dict):
        return {}
    extra: Dict[str, Any] = {}
    for field in REQUEST_EXTRA_FIELDS:
        if field in payload and payload[field] is not None:
            # temperature / top_p / tool_choice / response_format 由上层单独处理，这里仍可带上
            extra[field] = payload[field]
    return extra


def compat_table() -> Dict[str, Any]:
    return {
        "fields": REQUEST_COMPAT_TABLE,
        "reserved": sorted(RESERVED_FIELDS),
    }


__all__ = [
    "RESERVED_FIELDS",
    "REQUEST_EXTRA_FIELDS",
    "REQUEST_COMPAT_TABLE",
    "normalize_reasoning_effort",
    "sanitize_extra_params",
    "apply_request_compat",
    "strip_internal_fields",
    "extract_extra_params",
    "compat_table",
]
