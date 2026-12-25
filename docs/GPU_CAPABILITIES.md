# Z-AgentHub 本地 GPU 能力（绘画 / 图片判断）

Z-AgentHub 可以通过统一的 HTTP 入口驱动本机 GPU 上的两类模型：

- **绘画（文生图）** — 入口 `POST /v1/images/generations` 与 `POST /api/gpu/images/generations`；后端为 stable-diffusion.cpp `sd-server`（CUDA）；OpenAI 兼容请求/响应，返回 `data[].b64_json`，同时落盘。
- **图片判断（视觉理解）** — 入口 `POST /v1/chat/completions`（带 `image_url`）与 `POST /api/gpu/vision/describe`；后端为 LM Studio / llama.cpp / vLLM 的 OpenAI 兼容视觉模型（如 Qwen3-VL）。
- **状态探活** — 入口 `GET /v1/gpu/status` 与 `GET /api/gpu/status`；返回两个后端是否可达与模型列表。

启用后还会向 Agent 工具注册表注入两个内置工具：`gpu_generate_image`（risk=write）与
`gpu_describe_image`（risk=read），供 `/api/chat` 或中转站的 MCP 工具循环调用。

## 1. 启动 GPU 后端

```powershell
# 视觉 / 文本模型（LM Studio，默认端口 1234）
lms server start
lms load qwen3-vl-4b-instruct --gpu max -y -c 8192

# 绘画（stable-diffusion.cpp sd-server，端口 7860）
<sd-server> -m <sd-model-dir>/<turbo-model>.safetensors `
  --listen-ip 127.0.0.1 --listen-port 7860 --output-dir <output-dir>
```

## 2. 在 `z_agenthub.json` 中启用 `gpu` 配置段

```json
"gpu": {
  "enabled": true,
  "image_backend_url": "http://127.0.0.1:7860",
  "image_model": "sdxl-turbo",
  "image_steps": 2,
  "image_cfg_scale": 1.0,
  "image_sampler": "euler_a",
  "image_timeout_s": 600,
  "vision_backend_url": "http://127.0.0.1:1234/v1",
  "vision_model": "qwen3-vl-4b-instruct",
  "vision_timeout_s": 300,
  "output_dir": ".z_agenthub/gpu-output"
}
```

对应环境变量：`Z_AGENTHUB_IMAGE_BACKEND_URL`、`Z_AGENTHUB_IMAGE_MODEL`、
`Z_AGENTHUB_VISION_BACKEND_URL`、`Z_AGENTHUB_VISION_MODEL`、`Z_AGENTHUB_GPU_OUTPUT_DIR`。
`gpu.enabled=false` 或缺省时不注册 GPU 工具，完全向后兼容。

## 3. 启动中枢与中转站

```powershell
# Hub 应用中枢（/api/gpu/*，默认 19200）
python src/hub_server.py --config z_agenthub.json

# 中转站（/v1/images/generations、/v1/gpu/status，默认 19100）
python src/relay_server.py --hub-config z_agenthub.json --port 19100
```

只使用中转站时也可不挂 Hub 配置，直接传后端地址：

```powershell
python src/relay_server.py --port 19100 --image-backend-url http://127.0.0.1:7860 `
  --image-steps 2 --image-cfg-scale 1.0 --gpu-output-dir <output-dir>
```

## 4. curl 示例

### 4.1 绘画：`POST /v1/images/generations`

```bash
curl -s -X POST http://127.0.0.1:19100/v1/images/generations \
  -H "Content-Type: application/json" \
  -d '{"prompt":"an orange tabby cat on a sunny windowsill, photo realistic","size":"512x512","steps":2,"seed":42,"response_format":"b64_json"}'
```

响应为 OpenAI 图像格式（`data[0].b64_json`），并附带 `z_agenthub`
元数据（模型、尺寸、步数、采样器、种子、耗时、落盘路径）。可调字段：
`prompt`（必填）、`negative_prompt`、`size`、`n`(1-4)、`steps`、`cfg_scale`、
`sampler`、`seed`、`output_format`(png/jpeg/webp)。

注意：SDXL-Turbo 使用 CLIP 文本编码器，提示词建议用英文；中文提示词可能生成与描述无关的画面。

### 4.2 图片判断：`POST /v1/chat/completions`

```bash
IMG_B64=$(base64 -w0 <output-dir>/apple.png)
curl -s -X POST http://127.0.0.1:19100/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d "{\"model\":\"local/qwen3-vl-4b-instruct\",\"z_agenthub_mcp\":false,\"messages\":[{\"role\":\"user\",\"content\":[{\"type\":\"text\",\"text\":\"图里是什么？\"},{\"type\":\"image_url\",\"image_url\":{\"url\":\"data:image/png;base64,${IMG_B64}\"}}]}]}"
```

中转站默认会注入工具，纯图片判断建议带 `"z_agenthub_mcp": false`，或改用 Hub 专用接口：

```bash
curl -s -X POST http://127.0.0.1:19200/api/gpu/vision/describe \
  -H "Authorization: Bearer $Z_AGENTHUB_OPERATOR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"image":"<output-dir>/apple.png","question":"图里是什么？"}'
```

### 4.3 Hub 原生接口

- `GET /api/gpu/status`（viewer 及以上）— 返回图像/视觉后端可达性与模型列表。
- `POST /api/gpu/images/generations`（operator 及以上）— 参数同 4.1，`include_b64=true` 可带图返回。
- `POST /api/gpu/vision/describe`（operator 及以上）— 参数：`image`、`question`、`max_tokens`。

## 5. 校验与测试

```powershell
python -m unittest tests.test_hub_gpu -v    # GPU 桥接与中转站图像接口单测
python -m unittest discover -s tests -q     # 全量回归
```

## 6. 实现说明

- `src/hub_gpu.py`：`GpuConfig` / `GpuBridge` / `register_gpu_tools`，仅依赖标准库。
  请求 `sd-server` 时，把步数、CFG、采样器、种子通过 `<sd_cpp_extra_args>` 嵌入
  `prompt`（stable-diffusion.cpp 的原生扩展方式），因此无需改 sd-server 启动参数即可
  按请求切换 turbo 采样设置。
- `src/relay_server.py`：新增 `--image-backend-url` 等参数、`/v1/images/generations`
  与 `/v1/gpu/status` 路由；挂 `--hub-config` 时直接复用 Hub 里配置的 `gpu` 段。
- `src/hub_server.py`：新增 `GET /api/gpu/status`、`POST /api/gpu/images/generations`、
  `POST /api/gpu/vision/describe`。
- `src/hub_runtime.py`：启用 `gpu` 段时注册 GPU 工具，并在 `health()` 中增加 `gpu`
  连接器项。

## 7. 与 llama.cpp 运行时协同

- `POST /api/gpu/vision/describe` 与 `gpu_describe_image` 工具新增 `reasoning_effort` 与 `params` 字段：扩展参数经 `src/llama_request_params.py` 兼容层改写后发给视觉后端（`llama-server` 的 `/v1/chat/completions`），被忽略的字段通过 `ignored_params` 返回。
- 图片理解后端可以是独立的 `llama-server`（开启 `--mmproj` 或 `--mmproj-auto`），由 `gpu.vision_backend_url` 指向；也可以由 Hub 内置的 llama.cpp 运行时托管，启动、规划与参数见 [llama.cpp 运行时指南](LLAMA_CPP_RUNTIME.md)。
