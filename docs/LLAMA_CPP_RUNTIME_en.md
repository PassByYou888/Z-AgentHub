# llama.cpp Runtime Hosting and Parameter System

This document describes how Z-AgentHub hosts llama.cpp (`llama-server`): the parameter catalog, translation and compatibility layers, planning/estimation, process manager, HTTP API and CLI. Related source files: `src/llama_options.py`, `src/hub_llama.py`, `src/llama_request_params.py`, `src/llama_cli.py`; unit tests: `tests/test_hub_llama.py`.

## 1. Goals

- **Complete parameter catalog**: derived from the llama.cpp 2.90 `llama-server --help` output, 282 options (360 long names and short aliases, 174 environment variables) are normalized into structured entries: canonical name, aliases, negative switches, type, enum choices, default, category, Chinese/English summary, environment variable, and `deprecated` / `removed` / `sensitive` / `repeatable` flags.
- **Plan before launch**: every start builds a plan first: merge preset, model entry, hosted config and overrides by priority, validate types and mutual exclusions, emit risk warnings and memory estimates, and produce a redacted command line.
- **Translate other ecosystems**: LM Studio, Ollama, llama-cpp-python and vLLM parameter names are translated into llama.cpp options; fields without a direct equivalent are reported in `unmapped` with a reason.
- **Request-side compatibility**: OpenAI-extension fields (sampling, thinking, cache, structured output) are whitelisted and rewritten consistently across Hub, Relay, LocalAgent and the GPU vision bridge.
- **Operable process**: persisted state, health polling, hosted API key, single-instance guard, optional auto-restart and failure log tail.

## 2. Modules

- `src/llama_options.py` — catalog and indexes: `RAW_OPTIONS`, `CATALOG` (282), `NAME_INDEX` (474), `ENV_INDEX` (174), `LlamaOption`, `resolve_option_name`, `get_option`, `catalog_public`, `CATEGORY_ORDER`, `CATEGORY_LABELS`, `COMPAT_ALIASES`, `COMPAT_NOTES`. Types: flag 73, int 73, str 58, float 29, enum 27, csv 9, list 9, json 4. Sampling options such as `--temp`, `--top-p`, `--min-p`, `--repeat-penalty` are float.
- `src/hub_llama.py` — `LlamaRuntimeConfig`, `resolve_binary`, `probe_binary`, `read_gguf_metadata` (stdlib-only GGUF reader), `GgufModelInfo`, `scan_models`, `resolve_model_target` (shards and mmproj pairing), `probe_hardware`, `translate_compat`, `detect_ecosystem`, `estimate_memory`, `build_plan`, `build_argv`, `redact_argv`, `render_command`, `_validate_plan`, `LlamaServerManager`, `manager_from_hub_config`, `handle_llama_api`.
- `src/llama_request_params.py` — `REQUEST_EXTRA_FIELDS`, `RESERVED_FIELDS`, `REQUEST_COMPAT_TABLE`, `apply_request_compat`, `strip_internal_fields`, `extract_extra_params`, `sanitize_extra_params`, `normalize_reasoning_effort`, `compat_table`.
- `src/llama_cli.py` — command line tool.

## 3. Config Section `llama`

Add a `llama` section to `z_agenthub.json` (see `z_agenthub.example.json`). It is disabled by default.

- `enabled` — enable hosting and `/api/llama/*` routes (default `false`).
- `binary` — path to `llama-server`; when empty, lookup order is `binary_candidates`, `Z_AGENTHUB_LLAMA_BINARY`, PATH, then LM Studio default backend directory.
- `binary_candidates` — candidate paths.
- `model_dirs` — directories scanned when resolving model names.
- `host` / `port` — listen address and port (default `127.0.0.1` / `18080`).
- `api_key` — appended as `--api-key`; masked as `***` in commands and never written to the state file.
- `default_model` — model entry used when none specified.
- `profile` — default preset (default `balanced`).
- `profiles` — custom presets: `{name: {option: value}}`.
- `models` — entries `{name: {model or path, mmproj?, shard?, profile?, args?: {option: value}}}`.
- `extra_args` — raw arguments appended after planning without validation.
- `env` / `path_env` — extra environment variables / PATH entries for the child process (vendor directories are auto-detected).
- `log_dir` — state and log directory (default `.z_agenthub/llama`).
- `startup_timeout_s` / `stop_timeout_s` — readiness wait and stop timeout (default 120 / 8 seconds).
- `auto_restart` / `watch_interval_s` — optional watchdog restart (default off, 5 seconds).
- Environment overrides: `Z_AGENTHUB_LLAMA_BINARY`, `Z_AGENTHUB_LLAMA_PORT`, `Z_AGENTHUB_LLAMA_MODEL_DIRS`, `Z_AGENTHUB_LLAMA_API_KEY`.

Request side: `agent.params` stores extension parameters forwarded to the local backend (`top_k`, `min_p`, `repeat_penalty`, `seed`, `stop`, `chat_template_kwargs`, `enable_thinking`, ...) and `agent.reasoning_effort` sets the thinking level (`off/false/0` normalize to `none`); both are merged into `AgentConfig.extra_params`.

## 4. Presets

Eleven built-in presets (a custom preset with the same name overrides the built-in one):

- `balanced` — `--flash-attn auto`, `--fit on`, `--gpu-layers auto`.
- `max-speed` — batch 4096/1024, prompt cache and KV reuse, `--parallel 1`.
- `low-vram` — reserve 1 GiB, `--fit on`, `--gpu-layers auto`, 4K context, q8_0 KV cache, `--kv-unified`.
- `cpu-only` — `--device none`, `--gpu-layers 0`, `--flash-attn off`, auto thread counts, mmproj offload disabled.
- `long-context` — large context, `--kv-unified`, prompt cache on.
- `vision` — `--mmproj-auto`, `--mmproj-offload`, image token bounds.
- `embedding` — `--embedding`, `--pooling`, `--parallel 1`.
- `rerank` — `--reranking`, `--pooling`, `--parallel 1`.
- `thinking-off` — sets `enable_thinking=false` through `--chat-template-kwargs`.
- `router` — `--models-autoload`, higher `--parallel`.
- `hardened` — conservative batching, concurrency 1, prompt cache disabled, low-risk defaults.

## 5. Merge Priority and Validation

Priority from low to high: preset (`--profile`, then model entry `profile`, then config `profile`) → model entry `args` → hosted config (`host`, `port`, `alias`, `api_key`) → model path layer (`--model`, shard hint, auto `--mmproj`) → `overrides` (translated first when `compat` is set) → `extra_args`.

- Unknown options and removed options (`--draft`, `--spec-ngram-size-n` family) raise `LlamaConfigError`; deprecated options (`--mlock`, `--mmap`, `--direct-io`) are accepted with a note to use `--load-mode`.
- Type checks: int options that accept keywords keep keywords such as `auto` or `all`; float rejects non-numeric values; enum is case-insensitive; flag accepts `true/false/on/off/1/0`; list/csv accept arrays or comma strings; json accepts a JSON string or object.
- Negations: `{"mmap": false}` and `--no-mmap` both normalize to `--no-mmap`.
- Warnings (non-blocking): non-loopback host without API key, `--tools` enabled, `--embedding` with `--reranking`, `--cpu-moe` with `--n-cpu-moe`, `--split-mode none` with `--tensor-split`, quantized KV with `--flash-attn off`, `--grammar` with `--json-schema`, speculative decoding without a draft model, `--device none` with `--gpu-layers > 0`, context beyond training length without RoPE scaling, `--ubatch-size` greater than `--batch-size`, `--fit on` combined with explicit `--gpu-layers`.
- Errors (blocking): invalid port, `--chat-template` with `--chat-template-file`, missing or unresolved model, options reported unsupported by the probed binary (`allow_unsupported=True` bypasses).

## 6. Ecosystem Translation

`translate_compat(ecosystem, params)` supports `lmstudio`, `ollama`, `llama_cpp_python` and `vllm`; `detect_ecosystem(params)` infers the ecosystem from parameter names. The result contains `translated`, `notes` and `unmapped`.

- LM Studio: `contextLength` → `--ctx-size`, `flashAttention` → `--flash-attn on|off`, `gpuOffload` (`max/auto/all/full` → `auto`, `off/none` → `0`), `kCacheQuantizationType`/`vCacheQuantizationType`, `evalBatchSize`/`batchSize`/`ubatchSize`, `ropeFrequencyBase`/`ropeFrequencyScale`, `numThreads`, `useMmap`/`useMLock` folded into `--load-mode` (`none` / `mmap+mlock` / `mlock`).
- Ollama: `num_ctx`, `num_gpu`, `num_thread`, `num_batch`, `num_ubatch`, `num_predict` → `--predict`, `num_keep`, `repeat_penalty`, `repeat_last_n`, `presence_penalty`, `frequency_penalty`, `temperature` → `--temp`, `top_k`, `top_p` and more (32 entries).
- llama-cpp-python: `n_ctx`, `n_batch`, `n_ubatch`, `n_threads`, `n_threads_batch`, `n_gpu_layers`, `flash_attn`, `type_k`/`type_v`, `use_mmap`/`use_mlock`, `embedding`, `chat_format`, `verbose` → `--verbosity 4|5` (27 entries).
- vLLM: `max_model_len`, `max_num_seqs`, `served_model_name`, `max_num_batched_tokens`, `enable_prefix_caching` map directly; `gpu_memory_utilization`, `tensor_parallel_size`, `dtype`, `quantization`, `trust_remote_code`, `enforce_eager` are listed as `unmapped` with reasons.

Translated values can be passed as `overrides` with `compat=<ecosystem>` to `build_plan`.

## 7. Memory Estimation

`estimate_memory` uses GGUF metadata: weights from file size (sum over shards), KV cache as `layers × kv_heads × bytes_per_token × context` for f16/q8_0/q4_0 cache types, plus compute buffer, mmproj and a GPU reserve (default 1024 MiB). Fields: `model_weight_mib`, `kv_cache_mib`, `compute_buffer_mib`, `mmproj_mib`, `cpu_total_mib`, `cpu_only`, `gpu_required_mib`, `gpu_free_mib`, `fits_full_gpu`, `summary`, `suggestions`, `confidence`.

## 8. HTTP API `/api/llama/*`

`GET` endpoints require `viewer` or higher; `POST start/stop/restart` require `operator` or higher.

- `GET /api/llama/options?category=<category>` — option catalog, optionally filtered.
- `GET /api/llama/compat` — request compatibility table and ecosystem mappings.
- `GET /api/llama/presets` — built-in and custom presets.
- `GET /api/llama/status` — runtime status (`phase`: `running/starting/unresponsive/stopped/failed`, `pid`, `base_url`, `served_models`, `health`, `last_error`, ...).
- `GET /api/llama/devices` — binary version, hardware, `--list-devices` output.
- `GET /api/llama/models` — scanned models with GGUF summary and mmproj pairing.
- `GET /api/llama/logs?lines=200` — log tail.
- `POST /api/llama/inspect` — GGUF metadata of a model.
- `POST /api/llama/plan` — build a plan without launching (`model/profile/overrides/compat/host/port`).
- `POST /api/llama/translate` — translate ecosystem parameters (`ecosystem/params`).
- `POST /api/llama/start` — launch (`model/profile/overrides/compat/host/port/wait/timeout`).
- `POST /api/llama/stop` — stop.
- `POST /api/llama/restart` — restart with the same body as `start`.

Errors: 400 for config/validation errors, 500 for runtime errors, 404 for unknown sub-paths, 405 for unsupported methods.

## 9. CLI `src/llama_cli.py`

```powershell
python src/llama_cli.py --config z_agenthub.json options --category gpu
python src/llama_cli.py --config z_agenthub.json compat
python src/llama_cli.py --config z_agenthub.json presets
python src/llama_cli.py --config z_agenthub.json devices
python src/llama_cli.py --config z_agenthub.json models
python src/llama_cli.py --config z_agenthub.json inspect <model.gguf>
python src/llama_cli.py --config z_agenthub.json translate --ecosystem ollama --set num_ctx=8192 --set num_gpu=99
python src/llama_cli.py --config z_agenthub.json plan --model <model> --profile balanced --set ctx_size=4096
python src/llama_cli.py --config z_agenthub.json start --model <model> --profile cpu-only
python src/llama_cli.py --config z_agenthub.json status
python src/llama_cli.py --config z_agenthub.json logs --lines 100
python src/llama_cli.py --config z_agenthub.json stop
python src/llama_cli.py --config z_agenthub.json doctor
```

- `--set key=value` may repeat; values are parsed as JSON when possible.
- `--json` prints raw JSON; `--api-key` is always masked in output.
- `--binary`, `--model-dir`, `--port` override the config for one invocation.

## 10. Process Manager

- Start launches `llama-server` in a new process group (on Windows `CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW`), redirecting stdout/stderr to `<log_dir>/llama-server.log` with a redacted command header.
- Readiness: polls `GET /health`; HTTP 200 means ready. Early exit or timeout records `last_error`, `exit_code` and `log_tail` in state.
- State file `<log_dir>/state.json` stores pid, host/port, model, alias, profile, redacted request, redacted command, start time, status and last error. Sensitive fields never reach disk.
- Single instance: if a live instance exists, `start` returns `already_running: true`.
- Stop: graceful termination then forced kill (`taskkill` on Windows, `SIGTERM`/`SIGKILL` on POSIX).
- Watchdog: with `auto_restart=true`, a daemon thread checks every `watch_interval_s` and restarts an exited process whose recorded status was `running`; `stop` stops the watchdog first.
- Failed state is kept (`phase=failed` with `last_error`) until a successful start or explicit reset.

## 11. Request-Side OpenAI Extensions

`REQUEST_EXTRA_FIELDS` covers sampling (`top_k`, `min_p`, `typical_p`, `top_n_sigma`, `repeat_penalty`, `repetition_penalty`, `repeat_last_n`, `presence_penalty`, `frequency_penalty`, `seed`, `temperature`, `top_p`), stop and bias (`stop`, `logit_bias`, `logprobs`, `top_logprobs`), length and cache (`max_completion_tokens` → `max_tokens`, `max_tokens`, `n_predict`, `n_keep`, `n_discard`, `cache_prompt`, `slot_id`, `id_slot` → `slot_id`), sampling strategy (`ignore_eos`, `mirostat`, `mirostat_tau`, `mirostat_eta`, `grammar`, `json_schema`), template and thinking (`chat_template_kwargs`, `reasoning_effort`, `reasoning_budget`, `reasoning_format`, `enable_thinking`, `thinking_budget`), tools and structure (`parallel_tool_calls`, `tool_choice`, `response_format`).

- `apply_request_compat(payload, extra)` rewrites aliases (`repetition_penalty` → `repeat_penalty`, `max_completion_tokens` → `max_tokens`, `id_slot` → `slot_id`), merges `enable_thinking`/`thinking_budget`/`reasoning_effort=none` into `chat_template_kwargs`, ignores fields outside the whitelist and records them in `_ignored_extra` for diagnostics.
- `strip_internal_fields(payload)` removes underscore-prefixed internal fields before sending upstream.
- `extract_extra_params(payload)` extracts whitelisted fields from inbound requests; `RESERVED_FIELDS` (`model`, `messages`, `stream`, `tools`, ...) cannot be overridden.

Integration points:

- `OpenAICompatibleClient._build_payload/chat_completion/stream_chat` accept `extra`, apply the compatibility layer and strip internal fields.
- `AgentConfig.extra_params` is built by `hub_runtime` from `agent.params` and `agent.reasoning_effort`; `LocalAgent` forwards it in streaming chat.
- Relay `/v1/chat/completions` extracts extension fields via `extract_extra_params`, drops `temperature/top_p/tool_choice/response_format` handled by upper layers, and forwards `extra` through passthrough streaming and the agent loop; `_strip_client_kwargs` keeps `extra`.
- `GpuBridge.describe_image` accepts `reasoning_effort` and `extra_params` (tool schema `gpu_describe_image` adds `reasoning_effort` and `params`), applies the compatibility layer and returns `ignored_params`; Hub `POST /api/gpu/vision/describe` forwards both.

## 12. Verification

- **Unit tests**: `tests/test_hub_llama.py` (45 tests) covers the option catalog and indexes, ecosystem translation, request compatibility (including `local_agent` and `relay_server` forwarding), synthetic GGUF parsing and error paths, model resolution with shards/mmproj pairing, memory estimation, argv assembly and redaction, merge priority, exclusions and warnings, manager lifecycle with a mocked process, HTTP API and Hub route integration, and the CLI. The full test suite passes on the working tree.
- **Live check (CPU environment, no GPU offload)**: using the `llama-server` bundled with LM Studio (1.2.0-dev series) and a Qwen GGUF model with `--device none --gpu-layers 0 --ctx-size 2048 --threads 16 --parallel 1`: plan and estimate output produced; start reached ready in about 5 seconds; `GET /health` returned 200; `GET /v1/models` listed the alias; a non-streaming chat call with `top_k`, `min_p`, `repeat_penalty` and `reasoning_effort=none` returned content and usage; a streaming chat call with `top_k` and `seed` returned chunks; `status` reported `running` with `served_models`; `stop` returned the instance to `stopped` and released the port. Other local inference services running at the same time were not disturbed.
- **Not covered**: multi-GPU and tensor parallel, CUDA offload live run (the verification machine's GPU memory was held by other services, so GPU estimation is covered by mocked tests only), live auto-restart trigger, Windows service deployment, `--rpc` remote devices, and live vision inference (only mmproj auto-pairing and `--mmproj` injection in plans were verified).

## 13. Related Documents

- [ARCHITECTURE](ARCHITECTURE_en.md)
- [DEPLOYMENT](DEPLOYMENT_en.md)
- [GPU_CAPABILITIES](GPU_CAPABILITIES.md)
- [LINGOFUSE_SERVER](LINGOFUSE_SERVER_en.md)