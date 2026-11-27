"""De La Salle University (DLSU) Office of Admissions and Scholarships connector."""

from __future__ import annotations

from scholarship_scraper.connectors.base import HtmlScholarshipConnector
from scholarship_scraper.models import ProviderType, SourceType


class DlsuConnector(HtmlScholarshipConnector):
    source_key = "dlsu_scholarships"
    source_name = "De La Salle University Scholarships and Financial Assistance"
    provider_name = "De La Salle University (DLSU)"
    provider_slug = "dlsu"
    provider_type = ProviderType.UNIVERSITY
    provider_website = "https://www.dlsu.edu.ph"
    provider_description = (
        "Offers the St. La Salle Financial Assistance Grant, Archer Achiever "
        "Scholarship, Star Scholars, and Vaugirard Scholarship Program."
    )
    base_url = "https://www.dlsu.edu.ph/admissions/scholarships/"
    source_type = SourceType.HTML
    requires_browser = False
    health_landmarks = ("de la salle", "scholarship", "st. la salle", "grant")
    default_category = "university_merit_and_aid"
    default_program_name = "St. La Salle Financial Assistance Grant"
