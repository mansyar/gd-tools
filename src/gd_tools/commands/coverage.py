"""The ``coverage`` command group (report, merge, show, save-baseline, diff, run)."""

import sys
import webbrowser
from pathlib import Path
from typing import Any

import click

from ..addon_check import check_coverage_addon_gate
from ..config import ConfigError, load_config
from ..coverage import reporter
from ..coverage.orchestrator import (
    diff_coverage,
    diff_coverage_patch,
    generate_coverage_report,
    merge_coverage_files,
    save_coverage_baseline,
    show_coverage_summary,
)
from ..coverage.playtest import run_playtest_coverage
from ..errors import (
    CoveragePlaytestError,
    CoverageThresholdError,
    GdToolsError,
)
from ..json_envelope import capture_error, set_data_payload
from ..output import set_compact_mode


def _is_interactive() -> bool:
    """Return True when stdout is attached to an interactive terminal.

    Returns:
        ``True`` when ``sys.stdout`` reports a TTY.
    """
    return sys.stdout.isatty()


def _uncovered_from(result) -> list[dict]:
    """Build uncovered summaries from a coverage result, if available."""
    if result is None:
        return []
    file_summaries = getattr(result, "file_summaries", None)
    if not file_summaries:
        return []
    return reporter.build_uncovered_summaries(file_summaries)


@click.group()
def coverage():
    """Coverage reporting commands."""


_COVERAGE_REPORT_FORMATS = [
    "text",
    "html",
    "lcov",
    "cobertura",
    "json",
    "github-actions",
]


def _parse_report_formats(values, supported=None):
    """Parse repeatable and/or comma-separated ``--report-format`` values.

    Args:
        values: Iterable of raw flag values, each possibly a
            comma-separated list (e.g. ``"html,lcov"``).
        supported: Allowed format names; defaults to
            ``_COVERAGE_REPORT_FORMATS``.

    Returns:
        Deduplicated, lowercased format names in first-seen order.

    Raises:
        click.UsageError: If any token is empty or not supported.
    """
    allowed = (
        list(supported)
        if supported is not None
        else list(_COVERAGE_REPORT_FORMATS)
    )
    formats: list[str] = []
    seen: set[str] = set()
    for value in values or ():
        if not isinstance(value, str) or not value.strip():
            raise click.UsageError(
                "Invalid value for --report-format: '' is an empty "
                "format. Provide one or more of: " + ", ".join(allowed) + "."
            )
        for token in value.split(","):
            fmt = token.strip().lower()
            if not fmt:
                raise click.UsageError(
                    f"Invalid value for --report-format: empty format "
                    f"in {value!r}. Provide one or more of: "
                    + ", ".join(allowed)
                    + "."
                )
            if fmt not in allowed:
                raise click.UsageError(
                    f"Invalid value for --report-format: {fmt!r}. "
                    f"Choose from: {', '.join(allowed)}."
                )
            if fmt not in seen:
                seen.add(fmt)
                formats.append(fmt)
    return formats


@coverage.command()
@click.option(
    "--report-format",
    multiple=True,
    default=(),
    help="Output format(s) for the report (text, html, lcov, "
    "cobertura, json, github-actions). May be repeated and/or "
    "comma-separated, e.g. --report-format html,lcov (default: "
    "the configured coverage format).",
)
@click.option(
    "--format",
    "format_alias",
    type=click.Choice(
        _COVERAGE_REPORT_FORMATS,
        case_sensitive=False,
    ),
    default=None,
    hidden=True,
    help="Deprecated alias for --report-format.",
)
@click.option(
    "--html-open",
    is_flag=True,
    default=False,
    help="Open the generated HTML report in the default browser "
    "(only with the html format; suppressed when not attached to "
    "a terminal, e.g. in CI).",
)
@click.option("--output-dir", help="Directory to write the report to.")
def report(report_format, format_alias, output_dir, html_open):
    """Generate a coverage report."""
    if report_format and format_alias is not None:
        raise click.UsageError(
            "Cannot use both --report-format and --format. "
            "--format is a deprecated alias; use --report-format."
        )
    if report_format:
        formats = _parse_report_formats(report_format)
    elif format_alias is not None:
        formats = [
            (
                format_alias.lower()
                if isinstance(format_alias, str)
                else format_alias
            )
        ]
    else:
        formats = []
    try:
        config = load_config()
    except ConfigError as e:
        capture_error(e)
        click.echo(f"Error: {e}", err=True)
        set_data_payload(
            {
                "format": formats[0] if formats else None,
                "formats": list(formats),
                "output_path": None,
                "output_paths": [],
                "status": "error",
            }
        )
        ctx = click.get_current_context()
        ctx.exit(2)

    try:
        if not formats:
            config_format = config.coverage.format
            formats = [
                (
                    config_format.lower()
                    if isinstance(config_format, str)
                    else config_format
                )
            ]
        output_paths = []
        html_output_path = None
        report_cache: dict[str, Any] = {}
        for fmt in formats:
            result = generate_coverage_report(
                config,
                report_format=fmt,
                output_dir=output_dir,
                annotate_min_percent=(
                    config.coverage.min_percent
                    if config.coverage.min_percent > 0
                    else None
                ),
                report_cache=report_cache,
            )
            output_paths.append(result.output_path)
            if fmt == "github-actions":
                annotations = Path(result.output_path).read_text(
                    encoding="utf-8"
                )
                click.echo(annotations, nl=False)
            click.echo(f"Report written to: {result.output_path}")
            if fmt == "html":
                html_output_path = result.output_path
        set_data_payload(
            {
                "format": formats[0],
                "formats": list(formats),
                "output_path": str(output_paths[0]),
                "output_paths": [str(path) for path in output_paths],
            }
        )
        if html_open and "html" in formats and _is_interactive():
            try:
                webbrowser.open(str(html_output_path))
            except (OSError, webbrowser.Error) as e:
                click.echo(f"Warning: could not open browser: {e}", err=True)
    except GdToolsError as e:
        capture_error(e)
        click.echo(f"Error: {e}", err=True)
        ctx = click.get_current_context()
        ctx.exit(e.exit_code)


@coverage.command()
@click.argument("files", nargs=-1, required=True)
@click.option("--output", help="Path for the merged output file.")
def merge(files, output):
    """Merge multiple coverage files."""
    try:
        config = load_config()
    except ConfigError as e:
        capture_error(e)
        click.echo(f"Error: {e}", err=True)
        ctx = click.get_current_context()
        ctx.exit(2)

    try:
        merge_coverage_files(
            [Path(f) for f in files],
            Path(output) if output else None,
            config=config,
        )
        set_data_payload(
            {
                "files": [str(f) for f in files],
                "output": str(Path(output)) if output else None,
            }
        )
    except GdToolsError as e:
        capture_error(e)
        click.echo(f"Error: {e}", err=True)
        ctx = click.get_current_context()
        ctx.exit(e.exit_code)


@coverage.command()
@click.option("--min", type=int, help="Minimum coverage threshold.")
@click.option(
    "--min-branch",
    type=int,
    help="Minimum branch coverage threshold.",
)
@click.option(
    "--compact",
    is_flag=True,
    help="Print one compact line per uncovered file instead of tables.",
)
def show(min, min_branch, compact):
    """Show coverage summary."""
    set_compact_mode(compact)
    try:
        config = load_config()
    except ConfigError as e:
        capture_error(e)
        click.echo(f"Error: {e}", err=True)
        ctx = click.get_current_context()
        ctx.exit(2)

    try:
        uncovered: list[dict] = []
        summary: dict = {}
        set_data_payload(
            {
                "min": min,
                "min_branch": min_branch,
                "status": "ok",
                "summary": summary,
                "uncovered": uncovered,
            }
        )
        show_coverage_summary(
            config,
            min_percent=min,
            min_branch_percent=min_branch,
            uncovered_out=uncovered,
            summary_out=summary,
        )
    except CoverageThresholdError as e:
        capture_error(e)
        set_data_payload(
            {
                "min": min,
                "min_branch": min_branch,
                "status": "failed",
                "summary": summary,
                "uncovered": uncovered,
            }
        )
        click.echo(f"Error: {e}", err=True)
        ctx = click.get_current_context()
        ctx.exit(1)
    except GdToolsError as e:
        capture_error(e)
        # A generic GdToolsError still means the command failed; keep the
        # payload status consistent with the non-zero exit code (F4).
        set_data_payload(
            {
                "min": min,
                "min_branch": min_branch,
                "status": "error",
                "summary": summary,
                "uncovered": uncovered,
            }
        )
        click.echo(f"Error: {e}", err=True)
        ctx = click.get_current_context()
        ctx.exit(e.exit_code)


@coverage.command(name="save-baseline")
def save_baseline_cmd():
    """Save the latest coverage run as the diff baseline."""
    try:
        config = load_config()
    except ConfigError as e:
        capture_error(e)
        click.echo(f"Error: {e}", err=True)
        ctx = click.get_current_context()
        ctx.exit(2)

    try:
        baseline_path = save_coverage_baseline(config)
        set_data_payload({"baseline_path": str(baseline_path)})
        click.echo(f"Baseline saved to: {baseline_path}")
    except GdToolsError as e:
        capture_error(e)
        click.echo(f"Error: {e}", err=True)
        ctx = click.get_current_context()
        ctx.exit(e.exit_code)


@coverage.command(name="diff")
@click.option(
    "--base",
    required=True,
    help="Baseline file path, or a git ref when --patch is set.",
)
@click.option(
    "--show-lines",
    is_flag=True,
    default=False,
    help="List newly-uncovered line numbers for regressed files.",
)
@click.option(
    "--report-format",
    type=click.Choice(["text", "json"], case_sensitive=False),
    default="text",
    help="Output format (default: text).",
)
@click.option(
    "--fail-on-regression",
    is_flag=True,
    default=False,
    help="Exit 1 when any file has lower coverage than the baseline.",
)
@click.option(
    "--patch",
    is_flag=True,
    default=False,
    help=(
        "Patch-coverage mode: report coverage for only the executable "
        "lines changed relative to the --base git ref (merge-base "
        "contract, same as 'test --changed --base')."
    ),
)
@click.option(
    "--patch-fail-under",
    type=click.FloatRange(0, 100),
    default=None,
    help=(
        "Minimum patch coverage percentage (0-100). Exit 1 below it. "
        "Requires --patch."
    ),
)
@click.option(
    "--patch-annotations",
    type=click.Choice(["true", "false"], case_sensitive=False),
    default=None,
    help=(
        "Emit GitHub Actions annotations for uncovered changed lines. "
        "Defaults to auto-detection via GITHUB_ACTIONS=true. "
        "Requires --patch."
    ),
)
def diff_cmd(
    base,
    show_lines,
    report_format,
    fail_on_regression,
    patch,
    patch_fail_under,
    patch_annotations,
):
    """Compare current coverage against a baseline (--patch: vs a base ref)."""
    if patch_fail_under is not None and not patch:
        click.echo("Error: --patch-fail-under requires --patch.", err=True)
        ctx = click.get_current_context()
        ctx.exit(2)
    if patch_annotations is not None and not patch:
        click.echo("Error: --patch-annotations requires --patch.", err=True)
        ctx = click.get_current_context()
        ctx.exit(2)
    if patch and show_lines:
        click.echo(
            "Error: --show-lines is not compatible with --patch.", err=True
        )
        ctx = click.get_current_context()
        ctx.exit(2)

    try:
        config = load_config()
    except ConfigError as e:
        capture_error(e)
        click.echo(f"Error: {e}", err=True)
        ctx = click.get_current_context()
        ctx.exit(2)

    diff_payload = {
        "base": base,
        "report_format": report_format.lower(),
        "patch": patch,
        "show_lines": show_lines,
        "fail_on_regression": fail_on_regression,
        "patch_fail_under": patch_fail_under,
        "status": "ok",
    }
    set_data_payload(diff_payload)
    try:
        if patch:
            diff_coverage_patch(
                config,
                base,
                report_format=report_format.lower(),
                fail_under=patch_fail_under,
                annotations=(
                    patch_annotations.lower() == "true"
                    if patch_annotations is not None
                    else None
                ),
                fail_on_regression=fail_on_regression,
            )
        else:
            diff_coverage(
                config,
                base,
                show_lines=show_lines,
                report_format=report_format.lower(),
                fail_on_regression=fail_on_regression,
            )
    except GdToolsError as e:
        capture_error(e)
        set_data_payload({**diff_payload, "status": "error"})
        click.echo(f"Error: {e}", err=True)
        ctx = click.get_current_context()
        ctx.exit(e.exit_code)


@coverage.command()
@click.option(
    "--scene",
    help="Scene to launch for the playtest session "
    "(default: the project's main scene).",
)
@click.option(
    "--timeout",
    type=int,
    help="Automatically close the game after N seconds.",
)
@click.option(
    "--min",
    "min_percent",
    type=int,
    help="Exit 1 when line coverage falls below this percentage.",
)
@click.option(
    "--min-branch",
    "min_branch_percent",
    type=int,
    help="Exit 1 when branch coverage falls below this percentage.",
)
@click.option(
    "--report-format",
    type=click.Choice(
        ["text", "html", "lcov", "cobertura", "json", "github-actions"]
    ),
    help="Report format (default: the configured coverage format).",
)
def run(scene, timeout, min_percent, min_branch_percent, report_format):
    """Collect coverage during a manual playtest session."""
    try:
        config = load_config()
    except ConfigError as e:
        capture_error(e)
        click.echo(f"Error: {e}", err=True)
        ctx = click.get_current_context()
        ctx.exit(2)

    refusal = check_coverage_addon_gate()
    if refusal is not None:
        click.echo(refusal, err=True)
        ctx = click.get_current_context()
        ctx.exit(2)

    fmt = report_format if report_format is not None else config.coverage.format
    run_payload = {
        "scene": scene,
        "timeout": timeout,
        "min_percent": min_percent,
        "min_branch_percent": min_branch_percent,
        "report_format": fmt,
        "status": "ok",
        "uncovered": [],
    }
    set_data_payload(run_payload)
    try:
        result = run_playtest_coverage(
            config,
            scene=scene,
            timeout=timeout,
            min_percent=min_percent,
            min_branch_percent=min_branch_percent,
            report_format=fmt,
        )
        set_data_payload(
            {
                **run_payload,
                "output_path": str(result.output_path),
                "uncovered": _uncovered_from(result),
            }
        )
        if fmt == "github-actions":
            annotations = Path(result.output_path).read_text(encoding="utf-8")
            click.echo(annotations, nl=False)
        click.echo(f"Report written to: {result.output_path}")
    except CoverageThresholdError as e:
        capture_error(e)
        set_data_payload(
            {
                **run_payload,
                "status": "failed",
                "output_path": (
                    str(e.report_result.output_path)
                    if e.report_result is not None
                    else None
                ),
                "uncovered": _uncovered_from(e.report_result),
            }
        )
        if fmt == "github-actions" and e.report_result is not None:
            annotations = Path(e.report_result.output_path).read_text(
                encoding="utf-8"
            )
            click.echo(annotations, nl=False)
        click.echo(f"Error: {e}", err=True)
        ctx = click.get_current_context()
        ctx.exit(e.exit_code)
    except CoveragePlaytestError as e:
        capture_error(e)
        set_data_payload({**run_payload, "status": "error"})
        click.echo(f"Error: {e}", err=True)
        ctx = click.get_current_context()
        ctx.exit(2)
    except GdToolsError as e:
        capture_error(e)
        set_data_payload({**run_payload, "status": "error"})
        click.echo(f"Error: {e}", err=True)
        ctx = click.get_current_context()
        ctx.exit(e.exit_code)
