"""Ayala Foundation Scholarships (U-GO Scholar Grant) source connector."""

from __future__ import annotations

from scholarship_scraper.connectors.base import HtmlScholarshipConnector
from scholarship_scraper.models import ProviderType, SourceType


class AyalaFoundationConnector(HtmlScholarshipConnector):
    source_key = "ayala_foundation"
    source_name = "Ayala Foundation Scholarships (U-GO Scholar Grant)"
    provider_name = "Ayala Foundation"
    provider_slug = "ayala-foundation"
    provider_type = ProviderType.FOUNDATION
    provider_website = "https://ayalafoundation.org"
    provider_description = (
        "Social development arm of the Ayala Group serving as Philippine implementing partner "
        "for the U-GO Scholar Grant supporting ambitious young Filipino women in university."
    )
    base_url = "https://ayalafoundation.org/programs/scholarships/"
    source_type = SourceType.HTML
    requires_browser = False
    health_landmarks = ("ayala foundation", "u-go", "scholarship", "scholar")
    default_category = "foundation_scholarship"
    default_program_name = "Ayala Foundation U-GO Scholar Grant"
