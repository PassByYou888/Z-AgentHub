# Z-AgentHub Documentation

This directory is the topic-document entry point for Z-AgentHub. For positioning, maturity, and quick start, read the root [README](../README_en.md) first.

```mermaid
flowchart LR
    HOME["README overview"] --> ARCH["Architecture"]
    HOME --> LF["LingoFuse server"]
    HOME --> CLIENT["Client integration"]
    HOME --> DEP["Deployment and security"]
    LF --> CLIENT
    ARCH --> LF
    ARCH --> DEP
```

| Document | Focus | Audience |
| --- | --- | --- |
| [ARCHITECTURE](ARCHITECTURE_en.md) | Layers, agent loop, storage, extension | Architects and core developers |
| [LINGOFUSE_SERVER](LINGOFUSE_SERVER_en.md) | LF service contract, APIs, error envelope | Client and integration developers |
| [CLIENT_INTEGRATION](CLIENT_INTEGRATION_en.md) | PasAgent, CppAgent, CsharpAgent connection | Multilingual client authors |
| [DEPLOYMENT](DEPLOYMENT_en.md) | Config, auth, network, ops, troubleshooting | Deployment and ops teams |

## Minimum Verification Path

- Read the capability matrix and nine-stage record in the root [README](../README_en.md).
- Run all tests: `python -X utf8 -m unittest discover -s tests`.
- Check the LingoFuse server: `python src/hub_lf_server.py --config z_agenthub.json --once`.
- Connect the first multilingual client following the integration guide.

## Related Entries

- [中文文档索引](README.md)
- [中文 README](../README.md)
- [License and third-party notices](../THIRD_PARTY_NOTICES.md)