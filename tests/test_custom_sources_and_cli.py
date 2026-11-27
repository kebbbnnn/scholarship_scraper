"""Tests for custom_sources.json management, scrape-url CLI, config defaults, and workflow contracts."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest

from scholarship_scraper.cli import main
from scholarship_scraper.config import (
    DEFAULT_LLM_DELAY_SECONDS,
    DEFAULT_LLM_MAX_CHARS,
    DEFAULT_LLM_MODEL,
    DEFAULT_MAX_CRAWL_DEPTH,
    DEFAULT_MAX_PAGES_PER_SOURCE,
    ExtractorMode,
    ScraperConfig,
)
from scholarship_scraper.connectors.registry import (
    get_builtin_adapters,
    get_registered_adapters,
)
from scholarship_scraper.fetcher.http import HttpFetcher
from scholarship_scraper.fetcher.tiered import TieredFetcher


def test_config_from_env_handles_blank_dynamic_llm_vars(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SCRAPER_EXTRACTOR_MODE", " ")
    monkeypatch.setenv("SCRAPER_LLM_MODEL", "")
    monkeypatch.setenv("GHOST_BASE_URL", "   ")
    monkeypatch.setenv("SCRAPER_LLM_TIMEOUT_SECONDS", "")
    monkeypatch.setenv("SCRAPER_LLM_DELAY_SECONDS", "")
    monkeypatch.setenv("SCRAPER_LLM_MAX_CHARS", "")
    monkeypatch.setenv("SCRAPER_MAX_PAGES_PER_SOURCE", "")
    monkeypatch.setenv("SCRAPER_MAX_CRAWL_DEPTH", "")
    monkeypatch.setenv("SCRAPER_CUSTOM_SOURCES_PATH", "")

    config = ScraperConfig.from_env()

    assert config.extractor_mode == ExtractorMode.DYNAMIC
    assert config.llm_model == DEFAULT_LLM_MODEL
    assert config.ghost_base_url is None
    assert config.llm_delay_seconds == DEFAULT_LLM_DELAY_SECONDS
    assert config.llm_max_chars == DEFAULT_LLM_MAX_CHARS
    assert config.max_pages_per_source == DEFAULT_MAX_PAGES_PER_SOURCE
    assert config.max_crawl_depth == DEFAULT_MAX_CRAWL_DEPTH
    assert config.custom_sources_path == Path("custom_sources.json")


def test_cli_sources_add_list_remove_and_registry_integration(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    custom_file = tmp_path / "custom_sources.json"
    monkeypatch.setenv("SCRAPER_CUSTOM_SOURCES_PATH", str(custom_file))

    assert main(["sources", "list"]) == 0
    assert json.loads(capsys.readouterr().out) == []

    # Rejects unsafe local URL
    assert main(["sources", "add", "http://127.0.0.1/internal"]) == 2
    assert "error" in json.loads(capsys.readouterr().err)

    with patch("scholarship_scraper.cli.validate_public_http_url", side_effect=lambda u: u):
        assert (
            main(
                [
                    "sources",
                    "add",
                    "https://megaworldfoundation.example.ph/scholarships",
                    "--slug",
                    "megaworld",
                    "--provider-name",
                    "Megaworld Foundation",
                    "--provider-type",
                    "foundation",
                    "--max-pages",
                    "5",
                    "--max-depth",
                    "1",
                ]
            )
            == 0
        )
    added = json.loads(capsys.readouterr().out)
    assert added["slug"] == "megaworld"
    assert added["max_pages"] == 5

    # Registered adapters include all built-in sources plus the saved custom source
    expected_builtin = len(get_builtin_adapters())
    all_adapters = get_registered_adapters(custom_sources_path=custom_file)
    assert len(all_adapters) == expected_builtin + 1
    assert any(a.provider_slug == "megaworld" and a.source_key == "custom_megaworld" for a in all_adapters)

    # Curated seed mode ignores custom sources
    builtin_only = get_registered_adapters(custom_sources_path=custom_file, include_custom=False)
    assert len(builtin_only) == expected_builtin

    assert main(["sources", "list"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed) == 1
    assert listed[0]["slug"] == "megaworld"

    assert main(["sources", "remove", "megaworld"]) == 0
    capsys.readouterr()
    assert main(["sources", "remove", "megaworld"]) == 1
    capsys.readouterr()


def test_cli_scrape_url_end_to_end_with_mocked_ghost_and_save(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_url = f"file:{tmp_path / 'dynamic.db'}"
    custom_file = tmp_path / "custom_sources.json"
    summary_file = tmp_path / "summary.md"
    monkeypatch.setenv("SCRAPER_CUSTOM_SOURCES_PATH", str(custom_file))

    page_html = """
    <html><body><main>
      <h1>Metrobank Foundation Scholarship AY 2026-2027</h1>
      <p>Full tuition and PHP 10,000 monthly allowance for Filipino college freshmen.</p>
      <p>Deadline: August 30, 2026.</p>
    </main></body></html>
    """

    def mock_http(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=page_html, headers={"Content-Type": "text/html"})

    def fake_complete(_self, _prompt: str) -> str:
        return json.dumps(
            {
                "provider_name": "Metrobank Foundation",
                "provider_type": "foundation",
                "scholarships": [
                    {
                        "name": "Metrobank Foundation Scholarship",
                        "description": "Full tuition and monthly allowance for college freshmen.",
                        "cycle_name": "AY 2026-2027",
                        "application_deadline": "2026-08-30",
                        "status": "open",
                        "education_levels": ["SHS_GRADUATE"],
                        "raw_eligibility": ["Filipino college freshman"],
                        "raw_benefits": ["PHP 10,000 monthly allowance"],
                        "evidence_quotes": ["Deadline: August 30, 2026."],
                    }
                ],
                "next_links": [],
            }
        )

    mock_client = httpx.Client(transport=httpx.MockTransport(mock_http))

    def fake_tiered_fetcher(config: ScraperConfig, force_browser: bool = False) -> TieredFetcher:
        return TieredFetcher(
            config=config,
            http_fetcher=HttpFetcher(config=config, client=mock_client),
            force_browser=force_browser,
        )

    try:
        with (
            patch("scholarship_scraper.cli.validate_public_http_url", side_effect=lambda u: u),
            patch("scholarship_scraper.pipeline.crawler.validate_public_http_url", side_effect=lambda u, **_k: u),
            patch("scholarship_scraper.cli.TieredFetcher", side_effect=fake_tiered_fetcher),
            patch("scholarship_scraper.llm.client.GhostGeminiClient.complete", fake_complete),
        ):
            exit_code = main(
                [
                    "--db-url",
                    db_url,
                    "scrape-url",
                    "https://metrobankfoundation.example.ph/scholarships",
                    "--max-pages",
                    "2",
                    "--max-depth",
                    "1",
                    "--save",
                    "--summary-file",
                    str(summary_file),
                    "--fail-on-error",
                ]
            )
    finally:
        mock_client.close()

    assert exit_code == 0
    summaries = json.loads(capsys.readouterr().out)
    assert len(summaries) == 1
    assert summaries[0]["status"] == "completed"
    assert summaries[0]["scholarships_upserted"] == 1
    assert "ghost-gemini" in summaries[0]["engine_used"]

    # Saved custom source exists and persisted scholarship is queryable via CLI list
    saved_entries = json.loads(custom_file.read_text(encoding="utf-8"))
    assert len(saved_entries) == 1
    assert saved_entries[0]["url"] == "https://metrobankfoundation.example.ph/scholarships"

    assert main(["--db-url", db_url, "list"]) == 0
    stored = json.loads(capsys.readouterr().out)
    assert len(stored) == 1
    assert stored[0]["program_name"] == "Metrobank Foundation Scholarship"
    assert stored[0]["provider_name"] == "Metrobank Foundation"
    assert stored[0]["application_deadline"] == "2026-08-30"
    assert "scrape-url (dynamic)" in summary_file.read_text(encoding="utf-8")


def test_cli_scrape_url_rejects_private_ip_with_exit_code_2(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_url = f"file:{tmp_path / 'ssrf.db'}"
    exit_code = main(["--db-url", db_url, "scrape-url", "http://127.0.0.1:8080/scholarships"])
    assert exit_code == 2
    assert "error" in json.loads(capsys.readouterr().err)
