"""CHED (Commission on Higher Education) StuFAPs source connector."""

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


class ChedConnector(ScholarshipSourceAdapter):
    source_key = "ched_stufaps"
    source_name = "CHED Student Financial Assistance Programs (StuFAPs)"
    provider_name = "Commission on Higher Education (CHED)"
    provider_slug = "ched"
    provider_type = ProviderType.GOVERNMENT
    provider_website = "https://ched.gov.ph"
    provider_description = (
        "National higher education governing agency offering CHED Merit Scholarship "
        "Program (CMSP), StuFAPs, and specialized tertiary grants."
    )
    base_url = "https://ched.gov.ph/stufaps/"
    source_type = SourceType.HTML
    requires_browser = False
    health_landmarks = ("ched", "merit", "scholarship", "stufap")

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
                default_category="merit_and_need_based",
            )
            if cards:
                return cards

        return parse_text_announcement(
            text=content.text_content,
            source_url=content.canonical_url or document.url,
            default_name="CHED Merit Scholarship Program (CMSP)",
            provider_name=self.provider_name,
            provider_slug=self.provider_slug,
            provider_type=self.provider_type,
            default_category="merit_and_need_based",
        )
