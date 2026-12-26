# Z-AgentHub 一体化安装与使用指南（Windows / Linux）

本指南对应 **Z-AgentHub 1.1.3 一体化安装程序**。Windows 与 Linux 各提供 **CPU / Vulkan / CUDA 三种内置 llama.cpp 运行时变体**，安装包把桌面控制台、Hub 运行时、RAG / Weaver 知识织机、zWiki-LF Wiki 服务、内置 Python 运行环境与对应的 llama.cpp 运行时打包在一起；**不预置任何模型权重或 API Key**，装好后引擎已就绪，用户只需自行下载模型文件并在首次启动时选择（本地 OpenAI 兼容服务、云端 API、内置 CPU / CUDA / Vulkan llama.cpp 或 vLLM 均可）。

## 1. 安装包里有什么

| 组件 | 说明 | 默认端口 |
| --- | --- | --- |
| Z-AgentHub 桌面控制台 | Lazarus + FPC 原生窗体，一键启动 / 停止 Hub 与 Wiki、查看日志与配置 | — |
| Z-AgentHub Hub 服务 | `src/hub_server.py`：对话、编排、RAG、MCP、控制台 | `127.0.0.1:19200` |
| RAG / Weaver 知识织机 | 文档转 Markdown、切块入库、混合检索、带引用问答、Wiki 桥 | 随 Hub |
| zWiki-LF Wiki 服务 | 本地 Wiki 信息系统与 Web 页面，与 Hub 双向同步 / 检索 / 提交审核 | `127.0.0.1:8790` |
| 内置 Python 3.12 运行时 | Flask、MarkItDown（可选扩展）、LingoFuse 等运行依赖，离线可用 | — |
| 推理运行时后端 | 内置 CPU / Vulkan / CUDA llama.cpp 与 vLLM | llama.cpp `18080` · vLLM `19210` |
| 模型配置向导与系统诊断 | 选择本地 / 云端模型、推理运行时、Embedding 与 Wiki 联动；生成脱敏诊断报告 | — |

> 所有服务默认只监听 `127.0.0.1`。安装包不包含模型权重，也不会上传本机硬件信息。

## 2. 安装

1. 按机器选择并双击安装程序之一：`Z-AgentHub-Setup-1.1.3-win-cpu.exe`（任意 CPU）、`Z-AgentHub-Setup-1.1.3-win-vulkan.exe`（Vulkan 显卡 / 核显）、`Z-AgentHub-Setup-1.1.3-win-cuda.exe`（NVIDIA 显卡，内置 CUDA 12.4 构建与 CUDA 运行时 DLL）。三个包功能一致、只内置的 llama.cpp 运行时不同，已内置到安装目录 `runtime\llama\<cpu|vulkan|cuda>\`，无需联网另外下载。
2. 按向导选择安装目录（默认 `%LOCALAPPDATA%\Programs\Z-AgentHub`，按当前用户安装，不需要管理员权限）。
3. 安装完成后会自动生成首次运行配置与数据目录，并提供“立即启动 Z-AgentHub 控制台”选项。
4. 安装程序会为每个功能创建独立图标的开始菜单快捷方式（桌面快捷方式默认只放主控制台）。

### 快捷方式与图标

| 快捷方式 | 图标 | 作用 |
| --- | --- | --- |
| Z-AgentHub 控制台 | 品牌节点图标 | 启动桌面端，自动拉起本地 Wiki 与 Hub，并打开 Web 控制台 |
| 知识织机 · Weaver | 织机图标 | 启动后直接进入 Web 控制台的“知识织机”页 |
| 模型与系统配置 | 滑杆图标 | 交互式选择模型、推理运行时、Embedding 与 Wiki 联动 |
| 系统诊断 | 脉搏图标 | 检查配置、RAG、模型端点与 Wiki 连接，报告保存到数据目录 |
| zWiki-LF Wiki | zWiki 图标 | 打开一体化安装的 Wiki 页面（服务未运行时会自动启动） |
| 使用说明（README） | 书本图标 | 在浏览器中打开本手册的离线 HTML 版 |
| 停止后台服务 | 停止图标 | 仅停止本安装目录启动的 Hub / Wiki Python 进程 |
| 卸载 Z-AgentHub | 安装程序图标 | 卸载程序，保留用户数据目录 |

桌面程序 `bin\ZAgentHub.Desktop.exe` 自身也内嵌了 Z-AgentHub 品牌图标与版本信息；三种安装程序 `Z-AgentHub-Setup-1.1.3-win-cpu.exe` / `-win-vulkan.exe` / `-win-cuda.exe` 使用独立的安装图标。

### Linux 安装（自解压 `.run`）

1. 按机器选择安装包之一：`Z-AgentHub-Setup-1.1.3-linux-cpu.run`、`Z-AgentHub-Setup-1.1.3-linux-vulkan.run`（内置 Vulkan 构建与 `.so`）、`Z-AgentHub-Setup-1.1.3-linux-cuda.run`（内置 CUDA 12.8 构建与 CUDA 运行时库）。执行 `chmod +x <安装包> && ./<安装包>`，默认安装到 `~/.local/share/Z-AgentHub`，数据在 `~/.local/share/Z-AgentHub-data`（可用 `--prefix` / `--data-root` 覆盖）。对应运行时位于 `runtime/llama/<cpu|vulkan|cuda>/`，无需系统安装 llama.cpp 或 CUDA Toolkit。CUDA 包还附带独立的 glibc 2.39 加载器与 libstdc++（`runtime/llama/cuda/glibc-compat/`），由 `llama-server` 包装脚本调用，Ubuntu 22.04 等 glibc 2.35 宿主机也能直接运行，不会改动系统 glibc。
2. 安装脚本检测 `python3`（3.10+），生成命令 `z-agenthub`、`z-agenthub-configure`、`z-agenthub-doctor`、`z-agenthub-stop` 与开始菜单项 `Z-AgentHub.desktop`（带品牌图标）。
3. 运行 `z-agenthub-configure` 完成模型与推理运行时（CPU / CUDA / Vulkan / vLLM）选择，或运行 `z-agenthub` 启动并在浏览器打开控制台。
4. 需要开机自启时可安装用户级 systemd 服务：`systemctl --user enable --now z-agenthub.service`（安装包内附 `z-agenthub.service` 模板）。

## 3. 首次启动：自己选择模型

首次打开“Z-AgentHub 控制台”时，若尚未选择模型，会询问是否打开“模型与系统配置”向导。也可以随时从开始菜单打开该向导。

支持的后端：

| 类型 | 适用场景 | 默认地址 | 需要 API Key |
| --- | --- | --- | --- |
| 本地 OpenAI 兼容模型 | LM Studio / Ollama / vLLM / llama.cpp 等 | `http://127.0.0.1:1234/v1` | 通常不需要 |
| DeepSeek 官方 API | 云端文本对话（`deepseek-chat` 等） | `https://api.deepseek.com/v1` | 需要 |
| OpenAI 官方 API | 云端对话 | `https://api.openai.com/v1` | 需要 |
| 自定义 OpenAI 兼容端点 | 公司网关或其他云厂商 | 自行填写 | 视端点而定 |

向导流程：

1. 选择后端类型，确认模型服务地址。
2. 向导会请求 `/models` 列出可用模型，按序号选择或直接填写模型名。
3. **推理运行时后端**：列出自动选择 / CPU · llama.cpp / CUDA · llama.cpp / Vulkan · llama.cpp / vLLM 的实时可用性与详情，按序号选择；选 CPU / CUDA / Vulkan 可填自定义 `llama-server` 路径（留空自动探测内置运行时），选 vLLM 需填模型 id 或本地路径、可填 Python 路径与端口 / 张量并行卡数。保存后会同步把模型路由指向所选后端。
4. 选择是否用同一端点做 Embedding（语义检索）；不配置时 RAG 自动使用内置离线 `hash-lexical-v1`，无需网络也可入库与检索。
5. 确认是否启用本地 zWiki-LF Wiki 联动（默认启用，地址 `http://127.0.0.1:8790`）。
6. 保存后自动运行一次系统诊断并显示结果。

> 模型完全由用户决定。可以只配置本地模型离线使用，也可以配置 DeepSeek 等云端 API；API Key 只写入本机 `z_agenthub.json`，诊断输出不会打印密钥。

命令行方式（适合脚本或高级用户）：

```powershell
$app = "$env:LOCALAPPDATA\Programs\Z-AgentHub"
$py  = "$app\python\python.exe"

# 查询本地端点模型列表
& $py -X utf8 "$app\src\hub_setup.py" models --provider local --base-url "http://127.0.0.1:1234/v1"

# 探测推理运行时后端（CPU / CUDA / Vulkan / vLLM）并切换
& $py -X utf8 "$app\src\hub_setup.py" backends --config "$app\z_agenthub.json"
& $py -X utf8 "$app\src\hub_setup.py" configure --config "$app\z_agenthub.json" --runtime-backend cpu
& $py -X utf8 "$app\src\hub_setup.py" configure --config "$app\z_agenthub.json" --runtime-backend vllm `
  --vllm-model "Qwen/Qwen2.5-7B-Instruct" --vllm-python "C:\vllm-env\Scripts\python.exe" --vllm-port 19210

# 非交互配置：本地模型 + 本地 Embedding
& $py -X utf8 "$app\src\hub_setup.py" configure --config "$app\z_agenthub.json" `
  --provider local --backend-url "http://127.0.0.1:1234/v1" `
  --model "qwen3-vl-4b-instruct" --embed-backend-url "http://127.0.0.1:1234/v1" `
  --embed-model "text-embedding-nomic-embed-text-v1.5"

# 非交互配置：DeepSeek（密钥仅保存在本机配置文件）
& $py -X utf8 "$app\src\hub_setup.py" configure --config "$app\z_agenthub.json" `
  --provider deepseek --api-key "sk-..." --model "deepseek-chat" --no-embed
```

## 4. 日常使用

### 4.1 启动与停止

- 打开“Z-AgentHub 控制台”快捷方式：桌面端会自动启动本地 zWiki-LF（若未运行）、启动 Hub，等待健康检查通过后自动打开 Web 控制台并完成本机登录。
- 桌面端点击“停止服务”或关闭窗口时，会同时停止由它拉起的 Hub 与 Wiki 进程。
- 若异常残留后台服务，可使用开始菜单“停止后台服务”。
- 首次启动的浏览器自动登录使用本机随机生成的访问令牌，令牌通过 URL 片段传递（不会发送到服务器），页面加载后会从地址栏清除。

### 4.2 Web 控制台与知识织机

Web 控制台地址：`http://127.0.0.1:19200/`

“知识织机”页面支持：

- 拖拽或点选上传 Word / PDF / HTML / Excel / PPT / Markdown / TXT / CSV / JSON / EPUB，自动转 Markdown、切块、向量化并写入 RAG；
- 填写本机路径摄取文件或目录（安装版默认允许读取工作区外路径，可在配置中关闭）；
- RAG 检索与带引用问答；
- 同步 zWiki-LF 页面到 RAG、搜索 Wiki、读取 Wiki 页面、把 RAG 文档提交到 Wiki 审核队列。

命令行同样可用（示例）：

```powershell
$app = "$env:LOCALAPPDATA\Programs\Z-AgentHub"
$py  = "$app\python\python.exe"
$token = (Get-Content "$app\z_agenthub.json" -Raw -Encoding UTF8 | ConvertFrom-Json).deployment.auth.tokens |
         Where-Object { $_.role -eq 'operator' } | Select-Object -First 1 -ExpandProperty token

& $py -X utf8 "$app\src\weaver_cli.py" --token $token status
& $py -X utf8 "$app\src\weaver_cli.py" --token $token upload "$app\demo\weaver\sample_docs\customer_service\01_退换货政策.md" --tags 客服,示例
& $py -X utf8 "$app\src\weaver_cli.py" --token $token search "退换货" --top-k 3
& $py -X utf8 "$app\src\weaver_cli.py" --token $token wiki status
```

「推理运行时」页面（侧边栏「运行 → 推理运行时」）支持：

- 查看 AUTO / CPU / CUDA / VLLM 四个后端的可用性徽标与真实探测详情；
- 选择后端（选 vLLM 时可直接填模型、端口、张量并行卡数、显存占用比例、最大上下文长度）；
- “保存并应用”写回配置并原地重载 Hub，“启动 / 停止 / 重启”管理后端进程，状态与日志面板实时查看。

### 4.3 zWiki-LF Wiki

- 快捷方式“zWiki-LF Wiki”打开 `http://127.0.0.1:8790/`；若服务未运行会自动启动。
- Wiki 数据与日志位于用户数据目录（见下节），与安装目录分离，升级或卸载不会删除。
- Hub 与 Wiki 使用安装时自动生成的提交令牌互通；Wiki 页面可直接通过 Web 界面编写、提交、审核与浏览。
- 在 Hub 控制台的“知识织机 → Wiki 互联”区域可以执行“同步 Wiki 到 RAG”“在 Wiki 中搜索”“提交文档到 Wiki”。

### 4.4 示例文档

安装包附带 `demo\weaver\sample_docs\` 三组示例文档（智能客服、企业咨询、业务办理）与 `demo\weaver\` 演示脚本。可在知识织机页面直接上传，或在命令行用 `weaver_cli.py upload` / `ingest-path` 导入体验。

## 5. 目录与数据

- `%LOCALAPPDATA%\Programs\Z-AgentHub`：程序、内置 Python、桌面端、Web 静态资源、Wiki 程序
- `%LOCALAPPDATA%\Programs\Z-AgentHub\z_agenthub.json`：Hub 配置（含随机生成的本机令牌，升级/重装会重建）
- `%LOCALAPPDATA%\Programs\Z-AgentHub\config\wiki-service.json`：zWiki-LF 服务配置（端口、数据目录、互通令牌）
- `%LOCALAPPDATA%\Z-AgentHub\data\workspace`：智能体工作区
- `%LOCALAPPDATA%\Z-AgentHub\data\rag`：RAG 文档、分块、向量与转换后的 Markdown
- `%LOCALAPPDATA%\Z-AgentHub\data\wiki`：zWiki-LF 数据库与页面数据
- `%LOCALAPPDATA%\Z-AgentHub\logs`：安装日志、Wiki 日志、诊断报告（`reports/`）

升级安装会保留用户数据目录；卸载程序会停止后台服务并删除程序文件，但保留 `%LOCALAPPDATA%\Z-AgentHub` 下的用户数据。如需彻底清除，请在卸载后手动删除该数据目录。

## 6. 系统诊断

开始菜单“系统诊断”会运行 `src\hub_setup.py doctor`，检查：

- 配置文件是否可读、工作目录是否可写；
- Hub 端口状态（可用 / 正在运行 / 被其他程序占用）；
- RAG 存储统计、索引 embedding 配置是否兼容、文档转换器（MarkItDown 或内置回退）；
- Embedding 端点是否可达，以及是否会自动回退离线向量；
- 对话模型是否已选择、模型端点是否可达、已选模型是否在端点模型列表中；
- 推理运行时后端（`runtime.backend`）的探测结果：当前选择、生效后端与可用性，缺失只提醒不失败；
- zWiki-LF 是否可连接及页面数量。

报告保存到 `%LOCALAPPDATA%\Z-AgentHub\reports\doctor-<时间>.txt`，不包含 API Key，也不采集显卡型号等硬件细节（运行时检查最多显示显卡数量）。命令行等价用法：

```powershell
& "$env:LOCALAPPDATA\Programs\Z-AgentHub\python\python.exe" -X utf8 `
  "$env:LOCALAPPDATA\Programs\Z-AgentHub\src\hub_setup.py" doctor `
  --config "$env:LOCALAPPDATA\Programs\Z-AgentHub\z_agenthub.json"
```

## 7. 常见问题

- **模型端点不可达**：确认本地模型服务已启动（LM Studio 默认 `1234`，Ollama 默认 `11434`）或网络/密钥正确；打开“模型与系统配置”重新选择模型。
- **回答没有引用 / 检索效果差**：为 RAG 配置 Embedding 模型；未配置时使用离线词法向量，语义召回较弱但可正常工作。
- **zWiki-LF 显示未连接**：确认 `8790` 端口未被占用；打开“系统诊断”查看提示，或先用“zWiki-LF Wiki”快捷方式单独启动。
- **端口 `19200` 或 `8790` 被占用**：修改 `z_agenthub.json` 的 `deployment.port` 与 `wiki-service.json` / `rag.weaver.wiki_base_url` 后重启；诊断报告会提示具体冲突。
- **上传文档提示格式不支持或为空**：检查扩展名与文件大小（默认上限 16MB）；扫描版 PDF 没有文本层时需要先 OCR。
- **浏览器没有自动登录**：在桌面端“设置”或 `z_agenthub.json` 中查看 `operator` 令牌并手动粘贴；令牌仅保存在当前标签页会话中。
- **安装/启动被 Windows 安全提示拦截**：这是本地未签名安装包/脚本的常规提示；确认文件来源后允许运行即可。

## 8. 隐私与安全

- Hub 与 Wiki 默认仅绑定 `127.0.0.1`，不向局域网或公网开放。
- 安装时为本机生成随机的 admin / operator / viewer 与 Wiki 提交/管理令牌；请勿将 `z_agenthub.json`、`wiki-service.json` 上传到公开仓库。
- 诊断报告与会话记录保存在本机用户目录；模型对话内容会发送到用户自行选择的模型端点，请按数据敏感级别选择本地或云端模型。
- 安装包不包含模型权重、API Key，也不采集或上传机器配置、显卡型号信息；控制台与诊断只显示显卡数量。

## 9. 构建安装包（开发者）

前置工具：Inno Setup 6 或 7（默认 `C:\Tools\InnoSetup7\ISCC.exe`，不在默认路径时用 `-Iscc` 指定）、已编译的 `bin\ZAgentHub.Desktop.exe`、Lazarus/FPC（重编桌面端时使用）、内置 Python 运行时来源（默认 `R:\zWiki-LF\installer\stage\payload\runtime\python`）。

```powershell
# 1. 重新生成桌面端（可选，脚本变更后必须）
& "C:\lazarus\lazbuild.exe" --build-mode=Release "desktop\ZAgentHub.Desktop.lpi"

# 2. 生成配套图标（确定性 Pillow 绘制，不使用 AI 生图）
python installer\tools\make_companion_icons.py

# 3. 组装 stage 并构建单个变体（cpu / vulkan / cuda），或一次构建三包
powershell -ExecutionPolicy Bypass -File installer\build_installer.ps1 -Variant cpu
powershell -ExecutionPolicy Bypass -File installer\build_installer.ps1 -AllVariants
# 输出：dist\Z-AgentHub-Setup-1.1.3-win-cpu.exe / -win-vulkan.exe / -win-cuda.exe

# 4. Linux 安装包（在 Linux 主机、仓库根目录执行；无需 Inno Setup）
bash installer/linux/fetch_glibc_compat.sh             # CUDA 变体需要：获取 glibc 2.39 兼容运行时到 installer/cache/glibc-2.39-x64/
bash installer/build_linux.sh --variant cpu        # 或 vulkan / cuda
bash installer/build_linux.sh --all-variants
# 输出：dist/Z-AgentHub-Setup-1.1.3-linux-cpu.run / -linux-vulkan.run / -linux-cuda.run
```

> 变体构建默认使用 llama.cpp 官方 tag `b13723`（可用 `-LlamaTag` / `--llama-tag` 覆盖）；下载的资产缓存在 `installer/cache/llama/<tag>/`。Windows 使用 `win-cpu-x64`、`win-vulkan-x64`、`win-cuda-12.4-x64` + `cudart-win-cuda-12.4-x64`；Linux 使用 `ubuntu-x64`、`ubuntu-vulkan-x64`、`ubuntu-cuda-12.8-x64` + `cudart-ubuntu-cuda-12.8-x64`。

构建脚本会：

- 复制 `src/`、示例配置、文档、Demo、品牌与配套图标；
- 复制 zWiki-LF 应用（排除旧的 `service.local.json`，避免携带构建机绝对路径）；
- 复制内置 Python 运行时，并尝试离线安装 MarkItDown 文档转换依赖（失败时保留内置回退转换器并在构建日志中提示）；
- 生成 `使用说明.html`（由本 Markdown 指南渲染）；
- 把对应变体的 llama.cpp 运行时解压到 `stage\runtime\llama\<variant>\`（只保留 `llama-server.exe` 与 DLL，附 `BUILD.txt` 与 `LICENSE-llama.cpp.txt`）；
- 调用 Inno Setup 6/7 编译安装程序，并输出体积与 SHA256；
- `installer/build_linux.sh` 在 Linux 上把 `src/`、`docs/`、`assets/`、`installer/linux/` 打包为 tar.gz 并拼接 bash 自解压头，输出 `dist/Z-AgentHub-Setup-<版本>-linux.run`。

## 10. 验证清单（本机隔离安装测试）

本次交付前已在本地隔离目录验证：

1. 静默安装到独立目录，确认程序文件、内置 Python、Wiki、图标、快捷方式与配置生成完整；
2. 用安装版内置 Python 启动 Hub 与 zWiki-LF，通过健康检查、`/api/weaver/status`、文档上传、检索与 Wiki 同步接口验证一体化链路；
3. 运行模型配置向导的非交互路径与 `doctor` 诊断，确认未配置模型时为提醒而非失败；
4. 通过桌面端自动启动（`Z_AGENTHUB_AUTOSTART=1`）验证 Hub、Wiki 拉起与退出时一并停止；
5. 静默卸载，确认程序文件与快捷方式清理且用户数据目录保留；
6. 推理运行时：控制台「推理运行时」页五张后端卡片显示正确可用性，切换 CPU / CUDA / Vulkan / vLLM 后配置写回且 `agent.backend_url` 指向对应后端，`/api/runtime/*` 鉴权与错误码符合预期；
7. Linux 安装包（cpu / vulkan / cuda 三变体）在隔离目录解压安装，`z-agenthub --check` / `z-agenthub-doctor` 可用，`.desktop` 图标、启动器与内置 `runtime/llama/<variant>/` 生成完整。