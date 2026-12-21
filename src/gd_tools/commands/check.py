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
import io
import json
import os
import sys
import threading
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import click

from gd_tools import output
from gd_tools.addon_check import check_coverage_addon_gate
from gd_tools.config import find_project_root, load_config
from gd_tools.errors import (
    ConfigError,
    CoverageThresholdError,
    TestFailureError,
)
from gd_tools.file_discovery import discover_gd_files_many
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


@dataclass
class _StageOutcome:
    """Outcome of one stage before ordered aggregation and reporting."""

    stage: dict[str, Any]
    code: int = 0
    raw_kind: str | None = None
    raw: Any = None
    error: BaseException | None = None
    error_entry: dict[str, Any] | None = None
    error_message: str | None = None


class _StageSink:
    """Buffered stage output with stream routing applied at emission time."""

    def __init__(self, *, to_stderr: bool) -> None:
        self._to_stderr = to_stderr
        self._chunks: list[tuple[bool, str]] = []

    def write(self, text: Any, *, is_err: bool) -> None:
        if isinstance(text, (bytes, bytearray)):
            text = bytes(text).decode("utf-8", errors="replace")
        if text:
            self._chunks.append((self._to_stderr or is_err, text))

    def emit(self, out_stream: Any, err_stream: Any) -> None:
        for is_err, text in self._chunks:
            stream = err_stream if is_err else out_stream
            stream.write(text)
        out_stream.flush()
        err_stream.flush()


class _ThreadLocalStream(io.TextIOBase):
    """Route writes from bound threads to a sink; others pass through.

    Concurrent stages run in different threads, so a process-wide
    ``sys.stdout`` redirect cannot isolate them. A thread-local proxy
    keeps each stage's output buffered separately while leaving any
    unbound writer on the original stream. Subclassing ``TextIOBase``
    keeps stream-type checks in Click/Rich treating it as text.
    """

    def __init__(self, wrapped: Any, *, is_err: bool) -> None:
        self._wrapped = wrapped
        self._is_err = is_err
        self._local = threading.local()

    def bind(self, sink: _StageSink) -> None:
        self._local.sink = sink

    def unbind(self) -> None:
        self._local.sink = None

    @property
    def encoding(self) -> str:
        return getattr(self._wrapped, "encoding", "utf-8")

    @property
    def errors(self) -> str | None:
        return getattr(self._wrapped, "errors", None)

    @property
    def buffer(self) -> Any:
        return getattr(self._wrapped, "buffer", None)

    def writable(self) -> bool:
        return True

    def write(self, text: Any) -> int:
        raw_length = len(text)
        if isinstance(text, (bytes, bytearray)):
            text = bytes(text).decode(self.encoding or "utf-8")
        sink = getattr(self._local, "sink", None)
        if sink is None:
            return self._wrapped.write(text)
        sink.write(text, is_err=self._is_err)
        return raw_length

    def flush(self) -> None:
        if getattr(self._local, "sink", None) is None:
            try:
                self._wrapped.flush()
            except ValueError:
                pass

    def isatty(self) -> bool:
        return self._wrapped.isatty()

    def fileno(self) -> int:
        return self._wrapped.fileno()

    def __getattr__(self, name: str) -> Any:
        return getattr(self._wrapped, name)


class _StageCapture:
    """Install thread-local stdout/stderr proxies for a concurrent run."""

    def __init__(
        self, out_stream: Any, err_stream: Any, *, to_stderr: bool
    ) -> None:
        self._to_stderr = to_stderr
        self.stdout = _ThreadLocalStream(out_stream, is_err=False)
        self.stderr = _ThreadLocalStream(err_stream, is_err=True)

    def new_sink(self) -> _StageSink:
        return _StageSink(to_stderr=self._to_stderr)

    @contextlib.contextmanager
    def bind(self, sink: _StageSink) -> Iterator[None]:
        self.stdout.bind(sink)
        self.stderr.bind(sink)
        try:
            yield
        finally:
            self.stdout.unbind()
            self.stderr.unbind()


def _stage_forwarded(
    forwarded: dict[str, Any], precomputed_files: list[str] | None
) -> dict[str, Any]:
    kwargs = dict(forwarded)
    if precomputed_files is not None:
        kwargs["_precomputed_files"] = precomputed_files
    return kwargs


def _resolve_search_paths(paths: tuple[str, ...]) -> list[str]:
    if paths:
        return list(paths)
    try:
        return [str(find_project_root())]
    except ConfigError:
        return ["."]


def _discover_shared_files(
    config: Any,
    paths: list[str],
    *,
    skip_format: bool,
    skip_lint: bool,
) -> tuple[list[str] | None, list[str] | None]:
    """Discover stage inputs once when both format and lint are active.

    The same exclusion configuration (the usual case) yields one walk
    shared by both stages. When the two stages configure different
    excludes, each gets the list matching its own rules.
    """
    if skip_format or skip_lint:
        return None, None
    if list(config.format.exclude) == list(config.lint.exclude):
        shared = discover_gd_files_many(paths, config.format.exclude)
        return shared, shared
    return (
        discover_gd_files_many(paths, config.format.exclude),
        discover_gd_files_many(paths, config.lint.exclude),
    )


def _run_format_stage(
    config: Any,
    paths: list[str],
    forwarded: dict[str, Any],
    precomputed_files: list[str] | None,
) -> _StageOutcome:
    try:
        fmt_result = run_format(
            config,
            list(paths),
            check=True,
            **_stage_forwarded(forwarded, precomputed_files),
        )
        fmt_failed = (
            fmt_result.files_needing_format > 0 or fmt_result.files_skipped > 0
        )
        stage = {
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
        return _StageOutcome(stage=stage, code=1 if fmt_failed else 0)
    except Exception as e:  # runner errors are stage errors, not crashes
        code = getattr(e, "exit_code", 2)
        return _StageOutcome(
            stage=_error_stage(
                str(e), code, "failed" if code == 1 else "error"
            ),
            code=code if code in (1, 2) else 2,
            error=e,
            error_message=f"Error: {e}",
        )


def _run_lint_stage(
    config: Any,
    paths: list[str],
    report_format: str,
    forwarded: dict[str, Any],
    precomputed_files: list[str] | None,
) -> _StageOutcome:
    try:
        lint_result = run_lint(
            config,
            list(paths),
            "text",
            **_stage_forwarded(forwarded, precomputed_files),
        )
        if report_format == "text":
            format_lint_text(lint_result)
        lint_failed = bool(lint_result.errors)
        stage = {
            "status": "failed" if lint_failed else "passed",
            "files_checked": lint_result.files_checked,
            "error_count": len(lint_result.errors),
            "warning_count": len(lint_result.warnings),
            "errors": [_issue_data(i) for i in lint_result.errors],
            "warnings": [_issue_data(i) for i in lint_result.warnings],
        }
        return _StageOutcome(
            stage=stage,
            code=1 if lint_failed else 0,
            raw_kind="lint",
            raw=lint_result,
        )
    except Exception as e:
        code = getattr(e, "exit_code", 2)
        return _StageOutcome(
            stage=_error_stage(
                str(e), code, "failed" if code == 1 else "error"
            ),
            code=code if code in (1, 2) else 2,
            error=e,
            error_message=f"Error: {e}",
        )


def _run_test_stage(
    config: Any,
    *,
    coverage: bool,
    no_cache: bool,
    changed: bool,
) -> _StageOutcome:
    refusal = check_coverage_addon_gate() if coverage else None
    if refusal is not None:
        return _StageOutcome(
            stage=_error_stage(refusal, 2, "error"),
            code=2,
            error_entry=error_entry("AddonVersionError", refusal),
            error_message=refusal,
        )

    effective_snapshot_check = bool(
        config.test.snapshot_check
        or os.environ.get("CI", "").strip().lower() == "true"
    )
    try:
        test_result = run_native_test_command(
            config,
            coverage=coverage,
            no_exit_code=True,
            no_cache=no_cache,
            changed=changed,
            snapshot_check=effective_snapshot_check,
        )
        test_failed = test_result.failed > 0
        stage = {
            **_test_payload(test_result, "failed" if test_failed else "passed"),
            "status": "failed" if test_failed else "passed",
        }
        return _StageOutcome(
            stage=stage,
            code=1 if test_failed else 0,
            raw_kind="test",
            raw=test_result,
        )
    except TestFailureError as e:
        failed_result = getattr(e, "result", None)
        if failed_result is not None:
            stage = _test_payload(failed_result, "failed")
        else:
            stage = _error_stage(str(e), 1, "failed")
        return _StageOutcome(
            stage=stage,
            code=1,
            raw_kind="test" if failed_result is not None else None,
            raw=failed_result,
            error=e,
            error_message=f"Error: {e}",
        )
    except CoverageThresholdError as e:
        code = e.exit_code if e.exit_code in (1, 2) else 1
        threshold_result = getattr(e, "result", None)
        if threshold_result is not None:
            stage = _test_payload(threshold_result, "failed")
            stage.update(
                {
                    "error": str(e),
                    "exit_code": code,
                    "status": "failed" if code == 1 else "error",
                }
            )
        else:
            stage = _error_stage(
                str(e), code, "failed" if code == 1 else "error"
            )
        return _StageOutcome(
            stage=stage,
            code=code,
            raw_kind="test" if threshold_result is not None else None,
            raw=threshold_result,
            error=e,
            error_message=f"Error: {e}",
        )
    except Exception as e:
        code = getattr(e, "exit_code", 2)
        return _StageOutcome(
            stage=_error_stage(
                str(e), code, "failed" if code == 1 else "error"
            ),
            code=code if code in (1, 2) else 2,
            error=e,
            error_message=f"Error: {e}",
        )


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

    search_paths = _resolve_search_paths(paths)
    discovery_error: Exception | None = None
    try:
        format_files, lint_files = _discover_shared_files(
            config,
            search_paths,
            skip_format=skip_format,
            skip_lint=skip_lint,
        )
    except Exception as e:
        # Shared discovery is an optimization; record its failure as a
        # stage error instead of letting it escape the report envelope.
        discovery_error = e
        format_files = None
        lint_files = None

    def discovery_failure(error: Exception) -> _StageOutcome:
        code = getattr(error, "exit_code", 2)
        return _StageOutcome(
            stage=_error_stage(
                str(error), code, "failed" if code == 1 else "error"
            ),
            code=code if code in (1, 2) else 2,
            error=error,
            error_message=f"Error: {error}",
        )

    def apply_outcome(name: str, outcome: _StageOutcome) -> None:
        nonlocal exit_code
        stages[name] = outcome.stage
        if outcome.raw_kind is not None:
            raw[outcome.raw_kind] = outcome.raw
        if outcome.error_entry is not None:
            capture_error(outcome.error_entry)
        elif outcome.error is not None:
            capture_error(outcome.error)
        if outcome.error_message is not None:
            click.echo(outcome.error_message, err=True)
        exit_code = max(exit_code, outcome.code)

    def run_buffered_stages() -> None:
        original_out = sys.stdout
        original_err = sys.stderr
        capture = _StageCapture(
            original_out,
            original_err,
            to_stderr=report_format != "text",
        )
        outcomes: dict[str, _StageOutcome] = {}
        sinks: dict[str, _StageSink] = {}
        skipped: dict[str, str] = {}
        scan_holder: dict[str, Any] = {}

        def run_format_and_lint() -> None:
            try:
                if skip_format:
                    skipped["format"] = "--skip-format"
                elif discovery_error is not None:
                    outcomes["format"] = discovery_failure(discovery_error)
                else:
                    sink = capture.new_sink()
                    sinks["format"] = sink
                    with capture.bind(sink):
                        outcomes["format"] = _run_format_stage(
                            config,
                            search_paths,
                            forwarded,
                            format_files,
                        )
                if skip_lint:
                    skipped["lint"] = "--skip-lint"
                elif discovery_error is not None:
                    outcomes["lint"] = discovery_failure(discovery_error)
                else:
                    sink = capture.new_sink()
                    sinks["lint"] = sink
                    with capture.bind(sink):
                        outcomes["lint"] = _run_lint_stage(
                            config,
                            search_paths,
                            report_format,
                            forwarded,
                            lint_files,
                        )
            except BaseException as exc:  # pragma: no cover - defensive
                scan_holder["exception"] = exc

        # Native tests stay on the main thread so their SIGTERM handler
        # and KeyboardInterrupt cleanup behave as in serial mode. The
        # sequential format+lint stages run on a daemon worker.
        scan_thread: threading.Thread | None = None
        if not skip_test:
            scan_thread = threading.Thread(
                target=run_format_and_lint,
                name="gd-tools-check-format-lint",
                daemon=True,
            )

        sys.stdout = capture.stdout
        sys.stderr = capture.stderr
        try:
            if scan_thread is not None:
                scan_thread.start()
            else:
                run_format_and_lint()
            if skip_test:
                skipped["test"] = "--skip-test"
            else:
                test_sink = capture.new_sink()
                sinks["test"] = test_sink
                with capture.bind(test_sink):
                    outcomes["test"] = _run_test_stage(
                        config,
                        coverage=coverage,
                        no_cache=no_cache,
                        changed=changed,
                    )
            if scan_thread is not None:
                scan_thread.join()
                if "exception" in scan_holder:
                    raise scan_holder["exception"]
        finally:
            sys.stdout = original_out
            sys.stderr = original_err

        for name in _STAGE_ORDER:
            if name in skipped:
                stages[name] = _skipped_stage(skipped[name])
            if name in sinks:
                sinks[name].emit(original_out, original_err)
            if name in outcomes:
                apply_outcome(name, outcomes[name])

    if not fail_fast:
        run_buffered_stages()
        finish(exit_code)
        return

    # --- Fail-fast: sequential stages with early exit --------------------
    # --- Stage 1: format check -------------------------------------------
    if skip_format:
        stages["format"] = _skipped_stage("--skip-format")
    elif discovery_error is not None:
        apply_outcome("format", discovery_failure(discovery_error))
    else:
        with _stage_output(report_format):
            format_outcome = _run_format_stage(
                config, search_paths, forwarded, format_files
            )
        apply_outcome("format", format_outcome)

    if exit_code != 0:
        mark_skipped_from(1, "fail-fast")
        finish(exit_code)
        return

    # --- Stage 2: lint ----------------------------------------------------
    if skip_lint:
        stages["lint"] = _skipped_stage("--skip-lint")
    else:
        with _stage_output(report_format):
            lint_outcome = _run_lint_stage(
                config,
                search_paths,
                report_format,
                forwarded,
                lint_files,
            )
        apply_outcome("lint", lint_outcome)

    if exit_code != 0:
        mark_skipped_from(2, "fail-fast")
        finish(exit_code)
        return

    # --- Stage 3: test -----------------------------------------------------
    if skip_test:
        stages["test"] = _skipped_stage("--skip-test")
    else:
        with _stage_output(report_format):
            test_outcome = _run_test_stage(
                config,
                coverage=coverage,
                no_cache=no_cache,
                changed=changed,
            )
        apply_outcome("test", test_outcome)

    finish(exit_code)
