"""Registry of all configured Philippine scholarship source adapters."""

from __future__ import annotations

from scholarship_scraper.connectors.base import ScholarshipSourceAdapter
from scholarship_scraper.connectors.sources.ateneo import AteneoConnector
from scholarship_scraper.connectors.sources.ched import ChedConnector
from scholarship_scraper.connectors.sources.dlsu import DlsuConnector
from scholarship_scraper.connectors.sources.dost_sei import DostSeiConnector
from scholarship_scraper.connectors.sources.sm_foundation import SmFoundationConnector
from scholarship_scraper.connectors.sources.tesda import TesdaConnector
from scholarship_scraper.connectors.sources.unifast import UnifastConnector
from scholarship_scraper.connectors.sources.up import UpConnector


def get_registered_adapters(selected_keys: list[str] | None = None) -> list[ScholarshipSourceAdapter]:
    all_adapters: list[ScholarshipSourceAdapter] = [
        ChedConnector(),
        DostSeiConnector(),
        UnifastConnector(),
        TesdaConnector(),
        UpConnector(),
        AteneoConnector(),
        DlsuConnector(),
        SmFoundationConnector(),
    ]
    if not selected_keys:
        return all_adapters

    normalized_keys = {k.strip().lower() for k in selected_keys if k.strip()}
    return [
        adapter
        for adapter in all_adapters
        if adapter.source_key.lower() in normalized_keys
        or adapter.provider_slug.lower() in normalized_keys
    ]
