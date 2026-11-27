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
from scholarship_scraper.connectors.sources.ched import ChedConnector
from scholarship_scraper.connectors.sources.dlsu import DlsuConnector
from scholarship_scraper.connectors.sources.dost_sei import DostSeiConnector
from scholarship_scraper.connectors.sources.sm_foundation import SmFoundationConnector
from scholarship_scraper.connectors.sources.tesda import TesdaConnector
from scholarship_scraper.connectors.sources.unifast import UnifastConnector
from scholarship_scraper.connectors.sources.up import UpConnector


def get_builtin_adapters() -> list[ScholarshipSourceAdapter]:
    return [
        ChedConnector(),
        DostSeiConnector(),
        UnifastConnector(),
        TesdaConnector(),
        UpConnector(),
        AteneoConnector(),
        DlsuConnector(),
        SmFoundationConnector(),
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
