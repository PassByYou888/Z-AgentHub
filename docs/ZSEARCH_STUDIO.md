# ZSearch Studio：可独立传播的 AI 深度搜索桌面工具

ZSearch Studio 是 Z-AgentHub 生态中的原生桌面搜索工具（Lazarus + FPC / LCL）。
它把「计算源 → 多引擎搜索 → 边搜边爬 → 反馈信息过滤器 → 按结果类型输出」做成闭环，
可单独复制 `bin\zsearch.exe` 传播使用。

## 1. 定位与闭环

```mermaid
flowchart LR
    Q["搜索需求 / 指定站点"] --> R["计算源改写检索式"]
    R --> E["自研搜索插件（多选）"]
    E --> F["抓取正文与磁力"]
    F --> G["反馈信息过滤器"]
    G --> O["AI 回答 + 结果表 + 导出报告"]
    O -->|"有用 / 不相关"| FB["反馈学习库"]
    FB --> G
```

- 计算源三选一：本地模型（OpenAI 兼容地址）、DeepSeek、不使用模型（纯规则）。
- 搜索插件内置 11 个，全部用 Pascal 实现 HTTP 直连，不依赖外部程序或 Python。
- 反馈信息过滤器在工具内部完成二次过滤，不把原始结果直接丢给用户。
- 输出类型支持：信息、文档、文件、电影、视频、软件，另有自动判定。

## 2. 界面与点击路径

主窗体（`bin\zsearch.exe`）：

1. 在「搜索需求」输入一句话需求，可填「结果类型」「指定站点」。
2. 在「计算源」确认本地模型 / DeepSeek / 不使用模型。
3. 在「搜索引擎插件」勾选一个或多个插件，可用「全选」「清空」。
4. 展开「必须包含」「排除词」「最低分」「抓取页数」，决定是否启用「AI 二次判定」「反馈学习」。
5. 点击「开始搜索」；搜索中可点「停止」；结束后可点「重新过滤」只跑规则与反馈。
6. 点击页签「AI 回答 / 结果详情 / 运行日志」切换视图；双击结果打开链接。
7. 选中结果后可用「打开链接」「复制链接」「复制磁力」「有用 +」「不相关 −」「导出报告」。

设置窗体（主窗体右上角「设置」）：

1. 选择「计算源类型」，填写本地模型地址/模型名或 DeepSeek Key/模型/地址。
2. 点击「测试连接」验证模型是否可用。
3. 调整超时、每引擎上限、抓取页数、改写变体数，可填百度 Cookie 与 GitHub Token。
4. 点击「保存」，配置写入程序同目录 `zsearch.config.json`。

![ZSearch Studio 主界面浅色主题](images/zsearch-studio-light.jpg)

![ZSearch Studio 主界面深色主题](images/zsearch-studio-dark.jpg)

## 3. 11 个自研搜索插件

| 插件 | 入口 | 说明 | 当前网络实测 |
| --- | --- | --- | --- |
| bing | cn.bing.com | 必应网页搜索 | 可用 |
| so360 | www.so.com | 360 搜索 | 可用 |
| quark | m.sm.cn | 夸克 / UC 移动搜索 | 可用 |
| baidu | www.baidu.com | 百度网页搜索 | 匿名常触发安全验证，需 Cookie |
| duckduckgo | html.duckduckgo.com | DuckDuckGo HTML | 国内网络超时，海外可用 |
| github | api.github.com | GitHub 仓库搜索 | 可用，可填 Token 提速 |
| arxiv | export.arxiv.org | arXiv 论文 API | 可用 |
| hackernews | hn.algolia.com | Hacker News 搜索 | 可用 |
| stackoverflow | api.stackexchange.com | Stack Overflow 搜索 | 可用 |
| limetorrents | www.limetorrents.fun | 磁力结果页 + 详情页 magnet | 可用 |
| magnet_meta | www.limetorrents.fun | 磁力镜像聚合（做种排序） | 可用 |

说明：

- `magnet_meta` 原设计的 bt4g / btdig / solidtorrents 镜像在本次网络实测中不可达，
  现改为「LimeTorrents 按做种数排序 + 详情页 magnet 提取」的稳定磁力聚合入口。
- `baidu`、`duckduckgo` 在插件目录中保留但标注未验证；配置对应 Cookie 或在可访问网络下即可使用。
- 勾选多个插件时按插件并发抓取，结果按统一条目结构进入过滤与排序。

## 4. 反馈信息过滤器

过滤器分两层，先规则后 AI，所有分数与拦截原因都显示在结果表「状态」列。

| 步骤 | 作用 |
| --- | --- |
| 意图分类 | 按结果类型关键词判定信息/文档/文件/电影/视频/软件 |
| 词法打分 | 统计词覆盖、意图证据词、标题/摘要权重 |
| 硬条件 | 必须包含词未命中即拦截，命中排除词即拦截 |
| 最低分 | 低于阈值的条目拦截 |
| AI 二次判定 | 计算源可用时逐条给出保留/拦截意见 |
| 反馈学习 | 「有用」「不相关」写入 `zsearch.feedback.json` 影响后续排序 |

- 结果表列包括：勾选、标题、来源、分数、状态、大小/信息。
- 拦截状态示例：`命中排除词`、`低分过滤`、`AI 判定不相关`。
- 「重新过滤」不重新联网，复用已有条目按新词表与反馈重算。

## 5. 边搜边爬与磁力提取

- 每个插件先返回结果列表，再按「抓取页数」抓取排名靠前的详情页，抽取正文形成摘要。
- 摘要会与原始标题、来源一起进入过滤打分；结果详情页显示摘要、链接、磁力与打分原因。
- 磁力插件从详情页提取 `magnet:?xt=urn:btih:...`，解析 infohash、文件名与大小。
- 指定站点时，检索式自动附加 `site:` 限定，用于站内深搜。

![ZSearch Studio 结果详情](images/zsearch-studio-detail.jpg)

![ZSearch Studio 运行日志](images/zsearch-studio-log.jpg)

![ZSearch Studio 设置窗体](images/zsearch-studio-settings.jpg)

## 6. 计算源配置

| 模式 | 配置项 | 行为 |
| --- | --- | --- |
| 本地模型 | 本地模型地址、本地模型名 | OpenAI 兼容 `/chat/completions`，如 LM Studio |
| DeepSeek | DeepSeek Key、模型、地址 | 走 DeepSeek 官方 OpenAI 兼容接口 |
| 不使用模型 | 无 | 跳过改写、AI 判定与 AI 回答，仅规则与反馈 |

- 本地模型默认地址 `http://127.0.0.1:1234/v1`，默认模型 `qwen3-4b-instruct-2507`。
- Key 只写入本机 `zsearch.config.json`，不随仓库分发。
- 模型不可用时自动降级为纯规则模式，并在运行日志与状态栏提示。

## 7. 命令行模式

同一可执行文件同时提供 GUI、冒烟测试、自检与命令行：

```bat
bin\zsearch.exe
bin\zsearch.exe --cli --query="Lazarus FPC 教程" --provider=off --engines=so360,github --out=result.json
bin\zsearch.exe --selftest --out=selftest.txt
bin\zsearch.exe --smoke --out=smoke.json --shotdir=shots --bootlog=boot.log
bin\zsearch.exe --live="Lazarus FPC 教程" --shot=live.bmp --theme=dark --tab=answer
```

`--cli` 常用参数：`--query`、`--site`、`--provider=local|deepseek|off`、`--engines=a,b`、
`--include`、`--exclude`、`--min-score`、`--fetch-topn`、`--max-per-engine`、`--variants`、
`--timeout`、`--intent`、`--no-ai-filter`、`--no-feedback`、`--no-ai`、`--out`。

JSON 输出包含：`ok`、`query`、`intent`、`variants`、`raw`、`kept`、`answer_by_ai`、
`answer_error`、`engines`、`answer`、`log`、`items`。

## 8. 构建

```bat
pmmake pmmake.pms --dry-run
pmmake pmmake.pms --build --mode=Release
```

- 工程脚本：根目录 `pmmake.pms` 中的 `project ZSearchStudio`。
- 生成工程：`searchtool\src\zsearch.lpi`，产物 `bin\zsearch.exe`。
- 改动 `.lfm` 后需全量重建：`lazbuild --build-all searchtool\src\zsearch.lpi`。
- 源码位于 `searchtool\src`，界面采用 `.lfm + .pas` 成对设计，见 [UI_DESIGN](UI_DESIGN.md)。

## 9. 实跑验证记录

| 项目 | 结果 |
| --- | --- |
| `--selftest` | 26 项全部 PASS，`RESULT OK` |
| `--smoke` | 18 项全部 PASS，含主窗/设置窗/浅深主题截图 |
| 实网多引擎 CLI | 8 个插件同跑，原始 20+ 条，过滤后保留 7–10 条 |
| 本地模型实跑 | 改写 3 个检索式、AI 二次判定、带引用回答成功 |
| 磁力插件 | LimeTorrents 与磁力镜像均返回 magnet 与 infohash |
| GitHub 插件 | 查询 `ubuntu` 返回 4 条仓库结果 |
| 已知限制 | 百度匿名需验证；DuckDuckGo 国内超时 |

## 10. 合规与边界

- 工具只做公开网页检索与正文抓取，不破解登录、不绕过验证码。
- 「脱敏 / 绕着弯子搜」指查询改写、同义词与多引擎多路召回，不提供违法内容获取。
- 磁力插件只索引公开磁力元数据，不托管、不传输文件内容。
- 抓取频率受每引擎上限、超时与抓取页数限制，请遵守目标站点条款。

## 11. 相关文档

- [AI 搜索子系统指南](SEARCH_GUIDE.md)
- [原生桌面控制台](DESKTOP_GUI.md)
- [UI 设计说明](UI_DESIGN.md)