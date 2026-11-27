"""SM Foundation College Scholarship Program source connector."""

from __future__ import annotations

from scholarship_scraper.connectors.base import HtmlScholarshipConnector
from scholarship_scraper.models import ProviderType, SourceType


class SmFoundationConnector(HtmlScholarshipConnector):
    source_key = "sm_foundation"
    source_name = "SM Foundation College Scholarship Program"
    provider_name = "SM Foundation"
    provider_slug = "sm-foundation"
    provider_type = ProviderType.FOUNDATION
    provider_website = "https://www.sm-foundation.org"
    provider_description = (
        "Philanthropic arm of the SM Group providing full college tuition and monthly "
        "allowances to deserving public high school graduates nationwide."
    )
    base_url = "https://www.sm-foundation.org/what_we_do/college-scholarship-program/"
    source_type = SourceType.HTML
    requires_browser = False
    health_landmarks = ("sm foundation", "scholarship", "college", "tuition")
    default_category = "foundation_scholarship"
    default_program_name = "SM Foundation College Scholarship Program"
