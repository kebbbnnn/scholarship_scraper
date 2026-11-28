"""Fast HTTP and PDF fetcher with ETag/If-Modified-Since support."""

from __future__ import annotations

import io
import logging
import time
from collections.abc import Callable

import httpx
from pypdf import PdfReader

from scholarship_scraper.config import ScraperConfig
from scholarship_scraper.fetcher.browser import (
    compute_sha256,
    detect_active_challenge,
    extract_clean_text_from_html,
)
from scholarship_scraper.models import DocumentType, FetchedContent, FetchStatus

LOGGER = logging.getLogger(__name__)

DEFAULT_HTTP_MAX_RETRIES = 2
DEFAULT_HTTP_RETRY_BACKOFF_SECONDS = 0.5
DEFAULT_HTTP_KEEPALIVE_EXPIRY_SECONDS = 3.0

_RETRYABLE_TRANSPORT_ERRORS = (
    httpx.RemoteProtocolError,
    httpx.ConnectError,
    httpx.ConnectTimeout,
    httpx.PoolTimeout,
    httpx.WriteError,
    httpx.ReadError,
)


def extract_text_from_pdf_bytes(pdf_bytes: bytes) -> str:
    reader = PdfReader(io.BytesIO(pdf_bytes))
    pages_text: list[str] = []
    for page in reader.pages:
        extracted = page.extract_text() or ""
        if extracted.strip():
            pages_text.append(extracted.strip())
    return "\n\n".join(pages_text)


class HttpFetcher:
    """Tier-1 HTTP client for HTML and PDF scholarship announcements."""

    def __init__(
        self,
        config: ScraperConfig,
        client: httpx.Client | None = None,
        max_retries: int = DEFAULT_HTTP_MAX_RETRIES,
        retry_backoff_seconds: float = DEFAULT_HTTP_RETRY_BACKOFF_SECONDS,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._config = config
        self._owns_client = client is None
        default_headers = {
            "User-Agent": config.user_agent,
            "Accept": "text/html,application/xhtml+xml,application/pdf,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-PH,en-US;q=0.9,en;q=0.8",
        }
        self._client = client or httpx.Client(
            headers=default_headers,
            timeout=config.http_timeout_seconds,
            follow_redirects=True,
            limits=httpx.Limits(
                max_connections=20,
                max_keepalive_connections=5,
                keepalive_expiry=DEFAULT_HTTP_KEEPALIVE_EXPIRY_SECONDS,
            ),
        )
        self._max_retries = max(0, int(max_retries))
        self._retry_backoff_seconds = max(0.0, float(retry_backoff_seconds))
        self._sleep = sleep_fn

    def fetch(
        self,
        url: str,
        etag: str | None = None,
        last_modified: str | None = None,
        expected_type: DocumentType = DocumentType.HTML,
    ) -> FetchedContent:
        request_headers: dict[str, str] = {}
        if etag:
            request_headers["If-None-Match"] = etag
        if last_modified:
            request_headers["If-Modified-Since"] = last_modified

        try:
            response = self._get_with_retries(url, headers=request_headers)
        except Exception as exc:
            return FetchedContent(
                url=url,
                canonical_url=url,
                status=FetchStatus.ERROR,
                status_code=0,
                document_type=expected_type,
                engine_used="httpx",
                error_message=f"HTTP request failed: {exc}",
            )

        canonical_url = str(response.url)
        if response.status_code == 304:
            return FetchedContent(
                url=url,
                canonical_url=canonical_url,
                status=FetchStatus.NOT_MODIFIED,
                status_code=304,
                document_type=expected_type,
                etag=response.headers.get("ETag"),
                last_modified=response.headers.get("Last-Modified"),
                engine_used="httpx",
            )

        content_type = response.headers.get("Content-Type", "").lower()
        is_pdf = (
            expected_type == DocumentType.PDF
            or "application/pdf" in content_type
            or canonical_url.lower().endswith(".pdf")
        )

        if is_pdf:
            if response.status_code >= 400:
                return FetchedContent(
                    url=url,
                    canonical_url=canonical_url,
                    status=FetchStatus.ERROR,
                    status_code=response.status_code,
                    document_type=DocumentType.PDF,
                    engine_used="httpx-pdf",
                    error_message=f"HTTP {response.status_code} fetching PDF",
                )
            try:
                pdf_text = extract_text_from_pdf_bytes(response.content)
            except Exception as exc:
                return FetchedContent(
                    url=url,
                    canonical_url=canonical_url,
                    status=FetchStatus.ERROR,
                    status_code=response.status_code,
                    document_type=DocumentType.PDF,
                    engine_used="httpx-pdf",
                    error_message=f"PDF extraction failed: {exc}",
                )
            return FetchedContent(
                url=url,
                canonical_url=canonical_url,
                status=FetchStatus.OK,
                status_code=response.status_code,
                document_type=DocumentType.PDF,
                text_content=pdf_text,
                raw_html="",
                content_hash=compute_sha256(pdf_text),
                etag=response.headers.get("ETag"),
                last_modified=response.headers.get("Last-Modified"),
                engine_used="httpx-pdf",
            )

        raw_html = response.text
        if detect_active_challenge(raw_html):
            return FetchedContent(
                url=url,
                canonical_url=canonical_url,
                status=FetchStatus.BLOCKED_CHALLENGE,
                status_code=response.status_code,
                document_type=DocumentType.HTML,
                engine_used="httpx",
                error_message="HTTP response contained an anti-bot or CAPTCHA challenge page.",
            )

        if response.status_code >= 400:
            return FetchedContent(
                url=url,
                canonical_url=canonical_url,
                status=FetchStatus.ERROR,
                status_code=response.status_code,
                document_type=DocumentType.HTML,
                engine_used="httpx",
                error_message=f"HTTP {response.status_code}",
            )

        text_content = extract_clean_text_from_html(raw_html)
        return FetchedContent(
            url=url,
            canonical_url=canonical_url,
            status=FetchStatus.OK,
            status_code=response.status_code,
            document_type=DocumentType.HTML,
            text_content=text_content,
            raw_html=raw_html,
            content_hash=compute_sha256(text_content or raw_html),
            etag=response.headers.get("ETag"),
            last_modified=response.headers.get("Last-Modified"),
            engine_used="httpx",
        )

    def _get_with_retries(
        self,
        url: str,
        headers: dict[str, str],
    ) -> httpx.Response:
        total_attempts = self._max_retries + 1
        for attempt in range(total_attempts):
            try:
                return self._client.get(url, headers=headers)
            except _RETRYABLE_TRANSPORT_ERRORS as exc:
                if attempt >= self._max_retries:
                    raise
                delay = self._retry_backoff_seconds * (2**attempt)
                LOGGER.warning(
                    "HTTP GET transport error for %s (attempt %d/%d): %s; retrying in %.2fs",
                    url,
                    attempt + 1,
                    total_attempts,
                    exc,
                    delay,
                )
                if delay > 0:
                    self._sleep(delay)

        raise RuntimeError(f"HTTP GET request exhausted retries for {url}.")

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
