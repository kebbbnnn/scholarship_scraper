"""De La Salle University (DLSU) Office of Admissions and Scholarships connector."""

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


class DlsuConnector(ScholarshipSourceAdapter):
    source_key = "dlsu_scholarships"
    source_name = "De La Salle University Scholarships and Financial Assistance"
    provider_name = "De La Salle University (DLSU)"
    provider_slug = "dlsu"
    provider_type = ProviderType.UNIVERSITY
    provider_website = "https://www.dlsu.edu.ph"
    provider_description = (
        "Offers the St. La Salle Financial Assistance Grant, Archer Achiever "
        "Scholarship, Star Scholars, and Vaugirard Scholarship Program."
    )
    base_url = "https://www.dlsu.edu.ph/admissions/scholarships/"
    source_type = SourceType.HTML
    requires_browser = False
    health_landmarks = ("de la salle", "scholarship", "st. la salle", "grant")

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
                default_category="university_merit_and_aid",
            )
            if cards:
                return cards

        return parse_text_announcement(
            text=content.text_content,
            source_url=content.canonical_url or document.url,
            default_name="St. La Salle Financial Assistance Grant",
            provider_name=self.provider_name,
            provider_slug=self.provider_slug,
            provider_type=self.provider_type,
            default_category="university_merit_and_aid",
        )
