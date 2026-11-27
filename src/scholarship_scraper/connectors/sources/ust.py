"""University of Santo Tomas (UST) Office for Student Affairs scholarship connector."""

from __future__ import annotations

from scholarship_scraper.connectors.base import HtmlScholarshipConnector
from scholarship_scraper.models import ProviderType, SourceType


class UstConnector(HtmlScholarshipConnector):
    source_key = "ust_scholarships"
    source_name = "University of Santo Tomas (UST) OSA Scholarships"
    provider_name = "University of Santo Tomas (UST)"
    provider_slug = "ust"
    provider_type = ProviderType.UNIVERSITY
    provider_website = "https://www.ust.edu.ph"
    provider_description = (
        "Offers the Santo Tomas Academic Scholarship, San Martin de Porres Equity Scholarship, "
        "Santo Domingo de Guzman Gifted Scholarship, and San Lorenzo Ruiz Student Assistance."
    )
    base_url = "https://www.ust.edu.ph/administrative-offices/office-for-student-affairs/"
    source_type = SourceType.HTML
    requires_browser = False
    health_landmarks = ("santo tomas", "scholarship", "san martin de porres", "office for student affairs")
    default_category = "university_merit_and_aid"
    default_program_name = "UST Santo Tomas Academic Scholarship"
