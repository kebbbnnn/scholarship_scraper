"""Quezon City Government (QCYDO) Scholarship Program source connector."""

from __future__ import annotations

from scholarship_scraper.connectors.base import HtmlScholarshipConnector
from scholarship_scraper.models import ProviderType, SourceType


class QcScholarshipConnector(HtmlScholarshipConnector):
    source_key = "qc_scholarship"
    source_name = "Quezon City Scholarship Program (QCSP)"
    provider_name = "Quezon City Government (QCYDO)"
    provider_slug = "qc-scholarship"
    provider_type = ProviderType.GOVERNMENT
    provider_website = "https://quezoncity.gov.ph"
    provider_description = (
        "Local government scholarship administered by the Quezon City Youth Development Office "
        "(QCYDO) providing tuition grants and stipends for SHS, college, vocational, and graduate students."
    )
    base_url = "https://quezoncity.gov.ph/program/qc-scholarship-program/"
    source_type = SourceType.HTML
    requires_browser = False
    health_landmarks = ("quezon city", "scholarship", "qcydo", "stipend")
    default_category = "lgu_scholarship"
    default_program_name = "Quezon City Scholarship Program (QCSP)"
