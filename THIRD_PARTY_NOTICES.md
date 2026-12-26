# Third-Party Notices

Z-AgentHub is released under the MIT license. This file lists bundled and external components that require attribution or separate license review.

## Bundled Components

| Component | Location | License | Source |
| --- | --- | --- | --- |
| LingoFuse Python bindings | `src/lingofuse/` | MIT | LingoFuse project by PassByYou888 |
| json_repair utility | `src/lingofuse/json_repair/` | MIT | https://github.com/mangiucugna/json_repair |
| llama.cpp runtime binaries (b13723, optional) | `runtime/llama/<cpu|vulkan|cuda>/` | MIT | https://github.com/ggml-org/llama.cpp |

The `src/lingofuse/json_repair/` directory provides tolerant JSON parsing and repair. Its upstream project is MIT licensed. Copyright remains with the upstream authors and contributors. See `LICENSES/MIT-json_repair.txt`.

## External Dependencies Not Bundled

| Component | Purpose | License |
| --- | --- | --- |
| LingoFuse native runtime | Required for native LingoFuse IPC server mode | MIT project by PassByYou888 |
| Local or remote model services | Optional model providers | Provider or model licenses |
| MCP servers or external tools | Optional tools configured by user | Their own licenses |
| Microsoft MarkItDown | Optional RAG document-to-Markdown conversion | MIT (Microsoft) |

Microsoft MarkItDown is an optional external tool used by the RAG subsystem when installed (`pip install "markitdown[all]"`). It is not bundled; upstream project: https://github.com/microsoft/markitdown (MIT license).

## No Bundled Models or Keys

This repository does not bundle model weights, API keys, tokens, or third-party service accounts. Users must obtain and comply with the licenses and terms of any model or service they connect.

## Attribution Request

When redistributing modified versions, keep this notice, the root `LICENSE`, and the texts under `LICENSES/`. If a bundled component is updated, update this file and the matching license text in the same change.