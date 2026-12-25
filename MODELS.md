# Z-AgentHub 可用大模型（ModelScope PassByYou888）

> 仓库：https://github.com/PassByYou888/Z-AgentHub ｜ 更新：2026-12-25 ｜ 适用模型：17 个
>
> 本文件由 Z 系通用大模型库存档同一数据源（zmodels.json）生成。网站存档：https://zpascal.net/models.html ｜ ModelScope 总档案：https://www.modelscope.cn/datasets/PassByYou888/z-model-library-archive

## 怎么用这份清单

- 本项目需要的大模型全部由 PassByYou888 托管在 ModelScope；下面逐个写明「在本项目中的作用」「原始发源地（上游）」「许可」与「下载命令」。
- 每个模型仓根目录的 ARCHIVE.md 是同一份单模型存档；总档案数据集为 PassByYou888/z-model-library-archive。
- 模型是可选后端 / 候选能力，本项目代码不强制绑定某一个模型；默认与候选口径见各条作用说明。

## 模型快速索引

- `qwen3-4b-instruct-2507-gguf` — 语言大模型（6.31 GiB）
- `qwen3.5-9b-gguf` — 视觉语言大模型（6.15 GiB）
- `qwen3-vl-4b-instruct-gguf` — 视觉语言大模型（7.09 GiB）
- `qwen3-vl-8b-instruct-gguf` — 视觉语言大模型（5.76 GiB）
- `qwen2.5-vl-7b-instruct-gguf` — 视觉语言大模型（8.34 GiB）
- `nomic-embed-text-v1.5-gguf` — 文本向量（401.0 MiB）
- `bge-m3-gguf` — 文本向量（1022.7 MiB）
- `bge-reranker-v2-m3-gguf` — 文本重排序（1.00 GiB）
- `bge-large-zh-v1.5-gguf` — 文本向量（952.5 MiB）
- `qwen3-embedding-0.6b-gguf` — 文本向量（1.71 GiB）
- `chinese-clip-vit-base-patch16` — 图文匹配（1.40 GiB）
- `qwen3-8b-gguf` — 语言大模型（4.68 GiB）
- `qwen3-0.6b-gguf` — 语言大模型（609.8 MiB）
- `qwen2.5-vl-3b-instruct-gguf` — 视觉语言大模型（3.04 GiB）
- `emotion2vec-plus-large` — 语音情感识别（1.81 GiB）
- `qwen2.5-coder-7b-instruct-gguf` — 代码大模型（4.36 GiB）
- `qwen3-reranker-0.6b-gguf` — 文本重排序（609.5 MiB）

## 模型清单与在本项目中的作用

### 1. Qwen3-4B-Instruct-2507 GGUF（Z 系语言大模型）

- ModelScope 仓库：[PassByYou888/qwen3-4b-instruct-2507-gguf](https://www.modelscope.cn/models/PassByYou888/qwen3-4b-instruct-2507-gguf)
- 在本项目的作用：本地 OpenAI 兼容 Provider 默认档（中文对话 / 工具调用）
- 模型作用（通用）：中文优先的本地 4B 语言大模型，Q8_0 质量档 + Q4_K_M 轻量档；支持工具调用（tool_calls），是 LingoFuse pasAgent v3 与 Z-AgentHub 本地 Provider 的默认模型。
- 任务类型 / 批次：语言大模型（Language Model (LLM)） · 第 1 批 · 2 个文件 · 6.31 GiB
- 原始发源地（上游）：Qwen3-4B-Instruct-2507 — https://www.modelscope.cn/models/unsloth/Qwen3-4B-Instruct-2507-GGUF
- 许可：Apache-2.0（可商用）
- 下载：`modelscope download --model PassByYou888/qwen3-4b-instruct-2507-gguf --local_dir ./models/qwen3-4b-instruct-2507-gguf`
- 单模型存档：https://www.modelscope.cn/models/PassByYou888/qwen3-4b-instruct-2507-gguf ｜ 模型仓 ARCHIVE.md ｜ 总档案 models/qwen3-4b-instruct-2507-gguf.md

### 2. Qwen3.5-9B GGUF（Z 系视觉语言大模型）

- ModelScope 仓库：[PassByYou888/qwen3.5-9b-gguf](https://www.modelscope.cn/models/PassByYou888/qwen3.5-9b-gguf)
- 在本项目的作用：统一视觉语言质量档：中文对话 + 图像理解 + 文档问答
- 模型作用（通用）：Qwen3.5 代 9B 统一视觉语言模型，单模型同时承担中文对话、图像理解与文档问答；与 F16 mmproj 配套做多模态推理。
- 任务类型 / 批次：视觉语言大模型（Vision-Language Model） · 第 1 批 · 2 个文件 · 6.15 GiB
- 原始发源地（上游）：Qwen3.5-9B — https://www.modelscope.cn/models/unsloth/Qwen3.5-9B-GGUF
- 许可：Apache-2.0（可商用）
- 下载：`modelscope download --model PassByYou888/qwen3.5-9b-gguf --local_dir ./models/qwen3.5-9b-gguf`
- 单模型存档：https://www.modelscope.cn/models/PassByYou888/qwen3.5-9b-gguf ｜ 模型仓 ARCHIVE.md ｜ 总档案 models/qwen3.5-9b-gguf.md

### 3. Qwen3-VL-4B-Instruct GGUF（Z 系视觉语言大模型）

- ModelScope 仓库：[PassByYou888/qwen3-vl-4b-instruct-gguf](https://www.modelscope.cn/models/PassByYou888/qwen3-vl-4b-instruct-gguf)
- 在本项目的作用：轻量视觉问答、截图理解、OCR 辅助（Apache-2.0 主力）
- 模型作用（通用）：官方 Qwen3-VL 4B 指令版的 GGUF 量化仓库（Qwen 官方发布），轻量视觉语言模型，中文与 OCR 场景友好，适合 8-16 GiB 内存环境。
- 任务类型 / 批次：视觉语言大模型（Vision-Language Model） · 第 1 批 · 3 个文件 · 7.09 GiB
- 原始发源地（上游）：Qwen3-VL-4B-Instruct — https://www.modelscope.cn/models/Qwen/Qwen3-VL-4B-Instruct-GGUF
- 许可：Apache-2.0（可商用）
- 下载：`modelscope download --model PassByYou888/qwen3-vl-4b-instruct-gguf --local_dir ./models/qwen3-vl-4b-instruct-gguf`
- 单模型存档：https://www.modelscope.cn/models/PassByYou888/qwen3-vl-4b-instruct-gguf ｜ 模型仓 ARCHIVE.md ｜ 总档案 models/qwen3-vl-4b-instruct-gguf.md

### 4. Qwen3-VL-8B-Instruct GGUF（Z 系视觉语言大模型）

- ModelScope 仓库：[PassByYou888/qwen3-vl-8b-instruct-gguf](https://www.modelscope.cn/models/PassByYou888/qwen3-vl-8b-instruct-gguf)
- 在本项目的作用：8B 质量档视觉理解、文档 / 截图问答
- 模型作用（通用）：Qwen3-VL 8B 指令版 Q4_K_M 量化与 F16 视觉投影，8B 级视觉语言质量档，适合 12-16 GiB 内存或 GPU 环境。
- 任务类型 / 批次：视觉语言大模型（Vision-Language Model） · 第 1 批 · 2 个文件 · 5.76 GiB
- 原始发源地（上游）：Qwen3-VL-8B-Instruct — https://www.modelscope.cn/models/unsloth/Qwen3-VL-8B-Instruct-GGUF
- 许可：Apache-2.0（可商用）
- 下载：`modelscope download --model PassByYou888/qwen3-vl-8b-instruct-gguf --local_dir ./models/qwen3-vl-8b-instruct-gguf`
- 单模型存档：https://www.modelscope.cn/models/PassByYou888/qwen3-vl-8b-instruct-gguf ｜ 模型仓 ARCHIVE.md ｜ 总档案 models/qwen3-vl-8b-instruct-gguf.md

### 5. Qwen2.5-VL-7B-Instruct GGUF（Z 系视觉语言大模型）

- ModelScope 仓库：[PassByYou888/qwen2.5-vl-7b-instruct-gguf](https://www.modelscope.cn/models/PassByYou888/qwen2.5-vl-7b-instruct-gguf)
- 在本项目的作用：Q8_0 质量档视觉语言备选（中文 OCR / 表格还原 / 文档问答）
- 模型作用（通用）：Qwen2.5-VL 7B 指令版 Q8_0 质量档，中文 OCR、表格还原与文档问答表现稳定，作为 Qwen3-VL 之外的 7B 级视觉语言备选。
- 任务类型 / 批次：视觉语言大模型（Vision-Language Model） · 第 1 批 · 2 个文件 · 8.34 GiB
- 原始发源地（上游）：Qwen2.5-VL-7B-Instruct — https://huggingface.co/mradermacher/Qwen2.5-VL-7B-Instruct-GGUF
- 许可：Apache-2.0（可商用）
- 下载：`modelscope download --model PassByYou888/qwen2.5-vl-7b-instruct-gguf --local_dir ./models/qwen2.5-vl-7b-instruct-gguf`
- 单模型存档：https://www.modelscope.cn/models/PassByYou888/qwen2.5-vl-7b-instruct-gguf ｜ 模型仓 ARCHIVE.md ｜ 总档案 models/qwen2.5-vl-7b-instruct-gguf.md

### 6. nomic-embed-text-v1.5 GGUF（Z 系文本向量模型）

- ModelScope 仓库：[PassByYou888/nomic-embed-text-v1.5-gguf](https://www.modelscope.cn/models/PassByYou888/nomic-embed-text-v1.5-gguf)
- 在本项目的作用：英文 / 代码检索可选嵌入后端
- 模型作用（通用）：LM Studio 默认嵌入模型的 GGUF 版本（Q8_0 146 MB / f16 274 MB），768 维文本向量，用于本地 RAG、语义检索与 Z-AgentHub 记忆检索。
- 任务类型 / 批次：文本向量（Text Embedding） · 第 1 批 · 2 个文件 · 401.0 MiB
- 原始发源地（上游）：nomic-embed-text-v1.5 — https://www.modelscope.cn/models/nomic-ai/nomic-embed-text-v1.5-GGUF
- 许可：Apache-2.0（可商用）
- 下载：`modelscope download --model PassByYou888/nomic-embed-text-v1.5-gguf --local_dir ./models/nomic-embed-text-v1.5-gguf`
- 单模型存档：https://www.modelscope.cn/models/PassByYou888/nomic-embed-text-v1.5-gguf ｜ 模型仓 ARCHIVE.md ｜ 总档案 models/nomic-embed-text-v1.5-gguf.md

### 7. bge-m3 GGUF（Z 系中文文本向量模型）

- ModelScope 仓库：[PassByYou888/bge-m3-gguf](https://www.modelscope.cn/models/PassByYou888/bge-m3-gguf)
- 在本项目的作用：中文 RAG 首选嵌入（1024 维，稠密 / 稀疏 / 多向量，8192 token）
- 模型作用（通用）：中文优先的多语言向量模型 bge-m3 的 GGUF 版，1024 维向量，支持稠密/稀疏/多向量检索，是中文 RAG 的首选本地嵌入模型。
- 任务类型 / 批次：文本向量（Text Embedding） · 第 1 批 · 2 个文件 · 1022.7 MiB
- 原始发源地（上游）：bge-m3 — https://www.modelscope.cn/models/gpustack/bge-m3-GGUF
- 许可：MIT（可商用）
- 下载：`modelscope download --model PassByYou888/bge-m3-gguf --local_dir ./models/bge-m3-gguf`
- 单模型存档：https://www.modelscope.cn/models/PassByYou888/bge-m3-gguf ｜ 模型仓 ARCHIVE.md ｜ 总档案 models/bge-m3-gguf.md

### 8. BGE Reranker v2 M3 GGUF（中文优先多语种重排序）

- ModelScope 仓库：[PassByYou888/bge-reranker-v2-m3-gguf](https://www.modelscope.cn/models/PassByYou888/bge-reranker-v2-m3-gguf)
- 在本项目的作用：RAG 知识库精排：向量召回候选 → 重排序 → 语言大模型回答；也是多 Provider 检索链路的标准可选节点
- 模型作用（通用）：中文优先的多语种 Cross-Encoder 重排序模型：输入一条查询与若干候选文档，输出每篇文档的相关性分数；Q8_0 质量档（606 MiB）+ Q4_K_M 轻量档（418 MiB）。
- 任务类型 / 批次：文本重排序（Text Reranking） · 第 2 批 · 2 个文件 · 1.00 GiB
- 原始发源地（上游）：BAAI/bge-reranker-v2-m3（GGUF 量化：gpustack/bge-reranker-v2-m3-GGUF） — https://www.modelscope.cn/models/gpustack/bge-reranker-v2-m3-GGUF
- 许可：Apache-2.0（可商用）
- 下载：`modelscope download --model PassByYou888/bge-reranker-v2-m3-gguf --local_dir ./models/bge-reranker-v2-m3-gguf`
- 单模型存档：https://www.modelscope.cn/models/PassByYou888/bge-reranker-v2-m3-gguf ｜ 模型仓 ARCHIVE.md ｜ 总档案 models/bge-reranker-v2-m3-gguf.md

### 9. BGE Large ZH v1.5 GGUF（中文专用文本向量）

- ModelScope 仓库：[PassByYou888/bge-large-zh-v1.5-gguf](https://www.modelscope.cn/models/PassByYou888/bge-large-zh-v1.5-gguf)
- 在本项目的作用：中文 RAG 的轻量嵌入后端（与 bge-m3、qwen3-embedding 并列的省资源选项）
- 模型作用（通用）：中文专用 1024 维文本向量模型（约 0.33B 参数，512 token 上下文）：f16（621 MiB）+ q8_0（332 MiB）；中文短查询、标题、知识条目语义匹配效果稳定，CPU 可跑。
- 任务类型 / 批次：文本向量（Text Embedding） · 第 2 批 · 2 个文件 · 952.5 MiB
- 原始发源地（上游）：BAAI/bge-large-zh-v1.5（GGUF 转换：Embedding-GGUF/bge-large-zh-v1.5） — https://www.modelscope.cn/models/Embedding-GGUF/bge-large-zh-v1.5
- 许可：MIT（可商用）
- 下载：`modelscope download --model PassByYou888/bge-large-zh-v1.5-gguf --local_dir ./models/bge-large-zh-v1.5-gguf`
- 单模型存档：https://www.modelscope.cn/models/PassByYou888/bge-large-zh-v1.5-gguf ｜ 模型仓 ARCHIVE.md ｜ 总档案 models/bge-large-zh-v1.5-gguf.md

### 10. Qwen3-Embedding-0.6B GGUF（多语种文本向量）

- ModelScope 仓库：[PassByYou888/qwen3-embedding-0.6b-gguf](https://www.modelscope.cn/models/PassByYou888/qwen3-embedding-0.6b-gguf)
- 在本项目的作用：多语种 RAG 嵌入后端、代码/文档混合检索、跨语言检索
- 模型作用（通用）：0.6B 多语种文本向量模型：Q8_0（610 MiB）+ f16（1142 MiB）；支持中文、英文、代码等 100+ 语种，输出 1024 维向量（可按需截断到 32~1024 维），最长 32k token。
- 任务类型 / 批次：文本向量（Text Embedding） · 第 2 批 · 2 个文件 · 1.71 GiB
- 原始发源地（上游）：Qwen/Qwen3-Embedding-0.6B（官方 GGUF：Qwen/Qwen3-Embedding-0.6B-GGUF） — https://www.modelscope.cn/models/Qwen/Qwen3-Embedding-0.6B-GGUF
- 许可：Apache-2.0（可商用）
- 下载：`modelscope download --model PassByYou888/qwen3-embedding-0.6b-gguf --local_dir ./models/qwen3-embedding-0.6b-gguf`
- 单模型存档：https://www.modelscope.cn/models/PassByYou888/qwen3-embedding-0.6b-gguf ｜ 模型仓 ARCHIVE.md ｜ 总档案 models/qwen3-embedding-0.6b-gguf.md

### 11. Chinese-CLIP ViT-B/16（中文图文语义匹配）

- ModelScope 仓库：[PassByYou888/chinese-clip-vit-base-patch16](https://www.modelscope.cn/models/PassByYou888/chinese-clip-vit-base-patch16)
- 在本项目的作用：多模态素材匹配：按中文描述检索本地图片，或对图片做零样本分类
- 模型作用（通用）：中文 CLIP 双塔模型（ViT-B/16 + RoBERTa-wwm-base，约 188M 参数）：2 亿中文图文对训练，图文各输出 512 维向量，余弦相似度即可做以文搜图、以图搜图、零样本图片分类。
- 任务类型 / 批次：图文匹配（Image-Text Matching） · 第 2 批 · 5 个文件 · 1.40 GiB
- 原始发源地（上游）：OFA-Sys/chinese-clip-vit-base-patch16 — https://www.modelscope.cn/models/AI-ModelScope/chinese-clip-vit-base-patch16
- 许可：MIT（可商用）
- 下载：`modelscope download --model PassByYou888/chinese-clip-vit-base-patch16 --local_dir ./models/chinese-clip-vit-base-patch16`
- 单模型存档：https://www.modelscope.cn/models/PassByYou888/chinese-clip-vit-base-patch16 ｜ 模型仓 ARCHIVE.md ｜ 总档案 models/chinese-clip-vit-base-patch16.md

### 12. Qwen3-8B GGUF（Z 系语言大模型质量档）

- ModelScope 仓库：[PassByYou888/qwen3-8b-gguf](https://www.modelscope.cn/models/PassByYou888/qwen3-8b-gguf)
- 在本项目的作用：本地 Provider 质量档：复杂推理、代码生成、多步 Agent 规划（4B 不够时的升级选项）
- 模型作用（通用）：8B 参数中文优先语言大模型（128k 上下文，支持 thinking / non-thinking 与工具调用），Q4_K_M 量化约 4.68 GiB：比 qwen3-4b-instruct-2507 更强的推理与代码能力，是 Z 系本地语言大模型质量档。
- 任务类型 / 批次：语言大模型（Language Model (LLM)） · 第 2 批 · 1 个文件 · 4.68 GiB
- 原始发源地（上游）：Qwen/Qwen3-8B（GGUF 量化：unsloth/Qwen3-8B-GGUF） — https://www.modelscope.cn/models/unsloth/Qwen3-8B-GGUF
- 许可：Apache-2.0（可商用）
- 下载：`modelscope download --model PassByYou888/qwen3-8b-gguf --local_dir ./models/qwen3-8b-gguf`
- 单模型存档：https://www.modelscope.cn/models/PassByYou888/qwen3-8b-gguf ｜ 模型仓 ARCHIVE.md ｜ 总档案 models/qwen3-8b-gguf.md

### 13. Qwen3-0.6B GGUF（Z 系超轻量语言大模型）

- ModelScope 仓库：[PassByYou888/qwen3-0.6b-gguf](https://www.modelscope.cn/models/PassByYou888/qwen3-0.6b-gguf)
- 在本项目的作用：意图路由 / 分类 / 槽位提取 / 请求改写（前端小模型，后接 4B/8B 或云端）
- 模型作用（通用）：0.6B 参数超轻量语言大模型（32k 上下文）：Q8_0 约 610 MiB，CPU 毫秒级响应；适合意图分类、路由、槽位提取、文本改写等轻任务，不适合复杂推理。
- 任务类型 / 批次：语言大模型（Language Model (LLM)） · 第 2 批 · 1 个文件 · 609.8 MiB
- 原始发源地（上游）：Qwen/Qwen3-0.6B（GGUF 量化：unsloth/Qwen3-0.6B-GGUF） — https://www.modelscope.cn/models/unsloth/Qwen3-0.6B-GGUF
- 许可：Apache-2.0（可商用）
- 下载：`modelscope download --model PassByYou888/qwen3-0.6b-gguf --local_dir ./models/qwen3-0.6b-gguf`
- 单模型存档：https://www.modelscope.cn/models/PassByYou888/qwen3-0.6b-gguf ｜ 模型仓 ARCHIVE.md ｜ 总档案 models/qwen3-0.6b-gguf.md

### 14. Qwen2.5-VL-3B-Instruct GGUF（轻量中文视觉语言模型）

- ModelScope 仓库：[PassByYou888/qwen2.5-vl-3b-instruct-gguf](https://www.modelscope.cn/models/PassByYou888/qwen2.5-vl-3b-instruct-gguf)
- 在本项目的作用：低配机 / CPU 的视觉问答、截图理解、图表读取（轻量档，3 GiB 级）
- 模型作用（通用）：3B 级轻量视觉语言模型（Q4_K_M 权重 1840 MiB + mmproj F16 1276 MiB）：中文图文问答、界面截图理解、图表读取；比 Qwen3-VL-4B 更省资源（约 3 GiB vs 7 GiB），是低配 CPU 机的视觉语言选项。
- 任务类型 / 批次：视觉语言大模型（Vision-Language Model） · 第 2 批 · 2 个文件 · 3.04 GiB
- 原始发源地（上游）：Qwen/Qwen2.5-VL-3B-Instruct（GGUF 量化：unsloth/Qwen2.5-VL-3B-Instruct-GGUF） — https://www.modelscope.cn/models/unsloth/Qwen2.5-VL-3B-Instruct-GGUF
- 许可：Qwen Research License（仅研究/非商用；商用请改用 Apache-2.0 的 Qwen2.5-VL-7B / Qwen3-VL 系列）（仅限非商业/研究用途）
- 下载：`modelscope download --model PassByYou888/qwen2.5-vl-3b-instruct-gguf --local_dir ./models/qwen2.5-vl-3b-instruct-gguf`
- 单模型存档：https://www.modelscope.cn/models/PassByYou888/qwen2.5-vl-3b-instruct-gguf ｜ 模型仓 ARCHIVE.md ｜ 总档案 models/qwen2.5-vl-3b-instruct-gguf.md

### 15. emotion2vec+ large（中文语音情感识别基座）

- ModelScope 仓库：[PassByYou888/emotion2vec-plus-large](https://www.modelscope.cn/models/PassByYou888/emotion2vec-plus-large)
- 在本项目的作用：语音输入附带情感标签作为上下文（可选增强）
- 模型作用（通用）：通用语音情感识别大模型（emotion2vec+ large，约 300M 参数）：输入一段语音，输出情感类别（愤怒 / 厌恶 / 恐惧 / 开心 / 中立 / 悲伤 / 惊讶 / 其他 / 未知 等 9 类）与置信度，并可导出情感嵌入；同时支持中英文语音。
- 任务类型 / 批次：语音情感识别（Speech Emotion Recognition） · 第 3 批 · 4 个文件 · 1.81 GiB
- 原始发源地（上游）：iic/emotion2vec_plus_large（emotion2vec+ large 语音情感识别基座模型） — https://www.modelscope.cn/models/iic/emotion2vec_plus_large
- 许可：Apache-2.0（可商用）
- 下载：`modelscope download --model PassByYou888/emotion2vec-plus-large --local_dir ./models/emotion2vec-plus-large`
- 单模型存档：https://www.modelscope.cn/models/PassByYou888/emotion2vec-plus-large ｜ 模型仓 ARCHIVE.md ｜ 总档案 models/emotion2vec-plus-large.md

### 16. Qwen2.5-Coder-7B-Instruct GGUF（Z 系代码大模型）

- ModelScope 仓库：[PassByYou888/qwen2.5-coder-7b-instruct-gguf](https://www.modelscope.cn/models/PassByYou888/qwen2.5-coder-7b-instruct-gguf)
- 在本项目的作用：本地代码大模型 Provider：代码生成、解释、修复、重构（补通用 4B / 8B 的代码短板）
- 模型作用（通用）：代码专用 7B 指令大模型（Qwen2.5-Coder-7B-Instruct，Q4_K_M 量化约 4.36 GiB，32K 上下文）：支持 92+ 编程语言（含 Pascal / C / C++ / Python / Rust / C# 等），Code 能力显著强于同尺寸通用模型；llama.cpp / LM Studio 直接加载。
- 任务类型 / 批次：代码大模型（Code LLM） · 第 3 批 · 1 个文件 · 4.36 GiB
- 原始发源地（上游）：Qwen/Qwen2.5-Coder-7B-Instruct-GGUF（qwen2.5-coder-7b-instruct-q4_k_m.gguf） — https://www.modelscope.cn/models/Qwen/Qwen2.5-Coder-7B-Instruct-GGUF
- 许可：Apache-2.0（可商用）
- 下载：`modelscope download --model PassByYou888/qwen2.5-coder-7b-instruct-gguf --local_dir ./models/qwen2.5-coder-7b-instruct-gguf`
- 单模型存档：https://www.modelscope.cn/models/PassByYou888/qwen2.5-coder-7b-instruct-gguf ｜ 模型仓 ARCHIVE.md ｜ 总档案 models/qwen2.5-coder-7b-instruct-gguf.md

### 17. Qwen3-Reranker-0.6B GGUF（指令跟随式生成重排序）

- ModelScope 仓库：[PassByYou888/qwen3-reranker-0.6b-gguf](https://www.modelscope.cn/models/PassByYou888/qwen3-reranker-0.6b-gguf)
- 在本项目的作用：RAG 第二级指令化重排（与 bge-reranker-v2-m3-gguf 组成双路精排）
- 模型作用（通用）：0.6B 生成式重排序模型（Qwen3-Reranker-0.6B，Q8_0 量化约 610 MiB）：对“查询 + 候选文档”按指令输出相关性打分，可自定义排序指令，支持 100+ 语言、32K 上下文。
- 任务类型 / 批次：文本重排序（Text Reranking） · 第 3 批 · 1 个文件 · 609.5 MiB
- 原始发源地（上游）：Qwen/Qwen3-Reranker-0.6B（GGUF Q8_0 转换：ggml-org/Qwen3-Reranker-0.6B-Q8_0-GGUF） — https://www.modelscope.cn/models/ggml-org/Qwen3-Reranker-0.6B-Q8_0-GGUF
- 许可：Apache-2.0（可商用）
- 下载：`modelscope download --model PassByYou888/qwen3-reranker-0.6b-gguf --local_dir ./models/qwen3-reranker-0.6b-gguf`
- 单模型存档：https://www.modelscope.cn/models/PassByYou888/qwen3-reranker-0.6b-gguf ｜ 模型仓 ARCHIVE.md ｜ 总档案 models/qwen3-reranker-0.6b-gguf.md

## 相关链接

- 网站存档（可搜索、按任务与项目筛选）：https://zpascal.net/models.html
- ModelScope 总档案（数据集）：https://www.modelscope.cn/datasets/PassByYou888/z-model-library-archive
- ModelScope 组织主页：https://www.modelscope.cn/organization/PassByYou888
