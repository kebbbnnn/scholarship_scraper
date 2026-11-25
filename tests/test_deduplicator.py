"""Unit tests for 3-layer scholarship program deduplication."""

from scholarship_scraper.pipeline.deduplicator import (
    ProgramCandidate,
    find_matching_program,
    slugify_program_name,
    strip_cycle_markers,
)


def test_strip_cycle_markers_and_alias_slugs() -> None:
    assert strip_cycle_markers("DOST Undergraduate Scholarship AY 2026-2027") == "DOST Undergraduate Scholarship"
    slug_a = slugify_program_name("dost-sei", "DOST-SEI Undergraduate Scholarship 2026")
    slug_b = slugify_program_name("dost-sei", "Science and Technology Undergraduate Scholarship Program AY 2026-2027")
    assert slug_a == slug_b == "dost-sei-s-t-undergraduate-scholarship"


def test_find_matching_program_via_alias_and_fuzzy_similarity() -> None:
    existing = [
        ProgramCandidate(
            id="prog-1",
            provider_id="prov-dost",
            name="DOST-SEI S&T Undergraduate Scholarship",
            slug="dost-sei-s-t-undergraduate-scholarship",
        ),
        ProgramCandidate(
            id="prog-2",
            provider_id="prov-dost",
            name="Junior Level Science Scholarship (JLSS)",
            slug="dost-sei-junior-level-science-scholarship-jlss",
        ),
    ]

    alias_match = find_matching_program(
        provider_id="prov-dost",
        provider_slug="dost-sei",
        program_name="Science and Technology Undergraduate Scholarship Program 2027",
        existing_programs=existing,
    )
    assert alias_match is not None
    assert alias_match.id == "prog-1"

    fuzzy_match = find_matching_program(
        provider_id="prov-dost",
        provider_slug="dost-sei",
        program_name="DOST Junior Level Science Scholarships (JLSS) AY 2026-2027",
        existing_programs=existing,
    )
    assert fuzzy_match is not None
    assert fuzzy_match.id == "prog-2"

    distinct = find_matching_program(
        provider_id="prov-dost",
        provider_slug="dost-sei",
        program_name="ASTHRDP Graduate Science and Technology Fellowship",
        existing_programs=existing,
    )
    assert distinct is None
