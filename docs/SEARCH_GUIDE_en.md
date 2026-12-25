# AI Search Subsystem Guide

Z-AgentHub ships a built-in **AI Search subsystem**: a self-developed, zero-dependency aggregation and deep-search engine. It calls several self-built search plugins in parallel (Bing, 360, Quark, Baidu, DuckDuckGo, GitHub, arXiv, Hacker News, Stack Overflow, LimeTorrents magnet search, generic magnet mirrors), rewrites the query with AI for multi-recall, then **searches and crawls at the same time**: top hits are fetched, cleaned, chunked, ranked, and finally answered by a local or cloud model with `[1]`, `[2]` citations.

- **Self-developed plugins**: everything lives in `src/search_plugins/` and uses only the Python standard library (`urllib` + regex parsing) — no third-party search or crawling SDK.
- **Multi-engine aggregation**: one query fans out to several engines concurrently; results are de-duplicated by normalized URL (ignoring http/https and `www.`) and fused with RRF (Reciprocal Rank Fusion, k=60). A failing engine is only recorded in `errors`.
- **AI query rewriting**: rule-based variants (keyword split, synonyms, `filetype:`, bilingual gloss) and local-LLM variants (synonyms, neutral phrasing, keyword splits, translation) so one need can be recalled through several complementary phrasings.
- **Search + crawl**: built-in HTML text extractor, paragraph-aware chunker, BM25 over CJK bigrams + English words, optionally blended with local embedding cosine similarity.
- **Site-scoped deep search**: `site:` operator + `sitemap.xml` / `robots.txt` + homepage same-domain links discover candidate URLs, then pages are crawled, ranked and answered.
- **User feedback**: records what users are looking for (`info` / `doc` / `file` / `other`), rating and comment.
- **One core, many exits**: Hub HTTP API `/api/search/*`, Relay gateway `/v1/search*`, 7 Agent / MCP tools, `src/search_cli.py`, and 8 runnable demos.

![AI search multi-engine aggregation](images/search-multi-engine.jpg)

## Architecture

```mermaid
flowchart LR
    Q["User request"] --> RW["AI query rewriting<br/>rule / local LLM"]
    RW --> AGG["Parallel recall<br/>Bing · 360 · Quark · Baidu · APIs · magnets"]
    AGG --> FUSE["URL dedupe + RRF"]
    FUSE --> FETCH["Fetch top-N pages<br/>SSRF guard · charset detection"]
    FETCH --> CHUNK["Extract text → chunk"]
    CHUNK --> RANK["BM25 + optional dense rerank"]
    RANK --> CTX["Numbered context + citations"]
    CTX --> LLM["Cited answer"]
    SITE["Target site"] --> DISC["site: + sitemap + links"]
    DISC --> FETCH
```

| Stage | Description | Entry point |
| --- | --- | --- |
| Rewrite | Rule or LLM complementary queries | `SearchEngine.rewrite_queries` |
| Recall | Every plugin concurrently, max 8 workers | `SearchEngine.search` |
| Fuse | URL normalization + RRF | `_rrf_fuse` |
| Fetch | Redirects, gzip, TLS fallback | `SearchEngine.crawl` |
| Extract | `HTMLParser`, skips script/style/nav | `extract_page` |
| Rank | Chunk BM25, optional dense blend | `chunk_text`, `rank_chunks` |
| Answer | Numbered context + citation rules | `build_answer_messages` |
| Site | Three discovery sources + optional 2nd hop | `SearchEngine.site_search` |

## Built-in Plugins

Every plugin extends `SearchPlugin` (`src/search_plugins/__init__.py`) and returns unified items (`title`, `url`, `snippet`, `engine`, `kind`, `rank`; magnet plugins add `magnet`, `infohash`, `size`, `seeds`, `leechers`). Adding an engine means subclassing the base and appending to `builtin_plugins()`.

| Plugin | Kind | Source | Notes |
| --- | --- | --- | --- |
| `bing` | web | Bing SERP `li.b_algo` | verified live; `bing_host` configurable |
| `so360` | web | 360 SERP `li.res-list` | verified live; reads `data-mdurl` |
| `quark` | web | Quark mobile `div.qk-card` | verified live; `quark_base` configurable |
| `baidu` | web | Baidu `div.result.c-container` | prefers `mu` real target |
| `duckduckgo` | web | DuckDuckGo HTML | decodes `uddg` redirect |
| `github` | api | GitHub REST search API | optional `github_token` |
| `arxiv` | api | arXiv Atom API | title, summary, authors |
| `hackernews` | api | Algolia HN Search API | community discussions |
| `stackoverflow` | api | StackExchange API | score and answer status |
| `limetorrents` | magnet | result table + detail page | magnet link and infohash |
| `magnet_meta` | magnet | configurable mirror list | scans raw magnet links |

- **Baidu verification wall**: without cookies Baidu usually serves a security check page. The plugin detects the marker and raises a clear error telling you to set `search.baidu_cookie` or `Z_AGENTHUB_BAIDU_COOKIE`; keep Baidu as an optional engine and default to Bing, 360 and Quark.
- **Optional mirrors**: `magnet_meta` reads `search.magnet_mirrors`; a dead mirror only fails that plugin.
- **Observed reachability** (build-day network): Bing, 360, Quark, LimeTorrents and the four API sources worked; Baidu hit the verification page; DuckDuckGo and several magnet mirrors timed out. Re-check anytime with `search_cli.py status` and `demo/search/01_plugins_catalog.py`.

![The 11 self-built search plugins](images/search-plugins.jpg)

## Configuration

Add or adjust the `search` block in `z_agenthub.json` (`z_agenthub.example.json` ships with `enabled:false`):

```json
{
  "search": {
    "enabled": true,
    "store_dir": ".z_agenthub/search",
    "default_engines": ["bing", "so360", "quark"],
    "disabled_plugins": [],
    "max_results_per_engine": 10,
    "fetch_top_n": 4,
    "fetch_timeout_s": 20,
    "max_variants": 3,
    "chunk_size": 700,
    "chunk_overlap": 80,
    "allow_private_net": false,
    "llm": { "base_url": "http://127.0.0.1:1234/v1", "model": "qwen3-4b-instruct-2507", "timeout_s": 180 },
    "embed": { "base_url": "http://127.0.0.1:1234/v1", "model": "text-embedding-nomic-embed-text-v1.5", "weight": 0.3 }
  }
}
```

| Field | Default | Meaning |
| --- | --- | --- |
| `enabled` | `false` | turn the subsystem on |
| `store_dir` | `.z_agenthub/search` | session and feedback store |
| `default_engines` | bing, so360, quark | engines used when none given |
| `disabled_plugins` | `[]` | plugin names to skip |
| `timeout_s` | `20` | engine request timeout (3–120 s) |
| `fetch_timeout_s` | `20` | page fetch timeout (3–120 s) |
| `max_results_per_engine` | `10` | hits per engine per variant (1–30) |
| `fetch_top_n` | `4` | pages crawled by AI search (0–10) |
| `max_page_bytes` | `1500000` | max bytes read per page |
| `max_chars_per_page` | `6000` | text kept per page |
| `min_chars` | `120` | shorter pages are skipped |
| `max_variants` | `3` | max rewrite variants (1–6) |
| `chunk_size` | `700` | chunk size in characters |
| `chunk_overlap` | `80` | overlap between chunks |
| `allow_private_net` | `false` | allow loopback / private targets |
| `baidu_cookie` | empty | optional Baidu cookie |
| `github_token` | empty | optional GitHub token |
| `user_agent` | empty | override browser UA |

Extra fields: `bing_host`, `bing_market`, `magnet_fetch_details`, `magnet_mirrors`, `max_answer_tokens`, `llm.{base_url,model,api_key,timeout_s}`, `embed.{base_url,model,timeout_s,weight}`, and plugin base overrides (`so360_base`, `quark_base`, `baidu_base`, `duckduckgo_base`, `github_base`, `arxiv_base`, `hn_base`, `stackexchange_base`, `limetorrents_base`).

Environment overrides: `Z_AGENTHUB_SEARCH_STORE_DIR`, `Z_AGENTHUB_SEARCH_ALLOW_PRIVATE_NET`, `Z_AGENTHUB_BAIDU_COOKIE`, `Z_AGENTHUB_GITHUB_TOKEN`, `Z_AGENTHUB_SEARCH_LLM_BASE_URL`, `Z_AGENTHUB_SEARCH_LLM_MODEL`, `Z_AGENTHUB_SEARCH_LLM_API_KEY`, `Z_AGENTHUB_SEARCH_EMBED_BACKEND_URL`, `Z_AGENTHUB_SEARCH_EMBED_MODEL`.

## Store Layout

```text
.z_agenthub/search/
  sessions.jsonl      # one summary per ai_search / site_search call
  feedback.jsonl      # query, intent, rating, comment, engine
```

The directory is git-ignored. Feedback `intent` is one of `info`, `doc`, `file`, `other`; `rating` is clamped to -1..5.

## Query Rewriting — Recalling Through Several Detours

`rewrite_queries(query, mode, max_variants, intent)` has two modes:

- **Rule mode** (`mode="rule"`, no model needed): splits keywords on spaces/punctuation, substitutes a built-in synonym table (`教程→documentation`, `下载→download`, …), appends `filetype:pdf` for `intent=file` and `documentation` for `intent=doc`, and emits an English gloss for Chinese queries containing known terms.
- **AI mode** (`mode="ai"`): runs rule variants first, then asks the OpenAI-compatible model in `search.llm` for a JSON string array of complementary queries — keeping the true intent while using synonyms, neutral wording, bilingual translations and keyword splits. Non-JSON replies fall back to line parsing; a dead model falls back to rule variants and reports `llm_error`.

Every variant is fanned out to every selected engine (`original`, `keywords`, `synonym`, `filetype`, `ai-1`, …), so a single need is tried through several neutral, complementary phrasings instead of depending on one platform's keyword limits.

![Query rewriting: rule variants vs local LLM variants](images/search-query-rewrite.jpg)

## Aggregation and RRF

- Each (engine × variant) pair is one task in a thread pool capped at 8 workers.
- Results are de-duplicated by `_fuse_key`: normalized URL (lowercase host, no default port, no `www.`, no fragment, sorted query) **with the http/https scheme ignored**. One page hit by several engines appears once; `engines` lists every source; the https URL and the longest snippet are kept.
- Fusion score:

\[
score(d) = \sum_{s \in S(d)} \frac{1}{k + rank_s(d)}, \quad k = 60
\]

- Response fields: `ok`, `query`, `intent`, `variants`, `variant_details`, `engines_requested`, `engines_ok`, `results_by_engine`, `errors`, `count`, `results`, `elapsed_ms`.
- Filter plugins by `kinds` (`web` / `api` / `magnet`) or name them explicitly in `engines`.

## Fetch, Extract, Chunk, Rank

**`HttpFetcher`**: stdlib `urllib` with browser UA, gzip/deflate decoding, charset detection from `Content-Type` and `<meta charset>`, redirect following, optional unverified-TLS fallback for public pages, and a per-page byte cap. **SSRF guard**: by default it refuses URLs resolving to loopback, private, link-local or reserved addresses; only `allow_private_net` (or its env var) permits private targets, which is meant for local tests only.

**`extract_page`**: `HTMLParser`-based; reads `<title>` and `meta description`, skips `script`, `style`, `noscript`, `svg`, breaks lines on block tags and collapses duplicates.

**`chunk_text`**: paragraph aware; long paragraphs are windowed by `chunk_size` with step `chunk_size - overlap`; merged paragraphs keep an `overlap` tail.

**`rank_chunks`**: English words lowercased, Chinese as bigrams plus digit runs; BM25 (k1=1.5, b=0.75) normalized by the best score to 0–1. When an embedding backend is configured, `_rerank_with_embeddings` blends cosine similarity:

\[
score_{final} = (1 - w) \cdot score_{bm25} + w \cdot \cos(q, d), \quad w = \texttt{embed.weight}
\]

Any embedding failure silently falls back to pure BM25.

![Fetch, extract, chunk and BM25 rank, live run](images/search-fetch-rank.jpg)

## AI Search Pipeline

`SearchEngine.ai_search(query, engines, kinds, rewrite, limit, fetch_top, top_k, site, answer, intent, max_tokens)`:

1. Validates the request; a non-empty `site` is delegated to `site_search`.
2. `search()` performs rewriting, parallel recall, de-duplication and RRF (`rewrite` defaults to `ai`).
3. The top `fetch_top` non-magnet http(s) results are crawled concurrently, extracted, chunked and ranked into `hits` (`id`, `title`, `url`, `text`, `score`, optional `dense_score`).
4. If no page could be fetched, engine snippets are used as context so an answer can still be produced.
5. `build_answer_messages` builds a numbered `[1]…[n]` context plus `citations` (id → title, URL, score).
6. The model is asked for a concise Chinese answer that marks every claim with `[n]` and admits missing evidence; on failure `answer` is empty and `answer_error` explains why.
7. A session summary is appended to `sessions.jsonl`; the response also carries `session_id`, `variants`, `engines_ok`, `errors`, `result_count`, `results`, `pages_fetched`, `pages_failed`, `hits`, `citations`, `answer`, `answer_error`, `elapsed_ms`.

With `kinds=["magnet"]` the same call aggregates magnet plugins and keeps only entries that really carry a magnet link.

![Magnet plugins, live run](images/search-magnet.jpg)

## Site-Scoped Deep Search

`site_search(site, query, engines, max_pages, depth, top_k, answer)` targets one website:

1. **Normalize the site**: add scheme, keep port and path prefix, derive the domain for same-site checks (subdomains included).
2. **Three discovery sources**: the `site:<domain> <query>` operator through normal engines; `sitemap.xml` plus any `Sitemap:` entries in `robots.txt` (recursing into child sitemaps, same-domain only); same-domain `<a href>` links from the homepage, scored by query-term overlap with URL and anchor (top 120).
3. Candidates are de-duplicated, sorted by URL keyword hits and truncated to `max_pages` (default 12, range 1–40) before crawling.
4. With `depth > 1` and zero hits, one extra hop of same-domain links is crawled if budget remains.
5. Response includes `candidate_count`, `candidate_sources` (engine / sitemap / links), `pages_requested`, `pages_fetched`, `chunk_count` and records a `mode="site"` session.

## API Reference

### Hub HTTP API (`/api/search/*`)

| Method and path | Role | Purpose |
| --- | --- | --- |
| `GET /api/search/status?probe=1` | viewer | status, config, plugins, LLM probe |
| `GET /api/search/plugins` | viewer | list the 11 plugins and defaults |
| `POST /api/search/run` | viewer | aggregated search without crawling |
| `POST /api/search/ai` | operator | crawl + rank + cited answer |
| `POST /api/search/site` | operator | site-scoped deep search |
| `POST /api/search/fetch` | viewer | fetch one URL and extract text |
| `POST /api/search/feedback` | viewer | record user feedback |
| `GET /api/search/feedback` | viewer | feedback statistics |
| `GET /api/search/history?limit=20` | viewer | recent search sessions |

- `/api/search/run`: `query`, `engines`, `kinds`, `limit`, `rewrite` (`off` / `rule` / `ai`), `intent`.
- `/api/search/ai`: `query` or `site`, `engines`, `kinds`, `rewrite`, `limit`, `fetch_top`, `top_k`, `answer`, `intent`, `max_tokens`.
- `/api/search/site`: `site`, `query`, `engines`, `max_pages`, `depth`, `top_k`, `answer`, `max_tokens`.
- `/api/search/feedback`: `query`, `intent`, `rating`, `comment`, `result_url`, `engine`.

### Relay Gateway (`/v1/search*`)

| Method and path | Purpose |
| --- | --- |
| `GET /v1/search/status` | status, plugin count, default engines, LLM probe |
| `POST /v1/search` | unified search; `object=z_agenthub.search` |

`POST /v1/search` accepts `query` or `site`, `mode` (`raw` / `ai` / `site`, default `ai`), `engines`, `kinds`, `limit`, `rewrite`, `fetch_top`, `top_k`, `max_pages`, `depth`, `answer`, `intent`, `max_tokens`. Without a mounted search config it answers 503 `search_not_configured`; empty input returns 400.

### MCP and Agent Tools

| Tool | Risk | Purpose |
| --- | --- | --- |
| `web_search` | read | aggregated multi-engine search |
| `fetch_page` | read | fetch one page and extract text |
| `ai_search` | read | rewrite, crawl, rank, cited answer |
| `site_search` | read | site-scoped deep search |
| `search_plugins` | read | list plugins and their status |
| `search_history` | read | recent search sessions |
| `search_feedback` | write | record what the user is looking for |

They are exposed through Hub `POST /mcp` JSON-RPC, LingoFuse `tools` / `call`, and the built-in agent loop; `/api/health` lists a connector with `id="search"` and `kind="search-local"`.

### CLI `src/search_cli.py`

```powershell
python src/search_cli.py --config z_agenthub.json status
python src/search_cli.py --config z_agenthub.json plugins
python src/search_cli.py --config z_agenthub.json rewrite "Python GIL 是什么" --mode ai
python src/search_cli.py --config z_agenthub.json search "python 教程" --engines bing,so360,quark
python src/search_cli.py --config z_agenthub.json search "ubuntu iso" --kinds magnet --limit 5
python src/search_cli.py --config z_agenthub.json fetch https://docs.python.org/3/library/asyncio-eventloop.html
python src/search_cli.py --config z_agenthub.json ai "Python 的 GIL 是什么" --fetch-top 3 --top-k 6
python src/search_cli.py --config z_agenthub.json site https://docs.python.org/3/library/ "asyncio event loop"
python src/search_cli.py --config z_agenthub.json feedback "python 教程" --intent doc --rating 5
python src/search_cli.py --config z_agenthub.json history --limit 10
```

Every subcommand accepts `--json`; `ai` and `site` accept `--no-answer` to skip the model.

![Hub API, role checks and Relay gateway, live run](images/search-hub-api.jpg)

## Demo Suite

All demos live in `demo/search/`, share `_common.py`, and are documented in [demo/search/README](../demo/search/README.md).

| No. | Script | What it shows |
| --- | --- | --- |
| 01 | `01_plugins_catalog.py` | 11 plugins grouped by kind, LLM probe |
| 02 | `02_multi_engine_search.py` | Bing/360/Quark live, Baidu error isolation |
| 03 | `03_query_rewrite.py` | 3 rule + 2 LLM variants, 5 in total |
| 04 | `04_fetch_chunk_rank.py` | fetch 2 docs pages, chunk and BM25 rank |
| 05 | `05_ai_search_answer.py` | full pipeline with dense rerank and citations |
| 06 | `06_site_deep_search.py` | 123 candidates, 6 pages, 5 hits |
| 07 | `07_magnet_search.py` | 3 magnets with infohash and size |
| 08 | `08_hub_search_api_demo.py` | Hub routes, 403 role check, Relay gateway |

![AI search cited answer](images/search-ai-answer.jpg)

![Site-scoped deep search](images/search-site-deep.jpg)

## Tests and Verification

- `tests/test_hub_search.py` has 40 offline tests driven by a local mock HTTP server that emulates engine result pages, detail pages, sitemap, model and embedding endpoints. Coverage: six page/magnet parsers, Baidu verification detection, extraction and chunking, BM25, URL normalization and http/https de-duplication, RRF, rule and AI rewriting, multi-engine de-duplication and error isolation, SSRF guard, fetch and 404, short-page skipping, embedding fallback, AI search pipeline and history, feedback stats, site search discovery, tool registration and calls, Hub API role checks (viewer gets 403 on AI search), Relay routes and 503 fallback.
- Regression: `python -X utf8 -m unittest discover -s tests` — all 40 tests in `tests/test_hub_search.py` pass and the full 239-test suite passes. The pre-existing orchestration cancel test can flake under heavy parallel load; rerun `python -X utf8 -m unittest tests.test_hub_orchestration` alone to confirm it passes.
- Live check: after restarting Hub and Relay, `/api/search/status|plugins|run|ai|site`, `/v1/search/status` and `/v1/search` returned the expected payloads; the local text model and embedding model are served by the GPU inference stack on this host.

## Security and Boundaries

- **SSRF guard**: only public addresses are fetched by default; loopback, private, link-local and reserved targets are refused. `allow_private_net` exists for local tests and must stay off in production.
- **Least privilege**: `/api/search/ai` and `/api/search/site` require the operator role because they trigger model calls and multi-page crawls; read and feedback routes only need viewer. Relay `/v1/search*` is tokenless on loopback and should sit behind an authenticating reverse proxy when exposed.
- **Data flow**: only public page text is sent to the configured model or embedding service; session and feedback logs stay in the local `store_dir`. The repository contains no cookies, tokens or API keys.
- **Crawl etiquette**: each page is fetched once, bounded by byte and time budgets, and site search caps its page budget. Respect target sites' `robots.txt` and terms; do not turn this into a high-frequency scraper.
- **Parser fragility**: web SERP HTML changes over time; a broken layout shows up as that engine's error or fewer results. API plugins (GitHub, arXiv, Hacker News, Stack Overflow) are much more stable.
- **Model dependency**: AI rewriting and cited answers need the model in `search.llm`; without it rewriting falls back to rules and the answer stays empty with `answer_error`, while recall, crawling and ranking still work.