"""Japanese Government (MEXT) Scholarship source connector."""

from __future__ import annotations

from scholarship_scraper.connectors.base import HtmlScholarshipConnector
from scholarship_scraper.models import ProviderType, SourceType


class MextJapanConnector(HtmlScholarshipConnector):
    source_key = "mext_japan"
    source_name = "Japanese Government (MEXT) Scholarship"
    provider_name = "Japanese Government (MEXT)"
    provider_slug = "mext-japan"
    provider_type = ProviderType.INTERNATIONAL
    provider_website = "https://www.studyinjapan.go.jp"
    provider_description = (
        "Ministry of Education, Culture, Sports, Science and Technology (MEXT) scholarships for "
        "international students including Filipinos across undergraduate, research, and technical tracks."
    )
    base_url = "https://www.studyinjapan.go.jp/en/planning/scholarships/mext-scholarships/"
    source_type = SourceType.HTML
    requires_browser = False
    health_landmarks = ("mext", "japanese government", "scholarship", "embassy recommendation")
    default_category = "international_government"
    default_program_name = "Japanese Government (MEXT) Scholarship"
