"""University of the Philippines (UP) Office of Scholarships and Grants connector."""

from __future__ import annotations

from scholarship_scraper.connectors.base import HtmlScholarshipConnector
from scholarship_scraper.models import ProviderType, SourceType


class UpConnector(HtmlScholarshipConnector):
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
    base_url = "https://upd.edu.ph/students/scholarships-and-grants/"
    source_type = SourceType.HTML
    requires_browser = False
    health_landmarks = (
        "university of the philippines",
        "scholarship",
        "grant",
        "financial assistance",
    )
    default_category = "university_financial_aid"
    default_program_name = "UP Lingap Iskolar Program"
