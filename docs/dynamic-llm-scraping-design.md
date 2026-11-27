# Dynamic LLM Scholarship Scraping (`kebbbnnn/ghost` + Gemini) — Design Specification

## 1. Understanding Summary
- **What is being built:** A dynamic, LLM-powered scholarship discovery and extraction capability backed by [`kebbbnnn/ghost`](https://github.com/kebbbnnn/ghost) (`model="gemini"`) that supports both **(1) scraping any arbitrary scholarship provider URL** (ad-hoc via CLI and saved for repeat runs) and **(2) upgrading live extraction across the 8 existing built-in connectors** (`ched`, `dost-sei`, `unifast`, `tesda`, `up`, `ateneo`, `dlsu`, `sm-foundation`).
- **Why it exists:** Real-world scholarship websites use heterogeneous layouts (tables, accordions, prose, multi-page hubs, PDFs) that break deterministic HTML heuristics in `connectors/base.py`, and onboarding new providers currently requires writing a bespoke Python connector class.
- **Who it is for:** A solo developer operating the \$0/month ScholarshipPH data pipeline locally (macOS) and in GitHub Actions (`.github/workflows/scrape.yml`), feeding the shared Turso/SQLite database and read-only web app.
- **Core scraping behavior:** Multi-hop agentic crawl per provider up to a strict page/depth budget using `TieredFetcher` (`httpx`/PDF first, Playwright fallback), with single-pass LLM extraction and next-link selection via `ghost` (`model="gemini"`), and automatic deterministic fallback on Ghost errors or rate limits.
- **Invocation & persistence:** New CLI commands (`scrape-url <url>`, `sources list/add/remove`), `--extractor {dynamic,deterministic}` on `scrape`, version-controlled `custom_sources.json`, and matching workflow inputs in `.github/workflows/scrape.yml`.
- **Key constraints:** \$0/month budget (no paid LLM API keys), Philippine Data Privacy Act (RA 10173 — public announcements only, zero PII), no CAPTCHA solving/bypassing (halt cleanly with `blocked_challenge`), strict data integrity (`NULL`/`UNKNOWN` over hallucinated dates/rules, grounded evidence), and 100% offline deterministic `pytest` / CI execution.
- **Explicit non-goals:** Adding a scraping UI to `scholarship-scraper serve` (web app stays read-only), replacing `--seed-curated` offline fixtures with live LLM calls, bypassing Google or target-site CAPTCHAs, or building distributed crawling infrastructure.

---

## 2. Assumptions & Non-Functional Requirements
1. **Ghost Runtime Integration:** `ghost` is installed directly as a Python library dependency (`ghost @ git+https://github.com/kebbbnnn/ghost.git`) and invoked **in-process** via `Ghost()` with `model="gemini"` (no local proxy daemon required). An optional `GHOST_BASE_URL` env var allows delegating to an external OpenAI-compatible `ghost-server` if GitHub Actions datacenter IPs face aggressive `gemini.google.com` rate limiting.
2. **Performance & Call Budget:**
   - Each changed page triggers **at most 1 Gemini call** (combining scholarship extraction and next-link ranking in one JSON payload), plus at most 1 schema-repair retry on invalid JSON.
   - Bounded crawl limits per source (`SCRAPER_MAX_PAGES_PER_SOURCE=8`, `SCRAPER_MAX_CRAWL_DEPTH=2`), configurable via CLI/env/custom source entry.
   - Configurable pacing (`SCRAPER_LLM_DELAY_SECONDS=2.0`) plus bounded backoff on transient errors.
   - Existing SHA-256 `content_hash` short-circuiting skips Gemini completely for unchanged pages unless `--no-skip-unchanged` is set.
3. **Scale:** Tens of scholarship websites (8 built-in + custom sites) and 50–500 active scholarship cycles, comfortably within Turso Free quotas and the 20-minute GitHub Actions job timeout.
4. **Security & Privacy:**
   - Strictly public scholarship announcements only (zero PII).
   - Arbitrary URLs restricted to `http`/`https`, rejecting loopback/private/link-local/reserved IPs (SSRF protection).
   - Multi-hop links scoped to the target provider's domain/subdomain (plus directly linked PDFs), stripping fragments/`utm_*` params and ignoring auth/social/binary links.
   - Scraped content treated as untrusted data (boilerplate stripped, length capped at `SCRAPER_LLM_MAX_CHARS=24000`, strict Pydantic validation, zero LLM tools enabled).
5. **Data Integrity & Grounding:**
   - Missing dates and eligibility criteria stay `None`/`UNKNOWN` rather than guessed.
   - Extracted deadlines/evidence are cross-checked against fetched page text; ungrounded dates are dropped to `None`, confidence is calibrated, and cycles remain `pending`/`unverified`.
   - All LLM-extracted records pass through deterministic `normalize_extracted_scholarship()` and `ScholarshipRepository.upsert_scholarship()` (3-layer deduplication, `content_changes`, FTS5).
6. **Reliability & Graceful Degradation:**
   - A per-run circuit breaker trips on `RateLimitError` (429 / CAPTCHA) or persistent Ghost errors, preserving scholarships extracted on earlier hops and falling back to deterministic extraction (`adapter.extract()`) for the current/remaining pages.
7. **Maintenance & Testing:**
   - `LlmClient` protocol decouples extraction/crawling from `ghost` so `pytest` and `.github/workflows/ci.yml` run 100% offline and deterministically with a fake client; local smoke verification validates live `Ghost(model="gemini")` end-to-end.

---

## 3. Decision Log
| # | Decision | Alternatives Considered | Why Chosen |
|---|---|---|---|
| 1 | Support **both** arbitrary provider URLs and upgrading the 8 built-in connectors | Arbitrary URLs only; 8 connectors only | Removes connector boilerplate for new websites while fixing brittle HTML parsing on existing sources |
| 2 | **Multi-hop agentic crawl** bounded by `max_pages` and `max_depth` | Single page + PDFs only; fixed 1-hop | Captures details hidden behind portal index/program sub-pages while capping latency and rate-limit exposure |
| 3 | **Single-pass `DynamicCrawler`** (1 Gemini call = extraction + next links) | 2-phase `discover`/`extract` LLM split; Ghost tool-calling agent loop | Halves anonymous Gemini calls, avoids double-fetching, and avoids Ghost's coding-assistant tool emulation quirks |
| 4 | **Stateless single user-turn prompt** to `Ghost(model="gemini")` | `system` + `user` messages; multi-turn thread | Bypasses `ghost/providers/gemini/session.py`'s `GEMINI_PROVIDER_OVERRIDE` coding-assistant persona and prevents cross-page context bleed |
| 5 | **LLM-first with circuit-breaker deterministic fallback** | Deterministic-first; LLM-only fail-hard | Maximizes extraction coverage while surviving anonymous Gemini rate limits/CAPTCHAs without losing partial crawl results |
| 6 | **In-process `ghost` lib + optional `GHOST_BASE_URL`**, declarative **`custom_sources.json`** | Mandatory sidecar server; new DB schema for custom URLs | Zero daemon locally, zero DB schema migration, version-controlled custom sites for GitHub Actions, and optional remote proxy escape hatch for CI |

---

## 4. Key Risks & Mitigations
| Risk | Impact | Mitigation |
|---|---|---|
| Anonymous `gemini.google.com` rate limits / CAPTCHA (especially on GitHub Actions IPs) | LLM calls fail mid-crawl | Single-pass call budget, inter-call pacing, SHA-256 skip-unchanged, per-run circuit breaker + deterministic fallback, optional `GHOST_BASE_URL` proxy override |
| Undocumented `ghost` upstream breakage | Extraction fails | `LlmClient` protocol abstraction + deterministic fallback keeps the pipeline operational |
| LLM JSON formatting drift | Parse failure | `json_repair` + strict Pydantic validation + max 1 repair retry + deterministic fallback |
| LLM hallucinated deadlines or rules | Inaccurate scholarship listings | Grounding verification against source text, drop ungrounded dates to `None`, keep `pending`/`unverified`, pass through deterministic normalizer |
| Prompt injection via malicious web content | Unexpected output or crawl hijacking | Strip scripts/nav/footer, wrap text as untrusted data, zero LLM tools enabled, strict domain + candidate-link ID allowlist (Gemini can only select from pre-filtered same-domain link IDs) |
| Infinite crawl loops / SSRF on arbitrary URLs | Run hangs or probes internal hosts | `http`/`https` + public-IP SSRF guard, URL canonicalization (strip fragments/`utm_*`), visited-URL set, strict `max_pages` & `max_depth` caps |

---

## 5. Final System Design

### 5.1 Module Layout
```text
custom_sources.json                     # Version-controlled saved custom scholarship provider URLs
src/scholarship_scraper/
├── llm/
│   ├── __init__.py
│   ├── client.py                       # LlmClient protocol, LlmError/LlmRateLimitError, GhostGeminiClient (embedded + HTTP)
│   └── extractor.py                    # HTML/link condenser, combined Gemini JSON prompt, Pydantic + json_repair + grounding
├── pipeline/
│   ├── crawler.py                      # DynamicCrawler: bounded multi-hop BFS/priority queue + circuit breaker + fallback
│   └── runner.py                       # Injects optional DynamicCrawler; supports dynamic vs deterministic mode
├── connectors/
│   ├── dynamic.py                      # DynamicSiteAdapter + CustomSourceSpec + custom_sources.json CRUD
│   └── registry.py                     # Loads 8 built-in connectors + enabled DynamicSiteAdapters
├── config.py                           # ExtractorMode, LLM/crawl/custom-sources settings from env
└── cli.py                              # scrape-url, sources {list,add,remove}, scrape --extractor/--max-pages/--max-depth
```

### 5.2 Single-Pass Page Extraction Contract (`llm/extractor.py`)
1. **HTML/PDF Preprocessing:**
   - Remove `script`, `style`, `noscript`, `svg`, `nav`, `footer`, `aside`, `form`.
   - Prefer `<main>` or `<article>` when substantial, falling back to `<body>`; preserve headings, lists, and table rows as compact plain text capped at `SCRAPER_LLM_MAX_CHARS` (head + tail slice if truncated).
   - Extract and pre-filter candidate same-domain links (and linked `.pdf` URLs), assigning compact integer IDs (`[1]`, `[2]`, ...) so Gemini can **only** reference allowlisted URLs by ID.
2. **Stateless Single-Message Prompt:**
   - Sent as a single `role="user"` message with no `conversation_id` to `Ghost(model="gemini")`, avoiding Ghost's `GEMINI_PROVIDER_OVERRIDE` on `system` messages and preventing cross-page state bleed.
3. **Structured JSON Output Schema:**
   ```json
   {
     "provider_name": "string | null",
     "provider_type": "government | university | foundation | private | international | null",
     "scholarships": [
       {
         "title": "string",
         "description": "string",
         "program_category": "string",
         "cycle_name": "string | null",
         "application_start": "YYYY-MM-DD | null",
         "application_deadline": "YYYY-MM-DD | null",
         "application_url": "string | null",
         "status": "open | upcoming | closed | suspended | unverified",
         "education_levels": ["SHS_GRADUATE", "UNDERGRADUATE"],
         "eligible_regions": ["NATIONAL"],
         "eligible_courses": ["Computer Science"],
         "raw_eligibility": ["..."],
         "raw_benefits": ["..."],
         "raw_requirements": ["..."],
         "evidence_quotes": ["verbatim snippet from page"]
       }
     ],
     "next_links": [
       {"link_id": 3, "priority": 1, "reason": "Detail page for undergraduate scholarship guidelines"}
     ]
   }
   ```
4. **Validation & Grounding:**
   - Parse with `json_repair` + Pydantic; retry once with a compact error feedback prompt if invalid.
   - Verify any `application_start` / `application_deadline` against page text (year/month/day or raw date tokens present); ungrounded dates are cleared to `None` and confidence is capped at `0.72` (grounded LLM extractions default to `0.80` with deadline / `0.72` without).
   - Convert to `ExtractedScholarship` and normalize with `normalize_extracted_scholarship()`.

### 5.3 Multi-Hop Agentic Crawl Flow (`pipeline/crawler.py`)
1. Validate seed `base_url` against URL/SSRF guard.
2. Maintain a min-heap priority queue of `(priority, depth, sequence, url, document_type)` seeded with `(0, 0, 0, base_url, HTML)` plus a `visited_urls` set of canonicalized URLs.
3. Loop while queue is non-empty and `pages_fetched < max_pages`:
   - Fetch URL via `TieredFetcher` (`httpx`/PDF first, Playwright fallback).
   - If `BLOCKED_CHALLENGE`: halt source run cleanly with `status="blocked_challenge"`.
   - If `NOT_MODIFIED` or error: record/skip appropriately.
   - Always discover same-domain scholarship PDFs deterministically as backup candidates.
   - If `skip_unchanged` and `repo.has_unchanged_document(canonical_url, content_hash)`: increment `duplicates_skipped` and continue without calling Gemini.
   - If circuit breaker is closed: call `PageExtractor` (respecting `SCRAPER_LLM_DELAY_SECONDS`).
     - On `LlmRateLimitError` or persistent `LlmError`: trip circuit breaker, log warning, and fall back to deterministic `adapter.extract(doc, fetched)`.
     - Otherwise: enqueue Gemini-selected `next_links` (resolved from the allowlisted ID map) at `depth + 1` if `depth + 1 <= max_depth` and not yet visited.
   - Record `source_document`, normalize each `ExtractedScholarship`, and upsert into `ScholarshipRepository`.
4. Return `SourceRunSummary` with accurate `engine_used` (e.g., `httpx+ghost-gemini`, `httpx+fallback-deterministic`), counts, and any non-fatal warning notes.

### 5.4 CLI, Custom Sources & GitHub Actions
- **`custom_sources.json`:** JSON list of `CustomSourceSpec` records (`url`, `slug`, `provider_name`, `provider_type`, `max_pages`, `max_depth`, `requires_browser`, `enabled`).
- **CLI commands:**
  - `scholarship-scraper scrape [--extractor dynamic|deterministic] [--max-pages N] [--max-depth N] ...`
  - `scholarship-scraper scrape-url <url> [--provider-name ...] [--provider-slug ...] [--provider-type ...] [--max-pages N] [--max-depth N] [--force-browser] [--no-skip-unchanged] [--save] [--summary-file ...] [--fail-on-error]`
  - `scholarship-scraper sources list`
  - `scholarship-scraper sources add <url> [--slug ...] [--provider-name ...] [--provider-type ...] [--max-pages N] [--max-depth N] [--requires-browser]`
  - `scholarship-scraper sources remove <slug>`
- **Environment variables:**
  - `SCRAPER_EXTRACTOR_MODE=dynamic`
  - `SCRAPER_LLM_MODEL=gemini`
  - `GHOST_BASE_URL=` (optional external Ghost HTTP proxy URL)
  - `SCRAPER_MAX_PAGES_PER_SOURCE=8`
  - `SCRAPER_MAX_CRAWL_DEPTH=2`
  - `SCRAPER_LLM_DELAY_SECONDS=2.0`
  - `SCRAPER_LLM_MAX_CHARS=24000`
  - `SCRAPER_CUSTOM_SOURCES_PATH=custom_sources.json`
- **GitHub Actions (`.github/workflows/scrape.yml`):**
  - New `workflow_dispatch` inputs: `extractor` (`dynamic`/`deterministic`), `target_url`, `max_pages`, `max_depth`.
  - Pass `GHOST_BASE_URL` (optional secret/var) and `SCRAPER_LLM_*` vars cleanly into the pipeline step.

### 5.5 Testing & Verification Plan
- **Automated offline tests (`pytest` + `.github/workflows/ci.yml`):**
  - `tests/test_llm_extractor.py`: HTML/link condensation, prompt construction (no `system` role triggering Ghost override), `json_repair` recovery, retry on invalid schema, grounding guard (ungrounded date nulled), prompt-injection resistance.
  - `tests/test_dynamic_crawler.py`: Multi-hop priority BFS, `max_pages` and `max_depth` caps, URL canonicalization/loop avoidance, SSRF/domain blocking, SHA-256 `skip_unchanged` zero-LLM-call check, `RateLimitError` circuit breaker preserving prior hops + deterministic fallback, `BLOCKED_CHALLENGE` halt.
  - `tests/test_custom_sources_and_cli.py`: `custom_sources.json` CRUD (`sources add/list/remove`), `scrape-url` CLI (with and without `--save`), `scrape --extractor dynamic|deterministic`, and `.github/workflows/scrape.yml` contract tests.
- **Local closed-loop smoke verification:**
  - Sync dependencies including `kebbbnnn/ghost` via `uv sync --extra dev`.
  - Execute `uv run ruff check .` and `uv run pytest -v`.
  - Run a real live `uv run scholarship-scraper scrape-url <real-scholarship-url> --max-pages 3` with in-process `Ghost(model="gemini")` against a temporary local SQLite DB and verify persisted structured output via `stats` and `list`.
