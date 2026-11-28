"""Contract tests for all 19 built-in scholarship source connectors and challenge detection."""

import httpx

from scholarship_scraper.config import ScraperConfig
from scholarship_scraper.connectors.registry import get_registered_adapters
from scholarship_scraper.fetcher.browser import detect_active_challenge
from scholarship_scraper.fetcher.http import HttpFetcher
from scholarship_scraper.fetcher.tiered import TieredFetcher
from scholarship_scraper.models import FetchStatus, ProviderType
from scholarship_scraper.pipeline.fixtures_catalog import (
    build_fixture_browser_fetcher,
    build_fixture_transport,
)


def test_all_builtin_connectors_discover_extract_and_pass_health_checks() -> None:
    config = ScraperConfig()
    client = httpx.Client(transport=build_fixture_transport())
    http_fetcher = HttpFetcher(config=config, client=client)
    tiered_fetcher = TieredFetcher(
        config=config,
        http_fetcher=http_fetcher,
        browser_fetcher=build_fixture_browser_fetcher(),  # type: ignore[arg-type]
    )

    try:
        adapters = get_registered_adapters(include_custom=False)
        assert len(adapters) == 19
        assert len({a.source_key for a in adapters}) == 19
        assert len({a.provider_slug for a in adapters}) == 19
        assert len({a.base_url for a in adapters}) == 19
        assert {a.provider_type for a in adapters} >= {
            ProviderType.GOVERNMENT,
            ProviderType.UNIVERSITY,
            ProviderType.FOUNDATION,
            ProviderType.INTERNATIONAL,
        }

        for adapter in adapters:
            health = adapter.health_check(tiered_fetcher)
            assert health.is_healthy, f"{adapter.source_key} failed health check: {health.message}"
            assert health.landmarks_found >= 1

            docs = adapter.discover(tiered_fetcher)
            assert len(docs) >= 1

            fetched = tiered_fetcher.fetch(
                docs[0].url,
                requires_browser=docs[0].requires_browser or adapter.requires_browser,
            )
            assert fetched.status == FetchStatus.OK

            extracted = adapter.extract(docs[0], fetched)
            assert len(extracted) >= 1, f"{adapter.source_key} extracted 0 items"
            assert extracted[0].name
            assert extracted[0].provider_slug == adapter.provider_slug
            assert extracted[0].provider_type == adapter.provider_type
    finally:
        tiered_fetcher.close()
        client.close()


def test_detect_active_challenge_halts_without_bypassing() -> None:
    turnstile_html = """
    <html>
      <head><title>Just a moment...</title></head>
      <body>
        <div class="cf-turnstile">Verify you are human</div>
      </body>
    </html>
    """
    assert detect_active_challenge(turnstile_html, "Just a moment...") is True

    config = ScraperConfig()
    client = httpx.Client(
        transport=build_fixture_transport({"https://ched.gov.ph/stufaps/": turnstile_html})
    )
    http_fetcher = HttpFetcher(config=config, client=client)
    tiered = TieredFetcher(config=config, http_fetcher=http_fetcher)
    try:
        result = tiered.fetch("https://ched.gov.ph/stufaps/")
        assert result.status == FetchStatus.BLOCKED_CHALLENGE
    finally:
        tiered.close()
        client.close()
