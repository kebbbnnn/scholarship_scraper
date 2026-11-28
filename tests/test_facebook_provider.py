"""Unit tests for Facebook public-page fetching, invisible-playwright routing, and GensanEdukarConnector."""

from __future__ import annotations

import json
from datetime import date
from unittest.mock import MagicMock, patch

from scholarship_scraper.config import BrowserEngineMode, ScraperConfig
from scholarship_scraper.connectors.sources.gensan_edukar import GensanEdukarConnector
from scholarship_scraper.fetcher.browser import BrowserFetcher
from scholarship_scraper.fetcher.facebook import (
    FacebookPost,
    clean_facebook_permalink,
    detect_facebook_login_wall,
    extract_facebook_stories_from_payload,
    is_facebook_url,
    normalize_facebook_text,
    render_facebook_posts_document,
)
from scholarship_scraper.fetcher.tiered import TieredFetcher
from scholarship_scraper.models import (
    DiscoveredDocument,
    DocumentType,
    EducationLevel,
    FetchedContent,
    FetchStatus,
    RuleType,
)
from scholarship_scraper.pipeline.normalizer import normalize_extracted_scholarship

FB_PAGE_URL = "https://www.facebook.com/people/CMO-AklatEdukar-Gensan/61557039060431/"

SAMPLE_WALKIN_POST = """𝐄𝐃𝐔𝐊𝐀𝐑 𝐒𝐂𝐇𝐎𝐋𝐀𝐑𝐒𝐇𝐈𝐏 𝐏𝐑𝐎𝐆𝐑𝐀𝐌 𝐀𝐂𝐀𝐃𝐄𝐌𝐈𝐂 𝐘𝐄𝐀𝐑 𝟐𝟎𝟐𝟔-𝟐𝟎𝟐𝟕
𝐖𝐀𝐋𝐊-𝐈𝐍 𝐀𝐏𝐏𝐋𝐈𝐂𝐀𝐓𝐈𝐎𝐍 𝐍𝐎𝐓𝐈𝐂𝐄
Walk-in applications will be accepted on April 21–22, 2026, from 8:30 AM to 5:00 PM.
Interested applicants must submit their application form directly to the City Mayor’s Office – AKLAT.
𝐄𝐃𝐔𝐊𝐀𝐑 𝐁𝐄𝐍𝐄𝐅𝐈𝐓𝐒:
📍Tuition Fee: Up to ₱20,000.00 per semester
📍Monthly Stipend/Allowance: ₱2,000.00
𝐖𝐇𝐎 𝐈𝐒 𝐄𝐋𝐈𝐆𝐈𝐁𝐋𝐄:
📍Must be a Filipino citizen.
📍Must be a resident of General Santos City for at least three (3) years prior to the start of the school year.
📍Must have an academic weighted average of at least eighty percent (80%) with no failing grade in any subject during the last two semesters.
𝐈𝐌𝐏𝐎𝐑𝐓𝐀𝐍𝐓 𝐑𝐄𝐌𝐈𝐍𝐃𝐄𝐑𝐒:
📍This opportunity is exclusively for incoming first-year, incoming second-year, incoming third year, and incoming fourth-year college students.
📍Only residents of General Santos City are eligible."""

SAMPLE_ONLINE_POST = """𝗔𝗡𝗡𝗢𝗨𝗡𝗖𝗘𝗠𝗘𝗡𝗧: 𝗘𝗗𝗨𝗞𝗔𝗥 𝗦𝗖𝗛𝗢𝗟𝗔𝗥𝗦𝗛𝗜𝗣 𝗣𝗥𝗢𝗚𝐑𝐀𝐌 𝗢𝗡𝗟𝗜𝗡𝗘 𝗥𝗘𝗚𝗜𝗦𝗧𝗥𝗔𝗧𝗜𝗢𝗡 𝗙𝗢𝗥 𝗦𝗖𝗛𝗢𝗢𝗟 𝗬𝗘𝗔𝗥 𝟮𝟬𝟮𝟔-𝟐𝟎𝟐𝟕 𝗜𝗦 𝗡𝗢𝗪 𝗢𝗣𝗘𝗡!
Online registration link: https://forms.gle/SRDUp856puvnJUgGA
𝐄𝐃𝐔𝐊𝐀𝐑 𝐁𝐄𝐍𝐄𝐅𝐈𝐓𝐒:
📍Tuition Fee: Up to ₱20,000.00 per semester
📍Monthly Stipend/Allowance: ₱2,000.00"""

SAMPLE_CONGRATS_POST = """CONGRATULATIONS!
JUAN DELA CRUZ, LPT
For passing the 2026 Licensure Examination for Teachers.
Buong puso kang ipinagmamalaki ng Office of the City Mayor - AKLAT."""


def test_is_facebook_url_and_nfkc_normalization() -> None:
    assert is_facebook_url(FB_PAGE_URL) is True
    assert is_facebook_url("https://ched.gov.ph/stufaps/") is False
    normalized = normalize_facebook_text("𝐄𝐃𝐔𝐊𝐀𝐑 𝐒𝐂𝐇𝐎𝐋𝐀𝐑𝐒𝐇𝐈𝐏 𝟐𝟎𝟐𝟔-𝟐𝟎𝟐𝟕")
    assert normalized == "EDUKAR SCHOLARSHIP 2026-2027"


def test_clean_facebook_permalink_strips_tracking_params() -> None:
    raw = (
        "https://www.facebook.com/permalink.php"
        "?story_fbid=pfbid123&id=61557039060431&__cft__[0]=abc&__tn__=%2CO&fbclid=xyz"
    )
    assert clean_facebook_permalink(raw) == (
        "https://www.facebook.com/permalink.php?story_fbid=pfbid123&id=61557039060431"
    )


def test_extract_facebook_stories_dedups_attached_story_and_excludes_comments() -> None:
    payload = {
        "data": {
            "node": {
                "comet_sections": {
                    "content": {
                        "story": {
                            "message": {"text": SAMPLE_WALKIN_POST},
                            "attached_story": {"message": {"text": SAMPLE_WALKIN_POST}},
                            "wwwURL": "https://www.facebook.com/permalink.php?story_fbid=pfbid1&id=61557039060431&__cft__[0]=zzz",
                        }
                    },
                    "context_layout": {"creation_time": 1776315358},
                },
                "feedback": {
                    "comments": [
                        {
                            "author": {"name": "Private Commenter"},
                            "body": {"text": "Hello when is the EduKAR scholarship result?"},
                        }
                    ]
                },
            }
        }
    }

    posts = extract_facebook_stories_from_payload(payload, timezone_name="Asia/Manila")
    assert len(posts) == 1
    assert "EDUKAR SCHOLARSHIP PROGRAM ACADEMIC YEAR 2026-2027" in posts[0].text
    assert posts[0].text.count("WALK-IN APPLICATION NOTICE") == 1
    assert "Private Commenter" not in posts[0].text
    assert posts[0].published_at == date(2026, 4, 16)
    assert posts[0].permalink_url == (
        "https://www.facebook.com/permalink.php?story_fbid=pfbid1&id=61557039060431"
    )


def test_render_facebook_posts_filters_non_scholarship_congrats_and_emits_no_fb_crawl_links() -> None:
    posts = [
        FacebookPost(text=normalize_facebook_text(SAMPLE_CONGRATS_POST), published_at=date(2026, 11, 26)),
        FacebookPost(
            text=normalize_facebook_text(SAMPLE_WALKIN_POST),
            published_at=date(2026, 4, 16),
            permalink_url="https://www.facebook.com/permalink.php?story_fbid=pfbid1&id=61557039060431",
        ),
    ]
    raw_html, text_content = render_facebook_posts_document(
        page_title="CMO-Aklat/Edukar Gensan | General Santos City",
        page_description="Official EduKAR page",
        source_url=FB_PAGE_URL,
        posts=posts,
    )
    assert "JUAN DELA CRUZ" not in raw_html
    assert "JUAN DELA CRUZ" not in text_content
    assert "EDUKAR SCHOLARSHIP PROGRAM ACADEMIC YEAR 2026-2027" in text_content
    assert "<a " not in raw_html


def test_detect_facebook_login_wall_flags_checkpoints_and_undismissible_walls() -> None:
    assert (
        detect_facebook_login_wall(
            canonical_url="https://www.facebook.com/checkpoint/12345/",
            raw_html="<html></html>",
            page_title="Facebook",
            captured_posts=0,
        )
        is not None
    )
    assert (
        detect_facebook_login_wall(
            canonical_url=FB_PAGE_URL,
            raw_html="<html><body>Log in</body></html>",
            page_title="Facebook",
            captured_posts=0,
            has_undismissible_dialog=True,
        )
        is not None
    )
    # Non-dismissible login wall after only non-scholarship posts reports a clear block reason
    assert (
        detect_facebook_login_wall(
            canonical_url=FB_PAGE_URL,
            raw_html="<html><body>Feed</body></html>",
            page_title="CMO-Aklat/Edukar Gensan",
            captured_posts=8,
            relevant_posts=0,
            has_undismissible_dialog=True,
        )
        is not None
    )
    # Public scholarship posts captured before any later scroll dialog remain valid
    assert (
        detect_facebook_login_wall(
            canonical_url=FB_PAGE_URL,
            raw_html="<html><body>Feed</body></html>",
            page_title="CMO-Aklat/Edukar Gensan",
            captured_posts=5,
            relevant_posts=2,
            has_undismissible_dialog=True,
        )
        is None
    )


def test_gensan_edukar_connector_routes_directly_to_browser_fetcher() -> None:
    connector = GensanEdukarConnector()
    assert connector.requires_browser is True
    assert connector.max_pages == 1
    assert connector.max_depth == 0

    mock_http = MagicMock()
    mock_browser = MagicMock()
    mock_browser.fetch.return_value = FetchedContent(
        url=FB_PAGE_URL,
        canonical_url=FB_PAGE_URL,
        status=FetchStatus.OK,
        raw_html="<main><article class='facebook-post'>CMO-Aklat EduKAR GenSan</article></main>",
        text_content="CMO-Aklat EduKAR GenSan",
        content_hash="hash123",
        engine_used="invisible-playwright",
    )

    tiered = TieredFetcher(
        config=ScraperConfig(),
        http_fetcher=mock_http,
        browser_fetcher=mock_browser,
    )
    discovered = connector.discover(tiered)
    assert len(discovered) == 1
    assert discovered[0].requires_browser is True
    mock_browser.fetch.assert_not_called()
    mock_http.fetch.assert_not_called()

    result = tiered.fetch(connector.base_url, requires_browser=connector.requires_browser)
    assert result.status == FetchStatus.OK
    assert result.engine_used == "invisible-playwright"
    mock_browser.fetch.assert_called_once_with(url=FB_PAGE_URL, wait_selector=None)
    mock_http.fetch.assert_not_called()


def test_browser_fetcher_uses_invisible_playwright_for_facebook_pages() -> None:
    config = ScraperConfig(
        browser_engine_mode=BrowserEngineMode.INVISIBLE,
        headless=True,
        timezone="Asia/Manila",
        browser_seed=7,
    )

    ssr_story_json = json.dumps(
        {
            "comet_sections": {
                "content": {
                    "story": {
                        "message": {"text": SAMPLE_WALKIN_POST},
                        "wwwURL": "https://www.facebook.com/permalink.php?story_fbid=pfbid9&id=61557039060431",
                    }
                },
                "context_layout": {"creation_time": 1776315358},
            }
        }
    )

    mock_page = MagicMock()
    mock_response = MagicMock()
    mock_response.status = 200
    mock_page.goto.return_value = mock_response
    mock_page.url = FB_PAGE_URL
    mock_page.title.return_value = "CMO-Aklat/Edukar Gensan | General Santos City | Facebook"
    mock_page.content.return_value = (
        '<html><head><meta property="og:title" content="CMO-Aklat/Edukar Gensan">'
        '<meta property="og:description" content="General Santos City scholarship page"></head><body></body></html>'
    )
    mock_page.evaluate.return_value = 900

    script_locator = MagicMock()
    script_locator.all_text_contents.return_value = [ssr_story_json]
    dialog_locator = MagicMock()
    dialog_locator.count.return_value = 0

    def fake_locator(selector: str) -> MagicMock:
        if "script" in selector:
            return script_locator
        return dialog_locator

    mock_page.locator.side_effect = fake_locator

    mock_browser = MagicMock()
    mock_browser.new_page.return_value = mock_page
    mock_cm = MagicMock()
    mock_cm.__enter__.return_value = mock_browser

    with patch("invisible_playwright.InvisiblePlaywright", return_value=mock_cm):
        fetcher = BrowserFetcher(config=config)
        try:
            fetched = fetcher.fetch(FB_PAGE_URL)
            assert fetched.status == FetchStatus.OK
            assert fetched.engine_used == "invisible-playwright"
            assert "EDUKAR SCHOLARSHIP PROGRAM ACADEMIC YEAR 2026-2027" in fetched.text_content
            assert 'class="facebook-post"' in fetched.raw_html
        finally:
            fetcher.close()


def test_gensan_edukar_connector_extracts_and_normalizes_facebook_posts() -> None:
    posts = [
        FacebookPost(
            text=normalize_facebook_text(SAMPLE_WALKIN_POST),
            published_at=date(2026, 4, 16),
            permalink_url="https://www.facebook.com/permalink.php?story_fbid=pfbid1&id=61557039060431",
        ),
        FacebookPost(
            text=normalize_facebook_text(SAMPLE_ONLINE_POST),
            published_at=date(2026, 4, 15),
            permalink_url="https://www.facebook.com/permalink.php?story_fbid=pfbid2&id=61557039060431",
        ),
    ]
    raw_html, text_content = render_facebook_posts_document(
        page_title="CMO-Aklat/Edukar Gensan",
        page_description="General Santos City scholarship page",
        source_url=FB_PAGE_URL,
        posts=posts,
    )
    connector = GensanEdukarConnector()
    doc = DiscoveredDocument(
        url=FB_PAGE_URL,
        title=connector.source_name,
        document_type=DocumentType.HTML,
        requires_browser=True,
    )
    content = FetchedContent(
        url=FB_PAGE_URL,
        canonical_url=FB_PAGE_URL,
        status=FetchStatus.OK,
        document_type=DocumentType.HTML,
        raw_html=raw_html,
        text_content=text_content,
        content_hash="abc",
        engine_used="invisible-playwright",
    )

    extracted = connector.extract(doc, content)
    assert len(extracted) == 1

    normalized = normalize_extracted_scholarship(extracted[0], reference_date=date(2026, 4, 18))
    assert normalized.cycle_name == "AY 2026-2027"
    assert normalized.application_start == date(2026, 4, 21)
    assert normalized.application_deadline == date(2026, 4, 22)
    assert normalized.application_url == "https://forms.gle/SRDUp856puvnJUgGA"
    assert normalized.eligible_regions == ["SOCCSKSARGEN"]
    assert EducationLevel.SHS_GRADUATE in normalized.education_levels
    assert EducationLevel.UNDERGRADUATE in normalized.education_levels

    rule_map = {rule.rule_type: rule for rule in normalized.structured_rules}
    assert rule_map[RuleType.CITIZENSHIP].value == "FILIPINO"
    assert rule_map[RuleType.MINIMUM_GWA].value == {"value": 80.0, "scale": 100.0}
    assert rule_map[RuleType.ELIGIBLE_REGIONS].value == ["SOCCSKSARGEN"]

    amounts = {benefit.benefit_type: benefit.amount for benefit in normalized.structured_benefits}
    assert amounts["tuition"] == 20000.0
    assert amounts["stipend"] == 2000.0
