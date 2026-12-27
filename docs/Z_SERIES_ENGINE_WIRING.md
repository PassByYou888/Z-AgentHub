# Z 系工具体系依赖打通（Engine Wiring）

Z-AgentHub 是 Z 系工具与知识平台的底座（engine）；上层应用、工具和知识源通过 HTTP、CLI 与 MCP 挂到 Hub 上。本文记录工程线的依赖关系与接线方式。

## 1. 依赖关系总览

```text
Z-AgentChat（高级应用：自然语言对话入口）
   ├─ 直接搜索 / 部分联网 / Wiki 直查 ──▶ ZSearch Studio ──▶ zWiki-LF / Z-AgentHub RAG
   └─ Agent 模式（z_agenthub_mcp=true）──▶ Z-AgentHub agent loop（MCP 工具）
                                             ├─ mcp__zsearch__*  ZSearch Studio（多引擎搜索 + 六爬虫桥）
                                             ├─ mcp__zwiki__*    zWiki-LF（自有 Wiki 知识库查/写）
                                             ├─ mcp__imlang__*   Z.ImLang（图片生成语言：卡片/海报/图解/排版）
                                             ├─ mcp__zsd__*      zSDCPP-LF（stable-diffusion.cpp 扩散生图）
                                             └─ rag / weaver / gpu 内置工具（RAG 知识库、Wiki 协同、本地生图）
Z-AgentHub 推理运行时（三种知识平台后端）：CPU / Vulkan（llama.cpp）/ CUDA（另兼容 vLLM）
zFileTunnel-LF：加密文件隧道，属于 engine 传输层，由桌面端 / CLI 独立运行
```

- **Z-AgentChat** 是最上层应用：用户说“帮我搜/爬/查 Wiki/画一张图”时，既走它自带的 ZSearch 直连桥（含多个搜索引擎与 Z 系爬虫自动调度、zWiki 直查兜底），也可在 Agent 模式下由 Hub 的 MCP 工具完成搜索、爬取、Wiki 读写与两类出图。
- **ZSearch Studio** 负责搜索与爬取：搜索时可按开关与条件自动调度 `zCrawl / zScrapling / zTrafilatura / zYtDlp / zColly / zKatana` 做一级/二级增强抓取；也可被 Hub 作为 `zsearch_search` / `zsearch_crawl` / `zsearch_crawlers` 工具调用。
- **zWiki-LF** 既是知识源（查 Wiki），也是爬取结果落库点（`wiki_submit` / Wiki 提交审核）。
- **Z.ImLang** 负责“图片生成语言/脚本化制图”，**zSDCPP-LF** 负责扩散模型生图；二者都通过自身 MCP 服务挂到 Hub。
- **Z-AgentHub RAG** 是底座内置知识检索（`rag.enabled=true`，HTTP：`POST /api/rag/search`、`/api/rag/ask`、`/api/rag/ingest` 等），`weaver.wiki_enabled` 可协同 zWiki。

## 2. 自动接线

仓库自带接线脚本，把四个 Z 系 MCP 服务幂等合并进 `z_agenthub.json` 的 `sources.mcp_servers`（保留其它自定义服务）：

```powershell
python tools\wire_zseries_mcp.py --config z_agenthub.json            # 预览
python tools\wire_zseries_mcp.py --config z_agenthub.json --apply    # 写入
```

目录可用参数或环境变量指定：`ZSEARCH_DIR`、`ZWIKI_DIR`、`IMLANG_DIR`、`ZSDCPP_DIR`、`ZSDCPP_MODELS`。

| id | 来源 | 通信 | 工具前缀 | 说明 |
| --- | --- | --- | --- | --- |
| `zsearch` | ZSearch-Studio `core/zsearch_mcp.py --stdio` | stdio | `mcp__zsearch__*` | 搜索、六爬虫桥、爬虫探测 |
| `zwiki` | zWiki-LF `wiki_mcp.py --stdio` | stdio | `mcp__zwiki__*` | Wiki 查询、提交、导入、RAG |
| `imlang` | Z.ImLang `imlang-mcp.exe --stdio` | stdio | `mcp__imlang__*` | 图片生成语言渲染、卡片、海报、图集、合成 |
| `zsd` | `tools/zsd_mcp_bridge.py` → `zsd_mcp.exe --stdio` | stdio | `mcp__zsd__*` | 扩散生图、图生图、模型列表 |

`zsd` 需要可用的模型包根目录（`<root>/<package>/zsd_model.json` 且引用的权重文件存在）。脚本检测不到可用模型根时会把 `zsd` 注册为 `enabled=false` 并提示设置 `ZSDCPP_MODELS` 后重跑；也可用 `--backend cpu|vulkan|cuda|auto` 指定服务变体。

## 3. 推理运行时后端（CPU / Vulkan / CUDA）

`runtime.backend` 支持 `auto / cpu / vulkan / cuda / vllm`（`auto` 顺序：cuda → vulkan → vllm → cpu），安装包内置 `runtime/llama/<cpu|vulkan|cuda>/` 三套运行时；可通过 `GET /api/runtime/backends` 查看探测结果，或 `hub_runtime_backends.py select <backend>` 选择。

## 4. 验证

- `python -X utf8 -m unittest tests.test_zseries_wiring -v`
- Hub 启动日志应出现 `mcp__zsearch__*`、`mcp__zwiki__*`、`mcp__imlang__*` 工具注册（`zsd` 在模型根就绪后同理）。
- Z-AgentChat 的 ZSearch 直连桥不需要改配置即可继续使用搜索与爬虫；Agent 模式默认开启（`agent_mode=1`）。