"""UniFAST (Unified Student Financial Assistance System for Tertiary Education) connector."""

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


class UnifastConnector(ScholarshipSourceAdapter):
    source_key = "unifast_programs"
    source_name = "UniFAST Tertiary Education Subsidy (TES) & TDP"
    provider_name = "UniFAST"
    provider_slug = "unifast"
    provider_type = ProviderType.GOVERNMENT
    provider_website = "https://unifast.gov.ph"
    provider_description = (
        "Implements RA 10931 Universal Access to Quality Tertiary Education Act "
        "including Tertiary Education Subsidy (TES) and Tulong Dunong Program (TDP)."
    )
    base_url = "https://unifast.gov.ph/"
    source_type = SourceType.HTML
    requires_browser = False
    health_landmarks = ("unifast", "tertiary", "subsidy", "tes")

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
                default_category="need_based",
            )
            if cards:
                return cards

        return parse_text_announcement(
            text=content.text_content,
            source_url=content.canonical_url or document.url,
            default_name="Tertiary Education Subsidy (TES)",
            provider_name=self.provider_name,
            provider_slug=self.provider_slug,
            provider_type=self.provider_type,
            default_category="need_based",
        )
