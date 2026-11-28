"""CMO-Aklat / EduKAR General Santos City (LGU GenSan) Facebook Page source connector."""

from __future__ import annotations

import re
from datetime import date

from bs4 import BeautifulSoup

from scholarship_scraper.connectors.base import (
    HtmlScholarshipConnector,
    parse_structured_html_cards,
    parse_text_announcement,
)
from scholarship_scraper.fetcher.facebook import normalize_facebook_text
from scholarship_scraper.fetcher.tiered import TieredFetcher
from scholarship_scraper.models import (
    DiscoveredDocument,
    DocumentType,
    ExtractedScholarship,
    FetchedContent,
    ProviderType,
    SourceType,
)
from scholarship_scraper.pipeline.normalizer import (
    extract_academic_cycle_name,
    parse_philippine_date,
    parse_philippine_date_range,
)

_BULLET_PREFIX_RE = re.compile(r"^(?:[📍📌✅✔🔹🔸•●▪▫\-–—*]+|\d+[.)])\s*")
_EXTERNAL_APPLICATION_URL_RE = re.compile(
    r"https?://(?:forms\.gle|docs\.google\.com/forms|bit\.ly|tinyurl\.com)/[^\s<>\"')]+",
    re.IGNORECASE,
)


class GensanEdukarConnector(HtmlScholarshipConnector):
    """Official CMO-Aklat / EduKAR GenSan scholarship provider backed by invisible-playwright."""

    source_key = "gensan_edukar"
    source_name = "CMO-Aklat / EduKAR GenSan Scholarship Program"
    provider_name = "City Mayor's Office - AKLAT / EduKAR GenSan"
    provider_slug = "gensan-edukar"
    provider_type = ProviderType.GOVERNMENT
    provider_website = "https://www.facebook.com/people/CMO-AklatEdukar-Gensan/61557039060431/"
    provider_description = (
        "Local government scholarship administered by the City Mayor's Office - AKLAT (EduKAR) "
        "of General Santos City (SOCCSKSARGEN), providing semestral tuition fee subsidies and "
        "monthly stipends to qualified General Santos City college students."
    )
    base_url = "https://www.facebook.com/people/CMO-AklatEdukar-Gensan/61557039060431/"
    source_type = SourceType.HTML
    requires_browser = True
    max_pages = 1
    max_depth = 0
    health_landmarks = ("edukar", "aklat", "gensan", "general santos", "scholarship")
    default_category = "lgu_scholarship"
    default_program_name = "EduKAR Scholarship Program"

    def discover(self, fetcher: TieredFetcher) -> list[DiscoveredDocument]:
        """Return the public Facebook Page directly without a redundant pre-fetch."""
        _ = fetcher
        return [
            DiscoveredDocument(
                url=self.base_url,
                title=self.source_name,
                document_type=DocumentType.HTML,
                requires_browser=self.requires_browser,
            )
        ]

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

            fb_scholarships = self._extract_from_facebook_posts(
                raw_html=content.raw_html,
                source_url=source_url,
            )
            if fb_scholarships:
                return fb_scholarships

        return parse_text_announcement(
            text=normalize_facebook_text(content.text_content),
            source_url=source_url,
            default_name=self.default_program_name or self.source_name,
            provider_name=self.provider_name,
            provider_slug=self.provider_slug,
            provider_type=self.provider_type,
            default_category=self.default_category,
        )

    def _extract_from_facebook_posts(
        self,
        *,
        raw_html: str,
        source_url: str,
    ) -> list[ExtractedScholarship]:
        soup = BeautifulSoup(raw_html, "html.parser")
        post_articles = soup.select("article.facebook-post")
        if not post_articles:
            return []

        cycles: dict[str, dict[str, object]] = {}
        for article in post_articles:
            post_text = normalize_facebook_text(article.get_text("\n", strip=True))
            if not _is_edukar_program_announcement(post_text):
                continue

            published_raw = str(article.get("data-published") or "").strip()
            published_date = parse_philippine_date(published_raw) if published_raw else None
            post_url = str(article.get("data-post-url") or "").strip() or source_url

            parsed = _parse_facebook_announcement_post(
                post_text=post_text,
                published_date=published_date,
                post_url=post_url,
            )
            if parsed is None:
                continue

            cycle_name = str(parsed["cycle_name"])
            bucket = cycles.setdefault(
                cycle_name,
                {
                    "description_parts": [],
                    "eligibility": [],
                    "benefits": [],
                    "requirements": [],
                    "application_start": None,
                    "application_deadline": None,
                    "announcement_date": None,
                    "application_url": None,
                    "source_url": post_url,
                },
            )
            _merge_post_into_cycle(bucket, parsed)

        results: list[ExtractedScholarship] = []
        for cycle_name, data in cycles.items():
            eligibility = list(data["eligibility"])  # type: ignore[arg-type]
            benefits = list(data["benefits"])  # type: ignore[arg-type]
            requirements = list(data["requirements"])  # type: ignore[arg-type]
            description_parts = list(data["description_parts"])  # type: ignore[arg-type]
            app_start: date | None = data["application_start"]  # type: ignore[assignment]
            app_deadline: date | None = data["application_deadline"]  # type: ignore[assignment]
            announcement_date: date | None = data["announcement_date"]  # type: ignore[assignment]
            app_url: str | None = data["application_url"]  # type: ignore[assignment]
            cycle_source_url: str = str(data["source_url"] or source_url)

            if not (eligibility or benefits or requirements or app_deadline):
                continue

            description = " ".join(description_parts)[:600] or (
                "Official EduKAR Scholarship Program announcement from the City Mayor's Office - "
                "AKLAT (General Santos City, SOCCSKSARGEN)."
            )
            results.append(
                ExtractedScholarship(
                    name=f"{self.default_program_name} {cycle_name}"
                    if cycle_name != "Current Cycle"
                    else self.default_program_name,
                    provider_name=self.provider_name,
                    provider_slug=self.provider_slug,
                    provider_type=self.provider_type,
                    description=description,
                    program_category=self.default_category,
                    cycle_name=cycle_name,
                    eligible_regions=["SOCCSKSARGEN"],
                    raw_eligibility=eligibility,
                    raw_benefits=benefits,
                    raw_requirements=requirements,
                    application_start=app_start,
                    application_deadline=app_deadline,
                    application_url=app_url or cycle_source_url,
                    source_url=cycle_source_url,
                    announcement_date=announcement_date,
                    confidence=0.86 if (benefits and eligibility and app_deadline) else 0.78,
                )
            )
        return results


def _is_edukar_program_announcement(text: str) -> bool:
    lower = text.lower()
    has_program_signal = any(
        kw in lower
        for kw in (
            "edukar scholarship",
            "edukar benefits",
            "who is eligible",
            "online registration",
            "walk-in application",
        )
    )
    has_detail_signal = any(
        kw in lower
        for kw in ("tuition", "stipend", "allowance", "eligible", "application", "registration", "forms.gle")
    )
    return has_program_signal and has_detail_signal


def _parse_facebook_announcement_post(
    *,
    post_text: str,
    published_date: date | None,
    post_url: str,
) -> dict[str, object] | None:
    lines = [line.strip() for line in post_text.splitlines() if line.strip()]
    if not lines:
        return None

    eligibility: list[str] = []
    benefits: list[str] = []
    requirements: list[str] = []
    description_parts: list[str] = []
    app_start: date | None = None
    app_deadline: date | None = None

    url_match = _EXTERNAL_APPLICATION_URL_RE.search(post_text)
    application_url = url_match.group(0).rstrip(".,);") if url_match else None

    active_section = "intro"
    for line in lines:
        if re.fullmatch(r"20\d{2}-\d{2}-\d{2}", line):
            continue

        lower = line.lower()
        clean_item = _BULLET_PREFIX_RE.sub("", line).strip()
        if not clean_item:
            continue

        if any(
            kw in lower
            for kw in (
                "accepted on",
                "deadline",
                "closing date",
                "submit",
                "submission",
                "application period",
                "walk-in applications",
                "april",
                "may",
                "june",
                "july",
                "august",
                "september",
                "october",
                "november",
                "december",
                "january",
                "february",
                "march",
            )
        ):
            r_start, r_end = parse_philippine_date_range(clean_item)
            if r_start and r_end and not any(ex in lower for ex in ("examination", "exam", "thanksgiving")):
                app_start = app_start or r_start
                app_deadline = max(app_deadline, r_end) if app_deadline else r_end
            elif any(kw in lower for kw in ("deadline", "accepted on", "closing", "until")) and not any(
                ex in lower for ex in ("examination", "exam")
            ):
                single_dt = parse_philippine_date(clean_item)
                if single_dt:
                    app_deadline = max(app_deadline, single_dt) if app_deadline else single_dt

        if re.match(r"^(?:edukar\s+)?benefits?\s*:?$", lower):
            active_section = "benefits"
            continue
        if re.match(r"^(?:who\s+(?:is|are)\s+eligible|eligibility|qualifications?)\s*:?$", lower):
            active_section = "eligibility"
            continue
        if re.match(r"^(?:documentary\s+)?requirements?\s*:?$", lower):
            active_section = "requirements"
            continue
        if re.match(r"^important\s+reminders?\s*:?$", lower):
            active_section = "reminders"
            continue

        if active_section == "benefits":
            benefits.append(clean_item)
        elif active_section == "eligibility":
            eligibility.append(clean_item)
        elif active_section == "requirements":
            requirements.append(clean_item)
        elif active_section == "reminders":
            if any(
                kw in lower
                for kw in ("incoming", "college students", "residents of", "eligible", "only residents")
            ):
                eligibility.append(clean_item)
            elif any(kw in lower for kw in ("application form", "documentary requirements", "id picture")):
                requirements.append(clean_item)
        else:
            if any(kw in lower for kw in ("application form", "passport-size id")):
                requirements.append(clean_item)
            elif len(description_parts) < 3 and len(clean_item) >= 24 and not lower.startswith("http"):
                description_parts.append(clean_item)

    if not (benefits or eligibility or requirements or application_url):
        return None

    fallback_year = (
        app_deadline.year
        if app_deadline
        else (published_date.year if published_date else None)
    )
    cycle_name = extract_academic_cycle_name(post_text, fallback_year=fallback_year)
    return {
        "cycle_name": cycle_name,
        "description_parts": description_parts,
        "eligibility": eligibility,
        "benefits": benefits,
        "requirements": requirements,
        "application_start": app_start,
        "application_deadline": app_deadline,
        "announcement_date": published_date,
        "application_url": application_url,
        "source_url": post_url,
    }


def _merge_post_into_cycle(bucket: dict[str, object], incoming: dict[str, object]) -> None:
    for list_key in ("description_parts", "eligibility", "benefits", "requirements"):
        target_list: list[str] = bucket[list_key]  # type: ignore[assignment]
        existing_lower = {item.lower() for item in target_list}
        for entry in incoming[list_key]:  # type: ignore[attr-defined]
            if entry.lower() not in existing_lower:
                existing_lower.add(entry.lower())
                target_list.append(entry)

    inc_start: date | None = incoming["application_start"]  # type: ignore[assignment]
    cur_start: date | None = bucket["application_start"]  # type: ignore[assignment]
    if inc_start is not None:
        bucket["application_start"] = min(cur_start, inc_start) if cur_start else inc_start

    inc_deadline: date | None = incoming["application_deadline"]  # type: ignore[assignment]
    cur_deadline: date | None = bucket["application_deadline"]  # type: ignore[assignment]
    if inc_deadline is not None:
        bucket["application_deadline"] = max(cur_deadline, inc_deadline) if cur_deadline else inc_deadline

    inc_announced: date | None = incoming["announcement_date"]  # type: ignore[assignment]
    cur_announced: date | None = bucket["announcement_date"]  # type: ignore[assignment]
    if inc_announced is not None:
        bucket["announcement_date"] = max(cur_announced, inc_announced) if cur_announced else inc_announced

    if not bucket["application_url"] and incoming["application_url"]:
        bucket["application_url"] = incoming["application_url"]
