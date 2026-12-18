"""The ``lint`` command."""

import click

from ..config import ConfigError, load_config
from ..json_envelope import capture_error, set_data_payload
from ..lint_runner import (
    format_lint_github_actions,
    format_lint_json,
    format_lint_sarif,
    format_lint_text,
    run_lint,
)


def _issue_data(issue) -> dict:
    """Return a JSON-safe mapping for a lint issue."""
    return {
        "file": issue.file,
        "line": issue.line,
        "column": issue.column,
        "rule": issue.rule,
        "message": issue.message,
        "severity": issue.severity,
    }


@click.command()
@click.argument("paths", nargs=-1)
@click.option(
    "--report-format",
    type=click.Choice(["text", "json", "github-actions", "sarif"]),
    default="text",
    help="Output format for the lint report.",
)
@click.option(
    "--fix",
    is_flag=True,
    help="Attempt to fix lint issues (no-op for gdlint).",
)
@click.option(
    "--lint-config",
    type=click.Path(exists=True, dir_okay=False),
    default=None,
    help=(
        "Path to a gdlint config file (gdlintrc). Defaults to the "
        "project's gdlintrc discovered like bare gdlint does."
    ),
)
@click.option(
    "--jobs",
    "-j",
    type=click.IntRange(min=1),
    default=None,
    help="Number of parallel lint workers (default: up to 8).",
)
@click.option(
    "--no-cache",
    is_flag=True,
    help="Ignore cached lint results and re-lint every file.",
)
def lint(paths, report_format, fix, lint_config, jobs, no_cache):
    """Lint GDScript files."""
    if fix:
        click.echo(
            "Warning: gdlint is read-only; --fix has no effect.", err=True
        )

    try:
        config = load_config()
    except ConfigError as e:
        capture_error(e)
        click.echo(f"Error: {e}", err=True)
        ctx = click.get_current_context()
        ctx.exit(2)

    # Only forward the new keyword arguments when the user supplied them.
    # run_lint's defaults are identical, and this preserves the existing
    # run_lint call signature relied on by the CLI unit tests.
    kwargs = {"lint_config_path": lint_config}
    if jobs is not None:
        kwargs["jobs"] = jobs
    # --fix must see current file contents, never a cached verdict.
    if no_cache or fix:
        kwargs["use_cache"] = False

    result = run_lint(config, list(paths), report_format, **kwargs)
    set_data_payload(
        {
            "files_checked": result.files_checked,
            "error_count": len(result.errors),
            "warning_count": len(result.warnings),
            "errors": [_issue_data(issue) for issue in result.errors],
            "warnings": [_issue_data(issue) for issue in result.warnings],
        }
    )

    if report_format == "json":
        click.echo(format_lint_json(result))
    elif report_format == "github-actions":
        click.echo(format_lint_github_actions(result), nl=False)
    elif report_format == "sarif":
        click.echo(format_lint_sarif(result))
    else:
        format_lint_text(result)

    ctx = click.get_current_context()
    if result.errors:
        ctx.exit(1)
    ctx.exit(0)
