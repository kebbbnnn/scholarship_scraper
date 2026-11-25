"""Unit tests for BrowserFetcher invisible-playwright integration and OS/arch auto-detection."""

from unittest.mock import MagicMock, patch

from scholarship_scraper.config import BrowserEngineMode, ProxyConfig, ScraperConfig
from scholarship_scraper.fetcher.browser import BrowserFetcher
from scholarship_scraper.models import FetchStatus


def test_browser_engine_auto_resolution() -> None:
    config = ScraperConfig(browser_engine_mode=BrowserEngineMode.AUTO)
    with patch("scholarship_scraper.config.platform.system", return_value="Linux"), patch(
        "scholarship_scraper.config.platform.machine", return_value="x86_64"
    ):
        assert config.resolve_effective_browser_engine() == BrowserEngineMode.INVISIBLE

    with patch("scholarship_scraper.config.platform.system", return_value="Darwin"), patch(
        "scholarship_scraper.config.platform.machine", return_value="arm64"
    ):
        assert config.resolve_effective_browser_engine() == BrowserEngineMode.PLAYWRIGHT


def test_browser_fetcher_invokes_invisible_playwright_with_timezone_seed_and_proxy() -> None:
    config = ScraperConfig(
        browser_engine_mode=BrowserEngineMode.INVISIBLE,
        headless=True,
        timezone="Asia/Manila",
        browser_seed=42,
        proxy=ProxyConfig(server="socks5://127.0.0.1:1080", username="u", password="p"),
    )

    mock_page = MagicMock()
    mock_response = MagicMock()
    mock_response.status = 200
    mock_page.goto.return_value = mock_response
    mock_page.url = "https://ched.gov.ph/stufaps/"
    mock_page.content.return_value = "<html><head><title>CHED StuFAPs</title></head><body><h1>CHED Merit Scholarship</h1></body></html>"
    mock_page.title.return_value = "CHED StuFAPs"

    mock_browser = MagicMock()
    mock_browser.new_page.return_value = mock_page

    mock_cm = MagicMock()
    mock_cm.__enter__.return_value = mock_browser

    with patch("invisible_playwright.InvisiblePlaywright", return_value=mock_cm) as mock_inv_cls:
        fetcher = BrowserFetcher(config=config)
        try:
            result = fetcher.fetch("https://ched.gov.ph/stufaps/")
            assert result.status == FetchStatus.OK
            assert result.engine_used == "invisible-playwright"
            assert "CHED Merit Scholarship" in result.text_content

            mock_inv_cls.assert_called_once_with(
                headless=True,
                timezone="Asia/Manila",
                seed=42,
                proxy={"server": "socks5://127.0.0.1:1080", "username": "u", "password": "p"},
            )
        finally:
            fetcher.close()
            mock_cm.__exit__.assert_called_once()
