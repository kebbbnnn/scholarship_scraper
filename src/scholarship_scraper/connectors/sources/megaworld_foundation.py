"""Megaworld Foundation College Scholarship Program source connector."""

from __future__ import annotations

from scholarship_scraper.connectors.base import HtmlScholarshipConnector
from scholarship_scraper.models import ProviderType, SourceType


class MegaworldFoundationConnector(HtmlScholarshipConnector):
    source_key = "megaworld_foundation"
    source_name = "Megaworld Foundation College Scholarship Program"
    provider_name = "Megaworld Foundation"
    provider_slug = "megaworld-foundation"
    provider_type = ProviderType.FOUNDATION
    provider_website = "https://www.megaworldfoundation.com"
    provider_description = (
        "Corporate foundation supporting Filipino undergraduate scholars across partner universities "
        "with full tuition coverage, allowances, and career pathways."
    )
    base_url = "https://www.megaworldfoundation.com/scholarship_program"
    source_type = SourceType.HTML
    requires_browser = False
    health_landmarks = ("megaworld", "scholarship", "tuition", "allowance")
    default_category = "foundation_scholarship"
    default_program_name = "Megaworld Foundation College Scholarship Program"
