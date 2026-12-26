# Weaver 知识织机 · 场景 Demo 套件

Weaver（知识织机）是 Z-AgentHub RAG 信息支持子系统的「文档入口 + Wiki 桥」：把 Word / PDF / HTML / Markdown 等本地文档转成 Markdown，切块向量化后写入 RAG，并让 RAG 与 zWiki-LF 双向互通。

这套 Demo 用 **4 个接地气的场景** 演示 Weaver 的完整链路，全部通过运行中的 Z-AgentHub Hub（默认 `http://127.0.0.1:19200`）完成：

| 编号 | 脚本 | 场景 | 样例文档 | 看点 |
| --- | --- | --- | --- | --- |
| 01 | `01_smart_customer_service.py` | 智能客服 | 退换货政策、物流签收与发票 FAQ | 多轮售后问答、拒答边界（已拆封化妆品不适用七天无理由） |
| 02 | `02_enterprise_advisor.py` | 企业咨询 | 差旅制度 HTML+Word、合同用印 | MarkItDown 转 HTML/Word；差旅与合同问答 |
| 03 | `03_business_service.py` | 业务办理 | 企业开办指南、员工社保指南 | 办事步骤、材料清单、时限与费用 |
| 04 | `04_wiki_bridge_demo.py` | Wiki 互联 | zWiki-LF 现有 Wiki 页面 | 增量同步、实时搜索、Wiki 问答、回写审核 |

## 前置条件

1. Z-AgentHub Hub 已启动，且配置了 RAG（`rag.enabled=true`、embedding 可用）。
2. 场景 01–03 需要 operator 及以上令牌；设置环境变量即可：

```powershell
$env:Z_AGENTHUB_URL = "http://127.0.0.1:19200"
$env:Z_AGENTHUB_TOKEN = "<operator-token>"
```

未设置 `Z_AGENTHUB_TOKEN` 时，脚本会尝试从仓库内 `z_agenthub.json` 的 `deployment.auth.tokens` 中查找 operator 令牌。

3. 场景 04 还需要 zWiki-LF 服务已启动，并在 `z_agenthub.json` 的 `rag.weaver` 中配置 `wiki_enabled=true` 与 `wiki_base_url`。

## 快速运行

```powershell
python -X utf8 demo/weaver/01_smart_customer_service.py
python -X utf8 demo/weaver/02_enterprise_advisor.py
python -X utf8 demo/weaver/03_business_service.py
python -X utf8 demo/weaver/04_wiki_bridge_demo.py
```

常用参数：

- `--search-only`：只演示混合检索与命中片段，不调用问答模型（离线、秒级）。
- 场景 04 的 `--query "..."`：自定义提问；`--search-wiki "关键词"`：自定义 Wiki 实时搜索词。
- 场景 04 的 `--full`：强制全量重同步 Wiki；`--submit-sample`：额外演示「RAG 文档 → Wiki 审核队列」回写，会在 Wiki 待审列表留下一条记录（需在 Wiki 审核通过或拒绝）。

脚本会逐个上传样例文档并打印 `doc_id`、转换器、分块数与字符数，然后对每个场景问题打印回答与 `[n]` 引用（文档、标题路径、得分、模型与检索模式）。内容相同的文档再次上传会自动去重（显示「内容未变化」）。

## 样例文档

```text
demo/weaver/sample_docs/
  customer_service/     01_退换货政策.md、02_物流签收与发票FAQ.md
  enterprise_advisor/   01_差旅报销制度.html、02_合同用印流程.md、03_差旅报销制度.docx
  business_service/     01_企业开办一件事指南.md、02_员工社保参保指南.md
```

`03_差旅报销制度.docx` 由 `tools/make_docx_sample.py` 生成，是真实 OOXML 包（无需 python-docx），用来验证 Word 文档的 MarkItDown 转换路径；内容与 HTML 版一致，便于对比不同格式的转换质量。

## 辅助工具

- `tools/make_docx_sample.py`：重新生成 Word 样例。
- `tools/check_console_ids.py`：静态校验控制台 `app.js` 引用的 DOM id 是否都存在于 `index.html`。
- 更完整的命令入口是 `src/weaver_cli.py`（`status`、`upload`、`ingest-path`、`convert`、`search`、`ask`、`docs`、`show`、`delete`、`wiki status|sync|search|get|submit|submit-text`）；浏览器入口是 Hub 控制台（`http://127.0.0.1:19200`）的「知识织机」页面。

## 实测记录（2026-12-26）

- 场景 01–03 共 7 篇样例文档全部经 `/api/rag/upload` 入库：Markdown 走 passthrough，HTML 与 DOCX 经 MarkItDown 0.1.10 转换；各场景 4 个问题均生成了带引用的回答，拒答问题正确引用「不支持退换的情形」。
- 场景 04 首次把 Wiki 13 个页面全部同步进 RAG（增量再跑时 13 页全部 `unchanged`）；Wiki 实时搜索、RAG 回答 Wiki 知识正常；`--submit-sample` 成功提交《退换货政策》到 Wiki 审核队列并拿到 pending 提交 ID。
- 另经 `weaver_cli.py` 实测 `status`、`docs`、`search`、`show`、`wiki status/sync/search/get`，以及 Hub `/mcp` 的 `tools/list`（含 `wiki_get` / `wiki_search` / `wiki_submit`）与 `tools/call wiki_search`。

> 实测只记录功能结果，不记录本机硬件配置、模型权重路径等环境信息。