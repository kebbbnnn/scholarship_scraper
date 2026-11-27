"""Ateneo de Manila University Office of Admission and Aid scholarship connector."""

from __future__ import annotations

from scholarship_scraper.connectors.base import HtmlScholarshipConnector
from scholarship_scraper.models import ProviderType, SourceType


class AteneoConnector(HtmlScholarshipConnector):
    source_key = "ateneo_scholarships"
    source_name = "Ateneo de Manila College Scholarships & Financial Aid"
    provider_name = "Ateneo de Manila University"
    provider_slug = "ateneo"
    provider_type = ProviderType.UNIVERSITY
    provider_website = "https://www.ateneo.edu"
    provider_description = (
        "Offers the Ateneo Freshman Merit Scholarship, Director's List Scholarship, "
        "and need-based Financial Aid Grants."
    )
    base_url = "https://www.ateneo.edu/college/scholarships"
    source_type = SourceType.HTML
    requires_browser = False
    health_landmarks = ("ateneo", "scholarship", "merit", "financial aid")
    default_category = "university_merit_and_aid"
    default_program_name = "Ateneo Freshman Merit Scholarship"
