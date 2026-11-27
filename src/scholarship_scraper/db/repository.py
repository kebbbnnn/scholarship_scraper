"""Repository layer encapsulating all Turso / libSQL persistence and change tracking."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scholarship_scraper.db.turso_client import DatabaseClient
from scholarship_scraper.models import (
    ExtractedScholarship,
    VerificationStatus,
    generate_id,
    utc_now_iso,
)
from scholarship_scraper.pipeline.deduplicator import (
    ProgramCandidate,
    find_matching_program,
    slugify_program_name,
)

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


@dataclass(frozen=True)
class UpsertOutcome:
    program_id: str
    cycle_id: str
    is_new_program: bool
    is_new_cycle: bool
    changes_detected: int


class ScholarshipRepository:
    """Manages providers, sources, scholarship programs, cycles, documents, and runs."""

    def __init__(self, client: DatabaseClient) -> None:
        self._client = client

    def initialize_schema(self) -> None:
        schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
        self._client.execute_script(schema_sql)

    def ensure_provider(
        self,
        name: str,
        slug: str,
        provider_type: str,
        website_url: str,
        description: str = "",
    ) -> str:
        existing = self._client.execute(
            "SELECT id FROM providers WHERE slug = ? LIMIT 1;",
            (slug,),
        )
        if existing.rows:
            return str(existing.rows[0]["id"])

        provider_id = generate_id()
        now = utc_now_iso()
        self._client.execute(
            """
            INSERT INTO providers (
                id, name, slug, provider_type, website_url, description,
                is_verified, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?);
            """,
            (provider_id, name, slug, provider_type, website_url, description, now, now),
        )
        return provider_id

    def update_provider_metadata(
        self,
        provider_id: str,
        name: str,
        provider_type: str,
    ) -> None:
        now = utc_now_iso()
        self._client.execute(
            """
            UPDATE providers
            SET name = ?, provider_type = ?, updated_at = ?
            WHERE id = ?;
            """,
            (name, provider_type, now, provider_id),
        )

    def ensure_source(
        self,
        provider_id: str,
        name: str,
        adapter_key: str,
        base_url: str,
        source_type: str = "html",
        requires_browser: bool = False,
        crawl_interval_minutes: int = 720,
    ) -> str:
        existing = self._client.execute(
            "SELECT id FROM sources WHERE adapter_key = ? LIMIT 1;",
            (adapter_key,),
        )
        now = utc_now_iso()
        if existing.rows:
            source_id = str(existing.rows[0]["id"])
            self._client.execute(
                """
                UPDATE sources
                SET name = ?, base_url = ?, source_type = ?, requires_browser = ?, updated_at = ?
                WHERE id = ?;
                """,
                (name, base_url, source_type, int(requires_browser), now, source_id),
            )
            return source_id

        source_id = generate_id()
        self._client.execute(
            """
            INSERT INTO sources (
                id, provider_id, name, adapter_key, base_url, source_type,
                requires_browser, crawl_interval_minutes, enabled, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?);
            """,
            (
                source_id,
                provider_id,
                name,
                adapter_key,
                base_url,
                source_type,
                int(requires_browser),
                crawl_interval_minutes,
                now,
                now,
            ),
        )
        return source_id

    def has_unchanged_document(self, canonical_url: str, content_hash: str) -> bool:
        if not content_hash:
            return False
        result = self._client.execute(
            """
            SELECT id FROM source_documents
            WHERE canonical_url = ? AND content_hash = ?
            LIMIT 1;
            """,
            (canonical_url, content_hash),
        )
        return bool(result.rows)

    def record_source_document(
        self,
        source_id: str,
        canonical_url: str,
        title: str,
        document_type: str,
        content_hash: str,
        extracted_text: str,
        cycle_id: str | None = None,
        published_at: str | None = None,
    ) -> str:
        doc_id = generate_id()
        now = utc_now_iso()
        self._client.execute(
            """
            INSERT INTO source_documents (
                id, source_id, cycle_id, canonical_url, title, document_type,
                published_at, content_hash, fetched_at, extraction_status, extracted_text
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'processed', ?);
            """,
            (
                doc_id,
                source_id,
                cycle_id,
                canonical_url,
                title,
                document_type,
                published_at,
                content_hash,
                now,
                extracted_text[:10000],
            ),
        )
        return doc_id

    def upsert_scholarship(
        self,
        provider_id: str,
        scholarship: ExtractedScholarship,
        source_document_id: str | None = None,
    ) -> UpsertOutcome:
        now = utc_now_iso()
        existing_programs = self._list_provider_programs(provider_id)
        candidate_slug = slugify_program_name(scholarship.provider_slug, scholarship.name)

        matched_program = find_matching_program(
            provider_id=provider_id,
            provider_slug=scholarship.provider_slug,
            program_name=scholarship.name,
            existing_programs=existing_programs,
        )

        education_levels_json = json.dumps([lvl.value for lvl in scholarship.education_levels])
        regions_json = json.dumps(scholarship.eligible_regions)
        courses_json = json.dumps(scholarship.eligible_courses)

        is_new_program = matched_program is None
        if matched_program is None:
            program_id = generate_id()
            self._client.execute(
                """
                INSERT INTO scholarship_programs (
                    id, provider_id, name, slug, description,
                    education_levels_json, eligible_regions_json, eligible_courses_json,
                    program_category, is_active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?);
                """,
                (
                    program_id,
                    provider_id,
                    scholarship.name,
                    candidate_slug,
                    scholarship.description,
                    education_levels_json,
                    regions_json,
                    courses_json,
                    scholarship.program_category,
                    now,
                    now,
                ),
            )
        else:
            program_id = matched_program.id
            existing_prog_row = self._client.execute(
                """
                SELECT description, education_levels_json, eligible_regions_json, eligible_courses_json
                FROM scholarship_programs WHERE id = ? LIMIT 1;
                """,
                (program_id,),
            ).rows[0]

            merged_description = (
                scholarship.description
                if len(scholarship.description) >= len(str(existing_prog_row.get("description") or ""))
                else str(existing_prog_row.get("description") or "")
            )
            merged_levels = _merge_json_lists(
                str(existing_prog_row.get("education_levels_json") or "[]"),
                [lvl.value for lvl in scholarship.education_levels],
            )
            merged_regions = _merge_json_lists(
                str(existing_prog_row.get("eligible_regions_json") or '["NATIONAL"]'),
                scholarship.eligible_regions,
            )
            merged_courses = _merge_json_lists(
                str(existing_prog_row.get("eligible_courses_json") or "[]"),
                scholarship.eligible_courses,
            )

            education_levels_json = json.dumps(merged_levels)
            regions_json = json.dumps(merged_regions)
            courses_json = json.dumps(merged_courses)

            self._client.execute(
                """
                UPDATE scholarship_programs
                SET description = ?,
                    education_levels_json = ?,
                    eligible_regions_json = ?,
                    eligible_courses_json = ?,
                    updated_at = ?
                WHERE id = ?;
                """,
                (
                    merged_description,
                    education_levels_json,
                    regions_json,
                    courses_json,
                    now,
                    program_id,
                ),
            )

        existing_cycle = self._client.execute(
            """
            SELECT id, application_start, application_deadline, status,
                   application_url, verification_status
            FROM scholarship_cycles
            WHERE program_id = ? AND cycle_name = ?
            LIMIT 1;
            """,
            (program_id, scholarship.cycle_name),
        )

        app_start_iso = (
            scholarship.application_start.isoformat()
            if scholarship.application_start
            else None
        )
        app_deadline_iso = (
            scholarship.application_deadline.isoformat()
            if scholarship.application_deadline
            else None
        )
        announcement_iso = (
            scholarship.announcement_date.isoformat()
            if scholarship.announcement_date
            else None
        )

        changes_detected = 0
        is_new_cycle = not bool(existing_cycle.rows)

        if is_new_cycle:
            cycle_id = generate_id()
            initial_verification = (
                VerificationStatus.PENDING.value
                if scholarship.confidence >= 0.75
                else VerificationStatus.UNVERIFIED.value
            )
            self._client.execute(
                """
                INSERT INTO scholarship_cycles (
                    id, program_id, cycle_name, application_start, application_deadline,
                    deadline_timezone, status, application_url, announcement_date,
                    published_at, verification_status, confidence,
                    last_changed_at, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 'Asia/Manila', ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    cycle_id,
                    program_id,
                    scholarship.cycle_name,
                    app_start_iso,
                    app_deadline_iso,
                    scholarship.status.value,
                    scholarship.application_url or scholarship.source_url,
                    announcement_iso,
                    now,
                    initial_verification,
                    scholarship.confidence,
                    now,
                    now,
                    now,
                ),
            )
        else:
            row = existing_cycle.rows[0]
            cycle_id = str(row["id"])
            changes_detected = self._detect_and_record_cycle_changes(
                cycle_id=cycle_id,
                source_document_id=source_document_id,
                existing_row=row,
                new_deadline=app_deadline_iso,
                new_status=scholarship.status.value,
                new_url=scholarship.application_url or scholarship.source_url,
            )
            new_verification_status = (
                VerificationStatus.PENDING.value
                if changes_detected > 0
                else str(row["verification_status"])
            )
            self._client.execute(
                """
                UPDATE scholarship_cycles
                SET application_start = COALESCE(?, application_start),
                    application_deadline = COALESCE(?, application_deadline),
                    status = ?,
                    application_url = COALESCE(?, application_url),
                    verification_status = ?,
                    confidence = ?,
                    last_changed_at = CASE WHEN ? > 0 THEN ? ELSE last_changed_at END,
                    updated_at = ?
                WHERE id = ?;
                """,
                (
                    app_start_iso,
                    app_deadline_iso,
                    scholarship.status.value,
                    scholarship.application_url or scholarship.source_url,
                    new_verification_status,
                    scholarship.confidence,
                    changes_detected,
                    now,
                    now,
                    cycle_id,
                ),
            )

        if source_document_id:
            self._client.execute(
                "UPDATE source_documents SET cycle_id = ? WHERE id = ?;",
                (cycle_id, source_document_id),
            )

        self._replace_cycle_details(cycle_id, scholarship, source_document_id)
        self._refresh_fts_index(program_id, cycle_id, scholarship)

        return UpsertOutcome(
            program_id=program_id,
            cycle_id=cycle_id,
            is_new_program=is_new_program,
            is_new_cycle=is_new_cycle,
            changes_detected=changes_detected,
        )

    def start_scraper_run(self, source_id: str, adapter_key: str, engine_used: str) -> str:
        run_id = generate_id()
        self._client.execute(
            """
            INSERT INTO scraper_runs (
                id, source_id, adapter_key, started_at, status, engine_used
            ) VALUES (?, ?, ?, ?, 'running', ?);
            """,
            (run_id, source_id, adapter_key, utc_now_iso(), engine_used),
        )
        return run_id

    def finish_scraper_run(
        self,
        run_id: str,
        source_id: str,
        status: str,
        engine_used: str,
        documents_discovered: int,
        documents_extracted: int,
        scholarships_upserted: int,
        duplicates_skipped: int,
        error_message: str | None = None,
    ) -> None:
        now = utc_now_iso()
        self._client.execute(
            """
            UPDATE scraper_runs
            SET finished_at = ?,
                status = ?,
                engine_used = ?,
                documents_discovered = ?,
                documents_extracted = ?,
                scholarships_upserted = ?,
                duplicates_skipped = ?,
                error_message = ?
            WHERE id = ?;
            """,
            (
                now,
                status,
                engine_used,
                documents_discovered,
                documents_extracted,
                scholarships_upserted,
                duplicates_skipped,
                error_message,
                run_id,
            ),
        )
        if status == "completed":
            self._client.execute(
                "UPDATE sources SET last_success_at = ?, last_error = NULL, updated_at = ? WHERE id = ?;",
                (now, now, source_id),
            )
        elif error_message:
            self._client.execute(
                "UPDATE sources SET last_error = ?, updated_at = ? WHERE id = ?;",
                (error_message, now, source_id),
            )

    def verify_cycle(
        self,
        cycle_id: str,
        status: VerificationStatus,
        reviewer_id: str = "admin",
        notes: str = "",
    ) -> bool:
        existing = self._client.execute(
            "SELECT id, verification_status, status, application_deadline FROM scholarship_cycles WHERE id = ?;",
            (cycle_id,),
        )
        if not existing.rows:
            return False

        prev_row = existing.rows[0]
        now = utc_now_iso()
        self._client.execute(
            """
            UPDATE scholarship_cycles
            SET verification_status = ?, verified_at = ?, updated_at = ?
            WHERE id = ?;
            """,
            (status.value, now, now, cycle_id),
        )
        self._client.execute(
            """
            INSERT INTO verification_records (
                id, cycle_id, reviewer_id, verification_status, notes,
                reviewed_at, previous_version_json, current_version_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                generate_id(),
                cycle_id,
                reviewer_id,
                status.value,
                notes,
                now,
                json.dumps(prev_row),
                json.dumps({**prev_row, "verification_status": status.value}),
            ),
        )
        return True

    def list_scholarships(
        self,
        status: str | None = None,
        search_query: str | None = None,
    ) -> list[dict[str, Any]]:
        if search_query:
            result = self._client.execute(
                """
                SELECT
                    c.id AS cycle_id,
                    p.id AS program_id,
                    p.name AS program_name,
                    p.slug AS program_slug,
                    p.description,
                    p.program_category,
                    p.education_levels_json,
                    p.eligible_regions_json,
                    p.eligible_courses_json,
                    pr.name AS provider_name,
                    pr.slug AS provider_slug,
                    pr.provider_type,
                    c.cycle_name,
                    c.application_start,
                    c.application_deadline,
                    c.status,
                    c.verification_status,
                    c.application_url,
                    c.confidence,
                    c.last_changed_at
                FROM scholarships_fts fts
                JOIN scholarship_cycles c ON c.id = fts.cycle_id
                JOIN scholarship_programs p ON p.id = c.program_id
                JOIN providers pr ON pr.id = p.provider_id
                WHERE scholarships_fts MATCH ?
                ORDER BY c.application_deadline IS NULL, c.application_deadline ASC, p.name ASC;
                """,
                (search_query,),
            )
            return self._attach_cycle_children(result.rows)

        where_clause = ""
        params: list[Any] = []
        if status:
            where_clause = "WHERE c.status = ?"
            params.append(status)

        result = self._client.execute(
            f"""
            SELECT
                c.id AS cycle_id,
                p.id AS program_id,
                p.name AS program_name,
                p.slug AS program_slug,
                p.description,
                p.program_category,
                p.education_levels_json,
                p.eligible_regions_json,
                p.eligible_courses_json,
                pr.name AS provider_name,
                pr.slug AS provider_slug,
                pr.provider_type,
                c.cycle_name,
                c.application_start,
                c.application_deadline,
                c.status,
                c.verification_status,
                c.application_url,
                c.confidence,
                c.last_changed_at
            FROM scholarship_cycles c
            JOIN scholarship_programs p ON p.id = c.program_id
            JOIN providers pr ON pr.id = p.provider_id
            {where_clause}
            ORDER BY c.application_deadline IS NULL, c.application_deadline ASC, p.name ASC;
            """,
            tuple(params),
        )
        return self._attach_cycle_children(result.rows)

    def get_stats(self) -> dict[str, int]:
        tables = (
            "providers",
            "sources",
            "scholarship_programs",
            "scholarship_cycles",
            "source_documents",
            "eligibility_rules",
            "scholarship_benefits",
            "scholarship_requirements",
            "scraper_runs",
            "content_changes",
        )
        statements = [(f"SELECT COUNT(*) AS cnt FROM {table};", ()) for table in tables]
        results = self._client.execute_batch(statements)
        return {
            table: int(res.rows[0]["cnt"]) if res.rows else 0
            for table, res in zip(tables, results)
        }

    def list_sources_with_telemetry(self) -> list[dict[str, Any]]:
        sources_query = (
            """
            SELECT
                s.id AS source_id,
                s.name AS source_name,
                s.adapter_key,
                s.base_url,
                s.source_type,
                s.requires_browser,
                s.enabled,
                s.last_success_at,
                s.last_error,
                pr.name AS provider_name,
                pr.slug AS provider_slug,
                pr.provider_type,
                pr.website_url
            FROM sources s
            JOIN providers pr ON pr.id = s.provider_id
            ORDER BY pr.provider_type ASC, pr.name ASC;
            """,
            (),
        )
        runs_query = (
            """
            SELECT
                source_id,
                adapter_key,
                status,
                engine_used,
                documents_discovered,
                documents_extracted,
                scholarships_upserted,
                duplicates_skipped,
                started_at,
                finished_at,
                error_message
            FROM scraper_runs
            ORDER BY started_at DESC;
            """,
            (),
        )
        sources_res, runs_res = self._client.execute_batch([sources_query, runs_query])

        latest_run_by_source: dict[str, dict[str, Any]] = {}
        for run in runs_res.rows:
            src_id = str(run["source_id"])
            if src_id not in latest_run_by_source:
                latest_run_by_source[src_id] = dict(run)

        items: list[dict[str, Any]] = []
        for row in sources_res.rows:
            src_id = str(row["source_id"])
            latest_run = latest_run_by_source.get(src_id)
            items.append(
                {
                    "source_id": src_id,
                    "source_name": row["source_name"],
                    "adapter_key": row["adapter_key"],
                    "base_url": row["base_url"],
                    "source_type": row["source_type"],
                    "requires_browser": bool(row["requires_browser"]),
                    "enabled": bool(row["enabled"]),
                    "last_success_at": row["last_success_at"],
                    "last_error": row["last_error"],
                    "provider_name": row["provider_name"],
                    "provider_slug": row["provider_slug"],
                    "provider_type": row["provider_type"],
                    "website_url": row["website_url"],
                    "latest_run": latest_run,
                }
            )
        return items

    def _list_provider_programs(self, provider_id: str) -> list[ProgramCandidate]:
        result = self._client.execute(
            "SELECT id, name, slug FROM scholarship_programs WHERE provider_id = ?;",
            (provider_id,),
        )
        return [
            ProgramCandidate(
                id=str(row["id"]),
                provider_id=provider_id,
                name=str(row["name"]),
                slug=str(row["slug"]),
            )
            for row in result.rows
        ]

    def _detect_and_record_cycle_changes(
        self,
        cycle_id: str,
        source_document_id: str | None,
        existing_row: dict[str, Any],
        new_deadline: str | None,
        new_status: str,
        new_url: str | None,
    ) -> int:
        changes: list[tuple[str, str, str | None, str | None]] = []
        old_deadline = existing_row.get("application_deadline")
        if new_deadline and old_deadline != new_deadline:
            changes.append(("deadline_changed", "application_deadline", old_deadline, new_deadline))

        old_status = existing_row.get("status")
        if old_status and old_status != new_status:
            changes.append(("status_changed", "status", str(old_status), new_status))

        old_url = existing_row.get("application_url")
        if new_url and old_url and old_url != new_url:
            changes.append(("url_changed", "application_url", str(old_url), new_url))

        now = utc_now_iso()
        for change_type, field_name, old_val, new_val in changes:
            self._client.execute(
                """
                INSERT INTO content_changes (
                    id, cycle_id, source_document_id, change_type,
                    field_name, old_value, new_value, detected_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    generate_id(),
                    cycle_id,
                    source_document_id,
                    change_type,
                    field_name,
                    old_val,
                    new_val,
                    now,
                ),
            )
        return len(changes)

    def _replace_cycle_details(
        self,
        cycle_id: str,
        scholarship: ExtractedScholarship,
        source_document_id: str | None,
    ) -> None:
        statements: list[tuple[str, tuple[Any, ...]]] = [
            ("DELETE FROM eligibility_rules WHERE cycle_id = ?;", (cycle_id,)),
            ("DELETE FROM scholarship_benefits WHERE cycle_id = ?;", (cycle_id,)),
            ("DELETE FROM scholarship_requirements WHERE cycle_id = ?;", (cycle_id,)),
        ]

        for rule in scholarship.structured_rules:
            statements.append(
                (
                    """
                    INSERT INTO eligibility_rules (
                        id, cycle_id, rule_type, operator, value_json,
                        is_mandatory, evidence, source_document_id
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        generate_id(),
                        cycle_id,
                        rule.rule_type.value,
                        rule.operator.value,
                        json.dumps(rule.value),
                        int(rule.is_mandatory),
                        rule.evidence,
                        source_document_id,
                    ),
                )
            )

        for benefit in scholarship.structured_benefits:
            statements.append(
                (
                    """
                    INSERT INTO scholarship_benefits (
                        id, cycle_id, benefit_type, amount, currency,
                        frequency, description, is_estimated
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        generate_id(),
                        cycle_id,
                        benefit.benefit_type,
                        benefit.amount,
                        benefit.currency,
                        benefit.frequency,
                        benefit.description,
                        int(benefit.is_estimated),
                    ),
                )
            )

        for req in scholarship.structured_requirements:
            statements.append(
                (
                    """
                    INSERT INTO scholarship_requirements (
                        id, cycle_id, name, description, is_required, document_type
                    ) VALUES (?, ?, ?, ?, ?, ?);
                    """,
                    (
                        generate_id(),
                        cycle_id,
                        req.name,
                        req.description,
                        int(req.is_required),
                        req.document_type,
                    ),
                )
            )

        self._client.execute_batch(statements)

    def _refresh_fts_index(
        self,
        program_id: str,
        cycle_id: str,
        scholarship: ExtractedScholarship,
    ) -> None:
        prog_rows = self._client.execute(
            """
            SELECT name, description, eligible_courses_json, eligible_regions_json
            FROM scholarship_programs WHERE id = ? LIMIT 1;
            """,
            (program_id,),
        ).rows
        if prog_rows:
            prog = prog_rows[0]
            prog_name = str(prog["name"])
            prog_desc = str(prog["description"])
            courses_str = " ".join(json.loads(str(prog["eligible_courses_json"] or "[]")))
            regions_str = " ".join(json.loads(str(prog["eligible_regions_json"] or "[]")))
        else:
            prog_name = scholarship.name
            prog_desc = scholarship.description
            courses_str = " ".join(scholarship.eligible_courses)
            regions_str = " ".join(scholarship.eligible_regions)

        self._client.execute(
            "DELETE FROM scholarships_fts WHERE cycle_id = ?;",
            (cycle_id,),
        )
        self._client.execute(
            """
            INSERT INTO scholarships_fts (
                program_id, cycle_id, program_name, provider_name,
                description, eligible_courses, eligible_regions
            ) VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            (
                program_id,
                cycle_id,
                prog_name,
                scholarship.provider_name,
                prog_desc,
                courses_str,
                regions_str,
            ),
        )

    def _attach_cycle_children(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not rows:
            return []

        cycle_ids = tuple(str(row["cycle_id"]) for row in rows)
        placeholders = ", ".join("?" for _ in cycle_ids)
        rules_res, benefits_res, requirements_res, docs_res = self._client.execute_batch(
            [
                (
                    f"""
                    SELECT cycle_id, rule_type, operator, value_json, is_mandatory, evidence
                    FROM eligibility_rules
                    WHERE cycle_id IN ({placeholders});
                    """,
                    cycle_ids,
                ),
                (
                    f"""
                    SELECT cycle_id, benefit_type, amount, currency, frequency, description, is_estimated
                    FROM scholarship_benefits
                    WHERE cycle_id IN ({placeholders});
                    """,
                    cycle_ids,
                ),
                (
                    f"""
                    SELECT cycle_id, name, description, is_required, document_type
                    FROM scholarship_requirements
                    WHERE cycle_id IN ({placeholders});
                    """,
                    cycle_ids,
                ),
                (
                    f"""
                    SELECT cycle_id, canonical_url, title, document_type, fetched_at
                    FROM source_documents
                    WHERE cycle_id IN ({placeholders})
                    ORDER BY fetched_at DESC;
                    """,
                    cycle_ids,
                ),
            ]
        )

        rules_by_cycle: dict[str, list[dict[str, Any]]] = {cid: [] for cid in cycle_ids}
        for rule in rules_res.rows:
            cid = str(rule["cycle_id"])
            rules_by_cycle[cid].append(
                {
                    "rule_type": rule["rule_type"],
                    "operator": rule["operator"],
                    "is_mandatory": bool(rule["is_mandatory"]),
                    "evidence": rule["evidence"],
                    "value": json.loads(rule["value_json"]),
                }
            )

        benefits_by_cycle: dict[str, list[dict[str, Any]]] = {cid: [] for cid in cycle_ids}
        for benefit in benefits_res.rows:
            cid = str(benefit["cycle_id"])
            benefits_by_cycle[cid].append(
                {
                    "benefit_type": benefit["benefit_type"],
                    "amount": benefit["amount"],
                    "currency": benefit["currency"],
                    "frequency": benefit["frequency"],
                    "description": benefit["description"],
                    "is_estimated": bool(benefit["is_estimated"]),
                }
            )

        reqs_by_cycle: dict[str, list[dict[str, Any]]] = {cid: [] for cid in cycle_ids}
        for req in requirements_res.rows:
            cid = str(req["cycle_id"])
            reqs_by_cycle[cid].append(
                {
                    "name": req["name"],
                    "description": req["description"],
                    "is_required": bool(req["is_required"]),
                    "document_type": req["document_type"],
                }
            )

        docs_by_cycle: dict[str, list[dict[str, Any]]] = {cid: [] for cid in cycle_ids}
        for doc in docs_res.rows:
            cid = str(doc["cycle_id"])
            docs_by_cycle[cid].append(
                {
                    "canonical_url": doc["canonical_url"],
                    "title": doc["title"],
                    "document_type": doc["document_type"],
                    "fetched_at": doc["fetched_at"],
                }
            )

        enriched: list[dict[str, Any]] = []
        for row in rows:
            cycle_id = str(row["cycle_id"])
            item = dict(row)
            item["education_levels"] = json.loads(item.pop("education_levels_json", "[]"))
            item["eligible_regions"] = json.loads(item.pop("eligible_regions_json", '["NATIONAL"]'))
            item["eligible_courses"] = json.loads(item.pop("eligible_courses_json", "[]"))
            item["eligibility_rules"] = rules_by_cycle.get(cycle_id, [])
            item["benefits"] = benefits_by_cycle.get(cycle_id, [])
            item["requirements"] = reqs_by_cycle.get(cycle_id, [])
            item["source_documents"] = docs_by_cycle.get(cycle_id, [])
            enriched.append(item)
        return enriched


def _merge_json_lists(existing_json: str, incoming: list[str]) -> list[str]:
    try:
        existing_list = [str(x) for x in json.loads(existing_json)]
    except (json.JSONDecodeError, TypeError, ValueError):
        existing_list = []
    merged = list(existing_list)
    for val in incoming:
        if val not in merged:
            merged.append(val)
    if len(merged) > 1 and "NATIONAL" in merged:
        merged.remove("NATIONAL")
    return merged

