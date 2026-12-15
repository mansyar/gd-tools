"""Phase 3: compact failure output and uncovered-coverage range summaries.

Covers the pure formatters (line-range coalescing, compact test failures)
and their wiring into the ``--json`` envelopes and ``--compact`` terminal
output of the ``test`` and ``coverage show`` commands.
"""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest
from click.testing import CliRunner

from gd_tools.cli import cli
from gd_tools.config import GdToolsConfig
from gd_tools.coverage import reporter
from gd_tools.coverage.reporter import (
    FileSummary,
    _format_line_ranges,
    build_uncovered_summaries,
    build_uncovered_summary,
)
from gd_tools.errors import CoverageThresholdError, TestFailureError
from gd_tools.output import is_compact_mode, set_compact_mode
from gd_tools.test_results import (
    COMPACT_MESSAGE_LIMIT,
    COMPACT_SNIPPET_LIMIT,
    TestDetail,
    TestResult,
    build_compact_failures,
    format_compact_failure,
    format_test_results,
)

pytestmark = pytest.mark.unit


def _file_summary(
    *,
    path: str = "res://player.gd",
    lines: list[int] | None = None,
    branches: list[int] | None = None,
    branch_types: list[str] | None = None,
) -> FileSummary:
    """Build a FileSummary with only the fields the formatters need."""
    return FileSummary(
        file_id=0,
        path=path,
        line_rate=0.5,
        branch_rate=0.5,
        covered_lines=0,
        total_lines=10,
        covered_branches=0,
        total_branches=len(branches or []),
        uncovered_lines=list(lines or []),
        uncovered_branches=list(branches or []),
        uncovered_branch_types=list(branch_types or []),
    )


def _failing_result(detail: TestDetail | None = None) -> TestResult:
    """Build a TestResult carrying one failing test."""
    detail = detail or TestDetail(
        name="test_move",
        suite="PlayerTests",
        status="fail",
        message="Expected 5 but got 3",
        duration=0.1,
    )
    return TestResult(
        total=1,
        passed=0,
        failed=1,
        skipped=0,
        duration=0.1,
        junit_xml_path=None,
        coverage_data_path=None,
        stdout="godot output",
        stderr="godot error",
        test_details=[detail],
    )


def _passing_result() -> TestResult:
    """Build a passing TestResult with no failing details."""
    return TestResult(
        total=1,
        passed=1,
        failed=0,
        skipped=0,
        duration=0.1,
        junit_xml_path=None,
        coverage_data_path=None,
        stdout="",
        stderr="",
        test_details=[],
    )


def _invoke_test(args: list[str], *, failing: bool = False):
    """Invoke ``test`` with the native runner stubbed."""
    if failing:
        error = TestFailureError("1 test(s) failed")
        error.result = _failing_result()
        runner_stub = {"side_effect": error}
    else:
        runner_stub = {"return_value": _passing_result()}
    with (
        patch(
            "gd_tools.commands.test.load_config", return_value=GdToolsConfig()
        ),
        patch("gd_tools.commands.test.run_native_test_command", **runner_stub),
    ):
        return CliRunner().invoke(cli, args)


# --- Line-range coalescing helpers ---


def test_line_ranges_coalesce_consecutive_numbers():
    """Sorted unique lines collapse into consecutive ranges."""
    assert _format_line_ranges([1, 2, 3, 7]) == "1-3, 7"
    assert _format_line_ranges([7, 3, 2, 1]) == "1-3, 7"
    assert _format_line_ranges([7]) == "7"
    assert _format_line_ranges([]) == ""


def test_uncovered_summary_formats_ranges_and_branch_annotation():
    """A per-file summary reads ``12-15, 22 [branch 28]``."""
    summary = build_uncovered_summary(
        _file_summary(
            lines=[12, 13, 14, 15, 22],
            branches=[28],
            branch_types=["if_true"],
        )
    )
    assert summary["path"] == "res://player.gd"
    assert summary["uncovered_lines"] == "12-15, 22"
    assert summary["uncovered_line_ranges"] == ["12-15", "22"]
    assert summary["branch_annotation"] == "[branch 28]"
    assert summary["summary"] == "res://player.gd: 12-15, 22 [branch 28]"


def test_uncovered_summary_multiple_branches_are_deterministic():
    """Multiple uncovered branch lines use one compact bracket list."""
    summary = build_uncovered_summary(
        _file_summary(
            lines=[1],
            branches=[30, 28, 30],
            branch_types=["if_true", "else", "if_false"],
        )
    )
    assert summary["branch_annotation"] == "[branch 28, 30]"
    assert summary["summary"] == "res://player.gd: 1 [branch 28, 30]"


def test_uncovered_summary_keeps_branches_with_missing_types():
    """F6: a short branch-type list must not silently drop entries."""
    summary = build_uncovered_summary(
        _file_summary(
            lines=[1],
            branches=[10, 20],
            branch_types=["if_true"],
        )
    )
    assert summary["uncovered_branches"] == [
        {"line": 10, "type": "if"},
        {"line": 20, "type": "unknown"},
    ]


def test_uncovered_summary_keeps_extra_branch_types():
    """F6: extra branch types are retained with an unknown line."""
    summary = build_uncovered_summary(
        _file_summary(
            lines=[1],
            branches=[10],
            branch_types=["if_true", "else"],
        )
    )
    assert summary["uncovered_branches"] == [
        {"line": 10, "type": "if"},
        {"line": "unknown", "type": "else"},
    ]


def test_uncovered_summaries_omit_covered_files_and_empty_input():
    """Fully covered files and empty coverage produce no summaries."""
    covered = _file_summary(lines=[], branches=[])
    assert build_uncovered_summary(covered)["summary"] == "res://player.gd"
    assert build_uncovered_summaries([covered]) == []
    assert build_uncovered_summaries([]) == []


def test_uncovered_summaries_are_sorted_by_path():
    """Summaries are deterministic regardless of input order."""
    b = _file_summary(path="res://b.gd", lines=[2])
    a = _file_summary(path="res://a.gd", lines=[1])
    summaries = build_uncovered_summaries([b, a])
    assert [item["path"] for item in summaries] == [
        "res://a.gd",
        "res://b.gd",
    ]


# --- Compact test-failure helpers ---


def test_compact_failure_caps_message_and_snippet():
    """Long multi-line failures are capped and keep a location."""
    message = "first line\nsecond line\nthird line\nfourth line"
    detail = TestDetail(
        name="test_long",
        suite="Suite",
        status="fail",
        message=message,
        duration=0.1,
        diagnostics={"file": "res://a.gd", "line": 42},
    )
    entry = build_compact_failures([detail])[0]
    assert entry["suite"] == "Suite"
    assert entry["test"] == "test_long"
    assert entry["location"] == "res://a.gd:42"
    assert len(entry["message"]) <= COMPACT_MESSAGE_LIMIT
    assert len(entry["snippet"]) <= COMPACT_SNIPPET_LIMIT
    assert entry["message"] == "first line"


def test_compact_failure_handles_empty_message_and_missing_location():
    """Empty messages and absent diagnostics do not crash or fabricate data."""
    detail = TestDetail(
        name="test_empty",
        suite="Suite",
        status="fail",
        message="",
        duration=0.1,
    )
    entry = build_compact_failures([detail])[0]
    assert entry["message"] == ""
    assert "location" not in entry
    assert "snippet" not in entry


def test_compact_failure_skips_non_fail_details():
    """Only ``fail`` details become compact failures."""
    details = [
        TestDetail("pass", "Suite", "pass", "", 0.1),
        TestDetail("skip", "Suite", "skip", "", 0.1),
        TestDetail("fail", "Suite", "fail", "boom", 0.1),
    ]
    entries = build_compact_failures(details)
    assert len(entries) == 1
    assert entries[0]["test"] == "fail"


def test_format_compact_failure_renders_location_inline():
    """Compact terminal lines are ``suite.test (loc): message``."""
    rendered = format_compact_failure(
        {
            "suite": "PlayerTests",
            "test": "test_move",
            "location": "res://player.gd:12",
            "message": "Expected 5 but got 3",
        }
    )
    assert rendered == (
        "PlayerTests.test_move (res://player.gd:12): Expected 5 but got 3"
    )


# --- CLI wiring: JSON payloads ---


def test_test_json_failure_payload_has_compact_failures():
    """``--json test`` carries compact failures for a failing run."""
    result = _invoke_test(["--json", "test"], failing=True)
    assert result.exit_code == 1
    envelope = json.loads(result.stdout)
    assert envelope["data"]["status"] == "failed"
    failures = envelope["data"]["failures"]
    assert len(failures) == 1
    assert failures[0]["suite"] == "PlayerTests"
    assert failures[0]["test"] == "test_move"
    assert failures[0]["message"] == "Expected 5 but got 3"


def test_test_json_success_payload_has_empty_failures():
    """A passing ``--json test`` reports an empty failures list."""
    result = _invoke_test(["--json", "test"])
    assert result.exit_code == 0
    assert json.loads(result.stdout)["data"]["failures"] == []


def test_coverage_show_json_payload_has_uncovered_summaries():
    """``--json coverage show`` carries compact uncovered summaries."""

    def fake_show(
        config, *, min_percent, min_branch_percent, uncovered_out, summary_out
    ):
        summary_out.update({"line_rate": 0.75, "branch_rate": 0.5})
        uncovered_out.extend(
            [
                {
                    "path": "res://player.gd",
                    "uncovered_lines": "12-15, 22",
                    "uncovered_line_ranges": ["12-15", "22"],
                    "uncovered_branches": [],
                    "branch_annotation": "[branch 28]",
                    "summary": "res://player.gd: 12-15, 22 [branch 28]",
                }
            ]
        )

    with (
        patch(
            "gd_tools.commands.coverage.load_config",
            return_value=GdToolsConfig(),
        ),
        patch(
            "gd_tools.commands.coverage.show_coverage_summary",
            side_effect=fake_show,
        ),
    ):
        result = CliRunner().invoke(cli, ["--json", "coverage", "show"])
    assert result.exit_code == 0
    data = json.loads(result.stdout)["data"]
    assert data["status"] == "ok"
    assert data["summary"]["line_rate"] == 0.75
    assert data["summary"]["branch_rate"] == 0.5
    assert data["uncovered"][0]["summary"] == (
        "res://player.gd: 12-15, 22 [branch 28]"
    )


def test_coverage_show_threshold_failure_payload_keeps_uncovered():
    """The threshold-failure payload also carries uncovered summaries."""

    def fake_show(
        config, *, min_percent, min_branch_percent, uncovered_out, summary_out
    ):
        uncovered_out.extend(
            [
                {
                    "path": "res://player.gd",
                    "summary": "res://player.gd: 12-15",
                }
            ]
        )
        raise CoverageThresholdError("below threshold")

    with (
        patch(
            "gd_tools.commands.coverage.load_config",
            return_value=GdToolsConfig(),
        ),
        patch(
            "gd_tools.commands.coverage.show_coverage_summary",
            side_effect=fake_show,
        ),
    ):
        result = CliRunner().invoke(cli, ["--json", "coverage", "show"])
    assert result.exit_code == 1
    data = json.loads(result.stdout)["data"]
    assert data["status"] == "failed"
    assert data["uncovered"][0]["summary"] == "res://player.gd: 12-15"


# --- CLI wiring: compact terminal output ---


def test_test_compact_terminal_output_suppresses_verbose_dump(capsys):
    """Compact test output prints one line per failure, no Godot dump."""
    set_compact_mode(True)
    format_test_results(_failing_result())
    captured = capsys.readouterr().out
    assert "PlayerTests.test_move: Expected 5 but got 3" in captured
    assert "Godot stdout" not in captured
    assert "✗" not in captured
    assert "1 failed, 0 passed" in captured


def test_test_default_output_unchanged(capsys):
    """Without compact mode the verbose failure rendering stays intact."""
    format_test_results(_failing_result())
    captured = capsys.readouterr().out
    assert "✗" in captured
    assert "Godot stdout" in captured


def test_test_cli_compact_flag_is_applied():
    """The ``test --compact`` flag turns on compact mode in the callback."""
    seen: list[bool] = []

    def fake_runner(*args, **kwargs):
        seen.append(is_compact_mode())
        return _passing_result()

    with (
        patch(
            "gd_tools.commands.test.load_config", return_value=GdToolsConfig()
        ),
        patch(
            "gd_tools.commands.test.run_native_test_command",
            side_effect=fake_runner,
        ),
    ):
        result = CliRunner().invoke(cli, ["test", "--compact"])
    assert result.exit_code == 0
    assert seen == [True]


def test_coverage_show_compact_terminal_output(tmp_path):
    """``coverage show --compact`` prints plain per-file summary lines."""
    uncovered = build_uncovered_summaries([_file_summary(lines=[12, 13])])
    plan = MagicMock(files=[])
    data = MagicMock(files=[])
    summary = MagicMock(line_rate=0.5, branch_rate=0.5)
    with (
        patch(
            "gd_tools.commands.coverage.load_config",
            return_value=GdToolsConfig(),
        ),
        patch(
            "gd_tools.coverage.orchestrator.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.coverage.orchestrator.plan_generator.read_plan_json",
            return_value=plan,
        ),
        patch.object(reporter, "read_coverage_json", return_value=data),
        patch.object(reporter, "compute_summary", return_value=summary),
        patch.object(
            reporter, "build_uncovered_summaries", return_value=uncovered
        ),
    ):
        result = CliRunner().invoke(cli, ["coverage", "show", "--compact"])
    assert result.exit_code == 0
    assert "Coverage: 50.0% lines, 50.0% branches" in result.output
    assert "res://player.gd:" in result.output
    assert "Coverage Summary" not in result.output


def test_coverage_show_default_output_unchanged():
    """Without --compact the Rich coverage table is still rendered."""
    with (
        patch(
            "gd_tools.commands.coverage.load_config",
            return_value=GdToolsConfig(),
        ),
        patch(
            "gd_tools.commands.coverage.show_coverage_summary",
        ) as mock_show,
    ):
        result = CliRunner().invoke(cli, ["coverage", "show"])
    assert result.exit_code == 0
    mock_show.assert_called_once()
