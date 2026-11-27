"""TESDA (Technical Education and Skills Development Authority) scholarship connector."""

from __future__ import annotations

from scholarship_scraper.connectors.base import HtmlScholarshipConnector
from scholarship_scraper.models import ProviderType, SourceType


class TesdaConnector(HtmlScholarshipConnector):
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
    default_category = "vocational"
    default_program_name = "Training for Work Scholarship Program (TWSP)"
