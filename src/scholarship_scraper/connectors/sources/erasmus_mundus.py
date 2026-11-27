"""European Union Erasmus Mundus Joint Masters scholarship connector."""

from __future__ import annotations

from scholarship_scraper.connectors.base import HtmlScholarshipConnector
from scholarship_scraper.models import ProviderType, SourceType


class ErasmusMundusConnector(HtmlScholarshipConnector):
    source_key = "erasmus_mundus"
    source_name = "Erasmus Mundus Joint Masters Scholarships"
    provider_name = "European Union (Erasmus+)"
    provider_slug = "erasmus-mundus"
    provider_type = ProviderType.INTERNATIONAL
    provider_website = "https://erasmus-plus.ec.europa.eu"
    provider_description = (
        "European Union Erasmus+ flagship graduate program funding full scholarships for "
        "international students, including Filipinos, to pursue joint master's degrees across Europe."
    )
    base_url = "https://erasmus-plus.ec.europa.eu/opportunities/individuals/students/erasmus-mundus-joint-masters"
    source_type = SourceType.HTML
    requires_browser = False
    health_landmarks = ("erasmus mundus", "joint masters", "scholarship", "living allowance")
    default_category = "international_graduate"
    default_program_name = "Erasmus Mundus Joint Masters Scholarship"
