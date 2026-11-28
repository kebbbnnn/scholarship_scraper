"""End-to-end closed-loop tests for Turso HTTP client, SQLite client, deduplication, and change tracking."""

import json
import socket
import threading
from datetime import date
from unittest.mock import MagicMock

import httpx
import pytest

from scholarship_scraper.config import ScraperConfig
from scholarship_scraper.connectors.registry import get_registered_adapters
from scholarship_scraper.connectors.sources.ust import UstConnector
from scholarship_scraper.db.repository import ScholarshipRepository
from scholarship_scraper.db.turso_client import (
    SqliteDatabaseClient,
    TursoHttpDatabaseClient,
)
from scholarship_scraper.fetcher.http import HttpFetcher
from scholarship_scraper.fetcher.tiered import TieredFetcher
from scholarship_scraper.models import (
    CycleStatus,
    ExtractedScholarship,
    FetchStatus,
    ProviderType,
)
from scholarship_scraper.pipeline.crawler import CrawlOutcome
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


def _hrana_ok_payload(value: str = "1") -> dict[str, object]:
    return {
        "results": [
            {
                "type": "ok",
                "response": {
                    "type": "execute",
                    "result": {
                        "cols": [{"name": "ok"}],
                        "rows": [[{"type": "text", "value": value}]],
                        "affected_row_count": 0,
                    },
                },
            },
            {"type": "ok", "response": {"type": "close"}},
        ]
    }


def test_turso_client_retries_on_remote_protocol_disconnect_and_recovers() -> None:
    attempts = 0
    sleeps: list[float] = []

    def flaky_turso(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise httpx.RemoteProtocolError("Server disconnected without sending a response.")
        return httpx.Response(status_code=200, json=_hrana_ok_payload("recovered"))

    mock_http = httpx.Client(transport=httpx.MockTransport(flaky_turso))
    turso_client = TursoHttpDatabaseClient(
        database_url="libsql://scholarship-ph-user.turso.io",
        auth_token="test-turso-jwt",
        http_client=mock_http,
        max_retries=2,
        retry_backoff_seconds=0.1,
        sleep_fn=sleeps.append,
    )
    try:
        res = turso_client.execute("SELECT 'recovered' AS ok;")
        assert res.rows == [{"ok": "recovered"}]
        assert attempts == 2
        assert sleeps == [0.1]
    finally:
        turso_client.close()
        mock_http.close()


def test_turso_client_retries_on_transient_503_and_raises_clear_error_when_exhausted() -> None:
    attempts = 0

    def transient_503(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(status_code=503, text="Service Unavailable")
        return httpx.Response(status_code=200, json=_hrana_ok_payload("after-503"))

    mock_http_503 = httpx.Client(transport=httpx.MockTransport(transient_503))
    client_503 = TursoHttpDatabaseClient(
        database_url="libsql://scholarship-ph-user.turso.io",
        auth_token="test-turso-jwt",
        http_client=mock_http_503,
        max_retries=2,
        retry_backoff_seconds=0.0,
        sleep_fn=lambda _: None,
    )
    try:
        assert client_503.execute("SELECT 1 AS ok;").rows == [{"ok": "after-503"}]
        assert attempts == 2
    finally:
        client_503.close()
        mock_http_503.close()

    def always_disconnect(_request: httpx.Request) -> httpx.Response:
        raise httpx.RemoteProtocolError("Server disconnected without sending a response.")

    mock_http_fail = httpx.Client(transport=httpx.MockTransport(always_disconnect))
    client_fail = TursoHttpDatabaseClient(
        database_url="libsql://scholarship-ph-user.turso.io",
        auth_token="test-turso-jwt",
        http_client=mock_http_fail,
        max_retries=2,
        retry_backoff_seconds=0.0,
        sleep_fn=lambda _: None,
    )
    try:
        with pytest.raises(RuntimeError, match="Turso HTTP request failed after 3 attempts"):
            client_fail.execute("SELECT 1;")
    finally:
        client_fail.close()
        mock_http_fail.close()


def test_turso_client_recovers_from_real_stale_keepalive_tcp_disconnect() -> None:
    """Closed-loop TCP test reproducing httpcore's stale keep-alive Server disconnected error."""
    body_bytes = json.dumps(_hrana_ok_payload("fresh-socket")).encode("utf-8")
    http_response = (
        b"HTTP/1.1 200 OK\r\n"
        b"Content-Type: application/json\r\n"
        b"Connection: keep-alive\r\n"
        + f"Content-Length: {len(body_bytes)}\r\n\r\n".encode("ascii")
        + body_bytes
    )

    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_sock.bind(("127.0.0.1", 0))
    server_sock.listen(4)
    port = server_sock.getsockname()[1]
    connections_accepted = 0
    first_socket_closed = threading.Event()

    def read_http_request(conn: socket.socket) -> None:
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = conn.recv(4096)
            if not chunk:
                return
            buf += chunk
        header_part, _, rest = buf.partition(b"\r\n\r\n")
        content_length = 0
        for line in header_part.decode("latin-1").splitlines()[1:]:
            if line.lower().startswith("content-length:"):
                content_length = int(line.split(":", 1)[1].strip())
        while len(rest) < content_length:
            chunk = conn.recv(4096)
            if not chunk:
                break
            rest += chunk

    def serve() -> None:
        nonlocal connections_accepted
        # Connection 1: serve request #1 with keep-alive, then drop the idle socket
        # so request #2 encounters a real RemoteProtocolError on the stale pooled socket.
        conn1, _ = server_sock.accept()
        connections_accepted += 1
        try:
            read_http_request(conn1)
            conn1.sendall(http_response)
        finally:
            conn1.close()
            first_socket_closed.set()

        # Connection 2: serves the retried request #2 cleanly on a brand-new TCP connection.
        conn2, _ = server_sock.accept()
        connections_accepted += 1
        try:
            read_http_request(conn2)
            conn2.sendall(http_response)
        finally:
            conn2.close()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()

    client = TursoHttpDatabaseClient(
        database_url=f"http://127.0.0.1:{port}",
        auth_token="test-token",
        max_retries=2,
        retry_backoff_seconds=0.0,
        sleep_fn=lambda _: None,
    )
    try:
        first_res = client.execute("SELECT 1 AS ok;")
        assert first_res.rows == [{"ok": "fresh-socket"}]
        assert first_socket_closed.wait(timeout=2.0)

        second_res = client.execute("SELECT 2 AS ok;")
        assert second_res.rows == [{"ok": "fresh-socket"}]
        thread.join(timeout=2.0)
        assert connections_accepted == 2
    finally:
        client.close()
        server_sock.close()


def test_http_fetcher_retries_on_remote_protocol_disconnect() -> None:
    attempts = 0
    sleeps: list[float] = []

    def flaky_site(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise httpx.RemoteProtocolError("Server disconnected without sending a response.")
        return httpx.Response(
            status_code=200,
            headers={"Content-Type": "text/html; charset=utf-8"},
            text="<html><body><h1>UST Office for Student Affairs</h1></body></html>",
        )

    mock_http = httpx.Client(transport=httpx.MockTransport(flaky_site))
    fetcher = HttpFetcher(
        config=ScraperConfig(),
        client=mock_http,
        max_retries=2,
        retry_backoff_seconds=0.1,
        sleep_fn=sleeps.append,
    )
    try:
        res = fetcher.fetch(UstConnector.base_url)
        assert res.status == FetchStatus.OK
        assert res.status_code == 200
        assert "UST Office for Student Affairs" in res.text_content
        assert attempts == 2
        assert sleeps == [0.1]
    finally:
        fetcher.close()
        mock_http.close()


def test_pipeline_runner_preserves_dynamic_outcome_telemetry_when_finish_run_fails() -> None:
    repo = MagicMock(spec=ScholarshipRepository)
    repo.ensure_provider.return_value = "prov-ust"
    repo.ensure_source.return_value = "src-ust"
    repo.start_scraper_run.return_value = "run-ust"
    repo.finish_scraper_run.side_effect = RuntimeError("Turso HTTP request failed after 4 attempts")

    crawler = MagicMock()
    crawler.crawl_adapter.return_value = CrawlOutcome(
        status="completed",
        engine_used="httpx+ghost-gemini",
        documents_discovered=2,
        documents_extracted=1,
        scholarships_upserted=4,
        duplicates_skipped=0,
    )
    fetcher = MagicMock(spec=TieredFetcher)

    runner = PipelineRunner(repository=repo, fetcher=fetcher, dynamic_crawler=crawler)
    summary = runner.run_single(UstConnector())

    assert summary.status == "failed"
    assert summary.engine_used == "httpx+ghost-gemini"
    assert summary.documents_discovered == 2
    assert summary.documents_extracted == 1
    assert summary.scholarships_upserted == 4
    assert summary.error_message == "Turso HTTP request failed after 4 attempts"
