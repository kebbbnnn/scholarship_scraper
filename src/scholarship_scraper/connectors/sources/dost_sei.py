"""DOST-SEI (Science Education Institute) scholarship source connector."""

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


class DostSeiConnector(ScholarshipSourceAdapter):
    source_key = "dost_sei"
    source_name = "DOST-SEI Science & Technology Scholarships"
    provider_name = "DOST - Science Education Institute (DOST-SEI)"
    provider_slug = "dost-sei"
    provider_type = ProviderType.GOVERNMENT
    provider_website = "https://sei.dost.gov.ph"
    provider_description = (
        "Department of Science and Technology agency administering undergraduate "
        "(RA 7687, Merit, JLSS) and graduate STEM scholarships."
    )
    base_url = "https://sei.dost.gov.ph/"
    source_type = SourceType.HTML
    requires_browser = False
    health_landmarks = ("dost", "science", "scholarship", "undergraduate")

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
                default_category="stem",
            )
            if cards:
                return cards

        return parse_text_announcement(
            text=content.text_content,
            source_url=content.canonical_url or document.url,
            default_name="DOST-SEI S&T Undergraduate Scholarship",
            provider_name=self.provider_name,
            provider_slug=self.provider_slug,
            provider_type=self.provider_type,
            default_category="stem",
        )
