"""Offline tests for multi-hop DynamicCrawler, SSRF guard, caching, and circuit-breaker fallback."""

from __future__ import annotations

import json
from collections.abc import Callable

import httpx
import pytest

from scholarship_scraper.config import ScraperConfig
from scholarship_scraper.connectors.dynamic import DynamicSiteAdapter
from scholarship_scraper.db.repository import ScholarshipRepository
from scholarship_scraper.db.turso_client import SqliteDatabaseClient
from scholarship_scraper.fetcher.http import HttpFetcher
from scholarship_scraper.fetcher.tiered import TieredFetcher
from scholarship_scraper.llm.client import LlmRateLimitError
from scholarship_scraper.llm.extractor import PageExtractor
from scholarship_scraper.pipeline.crawler import (
    DynamicCrawler,
    UnsafeUrlError,
    validate_public_http_url,
)
from scholarship_scraper.pipeline.runner import PipelineRunner


class _ScriptedLlmClient:
    def __init__(self, handler: Callable[[str], str]) -> None:
        self._handler = handler
        self.call_count = 0

    @property
    def model(self) -> str:
        return "gemini"

    @property
    def engine_label(self) -> str:
        return "fake-gemini"

    def complete(self, prompt: str) -> str:
        self.call_count += 1
        return self._handler(prompt)

    def close(self) -> None:
        return None


def test_validate_public_http_url_blocks_ssrf_and_non_http_schemes() -> None:
    assert validate_public_http_url("https://ched.gov.ph/stufaps/", resolve_dns=False) == (
        "https://ched.gov.ph/stufaps/"
    )
    for bad_url in (
        "file:///etc/passwd",
        "ftp://example.com/file.pdf",
        "http://localhost:8000/admin",
        "http://127.0.0.1/internal",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/secret",
        "http://192.168.1.1/",
        "https://service.internal/api",
    ):
        with pytest.raises(UnsafeUrlError):
            validate_public_http_url(bad_url, resolve_dns=False)


def test_dynamic_crawler_multi_hop_enriches_provider_and_skips_unchanged_on_rerun() -> None:
    pages = {
        "https://portal.example.ph/scholarships": """
        <html><body><main>
          <h1>Portal Scholarships Hub</h1>
          <p>Select a program below to inspect full guidelines and deadlines.</p>
          <a href="/scholarships/engineering?utm_source=home">Engineering Excellence Scholarship</a>
          <a href="/scholarships/arts">Creative Arts Grant</a>
        </main></body></html>
        """,
        "https://portal.example.ph/scholarships/engineering": """
        <html><body><main>
          <h1>Engineering Excellence Scholarship AY 2026-2027</h1>
          <p>Open to Filipino incoming freshmen with minimum GWA of 92% and household income below PHP 400,000.</p>
          <p>Benefits: PHP 50,000 tuition grant per semester and PHP 7,500 monthly stipend.</p>
          <p>Deadline: October 20, 2026.</p>
          <a href="/scholarships/engineering/requirements">Documentary Requirements</a>
        </main></body></html>
        """,
        "https://portal.example.ph/scholarships/engineering/requirements": """
        <html><body><main>
          <h1>Engineering Excellence Scholarship Requirements</h1>
          <p>Submit PSA Birth Certificate, Form 138 Report Card, and Income Tax Return before October 20, 2026.</p>
        </main></body></html>
        """,
        "https://portal.example.ph/scholarships/arts": """
        <html><body><main>
          <h1>Creative Arts Grant AY 2026-2027</h1>
          <p>For undergraduate arts students nationwide. Stipend PHP 5,000 monthly.</p>
        </main></body></html>
        """,
    }

    def http_handler(request: httpx.Request) -> httpx.Response:
        clean_url = str(request.url).split("?", 1)[0]
        if clean_url in pages:
            return httpx.Response(200, text=pages[clean_url], headers={"Content-Type": "text/html"})
        return httpx.Response(404, text="Not found")

    def llm_handler(prompt: str) -> str:
        if "Portal Scholarships Hub" in prompt:
            return json.dumps(
                {
                    "provider_name": "Portal Scholarship Foundation",
                    "provider_type": "foundation",
                    "scholarships": [],
                    "next_links": [
                        {"link_id": 1, "priority": 1, "reason": "Engineering details"},
                        {"link_id": 2, "priority": 2, "reason": "Arts grant details"},
                    ],
                }
            )
        if "Engineering Excellence Scholarship AY 2026-2027" in prompt:
            return json.dumps(
                {
                    "scholarships": [
                        {
                            "name": "Engineering Excellence Scholarship",
                            "description": "Full engineering tuition and monthly living stipend.",
                            "program_category": "stem",
                            "cycle_name": "AY 2026-2027",
                            "application_deadline": "2026-10-20",
                            "status": "open",
                            "education_levels": ["SHS_GRADUATE"],
                            "eligible_courses": ["Engineering"],
                            "raw_eligibility": [
                                "Filipino citizen",
                                "Minimum GWA of 92%",
                                "Household income below PHP 400,000",
                            ],
                            "raw_benefits": [
                                "PHP 50,000 tuition grant per semester",
                                "PHP 7,500 monthly stipend",
                            ],
                            "evidence_quotes": ["Deadline: October 20, 2026."],
                        }
                    ],
                    "next_links": [{"link_id": 1, "priority": 1, "reason": "Requirements page"}],
                }
            )
        if "Creative Arts Grant AY 2026-2027" in prompt:
            return json.dumps(
                {
                    "scholarships": [
                        {
                            "name": "Creative Arts Grant",
                            "description": "Monthly allowance for undergraduate arts students.",
                            "program_category": "arts",
                            "cycle_name": "AY 2026-2027",
                            "status": "unverified",
                            "education_levels": ["UNDERGRADUATE"],
                            "raw_benefits": ["PHP 5,000 monthly stipend"],
                            "evidence_quotes": ["For undergraduate arts students nationwide."],
                        }
                    ],
                    "next_links": [],
                }
            )
        return json.dumps({"scholarships": [], "next_links": []})

    db_client = SqliteDatabaseClient(":memory:")
    repo = ScholarshipRepository(db_client)
    repo.initialize_schema()
    config = ScraperConfig()
    http_client = httpx.Client(transport=httpx.MockTransport(http_handler))
    fetcher = TieredFetcher(config=config, http_fetcher=HttpFetcher(config, client=http_client))
    llm = _ScriptedLlmClient(llm_handler)
    crawler = DynamicCrawler(
        repository=repo,
        fetcher=fetcher,
        extractor=PageExtractor(llm_client=llm),
        default_max_pages=3,
        default_max_depth=2,
        resolve_dns=False,
    )
    runner = PipelineRunner(repository=repo, fetcher=fetcher, dynamic_crawler=crawler)
    adapter = DynamicSiteAdapter.from_url("https://portal.example.ph/scholarships")

    try:
        # First run respects max_pages=3 (hub + engineering + arts or requirements)
        summary = runner.run_single(adapter)
        assert summary.status == "completed"
        assert summary.engine_used == "httpx+fake-gemini"
        assert summary.documents_extracted == 3
        assert summary.scholarships_upserted >= 1
        assert llm.call_count == 3

        stored = repo.list_scholarships()
        assert any(item["program_name"] == "Engineering Excellence Scholarship" for item in stored)
        # Inferred provider name updated the placeholder hostname name
        assert all(item["provider_name"] == "Portal Scholarship Foundation" for item in stored)

        # Second run with skip_unchanged=True short-circuits on unchanged content hash with ZERO new LLM calls
        calls_before_rerun = llm.call_count
        rerun = runner.run_single(adapter, skip_unchanged=True)
        assert rerun.status == "completed"
        assert rerun.duplicates_skipped >= 1
        assert llm.call_count == calls_before_rerun
    finally:
        fetcher.close()
        http_client.close()
        db_client.close()


def test_dynamic_crawler_rate_limit_trips_circuit_breaker_and_falls_back_deterministically() -> None:
    pages = {
        "https://aid.example.ph/index": """
        <html><body><main>
          <div class="scholarship-card">
            <h2>First Hop Foundation Grant AY 2026-2027</h2>
            <p class="description">Tuition grant for Filipino students.</p>
            <span class="deadline">November 10, 2026</span>
            <ul class="eligibility"><li>Filipino citizen</li><li>Minimum GWA of 88%</li></ul>
            <ul class="benefits"><li>PHP 25,000 tuition allowance per semester</li></ul>
          </div>
          <a href="/second-page">Second Scholarship Page</a>
        </main></body></html>
        """,
        "https://aid.example.ph/second-page": """
        <html><body><main>
          <div class="scholarship-card">
            <h2>Second Hop Deterministic Fallback Grant AY 2026-2027</h2>
            <p class="description">Recovered via deterministic HTML parser after Gemini rate limit.</p>
            <span class="deadline">December 01, 2026</span>
            <ul class="eligibility"><li>Filipino citizen</li><li>Minimum GWA of 85%</li></ul>
            <ul class="benefits"><li>PHP 15,000 stipend per semester</li></ul>
          </div>
        </main></body></html>
        """,
    }

    def http_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        return httpx.Response(200, text=pages[url], headers={"Content-Type": "text/html"})

    def llm_handler(prompt: str) -> str:
        if "First Hop Foundation Grant" in prompt:
            return json.dumps(
                {
                    "scholarships": [
                        {
                            "name": "First Hop Foundation Grant",
                            "description": "Tuition grant for Filipino students.",
                            "cycle_name": "AY 2026-2027",
                            "application_deadline": "2026-11-10",
                            "status": "open",
                            "raw_eligibility": ["Filipino citizen", "Minimum GWA of 88%"],
                            "raw_benefits": ["PHP 25,000 tuition allowance per semester"],
                            "evidence_quotes": ["November 10, 2026"],
                        }
                    ],
                    "next_links": [{"link_id": 1, "priority": 1, "reason": "Second page"}],
                }
            )
        raise LlmRateLimitError("429 Too Many Requests from Gemini")

    db_client = SqliteDatabaseClient(":memory:")
    repo = ScholarshipRepository(db_client)
    repo.initialize_schema()
    config = ScraperConfig()
    http_client = httpx.Client(transport=httpx.MockTransport(http_handler))
    fetcher = TieredFetcher(config=config, http_fetcher=HttpFetcher(config, client=http_client))
    llm = _ScriptedLlmClient(llm_handler)
    crawler = DynamicCrawler(
        repository=repo,
        fetcher=fetcher,
        extractor=PageExtractor(llm_client=llm),
        default_max_pages=4,
        default_max_depth=2,
        resolve_dns=False,
    )
    runner = PipelineRunner(repository=repo, fetcher=fetcher, dynamic_crawler=crawler)
    adapter = DynamicSiteAdapter.from_url(
        "https://aid.example.ph/index",
        provider_name="Aid Example Foundation",
    )

    try:
        summary = runner.run_single(adapter)
        assert summary.status == "completed"
        assert summary.engine_used == "httpx+fake-gemini+fallback"
        assert summary.scholarships_upserted == 2
        assert summary.error_message and "rate limited" in summary.error_message.lower()

        names = {item["program_name"] for item in repo.list_scholarships()}
        assert "First Hop Foundation Grant" in names
        assert "Second Hop Deterministic Fallback Grant AY 2026-2027" in names
    finally:
        fetcher.close()
        http_client.close()
        db_client.close()


def test_dynamic_crawler_halts_cleanly_on_blocked_challenge() -> None:
    def challenge_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            403,
            text="<html><title>Just a moment...</title><body>cf-turnstile verify you are human</body></html>",
            headers={"Content-Type": "text/html"},
        )

    db_client = SqliteDatabaseClient(":memory:")
    repo = ScholarshipRepository(db_client)
    repo.initialize_schema()
    config = ScraperConfig()
    http_client = httpx.Client(transport=httpx.MockTransport(challenge_handler))
    fetcher = TieredFetcher(config=config, http_fetcher=HttpFetcher(config, client=http_client))
    llm = _ScriptedLlmClient(lambda _p: '{"scholarships": [], "next_links": []}')
    crawler = DynamicCrawler(
        repository=repo,
        fetcher=fetcher,
        extractor=PageExtractor(llm_client=llm),
        resolve_dns=False,
    )
    runner = PipelineRunner(repository=repo, fetcher=fetcher, dynamic_crawler=crawler)
    adapter = DynamicSiteAdapter.from_url("https://protected.example.ph/scholarships")

    try:
        summary = runner.run_single(adapter)
        assert summary.status == "blocked_challenge"
        assert llm.call_count == 0
    finally:
        fetcher.close()
        http_client.close()
        db_client.close()
