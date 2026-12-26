# RAG 信息支持系统指南

Z-AgentHub 在智能体中枢之上内置了 **RAG（Retrieval-Augmented Generation，检索增强生成）信息支持子系统**：把 Word、PDF、HTML、Excel、PowerPoint、Markdown 等文档统一转换成 Markdown，按标题层级切块并写入本地知识库；回答问题时先检索资料、再把带编号的原文片段和问题一起交给模型，最终输出带 `[1]`、`[2]` 出处的答案。

- 文档转换优先使用微软开源的 **MarkItDown**（MIT 许可），未安装时自动回退到内置转换器，不装任何第三方包也能跑通 Markdown 与纯文本。
- 向量化走 OpenAI 兼容的 `/v1/embeddings` 接口，可直接由本机 GPU 上的 embedding 模型提供，也可接任意云端向量服务。
- 默认检索是 **BM25 关键词 + 向量余弦的混合评分**；向量后端不可用时自动降级为 BM25 并在返回结果里注明 `degraded` 原因。
- 同一套知识库同时服务于 HTTP API、OpenAI 兼容中转站、MCP Server、Agent 工具与命令行。

![RAG 报告页总览（v3 双皮肤）](images/rag-ui/ragui-01-overview-light.png)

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
| 08 | `08_rag_report_html.py` | 生成 v3 双皮肤 HTML 实跑报告（五视图 + 筛选 / 复制） |

![DeepSeek 带引用回答](images/rag-deepseek-qa.jpg)

## Weaver 知识织机（文档入口 + Wiki 桥）

Weaver 把 RAG 从「命令行/接口 ability」补齐为「看得到、点得动、能长期用」的文档工作台：浏览器里拖拽或选择文件上传、填写本地路径摄取、在线检索与问答、查看转换后的 Markdown 正文；同时作为 RAG 与 zWiki-LF 的桥，支持 Wiki 页面同步进 RAG，也支持把 RAG 文档提交回 Wiki 审核队列。

### 数据流

```text
浏览器（控制台「知识织机」）/ weaver_cli / curl
        │ 上传文件（multipart 之外的 JSON base64，或纯文本 content）或本地路径
        ▼
src/hub_weaver.py ──安全文件名──▶ .z_agenthub/rag/uploads/
        │ MarkItDown（Word/PDF/HTML/Excel/PPT…）或 Markdown passthrough
        ▼
hub_rag 切块 → 向量化 → 写入 RAG（documents / chunks / embeddings / converted/*.md）
        │
        ├─ 检索 / 带引用问答（/api/rag/search、/api/rag/ask）
        └─ Wiki 桥：GET 拉取 zWiki-LF 页面 → 写入 RAG；或把 RAG 文档 POST 到 Wiki 审核队列
```

### 配置

在 `z_agenthub.json` 的 `rag` 段下新增 `weaver` 子对象（`z_agenthub.example.json` 已给出默认值）：

```json
{
  "rag": {
    "weaver": {
      "upload_max_bytes": 16777216,
      "wiki_enabled": false,
      "wiki_base_url": "",
      "wiki_token": "",
      "wiki_timeout_s": 10,
      "wiki_category": "z-agenthub"
    }
  }
}
```

| 字段 | 默认值 | 说明 |
| --- | --- | --- |
| `upload_max_bytes` | `16777216` | 上传上限（字节），受 `rag.max_file_bytes` 钳制 |
| `wiki_enabled` | `false` | 是否启用 Wiki 桥与 Wiki 工具 |
| `wiki_base_url` | 空 | zWiki-LF 基址，如 `http://127.0.0.1:8790` |
| `wiki_token` | 空 | `X-Wiki-Token`，支持 `env:变量名`，未设可留空 |
| `wiki_timeout_s` | `10` | 访问 Wiki 的超时（秒） |
| `wiki_category` | `z-agenthub` | 提交到 Wiki 时的默认分类 |

同时兼容把上述键直接平铺在 `rag` 段的写法。HTTP 上传路由 `POST /api/rag/upload` 的请求体上限单独放宽到 24 MB，其他路由仍为 2 MB；超限返回 413 并主动关闭连接。

### 存储布局（在 RAG 目录之上新增）

```text
.z_agenthub/rag/
  uploads/            # Weaver 上传的原始文件（按安全文件名原子写入，重名替换）
  wiki_sync.json      # Wiki 同步状态：slug → {hash, doc_id, title, synced_at}
  converted/*.md      # 原有目录；Weaver 上传的文档也在这里保留转换后的 Markdown
```

- 上传文件名取 basename，非法字符折叠为 `_`；内容相同由 RAG 的 sha 指纹去重，同一来源路径再次上传会替换旧文档。
- Wiki 同步按页面内容 sha256 判断：未变化的页面直接跳过；`full=true` 时强制重建。同步后的文档标签自动带 `wiki` 及页面分类/标签，来源记为 `wiki:<slug>`。

### Hub HTTP API

| 方法与路径 | 所需角色 | 说明 |
| --- | --- | --- |
| `GET /api/weaver/status?probe=1` | viewer | Weaver 状态、上传上限、RAG 与 Wiki 统计 |
| `POST /api/rag/upload` | operator | 上传并入库，JSON 见下；返回 doc_id、转换器等 |
| `POST /api/rag/ingest` | operator | 既有接口；`path` 传本地路径可直接转 Markdown 入库 |
| `GET /api/rag/documents/<doc_id>?max_chars=` | viewer | 文档详情与 Markdown 正文，上限 50000 字符 |
| `POST /api/weaver/wiki/sync` | operator | Wiki 同步进 RAG，可传 full/category/max_pages |
| `GET /api/weaver/wiki/search?q=...&limit=...` | viewer | 在 Wiki 中实时搜索，不经过向量索引 |
| `GET /api/weaver/wiki/get?slug=...` | viewer | 读取 Wiki 页面完整内容 |
| `POST /api/weaver/wiki/submit` | operator | 提交 `doc_id` 或 `title`+`content` 到 Wiki 审核队列 |

上传请求体字段：`filename`、`content_base64`（或纯文本用 `content`）、可选 `title` 与 `tags`；响应含 `doc_id`、`converter`、`chunk_count`、`tags`、`upload{filename,bytes,replaced}`。

上传示例：

```powershell
curl.exe -X POST http://127.0.0.1:19200/api/rag/upload `
  -H "Authorization: Bearer <operator-token>" -H "Content-Type: application/json" `
  --data-binary "@upload.json"
```

其中 `upload.json` 为 `{"filename":"制度.docx","content_base64":"<base64>","tags":["制度"]}`。

### 命令行 `src/weaver_cli.py`

`weaver_cli.py` 是面向 Weaver 的独立命令行客户端（标准库，JSON over HTTP），默认读取 `Z_AGENTHUB_URL`（缺省 `http://127.0.0.1:19200`）与 `Z_AGENTHUB_TOKEN`，所有子命令输出 pretty JSON，`ok=false` 时退出码为 1：

```powershell
python -X utf8 src/weaver_cli.py status [--no-probe]
python -X utf8 src/weaver_cli.py upload 制度.docx --title "差旅制度" --tags "制度,差旅"
python -X utf8 src/weaver_cli.py ingest-path ./docs --tags "资料"
python -X utf8 src/weaver_cli.py convert 制度.docx
python -X utf8 src/weaver_cli.py search "住宿标准" --top-k 3
python -X utf8 src/weaver_cli.py ask "去上海出差住宿标准是多少？"
python -X utf8 src/weaver_cli.py docs
python -X utf8 src/weaver_cli.py show <doc_id> --max-chars 2000
python -X utf8 src/weaver_cli.py delete <doc_id>
python -X utf8 src/weaver_cli.py wiki status
python -X utf8 src/weaver_cli.py wiki sync [--full] [--category z-agenthub] [--max-pages 50]
python -X utf8 src/weaver_cli.py wiki search "值班"
python -X utf8 src/weaver_cli.py wiki get 术语表
python -X utf8 src/weaver_cli.py wiki submit <doc_id> [--category z-agenthub]
python -X utf8 src/weaver_cli.py wiki submit-text "标题" --content "正文 Markdown" [--category z-agenthub]
```

### 控制台界面「知识织机」

Hub 控制台的左侧导航新增「知识织机」视图（`src/console_assets/index.html` + `app.js` + `styles.css`，事件全部原生绑定、无内联脚本/样式，满足 CSP）：

- **状态卡**：RAG 文档/分块/向量数、上传上限、Wiki 连接状态与页面统计。
- **拖拽/点选上传**：把文件拖进虚线区域或点击选择（支持多选），填写标题与逗号分隔标签后一键入库，逐文件显示入库结果（doc_id、转换器、分块数）；同一区域也可粘贴本地路径让 Hub 直接摄取。
- **在线问答与检索**：输入问题，点「问答」返回带引用回答，点「检索」只列命中分块；显示引用来源、标题路径与得分。
- **Wiki 面板**：同步 Wiki（增量/全量）、实时搜索 Wiki、查看 Wiki 状态。
- **文档列表与详情**：按关键词过滤，查看 Markdown 正文，可「提交到 Wiki 审核」或删除（删除为不可逆操作，界面会二次确认）。

### 与 zWiki-LF 相辅相成

两套体系可独立运行，也可互相供给：

| 方向 | 方式 | 用途 |
| --- | --- | --- |
| Wiki → RAG | `POST /api/weaver/wiki/sync`、CLI、控制台 | 页面织进 RAG，参与检索与带引用问答 |
| Wiki 实时检索 | `GET /api/weaver/wiki/search`、CLI | 不经过向量库，直接查 Wiki |
| RAG → Wiki | `POST /api/weaver/wiki/submit`、CLI、控制台 | 提交到 Wiki 审核队列，按 doc_id 去重 |
| Agent / MCP 工具 | `wiki_search`、`wiki_get`、`wiki_submit` | 智能体自主搜索/读取或提交审核 |

Wiki 侧的审核接口、页面 API 与权限说明见 zWiki-LF 仓库文档；Weaver 只通过 HTTP API 交互，不直接读写 Wiki 数据库。

### Weaver Demo 套件（`demo/weaver/`）

| 编号 | 脚本 | 场景 | 说明 |
| --- | --- | --- | --- |
| 01 | `01_smart_customer_service.py` | 智能客服 | 退换货、物流签收、发票 FAQ 带引用问答与拒答边界 |
| 02 | `02_enterprise_advisor.py` | 企业咨询 | HTML/Word 制度文档转换；差旅报销、合同用印问答 |
| 03 | `03_business_service.py` | 业务办理 | 企业开办一件事、员工社保参保办事指南问答 |
| 04 | `04_wiki_bridge_demo.py` | Wiki 互联 | Wiki 增量同步、实时搜索、Wiki 知识问答、RAG → Wiki 审核队列回写 |

写法与参数见 `demo/weaver/README.md`。4 个脚本共用 `_common.py`（`WeaverClient` + `run_scenario`），支持 `--search-only`；场景 04 另有 `--query`、`--search-wiki`、`--full`、`--submit-sample`。

### 测试

- `tests/test_hub_weaver.py` 共 21 项：安全文件名与配置解析、上传/替换/Word 转换/Base64/参数校验/本地路径、Wiki 状态/同步增量与更新/全量/分类/搜索/读取/提交与令牌错误、HTTP API 角色与 404、24 MB 上传路由放宽与其他路由 2 MB 限制、reload 后 Weaver 存活、CLI 子进程端到端。
- 实机验证：4 个 Demo 均通过运行中的 Hub 实跑；`weaver_cli.py` 的 `status / docs / search / show / wiki status / wiki sync / wiki search / wiki get` 已实测；MCP `tools/list` 与 `tools/call wiki_search` 已实测；控制台静态资源可访问并通过 DOM id 一致性校验。

## 实跑报告页（v3 双皮肤）

`demo/rag/08_rag_report_html.py` 把一次真实 RAG 调用渲染成单文件 HTML 报告：样式与脚本在生成时内联，无外部请求，可直接用浏览器打开或归档。页面按控制台 v3 设计系统重构，与 [DESIGN](DESIGN.md) 共用同一套语义令牌：

- **设计文件独立存放**：`demo/rag/report_assets/` 下的 `report.html`（页面骨架）、`report.tokens.css`（浅 / 深两套语义令牌）、`report.css`（组件层，令牌块之外零裸色值、零像素字号）、`report.js`（主题、视图、筛选、复制）。生成器只做数据采集与转义渲染，数据占位符单趟替换，文档内容不会被二次替换。
- **五个视图**：总览（指标条 + 检索配置 + 本次实跑记录 + 六步链路瓦片）、检索命中（逐问前 3 条、dense / bm25 分值拆解与相对相关度条）、引用问答（回答卡 + 引用列表 + 一键复制回答）、知识库文档（标题 / 来源 / 转换器 / 分块元数据 + 实时筛选与空态）、链路与口径（接口清单、评分公式、数据来源与脱敏约定）。
- **交互**：侧栏切换视图并同步 `#search` / `#answer` / `#docs` / `#pipeline` 等 hash；页面内 `data-goto` 快捷按钮从总览直达检索、问答、文档；浅 / 深皮肤切换写入 `localStorage`（`zah-rag-report-theme`），不提供跟随系统，`?theme=dark#docs` 可深链到指定皮肤与视图；文档筛选即时过滤并显示「匹配 x / 共 n 篇」，无结果给出清空入口；复制回答优先用 Clipboard API，失败自动回退并在按钮旁提示。
- **响应式**：≤1100px 面板与链路瓦片降列（6 → 3 列），≤900px 侧栏变为顶部导航、指标条表格化，≤640px 文档卡纵向排列、链路瓦片 2 列；390×844 实测无横向溢出。
- **脱敏**：报告不渲染令牌、本机绝对路径、内网地址与向量存储目录，文档来源仅保留仓库相对路径；接口地址只写路径（如 `POST /api/rag/search`），不写主机与端口。
- **验收**：`ui_audit.py scan` 对 `report_assets/` 违规裸值 0 处；`ui_audit.py contrast --strict` 54 组关键配色（27 对 × 双皮肤）全部达标；Edge DevTools 交互走查 14 项全过（皮肤切换与持久化、方向键切换、视图与 hash 同步、总览快捷跳转、文档筛选与空态、复制回答、4 档宽度 × 5 视图无横向溢出、深链）；14 张真实截图位于 `docs/images/rag-ui/`。

![RAG 实跑报告总览（浅色）](images/rag-ui/ragui-01-overview-light.png)

![RAG 实跑报告总览（深色）](images/rag-ui/ragui-02-overview-dark.png)

![RAG 实跑报告检索命中（浅色）](images/rag-ui/ragui-03-search-light.png)

![RAG 实跑报告检索命中（深色）](images/rag-ui/ragui-04-search-dark.png)

![RAG 实跑报告引用问答（浅色）](images/rag-ui/ragui-05-answer-light.png)

![RAG 实跑报告知识库文档（浅色）](images/rag-ui/ragui-07-docs-light.png)

![RAG 实跑报告链路与口径（浅色）](images/rag-ui/ragui-09-pipeline-light.png)

![手机窄屏总览（浅色）](images/rag-ui/ragui-11-mobile-overview-light.png)

![手机窄屏引用问答（深色）](images/rag-ui/ragui-13-mobile-answer-dark.png)

## 测试与验证

- 单元与集成测试：`python -X utf8 -m unittest discover -s tests`，全量 268 项；其中 `tests/test_hub_rag.py` 33 项覆盖切块、混合评分、降级、去重、工具、Hub API 鉴权、中转站与跨实例刷新，`tests/test_rag_report_ui.py` 15 项覆盖报告设计文件、双皮肤令牌、五视图结构、Markdown 转义与脱敏口径。
- 备注：全量套件在本机（同时具备 CUDA 的 GPU 环境）有 1 项 `test_vulkan_backend_and_bundled_runtime` 因运行时探测返回 `cuda` 而失败，属于运行时后端子系统的环境差异，与 RAG 模块无关。
- 实测环境：本机 GPU 提供的 embedding 模型（768 维）+ 本地视觉语言模型生成 RAG 回答；DeepSeek 通过兼容中转站完成带引用问答与自主工具调用。报告页实跑使用隔离工作区与独立 RAG 索引的临时 Hub（4 篇样例文档：4 文档 / 13 分块 / 768 维 / 13 向量），3 个问题各 3 条命中、1 次带 3 条引用的问答。

## 安全与边界

- 向量与文档默认只写在本机 `store_dir`；调用远程向量或对话服务时，会把命中的分块文本发送给该服务，请按数据敏感级别选择后端。
- 仓库不包含任何 API Key、令牌或模型权重；DeepSeek 等密钥通过环境变量或本地未入库配置注入。
- 摄取工作区之外的文件需显式开启 `allow_outside_workspace`；`POST /api/rag/ingest` 需要 operator 及以上角色，`reset` 需要 admin。
- 未安装 MarkItDown 时 PDF、Office 文档的转换质量会下降（回退为纯文本提取），生产环境建议安装 `markitdown[all]`。
- 评测数字来自 4 篇样例文档与 7 个问题的小规模回归集，用于比较检索模式差异，不代表任意语料上的效果承诺。
## 架构图与运行截图

以下图片位于 `docs/images/weaver/`，由确定性 SVG 渲染与真实控制台页面截取（2026-12-26 本机实测）：

- `01-weaver-architecture.png`：Weaver 知识织机总体体系结构（入口层 → Hub 路由与鉴权 → Weaver 核心 / RAG 转换检索 / Wiki 桥 → 本地 RAG 存储 → 模型与协同服务）。
- `02-rag-wiki-cooperation.png`：RAG / Weaver 与 zWiki-LF 相辅相成关系（Wiki → RAG 增量同步、Wiki 实时查询、RAG → Wiki 回写审核、Agent/MCP 工具直达）。
- `03-console-overview.png`：控制台「知识织机」运行界面（状态卡、上传与本地路径摄取、Wiki 互联面板、检索问答入口）。
- `04-console-rag-qa.png`：真实 RAG 问答运行截图（问题“员工出差上海住宿标准是多少？”，回答带 [1] 引用与检索来源分块）。
- `05-console-doc-detail.png`：已入库文档的 Markdown 详情弹层（转换后的正文与 doc_id 元信息）。

SVG 源文件与 PNG 位于同一目录，可用 Edge headless 重新渲染。
