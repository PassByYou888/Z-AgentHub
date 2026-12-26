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
| [UI_DESIGN](UI_DESIGN.md) | Web 控制台结构、点击路径、状态与实机截图 | 控制台用户、前端维护者 |
| [DESIGN](DESIGN.md) | 控制台语义 token、组件规范与禁止清单 | 界面开发者、评审者 |
| [INSTALL_GUIDE](INSTALL_GUIDE.md) | Windows / Linux 一体化离线安装程序、首次模型与运行时配置、Weaver + zWiki-LF 使用与卸载 | 安装用户、运维人员 |
| [GPU_CAPABILITIES](GPU_CAPABILITIES.md) | 本地 GPU 绘画 / 图片判断 / 状态探活与 curl 示例 | GPU 部署者、API 接入方 |
| [RAG_GUIDE](RAG_GUIDE.md) | 文档转 Markdown、切块向量化、混合检索、接口与 Demo | RAG 使用者、API 接入方 |
| [LLAMA_CPP_RUNTIME](LLAMA_CPP_RUNTIME.md) | 参数目录、预设、兼容翻译、进程托管与 /api/llama 接口 | llama.cpp 使用者、API 接入方 |
| [RUNTIME_BACKENDS](RUNTIME_BACKENDS.md) | CPU / CUDA / vLLM 后端选择、探测、控制台视图、/api/runtime 与 CLI | 运行时使用者、部署与 API 接入方 |

## 最小验证路径

- 阅读根 [README](../README.md) 的能力矩阵与九阶段记录。
- 运行全量测试：`python -X utf8 -m unittest discover -s tests`。
- 用 `--once` 验证 LingoFuse 服务端：`python src/hub_lf_server.py --config z_agenthub.json --once`。
- 按客户端接入文档连接第一个多语言客户端。
- 运行 `python demo/rag/01_markitdown_convert.py` 体验文档转 Markdown，阅读 [RAG 指南](RAG_GUIDE.md) 了解 RAG 全链路。
- 运行 `python src/llama_cli.py plan --model <模型名> --profile balanced` 生成 llama.cpp 启动规划，阅读 [llama.cpp 运行时指南](LLAMA_CPP_RUNTIME.md) 了解参数体系。
- 运行 `python src/hub_runtime_backends.py --config z_agenthub.json backends` 探测 CPU / CUDA / vLLM 后端，阅读 [推理运行时后端指南](RUNTIME_BACKENDS.md) 了解切换方式。
- 阅读原生桌面控制台文档，使用 `pmmake pmmake.pms --build --mode=Release` 构建并运行 `bin\ZAgentHub.Desktop.exe`。

## 相关入口

- [English Documentation Index](README_en.md)
- [English README](../README_en.md)
- [项目许可证与第三方声明](../THIRD_PARTY_NOTICES.md)