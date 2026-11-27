"""Offline unit tests for GhostGeminiClient, HTML condensation, link filtering, and grounding."""

from __future__ import annotations

import json
from datetime import date
from typing import Any

import httpx
import pytest

from scholarship_scraper.llm.client import (
    GhostGeminiClient,
    LlmError,
    LlmRateLimitError,
)
from scholarship_scraper.llm.extractor import (
    PageExtractor,
    build_extraction_prompt,
    canonicalize_crawl_url,
    extract_candidate_links,
    extract_condensed_page_text,
    parse_llm_json_payload,
)
from scholarship_scraper.models import (
    DocumentType,
    FetchedContent,
    FetchStatus,
    ProviderType,
)


class _StubLlmClient:
    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self.prompts: list[str] = []

    @property
    def model(self) -> str:
        return "gemini"

    @property
    def engine_label(self) -> str:
        return "fake-gemini"

    def complete(self, prompt: str) -> str:
        self.prompts.append(prompt)
        if not self._responses:
            raise LlmError("No more stub responses")
        return self._responses.pop(0)

    def close(self) -> None:
        return None


def test_ghost_client_embedded_sends_stateless_single_user_message_with_gemini() -> None:
    captured_calls: list[dict[str, Any]] = []

    class FakeCompletions:
        def create(self, **kwargs: Any) -> dict[str, Any]:
            captured_calls.append(kwargs)
            return {
                "choices": [
                    {"message": {"role": "assistant", "content": '{"scholarships": [], "next_links": []}'}}
                ]
            }

    class FakeChat:
        completions = FakeCompletions()

    class FakeGhost:
        chat = FakeChat()
        closed = False

        def close(self) -> None:
            self.closed = True

    fake_ghost = FakeGhost()
    sleeps: list[float] = []
    client = GhostGeminiClient(
        model="gemini",
        delay_seconds=0.0,
        ghost_factory=lambda: fake_ghost,
        sleep_fn=sleeps.append,
    )
    try:
        reply = client.complete("Extract scholarships from this page")
        assert reply == '{"scholarships": [], "next_links": []}'
        assert len(captured_calls) == 1
        call = captured_calls[0]
        assert call["model"] == "gemini"
        assert call["stream"] is False
        assert call["messages"] == [{"role": "user", "content": "Extract scholarships from this page"}]
        assert "conversation_id" not in call
        assert client.engine_label == "ghost-gemini"
    finally:
        client.close()
    assert fake_ghost.closed is True


def test_ghost_client_maps_rate_limit_immediately_without_retrying() -> None:
    attempts = 0

    class RateLimitError(Exception):
        pass

    class FakeCompletions:
        def create(self, **_kwargs: Any) -> dict[str, Any]:
            nonlocal attempts
            attempts += 1
            raise RateLimitError("Gemini rate limit hit (429)")

    class FakeGhost:
        chat = type("Chat", (), {"completions": FakeCompletions()})()

        def close(self) -> None:
            pass

    client = GhostGeminiClient(
        model="gemini",
        delay_seconds=0.0,
        max_retries=2,
        ghost_factory=FakeGhost,
        sleep_fn=lambda _: None,
    )
    try:
        with pytest.raises(LlmRateLimitError):
            client.complete("hello")
        assert attempts == 1
    finally:
        client.close()


def test_ghost_client_http_proxy_mode_and_429_handling() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "http://ghost.local:8100/v1/chat/completions"
        body = json.loads(request.content.decode("utf-8"))
        assert body["model"] == "gemini"
        if "trigger-429" in body["messages"][0]["content"]:
            return httpx.Response(429, text="Rate limited")
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"scholarships": [], "next_links": []}'}}]},
        )

    mock_http = httpx.Client(transport=httpx.MockTransport(handler))
    client = GhostGeminiClient(
        model="gemini",
        ghost_base_url="http://ghost.local:8100/",
        delay_seconds=0.0,
        http_client=mock_http,
        sleep_fn=lambda _: None,
    )
    try:
        assert client.engine_label == "ghost-http-gemini"
        assert client.complete("extract page") == '{"scholarships": [], "next_links": []}'
        with pytest.raises(LlmRateLimitError):
            client.complete("trigger-429")
    finally:
        client.close()
        mock_http.close()


def test_condenser_strips_boilerplate_and_candidate_links_filter_and_score() -> None:
    html = """
    <html>
      <head><title>Foundation Scholarships</title></head>
      <body>
        <nav><a href="/login">Login</a><a href="https://facebook.com/foundation">FB</a></nav>
        <main>
          <h1>College Scholarship Grants AY 2026-2027</h1>
          <p>Explore our full tuition grants and monthly stipends for deserving Filipino students nationwide.
          Read each detailed program page below for full eligibility requirements, minimum GWA cutoffs,
          income caps, and application deadlines for Academic Year 2026-2027.</p>
          <a href="/scholarships/stem-grant/?utm_source=fb#top">STEM Scholarship Guidelines</a>
          <a href="/files/2026-guidelines.pdf">Download 2026 Guidelines PDF</a>
          <a href="/about-us">About Us</a>
          <a href="/assets/banner.png">Banner</a>
        </main>
        <footer>Copyright 2026</footer>
      </body>
    </html>
    """
    content = FetchedContent(
        url="https://example-foundation.org/scholarships",
        canonical_url="https://example-foundation.org/scholarships",
        status=FetchStatus.OK,
        raw_html=html,
        text_content="fallback",
    )

    condensed = extract_condensed_page_text(content, max_chars=4000)
    assert "College Scholarship Grants AY 2026-2027" in condensed
    assert "Copyright 2026" not in condensed
    assert "Login" not in condensed

    links = extract_candidate_links(
        html=html,
        base_url="https://example-foundation.org/scholarships",
        root_url="https://example-foundation.org/scholarships",
        visited_urls={"https://example-foundation.org/about-us"},
    )
    urls = [link.url for link in links]
    assert "https://example-foundation.org/files/2026-guidelines.pdf" in urls
    assert any("stem-grant" in u for u in urls)
    assert all("facebook.com" not in u and "login" not in u and "banner.png" not in u for u in urls)
    assert all("about-us" not in u for u in urls)
    assert canonicalize_crawl_url("https://example-foundation.org/scholarships/stem-grant/?utm_source=fb#top") == (
        "https://example-foundation.org/scholarships/stem-grant"
    )


def test_page_extractor_repairs_json_enforces_grounding_and_resolves_allowlisted_links() -> None:
    html = """
    <html>
      <body>
        <main>
          <h1>Bayanihan STEM Scholarship AY 2026-2027</h1>
          <p>Open to incoming Filipino freshmen with at least 90% GWA and household income not exceeding PHP 350,000.</p>
          <p>Benefits: PHP 40,000 tuition subsidy per semester and PHP 8,000 monthly stipend.</p>
          <p>Application deadline: September 15, 2026.</p>
          <a href="/programs/stem-details">Read full STEM details</a>
        </main>
      </body>
    </html>
    """
    content = FetchedContent(
        url="https://bayanihan.org.ph/scholarships",
        canonical_url="https://bayanihan.org.ph/scholarships",
        status=FetchStatus.OK,
        document_type=DocumentType.HTML,
        raw_html=html,
        text_content="Bayanihan STEM Scholarship AY 2026-2027. Application deadline: September 15, 2026.",
    )

    # First response is fenced and has trailing comma (json_repair handles it),
    # includes one grounded deadline and one hallucinated application_start date, plus one bogus link_id 999.
    raw_llm_output = """```json
    {
      "provider_name": "Bayanihan Foundation",
      "provider_type": "foundation",
      "scholarships": [
        {
          "name": "Bayanihan STEM Scholarship",
          "description": "STEM undergraduate scholarship with tuition and stipend.",
          "program_category": "stem",
          "cycle_name": "AY 2026-2027",
          "application_start": "2026-01-05",
          "application_deadline": "2026-09-15",
          "status": "open",
          "education_levels": ["SHS_GRADUATE", "UNDERGRADUATE"],
          "raw_eligibility": ["Filipino citizen with at least 90% GWA", "Household income not exceeding PHP 350,000"],
          "raw_benefits": ["PHP 40,000 tuition subsidy per semester", "PHP 8,000 monthly stipend"],
          "raw_requirements": ["Form 138 report card"],
          "evidence_quotes": ["Application deadline: September 15, 2026."],
        }
      ],
      "next_links": [
        {"link_id": 1, "priority": 1, "reason": "Full STEM program page"},
        {"link_id": 999, "priority": 1, "reason": "Invented link ID should be ignored"}
      ],
    }
    ```"""

    stub = _StubLlmClient([raw_llm_output])
    extractor = PageExtractor(llm_client=stub)
    result = extractor.extract(
        content=content,
        root_url="https://bayanihan.org.ph/scholarships",
        provider_name="Bayanihan Org Ph",
        provider_slug="bayanihan-org-ph",
        provider_type=ProviderType.FOUNDATION,
    )

    assert result.inferred_provider_name == "Bayanihan Foundation"
    assert result.inferred_provider_type == ProviderType.FOUNDATION
    assert len(result.scholarships) == 1

    item = result.scholarships[0]
    assert item.name == "Bayanihan STEM Scholarship"
    # Grounded deadline kept; hallucinated start date dropped to None and confidence capped
    assert item.application_deadline == date(2026, 9, 15)
    assert item.application_start is None
    assert item.confidence <= 0.68

    assert len(result.next_links) == 1
    assert result.next_links[0].url == "https://bayanihan.org.ph/programs/stem-details"


def test_page_extractor_retries_once_when_initial_output_is_not_json() -> None:
    content = FetchedContent(
        url="https://example.org/grants",
        canonical_url="https://example.org/grants",
        status=FetchStatus.OK,
        text_content="Sample Merit Grant for Filipino college students.",
    )
    stub = _StubLlmClient(
        [
            "Sure! Here is a summary in plain prose without JSON.",
            json.dumps(
                {
                    "provider_name": "Example Org",
                    "scholarships": [
                        {
                            "name": "Sample Merit Grant",
                            "description": "Merit scholarship for college students.",
                            "raw_eligibility": ["Filipino college student"],
                            "evidence_quotes": ["Sample Merit Grant for Filipino college students."],
                        }
                    ],
                    "next_links": [],
                }
            ),
        ]
    )
    extractor = PageExtractor(llm_client=stub, max_parse_retries=1)
    result = extractor.extract(
        content=content,
        root_url="https://example.org/grants",
        provider_name="Example Org",
        provider_slug="example-org",
        provider_type=ProviderType.FOUNDATION,
    )
    assert len(stub.prompts) == 2
    assert len(result.scholarships) == 1
    assert parse_llm_json_payload('{"scholarships": null, "next_links": null}').scholarships == []


def test_extraction_prompt_avoids_ghost_reserved_tool_call_json_keys() -> None:
    prompt = build_extraction_prompt(
        page_url="https://example.org/scholarships",
        provider_name="Example Org",
        provider_type=ProviderType.FOUNDATION,
        document_type=DocumentType.HTML,
        page_text="Sample Scholarship",
        candidate_links=[],
        allow_next_links=False,
    )
    assert '"title":' in prompt
    assert '"name":' not in prompt
    assert '"tool":' not in prompt
    assert '"function":' not in prompt
