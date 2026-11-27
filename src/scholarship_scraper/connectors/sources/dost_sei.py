"""DOST-SEI (Science Education Institute) scholarship source connector."""

from __future__ import annotations

from scholarship_scraper.connectors.base import HtmlScholarshipConnector
from scholarship_scraper.models import ProviderType, SourceType


class DostSeiConnector(HtmlScholarshipConnector):
    source_key = "dost_sei"
    source_name = "DOST-SEI Science & Technology Scholarships"
    provider_name = "DOST - Science Education Institute (DOST-SEI)"
    provider_slug = "dost-sei"
    provider_type = ProviderType.GOVERNMENT
    provider_website = "https://sei.dost.gov.ph"
    provider_description = (
        "Department of Science and Technology agency administering undergraduate "
        "(RA 7687, Merit, JLSS) and graduate STEM scholarships."
    )
    base_url = "https://sei.dost.gov.ph/"
    source_type = SourceType.HTML
    requires_browser = False
    health_landmarks = ("dost", "science", "scholarship", "undergraduate")
    default_category = "stem"
    default_program_name = "DOST-SEI S&T Undergraduate Scholarship"
