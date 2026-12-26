# RAG Information Support Guide

Z-AgentHub ships a built-in **RAG (Retrieval-Augmented Generation) information support subsystem**. It converts Word, PDF, HTML, Excel, PowerPoint, and Markdown documents into Markdown, chunks them by heading level, and stores them in a local knowledge base. When a question arrives, it retrieves the most relevant chunks, numbers them, and hands them to the model so the answer cites its sources as `[1]`, `[2]`, and so on.

- Document conversion prefers Microsoft's open-source **MarkItDown** (MIT license) and falls back to a built-in converter when it is not installed.
- Embeddings come from any OpenAI-compatible `/v1/embeddings` endpoint, such as a local GPU embedding model.
- Retrieval is a hybrid of BM25 keyword scoring and dense cosine similarity; when the embedding backend is unavailable the query degrades to BM25 only and reports the reason in `degraded`.
- One knowledge base serves the HTTP API, the OpenAI-compatible relay, the MCP server, agent tools, and the CLI.

![RAG report overview (v3 two-skin UI)](images/rag-ui/ragui-01-overview-light.png)

## Data Flow

```mermaid
flowchart LR
    DOC["Word / PDF / HTML / MD"] --> CONV["MarkItDown to Markdown"]
    CONV --> CHUNK["Heading-aware chunks + overlap"]
    CHUNK --> EMB["/v1/embeddings vectors"]
    EMB --> STORE[".z_agenthub/rag store"]
    Q["Question"] --> SEARCH["BM25 + dense hybrid search"]
    STORE --> SEARCH
    SEARCH --> CTX["Numbered context + citations"]
    CTX --> LLM["Model answer with citations"]
```

## Document Conversion with MarkItDown

[MarkItDown](https://github.com/microsoft/markitdown) is an open-source document conversion tool from Microsoft (MIT license) that turns Word, PDF, PowerPoint, Excel, and HTML into Markdown. Markdown keeps structure, is compact, and chunks cleanly, which makes it the preferred intermediate format before ingestion.

```powershell
pip install "markitdown[all]"
```

| Input | Converter | Notes |
| --- | --- | --- |
| `.md` / `.txt` | passthrough | kept as-is before chunking |
| `.docx` | MarkItDown | paragraphs and headings to Markdown |
| `.pdf` | MarkItDown | text layer extraction |
| `.html` / `.htm` | MarkItDown | strips tags, keeps headings |
| `.xlsx` / `.pptx` | MarkItDown | tables and slides to Markdown |
| other / missing | built-in fallback | best-effort plain text |

- Converted Markdown is stored under `converted/` inside the knowledge base for review.
- `POST /api/rag/convert` and the `rag_convert_document` tool convert without indexing.
- MarkItDown is an optional external dependency and is not bundled; see [THIRD_PARTY_NOTICES](../THIRD_PARTY_NOTICES.md).

## Configuration

Add or edit the `rag` section in `z_agenthub.json` (`z_agenthub.example.json` ships with it disabled):

```json
{
  "rag": {
    "enabled": true,
    "store_dir": ".z_agenthub/rag",
    "embed_backend_url": "http://127.0.0.1:1234/v1",
    "embed_model": "text-embedding-nomic-embed-text-v1.5",
    "chunk_size": 800,
    "chunk_overlap": 120,
    "top_k": 5,
    "alpha": 0.65,
    "hybrid": true,
    "allow_outside_workspace": true
  }
}
```

| Field | Default | Meaning |
| --- | --- | --- |
| `enabled` | `false` | enable the RAG subsystem |
| `store_dir` | `.z_agenthub/rag` | knowledge base directory |
| `embed_backend_url` | empty | OpenAI-compatible `/v1` base URL |
| `embed_model` | `text-embedding-nomic-embed-text-v1.5` | embedding model name |
| `embed_mode` | `auto` | `auto`, `openai`, or `hash` offline fallback |
| `chunk_size` | `800` | max characters per chunk (100–8000) |
| `chunk_overlap` | `120` | overlap between adjacent chunks |
| `top_k` | `5` | default number of hits (1–50) |
| `alpha` | `0.65` | dense weight in the hybrid score (0–1) |
| `hybrid` | `true` | enable hybrid retrieval |
| `allow_outside_workspace` | `false` | allow ingesting paths outside the workspace |
| `use_markitdown` | `true` | prefer MarkItDown over the built-in converter |
| `max_context_chars` | `6000` | context character budget for answers |

Environment variables `Z_AGENTHUB_RAG_EMBED_BACKEND_URL`, `Z_AGENTHUB_RAG_EMBED_MODEL`, and `Z_AGENTHUB_RAG_STORE_DIR` override the matching fields when the config value is empty. Switching the embedding model or moving away from hash vectors requires `POST /api/rag/reindex` first; mixed vector spaces are rejected with a clear message.

## Storage Layout

```text
.z_agenthub/rag/
  documents.json      # doc_id, title, source, tags, converter
  chunks.jsonl        # chunk_id, doc_id, heading path, text, chars
  embeddings.jsonl    # chunk_id and float vectors
  meta.json           # model, dimension, mode, stats, file stamp
  converted/*.md      # Markdown produced by MarkItDown
```

- Document IDs are the first 12 hex characters of the content SHA-256, so identical content is ingested once.
- Re-ingesting the same source path replaces the old document; directory ingestion reports `ingested` and `unchanged` counts.
- When several processes share one store, `meta.json` fingerprinting detects external writes and reloads automatically.

## Chunking and Scoring

Chunks follow Markdown headings and keep a heading path such as `Title › H1 › H2`. Long sections are split by paragraph and sentence up to `chunk_size` characters, with `chunk_overlap` characters of shared context between neighbours.

Tokenization lowercases English words and uses CJK bigrams for Chinese, plus numeric tokens, so mixed-language queries work. With dense cosine similarity $d$ and BM25 normalized by the best candidate $b_{norm}$:

\[
score = \alpha \cdot d + (1 - \alpha) \cdot b_{norm}, \quad \alpha \in [0, 1]
\]

- `alpha = 0.65` favours semantics with keyword support; `alpha = 1` is dense only (`retrieval_mode=dense`); `hybrid=false` is BM25 only.
- On embedding backend failures the query degrades to BM25 and explains why in `degraded`.

`/api/rag/ask` retrieves the top-k chunks, builds numbered context and a citation list, and calls the model configured in the Hub. Numbers in the answer map back to `citations` entries with title path and score.

## API Summary

### Hub HTTP API

| Method and path | Role | Purpose |
| --- | --- | --- |
| `GET /api/rag/status` | viewer | index stats, embedding probe, MarkItDown version |
| `GET /api/rag/documents` | viewer | list documents |
| `POST /api/rag/search` | viewer | hybrid search with `top_k` / `alpha` / `doc_id` |
| `POST /api/rag/ingest` | operator | ingest `path` or inline `text` |
| `POST /api/rag/ask` | operator | retrieve and generate a cited answer |
| `POST /api/rag/convert` | operator | convert a document to Markdown preview |
| `POST /api/rag/reindex` | operator | rebuild all vectors |
| `DELETE /api/rag/documents/{id}` | operator | delete a document |
| `POST /api/rag/reset` | admin | clear the knowledge base |

### Relay

| Method and path | Purpose |
| --- | --- |
| `GET /v1/rag/status` | status summary of the same store |
| `POST /v1/rag/search` | retrieval for any HTTP client |
| `GET /health` | includes `rag` stats when enabled |

### MCP and Agent Tools

| Tool | Risk | Purpose |
| --- | --- | --- |
| `rag_search` | read | hybrid search with sources and heading paths |
| `rag_ingest` | write | ingest a file, directory, or inline text |
| `rag_list_documents` | read | list documents in the store |
| `rag_convert_document` | read | convert to Markdown, optionally save `.md` |

The tools are visible through the Hub `POST /mcp` JSON-RPC endpoint, LingoFuse `tools` / `call`, and the built-in agent loop, which decides on its own when to retrieve first.

### CLI

```powershell
python src/rag_cli.py --config z_agenthub.json status
python src/rag_cli.py --config z_agenthub.json convert report.pdf -o docs/report.md
python src/rag_cli.py --config z_agenthub.json ingest docs/handbook.docx --tags manual
python src/rag_cli.py --config z_agenthub.json search "alpha meaning in hybrid search" --top-k 3
python src/rag_cli.py --config z_agenthub.json ask "What role does the local GPU play in RAG?"
python src/rag_cli.py --config z_agenthub.json docs
python src/rag_cli.py --config z_agenthub.json delete doc_xxxxxxxxxxxx
python src/rag_cli.py --config z_agenthub.json reindex
python src/rag_cli.py --config z_agenthub.json reset --yes
```

All subcommands accept `--json`.

## Evaluation

`demo/rag/05_rag_eval_demo.py` runs 7 questions against 4 sample documents (Markdown, Word, PDF, HTML):

| Config | Chunks | Hit@1 | Hit@3 | MRR | KW@3 | avg_ms |
| --- | --- | --- | --- | --- | --- | --- |
| chunk=300 · hybrid α=0.65 | 14 | 1.000 | 1.000 | 1.000 | 1.000 | 30.45 |
| chunk=800 · hybrid α=0.65 | 13 | 1.000 | 1.000 | 1.000 | 1.000 | 24.36 |
| chunk=800 · BM25 only | 13 | 0.857 | 1.000 | 0.929 | 1.000 | 0.25 |
| chunk=800 · dense α=1.0 | 13 | 0.571 | 1.000 | 0.738 | 1.000 | 23.69 |

![Hybrid, BM25, and dense retrieval comparison](images/rag-hybrid-search.jpg)

![Retrieval evaluation summary](images/rag-eval.jpg)

## Demo Suite

All demos live in `demo/rag/`; see [demo/rag/README](../demo/rag/README.md) for details.

| No. | Script | What it shows |
| --- | --- | --- |
| 01 | `01_markitdown_convert.py` | MarkItDown on md, docx, pdf, html |
| 02 | `02_ingest_and_hybrid_search.py` | ingest, dedup, three retrieval modes |
| 03 | `03_hub_rag_api_demo.py` | full `/api/rag/*` flow |
| 04 | `04_deepseek_rag_qa_demo.py` | relay search plus DeepSeek cited answer |
| 05 | `05_rag_eval_demo.py` | Hit@1, Hit@3, MRR evaluation |
| 06 | `06_mcp_rag_tool_demo.py` | four `rag_*` tools over MCP JSON-RPC |
| 07 | `07_agent_uses_rag_demo.py` | agent decides to call `rag_search` first |
| 08 | `08_rag_report_html.py` | two-skin v3 HTML report |

![DeepSeek answer with citations](images/rag-deepseek-qa.jpg)

## Live Report Page (v3 Two-Skin UI)

`demo/rag/08_rag_report_html.py` turns one real RAG run into a single-file HTML report: styles and script are inlined at render time, no external requests, ready to open offline or archive. The page was rebuilt on the console v3 design system and shares the same semantic tokens as [DESIGN](DESIGN.md):

- **Design files live in `demo/rag/report_assets/`**: `report.html` (shell and `__…__` placeholders), `report.tokens.css` (light / dark semantic tokens), `report.css` (components, zero raw colors or pixel font sizes outside the token file), `report.js` (theme, views, filter, copy). The generator only collects data and renders escaped HTML with single-pass placeholder substitution.
- **Five views**: overview (metric strip, retrieval config, run log, six-step pipeline tiles), search hits (top 3 per question with dense / bm25 breakdown and relative relevance bar), cited answer (answer card, citations, one-click copy), documents (title / source / converter / chunk metadata with live filter and empty state), and pipeline & conventions (endpoints, scoring formula, data-source and sanitization notes).
- **Interaction**: sidebar switches views and mirrors the hash (`#search`, `#answer`, `#docs`, `#pipeline`); quick buttons jump from overview; light / dark skins persist in `localStorage` (`zah-rag-report-theme`), no system-follow mode, and `?theme=dark#docs` deep-links a skin plus a view; the document filter shows “matched x / total n” and offers a clear action; copy-answer uses the Clipboard API and falls back with inline feedback.
- **Responsive**: ≤1100px panels and pipeline tiles collapse (6 → 3 columns), ≤900px the sidebar becomes a top navigation bar, ≤640px document cards stack vertically and tiles go to 2 columns; verified no horizontal overflow at 390×844.
- **Sanitization**: the report never renders tokens, absolute local paths, internal hosts or the vector store directory; sources keep repository-relative paths only, and endpoints are shown as paths without host or port.
- **Verification**: `ui_audit.py scan` reports 0 raw values; `ui_audit.py contrast --strict` passes 54 pairs (27 × two skins); Edge DevTools interaction QA passes 14 checks; 14 real screenshots live under `docs/images/rag-ui/`; `tests/test_rag_report_ui.py` adds 15 unit tests.

![RAG report overview (dark)](images/rag-ui/ragui-02-overview-dark.png)

![RAG report search hits (light)](images/rag-ui/ragui-03-search-light.png)

![RAG report cited answer (light)](images/rag-ui/ragui-05-answer-light.png)

![RAG report documents (light)](images/rag-ui/ragui-07-docs-light.png)

![Mobile overview (light)](images/rag-ui/ragui-11-mobile-overview-light.png)

## Tests and Boundaries

- `python -X utf8 -m unittest discover -s tests`: 268 tests in total, including 33 RAG tests in `tests/test_hub_rag.py` and 15 report-UI tests in `tests/test_rag_report_ui.py` (one unrelated runtime-backend test, `test_vulkan_backend_and_bundled_runtime`, expects `vulkan` while this CUDA-capable host reports `cuda`).
- Verified with a local GPU embedding model (768 dimensions), a local vision-language model for `/api/rag/ask`, and DeepSeek through the relay for cited answers and autonomous tool calls.
- Vectors and documents stay in the local `store_dir`; remote embedding or chat services receive the retrieved chunk text, so choose backends by data sensitivity.
- No API keys, tokens, or model weights are bundled. Ingest paths outside the workspace need `allow_outside_workspace: true`.
- Evaluation numbers come from a small 4-document, 7-question regression set and compare retrieval modes rather than guarantee results on arbitrary corpora.