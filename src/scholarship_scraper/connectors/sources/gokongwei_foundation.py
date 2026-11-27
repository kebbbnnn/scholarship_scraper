"""Gokongwei Brothers Foundation (GBF) STEM-College Scholarship connector."""

from __future__ import annotations

from scholarship_scraper.connectors.base import HtmlScholarshipConnector
from scholarship_scraper.models import ProviderType, SourceType


class GokongweiFoundationConnector(HtmlScholarshipConnector):
    source_key = "gokongwei_foundation"
    source_name = "Gokongwei Brothers Foundation STEM-College Scholarship"
    provider_name = "Gokongwei Brothers Foundation (GBF)"
    provider_slug = "gokongwei-foundation"
    provider_type = ProviderType.FOUNDATION
    provider_website = "https://www.gokongweibrothersfoundation.org"
    provider_description = (
        "Philanthropic arm of the Gokongwei Group awarding college STEM scholarships, leadership "
        "development, and career opportunities to high-potential Filipino students."
    )
    base_url = "https://www.gokongweibrothersfoundation.org/programs/gbf-stem-scholarship-for-excellence"
    source_type = SourceType.HTML
    requires_browser = False
    health_landmarks = ("gokongwei", "gbf", "stem", "scholarship")
    default_category = "stem_foundation"
    default_program_name = "GBF STEM-College Scholarship"
