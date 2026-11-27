"""UniFAST (Unified Student Financial Assistance System for Tertiary Education) connector."""

from __future__ import annotations

from scholarship_scraper.connectors.base import HtmlScholarshipConnector
from scholarship_scraper.models import ProviderType, SourceType


class UnifastConnector(HtmlScholarshipConnector):
    source_key = "unifast_programs"
    source_name = "UniFAST Tertiary Education Subsidy (TES) & TDP"
    provider_name = "UniFAST"
    provider_slug = "unifast"
    provider_type = ProviderType.GOVERNMENT
    provider_website = "https://unifast.gov.ph"
    provider_description = (
        "Implements RA 10931 Universal Access to Quality Tertiary Education Act "
        "including Tertiary Education Subsidy (TES) and Tulong Dunong Program (TDP)."
    )
    base_url = "https://unifast.gov.ph/"
    source_type = SourceType.HTML
    requires_browser = False
    health_landmarks = ("unifast", "tertiary", "subsidy", "tes")
    default_category = "need_based"
    default_program_name = "Tertiary Education Subsidy (TES)"
