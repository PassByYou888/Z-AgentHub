# AI 搜索子系统 Demo 套件（`demo/search/`）

8 个可直接实跑的脚本，对应 Z-AgentHub AI 搜索子系统的全部能力：插件目录、多引擎聚合、查询改写、抓取分块排序、完整 AI 搜索、指定站点深搜、磁力搜索、Hub / Relay HTTP 接口。

- 共用 `_common.py`：从仓库 `z_agenthub.json` 的 `search` 段构造 `SearchEngine`，Demo 会话与反馈写入 `.z_agenthub/demo-search-store`，不污染生产历史。
- 全部只用 Python 标准库；除 01 的状态探活外均访问真实网络，耗时取决于当时网络与本地模型加载状态。
- 在仓库根目录运行；需要本地模型时先确保本机 GPU 推理服务（OpenAI 兼容 `127.0.0.1:1234`）已启动。

## 一览

| 编号 | 脚本 | 展示内容 | 依赖 |
| --- | --- | --- | --- |
| 01 | `01_plugins_catalog.py` | 状态、配置、11 个插件按类型分组 | 无 |
| 02 | `02_multi_engine_search.py` | 多引擎并发召回、去重、RRF | 外网 |
| 03 | `03_query_rewrite.py` | 规则改写 vs 本地 LLM 改写 | 外网 + 模型 |
| 04 | `04_fetch_chunk_rank.py` | 网页抓取、正文抽取、分块、BM25 | 外网 |
| 05 | `05_ai_search_answer.py` | 改写→召回→抓取→重排→带引用回答 | 外网 + 模型 |
| 06 | `06_site_deep_search.py` | site: + sitemap + 站内链接深搜 | 外网 + 模型 |
| 07 | `07_magnet_search.py` | 磁力插件：magnet / infohash / 大小 | 外网 |
| 08 | `08_hub_search_api_demo.py` | Hub 全部搜索接口、403 鉴权、Relay | 运行中的 Hub 与 Relay |

## 运行命令

```powershell
python demo/search/01_plugins_catalog.py
python demo/search/02_multi_engine_search.py
python demo/search/02_multi_engine_search.py --query "python 教程" --limit 5 --engines bing,so360,quark,baidu
python demo/search/03_query_rewrite.py
python demo/search/03_query_rewrite.py --query "哪里能找到免费的 Python 编程书 电子版 PDF 下载" --intent file --no-ai
python demo/search/04_fetch_chunk_rank.py
python demo/search/05_ai_search_answer.py
python demo/search/05_ai_search_answer.py --rewrite rule --fetch-top 3 --no-answer
python demo/search/06_site_deep_search.py
python demo/search/06_site_deep_search.py --site https://docs.python.org/3/library/ --query "asyncio event loop" --max-pages 6
python demo/search/07_magnet_search.py
python demo/search/07_magnet_search.py --query "ubuntu iso" --limit 5 --engines limetorrents,magnet_meta
python demo/search/08_hub_search_api_demo.py
```

## 各 Demo 说明

### 01 · 插件目录与状态

读取 `search` 段配置，打印存储目录、默认引擎、各结果条数上限、LLM 与向量模型配置；调用本地模型接口探活；按 `web` / `api` / `magnet` 分组列出 11 个插件，标出 `enabled`、`default`、`unverified`。

### 02 · 多引擎聚合搜索

并发请求必应、360、夸克、百度，展示每个引擎原始条数、成功引擎列表、失败引擎的隔离错误，以及去重前后的条数变化。同一页面被多个引擎命中时只保留一条并在 `engines` 里列出全部来源。百度无 Cookie 时命中安全验证页，属于预期的降级演示。

### 03 · 查询改写

对同一诉求分别运行规则改写与本地 LLM 改写：规则改写给出关键词拆分、同义词替换、`filetype:pdf` 等确定性变体；LLM 改写给出更自然的中性化、互补检索式。`--no-ai` 可只跑规则改写，不依赖模型。

### 04 · 抓取、正文抽取、分块与排序

调用 `fetch_page` 抓取 Python 官方文档页面，打印状态码、字符数、内容类型、标题与正文预览；再用 `crawl` 把两页切成文本块并对查询做 BM25 排序，输出前 5 条命中与得分，并解释中文 bigram 分词与向量融合公式。

### 05 · AI 搜索全链路

`engine.ai_search` 一次完成：AI 改写多路检索式 → 多引擎召回 → 抓取 Top-N 网页 → 正文抽取与分块 → BM25 与向量余弦融合重排 → 拼接带 `[编号]` 的资料 → 调用本地模型生成中文回答与引用来源列表。`--no-answer` 可跳过模型只看资料排序。

### 06 · 指定站点深搜

`engine.site_search` 用 `site:` 运算符、`sitemap.xml` / `robots.txt` 与首页同域链接三路发现候选 URL，打印三路各自贡献的候选数量，再抓取页预算内的页面并排序作答。站点不存在 sitemap 时 `sitemap=0`，其余两路照常工作。

### 07 · 磁力搜索

以 `kinds=["magnet"]` 选中磁力插件。默认只跑实测可用的 `limetorrents`（结果表 + 详情页提取 magnet 与 infohash）；`--engines limetorrents,magnet_meta` 可同时观察镜像扫描器在全镜像超时时的降级报错。只有确实拿到 magnet 链接的条目才会返回。

### 08 · Hub 与 Relay HTTP 接口

面向运行中的服务（默认 `http://127.0.0.1:19200` 与 `http://127.0.0.1:19100`），从 `z_agenthub.json` 读取明文 viewer / operator 令牌，依次演示：状态与插件列表、聚合搜索、viewer 调 AI 搜索被 403 拒绝而 operator 放行、记录反馈、查看历史会话，以及 Relay 的 `/v1/search/status` 与 `/v1/search`。

## 实测记录（2026-12-26）

| 编号 | 实测要点 |
| --- | --- |
| 01 | 11 个插件全部启用，LLM 探活 ok，模型在列表中 |
| 02 | 必应 / 360 / 夸克有结果，百度报安全验证；10 条原始合并为 9 条 |
| 03 | 规则 3 条变体 + LLM 2 条互补检索式，合计 `variants=5` |
| 04 | 两页均抓取成功，输出 5 条带得分的分块命中 |
| 05 | 抓 3 页全部成功，5 条命中带 dense 分数，回答带 [1] 与引用列表 |
| 06 | 候选 123（engine=7、links=116），抓 6 页，58 块中 5 条命中并作答 |
| 07 | 3 条可用磁力，含 infohash、大小与 magnet 链接，耗时约 3 秒 |
| 08 | Hub 接口均 200；viewer 调 AI 搜索 403；Relay 200 |

## 常见问题

- **百度一直报安全验证**：在 `search.baidu_cookie` 或环境变量 `Z_AGENTHUB_BAIDU_COOKIE` 填浏览器 Cookie；不填也不影响其他引擎。
- **夸克偶尔 0 条**：夸克移动结果页偶有波动，重试或换默认引擎组合即可。
- **AI 搜索回答为空**：看返回里的 `answer_error`；常见原因是本地模型服务未启动或模型被卸载，重新加载模型后重试。
- **磁力镜像全部超时**：本机网络下 `magnet_meta` 默认镜像不可达，属已知限制，用 `limetorrents` 即可；可在 `search.magnet_mirrors` 换成可达镜像。