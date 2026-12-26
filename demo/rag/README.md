# Z-AgentHub RAG Demo 套件

本目录是 Z-AgentHub RAG 信息支持子系统的可复现演示，共 8 个 Demo，按“转换 → 入库检索 → Hub API → DeepSeek 问答 → 评测 → MCP 工具 → Agent 自主调用 → 一页式报告”递进。全部脚本只依赖 Python 标准库；涉及真实模型、真实 GPU embedding 与服务端口的步骤会明确提示依赖与降级方式。

系统设计与接口说明见 [docs/RAG_GUIDE.md](../../docs/RAG_GUIDE.md)。

## 目录

| 文件 | 作用 |
| --- | --- |
| `_common.py` | 公共工具：HTTP JSON、令牌读取、配置加载、终端输出 |
| `01`–`08_*.py` | 8 个可独立运行的 Demo |
| `eval_questions.json` | 评测集：7 个问题、期望命中文档与关键词 |
| `sample_docs/` | 4 篇样例文档：Markdown、Word、PDF、HTML |
| `tools/make_sample_docs.py` | 重新生成样例文档（含真实 DOCX 与 PDF 字节） |

## 环境准备

```powershell
# 1) 可选但推荐：安装微软开源 MarkItDown（Word / PDF / HTML 转 Markdown）
pip install "markitdown[all]"

# 2) 复制配置并启用 rag 段（z_agenthub.example.json 默认 enabled=false）
Copy-Item z_agenthub.example.json z_agenthub.json

# 3) 启动服务（Demo 03 / 06 / 07 / 08 需要）
python src/hub_server.py --config z_agenthub.json --host 127.0.0.1 --port 19200
python src/relay_server.py --hub-config z_agenthub.json --port 19100
```

- 不装 MarkItDown 也能运行：转换会回退到内置转换器，但 PDF / Office 文档只能提取纯文本。
- 不配置 `embed_backend_url` 时自动使用内置哈希向量（`embed_mode=hash`），可离线跑通全部本地 Demo；配置任意 OpenAI 兼容 `/v1/embeddings`（如本机 GPU 上的 embedding 模型）即可获得语义检索效果。
- 令牌读取顺序：`Z_AGENTHUB_TOKEN` 环境变量 → `z_agenthub.json` 中的字面量令牌，也可以用 `--token` 显式传入。请勿把真实令牌提交到仓库。
- 可用环境变量覆盖默认地址：`Z_AGENTHUB_HUB_URL`、`Z_AGENTHUB_RELAY_URL`、`Z_AGENTHUB_MODEL`。

## Demo 清单

| 编号 | 命令 | 展示内容 | 依赖 |
| --- | --- | --- | --- |
| 01 | `python demo/rag/01_markitdown_convert.py` | MarkItDown 把 md/docx/pdf/html 转成 Markdown | 本地，无需服务 |
| 02 | `python demo/rag/02_ingest_and_hybrid_search.py` | 入库、去重、hybrid/BM25/dense 三模式对比 | 本地 + embedding |
| 03 | `python demo/rag/03_hub_rag_api_demo.py` | Hub `/api/rag/*`：状态、入库、转换、检索、问答 | Hub 服务在运行 |
| 04 | `python demo/rag/04_deepseek_rag_qa_demo.py` | 中转站检索 + DeepSeek 生成带引用回答 | Relay + DeepSeek |
| 05 | `python demo/rag/05_rag_eval_demo.py` | 4 组配置的 Hit@1 / Hit@3 / MRR 评测 | 本地 + embedding |
| 06 | `python demo/rag/06_mcp_rag_tool_demo.py` | 经 MCP 端点调用 4 个 `rag_*` 工具 | Hub 服务在运行 |
| 07 | `python demo/rag/07_agent_uses_rag_demo.py` | Agent 自主调用 `rag_search` 再作答 | Relay + 工具调用模型 |
| 08 | `python demo/rag/08_rag_report_html.py` | 生成 v3 双皮肤 HTML 实跑报告（五视图、筛选、复制、深链） | Hub 服务在运行 |

### Demo 01 · MarkItDown 文档转 Markdown

- 逐一把 `sample_docs/` 中的 `.md`、`.docx`、`.pdf`、`.html` 转成 Markdown，打印转换器、耗时与正文预览。
- 结果写入 `.z_agenthub/demo-rag-output/converted/*.md`，可直接人工复核或交给 `rag_ingest` 入库。
- 未安装 MarkItDown 时自动切换内置转换器，并在输出中注明。

### Demo 02 · 入库与混合检索对比

- 在独立目录 `.z_agenthub/demo-rag-store` 建索引：摄取 4 篇样例文档 → 再次摄取验证去重（`unchanged=4`）。
- 对同一问题分别用 `hybrid α=0.65`、`BM25 only`、`dense α=1.0` 检索并打印得分构成（`dense` 与 `bm25` 分量）。
- 参数：`--keep` 保留 demo 索引，`--hash` 强制离线哈希向量。

### Demo 03 · Hub RAG API 全链路

- 依次调用 `GET /api/rag/status`、`POST /api/rag/ingest`（目录）、`GET /api/rag/documents`、`POST /api/rag/convert`、`POST /api/rag/search`、`POST /api/rag/ask`。
- `/api/rag/ask` 由 Hub 当前配置的模型生成带 `[n]` 引用的回答，并列出 `citations`。
- 参数：`--hub`、`--token`、`--question`、`--clean`（结束后删除本次入库的样例文档）。

### Demo 04 · DeepSeek 带引用问答

- 先 `POST /v1/rag/search` 取回 top-k 资料，再按带编号资料的提示词调用 `POST /v1/chat/completions`（默认模型 `deepseek/deepseek-flash`，经中转站转发）。
- 打印检索候选、模型名、token 用量、完整回答与引用出处；回答中 `[1]`、`[2]` 与引用列表一一对应。
- 参数：`--relay`、`--model`、`--token`、`--top-k`、`--question`（可重复传入多个问题）。
- 提示：该 Demo 会消耗 DeepSeek 额度，建议一次只问 1–2 个问题。

### Demo 05 · 检索效果量化评测

- 对 `eval_questions.json` 的 7 个问题跑 4 组配置：`chunk=300 hybrid`、`chunk=800 hybrid`、`chunk=800 BM25 only`、`chunk=800 dense`。
- 输出每组 Hit@1 / Hit@3 / MRR / KW@3 / 平均耗时与最佳配置逐题明细，结果写入 `.z_agenthub/demo-rag-eval/result.json`。
- 参数：`--hash`、`--top-k`（默认 3）。

### Demo 06 · MCP 端点调用 RAG 工具

- 通过 `POST /mcp` 走 MCP JSON-RPC：`initialize` → `tools/list` → `tools/call`。
- 依次调用 `rag_list_documents`、`rag_search`、`rag_ingest`（内联 Markdown）、`rag_convert_document`，验证 Agent 之外的协议出口同样可用。
- 参数：`--hub`、`--token`。

### Demo 07 · Agent 自主调用 RAG 工具

- 调用中转站 `/v1/chat/completions` 并带上 `rag_search` 工具定义，让模型自行决定是否检索。
- 返回的 `tool_trace` 记录了工具调用参数、耗时与观察结果，随后模型基于检索资料作答。
- 参数：`--relay`、`--model`、`--token`、`--question`。需要支持工具调用的模型。

### Demo 08 · HTML 实跑报告（v3 双皮肤）

- 汇总知识库状态、样例文档清单、3 个检索问题、1 个 RAG 问答与端到端链路，生成可直接用浏览器打开的单文件报告 `.z_agenthub/rag-demo-report.html`；样式与脚本生成时内联，无外部请求。
- 页面按控制台 v3 设计系统重构，设计文件在 `demo/rag/report_assets/`：

| 文件 | 作用 |
| --- | --- |
| `report.html` | 页面骨架：侧栏、顶栏、主题切换、占位符 |
| `report.tokens.css` | 浅 / 深两套语义令牌，与 `DESIGN.md` 同值 |
| `report.css` | 组件层：面板、指标条、命中卡、文档卡、链路瓦片 |
| `report.js` | 主题持久化、视图与 hash、文档筛选、复制回答 |

- 五个视图：总览 / 检索命中 / 引用问答 / 知识库文档 / 链路与口径；侧栏点击或 URL hash（`#search`、`#answer`、`#docs`、`#pipeline`）直达，`?theme=dark` 预选深色皮肤（截图与深链预览用）。
- 契约：`render(payload)` 只读白名单字段，不渲染令牌、本机绝对路径、内网地址与向量存储目录；模型回答经 `md_lite()` 先转义再渲染 **粗体**、`代码`、列表与代码块。
- 视觉与交互验收：`ui_audit.py scan` 违规 0 处；`ui_audit.py contrast --strict` 54 组配色通过；Edge DevTools 走查 14 项通过（含 390×844 无横向溢出）；截图见 `docs/images/rag-ui/`；单测 `tests/test_rag_report_ui.py` 15 项。
- 参数：`--hub`、`--token`、`--out`、`--no-ask`（跳过问答，只展示检索）、`--ask-timeout`。

## 样例文档

`sample_docs/` 的 4 篇文档由 `tools/make_sample_docs.py` 生成，主题分别是：RAG 简介（Markdown）、本地 GPU 能力说明（Word）、文档转 Markdown 指南（PDF）、RAG 常见问题（HTML）。需要重新生成时运行：

```powershell
python demo/rag/tools/make_sample_docs.py
```

其中 DOCX 由标准库 `zipfile` 写出的最小 WordprocessingML 构成，PDF 由内置极简 PDF 写入器生成（含真实文本层与中文内容），HTML 为普通静态页。

## 常见问题

- **端口冲突 / 连接失败**：Demo 03、06、07、08 需要对应服务已启动；用 `--hub` / `--relay` 指向实际地址。
- **回答没有引用编号**：检查模型是否遵循提示词，或把 `top_k` 调大；引用列表以 `citations` 字段为准。
- **degraded 字段非空**：说明本次查询向量后端不可用，已自动降级为 BM25，不影响返回结构。
- **embedding 模型换了**：先运行 `POST /api/rag/reindex` 或 `python src/rag_cli.py --config z_agenthub.json reindex` 重建向量。