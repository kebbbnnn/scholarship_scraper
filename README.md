# ScholarshipPH Scraper (`scholarship-scraper`)

Zero-budget Philippine scholarship discovery, extraction, normalization, deduplication, and eligibility-matching pipeline powered by **[oss-invisible/playwright](https://github.com/oss-invisible/playwright)** (`invisible-playwright`) and **[Turso](https://turso.tech)** (libSQL / SQLite).

See [docs/dynamic-scraping.md](docs/dynamic-scraping.md) for the dynamic LLM scraping how-to guide (`kebbbnnn/ghost` + Gemini), [docs/github-actions.md](docs/github-actions.md) for the GitHub Actions operational guide, and [docs/design.md](docs/design.md) / [docs/dynamic-llm-scraping-design.md](docs/dynamic-llm-scraping-design.md) for the architecture specifications.

## Highlights

- **Tiered Fetcher (`httpx` + `pypdf` $\rightarrow$ `BrowserFetcher` fallback):**
  - Uses fast conditional HTTP (`ETag` / `If-Modified-Since`) and native PDF text extraction first.
  - Escalates to headless browser rendering only when needed, automatically selecting `invisible_playwright.InvisiblePlaywright` on Linux/Windows `x86_64` (e.g., GitHub Actions / Docker) and standard Playwright Firefox on macOS for native local development.
  - Halts cleanly with `status="blocked_challenge"` if an active interactive CAPTCHA/Turnstile gate is encountered.
- **Turso (libSQL) & Local SQLite Parity:**
  - Connects to remote Turso databases (`libsql://<db>.turso.io` or `https://<db>.turso.io`) over Turso's Hrana v2 HTTP pipeline API (`/v2/pipeline`) with zero native C/Rust build issues, or runs offline against a local SQLite file (`file:scholarships.db`).
- **Dynamic LLM Extraction & Multi-Hop Crawling ([`kebbbnnn/ghost`](https://github.com/kebbbnnn/ghost) + Gemini):**
  - Embeds `ghost` in-process (`model="gemini"`, no API key or separate server required, with optional `GHOST_BASE_URL` proxy override) to dynamically extract structured scholarship programs, deadlines, benefits, eligibility rules, and requirements from arbitrary layouts.
  - Performs bounded multi-hop crawling (`--max-pages`, `--max-depth`) combining scholarship extraction and same-domain link selection in a single Gemini call per changed page, with strict Pydantic/grounding validation, SSRF guards, and an automatic rate-limit circuit breaker that falls back to deterministic HTML/PDF extraction without losing partial progress.
  - Supports ad-hoc scraping of any website via `scholarship-scraper scrape-url <url>` and persistent saved provider URLs in [`custom_sources.json`](custom_sources.json) (`scholarship-scraper sources add/list/remove`).
- **19 Built-in Scholarship Connectors + Custom URLs:**
  - **Government (7):** CHED (`ched`), DOST-SEI (`dost-sei`), UniFAST (`unifast`), TESDA (`tesda`), DA-ATI (`da-ati`), Quezon City Government (`qc-scholarship`), CMO-Aklat / EduKAR GenSan (`gensan-edukar`)
  - **Universities (5):** UP (`up`), Ateneo (`ateneo`), DLSU (`dlsu`), UST (`ust`), Mapúa (`mapua`)
  - **Foundations (4):** SM Foundation (`sm-foundation`), Megaworld Foundation (`megaworld-foundation`), Gokongwei Brothers Foundation (`gokongwei-foundation`), Ayala Foundation (`ayala-foundation`)
  - **International for Filipinos (3):** Fulbright Philippines (`fulbright-ph`), Japanese Government MEXT (`mext-japan`), Erasmus Mundus EU (`erasmus-mundus`)
- **3-Layer Deduplication & Change Tracking:**
  - Separates continuing `scholarship_programs` from yearly `scholarship_cycles` (`AY 2026-2027`) and raw `source_documents`.
  - Short-circuits unchanged pages via SHA-256 `content_hash` and records field-level diffs (`deadline_changed`, `status_changed`, `url_changed`) in `content_changes`.
- **Deterministic Rules-Based Eligibility Matching:**
  - Evaluates student profiles (`citizenship`, `education_level`, `gwa`, `region`, `preferred_course`, `annual_household_income`) with explainable `PASS` / `FAIL` / `UNKNOWN` outcomes.

## Quickstart

```bash
# 1. Install dependencies with uv
uv sync --extra dev

# 2. (On Linux/Windows x86_64 or CI) Fetch the patched invisible-playwright Firefox engine
uv run invisible-playwright fetch

# 3. Initialize the database (defaults to local file:scholarships.db, or set TURSO_DATABASE_URL & TURSO_AUTH_TOKEN)
uv run scholarship-scraper init-db

# 4. Seed and verify pipeline with curated Philippine scholarship snapshots (or omit --seed-curated for live dynamic LLM scraping)
uv run scholarship-scraper scrape --seed-curated

# 4b. Dynamically scrape ANY scholarship provider website with Ghost (Gemini)
uv run scholarship-scraper scrape-url "https://www.sm-foundation.org/what_we_do/college-scholarship-program/" --max-pages 4 --max-depth 1

# 4c. Save custom provider URLs into custom_sources.json for repeat runs
uv run scholarship-scraper sources add "https://www.sm-foundation.org/what_we_do/college-scholarship-program/" --slug sm-custom --provider-name "SM Foundation"
uv run scholarship-scraper sources list

# 5. View database statistics
uv run scholarship-scraper stats

# 6. Search scholarships via FTS5 or match against a student profile
uv run scholarship-scraper list --search "Computer Science"
uv run scholarship-scraper match --level SHS_GRADUATE --gwa 94 --region SOCCSKSARGEN --course "Computer Science" --income 220000

# 7. Export verified dataset to JSON
uv run scholarship-scraper export --output exports/scholarships.json

# 8. Launch the local ScholarshipPH web app (reads live from Turso or local SQLite)
uv run scholarship-scraper serve --port 8000
```

## Connecting to Turso (`turso.tech`)

```bash
turso db create scholarship-ph
export TURSO_DATABASE_URL="$(turso db show scholarship-ph --url)"
export TURSO_AUTH_TOKEN="$(turso db tokens create scholarship-ph)"

uv run scholarship-scraper init-db
uv run scholarship-scraper scrape
```

## Running on GitHub Actions

This repository includes two ready-to-run workflows under `.github/workflows/` (see [docs/github-actions.md](docs/github-actions.md) for full input references, storage modes, artifact downloads, and troubleshooting):

- **[`.github/workflows/scrape.yml`](.github/workflows/scrape.yml)** — Runs on manual dispatch (12-hour `0 */12 * * *` cron schedule is currently disabled/commented out). Installs `uv`, `xvfb`/Firefox OS deps, caches the patched `invisible-playwright` Firefox engine, runs the scraper, publishes Markdown tables to the Job Summary, and uploads `exports/scholarships.json` as a downloadable artifact (14-day retention).
- **[`.github/workflows/ci.yml`](.github/workflows/ci.yml)** — Runs Ruff linting, `pytest`, and an end-to-end CLI smoke check on pushes and pull requests.

### 1. Zero-Secret First Run (Artifacts Mode)

You can push this repository to GitHub and trigger **Actions -> Scholarship Collection Pipeline -> Run workflow** immediately without configuring any secrets:

- When `TURSO_DATABASE_URL` and `TURSO_AUTH_TOKEN` are unset, the workflow automatically falls back to a local SQLite database (`file:scholarships.db`) and uploads both `scholarships.json` and `scholarships.db` in the `scholarships-export-<run_number>-<run_attempt>` artifact.
- Pick `mode: seed-curated` for an instant ~20-second offline smoke run (skips browser downloads), `mode: live` for live collection, or `mode: health` to verify source landmarks.

### 2. Persistent Cloud Storage with Turso Secrets

Add two repository secrets in **Settings -> Secrets and variables -> Actions -> Secrets** (or with GitHub CLI; `TURSO_DATABASE_URL` is also accepted as a repository Variable):

```bash
gh secret set TURSO_DATABASE_URL --body "$(turso db show scholarship-ph --url)"
gh secret set TURSO_AUTH_TOKEN --body "$(turso db tokens create scholarship-ph)"
```

Once both are set, scheduled and manual runs persist directly into Turso Cloud and still upload a JSON snapshot artifact.

### 3. Manual CLI Triggers (`gh`)

```bash
# Run all 19 built-in (plus any custom) live sources
gh workflow run scrape.yml

# Run specific sources with forced browser rendering
gh workflow run scrape.yml -f mode=live -f sources=ched,dost-sei,ust,megaworld-foundation -f force_browser=true

# Run an offline curated seed into Turso
gh workflow run scrape.yml -f mode=seed-curated -f fail_on_error=true

# Run source health checks
gh workflow run scrape.yml -f mode=health -f fail_on_error=true
```

For the full Secrets/Variables reference, all 19 valid `sources` slugs, browser engine fallback options, and troubleshooting steps, see **[docs/github-actions.md](docs/github-actions.md)**.
