"""The ``format`` command."""

import click
from rich.syntax import Syntax

from .. import output
from ..config import ConfigError, load_config
from ..format_runner import run_format
from ..json_envelope import capture_error, set_data_payload


@click.command()
@click.argument("paths", nargs=-1)
@click.option("--check", is_flag=True, help="Check only, don't modify files.")
@click.option("--diff", is_flag=True, help="Show diff of changes.")
@click.option(
    "--jobs",
    "-j",
    type=click.IntRange(min=1),
    default=None,
    help="Number of parallel formatting workers (default: up to 8).",
)
@click.option(
    "--no-cache",
    is_flag=True,
    help="Ignore cached clean results and re-check every file.",
)
def format(paths, check, diff, jobs, no_cache):
    """Format GDScript files."""
    if check and diff:
        click.echo("Error: --check and --diff are mutually exclusive", err=True)
        ctx = click.get_current_context()
        ctx.exit(2)

    try:
        config = load_config()
    except ConfigError as e:
        capture_error(e)
        click.echo(f"Error: {e}", err=True)
        ctx = click.get_current_context()
        ctx.exit(2)

    # Only forward optional kwargs when explicitly set: callers that rely
    # on the runner defaults pass exactly check/diff.
    kwargs = {}
    if jobs is not None:
        kwargs["jobs"] = jobs
    if no_cache:
        kwargs["use_cache"] = False
    result = run_format(
        config,
        list(paths),
        check=check,
        diff=diff,
        **kwargs,
    )
    set_data_payload(
        {
            "files_checked": result.files_checked,
            "files_formatted": result.files_formatted,
            "files_needing_format": result.files_needing_format,
            "files_needing_format_paths": list(
                result.files_needing_format_paths
            ),
            "files_skipped": result.files_skipped,
            "diffs": list(result.diffs),
            "check": bool(check),
            "diff": bool(diff),
        }
    )

    ctx = click.get_current_context()
    has_skipped = result.files_skipped > 0
    if result.files_checked == 0 and not has_skipped:
        output.print_info("No .gd files found.")
        ctx.exit(0)
    if result.files_checked == 0:
        # Every discovered file was skipped; the runner already warned
        # on stderr. Never misreport this as "No .gd files found."
        ctx.exit(1)

    if check:
        if result.files_needing_format > 0:
            for file_path in result.files_needing_format_paths:
                output.console.print(f"[dim]{file_path}[/dim]")
            output.print_summary(
                "fail",
                f"{result.files_needing_format} file(s) need formatting",
                result.files_checked,
            )
            ctx.exit(1)
        else:
            output.print_success(
                f"All {result.files_checked} file(s) are formatted."
            )
            ctx.exit(1 if has_skipped else 0)
    elif diff:
        if result.diffs:
            for diff_str in result.diffs:
                syntax = Syntax(diff_str, "diff", theme="ansi_dark")
                output.console.print(syntax)
        else:
            output.print_success(
                f"All {result.files_checked} file(s) already formatted."
            )
        ctx.exit(1 if has_skipped else 0)
    else:
        if result.files_formatted > 0:
            output.print_summary(
                "pass",
                f"Formatted {result.files_formatted} of "
                f"{result.files_checked} file(s)",
                result.files_checked,
            )
        else:
            output.print_success(
                f"All {result.files_checked} file(s) already formatted."
            )
        ctx.exit(1 if has_skipped else 0)
