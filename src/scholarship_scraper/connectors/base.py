"""Base protocol and deterministic HTML/PDF extraction helpers for scholarship connectors."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from datetime import date
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag

from scholarship_scraper.fetcher.tiered import TieredFetcher
from scholarship_scraper.models import (
    CycleStatus,
    DiscoveredDocument,
    DocumentType,
    ExtractedScholarship,
    FetchedContent,
    FetchStatus,
    ProviderType,
    SourceHealth,
    SourceType,
)
from scholarship_scraper.pipeline.normalizer import (
    extract_academic_cycle_name,
    parse_philippine_date,
)


class ScholarshipSourceAdapter(ABC):
    """Base interface for all Philippine scholarship source connectors."""

    source_key: str
    source_name: str
    provider_name: str
    provider_slug: str
    provider_type: ProviderType
    provider_website: str
    provider_description: str
    base_url: str
    source_type: SourceType = SourceType.HTML
    requires_browser: bool = False
    health_landmarks: tuple[str, ...] = ()
    default_category: str = "general"
    default_program_name: str = ""

    def discover(self, fetcher: TieredFetcher) -> list[DiscoveredDocument]:
        """Discover scholarship announcement documents from base_url."""
        fetched = fetcher.fetch(
            url=self.base_url,
            document_type=DocumentType.HTML,
            requires_browser=self.requires_browser,
        )
        documents = [
            DiscoveredDocument(
                url=self.base_url,
                title=self.source_name,
                document_type=DocumentType.HTML,
                requires_browser=self.requires_browser,
            )
        ]
        if fetched.status != FetchStatus.OK or not fetched.raw_html:
            return documents

        pdf_docs = discover_linked_pdfs(
            html=fetched.raw_html,
            base_url=fetched.canonical_url or self.base_url,
        )
        documents.extend(pdf_docs)
        return documents

    @abstractmethod
    def extract(
        self,
        document: DiscoveredDocument,
        content: FetchedContent,
    ) -> list[ExtractedScholarship]:
        """Extract one or more scholarship records from a fetched document."""

    def health_check(self, fetcher: TieredFetcher) -> SourceHealth:
        fetched = fetcher.fetch(
            url=self.base_url,
            document_type=DocumentType.HTML,
            requires_browser=self.requires_browser,
        )
        if fetched.status != FetchStatus.OK:
            return SourceHealth(
                source_key=self.source_key,
                is_healthy=False,
                status_code=fetched.status_code,
                landmarks_found=0,
                message=fetched.error_message or f"Fetch status: {fetched.status.value}",
            )

        haystack = f"{fetched.text_content}\n{fetched.raw_html}".lower()
        found = sum(1 for lm in self.health_landmarks if lm.lower() in haystack)
        is_healthy = found > 0 or not self.health_landmarks
        msg = (
            f"OK ({found}/{len(self.health_landmarks)} landmarks matched)"
            if is_healthy
            else f"Layout drift suspected: 0/{len(self.health_landmarks)} landmarks matched"
        )
        return SourceHealth(
            source_key=self.source_key,
            is_healthy=is_healthy,
            status_code=fetched.status_code,
            landmarks_found=found,
            message=msg,
        )


class HtmlScholarshipConnector(ScholarshipSourceAdapter):
    """Standard built-in connector using structured HTML card parsing with text/PDF fallback."""

    def extract(
        self,
        document: DiscoveredDocument,
        content: FetchedContent,
    ) -> list[ExtractedScholarship]:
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
            default_name=self.default_program_name or self.source_name,
            provider_name=self.provider_name,
            provider_slug=self.provider_slug,
            provider_type=self.provider_type,
            default_category=self.default_category,
        )


def discover_linked_pdfs(
    html: str,
    base_url: str,
    keywords: tuple[str, ...] = ("scholarship", "guideline", "memorandum", "application", "stufap", "tes", "grant"),
) -> list[DiscoveredDocument]:
    soup = BeautifulSoup(html, "html.parser")
    seen_urls: set[str] = set()
    discovered: list[DiscoveredDocument] = []

    for anchor in soup.find_all("a", href=True):
        href = str(anchor["href"]).strip()
        if not href.lower().endswith(".pdf"):
            continue
        full_url = urljoin(base_url, href)
        if full_url in seen_urls:
            continue
        link_text = anchor.get_text(" ", strip=True) or "Scholarship Guidelines PDF"
        combined = f"{link_text} {href}".lower()
        if any(kw in combined for kw in keywords):
            seen_urls.add(full_url)
            discovered.append(
                DiscoveredDocument(
                    url=full_url,
                    title=link_text,
                    document_type=DocumentType.PDF,
                    requires_browser=False,
                )
            )
    return discovered


def parse_structured_html_cards(
    html: str,
    source_url: str,
    provider_name: str,
    provider_slug: str,
    provider_type: ProviderType,
    default_category: str = "general",
) -> list[ExtractedScholarship]:
    """Parse structured HTML scholarship cards/articles/sections into ExtractedScholarship items."""
    if not html.strip():
        return []

    soup = BeautifulSoup(html, "html.parser")
    containers = soup.select(
        "[data-scholarship], .scholarship-card, .scholarship-item, .program-card, article.scholarship, section.scholarship-program"
    )
    if not containers:
        containers = _find_heading_sections(soup)

    scholarships: list[ExtractedScholarship] = []
    for container in containers:
        extracted = _extract_from_container(
            container=container,
            source_url=source_url,
            provider_name=provider_name,
            provider_slug=provider_slug,
            provider_type=provider_type,
            default_category=default_category,
        )
        if extracted is not None:
            scholarships.append(extracted)

    return scholarships


def parse_text_announcement(
    text: str,
    source_url: str,
    default_name: str,
    provider_name: str,
    provider_slug: str,
    provider_type: ProviderType,
    default_category: str = "general",
) -> list[ExtractedScholarship]:
    """Extract scholarship details from plain text or PDF content using deterministic section headers."""
    if not text.strip():
        return []

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    title = default_name
    for line in lines[:8]:
        if any(
            kw in line.lower()
            for kw in ("scholarship", "subsidy", "tulong dunong", "grant", "financial assistance", "fellowship")
        ) and 10 <= len(line) <= 130:
            title = line.strip(" :-•#")
            break

    eligibility: list[str] = []
    benefits: list[str] = []
    requirements: list[str] = []
    description_lines: list[str] = []
    app_start: date | None = None
    app_deadline: date | None = None

    active_section = "description"
    for line in lines:
        lower = line.lower()
        clean_bullet = line.lstrip("•-*–1234567890.) ").strip()

        if any(
            h in lower
            for h in ("deadline", "closing date", "application period", "submission until", "apply until")
        ):
            parsed_dates = _extract_all_dates(line)
            if len(parsed_dates) >= 2 and ("period" in lower or "from" in lower or "to" in lower):
                app_start = parsed_dates[0]
                app_deadline = parsed_dates[-1]
            elif parsed_dates:
                app_deadline = parsed_dates[-1]
        elif any(h in lower for h in ("opening date", "application opens", "application start")):
            parsed_dates = _extract_all_dates(line)
            if parsed_dates:
                app_start = parsed_dates[0]

        if re.match(r"^(?:eligibility|qualifications?|who may apply|who can apply)\b[:\s]*$", lower):
            active_section = "eligibility"
            continue
        if re.match(r"^(?:benefits?|privileges|financial assistance|grant coverage|allowances?)\b[:\s]*$", lower):
            active_section = "benefits"
            continue
        if re.match(r"^(?:requirements?|documentary requirements?|documents? needed)\b[:\s]*$", lower):
            active_section = "requirements"
            continue

        if active_section == "eligibility" and clean_bullet:
            eligibility.append(clean_bullet)
        elif active_section == "benefits" and clean_bullet:
            benefits.append(clean_bullet)
        elif active_section == "requirements" and clean_bullet:
            requirements.append(clean_bullet)
        else:
            if any(
                kw in lower
                for kw in ("filipino citizen", "minimum gwa", "general weighted average", "incoming freshman", "combined annual")
            ):
                eligibility.append(clean_bullet)
            elif any(
                kw in lower
                for kw in ("stipend", "tuition", "book allowance", "monthly allowance", "php ", "₱")
            ) and any(b in lower for b in ("allowance", "tuition", "stipend", "subsidy", "grant", "/month", "per semester")):
                benefits.append(clean_bullet)
            elif any(
                kw in lower
                for kw in ("birth certificate", "form 138", "report card", "transcript", "good moral", "certificate of indigency", "income tax return")
            ):
                requirements.append(clean_bullet)
            elif len(description_lines) < 4 and len(clean_bullet) > 25:
                description_lines.append(clean_bullet)

    if not eligibility and not benefits and not requirements and not app_deadline:
        return []

    description = " ".join(description_lines)[:600] or f"Official scholarship announcement from {provider_name}."
    cycle_name = extract_academic_cycle_name(text, fallback_year=app_deadline.year if app_deadline else None)

    return [
        ExtractedScholarship(
            name=title,
            provider_name=provider_name,
            provider_slug=provider_slug,
            provider_type=provider_type,
            description=description,
            program_category=default_category,
            cycle_name=cycle_name,
            raw_eligibility=eligibility,
            raw_benefits=benefits,
            raw_requirements=requirements,
            application_start=app_start,
            application_deadline=app_deadline,
            application_url=source_url,
            source_url=source_url,
            confidence=0.85 if app_deadline else 0.75,
        )
    ]


def _find_heading_sections(soup: BeautifulSoup) -> list[Tag]:
    sections: list[Tag] = []
    for heading in soup.find_all(["h2", "h3"]):
        title = heading.get_text(" ", strip=True)
        if any(
            kw in title.lower()
            for kw in ("scholarship", "subsidy", "tulong dunong", "grant", "program", "fellowship", "assistance")
        ):
            parent = heading.find_parent(["article", "section", "div"])
            if parent and parent not in sections:
                sections.append(parent)
    return sections


def _extract_from_container(
    container: Tag,
    source_url: str,
    provider_name: str,
    provider_slug: str,
    provider_type: ProviderType,
    default_category: str,
) -> ExtractedScholarship | None:
    heading = container.find(["h1", "h2", "h3", "h4", ".program-title", ".scholarship-title"])
    if heading is None:
        return None
    name = heading.get_text(" ", strip=True)
    if len(name) < 5:
        return None

    desc_el = container.select_one(".description, .summary, p")
    description = desc_el.get_text(" ", strip=True) if desc_el else ""

    eligibility = _extract_list_items(
        container,
        selectors=(".eligibility li", ".qualifications li", "[data-section='eligibility'] li"),
        heading_keywords=("eligibility", "qualification", "who can apply", "who may apply"),
    )
    benefits = _extract_list_items(
        container,
        selectors=(".benefits li", ".privileges li", "[data-section='benefits'] li"),
        heading_keywords=("benefit", "privilege", "allowance", "coverage", "financial assistance"),
    )
    requirements = _extract_list_items(
        container,
        selectors=(".requirements li", ".documents li", "[data-section='requirements'] li"),
        heading_keywords=("requirement", "document"),
    )

    container_text = container.get_text("\n", strip=True)
    app_start: date | None = None
    app_deadline: date | None = None

    start_el = container.select_one(".application-start, [data-application-start]")
    if start_el:
        raw_start = start_el.get("data-application-start") or start_el.get_text(" ", strip=True)
        app_start = parse_philippine_date(str(raw_start))

    deadline_el = container.select_one(".deadline, .application-deadline, [data-deadline]")
    if deadline_el:
        raw_deadline = deadline_el.get("data-deadline") or deadline_el.get_text(" ", strip=True)
        app_deadline = parse_philippine_date(str(raw_deadline))

    if app_deadline is None or app_start is None:
        for line in container_text.splitlines():
            lower = line.lower()
            if app_deadline is None and any(
                k in lower for k in ("deadline", "closing", "until", "ends on", "due date")
            ):
                app_deadline = parse_philippine_date(line)
            if app_start is None and any(
                k in lower for k in ("opening", "starts on", "application start", "opens on")
            ):
                app_start = parse_philippine_date(line)

    apply_link = container.select_one("a.apply-link, a[href*='apply'], a[href*='scholarship']")
    application_url = (
        urljoin(source_url, str(apply_link["href"]))
        if apply_link and apply_link.get("href")
        else source_url
    )

    status_el = container.select_one(".status, [data-status]")
    explicit_status = CycleStatus.UNVERIFIED
    if status_el:
        raw_status = (str(status_el.get("data-status") or status_el.get_text(" ", strip=True))).strip().lower()
        if raw_status in {"open", "active", "ongoing"}:
            explicit_status = CycleStatus.OPEN
        elif raw_status in {"upcoming", "soon"}:
            explicit_status = CycleStatus.UPCOMING
        elif raw_status in {"closed", "expired"}:
            explicit_status = CycleStatus.CLOSED

    if not eligibility and not benefits and not requirements and not description:
        return None

    cycle_name = extract_academic_cycle_name(
        container_text,
        fallback_year=app_deadline.year if app_deadline else None,
    )

    return ExtractedScholarship(
        name=name,
        provider_name=provider_name,
        provider_slug=provider_slug,
        provider_type=provider_type,
        description=description,
        program_category=default_category,
        cycle_name=cycle_name,
        raw_eligibility=eligibility,
        raw_benefits=benefits,
        raw_requirements=requirements,
        application_start=app_start,
        application_deadline=app_deadline,
        application_url=application_url,
        source_url=source_url,
        status=explicit_status,
        confidence=0.9 if (eligibility or benefits) and app_deadline else 0.78,
    )


def _extract_list_items(
    container: Tag,
    selectors: tuple[str, ...],
    heading_keywords: tuple[str, ...],
) -> list[str]:
    for selector in selectors:
        found = container.select(selector)
        if found:
            return [el.get_text(" ", strip=True) for el in found if el.get_text(" ", strip=True)]

    for heading in container.find_all(["h3", "h4", "h5", "strong", "b", "p"]):
        h_text = heading.get_text(" ", strip=True).lower()
        if len(h_text) <= 60 and any(kw in h_text for kw in heading_keywords):
            next_list = heading.find_next(["ul", "ol"])
            if next_list and container in next_list.parents:
                return [
                    li.get_text(" ", strip=True)
                    for li in next_list.find_all("li")
                    if li.get_text(" ", strip=True)
                ]
    return []


def _extract_all_dates(line: str) -> list[date]:
    results: list[date] = []
    patterns = [
        r"\b20\d{2}-\d{2}-\d{2}\b",
        r"\b[A-Za-z]{3,9}\.?\s+\d{1,2},?\s+20\d{2}\b",
        r"\b\d{1,2}\s+[A-Za-z]{3,9}\.?,?\s+20\d{2}\b",
    ]
    for pattern in patterns:
        for match in re.finditer(pattern, line):
            parsed = parse_philippine_date(match.group(0))
            if parsed and parsed not in results:
                results.append(parsed)
    return results
