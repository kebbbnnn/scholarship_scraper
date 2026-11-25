"""Application service layer for the ScholarshipPH web directory and matcher."""

from __future__ import annotations

import threading
import time
from collections import Counter
from dataclasses import dataclass
from typing import Any

from scholarship_scraper.db.repository import ScholarshipRepository
from scholarship_scraper.db.turso_client import (
    create_database_client,
    describe_database_backend,
)
from scholarship_scraper.models import (
    EducationLevel,
    OverallMatchStatus,
    StudentProfile,
    utc_now_iso,
)
from scholarship_scraper.pipeline.eligibility import match_student_profile

DEFAULT_CACHE_TTL_SECONDS = 60.0
MIN_GWA_SCORE = 0.0
MAX_GWA_SCORE = 100.0


@dataclass(frozen=True)
class ScholarshipSnapshot:
    scholarships: list[dict[str, Any]]
    sources: list[dict[str, Any]]
    stats: dict[str, int]
    fetched_at: str
    database_label: str


class ProfileValidationError(ValueError):
    """Raised when a student eligibility profile payload fails validation."""


class ScholarshipWebService:
    """Thread-safe read and eligibility-matching service over Turso or local SQLite."""

    def __init__(
        self,
        database_url: str,
        auth_token: str | None = None,
        cache_ttl_seconds: float = DEFAULT_CACHE_TTL_SECONDS,
        repository: ScholarshipRepository | None = None,
    ) -> None:
        self._database_url = database_url
        self._auth_token = auth_token
        self._cache_ttl_seconds = max(0.0, cache_ttl_seconds)
        self._injected_repo = repository
        self._lock = threading.Lock()
        self._snapshot: ScholarshipSnapshot | None = None
        self._snapshot_loaded_monotonic: float = 0.0

    @property
    def database_label(self) -> str:
        return describe_database_backend(self._database_url)

    def get_snapshot(self, force_refresh: bool = False) -> ScholarshipSnapshot:
        with self._lock:
            now_mono = time.monotonic()
            cache_valid = (
                not force_refresh
                and self._snapshot is not None
                and (now_mono - self._snapshot_loaded_monotonic) < self._cache_ttl_seconds
            )
            if cache_valid and self._snapshot is not None:
                return self._snapshot

            snapshot = self._fetch_snapshot_locked()
            self._snapshot = snapshot
            self._snapshot_loaded_monotonic = now_mono
            return snapshot

    def list_scholarships(
        self,
        query: str = "",
        provider_type: str = "",
        education_level: str = "",
        status: str = "",
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        snapshot = self.get_snapshot(force_refresh=force_refresh)
        filtered = _filter_scholarships(
            items=snapshot.scholarships,
            query=query,
            provider_type=provider_type,
            education_level=education_level,
            status=status,
        )
        return {
            "items": filtered,
            "total": len(snapshot.scholarships),
            "filtered_count": len(filtered),
            "fetched_at": snapshot.fetched_at,
            "database_label": snapshot.database_label,
        }

    def get_scholarship(self, cycle_id: str, force_refresh: bool = False) -> dict[str, Any] | None:
        snapshot = self.get_snapshot(force_refresh=force_refresh)
        for item in snapshot.scholarships:
            if str(item.get("cycle_id")) == cycle_id:
                return item
        return None

    def get_overview(self, force_refresh: bool = False) -> dict[str, Any]:
        snapshot = self.get_snapshot(force_refresh=force_refresh)
        status_counts = Counter(str(item.get("status", "unverified")) for item in snapshot.scholarships)
        provider_type_counts = Counter(
            str(item.get("provider_type", "other")) for item in snapshot.scholarships
        )
        deadlines = sorted(
            str(item["application_deadline"])
            for item in snapshot.scholarships
            if item.get("application_deadline") and item.get("status") in {"open", "upcoming"}
        )

        return {
            "stats": snapshot.stats,
            "summary": {
                "total_cycles": len(snapshot.scholarships),
                "open_cycles": status_counts.get("open", 0),
                "upcoming_cycles": status_counts.get("upcoming", 0),
                "closed_cycles": status_counts.get("closed", 0),
                "by_status": dict(status_counts),
                "by_provider_type": dict(provider_type_counts),
                "next_deadline": deadlines[0] if deadlines else None,
            },
            "fetched_at": snapshot.fetched_at,
            "database_label": snapshot.database_label,
        }

    def list_sources(self, force_refresh: bool = False) -> dict[str, Any]:
        snapshot = self.get_snapshot(force_refresh=force_refresh)
        return {
            "sources": snapshot.sources,
            "total": len(snapshot.sources),
            "fetched_at": snapshot.fetched_at,
            "database_label": snapshot.database_label,
        }

    def match_profile(self, payload: dict[str, Any]) -> dict[str, Any]:
        profile = parse_student_profile_payload(payload)
        snapshot = self.get_snapshot()
        matches = match_student_profile(
            scholarships=snapshot.scholarships,
            profile=profile,
            include_ineligible=True,
        )

        counts = Counter(m.overall_status.value for m in matches)
        serialized = [m.model_dump() for m in matches]
        return {
            "profile": profile.model_dump(),
            "counts": {
                "eligible": counts.get(OverallMatchStatus.ELIGIBLE_MATCH.value, 0),
                "potential": counts.get(OverallMatchStatus.POTENTIAL_MATCH.value, 0),
                "ineligible": counts.get(OverallMatchStatus.INELIGIBLE.value, 0),
            },
            "matches": serialized,
            "fetched_at": snapshot.fetched_at,
        }

    def _fetch_snapshot_locked(self) -> ScholarshipSnapshot:
        if self._injected_repo is not None:
            return self._read_from_repository(self._injected_repo)

        db_client = create_database_client(
            database_url=self._database_url,
            auth_token=self._auth_token,
        )
        try:
            repo = ScholarshipRepository(db_client)
            repo.initialize_schema()
            return self._read_from_repository(repo)
        finally:
            db_client.close()

    def _read_from_repository(self, repo: ScholarshipRepository) -> ScholarshipSnapshot:
        scholarships = repo.list_scholarships()
        sources = repo.list_sources_with_telemetry()
        stats = repo.get_stats()
        return ScholarshipSnapshot(
            scholarships=scholarships,
            sources=sources,
            stats=stats,
            fetched_at=utc_now_iso(),
            database_label=self.database_label,
        )


def parse_student_profile_payload(payload: dict[str, Any]) -> StudentProfile:
    """Validate and coerce an incoming JSON dict into a StudentProfile."""
    if not isinstance(payload, dict):
        raise ProfileValidationError("Request body must be a JSON object.")

    citizenship = str(payload.get("citizenship") or "FILIPINO").strip().upper()
    if not citizenship:
        citizenship = "FILIPINO"

    raw_level = str(payload.get("education_level") or "").strip().upper()
    education_level: EducationLevel | None = None
    if raw_level:
        try:
            education_level = EducationLevel(raw_level)
        except ValueError as exc:
            valid = ", ".join(e.value for e in EducationLevel)
            raise ProfileValidationError(
                f"Invalid education_level '{raw_level}'. Expected one of: {valid}."
            ) from exc

    gwa = _parse_optional_float(payload.get("gwa"), field_name="gwa")
    if gwa is not None and not (MIN_GWA_SCORE <= gwa <= MAX_GWA_SCORE):
        raise ProfileValidationError("GWA must be between 0 and 100.")

    income = _parse_optional_float(
        payload.get("annual_household_income"),
        field_name="annual_household_income",
    )
    if income is not None and income < 0:
        raise ProfileValidationError("Annual household income cannot be negative.")

    region = _clean_optional_text(payload.get("region"))
    preferred_course = _clean_optional_text(payload.get("preferred_course"))

    return StudentProfile(
        citizenship=citizenship,
        education_level=education_level,
        gwa=gwa,
        region=region,
        preferred_course=preferred_course,
        annual_household_income=income,
    )


def _parse_optional_float(raw: Any, field_name: str) -> float | None:
    if raw is None:
        return None
    if isinstance(raw, str):
        cleaned = raw.strip().replace(",", "")
        if not cleaned:
            return None
        raw = cleaned
    if isinstance(raw, bool):
        raise ProfileValidationError(f"Field '{field_name}' must be numeric.")
    try:
        return float(raw)
    except (TypeError, ValueError) as exc:
        raise ProfileValidationError(f"Field '{field_name}' must be a valid number.") from exc


def _clean_optional_text(raw: Any) -> str | None:
    if raw is None:
        return None
    cleaned = str(raw).strip()
    return cleaned or None


def _filter_scholarships(
    items: list[dict[str, Any]],
    query: str,
    provider_type: str,
    education_level: str,
    status: str,
) -> list[dict[str, Any]]:
    norm_provider = provider_type.strip().lower()
    norm_level = education_level.strip().upper()
    norm_status = status.strip().lower()
    query_terms = [term for term in query.strip().lower().split() if term]

    matched: list[dict[str, Any]] = []
    for item in items:
        if norm_provider and str(item.get("provider_type", "")).lower() != norm_provider:
            continue
        if norm_status and str(item.get("status", "")).lower() != norm_status:
            continue
        if norm_level:
            levels = [str(lvl).upper() for lvl in item.get("education_levels", [])]
            if norm_level not in levels:
                continue
        if query_terms and not _matches_query_terms(item, query_terms):
            continue
        matched.append(item)
    return matched


def _matches_query_terms(item: dict[str, Any], terms: list[str]) -> bool:
    searchable_parts = [
        str(item.get("program_name", "")),
        str(item.get("provider_name", "")),
        str(item.get("provider_slug", "")),
        str(item.get("provider_type", "")),
        str(item.get("description", "")),
        str(item.get("program_category", "")),
        str(item.get("cycle_name", "")),
        " ".join(str(c) for c in item.get("eligible_courses", [])),
        " ".join(str(r) for r in item.get("eligible_regions", [])),
        " ".join(str(lvl) for lvl in item.get("education_levels", [])),
        " ".join(str(b.get("description", "")) for b in item.get("benefits", [])),
        " ".join(str(r.get("name", "")) for r in item.get("requirements", [])),
    ]
    haystack = " ".join(searchable_parts).lower()
    return all(term in haystack for term in terms)
