"""Terminal reporter using Rich for formatted coverage output."""

import io

from rich import box
from rich.console import Console
from rich.table import Table

from gd_tools.coverage.plan_generator import CoveragePlan
from gd_tools.coverage.reporter import (
    CoverageData,
    CoverageSummary,
    FileSummary,
    compute_file_summaries,
    compute_summary,
)

_GREEN_THRESHOLD = 0.80
_YELLOW_THRESHOLD = 0.50


def _color_for_rate(rate: float) -> str:
    """Return Rich color name for a coverage rate.

    Args:
        rate: Coverage rate (0.0-1.0).

    Returns:
        Rich color name: ``"green"``, ``"yellow"``, or ``"red"``.
    """
    if rate >= _GREEN_THRESHOLD:
        return "green"
    elif rate >= _YELLOW_THRESHOLD:
        return "yellow"
    else:
        return "red"


def generate_terminal_report(
    plan: CoveragePlan,
    data: CoverageData,
    *,
    color: bool = True,
    file_summaries: list[FileSummary] | None = None,
    summary: CoverageSummary | None = None,
) -> str:
    """Generate a Rich table coverage report as a string.

    Produces a color-coded table with per-file line and branch
    coverage metrics, followed by an overall summary.  Table borders
    use ASCII characters for terminal compatibility.

    Args:
        plan: The instrumentation plan.
        data: The runtime coverage data.
        color: Whether to emit ANSI color codes (default ``True``);
            when ``False`` the report is plain text with no ANSI codes.
        file_summaries: Optional precomputed per-file summaries aligned
            with ``plan.files``; computed once when omitted.
        summary: Optional precomputed overall summary; derived from the
            per-file summaries when omitted.

    Returns:
        A formatted Rich table string, containing ANSI color codes
        only when ``color`` is enabled.
    """
    buf = io.StringIO()
    if color:
        console = Console(file=buf, force_terminal=True, width=120)
    else:
        console = Console(
            file=buf,
            force_terminal=False,
            no_color=True,
            color_system=None,
            width=120,
            height=25,
        )

    table = Table(title="Coverage Report", box=box.ASCII)
    table.add_column("File")
    table.add_column("Lines Found", justify="right")
    table.add_column("Lines Hit", justify="right")
    table.add_column("Line %", justify="right")
    table.add_column("Branches Found", justify="right")
    table.add_column("Branches Hit", justify="right")
    table.add_column("Branch %", justify="right")

    if file_summaries is None:
        file_summaries = compute_file_summaries(plan, data)
    if summary is None:
        summary = compute_summary(plan, data, file_summaries=file_summaries)

    for file_plan, fs in zip(plan.files, file_summaries):
        line_color = _color_for_rate(fs.line_rate)
        branch_color = _color_for_rate(fs.branch_rate)

        table.add_row(
            file_plan.path,
            str(fs.total_lines),
            str(fs.covered_lines),
            f"[{line_color}]{fs.line_rate:.1%}[/{line_color}]",
            str(fs.total_branches),
            str(fs.covered_branches),
            f"[{branch_color}]{fs.branch_rate:.1%}[/{branch_color}]",
        )

    console.print(table)

    # Overall summary
    overall_line_color = _color_for_rate(summary.line_rate)
    overall_branch_color = _color_for_rate(summary.branch_rate)
    console.print()
    console.print(
        f"[bold]Overall Line Coverage:[/bold] "
        f"[{overall_line_color}]{summary.line_rate:.1%}"
        f"[/{overall_line_color}]"
    )
    console.print(
        f"[bold]Overall Branch Coverage:[/bold] "
        f"[{overall_branch_color}]{summary.branch_rate:.1%}"
        f"[/{overall_branch_color}]"
    )

    # Compact exclusion count (Track 30) — only when exclusions exist.
    total_excluded = sum(len(fp.excluded_lines) for fp in plan.files)
    if total_excluded:
        files_with_exclusions = sum(1 for fp in plan.files if fp.excluded_lines)
        lines_word = "line" if total_excluded == 1 else "lines"
        files_word = "file" if files_with_exclusions == 1 else "files"
        console.print(
            f"Excluded: {total_excluded} {lines_word} "
            f"across {files_with_exclusions} {files_word}",
            style="dim",
            highlight=False,
        )

    return buf.getvalue()
