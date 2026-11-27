# Dynamic LLM Scraping Guide (`kebbbnnn/ghost` + Gemini)

This guide explains how to run, configure, customize, verify, and troubleshoot **dynamic LLM scholarship scraping** in `scholarship-scraper` using **[`kebbbnnn/ghost`](https://github.com/kebbbnnn/ghost)** (`model="gemini"`).

For architecture decisions, threat model, and module internals, see [docs/dynamic-llm-scraping-design.md](dynamic-llm-scraping-design.md). For GitHub Actions setup and secrets, see [docs/github-actions.md](github-actions.md).

---

## How Dynamic Scraping Works

When `--extractor dynamic` is active (the default for live `scrape` and `scrape-url` runs), each provider goes through a bounded multi-hop crawl loop:

1. **Fetch (`TieredFetcher`):** Fetches the seed URL with `httpx` (or `pypdf` for PDFs), escalating to Playwright / `invisible-playwright` only when needed (or when `--force-browser` is passed). Active CAPTCHA / Turnstile pages halt immediately with `status="blocked_challenge"`.
2. **Change Short-Circuit (SHA-256):** Checks `source_documents` for a matching `(canonical_url, content_hash)`. Unchanged pages are skipped with **zero Gemini calls** unless `--no-skip-unchanged` is passed.
3. **Single-Pass Extraction & Link Selection (`PageExtractor` + `GhostGeminiClient`):**
   - Strips navigation/footer/script boilerplate, caps text to `SCRAPER_LLM_MAX_CHARS`, and assigns integer IDs to pre-filtered same-site candidate links (including scholarship PDFs).
   - Makes **one stateless call** to `Ghost(model="gemini")` returning both structured scholarship records (with verbatim evidence quotes) and prioritized `next_links` to follow up to `--max-pages` and `--max-depth`.
4. **Grounding, Normalization & Persistence:**
   - Dates not present in the fetched source text are dropped to `null` (never fabricated), keeping unverified cycles explicitly `unverified` or `pending`.
   - Extracted records pass through deterministic normalization (`normalizer.py`) and 3-layer deduplication/change tracking (`repository.py`) into Turso or local SQLite.
5. **Rate-Limit Circuit Breaker & Fallback:**
   - If anonymous Gemini returns a rate limit (HTTP 429 / CAPTCHA) or persistent error mid-crawl, a per-source circuit breaker trips: all scholarships extracted on earlier hops are preserved, and remaining pages automatically fall back to deterministic HTML/PDF parsing.

---

## Prerequisites

Install dependencies (including embedded `kebbbnnn/ghost` — **no API key or separate proxy server required**):

```bash
uv sync --extra dev
```

If you plan to scrape JavaScript-rendered websites with `--force-browser`:
- **macOS (local dev):** `uv run playwright install firefox`
- **Linux / Windows `x86_64` (CI/Docker):** `uv run invisible-playwright fetch`

> [!TIP]
> Pass `--db-url file:test_dynamic.db` whenever experimenting so test scrapes stay completely separate from your `.env` Turso database or primary `scholarships.db`.

---

## 1. Scraping Any Arbitrary Provider Website (`scrape-url`)

Use `scrape-url` to scrape any public scholarship website without writing a Python connector:

```bash
# Basic dynamic multi-hop scrape into an isolated local SQLite DB
uv run scholarship-scraper --db-url file:test_dynamic.db \
  scrape-url "https://www.ateneo.edu/college/scholarships" \
  --max-pages 4 \
  --max-depth 2
```

### Common Recipes

```bash
# Scrape a JS-heavy site with forced headless browser rendering
uv run scholarship-scraper --db-url file:test_dynamic.db \
  scrape-url "https://example.org/scholarships" \
  --force-browser \
  --max-pages 5 \
  --max-depth 1

# Supply explicit provider metadata (otherwise inferred automatically from the page/LLM)
uv run scholarship-scraper --db-url file:test_dynamic.db \
  scrape-url "https://example.org/scholarships" \
  --provider-name "Example Foundation" \
  --provider-slug example-foundation \
  --provider-type foundation

# Scrape once AND save the URL to custom_sources.json for future batch runs
uv run scholarship-scraper scrape-url "https://example.org/scholarships" \
  --max-pages 6 \
  --max-depth 2 \
  --save

# Force re-extraction even if page content hashes already exist in the database
uv run scholarship-scraper --db-url file:test_dynamic.db \
  scrape-url "https://www.ateneo.edu/college/scholarships" \
  --max-pages 3 \
  --no-skip-unchanged
```

### `scrape-url` Options Reference

| Flag | Default | Description |
| --- | --- | --- |
| `url` *(positional)* | *(required)* | Public `http://` or `https://` target scholarship URL. Localhost/private IPs are rejected with exit code `2`. |
| `--provider-name` | `""` *(auto-inferred)* | Explicit provider display name. When omitted, inferred from the page by Gemini. |
| `--provider-slug` | `""` *(from hostname)* | Explicit provider slug (e.g., `ateneo-edu`). |
| `--provider-type` | `foundation` | One of `government`, `university`, `foundation`, `private`, `international`. Auto-refined by Gemini when `--provider-name` is omitted. |
| `--extractor` | `dynamic` | `dynamic` (Ghost Gemini + fallback) or `deterministic` (HTML/PDF heuristics only). |
| `--max-pages` | `SCRAPER_MAX_PAGES_PER_SOURCE` (`8`) | Maximum total pages fetched during multi-hop crawling. |
| `--max-depth` | `SCRAPER_MAX_CRAWL_DEPTH` (`2`) | Maximum link-hop depth from the seed URL (`0` = seed page only). |
| `--force-browser` | `false` | Always render HTML pages using Playwright / `invisible-playwright`. |
| `--no-skip-unchanged` | `false` | Re-extract pages even if their SHA-256 `content_hash` is already stored. |
| `--save` | `false` | Persist this URL into `custom_sources.json` for repeat `scrape` runs. |
| `--summary-file` | `""` | Append a Markdown run summary table to a file (e.g., `$GITHUB_STEP_SUMMARY`). |
| `--fail-on-error` | `false` | Exit with code `1` if the scrape fails or hits `blocked_challenge`. |

### Inspecting Extracted Data

```bash
# View table counts
uv run scholarship-scraper --db-url file:test_dynamic.db stats

# Inspect extracted JSON records (or full-text search via SQLite FTS5)
uv run scholarship-scraper --db-url file:test_dynamic.db list
uv run scholarship-scraper --db-url file:test_dynamic.db list --search "Financial Aid"

# Export to JSON or browse in the local web UI
uv run scholarship-scraper --db-url file:test_dynamic.db export --output exports/test_dynamic.json
uv run scholarship-scraper --db-url file:test_dynamic.db serve --port 8000
```

---

## 2. Managing Saved Custom Sources (`custom_sources.json`)

For sites you want to scrape repeatedly (locally or in GitHub Actions), save them to [`custom_sources.json`](../custom_sources.json) using the `sources` subcommands:

```bash
# Add (or update) a custom scholarship website
uv run scholarship-scraper sources add "https://example.org/scholarships" \
  --slug example-org \
  --provider-name "Example Foundation" \
  --provider-type foundation \
  --max-pages 6 \
  --max-depth 2

# Add a JS-heavy custom site that should always use headless browser rendering
uv run scholarship-scraper sources add "https://spa-portal.example.org/grants" \
  --slug spa-portal \
  --requires-browser

# List all saved custom sources
uv run scholarship-scraper sources list

# Remove a saved custom source by slug (or adapter key like custom_example_org)
uv run scholarship-scraper sources remove example-org
```

Saved entries live in `custom_sources.json` (path configurable via `SCRAPER_CUSTOM_SOURCES_PATH`):

```json
[
  {
    "url": "https://example.org/scholarships",
    "slug": "example-org",
    "provider_name": "Example Foundation",
    "provider_type": "foundation",
    "source_name": "Example Foundation Scholarships",
    "description": "",
    "default_category": "general",
    "max_pages": 6,
    "max_depth": 2,
    "requires_browser": false,
    "enabled": true
  }
]
```

**How custom sources integrate with the pipeline:**
- Every enabled entry in `custom_sources.json` is registered automatically as `custom_<slug>` alongside the 18 built-in connectors.
- `init-db`, `scrape`, `scrape --sources <slug>`, and `health` all work identically for built-in and custom sources.
- `scrape --seed-curated` intentionally runs only the built-in offline curated fixtures and ignores custom sources.
- Committing `custom_sources.json` to Git lets GitHub Actions pick up your custom sites automatically.

---

## 3. Running Dynamic Scraping on Built-In Connectors (`scrape`)

Live `scrape` runs default to `--extractor dynamic` across all 18 built-in connectors plus any enabled custom sources:

```bash
# Run specific built-in sources dynamically with a tight crawl budget
uv run scholarship-scraper --db-url file:test_dynamic.db \
  scrape \
  --sources ateneo,sm-foundation,dost-sei \
  --extractor dynamic \
  --max-pages 4 \
  --max-depth 1

# Run all built-in + saved custom sources dynamically
uv run scholarship-scraper scrape --extractor dynamic

# Disable LLM extraction and use deterministic HTML/PDF parsers only
uv run scholarship-scraper scrape --sources ched,dost-sei --extractor deterministic
```

> [!NOTE]
> Running all 18+ sources at once with large `--max-pages` values issues many anonymous `gemini.google.com` requests and increases the chance of rate limiting. Prefer testing 1–3 sources with `--sources` and `--max-pages 3..5`, or increase `SCRAPER_LLM_DELAY_SECONDS`.

---

## 4. Configuration & Environment Variables

All dynamic scraping settings can be configured in `.env` (see [`.env.example`](../.env.example)) or exported in the shell:

| Variable | Default | Description |
| --- | --- | --- |
| `SCRAPER_EXTRACTOR_MODE` | `dynamic` | Default extraction mode for live `scrape` (`dynamic` or `deterministic`). |
| `SCRAPER_LLM_MODEL` | `gemini` | Ghost model identifier (`gemini` recommended; `kebbbnnn/ghost` also supports `auto` or `gemini-tree-of-thoughts`). |
| `GHOST_BASE_URL` | *(unset)* | Optional external `ghost-server` base URL (e.g., `http://127.0.0.1:8100` or a remote proxy). Leave blank to run embedded in-process `Ghost()`. |
| `SCRAPER_LLM_DELAY_SECONDS` | `2.0` | Minimum pacing delay in seconds between consecutive Gemini requests. Increase (e.g., `4.0`–`5.0`) if hitting rate limits on large runs. |
| `SCRAPER_LLM_TIMEOUT_SECONDS` | `90` | HTTP timeout in seconds when calling an external `GHOST_BASE_URL` proxy. |
| `SCRAPER_LLM_MAX_CHARS` | `24000` | Maximum condensed page text length sent per Gemini prompt (head 75% + tail 25% preserved on truncation). |
| `SCRAPER_MAX_PAGES_PER_SOURCE` | `8` | Default maximum pages fetched per source in dynamic mode. |
| `SCRAPER_MAX_CRAWL_DEPTH` | `2` | Default maximum hop depth per source in dynamic mode. |
| `SCRAPER_CUSTOM_SOURCES_PATH` | `custom_sources.json` | Path to the JSON file storing saved custom provider URLs. |

### Optional: Using an External `ghost-server` (`GHOST_BASE_URL`)

By default, `scholarship-scraper` embeds `ghost` directly in-process with zero background services. If you run into anonymous Gemini rate limits from GitHub Actions' shared datacenter IPs (or want to share one warm Ghost instance across processes), you can run `ghost-server` elsewhere and point `GHOST_BASE_URL` at it:

```bash
export GHOST_BASE_URL="http://127.0.0.1:8100"
uv run scholarship-scraper scrape-url "https://www.ateneo.edu/college/scholarships"
```

When `GHOST_BASE_URL` is set, `engine_used` reports `httpx+ghost-http-gemini` instead of `httpx+ghost-gemini`.

---

## 5. Running Dynamic Scraping on GitHub Actions

[`.github/workflows/scrape.yml`](../.github/workflows/scrape.yml) exposes dynamic scraping inputs directly on manual `workflow_dispatch`:

- **GitHub Web UI:** Open **Actions → Scholarship Collection Pipeline → Run workflow**, keep `mode: live` and `extractor: dynamic`, optionally paste a URL into `target_url` (or filter `sources`), and set `max_pages` / `max_depth`.
- **GitHub CLI (`gh`):**

```bash
# Dynamically scrape a single arbitrary URL via GitHub Actions
gh workflow run scrape.yml \
  -f mode=live \
  -f extractor=dynamic \
  -f target_url="https://www.ateneo.edu/college/scholarships" \
  -f max_pages=4 \
  -f max_depth=1

# Dynamically scrape selected built-in or saved custom sources
gh workflow run scrape.yml \
  -f mode=live \
  -f extractor=dynamic \
  -f sources=ateneo,sm-foundation \
  -f max_pages=4 \
  -f max_depth=1

# Run in deterministic-only mode (no Ghost/Gemini calls)
gh workflow run scrape.yml -f mode=live -f extractor=deterministic
```

Configure optional `GHOST_BASE_URL` as a repository Secret or Variable if you want GitHub Actions to route Ghost calls through a self-hosted proxy.

---

## 6. Interpreting Run Output & Telemetry

Each `scrape` or `scrape-url` run outputs a JSON summary array:

```json
[
  {
    "adapter_key": "custom_ateneo_edu",
    "status": "completed",
    "engine_used": "httpx+ghost-gemini",
    "documents_discovered": 9,
    "documents_extracted": 2,
    "scholarships_upserted": 18,
    "duplicates_skipped": 0,
    "error_message": null
  }
]
```

| `engine_used` value | Meaning |
| --- | --- |
| `httpx+ghost-gemini` | Fast HTTP/PDF fetch + embedded `Ghost(model="gemini")` succeeded for every extracted page. |
| `playwright-firefox+ghost-gemini` / `invisible-playwright+ghost-gemini` | Headless browser fetch + embedded `Ghost(model="gemini")` succeeded. |
| `httpx+ghost-http-gemini` | External `GHOST_BASE_URL` proxy handled LLM extraction. |
| `...+ghost-gemini+fallback` | Earlier hops used Gemini, then the circuit breaker tripped on rate limit/error and later pages fell back to deterministic parsing. |
| `...+fallback-deterministic` | Gemini failed on the first page; deterministic parsing ran instead (check `error_message`). |
| `httpx` *(no `+ghost-...`)* | All fetched pages were unchanged (SHA-256 skip) or `--extractor deterministic` was used. |

---

## 7. Testing & Troubleshooting

### Automated Offline Test Suite

The test suite mocks `LlmClient` so it runs offline in ~3 seconds without hitting `gemini.google.com`:

```bash
uv run ruff check .
uv run pytest tests/test_llm_extractor.py tests/test_dynamic_crawler.py tests/test_custom_sources_and_cli.py -v
```

### Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `engine_used` shows `+fallback` with `rate limited` / `429` / `CAPTCHA` | Anonymous `gemini.google.com` guest session hit rate limits (common during large crawls or from CI datacenter IPs). | Lower `--max-pages`, narrow `--sources`, increase `SCRAPER_LLM_DELAY_SECONDS=4.0`, retry later, or configure `GHOST_BASE_URL`. |
| `duplicates_skipped` is non-zero and `documents_extracted` is `0` | Page SHA-256 `content_hash` already matches `source_documents`, so Gemini was intentionally skipped. | Pass `--no-skip-unchanged` to force re-extraction, or test against a fresh `--db-url file:test_dynamic.db`. |
| `application_deadline` is `null` and `status` is `unverified` | Either the page did not state an exact date, or Gemini returned a date not present in the source text and the grounding guard cleared it. | Follow deeper detail pages (`--max-depth 2`, `--max-pages 6`) where official circulars/deadlines live, or verify manually with `scholarship-scraper verify <cycle_id>`. |
| `0` scholarships extracted from a SPA / JavaScript site | `httpx` fetched an empty JS shell without scholarship text. | Re-run with `--force-browser` (or add `--requires-browser` in `sources add`). |
| `status: "blocked_challenge"` | Target website served an active Cloudflare Turnstile / CAPTCHA gate. The scraper halts cleanly without bypassing it. | Retry later, test `--force-browser`, or configure `SCRAPER_PROXY_*`. |
| Exit code `2` with `Blocked local/internal host` or `Blocked non-public IP` | SSRF guard rejected `localhost`, private IPs, or non-`http(s)` schemes. | Pass a public `http://` or `https://` scholarship website URL. |
