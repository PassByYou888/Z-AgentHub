# 推理运行时后端（CPU / CUDA / Vulkan / vLLM）

Z-AgentHub 的后台模型不再绑定单一引擎：`runtime` 配置段让同一套 Hub、同一个 Agent 路由与同一个 Web 控制台在 **CPU llama.cpp**、**CUDA llama.cpp**、**Vulkan llama.cpp**、**vLLM（OpenAI 兼容服务）** 之间切换，也可以交给 **自动选择**。切换后 `agent.backend_url` / `agent.model` / `agent.api_key` 会同步指向所选后端，保存即生效（Hub 原地重载配置，无需手动重启）。Windows 与 Linux 安装包各提供 CPU / Vulkan / CUDA 三种内置 llama.cpp 运行时变体，装完即可探测到对应后端。

相关文档：[llama.cpp 运行时指南](LLAMA_CPP_RUNTIME.md)（282 个参数目录、11 个预设、兼容翻译）、[安装指南](INSTALL_GUIDE.md)（Windows / Linux 安装程序）、[RAG 指南](RAG_GUIDE.md)。

---

## 1. 后端一览

| 后端 id | 引擎 | 默认预设 / 启动方式 | 适用场景 |
| --- | --- | --- | --- |
| `auto` | 自动 | 按 `cuda → vulkan → vllm → cpu` 取首个可用 | 不清楚机器适合哪种构建 |
| `cpu` | llama.cpp CPU 构建 | `cpu-only` 预设 | 笔记本、无独显办公机、纯 CPU 服务器 |
| `cuda` | llama.cpp CUDA 构建 | `balanced` 预设 | 单卡 / 多卡 NVIDIA GPU，低依赖 |
| `vulkan` | llama.cpp Vulkan 构建 | `balanced` 预设 | AMD / Intel / NVIDIA 显卡与核显，跨平台通用 |
| `vllm` | vLLM | `vllm serve <model>`，或 Python 模块方式（见 §2.2） | 多卡并行、高并发、连续批处理 |

> 苹果芯片（Metal）仍属于 llama.cpp 家族：把可执行文件路径填进 `runtime.cpu_binary`（或 `llama.binary`）并在控制台选择 CPU 后端即可使用。Vulkan 已是独立后端，可用 `runtime.vulkan_binary` 显式指定。

### 可执行文件怎么被发现

CPU / CUDA / Vulkan 后端按以下顺序找 `llama-server`（Windows 为 `llama-server.exe`）：

1. `runtime.cpu_binary` / `runtime.cuda_binary` / `runtime.vulkan_binary`（显式覆盖，优先级最高）
2. 环境变量 `Z_AGENTHUB_CPU_LLAMA_BINARY` / `Z_AGENTHUB_CUDA_LLAMA_BINARY` / `Z_AGENTHUB_VULKAN_LLAMA_BINARY`
3. **安装包内置运行时**：`<应用根目录>/runtime/llama/<cpu|cuda|vulkan>/llama-server[.exe]`
4. `llama.binary`、`llama.binary_candidates`
5. `Z_AGENTHUB_LLAMA_BINARY`、`PATH`
6. 常见安装位置（例如本机的 LM Studio 内置 llama.cpp 运行时目录）

分类规则：路径中带 `cuda` / `nvidia` 视为 CUDA 构建，带 `vulkan` 视为 Vulkan 构建；不带 `cuda/vulkan/rocm/metal/sycl/opencl/hip/openvino/dml` 等加速词的视为 CPU 构建；CUDA / Vulkan 探测还会用 `llama-server --list-devices` 的设备输出兜底判断。Linux 上探测与启动会自动把二进制所在目录加入 `LD_LIBRARY_PATH`，因此内置 CUDA / Vulkan 的 `.so` 无需系统安装。

vLLM 的发现顺序：`runtime.vllm.binary` → `runtime.vllm.python` → 环境变量 `Z_AGENTHUB_VLLM_PYTHON` → `PATH` 上的 `vllm` → 当前解释器 `sys.executable` → `PATH` 上的 `python3` / `python`。探测通过 `vllm --version` 或 `python -c "import vllm; print(vllm.__version__)"` 完成，结果缓存 60 秒。

---

## 2. 配置参考

完整默认段见 [`z_agenthub.example.json`](../z_agenthub.example.json) 的 `runtime` 段。

### 2.1 `runtime` 顶层

| 字段 | 类型 | 默认 | 说明 |
| --- | --- | --- | --- |
| `backend` | string | `auto` | `auto` / `cpu` / `cuda` / `vulkan` / `vllm` 等 |
| `cpu_binary` | string | `""` | CPU 版 `llama-server` 路径（留空自动探测） |
| `cuda_binary` | string | `""` | CUDA 版 `llama-server` 路径（留空自动探测） |
| `vulkan_binary` | string | `""` | Vulkan 版 `llama-server` 路径（留空自动探测） |
| `apply_agent` | bool | `true` | 保存选择时同步改写 `agent` 路由 |

- 别名：`gpu`→`cuda`、`vk` / `vulkan-llama`→`vulkan`、`llama.cpp` / `llama_cpp`→`cpu`、未知值回退 `auto`。
- `apply_agent=true` 且选择非 `auto` 时，保存会把 `agent.provider` 设为 `local`，并让 `backend_url`、`model`、`api_key` 指向所选后端。

### 2.2 `runtime.vllm`

**常用字段**

| 字段 | 类型 | 默认 | 说明 |
| --- | --- | --- | --- |
| `enabled` | bool | `false` | 选择 vLLM 时自动置为 `true` |
| `python` | string | `""` | 已装 vLLM 的 Python（留空自动探测） |
| `binary` | string | `""` | `vllm` 可执行文件路径（优先于 `python`） |
| `model` | string | `""` | 模型 id 或本地路径（启动必填） |
| `host` / `port` | string / int | `127.0.0.1` / `19210` | 监听地址与端口 |
| `api_key` | string | `""` | vLLM 服务鉴权 Key（留空不鉴权） |
| `served_model_name` | string | `""` | 对外模型名（默认取模型末段名） |
| `dtype` | string | `auto` | 权重精度：`auto` / `float16` 等 |
| `tensor_parallel_size` | int | `1` | 张量并行卡数（多卡） |
| `pipeline_parallel_size` | int | `1` | 流水线并行段数 |
| `gpu_memory_utilization` | float | `0.9` | 显存占用比例（0–1） |
| `max_model_len` | int | `0` | 最大上下文，0 由 vLLM 自动推导 |
| `max_num_seqs` | int | `0` | 最大并发序列数，0 表示默认 |

**高级字段**

| 字段 | 类型 | 默认 | 说明 |
| --- | --- | --- | --- |
| `trust_remote_code` | bool | `false` | 允许模型仓库自定义代码 |
| `enforce_eager` | bool | `false` | 关闭 CUDA Graph（排障 / 省显存） |
| `quantization` | string | `""` | 量化方式（`awq`、`gptq` 等），留空自动 |
| `download_dir` | string | `""` | 模型下载缓存目录 |
| `extra_args` | string[] | `[]` | 追加给 vLLM 的原始参数 |
| `env` | object | `{}` | 子进程环境变量（密钥类对外打码） |
| `log_dir` | string | `.z_agenthub/vllm` | 日志与状态文件目录 |
| `startup_timeout_s` | int | `900` | 等待 `/health` 通过的最长时间 |
| `stop_timeout_s` | int | `40` | 停止进程的等待时间 |
| `auto_restart` | bool | `false` | 预留字段 |

- `env` 可放 `HF_TOKEN`、`CUDA_VISIBLE_DEVICES` 等；`log_dir` 下含 `vllm-server.log` 与 `state.json`。

vLLM 启动时的等价命令：

```bash
# binary 方式
vllm serve <model> --host 127.0.0.1 --port 19210 [--tensor-parallel-size 2] [--gpu-memory-utilization 0.9] ...

# python 方式（默认）
<python> -m vllm.entrypoints.openai.api_server --model <model> --host 127.0.0.1 --port 19210 ...
```

### 2.3 与 `llama` 段的关系

- 选 `cpu`：`llama.profile` 置为 `cpu-only`，`llama.enabled=true`，`llama-server` 使用 `runtime.cpu_binary`（或自动探测到的 CPU 构建）。
- 选 `cuda`：`llama.profile` 置为 `balanced`（若原本是 `cpu-only` 或空），`llama.enabled=true`，使用 `runtime.cuda_binary`（或自动探测到的 CUDA 构建）。
- 选 `vulkan`：规则同 CUDA，使用 `runtime.vulkan_binary`（或内置 / 自动探测到的 Vulkan 构建）。
- 用户自定义预设（`llama.profiles` 中的自定义键）不会被强制改写。
- `auto` 不改 `llama.profile`，按 CUDA → Vulkan → CPU 选择 llama 构建；`/api/llama/*` 的 Manager 同样遵循 `runtime.backend` 的二进制与预设选择。

### 2.4 示例

```json
{
  "runtime": {
    "backend": "vllm",
    "apply_agent": true,
    "vllm": {
      "python": "C:/vllm-env/Scripts/python.exe",
      "model": "Qwen/Qwen2.5-7B-Instruct",
      "served_model_name": "qwen-chat",
      "host": "127.0.0.1",
      "port": 19210,
      "dtype": "float16",
      "tensor_parallel_size": 2,
      "pipeline_parallel_size": 1,
      "gpu_memory_utilization": 0.9,
      "max_model_len": 8192,
      "max_num_seqs": 16,
      "trust_remote_code": false,
      "extra_args": ["--enable-prefix-caching"],
      "env": {"CUDA_VISIBLE_DEVICES": "0,1"}
    }
  }
}
```

---

## 3. Web 控制台：推理运行时视图

控制台侧边栏「运行 → 推理运行时」（`#view=runtime&theme=light|dark`）提供：

1. **顶部摘要**：当前选择、生效后端（`auto` 时显示自动解析结果）、运行状态、对话模型。
2. **五张后端卡片**（单选）：`AUTO` / `CPU` / `CUDA` / `VULKAN` / `VLLM`，每张显示可用性徽标（可用 / 待配置模型 / 未探测 / 不可用）与真实探测详情；点击卡片即选中（不落盘）。
3. **vLLM 参数表单**：选中 `VLLM` 时出现，可填模型 id、端口、张量并行卡数（TP）、显存占用比例、最大上下文长度。
4. **保存并应用**：`POST /api/runtime/select`，写回 `z_agenthub.json` 并让 Hub 原地重载配置；`apply_agent=true` 时 `agent` 路由同步指向该后端。
5. **启动 / 停止 / 重启**：`POST /api/runtime/start|stop|restart`，走与 llama.cpp 相同的子进程托管（状态文件 + 日志尾部 + `/health` 探活）。
6. **当前运行时状态与后端日志**：进程 PID、监听地址、OpenAI 兼容地址、模型、预设 / 别名、已加载模型、日志文件、最近错误；日志面板可单独刷新。

权限：读取需要 `viewer`，保存与启停需要 `operator` 及以上；只读角色看到的按钮为禁用态并有文字提示。

---

## 4. HTTP API（`/api/runtime/*`）

| 方法与路径 | 权限 | 说明 |
| --- | --- | --- |
| `GET /api/runtime/backends?probe=1` | viewer | 探测后端可用性、生效后端、硬件摘要与路由 |
| `GET /api/runtime/status?probe=1` | viewer | 附带 llama / vLLM 服务状态、PID、健康检查 |
| `GET /api/runtime/logs?lines=160` | viewer | 返回当前后端日志尾部 |
| `GET /api/runtime/config` | viewer | 返回脱敏后的 `runtime` 配置 |
| `POST /api/runtime/select` | operator | 请求体含 `backend` 与可选 `vllm`，写回并重载 |
| `POST /api/runtime/start` | operator | 按生效后端启动，可带 `model` / `wait` / `timeout` |
| `POST /api/runtime/stop` | operator | 停止运行时（含 llama.cpp 与 vLLM） |
| `POST /api/runtime/restart` | operator | 停止后重新启动 |

- `select` 的 `backend` 可取值 `cpu` / `cuda` / `vulkan` / `vllm` / `auto`；`start` 的 `timeout` 默认 900 秒。

错误语义：参数不合法返回 `400`，后端不可用 / 未配置模型等返回 `409`，未知子路径返回 `404`。`/api/llama/*` 接口保持不变，仍可单独做参数规划、预设、兼容翻译与启停。

```bash
# 查询可用后端
curl -H "Authorization: Bearer <operator-token>" \
  http://127.0.0.1:19200/api/runtime/backends

# 切换到 CPU 后端并应用
curl -X POST -H "Authorization: Bearer <operator-token>" -H "Content-Type: application/json" \
  -d '{"backend":"cpu"}' http://127.0.0.1:19200/api/runtime/select

# 选择 vLLM 并同时写入模型、端口与张量并行
curl -X POST -H "Authorization: Bearer <operator-token>" -H "Content-Type: application/json" \
  -d '{"backend":"vllm","vllm":{"model":"Qwen/Qwen2.5-7B-Instruct","served_model_name":"qwen-chat","port":19210,"tensor_parallel_size":2}}' \
  http://127.0.0.1:19200/api/runtime/select
```

---

## 5. 命令行

### 5.1 `hub_runtime_backends.py`（运行时专用 CLI）

```bash
python src/hub_runtime_backends.py --config z_agenthub.json backends          # 探测后端（加 --no-probe 只按路径判断）
python src/hub_runtime_backends.py --config z_agenthub.json select cpu        # 写回 CPU 后端
python src/hub_runtime_backends.py --config z_agenthub.json select vulkan     # 写回 Vulkan 后端
python src/hub_runtime_backends.py --config z_agenthub.json select vllm --vllm-model Qwen/Qwen2.5-7B-Instruct --vllm-port 19210 --vllm-python C:/vllm-env/Scripts/python.exe
python src/hub_runtime_backends.py --config z_agenthub.json status            # 进程状态
python src/hub_runtime_backends.py --config z_agenthub.json start             # 启动当前后端（--no-wait 立即返回）
python src/hub_runtime_backends.py --config z_agenthub.json stop | restart | logs
```

`--config` / `--json` 可放在子命令前或后。

### 5.2 `hub_setup.py`（安装配置与诊断）

```bash
python src/hub_setup.py backends --config z_agenthub.json [--json] [--no-probe]

python src/hub_setup.py configure --config z_agenthub.json \
  --runtime-backend cpu --cpu-binary "C:/llama/llama-server.exe"

python src/hub_setup.py configure --config z_agenthub.json \
  --runtime-backend cuda --cuda-binary "C:/llama-cuda/llama-server.exe"

python src/hub_setup.py configure --config z_agenthub.json \
  --runtime-backend vllm --vllm-model "Qwen/Qwen2.5-7B-Instruct" --vllm-served-model-name qwen-chat \
  --vllm-python "C:/vllm-env/Scripts/python.exe" --vllm-port 19210 \
  --vllm-tensor-parallel-size 2 --vllm-pipeline-parallel-size 1 \
  --vllm-gpu-memory-utilization 0.9 --vllm-max-model-len 8192 --vllm-max-num-seqs 16 \
  --vllm-trust-remote-code --vllm-enforce-eager --vllm-extra-args --enable-prefix-caching
```

`python src/hub_setup.py configure --interactive` 的交互向导新增「推理运行时后端」步骤，会打印每个后端的可用性与详情供选择。`doctor` 新增 `runtime_backend` 检查项：缺失只给提醒（warn），不会让诊断失败退出码变红。

---

## 6. 安装向导与打包

- **Windows**：`installer/build_installer.ps1 -Variant cpu|vulkan|cuda`（或 `-AllVariants`，Inno Setup 6/7）生成 `dist/Z-AgentHub-Setup-1.1.3-win-<variant>.exe`。每个包在 `runtime/llama/<variant>/` 内置对应的 `llama-server.exe` 与 DLL（CUDA 为 12.4 构建 + CUDA 运行时 DLL），默认 tag `b13723`，可用 `-LlamaTag` 覆盖；资产缓存在 `installer/cache/llama/<tag>/`。
- **Linux**：`installer/build_linux.sh --variant cpu|vulkan|cuda`（或 `--all-variants`）生成自解压 `dist/Z-AgentHub-Setup-1.1.3-linux-<variant>.run`，在 `runtime/llama/<variant>/` 内置 `llama-server` 与 `.so`（CUDA 为 12.8 构建 + CUDA 运行时库）。CUDA 变体通过 `installer/linux/fetch_glibc_compat.sh` 获取独立的 glibc 2.39 加载器与 libstdc++，`llama-server` 为包装脚本，旧版 glibc 宿主机（如 Ubuntu 22.04）也能直接运行。安装后运行 `z-agenthub-configure` 交互向导选择后端，或直接在控制台「推理运行时」页切换。详见 [安装指南](INSTALL_GUIDE.md)。

---

## 7. 故障排查

- **CUDA 显示「不可用 · no_gpu」**：CUDA 构建找到了但没探测到 NVIDIA 显卡/驱动；检查驱动与 `nvidia-smi`，或改用 CPU / Vulkan 安装包。
- **CUDA 显示「不可用 · missing」**：未找到 CUDA 版 `llama-server`；安装 CUDA 变体安装包，或用 `--cuda-binary` / `runtime.cuda_binary` 指定。
- **Vulkan 显示「不可用 · no_gpu」**：Vulkan 构建已就绪但未探测到 Vulkan 设备；安装或更新显卡驱动后点「重新探测」，或改用 CPU 安装包。
- **Vulkan 显示「不可用 · missing」**：未找到 Vulkan 版 `llama-server`；安装 Vulkan 变体安装包，或用 `--vulkan-binary` / `runtime.vulkan_binary` 指定。
- **vLLM 显示「待配置模型」**：vLLM 已安装但 `runtime.vllm.model` 为空；在控制台 vLLM 表单或配置里填写模型 id / 本地路径。
- **vLLM 显示「不可用 · missing」**：当前 Python 未安装 vLLM；`pip install vllm` 或把 `runtime.vllm.python` 指向已装 vLLM 的解释器。
- **启动失败：`等待 /health 未通过`**：查看「后端日志」面板；常见原因是模型下载未完成、显存不足（调低 `gpu_memory_utilization` 或 `max_model_len`）或端口被占用。
- **选了 vLLM 但对话仍走旧地址**：确认 `runtime.apply_agent` 为 `true`；或在保存后点「重新探测」确认 `agent.backend_url` 已更新。
- **选择保存后不生效**：检查 `z_agenthub.json` 是否只读、是否有其他 Hub 进程占用旧配置；保存会写回配置文件并触发原地重载。

> 安全提示：对外分享截图或日志时，注意 `backends` / `hardware` 接口会返回本机硬件摘要；控制台卡片只展示显卡数量，不展示具体型号。