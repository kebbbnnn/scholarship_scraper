"""Pipeline runner orchestrating discovery, fetching, extraction, normalization, and persistence."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from scholarship_scraper.connectors.base import ScholarshipSourceAdapter
from scholarship_scraper.db.repository import ScholarshipRepository
from scholarship_scraper.fetcher.tiered import TieredFetcher
from scholarship_scraper.models import FetchStatus, SourceHealth
from scholarship_scraper.pipeline.normalizer import normalize_extracted_scholarship

if TYPE_CHECKING:
    from scholarship_scraper.pipeline.crawler import DynamicCrawler

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class SourceRunSummary:
    adapter_key: str
    status: str
    engine_used: str
    documents_discovered: int
    documents_extracted: int
    scholarships_upserted: int
    duplicates_skipped: int
    error_message: str | None = None


class PipelineRunner:
    """Executes scraping runs across source adapters with per-source fault isolation."""

    def __init__(
        self,
        repository: ScholarshipRepository,
        fetcher: TieredFetcher,
        dynamic_crawler: DynamicCrawler | None = None,
    ) -> None:
        self._repo = repository
        self._fetcher = fetcher
        self._dynamic_crawler = dynamic_crawler

    def seed_sources(self, adapters: Sequence[ScholarshipSourceAdapter]) -> None:
        for adapter in adapters:
            provider_id = self._repo.ensure_provider(
                name=adapter.provider_name,
                slug=adapter.provider_slug,
                provider_type=adapter.provider_type.value,
                website_url=adapter.provider_website,
                description=adapter.provider_description,
            )
            self._repo.ensure_source(
                provider_id=provider_id,
                name=adapter.source_name,
                adapter_key=adapter.source_key,
                base_url=adapter.base_url,
                source_type=adapter.source_type.value,
                requires_browser=adapter.requires_browser,
            )

    def run_all(
        self,
        adapters: Sequence[ScholarshipSourceAdapter],
        skip_unchanged: bool = True,
        max_pages: int | None = None,
        max_depth: int | None = None,
    ) -> list[SourceRunSummary]:
        self.seed_sources(adapters)
        summaries: list[SourceRunSummary] = []
        for adapter in adapters:
            summary = self.run_single(
                adapter,
                skip_unchanged=skip_unchanged,
                max_pages=max_pages,
                max_depth=max_depth,
            )
            summaries.append(summary)
        return summaries

    def run_single(
        self,
        adapter: ScholarshipSourceAdapter,
        skip_unchanged: bool = True,
        max_pages: int | None = None,
        max_depth: int | None = None,
    ) -> SourceRunSummary:
        provider_id = self._repo.ensure_provider(
            name=adapter.provider_name,
            slug=adapter.provider_slug,
            provider_type=adapter.provider_type.value,
            website_url=adapter.provider_website,
            description=adapter.provider_description,
        )
        source_id = self._repo.ensure_source(
            provider_id=provider_id,
            name=adapter.source_name,
            adapter_key=adapter.source_key,
            base_url=adapter.base_url,
            source_type=adapter.source_type.value,
            requires_browser=adapter.requires_browser,
        )

        run_id = self._repo.start_scraper_run(
            source_id=source_id,
            adapter_key=adapter.source_key,
            engine_used="httpx",
        )

        docs_discovered = 0
        docs_extracted = 0
        scholarships_upserted = 0
        duplicates_skipped = 0
        last_engine = "httpx"

        try:
            if self._dynamic_crawler is not None:
                outcome = self._dynamic_crawler.crawl_adapter(
                    adapter,
                    provider_id=provider_id,
                    source_id=source_id,
                    skip_unchanged=skip_unchanged,
                    max_pages=max_pages,
                    max_depth=max_depth,
                )
                last_engine = outcome.engine_used
                docs_discovered = outcome.documents_discovered
                docs_extracted = outcome.documents_extracted
                scholarships_upserted = outcome.scholarships_upserted
                duplicates_skipped = outcome.duplicates_skipped
                self._repo.finish_scraper_run(
                    run_id=run_id,
                    source_id=source_id,
                    status=outcome.status,
                    engine_used=outcome.engine_used,
                    documents_discovered=outcome.documents_discovered,
                    documents_extracted=outcome.documents_extracted,
                    scholarships_upserted=outcome.scholarships_upserted,
                    duplicates_skipped=outcome.duplicates_skipped,
                    error_message=outcome.error_message,
                )
                return SourceRunSummary(
                    adapter_key=adapter.source_key,
                    status=outcome.status,
                    engine_used=outcome.engine_used,
                    documents_discovered=outcome.documents_discovered,
                    documents_extracted=outcome.documents_extracted,
                    scholarships_upserted=outcome.scholarships_upserted,
                    duplicates_skipped=outcome.duplicates_skipped,
                    error_message=outcome.error_message,
                )

            discovered_docs = adapter.discover(self._fetcher)
            docs_discovered = len(discovered_docs)

            for doc in discovered_docs:
                fetched = self._fetcher.fetch(
                    url=doc.url,
                    document_type=doc.document_type,
                    requires_browser=doc.requires_browser or adapter.requires_browser,
                )
                last_engine = fetched.engine_used

                if fetched.status == FetchStatus.BLOCKED_CHALLENGE:
                    self._repo.finish_scraper_run(
                        run_id=run_id,
                        source_id=source_id,
                        status="blocked_challenge",
                        engine_used=last_engine,
                        documents_discovered=docs_discovered,
                        documents_extracted=docs_extracted,
                        scholarships_upserted=scholarships_upserted,
                        duplicates_skipped=duplicates_skipped,
                        error_message=fetched.error_message,
                    )
                    return SourceRunSummary(
                        adapter_key=adapter.source_key,
                        status="blocked_challenge",
                        engine_used=last_engine,
                        documents_discovered=docs_discovered,
                        documents_extracted=docs_extracted,
                        scholarships_upserted=scholarships_upserted,
                        duplicates_skipped=duplicates_skipped,
                        error_message=fetched.error_message,
                    )

                if fetched.status == FetchStatus.NOT_MODIFIED:
                    duplicates_skipped += 1
                    continue

                if fetched.status != FetchStatus.OK:
                    continue

                if skip_unchanged and self._repo.has_unchanged_document(
                    canonical_url=fetched.canonical_url,
                    content_hash=fetched.content_hash,
                ):
                    duplicates_skipped += 1
                    continue

                extracted_items = adapter.extract(doc, fetched)
                docs_extracted += 1

                doc_record_id = self._repo.record_source_document(
                    source_id=source_id,
                    canonical_url=fetched.canonical_url,
                    title=doc.title,
                    document_type=fetched.document_type.value,
                    content_hash=fetched.content_hash,
                    extracted_text=fetched.text_content,
                    published_at=doc.published_at.isoformat() if doc.published_at else None,
                )

                for raw_scholarship in extracted_items:
                    normalized = normalize_extracted_scholarship(raw_scholarship)
                    self._repo.upsert_scholarship(
                        provider_id=provider_id,
                        scholarship=normalized,
                        source_document_id=doc_record_id,
                    )
                    scholarships_upserted += 1

            self._repo.finish_scraper_run(
                run_id=run_id,
                source_id=source_id,
                status="completed",
                engine_used=last_engine,
                documents_discovered=docs_discovered,
                documents_extracted=docs_extracted,
                scholarships_upserted=scholarships_upserted,
                duplicates_skipped=duplicates_skipped,
            )
            return SourceRunSummary(
                adapter_key=adapter.source_key,
                status="completed",
                engine_used=last_engine,
                documents_discovered=docs_discovered,
                documents_extracted=docs_extracted,
                scholarships_upserted=scholarships_upserted,
                duplicates_skipped=duplicates_skipped,
            )
        except Exception as exc:
            error_msg = str(exc)
            try:
                self._repo.finish_scraper_run(
                    run_id=run_id,
                    source_id=source_id,
                    status="failed",
                    engine_used=last_engine,
                    documents_discovered=docs_discovered,
                    documents_extracted=docs_extracted,
                    scholarships_upserted=scholarships_upserted,
                    duplicates_skipped=duplicates_skipped,
                    error_message=error_msg,
                )
            except Exception:
                LOGGER.exception(
                    "Failed to persist failed scraper run status for %s",
                    adapter.source_key,
                )
            return SourceRunSummary(
                adapter_key=adapter.source_key,
                status="failed",
                engine_used=last_engine,
                documents_discovered=docs_discovered,
                documents_extracted=docs_extracted,
                scholarships_upserted=scholarships_upserted,
                duplicates_skipped=duplicates_skipped,
                error_message=error_msg,
            )

    def check_health(
        self,
        adapters: Sequence[ScholarshipSourceAdapter],
    ) -> list[SourceHealth]:
        return [adapter.health_check(self._fetcher) for adapter in adapters]
