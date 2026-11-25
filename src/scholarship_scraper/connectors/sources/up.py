"""University of the Philippines (UP) Office of Scholarships and Grants connector."""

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


class UpConnector(ScholarshipSourceAdapter):
    source_key = "up_scholarships"
    source_name = "University of the Philippines Scholarships and Financial Assistance"
    provider_name = "University of the Philippines (UP)"
    provider_slug = "up"
    provider_type = ProviderType.UNIVERSITY
    provider_website = "https://up.edu.ph"
    provider_description = (
        "National university offering Lingap Iskolar, SLAS financial assistance, "
        "and donor-funded academic scholarships across UP campuses."
    )
    base_url = "https://osg.up.edu.ph/"
    source_type = SourceType.HTML
    requires_browser = False
    health_landmarks = ("university of the philippines", "scholarship", "grant", "iskolar")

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
                default_category="university_financial_aid",
            )
            if cards:
                return cards

        return parse_text_announcement(
            text=content.text_content,
            source_url=content.canonical_url or document.url,
            default_name="UP Lingap Iskolar Program",
            provider_name=self.provider_name,
            provider_slug=self.provider_slug,
            provider_type=self.provider_type,
            default_category="university_financial_aid",
        )
