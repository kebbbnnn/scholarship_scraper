"""TESDA (Technical Education and Skills Development Authority) scholarship connector."""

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


class TesdaConnector(ScholarshipSourceAdapter):
    source_key = "tesda_scholarships"
    source_name = "TESDA Technical-Vocational Scholarship Programs (TWSP / STEP / PESFA)"
    provider_name = "Technical Education and Skills Development Authority (TESDA)"
    provider_slug = "tesda"
    provider_type = ProviderType.GOVERNMENT
    provider_website = "https://www.tesda.gov.ph"
    provider_description = (
        "National agency managing technical education and skills development "
        "scholarships including TWSP, STEP, and PESFA."
    )
    base_url = "https://www.tesda.gov.ph/About/TESDA/1280"
    source_type = SourceType.HTML
    requires_browser = False
    health_landmarks = ("tesda", "training", "scholarship", "twsp")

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
                default_category="vocational",
            )
            if cards:
                return cards

        return parse_text_announcement(
            text=content.text_content,
            source_url=content.canonical_url or document.url,
            default_name="Training for Work Scholarship Program (TWSP)",
            provider_name=self.provider_name,
            provider_slug=self.provider_slug,
            provider_type=self.provider_type,
            default_category="vocational",
        )
