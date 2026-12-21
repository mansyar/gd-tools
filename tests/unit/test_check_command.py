"""Unit tests for the unified ``gd-tools check`` command.

The stage runners behind ``check`` (format, lint, native test) are
stubbed so the tests exercise the command layer only: stage order,
skip flags, ``--fail-fast``, exit codes, and the JSON/SARIF payloads.
Integration coverage with the real format/lint runners lives in
``tests/integration/test_check_cli.py``.
"""

from __future__ import annotations

import _thread
import json
import sys
import threading
import time
from unittest.mock import patch

import click
import pytest
from click.testing import CliRunner

from gd_tools.cli import cli
from gd_tools.commands.check import check as check_command
from gd_tools.config import GdToolsConfig
from gd_tools.errors import (
    ConfigError,
    CoverageThresholdError,
    GdToolsError,
    TestFailureError,
)
from gd_tools.format_runner import FormatResult
from gd_tools.lint_runner import LintIssue, LintResult
from gd_tools.test_results import TestDetail, TestResult

pytestmark = pytest.mark.unit


def _parse_envelope(result) -> dict:
    """Parse the single-line root ``--json`` envelope."""
    text = result.stdout
    assert text.count("\n") == 1, text
    payload = json.loads(text)
    assert payload["exit_code"] == result.exit_code, payload
    assert isinstance(payload["data"], dict)
    return payload


def _format_result(**overrides) -> FormatResult:
    values = {
        "files_checked": 2,
        "files_formatted": 0,
        "files_needing_format": 0,
        "files_needing_format_paths": [],
        "files_skipped": 0,
        "diffs": [],
    }
    values.update(overrides)
    return FormatResult(**values)


def _lint_issue(**overrides) -> LintIssue:
    values = {
        "file": "res://src/player.gd",
        "line": 42,
        "column": 1,
        "rule": "function-name",
        "message": "Bad name",
        "severity": "error",
    }
    values.update(overrides)
    return LintIssue(**values)


def _lint_result(errors=None) -> LintResult:
    return LintResult(files_checked=2, errors=errors or [], warnings=[])


def _test_result(*, total=3, passed=3, failed=0, skipped=0, details=None):
    return TestResult(
        total=total,
        passed=passed,
        failed=failed,
        skipped=skipped,
        duration=1.5,
        junit_xml_path=None,
        coverage_data_path=None,
        stdout="",
        stderr="",
        test_details=details or [],
    )


def _invoke(args, *, fmt=None, lint=None, test=None, order=None, config=None):
    """Invoke ``check`` with stubbed runners; optionally record order."""
    fmt = fmt if fmt is not None else _format_result()
    lint = lint if lint is not None else _lint_result()
    test = test if test is not None else _test_result()
    config = config if config is not None else GdToolsConfig()

    def _stage(name, value):
        def run(*_a, **_kw):
            if order is not None:
                order.append(name)
            if isinstance(value, BaseException):
                raise value
            return value

        return run

    patches = (
        patch(
            "gd_tools.commands.check.load_config",
            return_value=config,
        ),
        patch(
            "gd_tools.commands.check.run_format",
            side_effect=_stage("format", fmt),
        ),
        patch(
            "gd_tools.commands.check.run_lint", side_effect=_stage("lint", lint)
        ),
        patch(
            "gd_tools.commands.check.run_native_test_command",
            side_effect=_stage("test", test),
        ),
        patch(
            "gd_tools.commands.check.check_coverage_addon_gate",
            return_value=None,
        ),
    )
    with (
        patches[0] as mock_load,
        patches[1] as mock_format,
        patches[2] as mock_lint,
        patches[3] as mock_test,
        patches[4] as mock_gate,
    ):
        result = CliRunner().invoke(cli, args)
    mocks = {
        "load_config": mock_load,
        "run_format": mock_format,
        "run_lint": mock_lint,
        "run_native_test_command": mock_test,
        "check_coverage_addon_gate": mock_gate,
    }
    return result, mocks


# ---------------------------------------------------------------------------
# Stage orchestration and exit codes
# ---------------------------------------------------------------------------


def test_check_all_pass_exit_zero_and_stage_order():
    order = []
    result, mocks = _invoke(["check"], order=order)
    assert result.exit_code == 0, result.output
    # Format and lint run sequentially; test starts concurrently.
    assert set(order) == {"format", "lint", "test"}
    assert order.index("format") < order.index("lint")
    # The format stage always runs in check mode.
    _, kwargs = mocks["run_format"].call_args
    assert kwargs["check"] is True
    assert "format" in result.output


def test_check_format_failure_exit_one_continues_without_fail_fast():
    fmt = _format_result(
        files_needing_format=1, files_needing_format_paths=["res://a.gd"]
    )
    order = []
    result, _ = _invoke(["check"], fmt=fmt, order=order)
    assert result.exit_code == 1
    assert set(order) == {"format", "lint", "test"}
    assert order.index("format") < order.index("lint")


def test_check_lint_failure_exit_one():
    result, _ = _invoke(["check"], lint=_lint_result(errors=[_lint_issue()]))
    assert result.exit_code == 1


def test_check_test_failure_result_exit_one():
    result, _ = _invoke(["check"], test=_test_result(passed=2, failed=1))
    assert result.exit_code == 1


def test_check_test_failure_error_exit_one():
    error = TestFailureError("1 test(s) failed")
    error.result = _test_result(passed=2, failed=1)
    result, _ = _invoke(["check"], test=error)
    assert result.exit_code == 1
    assert "test" in result.output.lower()


def test_check_format_skipped_files_fail_stage():
    fmt = _format_result(files_checked=0, files_skipped=1)
    result, _ = _invoke(["check"], fmt=fmt)
    assert result.exit_code == 1


def test_check_config_error_exit_two():
    with (
        patch(
            "gd_tools.commands.check.load_config",
            side_effect=ConfigError("bad gd-tools.toml"),
        ),
        patch("gd_tools.commands.check.run_format") as mock_format,
        patch("gd_tools.commands.check.run_lint") as mock_lint,
        patch("gd_tools.commands.check.run_native_test_command") as mock_test,
    ):
        result = CliRunner().invoke(cli, ["--json", "check"])
    assert result.exit_code == 2
    mock_format.assert_not_called()
    mock_lint.assert_not_called()
    mock_test.assert_not_called()
    envelope = _parse_envelope(result)
    assert envelope["ok"] is False
    assert envelope["errors"][0]["code"] == "ConfigError"
    assert envelope["data"]["stages"]["format"]["status"] == "error"


def test_check_test_environment_error_exit_two():
    result, _ = _invoke(["check"], test=GdToolsError("Godot binary not found"))
    assert result.exit_code == 2


# ---------------------------------------------------------------------------
# Skip flags and fail-fast
# ---------------------------------------------------------------------------


def test_check_skip_format():
    result, mocks = _invoke(["check", "--skip-format"])
    assert result.exit_code == 0
    mocks["run_format"].assert_not_called()


def test_check_skip_lint():
    result, mocks = _invoke(["check", "--skip-lint"])
    assert result.exit_code == 0
    mocks["run_lint"].assert_not_called()


def test_check_skip_test():
    result, mocks = _invoke(["check", "--skip-test"])
    assert result.exit_code == 0
    mocks["run_native_test_command"].assert_not_called()


def test_check_all_skipped_exit_two_without_running_stages():
    result, mocks = _invoke(
        ["check", "--skip-format", "--skip-lint", "--skip-test"]
    )
    assert result.exit_code == 2
    mocks["run_format"].assert_not_called()
    mocks["run_lint"].assert_not_called()
    mocks["run_native_test_command"].assert_not_called()
    assert "all" in result.output.lower()
    assert "skip" in result.output.lower()


def test_check_fail_fast_stops_after_format_failure():
    fmt = _format_result(
        files_needing_format=1, files_needing_format_paths=["res://a.gd"]
    )
    result, mocks = _invoke(["--json", "check", "--fail-fast"], fmt=fmt)
    assert result.exit_code == 1
    mocks["run_lint"].assert_not_called()
    mocks["run_native_test_command"].assert_not_called()
    data = _parse_envelope(result)["data"]
    assert data["stages"]["format"]["status"] == "failed"
    assert data["stages"]["lint"]["status"] == "skipped"
    assert data["stages"]["lint"]["reason"] == "fail-fast"
    assert data["stages"]["test"]["status"] == "skipped"
    assert data["stages"]["test"]["reason"] == "fail-fast"
    assert data["skipped_stages"] == ["lint", "test"]


def test_check_fail_fast_stops_after_lint_failure():
    result, mocks = _invoke(
        ["check", "--fail-fast"], lint=_lint_result(errors=[_lint_issue()])
    )
    assert result.exit_code == 1
    mocks["run_native_test_command"].assert_not_called()


def test_check_fail_fast_text_summary_reports_skipped_stages():
    fmt = _format_result(
        files_needing_format=1, files_needing_format_paths=["res://a.gd"]
    )
    result, _ = _invoke(["check", "--fail-fast"], fmt=fmt)
    assert result.exit_code == 1
    assert "skipped" in result.output.lower()


def test_check_fail_fast_runs_stages_sequentially_in_order():
    order = []
    result, _ = _invoke(["check", "--fail-fast"], order=order)
    assert result.exit_code == 0, result.output
    assert order == ["format", "lint", "test"]


def test_check_fail_fast_stage_exception_stops_sequence():
    result, mocks = _invoke(
        ["--json", "check", "--fail-fast"],
        fmt=GdToolsError("format boom"),
    )
    assert result.exit_code == 2
    mocks["run_lint"].assert_not_called()
    mocks["run_native_test_command"].assert_not_called()
    data = _parse_envelope(result)["data"]
    assert data["stages"]["format"]["status"] == "error"
    assert data["stages"]["lint"]["reason"] == "fail-fast"
    assert data["stages"]["test"]["reason"] == "fail-fast"


def _invoke_custom(
    args,
    *,
    format_fn=None,
    lint_fn=None,
    test_fn=None,
    config=None,
):
    """Invoke ``check`` with custom stage callables."""
    with (
        patch(
            "gd_tools.commands.check.load_config",
            return_value=config if config is not None else GdToolsConfig(),
        ),
        patch(
            "gd_tools.commands.check.run_format",
            side_effect=format_fn or (lambda *_a, **_k: _format_result()),
        ),
        patch(
            "gd_tools.commands.check.run_lint",
            side_effect=lint_fn or (lambda *_a, **_k: _lint_result()),
        ),
        patch(
            "gd_tools.commands.check.run_native_test_command",
            side_effect=test_fn or (lambda *_a, **_k: _test_result()),
        ),
        patch(
            "gd_tools.commands.check.check_coverage_addon_gate",
            return_value=None,
        ),
    ):
        return CliRunner().invoke(cli, args)


def test_check_non_fail_fast_overlaps_format_and_test():
    barrier = threading.Barrier(2, timeout=5)
    seen = []

    def run_format(*_args, **_kwargs):
        barrier.wait()
        seen.append("format")
        return _format_result()

    def run_test(*_args, **_kwargs):
        barrier.wait()
        seen.append("test")
        return _test_result()

    result = _invoke_custom(
        ["check", "--skip-lint"], format_fn=run_format, test_fn=run_test
    )
    assert result.exit_code == 0, result.output
    assert set(seen) == {"format", "test"}


def test_check_non_fail_fast_overlaps_lint_and_test():
    barrier = threading.Barrier(2, timeout=5)
    seen = []

    def run_lint(*_args, **_kwargs):
        barrier.wait()
        seen.append("lint")
        return _lint_result()

    def run_test(*_args, **_kwargs):
        barrier.wait()
        seen.append("test")
        return _test_result()

    result = _invoke_custom(
        ["check", "--skip-format"], lint_fn=run_lint, test_fn=run_test
    )
    assert result.exit_code == 0, result.output
    assert set(seen) == {"lint", "test"}


def test_check_buffered_output_emitted_in_stage_order():
    test_done = threading.Event()

    def run_format(*_args, **_kwargs):
        assert test_done.wait(timeout=5), "test stage did not finish first"
        print("format-output")
        return _format_result()

    def run_lint(*_args, **_kwargs):
        print("lint-output")
        return _lint_result()

    def run_test(*_args, **_kwargs):
        print("test-output")
        test_done.set()
        return _test_result()

    result = _invoke_custom(
        ["check"],
        format_fn=run_format,
        lint_fn=run_lint,
        test_fn=run_test,
    )
    assert result.exit_code == 0, result.output
    out = result.output
    assert (
        out.index("format-output")
        < out.index("lint-output")
        < out.index("test-output")
    )


def test_check_concurrent_errors_captured_in_stage_order():
    test_started = threading.Event()

    def run_format(*_args, **_kwargs):
        assert test_started.wait(timeout=5)
        raise GdToolsError("format boom")

    def run_test(*_args, **_kwargs):
        test_started.set()
        raise GdToolsError("test boom")

    result = _invoke_custom(
        ["--json", "check", "--skip-lint"],
        format_fn=run_format,
        test_fn=run_test,
    )
    assert result.exit_code == 2
    envelope = _parse_envelope(result)
    assert [entry["message"] for entry in envelope["errors"]] == [
        "format boom",
        "test boom",
    ]


def test_check_concurrent_stages_serialized_in_stage_order():
    result, _ = _invoke(["--json", "check"])
    assert result.exit_code == 0, result.output
    stages = _parse_envelope(result)["data"]["stages"]
    assert list(stages) == ["format", "lint", "test"]


@pytest.mark.parametrize(
    "report_format", ["text", "json", "sarif", "github-actions"]
)
def test_check_output_independent_of_completion_order(report_format):
    fmt = _format_result(
        files_needing_format=1, files_needing_format_paths=["res://a.gd"]
    )
    lint = _lint_result(errors=[_lint_issue()])
    test = _test_result(passed=2, failed=1)

    def run_case(*, test_first: bool):
        test_done = threading.Event()
        format_done = threading.Event()

        def run_format(*_args, **_kwargs):
            if test_first:
                assert test_done.wait(timeout=5)
            format_done.set()
            return fmt

        def run_lint(*_args, **_kwargs):
            return lint

        def run_test(*_args, **_kwargs):
            if test_first:
                test_done.set()
            else:
                assert format_done.wait(timeout=5)
            return test

        return _invoke_custom(
            ["check", "--report-format", report_format],
            format_fn=run_format,
            lint_fn=run_lint,
            test_fn=run_test,
        )

    first = run_case(test_first=True)
    second = run_case(test_first=False)
    assert first.exit_code == 1, first.output
    assert second.exit_code == 1, second.output
    assert first.output == second.output


def _run_interrupted_check(*, fail_fast: bool):
    """Invoke ``check`` on this (main) thread and interrupt its test stage."""
    test_started = threading.Event()
    test_release = threading.Event()
    test_cleaned = threading.Event()
    ran_on_main_thread = False

    def blocking_test(*_args, **_kwargs):
        nonlocal ran_on_main_thread
        ran_on_main_thread = (
            threading.current_thread() is threading.main_thread()
        )
        test_started.set()
        deadline = time.monotonic() + 2.0
        try:
            while not test_release.is_set() and time.monotonic() < deadline:
                time.sleep(0.01)
        finally:
            test_cleaned.set()
        return _test_result()

    def send_interrupt():
        if test_started.wait(timeout=5):
            _thread.interrupt_main()

    interrupter = threading.Thread(target=send_interrupt, daemon=True)
    original_out = sys.stdout
    original_err = sys.stderr
    raised: BaseException | None = None
    elapsed = 0.0

    with (
        patch(
            "gd_tools.commands.check.load_config",
            return_value=GdToolsConfig(),
        ),
        patch(
            "gd_tools.commands.check.run_format",
            return_value=_format_result(),
        ),
        patch("gd_tools.commands.check.run_lint", return_value=_lint_result()),
        patch(
            "gd_tools.commands.check.run_native_test_command",
            side_effect=blocking_test,
        ),
        patch(
            "gd_tools.commands.check.check_coverage_addon_gate",
            return_value=None,
        ),
    ):
        ctx = click.Context(check_command, info_name="check")
        interrupter.start()
        started = time.monotonic()
        try:
            with ctx:
                check_command.callback(
                    (),
                    False,
                    False,
                    False,
                    False,
                    False,
                    fail_fast,
                    False,
                    None,
                    "text",
                )
        except BaseException as exc:
            raised = exc
        finally:
            elapsed = time.monotonic() - started
            test_release.set()
            interrupter.join(timeout=5)

    return (
        raised,
        elapsed,
        test_cleaned.is_set(),
        ran_on_main_thread,
        sys.stdout is original_out,
        sys.stderr is original_err,
    )


def test_check_non_fail_fast_interrupt_propagates_and_cleans_up():
    """Ctrl+C while the concurrent test stage blocks cancels promptly,
    restores process streams, and propagates like the fail-fast path."""
    outcomes = {
        fail_fast: _run_interrupted_check(fail_fast=fail_fast)
        for fail_fast in (False, True)
    }
    for fail_fast, outcome in outcomes.items():
        (
            raised,
            elapsed,
            cleaned,
            ran_on_main_thread,
            stdout_restored,
            stderr_restored,
        ) = outcome
        assert isinstance(raised, KeyboardInterrupt), (fail_fast, raised)
        assert elapsed < 1.0, (fail_fast, elapsed)
        assert cleaned, fail_fast
        assert ran_on_main_thread, fail_fast
        assert stdout_restored, fail_fast
        assert stderr_restored, fail_fast


# ---------------------------------------------------------------------------
# Shared file discovery
# ---------------------------------------------------------------------------


def test_check_shares_one_discovery_pass_between_format_and_lint():
    with patch(
        "gd_tools.commands.check.discover_gd_files_many",
        return_value=["res://shared.gd"],
    ) as discover:
        result, mocks = _invoke(["check"])
    assert result.exit_code == 0, result.output
    assert discover.call_count == 1
    assert discover.call_args.args[1] == GdToolsConfig().format.exclude
    fmt_kwargs = mocks["run_format"].call_args.kwargs
    lint_kwargs = mocks["run_lint"].call_args.kwargs
    assert fmt_kwargs["_precomputed_files"] == ["res://shared.gd"]
    assert lint_kwargs["_precomputed_files"] == ["res://shared.gd"]
    assert fmt_kwargs["_precomputed_files"] is lint_kwargs["_precomputed_files"]


def test_check_skipping_a_stage_leaves_discovery_to_runner():
    with patch("gd_tools.commands.check.discover_gd_files_many") as discover:
        result, mocks = _invoke(["check", "--skip-format"])
    assert result.exit_code == 0, result.output
    discover.assert_not_called()
    assert "_precomputed_files" not in mocks["run_lint"].call_args.kwargs


def test_check_different_excludes_discover_per_stage():
    config = GdToolsConfig()
    config.format.exclude = ["fmt_excluded"]
    config.lint.exclude = ["lint_excluded"]
    with patch(
        "gd_tools.commands.check.discover_gd_files_many",
        side_effect=[["fmt.gd"], ["lint.gd"]],
    ) as discover:
        result, mocks = _invoke(["check"], config=config)
    assert result.exit_code == 0, result.output
    assert [call.args[1] for call in discover.call_args_list] == [
        ["fmt_excluded"],
        ["lint_excluded"],
    ]
    fmt_kwargs = mocks["run_format"].call_args.kwargs
    lint_kwargs = mocks["run_lint"].call_args.kwargs
    assert fmt_kwargs["_precomputed_files"] == ["fmt.gd"]
    assert lint_kwargs["_precomputed_files"] == ["lint.gd"]


def test_check_shared_discovery_error_is_recorded_as_stage_error():
    with patch(
        "gd_tools.commands.check.discover_gd_files_many",
        side_effect=OSError("discovery boom"),
    ):
        result, mocks = _invoke(["--json", "check"])
    assert result.exit_code == 2
    envelope = _parse_envelope(result)
    data = envelope["data"]
    for stage in ("format", "lint"):
        assert data["stages"][stage]["status"] == "error"
        assert "discovery boom" in data["stages"][stage]["error"]
    assert data["stages"]["test"]["status"] == "passed"
    mocks["run_format"].assert_not_called()
    mocks["run_lint"].assert_not_called()
    assert envelope["errors"]


def test_check_fail_fast_shared_discovery_error_stops_sequence():
    with patch(
        "gd_tools.commands.check.discover_gd_files_many",
        side_effect=OSError("discovery boom"),
    ):
        result, mocks = _invoke(["--json", "check", "--fail-fast"])
    assert result.exit_code == 2
    data = _parse_envelope(result)["data"]
    assert data["stages"]["format"]["status"] == "error"
    assert data["stages"]["lint"]["reason"] == "fail-fast"
    assert data["stages"]["test"]["reason"] == "fail-fast"
    mocks["run_format"].assert_not_called()
    mocks["run_lint"].assert_not_called()
    mocks["run_native_test_command"].assert_not_called()


# ---------------------------------------------------------------------------
# Forwarded options
# ---------------------------------------------------------------------------


def test_check_forwarded_options():
    result, mocks = _invoke(
        [
            "check",
            "--coverage",
            "--changed",
            "--no-cache",
            "-j",
            "3",
        ]
    )
    assert result.exit_code == 0, result.output
    mocks["check_coverage_addon_gate"].assert_called_once_with()
    test_kwargs = mocks["run_native_test_command"].call_args.kwargs
    assert test_kwargs["coverage"] is True
    assert test_kwargs["changed"] is True
    assert test_kwargs["no_cache"] is True
    format_kwargs = mocks["run_format"].call_args.kwargs
    assert format_kwargs["jobs"] == 3
    assert format_kwargs["use_cache"] is False
    lint_kwargs = mocks["run_lint"].call_args.kwargs
    assert lint_kwargs["jobs"] == 3
    assert lint_kwargs["use_cache"] is False


def test_check_coverage_gate_refusal_is_environment_error():
    result, mocks = _invoke(["check", "--coverage"], test=_test_result())
    # Re-invoke with a refusing gate to keep the other stubs in place.
    assert result.exit_code == 0
    with (
        patch(
            "gd_tools.commands.check.load_config",
            return_value=GdToolsConfig(),
        ),
        patch(
            "gd_tools.commands.check.run_format",
            return_value=_format_result(),
        ),
        patch("gd_tools.commands.check.run_lint", return_value=_lint_result()),
        patch("gd_tools.commands.check.run_native_test_command") as mock_test,
        patch(
            "gd_tools.commands.check.check_coverage_addon_gate",
            return_value="Error: Coverage addon is outdated. Run gd-tools init.",
        ),
    ):
        refused = CliRunner().invoke(cli, ["check", "--coverage"])
    assert refused.exit_code == 2
    mock_test.assert_not_called()
    assert "outdated" in refused.output

    # Under root --json the refusal surfaces as an AddonVersionError
    # entry, not a generic CommandError (FR-4 parity).
    with (
        patch(
            "gd_tools.commands.check.load_config",
            return_value=GdToolsConfig(),
        ),
        patch(
            "gd_tools.commands.check.run_format",
            return_value=_format_result(),
        ),
        patch("gd_tools.commands.check.run_lint", return_value=_lint_result()),
        patch("gd_tools.commands.check.run_native_test_command") as mock_test2,
        patch(
            "gd_tools.commands.check.check_coverage_addon_gate",
            return_value="Error: Coverage addon is outdated. Run gd-tools init.",
        ),
    ):
        refused_json = CliRunner().invoke(
            cli, ["--json", "check", "--coverage"]
        )
    assert refused_json.exit_code == 2
    mock_test2.assert_not_called()
    envelope = _parse_envelope(refused_json)
    assert envelope["ok"] is False
    assert envelope["errors"][0]["code"] == "AddonVersionError"
    assert "outdated" in envelope["errors"][0]["message"]
    assert envelope["data"]["exit_code"] == 2
    assert envelope["data"]["stages"]["test"]["status"] == "error"


def test_check_later_environment_error_takes_precedence_over_failure():
    """Exit 2 from a later stage must not be masked by an earlier exit 1."""
    fmt = _format_result(
        files_needing_format=1, files_needing_format_paths=["res://a.gd"]
    )
    result, _ = _invoke(["check"], fmt=fmt, lint=ConfigError("bad config"))
    assert result.exit_code == 2


def test_check_test_environment_error_takes_precedence_over_lint_failure():
    result, _ = _invoke(
        ["check"],
        lint=_lint_result(errors=[_lint_issue()]),
        test=GdToolsError("Godot binary not found"),
    )
    assert result.exit_code == 2


def test_check_all_skipped_text_summary_printed_once():
    result, _ = _invoke(
        ["check", "--skip-format", "--skip-lint", "--skip-test"]
    )
    assert result.exit_code == 2
    for name in ("format", "lint", "test"):
        assert result.output.count(f"{name}: skipped") == 1


def test_check_github_actions_no_blank_line_when_no_annotations():
    result, _ = _invoke(["check", "--report-format", "github-actions"])
    assert result.exit_code == 0
    assert result.stdout == ""


def test_check_coverage_threshold_error_exit_one():
    result, _ = _invoke(
        ["check", "--coverage"],
        test=CoverageThresholdError("coverage below threshold"),
    )
    assert result.exit_code == 1


# ---------------------------------------------------------------------------
# JSON modes
# ---------------------------------------------------------------------------


def test_check_root_json_envelope_all_pass():
    result, _ = _invoke(["--json", "check"])
    assert result.exit_code == 0
    envelope = _parse_envelope(result)
    assert envelope["command"] == "check"
    assert envelope["ok"] is True
    data = envelope["data"]
    assert data["all_passed"] is True
    assert data["status"] == "passed"
    assert data["stages"]["lint"]["error_count"] == 0
    assert data["stages"]["test"]["passed"] == 3


def test_check_root_json_envelope_lint_failure():
    result, _ = _invoke(
        ["--json", "check"], lint=_lint_result(errors=[_lint_issue()])
    )
    assert result.exit_code == 1
    data = _parse_envelope(result)["data"]
    assert data["all_passed"] is False
    assert data["failed_stages"] == ["lint"]
    assert data["stages"]["lint"]["errors"][0]["rule"] == "function-name"


def test_check_report_format_json_without_root_json():
    """``--report-format json`` emits the payload on stdout by itself."""
    result, _ = _invoke(["check", "--report-format", "json"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert data["all_passed"] is True
    assert data["stages"]["format"]["status"] == "passed"
    assert data["stages"]["test"]["status"] == "passed"


def test_check_report_format_json_reports_failures():
    fmt = _format_result(
        files_needing_format=1, files_needing_format_paths=["res://a.gd"]
    )
    result, _ = _invoke(["check", "--report-format", "json"], fmt=fmt)
    assert result.exit_code == 1
    data = json.loads(result.stdout)
    assert data["stages"]["format"]["files_needing_format_paths"] == [
        "res://a.gd"
    ]


# ---------------------------------------------------------------------------
# SARIF and GitHub Actions modes
# ---------------------------------------------------------------------------


def _sarif_results(result):
    data = json.loads(result.stdout)
    assert data["$schema"].endswith("sarif-2.1.0.json")
    assert data["version"] == "2.1.0"
    driver = data["runs"][0]["tool"]["driver"]
    assert driver["name"] == "gd-tools"
    assert driver["version"]
    return data["runs"][0]["results"]


def test_check_sarif_combines_format_and_lint_issues():
    fmt = _format_result(
        files_needing_format=1, files_needing_format_paths=["res://src/a.gd"]
    )
    result, _ = _invoke(
        ["check", "--report-format", "sarif"],
        fmt=fmt,
        lint=_lint_result(errors=[_lint_issue()]),
    )
    assert result.exit_code == 1
    results = _sarif_results(result)
    rules = {item["ruleId"] for item in results}
    assert rules == {"format-check", "function-name"}
    format_result = next(i for i in results if i["ruleId"] == "format-check")
    location = format_result["locations"][0]["physicalLocation"]
    assert location["artifactLocation"] == {"uri": "src/a.gd"}


def test_check_sarif_clean_results_empty():
    result, _ = _invoke(["check", "--report-format", "sarif"])
    assert result.exit_code == 0
    assert _sarif_results(result) == []


def test_check_sarif_includes_test_failures():
    details = [
        TestDetail(
            name="test_math",
            suite="TestCalc",
            status="fail",
            message="1 != 2",
            duration=0.1,
        )
    ]
    result, _ = _invoke(
        ["check", "--report-format", "sarif"],
        test=_test_result(passed=0, failed=1, details=details),
    )
    assert result.exit_code == 1
    results = _sarif_results(result)
    (item,) = results
    assert item["ruleId"] == "test-failure"
    assert "TestCalc.test_math" in item["message"]["text"]


def _test_detail_with_location(location):
    return TestDetail(
        name="test_math",
        suite="TestCalc",
        status="fail",
        message="1 != 2",
        duration=0.1,
        diagnostics={"location": location},
    )


@pytest.mark.parametrize(
    ("location", "expected_uri", "expected_line", "expected_column"),
    [
        ("res://path/test.gd:42", "path/test.gd", 42, None),
        ("res://path/test.gd:42:7", "path/test.gd", 42, 7),
        (r"C:\proj\test.gd:42", "C:/proj/test.gd", 42, None),
    ],
)
def test_check_sarif_parses_test_failure_locations(
    location, expected_uri, expected_line, expected_column
):
    """Trailing :line/:col split off without mangling res:// or drives."""
    details = [_test_detail_with_location(location)]
    result, _ = _invoke(
        ["check", "--report-format", "sarif"],
        test=_test_result(passed=0, failed=1, details=details),
    )
    assert result.exit_code == 1
    results = _sarif_results(result)
    (item,) = results
    assert item["ruleId"] == "test-failure"
    physical = item["locations"][0]["physicalLocation"]
    assert physical["artifactLocation"] == {"uri": expected_uri}
    assert physical["region"]["startLine"] == expected_line
    if expected_column is None:
        assert "startColumn" not in physical["region"]
    else:
        assert physical["region"]["startColumn"] == expected_column


def test_check_sarif_line_only_location_is_not_a_uri():
    """``line 42`` has no file: SARIF must not use it as the artifact URI."""
    details = [_test_detail_with_location("line 42")]
    result, _ = _invoke(
        ["check", "--report-format", "sarif"],
        test=_test_result(passed=0, failed=1, details=details),
    )
    assert result.exit_code == 1
    results = _sarif_results(result)
    (item,) = results
    assert item["ruleId"] == "test-failure"
    assert "locations" not in item


@pytest.mark.parametrize(
    ("location", "expected_annotation"),
    [
        (
            "res://path/test.gd:42",
            "::error file=path/test.gd,line=42,title=test-failure::",
        ),
        (
            "res://path/test.gd:42:7",
            "::error file=path/test.gd,line=42,title=test-failure::",
        ),
        (
            r"C:\proj\test.gd:42",
            "::error file=C%3A/proj/test.gd,line=42,title=test-failure::",
        ),
        (
            "line 42",
            "::error line=42,title=test-failure::",
        ),
    ],
)
def test_check_github_actions_parses_test_failure_locations(
    location, expected_annotation
):
    """GitHub annotations carry the parsed file/line, never the raw string."""
    details = [_test_detail_with_location(location)]
    result, _ = _invoke(
        ["check", "--report-format", "github-actions"],
        test=_test_result(passed=0, failed=1, details=details),
    )
    assert result.exit_code == 1
    assert expected_annotation in result.stdout
    if location == "line 42":
        assert "file=line" not in result.stdout


def test_check_sarif_under_root_json_stays_envelope():
    result, _ = _invoke(
        ["--json", "check", "--report-format", "sarif"],
        lint=_lint_result(errors=[_lint_issue()]),
    )
    assert result.exit_code == 1
    data = _parse_envelope(result)["data"]
    assert data["stages"]["lint"]["error_count"] == 1


def test_check_github_actions_annotations():
    fmt = _format_result(
        files_needing_format=1, files_needing_format_paths=["res://src/a.gd"]
    )
    result, _ = _invoke(
        ["check", "--report-format", "github-actions"],
        fmt=fmt,
        lint=_lint_result(errors=[_lint_issue()]),
    )
    assert result.exit_code == 1
    assert "::error file=src/a.gd" in result.stdout
    assert "::error file=src/player.gd" in result.stdout
    assert "function-name" in result.stdout


def test_check_help_lists_flags():
    result = CliRunner().invoke(cli, ["check", "--help"])
    assert result.exit_code == 0
    for flag in (
        "--skip-format",
        "--skip-lint",
        "--skip-test",
        "--coverage",
        "--changed",
        "--fail-fast",
        "--no-cache",
        "--jobs",
        "--report-format",
    ):
        assert flag in result.output
