"""Deterministic rules-based student eligibility matching engine."""

from __future__ import annotations

from typing import Any

from scholarship_scraper.models import (
    OverallMatchStatus,
    RuleEvaluationResult,
    RuleEvaluationStatus,
    RuleType,
    ScholarshipMatchResult,
    StudentProfile,
)


def evaluate_scholarship_match(
    scholarship_record: dict[str, Any],
    profile: StudentProfile,
) -> ScholarshipMatchResult:
    """Evaluate a stored scholarship cycle record against a StudentProfile."""
    rules = scholarship_record.get("eligibility_rules", [])
    evaluations: list[RuleEvaluationResult] = []
    explanations: list[str] = []

    for rule in rules:
        rule_type = str(rule.get("rule_type", ""))
        value = rule.get("value")
        evaluation = _evaluate_single_rule(rule_type, value, profile)
        evaluations.append(evaluation)
        explanations.append(evaluation.explanation)

    has_fail = any(r.status == RuleEvaluationStatus.FAIL for r in evaluations)
    has_unknown = any(r.status == RuleEvaluationStatus.UNKNOWN for r in evaluations)

    if has_fail:
        overall = OverallMatchStatus.INELIGIBLE
    elif has_unknown:
        overall = OverallMatchStatus.POTENTIAL_MATCH
    else:
        overall = OverallMatchStatus.ELIGIBLE_MATCH

    return ScholarshipMatchResult(
        cycle_id=str(scholarship_record.get("cycle_id", "")),
        program_name=str(scholarship_record.get("program_name", "")),
        provider_name=str(scholarship_record.get("provider_name", "")),
        cycle_name=str(scholarship_record.get("cycle_name", "")),
        overall_status=overall,
        results=evaluations,
        explanation=explanations,
    )


def match_student_profile(
    scholarships: list[dict[str, Any]],
    profile: StudentProfile,
    include_ineligible: bool = False,
) -> list[ScholarshipMatchResult]:
    results: list[ScholarshipMatchResult] = []
    for record in scholarships:
        match_res = evaluate_scholarship_match(record, profile)
        if not include_ineligible and match_res.overall_status == OverallMatchStatus.INELIGIBLE:
            continue
        results.append(match_res)

    priority = {
        OverallMatchStatus.ELIGIBLE_MATCH: 0,
        OverallMatchStatus.POTENTIAL_MATCH: 1,
        OverallMatchStatus.INELIGIBLE: 2,
    }
    results.sort(key=lambda r: priority[r.overall_status])
    return results


def _evaluate_single_rule(
    rule_type: str,
    expected_value: Any,
    profile: StudentProfile,
) -> RuleEvaluationResult:
    if rule_type == RuleType.CITIZENSHIP.value:
        if not profile.citizenship:
            return RuleEvaluationResult(
                rule_type=rule_type,
                status=RuleEvaluationStatus.UNKNOWN,
                explanation="Enter your citizenship to verify eligibility.",
            )
        if profile.citizenship.upper() == str(expected_value).upper():
            return RuleEvaluationResult(
                rule_type=rule_type,
                status=RuleEvaluationStatus.PASS,
                explanation="Your citizenship matches.",
            )
        return RuleEvaluationResult(
            rule_type=rule_type,
            status=RuleEvaluationStatus.FAIL,
            explanation=f"Requires {expected_value} citizenship.",
        )

    if rule_type == RuleType.MINIMUM_GWA.value:
        min_val = (
            float(expected_value.get("value", 0))
            if isinstance(expected_value, dict)
            else float(expected_value)
        )
        if profile.gwa is None:
            return RuleEvaluationResult(
                rule_type=rule_type,
                status=RuleEvaluationStatus.UNKNOWN,
                explanation=f"Enter your GWA to check against the minimum requirement ({min_val}%).",
            )
        if profile.gwa >= min_val:
            return RuleEvaluationResult(
                rule_type=rule_type,
                status=RuleEvaluationStatus.PASS,
                explanation=f"Your GWA ({profile.gwa}%) meets the minimum requirement ({min_val}%).",
            )
        return RuleEvaluationResult(
            rule_type=rule_type,
            status=RuleEvaluationStatus.FAIL,
            explanation=f"Your GWA ({profile.gwa}%) is below the minimum requirement ({min_val}%).",
        )

    if rule_type == RuleType.EDUCATION_LEVEL.value:
        allowed = [str(v).upper() for v in (expected_value if isinstance(expected_value, list) else [expected_value])]
        if profile.education_level is None:
            return RuleEvaluationResult(
                rule_type=rule_type,
                status=RuleEvaluationStatus.UNKNOWN,
                explanation="Specify your current education level to complete this check.",
            )
        if profile.education_level.value.upper() in allowed:
            return RuleEvaluationResult(
                rule_type=rule_type,
                status=RuleEvaluationStatus.PASS,
                explanation=f"Your education level ({profile.education_level.value}) matches.",
            )
        return RuleEvaluationResult(
            rule_type=rule_type,
            status=RuleEvaluationStatus.FAIL,
            explanation=f"Requires education level in {', '.join(allowed)}.",
        )

    if rule_type == RuleType.MAX_HOUSEHOLD_INCOME.value:
        ceiling = float(expected_value)
        if profile.annual_household_income is None:
            return RuleEvaluationResult(
                rule_type=rule_type,
                status=RuleEvaluationStatus.UNKNOWN,
                explanation=f"Provide household income bracket to check the PHP {ceiling:,.0f} ceiling.",
            )
        if profile.annual_household_income <= ceiling:
            return RuleEvaluationResult(
                rule_type=rule_type,
                status=RuleEvaluationStatus.PASS,
                explanation=f"Household income is within the PHP {ceiling:,.0f} ceiling.",
            )
        return RuleEvaluationResult(
            rule_type=rule_type,
            status=RuleEvaluationStatus.FAIL,
            explanation=f"Household income exceeds the PHP {ceiling:,.0f} ceiling.",
        )

    if rule_type == RuleType.ELIGIBLE_REGIONS.value:
        allowed_regions = [str(r).upper() for r in (expected_value if isinstance(expected_value, list) else [expected_value])]
        if "NATIONAL" in allowed_regions:
            return RuleEvaluationResult(
                rule_type=rule_type,
                status=RuleEvaluationStatus.PASS,
                explanation="Open to applicants nationwide.",
            )
        if not profile.region:
            return RuleEvaluationResult(
                rule_type=rule_type,
                status=RuleEvaluationStatus.UNKNOWN,
                explanation=f"Enter your region to verify geographic eligibility ({', '.join(allowed_regions)}).",
            )
        user_reg = profile.region.upper()
        if user_reg in allowed_regions or (
            "MINDANAO" in allowed_regions
            and user_reg in {"REGION_IX", "REGION_X", "REGION_XI", "REGION_XII", "SOCCSKSARGEN", "CARAGA", "BARMM", "MINDANAO"}
        ):
            return RuleEvaluationResult(
                rule_type=rule_type,
                status=RuleEvaluationStatus.PASS,
                explanation=f"Your region ({profile.region}) is eligible.",
            )
        return RuleEvaluationResult(
            rule_type=rule_type,
            status=RuleEvaluationStatus.FAIL,
            explanation=f"Restricted to regions: {', '.join(allowed_regions)}.",
        )

    if rule_type == RuleType.ELIGIBLE_COURSES.value:
        allowed_courses = [str(c).lower() for c in (expected_value if isinstance(expected_value, list) else [expected_value])]
        if not profile.preferred_course:
            return RuleEvaluationResult(
                rule_type=rule_type,
                status=RuleEvaluationStatus.UNKNOWN,
                explanation="Enter your preferred course to check course eligibility.",
            )
        pref_lower = profile.preferred_course.lower()
        stem_courses = {"computer science", "information technology", "engineering", "mathematics", "biology", "chemistry", "physics", "agriculture", "stem"}
        if any(c in pref_lower or pref_lower in c for c in allowed_courses) or (
            "stem" in allowed_courses and pref_lower in stem_courses
        ):
            return RuleEvaluationResult(
                rule_type=rule_type,
                status=RuleEvaluationStatus.PASS,
                explanation=f"Your preferred course ({profile.preferred_course}) is supported.",
            )
        return RuleEvaluationResult(
            rule_type=rule_type,
            status=RuleEvaluationStatus.FAIL,
            explanation=f"Course must be one of: {', '.join(expected_value)}.",
        )

    return RuleEvaluationResult(
        rule_type=rule_type,
        status=RuleEvaluationStatus.UNKNOWN,
        explanation="Additional requirement requires manual verification.",
    )
