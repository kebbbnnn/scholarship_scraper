"""Tests for GitHub Actions ergonomics, empty-env config fallbacks, CLI summaries, and auth diagnostics."""

from __future__ import annotations

import json
import re
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest

from scholarship_scraper.cli import main
from scholarship_scraper.config import (
    DEFAULT_DATABASE_URL,
    DEFAULT_HTTP_TIMEOUT_SECONDS,
    DEFAULT_RATE_LIMIT_DELAY_SECONDS,
    DEFAULT_TIMEZONE,
    BrowserEngineMode,
    ScraperConfig,
)
from scholarship_scraper.db.turso_client import TursoHttpDatabaseClient
from scholarship_scraper.models import SourceHealth
from scholarship_scraper.pipeline.runner import SourceRunSummary

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_config_from_env_falls_back_on_blank_github_actions_vars(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TURSO_DATABASE_URL", "   ")
    monkeypatch.setenv("TURSO_AUTH_TOKEN", "")
    monkeypatch.setenv("SCRAPER_BROWSER_ENGINE", "")
    monkeypatch.setenv("SCRAPER_HEADLESS", "")
    monkeypatch.setenv("SCRAPER_TIMEZONE", " ")
    monkeypatch.setenv("SCRAPER_HTTP_TIMEOUT_SECONDS", "")
    monkeypatch.setenv("SCRAPER_RATE_LIMIT_DELAY_SECONDS", "")
    monkeypatch.setenv("SCRAPER_BROWSER_SEED", "")
    monkeypatch.setenv("SCRAPER_PROXY_SERVER", "")

    config = ScraperConfig.from_env()

    assert config.turso_database_url == DEFAULT_DATABASE_URL
    assert config.turso_auth_token is None
    assert config.browser_engine_mode == BrowserEngineMode.AUTO
    assert config.headless is True
    assert config.timezone == DEFAULT_TIMEZONE
    assert config.http_timeout_seconds == DEFAULT_HTTP_TIMEOUT_SECONDS
    assert config.rate_limit_delay_seconds == DEFAULT_RATE_LIMIT_DELAY_SECONDS
    assert config.browser_seed is None
    assert config.proxy is None


def test_turso_client_raises_actionable_error_on_unauthorized() -> None:
    def unauthorized_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=401, json={"error": "invalid token"})

    mock_http = httpx.Client(transport=httpx.MockTransport(unauthorized_handler))
    client = TursoHttpDatabaseClient(
        database_url="libsql://scholarship-ph-demo.turso.io",
        auth_token="bad-token",
        http_client=mock_http,
    )
    try:
        with pytest.raises(RuntimeError, match="TURSO_AUTH_TOKEN"):
            client.execute("SELECT 1;")
    finally:
        client.close()
        mock_http.close()


def test_cli_curated_pipeline_writes_markdown_summary_and_export(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_url = f"file:{tmp_path / 'ci.db'}"
    summary_file = tmp_path / "summary.md"
    export_file = tmp_path / "exports" / "scholarships.json"

    assert main(["--db-url", db_url, "init-db"]) == 0
    init_payload = json.loads(capsys.readouterr().out)
    assert init_payload["database_backend"] == "Local SQLite (ci.db)"

    assert (
        main(
            [
                "--db-url",
                db_url,
                "scrape",
                "--seed-curated",
                "--fail-on-error",
                "--summary-file",
                str(summary_file),
            ]
        )
        == 0
    )
    first_scrape = json.loads(capsys.readouterr().out)
    assert len(first_scrape) == 19
    assert all(entry["status"] == "completed" for entry in first_scrape)

    # Re-running with --no-skip-unchanged must re-extract curated fixtures
    assert (
        main(
            [
                "--db-url",
                db_url,
                "scrape",
                "--seed-curated",
                "--sources",
                "ched",
                "--no-skip-unchanged",
            ]
        )
        == 0
    )
    rerun_ched = json.loads(capsys.readouterr().out)
    assert len(rerun_ched) == 1
    assert rerun_ched[0]["documents_extracted"] >= 1

    assert main(["--db-url", db_url, "stats", "--summary-file", str(summary_file)]) == 0
    stats_payload = json.loads(capsys.readouterr().out)
    assert stats_payload["scholarship_cycles"] == 22

    assert main(["--db-url", db_url, "export", "--output", str(export_file)]) == 0
    capsys.readouterr()
    exported_items = json.loads(export_file.read_text(encoding="utf-8"))
    assert len(exported_items) == 22

    summary_text = summary_file.read_text(encoding="utf-8")
    assert "### Scholarship Scrape Summary" in summary_text
    assert "| `ched_stufaps` | `completed` |" in summary_text
    assert "### Database Statistics" in summary_text


def test_cli_rejects_unknown_source_slug(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_url = f"file:{tmp_path / 'invalid.db'}"
    exit_code = main(["--db-url", db_url, "scrape", "--seed-curated", "--sources", "nonexistent"])
    assert exit_code == 2
    err_payload = json.loads(capsys.readouterr().err)
    assert "nonexistent" in err_payload["error"]
    assert "dost-sei" in err_payload["error"]


def test_cli_fail_on_error_returns_nonzero_when_source_fails(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_url = f"file:{tmp_path / 'fail.db'}"
    failed_summary = [
        SourceRunSummary(
            adapter_key="ched_stufaps",
            status="failed",
            engine_used="httpx",
            documents_discovered=0,
            documents_extracted=0,
            scholarships_upserted=0,
            duplicates_skipped=0,
            error_message="Connection timed out",
        )
    ]
    with patch("scholarship_scraper.cli.PipelineRunner.run_all", return_value=failed_summary):
        exit_code = main(["--db-url", db_url, "scrape", "--sources", "ched", "--fail-on-error"])
    assert exit_code == 1
    capsys.readouterr()


def test_cli_health_fail_on_unhealthy_and_summary(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_url = f"file:{tmp_path / 'health.db'}"
    summary_file = tmp_path / "health.md"
    checks = [
        SourceHealth(
            source_key="ched_stufaps",
            is_healthy=False,
            status_code=503,
            landmarks_found=0,
            message="HTTP 503",
        )
    ]
    with patch("scholarship_scraper.cli.PipelineRunner.check_health", return_value=checks):
        exit_code = main(
            [
                "--db-url",
                db_url,
                "health",
                "--sources",
                "ched",
                "--fail-on-unhealthy",
                "--summary-file",
                str(summary_file),
            ]
        )
    assert exit_code == 1
    capsys.readouterr()
    assert "| `ched_stufaps` | `FAIL` | 503 |" in summary_file.read_text(encoding="utf-8")


def test_github_workflows_do_not_interpolate_untrusted_inputs_into_run_scripts() -> None:
    workflows_dir = REPO_ROOT / ".github" / "workflows"
    workflow_files = sorted(workflows_dir.glob("*.yml"))
    assert [f.name for f in workflow_files] == ["ci.yml", "scrape.yml"]

    unsafe_input_pattern = re.compile(r"^\s*[^#\n]*\$\{\{\s*inputs\.", re.MULTILINE)
    for workflow_path in workflow_files:
        text = workflow_path.read_text(encoding="utf-8")
        # Extract run: block lines and verify inputs.* is never directly expanded inside shell scripts
        in_run_block = False
        run_indent = 0
        for line in text.splitlines():
            stripped = line.lstrip()
            indent = len(line) - len(stripped)
            if in_run_block:
                if stripped and indent <= run_indent:
                    in_run_block = False
                else:
                    assert not unsafe_input_pattern.search(line), (
                        f"Direct inputs.* interpolation inside run script in {workflow_path.name}: {line}"
                    )
            if stripped.startswith("run:"):
                run_body = stripped.removeprefix("run:").strip()
                if run_body in {"|", ">", "|-", ">-"}:
                    in_run_block = True
                    run_indent = indent
                else:
                    assert not unsafe_input_pattern.search(run_body), (
                        f"Direct inputs.* interpolation inside run command in {workflow_path.name}: {line}"
                    )
