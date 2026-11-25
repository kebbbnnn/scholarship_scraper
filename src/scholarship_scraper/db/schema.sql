-- Turso (libSQL / SQLite) Schema for ScholarshipPH Scraper Pipeline

CREATE TABLE IF NOT EXISTS providers (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    provider_type TEXT NOT NULL,
    website_url TEXT NOT NULL,
    logo_url TEXT,
    description TEXT,
    is_verified INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sources (
    id TEXT PRIMARY KEY,
    provider_id TEXT NOT NULL REFERENCES providers(id),
    name TEXT NOT NULL,
    adapter_key TEXT NOT NULL UNIQUE,
    base_url TEXT NOT NULL,
    source_type TEXT NOT NULL DEFAULT 'html',
    requires_browser INTEGER NOT NULL DEFAULT 0,
    crawl_interval_minutes INTEGER NOT NULL DEFAULT 720,
    enabled INTEGER NOT NULL DEFAULT 1,
    etag TEXT,
    last_modified TEXT,
    robots_policy_checked_at TEXT,
    last_success_at TEXT,
    last_error TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS scholarship_programs (
    id TEXT PRIMARY KEY,
    provider_id TEXT NOT NULL REFERENCES providers(id),
    name TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL DEFAULT '',
    education_levels_json TEXT NOT NULL DEFAULT '[]',
    eligible_regions_json TEXT NOT NULL DEFAULT '["NATIONAL"]',
    eligible_courses_json TEXT NOT NULL DEFAULT '[]',
    program_category TEXT NOT NULL DEFAULT 'general',
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS scholarship_cycles (
    id TEXT PRIMARY KEY,
    program_id TEXT NOT NULL REFERENCES scholarship_programs(id),
    cycle_name TEXT NOT NULL,
    application_start TEXT,
    application_deadline TEXT,
    deadline_timezone TEXT NOT NULL DEFAULT 'Asia/Manila',
    status TEXT NOT NULL DEFAULT 'unverified',
    application_url TEXT,
    announcement_date TEXT,
    published_at TEXT,
    verified_at TEXT,
    verification_status TEXT NOT NULL DEFAULT 'unverified',
    confidence REAL NOT NULL DEFAULT 0.8,
    last_changed_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(program_id, cycle_name)
);

CREATE TABLE IF NOT EXISTS source_documents (
    id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES sources(id),
    cycle_id TEXT REFERENCES scholarship_cycles(id),
    canonical_url TEXT NOT NULL,
    title TEXT NOT NULL,
    document_type TEXT NOT NULL DEFAULT 'html',
    published_at TEXT,
    content_hash TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    extraction_status TEXT NOT NULL DEFAULT 'processed',
    extracted_text TEXT
);

CREATE TABLE IF NOT EXISTS eligibility_rules (
    id TEXT PRIMARY KEY,
    cycle_id TEXT NOT NULL REFERENCES scholarship_cycles(id),
    rule_type TEXT NOT NULL,
    operator TEXT NOT NULL,
    value_json TEXT NOT NULL,
    is_mandatory INTEGER NOT NULL DEFAULT 1,
    evidence TEXT NOT NULL,
    source_document_id TEXT REFERENCES source_documents(id)
);

CREATE TABLE IF NOT EXISTS scholarship_benefits (
    id TEXT PRIMARY KEY,
    cycle_id TEXT NOT NULL REFERENCES scholarship_cycles(id),
    benefit_type TEXT NOT NULL,
    amount REAL,
    currency TEXT NOT NULL DEFAULT 'PHP',
    frequency TEXT NOT NULL DEFAULT 'per_semester',
    description TEXT NOT NULL,
    is_estimated INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS scholarship_requirements (
    id TEXT PRIMARY KEY,
    cycle_id TEXT NOT NULL REFERENCES scholarship_cycles(id),
    name TEXT NOT NULL,
    description TEXT NOT NULL,
    is_required INTEGER NOT NULL DEFAULT 1,
    document_type TEXT NOT NULL DEFAULT 'document'
);

CREATE TABLE IF NOT EXISTS verification_records (
    id TEXT PRIMARY KEY,
    cycle_id TEXT NOT NULL REFERENCES scholarship_cycles(id),
    reviewer_id TEXT NOT NULL DEFAULT 'system',
    verification_status TEXT NOT NULL,
    notes TEXT,
    reviewed_at TEXT NOT NULL,
    previous_version_json TEXT,
    current_version_json TEXT
);

CREATE TABLE IF NOT EXISTS scraper_runs (
    id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES sources(id),
    adapter_key TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL,
    engine_used TEXT NOT NULL DEFAULT 'httpx',
    documents_discovered INTEGER NOT NULL DEFAULT 0,
    documents_extracted INTEGER NOT NULL DEFAULT 0,
    scholarships_upserted INTEGER NOT NULL DEFAULT 0,
    duplicates_skipped INTEGER NOT NULL DEFAULT 0,
    error_message TEXT
);

CREATE TABLE IF NOT EXISTS content_changes (
    id TEXT PRIMARY KEY,
    cycle_id TEXT NOT NULL REFERENCES scholarship_cycles(id),
    source_document_id TEXT REFERENCES source_documents(id),
    change_type TEXT NOT NULL,
    field_name TEXT NOT NULL,
    old_value TEXT,
    new_value TEXT,
    detected_at TEXT NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS scholarships_fts USING fts5(
    program_id UNINDEXED,
    cycle_id UNINDEXED,
    program_name,
    provider_name,
    description,
    eligible_courses,
    eligible_regions
);

CREATE INDEX IF NOT EXISTS idx_cycles_status ON scholarship_cycles(status);
CREATE INDEX IF NOT EXISTS idx_cycles_deadline ON scholarship_cycles(application_deadline);
CREATE INDEX IF NOT EXISTS idx_cycles_verification ON scholarship_cycles(verification_status);
CREATE INDEX IF NOT EXISTS idx_programs_provider ON scholarship_programs(provider_id);
CREATE INDEX IF NOT EXISTS idx_programs_slug ON scholarship_programs(slug);
CREATE INDEX IF NOT EXISTS idx_rules_cycle ON eligibility_rules(cycle_id);
CREATE INDEX IF NOT EXISTS idx_benefits_cycle ON scholarship_benefits(cycle_id);
CREATE INDEX IF NOT EXISTS idx_requirements_cycle ON scholarship_requirements(cycle_id);
CREATE INDEX IF NOT EXISTS idx_documents_hash ON source_documents(canonical_url, content_hash);
CREATE INDEX IF NOT EXISTS idx_sources_enabled ON sources(enabled);
