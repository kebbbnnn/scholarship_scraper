"""Ateneo de Manila University Office of Admission and Aid scholarship connector."""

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


class AteneoConnector(ScholarshipSourceAdapter):
    source_key = "ateneo_scholarships"
    source_name = "Ateneo de Manila College Scholarships & Financial Aid"
    provider_name = "Ateneo de Manila University"
    provider_slug = "ateneo"
    provider_type = ProviderType.UNIVERSITY
    provider_website = "https://www.ateneo.edu"
    provider_description = (
        "Offers the Ateneo Freshman Merit Scholarship, Director's List Scholarship, "
        "and need-based Financial Aid Grants."
    )
    base_url = "https://www.ateneo.edu/college/scholarships"
    source_type = SourceType.HTML
    requires_browser = False
    health_landmarks = ("ateneo", "scholarship", "merit", "financial aid")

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
            default_name="Ateneo Freshman Merit Scholarship",
            provider_name=self.provider_name,
            provider_slug=self.provider_slug,
            provider_type=self.provider_type,
            default_category="university_merit_and_aid",
        )
