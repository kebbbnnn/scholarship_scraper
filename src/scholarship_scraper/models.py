"""Domain models and contracts for Philippine scholarship scraping and matching."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


def generate_id() -> str:
    return str(uuid.uuid4())


def utc_now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


class ProviderType(StrEnum):
    GOVERNMENT = "government"
    UNIVERSITY = "university"
    FOUNDATION = "foundation"
    PRIVATE = "private"
    INTERNATIONAL = "international"


class SourceType(StrEnum):
    HTML = "html"
    PDF = "pdf"
    API = "api"
    RSS = "rss"


class DocumentType(StrEnum):
    HTML = "html"
    PDF = "pdf"
    DOCX = "docx"


class EducationLevel(StrEnum):
    SHS = "SHS"
    SHS_GRADUATE = "SHS_GRADUATE"
    UNDERGRADUATE = "UNDERGRADUATE"
    GRADUATE = "GRADUATE"
    VOCATIONAL = "VOCATIONAL"


class CycleStatus(StrEnum):
    UPCOMING = "upcoming"
    OPEN = "open"
    CLOSED = "closed"
    SUSPENDED = "suspended"
    UNVERIFIED = "unverified"


class VerificationStatus(StrEnum):
    UNVERIFIED = "unverified"
    PENDING = "pending"
    VERIFIED = "verified"
    REJECTED = "rejected"


class RuleOperator(StrEnum):
    EQ = "EQ"
    GTE = "GTE"
    LTE = "LTE"
    IN = "IN"
    BETWEEN = "BETWEEN"


class RuleType(StrEnum):
    CITIZENSHIP = "citizenship"
    MINIMUM_GWA = "minimum_gwa"
    EDUCATION_LEVEL = "education_level"
    MAX_HOUSEHOLD_INCOME = "max_household_income"
    ELIGIBLE_REGIONS = "eligible_regions"
    ELIGIBLE_COURSES = "eligible_courses"
    SPECIAL_QUALIFICATION = "special_qualification"


class FetchStatus(StrEnum):
    OK = "ok"
    NOT_MODIFIED = "not_modified"
    BLOCKED_CHALLENGE = "blocked_challenge"
    ERROR = "error"


class DiscoveredDocument(BaseModel):
    url: str
    title: str
    published_at: date | None = None
    document_type: DocumentType = DocumentType.HTML
    requires_browser: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)


class FetchedContent(BaseModel):
    url: str
    canonical_url: str
    status: FetchStatus
    status_code: int = 200
    document_type: DocumentType = DocumentType.HTML
    text_content: str = ""
    raw_html: str = ""
    content_hash: str = ""
    etag: str | None = None
    last_modified: str | None = None
    engine_used: str = "httpx"
    error_message: str | None = None


class ExtractedBenefit(BaseModel):
    benefit_type: str
    amount: float | None = None
    currency: str = "PHP"
    frequency: str = "per_semester"
    description: str
    is_estimated: bool = False


class ExtractedRequirement(BaseModel):
    name: str
    description: str
    is_required: bool = True
    document_type: str = "document"


class ExtractedEligibilityRule(BaseModel):
    rule_type: RuleType
    operator: RuleOperator
    value: Any
    is_mandatory: bool = True
    evidence: str


class ExtractedScholarship(BaseModel):
    name: str
    provider_name: str
    provider_slug: str
    provider_type: ProviderType = ProviderType.GOVERNMENT
    description: str = ""
    program_category: str = "general"
    cycle_name: str = "Current Cycle"
    education_levels: list[EducationLevel] = Field(default_factory=list)
    eligible_regions: list[str] = Field(default_factory=lambda: ["NATIONAL"])
    eligible_courses: list[str] = Field(default_factory=list)
    raw_eligibility: list[str] = Field(default_factory=list)
    raw_benefits: list[str] = Field(default_factory=list)
    raw_requirements: list[str] = Field(default_factory=list)
    structured_rules: list[ExtractedEligibilityRule] = Field(default_factory=list)
    structured_benefits: list[ExtractedBenefit] = Field(default_factory=list)
    structured_requirements: list[ExtractedRequirement] = Field(default_factory=list)
    application_start: date | None = None
    application_deadline: date | None = None
    application_url: str | None = None
    source_url: str
    announcement_date: date | None = None
    status: CycleStatus = CycleStatus.UNVERIFIED
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)


class SourceHealth(BaseModel):
    source_key: str
    is_healthy: bool
    status_code: int | None = None
    landmarks_found: int = 0
    message: str = ""
    checked_at: str = Field(default_factory=utc_now_iso)


class StudentProfile(BaseModel):
    citizenship: str = "FILIPINO"
    education_level: EducationLevel | None = None
    gwa: float | None = None
    region: str | None = None
    preferred_course: str | None = None
    annual_household_income: float | None = None


class RuleEvaluationStatus(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"


class OverallMatchStatus(StrEnum):
    ELIGIBLE_MATCH = "ELIGIBLE_MATCH"
    POTENTIAL_MATCH = "POTENTIAL_MATCH"
    INELIGIBLE = "INELIGIBLE"


class RuleEvaluationResult(BaseModel):
    rule_type: str
    status: RuleEvaluationStatus
    explanation: str


class ScholarshipMatchResult(BaseModel):
    cycle_id: str
    program_name: str
    provider_name: str
    cycle_name: str
    overall_status: OverallMatchStatus
    results: list[RuleEvaluationResult]
    explanation: list[str]
