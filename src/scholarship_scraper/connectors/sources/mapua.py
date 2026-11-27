"""Mapúa University Scholarships and Financial Aid source connector."""

from __future__ import annotations

from scholarship_scraper.connectors.base import HtmlScholarshipConnector
from scholarship_scraper.models import ProviderType, SourceType


class MapuaConnector(HtmlScholarshipConnector):
    source_key = "mapua_scholarships"
    source_name = "Mapúa University Scholarships & Financial Aid"
    provider_name = "Mapúa University"
    provider_slug = "mapua"
    provider_type = ProviderType.UNIVERSITY
    provider_website = "https://www.mapua.edu.ph"
    provider_description = (
        "Offers the Don Tomas Mapúa Scholarship, Alfonso T. Yuchengco (ATY) Scholarship, "
        "Academic Scholarships, and Income-Based Financial Assistance for engineering and tech students."
    )
    base_url = "https://www.mapua.edu.ph/scholarship-and-financial-aid/"
    source_type = SourceType.HTML
    requires_browser = False
    health_landmarks = ("mapua", "scholarship", "tuition", "financial assistance")
    default_category = "university_merit_and_aid"
    default_program_name = "Don Tomas Mapúa Scholarship"
