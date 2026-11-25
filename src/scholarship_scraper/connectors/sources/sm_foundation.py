"""SM Foundation College Scholarship Program source connector."""

from __future__ import annotations

from scholarship_scraper.connectors.base import (
    ScholarshipSourceAdapter,
    parse_structured_html_cards,
    parse_text_announcement,
)
from scholarship_scraper.models import (
    DiscoveredDocument,
    DocumentType,
    ExtractedScholarship,
    FetchedContent,
    ProviderType,
    SourceType,
)


class SmFoundationConnector(ScholarshipSourceAdapter):
    source_key = "sm_foundation"
    source_name = "SM Foundation College Scholarship Program"
    provider_name = "SM Foundation"
    provider_slug = "sm-foundation"
    provider_type = ProviderType.FOUNDATION
    provider_website = "https://www.sm-foundation.org"
    provider_description = (
        "Philanthropic arm of the SM Group providing full college tuition and monthly "
        "allowances to deserving public high school graduates nationwide."
    )
    base_url = "https://www.sm-foundation.org/what_we_do/college-scholarship-program/"
    source_type = SourceType.HTML
    requires_browser = False
    health_landmarks = ("sm foundation", "scholarship", "college", "tuition")

    def extract(
        self,
        document: DiscoveredDocument,
        content: FetchedContent,
    ) -> list[ExtractedScholarship]:
        if content.document_type == DocumentType.HTML and content.raw_html:
            cards = parse_structured_html_cards(
                html=content.raw_html,
                source_url=content.canonical_url or document.url,
                provider_name=self.provider_name,
                provider_slug=self.provider_slug,
                provider_type=self.provider_type,
                default_category="foundation_scholarship",
            )
            if cards:
                return cards

        return parse_text_announcement(
            text=content.text_content,
            source_url=content.canonical_url or document.url,
            default_name="SM Foundation College Scholarship Program",
            provider_name=self.provider_name,
            provider_slug=self.provider_slug,
            provider_type=self.provider_type,
            default_category="foundation_scholarship",
        )
