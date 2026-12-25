# llama.cpp 运行时托管与参数体系

本文说明 Z-AgentHub 对 llama.cpp（`llama-server`）的托管方式、参数翻译体系、兼容层与接口。对应源码为 `src/llama_options.py`、`src/hub_llama.py`、`src/llama_request_params.py`、`src/llama_cli.py`，单元测试为 `tests/test_hub_llama.py`。

## 1. 定位与设计目标

- **完整参数目录**：以 llama.cpp 2.90 版 `llama-server --help` 为基线，把 282 个选项（360 个长选项/短别名、174 个环境变量）整理为可查询、可校验的结构化目录：规范名、别名、否定开关、类型、枚举取值、默认值、分类、中英文摘要、环境变量，以及 `deprecated`、`removed`、`sensitive`、`repeatable` 标记。
- **规划先于启动**：任何一次启动都先做 `build_plan`：按优先级合并预设档位、模型条目、托管配置与临时覆盖，做类型校验、互斥校验、风险提示和显存/内存估算，输出脱敏后的可执行命令行与告警，再交给进程管理器。
- **兼容其它生态**：把 LM Studio、Ollama、llama-cpp-python、vLLM 的参数名翻译为 llama.cpp 规范选项；对无法一一对应的字段给出中文说明而不是静默丢弃。
- **请求侧兼容**：对 OpenAI 协议之外的采样、思考、缓存、结构化输出字段建立白名单与改写规则，贯穿 Hub、Relay、LocalAgent 客户端与 GPU 视觉桥接。
- **进程可运营**：状态持久化、健康检查、托管 API Key、并发保护、可选自动重启、失败日志尾部回传。

## 2. 模块组成

- `src/llama_options.py` — 参数目录与索引。
  - `RAW_OPTIONS` / `CATALOG`（282 项）/ `NAME_INDEX`（474 项）/ `ENV_INDEX`（174 项）。
  - `LlamaOption` 数据类：`name`、`aliases`、`negations`、`kind`、`choices`、`env`、`default`、`category`、`summary`、`summary_en`、`deprecated`、`removed`、`sensitive`、`repeatable`。
  - `resolve_option_name(text)`：接受 `ctx_size`、`--ctx-size`、`-c`、`n_gpu_layers`、`--no-mmap` 等写法，返回 `(LlamaOption, negated)` 或 `None`。
  - `get_option(text)`、`catalog_public(category=None)`、`CATEGORY_ORDER`、`CATEGORY_LABELS`。
  - `COMPAT_ALIASES`：四种生态的参数名映射表；`COMPAT_NOTES`：映射说明。
  - 类型分布：flag 73、int 73、str 58、float 29、enum 27、csv 9、list 9、json 4。采样类参数（`--temp`、`--top-p`、`--min-p`、`--repeat-penalty`、`--presence-penalty` 等 28 项）均为 float。
- `src/hub_llama.py` — 配置、探测、规划、估算、进程管理与 API 分发。
  - `LlamaRuntimeConfig`：读取配置段 `llama`，支持环境变量覆盖。
  - `resolve_binary` / `probe_binary`：查找 `llama-server`，自动把同目录 `backends/vendor/*` 加入子进程 PATH（若存在）；执行 `--version`、`--help`、`--list-devices`，提取真实支持的选项名用于“当前二进制不支持”提示。
  - `read_gguf_metadata`：仅用标准库解析 GGUF 头部与元数据（架构、层数、头数、KV 头数、头维度、训练上下文、专家数、量化类型、是否含视觉张量、是否含聊天模板），得到 `GgufModelInfo`。
  - `scan_models` / `resolve_model_target`：扫描模型目录；按路径、目录或名称片段解析模型；识别分片（`-00001-of-0000N`）并自动配对同目录 `mmproj-*.gguf`。
  - `probe_hardware`：探测 GPU（`nvidia-smi`）、内存与 CPU 核数。
  - `translate_compat` / `detect_ecosystem`：生态参数翻译。
  - `estimate_memory`：按层数×KV 头数×头维度×上下文估算 KV 缓存，叠加权重、计算缓冲与 mmproj，区分 GPU 卸载与纯 CPU 模式并给出建议。
  - `build_plan` / `build_argv` / `redact_argv` / `render_command` / `_validate_plan`。
  - `LlamaServerManager`：`start`、`stop`、`restart`、`status`、`devices`、`models`、`inspect`、`plan`、`logs`；状态文件 `<log_dir>/state.json`，日志 `<log_dir>/llama-server.log`。
  - `manager_from_hub_config`、`handle_llama_api`。
- `src/llama_request_params.py` — 请求侧兼容层。
  - `REQUEST_EXTRA_FIELDS` 白名单、`RESERVED_FIELDS`、`REQUEST_COMPAT_TABLE`。
  - `apply_request_compat(payload, extra)`、`strip_internal_fields(payload)`、`extract_extra_params(payload)`、`sanitize_extra_params(extra)`、`normalize_reasoning_effort(value)`、`compat_table()`。
- `src/llama_cli.py` — 命令行工具。

## 3. 配置段 `llama`

在 `z_agenthub.json` 中增加 `llama` 段（示例见 `z_agenthub.example.json`）。缺省时不启用，不影响现有功能。

- `enabled` — 是否启用托管与 `/api/llama/*` 路由，默认 `false`。
- `binary` — `llama-server` 可执行文件路径；为空时按 `binary_candidates`、环境变量 `Z_AGENTHUB_LLAMA_BINARY`、PATH、LM Studio 默认后端目录依次查找。
- `binary_candidates` — 候选路径列表。
- `model_dirs` — 模型目录列表（解析模型名时依次查找）。
- `host` / `port` — 监听地址与端口，默认 `127.0.0.1` / `18080`。
- `api_key` — 托管时自动附加 `--api-key`；命令行输出与状态文件均脱敏为 `***`。
- `default_model` — 未指定模型时使用的模型条目名（缺省取 `models` 中第一项）。
- `profile` — 默认预设档位，默认 `balanced`。
- `profiles` — 自定义档位：`{名称: {选项: 值}}`。
- `models` — 模型条目：`{条目名: {model 或 path, mmproj?, shard?, profile?, args?: {选项: 值}}}`；`profile` 与 `args` 仅作用于该条目。
- `extra_args` — 追加在规划结果之后的原始参数（不参与校验）。
- `env` — 启动 `llama-server` 时附加的环境变量。
- `path_env` — 启动时附加到 PATH 的目录（`vendor` 目录会自动探测，一般无需填写）。
- `log_dir` — 状态与日志目录，默认 `.z_agenthub/llama`。
- `startup_timeout_s` / `stop_timeout_s` — 启动就绪等待与停止超时，默认 120 / 8 秒。
- `auto_restart` / `watch_interval_s` — 运行期间进程异常退出时是否自动拉起及巡检间隔（默认关闭，5 秒）。
- 环境变量覆盖：`Z_AGENTHUB_LLAMA_BINARY`、`Z_AGENTHUB_LLAMA_PORT`、`Z_AGENTHUB_LLAMA_MODEL_DIRS`（按系统路径分隔符）、`Z_AGENTHUB_LLAMA_API_KEY`。

### 3.1 智能体请求侧配置

- `agent.params` — 透传给本地模型后端的扩展参数（如 `top_k`、`min_p`、`repeat_penalty`、`seed`、`stop`、`chat_template_kwargs`、`enable_thinking` 等），构造 `AgentConfig` 时写入 `extra_params`。
- `agent.reasoning_effort` — 思考强度（`none/low/medium/high` 等，`off/false/0` 归一为 `none`），会自动与 `agent.params` 合并。

## 4. 预设档位

内置 11 个档位，自定义档位与内置档位同名时以自定义为准：

- `balanced` — 均衡：`--flash-attn auto`、`--fit on`、`--gpu-layers auto`。
- `max-speed` — 速度优先：批处理 4096/1024、开启提示词缓存与 KV 复用、`--parallel 1`。
- `low-vram` — 低显存：预留下限 1 GiB、`--fit on`、`--gpu-layers auto`、4K 上下文、q8_0 KV、`--kv-unified`。
- `cpu-only` — 纯 CPU：`--device none`、`--gpu-layers 0`、`--flash-attn off`、线程数与批线程数按核数自动、关闭 mmproj 卸载。
- `long-context` — 长上下文：大上下文、`--kv-unified`、开启提示词缓存。
- `vision` — 视觉理解：`--mmproj-auto`、`--mmproj-offload`、图片 token 上下限。
- `embedding` — 向量嵌入：`--embedding`、`--pooling`、`--parallel 1`。
- `rerank` — 重排：`--reranking`、`--pooling`、`--parallel 1`。
- `thinking-off` — 关闭思考：通过 `--chat-template-kwargs` 设置 `enable_thinking=false`。
- `router` — 多模型路由：`--models-autoload`、`--parallel` 提升。
- `hardened` — 更保守：批处理调小、并发 1、禁用提示词缓存、低风险默认。

每个预设中的键都会经过 `resolve_option_name` 校验，保证不引用不存在的选项。

## 5. 参数合并优先级与校验

优先级从低到高：

1. 预设档位（`--profile` 参数，其次模型条目 `profile`，其次配置 `profile`，默认 `balanced`）。
2. 模型条目 `args`。
3. 托管配置层：`host`、`port`、`alias`（设为模型 key，未指定时取模型文件名主干）、`api_key`。
4. 模型路径层：`--model`、分片提示、自动发现的 `--mmproj`。
5. 临时覆盖 `overrides`（兼容模式下先翻译再入层）。
6. 配置 `extra_args` 原样追加。

规则：

- 未知选项、已移除选项（如 `--draft`、`--spec-ngram-size-n` 系列旧名）直接抛出 `LlamaConfigError`；已弃用选项（`--mlock`、`--mmap`、`--direct-io`）照常接受并给出改用 `--load-mode` 的提示。
- 类型校验：int 支持 `auto`/`all` 等关键字的选项放行关键字；float 拒绝非数字；enum 只接受枚举值（大小写不敏感）；flag 接受 `true/false/on/off/1/0`；list/csv 接受列表或逗号分隔字符串；json 接受 JSON 字符串或对象。
- 布尔选项取反：`{"mmap": false}`、`--no-mmap` 均归一为否定形式 `--no-mmap`。
- 告警（不阻断）：非回环监听且未设置 API Key、同时开启 `--tools`、同时使用 `--embedding` 与 `--reranking`、同时设置 `--cpu-moe` 与 `--n-cpu-moe`、`--split-mode none` 与 `--tensor-split`、量化 KV 与 `--flash-attn off`、`--grammar` 与 `--json-schema` 同时给出、草稿推测未配 `--spec-draft` 模型、`--device none` 与 `--gpu-layers > 0` 冲突、上下文超过模型训练长度且未设置 RoPE 缩放、`--ubatch-size` 大于 `--batch-size`、`--fit on` 与显式 `--gpu-layers` 同时设置。
- 报错（阻断）：端口超出 1–65535、`--chat-template` 与 `--chat-template-file` 同时设置、模型缺失或找不到、二进制探测确认不支持的选项（可用 `allow_unsupported=True` 跳过）。

## 6. 兼容生态翻译

`translate_compat(ecosystem, params)` 支持 `lmstudio`、`ollama`、`llama_cpp_python`、`vllm` 四种生态；`detect_ecosystem(params)` 可按参数名推断生态。返回 `translated`（规范名到值）、`notes`、`unmapped`（附中文原因）。

- LM Studio：`contextLength` → `--ctx-size`、`flashAttention` → `--flash-attn on|off`、`gpuOffload`（`max/auto/all/full` → `auto`，`off/none` → `0`，数字保留）、`kCacheQuantizationType`/`vCacheQuantizationType` → KV 缓存类型、`evalBatchSize`/`batchSize`/`ubatchSize`、`ropeFrequencyBase`/`ropeFrequencyScale`、`numThreads`、`useMmap`/`useMLock` → 折叠为 `--load-mode`（`none`/`mmap+mlock`/`mlock`）。
- Ollama：`num_ctx`、`num_gpu`、`num_thread`、`num_batch`、`num_ubatch`、`num_predict` → `--predict`、`num_keep`、`repeat_penalty`、`repeat_last_n`、`presence_penalty`、`frequency_penalty`、`temperature` → `--temp`、`top_k`、`top_p` 等 32 项。
- llama-cpp-python：`n_ctx`、`n_batch`、`n_ubatch`、`n_threads`、`n_threads_batch`、`n_gpu_layers`、`flash_attn`、`type_k`/`type_v`、`use_mmap`/`use_mlock`、`embedding`、`chat_format`、`verbose` → `--verbosity 4|5` 等 27 项。
- vLLM：`max_model_len`、`max_num_seqs`、`served_model_name`、`max_num_batched_tokens`、`enable_prefix_caching` 可直接映射；`gpu_memory_utilization`、`tensor_parallel_size`、`dtype`、`quantization`、`trust_remote_code`、`enforce_eager` 列为 `unmapped` 并说明原因（llama.cpp 无一一对应参数）。

翻译结果同时作为 `overrides` 配合 `compat=生态名` 直接进入 `build_plan`。

## 7. 显存与内存估算

`estimate_memory` 依据 GGUF 元数据估算：权重按文件体积（分片累加，可传 `total_weight_bytes`），KV 缓存按 `层数 × KV 头数 × 每 token 字节数 × 上下文`，区分 f16/q8_0/q4_0 等缓存类型；叠加计算缓冲、mmproj 与显存预留（默认 1024 MiB）。输出字段：`model_weight_mib`、`kv_cache_mib`、`compute_buffer_mib`、`mmproj_mib`、`cpu_total_mib`、`cpu_only`、`gpu_required_mib`、`gpu_free_mib`、`fits_full_gpu`、`summary`、`suggestions`、`confidence`。

## 8. HTTP 接口 `/api/llama/*`

路由位于 Hub 服务，`GET` 请求需要 `viewer` 及以上角色；`POST start/stop/restart` 需要 `operator` 及以上角色。管理器实例按运行时缓存；未单独实例化时按配置段 `llama` 即时构造。

- `GET /api/llama/options?category=<分类>` — 参数目录，可按分类过滤。
- `GET /api/llama/compat` — 请求侧兼容表与四种生态的参数映射。
- `GET /api/llama/presets` — 内置档位与自定义档位。
- `GET /api/llama/status` — 运行状态（`phase`：`running/starting/unresponsive/stopped/failed`、`pid`、`base_url`、`served_models`、`health`、`last_error` 等）。
- `GET /api/llama/devices` — 二进制版本、硬件、`--list-devices` 输出。
- `GET /api/llama/models` — 模型目录扫描结果（含 GGUF 摘要与 mmproj 配对）。
- `GET /api/llama/logs?lines=200` — 日志尾部。
- `POST /api/llama/inspect` — 解析指定 GGUF 的元数据。
- `POST /api/llama/plan` — 生成启动规划（不启动），请求体：`model/profile/overrides/compat/host/port`。
- `POST /api/llama/translate` — 翻译其它生态参数，请求体：`ecosystem/params`。
- `POST /api/llama/start` — 启动，请求体：`model/profile/overrides/compat/host/port/wait/timeout`。
- `POST /api/llama/stop` — 停止。
- `POST /api/llama/restart` — 重启，请求体同 `start`。

错误映射：配置/校验错误返回 400（`{"ok": false, "error": "..."}`），运行期错误返回 500，未知子路径返回 404，非 GET/POST 返回 405。

## 9. 命令行工具 `src/llama_cli.py`

```powershell
python src/llama_cli.py --config z_agenthub.json options --category gpu
python src/llama_cli.py --config z_agenthub.json compat
python src/llama_cli.py --config z_agenthub.json presets
python src/llama_cli.py --config z_agenthub.json devices
python src/llama_cli.py --config z_agenthub.json models
python src/llama_cli.py --config z_agenthub.json inspect <model.gguf>
python src/llama_cli.py --config z_agenthub.json translate --ecosystem ollama --set num_ctx=8192 --set num_gpu=99
python src/llama_cli.py --config z_agenthub.json plan --model <模型名> --profile balanced --set ctx_size=4096
python src/llama_cli.py --config z_agenthub.json start --model <模型名> --profile cpu-only
python src/llama_cli.py --config z_agenthub.json status
python src/llama_cli.py --config z_agenthub.json logs --lines 100
python src/llama_cli.py --config z_agenthub.json stop
python src/llama_cli.py --config z_agenthub.json doctor
```

- `--set key=value` 可重复，值按 JSON 解析（`8192` 为整数、`true/false` 为布尔、`on/off` 为字符串，也可直接写 JSON 对象/数组）。
- `--json` 输出原始 JSON；默认输出可读文本，命令中的 `--api-key` 始终显示为 `***`。
- 全局参数 `--binary`、`--model-dir`、`--port` 可临时覆盖配置。

## 10. 进程管理细节

- **启动**：构造命令行并脱敏后写入日志头；`Popen` 以新进程组启动（Windows 下 `CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW`），标准输出与错误重定向到日志文件。
- **就绪判定**：轮询 `GET /health`，HTTP 200 视为就绪；进程提前退出判为失败，超时仍不健康则终止并记录退出码与日志尾部（`last_error`、`log_tail`）。
- **状态文件**：`<log_dir>/state.json` 保存 `pid`、`host/port`、模型、别名、档位、脱敏后的请求参数、脱敏命令行、启动时间、状态与最近的错误；敏感字段（`--api-key` 等）不落盘。
- **重复启动保护**：已有存活实例时直接返回 `already_running: true`，不再拉起第二个进程。
- **停止**：先尝试优雅终止，超时后强制结束；Windows 走 `taskkill`，POSIX 走 `SIGTERM`/`SIGKILL`。
- **自动重启**：`auto_restart=true` 时守护线程按 `watch_interval_s` 巡检，进程退出且记录为 `running` 时按上次请求重新拉起并累加 `restarts`；`stop` 会先停止守护线程。
- **失败信息保留**：启动失败后 `status` 的 `phase` 保持 `failed` 并带 `last_error`，直到下一次成功启动或状态被清理。

## 11. 请求侧 OpenAI 扩展参数兼容

`src/llama_request_params.py` 定义 `REQUEST_EXTRA_FIELDS` 白名单，覆盖：

- 采样：`top_k`、`min_p`、`typical_p`、`top_n_sigma`、`repeat_penalty`、`repetition_penalty`、`repeat_last_n`、`presence_penalty`、`frequency_penalty`、`seed`、`temperature`、`top_p`。
- 停止与偏置：`stop`、`logit_bias`、`logprobs`、`top_logprobs`。
- 长度与缓存：`max_completion_tokens` → `max_tokens`、`max_tokens`、`n_predict`、`n_keep`、`n_discard`、`cache_prompt`、`slot_id`、`id_slot` → `slot_id`。
- 采样策略：`ignore_eos`、`mirostat`、`mirostat_tau`、`mirostat_eta`、`grammar`、`json_schema`。
- 模板与思考：`chat_template_kwargs`、`reasoning_effort`（`none/off/false/0` 归一为 `none`，并自动合并 `chat_template_kwargs.enable_thinking=false`）、`reasoning_budget`、`reasoning_format`、`enable_thinking`、`thinking_budget`（`enable_thinking` 与 `thinking_budget` 合并进 `chat_template_kwargs`）。
- 工具与结构：`parallel_tool_calls`、`tool_choice`、`response_format`。

行为约定：

- `apply_request_compat(payload, extra)` 原地合并白名单字段；`repetition_penalty` 改写为 `repeat_penalty`；`max_completion_tokens` 改写为 `max_tokens`；`id_slot` 改写为 `slot_id`；白名单之外的字段不发给上游，而是记录到 `payload["_ignored_extra"]`（仅用于诊断）。
- `strip_internal_fields(payload)` 移除所有下划线开头的内部字段，得到可发往上游的纯净请求体。
- `extract_extra_params(payload)` 从入站请求体提取白名单字段用于透传；`RESERVED_FIELDS`（`model`、`messages`、`stream`、`tools` 等）不允许被扩展参数覆盖。

接入点：

- `OpenAICompatibleClient._build_payload/chat_completion/stream_chat` 新增 `extra` 参数，合并后经兼容层改写并剥离内部字段。
- `AgentConfig.extra_params` 由 `hub_runtime` 用 `agent.params` 与 `agent.reasoning_effort` 合并生成，`LocalAgent` 在流式对话中透传。
- Relay：`/v1/chat/completions` 的入站请求体经 `extract_extra_params` 提取扩展字段，去掉由上层单独处理的 `temperature/top_p/tool_choice/response_format` 后作为 `extra` 透传到直通流与 Agent 循环；`_strip_client_kwargs` 保留 `extra`。
- GPU 视觉桥接：`GpuBridge.describe_image` 新增 `reasoning_effort` 与 `extra_params` 参数（工具 `gpu_describe_image` 的 schema 同步新增 `reasoning_effort` 与 `params`），请求体经兼容层改写并返回 `ignored_params`；Hub 的 `POST /api/gpu/vision/describe` 同样透传 `reasoning_effort` 与 `params`。

## 12. 验证记录

- **单元测试**：`tests/test_hub_llama.py` 共 45 项，覆盖参数目录与索引、生态翻译、请求兼容层（含 `local_agent` 与 `relay_server` 透传）、合成 GGUF 解析与错误处理、模型解析与分片/mmproj 配对、显存估算、命令行组装与脱敏、合并优先级、互斥与告警、管理器生命周期（mock 进程）、HTTP 接口与 Hub 路由集成、CLI。全量套件 260 项通过。
- **实机验证（CPU 环境，无 GPU 卸载）**：使用 LM Studio 随附的 `llama-server`（1.2.0-dev 系列）与 Qwen 系列 GGUF 模型，`--device none --gpu-layers 0 --ctx-size 2048 --threads 16 --parallel 1`；实测结果：规划命令与估算输出正常、启动到就绪约 5 秒、`GET /health` 返回 200、`GET /v1/models` 返回托管别名、非流式对话（携带 `top_k`、`min_p`、`repeat_penalty`、`reasoning_effort=none` 扩展参数）正常返回并读出用量、流式对话（携带 `top_k`、`seed`）正常分块返回、`status` 显示 `running` 与 `served_models`、`stop` 后状态回到 `stopped` 且端口释放；全程未干扰同时在运行的其它本地推理服务。
- **未覆盖项**：多 GPU 与张量并行、CUDA 卸载实测（验证机显存被其它服务占用，本轮只做纯 CPU 实机验证与 mock 级 GPU 估算测试）、真实自动重启触发、Windows 服务化部署、`--rpc` 远程设备、视觉 mmproj 实机推理（仅验证自动配对与规划层面的 `--mmproj` 注入）。

## 13. 相关文档

- [ARCHITECTURE](ARCHITECTURE.md) — 总体架构。
- [DEPLOYMENT](DEPLOYMENT.md) — 部署、鉴权与运维。
- [GPU_CAPABILITIES](GPU_CAPABILITIES.md) — GPU 绘画与视觉桥接。
- [LINGOFUSE_SERVER](LINGOFUSE_SERVER.md) — LingoFuse 服务端与 OpenAI 兼容中转。