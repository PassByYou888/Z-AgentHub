# -*- coding: utf-8 -*-
"""llama.cpp 服务端命令行参数全量目录（Z-AgentHub llama 运行时子系统）。

数据基线：llama-server --help（LM Studio 内置 llama.cpp 构建 runtime 2.90.0，
共 282 个选项）。官方帮助更新时只需重建本文件的 RAW_OPTIONS 数据表，索引、
分类、校验与兼容映射逻辑保持稳定。

设计要点：
- 每个选项记录：规范名、别名（含短选项）、否定形式（--no-xxx）、类型、枚举取值、
  环境变量、默认值、中文摘要、英文原文摘要、分类、弃用/已移除/敏感/可重复标记。
- NAME_INDEX 覆盖规范名、别名、否定形式与短选项，并支持去掉 ``--`` 前缀或用
  snake_case 书写（``ctx_size``、``--ctx-size``、``-c`` 都映射到 ``--ctx-size``）。
- ENV_INDEX 支持从环境变量反查选项（``LLAMA_ARG_*``）。
- COMPAT_ALIASES 把 LM Studio / Ollama / llama-cpp-python / vLLM 生态里常见的
  参数名翻译成 llama.cpp 命令行选项，并给出无法直接对应的提示。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

HELP_BASELINE = "llama-server --help (llama.cpp runtime 2.90.0, LM Studio bundled build)"

# 命令行输出的推荐顺序（同时也是 API 文档里的分类顺序）
CATEGORY_ORDER: Tuple[str, ...] = (
    "model", "download", "gpu", "moe", "context", "batching", "kv", "cache",
    "rope", "threads", "cpu", "memory", "lora", "sampling", "constraint",
    "speculative", "multimodal", "embedding", "chat", "reasoning", "server",
    "router", "webui", "tools", "security", "logging", "meta", "misc",
)

CATEGORY_LABELS: Dict[str, str] = {
    "model": "模型与元数据", "download": "模型下载", "gpu": "GPU 卸载与切分",
    "moe": "MoE 专家放置", "context": "上下文", "batching": "批处理",
    "kv": "KV 缓存", "cache": "提示词 / 槽位缓存", "rope": "RoPE 缩放",
    "threads": "CPU 线程", "cpu": "CPU 亲和与 NUMA", "memory": "内存加载方式",
    "lora": "LoRA 与控制向量", "sampling": "采样", "constraint": "结构化约束",
    "speculative": "投机解码", "multimodal": "多模态（视觉 / 音频 / 视频）",
    "embedding": "向量与重排", "chat": "聊天模板", "reasoning": "思考 / 推理",
    "server": "HTTP 服务", "router": "模型路由模式", "webui": "内置 Web UI",
    "tools": "内置工具与 Agent", "security": "安全与鉴权", "logging": "日志",
    "meta": "元信息命令", "misc": "其它",
}


@dataclass(frozen=True)
class LlamaOption:
    """一个 llama-server 命令行选项的完整描述。"""

    name: str
    aliases: Tuple[str, ...] = ()
    negations: Tuple[str, ...] = ()
    kind: str = "flag"
    choices: Tuple[str, ...] = ()
    env: str = ""
    default: str = ""
    category: str = "misc"
    summary: str = ""
    summary_en: str = ""
    deprecated: bool = False
    removed: bool = False
    sensitive: bool = False
    repeatable: bool = False

    def public(self) -> Dict[str, Any]:
        """转成可 JSON 序列化的字典，供 API / 文档 / CLI 使用。"""
        return {
            "name": self.name,
            "aliases": list(self.aliases),
            "negations": list(self.negations),
            "kind": self.kind,
            "choices": list(self.choices),
            "env": self.env,
            "default": self.default,
            "category": self.category,
            "category_label": CATEGORY_LABELS.get(self.category, self.category),
            "summary": self.summary,
            "summary_en": self.summary_en,
            "deprecated": self.deprecated,
            "removed": self.removed,
            "sensitive": self.sensitive,
            "repeatable": self.repeatable,
        }


def _parse_flags(raw: str) -> Tuple[bool, bool, bool, bool]:
    parts = {p.strip() for p in (raw or "").split(",") if p.strip()}
    return ("deprecated" in parts, "removed" in parts, "sensitive" in parts, "repeatable" in parts)


def _build_catalog() -> "Dict[str, LlamaOption]":
    catalog: Dict[str, LlamaOption] = {}
    for row in RAW_OPTIONS:
        name, aliases, negations, kind, choices, env, default, category, zh, en, flags = row
        deprecated, removed, sensitive, repeatable = _parse_flags(flags)
        catalog[name] = LlamaOption(
            name=name,
            aliases=tuple(aliases or ()),
            negations=tuple(negations or ()),
            kind=kind,
            choices=tuple(choices or ()),
            env=env or "",
            default=default or "",
            category=category,
            summary=zh,
            summary_en=en,
            deprecated=deprecated,
            removed=removed,
            sensitive=sensitive,
            repeatable=repeatable,
        )
    return catalog




# ---------------------------------------------------------------------------
# 数据表：从 llama-server --help 生成的选项全量清单
# 元组字段：(规范名, 别名, 否定形式, 类型, 枚举取值, 环境变量, 默认值, 分类, 中文摘要, 英文摘要, 标记)
# 标记：deprecated/removed/sensitive/repeatable 以逗号连接
# ---------------------------------------------------------------------------

RAW_OPTIONS: Tuple[Tuple[Any, ...], ...] = (
    ('--help', ('-h', '--usage'), (), 'flag', (), '', '', 'meta', '打印帮助并退出', 'print usage and exit', ''),
    ('--version', (), (), 'flag', (), '', '', 'meta', '显示版本与构建信息', 'show version and build info', ''),
    ('--cache-list', ('-cl',), (), 'flag', (), '', '', 'meta', '列出缓存中的模型', 'show list of models in cache', ''),
    ('--completion-bash', (), (), 'flag', (), '', '', 'meta', '输出 bash 补全脚本', 'print source-able bash completion script for llama.cpp', ''),
    ('--threads', ('-t',), (), 'int', (), 'LLAMA_ARG_THREADS', '-1', 'threads', '生成阶段 CPU 线程数', 'number of CPU threads to use during generation (default: -1)', ''),
    ('--threads-batch', ('-tb',), (), 'int', (), '', 'same as --threads', 'threads', '批处理/提示词阶段的 CPU 线程数', 'number of threads to use during batch and prompt processing (default: same as --threads)', ''),
    ('--cpu-mask', ('-C',), (), 'str', (), '', '""', 'cpu', 'CPU 亲和掩码（十六进制）', 'CPU affinity mask: arbitrarily long hex. Complements cpu-range (default: "")', ''),
    ('--cpu-range', ('-Cr',), (), 'str', (), '', '', 'cpu', 'CPU 亲和范围（lo-hi）', 'range of CPUs for affinity. Complements --cpu-mask', ''),
    ('--cpu-strict', (), (), 'enum', ('0', '1'), '', '0', 'cpu', '是否严格绑定 CPU', 'use strict CPU placement (default: 0)', ''),
    ('--prio', (), (), 'int', (), '', '0', 'cpu', '进程/线程优先级（-1..3）', 'set process/thread priority : low(-1), normal(0), medium(1), high(2), realtime(3) (default: 0)', ''),
    ('--poll', (), (), 'int', (), '', '50', 'cpu', '轮询等待级别（0..100）', 'use polling level to wait for work (0 - no polling, default: 50)', ''),
    ('--cpu-mask-batch', ('-Cb',), (), 'str', (), '', 'same as --cpu-mask', 'cpu', '批处理阶段的 CPU 亲和掩码', 'CPU affinity mask: arbitrarily long hex. Complements cpu-range-batch (default: same as --cpu-mask)', ''),
    ('--cpu-range-batch', ('-Crb',), (), 'str', (), '', '', 'cpu', '批处理阶段的 CPU 亲和范围', 'ranges of CPUs for affinity. Complements --cpu-mask-batch', ''),
    ('--cpu-strict-batch', (), (), 'enum', ('0', '1'), '', 'same as --cpu-strict', 'cpu', '批处理阶段是否严格绑定 CPU', 'use strict CPU placement (default: same as --cpu-strict)', ''),
    ('--prio-batch', (), (), 'int', (), '', '0', 'cpu', '批处理阶段线程优先级', 'set process/thread priority : 0-normal, 1-medium, 2-high, 3-realtime (default: 0)', ''),
    ('--poll-batch', (), (), 'enum', ('0', '1'), '', 'same as --poll', 'cpu', '批处理阶段轮询级别', 'use polling to wait for work (default: same as --poll)', ''),
    ('--ctx-size', ('-c',), (), 'int', (), 'LLAMA_ARG_CTX_SIZE', '0, 0 = loaded from model', 'context', '提示词上下文长度（0=取模型默认）', 'size of the prompt context (default: 0, 0 = loaded from model)', ''),
    ('--predict', ('-n', '--n-predict'), (), 'int', (), 'LLAMA_ARG_N_PREDICT', '-1, -1 = infinity', 'sampling', '最大生成 token 数（-1=不限）', 'number of tokens to predict (default: -1, -1 = infinity)', ''),
    ('--batch-size', ('-b',), (), 'int', (), 'LLAMA_ARG_BATCH', '2048', 'batching', '逻辑最大批大小', 'logical maximum batch size (default: 2048)', ''),
    ('--ubatch-size', ('-ub',), (), 'int', (), 'LLAMA_ARG_UBATCH', '512', 'batching', '物理最大批大小', 'physical maximum batch size (default: 512)', ''),
    ('--keep', (), (), 'int', (), '', '0, -1 = all', 'context', '保留初始提示的 token 数（-1=全部）', 'number of tokens to keep from the initial prompt (default: 0, -1 = all)', ''),
    ('--swa-full', (), (), 'flag', (), 'LLAMA_ARG_SWA_FULL', 'false', 'kv', '为滑动窗口注意力使用全尺寸 KV 缓存', 'use full-size SWA cache (default: false) [(more info)](https://github.com/ggml-org/llama.cpp/pull/13194#issuecomment-2868343055)', ''),
    ('--kv-offload-dir', (), (), 'str', (), 'LLAMA_ARG_KV_OFFLOAD_DIR', 'off', 'kv', '把稀疏注意力层 KV 放文件映射到主机内存（Linux/macOS）', 'keep the K/V of sparse attention layers in a file in DIR, mapped to host memory (errors on unsupported models; Linux and macOS only, default: off)', ''),
    ('--flash-attn', ('-fa',), (), 'enum', ('on', 'off', 'auto'), 'LLAMA_ARG_FLASH_ATTN', "'auto'", 'gpu', 'Flash Attention 开关（on/off/auto）', "set Flash Attention use ('on', 'off', or 'auto', default: 'auto')", ''),
    ('--perf', (), ('--no-perf',), 'flag', (), 'LLAMA_ARG_PERF', 'false', 'logging', '启用内部性能计时', 'whether to enable internal libllama performance timings (default: false)', ''),
    ('--escape', ('-e',), ('--no-escape',), 'flag', (), '', 'true', 'misc', '处理转义序列（\\n、\\t 等）', 'whether to process escapes sequences (\\n, \\r, \\t, \\\', \\", \\\\) (default: true)', ''),
    ('--rope-scaling', ('linear', 'yarn}'), (), 'enum', ('none', 'linear', 'yarn'), 'LLAMA_ARG_ROPE_SCALING_TYPE', '', 'rope', 'RoPE 缩放方法（none/linear/yarn）', 'RoPE frequency scaling method, defaults to linear unless specified by the model', ''),
    ('--rope-scale', (), (), 'float', (), 'LLAMA_ARG_ROPE_SCALE', '', 'rope', 'RoPE 上下文扩展倍数', 'RoPE context scaling factor, expands context by a factor of N', ''),
    ('--rope-freq-base', (), (), 'float', (), 'LLAMA_ARG_ROPE_FREQ_BASE', 'loaded from model', 'rope', 'RoPE 基频（NTK-aware）', 'RoPE base frequency, used by NTK-aware scaling (default: loaded from model)', ''),
    ('--rope-freq-scale', (), (), 'float', (), 'LLAMA_ARG_ROPE_FREQ_SCALE', '', 'rope', 'RoPE 频率缩放因子', 'RoPE frequency scaling factor, expands context by a factor of 1/N', ''),
    ('--yarn-orig-ctx', (), (), 'int', (), 'LLAMA_ARG_YARN_ORIG_CTX', '0 = model training context size', 'rope', 'YaRN 原始上下文长度', 'YaRN: original context size of model (default: 0 = model training context size)', ''),
    ('--yarn-ext-factor', (), (), 'float', (), 'LLAMA_ARG_YARN_EXT_FACTOR', '-1.00, 0.0 = full interpolation', 'rope', 'YaRN 外推混合因子', 'YaRN: extrapolation mix factor (default: -1.00, 0.0 = full interpolation)', ''),
    ('--yarn-attn-factor', (), (), 'float', (), 'LLAMA_ARG_YARN_ATTN_FACTOR', '-1.00', 'rope', 'YaRN 注意力幅度缩放', 'YaRN: scale sqrt(t) or attention magnitude (default: -1.00)', ''),
    ('--yarn-beta-slow', (), (), 'float', (), 'LLAMA_ARG_YARN_BETA_SLOW', '-1.00', 'rope', 'YaRN 高维修正 alpha', 'YaRN: high correction dim or alpha (default: -1.00)', ''),
    ('--yarn-beta-fast', (), (), 'float', (), 'LLAMA_ARG_YARN_BETA_FAST', '-1.00', 'rope', 'YaRN 低维修正 beta', 'YaRN: low correction dim or beta (default: -1.00)', ''),
    ('--kv-offload', ('-kvo',), ('-nkvo', '--no-kv-offload'), 'flag', (), 'LLAMA_ARG_KV_OFFLOAD', 'enabled', 'kv', 'KV 缓存是否放 GPU（默认开）', 'whether to enable KV cache offloading (default: enabled)', ''),
    ('--repack', (), ('-nr', '--no-repack'), 'flag', (), 'LLAMA_ARG_REPACK', 'enabled', 'memory', '权重重排优化开关（默认开）', 'whether to enable weight repacking (default: enabled)', ''),
    ('--no-host', (), (), 'flag', (), 'LLAMA_ARG_NO_HOST', '', 'memory', '绕过 host 缓冲以释放额外缓冲', 'bypass host buffer allowing extra buffers to be used', ''),
    ('--cache-type-k', ('-ctk',), (), 'enum', ('f32', 'f16', 'bf16', 'f8_e4m3', 'q8_0', 'q4_0', 'q4_1', 'iq4_nl', 'q5_0', 'q5_1'), 'LLAMA_ARG_CACHE_TYPE_K', 'f16', 'kv', 'K 缓存量化类型', 'KV cache data type for K allowed values: f32, f16, bf16, f8_e4m3, q8_0, q4_0, q4_1, iq4_nl, q5_0, q5_1 (default: f16)', ''),
    ('--cache-type-v', ('-ctv',), (), 'enum', ('f32', 'f16', 'bf16', 'f8_e4m3', 'q8_0', 'q4_0', 'q4_1', 'iq4_nl', 'q5_0', 'q5_1'), 'LLAMA_ARG_CACHE_TYPE_V', 'f16', 'kv', 'V 缓存量化类型', 'KV cache data type for V allowed values: f32, f16, bf16, f8_e4m3, q8_0, q4_0, q4_1, iq4_nl, q5_0, q5_1 (default: f16)', ''),
    ('--rpc', (), (), 'csv', (), 'LLAMA_ARG_RPC', '', 'gpu', '后端 RPC 服务列表（host:port）', 'comma-separated list of RPC servers (host:port)', ''),
    ('--mlock', (), (), 'flag', (), 'LLAMA_ARG_MLOCK', '', 'memory', '锁定内存防止换出（已弃用，改用 --load-mode）', 'DEPRECATED in favor of `--load-mode`: force system to keep model in RAM rather than swapping or compressing', 'deprecated'),
    ('--mmap', (), ('--no-mmap',), 'flag', (), 'LLAMA_ARG_MMAP', '', 'memory', '内存映射加载（已弃用，改用 --load-mode）', 'DEPRECATED in favor of `--load-mode`: whether to memory-map model. (if mmap disabled, slower load but may reduce pageouts if not using mlock)', 'deprecated'),
    ('--direct-io', ('-dio',), ('-ndio', '--no-direct-io'), 'flag', (), 'LLAMA_ARG_DIO', '', 'memory', 'DirectIO 加载（已弃用，改用 --load-mode）', 'DEPRECATED in favor of `--load-mode`: use DirectIO if available', 'deprecated'),
    ('--load-mode', ('-lm',), (), 'enum', ('auto', 'none', 'mmap', 'mlock', 'mmap+mlock', 'dio'), 'LLAMA_ARG_LOAD_MODE', 'auto', 'memory', '模型加载模式（auto/none/mmap/mlock/mmap+mlock/dio）', 'model loading mode (default: auto) - auto: mmap, unless a device does not support it - none: no special loading mode - mmap: memory-map model (if mmap disabled, slower load but may reduce pageouts if not using mlock) - mlock: force system to keep model in RAM rather than swapping or compressing -...', ''),
    ('--lazy-mode', ('-lzm',), (), 'enum', ('on', 'auto', 'off'), 'LLAMA_ARG_LAZY_MODE', 'auto', 'memory', '按需读取大张量（on/auto/off）', 'on-demand reading of certain tensors, for example per-layer embeddings (default: auto) - on: read the rows of such tensors from disk on demand instead of keeping them resident (requires mmap) - auto: on, but only for tensors larger than 4 GiB - off: always keep them resident', ''),
    ('--numa', (), (), 'enum', ('distribute', 'isolate', 'numactl'), 'LLAMA_ARG_NUMA', '', 'cpu', 'NUMA 优化策略（distribute/isolate/numactl）', 'attempt optimizations that help on some NUMA systems - distribute: spread execution evenly over all nodes - isolate: only spawn threads on CPUs on the node that execution started on - numactl: use the CPU map provided by numactl if run without this previously, it is recommended to drop the system...', ''),
    ('--device', ('-dev', 'dev2', '..>'), (), 'csv', (), 'LLAMA_ARG_DEVICE', '', 'gpu', '参与卸载的设备列表（none=不卸载）', "comma-separated list of devices to use for offloading (none = don't offload) use --list-devices to see a list of available devices", ''),
    ('--list-devices', (), (), 'flag', (), '', '', 'meta', '列出可用设备并退出', 'print list of available devices and exit', ''),
    ('--override-tensor', ('-ot', '...'), (), 'list', (), 'LLAMA_ARG_OVERRIDE_TENSOR', '', 'gpu', '按张量名模式覆盖缓冲区类型', 'override tensor buffer type', 'repeatable'),
    ('--cpu-moe', ('-cmoe',), (), 'flag', (), 'LLAMA_ARG_CPU_MOE', '', 'moe', '把全部 MoE 专家权重放 CPU', 'keep all Mixture of Experts (MoE) weights in the CPU', ''),
    ('--n-cpu-moe', ('-ncmoe',), (), 'int', (), 'LLAMA_ARG_N_CPU_MOE', '', 'moe', '前 N 层 MoE 专家权重放 CPU', 'keep the Mixture of Experts (MoE) weights of the first N layers in the CPU', ''),
    ('--moe-cache-mib', (), (), 'int', (), 'LLAMA_ARG_MOE_CACHE_MIB', '0, disabled', 'moe', 'CPU 端 MoE 专家的 GPU 缓存 MiB', 'GPU cache size in MiB for the MoE experts kept in the CPU. with multiple GPUs, it is split among them like the layers (--tensor-split) (default: 0, disabled)', ''),
    ('--moe-cache-cpu-share', (), (), 'float', (), 'LLAMA_ARG_MOE_CACHE_CPU_SHARE', '0.00', 'moe', 'MoE 缓存未命中时由 CPU 计算的比例', 'share of the MoE cache misses that the CPU computes from the host experts instead of uploading them to the GPU once the cache is full, from 0 to 1 (default: 0.00)', ''),
    ('--moe-cache-fit', (), (), 'flag', (), 'LLAMA_ARG_MOE_CACHE_FIT', '', 'moe', '按空闲显存/CPU 自动补全 MoE 缓存参数', 'pick the MoE cache arguments that are not given from the free memory and the CPUs: the experts kept in the CPU, --moe-cache-mib, --load-mode, --threads, --threads-batch, --ubatch-size and --batch-size', ''),
    ('--n-cpu-ffn', ('-ncffn',), (), 'int', (), 'LLAMA_ARG_N_CPU_FFN', '', 'moe', '前 N 层稠密 FFN 权重放 CPU', 'keep the dense FFN weights of the first N layers in the CPU (dense models; for MoE expert weights use --n-cpu-moe)', ''),
    ('--gpu-layers', ('-ngl', '--n-gpu-layers'), (), 'int', (), 'LLAMA_ARG_N_GPU_LAYERS', 'auto', 'gpu', '卸载到显存的层数（N/auto/all）', "max. number of layers to store in VRAM, either an exact number, 'auto', or 'all' (default: auto)", ''),
    ('--split-mode', ('-sm', 'layer', 'row', 'tensor}'), (), 'enum', ('none', 'layer', 'row', 'tensor'), 'LLAMA_ARG_SPLIT_MODE', '', 'gpu', '多 GPU 切分方式（none/layer/row/tensor）', 'how to split the model across multiple GPUs, one of: - none: use one GPU only - layer (default): split layers and KV across GPUs (pipelined) - row: split weight across GPUs by rows (parallelized) - tensor: split weights and KV across GPUs (parallelized, EXPERIMENTAL)', ''),
    ('--tensor-split', ('-ts', 'N1', 'N2', '...'), (), 'csv', (), 'LLAMA_ARG_TENSOR_SPLIT', '', 'gpu', '各 GPU 卸载比例（逗号分隔）', 'fraction of the model to offload to each GPU, comma-separated list of proportions, e.g. 3,1', ''),
    ('--main-gpu', ('-mg',), (), 'int', (), 'LLAMA_ARG_MAIN_GPU', '0', 'gpu', '主 GPU 序号', 'the GPU to use for the model (with split-mode = none), or for intermediate results and KV (with split-mode = row) (default: 0)', ''),
    ('--fit', ('-fit',), (), 'enum', ('on', 'off'), 'LLAMA_ARG_FIT', "'on'", 'gpu', '按设备内存自动调整未指定参数（默认 on）', "whether to adjust unset arguments to fit in device memory ('on' or 'off', default: 'on')", ''),
    ('--fit-target', ('-fitt', 'MiB1', 'MiB2', '...'), (), 'csv', (), 'LLAMA_ARG_FIT_TARGET', '', 'gpu', '--fit 每设备预留余量 MiB', 'target margin per device for --fit, comma-separated list of values, single value is broadcast across all devices, default: 1024', ''),
    ('--fit-device-limit', ('MiB1', 'MiB2', '...'), (), 'csv', (), 'LLAMA_ARG_FIT_DEVICE_LIMIT', '', 'gpu', '--fit 每设备最大投影分配 MiB', 'maximum projected allocation by this load per device, comma-separated in post-visible device order; requires exactly one value per device', ''),
    ('--fit-unified-limit', (), (), 'int', (), 'LLAMA_ARG_FIT_UNIFIED_LIMIT', '', 'gpu', '--fit 主机+设备总分配上限 MiB', 'maximum projected Host plus device allocation by this load, excluding lazily read weights (see --lazy-mode) unless --load-mode is mmap+mlock', ''),
    ('--fit-ctx', ('-fitc',), (), 'int', (), 'LLAMA_ARG_FIT_CTX', '', 'gpu', '--fit 允许缩到的最小上下文', 'minimum ctx size that can be set by --fit option, default: 4096', ''),
    ('--check-tensors', (), (), 'flag', (), '', 'false', 'memory', '校验张量数据合法性', 'check model tensor data for invalid values (default: false)', ''),
    ('--override-kv', ('...',), (), 'list', (), '', '', 'model', '覆盖 GGUF 元数据键值（KEY=TYPE:VALUE）', 'advanced option to override model metadata by key. to specify multiple overrides, either use comma-separated values. types: int, float, bool, str. example: --override-kv tokenizer.ggml.add_bos_token=bool:false,tokenizer.ggml.add_eos_token=bool:false', 'repeatable'),
    ('--op-offload', (), ('--no-op-offload',), 'flag', (), '', 'true', 'gpu', '主机张量运算是否卸载到设备', 'whether to offload host tensor operations to device (default: true)', ''),
    ('--lora', (), (), 'list', (), '', '', 'lora', 'LoRA 适配器路径', 'path to LoRA adapter (use comma-separated values to load multiple adapters)', 'repeatable'),
    ('--lora-scaled', ('...',), (), 'list', (), '', '', 'lora', '带缩放因子的 LoRA 适配器', 'path to LoRA adapter with user defined scaling (format: FNAME:SCALE,...) note: use comma-separated values', 'repeatable'),
    ('--control-vector', (), (), 'list', (), '', '', 'lora', '控制向量路径', 'add a control vector note: use comma-separated values to add multiple control vectors', 'repeatable'),
    ('--control-vector-scaled', ('...',), (), 'list', (), '', '', 'lora', '带缩放的控制向量', 'add a control vector with user defined scaling SCALE note: use comma-separated values (format: FNAME:SCALE,...)', 'repeatable'),
    ('--control-vector-layer-range', (), (), 'str', (), '', '', 'lora', '控制向量起作用的层范围', 'layer range to apply the control vector(s) to, start and end inclusive', ''),
    ('--model', ('-m',), (), 'str', (), 'LLAMA_ARG_MODEL', '', 'model', 'GGUF 模型路径', 'model path to load', ''),
    ('--ple', ('--shard', '...'), (), 'list', (), 'LLAMA_ARG_SHARD', '', 'model', '额外 GGUF 分片文件（可重复）', 'extra GGUF shards for the model, comma separated; may be given more than once paths may live anywhere, including on different drives; --ple is an alias for --shard', 'repeatable'),
    ('--model-url', ('-mu',), (), 'str', (), 'LLAMA_ARG_MODEL_URL', 'unused', 'download', '模型下载 URL', 'model download url (default: unused)', ''),
    ('--docker-repo', ('-dr',), (), 'enum', ('<repo>/]<model>[:quant',), 'LLAMA_ARG_DOCKER_REPO', 'unused', 'download', '从 Docker Hub 模型仓拉取', 'Docker Hub model repository. repo is optional, default to ai/. quant is optional, default to :latest. example: gemma3 (default: unused)', ''),
    ('--hf-repo', ('-hf', '-hfr'), (), 'str', (), 'LLAMA_ARG_HF_REPO', 'unused', 'download', '从 Hugging Face 仓库拉取模型', "Hugging Face model repository; quant is optional, case-insensitive, default to Q4_K_M, or falls back to the first file in the repo if Q4_K_M doesn't exist. mmproj is also downloaded automatically if available. to disable, add --no-mmproj example: ggml-org/GLM-4.7-Flash-GGUF:Q4_K_M (default: unused)", ''),
    ('--hf-file', ('-hff',), (), 'str', (), 'LLAMA_ARG_HF_FILE', 'unused', 'download', '指定 HF 仓库中的文件名', 'Hugging Face model file. If specified, it will override the quant in --hf-repo (default: unused)', ''),
    ('--hf-token', ('-hft',), (), 'str', (), 'HF_TOKEN', 'value from HF_TOKEN environment variable', 'download', 'Hugging Face 访问令牌', 'Hugging Face access token (default: value from HF_TOKEN environment variable)', 'sensitive'),
    ('--log-disable', (), (), 'flag', (), '', '', 'logging', '禁用日志', 'Log disable', ''),
    ('--log-file', (), (), 'str', (), 'LLAMA_ARG_LOG_FILE', '', 'logging', '日志写入文件', 'Log to file', ''),
    ('--log-jsonl', (), ('--no-log-jsonl',), 'flag', (), 'LLAMA_ARG_LOG_JSONL', 'disabled', 'logging', '日志输出为 JSONL', 'Log as JSONL (one JSON object per line) to stdout, this also disables colored logging (default: disabled)', ''),
    ('--log-colors', (), (), 'enum', ('on', 'off', 'auto'), 'LLAMA_ARG_LOG_COLORS', "'auto'", 'logging', '日志彩色开关（on/off/auto）', "Set colored logging ('on', 'off', or 'auto', default: 'auto') 'auto' enables colors when output is to a terminal", ''),
    ('--verbose', ('-v', '--log-verbose'), (), 'flag', (), '', '', 'logging', '最详细日志', 'Set verbosity level to infinity (i.e. log all messages, useful for debugging)', ''),
    ('--offline', (), (), 'flag', (), 'LLAMA_ARG_OFFLINE', '', 'logging', '离线模式（只用缓存，禁止联网）', 'Offline mode: forces use of cache, prevents network access', ''),
    ('--verbosity', ('-lv', '--log-verbosity'), (), 'int', (), 'LLAMA_ARG_LOG_VERBOSITY', '3', 'logging', '日志详细级别（0..5，默认 3）', 'Set the verbosity threshold. Messages with a higher verbosity will be ignored. Values: - 0: generic output - 1: error - 2: warning - 3: info - 4: trace (more info) - 5: debug (default: 3)', ''),
    ('--log-prefix', (), ('--no-log-prefix',), 'flag', (), 'LLAMA_ARG_LOG_PREFIX', '', 'logging', '日志带级别前缀', 'Enable prefix in log messages', ''),
    ('--log-timestamps', (), ('--no-log-timestamps',), 'flag', (), 'LLAMA_ARG_LOG_TIMESTAMPS', '', 'logging', '日志带时间戳', 'Enable timestamps in log messages', ''),
    ('--spec-draft-type-k', ('-ctkd', '--cache-type-k-draft'), (), 'enum', ('f32', 'f16', 'bf16', 'f8_e4m3', 'q8_0', 'q4_0', 'q4_1', 'iq4_nl', 'q5_0', 'q5_1'), 'LLAMA_ARG_SPEC_DRAFT_CACHE_TYPE_K', 'f16', 'speculative', '草稿模型 K 缓存量化类型', 'KV cache data type for K for the draft model allowed values: f32, f16, bf16, f8_e4m3, q8_0, q4_0, q4_1, iq4_nl, q5_0, q5_1 (default: f16)', ''),
    ('--spec-draft-type-v', ('-ctvd', '--cache-type-v-draft'), (), 'enum', ('f32', 'f16', 'bf16', 'f8_e4m3', 'q8_0', 'q4_0', 'q4_1', 'iq4_nl', 'q5_0', 'q5_1'), 'LLAMA_ARG_SPEC_DRAFT_CACHE_TYPE_V', 'f16', 'speculative', '草稿模型 V 缓存量化类型', 'KV cache data type for V for the draft model allowed values: f32, f16, bf16, f8_e4m3, q8_0, q4_0, q4_1, iq4_nl, q5_0, q5_1 (default: f16)', ''),
    ('--samplers', (), (), 'str', (), '', 'penalties;dry;top_n_sigma;top_k;typ_p;to', 'sampling', '采样器链顺序（分号分隔）', "samplers that will be used for generation in the order, separated by ';' (default: penalties;dry;top_n_sigma;top_k;typ_p;top_p;min_p;xtc;temperature)", ''),
    ('--seed', ('-s',), (), 'int', (), '', '-1, use random seed for -1', 'sampling', '随机种子（-1=随机）', 'RNG seed (default: -1, use random seed for -1)', ''),
    ('--sampler-seq', ('--sampling-seq',), (), 'str', (), '', 'edskypmxt', 'sampling', '简化采样器序列（edskypmxt）', 'simplified sequence for samplers that will be used (default: edskypmxt)', ''),
    ('--ignore-eos', (), (), 'flag', (), '', '', 'sampling', '忽略 EOS 继续生成', 'ignore end of stream token and continue generating (implies --logit-bias EOS-inf)', ''),
    ('--temp', ('--temperature',), (), 'float', (), 'LLAMA_ARG_TEMPERATURE', '0.80', 'sampling', '温度', 'temperature (default: 0.80)', ''),
    ('--top-k', (), (), 'int', (), 'LLAMA_ARG_TOP_K', '40, 0 = disabled', 'sampling', 'top-k 采样（0=关）', 'top-k sampling (default: 40, 0 = disabled)', ''),
    ('--top-p', (), (), 'float', (), 'LLAMA_ARG_TOP_P', '0.95, 1.0 = disabled', 'sampling', 'top-p 采样（1.0=关）', 'top-p sampling (default: 0.95, 1.0 = disabled)', ''),
    ('--min-p', (), (), 'float', (), 'LLAMA_ARG_MIN_P', '0.05, 0.0 = disabled', 'sampling', 'min-p 采样（0=关）', 'min-p sampling (default: 0.05, 0.0 = disabled)', ''),
    ('--top-nsigma', ('--top-n-sigma',), (), 'float', (), '', '-1.00, -1.0 = disabled', 'sampling', 'top-n-sigma 采样（-1=关）', 'top-n-sigma sampling (default: -1.00, -1.0 = disabled)', ''),
    ('--xtc-probability', (), (), 'float', (), '', '0.00, 0.0 = disabled', 'sampling', 'XTC 概率（0=关）', 'xtc probability (default: 0.00, 0.0 = disabled)', ''),
    ('--xtc-threshold', (), (), 'float', (), '', '0.10, 1.0 = disabled', 'sampling', 'XTC 阈值', 'xtc threshold (default: 0.10, 1.0 = disabled)', ''),
    ('--typical', ('--typical-p',), (), 'float', (), '', '1.00, 1.0 = disabled', 'sampling', 'locally typical 采样参数 p', 'locally typical sampling, parameter p (default: 1.00, 1.0 = disabled)', ''),
    ('--repeat-last-n', (), (), 'int', (), '', '64, 0 = disabled', 'sampling', '重复惩罚回看 token 数', 'last n tokens to consider for penalize (default: 64, 0 = disabled)', ''),
    ('--repeat-penalty', (), (), 'float', (), 'LLAMA_ARG_REPEAT_PENALTY', '1.00, 1.0 = disabled', 'sampling', '重复惩罚系数（1.0=关）', 'penalize repeat sequence of tokens (default: 1.00, 1.0 = disabled)', ''),
    ('--presence-penalty', (), (), 'float', (), 'LLAMA_ARG_PRESENCE_PENALTY', '0.00, 0.0 = disabled', 'sampling', '存在惩罚', 'repeat alpha presence penalty (default: 0.00, 0.0 = disabled)', ''),
    ('--frequency-penalty', (), (), 'float', (), 'LLAMA_ARG_FREQUENCY_PENALTY', '0.00, 0.0 = disabled', 'sampling', '频率惩罚', 'repeat alpha frequency penalty (default: 0.00, 0.0 = disabled)', ''),
    ('--dry-multiplier', (), (), 'float', (), '', '0.00, 0.0 = disabled', 'sampling', 'DRY 采样倍率（0=关）', 'set DRY sampling multiplier (default: 0.00, 0.0 = disabled)', ''),
    ('--dry-base', (), (), 'float', (), '', '1.75', 'sampling', 'DRY 采样基数', 'set DRY sampling base value (default: 1.75)', ''),
    ('--dry-allowed-length', (), (), 'int', (), '', '2', 'sampling', 'DRY 允许长度', 'set allowed length for DRY sampling (default: 2)', ''),
    ('--dry-penalty-last-n', (), (), 'int', (), '', '64, 0 = disable', 'sampling', 'DRY 回看 token 数', 'set DRY penalty for the last n tokens (default: 64, 0 = disable)', ''),
    ('--dry-sequence-breaker', (), (), 'str', (), '', '', 'sampling', 'DRY 分隔符（none=不用）', 'add sequence breaker for DRY sampling, clearing out default breakers (newline, colon, double-quote, asterisk) in the process; use "none" to not use any sequence breakers', ''),
    ('--adaptive-target', (), (), 'float', (), '', '-1.00', 'sampling', 'adaptive-p 目标概率（<0=关）', 'adaptive-p: select tokens near this probability (valid range 0.0 to 1.0; negative = disabled) (default: -1.00) [(more info)](https://github.com/ggml-org/llama.cpp/pull/17927)', ''),
    ('--adaptive-decay', (), (), 'float', (), '', '0.90', 'sampling', 'adaptive-p 衰减率', 'adaptive-p: decay rate for target adaptation over time. lower values are more reactive, higher values are more stable. (valid range 0.0 to 0.99) (default: 0.90)', ''),
    ('--dynatemp-range', (), (), 'float', (), '', '0.00, 0.0 = disabled', 'sampling', '动态温度范围', 'dynamic temperature range (default: 0.00, 0.0 = disabled)', ''),
    ('--dynatemp-exp', (), (), 'float', (), '', '1.00', 'sampling', '动态温度指数', 'dynamic temperature exponent (default: 1.00)', ''),
    ('--mirostat', (), (), 'enum', ('0', '1', '2'), '', '0, 0 = disabled, 1 = Mirostat, 2 = Miros', 'sampling', 'Mirostat 版本（0=关/1/2）', 'use Mirostat sampling. Top K, Nucleus and Locally Typical samplers are ignored if used. (default: 0, 0 = disabled, 1 = Mirostat, 2 = Mirostat 2.0)', ''),
    ('--mirostat-lr', (), (), 'float', (), '', '0.10', 'sampling', 'Mirostat 学习率 eta', 'Mirostat learning rate, parameter eta (default: 0.10)', ''),
    ('--mirostat-ent', (), (), 'float', (), '', '5.00', 'sampling', 'Mirostat 目标熵 tau', 'Mirostat target entropy, parameter tau (default: 5.00)', ''),
    ('--logit-bias', ('-l',), (), 'list', (), '', '', 'constraint', '按 token_id 调整对数概率', "modifies the likelihood of token appearing in the completion, i.e. `--logit-bias 15043+1` to increase likelihood of token ' Hello', or `--logit-bias 15043-1` to decrease likelihood of token ' Hello'", 'repeatable'),
    ('--grammar', (), (), 'str', (), '', '', 'constraint', 'BNF 语法约束', 'BNF-like grammar to constrain generations (see samples in grammars/ dir)', ''),
    ('--grammar-file', (), (), 'str', (), '', '', 'constraint', '从文件读取语法', 'file to read grammar from', ''),
    ('--json-schema', ('-j',), (), 'json', (), '', '', 'constraint', 'JSON Schema 约束', 'JSON schema to constrain generations (https://json-schema.org/), e.g. `{"type": "object"}` for any JSON object', ''),
    ('--json-schema-file', ('-jf',), (), 'str', (), '', '', 'constraint', '从文件读取 JSON Schema', 'File containing a JSON schema to constrain generations (https://json-schema.org/), e.g. `{"type": "object"}` for any JSON object', ''),
    ('--backend-sampling', ('-bs',), (), 'flag', (), 'LLAMA_ARG_BACKEND_SAMPLING', 'disabled', 'sampling', '启用后端采样（实验）', 'enable backend sampling (experimental) (default: disabled)', ''),
    ('--spec-draft-hf', ('-hfd', '-hfrd', '--hf-repo-draft'), (), 'str', (), 'LLAMA_ARG_SPEC_DRAFT_HF_REPO', 'unused', 'speculative', '草稿模型的 HF 仓库', 'Same as --hf-repo, but for the draft model (default: unused)', ''),
    ('--spec-draft-threads', ('-td', '--threads-draft'), (), 'int', (), '', 'same as --threads', 'speculative', '草稿模型生成线程数', 'number of threads to use during generation (default: same as --threads)', ''),
    ('--spec-draft-threads-batch', ('-tbd', '--threads-batch-draft'), (), 'int', (), '', 'same as --threads-draft', 'speculative', '草稿模型批处理线程数', 'number of threads to use during batch and prompt processing (default: same as --threads-draft)', ''),
    ('--spec-draft-cpu-mask', ('-Cd', '--cpu-mask-draft'), (), 'str', (), '', 'same as --cpu-mask', 'speculative', '草稿模型 CPU 亲和掩码', 'Draft model CPU affinity mask. Complements cpu-range-draft (default: same as --cpu-mask)', ''),
    ('--spec-draft-cpu-range', ('-Crd', '--cpu-range-draft'), (), 'str', (), '', '', 'speculative', '草稿模型 CPU 亲和范围', 'Ranges of CPUs for affinity. Complements --cpu-mask-draft', ''),
    ('--spec-draft-cpu-strict', ('--cpu-strict-draft',), (), 'enum', ('0', '1'), '', 'same as --cpu-strict', 'speculative', '草稿模型严格 CPU 绑定', 'Use strict CPU placement for draft model (default: same as --cpu-strict)', ''),
    ('--spec-draft-prio', ('--prio-draft',), (), 'int', (), '', '0', 'speculative', '草稿模型线程优先级', 'set draft process/thread priority : 0-normal, 1-medium, 2-high, 3-realtime (default: 0)', ''),
    ('--spec-draft-poll', ('--poll-draft',), (), 'enum', ('0', '1'), '', 'same as --poll', 'speculative', '草稿模型轮询级别', 'Use polling to wait for draft model work (default: same as --poll)', ''),
    ('--spec-draft-cpu-mask-batch', ('-Cbd', '--cpu-mask-batch-draft'), (), 'str', (), '', 'same as --cpu-mask', 'speculative', '草稿模型批处理 CPU 掩码', 'Draft model CPU affinity mask. Complements cpu-range-draft (default: same as --cpu-mask)', ''),
    ('--spec-draft-cpu-strict-batch', ('--cpu-strict-batch-draft',), (), 'enum', ('0', '1'), '', '--cpu-strict-draft', 'speculative', '草稿模型批处理严格 CPU 绑定', 'Use strict CPU placement for draft model (default: --cpu-strict-draft)', ''),
    ('--spec-draft-prio-batch', ('--prio-batch-draft',), (), 'int', (), '', '0', 'speculative', '草稿模型批处理优先级', 'set draft process/thread priority : 0-normal, 1-medium, 2-high, 3-realtime (default: 0)', ''),
    ('--spec-draft-poll-batch', ('--poll-batch-draft',), (), 'enum', ('0', '1'), '', '--poll-draft', 'speculative', '草稿模型批处理轮询级别', 'Use polling to wait for draft model work (default: --poll-draft)', ''),
    ('--spec-draft-override-tensor', ('-otd', '--override-tensor-draft', '...'), (), 'list', (), '', '', 'speculative', '草稿模型张量缓冲区覆盖', 'override tensor buffer type for draft model', 'repeatable'),
    ('--spec-draft-cpu-moe', ('-cmoed', '--cpu-moe-draft'), (), 'flag', (), 'LLAMA_ARG_SPEC_DRAFT_CPU_MOE', '', 'speculative', '草稿模型 MoE 专家全放 CPU', 'keep all Mixture of Experts (MoE) weights in the CPU for the draft model', ''),
    ('--spec-draft-n-cpu-moe', ('--spec-draft-ncmoe', '-ncmoed', '--n-cpu-moe-draft'), (), 'int', (), 'LLAMA_ARG_SPEC_DRAFT_N_CPU_MOE', '', 'speculative', '草稿模型前 N 层 MoE 放 CPU', 'keep the Mixture of Experts (MoE) weights of the first N layers in the CPU for the draft model', ''),
    ('--spec-draft-n-max', (), (), 'int', (), 'LLAMA_ARG_SPEC_DRAFT_N_MAX', '3', 'speculative', '投机解码最多草稿 token 数', 'number of tokens to draft for speculative decoding (default: 3)', ''),
    ('--spec-draft-n-min', (), (), 'int', (), 'LLAMA_ARG_SPEC_DRAFT_N_MIN', '0', 'speculative', '投机解码最少草稿 token 数', 'minimum number of draft tokens to use for speculative decoding (default: 0)', ''),
    ('--spec-draft-n-ubatch', (), (), 'int', (), 'LLAMA_ARG_SPEC_DRAFT_N_UBATCH', '0 - same as --n-ubatch', 'speculative', '草稿模型物理批大小', 'physical maximum batch size of the draft context, use a smaller value to spare VRAM (default: 0 - same as --n-ubatch)', ''),
    ('--spec-synth-len', (), (), 'int', (), 'LLAMA_ARG_SPEC_SYNTH_LEN', '', 'speculative', '合成验收长度（仅基准）', 'target mean synthetic acceptance length, including the target token (benchmarking only)', ''),
    ('--spec-synth-rates', ('P1', '...'), (), 'csv', (), 'LLAMA_ARG_SPEC_SYNTH_RATES', '', 'speculative', '合成验收概率（仅基准）', 'comma-separated unconditional per-position synthetic acceptance probabilities (benchmarking only)', ''),
    ('--spec-draft-p-split', ('--draft-p-split',), (), 'float', (), 'LLAMA_ARG_SPEC_DRAFT_P_SPLIT', '0.10', 'speculative', '投机解码分离概率', 'speculative decoding split probability (default: 0.10)', ''),
    ('--spec-draft-p-min', ('--draft-p-min',), (), 'float', (), 'LLAMA_ARG_SPEC_DRAFT_P_MIN', '0.00', 'speculative', '投机解码最小概率', 'minimum speculative decoding probability (greedy) (default: 0.00)', ''),
    ('--spec-draft-backend-sampling', (), ('--no-spec-draft-backend-sampling',), 'flag', (), 'LLAMA_ARG_SPEC_DRAFT_BACKEND_SAMPLING', 'enabled', 'speculative', '草稿采样放后端', 'offload draft sampling to the backend (default: enabled)', ''),
    ('--spec-draft-sampling', ('probabilistic}',), (), 'enum', ('greedy', 'probabilistic'), 'LLAMA_ARG_SPEC_DRAFT_SAMPLING', 'greedy', 'speculative', '草稿采样方式（greedy/probabilistic）', 'how the draft is sampled: greedy takes its argmax, probabilistic samples it and has the target verify by rejection sampling (default: greedy)', ''),
    ('--spec-draft-device', ('-devd', '--device-draft', 'dev2', '..>'), (), 'csv', (), '', 'follows --device', 'speculative', '草稿模型设备列表', "comma-separated list of devices to use for offloading the draft model (none = don't offload, default: follows --device) use --list-devices to see a list of available devices", ''),
    ('--spec-draft-ngl', ('-ngld', '--gpu-layers-draft', '--n-gpu-layers-draft'), (), 'int', (), 'LLAMA_ARG_N_GPU_LAYERS_DRAFT', 'auto', 'speculative', '草稿模型 GPU 层数', "max. number of draft model layers to store in VRAM, either an exact number, 'auto', or 'all' (default: auto)", ''),
    ('--spec-draft-model', ('-md', '--model-draft'), (), 'str', (), 'LLAMA_ARG_SPEC_DRAFT_MODEL', 'unused', 'speculative', '草稿模型路径', 'draft model for speculative decoding (default: unused)', ''),
    ('--spec-type', ('draft-simple', 'draft-eagle3', 'draft-mtp', 'draft-dflash', 'draft-dspark', 'draft-dflash2', 'draft-lilicorr', 'ngram-simple', 'ngram-map-k', 'ngram-map-k4v', 'ngram-mod', 'ngram-cache'), (), 'csv', ('none', 'draft-simple', 'draft-eagle3', 'draft-mtp', 'draft-dflash', 'draft-dflash2', 'draft-dspark', 'draft-lilicorr', 'ngram-simple', 'ngram-map-k', 'ngram-map-k4v', 'ngram-mod', 'ngram-cache'), 'LLAMA_ARG_SPEC_TYPE', 'none', 'speculative', '投机解码类型组合', 'comma-separated list of types of speculative decoding to use (default: none)', ''),
    ('--spec-ngram-mod-n-min', (), (), 'int', (), '', '48', 'speculative', 'ngram-mod 最小草稿数', 'minimum number of ngram tokens to use for ngram-based speculative decoding (default: 48)', ''),
    ('--spec-ngram-mod-n-max', (), (), 'int', (), '', '64', 'speculative', 'ngram-mod 最大草稿数', 'maximum number of ngram tokens to use for ngram-based speculative decoding (default: 64)', ''),
    ('--spec-ngram-mod-n-match', (), (), 'int', (), '', '24', 'speculative', 'ngram-mod 查找长度', 'ngram-mod lookup length (default: 24)', ''),
    ('--spec-ngram-simple-size-n', (), (), 'int', (), '', '12', 'speculative', 'ngram-simple 查找 n', 'ngram size N for ngram-simple speculative decoding, length of lookup n-gram (default: 12)', ''),
    ('--spec-ngram-simple-size-m', (), (), 'int', (), '', '48', 'speculative', 'ngram-simple 草稿 m', 'ngram size M for ngram-simple speculative decoding, length of draft m-gram (default: 48)', ''),
    ('--spec-ngram-simple-min-hits', (), (), 'int', (), '', '1', 'speculative', 'ngram-simple 最小命中', 'minimum hits for ngram-simple speculative decoding (default: 1)', ''),
    ('--spec-ngram-map-k-size-n', (), (), 'int', (), '', '12', 'speculative', 'ngram-map-k 查找 n', 'ngram size N for ngram-map-k speculative decoding, length of lookup n-gram (default: 12)', ''),
    ('--spec-ngram-map-k-size-m', (), (), 'int', (), '', '48', 'speculative', 'ngram-map-k 草稿 m', 'ngram size M for ngram-map-k speculative decoding, length of draft m-gram (default: 48)', ''),
    ('--spec-ngram-map-k-min-hits', (), (), 'int', (), '', '1', 'speculative', 'ngram-map-k 最小命中', 'minimum hits for ngram-map-k speculative decoding (default: 1)', ''),
    ('--spec-ngram-map-k4v-size-n', (), (), 'int', (), '', '12', 'speculative', 'ngram-map-k4v 查找 n', 'ngram size N for ngram-map-k4v speculative decoding, length of lookup n-gram (default: 12)', ''),
    ('--spec-ngram-map-k4v-size-m', (), (), 'int', (), '', '48', 'speculative', 'ngram-map-k4v 草稿 m', 'ngram size M for ngram-map-k4v speculative decoding, length of draft m-gram (default: 48)', ''),
    ('--spec-ngram-map-k4v-min-hits', (), (), 'int', (), '', '1', 'speculative', 'ngram-map-k4v 最小命中', 'minimum hits for ngram-map-k4v speculative decoding (default: 1)', ''),
    ('--draft', ('--draft-n', '--draft-max'), (), 'int', (), 'LLAMA_ARG_DRAFT_MAX', '', 'speculative', '已移除，改用 --spec-draft-n-max', 'the argument has been removed. use --spec-draft-n-max or --spec-ngram-mod-n-max', 'deprecated,removed'),
    ('--draft-min', ('--draft-n-min',), (), 'int', (), 'LLAMA_ARG_DRAFT_MIN', '', 'speculative', '已移除，改用 --spec-draft-n-min', 'the argument has been removed. use --spec-draft-n-min or --spec-ngram-mod-n-min', 'deprecated,removed'),
    ('--spec-ngram-size-n', (), (), 'int', (), '', '', 'speculative', '已移除，改用各 --spec-ngram-*-size-n', 'the argument has been removed. use the respective --spec-ngram-*-size-n or --spec-ngram-mod-n-match', 'deprecated,removed'),
    ('--spec-ngram-size-m', (), (), 'int', (), '', '', 'speculative', '已移除，改用各 --spec-ngram-*-size-m', 'the argument has been removed. use the respective --spec-ngram-*-size-m', 'deprecated,removed'),
    ('--spec-ngram-min-hits', (), (), 'int', (), '', '', 'speculative', '已移除，改用各 --spec-ngram-*-min-hits', 'the argument has been removed. use the respective --spec-ngram-*-min-hits', 'deprecated,removed'),
    ('--lookup-cache-static', ('-lcs',), (), 'str', (), '', '', 'cache', '静态 lookup 缓存文件', 'path to static lookup cache to use for lookup decoding (not updated by generation)', ''),
    ('--lookup-cache-dynamic', ('-lcd',), (), 'str', (), '', '', 'cache', '动态 lookup 缓存文件', 'path to dynamic lookup cache to use for lookup decoding (updated by generation)', ''),
    ('--kv-unified-per-slot', (), (), 'int', (), 'LLAMA_ARG_KV_UNIFIED_PER_SLOT', 'unset, behavior unchanged', 'kv', '每个并行槽的上下文上限', 'context limit per parallel slot (default: unset, behavior unchanged). when set without -c/--ctx-size, the shared KV pool is sized to n_parallel*N', ''),
    ('--ctx-checkpoints', ('-ctxcp', '--swa-checkpoints'), (), 'int', (), 'LLAMA_ARG_CTX_CHECKPOINTS', '32', 'cache', '每槽上下文检查点上限', 'max number of context checkpoints to create per slot (default: 32)[(more info)](https://github.com/ggml-org/llama.cpp/pull/15293)', ''),
    ('--checkpoint-min-step', ('-cms',), (), 'int', (), 'LLAMA_ARG_CHECKPOINT_MIN_SPACING_NT', '8192, 0 = no minimum', 'cache', '检查点最小间距 token 数', 'minimum spacing between context checkpoints in tokens (default: 8192, 0 = no minimum)', ''),
    ('--cache-ram', ('-cram',), (), 'int', (), 'LLAMA_ARG_CACHE_RAM', '8192, 0 for decision models, -1 - no lim', 'cache', '提示词 RAM 缓存上限 MiB（-1 不限）', 'set the maximum cache size in MiB (default: 8192, 0 for decision models, -1 - no limit, 0 - disable)[(more info)](https://github.com/ggml-org/llama.cpp/pull/16391)', ''),
    ('--cache-disk', ('-cdisk',), (), 'str', (), 'LLAMA_ARG_CACHE_DISK', 'disabled, requires cache-ram', 'cache', '提示词磁盘缓存目录（实验）', 'experimental: directory of the disk prompt cache: the prompts that are dropped from the RAM cache are saved there and loaded back when needed, also after a restart (default: disabled, requires cache-ram)', ''),
    ('--cache-disk-max-size', (), (), 'int', (), 'LLAMA_ARG_CACHE_DISK_MAX_SIZE', '-1, -1 - no limit', 'cache', '磁盘缓存上限 MiB', 'set the maximum size of the disk prompt cache directory in MiB, the oldest files are removed first (default: -1, -1 - no limit)', ''),
    ('--cache-disk-min-tokens', (), (), 'int', (), 'LLAMA_ARG_CACHE_DISK_MIN_TOKENS', '1024', 'cache', '写入磁盘缓存的最小 token 数', 'minimum number of tokens for a prompt to be saved to the disk prompt cache, and to gain when one is loaded, fewer tokens are faster to process again than to load (default: 1024)', ''),
    ('--kv-unified', ('-kvu',), ('-no-kvu', '--no-kv-unified'), 'flag', (), 'LLAMA_ARG_KV_UNIFIED', 'enabled if number of slots is auto', 'kv', '统一 KV 缓冲（多槽共享）', 'use single unified KV buffer shared across all sequences (default: enabled if number of slots is auto)', ''),
    ('--cache-idle-slots', (), ('--no-cache-idle-slots',), 'flag', (), 'LLAMA_ARG_CACHE_IDLE_SLOTS', 'enabled, requires cache-ram', 'cache', '空闲槽缓存到提示词缓存', 'save idle slots to the prompt cache on new task, and clear them when using unified KV (default: enabled, requires cache-ram)', ''),
    ('--kv-unified-preempt', (), ('--no-kv-unified-preempt',), 'flag', (), 'LLAMA_ARG_KV_UNIFIED_PREEMPT', 'enabled, requires unified KV', 'kv', '统一 KV 满时暂停最新请求并重算', 'when the unified KV cache is full, pause the newest request and recompute it later instead of failing (default: enabled, requires unified KV)', ''),
    ('--context-shift', (), ('--no-context-shift',), 'flag', (), 'LLAMA_ARG_CONTEXT_SHIFT', 'disabled', 'context', '无限生成时启用上下文移位', 'whether to use context shift on infinite text generation (default: disabled)', ''),
    ('--reverse-prompt', ('-r',), (), 'str', (), '', '', 'misc', '遇到提示词时停止生成', 'halt generation at PROMPT, return control in interactive mode', ''),
    ('--special', ('-sp',), (), 'flag', (), '', 'false', 'misc', '输出特殊 token', 'special tokens output enabled (default: false)', ''),
    ('--warmup', (), ('--no-warmup',), 'flag', (), '', 'enabled', 'server', '启动时做一次空跑预热', 'whether to perform warmup with an empty run (default: enabled)', ''),
    ('--spm-infill', (), (), 'flag', (), '', 'disabled', 'sampling', 'Suffix/Prefix/Middle 填充顺序', 'use Suffix/Prefix/Middle pattern for infill (instead of Prefix/Suffix/Middle) as some models prefer this. (default: disabled)', ''),
    ('--pooling', ('mean', 'cls', 'last', 'rank}'), (), 'enum', ('none', 'mean', 'cls', 'last', 'rank'), 'LLAMA_ARG_POOLING', '', 'embedding', 'embedding 池化类型（none/mean/cls/last/rank）', 'pooling type for embeddings, use model default if unspecified', ''),
    ('--parallel', ('-np',), (), 'int', (), 'LLAMA_ARG_N_PARALLEL', '-1, -1 = auto', 'server', '服务端并行槽数（-1=自动）', 'number of server slots (default: -1, -1 = auto)', ''),
    ('--cont-batching', ('-cb',), ('-nocb', '--no-cont-batching'), 'flag', (), 'LLAMA_ARG_CONT_BATCHING', 'enabled', 'batching', '连续批处理（动态批）', 'whether to enable continuous batching (a.k.a dynamic batching) (default: enabled)', ''),
    ('--mmproj', ('-mm',), (), 'str', (), 'LLAMA_ARG_MMPROJ', '', 'multimodal', '多模态投影文件（mmproj）路径', 'path to a multimodal projector file. see tools/mtmd/README.md note: if -hf is used, this argument can be omitted', ''),
    ('--mmproj-url', ('-mmu',), (), 'str', (), 'LLAMA_ARG_MMPROJ_URL', '', 'multimodal', 'mmproj 下载 URL', 'URL to a multimodal projector file. see tools/mtmd/README.md', ''),
    ('--mmproj-auto', (), ('--no-mmproj', '--no-mmproj-auto'), 'flag', (), 'LLAMA_ARG_MMPROJ_AUTO', 'enabled', 'multimodal', '自动查找并使用 mmproj', 'whether to use multimodal projector file (if available), useful when using -hf (default: enabled)', ''),
    ('--mmproj-offload', (), ('--no-mmproj-offload',), 'flag', (), 'LLAMA_ARG_MMPROJ_OFFLOAD', 'enabled', 'multimodal', 'mmproj 是否卸载到 GPU', 'whether to enable GPU offloading for multimodal projector (default: enabled)', ''),
    ('--mmproj-device', ('-mmdev',), (), 'str', (), 'MTMD_BACKEND_DEVICE', 'follows --device', 'multimodal', 'mmproj 使用的设备', "device to use for multimodal projector (none = don't offload, default: follows --device) use --list-devices to see a list of available devices", ''),
    ('--image-min-tokens', (), (), 'int', (), 'LLAMA_ARG_IMAGE_MIN_TOKENS', 'read from model', 'multimodal', '每张图片最少 token 数', 'minimum number of tokens each image can take, only used by vision models with dynamic resolution (default: read from model)', ''),
    ('--image-max-tokens', (), (), 'int', (), 'LLAMA_ARG_IMAGE_MAX_TOKENS', 'read from model', 'multimodal', '每张图片最多 token 数', 'maximum number of tokens each image can take, only used by vision models with dynamic resolution (default: read from model)', ''),
    ('--mtmd-batch-max-tokens', (), (), 'int', (), 'LLAMA_ARG_MTMD_BATCH_MAX_TOKENS', '1024', 'multimodal', '图像编码批的最大 token 数', 'maximum number of image tokens per batch when encoding images (default: 1024)', ''),
    ('--video-fps', (), (), 'int', (), 'LLAMA_ARG_VIDEO_FPS', '4.0', 'multimodal', '视频抽帧帧率', 'target video frame rate (default: 4.0)', ''),
    ('--video-timestamp-interval', (), (), 'int', (), 'LLAMA_ARG_VIDEO_TIMESTAMP_INTERVAL', '5000', 'multimodal', '视频时间戳间隔毫秒', 'interval in milliseconds between text timestamps (default: 5000)', ''),
    ('--video-ffmpeg-dir', (), (), 'str', (), 'LLAMA_ARG_VIDEO_FFMPEG_DIR', 'search in PATH', 'multimodal', 'ffmpeg/ffprobe 所在目录', 'path to the directory containing ffmpeg and ffprobe (default: search in PATH)', ''),
    ('--alias', ('-a',), (), 'str', (), 'LLAMA_ARG_ALIAS', '', 'server', '模型别名（逗号分隔，供 API 路由）', 'set model name aliases, comma-separated (to be used by API)', ''),
    ('--tags', (), (), 'str', (), 'LLAMA_ARG_TAGS', '', 'server', '模型标签（信息性）', 'set model tags, comma-separated (informational, not used for routing)', ''),
    ('--embd-normalize', (), (), 'int', (), '', '2', 'embedding', 'embedding 归一化方式', 'normalisation for embeddings (default: 2) (-1=none, 0=max absolute int16, 1=taxicab, 2=euclidean, >2=p-norm)', ''),
    ('--host', (), (), 'str', (), 'LLAMA_ARG_HOST', '127.0.0.1', 'server', '监听地址（逗号分隔或 .sock）', 'IP addresses to listen on, comma-separated, or UNIX socket paths ending in .sock; with multiple TCP addresses, :: binds IPv6 only; overlapping addresses result in undefined behavior (default: 127.0.0.1)', ''),
    ('--port', (), (), 'int', (), 'LLAMA_ARG_PORT', '9931', 'server', '监听端口（默认 9931）', 'port to listen (default: 9931)', ''),
    ('--reuse-port', (), (), 'flag', (), 'LLAMA_ARG_REUSE_PORT', 'disabled', 'server', '允许同端口多 socket 绑定', 'allow multiple sockets to bind to the same port (default: disabled)', ''),
    ('--path', (), (), 'str', (), 'LLAMA_ARG_STATIC_PATH', '', 'webui', '静态文件目录', 'path to serve static files from (default: )', ''),
    ('--cors-origins', (), (), 'str', (), 'LLAMA_ARG_CORS_ORIGINS', '*', 'security', 'CORS 允许来源', "comma-separated list of allowed origins for CORS (default: *) if set to special value 'localhost', only allow same-origin requests (e.g. the built-in UI)", ''),
    ('--cors-methods', (), (), 'str', (), 'LLAMA_ARG_CORS_METHODS', 'GET, POST, DELETE, OPTIONS', 'security', 'CORS 允许方法', 'comma-separated list of allowed methods for CORS (default: GET, POST, DELETE, OPTIONS)', ''),
    ('--cors-headers', (), (), 'str', (), 'LLAMA_ARG_CORS_HEADERS', '*', 'security', 'CORS 允许头', 'comma-separated list of allowed headers for CORS (default: *)', ''),
    ('--cors-credentials', (), ('--no-cors-credentials',), 'flag', (), 'LLAMA_ARG_CORS_CREDENTIALS', 'enabled', 'security', 'CORS 允许携带凭据', 'whether to allow credentials for CORS (default: enabled) note: if this is enabled and --cors-origins is set to * (default), the Origin header will be echoed back, and credentials will always be allowed', ''),
    ('--api-prefix', (), (), 'str', (), 'LLAMA_ARG_API_PREFIX', '', 'server', 'API 前缀路径', 'prefix path the server serves from, without the trailing slash (default: )', ''),
    ('--ui-config', ('--webui-config',), (), 'json', (), 'LLAMA_ARG_UI_CONFIG', '', 'webui', '内置 Web UI 默认配置 JSON', 'JSON that provides default UI settings (overrides UI defaults)', ''),
    ('--ui-config-file', ('--webui-config-file',), (), 'str', (), 'LLAMA_ARG_UI_CONFIG_FILE', '', 'webui', 'Web UI 默认配置文件', 'JSON file that provides default UI settings (overrides UI defaults)', ''),
    ('--ui-mcp-proxy', ('--webui-mcp-proxy',), ('--no-ui-mcp-proxy', '--no-webui-mcp-proxy'), 'flag', (), 'LLAMA_ARG_UI_MCP_PROXY', 'disabled', 'webui', '启用 Web UI 的 MCP CORS 代理（实验）', 'experimental: whether to enable MCP CORS proxy, for Llama Chat to reach public MCP servers without CORS headers; local and private addresses are refused unless --ui-mcp-proxy-allow-private-urls is set - do not enable in untrusted environments (default: disabled) note: for security reasons, this w...', ''),
    ('--ui-mcp-proxy-allow-private-urls', (), (), 'flag', (), 'LLAMA_ARG_UI_MCP_PROXY_ALLOW_PRIVATE_URLS', 'disabled, only public addresses', 'webui', '允许 MCP 代理访问内网地址', 'allow the MCP CORS proxy to reach local or private addresses (e.g. MCP servers on localhost or LAN) - anyone who can reach the proxy can then reach your local network (default: disabled, only public addresses) note: only has effect with --ui-mcp-proxy', ''),
    ('--tools', ('TOOL2', '...'), (), 'csv', (), 'LLAMA_ARG_TOOLS', 'no tools', 'tools', '启用内置 Agent 工具（逗号分隔或 all）', 'experimental: whether to enable built-in tools for AI agents - do not enable in untrusted environments (default: no tools) specify "all" to enable all tools available tools: read_file, file_glob_search, grep_search, exec_shell_command, write_file, edit_file, get_info note: for security reasons, t...', ''),
    ('--tools-runtime', (), (), 'str', (), 'LLAMA_ARG_TOOLS_RUNTIME', 'none, use host environment', 'tools', '内置工具运行环境（docker/podman/ssh）', "experimental: run tools in a separate runtime environment (default: none, use host environment) available options: 'docker:<image>', 'podman:<image>': spin up a new container and reuse it for all invocations, clean up on server exit 'docker-container:<id>', 'podman-container:<id>': use an existin...", ''),
    ('--allow-unauthenticated-tools', (), (), 'flag', (), 'LLAMA_ARG_ALLOW_UNAUTHENTICATED_TOOLS', 'disabled', 'security', '非回环地址无 API key 时仍允许工具', 'allow server tools, MCP servers or MCP proxy on a non-loopback address without an API key - only for trusted networks (default: disabled)', ''),
    ('--mcp-servers-config', (), (), 'str', (), 'LLAMA_ARG_MCP_SERVERS_CONFIG', 'none', 'tools', 'MCP 服务配置 JSON 文件', 'experimental: path to JSON file with MCP server definitions (Cursor-compatible format) - do not enable in untrusted environments (default: none) note: for security reasons, this will limit --cors-origins to localhost by default', ''),
    ('--mcp-servers-json', (), (), 'json', (), 'LLAMA_ARG_MCP_SERVERS_JSON', 'none', 'tools', '内联 MCP 服务配置 JSON', 'experimental: inline JSON with MCP server definitions (Cursor-compatible format) - do not enable in untrusted environments (default: none) note: for security reasons, this will limit --cors-origins to localhost by default', ''),
    ('--agent', ('-ag',), ('-no-ag', '--no-agent'), 'flag', (), 'LLAMA_ARG_AGENT', 'disabled', 'tools', '启用 CORS 代理与全部内置工具', 'whether to enable CORS proxy and all built-in tools - do not enable in untrusted environments (default: disabled) note: for security reasons, this will limit --cors-origins to localhost by default', ''),
    ('--ui-agent', (), (), 'flag', (), 'LLAMA_ARG_UI_AGENT', '', 'webui', '已弃用并忽略', "deprecated and ignored: Llama Chat offers the browser's tools and MCP servers on any llama-server", ''),
    ('--ui', ('--webui',), ('--no-ui', '--no-webui'), 'flag', (), 'LLAMA_ARG_UI', 'enabled', 'webui', '启用内置聊天界面 Llama Chat', 'whether to enable Llama Chat, the built-in chat app (default: enabled)', ''),
    ('--connect', (), (), 'flag', (), 'LLAMA_ARG_CONNECT', 'disabled', 'server', '打开 llama-connect 点对点隧道（实验）', '(experimental) open a peer-to-peer tunnel for server using llama-connect (default: disabled)', ''),
    ('--connect-code', (), (), 'str', (), 'LLAMA_ARG_CONNECT_CODE', 'generate a new one for each run', 'server', '--connect 的 40 位配对码', 'manually specify a 40-character code for --connect (default: generate a new one for each run)', 'sensitive'),
    ('--embedding', ('--embeddings',), (), 'flag', (), 'LLAMA_ARG_EMBEDDINGS', 'disabled', 'embedding', '仅作 embedding 模型使用', 'restrict to only support embedding use case; use only with dedicated embedding models (default: disabled)', ''),
    ('--rerank', ('--reranking',), (), 'flag', (), 'LLAMA_ARG_RERANKING', 'disabled', 'embedding', '启用 rerank 端点', 'enable reranking endpoint on server (default: disabled)', ''),
    ('--api-key', (), (), 'str', (), 'LLAMA_API_KEY', 'none', 'security', 'API 访问密钥（可逗号分隔多个）', 'API key to use for authentication, multiple keys can be provided as a comma-separated list (default: none)', 'sensitive'),
    ('--api-key-file', (), (), 'str', (), 'LLAMA_ARG_API_KEY_FILE', 'none', 'security', 'API 密钥文件（每行一个）', 'path to file containing API keys, one per line; lines starting with a hash are treated as comments (default: none)', ''),
    ('--ssl-key-file', (), (), 'str', (), 'LLAMA_ARG_SSL_KEY_FILE', '', 'security', 'PEM SSL 私钥文件', 'path to file a PEM-encoded SSL private key', ''),
    ('--ssl-cert-file', (), (), 'str', (), 'LLAMA_ARG_SSL_CERT_FILE', '', 'security', 'PEM SSL 证书文件', 'path to file a PEM-encoded SSL certificate', ''),
    ('--chat-template-kwargs', (), (), 'json', (), 'LLAMA_ARG_CHAT_TEMPLATE_KWARGS', '', 'chat', '传给聊天模板解析器的 JSON 参数', 'sets additional params for the json template parser, must be a valid json object string, e.g. \'{"key1":"value1","key2":"value2"}\'', ''),
    ('--timeout', ('-to',), (), 'int', (), 'LLAMA_ARG_TIMEOUT', '3600', 'server', '服务端读写超时秒数', 'server read/write timeout in seconds (default: 3600)', ''),
    ('--sse-ping-interval', (), (), 'int', (), 'LLAMA_ARG_SSE_PING_INTERVAL', '30', 'server', 'SSE 心跳间隔秒（-1=关）', 'server SSE ping interval in seconds (-1 = disabled, default: 30)', ''),
    ('--threads-http', (), (), 'int', (), 'LLAMA_ARG_THREADS_HTTP', '-1', 'server', 'HTTP 请求处理线程数', 'number of threads used to process HTTP requests (default: -1)', ''),
    ('--cache-prompt', (), ('--no-cache-prompt',), 'flag', (), 'LLAMA_ARG_CACHE_PROMPT', 'enabled', 'cache', '启用提示词缓存', 'whether to enable prompt caching (default: enabled)', ''),
    ('--cache-reuse', (), (), 'int', (), 'LLAMA_ARG_CACHE_REUSE', '0', 'cache', 'KV 移位复用缓存的最小块', 'min chunk size to attempt reusing from the cache via KV shifting, requires prompt caching to be enabled (default: 0) [(card)](https://ggml.ai/f0.png)', ''),
    ('--metrics', (), (), 'flag', (), 'LLAMA_ARG_ENDPOINT_METRICS', 'disabled', 'server', '启用 Prometheus 指标端点', 'enable prometheus compatible metrics endpoint (default: disabled)', ''),
    ('--props', (), (), 'flag', (), 'LLAMA_ARG_ENDPOINT_PROPS', 'disabled', 'server', '允许 POST /props 修改全局属性', 'enable changing global properties via POST /props (default: disabled)', ''),
    ('--slots', (), ('--no-slots',), 'flag', (), 'LLAMA_ARG_ENDPOINT_SLOTS', 'enabled', 'server', '开放 /slots 监控端点', 'expose slots monitoring endpoint (default: enabled)', ''),
    ('--slot-save-path', (), (), 'str', (), 'LLAMA_ARG_SLOT_SAVE_PATH', 'disabled', 'cache', '槽位 KV 缓存保存目录', 'path to save slot kv cache (default: disabled)', ''),
    ('--media-path', (), (), 'str', (), '', 'disabled', 'multimodal', '本地媒体文件目录（file:// 相对路径）', 'directory for loading local media files; files can be accessed via file:// URLs using relative paths (default: disabled)', ''),
    ('--media-allow-private-urls', (), (), 'flag', (), 'LLAMA_ARG_MEDIA_ALLOW_PRIVATE_URLS', 'disabled, only public addresses', 'security', '允许媒体 URL 指向内网', 'allow http(s) media URLs (e.g. image_url) that point to local or private addresses (default: disabled, only public addresses)', ''),
    ('--models-dir', (), (), 'str', (), 'LLAMA_ARG_MODELS_DIR', 'disabled', 'router', '路由模式下扫描模型的目录', 'directory containing models for the router server (default: disabled)', ''),
    ('--models-preset', (), (), 'str', (), 'LLAMA_ARG_MODELS_PRESET', 'disabled', 'router', '路由模式模型预置 INI 文件', 'path to INI file containing model presets for the router server (default: disabled)', ''),
    ('--models-max', (), (), 'int', (), 'LLAMA_ARG_MODELS_MAX', '4, 0 = unlimited', 'router', '路由模式同时加载模型上限', 'for router server, maximum number of models to load simultaneously (default: 4, 0 = unlimited)', ''),
    ('--models-memory-margin', (), (), 'int', (), 'LLAMA_ARG_MODELS_MEMORY_MARGIN', '0, 0 = disabled', 'router', '路由模式每设备预留显存 MiB', 'for router server, MiB of device memory to keep free per device, unload LRU models until a new one fits (default: 0, 0 = disabled)', ''),
    ('--service-sock', (), (), 'str', (), 'LLAMA_ARG_SERVICE_SOCK', 'disabled', 'router', '路由模式 service API 的 UNIX socket', "for router server, UNIX socket (ending in .sock) of the service API used by 'llama service' (default: disabled)", ''),
    ('--models-autoload', (), ('--no-models-autoload',), 'flag', (), 'LLAMA_ARG_MODELS_AUTOLOAD', 'enabled', 'router', '路由模式自动加载模型', 'for router server, whether to automatically load models (default: enabled)', ''),
    ('--jinja', (), ('--no-jinja',), 'flag', (), 'LLAMA_ARG_JINJA', 'enabled', 'chat', '使用 Jinja 聊天模板引擎（默认开）', 'whether to use jinja template engine for chat (default: enabled)', ''),
    ('--prompt-hints', (), (), 'enum', ('on', 'off'), 'LLAMA_ARG_PROMPT_HINTS', "'on'", 'chat', '在提示词里加入工具选择提示', "add tool-choice hints to chat prompts ('on' or 'off', default: 'on')", ''),
    ('--reasoning-format', (), (), 'enum', ('none', 'deepseek', 'deepseek-legacy', 'auto'), 'LLAMA_ARG_THINK', 'auto', 'reasoning', '思考内容提取格式（none/deepseek/deepseek-legacy/auto）', "controls whether thought tags are allowed and/or extracted from the response, and in which format they're returned; one of: - none: leaves thoughts unparsed in `message.content` - deepseek: puts thoughts in `message.reasoning_content` - deepseek-legacy: keeps `<think>` tags in `message.content` w...", ''),
    ('--reasoning', ('-rea',), (), 'enum', ('on', 'off', 'auto'), 'LLAMA_ARG_REASONING', "'auto' (detect from template", 'reasoning', '聊天是否启用思考（on/off/auto）', "Use reasoning/thinking in the chat ('on', 'off', or 'auto', default: 'auto' (detect from template))", ''),
    ('--reasoning-effort', (), (), 'enum', ('default', 'minimal', 'low', 'medium', 'high', 'xhigh', 'max'), 'LLAMA_ARG_REASONING_EFFORT', 'default', 'reasoning', '思考强度档位（default/minimal/low/medium/high/xhigh/max）', "reasoning effort level given to the chat template: 'default' to keep the template default, or a level such as 'minimal', 'low', 'medium', 'high', 'xhigh' or 'max' (default: default)", ''),
    ('--reasoning-budget', (), (), 'int', (), 'LLAMA_ARG_THINK_BUDGET', '-1', 'reasoning', '思考 token 预算（-1 不限/0 立即结束/N）', 'token budget for thinking: -1 for unrestricted, 0 for immediate end, N>0 for token budget (default: -1)', ''),
    ('--reasoning-budget-message', (), (), 'str', (), 'LLAMA_ARG_THINK_BUDGET_MESSAGE', 'none', 'reasoning', '预算耗尽时注入的提示语', 'message injected before the end-of-thinking tag when reasoning budget is exhausted (default: none)', ''),
    ('--reasoning-preserve', (), ('--no-reasoning-preserve',), 'flag', (), 'LLAMA_ARG_REASONING_PRESERVE', 'enabled', 'reasoning', '在整段历史里保留思考轨迹', "preserve reasoning trace in the full history, not just the last assistant message (default: enabled) compatible with certain templates having 'supports_preserve_reasoning' capability example: https://docs.z.ai/guides/capabilities/thinking-mode#preserved-thinking", ''),
    ('--chat-template', (), (), 'str', (), 'LLAMA_ARG_CHAT_TEMPLATE', "template taken from model's metadata", 'chat', '指定内置或自定义 Jinja 聊天模板', "set custom jinja chat template (default: template taken from model's metadata) if suffix/prefix are specified, template will be disabled only commonly used templates are accepted (unless --jinja is set before this flag): list of built-in templates: bailing, bailing-think, bailing2, chatglm3, chat...", ''),
    ('--chat-template-file', (), (), 'str', (), 'LLAMA_ARG_CHAT_TEMPLATE_FILE', "template taken from model's metadata", 'chat', '从文件读取聊天模板', "set custom jinja chat template file (default: template taken from model's metadata) if suffix/prefix are specified, template will be disabled only commonly used templates are accepted (unless --jinja is set before this flag): list of built-in templates: bailing, bailing-think, bailing2, chatglm3,...", ''),
    ('--skip-chat-parsing', (), ('--no-skip-chat-parsing',), 'flag', (), 'LLAMA_ARG_SKIP_CHAT_PARSING', 'disabled', 'chat', '强制纯内容解析，不解析思考与工具调用', 'force a pure content parser, even if a Jinja template is specified; model will output everything in the content section, including any reasoning and/or tool calls (default: disabled)', ''),
    ('--prefill-assistant', (), ('--no-prefill-assistant',), 'flag', (), 'LLAMA_ARG_PREFILL_ASSISTANT', 'prefill enabled', 'chat', '助手最后一条消息是否预填充', "whether to prefill the assistant's response if the last message is an assistant message (default: prefill enabled) when this flag is set, if the last message is an assistant message then it will be treated as a full message and not prefilled", ''),
    ('--chat-input-special', (), ('--no-chat-input-special',), 'flag', (), 'LLAMA_ARG_CHAT_INPUT_SPECIAL', 'enabled', 'chat', '解析用户输入中的特殊 token', 'experimental: whether to parse special tokens from user input messages in chat completions, does not affect the raw /completions endpoint (default: enabled) note: this is not a security feature, do not rely on it to prevent prompt injection', ''),
    ('--slot-prompt-similarity', ('-sps',), (), 'float', (), '', '0.10, 0.0 = disabled', 'cache', '槽位复用的提示词相似度阈值', 'how much the prompt of a request must match the prompt of a slot in order to use that slot (default: 0.10, 0.0 = disabled)', ''),
    ('--lora-init-without-apply', (), (), 'flag', (), '', 'disabled', 'lora', '仅加载 LoRA 不立即应用', 'load LoRA adapters without applying them (apply later via POST /lora-adapters) (default: disabled)', ''),
    ('--sleep-idle-seconds', (), (), 'int', (), '', '-1; -1 = disabled', 'server', '空闲多少秒后服务休眠（-1=关）', 'number of seconds of idleness after which the server will sleep (default: -1; -1 = disabled)', ''),
    ('--log-prompts-dir', (), (), 'str', (), '', 'disabled', 'logging', '把提示词写入目录（调试）', 'Log prompts to directory (auto-created if not present; only used for debugging, default: disabled)', ''),
    ('--tts-lang', (), (), 'str', (), '', '', 'multimodal', '语音生成语言（ISO 639-1）', 'language (ISO 639-1) for audio generation see docs/multimodal/tts.md for per-model usage notes', ''),
    ('--tts-voice', (), (), 'str', (), '', '', 'multimodal', '语音生成音色', 'voice for audio generation (model-dependent) see docs/multimodal/tts.md for per-model usage notes', ''),
    ('--embd-gemma-default', (), (), 'flag', (), '', '', 'download', '使用内置 EmbeddingGemma 默认模型（会联网下载）', 'use default EmbeddingGemma model (note: can download weights from the internet)', ''),
    ('--fim-qwen-1.5b-default', (), (), 'flag', (), '', '', 'download', '使用内置 Qwen2.5-Coder-1.5B 默认模型（会联网下载）', 'use default Qwen 2.5 Coder 1.5B (note: can download weights from the internet)', ''),
    ('--fim-qwen-3b-default', (), (), 'flag', (), '', '', 'download', '使用内置 Qwen2.5-Coder-3B 默认模型（会联网下载）', 'use default Qwen 2.5 Coder 3B (note: can download weights from the internet)', ''),
    ('--fim-qwen-7b-default', (), (), 'flag', (), '', '', 'download', '使用内置 Qwen2.5-Coder-7B 默认模型（会联网下载）', 'use default Qwen 2.5 Coder 7B (note: can download weights from the internet)', ''),
    ('--fim-qwen-7b-spec', (), (), 'flag', (), '', '', 'download', '使用内置 Qwen2.5-Coder-7B + 0.5B 草稿（会联网下载）', 'use Qwen 2.5 Coder 7B + 0.5B draft for speculative decoding (note: can download weights from the internet)', ''),
    ('--fim-qwen-14b-spec', (), (), 'flag', (), '', '', 'download', '使用内置 Qwen2.5-Coder-14B + 0.5B 草稿（会联网下载）', 'use Qwen 2.5 Coder 14B + 0.5B draft for speculative decoding (note: can download weights from the internet)', ''),
    ('--fim-qwen-30b-default', (), (), 'flag', (), '', '', 'download', '使用内置 Qwen3-Coder-30B-A3B 默认模型（会联网下载）', 'use default Qwen 3 Coder 30B A3B Instruct (note: can download weights from the internet)', ''),
    ('--gpt-oss-20b-default', (), (), 'flag', (), '', '', 'download', '使用内置 gpt-oss-20b（会联网下载）', 'use gpt-oss-20b (note: can download weights from the internet)', ''),
    ('--gpt-oss-120b-default', (), (), 'flag', (), '', '', 'download', '使用内置 gpt-oss-120b（会联网下载）', 'use gpt-oss-120b (note: can download weights from the internet)', ''),
    ('--vision-gemma-4b-default', (), (), 'flag', (), '', '', 'download', '使用内置 Gemma3-4B 视觉模型（会联网下载）', 'use Gemma 3 4B QAT (note: can download weights from the internet)', ''),
    ('--vision-gemma-12b-default', (), (), 'flag', (), '', '', 'download', '使用内置 Gemma3-12B 视觉模型（会联网下载）', 'use Gemma 3 12B QAT (note: can download weights from the internet)', ''),
    ('--spec-default', (), (), 'flag', (), '', '', 'speculative', '启用默认投机解码配置', 'enable default speculative decoding config', ''),
)

CATALOG: Dict[str, LlamaOption] = _build_catalog()


def _norm_token(token: str) -> str:
    t = str(token).strip().lower()
    if t.startswith("--"):
        t = t[2:]
    elif t.startswith("-"):
        t = t[1:]
    return t.replace("_", "-")


NAME_INDEX: Dict[str, Tuple[str, bool]] = {}
ENV_INDEX: Dict[str, str] = {}
for _opt_name, _opt in CATALOG.items():
    NAME_INDEX[_norm_token(_opt_name)] = (_opt_name, False)
    for _alias in _opt.aliases:
        NAME_INDEX[_norm_token(_alias)] = (_opt_name, False)
    for _neg in _opt.negations:
        NAME_INDEX[_norm_token(_neg)] = (_opt_name, True)
    if _opt.env:
        ENV_INDEX[_opt.env.upper()] = _opt_name


def resolve_option_name(key: str) -> Optional[Tuple[LlamaOption, bool]]:
    """把任意写法的选项名解析为 ``(LlamaOption, 是否否定形式)``；未知返回 None。"""
    if not isinstance(key, str) or not key.strip():
        return None
    hit = NAME_INDEX.get(_norm_token(key))
    if hit is None:
        return None
    return CATALOG[hit[0]], hit[1]


def get_option(key: str) -> Optional[LlamaOption]:
    hit = resolve_option_name(key)
    return hit[0] if hit else None


def all_options() -> List[LlamaOption]:
    return list(CATALOG.values())


def options_by_category(category: Optional[str] = None) -> Dict[str, List[LlamaOption]]:
    """按分类分组返回选项；category 为空时返回全部分组（按 CATEGORY_ORDER 排序）。"""
    grouped: Dict[str, List[LlamaOption]] = {}
    for opt in CATALOG.values():
        if category and opt.category != category:
            continue
        grouped.setdefault(opt.category, []).append(opt)
    order = {name: idx for idx, name in enumerate(CATEGORY_ORDER)}
    return dict(sorted(grouped.items(), key=lambda kv: order.get(kv[0], 999)))


def catalog_public(category: Optional[str] = None, include_deprecated: bool = True) -> Dict[str, Any]:
    """给 HTTP API / CLI 用的目录视图。"""
    grouped = options_by_category(category)
    groups = []
    total = 0
    for cat, opts in grouped.items():
        items = [o.public() for o in opts if include_deprecated or not o.deprecated]
        total += len(items)
        groups.append({
            "category": cat,
            "label": CATEGORY_LABELS.get(cat, cat),
            "options": items,
        })
    return {
        "baseline": HELP_BASELINE,
        "total": total,
        "categories": groups,
    }


# ---------------------------------------------------------------------------
# 生态兼容别名：把其它运行时/框架常见的参数名翻译成 llama.cpp 选项
# 值的形式：
#   "canonical": 直接对应
#   ("canonical", "mode"): mode 说明见 translate_compat 里的转换规则
#   None: 不能直接映射，需给出说明（notes 里有中文提示）
# ---------------------------------------------------------------------------

COMPAT_ALIASES: Dict[str, Dict[str, Any]] = {
    "lmstudio": {
        "contextLength": "--ctx-size",
        "gpuOffload": ("--gpu-layers", "lmstudio_gpu_offload"),
        "flashAttention": ("--flash-attn", "bool_on_off"),
        "kCacheQuantizationType": "--cache-type-k",
        "vCacheQuantizationType": "--cache-type-v",
        "evalBatchSize": "--batch-size",
        "batchSize": "--batch-size",
        "ubatchSize": "--ubatch-size",
        "numExperts": None,
        "ropeFrequencyBase": "--rope-freq-base",
        "ropeFrequencyScale": "--rope-freq-scale",
        "useMmap": ("--load-mode", "lmstudio_mmap"),
        "useMLock": ("--load-mode", "lmstudio_mlock"),
        "numThreads": "--threads",
        "threadCount": "--threads",
        "kvCacheOffload": ("--kv-offload", "bool_on_off"),
        "seed": "--seed",
        "temperature": "--temp",
        "topK": "--top-k",
        "topP": "--top-p",
        "minP": "--min-p",
        "repeatPenalty": "--repeat-penalty",
        "maxTokens": "--predict",
        "nParallel": "--parallel",
        "port": "--port",
        "host": "--host",
    },
    "ollama": {
        "num_ctx": "--ctx-size",
        "num_gpu": "--gpu-layers",
        "num_thread": "--threads",
        "num_batch": "--batch-size",
        "num_ubatch": "--ubatch-size",
        "num_predict": "--predict",
        "num_keep": "--keep",
        "repeat_penalty": "--repeat-penalty",
        "repeat_last_n": "--repeat-last-n",
        "presence_penalty": "--presence-penalty",
        "frequency_penalty": "--frequency-penalty",
        "temperature": "--temp",
        "top_k": "--top-k",
        "top_p": "--top-p",
        "min_p": "--min-p",
        "typical_p": "--typical",
        "tfs_z": None,
        "seed": "--seed",
        "mirostat": "--mirostat",
        "mirostat_tau": "--mirostat-ent",
        "mirostat_eta": "--mirostat-lr",
        "rope_frequency_base": "--rope-freq-base",
        "rope_frequency_scale": "--rope-freq-scale",
        "numa": "--numa",
        "use_mmap": ("--load-mode", "lmstudio_mmap"),
        "use_mlock": ("--load-mode", "lmstudio_mlock"),
        "main_gpu": "--main-gpu",
        "tensor_split": "--tensor-split",
        "lora": "--lora",
        "stop": None,
        "penalize_newline": None,
        "low_vram": None,
    },
    "llama_cpp_python": {
        "n_ctx": "--ctx-size",
        "n_batch": "--batch-size",
        "n_ubatch": "--ubatch-size",
        "n_threads": "--threads",
        "n_threads_batch": "--threads-batch",
        "n_gpu_layers": "--gpu-layers",
        "flash_attn": ("--flash-attn", "bool_on_off"),
        "type_k": "--cache-type-k",
        "type_v": "--cache-type-v",
        "use_mmap": ("--load-mode", "lmstudio_mmap"),
        "use_mlock": ("--load-mode", "lmstudio_mlock"),
        "embedding": "--embedding",
        "chat_format": "--chat-template",
        "verbose": ("--verbosity", "python_verbose"),
        "n_predict": "--predict",
        "seed": "--seed",
        "n_keep": "--keep",
        "cache": None,
        "logits_all": None,
        "chat_handler": None,
        "main_gpu": "--main-gpu",
        "tensor_split": "--tensor-split",
        "split_mode": "--split-mode",
        "rope_freq_base": "--rope-freq-base",
        "rope_freq_scale": "--rope-freq-scale",
        "offload_kqv": ("--kv-offload", "bool_on_off"),
        "op_offload": ("--op-offload", "bool_on_off"),
    },
    "vllm": {
        "max_model_len": "--ctx-size",
        "max_num_seqs": "--parallel",
        "served_model_name": "--alias",
        "max_num_batched_tokens": "--batch-size",
        "enable_prefix_caching": ("--cache-prompt", "bool_on_off"),
        "gpu_memory_utilization": None,
        "tensor_parallel_size": None,
        "dtype": None,
        "quantization": None,
        "trust_remote_code": None,
        "enforce_eager": None,
    },
}

COMPAT_NOTES: Dict[str, str] = {
    "numExperts": "llama.cpp 从 GGUF 元数据自动读取专家数量，无需该参数",
    "tfs_z": "llama.cpp 采样管线没有 tfs_z，可用 --samplers 或 --typical/--top-nsigma 替代",
    "stop": "停止词是请求级参数（OpenAI body 的 stop），不是启动参数",
    "penalize_newline": "llama.cpp 没有逐 token 换行惩罚，可在语法/提示词层面处理",
    "low_vram": "低显存场景请改用 --gpu-layers auto / --fit on / --cache-type-k q8_0",
    "cache": "llama-cpp-python 的 cache 缓存开关对应 --cache-prompt",
    "logits_all": "llama-server 不提供 logits_all；采样在服务端完成，请用 logprobs",
    "chat_handler": "llama-cpp-python 的 chat_handler 属于进程内回调，命令行无对应项；视觉请配 --mmproj",
    "gpu_memory_utilization": "vLLM 的显存占比改为 --fit on + --fit-target 预留 MiB",
    "tensor_parallel_size": "llama.cpp 用 --split-mode tensor + --tensor-split 表达多卡切分",
    "dtype": "llama.cpp 精度由 GGUF 权重决定，KV 精度用 --cache-type-k/v",
    "quantization": "llama.cpp 直接加载已量化 GGUF，无运行时量化开关",
    "trust_remote_code": "llama.cpp 不执行模型仓库代码，无此参数",
    "enforce_eager": "llama.cpp 无 CUDA Graph 延迟开关，无此参数",
}

__all__ = [
    "HELP_BASELINE",
    "CATEGORY_ORDER",
    "CATEGORY_LABELS",
    "LlamaOption",
    "CATALOG",
    "NAME_INDEX",
    "ENV_INDEX",
    "COMPAT_ALIASES",
    "COMPAT_NOTES",
    "resolve_option_name",
    "get_option",
    "all_options",
    "options_by_category",
    "catalog_public",
]
