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
from gd_tools.test_results import TestResult

pytestmark = pytest.mark.integration

CLEAN_SCRIPT = "extends Node\n"
BAD_SCRIPT = "extends Node\n\nfunc BadFunctionName():\n\tpass\n"


def _project(tmp_path, files):
    for name, content in files.items():
        (tmp_path / name).write_text(content, encoding="utf-8")
    return tmp_path


def _invoke_check(args, *, test_result=None):
    """Invoke ``check`` with real format/lint runners.

    The native test runner is stubbed only when ``test_result`` is
    given; otherwise callers pass ``--skip-test``.
    """
    patches = [
        patch(
            "gd_tools.commands.check.load_config",
            return_value=GdToolsConfig(),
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
