"""Deterministic Philippine scholarship date, GWA, PHP currency, region, and rule normalizers."""

from __future__ import annotations

import re
from datetime import date, datetime

from scholarship_scraper.models import (
    CycleStatus,
    EducationLevel,
    ExtractedBenefit,
    ExtractedEligibilityRule,
    ExtractedRequirement,
    ExtractedScholarship,
    RuleOperator,
    RuleType,
)

MONTH_MAP = {
    "january": 1,
    "jan": 1,
    "february": 2,
    "feb": 2,
    "march": 3,
    "mar": 3,
    "april": 4,
    "apr": 4,
    "may": 5,
    "june": 6,
    "jun": 6,
    "july": 7,
    "jul": 7,
    "august": 8,
    "aug": 8,
    "september": 9,
    "sep": 9,
    "sept": 9,
    "october": 10,
    "oct": 10,
    "november": 11,
    "nov": 11,
    "december": 12,
    "dec": 12,
}

PHILIPPINE_REGIONS = {
    "ncr": "NCR",
    "national capital region": "NCR",
    "metro manila": "NCR",
    "car": "CAR",
    "cordillera": "CAR",
    "region i": "REGION_I",
    "region 1": "REGION_I",
    "ilocos": "REGION_I",
    "region ii": "REGION_II",
    "region 2": "REGION_II",
    "cagayan valley": "REGION_II",
    "region iii": "REGION_III",
    "region 3": "REGION_III",
    "central luzon": "REGION_III",
    "calabarzon": "REGION_IVA",
    "region iv-a": "REGION_IVA",
    "region 4a": "REGION_IVA",
    "mimaropa": "REGION_IVB",
    "region iv-b": "REGION_IVB",
    "region v": "REGION_V",
    "region 5": "REGION_V",
    "bicol": "REGION_V",
    "region vi": "REGION_VI",
    "region 6": "REGION_VI",
    "western visayas": "REGION_VI",
    "region vii": "REGION_VII",
    "region 7": "REGION_VII",
    "central visayas": "REGION_VII",
    "region viii": "REGION_VIII",
    "region 8": "REGION_VIII",
    "eastern visayas": "REGION_VIII",
    "region ix": "REGION_IX",
    "region 9": "REGION_IX",
    "zamboanga": "REGION_IX",
    "region x": "REGION_X",
    "region 10": "REGION_X",
    "northern mindanao": "REGION_X",
    "region xi": "REGION_XI",
    "region 11": "REGION_XI",
    "davao": "REGION_XI",
    "region xii": "REGION_XII",
    "region 12": "REGION_XII",
    "soccsksargen": "SOCCSKSARGEN",
    "general santos city": "SOCCSKSARGEN",
    "general santos": "SOCCSKSARGEN",
    "gensan": "SOCCSKSARGEN",
    "caraga": "CARAGA",
    "region xiii": "CARAGA",
    "barmm": "BARMM",
    "bangsamoro": "BARMM",
    "mindanao": "MINDANAO",
    "nationwide": "NATIONAL",
    "national": "NATIONAL",
}

COURSE_KEYWORDS = {
    "stem": "STEM",
    "science and technology": "STEM",
    "computer science": "Computer Science",
    "information technology": "Information Technology",
    "engineering": "Engineering",
    "agriculture": "Agriculture",
    "fisheries": "Fisheries",
    "forestry": "Forestry",
    "education": "Education",
    "teacher education": "Teacher Education",
    "nursing": "Nursing",
    "accountancy": "Accountancy",
    "mathematics": "Mathematics",
    "biology": "Biology",
    "chemistry": "Chemistry",
    "physics": "Physics",
    "technical-vocational": "Tech-Voc",
    "tvet": "Tech-Voc",
}


def parse_philippine_date_range(text: str) -> tuple[date | None, date | None]:
    """Parse single-month Philippine date ranges like 'April 21–22, 2026' or '21-22 April 2026'."""
    if not text:
        return None, None
    cleaned = text.strip()

    mdy_range = re.search(
        r"\b([A-Za-z]{3,9})\.?\s+(\d{1,2})\s*(?:[-–—]|to)\s*(\d{1,2}),?\s+(20\d{2})\b",
        cleaned,
        re.IGNORECASE,
    )
    if mdy_range:
        month_num = MONTH_MAP.get(mdy_range.group(1).lower())
        if month_num:
            year = int(mdy_range.group(4))
            try:
                start_dt = date(year, month_num, int(mdy_range.group(2)))
                end_dt = date(year, month_num, int(mdy_range.group(3)))
                return (start_dt, end_dt) if start_dt <= end_dt else (end_dt, start_dt)
            except ValueError:
                pass

    dmy_range = re.search(
        r"\b(\d{1,2})\s*(?:[-–—]|to)\s*(\d{1,2})\s+([A-Za-z]{3,9})\.?,?\s+(20\d{2})\b",
        cleaned,
        re.IGNORECASE,
    )
    if dmy_range:
        month_num = MONTH_MAP.get(dmy_range.group(3).lower())
        if month_num:
            year = int(dmy_range.group(4))
            try:
                start_dt = date(year, month_num, int(dmy_range.group(1)))
                end_dt = date(year, month_num, int(dmy_range.group(2)))
                return (start_dt, end_dt) if start_dt <= end_dt else (end_dt, start_dt)
            except ValueError:
                pass

    return None, None


def parse_philippine_date(text: str) -> date | None:
    """Parse common date formats found on Philippine scholarship announcements."""
    if not text:
        return None
    cleaned = text.strip()

    iso_match = re.search(r"\b(20\d{2})-(\d{2})-(\d{2})\b", cleaned)
    if iso_match:
        try:
            return date(
                int(iso_match.group(1)),
                int(iso_match.group(2)),
                int(iso_match.group(3)),
            )
        except ValueError:
            pass

    _range_start, range_end = parse_philippine_date_range(cleaned)
    if range_end is not None:
        return range_end

    mdy_match = re.search(
        r"\b([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(20\d{2})\b",
        cleaned,
    )
    if mdy_match:
        month_num = MONTH_MAP.get(mdy_match.group(1).lower())
        if month_num:
            try:
                return date(int(mdy_match.group(3)), month_num, int(mdy_match.group(2)))
            except ValueError:
                pass

    dmy_match = re.search(
        r"\b(\d{1,2})\s+([A-Za-z]{3,9})\.?,?\s+(20\d{2})\b",
        cleaned,
    )
    if dmy_match:
        month_num = MONTH_MAP.get(dmy_match.group(2).lower())
        if month_num:
            try:
                return date(int(dmy_match.group(3)), month_num, int(dmy_match.group(1)))
            except ValueError:
                pass

    slash_match = re.search(r"\b(\d{1,2})/(\d{1,2})/(20\d{2})\b", cleaned)
    if slash_match:
        try:
            return date(
                int(slash_match.group(3)),
                int(slash_match.group(1)),
                int(slash_match.group(2)),
            )
        except ValueError:
            pass

    return None


def extract_academic_cycle_name(text: str, fallback_year: int | None = None) -> str:
    """Extract academic year or cycle label (e.g. 'AY 2026-2027' or '2027 Cycle')."""
    ay_match = re.search(
        r"\b(?:AY|A\.Y\.|SY|S\.Y\.|Academic Year|School Year)?\s*(20\d{2})\s*[-–/]\s*(20\d{2})\b",
        text,
        re.IGNORECASE,
    )
    if ay_match:
        return f"AY {ay_match.group(1)}-{ay_match.group(2)}"

    year_match = re.search(r"\b(202[5-9])\b", text)
    if year_match:
        return f"{year_match.group(1)} Cycle"

    if fallback_year:
        return f"{fallback_year} Cycle"
    return "Current Cycle"


def parse_php_amount(text: str) -> float | None:
    """Extract numeric PHP amount from text like 'PHP 40,000.00', '₱8,000/month', 'P400,000'."""
    match = re.search(
        r"(?:PHP|Php|₱|P)\s*([0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]{1,2})?|[0-9]{4,}(?:\.[0-9]{1,2})?)",
        text,
    )
    if not match:
        return None
    raw_num = match.group(1).replace(",", "")
    try:
        return float(raw_num)
    except ValueError:
        return None


def parse_gwa_requirement(text: str) -> dict[str, float] | None:
    """Extract minimum GWA/GPA requirement from eligibility text."""
    pct_match = re.search(
        r"(?:GWA|general weighted average|average|grade)[^0-9%]{0,35}(\d{2}(?:\.\d+)?)\s*%",
        text,
        re.IGNORECASE,
    )
    if pct_match:
        return {"value": float(pct_match.group(1)), "scale": 100.0}

    pct_reverse = re.search(
        r"at least\s+(\d{2}(?:\.\d+)?)\s*%\s*(?:GWA|general weighted average|average)",
        text,
        re.IGNORECASE,
    )
    if pct_reverse:
        return {"value": float(pct_reverse.group(1)), "scale": 100.0}

    return None


def infer_education_levels(text: str) -> list[EducationLevel]:
    lower = text.lower()
    levels: list[EducationLevel] = []
    if any(
        kw in lower
        for kw in (
            "graduating senior high",
            "incoming freshman",
            "incoming first-year",
            "incoming college freshman",
            "grade 12 graduating",
            "shs graduate",
        )
    ):
        levels.append(EducationLevel.SHS_GRADUATE)
    if any(
        kw in lower
        for kw in (
            "undergraduate",
            "college student",
            "tertiary",
            "bachelor",
            "degree program",
        )
    ):
        levels.append(EducationLevel.UNDERGRADUATE)
    if any(
        re.search(rf"\b{re.escape(kw)}\b", lower)
        for kw in ("master's", "masters", "doctoral", "phd", "graduate scholarship", "postgraduate")
    ):
        levels.append(EducationLevel.GRADUATE)
    if any(kw in lower for kw in ("tesda", "tech-voc", "technical-vocational", "tvet", "vocational")):
        levels.append(EducationLevel.VOCATIONAL)
    if "senior high school" in lower and EducationLevel.SHS_GRADUATE not in levels:
        levels.append(EducationLevel.SHS)

    if not levels:
        levels.append(EducationLevel.UNDERGRADUATE)
    return levels


def infer_regions(text: str) -> list[str]:
    lower = text.lower()
    found: list[str] = []
    for phrase, code in PHILIPPINE_REGIONS.items():
        if re.search(rf"\b{re.escape(phrase)}\b", lower) and code not in found:
            found.append(code)
    if not found or "NATIONAL" in found:
        if len(found) > 1 and "NATIONAL" in found:
            found.remove("NATIONAL")
        elif not found:
            return ["NATIONAL"]
    return found


def infer_courses(text: str) -> list[str]:
    lower = text.lower()
    # Strip institutional phrases so "higher/tertiary education" is not misread as an Education major.
    course_scan_text = re.sub(r"\b(?:higher|tertiary|secondary|basic)\s+education\b", " ", lower)
    courses: list[str] = []
    for phrase, label in COURSE_KEYWORDS.items():
        if re.search(rf"\b{re.escape(phrase)}\b", course_scan_text) and label not in courses:
            courses.append(label)
    return courses


def extract_structured_rules(
    raw_eligibility: list[str],
    education_levels: list[EducationLevel],
    eligible_regions: list[str],
    eligible_courses: list[str],
) -> list[ExtractedEligibilityRule]:
    rules: list[ExtractedEligibilityRule] = []
    combined_text = " ".join(raw_eligibility)

    if re.search(r"\bfilipino\s+citizen", combined_text, re.IGNORECASE):
        matching_line = next(
            (line for line in raw_eligibility if "filipino" in line.lower()),
            "Must be a Filipino citizen.",
        )
        rules.append(
            ExtractedEligibilityRule(
                rule_type=RuleType.CITIZENSHIP,
                operator=RuleOperator.EQ,
                value="FILIPINO",
                is_mandatory=True,
                evidence=matching_line,
            )
        )

    for line in raw_eligibility:
        gwa_info = parse_gwa_requirement(line)
        if gwa_info:
            rules.append(
                ExtractedEligibilityRule(
                    rule_type=RuleType.MINIMUM_GWA,
                    operator=RuleOperator.GTE,
                    value=gwa_info,
                    is_mandatory=True,
                    evidence=line,
                )
            )
            break

    for line in raw_eligibility:
        lower = line.lower()
        if any(kw in lower for kw in ("income", "indigent", "combined annual", "household")):
            amount = parse_php_amount(line)
            if amount is not None:
                rules.append(
                    ExtractedEligibilityRule(
                        rule_type=RuleType.MAX_HOUSEHOLD_INCOME,
                        operator=RuleOperator.LTE,
                        value=amount,
                        is_mandatory=True,
                        evidence=line,
                    )
                )
                break

    if education_levels:
        rules.append(
            ExtractedEligibilityRule(
                rule_type=RuleType.EDUCATION_LEVEL,
                operator=RuleOperator.IN,
                value=[lvl.value for lvl in education_levels],
                is_mandatory=True,
                evidence=f"Eligible education levels: {', '.join(lvl.value for lvl in education_levels)}",
            )
        )

    if eligible_regions and eligible_regions != ["NATIONAL"]:
        rules.append(
            ExtractedEligibilityRule(
                rule_type=RuleType.ELIGIBLE_REGIONS,
                operator=RuleOperator.IN,
                value=eligible_regions,
                is_mandatory=True,
                evidence=f"Regional eligibility: {', '.join(eligible_regions)}",
            )
        )

    if eligible_courses:
        rules.append(
            ExtractedEligibilityRule(
                rule_type=RuleType.ELIGIBLE_COURSES,
                operator=RuleOperator.IN,
                value=eligible_courses,
                is_mandatory=True,
                evidence=f"Supported degree courses: {', '.join(eligible_courses)}",
            )
        )

    return rules


def extract_structured_benefits(raw_benefits: list[str]) -> list[ExtractedBenefit]:
    structured: list[ExtractedBenefit] = []
    for line in raw_benefits:
        lower = line.lower()
        amount = parse_php_amount(line)

        if "tuition" in lower:
            benefit_type = "tuition"
        elif any(w in lower for w in ("stipend", "living allowance", "monthly allowance", "subsistence")):
            benefit_type = "stipend"
        elif "book" in lower or "learning material" in lower or "connectivity" in lower:
            benefit_type = "book_and_connectivity_allowance"
        elif "thesis" in lower or "research" in lower:
            benefit_type = "thesis_allowance"
        elif "transportation" in lower or "travel" in lower:
            benefit_type = "transportation_allowance"
        elif "clothing" in lower or "uniform" in lower:
            benefit_type = "uniform_allowance"
        else:
            benefit_type = "general_grant"

        if "month" in lower:
            frequency = "monthly"
        elif "year" in lower or "annual" in lower or "academic year" in lower:
            frequency = "per_year"
        elif "one-time" in lower or "graduation" in lower or "thesis" in lower:
            frequency = "one_time"
        else:
            frequency = "per_semester"

        structured.append(
            ExtractedBenefit(
                benefit_type=benefit_type,
                amount=amount,
                currency="PHP",
                frequency=frequency,
                description=line.strip(),
                is_estimated=False,
            )
        )
    return structured


def extract_structured_requirements(raw_requirements: list[str]) -> list[ExtractedRequirement]:
    structured: list[ExtractedRequirement] = []
    for line in raw_requirements:
        lower = line.lower()
        if any(w in lower for w in ("birth certificate", "psa", "nso")):
            doc_type = "birth_certificate"
            name = "PSA Birth Certificate"
        elif any(w in lower for w in ("form 138", "report card", "transcript", "tor", "grades")):
            doc_type = "academic_record"
            name = "Report Card / Transcript of Records"
        elif any(w in lower for w in ("income", "itr", "indigency", "bir", "tax")):
            doc_type = "proof_of_income"
            name = "Proof of Income / ITR / Certificate of Indigency"
        elif "good moral" in lower:
            doc_type = "good_moral"
            name = "Certificate of Good Moral Character"
        elif re.search(r"\bid\b", lower) or "picture" in lower or "photo" in lower:
            doc_type = "identification"
            name = "ID Photos / Valid Identification"
        else:
            doc_type = "application_document"
            name = line.strip()[:80]

        structured.append(
            ExtractedRequirement(
                name=name,
                description=line.strip(),
                is_required="optional" not in lower,
                document_type=doc_type,
            )
        )
    return structured


def determine_cycle_status(
    application_start: date | None,
    application_deadline: date | None,
    explicit_status: CycleStatus | None = None,
    reference_date: date | None = None,
) -> CycleStatus:
    """Determine cycle status without guessing when dates are unknown."""
    if explicit_status and explicit_status != CycleStatus.UNVERIFIED:
        return explicit_status

    today = reference_date or datetime.now().date()
    if application_start and application_start > today:
        return CycleStatus.UPCOMING
    if application_deadline:
        if application_deadline >= today:
            return CycleStatus.OPEN
        return CycleStatus.CLOSED
    if application_start and application_start <= today:
        return CycleStatus.OPEN
    return CycleStatus.UNVERIFIED


def normalize_extracted_scholarship(
    raw: ExtractedScholarship,
    reference_date: date | None = None,
) -> ExtractedScholarship:
    """Enrich an ExtractedScholarship with normalized levels, regions, courses, rules, benefits, and status."""
    context_text = " ".join(
        [
            raw.name,
            raw.description,
            " ".join(raw.raw_eligibility),
            " ".join(raw.raw_benefits),
        ]
    )

    education_levels = raw.education_levels or infer_education_levels(context_text)
    eligible_regions = (
        raw.eligible_regions
        if raw.eligible_regions and raw.eligible_regions != ["NATIONAL"]
        else infer_regions(context_text)
    )
    eligible_courses = raw.eligible_courses or infer_courses(context_text)

    structured_rules = raw.structured_rules or extract_structured_rules(
        raw_eligibility=raw.raw_eligibility,
        education_levels=education_levels,
        eligible_regions=eligible_regions,
        eligible_courses=eligible_courses,
    )
    structured_benefits = raw.structured_benefits or extract_structured_benefits(raw.raw_benefits)
    structured_requirements = raw.structured_requirements or extract_structured_requirements(
        raw.raw_requirements
    )

    cycle_name = raw.cycle_name
    if not cycle_name or cycle_name == "Current Cycle":
        fallback_year = (
            raw.application_deadline.year
            if raw.application_deadline
            else (raw.application_start.year if raw.application_start else None)
        )
        cycle_name = extract_academic_cycle_name(
            f"{raw.name} {raw.description}",
            fallback_year=fallback_year,
        )

    status = determine_cycle_status(
        application_start=raw.application_start,
        application_deadline=raw.application_deadline,
        explicit_status=raw.status,
        reference_date=reference_date,
    )

    confidence = raw.confidence
    if raw.application_deadline is None and confidence > 0.78:
        confidence = 0.75

    return raw.model_copy(
        update={
            "cycle_name": cycle_name,
            "education_levels": education_levels,
            "eligible_regions": eligible_regions,
            "eligible_courses": eligible_courses,
            "structured_rules": structured_rules,
            "structured_benefits": structured_benefits,
            "structured_requirements": structured_requirements,
            "status": status,
            "confidence": round(confidence, 2),
        }
    )
