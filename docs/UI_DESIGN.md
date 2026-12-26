# Z-AgentHub Web 控制台 UI 设计说明

本页记录浏览器控制台（`src/console_assets/`）v3 重构后的界面结构、每个页面的点击路径、状态与实机验证结果。设计 token 与组件规范见 [DESIGN](DESIGN.md)；原生桌面控制台见 [DESKTOP_GUI](DESKTOP_GUI.md)。

- 入口：启动 Hub 后访问 `http://127.0.0.1:<port>/`（默认端口见配置 `deployment.port`）。
- 结构：`index.html` 只写结构，`styles.css` 顶层是浅色 / 深色两套语义 token，`app.js` 管理状态、请求与交互。
- 约束：CSP 为 `default-src 'self'`，因此没有内联脚本、内联样式、外部字体或外部图标库；图标是内联 SVG，全部样式走 token。

## 1. 信息架构

```
登录页（令牌 / 本机免鉴权）
└─ 应用外壳
   ├─ 侧栏：品牌 → 分组导航 → 用户卡 → 主题（浅色 / 深色）→ 退出登录
   ├─ 顶栏：页面标题 + 副标题 · 连接状态胶囊 · 刷新 · 命令面板按钮
   └─ 内容区（单页切换，8 个视图）
      运行：总览 / 推理运行时 / 对话 / 任务 / 工作流 / 触发器
      知识：知识织机
      管理：系统与安全
```

- 导航分组把「日常值守」「知识沉淀」「部署管理」分开，`aria-current="page"` 标出当前视图；当前项用左侧 3px 强调条 + 浅强调底。
- 顶栏吸顶，标题与浏览器标题同步（`总览 · Z-AgentHub 控制台`），副标题一句话说明本页能做什么；任一视图里顶部操作顺序固定为 状态 → 刷新 → 命令。
- 全局只有一个命令面板入口和一个刷新按钮，避免顶栏按钮膨胀。

![总览（浅色）](images/console/dashboard-light.png)

## 2. 页面与点击路径

### 2.1 登录页 `/`

![登录页（浅色）](images/console/login-light.png)

- 输入部署配置里的访问令牌 → 点「连接中枢」（提交时按钮变为「正在连接…」并禁用）。
- 本机调试：服务以 `--no-auth` 启动时，可直接点「本机免鉴权连接（--no-auth）」。
- 令牌只写 `sessionStorage`，关闭标签页即失效；失败时在表单下方显示原因与下一步。
- 令牌或 401 失效会自动回到本页并提示「登录已失效，请重新输入访问令牌。」
- 登录页同样有浅色 / 深色两套：`#theme=dark` 直接打开深色。

![登录页（深色）](images/console/login-dark.png)

### 2.2 总览

点击路径：侧栏「总览」，或任何页面按 `Ctrl+K` → 输入「总览」→ `Enter`。

- 顶部指标条一次展示 8 项真实数据：Hub 版本、工具数、连接器在线、任务、工作流、子智能体、触发器、检查点。
- 「连接器健康」列出内置 / LingoFuse / MCP 状态；「最近任务」取最近 6 条，右上角「查看全部」跳到任务页。
- 「能力摘要」展示工作区、语言、模型、权限模式、编排、部署租户。
- 最近任务为空时显示空态和「去创建任务」按钮。

### 2.3 对话

点击路径：侧栏「对话」。

![对话页（浅色）](images/console/chat-light.png)

- 顶部会话工具栏：会话下拉、「新建会话」「清空历史」「删除会话」（危险动作默认浅红底红字）。
- 输入区是一个整块圆角容器：上方示例问题 chips（点一下填入输入框，可改写再发），容器内是文本域 + 底栏（左侧子智能体下拉与「实时等待回答」复选，右侧「停止生成 / 发送」），容器下方一行免责说明。
- `Enter` 发送，`Shift+Enter` 换行；发送后主按钮原位变为「停止生成」。
- 用户气泡浅强调底、右下角小圆角；助手气泡次级面 + 边框、左上角小圆角；元信息在气泡内顶部，动作在底部。

![真实对话（浅色）](images/console/chat-conversation-light.png)

- 流式回答时气泡显示光标；滚动时若用户向上翻阅，不再强制拉到底部，右下角出现「跳到最新」。
- 回答完成后出现「复制回答」；历史消息同样可复制。
- 点「停止生成」：调用任务取消接口并中止事件流，已生成内容保留并标注「（已停止，以上为已生成内容）」，主按钮恢复为「发送」。

![停止生成后的保留内容（浅色）](images/console/chat-stopped-light.png)

深色界面下的对话页：

![对话页（深色）](images/console/chat-dark.png)

### 2.4 任务

点击路径：侧栏「任务」；或总览「最近任务 → 查看全部」；或总览空态「去创建任务」。

- 上方「新建后台任务」：任务描述、子智能体、任务名称（可选）、「提交任务」。
- 左列任务列表（副标题「按提交时间倒序」）：按状态筛选（全部 / 运行中 / 排队中 / 成功 / 失败 / 已取消），行内显示标题、ID、时间、中文状态徽标、类型、尝试次数。
- 右列任务详情：点选任务后显示状态、类型、智能体、尝试次数、父任务、时间、错误、回答与原始结果；运行中可取消，失败或取消可恢复，底部可回滚到检查点。

![任务列表（浅色）](images/console/tasks-light.png)

![任务列表与详情（浅色）](images/console/tasks-detail-light.png)

### 2.5 工作流

点击路径：侧栏「工作流」。

- 每个工作流一张面板：图标 + 名称 + 副说明、节点数徽标、节点清单（类型 / 智能体 / 依赖 / 模板）、输入、可选变量 JSON、「运行工作流」。
- 未配置工作流时显示空态，提示在 `orchestration.workflows` 中声明 DAG。

![工作流（浅色）](images/console/workflows-light.png)

### 2.6 触发器

点击路径：侧栏「触发器」。

- 「触发器控制」列出 interval / once / event 触发器：启用徽标、类型、下次或执行时间、动作摘要、运行次数与上次 / 下次时间；右上角「运行到期触发器」。
- 「发送事件」：事件名称 + 可选负载 JSON +「发送事件」。

![触发器（浅色）](images/console/triggers-light.png)

### 2.7 知识织机（v3 工作台布局）

点击路径：侧栏「知识织机」。

![知识织机（浅色）](images/console/weaver-light.png)

- 顶部四项指标：RAG 文档数（含分块数）、向量维度（含嵌入模型名）、上传上限、Wiki 页面数。
- 主列 ①「知识库检索与问答」：一条放大镜搜索条内嵌输入框和「RAG 问答 / 只检索」；结果区用回答卡展示（标签 + 问题 + 正文 + 分隔的模型 / 检索模式 / 引用分块 / 耗时元信息），下面是命中卡列表（引用号块 + 标题 + 右对齐相关度 + 来源行 + 片段）。
- 主列 ②「已入库文档」：副标题实时显示「共 N 篇已入库 · 匹配 M 篇」，右侧带放大镜的筛选框 +「刷新」；每篇一张文档卡（标题、来源 · 转换器 · 块数 · 字数、标签胶囊、右侧「查看 MD / 提交到 Wiki / 删除」）；点「查看 MD」在列表下方展开文档预览（标题 + 关闭 + 等宽 Markdown 预览框）；空库与无匹配分别给出带下一步的空态。
- 侧列 ①「上传文档」：虚线拖放区（圆形上传图标 + 拖放/点选提示 + 支持格式说明）、已选文件队列（文档图标 + 文件名 + 大小 + 移除）、标题与标签、通栏主按钮「转换并入知识库」、上传结果原地显示。
- 侧列 ②「本地路径摄取」：输入路径、可选标题与标签、「摄取本地文档」、结果原地显示。
- 侧列 ③「Wiki 互通」：状态胶囊、Wiki 地址 / 上次同步信息格、「同步 Wiki 到 RAG」「全量重同步」「在 Wiki 中搜索」。

检索结果态（浅色）：

![知识织机检索结果（浅色）](images/console/weaver-search-light.png)

深色界面下的同一页与检索结果：

![知识织机（深色）](images/console/weaver-dark.png)

![知识织机检索结果（深色）](images/console/weaver-search-dark.png)

文档 Markdown 预览：

![知识织机文档预览（浅色）](images/console/weaver-docdetail-light.png)

### 2.8 推理运行时（1.1.2 新增）

点击路径：侧栏「运行 → 推理运行时」。副标题「在本机 CPU、CUDA、Vulkan 与 vLLM 之间选择并启停推理后端」。

- 「当前运行时」摘要条：顶部小卡片显示当前选择、生效后端、可用后端数量与模型端点。
- 「推理后端」五张 `.runtime-card` 卡片（自动选择 / CPU · llama.cpp / CUDA · llama.cpp / Vulkan · llama.cpp / vLLM，1.1.3 新增 Vulkan）：每张带单选框、一句话说明、可用性标签（可用 / 不可用 / 未验证）与探测详情（二进制名、GPU 数量、vLLM 版本等）；当前生效与当前选中的卡片高亮并标注。选 vLLM 或选中任意后端时下方出现/更新 `.runtime-note` 参数区（vLLM 模型、端口、张量并行卡数、显存占用比例、最大上下文长度）。
- 动作条：「保存并应用」（主按钮，写回配置并原地重载 Hub）、「启动」「停止」「重启」「查看日志」「刷新」；`viewer` 角色下按钮锁定为只读并给出提示；结果在 `#runtime-action-status` 原地显示，错误走 toast。
- 「运行状态」键值网格与「运行日志」等宽日志框（`vllm-server.log` 尾部），支持再次点击折叠。

![推理运行时（浅色）](images/console/runtime-light.png)

![推理运行时（深色）](images/console/runtime-dark.png)

### 2.9 系统与安全

点击路径：侧栏「系统与安全」。

- 「配置与部署」：Hub 版本、监听地址、鉴权状态、令牌数量、角色、租户、当前用户、工作区；右上角「热重载配置」。
- 「检查点」：列表与回滚按钮；为空时给出空态说明。
- 「健康与清单原始数据」：`health` / `manifest` / `tools` 三个标签页切换，`<pre>` 等宽展示，可键盘聚焦滚动。

![系统与安全（浅色）](images/console/system-light.png)

### 2.10 命令面板与深色界面

点击路径：顶栏「命令 Ctrl K」或按 `Ctrl+K`（macOS `⌘K`）。

![命令面板（浅色）](images/console/palette-light.png)

- 可执行：跳转 8 个视图、刷新数据、切换浅色界面 / 深色界面、退出登录。
- 输入即过滤；`↑` `↓` 选择，`Enter` 执行，`Esc` 或点击遮罩关闭并把焦点还给触发按钮。

![命令面板（深色）](images/console/palette-dark.png)

深色界面与浅色使用同一套语义 token、同一套组件，只换一组取值：

![总览（深色）](images/console/dashboard-dark.png)

## 3. 状态与反馈覆盖

- **加载中**：顶部状态胶囊先显示「连接中…」，连接后变「健康 / 本机免鉴权 / 存在告警」。
- **连接失败**：内容区顶部横幅显示原因和「重试连接」按钮，同时保留一次错误 toast。
- **登录失败**：表单下方 `role="alert"` 区分「令牌无效」与「服务不可达」，并给出下一步。
- **空列表**：统一用 `.empty-state` 说明为什么空、点哪里继续，覆盖最近任务、任务、工作流、触发器、检查点、已入库文档（细分「知识库还是空的」与「没有匹配的文档」）。
- **禁用态**：灰底灰字加 `cursor: not-allowed`；提交期间按钮禁用，登录按钮同时把文案改为「正在连接…」。
- **流式回答**：气泡显示光标，元信息实时显示「思考中 / 第 N 步 / 调用工具 / 工具完成」。
- **停止生成**：取消任务并中止事件流，保留已生成文本并标注已停止，可复制，主按钮恢复为「发送」。
- **成功与失败**：toast 正常 3.6 秒、错误 8 秒且 `role="alert"`；任务、上传、Wiki、RAG 结果都在原地展示。
- **危险动作**：全部带文字（取消任务、恢复、清空历史、删除会话、回滚），默认浅红底，悬停转实心红。
- **主题切换**：侧栏分段控件点选即切并写入 `localStorage`，toast 提示「主题已切换为浅色 / 深色」。

## 4. 键盘与可访问性

- 首个可聚焦元素是「跳到主内容」跳转链接。
- 所有可交互元素有 2px 实线 `:focus-visible` 焦点环，偏移 2px（输入框与搜索条 1px）；对话输入容器的焦点环画在容器上，textarea 自身不再叠第二层。
- 导航用 `aria-current="page"`，对话记录 `role="log" aria-live="polite"`，toast 与错误横幅按 `status` / `alert` 区分，标签页用 `role="tablist"` / `aria-selected`，主题分段用 `role="radiogroup"` + `aria-checked`，命令面板 `role="dialog" aria-modal="true"` + `role="listbox"`。
- 输入框、下拉框、文本域全部有显式 `label` 或 `aria-label`；文件移除按钮带「移除 文件名」的 `aria-label`。
- 装饰 SVG 标记 `aria-hidden="true"`，不留无语义图标按钮（命令面板按钮带文字与快捷键提示）。

## 5. 主题与响应式

- 主题只有两套：浅色 UI 与深色 UI（默认浅色），存 `localStorage`（`z_agenthub_theme`），不提供「跟随系统」，样式表只写 `:root` 与 `:root[data-theme="dark"]` 两块。
- 启动 hash 支持 `#theme=light|dark` 做预览，`#token=…&view=…` 组合不变。
- 断点：≤1280px 织机侧列收窄到 340px；≤1100px 工作流单列、织机变成单列且侧列三块自动成栅格、搜索条按钮落到下一行；≤900px 侧栏变成顶部导航条、面板改单列、指标条改两列、对话与表单控件整行；≤640px 文档卡动作换行；≤560px 顶栏操作换行。
- 窄屏（390×844）实测无横向溢出：

![窄屏总览](images/console/mobile-dashboard-light.png)

![窄屏对话](images/console/mobile-chat-light.png)

![窄屏知识织机（浅色）](images/console/mobile-weaver-light.png)

![窄屏知识织机（深色）](images/console/mobile-weaver-dark.png)

## 6. 实机验证记录（2026-12-27，v3 / v4）

- 环境：本机临时实例（`--no-auth`、独立工作区、2 个触发器、1 个工作流、启用 RAG 并真实摄取 3 份仓库文档），Edge Chromium 无头浏览器经 DevTools 协议驱动，桌面视口 1440×900、窄屏 390×844。
- 覆盖：登录页 × 浅深、7 个视图 × 浅深、织机检索结果态 × 浅深、织机文档预览、任务详情选中态、命令面板 × 浅深、真实对话（流式回答 + 复制）、停止生成、窄屏总览 / 对话 / 织机 × 浅深，共 28 张截图；每张记录 `jsErrors=0`、`hOverflow=0`、`#theme-switch .theme-opt` 数量为 2 且 `data-theme` 与打开参数一致。
- 对比度：`ui_audit.py contrast --strict` 对两套皮肤 34 组关键配色实测，0 项不达标；`ui_audit.py scan` 对 `src/console_assets` 未发现令牌块之外的裸色值或像素字号。
- 真实数据链路：通过控制台提交任务、发起对话、停止生成、查看任务详情、织机检索与文档预览均走真实 `/api/*`，未使用假数据或占位图。
- 回归测试：全量 `unittest` 227 项通过；`styles.css` 仍含 `--accent`，`index.html` 保留 `id="chat-session"`、`id="chat-new-btn"`、`id="chat-wait"` 与脚本引用。

### v5（1.1.3）增量说明

- 1.1.3 在「推理运行时」视图新增第 5 张后端卡片 `Vulkan · llama.cpp`（由 `/api/runtime/backends` 动态渲染，样式复用既有 `.runtime-card` 与徽标）；自动探测文案更新为 `CUDA → Vulkan → vLLM → CPU`；Windows / Linux 安装包内置 CPU / Vulkan / CUDA 三选一 llama.cpp 运行时。

### v4（1.1.2）增量验证

- 新增「推理运行时」视图（`#view-runtime`）：浅深两套皮肤与 390×844 窄屏截图；四张后端卡片（自动 / CPU / CUDA / vLLM）在临时验证实例中按真实探测结果渲染（本机 LM Studio 目录下 CPU / CUDA 构建均被发现），选中高亮、不可用标签、vLLM 表单与日志折叠逐项目检；`jsErrors=0`、`hOverflow=0`、`#theme-switch .theme-opt` 仍为 2。
- 对比度：`contrast_v4.json` 覆盖 47 组关键配色，`--strict` 0 项不达标；`ui_audit.py scan` 新样式无裸色值（仅既有 token 块）。
- 回归测试：全量 `unittest` 252 项通过（含 `tests/test_hub_runtime_backends.py` 25 项）。

### RAG 实跑报告页（v6，2026-12-27）

`demo/rag/08_rag_report_html.py` 的离线报告页按 v3 设计系统重构，设计文件在 `demo/rag/report_assets/`，与 Web 控制台共用同一套语义令牌（见 [DESIGN](DESIGN.md) §8）。

**信息架构**

```text
RAG 实跑报告（单文件 HTML）
├─ 侧栏
│  ├─ 品牌：Z · Z-AgentHub / RAG 实跑报告
│  ├─ 报告：总览 · 检索命中 · 引用问答 · 知识库文档（计数）
│  ├─ 说明：链路与口径
│  └─ 页脚：数据来源说明 + 主题分段（浅色 | 深色）
└─ 主区：顶栏（视图标题 / 副说明 / RAG 状态胶囊 / 生成时间）
   ├─ #view-overview   指标条 6 格 → 检索配置 + 本次实跑记录 → 六步链路瓦片
   ├─ #view-search     逐问 Q1..Q3：模式 / top_k / 命中数 / 耗时 / 模型 + 命中卡 ×3
   ├─ #view-answer     回答卡（问题、正文、模型 / 引用 / tokens）+ 引用来源 + 复制回答
   ├─ #view-docs       共 N 篇徽标 + 筛选输入 + 文档卡（来源 / 块 / 字 / 时间 / 标签 / 转换器）
   └─ #view-pipeline   端到端数据流 + 接口与工具 + 评分与口径
```

**点击路径（人工验收）**

1. 打开报告 → 默认浅色总览；点右下「深色」→ 整页切深色，刷新后保持；方向键可在两段间切换。
2. 点侧栏「检索命中」→ 顶部标题 / 副说明 / 文档标题与 `#search` 同步，展示 3 问 × 3 条命中与分值拆解；切「引用问答」→ 点「复制回答」→ 按钮旁显示「已复制」。
3. 点侧栏「知识库文档」→ 在筛选框输入 `docx` → 仅剩 Word 文档且徽标显示「匹配 1 / 共 4 篇」；输入 `zzz` → 出现空态「没有匹配的文档」与「清空筛选」按钮，点击后恢复 4 篇。
4. 总览「本次实跑记录」底部三个快捷按钮（`data-goto`）分别跳到检索命中 / 引用问答 / 知识库文档。
5. 深链：`?theme=dark#docs` 同时命中深色皮肤与文档视图。

**截图（`docs/images/rag-ui/`，14 张）**

| 文件 | 内容 |
| --- | --- |
| `ragui-01` / `ragui-02` | 总览 · 浅色 / 深色（1440×1030） |
| `ragui-03` / `ragui-04` | 检索命中 · 浅色 / 深色（1440×1790） |
| `ragui-05` / `ragui-06` | 引用问答 · 浅色 / 深色（1440×760） |
| `ragui-07` / `ragui-08` | 知识库文档 · 浅色 / 深色（1440×760） |
| `ragui-09` / `ragui-10` | 链路与口径 · 浅色 / 深色（1440×920） |
| `ragui-11` ~ `ragui-14` | 手机 390×844：总览浅色、文档浅色、问答深色、检索深色 |

![RAG 报告总览（浅色）](images/rag-ui/ragui-01-overview-light.png)

![RAG 报告总览（深色）](images/rag-ui/ragui-02-overview-dark.png)

![RAG 报告检索命中（浅色）](images/rag-ui/ragui-03-search-light.png)

![RAG 报告引用问答（深色）](images/rag-ui/ragui-06-answer-dark.png)

![RAG 报告知识库文档（深色）](images/rag-ui/ragui-08-docs-dark.png)

![RAG 报告链路与口径（深色）](images/rag-ui/ragui-10-pipeline-dark.png)

![手机窄屏总览（浅色）](images/rag-ui/ragui-11-mobile-overview-light.png)

![手机窄屏检索命中（深色）](images/rag-ui/ragui-14-mobile-search-dark.png)

**实机验证记录**

- 数据链路：隔离工作区 + 独立 RAG 索引的临时 Hub（`--no-auth`，127.0.0.1:19261），本机 GPU embedding 模型（768 维）与本地模型完成真实入库（4 文档 / 13 分块 / 13 向量）、3 次混合检索（每次 3 条命中）与 1 次引用问答（3 条引用、tokens 331 + 83 = 414）；报告由 `08_rag_report_html.py` 现场生成，未手工改数。
- 交互走查（Edge CDP，1440×1000 起）：14 项全部通过——初始浅色总览、点击深色与 `localStorage` 持久化、方向键切换、导航切换与 `#hash` / 标题同步、3 问题块 9 命中卡、总览快捷跳转、文档筛选（docx→1 / PDF→1 / zzz→空态 / 清空恢复）、真实鼠标点击复制回答（已复制）、`hashchange`、4 档宽度（1440 / 1100 / 900 / 390）× 5 视图横向溢出为 0、深链 `?theme=dark#docs`、运行期 0 JS 异常与 0 `console.error`。
- 静态门禁：`ui_audit.py scan report.tokens.css report.css report.js` → 违规裸值 0 处（令牌文件 1 个豁免）；`ui_audit.py contrast --file contrast.json --strict` → 54 组（27 对 × 双皮肤）全部达标。
- 截图：14 张全部通过视口仿真截取，每张校验 `over=0`、皮肤与视图同 URL 参数一致、`jsErrors=0`。
- 回归测试：新增 `tests/test_rag_report_ui.py` 15 项通过；全量 `unittest` 268 项中 267 项通过，唯一失败为既有的 `test_vulkan_backend_and_bundled_runtime`（本机同时具备 CUDA，探测返回 `cuda` 而用例预期 `vulkan`），与本改动无关。

## 7. 已知边界

- 只在 Windows Edge（Chromium）上实测；Chrome、Firefox、Safari 未逐一手测，但未使用 Chromium 专有 CSS。
- 未做打印样式；未做 PWA 离线缓存。
- 界面文案以中文为主，未提供英文界面切换。
- 织机截图里的三篇文档与对话截图里的历史消息来自临时验证工作区（仓库文档副本 + 上一轮本地演示实例留下的记录），不是仓储内的固定演示数据。