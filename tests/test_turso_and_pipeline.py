"""End-to-end closed-loop tests for Turso HTTP client, SQLite client, deduplication, and change tracking."""

import json
from datetime import date

import httpx

from scholarship_scraper.config import ScraperConfig
from scholarship_scraper.connectors.registry import get_registered_adapters
from scholarship_scraper.db.repository import ScholarshipRepository
from scholarship_scraper.db.turso_client import (
    SqliteDatabaseClient,
    TursoHttpDatabaseClient,
)
from scholarship_scraper.fetcher.http import HttpFetcher
from scholarship_scraper.fetcher.tiered import TieredFetcher
from scholarship_scraper.models import CycleStatus, ExtractedScholarship, ProviderType
from scholarship_scraper.pipeline.fixtures_catalog import (
    build_fixture_browser_fetcher,
    build_fixture_transport,
)
from scholarship_scraper.pipeline.normalizer import normalize_extracted_scholarship
from scholarship_scraper.pipeline.runner import PipelineRunner


def test_full_pipeline_scrape_deduplication_and_change_detection() -> None:
    db_client = SqliteDatabaseClient(":memory:")
    repo = ScholarshipRepository(db_client)
    repo.initialize_schema()

    config = ScraperConfig()
    http_client = httpx.Client(transport=build_fixture_transport())
    fetcher = TieredFetcher(
        config=config,
        http_fetcher=HttpFetcher(config, client=http_client),
        browser_fetcher=build_fixture_browser_fetcher(),  # type: ignore[arg-type]
    )

    try:
        adapters = get_registered_adapters(include_custom=False)
        runner = PipelineRunner(repository=repo, fetcher=fetcher)

        first_run = runner.run_all(adapters)
        assert all(s.status == "completed" for s in first_run)
        stats_after_first = repo.get_stats()
        assert stats_after_first["providers"] == 19
        assert stats_after_first["sources"] == 19
        assert stats_after_first["scholarship_programs"] == 22
        assert stats_after_first["scholarship_cycles"] == 22

        # Second run with identical content hashes must short-circuit all documents
        second_run = runner.run_all(adapters)
        assert all(s.duplicates_skipped >= 1 and s.scholarships_upserted == 0 for s in second_run)

        # Simulate a deadline extension on DOST-SEI for the same cycle and verify content_changes
        provider_id = repo.ensure_provider(
            name="DOST - Science Education Institute (DOST-SEI)",
            slug="dost-sei",
            provider_type="government",
            website_url="https://sei.dost.gov.ph",
        )
        updated_dost = normalize_extracted_scholarship(
            ExtractedScholarship(
                name="Science and Technology Undergraduate Scholarship Program AY 2026-2027",
                provider_name="DOST - Science Education Institute (DOST-SEI)",
                provider_slug="dost-sei",
                provider_type=ProviderType.GOVERNMENT,
                description="Updated deadline announcement for DOST S&T Undergraduate Scholarship.",
                cycle_name="AY 2026-2027",
                raw_eligibility=["Natural-born Filipino citizen.", "Minimum GWA of at least 90%."],
                raw_benefits=["Tuition subsidy of PHP 40,000 per academic year."],
                application_deadline=date(2027, 5, 15),
                source_url="https://sei.dost.gov.ph/advisory-extension",
                status=CycleStatus.OPEN,
            )
        )
        outcome = repo.upsert_scholarship(provider_id=provider_id, scholarship=updated_dost)
        assert outcome.is_new_program is False
        assert outcome.is_new_cycle is False
        assert outcome.changes_detected >= 1

        stats_after_update = repo.get_stats()
        assert stats_after_update["scholarship_programs"] == 22
        assert stats_after_update["content_changes"] >= 1

        # Verify FTS5 search
        stem_results = repo.list_scholarships(search_query="Computer")
        assert len(stem_results) >= 2
    finally:
        fetcher.close()
        http_client.close()
        db_client.close()


def test_turso_hrana_v2_http_pipeline_client() -> None:
    captured_requests: list[dict] = []

    def mock_turso_server(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v2/pipeline"
        assert request.headers.get("Authorization") == "Bearer test-turso-jwt"
        body = json.loads(request.content.decode("utf-8"))
        captured_requests.append(body)
        return httpx.Response(
            status_code=200,
            json={
                "results": [
                    {
                        "type": "ok",
                        "response": {
                            "type": "execute",
                            "result": {
                                "cols": [{"name": "id"}, {"name": "slug"}, {"name": "is_verified"}],
                                "rows": [
                                    [
                                        {"type": "text", "value": "prov-1"},
                                        {"type": "text", "value": "ched"},
                                        {"type": "integer", "value": "1"},
                                    ]
                                ],
                                "affected_row_count": 0,
                            },
                        },
                    },
                    {"type": "ok", "response": {"type": "close"}},
                ]
            },
        )

    mock_http = httpx.Client(transport=httpx.MockTransport(mock_turso_server))
    turso_client = TursoHttpDatabaseClient(
        database_url="libsql://scholarship-ph-user.turso.io",
        auth_token="test-turso-jwt",
        http_client=mock_http,
    )
    try:
        res = turso_client.execute("SELECT id, slug, is_verified FROM providers WHERE slug = ?;", ("ched",))
        assert len(res.rows) == 1
        assert res.rows[0] == {"id": "prov-1", "slug": "ched", "is_verified": 1}
        assert len(captured_requests) == 1
        sent_stmt = captured_requests[0]["requests"][0]["stmt"]
        assert sent_stmt["args"] == [{"type": "text", "value": "ched"}]
    finally:
        turso_client.close()
        mock_http.close()
