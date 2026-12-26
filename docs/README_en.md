# Z-AgentHub Documentation

This directory is the topic-document entry point for Z-AgentHub. For positioning, maturity, and quick start, read the root [README](../README_en.md) first.

```mermaid
flowchart LR
    HOME["README overview"] --> ARCH["Architecture"]
    HOME --> LF["LingoFuse server"]
    HOME --> CLIENT["Client integration"]
    HOME --> DEP["Deployment and security"]
    HOME --> GUI["Native desktop console"]
    HOME --> RAG["RAG information support"]
    HOME --> LLAMA["llama.cpp runtime"]
    LF --> CLIENT
    ARCH --> LF
    ARCH --> DEP
```

| Document | Focus | Audience |
| --- | --- | --- |
| [ARCHITECTURE](ARCHITECTURE_en.md) | Layers, agent loop, storage, extension | Architects and core developers |
| [LINGOFUSE_SERVER](LINGOFUSE_SERVER_en.md) | LF contract, APIs, 26-language MCP coverage | Client and integration developers |
| [CLIENT_INTEGRATION](CLIENT_INTEGRATION_en.md) | Clients and 26-language MCP providers | Multilingual client authors |
| [DEPLOYMENT](DEPLOYMENT_en.md) | Config, auth, network, ops, troubleshooting | Deployment and ops teams |
| [DESKTOP_GUI](DESKTOP_GUI_en.md) | Desktop console, build, paths | Desktop users and developers |
| [INSTALL_GUIDE](INSTALL_GUIDE.md) | Windows / Linux installers, first-run model and runtime setup, Weaver, zWiki-LF (Chinese) | Installers and operators |
| [RAG_GUIDE](RAG_GUIDE_en.md) | MarkItDown, hybrid retrieval, APIs, demos | RAG users and integrators |
| [LLAMA_CPP_RUNTIME](LLAMA_CPP_RUNTIME_en.md) | Catalog, presets, compat, hosting, /api/llama | llama.cpp users and integrators |
| [RUNTIME_BACKENDS](RUNTIME_BACKENDS_en.md) | CPU / CUDA / vLLM backend selection, probing, console view, /api/runtime and CLI | Runtime users, deployment and API integrators |
| [UI_DESIGN](UI_DESIGN_en.md) | Web console paths, states, screenshots | Console users, frontend maintainers |
| [DESIGN](DESIGN.md) | Console tokens, components, rules (Chinese) | UI developers and reviewers |

## Minimum Verification Path

- Read the capability matrix and nine-stage record in the root [README](../README_en.md).
- Run all tests: `python -X utf8 -m unittest discover -s tests`.
- Check the LingoFuse server: `python src/hub_lf_server.py --config z_agenthub.json --once`.
- Connect the first multilingual client following the integration guide.
- Run `python demo/rag/01_markitdown_convert.py` and read the [RAG guide](RAG_GUIDE_en.md) for the full pipeline.
- Run `python src/llama_cli.py plan --model <model> --profile balanced` to build a llama.cpp launch plan, and read the [llama.cpp runtime guide](LLAMA_CPP_RUNTIME_en.md) for the parameter system.
- Run `python src/hub_runtime_backends.py --config z_agenthub.json backends` to probe CPU / CUDA / vLLM backends, and read the [runtime backends guide](RUNTIME_BACKENDS_en.md).
- Read the desktop console guide and build/run `bin\ZAgentHub.Desktop.exe` with `pmmake pmmake.pms --build --mode=Release`.

## Related Entries

- [中文文档索引](README.md)
- [中文 README](../README.md)
- [License and third-party notices](../THIRD_PARTY_NOTICES.md)