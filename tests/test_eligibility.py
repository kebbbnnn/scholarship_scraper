"""Unit tests for the deterministic student eligibility matching engine."""

from scholarship_scraper.models import (
    EducationLevel,
    OverallMatchStatus,
    RuleEvaluationStatus,
    StudentProfile,
)
from scholarship_scraper.pipeline.eligibility import evaluate_scholarship_match

SAMPLE_RECORD = {
    "cycle_id": "cycle-123",
    "program_name": "SM Foundation College Scholarship Program",
    "provider_name": "SM Foundation",
    "cycle_name": "AY 2026-2027",
    "eligibility_rules": [
        {"rule_type": "citizenship", "operator": "EQ", "value": "FILIPINO"},
        {"rule_type": "minimum_gwa", "operator": "GTE", "value": {"value": 92.0, "scale": 100.0}},
        {"rule_type": "education_level", "operator": "IN", "value": ["SHS_GRADUATE"]},
        {"rule_type": "max_household_income", "operator": "LTE", "value": 250000.0},
        {"rule_type": "eligible_courses", "operator": "IN", "value": ["Computer Science", "Engineering"]},
    ],
}


def test_eligible_match_when_all_rules_pass() -> None:
    profile = StudentProfile(
        citizenship="FILIPINO",
        education_level=EducationLevel.SHS_GRADUATE,
        gwa=94.5,
        preferred_course="Computer Science",
        annual_household_income=180000.0,
    )
    result = evaluate_scholarship_match(SAMPLE_RECORD, profile)
    assert result.overall_status == OverallMatchStatus.ELIGIBLE_MATCH
    assert all(r.status == RuleEvaluationStatus.PASS for r in result.results)


def test_potential_match_when_some_profile_fields_are_unknown() -> None:
    profile = StudentProfile(
        citizenship="FILIPINO",
        education_level=EducationLevel.SHS_GRADUATE,
        gwa=None,
        preferred_course="Computer Science",
        annual_household_income=None,
    )
    result = evaluate_scholarship_match(SAMPLE_RECORD, profile)
    assert result.overall_status == OverallMatchStatus.POTENTIAL_MATCH


def test_ineligible_when_mandatory_rule_fails() -> None:
    profile = StudentProfile(
        citizenship="FILIPINO",
        education_level=EducationLevel.SHS_GRADUATE,
        gwa=88.0,
        preferred_course="Computer Science",
        annual_household_income=180000.0,
    )
    result = evaluate_scholarship_match(SAMPLE_RECORD, profile)
    assert result.overall_status == OverallMatchStatus.INELIGIBLE
