"""Bounded multi-hop agentic crawler with SSRF protection, circuit breaker, and fallback."""

from __future__ import annotations

import heapq
import ipaddress
import logging
import socket
from dataclasses import dataclass
from urllib.parse import urlparse

from scholarship_scraper.connectors.base import (
    ScholarshipSourceAdapter,
    discover_linked_pdfs,
)
from scholarship_scraper.db.repository import ScholarshipRepository
from scholarship_scraper.fetcher.tiered import TieredFetcher
from scholarship_scraper.llm.client import LlmError, LlmRateLimitError
from scholarship_scraper.llm.extractor import (
    PageExtractor,
    canonicalize_crawl_url,
    is_same_site_url,
)
from scholarship_scraper.models import (
    DiscoveredDocument,
    DocumentType,
    FetchStatus,
)
from scholarship_scraper.pipeline.normalizer import normalize_extracted_scholarship

LOGGER = logging.getLogger(__name__)

DEFAULT_MAX_PAGES_PER_SOURCE = 8
DEFAULT_MAX_CRAWL_DEPTH = 2
DETERMINISTIC_PDF_PRIORITY = 6

_BLOCKED_HOSTNAMES = {"localhost", "localhost.localdomain", "ip6-localhost"}
_BLOCKED_HOST_SUFFIXES = (".localhost", ".local", ".internal")


class UnsafeUrlError(ValueError):
    """Raised when a crawl URL uses an unsupported scheme or targets a private/local address."""


@dataclass(frozen=True)
class CrawlOutcome:
    status: str
    engine_used: str
    documents_discovered: int
    documents_extracted: int
    scholarships_upserted: int
    duplicates_skipped: int
    error_message: str | None = None


def validate_public_http_url(url: str, *, resolve_dns: bool = True) -> str:
    """Validate that url uses http/https and does not target loopback or private network ranges."""
    cleaned = url.strip()
    parsed = urlparse(cleaned)
    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https"}:
        raise UnsafeUrlError(f"Unsupported URL scheme '{parsed.scheme}'; only http and https are allowed.")

    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        raise UnsafeUrlError("URL must include a valid hostname.")

    if hostname in _BLOCKED_HOSTNAMES or any(hostname.endswith(sfx) for sfx in _BLOCKED_HOST_SUFFIXES):
        raise UnsafeUrlError(f"Blocked local/internal host: {hostname}")

    if _is_disallowed_ip_literal(hostname):
        raise UnsafeUrlError(f"Blocked non-public IP address: {hostname}")

    if resolve_dns:
        _check_dns_targets(hostname)

    return cleaned


class DynamicCrawler:
    """Executes single-pass LLM extraction and multi-hop link crawling per source adapter."""

    def __init__(
        self,
        repository: ScholarshipRepository,
        fetcher: TieredFetcher,
        extractor: PageExtractor,
        default_max_pages: int = DEFAULT_MAX_PAGES_PER_SOURCE,
        default_max_depth: int = DEFAULT_MAX_CRAWL_DEPTH,
        enforce_public_urls: bool = True,
        resolve_dns: bool = True,
    ) -> None:
        self._repo = repository
        self._fetcher = fetcher
        self._extractor = extractor
        self._default_max_pages = max(1, int(default_max_pages))
        self._default_max_depth = max(0, int(default_max_depth))
        self._enforce_public_urls = enforce_public_urls
        self._resolve_dns = resolve_dns

    def crawl_adapter(
        self,
        adapter: ScholarshipSourceAdapter,
        *,
        provider_id: str,
        source_id: str,
        skip_unchanged: bool = True,
        max_pages: int | None = None,
        max_depth: int | None = None,
    ) -> CrawlOutcome:
        effective_max_pages = _resolve_budget(
            override=max_pages,
            adapter_value=getattr(adapter, "max_pages", None),
            default_value=self._default_max_pages,
            minimum=1,
        )
        effective_max_depth = _resolve_budget(
            override=max_depth,
            adapter_value=getattr(adapter, "max_depth", None),
            default_value=self._default_max_depth,
            minimum=0,
        )

        if self._enforce_public_urls:
            validate_public_http_url(adapter.base_url, resolve_dns=self._resolve_dns)

        queue: list[tuple[int, int, int, str, str, DocumentType]] = []
        seq = 0
        root_canonical = canonicalize_crawl_url(adapter.base_url)
        enqueued_canonical: set[str] = {root_canonical}
        visited_canonical: set[str] = set()

        heapq.heappush(
            queue,
            (0, 0, seq, adapter.base_url, adapter.source_name, DocumentType.HTML),
        )
        seq += 1

        docs_discovered = 1
        docs_extracted = 0
        scholarships_upserted = 0
        duplicates_skipped = 0
        pages_fetched = 0

        last_fetch_engine = "httpx"
        llm_used = False
        fallback_used = False
        circuit_open = False
        diagnostic_note: str | None = None
        provider_name = adapter.provider_name
        provider_type = adapter.provider_type
        allow_provider_enrichment = bool(getattr(adapter, "infer_provider_metadata", False))
        default_category = str(getattr(adapter, "default_category", "general"))

        while queue and pages_fetched < effective_max_pages:
            _priority, depth, _order, url, title, doc_type = heapq.heappop(queue)
            canonical = canonicalize_crawl_url(url)
            if canonical in visited_canonical:
                continue

            if self._enforce_public_urls:
                try:
                    validate_public_http_url(url, resolve_dns=self._resolve_dns)
                except UnsafeUrlError as exc:
                    LOGGER.warning("Skipping disallowed crawl URL %s: %s", url, exc)
                    continue

            visited_canonical.add(canonical)
            fetched = self._fetcher.fetch(
                url=url,
                document_type=doc_type,
                requires_browser=adapter.requires_browser if doc_type == DocumentType.HTML else False,
            )
            pages_fetched += 1
            last_fetch_engine = fetched.engine_used
            if fetched.canonical_url:
                visited_canonical.add(canonicalize_crawl_url(fetched.canonical_url))

            if fetched.status == FetchStatus.BLOCKED_CHALLENGE:
                return CrawlOutcome(
                    status="blocked_challenge",
                    engine_used=_format_engine_label(
                        fetch_engine=last_fetch_engine,
                        llm_label=self._extractor.engine_label,
                        llm_used=llm_used,
                        fallback_used=fallback_used,
                    ),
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
                if pages_fetched == 1:
                    return CrawlOutcome(
                        status="failed",
                        engine_used=_format_engine_label(
                            fetch_engine=last_fetch_engine,
                            llm_label=self._extractor.engine_label,
                            llm_used=llm_used,
                            fallback_used=fallback_used,
                        ),
                        documents_discovered=docs_discovered,
                        documents_extracted=docs_extracted,
                        scholarships_upserted=scholarships_upserted,
                        duplicates_skipped=duplicates_skipped,
                        error_message=fetched.error_message or f"Failed to fetch {url}",
                    )
                continue

            if (
                fetched.document_type == DocumentType.HTML
                and fetched.raw_html
                and depth < effective_max_depth
            ):
                pdf_docs = discover_linked_pdfs(
                    html=fetched.raw_html,
                    base_url=fetched.canonical_url or url,
                )
                for pdf_doc in pdf_docs:
                    if not is_same_site_url(pdf_doc.url, adapter.base_url):
                        continue
                    pdf_canonical = canonicalize_crawl_url(pdf_doc.url)
                    if pdf_canonical not in visited_canonical and pdf_canonical not in enqueued_canonical:
                        enqueued_canonical.add(pdf_canonical)
                        heapq.heappush(
                            queue,
                            (
                                DETERMINISTIC_PDF_PRIORITY,
                                depth + 1,
                                seq,
                                pdf_doc.url,
                                pdf_doc.title,
                                DocumentType.PDF,
                            ),
                        )
                        seq += 1
                        docs_discovered += 1

            if skip_unchanged and self._repo.has_unchanged_document(
                canonical_url=fetched.canonical_url,
                content_hash=fetched.content_hash,
            ):
                duplicates_skipped += 1
                continue

            doc = DiscoveredDocument(
                url=url,
                title=title,
                document_type=fetched.document_type,
                requires_browser=adapter.requires_browser,
            )

            if not circuit_open:
                try:
                    extraction = self._extractor.extract(
                        content=fetched,
                        root_url=adapter.base_url,
                        provider_name=provider_name,
                        provider_slug=adapter.provider_slug,
                        provider_type=provider_type,
                        default_category=default_category,
                        visited_urls=visited_canonical | enqueued_canonical,
                        allow_next_links=(depth < effective_max_depth),
                        infer_provider_metadata=allow_provider_enrichment,
                    )
                    llm_used = True
                    extracted_items = extraction.scholarships

                    if allow_provider_enrichment and (
                        extraction.inferred_provider_name or extraction.inferred_provider_type
                    ):
                        if extraction.inferred_provider_name:
                            provider_name = extraction.inferred_provider_name
                        if extraction.inferred_provider_type:
                            provider_type = extraction.inferred_provider_type
                        self._repo.update_provider_metadata(
                            provider_id=provider_id,
                            name=provider_name,
                            provider_type=provider_type.value,
                        )
                        allow_provider_enrichment = False
                        extracted_items = [
                            item.model_copy(
                                update={
                                    "provider_name": provider_name,
                                    "provider_type": provider_type,
                                }
                            )
                            for item in extracted_items
                        ]

                    if depth < effective_max_depth:
                        for next_link in extraction.next_links:
                            if not is_same_site_url(next_link.url, adapter.base_url):
                                continue
                            next_canonical = canonicalize_crawl_url(next_link.url)
                            if (
                                next_canonical in visited_canonical
                                or next_canonical in enqueued_canonical
                            ):
                                continue
                            enqueued_canonical.add(next_canonical)
                            heapq.heappush(
                                queue,
                                (
                                    next_link.priority,
                                    depth + 1,
                                    seq,
                                    next_link.url,
                                    next_link.title,
                                    next_link.document_type,
                                ),
                            )
                            seq += 1
                            docs_discovered += 1
                except LlmRateLimitError as exc:
                    circuit_open = True
                    fallback_used = True
                    diagnostic_note = f"Ghost rate limited; fell back to deterministic extraction ({exc})"
                    LOGGER.warning("%s for %s", diagnostic_note, adapter.source_key)
                    extracted_items = adapter.extract(doc, fetched)
                except LlmError as exc:
                    circuit_open = True
                    fallback_used = True
                    diagnostic_note = f"Ghost LLM error; fell back to deterministic extraction ({exc})"
                    LOGGER.warning("%s for %s", diagnostic_note, adapter.source_key)
                    extracted_items = adapter.extract(doc, fetched)
            else:
                fallback_used = True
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

        return CrawlOutcome(
            status="completed",
            engine_used=_format_engine_label(
                fetch_engine=last_fetch_engine,
                llm_label=self._extractor.engine_label,
                llm_used=llm_used,
                fallback_used=fallback_used,
            ),
            documents_discovered=docs_discovered,
            documents_extracted=docs_extracted,
            scholarships_upserted=scholarships_upserted,
            duplicates_skipped=duplicates_skipped,
            error_message=diagnostic_note,
        )


def _resolve_budget(
    *,
    override: int | None,
    adapter_value: int | None,
    default_value: int,
    minimum: int,
) -> int:
    if override is not None:
        return max(minimum, int(override))
    if adapter_value is not None:
        return max(minimum, int(adapter_value))
    return max(minimum, int(default_value))


def _format_engine_label(
    *,
    fetch_engine: str,
    llm_label: str,
    llm_used: bool,
    fallback_used: bool,
) -> str:
    if llm_used and fallback_used:
        return f"{fetch_engine}+{llm_label}+fallback"
    if llm_used:
        return f"{fetch_engine}+{llm_label}"
    if fallback_used:
        return f"{fetch_engine}+fallback-deterministic"
    return fetch_engine


def _is_disallowed_ip_literal(hostname: str) -> bool:
    try:
        ip = ipaddress.ip_address(hostname)
    except ValueError:
        return False
    return _is_non_public_ip(ip)


def _check_dns_targets(hostname: str) -> None:
    try:
        addr_info = socket.getaddrinfo(hostname, None)
    except socket.gaierror:
        # Leave DNS resolution failures to the HTTP fetcher / mock transport
        return

    for _family, _socktype, _proto, _canonname, sockaddr in addr_info:
        if not sockaddr:
            continue
        ip_str = str(sockaddr[0])
        try:
            ip = ipaddress.ip_address(ip_str)
        except ValueError:
            continue
        if _is_non_public_ip(ip):
            raise UnsafeUrlError(f"Host '{hostname}' resolved to disallowed IP address {ip_str}.")


def _is_non_public_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )
