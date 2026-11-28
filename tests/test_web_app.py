"""Closed-loop unit and HTTP integration tests for the ScholarshipPH web app."""

from __future__ import annotations

import threading
from urllib.parse import quote

import httpx

from scholarship_scraper.config import ScraperConfig
from scholarship_scraper.connectors.registry import get_registered_adapters
from scholarship_scraper.db.repository import ScholarshipRepository
from scholarship_scraper.db.turso_client import SqliteDatabaseClient
from scholarship_scraper.fetcher.http import HttpFetcher
from scholarship_scraper.fetcher.tiered import TieredFetcher
from scholarship_scraper.pipeline.fixtures_catalog import (
    build_fixture_browser_fetcher,
    build_fixture_transport,
)
from scholarship_scraper.pipeline.runner import PipelineRunner
from scholarship_scraper.web.server import create_web_server
from scholarship_scraper.web.service import (
    ScholarshipWebService,
    describe_database_backend,
)


def _create_seeded_repository() -> tuple[SqliteDatabaseClient, ScholarshipRepository]:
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
        runner = PipelineRunner(repository=repo, fetcher=fetcher)
        runner.run_all(get_registered_adapters(include_custom=False))
    finally:
        fetcher.close()
        http_client.close()
    return db_client, repo


def _start_test_server(repo: ScholarshipRepository):
    service = ScholarshipWebService(
        database_url=":memory:",
        cache_ttl_seconds=60.0,
        repository=repo,
    )
    server = create_web_server(service=service, host="127.0.0.1", port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address[:2]
    return server, thread, f"http://{host}:{port}"


def test_describe_database_backend_hides_credentials() -> None:
    assert describe_database_backend("libsql://secret-org.turso.io") == "Turso Cloud (libSQL)"
    assert describe_database_backend("file:scholarships.db") == "Local SQLite (scholarships.db)"
    assert describe_database_backend(":memory:") == "In-Memory SQLite"


def test_web_app_static_assets_and_security_headers() -> None:
    db_client, repo = _create_seeded_repository()
    server, thread, base_url = _start_test_server(repo)
    try:
        with httpx.Client(base_url=base_url, timeout=10.0) as client:
            index_res = client.get("/")
            assert index_res.status_code == 200
            assert "text/html" in index_res.headers["content-type"]
            assert index_res.headers["x-content-type-options"] == "nosniff"
            assert "SCHOLARSHIP PH" in index_res.text
            assert 'data-provider-type="international"' in index_res.text

            tokens_res = client.get("/tokens.css")
            assert tokens_res.status_code == 200
            assert "--color-paper:" in tokens_res.text

            styles_res = client.get("/styles.css")
            assert styles_res.status_code == 200
            assert "Hallmark" in styles_res.text

            app_res = client.get("/app.js")
            assert app_res.status_code == 200
            assert "Temporal" in app_res.text
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)
        db_client.close()


def test_web_api_scholarships_filtering_and_detail() -> None:
    db_client, repo = _create_seeded_repository()
    server, thread, base_url = _start_test_server(repo)
    try:
        with httpx.Client(base_url=base_url, timeout=10.0) as client:
            all_res = client.get("/api/scholarships")
            assert all_res.status_code == 200
            payload = all_res.json()
            assert payload["total"] == 22
            assert payload["filtered_count"] == 22
            assert len(payload["items"]) == 22

            # Hyphenated queries like DOST-SEI must never break search
            dost_res = client.get(f"/api/scholarships?q={quote('DOST-SEI')}")
            assert dost_res.status_code == 200
            dost_items = dost_res.json()["items"]
            assert len(dost_items) == 1
            assert "DOST" in dost_items[0]["program_name"]

            # Provider type filters (university, foundation, international)
            uni_res = client.get("/api/scholarships?provider_type=university")
            assert uni_res.status_code == 200
            uni_items = uni_res.json()["items"]
            assert len(uni_items) == 7
            assert all(item["provider_type"] == "university" for item in uni_items)

            intl_res = client.get("/api/scholarships?provider_type=international")
            assert intl_res.status_code == 200
            intl_items = intl_res.json()["items"]
            assert len(intl_items) == 3
            assert all(item["provider_type"] == "international" for item in intl_items)

            fnd_res = client.get("/api/scholarships?provider_type=foundation")
            assert fnd_res.status_code == 200
            fnd_items = fnd_res.json()["items"]
            assert len(fnd_items) == 4
            assert all(item["provider_type"] == "foundation" for item in fnd_items)

            # Detail endpoint
            cycle_id = dost_items[0]["cycle_id"]
            detail_res = client.get(f"/api/scholarships/{cycle_id}")
            assert detail_res.status_code == 200
            detail_item = detail_res.json()["item"]
            assert detail_item["cycle_id"] == cycle_id
            assert len(detail_item["benefits"]) >= 3
            assert len(detail_item["source_documents"]) >= 1

            # Unknown cycle returns 404
            missing_res = client.get("/api/scholarships/does-not-exist")
            assert missing_res.status_code == 404
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)
        db_client.close()


def test_web_api_stats_sources_and_eligibility_match() -> None:
    db_client, repo = _create_seeded_repository()
    server, thread, base_url = _start_test_server(repo)
    try:
        with httpx.Client(base_url=base_url, timeout=10.0) as client:
            stats_res = client.get("/api/stats")
            assert stats_res.status_code == 200
            stats_data = stats_res.json()
            assert stats_data["stats"]["providers"] == 19
            assert stats_data["summary"]["total_cycles"] == 22
            assert stats_data["summary"]["open_cycles"] == 22
            assert stats_data["summary"]["next_deadline"] is not None

            sources_res = client.get("/api/sources")
            assert sources_res.status_code == 200
            sources_data = sources_res.json()
            assert sources_data["total"] == 19
            assert all(src["latest_run"]["status"] == "completed" for src in sources_data["sources"])

            # Valid eligibility match request
            match_res = client.post(
                "/api/match",
                json={
                    "citizenship": "FILIPINO",
                    "education_level": "SHS_GRADUATE",
                    "gwa": 94.0,
                    "annual_household_income": 220000,
                    "region": "SOCCSKSARGEN",
                    "preferred_course": "Computer Science",
                },
            )
            assert match_res.status_code == 200
            match_data = match_res.json()
            assert match_data["counts"]["eligible"] >= 6
            assert len(match_data["matches"]) == 22

            # Out-of-range GWA returns clean 400 validation error
            bad_gwa_res = client.post("/api/match", json={"gwa": 150})
            assert bad_gwa_res.status_code == 400
            assert "GWA" in bad_gwa_res.json()["error"]

            # Malformed JSON returns 400
            bad_json_res = client.post(
                "/api/match",
                content=b"{not-json",
                headers={"Content-Type": "application/json"},
            )
            assert bad_json_res.status_code == 400
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)
        db_client.close()
