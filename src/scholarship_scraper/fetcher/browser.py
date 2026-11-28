"""Environment-aware browser fetcher supporting oss-invisible/playwright and Playwright Firefox."""

from __future__ import annotations

import hashlib
from typing import Any

from bs4 import BeautifulSoup

from scholarship_scraper.config import BrowserEngineMode, ScraperConfig
from scholarship_scraper.fetcher.facebook import (
    capture_facebook_public_page,
    is_facebook_url,
    render_facebook_posts_document,
)
from scholarship_scraper.models import DocumentType, FetchedContent, FetchStatus

CHALLENGE_MARKERS = (
    "cf-turnstile",
    "challenges.cloudflare.com",
    "verify you are human",
    "just a moment...",
    "g-recaptcha",
    "hcaptcha.com",
    "attention required! | cloudflare",
    "enable javascript and cookies to continue",
)


def detect_active_challenge(html: str, title: str = "") -> bool:
    """Detect active CAPTCHA / Turnstile challenge pages without attempting to solve them."""
    combined = f"{title}\n{html}".lower()
    has_widget = (
        "cf-turnstile" in combined
        or "g-recaptcha" in combined
        or "h-captcha" in combined
    )
    has_prompt = "verify you are human" in combined or "just a moment" in combined
    if has_widget and has_prompt:
        return True
    for marker in (
        "verify you are human",
        "attention required! | cloudflare",
        "challenges.cloudflare.com/turnstile",
    ):
        if marker in combined:
            return True
    return False


def extract_clean_text_from_html(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()
    lines = [line.strip() for line in soup.get_text(separator="\n").splitlines()]
    return "\n".join(line for line in lines if line)


def compute_sha256(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


class BrowserFetcher:
    """Lazily manages an invisible-playwright (or standard Playwright fallback) Firefox browser."""

    def __init__(self, config: ScraperConfig) -> None:
        self._config = config
        self._context_manager: Any = None
        self._playwright_ctx: Any = None
        self._browser: Any = None
        self._active_engine_name: str = "uninitialized"

    @property
    def active_engine_name(self) -> str:
        return self._active_engine_name

    def fetch(self, url: str, wait_selector: str | None = None) -> FetchedContent:
        self._ensure_browser_started()
        page = self._browser.new_page()
        try:
            timeout_ms = int(self._config.http_timeout_seconds * 1000)
            if is_facebook_url(url):
                return self._fetch_facebook_page(page=page, url=url, timeout_ms=timeout_ms)

            response = page.goto(
                url,
                wait_until="domcontentloaded",
                timeout=timeout_ms,
            )
            if wait_selector:
                page.wait_for_selector(wait_selector, timeout=5000)

            status_code = response.status if response is not None else 200
            canonical_url = page.url or url
            raw_html = page.content()
            page_title = page.title()

            if detect_active_challenge(raw_html, page_title):
                return FetchedContent(
                    url=url,
                    canonical_url=canonical_url,
                    status=FetchStatus.BLOCKED_CHALLENGE,
                    status_code=status_code,
                    document_type=DocumentType.HTML,
                    raw_html="",
                    text_content="",
                    content_hash="",
                    engine_used=self._active_engine_name,
                    error_message="Blocked by active CAPTCHA/Turnstile human verification challenge.",
                )

            text_content = extract_clean_text_from_html(raw_html)
            return FetchedContent(
                url=url,
                canonical_url=canonical_url,
                status=FetchStatus.OK,
                status_code=status_code,
                document_type=DocumentType.HTML,
                raw_html=raw_html,
                text_content=text_content,
                content_hash=compute_sha256(text_content or raw_html),
                engine_used=self._active_engine_name,
            )
        except Exception as exc:
            return FetchedContent(
                url=url,
                canonical_url=url,
                status=FetchStatus.ERROR,
                status_code=0,
                document_type=DocumentType.HTML,
                engine_used=self._active_engine_name,
                error_message=f"Browser fetch error: {exc}",
            )
        finally:
            try:
                page.close()
            except Exception:
                pass

    def _fetch_facebook_page(self, *, page: Any, url: str, timeout_ms: int) -> FetchedContent:
        capture = capture_facebook_public_page(
            page=page,
            url=url,
            timeout_ms=timeout_ms,
            timezone_name=self._config.timezone,
        )
        if capture.blocked_reason:
            return FetchedContent(
                url=url,
                canonical_url=capture.canonical_url,
                status=FetchStatus.BLOCKED_CHALLENGE,
                status_code=capture.status_code,
                document_type=DocumentType.HTML,
                raw_html="",
                text_content="",
                content_hash="",
                engine_used=self._active_engine_name,
                error_message=capture.blocked_reason,
            )

        raw_html, text_content = render_facebook_posts_document(
            page_title=capture.page_title,
            page_description=capture.page_description,
            source_url=capture.canonical_url,
            posts=capture.posts,
        )
        return FetchedContent(
            url=url,
            canonical_url=capture.canonical_url,
            status=FetchStatus.OK,
            status_code=capture.status_code,
            document_type=DocumentType.HTML,
            raw_html=raw_html,
            text_content=text_content,
            content_hash=compute_sha256(text_content or raw_html),
            engine_used=self._active_engine_name,
        )

    def _ensure_browser_started(self) -> None:
        if self._browser is not None:
            return

        effective_mode = self._config.resolve_effective_browser_engine()
        if effective_mode == BrowserEngineMode.INVISIBLE:
            try:
                self._start_invisible_playwright()
                return
            except Exception as exc:
                if self._config.browser_engine_mode == BrowserEngineMode.INVISIBLE:
                    raise RuntimeError(
                        f"Failed to start invisible-playwright (run `uv run invisible-playwright fetch` "
                        f"on Linux/Windows x86_64): {exc}"
                    ) from exc

        self._start_standard_playwright()

    def _start_invisible_playwright(self) -> None:
        from invisible_playwright import InvisiblePlaywright

        kwargs: dict[str, Any] = {
            "headless": self._config.headless,
            "timezone": self._config.timezone,
        }
        if self._config.browser_seed is not None:
            kwargs["seed"] = self._config.browser_seed
        if self._config.proxy is not None:
            kwargs["proxy"] = self._config.proxy.to_playwright_dict()

        self._context_manager = InvisiblePlaywright(**kwargs)
        self._browser = self._context_manager.__enter__()
        self._active_engine_name = "invisible-playwright"

    def _start_standard_playwright(self) -> None:
        from playwright.sync_api import sync_playwright

        self._playwright_ctx = sync_playwright().start()
        launch_kwargs: dict[str, Any] = {"headless": self._config.headless}
        if self._config.proxy is not None:
            launch_kwargs["proxy"] = self._config.proxy.to_playwright_dict()
        self._browser = self._playwright_ctx.firefox.launch(**launch_kwargs)
        self._active_engine_name = "playwright-firefox"

    def close(self) -> None:
        if self._context_manager is not None:
            try:
                self._context_manager.__exit__(None, None, None)
            except Exception:
                pass
            self._context_manager = None
            self._browser = None

        if self._playwright_ctx is not None:
            try:
                if self._browser is not None:
                    self._browser.close()
            except Exception:
                pass
            try:
                self._playwright_ctx.stop()
            except Exception:
                pass
            self._playwright_ctx = None
            self._browser = None
