# Z-AgentHub 文档

本目录是 Z-AgentHub 的专题文档入口。项目定位、成熟度总览与快速开始请先阅读根目录 [README](../README.md)。

```mermaid
flowchart LR
    HOME["README 总览"] --> ARCH["架构设计"]
    HOME --> LF["LingoFuse 服务端"]
    HOME --> CLIENT["多语言客户端接入"]
    HOME --> DEP["部署与安全"]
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

## 最小验证路径

- 阅读根 [README](../README.md) 的能力矩阵与九阶段记录。
- 运行全量测试：`python -X utf8 -m unittest discover -s tests`。
- 用 `--once` 验证 LingoFuse 服务端：`python src/hub_lf_server.py --config z_agenthub.json --once`。
- 按客户端接入文档连接第一个多语言客户端。

## 相关入口

- [English Documentation Index](README_en.md)
- [English README](../README_en.md)
- [项目许可证与第三方声明](../THIRD_PARTY_NOTICES.md)