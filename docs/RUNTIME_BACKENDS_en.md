# Inference runtime backends (CPU / CUDA / Vulkan / vLLM)

Z-AgentHub no longer binds its background model to a single engine. The `runtime` config section lets the same Hub, the same Agent route and the same Web console switch between **CPU llama.cpp**, **CUDA llama.cpp**, **Vulkan llama.cpp**, **vLLM (OpenAI-compatible server)** or **Auto** (first usable in `cuda -> vulkan -> vllm -> cpu` order). Windows and Linux installers each ship three bundled llama.cpp runtime variants (CPU / Vulkan / CUDA) so the matching backend is found right after install. Saving a selection rewrites `z_agenthub.json`, repoints `agent.backend_url` / `agent.model` / `agent.api_key` to the chosen backend (when `runtime.apply_agent` is true) and reloads the Hub in place.

See also: [llama.cpp runtime guide](LLAMA_CPP_RUNTIME_en.md) (282-option catalog, 11 presets, compat translation), [Install guide](INSTALL_GUIDE.md) (Windows / Linux installers), [RAG guide](RAG_GUIDE_en.md).

---

## 1. Backends

| id | Engine | Preset / launch | Best for |
| --- | --- | --- | --- |
| `auto` | Auto | First of `cuda -> vulkan -> vllm -> cpu` | Default when unsure |
| `cpu` | llama.cpp CPU build | `cpu-only` preset | Laptops, office PCs without dGPU, CPU servers |
| `cuda` | llama.cpp CUDA build | `balanced` preset | Single / multi NVIDIA GPU, low deps |
| `vulkan` | llama.cpp Vulkan build | `balanced` preset | AMD / Intel / NVIDIA and iGPUs |
| `vllm` | vLLM | `vllm serve <model>` (or Python module, see 2.2) | Multi-GPU parallelism, high concurrency |

> Apple Silicon (Metal) remains part of the llama.cpp family: set the executable via `runtime.cpu_binary` (or `llama.binary`) and pick the CPU backend. Vulkan is now a first-class backend selectable via `runtime.vulkan_binary`.

### Binary discovery

CPU / CUDA / Vulkan search order for `llama-server`: `runtime.cpu_binary` / `runtime.cuda_binary` / `runtime.vulkan_binary` → env `Z_AGENTHUB_CPU_LLAMA_BINARY` / `Z_AGENTHUB_CUDA_LLAMA_BINARY` / `Z_AGENTHUB_VULKAN_LLAMA_BINARY` → bundled `runtime/llama/<cpu|cuda|vulkan>/llama-server[.exe]` → `llama.binary` / `llama.binary_candidates` → `Z_AGENTHUB_LLAMA_BINARY`, `PATH` → well-known locations (e.g. LM Studio runtimes). Paths containing `cuda` / `nvidia` count as CUDA builds, `vulkan` as Vulkan builds; paths without accelerator tokens count as CPU builds; `llama-server --list-devices` output is used as a fallback signal. On Linux, the binary directory is also prepended to `LD_LIBRARY_PATH` for probing and launching, so bundled CUDA / Vulkan `.so` files need no system install.

vLLM search order: `runtime.vllm.binary` → `runtime.vllm.python` → `Z_AGENTHUB_VLLM_PYTHON` → `vllm` on `PATH` → `sys.executable` → `python3` / `python` on `PATH`. Probe runs `vllm --version` or `python -c "import vllm; print(vllm.__version__)"` and is cached for 60 seconds.

---

## 2. Configuration

Defaults live in the `runtime` section of [`z_agenthub.example.json`](../z_agenthub.example.json).

### `runtime`

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `backend` | string | `auto` | `auto`, `cpu`, `cuda`, `vulkan`, `vllm` |
| `cpu_binary` | string | `""` | CPU `llama-server` path (empty = auto-detect) |
| `cuda_binary` | string | `""` | CUDA `llama-server` path (empty = auto-detect) |
| `vulkan_binary` | string | `""` | Vulkan `llama-server` path (empty = auto-detect) |
| `apply_agent` | bool | `true` | Repoint `agent` routing on selection |

- Aliases: `gpu` -> `cuda`, `vk` / `vulkan-llama` -> `vulkan`, `llama.cpp` / `llama_cpp` -> `cpu`, unknown values fall back to `auto`.
- With `apply_agent=true` and a non-`auto` choice, saving sets `agent.provider=local` and points `backend_url`, `model` and `api_key` at the selected backend.

### `runtime.vllm`

**Common fields**

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `enabled` | bool | `false` | Set automatically when vLLM is selected |
| `python` | string | `""` | Python interpreter with vLLM installed |
| `binary` | string | `""` | `vllm` executable (preferred over `python`) |
| `model` | string | `""` | HF model id or local path (required to start) |
| `host` / `port` | string / int | `127.0.0.1` / `19210` | Bind address / port |
| `api_key` | string | `""` | Optional vLLM server key |
| `served_model_name` | string | `""` | Exposed model name (default: last path segment) |
| `dtype` | string | `auto` | Weight dtype: `auto` / `float16` and so on |
| `tensor_parallel_size` | int | `1` | Tensor parallel GPUs |
| `pipeline_parallel_size` | int | `1` | Pipeline parallel stages |
| `gpu_memory_utilization` | float | `0.9` | GPU memory fraction (0–1) |
| `max_model_len` | int | `0` | Max context length (0 = vLLM default) |
| `max_num_seqs` | int | `0` | Max concurrent sequences (0 = default) |

**Advanced fields**

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `trust_remote_code` | bool | `false` | Allow custom model repo code |
| `enforce_eager` | bool | `false` | Disable CUDA graphs (debug / save VRAM) |
| `quantization` | string | `""` | Quantization mode (e.g. `awq`, `gptq`) |
| `download_dir` | string | `""` | Model download cache dir |
| `extra_args` | string[] | `[]` | Extra raw args forwarded to vLLM |
| `env` | object | `{}` | Child process env (secrets masked in output) |
| `log_dir` | string | `.z_agenthub/vllm` | Log / state dir |
| `startup_timeout_s` | int | `900` | Max wait for `/health` |
| `stop_timeout_s` | int | `40` | Graceful stop wait |
| `auto_restart` | bool | `false` | Reserved |

- `env` may carry `HF_TOKEN`, `CUDA_VISIBLE_DEVICES`, etc.; `log_dir` holds `vllm-server.log` and `state.json`.

### Interaction with `llama`

- `cpu`: sets `llama.profile=cpu-only`, `llama.enabled=true`, binary from `runtime.cpu_binary` or detected CPU build.
- `cuda`: sets `llama.profile=balanced` (if empty or `cpu-only`), `llama.enabled=true`, binary from `runtime.cuda_binary` or detected CUDA build.
- `vulkan`: same profile rules as CUDA, binary from `runtime.vulkan_binary` or the bundled / detected Vulkan build.
- User-defined presets (`llama.profiles`) are never overwritten.
- `auto` leaves `llama.profile` alone and prefers CUDA -> Vulkan -> CPU; `/api/llama/*` managers also follow `runtime.backend`.

---

## 3. Web console: Runtime view

Sidebar **运行 → 推理运行时** (`#view=runtime&theme=light|dark`):

1. Summary stats: selected backend, effective backend (resolved for `auto`), run phase, chat model.
2. Five radio cards (`AUTO` / `CPU` / `CUDA` / `VULKAN` / `VLLM`) with availability badges and real probe details; clicking selects (not persisted yet).
3. vLLM parameter form appears when `VLLM` is selected (model, port, TP, GPU memory fraction, max context length).
4. **保存并应用** (`POST /api/runtime/select`): writes config, reloads Hub in place, repoints `agent`.
5. **启动 / 停止 / 重启** (`POST /api/runtime/start|stop|restart`) with the same process supervision as llama.cpp (state file, log tail, `/health` probing).
6. Live status grid + backend log panel.

Permissions: `viewer` for reads; `operator`+ for saving and lifecycle actions (read-only roles see disabled buttons with an explanatory note).

---

## 4. HTTP API (`/api/runtime/*`)

| Method & path | Role | Purpose |
| --- | --- | --- |
| `GET /api/runtime/backends?probe=1` | viewer | Probe backends, effective one, hardware, routing |
| `GET /api/runtime/status?probe=1` | viewer | Plus llama / vLLM service state, PID, health |
| `GET /api/runtime/logs?lines=160` | viewer | Log tail of the active backend |
| `GET /api/runtime/config` | viewer | Redacted `runtime` config |
| `POST /api/runtime/select` | operator | `backend` + optional `vllm`; saves and reloads |
| `POST /api/runtime/start` | operator | Start backend; optional `model` + timeouts |
| `POST /api/runtime/stop` | operator | Stop active runtime (llama.cpp and vLLM) |
| `POST /api/runtime/restart` | operator | Stop then start |

- `select.backend` accepts `cpu` / `cuda` / `vulkan` / `vllm` / `auto`; `start.timeout` defaults to 900 seconds.

Errors: `400` invalid input, `409` backend unavailable / missing model, `404` unknown sub-path. `/api/llama/*` is unchanged.

---

## 5. CLI

```bash
python src/hub_runtime_backends.py --config z_agenthub.json backends
python src/hub_runtime_backends.py --config z_agenthub.json select cpu
python src/hub_runtime_backends.py --config z_agenthub.json select vulkan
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

- **Windows**: `installer/build_installer.ps1 -Variant cpu|vulkan|cuda` (or `-AllVariants`, Inno Setup 6/7) → `dist/Z-AgentHub-Setup-1.1.3-win-<variant>.exe`. Each package bundles the matching `runtime/llama/<variant>/` (llama-server + DLLs; CUDA uses the 12.4 build + CUDA runtime DLLs), pinned by `-LlamaTag` (default `b13723`) and cached under `installer/cache/llama/<tag>/`.
- **Linux**: `installer/build_linux.sh --variant cpu|vulkan|cuda` (or `--all-variants`) → self-extracting `dist/Z-AgentHub-Setup-1.1.3-linux-<variant>.run` with bundled `runtime/llama/<variant>/` (llama-server + `.so`; CUDA uses the 12.8 build + CUDA runtime libs). The CUDA variant fetches a self-contained glibc 2.39 loader and libstdc++ via `installer/linux/fetch_glibc_compat.sh` and exposes a `llama-server` wrapper, so hosts with older glibc (e.g. Ubuntu 22.04) run it without touching system libraries. Run `z-agenthub-configure` after install or use the console Runtime view.

See [INSTALL_GUIDE.md](INSTALL_GUIDE.md) for details.

---

## 7. Troubleshooting

- **CUDA card: unavailable · `no_gpu`**: a CUDA build exists but no NVIDIA GPU/driver was detected; check the driver and `nvidia-smi`, or use CPU.
- **CUDA card: unavailable · `missing`**: no CUDA `llama-server`; install the CUDA variant package or set `--cuda-binary` / `runtime.cuda_binary`.
- **Vulkan card: unavailable · `missing`**: no Vulkan `llama-server`; install the Vulkan variant package or set `--vulkan-binary` / `runtime.vulkan_binary`.
- **Vulkan card: unavailable · `no_gpu`**: Vulkan build is ready but no Vulkan device was detected; update the GPU driver or use the CPU variant.
- **vLLM card: needs_model (“待配置模型”)**: vLLM is installed but `runtime.vllm.model` is empty; fill the vLLM form or config.
- **vLLM card: unavailable · `missing`**: the current Python lacks vLLM; run `pip install vllm` or point `runtime.vllm.python` at an interpreter that has it.
- **Start fails waiting for `/health`**: check the log panel; common causes are an unfinished model download, insufficient VRAM (lower `gpu_memory_utilization` or `max_model_len`) or a busy port.
- **Chat still uses the old URL**: ensure `runtime.apply_agent=true`, then click “重新探测” to verify `agent.backend_url`.
- **Selection not applied**: the config file may be read-only or another Hub holds it; saving writes the file and reloads in place.

> Privacy note: the `backends` / `hardware` JSON includes a local hardware summary; console cards only show GPU count, never model names.