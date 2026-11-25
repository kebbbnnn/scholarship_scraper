"""Command-line interface for the ScholarshipPH scraper pipeline."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from scholarship_scraper.config import ScraperConfig
from scholarship_scraper.connectors.base import ScholarshipSourceAdapter
from scholarship_scraper.connectors.registry import get_registered_adapters
from scholarship_scraper.db.repository import ScholarshipRepository
from scholarship_scraper.db.turso_client import (
    create_database_client,
    describe_database_backend,
)
from scholarship_scraper.fetcher.tiered import TieredFetcher
from scholarship_scraper.models import (
    EducationLevel,
    StudentProfile,
    VerificationStatus,
)
from scholarship_scraper.pipeline.eligibility import match_student_profile
from scholarship_scraper.pipeline.runner import PipelineRunner, SourceRunSummary
from scholarship_scraper.reporting import (
    append_markdown_summary,
    format_health_summary_markdown,
    format_scrape_summary_markdown,
    format_stats_summary_markdown,
)


class UnknownSourceError(ValueError):
    """Raised when CLI --sources includes an unrecognized adapter key or provider slug."""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scholarship-scraper",
        description="Philippine scholarship aggregation pipeline powered by invisible-playwright and Turso (libSQL).",
    )
    parser.add_argument(
        "--db-url",
        help="Turso/libSQL or local SQLite database URL (overrides TURSO_DATABASE_URL).",
    )
    parser.add_argument(
        "--auth-token",
        help="Turso database auth token (overrides TURSO_AUTH_TOKEN).",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("init-db", help="Initialize Turso / libSQL schema and seed the 8 Tier-1 sources.")

    scrape_parser = subparsers.add_parser("scrape", help="Run scholarship discovery, extraction, and deduplication.")
    scrape_parser.add_argument(
        "--sources",
        default="",
        help="Comma-separated adapter keys or provider slugs (e.g., ched,dost-sei,up). Empty runs all.",
    )
    scrape_parser.add_argument(
        "--force-browser",
        action="store_true",
        help="Force headless browser rendering (invisible-playwright / Playwright Firefox) for HTML pages.",
    )
    scrape_parser.add_argument(
        "--no-skip-unchanged",
        action="store_true",
        help="Re-extract documents even if their SHA-256 content hash has not changed.",
    )
    scrape_parser.add_argument(
        "--seed-curated",
        action="store_true",
        help="Seed verified offline fixture snapshots for all 8 Philippine sources into Turso/SQLite.",
    )
    scrape_parser.add_argument(
        "--summary-file",
        default="",
        help="Optional Markdown file to append a run summary to (e.g., $GITHUB_STEP_SUMMARY).",
    )
    scrape_parser.add_argument(
        "--fail-on-error",
        action="store_true",
        help="Exit with code 1 if any selected source fails or encounters a challenge block.",
    )

    health_parser = subparsers.add_parser("health", help="Run health and layout landmark checks across sources.")
    health_parser.add_argument("--sources", default="", help="Comma-separated source keys.")
    health_parser.add_argument(
        "--summary-file",
        default="",
        help="Optional Markdown file to append health results to (e.g., $GITHUB_STEP_SUMMARY).",
    )
    health_parser.add_argument(
        "--fail-on-unhealthy",
        action="store_true",
        help="Exit with code 1 if any selected source reports unhealthy.",
    )

    stats_parser = subparsers.add_parser("stats", help="Display database table counts and pipeline telemetry.")
    stats_parser.add_argument(
        "--summary-file",
        default="",
        help="Optional Markdown file to append database stats to (e.g., $GITHUB_STEP_SUMMARY).",
    )

    list_parser = subparsers.add_parser("list", help="List or search scholarships in the database.")
    list_parser.add_argument("--status", help="Filter by cycle status (open, upcoming, closed, unverified).")
    list_parser.add_argument("--search", help="Full-text search query via SQLite FTS5.")

    verify_parser = subparsers.add_parser("verify", help="Update verification status of a scholarship cycle.")
    verify_parser.add_argument("cycle_id", help="Scholarship cycle UUID.")
    verify_parser.add_argument(
        "--status",
        choices=["verified", "pending", "rejected", "unverified"],
        default="verified",
    )
    verify_parser.add_argument("--notes", default="Verified via CLI", help="Verification review notes.")

    export_parser = subparsers.add_parser("export", help="Export all stored scholarships to a JSON file.")
    export_parser.add_argument(
        "--output",
        default="exports/scholarships.json",
        help="Output JSON file path.",
    )

    match_parser = subparsers.add_parser(
        "match",
        help="Evaluate stored scholarships against a sample student profile.",
    )
    match_parser.add_argument(
        "--level",
        choices=[e.value for e in EducationLevel],
        default="SHS_GRADUATE",
        help="Student education level.",
    )
    match_parser.add_argument("--gwa", type=float, default=None, help="Student GWA percentage (0-100).")
    match_parser.add_argument("--region", default=None, help="Student region (e.g., NCR, SOCCSKSARGEN, REGION_V).")
    match_parser.add_argument("--course", default=None, help="Preferred degree course (e.g., Computer Science).")
    match_parser.add_argument("--income", type=float, default=None, help="Annual household income in PHP.")

    serve_parser = subparsers.add_parser(
        "serve",
        help="Start the local web application to browse and match scraped scholarships.",
    )
    serve_parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1).")
    serve_parser.add_argument("--port", type=int, default=8000, help="Bind port (default: 8000).")
    serve_parser.add_argument(
        "--cache-ttl",
        type=float,
        default=60.0,
        help="Snapshot cache TTL in seconds (default: 60).",
    )

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    config = ScraperConfig.from_env()

    db_url = (args.db_url or "").strip() or config.turso_database_url
    auth_token = (args.auth_token or "").strip() or config.turso_auth_token
    database_label = describe_database_backend(db_url)

    if args.command == "serve":
        from scholarship_scraper.web.server import serve_web_app

        serve_web_app(
            database_url=db_url,
            auth_token=auth_token,
            host=args.host,
            port=args.port,
            cache_ttl_seconds=args.cache_ttl,
        )
        return 0

    db_client = create_database_client(database_url=db_url, auth_token=auth_token)
    repo = ScholarshipRepository(db_client)

    try:
        repo.initialize_schema()

        if args.command == "init-db":
            adapters = get_registered_adapters()
            fetcher = TieredFetcher(config=config)
            try:
                runner = PipelineRunner(repository=repo, fetcher=fetcher)
                runner.seed_sources(adapters)
            finally:
                fetcher.close()
            print(
                json.dumps(
                    {
                        "status": "initialized",
                        "database_backend": database_label,
                        "database_url": db_url,
                        "browser_engine": config.resolve_effective_browser_engine().value,
                        "sources_seeded": len(adapters),
                    },
                    indent=2,
                )
            )
            return 0

        if args.command == "scrape":
            adapters = _resolve_adapters(args.sources)
            skip_unchanged = not bool(args.no_skip_unchanged)

            if args.seed_curated:
                summaries = _run_curated_fixture_scrape(
                    repo=repo,
                    adapters=adapters,
                    config=config,
                    skip_unchanged=skip_unchanged,
                )
            else:
                fetcher = TieredFetcher(config=config, force_browser=bool(args.force_browser))
                try:
                    runner = PipelineRunner(repository=repo, fetcher=fetcher)
                    summaries = runner.run_all(
                        adapters=adapters,
                        skip_unchanged=skip_unchanged,
                    )
                finally:
                    fetcher.close()

            print(
                json.dumps(
                    [
                        {
                            "adapter_key": s.adapter_key,
                            "status": s.status,
                            "engine_used": s.engine_used,
                            "documents_discovered": s.documents_discovered,
                            "documents_extracted": s.documents_extracted,
                            "scholarships_upserted": s.scholarships_upserted,
                            "duplicates_skipped": s.duplicates_skipped,
                            "error_message": s.error_message,
                        }
                        for s in summaries
                    ],
                    indent=2,
                )
            )
            summary_file = (args.summary_file or "").strip()
            if summary_file:
                mode = "seed-curated" if args.seed_curated else "live"
                append_markdown_summary(
                    Path(summary_file),
                    format_scrape_summary_markdown(
                        summaries=summaries,
                        database_label=database_label,
                        mode=mode,
                    ),
                )
            if args.fail_on_error and any(s.status != "completed" for s in summaries):
                return 1
            return 0

        if args.command == "health":
            adapters = _resolve_adapters(args.sources)
            fetcher = TieredFetcher(config=config)
            try:
                runner = PipelineRunner(repository=repo, fetcher=fetcher)
                checks = runner.check_health(adapters)
            finally:
                fetcher.close()
            print(json.dumps([c.model_dump() for c in checks], indent=2))
            summary_file = (args.summary_file or "").strip()
            if summary_file:
                append_markdown_summary(
                    Path(summary_file),
                    format_health_summary_markdown(
                        checks=checks,
                        database_label=database_label,
                    ),
                )
            if args.fail_on_unhealthy and any(not c.is_healthy for c in checks):
                return 1
            return 0

        if args.command == "stats":
            stats = repo.get_stats()
            print(json.dumps(stats, indent=2))
            summary_file = (args.summary_file or "").strip()
            if summary_file:
                append_markdown_summary(
                    Path(summary_file),
                    format_stats_summary_markdown(
                        stats=stats,
                        database_label=database_label,
                    ),
                )
            return 0

        if args.command == "list":
            items = repo.list_scholarships(status=args.status, search_query=args.search)
            print(json.dumps(items, indent=2))
            return 0

        if args.command == "verify":
            updated = repo.verify_cycle(
                cycle_id=args.cycle_id,
                status=VerificationStatus(args.status),
                notes=args.notes,
            )
            if not updated:
                print(json.dumps({"error": f"Cycle {args.cycle_id} not found"}), file=sys.stderr)
                return 1
            print(json.dumps({"cycle_id": args.cycle_id, "verification_status": args.status}, indent=2))
            return 0

        if args.command == "export":
            items = repo.list_scholarships()
            out_path = Path(args.output)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(items, indent=2), encoding="utf-8")
            print(json.dumps({"exported_count": len(items), "output_path": str(out_path)}, indent=2))
            return 0

        if args.command == "match":
            scholarships = repo.list_scholarships()
            profile = StudentProfile(
                citizenship="FILIPINO",
                education_level=EducationLevel(args.level) if args.level else None,
                gwa=args.gwa,
                region=args.region,
                preferred_course=args.course,
                annual_household_income=args.income,
            )
            matches = match_student_profile(scholarships, profile)
            print(json.dumps([m.model_dump() for m in matches], indent=2))
            return 0

        return 0
    except UnknownSourceError as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2
    finally:
        db_client.close()


def _resolve_adapters(raw_sources: str) -> list[ScholarshipSourceAdapter]:
    selected_keys = [k.strip() for k in raw_sources.split(",") if k.strip()] if raw_sources else []
    if not selected_keys:
        return get_registered_adapters()

    all_adapters = get_registered_adapters()
    known_tokens = {
        token
        for adapter in all_adapters
        for token in (adapter.source_key.lower(), adapter.provider_slug.lower())
    }
    unknown = [key for key in selected_keys if key.lower() not in known_tokens]
    if unknown:
        valid_slugs = ", ".join(adapter.provider_slug for adapter in all_adapters)
        raise UnknownSourceError(
            f"Unknown source(s): {', '.join(unknown)}. Valid provider slugs: {valid_slugs}."
        )
    return get_registered_adapters(selected_keys)


def _run_curated_fixture_scrape(
    repo: ScholarshipRepository,
    adapters: list[ScholarshipSourceAdapter],
    config: ScraperConfig,
    skip_unchanged: bool = True,
) -> list[SourceRunSummary]:
    """Run the full extraction, normalization, and deduplication pipeline against local curated snapshots."""
    import httpx

    from scholarship_scraper.fetcher.http import HttpFetcher
    from scholarship_scraper.fetcher.tiered import TieredFetcher
    from scholarship_scraper.pipeline.fixtures_catalog import build_fixture_transport

    mock_client = httpx.Client(transport=build_fixture_transport())
    http_fetcher = HttpFetcher(config=config, client=mock_client)
    tiered_fetcher = TieredFetcher(config=config, http_fetcher=http_fetcher)
    try:
        runner = PipelineRunner(repository=repo, fetcher=tiered_fetcher)
        return runner.run_all(adapters=adapters, skip_unchanged=skip_unchanged)
    finally:
        tiered_fetcher.close()
        mock_client.close()


if __name__ == "__main__":
    raise SystemExit(main())
