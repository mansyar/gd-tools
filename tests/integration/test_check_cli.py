"""Integration tests for ``gd-tools check``.

The format and lint stages use the real runners against fixture
scripts in a temporary project; only config loading (and, where the
test stage is exercised without a Godot binary, the native test
runner) is stubbed. Pure command-layer behaviour is covered by
``tests/unit/test_check_command.py``.
"""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest
from click.testing import CliRunner

from gd_tools.cli import cli
from gd_tools.config import GdToolsConfig
from gd_tools.file_discovery import discover_gd_files_many as real_discover
from gd_tools.format_runner import run_format
from gd_tools.lint_runner import run_lint
from gd_tools.test_results import TestResult

pytestmark = pytest.mark.integration

CLEAN_SCRIPT = "extends Node\n"
BAD_SCRIPT = "extends Node\n\nfunc BadFunctionName():\n\tpass\n"


def _project(tmp_path, files):
    for name, content in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return tmp_path


def _invoke_check(args, *, test_result=None, config=None):
    """Invoke ``check`` with real format/lint runners.

    The native test runner is stubbed only when ``test_result`` is
    given; otherwise callers pass ``--skip-test``.
    """
    patches = [
        patch(
            "gd_tools.commands.check.load_config",
            return_value=config if config is not None else GdToolsConfig(),
        )
    ]
    if test_result is not None:
        patches.append(
            patch(
                "gd_tools.commands.check.run_native_test_command",
                return_value=test_result,
            )
        )
    for patcher in patches:
        patcher.start()
    try:
        return CliRunner().invoke(cli, args)
    finally:
        for patcher in patches:
            patcher.stop()


def _passing_test_result():
    return TestResult(
        total=2,
        passed=2,
        failed=0,
        skipped=0,
        duration=0.5,
        junit_xml_path=None,
        coverage_data_path=None,
        stdout="",
        stderr="",
        test_details=[],
    )


def _failing_test_result():
    return TestResult(
        total=2,
        passed=1,
        failed=1,
        skipped=0,
        duration=0.5,
        junit_xml_path=None,
        coverage_data_path=None,
        stdout="",
        stderr="",
        test_details=[],
    )


def test_check_integration_clean_project_passes(tmp_path):
    project = _project(tmp_path, {"clean.gd": CLEAN_SCRIPT})
    result = _invoke_check(["check", str(project / "clean.gd"), "--skip-test"])
    assert result.exit_code == 0, result.output
    assert "format: passed" in result.output
    assert "lint: passed" in result.output


def test_check_integration_lint_error_fails(tmp_path):
    project = _project(tmp_path, {"bad.gd": BAD_SCRIPT})
    result = _invoke_check(["check", str(project / "bad.gd"), "--skip-test"])
    assert result.exit_code == 1, result.output
    assert "lint: failed" in result.output


def test_check_integration_composes_real_stages_with_test_stage(tmp_path):
    project = _project(tmp_path, {"clean.gd": CLEAN_SCRIPT})
    result = _invoke_check(
        ["check", str(project / "clean.gd")],
        test_result=_failing_test_result(),
    )
    assert result.exit_code == 1, result.output
    lower = result.output.lower()
    assert "format: passed" in lower
    assert "lint: passed" in lower
    assert "test: failed" in lower


def test_check_integration_all_test_stage_passing(tmp_path):
    project = _project(tmp_path, {"clean.gd": CLEAN_SCRIPT})
    result = _invoke_check(
        ["--json", "check", str(project / "clean.gd")],
        test_result=_passing_test_result(),
    )
    assert result.exit_code == 0, result.output
    envelope = json.loads(result.stdout)
    assert envelope["command"] == "check"
    assert envelope["ok"] is True
    data = envelope["data"]
    assert data["all_passed"] is True
    assert data["stages"]["format"]["status"] == "passed"
    assert data["stages"]["lint"]["status"] == "passed"
    assert data["stages"]["test"]["status"] == "passed"
    assert data["stages"]["test"]["passed"] == 2


def test_check_integration_sarif_with_real_lint(tmp_path):
    project = _project(tmp_path, {"bad.gd": BAD_SCRIPT})
    result = _invoke_check(
        [
            "check",
            str(project / "bad.gd"),
            "--skip-test",
            "--report-format",
            "sarif",
        ]
    )
    assert result.exit_code == 1, result.output
    document = json.loads(result.stdout)
    assert document["version"] == "2.1.0"
    results = document["runs"][0]["results"]
    assert results, document
    rules = {item["ruleId"] for item in results}
    assert "function-name" in rules
    for item in results:
        for location in item.get("locations", []):
            uri = location["physicalLocation"]["artifactLocation"]["uri"]
            assert not uri.startswith("res://")
            assert "\\" not in uri


def test_check_integration_all_skipped_exit_two(tmp_path):
    result = _invoke_check(
        ["check", "--skip-format", "--skip-lint", "--skip-test"]
    )
    assert result.exit_code == 2, result.output


def test_check_integration_shares_discovery_and_respects_excludes(tmp_path):
    project = _project(
        tmp_path,
        {
            "scripts/good.gd": CLEAN_SCRIPT,
            "scripts/bad.gd": BAD_SCRIPT,
            "ignored/bad.gd": BAD_SCRIPT,
        },
    )
    config = GdToolsConfig()
    config.format.exclude.append("ignored")
    config.lint.exclude.append("ignored")

    direct_format = run_format(
        config, [str(project)], check=True, use_cache=False
    )
    direct_lint = run_lint(config, [str(project)], "text", use_cache=False)

    calls = []

    def spy(paths, excludes=None):
        calls.append((list(paths), list(excludes or [])))
        return real_discover(paths, excludes)

    with (
        patch(
            "gd_tools.commands.check.discover_gd_files_many", side_effect=spy
        ),
        patch(
            "gd_tools.format_runner.discover_gd_files_many",
            side_effect=AssertionError("format re-discovered files"),
        ),
        patch(
            "gd_tools.lint_runner.discover_gd_files_many",
            side_effect=AssertionError("lint re-discovered files"),
        ),
    ):
        result = _invoke_check(
            ["--json", "check", str(project), "--skip-test", "--no-cache"],
            config=config,
        )

    assert len(calls) == 1
    assert result.exit_code == 1, result.output
    data = json.loads(result.stdout)["data"]
    fmt_stage = data["stages"]["format"]
    lint_stage = data["stages"]["lint"]
    assert fmt_stage["files_checked"] == direct_format.files_checked
    assert fmt_stage["files_needing_format"] == (
        direct_format.files_needing_format
    )
    assert fmt_stage["files_needing_format_paths"] == list(
        direct_format.files_needing_format_paths
    )
    assert lint_stage["files_checked"] == direct_lint.files_checked
    assert lint_stage["error_count"] == len(direct_lint.errors)
    assert [issue["rule"] for issue in lint_stage["errors"]] == [
        issue.rule for issue in direct_lint.errors
    ]
    assert [issue["file"] for issue in lint_stage["errors"]] == [
        issue.file for issue in direct_lint.errors
    ]
    assert all("ignored" not in issue["file"] for issue in lint_stage["errors"])
    assert all(
        "ignored" not in path
        for path in fmt_stage["files_needing_format_paths"]
    )
