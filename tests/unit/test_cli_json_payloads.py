"""Phase 2: structured ``data`` payloads in every --json CLI envelope.

Each test invokes a real CLI subcommand under ``--json`` and parses
``stdout`` with ``json.loads``.  The runner functions behind each command
are stubbed so the tests never need Godot or a real project, but the
command layer itself (including its payload construction) is exercised.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from click.testing import CliRunner

from gd_tools.cli import cli
from gd_tools.config import GdToolsConfig
from gd_tools.coverage.reporter import (
    CoverageSummary,
    FileSummary,
    ReportResult,
)
from gd_tools.addons_manager import AddonStatus, AddonUpdateResult
from gd_tools.doctor import (
    CheckResult,
    DoctorFixResult,
    DoctorResult,
    FixAction,
)
from gd_tools.errors import (
    ConfigError,
    CoveragePlaytestError,
    CoverageThresholdError,
    GdToolsError,
    TestFailureError,
)
from gd_tools.format_runner import FormatResult
from gd_tools.lint_runner import LintIssue, LintResult
from gd_tools.migration.scan import (
    MigrationReport,
    MigrationScanError,
    SuiteReport,
)
from gd_tools.pre_commit import STATUS_ADDED, InstallResult
from gd_tools.test_results import TestResult

pytestmark = pytest.mark.unit


def _parse(result) -> dict:
    """Parse the single JSON envelope from a --json invocation."""
    text = result.stdout
    assert text.count("\n") == 1, text
    payload = json.loads(text)
    assert set(payload) == {
        "schema_version",
        "command",
        "ok",
        "exit_code",
        "data",
        "warnings",
        "errors",
    }
    assert payload["exit_code"] == result.exit_code
    assert isinstance(payload["data"], dict)
    return payload


def _test_result(*, total=3, passed=3, failed=0, skipped=0) -> TestResult:
    return TestResult(
        total=total,
        passed=passed,
        failed=failed,
        skipped=skipped,
        duration=1.5,
        junit_xml_path=None,
        coverage_data_path=None,
        stdout="ok",
        stderr="",
    )


# ---------------------------------------------------------------------------
# version / doctor / lint / format
# ---------------------------------------------------------------------------


def test_version_json_payload():
    with patch(
        "gd_tools.commands.version.collect_versions",
        return_value={"gd-tools": "0.7.0"},
    ):
        result = CliRunner().invoke(cli, ["--json", "version"])
    assert result.exit_code == 0
    envelope = _parse(result)
    assert envelope["command"] == "version"
    assert envelope["data"]["versions"] == {"gd-tools": "0.7.0"}


def test_doctor_json_payload_success():
    report = DoctorResult(
        checks=[
            CheckResult("godot", True, "Godot 4.3 found"),
            CheckResult("addon", True, "addon present"),
        ],
        all_passed=True,
    )
    with patch("gd_tools.commands.doctor.run_doctor", return_value=report):
        result = CliRunner().invoke(cli, ["--json", "doctor"])
    assert result.exit_code == 0
    data = _parse(result)["data"]
    assert data["all_passed"] is True
    assert data["passed"] == 2
    assert data["total"] == 2
    assert len(data["checks"]) == 2
    assert data["checks"][0]["name"] == "godot"


def test_doctor_json_payload_failure():
    report = DoctorResult(
        checks=[CheckResult("godot", False, "missing", fix_hint="install")],
        all_passed=False,
    )
    with patch("gd_tools.commands.doctor.run_doctor", return_value=report):
        result = CliRunner().invoke(cli, ["--json", "doctor"])
    assert result.exit_code == 1
    envelope = _parse(result)
    assert envelope["data"]["all_passed"] is False
    assert envelope["data"]["passed"] == 0
    assert envelope["data"]["checks"][0]["fix_hint"] == "install"


def test_lint_json_payload():
    report = LintResult(files_checked=4, errors=[], warnings=[])
    with (
        patch(
            "gd_tools.commands.lint.load_config", return_value=GdToolsConfig()
        ),
        patch("gd_tools.commands.lint.run_lint", return_value=report),
    ):
        result = CliRunner().invoke(cli, ["--json", "lint"])
    assert result.exit_code == 0
    data = _parse(result)["data"]
    assert data["files_checked"] == 4
    assert data["error_count"] == 0
    assert data["warning_count"] == 0
    assert data["errors"] == []


def test_lint_sarif_report_format_stdout():
    """lint --report-format sarif writes SARIF to stdout, exit 1."""
    report = LintResult(
        files_checked=1,
        errors=[
            LintIssue(
                file="res://src/player.gd",
                line=42,
                column=1,
                rule="function-name",
                message="Bad name",
                severity="error",
            )
        ],
        warnings=[],
    )
    with (
        patch(
            "gd_tools.commands.lint.load_config",
            return_value=GdToolsConfig(),
        ),
        patch("gd_tools.commands.lint.run_lint", return_value=report),
    ):
        result = CliRunner().invoke(cli, ["lint", "--report-format", "sarif"])
    assert result.exit_code == 1
    data = json.loads(result.stdout)
    assert data["$schema"].endswith("sarif-2.1.0.json")
    assert data["version"] == "2.1.0"
    driver = data["runs"][0]["tool"]["driver"]
    assert driver["name"] == "gd-tools"
    assert driver["version"]
    (item,) = data["runs"][0]["results"]
    assert item["ruleId"] == "function-name"
    assert item["level"] == "error"
    loc = item["locations"][0]["physicalLocation"]
    assert loc["artifactLocation"] == {"uri": "src/player.gd"}
    assert loc["region"] == {"startLine": 42, "startColumn": 1}


def test_lint_sarif_clean_exit_zero():
    """Clean lint with --report-format sarif exits 0, results []."""
    report = LintResult(files_checked=1, errors=[], warnings=[])
    with (
        patch(
            "gd_tools.commands.lint.load_config",
            return_value=GdToolsConfig(),
        ),
        patch("gd_tools.commands.lint.run_lint", return_value=report),
    ):
        result = CliRunner().invoke(cli, ["lint", "--report-format", "sarif"])
    assert result.exit_code == 0
    data = json.loads(result.stdout)
    assert data["runs"][0]["results"] == []


def test_lint_sarif_under_root_json_payload():
    """Root --json envelope stays valid with --report-format sarif."""
    report = LintResult(
        files_checked=1,
        errors=[
            LintIssue(
                file="res://src/player.gd",
                line=42,
                column=1,
                rule="function-name",
                message="Bad name",
                severity="error",
            )
        ],
        warnings=[],
    )
    with (
        patch(
            "gd_tools.commands.lint.load_config",
            return_value=GdToolsConfig(),
        ),
        patch("gd_tools.commands.lint.run_lint", return_value=report),
    ):
        result = CliRunner().invoke(
            cli, ["--json", "lint", "--report-format", "sarif"]
        )
    assert result.exit_code == 1
    data = _parse(result)["data"]
    assert data["files_checked"] == 1
    assert data["error_count"] == 1
    assert data["warning_count"] == 0
    assert data["errors"][0]["rule"] == "function-name"
    assert data["errors"][0]["file"] == "res://src/player.gd"


def test_format_json_payload():
    report = FormatResult(
        files_checked=5,
        files_formatted=2,
        files_needing_format=1,
        files_needing_format_paths=["res://a.gd"],
        files_skipped=0,
        diffs=["--- a.gd\n+++ a.gd\n@@ -1 +1 @@\n-old\n+new\n"],
    )
    with (
        patch(
            "gd_tools.commands.format.load_config", return_value=GdToolsConfig()
        ),
        patch("gd_tools.commands.format.run_format", return_value=report),
    ):
        result = CliRunner().invoke(cli, ["--json", "format"])
    assert result.exit_code == 0
    data = _parse(result)["data"]
    assert data["files_checked"] == 5
    assert data["files_formatted"] == 2
    assert data["check"] is False
    assert data["files_needing_format_paths"] == ["res://a.gd"]
    assert data["diffs"] == ["--- a.gd\n+++ a.gd\n@@ -1 +1 @@\n-old\n+new\n"]


# ---------------------------------------------------------------------------
# clean / config / install-hooks / init / migrate
# ---------------------------------------------------------------------------


def test_clean_json_payload(tmp_path):
    gd = tmp_path / ".gd-tools"
    (gd / "coverage").mkdir(parents=True)
    (gd / "coverage" / "coverage.json").write_text("x" * 100, encoding="utf-8")
    (tmp_path / "gd-tools.toml").write_text("[test]\n", encoding="utf-8")
    cwd = os.getcwd()
    os.chdir(tmp_path)
    try:
        result = CliRunner().invoke(cli, ["--json", "clean", "--coverage"])
    finally:
        os.chdir(cwd)
    assert result.exit_code == 0
    data = _parse(result)["data"]
    assert data["inventory"] is False
    assert data["dry_run"] is False
    assert data["freed_bytes"] == 100
    assert data["failed"] is False
    assert any(t["name"] == "coverage" for t in data["targets"])


def test_config_show_json_payload():
    with patch(
        "gd_tools.commands.config.load_config", return_value=GdToolsConfig()
    ):
        result = CliRunner().invoke(cli, ["--json", "config", "show", "--json"])
    assert result.exit_code == 0
    data = _parse(result)["data"]
    assert data["format"] == "json"
    assert "godot" in data["config"]


def test_config_validate_json_payload(tmp_path):
    with patch(
        "gd_tools.commands.config.find_project_root", return_value=tmp_path
    ):
        result = CliRunner().invoke(cli, ["--json", "config", "validate"])
    assert result.exit_code == 0
    data = _parse(result)["data"]
    assert data["valid"] is True
    assert data["config_file"].endswith("gd-tools.toml")
    assert data["schema_errors"] == []


def test_config_validate_failure_json_payload():
    with patch(
        "gd_tools.commands.config.find_project_root",
        side_effect=ConfigError("project.godot not found"),
    ):
        result = CliRunner().invoke(cli, ["--json", "config", "validate"])
    assert result.exit_code == 2
    envelope = _parse(result)
    assert envelope["data"]["valid"] is False
    assert "project.godot" in envelope["data"]["schema_errors"][0]


def test_config_schema_json_payload():
    with patch(
        "gd_tools.commands.config.generate_schema_text",
        return_value='{"type": "object"}',
    ):
        result = CliRunner().invoke(cli, ["--json", "config", "schema"])
    assert result.exit_code == 0
    data = _parse(result)["data"]
    assert data["output"] is None
    assert data["schema"] == {"type": "object"}


def test_install_hooks_json_payload():
    hook = SimpleNamespace(id="format", name="Format", status=STATUS_ADDED)
    result_stub = InstallResult(
        status=STATUS_ADDED,
        hooks=[hook],
        deselected_present=["test"],
        hooks_file=Path(".pre-commit-hooks.yaml"),
        config_file=Path(".pre-commit-config.yaml"),
    )
    with (
        patch(
            "gd_tools.commands.install_hooks.run_install_hooks",
            return_value=result_stub,
        ),
        patch(
            "gd_tools.commands.install_hooks.find_project_root",
            return_value=Path.cwd(),
        ),
    ):
        result = CliRunner().invoke(
            cli, ["--json", "install-hooks", "--non-interactive"]
        )
    assert result.exit_code == 0
    data = _parse(result)["data"]
    assert data["status"] == STATUS_ADDED
    assert data["hooks"][0]["id"] == "format"
    assert data["deselected_present"] == ["test"]


def test_init_json_payload():
    root = Path.cwd()
    with patch(
        "gd_tools.commands.init.run_init",
        return_value={
            "agents_md": root / "AGENTS.md",
            "skill_path": root / ".agents/skills/gd-tools/SKILL.md",
        },
    ) as mock_run:
        result = CliRunner().invoke(
            cli, ["--json", "init", "--non-interactive"]
        )
    assert result.exit_code == 0
    mock_run.assert_called_once_with(
        non_interactive=True,
        agent_setup=True,
        skill_dir=".agents/skills/gd-tools",
    )
    data = _parse(result)["data"]
    assert data["initialized"] is True
    assert data["non_interactive"] is True
    assert data["agent_setup"] is True
    assert data["agents_md"] == "AGENTS.md"
    assert data["skill_path"] == ".agents/skills/gd-tools/SKILL.md"


def test_init_json_payload_no_agent_setup():
    with patch(
        "gd_tools.commands.init.run_init",
        return_value={"agents_md": None, "skill_path": None},
    ) as mock_run:
        result = CliRunner().invoke(
            cli, ["--json", "init", "--non-interactive", "--no-agent-setup"]
        )
    assert result.exit_code == 0
    mock_run.assert_called_once_with(
        non_interactive=True,
        agent_setup=False,
        skill_dir=".agents/skills/gd-tools",
    )
    data = _parse(result)["data"]
    assert data["initialized"] is True
    assert data["agent_setup"] is False
    assert data["agents_md"] is None
    assert data["skill_path"] is None


def test_init_json_payload_custom_skill_dir():
    root = Path.cwd()
    with patch(
        "gd_tools.commands.init.run_init",
        return_value={
            "agents_md": root / "AGENTS.md",
            "skill_path": root / "custom/skills/SKILL.md",
        },
    ) as mock_run:
        result = CliRunner().invoke(
            cli, ["--json", "init", "--skill-dir", "custom/skills"]
        )
    assert result.exit_code == 0
    mock_run.assert_called_once_with(
        non_interactive=False,
        agent_setup=True,
        skill_dir="custom/skills",
    )
    data = _parse(result)["data"]
    assert data["agent_setup"] is True
    assert data["agents_md"] == "AGENTS.md"
    assert data["skill_path"] == "custom/skills/SKILL.md"


def test_init_json_invalid_skill_dir_exit_2():
    with patch(
        "gd_tools.commands.init.run_init",
        side_effect=ConfigError("skill dir escapes the project"),
    ):
        result = CliRunner().invoke(
            cli, ["--json", "init", "--skill-dir", "../outside"]
        )
    assert result.exit_code == 2
    envelope = _parse(result)
    assert envelope["ok"] is False
    assert envelope["exit_code"] == 2


def test_migrate_json_payload_nothing_to_migrate():
    report = SimpleNamespace(suites=[], gutconfig_path=None)
    with (
        patch(
            "gd_tools.commands.migrate.find_project_root",
            return_value=Path.cwd(),
        ),
        patch(
            "gd_tools.commands.migrate.load_config",
            return_value=GdToolsConfig(),
        ),
        patch(
            "gd_tools.commands.migrate.discover_native_suites",
            return_value=[],
        ),
        patch(
            "gd_tools.commands.migrate.build_migration_report",
            return_value=report,
        ),
    ):
        result = CliRunner().invoke(cli, ["--json", "migrate"])
    assert result.exit_code == 0
    data = _parse(result)["data"]
    assert data["suites"] == 0
    assert data["gutconfig_present"] is False
    assert data["has_findings"] is False


def _migrate_report_with_suite() -> MigrationReport:
    return MigrationReport(
        suites=(SuiteReport(path="res://test_suite.gd", test_count=1),)
    )


def test_migrate_json_plan_scan_error_is_captured():
    """R2-M2: a downstream plan_rewrites scan error keeps its code."""
    with (
        patch(
            "gd_tools.commands.migrate.find_project_root",
            return_value=Path.cwd(),
        ),
        patch(
            "gd_tools.commands.migrate.load_config",
            return_value=GdToolsConfig(),
        ),
        patch(
            "gd_tools.commands.migrate.discover_native_suites",
            return_value=[],
        ),
        patch(
            "gd_tools.commands.migrate.build_migration_report",
            return_value=_migrate_report_with_suite(),
        ),
        patch(
            "gd_tools.commands.migrate.plan_rewrites",
            side_effect=MigrationScanError("plan scan failed"),
        ),
    ):
        result = CliRunner().invoke(cli, ["--json", "migrate"])
    assert result.exit_code == 2
    envelope = _parse(result)
    assert envelope["ok"] is False
    assert envelope["exit_code"] == 2
    assert envelope["errors"] == [
        {
            "code": "MigrationScanError",
            "message": "plan scan failed",
            "hint": None,
        }
    ]


def test_migrate_json_apply_scan_error_is_captured():
    """R2-M2: a downstream apply_migration scan error keeps its code."""
    with (
        patch(
            "gd_tools.commands.migrate.find_project_root",
            return_value=Path.cwd(),
        ),
        patch(
            "gd_tools.commands.migrate.load_config",
            return_value=GdToolsConfig(),
        ),
        patch(
            "gd_tools.commands.migrate.discover_native_suites",
            return_value=[],
        ),
        patch(
            "gd_tools.commands.migrate.build_migration_report",
            return_value=_migrate_report_with_suite(),
        ),
        patch(
            "gd_tools.commands.migrate.plan_rewrites",
            return_value={},
        ),
        patch(
            "gd_tools.commands.migrate.apply_migration",
            side_effect=MigrationScanError("apply scan failed"),
        ),
    ):
        result = CliRunner().invoke(cli, ["--json", "migrate", "--apply"])
    assert result.exit_code == 2
    envelope = _parse(result)
    assert envelope["ok"] is False
    assert envelope["exit_code"] == 2
    assert envelope["errors"] == [
        {
            "code": "MigrationScanError",
            "message": "apply scan failed",
            "hint": None,
        }
    ]


# ---------------------------------------------------------------------------
# test / coverage
# ---------------------------------------------------------------------------


def _invoke_test(runner_result):
    with (
        patch(
            "gd_tools.commands.test.load_config", return_value=GdToolsConfig()
        ),
        patch(
            "gd_tools.commands.test.run_native_test_command", **runner_result
        ),
    ):
        return CliRunner().invoke(cli, ["--json", "test"])


def test_test_json_payload_success():
    result = _invoke_test({"return_value": _test_result()})
    assert result.exit_code == 0
    data = _parse(result)["data"]
    assert data["status"] == "passed"
    assert data["total"] == 3
    assert data["passed"] == 3
    assert data["failed"] == 0
    assert data["skipped"] == 0
    assert data["duration"] == 1.5


def test_test_json_payload_failure():
    failure = TestFailureError("3 tests failed")
    failure.result = _test_result(total=3, passed=2, failed=1)
    result = _invoke_test({"side_effect": failure})
    assert result.exit_code == 1
    envelope = _parse(result)
    assert envelope["data"]["status"] == "failed"
    assert envelope["data"]["failed"] == 1
    # A caught command error keeps its structured identity in the envelope
    # instead of being flattened into a generic nonzero-exit entry (F3).
    assert envelope["errors"][0] == {
        "code": "TestFailureError",
        "message": "3 tests failed",
        "hint": None,
    }


def test_test_json_payload_coverage_threshold_failure():
    result = _test_result(total=3, passed=2, failed=0)
    summary = CoverageSummary(
        line_rate=0.5,
        branch_rate=0.5,
        covered_lines=1,
        total_lines=2,
        covered_branches=1,
        total_branches=2,
    )
    report = ReportResult(
        output_path=Path("coverage.json"),
        format="json",
        summary=summary,
        file_summaries=[
            FileSummary(
                file_id=1,
                path="res://a.gd",
                line_rate=0.5,
                branch_rate=0.5,
                covered_lines=1,
                total_lines=2,
                covered_branches=1,
                total_branches=2,
                uncovered_lines=[2],
                uncovered_branches=[2],
                uncovered_branch_types=["if"],
            )
        ],
        threshold_met=False,
    )
    failure = CoverageThresholdError(
        "coverage below minimum", report_result=report
    )
    failure.result = result
    cli_result = _invoke_test({"side_effect": failure})
    assert cli_result.exit_code == 1
    envelope = _parse(cli_result)
    assert envelope["errors"][0] == {
        "code": "CoverageThresholdError",
        "message": "coverage below minimum",
        "hint": None,
    }
    data = envelope["data"]
    assert data["status"] == "failed"
    assert data["total"] == 3
    assert data["passed"] == 2
    assert data["failed"] == 0
    assert data["failures"] == []
    coverage = data["coverage"]
    assert coverage["status"] == "failed"
    assert coverage["output_path"] == "coverage.json"
    assert coverage["summary"]["line_rate"] == 0.5
    assert coverage["uncovered"][0]["path"] == "res://a.gd"
    assert coverage["uncovered"][0]["uncovered_branches"] == [
        {"line": 2, "type": "if"}
    ]


def test_test_json_payload_config_error():
    cli_result = _invoke_test({"side_effect": ConfigError("bad config")})
    assert cli_result.exit_code == 2
    envelope = _parse(cli_result)
    assert envelope["errors"][0] == {
        "code": "ConfigError",
        "message": "bad config",
        "hint": None,
    }
    assert envelope["data"]["status"] == "error"


def test_coverage_report_json_payload():
    with (
        patch(
            "gd_tools.commands.coverage.load_config",
            return_value=GdToolsConfig(),
        ),
        patch(
            "gd_tools.commands.coverage.generate_coverage_report",
            return_value=SimpleNamespace(output_path="coverage.json"),
        ),
    ):
        result = CliRunner().invoke(
            cli, ["--json", "coverage", "report", "--report-format", "json"]
        )
    assert result.exit_code == 0
    data = _parse(result)["data"]
    assert data["format"] == "json"
    assert data["formats"] == ["json"]
    assert data["output_path"] == "coverage.json"
    assert data["output_paths"] == ["coverage.json"]


def test_coverage_report_json_payload_multi_format():
    def _fake(config, report_format=None, output_dir=None, **_kwargs):
        return SimpleNamespace(
            output_path=Path(f"reports/coverage-{report_format}")
        )

    with (
        patch(
            "gd_tools.commands.coverage.load_config",
            return_value=GdToolsConfig(),
        ),
        patch(
            "gd_tools.commands.coverage.generate_coverage_report",
            side_effect=_fake,
        ) as mock_report,
    ):
        result = CliRunner().invoke(
            cli,
            [
                "--json",
                "coverage",
                "report",
                "--report-format",
                "html,lcov",
                "--report-format",
                "cobertura",
            ],
        )
    assert result.exit_code == 0
    assert mock_report.call_count == 3
    data = _parse(result)["data"]
    assert data["format"] == "html"
    assert data["formats"] == ["html", "lcov", "cobertura"]
    assert data["output_path"] == str(Path("reports/coverage-html"))
    assert data["output_paths"] == [
        str(Path("reports/coverage-html")),
        str(Path("reports/coverage-lcov")),
        str(Path("reports/coverage-cobertura")),
    ]


def test_coverage_report_json_payload_multi_format_with_github_actions(
    tmp_path, monkeypatch
):
    """--json stdout stays a single JSON object with github-actions."""

    def _fake(config, report_format=None, output_dir=None, **_kwargs):
        path = tmp_path / f"coverage-{report_format}"
        if report_format == "github-actions":
            path.write_text(
                "::warning file=script.gd,line=4::uncovered\n",
                encoding="utf-8",
            )
        return SimpleNamespace(output_path=path)

    with (
        patch(
            "gd_tools.commands.coverage.load_config",
            return_value=GdToolsConfig(),
        ),
        patch(
            "gd_tools.commands.coverage.generate_coverage_report",
            side_effect=_fake,
        ) as mock_report,
    ):
        result = CliRunner().invoke(
            cli,
            [
                "--json",
                "coverage",
                "report",
                "--report-format",
                "github-actions,html",
            ],
        )
    assert result.exit_code == 0, result.output
    assert mock_report.call_count == 2
    data = _parse(result)["data"]
    assert data["format"] == "github-actions"
    assert data["formats"] == ["github-actions", "html"]
    assert data["output_paths"] == [
        str(tmp_path / "coverage-github-actions"),
        str(tmp_path / "coverage-html"),
    ]


def test_coverage_report_json_payload_config_default():
    with (
        patch(
            "gd_tools.commands.coverage.load_config",
            return_value=GdToolsConfig(),
        ),
        patch(
            "gd_tools.commands.coverage.generate_coverage_report",
            return_value=SimpleNamespace(output_path="index.html"),
        ) as mock_report,
    ):
        result = CliRunner().invoke(cli, ["--json", "coverage", "report"])
    assert result.exit_code == 0
    assert mock_report.call_count == 1
    data = _parse(result)["data"]
    assert data["format"] == "html"
    assert data["formats"] == ["html"]
    assert data["output_path"] == "index.html"
    assert data["output_paths"] == ["index.html"]


def test_coverage_report_json_payload_format_alias():
    with (
        patch(
            "gd_tools.commands.coverage.load_config",
            return_value=GdToolsConfig(),
        ),
        patch(
            "gd_tools.commands.coverage.generate_coverage_report",
            return_value=SimpleNamespace(output_path="coverage.info"),
        ),
    ):
        result = CliRunner().invoke(
            cli, ["--json", "coverage", "report", "--format", "lcov"]
        )
    assert result.exit_code == 0
    data = _parse(result)["data"]
    assert data["format"] == "lcov"
    assert data["formats"] == ["lcov"]
    assert data["output_path"] == "coverage.info"
    assert data["output_paths"] == ["coverage.info"]


def test_coverage_report_json_payload_config_error():
    with patch(
        "gd_tools.commands.coverage.load_config",
        side_effect=ConfigError("bad config"),
    ):
        result = CliRunner().invoke(
            cli,
            [
                "--json",
                "coverage",
                "report",
                "--report-format",
                "html,lcov",
            ],
        )
    assert result.exit_code == 2
    data = _parse(result)["data"]
    assert data["format"] == "html"
    assert data["formats"] == ["html", "lcov"]
    assert data["output_path"] is None
    assert data["output_paths"] == []
    assert data["status"] == "error"


def test_coverage_merge_json_payload():
    with (
        patch(
            "gd_tools.commands.coverage.load_config",
            return_value=GdToolsConfig(),
        ),
        patch("gd_tools.commands.coverage.merge_coverage_files"),
    ):
        result = CliRunner().invoke(
            cli,
            [
                "--json",
                "coverage",
                "merge",
                "a.json",
                "b.json",
                "--output",
                "c.json",
            ],
        )
    assert result.exit_code == 0
    data = _parse(result)["data"]
    assert data["files"] == ["a.json", "b.json"]
    assert data["output"] == "c.json"


def test_coverage_show_json_payload():
    with (
        patch(
            "gd_tools.commands.coverage.load_config",
            return_value=GdToolsConfig(),
        ),
        patch("gd_tools.commands.coverage.show_coverage_summary"),
    ):
        result = CliRunner().invoke(
            cli,
            ["--json", "coverage", "show", "--min", "80", "--min-branch", "70"],
        )
    assert result.exit_code == 0
    data = _parse(result)["data"]
    assert data["min"] == 80
    assert data["min_branch"] == 70
    assert data["status"] == "ok"


def test_coverage_show_json_payload_threshold_failure():
    with (
        patch(
            "gd_tools.commands.coverage.load_config",
            return_value=GdToolsConfig(),
        ),
        patch(
            "gd_tools.commands.coverage.show_coverage_summary",
            side_effect=CoverageThresholdError("below threshold"),
        ),
    ):
        result = CliRunner().invoke(cli, ["--json", "coverage", "show"])
    assert result.exit_code == 1
    data = _parse(result)["data"]
    assert data["status"] == "failed"
    assert data["min"] is None


def test_coverage_show_json_payload_error():
    with (
        patch(
            "gd_tools.commands.coverage.load_config",
            return_value=GdToolsConfig(),
        ),
        patch(
            "gd_tools.commands.coverage.show_coverage_summary",
            side_effect=GdToolsError("no coverage data", exit_code=2),
        ),
    ):
        result = CliRunner().invoke(cli, ["--json", "coverage", "show"])
    assert result.exit_code == 2
    envelope = _parse(result)
    assert envelope["errors"][0] == {
        "code": "GdToolsError",
        "message": "no coverage data",
        "hint": None,
    }
    assert envelope["data"]["status"] == "error"


def test_coverage_save_baseline_json_payload():
    with (
        patch(
            "gd_tools.commands.coverage.load_config",
            return_value=GdToolsConfig(),
        ),
        patch(
            "gd_tools.commands.coverage.save_coverage_baseline",
            return_value="baseline.json",
        ),
    ):
        result = CliRunner().invoke(
            cli, ["--json", "coverage", "save-baseline"]
        )
    assert result.exit_code == 0
    assert _parse(result)["data"]["baseline_path"] == "baseline.json"


def test_coverage_diff_json_payload():
    with (
        patch(
            "gd_tools.commands.coverage.load_config",
            return_value=GdToolsConfig(),
        ),
        patch("gd_tools.commands.coverage.diff_coverage"),
    ):
        result = CliRunner().invoke(
            cli,
            [
                "--json",
                "coverage",
                "diff",
                "--base",
                "baseline.json",
                "--report-format",
                "json",
            ],
        )
    assert result.exit_code == 0
    data = _parse(result)["data"]
    assert data["base"] == "baseline.json"
    assert data["report_format"] == "json"
    assert data["patch"] is False
    assert data["fail_on_regression"] is False


def test_coverage_run_json_payload():
    with (
        patch(
            "gd_tools.commands.coverage.load_config",
            return_value=GdToolsConfig(),
        ),
        patch(
            "gd_tools.commands.coverage.check_coverage_addon_gate",
            return_value=None,
        ),
        patch(
            "gd_tools.commands.coverage.run_playtest_coverage",
            return_value=SimpleNamespace(output_path="play.json"),
        ),
    ):
        result = CliRunner().invoke(
            cli, ["--json", "coverage", "run", "--scene", "main.tscn"]
        )
    assert result.exit_code == 0
    data = _parse(result)["data"]
    assert data["scene"] == "main.tscn"
    assert data["output_path"] == "play.json"


@pytest.mark.parametrize(
    ("error", "expected_code"),
    [
        (CoveragePlaytestError("scene missing"), "CoveragePlaytestError"),
        (GdToolsError("bad config", exit_code=2), "GdToolsError"),
    ],
)
def test_coverage_run_json_payload_error(error, expected_code):
    with (
        patch(
            "gd_tools.commands.coverage.load_config",
            return_value=GdToolsConfig(),
        ),
        patch(
            "gd_tools.commands.coverage.check_coverage_addon_gate",
            return_value=None,
        ),
        patch(
            "gd_tools.commands.coverage.run_playtest_coverage",
            side_effect=error,
        ),
    ):
        result = CliRunner().invoke(
            cli, ["--json", "coverage", "run", "--scene", "main.tscn"]
        )
    assert result.exit_code == 2
    envelope = _parse(result)
    assert envelope["errors"][0]["code"] == expected_code
    assert envelope["errors"][0]["message"] == str(error)
    assert envelope["data"]["status"] == "error"
    assert envelope["data"]["scene"] == "main.tscn"


# ---------------------------------------------------------------------------
# doctor --fix / addons
# ---------------------------------------------------------------------------


def _failing_doctor_report() -> DoctorResult:
    return DoctorResult(
        checks=[
            CheckResult("Godot Binary", False, "not found", fix_hint="install"),
            CheckResult("Coverage Addon", True, "current"),
        ],
        all_passed=False,
    )


def test_doctor_fix_json_payload_fixed_and_remaining():
    fix_result = DoctorFixResult(
        fixed=[
            FixAction(
                "Coverage Addon",
                "Installed gd-tools-coverage addon (v0.10.0)",
            )
        ],
        errors=[],
        project_root=Path("C:/proj"),
    )
    with (
        patch(
            "gd_tools.commands.doctor.fix_doctor_issues",
            return_value=fix_result,
        ),
        patch(
            "gd_tools.commands.doctor.run_doctor",
            return_value=_failing_doctor_report(),
        ),
    ):
        result = CliRunner().invoke(cli, ["--json", "doctor", "--fix"])
    assert result.exit_code == 1
    envelope = _parse(result)
    assert envelope["command"] == "doctor"
    data = envelope["data"]
    assert data["fix"] is True
    assert data["all_passed"] is False
    assert data["fixed"] == ["Coverage Addon"]
    assert data["fixed_checks"] == [
        {
            "name": "Coverage Addon",
            "action": "Installed gd-tools-coverage addon (v0.10.0)",
        }
    ]
    assert data["remaining"] == ["Godot Binary"]
    assert data["remaining_checks"][0]["name"] == "Godot Binary"
    assert data["remaining_checks"][0]["severity"] == "critical"
    assert data["errors"] == []


def test_doctor_fix_json_payload_success():
    report = DoctorResult(
        checks=[CheckResult("Godot Binary", True, "Godot 4.3 found")],
        all_passed=True,
    )
    fix_result = DoctorFixResult(
        fixed=[FixAction("gd-tools.toml", "Created gd-tools.toml")],
        errors=[],
        project_root=Path("C:/proj"),
    )
    with (
        patch(
            "gd_tools.commands.doctor.fix_doctor_issues",
            return_value=fix_result,
        ),
        patch("gd_tools.commands.doctor.run_doctor", return_value=report),
    ):
        result = CliRunner().invoke(cli, ["--json", "doctor", "--fix"])
    assert result.exit_code == 0
    data = _parse(result)["data"]
    assert data["all_passed"] is True
    assert data["fixed"] == ["gd-tools.toml"]
    assert data["remaining"] == []
    assert data["remaining_checks"] == []


def test_doctor_fix_json_payload_outside_project():
    err = ConfigError("No Godot project found (project.godot missing)")
    fix_result = DoctorFixResult(
        fixed=[],
        errors=[str(err)],
        project_root=None,
        config_error=err,
    )
    with (
        patch(
            "gd_tools.commands.doctor.fix_doctor_issues",
            return_value=fix_result,
        ),
        patch(
            "gd_tools.commands.doctor.run_doctor",
            return_value=_failing_doctor_report(),
        ),
    ):
        result = CliRunner().invoke(cli, ["--json", "doctor", "--fix"])
    assert result.exit_code == 2
    envelope = _parse(result)
    assert envelope["errors"][0]["code"] == "ConfigError"
    assert envelope["errors"][0]["message"] == str(err)
    data = envelope["data"]
    assert data["fix"] is True
    assert data["fixed"] == []
    assert data["errors"] == [str(err)]
    assert data["remaining"] == ["Godot Binary"]


def test_doctor_fix_json_payload_fix_raises_config_error():
    err = ConfigError("No Godot project found (project.godot missing)")
    with (
        patch(
            "gd_tools.commands.doctor.fix_doctor_issues",
            side_effect=err,
        ),
        patch(
            "gd_tools.commands.doctor.run_doctor",
            return_value=_failing_doctor_report(),
        ),
    ):
        result = CliRunner().invoke(cli, ["--json", "doctor", "--fix"])
    assert result.exit_code == 2
    envelope = _parse(result)
    assert envelope["errors"][0]["code"] == "ConfigError"
    assert envelope["data"]["fix"] is True
    assert envelope["data"]["errors"] == [str(err)]


def _addon_status(name, status, deployed, *, needs):
    return AddonStatus(
        name=name,
        label=name,
        status=status,
        deployed_version=deployed,
        cli_version="0.10.0",
        needs_update=needs,
        detail="",
    )


def test_addons_status_json_payload():
    statuses = [
        _addon_status("gd-tools-coverage", "outdated", "0.0.1", needs=True),
        _addon_status("gd-tools-test", "current", "0.10.0", needs=False),
    ]
    with (
        patch(
            "gd_tools.commands.addons.find_project_root",
            return_value=Path("C:/proj"),
        ),
        patch(
            "gd_tools.commands.addons.get_addons_status",
            return_value=statuses,
        ),
    ):
        result = CliRunner().invoke(cli, ["--json", "addons", "status"])
    assert result.exit_code == 0
    envelope = _parse(result)
    assert envelope["command"] == "addons"
    data = envelope["data"]
    assert data["cli_version"] == "0.10.0"
    assert data["all_current"] is False
    assert data["needs_update"] == ["gd-tools-coverage"]
    assert data["check"] is False
    assert data["addons"][0]["status"] == "outdated"
    assert data["addons"][0]["deployed_version"] == "0.0.1"


def test_addons_status_check_json_payload_exits_one():
    statuses = [
        _addon_status("gd-tools-coverage", "missing", None, needs=True),
    ]
    with (
        patch(
            "gd_tools.commands.addons.find_project_root",
            return_value=Path("C:/proj"),
        ),
        patch(
            "gd_tools.commands.addons.get_addons_status",
            return_value=statuses,
        ),
    ):
        result = CliRunner().invoke(
            cli, ["--json", "addons", "status", "--check"]
        )
    assert result.exit_code == 1
    data = _parse(result)["data"]
    assert data["check"] is True
    assert data["all_current"] is False


def test_addons_status_json_payload_error_outside_project():
    err = ConfigError("No Godot project found (project.godot missing)")
    with patch("gd_tools.commands.addons.find_project_root", side_effect=err):
        result = CliRunner().invoke(cli, ["--json", "addons", "status"])
    assert result.exit_code == 2
    envelope = _parse(result)
    assert envelope["errors"][0]["code"] == "ConfigError"
    assert envelope["errors"][0]["message"] == str(err)


def test_addons_update_json_payload():
    before = [
        _addon_status("gd-tools-coverage", "outdated", "0.0.1", needs=True),
        _addon_status("gd-tools-test", "current", "0.10.0", needs=False),
    ]
    after = [
        _addon_status("gd-tools-coverage", "current", "0.10.0", needs=False),
        _addon_status("gd-tools-test", "current", "0.10.0", needs=False),
    ]
    update_result = AddonUpdateResult(
        dry_run=False,
        planned=["gd-tools-coverage"],
        updated=["gd-tools-coverage"],
        skipped=["gd-tools-test"],
        statuses_before=before,
        statuses_after=after,
    )
    with (
        patch(
            "gd_tools.commands.addons.find_project_root",
            return_value=Path("C:/proj"),
        ),
        patch(
            "gd_tools.commands.addons.update_addons",
            return_value=update_result,
        ) as mock_update,
    ):
        result = CliRunner().invoke(cli, ["--json", "addons", "update"])
    assert result.exit_code == 0
    mock_update.assert_called_once_with(Path("C:/proj"), dry_run=False)
    envelope = _parse(result)
    assert envelope["command"] == "addons"
    data = envelope["data"]
    assert data["cli_version"] == "0.10.0"
    assert data["dry_run"] is False
    assert data["planned"] == ["gd-tools-coverage"]
    assert data["updated"] == ["gd-tools-coverage"]
    assert data["skipped"] == ["gd-tools-test"]
    assert data["all_current"] is True
    assert all(a["status"] == "current" for a in data["addons"])


def test_addons_update_dry_run_json_payload():
    before = [
        _addon_status("gd-tools-coverage", "missing", None, needs=True),
    ]
    update_result = AddonUpdateResult(
        dry_run=True,
        planned=["gd-tools-coverage"],
        updated=[],
        skipped=[],
        statuses_before=before,
        statuses_after=before,
    )
    with (
        patch(
            "gd_tools.commands.addons.find_project_root",
            return_value=Path("C:/proj"),
        ),
        patch(
            "gd_tools.commands.addons.update_addons",
            return_value=update_result,
        ) as mock_update,
    ):
        result = CliRunner().invoke(
            cli, ["--json", "addons", "update", "--dry-run"]
        )
    assert result.exit_code == 0
    mock_update.assert_called_once_with(Path("C:/proj"), dry_run=True)
    data = _parse(result)["data"]
    assert data["dry_run"] is True
    assert data["planned"] == ["gd-tools-coverage"]
    assert data["updated"] == []
    assert data["all_current"] is False


def test_addons_update_json_payload_error_outside_project():
    err = ConfigError("No Godot project found (project.godot missing)")
    with patch("gd_tools.commands.addons.find_project_root", side_effect=err):
        result = CliRunner().invoke(cli, ["--json", "addons", "update"])
    assert result.exit_code == 2
    envelope = _parse(result)
    assert envelope["errors"][0]["code"] == "ConfigError"
    assert envelope["errors"][0]["message"] == str(err)
