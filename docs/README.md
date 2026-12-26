# Z-AgentHub 文档

本目录是 Z-AgentHub 的专题文档入口。项目定位、成熟度总览与快速开始请先阅读根目录 [README](../README.md)。

```mermaid
flowchart LR
    HOME["README 总览"] --> ARCH["架构设计"]
    HOME --> LF["LingoFuse 服务端"]
    HOME --> CLIENT["多语言客户端接入"]
    HOME --> DEP["部署与安全"]
    HOME --> GUI["原生桌面控制台"]
    HOME --> RAG["RAG 信息支持系统"]
    HOME --> LLAMA["llama.cpp 运行时"]
    HOME --> SEARCH["AI 搜索子系统"]
    LF --> CLIENT
    ARCH --> LF
    ARCH --> DEP
```

| 文档 | 关注点 | 建议读者 |
| --- | --- | --- |
| [ARCHITECTURE](ARCHITECTURE.md) | 分层架构、主循环、存储与扩展边界 | 架构师、核心开发者 |
| [LINGOFUSE_SERVER](LINGOFUSE_SERVER.md) | LF 服务契约、API、26 语言 MCP 覆盖与错误信封 | 客户端与集成开发者 |
| [CLIENT_INTEGRATION](CLIENT_INTEGRATION.md) | PasAgent、CppAgent、CsharpAgent 与 MCP provider 接入 | 多语言客户端作者 |
| [DEPLOYMENT](DEPLOYMENT.md) | 配置、鉴权、网络、运维与排错 | 部署与运维人员 |
| [DESKTOP_GUI](DESKTOP_GUI.md) | Lazarus + FPC 原生桌面控制台、点击路径与构建 | 桌面用户、界面开发者 |
| [GPU_CAPABILITIES](GPU_CAPABILITIES.md) | 本地 GPU 绘画 / 图片判断 / 状态探活与 curl 示例 | GPU 部署者、API 接入方 |
| [RAG_GUIDE](RAG_GUIDE.md) | 文档转 Markdown、切块向量化、混合检索、接口与 Demo | RAG 使用者、API 接入方 |
| [LLAMA_CPP_RUNTIME](LLAMA_CPP_RUNTIME.md) | 参数目录、预设、兼容翻译、进程托管与 /api/llama 接口 | llama.cpp 使用者、API 接入方 |
| [SEARCH_GUIDE](SEARCH_GUIDE.md) | 自研搜索插件、AI 改写、边搜边爬、站点深搜与接口 | AI 搜索使用者、API 接入方 |
| [ZSEARCH_STUDIO](ZSEARCH_STUDIO.md) | 原生桌面搜索工具、11 插件、反馈过滤与 CLI | 桌面用户、工具传播使用者 |
| [UI_DESIGN](UI_DESIGN.md) | ZSearch Studio 窗体、控件、主题与截图工艺 | 界面开发者、视觉复验者 |

## 最小验证路径

- 阅读根 [README](../README.md) 的能力矩阵与九阶段记录。
- 运行全量测试：`python -X utf8 -m unittest discover -s tests`。
- 用 `--once` 验证 LingoFuse 服务端：`python src/hub_lf_server.py --config z_agenthub.json --once`。
- 按客户端接入文档连接第一个多语言客户端。
- 运行 `python demo/rag/01_markitdown_convert.py` 体验文档转 Markdown，阅读 [RAG 指南](RAG_GUIDE.md) 了解 RAG 全链路。
- 运行 `python demo/search/01_plugins_catalog.py` 查看 11 个自研搜索插件，阅读 [AI 搜索指南](SEARCH_GUIDE.md) 了解搜索全链路。
- 运行 `python src/llama_cli.py plan --model <模型名> --profile balanced` 生成 llama.cpp 启动规划，阅读 [llama.cpp 运行时指南](LLAMA_CPP_RUNTIME.md) 了解参数体系。
- 阅读原生桌面控制台文档，使用 `pmmake pmmake.pms --build --mode=Release` 构建并运行 `bin\ZAgentHub.Desktop.exe`。
- 运行原生搜索工具 `bin\zsearch.exe`，阅读 [ZSearch Studio 说明](ZSEARCH_STUDIO.md) 了解桌面搜索闭环与 CLI。

## 相关入口

- [English Documentation Index](README_en.md)
- [English README](../README_en.md)
- [项目许可证与第三方声明](../THIRD_PARTY_NOTICES.md)