"""Unit tests for deterministic Philippine scholarship normalization."""

from datetime import date

from scholarship_scraper.models import (
    CycleStatus,
    EducationLevel,
    ExtractedScholarship,
    ProviderType,
    RuleType,
)
from scholarship_scraper.pipeline.normalizer import (
    extract_academic_cycle_name,
    infer_courses,
    infer_education_levels,
    infer_regions,
    normalize_extracted_scholarship,
    parse_gwa_requirement,
    parse_philippine_date,
    parse_philippine_date_range,
    parse_php_amount,
)


def test_parse_philippine_dates() -> None:
    assert parse_philippine_date("Application Deadline: April 30, 2027") == date(2027, 4, 30)
    assert parse_philippine_date("Submission until 15 March 2027") == date(2027, 3, 15)
    assert parse_philippine_date("2027-06-15") == date(2027, 6, 15)
    assert parse_philippine_date("Walk-in applications on April 21–22, 2026") == date(2026, 4, 22)
    assert parse_philippine_date_range("April 21–22, 2026") == (date(2026, 4, 21), date(2026, 4, 22))
    assert parse_philippine_date("Rolling admissions") is None
    assert infer_regions("Must be a resident of General Santos City (GenSan).") == ["SOCCSKSARGEN"]


def test_parse_php_amount_and_gwa() -> None:
    assert parse_php_amount("Combined annual income must not exceed PHP 400,000") == 400000.0
    assert parse_php_amount("Monthly stipend of ₱8,000.00 per month") == 8000.0
    assert parse_gwa_requirement("General Weighted Average (GWA) of at least 90%") == {
        "value": 90.0,
        "scale": 100.0,
    }


def test_extract_academic_cycle_name() -> None:
    assert extract_academic_cycle_name("DOST Scholarship for AY 2026-2027") == "AY 2026-2027"
    assert extract_academic_cycle_name("TWSP 2027 Batch") == "2027 Cycle"


def test_normalize_extracted_scholarship_creates_structured_rules_and_benefits() -> None:
    raw = ExtractedScholarship(
        name="DOST-SEI Undergraduate Scholarship in SOCCSKSARGEN AY 2026-2027",
        provider_name="DOST-SEI",
        provider_slug="dost-sei",
        provider_type=ProviderType.GOVERNMENT,
        description="Regional STEM scholarship for incoming freshmen in SOCCSKSARGEN pursuing Computer Science.",
        raw_eligibility=[
            "Must be a Filipino citizen.",
            "Graduating Senior High School student with GWA of at least 90%.",
            "Combined annual household income not exceeding PHP 300,000.",
        ],
        raw_benefits=[
            "Tuition subsidy of PHP 40,000 per academic year.",
            "Monthly living stipend of PHP 8,000 per month.",
        ],
        raw_requirements=[
            "PSA Birth Certificate",
            "Form 138 Report Card",
        ],
        application_deadline=date(2027, 4, 30),
        source_url="https://sei.dost.gov.ph/",
    )

    normalized = normalize_extracted_scholarship(raw, reference_date=date(2026, 11, 22))
    assert normalized.cycle_name == "AY 2026-2027"
    assert normalized.status == CycleStatus.OPEN
    assert EducationLevel.SHS_GRADUATE in normalized.education_levels
    assert "SOCCSKSARGEN" in normalized.eligible_regions
    assert "Computer Science" in normalized.eligible_courses

    rule_types = {r.rule_type for r in normalized.structured_rules}
    assert RuleType.CITIZENSHIP in rule_types
    assert RuleType.MINIMUM_GWA in rule_types
    assert RuleType.MAX_HOUSEHOLD_INCOME in rule_types
    assert len(normalized.structured_benefits) == 2
    assert len(normalized.structured_requirements) == 2


def test_infer_levels_and_courses_respect_word_boundaries() -> None:
    # "undergraduate scholarship" must not trigger GRADUATE, and "system" / "higher education"
    # must not falsely trigger STEM or Education course restrictions.
    text = (
        "Higher education undergraduate scholarship across the university system "
        "providing educational assistance to tertiary education students."
    )
    assert infer_education_levels(text) == [EducationLevel.UNDERGRADUATE]
    assert infer_courses(text) == []

    # Explicit degree mentions still match cleanly.
    explicit = "Priority courses: Computer Science, STEM, Accountancy, and Education."
    assert infer_courses(explicit) == ["STEM", "Computer Science", "Education", "Accountancy"]
