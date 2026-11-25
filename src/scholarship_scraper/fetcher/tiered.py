"""Tiered fetcher that uses fast HTTP/PDF first and escalates to BrowserFetcher when required."""

from __future__ import annotations

from scholarship_scraper.config import ScraperConfig
from scholarship_scraper.fetcher.browser import BrowserFetcher
from scholarship_scraper.fetcher.http import HttpFetcher
from scholarship_scraper.models import DocumentType, FetchedContent, FetchStatus


class TieredFetcher:
    """Coordinates Tier-1 HTTP/PDF fetching and Tier-2 invisible-playwright/Playwright rendering."""

    def __init__(
        self,
        config: ScraperConfig,
        http_fetcher: HttpFetcher | None = None,
        browser_fetcher: BrowserFetcher | None = None,
        force_browser: bool = False,
    ) -> None:
        self._config = config
        self._http = http_fetcher or HttpFetcher(config)
        self._browser = browser_fetcher or BrowserFetcher(config)
        self._force_browser = force_browser

    def fetch(
        self,
        url: str,
        document_type: DocumentType = DocumentType.HTML,
        requires_browser: bool = False,
        etag: str | None = None,
        last_modified: str | None = None,
        wait_selector: str | None = None,
    ) -> FetchedContent:
        if document_type == DocumentType.PDF or url.lower().endswith(".pdf"):
            return self._http.fetch(
                url=url,
                etag=etag,
                last_modified=last_modified,
                expected_type=DocumentType.PDF,
            )

        if self._force_browser or requires_browser:
            return self._browser.fetch(url=url, wait_selector=wait_selector)

        http_result = self._http.fetch(
            url=url,
            etag=etag,
            last_modified=last_modified,
            expected_type=document_type,
        )

        if (
            http_result.status in {FetchStatus.OK, FetchStatus.NOT_MODIFIED}
            and not _looks_like_empty_js_shell(http_result)
        ):
            return http_result

        if http_result.status == FetchStatus.BLOCKED_CHALLENGE:
            return http_result

        if http_result.status_code in {403, 429} or _looks_like_empty_js_shell(http_result):
            return self._browser.fetch(url=url, wait_selector=wait_selector)

        return http_result

    def close(self) -> None:
        self._http.close()
        self._browser.close()


def _looks_like_empty_js_shell(content: FetchedContent) -> bool:
    if content.document_type != DocumentType.HTML:
        return False
    stripped_text = content.text_content.strip()
    return len(stripped_text) < 40 and "<script" in content.raw_html.lower()
