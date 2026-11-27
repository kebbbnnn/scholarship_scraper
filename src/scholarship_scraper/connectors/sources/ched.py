"""CHED (Commission on Higher Education) StuFAPs source connector."""

from __future__ import annotations

from scholarship_scraper.connectors.base import HtmlScholarshipConnector
from scholarship_scraper.models import ProviderType, SourceType


class ChedConnector(HtmlScholarshipConnector):
    source_key = "ched_stufaps"
    source_name = "CHED Student Financial Assistance Programs (StuFAPs)"
    provider_name = "Commission on Higher Education (CHED)"
    provider_slug = "ched"
    provider_type = ProviderType.GOVERNMENT
    provider_website = "https://ched.gov.ph"
    provider_description = (
        "National higher education governing agency offering CHED Merit Scholarship "
        "Program (CMSP), StuFAPs, and specialized tertiary grants."
    )
    base_url = "https://ched.gov.ph/stufaps/"
    source_type = SourceType.HTML
    requires_browser = False
    health_landmarks = ("ched", "merit", "scholarship", "stufap")
    default_category = "merit_and_need_based"
    default_program_name = "CHED Merit Scholarship Program (CMSP)"
