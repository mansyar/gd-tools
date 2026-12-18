"""``gd-tools check`` — run format check, lint, and tests in one pass.

The stages run sequentially (format, then lint, then test) against the
same loaded config, reusing the existing runners in-process. The
aggregate exit code follows the track-wide contract:

- ``0`` when every stage that ran passed,
- ``1`` when any stage failed (formatting differences, lint errors,
  failing tests, or a coverage threshold miss),
- ``2`` on configuration/environment errors, including the case where
  every stage was skipped by flags.

``--fail-fast`` stops after the first failing stage; the remaining
stages are reported as ``skipped`` with reason ``fail-fast``.
"""

from __future__ import annotations

import contextlib
import json
import os
import sys
from collections.abc import Iterator
from typing import Any

import click

from gd_tools import output
from gd_tools.addon_check import check_coverage_addon_gate
from gd_tools.config import load_config
from gd_tools.errors import (
    ConfigError,
    CoverageThresholdError,
    TestFailureError,
)
from gd_tools.format_runner import run_format
from gd_tools.gh_annotations import escape_gh_message_data, escape_gh_property
from gd_tools.json_envelope import capture_error, error_entry, set_data_payload
from gd_tools.lint_runner import (
    format_lint_github_actions,
    format_lint_text,
    run_lint,
)
from gd_tools.native_test.command import run_native_test_command
from gd_tools.sarif import SarifResult, format_sarif_report, normalize_sarif_uri
from gd_tools.test_results import build_compact_failures

_STAGE_ORDER = ("format", "lint", "test")


def _issue_data(issue: Any) -> dict[str, Any]:
    """Serialize one lint issue, mirroring ``commands/lint.py``."""
    return {
        "file": issue.file,
        "line": issue.line,
        "column": issue.column,
        "rule": issue.rule,
        "message": issue.message,
        "severity": issue.severity,
    }


def _test_payload(result: Any, status: str) -> dict[str, Any]:
    """Serialize a test result, mirroring ``commands/test.py``."""
    return {
        "status": status,
        "total": result.total,
        "passed": result.passed,
        "failed": result.failed,
        "skipped": result.skipped,
        "duration": result.duration,
        "junit_xml": (
            str(result.junit_xml_path) if result.junit_xml_path else None
        ),
        "coverage_data": (
            str(result.coverage_data_path)
            if result.coverage_data_path
            else None
        ),
        "artifact_index": (
            str(result.artifact_index_path)
            if result.artifact_index_path
            else None
        ),
        "failures": build_compact_failures(result.test_details),
    }


def _skipped_stage(reason: str) -> dict[str, Any]:
    return {"status": "skipped", "reason": reason}


def _error_stage(message: str, exit_code: int, status: str) -> dict[str, Any]:
    return {"status": status, "error": message, "exit_code": exit_code}


@contextlib.contextmanager
def _stage_output(report_format: str) -> Iterator[None]:
    """Route stage chatter to stderr unless rendering text.

    The native test runner (and the text emitters) print human-readable
    output as they run. In ``json``/``sarif``/``github-actions`` modes
    that chatter would corrupt the machine-readable stdout payload, so
    it is redirected to stderr for the duration of each stage.
    """
    if report_format == "text":
        yield
    else:
        with contextlib.redirect_stdout(sys.stderr):
            yield


def _parse_location(location: str | None) -> tuple[str, int | None, int | None]:
    """Split a compact-failure location into (uri, line, column).

    Trailing numeric ``:line``/``:col`` segments are consumed one at a
    time from the right, so colons inside the path itself (``res://``
    prefixes, Windows drive letters) are preserved.
    """
    if not location:
        return "", None, None
    stripped = location.strip()
    if stripped.lower().startswith("line "):
        digits = stripped[5:].strip()
        if digits.isdigit():
            return "", int(digits), None
    path = stripped
    numbers: list[int] = []
    while len(numbers) < 2:
        head, sep, tail = path.rpartition(":")
        if not sep or not head or len(head) == 1 or not tail.isdigit():
            break
        numbers.append(int(tail))
        path = head
    numbers.reverse()
    line = numbers[0] if numbers else None
    column = numbers[1] if len(numbers) > 1 else None
    return path, line, column


def _stage_sarif_results(
    stages: dict[str, dict[str, Any]],
) -> list[SarifResult]:
    """Build SARIF results from the lint, format, and test stage data."""
    results: list[SarifResult] = []

    lint = stages.get("lint", {})
    for issue in lint.get("errors", []):
        results.append(
            SarifResult(
                rule_id=issue["rule"],
                message=issue["message"],
                level="error",
                uri=issue["file"],
                line=issue["line"],
                column=issue["column"],
            )
        )
    for issue in lint.get("warnings", []):
        results.append(
            SarifResult(
                rule_id=issue["rule"],
                message=issue["message"],
                level="warning",
                uri=issue["file"],
                line=issue["line"],
                column=issue["column"],
            )
        )

    fmt = stages.get("format", {})
    for path in fmt.get("files_needing_format_paths", []):
        results.append(
            SarifResult(
                rule_id="format-check",
                message="File needs formatting",
                level="warning",
                uri=path,
            )
        )
    if fmt.get("files_skipped", 0):
        results.append(
            SarifResult(
                rule_id="format-check",
                message=f"{fmt['files_skipped']} file(s) skipped during format check",
                level="warning",
            )
        )

    test = stages.get("test", {})
    for failure in test.get("failures", []):
        uri, line, column = _parse_location(failure.get("location"))
        name = f"{failure.get('suite', '')}.{failure.get('test', '')}".strip(
            "."
        )
        message = f"{name}: {failure.get('message', '')}".rstrip(": ")
        results.append(
            SarifResult(
                rule_id="test-failure",
                message=message,
                level="error",
                uri=uri,
                line=line,
                column=column,
            )
        )
    return results


def _stage_github_lines(
    stages: dict[str, dict[str, Any]],
    lint_result: Any,
    test_result: Any,
) -> list[str]:
    """Build GitHub Actions annotations from the stage data."""
    lines: list[str] = []

    fmt = stages.get("format", {})
    for path in fmt.get("files_needing_format_paths", []):
        lines.append(
            "::error file={},title=format-check::{}".format(
                escape_gh_property(normalize_sarif_uri(path)),
                escape_gh_message_data("File needs formatting"),
            )
        )

    if lint_result is not None:
        # Reuse the lint annotations, but strip the ``res://`` prefix so
        # annotations resolve to repository-relative POSIX paths (NFR-2),
        # matching the SARIF URIs emitted by this command.
        lint_annotations = format_lint_github_actions(lint_result)
        # ``escape_gh_property`` encodes the ``:`` in ``res://``, so
        # handle both spellings when stripping the prefix.
        lint_annotations = lint_annotations.replace(
            "file=res%3A//", "file="
        ).replace("file=res://", "file=")
        if lint_annotations:
            lines.append(lint_annotations)

    test = stages.get("test", {})
    for failure in test.get("failures", []):
        uri, line, _column = _parse_location(failure.get("location"))
        props = []
        if uri:
            props.append(f"file={escape_gh_property(normalize_sarif_uri(uri))}")
        if line:
            props.append(f"line={line}")
        props.append("title=test-failure")
        name = f"{failure.get('suite', '')}.{failure.get('test', '')}".strip(
            "."
        )
        message = f"{name}: {failure.get('message', '')}".rstrip(": ")
        lines.append(
            "::error {}::{}".format(
                ",".join(props), escape_gh_message_data(message)
            )
        )
    if test.get("status") == "error" and test.get("error"):
        lines.append(
            "::error title=test-error::{}".format(
                escape_gh_message_data(str(test["error"]))
            )
        )
    if (
        test_result is not None
        and test_result.failed == 0
        and test.get("status") == "failed"
    ):
        lines.append("::error title=test-failure::test stage failed")

    return lines


@click.command()
@click.argument("paths", nargs=-1, type=click.Path(exists=True))
@click.option(
    "--skip-format", is_flag=True, help="Skip the format check stage."
)
@click.option("--skip-lint", is_flag=True, help="Skip the lint stage.")
@click.option("--skip-test", is_flag=True, help="Skip the test stage.")
@click.option(
    "--coverage",
    is_flag=True,
    help="Collect coverage during the test stage (requires the test addon).",
)
@click.option(
    "--changed",
    is_flag=True,
    help="Only run tests affected by local changes (test stage).",
)
@click.option(
    "--fail-fast",
    is_flag=True,
    help="Stop after the first failing stage; later stages are reported skipped.",
)
@click.option(
    "--no-cache",
    is_flag=True,
    help="Disable result caching for the format and lint stages.",
)
@click.option(
    "--jobs",
    "-j",
    "jobs",
    type=click.IntRange(min=1),
    default=None,
    help="Parallel workers for the format and lint stages.",
)
@click.option(
    "--report-format",
    type=click.Choice(["text", "json", "sarif", "github-actions"]),
    default="text",
    show_default=True,
    help="Output format for the aggregate report.",
)
@click.pass_context
def check(
    ctx: click.Context,
    paths: tuple[str, ...],
    skip_format: bool,
    skip_lint: bool,
    skip_test: bool,
    coverage: bool,
    changed: bool,
    fail_fast: bool,
    no_cache: bool,
    jobs: int | None,
    report_format: str,
) -> None:
    """Run format check, lint, and tests in sequence.

    Exit 0 when every stage that ran passed, 1 when any stage failed,
    and 2 on configuration/environment errors (including when every
    stage was skipped).
    """
    skipped_flags = {
        "format": skip_format,
        "lint": skip_lint,
        "test": skip_test,
    }
    stages: dict[str, dict[str, Any]] = {}
    raw: dict[str, Any] = {"lint": None, "test": None}
    exit_code = 0

    def finish(code: int) -> None:
        failed = [
            name
            for name in _STAGE_ORDER
            if stages.get(name, {}).get("status") == "failed"
        ]
        errored = [
            name
            for name in _STAGE_ORDER
            if stages.get(name, {}).get("status") == "error"
        ]
        skipped = [
            name
            for name in _STAGE_ORDER
            if stages.get(name, {}).get("status") == "skipped"
        ]
        data: dict[str, Any] = {
            "all_passed": code == 0,
            "status": "passed" if code == 0 else "failed",
            "exit_code": code,
            "failed_stages": failed,
            "error_stages": errored,
            "skipped_stages": skipped,
            "stages": stages,
        }
        set_data_payload(data)

        summary_lines = []
        for name in _STAGE_ORDER:
            stage = stages.get(name, {})
            label = stage.get("status", "skipped")
            detail = ""
            if label == "skipped" and stage.get("reason"):
                detail = f" ({stage['reason']})"
            elif label in ("failed", "error") and stage.get("error"):
                detail = f" ({stage['error']})"
            summary_lines.append(f"{name}: {label}{detail}")
        summary = "check: " + ", ".join(summary_lines)

        if report_format == "text":
            for line in summary_lines:
                if line.endswith(": passed"):
                    output.print_success(line)
                elif line.endswith(": failed"):
                    output.print_error(line)
                elif line.endswith(": error") or ": error (" in line:
                    output.print_error(line)
                else:
                    output.print_warning(line)
            if code == 0:
                output.print_success("All checks passed.")
            elif code == 2:
                output.print_error(
                    "Check could not complete (see errors above)."
                )
            else:
                output.print_error(
                    "Check failed: " + ", ".join(failed + errored) + "."
                )
        elif report_format == "json":
            click.echo(json.dumps(data))
        elif report_format == "sarif":
            click.echo(json.dumps(_sarif_document(stages)))
        elif report_format == "github-actions":
            for line in _stage_github_lines(stages, raw["lint"], raw["test"]):
                if not line.endswith("\n"):
                    line += "\n"
                click.echo(line, nl=False)
            click.echo(summary, err=True)

        ctx.exit(code)

    def _sarif_document(
        stage_map: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        results = _stage_sarif_results(stage_map)
        for name in _STAGE_ORDER:
            stage = stage_map.get(name, {})
            if stage.get("status") == "error" and stage.get("error"):
                results.append(
                    SarifResult(
                        rule_id="check-error",
                        message=str(stage["error"]),
                        level="error",
                    )
                )
        return format_sarif_report(results)

    def mark_skipped_from(index: int, reason: str) -> None:
        for name in _STAGE_ORDER[index:]:
            if name not in stages:
                stages[name] = _skipped_stage(reason)

    # All stages skipped by flags is a usage error (exit 2), reported
    # without touching the project config.
    if all(skipped_flags.values()):
        for name in _STAGE_ORDER:
            stages[name] = _skipped_stage(f"--skip-{name}")
        message = (
            "All stages skipped: enable at least one of format, lint, test."
        )
        # A stage with status "error" would mislabel the reason; keep the
        # skipped stages and surface the usage error via capture_error.
        capture_error(
            error_entry(
                "UsageError",
                message,
                hint="Pass --skip-format/--skip-lint/--skip-test selectively, "
                "or run without skip flags.",
            )
        )
        click.echo(f"Error: {message}", err=True)
        finish(2)
        return

    try:
        config = load_config()
    except ConfigError as e:
        capture_error(e)
        click.echo(f"Error: {e}", err=True)
        for name in _STAGE_ORDER:
            stages[name] = _error_stage(str(e), 2, "error")
        finish(2)
        return

    forwarded: dict[str, Any] = {}
    if jobs is not None:
        forwarded["jobs"] = jobs
    if no_cache:
        forwarded["use_cache"] = False

    # --- Stage 1: format check -------------------------------------------
    if skip_format:
        stages["format"] = _skipped_stage("--skip-format")
    else:
        try:
            with _stage_output(report_format):
                fmt_result = run_format(
                    config, list(paths), check=True, **forwarded
                )
            fmt_failed = (
                fmt_result.files_needing_format > 0
                or fmt_result.files_skipped > 0
            )
            stages["format"] = {
                "status": "failed" if fmt_failed else "passed",
                "files_checked": fmt_result.files_checked,
                "files_formatted": fmt_result.files_formatted,
                "files_needing_format": fmt_result.files_needing_format,
                "files_needing_format_paths": list(
                    fmt_result.files_needing_format_paths
                ),
                "files_skipped": fmt_result.files_skipped,
                "diffs": list(fmt_result.diffs),
                "check": True,
                "diff": False,
            }
            if fmt_failed:
                exit_code = max(exit_code, 1)
        except Exception as e:  # runner errors are stage errors, not crashes
            code = getattr(e, "exit_code", 2)
            capture_error(e)
            click.echo(f"Error: {e}", err=True)
            stages["format"] = _error_stage(
                str(e), code, "failed" if code == 1 else "error"
            )
            exit_code = max(exit_code, code if code in (1, 2) else 2)

    if exit_code != 0 and fail_fast:
        mark_skipped_from(1, "fail-fast")
        finish(exit_code)
        return

    # --- Stage 2: lint ----------------------------------------------------
    if skip_lint:
        stages["lint"] = _skipped_stage("--skip-lint")
    else:
        try:
            with _stage_output(report_format):
                lint_result = run_lint(config, list(paths), "text", **forwarded)
            raw["lint"] = lint_result
            if report_format == "text":
                with _stage_output(report_format):
                    format_lint_text(lint_result)
            lint_failed = bool(lint_result.errors)
            stages["lint"] = {
                "status": "failed" if lint_failed else "passed",
                "files_checked": lint_result.files_checked,
                "error_count": len(lint_result.errors),
                "warning_count": len(lint_result.warnings),
                "errors": [_issue_data(i) for i in lint_result.errors],
                "warnings": [_issue_data(i) for i in lint_result.warnings],
            }
            if lint_failed:
                exit_code = max(exit_code, 1)
        except Exception as e:
            code = getattr(e, "exit_code", 2)
            capture_error(e)
            click.echo(f"Error: {e}", err=True)
            stages["lint"] = _error_stage(
                str(e), code, "failed" if code == 1 else "error"
            )
            exit_code = max(exit_code, code if code in (1, 2) else 2)

    if exit_code != 0 and fail_fast:
        mark_skipped_from(2, "fail-fast")
        finish(exit_code)
        return

    # --- Stage 3: test -----------------------------------------------------
    if skip_test:
        stages["test"] = _skipped_stage("--skip-test")
    else:
        refusal = check_coverage_addon_gate() if coverage else None
        if refusal is not None:
            capture_error(error_entry("AddonVersionError", refusal))
            click.echo(refusal, err=True)
            stages["test"] = _error_stage(refusal, 2, "error")
            exit_code = max(exit_code, 2)
        else:
            effective_snapshot_check = bool(
                config.test.snapshot_check
                or os.environ.get("CI", "").strip().lower() == "true"
            )
            try:
                with _stage_output(report_format):
                    test_result = run_native_test_command(
                        config,
                        coverage=coverage,
                        no_exit_code=True,
                        no_cache=no_cache,
                        changed=changed,
                        snapshot_check=effective_snapshot_check,
                    )
                raw["test"] = test_result
                test_failed = test_result.failed > 0
                stages["test"] = {
                    **_test_payload(
                        test_result, "failed" if test_failed else "passed"
                    ),
                    "status": "failed" if test_failed else "passed",
                }
                if test_failed:
                    exit_code = max(exit_code, 1)
            except TestFailureError as e:
                capture_error(e)
                click.echo(f"Error: {e}", err=True)
                failed_result = getattr(e, "result", None)
                if failed_result is not None:
                    raw["test"] = failed_result
                    stages["test"] = _test_payload(failed_result, "failed")
                else:
                    stages["test"] = _error_stage(str(e), 1, "failed")
                exit_code = max(exit_code, 1)
            except CoverageThresholdError as e:
                capture_error(e)
                click.echo(f"Error: {e}", err=True)
                code = e.exit_code if e.exit_code in (1, 2) else 1
                threshold_result = getattr(e, "result", None)
                if threshold_result is not None:
                    raw["test"] = threshold_result
                    stage = _test_payload(threshold_result, "failed")
                    stage.update(
                        {
                            "error": str(e),
                            "exit_code": code,
                            "status": "failed" if code == 1 else "error",
                        }
                    )
                    stages["test"] = stage
                else:
                    stages["test"] = _error_stage(
                        str(e), code, "failed" if code == 1 else "error"
                    )
                exit_code = max(exit_code, code)
            except Exception as e:
                code = getattr(e, "exit_code", 2)
                capture_error(e)
                click.echo(f"Error: {e}", err=True)
                stages["test"] = _error_stage(
                    str(e), code, "failed" if code == 1 else "error"
                )
                exit_code = max(exit_code, code if code in (1, 2) else 2)

    finish(exit_code)
