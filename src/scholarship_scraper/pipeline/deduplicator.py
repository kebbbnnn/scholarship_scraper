"""3-layer scholarship deduplication: exact slug, canonical alias table, and rapidfuzz similarity."""

from __future__ import annotations

import re
from dataclasses import dataclass

from rapidfuzz import fuzz


@dataclass(frozen=True)
class ProgramCandidate:
    id: str
    provider_id: str
    name: str
    slug: str


CANONICAL_PROGRAM_ALIASES: dict[str, str] = {
    "dost sei undergraduate scholarship": "dost-sei-s-t-undergraduate-scholarship",
    "dost undergraduate scholarships": "dost-sei-s-t-undergraduate-scholarship",
    "dost s&t undergraduate scholarship": "dost-sei-s-t-undergraduate-scholarship",
    "science and technology undergraduate scholarship": "dost-sei-s-t-undergraduate-scholarship",
    "science and technology undergraduate scholarship program": "dost-sei-s-t-undergraduate-scholarship",
    "dost-sei s&t undergraduate scholarships": "dost-sei-s-t-undergraduate-scholarship",
    "ched merit scholarship program": "ched-merit-scholarship-program-cmsp",
    "ched merit scholarship": "ched-merit-scholarship-program-cmsp",
    "cmsp": "ched-merit-scholarship-program-cmsp",
    "ched stufaps merit scholarship": "ched-merit-scholarship-program-cmsp",
    "tertiary education subsidy": "unifast-tertiary-education-subsidy-tes",
    "unifast tes": "unifast-tertiary-education-subsidy-tes",
    "tertiary education subsidy tes": "unifast-tertiary-education-subsidy-tes",
    "tulong dunong program": "unifast-tulong-dunong-program-tdp",
    "ched tulong dunong program": "unifast-tulong-dunong-program-tdp",
    "unifast tdp": "unifast-tulong-dunong-program-tdp",
    "training for work scholarship program": "tesda-training-for-work-scholarship-program-twsp",
    "tesda twsp": "tesda-training-for-work-scholarship-program-twsp",
    "special training for employment program": "tesda-special-training-for-employment-program-step",
    "tesda step": "tesda-special-training-for-employment-program-step",
    "sm college scholarship": "sm-foundation-college-scholarship-program",
    "sm foundation college scholarship": "sm-foundation-college-scholarship-program",
    "sm college scholarship program": "sm-foundation-college-scholarship-program",
    "edukar scholarship program": "gensan-edukar-scholarship-program",
    "edukar scholarship": "gensan-edukar-scholarship-program",
    "edukar gensan scholarship program": "gensan-edukar-scholarship-program",
    "cmo aklat edukar scholarship program": "gensan-edukar-scholarship-program",
    "cmo aklat edukar gensan scholarship program": "gensan-edukar-scholarship-program",
}

FUZZY_MATCH_THRESHOLD = 88.0


def strip_cycle_markers(name: str) -> str:
    """Remove academic year and cycle suffixes from a program title."""
    cleaned = re.sub(
        r"\b(?:for\s+)?(?:AY|A\.Y\.|SY|S\.Y\.|Academic Year|School Year)?\s*20\d{2}\s*[-–/]\s*20\d{2}\b",
        " ",
        name,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\b202[4-9]\b", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -–:()")
    return cleaned


def normalize_program_key(name: str) -> str:
    stripped = strip_cycle_markers(name).lower()
    stripped = re.sub(r"[^a-z0-9&]+", " ", stripped)
    return re.sub(r"\s+", " ", stripped).strip()


def slugify_program_name(provider_slug: str, program_name: str) -> str:
    norm_key = normalize_program_key(program_name)
    if norm_key in CANONICAL_PROGRAM_ALIASES:
        return CANONICAL_PROGRAM_ALIASES[norm_key]

    without_parens = re.sub(r"\([^)]*\)", " ", strip_cycle_markers(program_name))
    norm_without_parens = re.sub(r"[^a-z0-9&]+", " ", without_parens.lower()).strip()
    norm_without_parens = re.sub(r"\s+", " ", norm_without_parens)
    if norm_without_parens in CANONICAL_PROGRAM_ALIASES:
        return CANONICAL_PROGRAM_ALIASES[norm_without_parens]

    raw_slug = re.sub(r"[^a-z0-9]+", "-", norm_key).strip("-")
    if not raw_slug.startswith(provider_slug):
        return f"{provider_slug}-{raw_slug}"
    return raw_slug


def find_matching_program(
    provider_id: str,
    provider_slug: str,
    program_name: str,
    existing_programs: list[ProgramCandidate],
    threshold: float = FUZZY_MATCH_THRESHOLD,
) -> ProgramCandidate | None:
    """Match an incoming program against existing programs for the same provider."""
    if not existing_programs:
        return None

    target_slug = slugify_program_name(provider_slug, program_name)
    target_norm = normalize_program_key(program_name)

    for candidate in existing_programs:
        if candidate.slug == target_slug:
            return candidate
        if normalize_program_key(candidate.name) == target_norm:
            return candidate

    best_candidate: ProgramCandidate | None = None
    best_score = 0.0

    for candidate in existing_programs:
        if candidate.provider_id != provider_id:
            continue
        candidate_norm = normalize_program_key(candidate.name)
        score = fuzz.token_set_ratio(target_norm, candidate_norm)
        if score >= threshold and score > best_score:
            best_score = score
            best_candidate = candidate

    return best_candidate
