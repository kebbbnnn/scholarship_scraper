"""Generic URL-driven scholarship source adapter and custom_sources.json persistence."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from pathlib import Path
from urllib.parse import urlparse

from pydantic import BaseModel, Field

from scholarship_scraper.connectors.base import (
    ScholarshipSourceAdapter,
    parse_structured_html_cards,
    parse_text_announcement,
)
from scholarship_scraper.models import (
    DiscoveredDocument,
    DocumentType,
    ExtractedScholarship,
    FetchedContent,
    ProviderType,
    SourceType,
)

DEFAULT_CUSTOM_SOURCES_PATH = Path("custom_sources.json")


class CustomSourceSpec(BaseModel):
    """Declarative specification for a user-configured scholarship provider URL."""

    url: str
    slug: str = ""
    provider_name: str = ""
    provider_type: ProviderType = ProviderType.FOUNDATION
    source_name: str = ""
    description: str = ""
    default_category: str = "general"
    max_pages: int | None = Field(default=None, ge=1)
    max_depth: int | None = Field(default=None, ge=0)
    requires_browser: bool = False
    enabled: bool = True

    def normalized(self) -> CustomSourceSpec:
        clean_url = self.url.strip()
        slug = sanitize_slug(self.slug) if self.slug.strip() else derive_slug_from_url(clean_url)
        provider_name = self.provider_name.strip()
        source_name = self.source_name.strip() or (
            f"{provider_name} Scholarships"
            if provider_name
            else f"{derive_display_name_from_url(clean_url)} Scholarships"
        )
        return self.model_copy(
            update={
                "url": clean_url,
                "slug": slug,
                "provider_name": provider_name,
                "source_name": source_name,
            }
        )


def sanitize_slug(raw_slug: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", raw_slug.strip().lower()).strip("-")
    if not slug:
        raise ValueError("Source slug must contain at least one letter or digit.")
    return slug


def derive_slug_from_url(url: str) -> str:
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower().removeprefix("www.")
    if not host:
        raise ValueError(f"Cannot derive slug from URL without hostname: {url}")
    return sanitize_slug(host)


def derive_display_name_from_url(url: str) -> str:
    slug = derive_slug_from_url(url)
    return " ".join(part.capitalize() for part in slug.split("-") if part)


def derive_origin_url(url: str) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}"
    return url.strip()


class DynamicSiteAdapter(ScholarshipSourceAdapter):
    """Generic ScholarshipSourceAdapter backed by any provider URL with deterministic fallback."""

    def __init__(self, spec: CustomSourceSpec) -> None:
        normalized = spec.normalized()
        explicit_provider_name = bool(normalized.provider_name)
        inferred_name = normalized.provider_name or derive_display_name_from_url(normalized.url)

        self.spec = normalized
        self.source_key = f"custom_{normalized.slug.replace('-', '_')}"
        self.source_name = normalized.source_name
        self.provider_name = inferred_name
        self.provider_slug = normalized.slug
        self.provider_type = normalized.provider_type
        self.provider_website = derive_origin_url(normalized.url)
        self.provider_description = (
            normalized.description.strip()
            or f"Dynamic scholarship source configured for {normalized.url}."
        )
        self.base_url = normalized.url
        self.source_type = SourceType.HTML
        self.requires_browser = normalized.requires_browser
        self.health_landmarks = ("scholarship", "grant", "program", "apply")
        self.default_category = normalized.default_category or "general"
        self.max_pages = normalized.max_pages
        self.max_depth = normalized.max_depth
        self.infer_provider_metadata = not explicit_provider_name

    @classmethod
    def from_url(
        cls,
        url: str,
        *,
        provider_name: str = "",
        provider_slug: str = "",
        provider_type: ProviderType = ProviderType.FOUNDATION,
        max_pages: int | None = None,
        max_depth: int | None = None,
        requires_browser: bool = False,
    ) -> DynamicSiteAdapter:
        spec = CustomSourceSpec(
            url=url,
            slug=provider_slug,
            provider_name=provider_name,
            provider_type=provider_type,
            max_pages=max_pages,
            max_depth=max_depth,
            requires_browser=requires_browser,
        )
        return cls(spec)

    def extract(
        self,
        document: DiscoveredDocument,
        content: FetchedContent,
    ) -> list[ExtractedScholarship]:
        """Deterministic fallback extraction when Ghost LLM is unavailable or rate-limited."""
        source_url = content.canonical_url or document.url
        if content.document_type == DocumentType.HTML and content.raw_html:
            cards = parse_structured_html_cards(
                html=content.raw_html,
                source_url=source_url,
                provider_name=self.provider_name,
                provider_slug=self.provider_slug,
                provider_type=self.provider_type,
                default_category=self.default_category,
            )
            if cards:
                return cards

        return parse_text_announcement(
            text=content.text_content,
            source_url=source_url,
            default_name=self.source_name,
            provider_name=self.provider_name,
            provider_slug=self.provider_slug,
            provider_type=self.provider_type,
            default_category=self.default_category,
        )


def load_custom_sources(path: Path) -> list[CustomSourceSpec]:
    """Load saved custom sources from JSON. Returns [] if the file does not exist."""
    if not path.is_file():
        return []
    raw_text = path.read_text(encoding="utf-8").strip()
    if not raw_text:
        return []
    parsed = json.loads(raw_text)
    if not isinstance(parsed, list):
        raise TypeError(f"Expected a JSON array in {path}.")
    return [CustomSourceSpec.model_validate(entry).normalized() for entry in parsed]


def save_custom_sources(path: Path, specs: Sequence[CustomSourceSpec]) -> None:
    """Persist custom sources to JSON with deterministic formatting."""
    path.parent.mkdir(parents=True, exist_ok=True)
    serialized = [
        spec.normalized().model_dump(mode="json", exclude_none=True)
        for spec in specs
    ]
    path.write_text(json.dumps(serialized, indent=2) + "\n", encoding="utf-8")


def upsert_custom_source(path: Path, spec: CustomSourceSpec) -> CustomSourceSpec:
    """Insert or update a custom source entry keyed by normalized slug."""
    normalized = spec.normalized()
    existing = load_custom_sources(path)
    updated: list[CustomSourceSpec] = []
    replaced = False
    for entry in existing:
        if entry.slug == normalized.slug:
            updated.append(normalized)
            replaced = True
        else:
            updated.append(entry)
    if not replaced:
        updated.append(normalized)
    save_custom_sources(path, updated)
    return normalized


def remove_custom_source(path: Path, slug_or_key: str) -> bool:
    """Remove a custom source by provider slug or adapter source_key."""
    target = slug_or_key.strip().lower()
    if not target:
        return False
    existing = load_custom_sources(path)
    remaining = [
        entry
        for entry in existing
        if entry.slug.lower() != target
        and f"custom_{entry.slug.replace('-', '_')}".lower() != target
    ]
    if len(remaining) == len(existing):
        return False
    save_custom_sources(path, remaining)
    return True
