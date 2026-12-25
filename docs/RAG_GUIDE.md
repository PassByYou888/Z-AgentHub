# RAG 信息支持系统指南

Z-AgentHub 在智能体中枢之上内置了 **RAG（Retrieval-Augmented Generation，检索增强生成）信息支持子系统**：把 Word、PDF、HTML、Excel、PowerPoint、Markdown 等文档统一转换成 Markdown，按标题层级切块并写入本地知识库；回答问题时先检索资料、再把带编号的原文片段和问题一起交给模型，最终输出带 `[1]`、`[2]` 出处的答案。

- 文档转换优先使用微软开源的 **MarkItDown**（MIT 许可），未安装时自动回退到内置转换器，不装任何第三方包也能跑通 Markdown 与纯文本。
- 向量化走 OpenAI 兼容的 `/v1/embeddings` 接口，可直接由本机 GPU 上的 embedding 模型提供，也可接任意云端向量服务。
- 默认检索是 **BM25 关键词 + 向量余弦的混合评分**；向量后端不可用时自动降级为 BM25 并在返回结果里注明 `degraded` 原因。
- 同一套知识库同时服务于 HTTP API、OpenAI 兼容中转站、MCP Server、Agent 工具与命令行。

![RAG 报告页总览](images/rag-overview.jpg)

## 架构与数据流

```mermaid
flowchart LR
    DOC["Word / PDF / HTML / MD"] --> CONV["MarkItDown 转 Markdown"]
    CONV --> CHUNK["按标题层级切块 + 重叠"]
    CHUNK --> EMB["/v1/embeddings 向量化"]
    EMB --> STORE[".z_agenthub/rag 本地知识库"]
    Q["用户问题"] --> SEARCH["BM25 + 向量混合检索"]
    STORE --> SEARCH
    SEARCH --> CTX["带编号资料 + 引用列表"]
    CTX --> LLM["模型生成带引用回答"]
```

| 阶段 | 说明 | 主要函数 |
| --- | --- | --- |
| 摄取 | 文件或目录，按 sha 指纹去重 | `rag_ingest` |
| 转换 | MarkItDown 优先，内置转换器兜底 | `convert_to_markdown` |
| 切块 | 标题路径 + 相邻块重叠 | `chunk_markdown` |
| 向量化 | 批量调用 `/v1/embeddings`，归一化 | `EmbeddingClient` |
| 检索 | 混合评分、doc 过滤、阈值 | `RagIndex.search` |
| 生成 | 拼装带编号上下文并调用模型 | `build_answer_messages` |

## 文档转 Markdown：微软 MarkItDown

[MarkItDown](https://github.com/microsoft/markitdown) 是微软开源的一款文档转换工具（MIT 许可），可以把 Word、PDF、PowerPoint、Excel、HTML 等格式转换成 Markdown。Markdown 结构清晰、体积小、便于切块，是进入 RAG 知识库前最合适的中间格式。Z-AgentHub 的 RAG 子系统在摄取非 Markdown 文档时优先调用它。

```powershell
pip install "markitdown[all]"
```

| 输入格式 | 转换器 | 说明 |
| --- | --- | --- |
| `.md` / `.txt` | 直通 | 保留原文，直接切块 |
| `.docx` | MarkItDown | 段落与标题结构转 Markdown |
| `.pdf` | MarkItDown | 提取文本层并重建段落 |
| `.html` / `.htm` | MarkItDown | 去标签、保留标题层级 |
| `.xlsx` / `.pptx` | MarkItDown | 表格与幻灯片转 Markdown |
| 其他或未安装 | 内置回退 | 尽力提取纯文本，不报错 |

- 转换结果会落盘到知识库的 `converted/` 目录，方便人工复核。
- `POST /api/rag/convert` 与 `rag_convert_document` 工具可以只做转换、不写索引，适合先看 Markdown 再决定是否入库。
- MarkItDown 是外部可选依赖，不随本仓库分发；许可与归属见 [THIRD_PARTY_NOTICES](../THIRD_PARTY_NOTICES.md)。

## 配置

在 `z_agenthub.json` 中加入或修改 `rag` 段（示例文件 `z_agenthub.example.json` 默认关闭）：

```json
{
  "rag": {
    "enabled": true,
    "store_dir": ".z_agenthub/rag",
    "embed_backend_url": "http://127.0.0.1:1234/v1",
    "embed_model": "text-embedding-nomic-embed-text-v1.5",
    "chunk_size": 800,
    "chunk_overlap": 120,
    "top_k": 5,
    "alpha": 0.65,
    "hybrid": true,
    "allow_outside_workspace": true
  }
}
```

| 字段 | 默认值 | 说明 |
| --- | --- | --- |
| `enabled` | `false` | 是否启用 RAG 子系统 |
| `store_dir` | `.z_agenthub/rag` | 知识库目录，相对工作区或绝对路径 |
| `embed_backend_url` | 空 | OpenAI 兼容 `/v1` 基址；空则纯词法 |
| `embed_model` | `text-embedding-nomic-embed-text-v1.5` | 向量模型名 |
| `embed_mode` | `auto` | `auto` / `openai` / `hash`（离线降级） |
| `chunk_size` | `800` | 分块最大字符数（100–8000） |
| `chunk_overlap` | `120` | 相邻分块重叠字符数 |
| `top_k` | `5` | 默认返回条数（1–50） |
| `alpha` | `0.65` | 混合评分中的向量权重（0–1） |
| `hybrid` | `true` | 是否启用混合检索 |
| `allow_outside_workspace` | `false` | 是否允许摄取工作区之外的路径 |
| `use_markitdown` | `true` | 优先使用 MarkItDown，关闭则走内置转换器 |
| `max_context_chars` | `6000` | 拼进回答提示词的资料字符上限 |

环境变量 `Z_AGENTHUB_RAG_EMBED_BACKEND_URL`、`Z_AGENTHUB_RAG_EMBED_MODEL`、`Z_AGENTHUB_RAG_STORE_DIR` 可覆盖同名配置项；配置里显式写出的值优先。更换 embedding 模型或从哈希向量切到模型向量时，索引会拒绝混用不同向量空间并提示先调用 `/api/rag/reindex` 重建向量。

## 知识库存储布局

```text
.z_agenthub/rag/
  documents.json      # 文档清单：doc_id、标题、来源、标签、转换器
  chunks.jsonl        # 分块：chunk_id、doc_id、标题路径、正文、字符数
  embeddings.jsonl    # 向量：chunk_id 与浮点数组
  meta.json           # 模型、维度、模式、统计与文件指纹
  converted/*.md      # MarkItDown 转换后的 Markdown 原文
```

- 文档 ID 取内容 sha256 前 12 位（`doc_<12位>`），内容相同不会重复入库。
- 同一来源路径再次摄取会替换旧文档；目录摄取返回 `ingested` / `unchanged` 计数。
- 多个进程共用同一目录时，通过 `meta.json` 的文件指纹自动检测外部写入并重新加载。

## 切块与检索算法

**切块**：按 Markdown 标题层级切分为小节，每块保留「文档标题 › 一级标题 › 二级标题」形式的标题路径；超长小节再按段落、句子拆成不超过 `chunk_size` 的片段，相邻片段之间保留 `chunk_overlap` 字符的重叠上下文，避免答案被切断。

**分词**：英文按单词小写切分，中文按二元组（bigram）切分，再叠加编号与数字串，中英文混合查询都能命中。

**混合评分**：设向量余弦相似度为 $d$，BM25 原始分按本次候选最大值归一化为 $b_{norm}$，则

\[
score = \alpha \cdot d + (1 - \alpha) \cdot b_{norm}, \quad \alpha \in [0, 1]
\]

- `alpha = 0.65` 表示以语义向量为主、关键词为辅；`alpha = 1` 等价于纯向量检索（`retrieval_mode=dense`）；`hybrid=false` 为纯 BM25。
- 向量后端超时、报错或返回维度不一致时，本次查询自动降级为 BM25，响应中的 `degraded` 字段说明原因。

**问答**：`/api/rag/ask` 检索 top-k 个分块后拼成带 `[1]`…`[n]` 编号的资料段，附带引用列表交给 Hub 当前配置的模型，回答中的编号可直接对应到 `citations` 中的出处、标题路径与得分。

## 接口一览

### Hub HTTP API

| 方法与路径 | 所需角色 | 说明 |
| --- | --- | --- |
| `GET /api/rag/status` | viewer | 索引统计、embedding 探活、MarkItDown 版本 |
| `GET /api/rag/documents` | viewer | 列出全部文档 |
| `POST /api/rag/search` | viewer | 混合检索，可传 `top_k` / `alpha` / `doc_id` |
| `POST /api/rag/ingest` | operator | `path` 或 `text` 入库，可带 `title` / `tags` |
| `POST /api/rag/ask` | operator | 检索 + 模型生成带引用回答 |
| `POST /api/rag/convert` | operator | 只做文档转 Markdown 预览 |
| `POST /api/rag/reindex` | operator | 按当前配置重建全部向量 |
| `DELETE /api/rag/documents/{id}` | operator | 删除指定文档及其分块 |
| `POST /api/rag/reset` | admin | 清空整个知识库 |

### OpenAI 兼容中转站

| 方法与路径 | 说明 |
| --- | --- |
| `GET /v1/rag/status` | 返回同一知识库的状态摘要 |
| `POST /v1/rag/search` | 检索，供任意 HTTP 客户端调用 |
| `GET /health` | 启用 RAG 时附带 `rag` 统计字段 |

### MCP 与 Agent 工具

| 工具名 | 风险 | 说明 |
| --- | --- | --- |
| `rag_search` | read | 混合检索，返回带出处与标题路径的分块 |
| `rag_ingest` | write | 文档、目录或内联文本入库（MarkItDown 转换） |
| `rag_list_documents` | read | 列出知识库文档 |
| `rag_convert_document` | read | 只做文档转 Markdown，可保存 `.md` |

这些工具通过 Hub 的 `POST /mcp` JSON-RPC 端点、LingoFuse `tools` / `call` 接口与内置 Agent 主循环同时可见。Agent 在对话中会自主决定是否先检索资料再回答。

### 命令行 `src/rag_cli.py`

```powershell
python src/rag_cli.py --config z_agenthub.json status
python src/rag_cli.py --config z_agenthub.json convert report.pdf -o docs/report.md
python src/rag_cli.py --config z_agenthub.json ingest docs/handbook.docx --tags manual
python src/rag_cli.py --config z_agenthub.json search "混合检索的 alpha 含义" --top-k 3
python src/rag_cli.py --config z_agenthub.json ask "本地 GPU 在 RAG 中承担什么角色？"
python src/rag_cli.py --config z_agenthub.json docs
python src/rag_cli.py --config z_agenthub.json delete doc_xxxxxxxxxxxx
python src/rag_cli.py --config z_agenthub.json reindex
python src/rag_cli.py --config z_agenthub.json reset --yes
```

所有子命令支持 `--json` 输出原始 JSON。

### 调用示例（curl）

```bash
curl -s http://127.0.0.1:8765/api/rag/status -H "Authorization: Bearer <viewer-token>"

curl -s -X POST http://127.0.0.1:8765/api/rag/search \
  -H "Authorization: Bearer <viewer-token>" -H "Content-Type: application/json" \
  -d '{"query": "Word 文档怎样转成 Markdown", "top_k": 3}'

curl -s -X POST http://127.0.0.1:8765/api/rag/ingest \
  -H "Authorization: Bearer <operator-token>" -H "Content-Type: application/json" \
  -d '{"path": "demo/rag/sample_docs/03_markitdown_guide.pdf", "tags": ["markitdown"]}'
```

## 检索评测结果

评测脚本 `demo/rag/05_rag_eval_demo.py` 用 7 个问题、4 篇样例文档（Markdown / Word / PDF / HTML），对比不同切块大小与检索模式；命中判定为正确文档出现在 Top-k 中：

| 配置 | 块数 | Hit@1 | Hit@3 | MRR | KW@3 | avg_ms |
| --- | --- | --- | --- | --- | --- | --- |
| chunk=300 · hybrid α=0.65 | 14 | 1.000 | 1.000 | 1.000 | 1.000 | 30.45 |
| chunk=800 · hybrid α=0.65 | 13 | 1.000 | 1.000 | 1.000 | 1.000 | 24.36 |
| chunk=800 · BM25 only | 13 | 0.857 | 1.000 | 0.929 | 1.000 | 0.25 |
| chunk=800 · dense α=1.0 | 13 | 0.571 | 1.000 | 0.738 | 1.000 | 23.69 |

- `Hit@k`：正确文档进入前 k 条的问题占比；`MRR`：首个命中排名倒数的均值；`KW@3`：前 3 条文本覆盖期望关键词的占比。
- 混合检索在首条命中率上明显优于单独的词法或向量检索，且查询延迟仍在数十毫秒级。

![混合检索三种模式对比](images/rag-hybrid-search.jpg)

![检索评测汇总](images/rag-eval.jpg)

## Demo 套件

全部 Demo 位于 `demo/rag/`，样例文档由 `demo/rag/tools/make_sample_docs.py` 生成，逐项说明见 [demo/rag/README](../demo/rag/README.md)。

| 编号 | 脚本 | 展示内容 |
| --- | --- | --- |
| 01 | `01_markitdown_convert.py` | MarkItDown 转换 md / docx / pdf / html |
| 02 | `02_ingest_and_hybrid_search.py` | 入库、去重、三种检索模式对比 |
| 03 | `03_hub_rag_api_demo.py` | Hub `/api/rag/*` 全链路 |
| 04 | `04_deepseek_rag_qa_demo.py` | 中转站检索 + DeepSeek 带引用回答 |
| 05 | `05_rag_eval_demo.py` | 检索评测：Hit@1 / Hit@3 / MRR |
| 06 | `06_mcp_rag_tool_demo.py` | MCP JSON-RPC 调用 4 个 RAG 工具 |
| 07 | `07_agent_uses_rag_demo.py` | Agent 自主调用 `rag_search` 后回答 |
| 08 | `08_rag_report_html.py` | 生成一页式 HTML 报告 |

![DeepSeek 带引用回答](images/rag-deepseek-qa.jpg)

## 测试与验证

- 单元与集成测试：`python -X utf8 -m unittest discover -s tests`，共 154 项通过，其中 `tests/test_hub_rag.py` 33 项覆盖切块、混合评分、降级、去重、工具、Hub API 鉴权、中转站与跨实例刷新。
- 实测环境：本机 GPU 提供的 embedding 模型（768 维）+ 本地视觉语言模型生成 RAG 回答；DeepSeek 通过兼容中转站完成带引用问答与自主工具调用。

## 安全与边界

- 向量与文档默认只写在本机 `store_dir`；调用远程向量或对话服务时，会把命中的分块文本发送给该服务，请按数据敏感级别选择后端。
- 仓库不包含任何 API Key、令牌或模型权重；DeepSeek 等密钥通过环境变量或本地未入库配置注入。
- 摄取工作区之外的文件需显式开启 `allow_outside_workspace`；`POST /api/rag/ingest` 需要 operator 及以上角色，`reset` 需要 admin。
- 未安装 MarkItDown 时 PDF、Office 文档的转换质量会下降（回退为纯文本提取），生产环境建议安装 `markitdown[all]`。
- 评测数字来自 4 篇样例文档与 7 个问题的小规模回归集，用于比较检索模式差异，不代表任意语料上的效果承诺。