# ZSearch Studio 界面设计说明（Lazarus + FPC / LCL）

本文记录 ZSearch Studio 的界面工艺，遵循 Z 系 LCL 现行标准：文本 `.lfm` 窗体文件与
`.pas` 成对保存，禁止纯代码拼全部控件，正文不小于 12pt，使用真实截图做视觉复验。

## 1. 窗体与源码对应

| 窗体 | 设计文件 | 代码文件 | 用途 |
| --- | --- | --- | --- |
| 主窗体 | `searchtool\src\zsearch.main.lfm` | `zsearch.main.pas` | 搜索、结果、回答、日志、导出 |
| 设置窗体 | `searchtool\src\zsearch.settingsform.lfm` | `zsearch.settingsform.pas` | 计算源、抓取规模、凭证配置 |

- 主窗体根类名 `TSearchMainForm`，设置窗体根类名 `TSettingsForm`。
- 两个 `.lfm` 根节点均声明 `OnCreate`，关闭事件在主窗体声明 `OnCloseQuery` 与 `OnShow`。
- 工程在 `pmmake.pms` 的 `ZSearchStudio` 中登记全部 10 个单元。

## 2. 主窗体布局

自上而下分五个区域：

1. 顶部标题区：产品名、副标题、深色主题、设置、使用说明。
2. 搜索需求区：需求输入、结果类型、指定站点、计算源、开始搜索、停止。
3. 引擎插件区：11 个插件复选清单，配全选与清空。
4. 过滤区：必须包含、排除词、最低分、抓取页数、AI 二次判定、反馈学习、重新过滤。
5. 结果区：自定义页签条 + `AI 回答 / 结果详情 / 运行日志` 三页，底部状态面板。

结果区操作按钮：打开链接、复制链接、复制磁力、有用 +、不相关 −、导出报告。

## 3. 控件选用与工艺

| 控件 | 用途 | 工艺要点 |
| --- | --- | --- |
| `TEdit` | 搜索需求、站点、词表 | 进入窗体用 `ActiveControl` 设焦点 |
| `TComboBox` | 结果类型、计算源 | 固定下拉项，不开放自由输入 |
| `TCheckListBox` | 11 个引擎插件 | 短标签，避免右侧截断 |
| `TPageControl` + `TTabSheet` | 三页内容 | `ShowTabs=False`，页签自绘 |
| `TPanel` 页签条 | AI 回答 / 结果详情 / 运行日志 | 标签 `Tag=3` 映射强调色 |
| `TStringGrid` | 结果表 | `OnDrawCell` 自绘，`DrawTextW` 渲染中文 |
| `TMemo` | AI 回答、运行日志 | 只读，保留滚动条 |
| `TStatusBar` 替代品 | 底部状态 | 改用 `TPanel`，避免深色白条 |

- 底部状态用 `TPanel` 而不是 `TStatusBar`，解决 Win32 深色主题下白色状态条问题。
- 页签用 `TPanel + TLabel` 自绘，激活标签加粗并着强调色，浅深主题一致。
- 结果表列宽按主窗体宽度自适应，来源列不再被截断。

## 4. 主题系统

`zsearch.theme.pas` 统一管理浅色与深色两套颜色：

- 背景、面板、输入框、表格、按钮、禁用态、强调色、状态色集中定义。
- 通过控件 `Tag` 标记语义：`Tag=1` 面板背景，`Tag=3` 强调色标签。
- 切换主题后遍历控件重设颜色，并同步刷新页签高亮与状态栏。
- 字体：界面正文不小于 12pt，中文使用微软雅黑优先。

## 5. 截图与视觉复验

- 桌面不可见会话下 `BitBlt`、`PrintWindow` 会得到全黑图。
- 采用 `WM_PRINT`（`lParam=$3C`，含子控件与擦除背景）绘制到内存位图。
- 按 `GetWindowRect` 与 `GetWindowOrigin` 裁剪客户区，逐行拷贝像素保存 BMP。
- 截图后统一转 JPG 入库 `docs/images`，已复验浅色、深色、详情、日志、设置五张。
- 视觉验收点：无白条、无乱码、文字不截断、按钮对齐、弹窗完整不裁切。

## 6. 交互约定

- 回车开始搜索；双击结果打开链接。
- 搜索在后台线程执行，主线程只更新状态与结果，避免界面假死。
- 「重新过滤」只走规则与反馈，不重新联网，不调用 AI。
- 关闭窗体时若正在搜索，弹出确认并安全停止后台任务。
- 设置窗体打开时回填当前配置，保存后立即生效并写回配置文件。

## 7. 相关文档

- [ZSearch Studio 使用说明](ZSEARCH_STUDIO.md)
- [原生桌面控制台](DESKTOP_GUI.md)
- LCL 控件台账：知识库 `91_LAZARUS_UI\LCL\control-accumulation.md`