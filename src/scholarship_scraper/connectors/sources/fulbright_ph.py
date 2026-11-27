"""Fulbright Philippines (PAEF) Grants for Filipinos source connector."""

from __future__ import annotations

from scholarship_scraper.connectors.base import HtmlScholarshipConnector
from scholarship_scraper.models import ProviderType, SourceType


class FulbrightPhConnector(HtmlScholarshipConnector):
    source_key = "fulbright_ph"
    source_name = "Fulbright Philippines (PAEF) Grants for Filipinos"
    provider_name = "Fulbright Philippines (PAEF)"
    provider_slug = "fulbright-ph"
    provider_type = ProviderType.INTERNATIONAL
    provider_website = "https://www.fulbright.org.ph"
    provider_description = (
        "Philippine-American Educational Foundation administering Fulbright Foreign Student, "
        "Fulbright-PhilSA, and Fulbright-CHED graduate fellowships for Filipinos in the United States."
    )
    base_url = "https://www.fulbright.org.ph/index.php/services/grants-for-filipinos"
    source_type = SourceType.HTML
    requires_browser = False
    health_landmarks = ("fulbright", "filipinos", "graduate", "scholarship")
    default_category = "international_graduate"
    default_program_name = "Fulbright Foreign Student Program"
