# AI 搜索子系统指南

Z-AgentHub 在智能体中枢之上内置了 **AI 搜索（Z-AgentHub Search）子系统**：一套完全自研、零第三方依赖的聚合搜索与深度检索能力。它把多个搜索引擎插件（必应、360、夸克、百度、DuckDuckGo、GitHub、arXiv、Hacker News、Stack Overflow、LimeTorrents 磁力、通用磁力镜像扫描）集中在一个引擎里并发调用，用 AI 改写检索式做多路召回，再**一边搜一边爬**：抓取命中网页、抽取正文、分块、排序，最后交给本地或云端模型生成带 `[1]`、`[2]` 引用的回答。

- **自研插件体系**：所有插件位于 `src/search_plugins/`，只依赖 Python 标准库（`urllib` + 正则解析），不引入任何第三方爬虫或搜索 SDK。
- **多引擎聚合**：一次查询并发请求多个引擎，按归一化 URL 去重（忽略 http/https 与 `www.` 差异），用 RRF（Reciprocal Rank Fusion，k=60）融合排名；单个引擎失败只记录在 `errors`，不影响其他引擎。
- **AI 查询改写**：规则改写（关键词拆分、同义词、`filetype:`、中英互译）与本地 LLM 改写（同义替换、中性化表述、拆词、多语言）双模式，让同一诉求以多种表达多路召回。
- **一边搜一边爬**：内置 HTML 正文抽取器、段落感知分块器、中文 bigram + 英文词 BM25 排序，可选叠加本地 embedding 余弦相似度。
- **指定站点深搜**：`site:` 运算符 + `sitemap.xml` / `robots.txt` + 首页同域链接三路发现候选 URL，再按页预算抓取排序作答。
- **用户反馈**：记录“想找的是信息 / 文档 / 文件 / 其他”与评分、评语，沉淀为可统计的反馈日志。
- **一套内核，多种出口**：Hub HTTP API `/api/search/*`、Relay 网关 `/v1/search*`、7 个 Agent / MCP 工具、命令行 `src/search_cli.py`、8 个可实跑 Demo。

![AI 搜索多引擎聚合实跑](images/search-multi-engine.jpg)

## 架构与数据流

```mermaid
flowchart LR
    Q["用户需求"] --> RW["AI 查询改写<br/>规则 / 本地 LLM"]
    RW --> AGG["多引擎并发召回<br/>必应 · 360 · 夸克 · 百度 · API 源 · 磁力"]
    AGG --> FUSE["URL 去重 + RRF 融合"]
    FUSE --> FETCH["抓取 Top-N 网页<br/>SSRF 防护 · 编码识别"]
    FETCH --> CHUNK["正文抽取 → 分块"]
    CHUNK --> RANK["BM25 + 可选向量重排"]
    RANK --> CTX["带编号资料 + citations"]
    CTX --> LLM["模型生成带引用回答"]
    SITE["指定站点"] --> DISC["site: + sitemap + 站内链接"]
    DISC --> FETCH
```

| 阶段 | 说明 | 主要入口 |
| --- | --- | --- |
| 改写 | 规则或 LLM 生成互补检索式 | `SearchEngine.rewrite_queries` |
| 召回 | 每插件并发执行，限并发 8 | `SearchEngine.search` |
| 融合 | URL 归一化去重 + RRF | `_rrf_fuse` |
| 抓取 | 并发抓取、重定向、TLS 回退 | `SearchEngine.crawl` |
| 抽取 | `HTMLParser` 去脚本/样式/导航 | `extract_page` |
| 排序 | 分块 BM25，可混合向量 | `chunk_text`、`rank_chunks` |
| 作答 | 编号资料 + 引用约束 | `build_answer_messages` |
| 站内 | 三路候选发现 + 按需多跳 | `SearchEngine.site_search` |

## 自研搜索插件

插件基类 `SearchPlugin` 位于 `src/search_plugins/__init__.py`，每个插件声明 `name`、`kind`（`web` / `api` / `magnet`）、`region`、`description`、`homepage`、`verified`，并实现 `search(query, limit, fetcher, options)` 返回统一结构的结果（`title`、`url`、`snippet`、`engine`、`kind`、`rank`，磁力另有 `magnet`、`infohash`、`size`、`seeds`、`leechers`）。新增引擎只需继承基类并加入 `builtin_plugins()` 列表。

| 插件名 | 类型 | 数据来源 | 备注 |
| --- | --- | --- | --- |
| `bing` | web | 必应结果页 `li.b_algo` | 实测可用，可配 `bing_host` |
| `so360` | web | 360 搜索 `li.res-list` | 实测可用，取 `data-mdurl` 真实地址 |
| `quark` | web | 夸克移动结果页 `div.qk-card` | 实测可用，可配 `quark_base` |
| `baidu` | web | 百度结果页 `div.result.c-container` | 优先取 `mu` 属性真实地址 |
| `duckduckgo` | web | DuckDuckGo HTML 版 | 解析 `uddg` 跳转还原真实地址 |
| `github` | api | GitHub REST 搜索 API | 可用 `github_token` 提高配额 |
| `arxiv` | api | arXiv Atom API | 论文标题、摘要、作者 |
| `hackernews` | api | Algolia HN Search API | 技术社区讨论 |
| `stackoverflow` | api | StackExchange API | 编程问答，分数与采纳状态 |
| `limetorrents` | magnet | 结果表 + 详情页 | 提取 `magnet` 链接与 infohash |
| `magnet_meta` | magnet | 可配置镜像列表 | 扫描结果页里的原始磁力链接 |

- **百度安全验证**：无 Cookie 的百度经常返回“安全验证”页。插件会识别验证特征并抛出明确错误，提示在 `search.baidu_cookie` 或环境变量 `Z_AGENTHUB_BAIDU_COOKIE` 填入浏览器 Cookie；建议把百度当作可选增强，默认引擎用必应、360、夸克。
- **可选镜像**：`magnet_meta` 的镜像来自 `search.magnet_mirrors`；某个镜像超时或改版只会让它自己报错，其他插件照常返回。
- **实测可做与受限**（建设当日网络环境）：必应、360、夸克、LimeTorrents、GitHub / arXiv / HN / Stack Overflow 接口可达；百度无 Cookie 基本命中安全验证；DuckDuckGo 与部分磁力镜像会超时。网络环境变化后可以直接用 `search_cli.py status` 与 `demo/search/01_plugins_catalog.py` 复验。

![11 个自研搜索插件目录](images/search-plugins.jpg)

## 配置

在 `z_agenthub.json` 中加入或修改 `search` 段（示例文件 `z_agenthub.example.json` 默认 `enabled:false`）：

```json
{
  "search": {
    "enabled": true,
    "store_dir": ".z_agenthub/search",
    "default_engines": ["bing", "so360", "quark"],
    "disabled_plugins": [],
    "max_results_per_engine": 10,
    "fetch_top_n": 4,
    "fetch_timeout_s": 20,
    "max_variants": 3,
    "chunk_size": 700,
    "chunk_overlap": 80,
    "allow_private_net": false,
    "llm": { "base_url": "http://127.0.0.1:1234/v1", "model": "qwen3-4b-instruct-2507", "timeout_s": 180 },
    "embed": { "base_url": "http://127.0.0.1:1234/v1", "model": "text-embedding-nomic-embed-text-v1.5", "weight": 0.3 }
  }
}
```

| 字段 | 默认值 | 说明 |
| --- | --- | --- |
| `enabled` | `false` | 是否启用 AI 搜索子系统 |
| `store_dir` | `.z_agenthub/search` | 会话与反馈存储目录 |
| `default_engines` | `["bing","so360","quark"]` | 未指定引擎时使用 |
| `disabled_plugins` | `[]` | 要跳过的插件名 |
| `timeout_s` | `20` | 引擎请求超时秒数（3–120） |
| `fetch_timeout_s` | `20` | 网页抓取超时秒数（3–120） |
| `max_results_per_engine` | `10` | 每引擎每路召回条数（1–30） |
| `fetch_top_n` | `4` | AI 搜索默认抓取网页数（0–10） |
| `max_page_bytes` | `1500000` | 单页最大读取字节数 |
| `max_chars_per_page` | `6000` | 单页正文保留字符数 |
| `min_chars` | `120` | 正文少于该值视为过短并跳过 |
| `max_variants` | `3` | 查询改写最多保留检索式数（1–6） |
| `chunk_size` | `700` | 分块最大字符数 |
| `chunk_overlap` | `80` | 相邻分块重叠字符数 |
| `allow_private_net` | `false` | 是否允许抓取回环与内网地址 |
| `baidu_cookie` | 空 | 百度 Cookie，可留空 |
| `github_token` | 空 | GitHub Token，可留空 |
| `user_agent` | 空 | 覆盖默认浏览器 UA |

补充字段：`bing_host`、`bing_market`、`magnet_fetch_details`、`magnet_mirrors`、`max_answer_tokens`、`llm.{base_url,model,api_key,timeout_s}`、`embed.{base_url,model,timeout_s,weight}`，以及各插件的基址覆盖键 `so360_base`、`quark_base`、`baidu_base`、`duckduckgo_base`、`github_base`、`arxiv_base`、`hn_base`、`stackexchange_base`、`limetorrents_base`（测试或代理时用）。

环境变量覆盖：`Z_AGENTHUB_SEARCH_STORE_DIR`、`Z_AGENTHUB_SEARCH_ALLOW_PRIVATE_NET`、`Z_AGENTHUB_BAIDU_COOKIE`、`Z_AGENTHUB_GITHUB_TOKEN`、`Z_AGENTHUB_SEARCH_LLM_BASE_URL`、`Z_AGENTHUB_SEARCH_LLM_MODEL`、`Z_AGENTHUB_SEARCH_LLM_API_KEY`、`Z_AGENTHUB_SEARCH_EMBED_BACKEND_URL`、`Z_AGENTHUB_SEARCH_EMBED_MODEL`。

## 存储布局

```text
.z_agenthub/search/
  sessions.jsonl      # 每次 ai_search / site_search 的会话摘要
  feedback.jsonl      # 用户反馈：query、intent、rating、comment、engine
```

- 目录已加入 `.gitignore`，不会进入仓库。
- 会话记录保留：时间、session_id、模式、原始诉求、意图、改写检索式、成功引擎、错误、结果数、Top URL、抓取页数、命中数、回答字数、耗时。
- 反馈 `intent` 取值：`info`（找信息）/ `doc`（找文档）/ `file`（找文件）/ `other`；`rating` 取值 -1 到 5，越界自动钳制。

## 查询改写：让搜索“绕着弯子”多路召回

`rewrite_queries(query, mode, max_variants, intent)` 支持两种模式：

- **规则改写**（`mode="rule"`，零模型依赖）：按空白与标点拆出关键词串；对内置同义词表做替换（如 `教程→documentation`、`下载→download`）；`intent=file` 追加 `filetype:pdf`；`intent=doc` 追加 `documentation`；对含同义词的中文诉求生成英文对照。每条变体带 `strategy` 标记。
- **AI 改写**（`mode="ai"`）：先跑规则变体，再调用 `search.llm` 配置的 OpenAI 兼容模型，要求输出 JSON 字符串数组：保留真实意图、用同义替换 / 委婉中性表述 / 中英互译 / 关键词拆分给出互补检索式。模型输出不是合法 JSON 时按逐行兜底解析；模型不可用时自动退回规则变体并在 `llm_error` 中说明。

改写后的每条检索式都会交给每个引擎并发展开（策略 `original`、`keywords`、`synonym`、`filetype`、`ai-1` …），因此同一个需求可以用多种措辞反复试探不同平台的召回边界；这是“个人用的、面向自由检索”的核心机制：不依赖单一平台的敏感词判断，而是把诉求拆成多个中性、互补的表达去多路尝试。

![查询改写：规则改写 vs 本地 LLM 多路召回](images/search-query-rewrite.jpg)

## 多引擎聚合与 RRF 融合

- 每个（引擎 × 检索式）是一个任务，线程池并发执行，最大并发 8。
- 结果按 `_fuse_key` 去重：URL 归一化（小写 host、去默认端口、去 `www.`、去片段、排序查询参数）后**忽略 http/https 协议差异**；同一页面被多个引擎命中时只保留一条，`engines` 字段记录全部命中来源，并优先保留 https 地址与最长摘要。
- 融合分数按 RRF 累加：

\[
score(d) = \sum_{s \in S(d)} \frac{1}{k + rank_s(d)}, \quad k = 60
\]

- 返回结构含 `ok`、`query`、`intent`、`variants`、`variant_details`、`engines_requested`、`engines_ok`、`results_by_engine`（各引擎条数）、`errors`、`count`、`results`、`elapsed_ms`。
- 按 `kinds` 过滤插件类型：`web`（通用网页）、`api`（结构化 API 源）、`magnet`（磁力）；也可用 `engines` 精确指定插件名单。

## 抓取、正文抽取与排序

**抓取器 `HttpFetcher`**：基于标准库 `urllib`，内置浏览器 UA、自动解压 gzip/deflate、按 `Content-Type` 与 `<meta charset>` 识别编码、跟随重定向、TLS 证书异常时可选回退不校验（仅用于抓公开资料）、限制单页最大字节数。**SSRF 防护**：默认拒绝解析到回环、私有网段、链路本地与保留地址的 URL；只有显式打开 `allow_private_net`（或环境变量）才允许内网目标，本地测试即用此开关。

**正文抽取 `extract_page`**：`HTMLParser` 实现，读取 `<title>` 与 `meta description`，跳过 `script`、`style`、`noscript`、`svg` 等标签，块级标签处断行，合并重复空行，返回 `(title, description, text)`。

**分块 `chunk_text`**：按段落切分，单段超过 `chunk_size` 时滑窗切块（步长 = `chunk_size - overlap`），相邻段落合并时保留 `overlap` 字符的尾部上下文。

**排序 `rank_chunks`**：英文按词小写切分，中文按二元组（bigram）切分并叠加数字串；对每个分块计算 BM25（k1=1.5、b=0.75），分数按本次最高分归一化到 0–1。若配置了 embedding 后端，`_rerank_with_embeddings` 对查询与每个命中做余弦相似度并按 `embed.weight` 融合：

\[
score_{final} = (1 - w) \cdot score_{bm25} + w \cdot \cos(q, d), \quad w = \texttt{embed.weight}
\]

向量后端超时、报错或维度不一致时静默回退纯 BM25，不影响主流程。

![抓取、正文抽取、分块与 BM25 排序实跑](images/search-fetch-rank.jpg)

## AI 搜索：一边搜一边爬，带引用作答

`SearchEngine.ai_search(query, engines, kinds, rewrite, limit, fetch_top, top_k, site, answer, intent, max_tokens)` 是完整链路：

1. 校验诉求非空；若带 `site` 直接转 `site_search`。
2. 调 `search()` 完成改写、多路召回、去重与 RRF（`rewrite` 默认 `ai`）。
3. 取前 `fetch_top` 条非磁力 http(s) 结果并发抓取，抽取正文、分块、排序，得到 `hits`（每条含 `id`、`title`、`url`、`text`、`score`，可选 `dense_score`）。
4. 若一页都没抓到，自动退回用各引擎的摘要作为资料，保证仍可作答。
5. `build_answer_messages` 把命中片段拼成带 `[1]`…`[n]` 编号的上下文，并生成 `citations`（编号 → 标题、URL、得分）。
6. 调用模型生成中文回答，要求每个结论带 `[编号]`，资料不足时明说而不是编造；模型不可用时 `answer` 为空、`answer_error` 给出原因。
7. 写入 `sessions.jsonl`，返回 `session_id`、`variants`、`engines_ok`、`errors`、`result_count`、`results`、`pages_fetched`、`pages_failed`、`hits`、`citations`、`answer`、`answer_error`、`elapsed_ms`。

也可指定 `kinds=["magnet"]` 对磁力插件做聚合，返回 `magnet`、`infohash`、`size`、`seeds`、`leechers` 等字段。磁力插件只输出确实含 magnet 链接的条目。

![磁力搜索插件实跑](images/search-magnet.jpg)

## 指定站点深搜

`site_search(site, query, engines, max_pages, depth, top_k, answer)` 面向“我指定一个网站，一边爬一边搜”的场景：

1. **规范化站点**：补全协议、保留端口与路径前缀（如 `https://example.org/docs/`），域名用于同域判定（含子域）。
2. **三路候选发现**：
   - 引擎：`site:<domain> <query>` 走常规引擎；
   - 站点地图：`sitemap.xml` 与 `robots.txt` 中声明的额外 `Sitemap:`，递归展开子 sitemap，过滤同域 URL；
   - 站内链接：抓首页，抽取同域 `<a href>`，按「URL/锚文本与查询词重叠」打分排序取前 120。
3. 候选 URL 去重后按 URL 关键词命中数排序，取前 `max_pages`（默认 12，范围 1–40）进入抓取排序流程。
4. 若同域没有任何命中且 `depth > 1`，再对已抓页面做一跳同域链接扩展补抓。
5. 与 AI 搜索共用抓取、分块、排序、带引用作答与 `sessions.jsonl` 记录（`mode="site"`），并返回 `candidate_count`、`candidate_sources`（engine / sitemap / links 计数）、`pages_requested`、`pages_fetched`、`chunk_count`。

## 接口一览

### Hub HTTP API（`/api/search/*`）

| 方法与路径 | 所需角色 | 说明 |
| --- | --- | --- |
| `GET /api/search/status?probe=1` | viewer | 状态、配置、插件目录、LLM 探活 |
| `GET /api/search/plugins` | viewer | 列出 11 个插件与默认引擎 |
| `POST /api/search/run` | viewer | 多引擎聚合搜索（不抓网页） |
| `POST /api/search/ai` | operator | AI 搜索：抓取 + 排序 + 带引用回答 |
| `POST /api/search/site` | operator | 指定站点深搜 |
| `POST /api/search/fetch` | viewer | 抓取单个 URL 并抽取正文 |
| `POST /api/search/feedback` | viewer | 记录用户反馈 |
| `GET /api/search/feedback` | viewer | 反馈统计（按意图/评分/引擎） |
| `GET /api/search/history?limit=20` | viewer | 最近搜索会话 |

`POST /api/search/run` 字段：`query`（必填）、`engines`、`kinds`、`limit`、`rewrite`（`off`/`rule`/`ai`）、`intent`。
`POST /api/search/ai` 字段：`query` 或 `site`、`engines`、`kinds`、`rewrite`（默认 `ai`）、`limit`、`fetch_top`、`top_k`、`answer`（`false` 时只排序不生成回答）、`intent`、`max_tokens`。
`POST /api/search/site` 字段：`site`（必填）、`query`、`engines`、`max_pages`、`depth`、`top_k`、`answer`、`max_tokens`。
`POST /api/search/feedback` 字段：`query`、`intent`（`info`/`doc`/`file`/`other`）、`rating`（-1–5）、`comment`、`result_url`、`engine`。

### Relay 网关（`/v1/search*`）

| 方法与路径 | 说明 |
| --- | --- |
| `GET /v1/search/status` | 搜索子系统状态、插件数、默认引擎、LLM 探活 |
| `POST /v1/search` | 统一搜索入口，返回 `object=z_agenthub.search` |

`POST /v1/search` 字段：`query` 或 `site`、`mode`（`raw` 聚合搜索 / `ai` AI 搜索 / `site` 站内深搜，默认 `ai`）、`engines`、`kinds`、`limit`、`rewrite`、`fetch_top`、`top_k`、`max_pages`、`depth`、`answer`、`intent`、`max_tokens`。搜索能力未挂载时返回 HTTP 503 与 `search_not_configured`；参数为空返回 400。

### MCP 与 Agent 工具

| 工具名 | 风险 | 说明 |
| --- | --- | --- |
| `web_search` | read | 多引擎聚合搜索，可指定引擎或类型 |
| `fetch_page` | read | 抓取一个网页并抽取正文 |
| `ai_search` | read | AI 搜索：改写、抓取、排序、带引用回答 |
| `site_search` | read | 指定站点深搜 |
| `search_plugins` | read | 列出搜索插件与启用状态 |
| `search_history` | read | 最近搜索会话 |
| `search_feedback` | write | 记录用户反馈（找信息/文档/文件） |

这些工具通过 Hub 的 `POST /mcp` JSON-RPC 端点、LingoFuse `tools` / `call` 接口与内置 Agent 主循环同时可见；`/api/health` 的 `connectors` 中会出现 `id="search"`、`kind="search-local"` 的连接器条目（含插件数、默认引擎、已注册工具）。

### 命令行 `src/search_cli.py`

```powershell
python src/search_cli.py --config z_agenthub.json status
python src/search_cli.py --config z_agenthub.json plugins
python src/search_cli.py --config z_agenthub.json rewrite "Python GIL 是什么" --mode ai
python src/search_cli.py --config z_agenthub.json search "python 教程" --engines bing,so360,quark
python src/search_cli.py --config z_agenthub.json search "ubuntu iso" --kinds magnet --limit 5
python src/search_cli.py --config z_agenthub.json fetch https://docs.python.org/3/library/asyncio-eventloop.html
python src/search_cli.py --config z_agenthub.json ai "Python 的 GIL 是什么" --fetch-top 3 --top-k 6
python src/search_cli.py --config z_agenthub.json site https://docs.python.org/3/library/ "asyncio event loop"
python src/search_cli.py --config z_agenthub.json feedback "python 教程" --intent doc --rating 5
python src/search_cli.py --config z_agenthub.json feedback-stats
python src/search_cli.py --config z_agenthub.json history --limit 10
```

所有子命令支持 `--json` 输出原始 JSON；`ai` / `site` 加 `--no-answer` 可跳过模型只看资料排序。

### 调用示例（curl）

```bash
curl -s http://127.0.0.1:19200/api/search/status -H "Authorization: Bearer <viewer-token>"

curl -s -X POST http://127.0.0.1:19200/api/search/run \
  -H "Authorization: Bearer <viewer-token>" -H "Content-Type: application/json" \
  -d '{"query": "python 教程", "engines": ["bing", "so360", "quark"]}'

curl -s -X POST http://127.0.0.1:19200/api/search/ai \
  -H "Authorization: Bearer <operator-token>" -H "Content-Type: application/json" \
  -d '{"query": "Python 的 GIL 是什么", "rewrite": "rule", "fetch_top": 3}'

curl -s -X POST http://127.0.0.1:19200/api/search/site \
  -H "Authorization: Bearer <operator-token>" -H "Content-Type: application/json" \
  -d '{"site": "https://docs.python.org/3/library/", "query": "asyncio event loop"}'

curl -s -X POST http://127.0.0.1:19100/v1/search \
  -H "Content-Type: application/json" \
  -d '{"query": "python 教程", "mode": "raw", "engines": ["bing", "so360"]}'
```

![Hub API、角色权限与 Relay 网关实跑](images/search-hub-api.jpg)

## Demo 套件

全部 Demo 位于 `demo/search/`，共用 `_common.py`（读取仓库 `search` 配置、构造引擎、本地令牌与 JSON HTTP 助手），逐项说明见 [demo/search/README](../demo/search/README.md)。实测记录见下表：

| 编号 | 脚本 | 实测结果 |
| --- | --- | --- |
| 01 | `01_plugins_catalog.py` | 11 个插件分类列出，本地 LLM 探活 ok |
| 02 | `02_multi_engine_search.py` | 必应/360/夸克成功，百度报安全验证被隔离 |
| 03 | `03_query_rewrite.py` | 规则 3 条 + 本地模型 2 条互补改写，合计 5 条 |
| 04 | `04_fetch_chunk_rank.py` | 抓 2 页官方文档，分块 BM25 前 5 命中 |
| 05 | `05_ai_search_answer.py` | 改写→召回→抓 3 页→向量重排→带引用回答 |
| 06 | `06_site_deep_search.py` | 站点深搜 123 候选，抓 6 页出 5 命中 |
| 07 | `07_magnet_search.py` | `ubuntu iso` 磁力 3 条，含 infohash/大小 |
| 08 | `08_hub_search_api_demo.py` | Hub 全部搜索接口 + 403 鉴权 + Relay 网关 |

![AI 搜索带引用回答](images/search-ai-answer.jpg)

![站点深搜](images/search-site-deep.jpg)

## 测试与验证

- `tests/test_hub_search.py` 40 项离线测试：本地 mock HTTP 服务模拟各引擎结果页、详情页、sitemap、模型与向量接口，覆盖 6 个网页/磁力解析器、百度验证页检测、正文抽取与分块、BM25、URL 归一化与 http/https 去重、RRF、规则与 AI 改写、多引擎去重与错误隔离、SSRF 防护、抓取与 404、crawl 短页跳过、向量重排回退、AI 搜索全链路与历史、反馈统计、站点深搜的 sitemap 与链接发现、工具注册与调用、Hub API 角色权限（viewer 调 AI 搜索 403）、Relay 搜索路由与 503 降级。
- 全量回归：`python -X utf8 -m unittest discover -s tests`，`tests/test_hub_search.py` 40 项全部通过，全量 239 项通过。既有编排取消用例在高负载并行跑全量时偶发失败，单独运行 `python -X utf8 -m unittest tests.test_hub_orchestration` 可复验通过。
- 实机验证：重启 Hub 与 Relay 后，`/api/search/status|plugins|run|ai|site`、`/v1/search/status`、`/v1/search` 全部返回预期结果；本地文本模型与向量模型由本机 GPU 上的推理服务提供。

## 安全与边界

- **SSRF 防护**：默认只允许抓取解析到公网地址的 URL；回环、私网、链路本地与保留地址一律拒绝，`allow_private_net` 仅用于本地测试，切勿在生产开放。
- **最小权限**：`/api/search/ai` 与 `/api/search/site` 需要 operator 角色（会触发模型调用与多页抓取）；其余只读与反馈接口 viewer 即可；Relay 的 `/v1/search*` 仅监听本机回环时无需令牌，对外暴露请放在带鉴权的反向代理之后。
- **数据去向**：只有抓取到的公开网页正文会发送给所配置的模型或向量服务；会话与反馈日志只写在本机 `store_dir`。仓库不包含任何 Cookie、令牌或 API Key。
- **抓取礼仪**：默认每页只读一次并受字节数与超时限制，站点深搜有页预算上限；请遵守目标网站的 `robots.txt` 与使用条款，不要把它改造成高频爬虫。
- **解析器脆弱性**：网页搜索引擎结果页会不定期改版，解析失败会表现为该引擎报错或条数下降，可对照 `demo/search/01_plugins_catalog.py` 与实跑样本更新正则；API 类插件（GitHub / arXiv / HN / Stack Overflow）稳定得多。
- **模型依赖**：AI 改写与带引用回答依赖 `search.llm` 配置的模型，缺少模型时改写退回规则、回答留空并给出 `answer_error`，多引擎召回、抓取与排序仍可独立工作。