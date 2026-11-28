"""Registry of all configured built-in and custom Philippine scholarship source adapters."""

from __future__ import annotations

from pathlib import Path

from scholarship_scraper.connectors.base import ScholarshipSourceAdapter
from scholarship_scraper.connectors.dynamic import (
    DEFAULT_CUSTOM_SOURCES_PATH,
    DynamicSiteAdapter,
    load_custom_sources,
)
from scholarship_scraper.connectors.sources.ateneo import AteneoConnector
from scholarship_scraper.connectors.sources.ayala_foundation import (
    AyalaFoundationConnector,
)
from scholarship_scraper.connectors.sources.ched import ChedConnector
from scholarship_scraper.connectors.sources.da_ati import DaAtiConnector
from scholarship_scraper.connectors.sources.dlsu import DlsuConnector
from scholarship_scraper.connectors.sources.dost_sei import DostSeiConnector
from scholarship_scraper.connectors.sources.erasmus_mundus import ErasmusMundusConnector
from scholarship_scraper.connectors.sources.fulbright_ph import FulbrightPhConnector
from scholarship_scraper.connectors.sources.gensan_edukar import GensanEdukarConnector
from scholarship_scraper.connectors.sources.gokongwei_foundation import (
    GokongweiFoundationConnector,
)
from scholarship_scraper.connectors.sources.mapua import MapuaConnector
from scholarship_scraper.connectors.sources.megaworld_foundation import (
    MegaworldFoundationConnector,
)
from scholarship_scraper.connectors.sources.mext_japan import MextJapanConnector
from scholarship_scraper.connectors.sources.qc_scholarship import QcScholarshipConnector
from scholarship_scraper.connectors.sources.sm_foundation import SmFoundationConnector
from scholarship_scraper.connectors.sources.tesda import TesdaConnector
from scholarship_scraper.connectors.sources.unifast import UnifastConnector
from scholarship_scraper.connectors.sources.up import UpConnector
from scholarship_scraper.connectors.sources.ust import UstConnector


def get_builtin_adapters() -> list[ScholarshipSourceAdapter]:
    return [
        # Philippine Government
        ChedConnector(),
        DostSeiConnector(),
        UnifastConnector(),
        TesdaConnector(),
        DaAtiConnector(),
        QcScholarshipConnector(),
        GensanEdukarConnector(),
        # Philippine Universities
        UpConnector(),
        AteneoConnector(),
        DlsuConnector(),
        UstConnector(),
        MapuaConnector(),
        # Philippine Foundations
        SmFoundationConnector(),
        MegaworldFoundationConnector(),
        GokongweiFoundationConnector(),
        AyalaFoundationConnector(),
        # International Scholarships for Filipinos
        FulbrightPhConnector(),
        MextJapanConnector(),
        ErasmusMundusConnector(),
    ]


def get_registered_adapters(
    selected_keys: list[str] | None = None,
    *,
    custom_sources_path: Path | None = None,
    include_custom: bool = True,
) -> list[ScholarshipSourceAdapter]:
    all_adapters: list[ScholarshipSourceAdapter] = get_builtin_adapters()

    if include_custom:
        sources_path = custom_sources_path or DEFAULT_CUSTOM_SOURCES_PATH
        existing_tokens = {
            token
            for adapter in all_adapters
            for token in (adapter.source_key.lower(), adapter.provider_slug.lower())
        }
        for spec in load_custom_sources(sources_path):
            if not spec.enabled:
                continue
            adapter = DynamicSiteAdapter(spec)
            if (
                adapter.source_key.lower() in existing_tokens
                or adapter.provider_slug.lower() in existing_tokens
            ):
                continue
            existing_tokens.add(adapter.source_key.lower())
            existing_tokens.add(adapter.provider_slug.lower())
            all_adapters.append(adapter)

    if not selected_keys:
        return all_adapters

    normalized_keys = {k.strip().lower() for k in selected_keys if k.strip()}
    return [
        adapter
        for adapter in all_adapters
        if adapter.source_key.lower() in normalized_keys
        or adapter.provider_slug.lower() in normalized_keys
    ]
