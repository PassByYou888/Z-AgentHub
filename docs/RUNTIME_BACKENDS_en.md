# Inference runtime backends (CPU / CUDA / vLLM)

Z-AgentHub no longer binds its background model to a single engine. The `runtime` config section lets the same Hub, the same Agent route and the same Web console switch between **CPU llama.cpp**, **CUDA llama.cpp**, **vLLM (OpenAI-compatible server)** or **Auto** (first usable in `cuda -> vllm -> cpu` order). Saving a selection rewrites `z_agenthub.json`, repoints `agent.backend_url` / `agent.model` / `agent.api_key` to the chosen backend (when `runtime.apply_agent` is true) and reloads the Hub in place.

See also: [llama.cpp runtime guide](LLAMA_CPP_RUNTIME_en.md) (282-option catalog, 11 presets, compat translation), [Install guide](INSTALL_GUIDE.md) (Windows / Linux installers), [RAG guide](RAG_GUIDE_en.md).

---

## 1. Backends

| id | Engine | Preset / launch | Best for |
| --- | --- | --- | --- |
| `auto` | Auto | First available in `cuda -> vllm -> cpu` | Default when unsure |
| `cpu` | llama.cpp (CPU build) | `cpu-only` preset, `llama-server` | Laptops, office PCs without a dGPU, CPU-only servers |
| `cuda` | llama.cpp (CUDA build) | `balanced` preset, `llama-server` | Single / multi NVIDIA GPU, minimal dependencies |
| `vllm` | vLLM | `vllm serve <model>` or `python -m vllm.entrypoints.openai.api_server --model <model>` | Tensor / pipeline parallelism, high concurrency, continuous batching |

> Apple Silicon (Metal) and Vulkan llama.cpp builds are part of the llama.cpp family: set the executable via `runtime.cpu_binary` (or `llama.binary`) and pick the CPU backend in the console; the full llama.cpp option catalog still applies.

### Binary discovery

CPU / CUDA search order for `llama-server`: `runtime.cpu_binary` / `runtime.cuda_binary` → `Z_AGENTHUB_CPU_LLAMA_BINARY` / `Z_AGENTHUB_CUDA_LLAMA_BINARY` → `llama.binary` / `llama.binary_candidates` → `Z_AGENTHUB_LLAMA_BINARY`, `PATH` → well-known locations (e.g. LM Studio bundled llama.cpp runtimes with CPU / CUDA / Vulkan builds). Paths containing `cuda` / `nvidia` count as CUDA builds; paths without accelerator tokens count as CPU builds; `llama-server --list-devices` CUDA output is used as a fallback signal.

vLLM search order: `runtime.vllm.binary` → `runtime.vllm.python` → `Z_AGENTHUB_VLLM_PYTHON` → `vllm` on `PATH` → `sys.executable` → `python3` / `python` on `PATH`. Probe runs `vllm --version` or `python -c "import vllm; print(vllm.__version__)"` and is cached for 60 seconds.

---

## 2. Configuration

Defaults live in the `runtime` section of [`z_agenthub.example.json`](../z_agenthub.example.json).

### `runtime`

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `backend` | string | `auto` | `auto` / `cpu` / `cuda` / `vllm` (aliases `gpu`→`cuda`, `llama.cpp`→`cpu`) |
| `cpu_binary` | string | `""` | CPU `llama-server` path (empty = auto-detect) |
| `cuda_binary` | string | `""` | CUDA `llama-server` path (empty = auto-detect) |
| `apply_agent` | bool | `true` | Repoint `agent.provider` / `backend_url` / `model` / `api_key` on selection |

### `runtime.vllm`

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `enabled` | bool | `false` | Set automatically when vLLM is selected |
| `python` | string | `""` | Python interpreter with vLLM installed |
| `binary` | string | `""` | `vllm` executable (takes precedence over `python`) |
| `model` | string | `""` | Hugging Face model id or local path (required to start) |
| `host` / `port` | string / int | `127.0.0.1` / `19210` | Bind address / port |
| `api_key` | string | `""` | Optional vLLM server key |
| `served_model_name` | string | `""` | Exposed model name (defaults to last path segment) |
| `dtype` | string | `auto` | `auto` / `float16` / `bfloat16` / `float32` ... |
| `tensor_parallel_size` | int | `1` | Tensor parallel GPUs |
| `pipeline_parallel_size` | int | `1` | Pipeline parallel stages |
| `gpu_memory_utilization` | float | `0.9` | GPU memory fraction (0–1) |
| `max_model_len` | int | `0` | Max context length (0 = vLLM default) |
| `max_num_seqs` | int | `0` | Max concurrent sequences (0 = default) |
| `trust_remote_code` | bool | `false` | Allow custom model repo code |
| `enforce_eager` | bool | `false` | Disable CUDA graphs (troubleshooting / save VRAM) |
| `quantization` | string | `""` | Quantization mode (e.g. `awq`, `gptq`) |
| `download_dir` | string | `""` | Model download cache dir |
| `extra_args` | string[] | `[]` | Extra raw args forwarded to vLLM |
| `env` | object | `{}` | Child process env (`HF_TOKEN`, `CUDA_VISIBLE_DEVICES`; secrets are masked in public output) |
| `log_dir` | string | `.z_agenthub/vllm` | Log / state dir (`vllm-server.log`, `state.json`) |
| `startup_timeout_s` | int | `900` | Max wait for `/health` |
| `stop_timeout_s` | int | `40` | Graceful stop wait |
| `auto_restart` | bool | `false` | Reserved |

### Interaction with `llama`

- `cpu`: sets `llama.profile=cpu-only`, `llama.enabled=true`, binary from `runtime.cpu_binary` or detected CPU build.
- `cuda`: sets `llama.profile=balanced` (if empty or `cpu-only`), `llama.enabled=true`, binary from `runtime.cuda_binary` or detected CUDA build.
- User-defined presets (`llama.profiles`) are never overwritten.
- `auto` leaves `llama.profile` alone and prefers a CUDA build when present; `/api/llama/*` managers also follow `runtime.backend`.

---

## 3. Web console: Runtime view

Sidebar **运行 → 推理运行时** (`#view=runtime&theme=light|dark`):

1. Summary stats: selected backend, effective backend (resolved for `auto`), run phase, chat model.
2. Four radio cards (`AUTO` / `CPU` / `CUDA` / `VLLM`) with availability badges and real probe details; clicking selects (not persisted yet).
3. vLLM parameter form appears when `VLLM` is selected (model, port, TP, GPU memory fraction, max context length).
4. **保存并应用** (`POST /api/runtime/select`): writes config, reloads Hub in place, repoints `agent`.
5. **启动 / 停止 / 重启** (`POST /api/runtime/start|stop|restart`) with the same process supervision as llama.cpp (state file, log tail, `/health` probing).
6. Live status grid + backend log panel.

Permissions: `viewer` for reads; `operator`+ for saving and lifecycle actions (read-only roles see disabled buttons with an explanatory note).

---

## 4. HTTP API (`/api/runtime/*`)

| Method & path | Role | Purpose |
| --- | --- | --- |
| `GET /api/runtime/backends?probe=1` | viewer | Probe all backends, effective backend, hardware summary, agent routing |
| `GET /api/runtime/status?probe=1` | viewer | `backends` plus `services.llama` / `services.vllm` runtime state, PID, health |
| `GET /api/runtime/logs?lines=160` | viewer | Log tail of the active backend |
| `GET /api/runtime/config` | viewer | Redacted `runtime` config |
| `POST /api/runtime/select` | operator | Body `{"backend":"cpu|cuda|vllm|auto","vllm":{...}}`; persists and reloads |
| `POST /api/runtime/start` | operator | Optional `{"model","wait","timeout"}` |
| `POST /api/runtime/stop` | operator | Stop active runtime (both llama.cpp and vLLM services) |
| `POST /api/runtime/restart` | operator | Stop then start |

Errors: `400` invalid input, `409` backend unavailable / missing model, `404` unknown sub-path. `/api/llama/*` is unchanged.

---

## 5. CLI

```bash
python src/hub_runtime_backends.py --config z_agenthub.json backends
python src/hub_runtime_backends.py --config z_agenthub.json select cpu
python src/hub_runtime_backends.py --config z_agenthub.json select vllm \
  --vllm-model Qwen/Qwen2.5-7B-Instruct --vllm-python /opt/vllm/bin/python --vllm-port 19210
python src/hub_runtime_backends.py --config z_agenthub.json status | start | stop | restart | logs

python src/hub_setup.py backends --config z_agenthub.json [--json]
python src/hub_setup.py configure --config z_agenthub.json --runtime-backend vllm \
  --vllm-model Qwen/Qwen2.5-7B-Instruct --vllm-served-model-name qwen-chat \
  --vllm-python /opt/vllm/bin/python --vllm-port 19210 \
  --vllm-tensor-parallel-size 2 --vllm-gpu-memory-utilization 0.9 --vllm-max-model-len 8192
```

`hub_setup.py configure --interactive` includes a runtime backend step with live availability output; `hub_setup.py doctor` adds a `runtime_backend` check (warn-only when missing).

---

## 6. Installers

- **Windows**: `installer/build_installer.ps1` (Inno Setup 7) → `dist/Z-AgentHub-Setup-1.1.2.exe`. The “模型与系统配置” shortcut runs the interactive wizard including the runtime backend step; “系统诊断” reports the runtime backend state.
- **Linux**: `installer/build_linux.sh` → self-extracting `dist/Z-AgentHub-Setup-1.1.2-linux.run` (bash header + tar.gz with `install.sh`, launcher, `.desktop` icon, systemd user unit). Run `z-agenthub-configure` after install or use the console Runtime view.

See [INSTALL_GUIDE.md](INSTALL_GUIDE.md) for details.

---

## 7. Troubleshooting

| Symptom | Fix |
| --- | --- |
| CUDA card: unavailable · `no_gpu` | A CUDA build exists but no NVIDIA GPU/driver was detected; check the driver / `nvidia-smi` or use CPU |
| CUDA card: unavailable · `missing` | No CUDA `llama-server`; set `runtime.cuda_binary` |
| vLLM card: “待配置模型” (needs_model) | vLLM is installed but `runtime.vllm.model` is empty; fill the vLLM form or config |
| vLLM card: unavailable · `missing` | Install vLLM (`pip install vllm`) or point `runtime.vllm.python` at an interpreter that has it |
| Start fails waiting for `/health` | Check the log panel: model still downloading, insufficient VRAM (lower `gpu_memory_utilization` / `max_model_len`) or port in use |
| Chat still uses the old URL | Ensure `runtime.apply_agent=true`; click “重新探测” to verify `agent.backend_url` |
| Selection not applied | Config file read-only or another Hub holds the old config; saving writes the file and reloads in place |

> Privacy note: the `backends` / `hardware` JSON includes a local hardware summary; console cards only show GPU count, never model names.