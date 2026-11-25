"""Markdown summary formatters for CI logs and GitHub Actions Job Summaries."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path

from scholarship_scraper.models import SourceHealth
from scholarship_scraper.pipeline.runner import SourceRunSummary

MAX_CELL_TEXT_LENGTH = 120


def format_scrape_summary_markdown(
    summaries: Sequence[SourceRunSummary],
    database_label: str,
    mode: str = "live",
) -> str:
    """Format scraper run summaries as a GitHub-Flavored Markdown table."""
    completed = sum(1 for item in summaries if item.status == "completed")
    blocked = sum(1 for item in summaries if item.status == "blocked_challenge")
    failed = sum(1 for item in summaries if item.status == "failed")
    total_upserted = sum(item.scholarships_upserted for item in summaries)
    total_skipped = sum(item.duplicates_skipped for item in summaries)

    lines = [
        "### Scholarship Scrape Summary",
        "",
        (
            f"- **Mode:** `{mode}` | **Backend:** `{database_label}` | "
            f"**Sources:** {len(summaries)} "
            f"({completed} completed, {blocked} blocked, {failed} failed)"
        ),
        f"- **Scholarships upserted:** {total_upserted} | **Unchanged/skipped:** {total_skipped}",
        "",
        "| Source | Status | Engine | Discovered | Extracted | Upserted | Skipped | Details |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for item in summaries:
        details = _sanitize_cell(item.error_message or "-")
        lines.append(
            f"| `{item.adapter_key}` | `{item.status}` | `{item.engine_used}` | "
            f"{item.documents_discovered} | {item.documents_extracted} | "
            f"{item.scholarships_upserted} | {item.duplicates_skipped} | {details} |"
        )
    lines.append("")
    return "\n".join(lines)


def format_health_summary_markdown(
    checks: Sequence[SourceHealth],
    database_label: str,
) -> str:
    """Format source health checks as a GitHub-Flavored Markdown table."""
    healthy_count = sum(1 for item in checks if item.is_healthy)
    lines = [
        "### Source Health Check Summary",
        "",
        (
            f"- **Backend:** `{database_label}` | "
            f"**Healthy:** {healthy_count}/{len(checks)}"
        ),
        "",
        "| Source | Healthy | HTTP Status | Landmarks | Message |",
        "| --- | --- | ---: | ---: | --- |",
    ]
    for item in checks:
        status_label = "PASS" if item.is_healthy else "FAIL"
        status_code = str(item.status_code) if item.status_code is not None else "-"
        lines.append(
            f"| `{item.source_key}` | `{status_label}` | {status_code} | "
            f"{item.landmarks_found} | {_sanitize_cell(item.message)} |"
        )
    lines.append("")
    return "\n".join(lines)


def format_stats_summary_markdown(
    stats: Mapping[str, int],
    database_label: str,
) -> str:
    """Format database table statistics as a GitHub-Flavored Markdown table."""
    lines = [
        "### Database Statistics",
        "",
        f"- **Backend:** `{database_label}`",
        "",
        "| Table | Rows |",
        "| --- | ---: |",
    ]
    for table_name, row_count in stats.items():
        lines.append(f"| `{table_name}` | {row_count} |")
    lines.append("")
    return "\n".join(lines)


def append_markdown_summary(summary_path: Path, markdown: str) -> None:
    """Append a Markdown section to a summary file such as GITHUB_STEP_SUMMARY."""
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    with summary_path.open("a", encoding="utf-8") as handle:
        handle.write(markdown.rstrip("\n") + "\n\n")


def _sanitize_cell(value: str) -> str:
    collapsed = " ".join(value.split()).replace("|", "\\|")
    if len(collapsed) <= MAX_CELL_TEXT_LENGTH:
        return collapsed
    return collapsed[: MAX_CELL_TEXT_LENGTH - 3] + "..."
