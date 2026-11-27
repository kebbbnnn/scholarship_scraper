"""DA-ATI (Department of Agriculture - Agricultural Training Institute) scholarship connector."""

from __future__ import annotations

from scholarship_scraper.connectors.base import HtmlScholarshipConnector
from scholarship_scraper.models import ProviderType, SourceType


class DaAtiConnector(HtmlScholarshipConnector):
    source_key = "da_ati_scholarships"
    source_name = "DA-ATI Agricultural Scholarship Programs (EAsY Agri)"
    provider_name = "Department of Agriculture - Agricultural Training Institute (DA-ATI)"
    provider_slug = "da-ati"
    provider_type = ProviderType.GOVERNMENT
    provider_website = "https://ati2.da.gov.ph"
    provider_description = (
        "National agricultural extension institute offering Educational Assistance for the Youth "
        "(EAsY Agri) and degree/graduate scholarships in agriculture, fisheries, and forestry."
    )
    base_url = "https://ati2.da.gov.ph/ati-main/content/scholarships_updated"
    source_type = SourceType.HTML
    requires_browser = False
    health_landmarks = ("ati", "scholarship", "agriculture", "easy agri")
    default_category = "agriculture"
    default_program_name = "DA-ATI Educational Assistance for the Youth (EAsY Agri)"
