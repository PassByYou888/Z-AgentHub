# Z-AgentHub RAG 信息支持系统

Z-AgentHub 在智能体中枢之上新增 RAG（检索增强生成）信息支持子系统：把文档转换成 Markdown、切块并写入本地向量索引，回答问题时先检索资料再生成答案，并为每个结论标注出处编号。

## 工作流程

1. 摄取：支持 Markdown、文本、Word、PDF、HTML、表格与演示文稿等格式。
2. 转换：非 Markdown 文档优先使用微软开源的 MarkItDown 转换成 Markdown。
3. 切块：按标题层级切分并保留标题路径，相邻分块之间保留重叠上下文。
4. 向量化：调用 OpenAI 兼容的 /v1/embeddings 接口，可由本地 GPU 上的 embedding 模型提供。
5. 检索：BM25 关键词评分与向量余弦评分加权融合。
6. 生成：把带编号的检索资料与问题一起交给模型，输出带引用的回答。

## 检索参数

- alpha 是向量权重，默认 0.65；alpha 等于 1 表示只用向量，alpha 等于 0 表示只用 BM25。
- top_k 默认 5，返回最相关的若干个分块。
- embedding 后端不可用时，检索会自动降级为 BM25，并在返回结果里注明 degraded 原因。

## 接口入口

- Hub：GET /api/rag/status、POST /api/rag/ingest、POST /api/rag/search、POST /api/rag/ask。
- Relay：GET /v1/rag/status、POST /v1/rag/search。
- Agent 工具：rag_search、rag_ingest、rag_list_documents、rag_convert_document。
