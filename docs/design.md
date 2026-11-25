# ScholarshipPH Scraper — Architecture & Design Specification

## 1. Understanding Summary
- **What is being built:** A zero-budget Python scholarship scraping, extraction, normalization, deduplication, and change-tracking pipeline for Philippine scholarships, persisting structured records into **Turso (libSQL / SQLite)**.
- **Why it exists:** To aggregate and continuously verify fragmented Philippine scholarship opportunities (programs, application cycles, eligibility rules, benefits, requirements, and source evidence) from official agencies, universities, and foundations into a single trustworthy database.
- **Who it is for:** Operated by a solo developer at \$0/month to power the downstream **ScholarshipPH** discovery and eligibility-matching platform for Filipino students and parents.
- **Browser & extraction runtime:** Tiered fetching that uses fast HTTP (`httpx`) + HTML/PDF extraction first, falling back to browser rendering via an environment-aware adapter (`invisible-playwright` on Linux `x86_64` / Docker / GitHub Actions, and standard Playwright Firefox on macOS for native local development).
- **Initial v1 connector scope:** 8 high-value official sources — **CHED**, **DOST-SEI**, **UniFAST**, **TESDA**, **UP**, **Ateneo**, **DLSU**, and **SM Foundation** — using deterministic HTML/regex/PDF extraction with zero paid AI API dependencies.
- **Key constraints:** \$0/month infrastructure (Turso Free tier + GitHub Actions + local Mac), compliance with Philippine Data Privacy Act (RA 10173 / NPC Advisory 2026-01 — only public scholarship announcements, zero PII/applicant scraping), and no bypassing/solving of active CAPTCHAs or human-verification gates.
- **Explicit non-goals (Phase 1):** Building the React Native/Expo mobile frontend, the React admin web UI, push notification delivery (FCM), user authentication/bookmark tables, or paid LLM extraction pipelines.

---

## 2. Assumptions & Non-Functional Requirements
1. **Performance & Resource Budget:** Scraper runs are batch background jobs (every 12–24 hours). Full pipeline execution across the 8 initial sources completes within `< 10 minutes` on a standard GitHub Actions runner or local Mac, launching the browser engine only for JS-dependent or fingerprint-sensitive targets.
2. **Scale & Turso Quota Efficiency:** The dataset targets 50–500 active scholarship programs/cycles initially (well within Turso Free's 5 GB storage, 500M row reads/month, and 10M row writes/month). All deduplication lookups and change checks use indexed hash/slug queries and in-memory Python fuzzy matching (`rapidfuzz`) + SQLite FTS5 to avoid full-table scans.
3. **Local-First Closed-Loop Testing:** When `TURSO_DATABASE_URL` and `TURSO_AUTH_TOKEN` are not set (or when `TURSO_DATABASE_URL` points to a local file), the database layer defaults seamlessly to a local SQLite/libSQL file (`scholarships.db`) and supports JSON snapshot exports.
4. **Reliability & Philippine `.gov.ph` Resilience:** Connectors use conditional HTTP headers (`ETag` / `If-Modified-Since`), content SHA-256 hashing, per-domain rate limiting, configurable timeouts/retries, and isolated failure handling.
5. **Security & Data Integrity:** Missing deadlines or eligibility criteria remain explicitly `NULL` / `UNKNOWN` rather than guessed. Every extracted cycle and eligibility rule retains a `source_document_id`, `canonical_url`, `content_hash`, confidence score, and verification state (`unverified`, `pending`, `verified`, `rejected`).
6. **Maintenance & Ownership:** Maintained by a solo developer using `uv` (Python `>=3.11`), strict Pydantic models, and automated unit + fixture-backed contract tests for every source adapter.

---

## 3. Decision Log
| # | Decision | Alternatives Considered | Why Chosen |
|---|---|---|---|
| 1 | **Python (`>=3.11` with `uv`) scraper pipeline + dual-engine Playwright adapter** | 100% TypeScript scraper; Docker-only `linux/amd64` on Mac; Node client over Python `launch_server()` WS | `oss-invisible/playwright` is Python-only and Linux/Windows `x86_64`-only; dual-engine adapter gives native speed on macOS and `invisible-playwright` on Linux CI. |
| 2 | **Turso (libSQL / SQLite) persistence** | Supabase Free PostgreSQL; local JSON files only | Zero 7-day inactivity pausing, 5 GB free storage, and 100% SQL dialect parity between local `.db` files on macOS and remote Turso cloud DB. |
| 3 | **8 Tier-1 Gov/Uni/Foundation connectors with deterministic HTML/PDF extraction** | All 43 candidate sources; paid LLM extraction | Avoids token costs, focuses on highest-impact verified PH scholarships first, and proves the adapter architecture before scaling. |
| 4 | **Tiered Fetcher (`httpx` + `BeautifulSoup`/`pypdf` -> `BrowserEngine` fallback)** | Browser-everywhere crawler; Scrapy + Playwright middleware | Minimizes RAM and GitHub Actions runner minutes while preserving browser rendering for JS/Cloudflare-fronted pages. |
| 5 | **Program vs. Cycle vs. Source Document separation** | Single flat `scholarships` table | Prevents yearly application cycles (e.g., DOST-SEI 2026 vs. 2027) from overwriting or duplicating continuing scholarship programs. |

---

## 4. Key Technical Risks & Mitigations
| Risk | Impact | Mitigation |
|---|---|---|
| Website layout changes | Connector fails to extract fields | `health_check()` landmark verification + fixture contract tests |
| Platform incompatibility of `invisible-playwright` on macOS | Local development blocked | `BrowserEngine` auto-detects `Linux/Windows x86_64` for `invisible-playwright` and falls back to standard Playwright Firefox on macOS |
| Active CAPTCHA / Turnstile gates | Page inaccessible | Detect challenge markers, halt cleanly with `status="blocked_challenge"`, never attempt to bypass or solve |
| Duplicate scholarship records | Cluttered directory | 3-layer deduplication: exact source URL / hash -> provider + normalized slug -> `rapidfuzz` token-set similarity (`>= 88`) |
| Ambiguous or rolling deadlines | False expired/open statuses | Keep `application_deadline = NULL`, record raw date text in description/evidence, lower confidence score |
| Turso row-read exhaustion | Free quota exceeded | SHA-256 `content_hash` short-circuiting before extraction + strict indexes on `canonical_url`, `content_hash`, and `slug` |

---

## 5. Final System Design

### 5.1 Project Layout
```text
scholarship_scraper/
├── pyproject.toml
├── .github/workflows/scrape.yml
├── docs/design.md
├── src/scholarship_scraper/
│   ├── __init__.py
│   ├── cli.py                 # CLI entrypoint: init-db, scrape, health, stats, verify, export, match
│   ├── config.py              # Settings (TURSO_DATABASE_URL, TURSO_AUTH_TOKEN, browser engine mode)
│   ├── models.py              # Domain models (DiscoveredDocument, ExtractedScholarship, EligibilityRule, etc.)
│   ├── db/
│   │   ├── schema.sql         # Turso / libSQL DDL + FTS5 + indexes
│   │   └── repository.py      # Database client (libSQL HTTP/local SQLite), upserts, change tracking
│   ├── fetcher/
│   │   ├── browser.py         # OS/arch-aware InvisiblePlaywright / Playwright Firefox engine
│   │   ├── http.py            # httpx client with conditional headers, retries, PDF text extraction
│   │   └── tiered.py          # Unified fetcher with SHA-256 content-hash & challenge detection
│   ├── pipeline/
│   │   ├── normalizer.py      # Philippine date, GWA, PHP currency, region, and rule parsers
│   │   ├── deduplicator.py    # Exact slug + rapidfuzz fuzzy matcher
│   │   ├── eligibility.py     # Deterministic student-profile eligibility matching engine
│   │   └── runner.py          # Orchestrates runs, isolates errors, logs scraper_runs
│   └── connectors/
│       ├── base.py            # ScholarshipSourceAdapter abstract base / protocol
│       ├── registry.py        # Registry of the 8 initial Philippine sources
│       └── sources/
│           ├── ched.py
│           ├── dost_sei.py
│           ├── unifast.py
│           ├── tesda.py
│           ├── up.py
│           ├── ateneo.py
│           ├── dlsu.py
│           └── sm_foundation.py
└── tests/
    ├── fixtures/              # Realistic HTML & PDF fixtures for all 8 PH sources
    ├── test_normalizer.py
    ├── test_deduplicator.py
    ├── test_connectors.py
    ├── test_eligibility.py
    └── test_pipeline_e2e.py
```

### 5.2 Database Schema (Turso / libSQL)
- `providers`: Scholarship providers (`government`, `university`, `foundation`, `private`).
- `sources`: Configured scraper sources with `adapter_key`, `requires_browser`, `etag`, `last_modified`, `last_success_at`, `last_error`.
- `scholarship_programs`: Continuing scholarship programs with `provider_id`, `name`, `slug`, `education_levels_json`, `program_category`.
- `scholarship_cycles`: Application cycles with `program_id`, `cycle_name`, `application_start`, `application_deadline`, `status`, `verification_status`, `application_url`.
- `source_documents`: Extracted source evidence linked to `source_id` and `cycle_id` with `canonical_url` and `content_hash`.
- `eligibility_rules`: Structured rules (`citizenship`, `minimum_gwa`, `education_level`, `income_ceiling`, `eligible_courses`, `eligible_regions`) with operators (`EQ`, `GTE`, `LTE`, `IN`) and JSON values.
- `scholarship_benefits`: Structured benefits (`tuition`, `stipend`, `book_allowance`, `thesis_grant`, etc.) with numeric PHP amounts and frequencies.
- `scholarship_requirements`: Documentary requirements (`transcript`, `itr`, `birth_certificate`, `good_moral`, etc.).
- `verification_records`: Audit log of human/automated status transitions.
- `scraper_runs` & `content_changes`: Execution telemetry and field-level diffs across runs.
- `scholarships_fts`: SQLite FTS5 virtual table for instant keyword search.
