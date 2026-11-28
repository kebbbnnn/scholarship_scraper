# GitHub Actions Usage Guide

This guide documents how to configure, trigger, inspect, and troubleshoot the GitHub Actions workflows for **ScholarshipPH Scraper (`scholarship-scraper`)**.

---

## Workflows Overview

| Workflow | File | Triggers | Purpose |
| --- | --- | --- | --- |
| **Scholarship Collection Pipeline** | [`.github/workflows/scrape.yml`](../.github/workflows/scrape.yml) | Manual `workflow_dispatch` (scheduled `0 */12 * * *` cron trigger is currently disabled) | Runs live scraping, curated seeding, or health checks on `ubuntu-latest`; writes Markdown Job Summaries; persists to Turso Cloud or uploads SQLite/JSON artifacts. |
| **CI** | [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) | Push to `main`/`master`, pull requests, and manual `workflow_dispatch` | Runs `ruff check .`, `pytest -v`, and an end-to-end CLI curated pipeline smoke test. |

**Concurrency & Safety Defaults:**
- `scrape.yml` uses `concurrency: group: scholarship-collection` with `cancel-in-progress: false` so overlapping scheduled/manual runs queue instead of interrupting an active database write. Timeout: `30 minutes`.
- `ci.yml` uses `cancel-in-progress: true` per git ref so outdated push/PR runs cancel cleanly. Timeout: `10 minutes`.
- Both workflows request read-only `permissions: contents: read`.

---

## Quick Start

### 1. Push the Repository to GitHub

If the project is not yet a Git repository:

```bash
git init
git add .
git commit -m "Initial commit with GitHub Actions workflows"
gh repo create scholarship-scraper --private --source=. --push
```

> `.env`, `*.db`, `.venv/`, and `exports/` are excluded by [`.gitignore`](../.gitignore) so local credentials and SQLite files are never committed.

### 2. Run a Zero-Secret Smoke Test

You can run the scraper workflow immediately **without configuring any secrets**:

1. Open your repository on GitHub and go to **Actions → Scholarship Collection Pipeline**.
2. Click **Run workflow**.
3. Set **`mode`** to `seed-curated` and **`fail_on_error`** to `true`.
4. Click **Run workflow**.

In `seed-curated` mode, the workflow skips downloading browser binaries, runs the full extraction/normalization/deduplication pipeline against the built-in curated Philippine scholarship snapshots (~20 seconds), prints a summary table in the **Job Summary**, and uploads `scholarships.json` and `scholarships.db` as a downloadable artifact.

### 3. Enable Persistent Cloud Storage (Turso)

For scheduled runs to persist data across runs and feed the ScholarshipPH web app, create a free [Turso](https://turso.tech) database and save its URL and auth token as repository secrets.

**Using GitHub CLI (`gh`):**

```bash
turso db create scholarship-ph

gh secret set TURSO_DATABASE_URL --body "$(turso db show scholarship-ph --url)"
gh secret set TURSO_AUTH_TOKEN --body "$(turso db tokens create scholarship-ph)"
```

**Using the GitHub Web UI:**

1. Go to **Settings → Secrets and variables → Actions**.
2. Under **Repository secrets**, click **New repository secret**:
   - Name: `TURSO_DATABASE_URL` — Value: `libsql://<db-name>-<org>.turso.io` *(may also be stored under **Variables** instead of **Secrets**)*
   - Name: `TURSO_AUTH_TOKEN` — Value: JWT from `turso db tokens create <db-name>`

---

## Storage Modes & Config Validation

At the start of every `scrape.yml` run, the **Validate database configuration** step inspects `TURSO_DATABASE_URL` and `TURSO_AUTH_TOKEN` before installing browsers or running collectors:

| `TURSO_DATABASE_URL` | `TURSO_AUTH_TOKEN` | Resulting Behavior |
| --- | --- | --- |
| Remote (`libsql://...` or `https://...`) | Set | **Turso Cloud mode:** initializes schema and upserts directly into Turso; exports `exports/scholarships.json` as an artifact. |
| Empty / unset | Empty / unset | **Local SQLite + Artifacts mode:** writes to `file:scholarships.db`, adds an info banner to the Job Summary, and uploads both `scholarships.json` and `scholarships.db` in the workflow artifact. |
| Remote (`libsql://...` or `https://...`) | Empty / unset | **Fails fast** with an error asking you to configure `TURSO_AUTH_TOKEN`. |
| Empty / unset | Set | **Fails fast** with an error asking you to configure `TURSO_DATABASE_URL`. |

> Blank or unset GitHub Actions secrets and variables are normalized to defaults by `ScraperConfig.from_env()` in [`src/scholarship_scraper/config.py`](../src/scholarship_scraper/config.py), preventing empty-string crashes or unnamed temporary SQLite files.

---

## Secrets & Repository Variables Reference

Configure these under **Settings → Secrets and variables → Actions**.

### Secrets

| Secret Name | Required | Accepted as Variable? | Description |
| --- | --- | --- | --- |
| `TURSO_DATABASE_URL` | For Turso persistence | Yes (`vars.TURSO_DATABASE_URL`) | Remote Turso URL (`libsql://<db>-<org>.turso.io` or `https://...`). Omit for local SQLite + artifacts mode. |
| `TURSO_AUTH_TOKEN` | When using remote Turso | No (Secret only) | Turso database JWT token. |
| `SCRAPER_PROXY_SERVER` | No | Yes (`vars.SCRAPER_PROXY_SERVER`) | Optional proxy endpoint (`socks5://host:port` or `http://host:port`) forwarded to the browser engine. |
| `SCRAPER_PROXY_USERNAME` | No | No (Secret only) | Optional proxy authentication username. |
| `SCRAPER_PROXY_PASSWORD` | No | No (Secret only) | Optional proxy authentication password. |
| `GHOST_BASE_URL` | No | Yes (`vars.GHOST_BASE_URL`) | Optional external `ghost-server` HTTP proxy URL (leave unset to run embedded in-process `Ghost(model="gemini")`). |

### Variables (`vars.*`)

| Variable Name | Default | Description |
| --- | --- | --- |
| `SCRAPER_TIMEZONE` | `Asia/Manila` | IANA timezone passed to `invisible-playwright` and deadline evaluation. |
| `SCRAPER_HTTP_TIMEOUT_SECONDS` | `25` | Timeout in seconds for HTTP requests and browser `page.goto()` navigation. |
| `SCRAPER_RATE_LIMIT_DELAY_SECONDS` | `1.0` | Delay in seconds between requests. |
| `SCRAPER_BROWSER_SEED` | *(random per run)* | Optional integer seed for deterministic `invisible-playwright` browser fingerprints. |
| `SCRAPER_LLM_MODEL` | `gemini` | Ghost model identifier used during dynamic LLM extraction. |
| `SCRAPER_LLM_DELAY_SECONDS` | `2.0` | Minimum pacing delay in seconds between Ghost LLM calls. |
| `SCRAPER_LLM_TIMEOUT_SECONDS` | `90` | HTTP timeout in seconds when `GHOST_BASE_URL` is configured. |
| `SCRAPER_LLM_MAX_CHARS` | `24000` | Maximum condensed page text length sent per Gemini extraction prompt. |

---

## Manual Runs (`workflow_dispatch`)

### Workflow Inputs (`scrape.yml`)

| Input | Type | Default | Options / Format | Behavior |
| --- | --- | --- | --- | --- |
| `mode` | choice | `live` | `live`, `seed-curated`, `health` | `live` scrapes live scholarship URLs; `seed-curated` runs offline fixture snapshots (skips browser install); `health` checks URL reachability & layout landmarks without modifying scholarships. |
| `extractor` | choice | `dynamic` | `dynamic`, `deterministic` | `dynamic` runs Ghost (Gemini) multi-hop extraction with automatic deterministic fallback; `deterministic` disables LLM calls and uses HTML/PDF heuristics only. |
| `target_url` | string | `""` | Any public `http(s)://` URL | Optional single scholarship website URL to run via `scrape-url` in `live` mode (overrides `sources`). |
| `sources` | string | `""` (all) | Comma-separated slugs or adapter keys | Limits execution to specific built-in or saved `custom_sources.json` connectors. Unknown values fail immediately with exit code `2` and print valid slugs. |
| `max_pages` | string | `"5"` | Integer $\ge 1$ | Maximum pages fetched per source during dynamic multi-hop crawling. |
| `max_depth` | string | `"2"` | Integer $\ge 0$ | Maximum hop depth per source during dynamic multi-hop crawling. |
| `force_browser` | boolean | `false` | `true` / `false` | Forces headless browser rendering for HTML pages instead of trying `httpx` first (`live` mode only). |
| `no_skip_unchanged` | boolean | `false` | `true` / `false` | Re-extracts documents even if their SHA-256 `content_hash` already exists in `source_documents`. |
| `browser_engine` | choice | `auto` | `auto`, `invisible`, `playwright` | `auto` selects `invisible-playwright` on `ubuntu-latest` (`x86_64`). Switch to `playwright` to use standard Playwright Firefox as a fallback. |
| `fail_on_error` | boolean | `false` | `true` / `false` | Exits non-zero if any source fails or hits `blocked_challenge` (`scrape`), or reports unhealthy (`health`). Even when this fails `run_pipeline`, stats & exports for succeeded sources still run. |

### Valid `sources` Values

You can pass either the short **Provider Slug** or the full **Adapter Key** in the `sources` input (case-insensitive, comma-separated):

| Provider Slug | Adapter Key | Provider | Category | Target URL |
| --- | --- | --- | --- | --- |
| `ched` | `ched_stufaps` | Commission on Higher Education (CHED) | Government | `https://ched.gov.ph/stufaps/` |
| `dost-sei` | `dost_sei` | DOST - Science Education Institute (DOST-SEI) | Government | `https://sei.dost.gov.ph/` |
| `unifast` | `unifast_programs` | UniFAST | Government | `https://unifast.gov.ph/` |
| `tesda` | `tesda_scholarships` | TESDA | Government | `https://www.tesda.gov.ph/About/TESDA/1280` |
| `da-ati` | `da_ati_scholarships` | DA - Agricultural Training Institute (DA-ATI) | Government | `https://ati2.da.gov.ph/ati-main/content/scholarships_updated` |
| `qc-scholarship` | `qc_scholarship` | Quezon City Government (QCYDO) | Government | `https://quezoncity.gov.ph/program/qc-scholarship-program/` |
| `gensan-edukar` | `gensan_edukar` | City Mayor's Office - AKLAT / EduKAR GenSan | Government | `https://www.facebook.com/people/CMO-AklatEdukar-Gensan/61557039060431/` |
| `up` | `up_scholarships` | University of the Philippines (UP) | University | `https://slasonline.up.edu.ph/` |
| `ateneo` | `ateneo_scholarships` | Ateneo de Manila University | University | `https://www.ateneo.edu/college/scholarships` |
| `dlsu` | `dlsu_scholarships` | De La Salle University (DLSU) | University | `https://www.dlsu.edu.ph/admissions/scholarships/` |
| `ust` | `ust_scholarships` | University of Santo Tomas (UST) | University | `https://www.ust.edu.ph/administrative-offices/office-for-student-affairs/` |
| `mapua` | `mapua_scholarships` | Mapúa University | University | `https://www.mapua.edu.ph/scholarship-and-financial-aid/` |
| `sm-foundation` | `sm_foundation` | SM Foundation | Foundation | `https://www.sm-foundation.org/what_we_do/college-scholarship-program/` |
| `megaworld-foundation` | `megaworld_foundation` | Megaworld Foundation | Foundation | `https://www.megaworldfoundation.com/scholarship_program` |
| `gokongwei-foundation` | `gokongwei_foundation` | Gokongwei Brothers Foundation (GBF) | Foundation | `https://www.gokongweibrothersfoundation.org/programs/gbf-stem-scholarship-for-excellence` |
| `ayala-foundation` | `ayala_foundation` | Ayala Foundation | Foundation | `https://ayalafoundation.org/programs/scholarships/` |
| `fulbright-ph` | `fulbright_ph` | Fulbright Philippines (PAEF) | International | `https://www.fulbright.org.ph/index.php/services/grants-for-filipinos` |
| `mext-japan` | `mext_japan` | Japanese Government (MEXT) | International | `https://www.studyinjapan.go.jp/en/planning/scholarships/mext-scholarships/` |
| `erasmus-mundus` | `erasmus_mundus` | European Union (Erasmus+) | International | `https://erasmus-plus.ec.europa.eu/opportunities/individuals/students/erasmus-mundus-joint-masters` |

### Common CLI Recipes (`gh`)

```bash
# 1. Run all 19 built-in (plus custom) sources live
gh workflow run scrape.yml

# 2. Scrape specific sources with forced browser rendering
gh workflow run scrape.yml \
  -f mode=live \
  -f sources=ched,dost-sei,ust,megaworld-foundation \
  -f force_browser=true

# 3. Re-extract all built-in sources ignoring SHA-256 unchanged short-circuit
gh workflow run scrape.yml \
  -f mode=live \
  -f no_skip_unchanged=true

# 4. Seed curated snapshots into Turso (fast, no browser download)
gh workflow run scrape.yml \
  -f mode=seed-curated \
  -f fail_on_error=true

# 5. Run source health and layout landmark checks (fail job if any source drifts)
gh workflow run scrape.yml \
  -f mode=health \
  -f fail_on_error=true

# 6. Use standard Playwright Firefox instead of invisible-playwright
gh workflow run scrape.yml \
  -f mode=live \
  -f browser_engine=playwright

# 7. Manually trigger the CI verification workflow
gh workflow run ci.yml
```

### Monitoring Runs & Downloading Artifacts via `gh`

```bash
# List recent workflow runs
gh run list --workflow=scrape.yml --limit 5

# Watch an in-progress run live in your terminal
gh run watch

# Download the latest exported dataset artifact locally
gh run download --name "scholarships-export-<run_number>-<run_attempt>" --dir ./downloaded-export

# Preview a downloaded local-mode SQLite artifact in the ScholarshipPH web app
uv run scholarship-scraper --db-url file:./downloaded-export/scholarships.db serve --port 8000
```

---

## Job Summaries & Artifacts

Every run publishes structured Markdown directly to the GitHub Actions **Summary** page (`$GITHUB_STEP_SUMMARY`):

- **Scrape Summary Table (`live` / `seed-curated`):** Shows mode, active backend (`Turso Cloud (libSQL)` or `Local SQLite (scholarships.db)`), completion/blocked/failure counts, total upserted vs. skipped counts, and a per-source breakdown (`Source`, `Status`, `Engine`, `Discovered`, `Extracted`, `Upserted`, `Skipped`, `Details`).
- **Health Check Table (`health`):** Shows healthy count, HTTP status code, matched landmark count, and diagnostic message per source.
- **Database Statistics Table (`live` / `seed-curated`):** Shows current row counts across all 10 tables (`providers`, `sources`, `scholarship_programs`, `scholarship_cycles`, `source_documents`, `eligibility_rules`, `scholarship_benefits`, `scholarship_requirements`, `scraper_runs`, `content_changes`).

**Artifacts (`live` and `seed-curated` modes):**
- Artifact name: `scholarships-export-<run_number>-<run_attempt>` (re-run safe with `overwrite: true`).
- Retention: **14 days**.
- Contents:
  - `scholarships.json` — full JSON export of all stored scholarship cycles, rules, benefits, requirements, and source documents.
  - `scholarships.db` — included automatically when running in zero-secret local SQLite mode.

---

## Browser Setup, Caching & Schedule Notes

- **Xvfb & Firefox System Dependencies:** On Linux, `invisible-playwright` launches patched Firefox inside a private `Xvfb` display when `headless=True`. The workflow runs `uv run playwright install-deps firefox` to install `xvfb` and required GTK/NSS/X11 libraries on `ubuntu-latest`.
- **Caching:**
  - Python packages are cached automatically by `astral-sh/setup-uv@v10.4.0` (`enable-cache: true`).
  - The ~260 MB `invisible-playwright` Firefox binary is cached at `~/.cache/invisible-playwright` (keyed on `${{ runner.os }}-invisible-playwright-${{ hashFiles('uv.lock') }}`).
  - Standard Playwright Firefox (when `browser_engine=playwright`) is cached at `~/.cache/ms-playwright`.
  - `GITHUB_TOKEN: ${{ github.token }}` is passed to `uv run invisible-playwright fetch` to avoid anonymous GitHub API rate limits (60 req/hr on shared runner IPs).
- **Customizing the Schedule:** Uncomment and edit the `schedule` / `cron` block in [`.github/workflows/scrape.yml`](../.github/workflows/scrape.yml) to re-enable automatic runs:
  - Currently disabled (commented out): `"0 */12 * * *"` (every 12 hours at 00:00 and 12:00 UTC / 08:00 and 20:00 PHT).
  - Daily at 06:00 PHT (22:00 UTC): `"0 22 * * *"`.
  - GitHub Actions automatically pauses scheduled workflows in repositories with no commit activity for 60 consecutive days; re-enable them from the **Actions** tab if paused.

---

## Troubleshooting

| Symptom | Cause | Resolution |
| --- | --- | --- |
| `TURSO_DATABASE_URL targets a remote Turso database, but the TURSO_AUTH_TOKEN secret is not set.` | Only `TURSO_DATABASE_URL` was added. | Add `TURSO_AUTH_TOKEN` under **Settings → Secrets and variables → Actions → Secrets**. |
| `TURSO_AUTH_TOKEN secret is set, but the TURSO_DATABASE_URL secret is not set.` | Only `TURSO_AUTH_TOKEN` was added (or `TURSO_DATABASE_URL` was misspelled). | Add `TURSO_DATABASE_URL` as a repository secret or variable (`libsql://<db>-<org>.turso.io`). |
| `Turso authentication failed (HTTP 401)` or `HTTP 403` | Token expired, revoked, or belongs to a different database. | Generate a new token (`turso db tokens create <db>`) and update `TURSO_AUTH_TOKEN`. |
| `Unknown source(s): ...` (exit code `2`) | Typo in `sources` input (e.g., `dost` instead of `dost-sei`). | Use the exact provider slugs or adapter keys from the [Valid `sources` Values](#valid-sources-values) table. |
| Source status is `blocked_challenge` | Target site presented an active Cloudflare Turnstile / CAPTCHA gate. The scraper intentionally halts without bypassing it. | Retry later, test `force_browser=true`, or configure `SCRAPER_PROXY_*` secrets if datacenter IPs are challenged. |
| `invisible-playwright fetch` fails due to upstream release download error | Transient GitHub Releases outage or engine pin mismatch. | Re-run the workflow, or temporarily trigger with `-f browser_engine=playwright`. |
| Scheduled runs stopped executing | GitHub disables `schedule` triggers after 60 days without commits. | Open **Actions → Scholarship Collection Pipeline** and click **Enable workflow**. |
