"""Unit tests for the doctor diagnostic command module.

Covers CheckResult and DoctorResult dataclasses, all 9 diagnostic
checks, run_doctor orchestration, and format_doctor_table output.
See TDD S3.6 and PRD S8.
"""

import threading
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from rich.console import Console

from gd_tools.config import GdToolsConfig
from gd_tools.doctor import (
    CheckResult,
    DoctorResult,
    check_editor_plugin,
    check_godot_binary,
    check_godot_version,
    check_gdtoolkit,
    check_native_test_addon,
    check_coverage_addon,
    check_gd_tools_toml,
    check_autoload,
    check_legacy_gut,
    fix_doctor_issues,
    run_doctor,
    format_doctor_table,
)
from gd_tools.errors import GodotNotFoundError
from gd_tools.godot import GodotInfo
from gd_tools.init import (
    EDITOR_PLUGIN_FILES,
    NATIVE_TEST_ADDON_FILES,
    install_editor_plugin,
)

# --- CheckResult dataclass ---


@pytest.mark.unit
def test_check_result_construction_all_fields():
    """Test CheckResult with all fields provided."""
    result = CheckResult(
        name="Godot Binary",
        passed=True,
        message="Godot 4.6.2 at /usr/bin/godot",
        fix_hint="",
        severity="critical",
    )
    assert result.name == "Godot Binary"
    assert result.passed is True
    assert result.message == "Godot 4.6.2 at /usr/bin/godot"
    assert result.fix_hint == ""
    assert result.severity == "critical"


@pytest.mark.unit
def test_check_result_defaults():
    """Test CheckResult defaults: fix_hint='' and severity='critical'."""
    result = CheckResult(
        name="Godot Binary",
        passed=False,
        message="Not found",
    )
    assert result.fix_hint == ""
    assert result.severity == "critical"


@pytest.mark.unit
def test_check_result_warning_severity():
    """Test CheckResult with warning severity."""
    result = CheckResult(
        name="GUT Version",
        passed=False,
        message="Version mismatch",
        fix_hint="Install v9.5.0",
        severity="warning",
    )
    assert result.severity == "warning"


# --- DoctorResult dataclass ---


@pytest.mark.unit
def test_doctor_result_construction():
    """Test DoctorResult with checks list and all_passed flag."""
    checks = [
        CheckResult(name="Check 1", passed=True, message="OK"),
        CheckResult(name="Check 2", passed=False, message="Failed"),
    ]
    result = DoctorResult(checks=checks, all_passed=False)
    assert len(result.checks) == 2
    assert result.checks[0].name == "Check 1"
    assert result.checks[1].passed is False
    assert result.all_passed is False


@pytest.mark.unit
def test_doctor_result_all_passed_true():
    """Test DoctorResult with all_passed=True."""
    checks = [
        CheckResult(name="Check 1", passed=True, message="OK"),
    ]
    result = DoctorResult(checks=checks, all_passed=True)
    assert result.all_passed is True
    assert all(c.passed for c in result.checks)


@pytest.mark.unit
def test_doctor_result_empty_checks():
    """Test DoctorResult with empty checks list."""
    result = DoctorResult(checks=[], all_passed=True)
    assert result.checks == []
    assert result.all_passed is True


# --- check_godot_binary ---


@pytest.mark.unit
@patch("gd_tools.doctor.find_godot")
def test_check_godot_binary_passes_when_found(mock_find_godot):
    """Test check_godot_binary passes when Godot binary is found."""
    mock_find_godot.return_value = GodotInfo(
        path="/usr/bin/godot", version="4.6.2", is_valid=True
    )
    config = GdToolsConfig()
    result = check_godot_binary(config)
    assert result.passed is True
    assert result.name == "Godot Binary"
    assert "4.6.2" in result.message
    assert "/usr/bin/godot" in result.message


@pytest.mark.unit
@patch("gd_tools.doctor.find_godot")
def test_check_godot_binary_fails_when_not_found(mock_find_godot):
    """Test check_godot_binary fails when Godot binary is not found."""
    mock_find_godot.side_effect = GodotNotFoundError("Godot not found")
    config = GdToolsConfig()
    result = check_godot_binary(config)
    assert result.passed is False
    assert result.name == "Godot Binary"


@pytest.mark.unit
@patch("gd_tools.doctor.find_godot")
def test_check_godot_binary_critical_severity(mock_find_godot):
    """Test check_godot_binary has critical severity on failure."""
    mock_find_godot.side_effect = GodotNotFoundError("Godot not found")
    config = GdToolsConfig()
    result = check_godot_binary(config)
    assert result.severity == "critical"
    assert "Install Godot 4.5+" in result.fix_hint
    assert "godotengine.org" in result.fix_hint


# --- check_godot_version ---


@pytest.mark.unit
@patch("gd_tools.doctor.find_godot")
def test_check_godot_version_passes_when_45_plus(mock_find_godot):
    """Test check_godot_version passes when Godot version >= 4.5.0."""
    mock_find_godot.return_value = GodotInfo(
        path="/usr/bin/godot", version="4.6.2", is_valid=True
    )
    config = GdToolsConfig()
    result = check_godot_version(config)
    assert result.passed is True
    assert result.name == "Godot Version"
    assert "4.6.2" in result.message


@pytest.mark.unit
@patch("gd_tools.doctor.find_godot")
def test_check_godot_version_fails_when_below_45(mock_find_godot):
    """Test check_godot_version fails when Godot version < 4.5.0."""
    mock_find_godot.return_value = GodotInfo(
        path="/usr/bin/godot", version="4.3.0", is_valid=False
    )
    config = GdToolsConfig()
    result = check_godot_version(config)
    assert result.passed is False
    assert result.name == "Godot Version"
    assert "4.3.0" in result.message


@pytest.mark.unit
@patch("gd_tools.doctor.find_godot")
def test_check_godot_version_critical_severity(mock_find_godot):
    """Test check_godot_version has critical severity on failure."""
    mock_find_godot.return_value = GodotInfo(
        path="/usr/bin/godot", version="4.3.0", is_valid=False
    )
    config = GdToolsConfig()
    result = check_godot_version(config)
    assert result.severity == "critical"
    assert "Install Godot 4.5+" in result.fix_hint


@pytest.mark.unit
@patch("gd_tools.doctor.find_godot")
def test_check_godot_version_fails_when_godot_not_found(mock_find_godot):
    """Test check_godot_version fails when Godot binary is not found."""
    mock_find_godot.side_effect = GodotNotFoundError("Godot not found")
    config = GdToolsConfig()
    result = check_godot_version(config)
    assert result.passed is False
    assert "not found" in result.message.lower()
    assert result.severity == "critical"


# --- check_gdtoolkit ---


@pytest.mark.unit
@patch("gd_tools.doctor.importlib.util.find_spec")
@patch("gd_tools.doctor.shutil.which")
def test_check_gdtoolkit_passes_when_installed(mock_which, mock_spec):
    """Test check_gdtoolkit passes when both executables and package exist."""
    mock_which.return_value = "/usr/bin/tool"
    mock_spec.return_value = MagicMock()
    with patch("subprocess.run") as mock_run:
        result = check_gdtoolkit()
    mock_run.assert_not_called()
    assert result.passed is True
    assert result.name == "GD Toolkit"
    assert mock_which.call_count == 2
    mock_spec.assert_called_once_with("gdtoolkit")


@pytest.mark.unit
@patch("gd_tools.doctor.importlib.util.find_spec")
@patch("gd_tools.doctor.shutil.which")
def test_check_gdtoolkit_fails_when_gdlint_missing(mock_which, mock_spec):
    """Test check_gdtoolkit fails when gdlint is not on PATH."""
    mock_which.side_effect = lambda tool: (
        None if tool == "gdlint" else "/usr/bin/gdformat"
    )
    mock_spec.return_value = MagicMock()
    result = check_gdtoolkit()
    assert result.passed is False
    assert "gdlint" in result.message


@pytest.mark.unit
@patch("gd_tools.doctor.importlib.util.find_spec")
@patch("gd_tools.doctor.shutil.which")
def test_check_gdtoolkit_fails_when_gdformat_missing(mock_which, mock_spec):
    """Test check_gdtoolkit fails when gdformat is not on PATH."""
    mock_which.side_effect = lambda tool: (
        None if tool == "gdformat" else "/usr/bin/gdlint"
    )
    mock_spec.return_value = MagicMock()
    result = check_gdtoolkit()
    assert result.passed is False
    assert "gdformat" in result.message


@pytest.mark.unit
@patch("gd_tools.doctor.importlib.util.find_spec")
@patch("gd_tools.doctor.shutil.which")
def test_check_gdtoolkit_fails_when_package_missing(mock_which, mock_spec):
    """Test check_gdtoolkit fails when the gdtoolkit package is absent."""
    mock_which.return_value = "/usr/bin/tool"
    mock_spec.return_value = None
    result = check_gdtoolkit()
    assert result.passed is False
    assert "gdtoolkit" in result.message
    assert result.severity == "critical"


@pytest.mark.unit
@patch("gd_tools.doctor.importlib.util.find_spec")
@patch("gd_tools.doctor.shutil.which")
def test_check_gdtoolkit_critical_severity(mock_which, mock_spec):
    """Test check_gdtoolkit has critical severity on failure."""
    mock_which.side_effect = lambda tool: (
        None if tool == "gdlint" else "/usr/bin/gdformat"
    )
    mock_spec.return_value = MagicMock()
    result = check_gdtoolkit()
    assert result.severity == "critical"
    assert "pip install gdtoolkit" in result.fix_hint


def test_check_native_test_addon_passes_when_files_exist(tmp_path):
    """Doctor detects the bundled native test runtime."""
    addon = tmp_path / "addons" / "gd-tools-test"
    addon.mkdir(parents=True)
    for name in NATIVE_TEST_ADDON_FILES:
        (addon / name).touch()

    result = check_native_test_addon(tmp_path)

    assert result.passed is True
    assert result.name == "Native Test Addon"


@patch("gd_tools.doctor.__version__", "0.3.0")
def test_check_native_test_addon_warns_when_stale(tmp_path):
    """Doctor reports an outdated native runtime without failing the project."""
    addon = tmp_path / "addons" / "gd-tools-test"
    addon.mkdir(parents=True)
    for name in NATIVE_TEST_ADDON_FILES:
        (addon / name).touch()
    (addon / "_version.txt").write_text("0.2.0\n", encoding="utf-8")

    result = check_native_test_addon(tmp_path)

    assert result.passed is True
    assert result.severity == "warning"
    assert "0.2.0" in result.message
    assert "0.3.0" in result.message
    assert "gd-tools init" in result.fix_hint


def test_check_native_test_addon_verifies_mock_module(tmp_path):
    """Doctor treats a missing mock module as a critical runtime gap."""
    addon = tmp_path / "addons" / "gd-tools-test"
    addon.mkdir(parents=True)
    for name in NATIVE_TEST_ADDON_FILES:
        (addon / name).touch()
    (addon / "gd_tools_mock.gd").unlink()

    result = check_native_test_addon(tmp_path)

    assert result.passed is False
    assert result.severity == "critical"
    assert "gd_tools_mock.gd" in result.message


def test_check_native_test_addon_requires_integration_files(tmp_path):
    """Doctor fails when the preflight and context scripts are missing."""
    addon = tmp_path / "addons" / "gd-tools-test"
    addon.mkdir(parents=True)
    for name in ("gd_tools_test.gd", "gd_tools_test_runner.gd"):
        (addon / name).touch()

    result = check_native_test_addon(tmp_path)

    assert result.passed is False
    assert result.severity == "critical"
    assert "gd_tools_test_preflight.gd" in result.message
    assert "gd_tools_test_context.gd" in result.message
    assert "gd-tools init" in result.fix_hint


@patch("gd_tools.doctor.__version__", "0.3.0")
def test_check_native_test_addon_passes_with_full_runtime(tmp_path):
    """Doctor passes when every managed native runtime file is deployed."""
    addon = tmp_path / "addons" / "gd-tools-test"
    addon.mkdir(parents=True)
    for name in NATIVE_TEST_ADDON_FILES:
        (addon / name).touch()
    (addon / "_version.txt").write_text("0.3.0\n", encoding="utf-8")

    result = check_native_test_addon(tmp_path)

    assert result.passed is True
    # The check must have inspected the deployment: it reports the version it
    # read and names no absent or outdated file, so an unconditional pass
    # cannot satisfy this test.
    assert "0.3.0" in result.message
    assert "missing" not in result.message.lower()
    assert "outdated" not in result.message.lower()


def test_check_native_test_addon_rejects_one_missing_runtime_file(tmp_path):
    """A single absent managed file is critical, not a warning."""
    addon = tmp_path / "addons" / "gd-tools-test"
    addon.mkdir(parents=True)
    for name in NATIVE_TEST_ADDON_FILES:
        (addon / name).touch()
    (addon / "gd_tools_test_context.gd").unlink()

    result = check_native_test_addon(tmp_path)

    assert result.passed is False
    assert result.severity == "critical"
    assert "gd_tools_test_context.gd" in result.message


# --- check_coverage_addon ---


@pytest.mark.unit
@patch("gd_tools.doctor.__version__", "0.3.0")
def test_check_coverage_addon_passes_when_all_files_present(tmp_path):
    """Test check_coverage_addon passes when all coverage files exist."""
    cov_dir = tmp_path / "addons" / "gd-tools-coverage"
    cov_dir.mkdir(parents=True)
    for fname in ("coverage.gd", "coverage_core.gd"):
        (cov_dir / fname).touch()
    (cov_dir / "_version.txt").write_text("0.3.0\n")
    result = check_coverage_addon(tmp_path)
    assert result.passed is True
    assert result.name == "Coverage Addon"
    assert "installed" in result.message.lower()
    assert "0.3.0" in result.message


@pytest.mark.unit
def test_check_coverage_addon_fails_when_files_missing(tmp_path):
    """Test check_coverage_addon fails when the manifest file is missing."""
    cov_dir = tmp_path / "addons" / "gd-tools-coverage"
    cov_dir.mkdir(parents=True)
    result = check_coverage_addon(tmp_path)
    assert result.passed is False
    assert result.name == "Coverage Addon"
    assert "coverage.gd" in result.message


@pytest.mark.unit
def test_check_coverage_addon_warning_severity(tmp_path):
    """Test check_coverage_addon has warning severity on failure."""
    result = check_coverage_addon(tmp_path)
    assert result.severity == "warning"
    assert "gd-tools init" in result.fix_hint


@pytest.mark.unit
@patch("gd_tools.doctor.__version__", "0.3.0")
def test_check_coverage_addon_warns_when_version_file_missing(tmp_path):
    """Test check_coverage_addon warns when addon files present but version file missing."""
    cov_dir = tmp_path / "addons" / "gd-tools-coverage"
    cov_dir.mkdir(parents=True)
    for fname in ("coverage.gd", "coverage_core.gd"):
        (cov_dir / fname).touch()
    result = check_coverage_addon(tmp_path)
    assert result.passed is True
    assert result.severity == "warning"
    assert "version file missing" in result.message.lower()
    assert "gd-tools init" in result.fix_hint


@pytest.mark.unit
@patch("gd_tools.doctor.__version__", "0.3.0")
def test_check_coverage_addon_warns_when_stale(tmp_path):
    """Test check_coverage_addon warns with both versions when addon is stale."""
    cov_dir = tmp_path / "addons" / "gd-tools-coverage"
    cov_dir.mkdir(parents=True)
    for fname in ("coverage.gd", "coverage_core.gd"):
        (cov_dir / fname).touch()
    (cov_dir / "_version.txt").write_text("0.2.0\n")
    result = check_coverage_addon(tmp_path)
    assert result.passed is True
    assert result.severity == "warning"
    assert "0.2.0" in result.message
    assert "0.3.0" in result.message
    assert "gd-tools init" in result.fix_hint


@pytest.mark.unit
@patch("gd_tools.doctor.__version__", "0.3.0")
def test_check_coverage_addon_warns_when_unparseable_version(tmp_path):
    """Test check_coverage_addon warns when addon version is unparseable."""
    cov_dir = tmp_path / "addons" / "gd-tools-coverage"
    cov_dir.mkdir(parents=True)
    for fname in ("coverage.gd", "coverage_core.gd"):
        (cov_dir / fname).touch()
    (cov_dir / "_version.txt").write_text("not-a-version\n")
    result = check_coverage_addon(tmp_path)
    assert result.passed is True
    assert result.severity == "warning"
    assert "not-a-version" in result.message
    assert "0.3.0" in result.message
    assert "gd-tools init" in result.fix_hint


# --- check_gd_tools_toml ---


@pytest.mark.unit
def test_check_gd_tools_toml_passes_when_valid(tmp_path):
    """Test check_gd_tools_toml passes when gd-tools.toml is valid TOML."""
    toml_file = tmp_path / "gd-tools.toml"
    toml_file.write_text('[godot]\nbinary = "/usr/bin/godot"\n')
    result = check_gd_tools_toml(tmp_path)
    assert result.passed is True
    assert "gd-tools.toml" in result.message


@pytest.mark.unit
def test_check_gd_tools_toml_fails_when_missing(tmp_path):
    """Test check_gd_tools_toml fails when gd-tools.toml does not exist."""
    result = check_gd_tools_toml(tmp_path)
    assert result.passed is False
    assert "not found" in result.message.lower()
    assert "gd-tools init" in result.fix_hint


@pytest.mark.unit
def test_check_gd_tools_toml_fails_when_invalid_toml(tmp_path):
    """Test check_gd_tools_toml fails when gd-tools.toml is invalid TOML."""
    toml_file = tmp_path / "gd-tools.toml"
    toml_file.write_text("this is = = not valid toml [[")
    result = check_gd_tools_toml(tmp_path)
    assert result.passed is False
    assert "invalid" in result.message.lower()


@pytest.mark.unit
def test_check_gd_tools_toml_critical_severity(tmp_path):
    """Test check_gd_tools_toml has critical severity on failure."""
    result = check_gd_tools_toml(tmp_path)
    assert result.severity == "critical"


@pytest.mark.unit
@pytest.mark.parametrize(
    "content",
    [
        "unknown_key = true\n",
        '[test]\nruntime = "gut"\n',
        '[coverage]\nmin_percent = "high"\n',
        "[godot]\nunknown_option = 1\n",
    ],
)
def test_check_gd_tools_toml_fails_when_schema_invalid(tmp_path, content):
    """Test check_gd_tools_toml rejects schema-invalid configs (FR-8)."""
    toml_file = tmp_path / "gd-tools.toml"
    toml_file.write_text(content, encoding="utf-8")
    result = check_gd_tools_toml(tmp_path)
    assert result.passed is False
    assert result.severity == "critical"
    assert "invalid" in result.message.lower()
    assert result.fix_hint


# --- check_autoload ---


@pytest.mark.unit
def test_check_autoload_passes_when_registered(tmp_path):
    """Test check_autoload passes when _GDTCoverage is in [autoload]."""
    project_godot = tmp_path / "project.godot"
    project_godot.write_text(
        "[autoload]\n\n"
        '_GDTCoverage="*res://addons/gd-tools-coverage/coverage.gd"\n'
    )
    result = check_autoload(tmp_path)
    assert result.passed is True
    assert "_GDTCoverage" in result.message


@pytest.mark.unit
def test_check_autoload_fails_when_not_registered(tmp_path):
    """Test check_autoload fails when _GDTCoverage is not in [autoload]."""
    project_godot = tmp_path / "project.godot"
    project_godot.write_text('[autoload]\n\nSomeOther="*res://other.gd"\n')
    result = check_autoload(tmp_path)
    assert result.passed is False
    assert "_GDTCoverage" in result.message
    assert "gd-tools init" in result.fix_hint
    assert "`gd-tools init`" in result.fix_hint
    assert "--with-gut" not in result.fix_hint


@pytest.mark.unit
def test_check_autoload_fails_when_no_project_godot(tmp_path):
    """Test check_autoload fails when project.godot does not exist."""
    result = check_autoload(tmp_path)
    assert result.passed is False
    assert "project.godot" in result.message.lower()


@pytest.mark.unit
def test_check_autoload_critical_severity(tmp_path):
    """Test check_autoload has critical severity on failure."""
    result = check_autoload(tmp_path)
    assert result.severity == "critical"


@pytest.mark.unit
def test_check_autoload_reads_non_ascii_utf8(tmp_path):
    """Test check_autoload reads UTF-8 project.godot with non-ASCII (FR-8)."""
    project_godot = tmp_path / "project.godot"
    project_godot.write_text(
        "; café \u65e5\u672c\u8a9e \u0601 comment\n"
        "[autoload]\n\n"
        '_GDTCoverage="*res://addons/gd-tools-coverage/coverage.gd"\n',
        encoding="utf-8",
    )
    result = check_autoload(tmp_path)
    assert result.passed is True
    assert "_GDTCoverage" in result.message


# --- check_legacy_gut ---


@pytest.mark.unit
def test_check_legacy_gut_reports_artifacts_informationally(tmp_path):
    """Legacy GUT artifacts produce a passing, non-blocking advisory."""
    gut_dir = tmp_path / "addons" / "gut"
    gut_dir.mkdir(parents=True)
    (gut_dir / "gut.gd").write_text("extends Node\n", encoding="utf-8")
    (tmp_path / ".gutconfig.json").write_text('{"dirs": ["res://test/"]}')
    test_dir = tmp_path / "test"
    test_dir.mkdir()
    (test_dir / "legacy_suite.gd").write_text(
        "extends GutTest\n\n\nfunc test_something() -> void:\n\tpass\n",
        encoding="utf-8",
    )

    result = check_legacy_gut(tmp_path)

    assert result.name == "Legacy GUT"
    assert result.passed
    assert "addons/gut" in result.message
    assert ".gutconfig.json" in result.message
    assert "legacy_suite.gd" in result.message
    assert "gd-tools migrate" in result.fix_hint or (
        "gd-tools migrate" in result.message
    )


@pytest.mark.unit
def test_check_legacy_gut_clean_when_no_artifacts(tmp_path):
    """A project without GUT artifacts reports a neutral pass."""
    result = check_legacy_gut(tmp_path)

    assert result.name == "Legacy GUT"
    assert result.passed


# --- run_doctor ---


@pytest.fixture
def _mock_doctor_deps():
    """Mock all doctor dependencies for run_doctor tests.

    By default, all checks pass and Godot is found at version 4.6.2.
    Individual tests can override specific mocks via the returned dict.
    """
    with (
        patch("gd_tools.doctor.find_project_root") as mock_root,
        patch("gd_tools.doctor.load_config") as mock_config,
        patch("gd_tools.doctor.find_godot") as mock_godot,
        patch("gd_tools.doctor.check_godot_binary") as mock_bin,
        patch("gd_tools.doctor.check_godot_version") as mock_ver,
        patch("gd_tools.doctor.check_native_test_addon") as mock_native_addon,
        patch("gd_tools.doctor.check_legacy_gut") as mock_legacy_gut,
        patch("gd_tools.doctor.check_coverage_addon") as mock_cov,
        patch("gd_tools.doctor.check_editor_plugin") as mock_editor_addon,
        patch("gd_tools.doctor.check_gd_tools_toml") as mock_toml,
        patch("gd_tools.doctor.check_gdtoolkit") as mock_gdtoolkit,
        patch("gd_tools.doctor.check_autoload") as mock_autoload,
    ):
        mock_root.return_value = Path("/fake/project")
        mock_config.return_value = GdToolsConfig()
        mock_godot.return_value = GodotInfo(
            path="/usr/bin/godot", version="4.6.2", is_valid=True
        )

        pass_result = CheckResult(name="test", passed=True, message="OK")
        mock_bin.return_value = pass_result
        mock_ver.return_value = pass_result
        mock_native_addon.return_value = pass_result
        mock_legacy_gut.return_value = pass_result
        mock_cov.return_value = pass_result
        mock_editor_addon.return_value = pass_result
        mock_toml.return_value = pass_result
        mock_gdtoolkit.return_value = pass_result
        mock_autoload.return_value = pass_result

        yield {
            "root": mock_root,
            "config": mock_config,
            "godot": mock_godot,
            "binary": mock_bin,
            "version": mock_ver,
            "native_addon": mock_native_addon,
            "legacy_gut": mock_legacy_gut,
            "cov": mock_cov,
            "editor_addon": mock_editor_addon,
            "toml": mock_toml,
            "gdtoolkit": mock_gdtoolkit,
            "autoload": mock_autoload,
        }


@pytest.mark.unit
def test_run_doctor_returns_doctor_result(_mock_doctor_deps):
    """Test run_doctor returns a DoctorResult instance."""
    result = run_doctor()
    assert isinstance(result, DoctorResult)


@pytest.mark.unit
def test_run_doctor_runs_all_9_checks(_mock_doctor_deps):
    """Test run_doctor runs exactly 9 checks."""
    result = run_doctor()
    assert len(result.checks) == 9


@pytest.mark.unit
def test_run_doctor_all_passed_when_no_failures(_mock_doctor_deps):
    """Test all_passed is True when every check passes."""
    result = run_doctor()
    assert result.all_passed is True
    assert all(c.passed for c in result.checks)


@pytest.mark.unit
def test_run_doctor_all_passed_false_when_any_fails(_mock_doctor_deps):
    """Test all_passed is False when any critical check fails (FR-7)."""
    _mock_doctor_deps["binary"].return_value = CheckResult(
        name="Godot Binary",
        passed=False,
        message="Not found",
        severity="critical",
    )
    result = run_doctor()
    assert result.all_passed is False
    assert any(not c.passed for c in result.checks)


@pytest.mark.unit
def test_run_doctor_all_passed_true_when_only_warnings_fail(_mock_doctor_deps):
    """Test all_passed is True when only warning checks fail (FR-7)."""
    _mock_doctor_deps["editor_addon"].return_value = CheckResult(
        name="Editor Plugin",
        passed=False,
        message="Not deployed",
        severity="warning",
    )
    _mock_doctor_deps["cov"].return_value = CheckResult(
        name="Coverage Addon",
        passed=False,
        message="Not deployed",
        severity="warning",
    )
    result = run_doctor()
    assert result.all_passed is True
    assert any(not c.passed for c in result.checks)


@pytest.mark.unit
def test_run_doctor_includes_legacy_gut_advisory(_mock_doctor_deps):
    """Doctor lists the legacy GUT advisory among its diagnostics."""
    _mock_doctor_deps["legacy_gut"].return_value = CheckResult(
        name="Legacy GUT", passed=True, message="No legacy GUT artifacts"
    )

    result = run_doctor()

    names = [c.name for c in result.checks]
    assert "Legacy GUT" in names
    _mock_doctor_deps["legacy_gut"].assert_called_once_with(
        Path("/fake/project"), GdToolsConfig().test.test_dirs
    )


@pytest.mark.unit
def test_run_doctor_never_raises_on_check_exception(_mock_doctor_deps):
    """Test run_doctor catches exceptions and converts to failed CheckResult."""
    _mock_doctor_deps["binary"].side_effect = RuntimeError("boom")
    result = run_doctor()
    assert isinstance(result, DoctorResult)
    assert len(result.checks) == 9
    failed = [c for c in result.checks if not c.passed]
    assert len(failed) == 1
    assert failed[0].name == "Godot Binary"
    assert "Unexpected error: boom" in failed[0].message
    assert failed[0].severity == "critical"
    assert result.all_passed is False


@pytest.mark.unit
def test_run_doctor_resolves_godot_once(_mock_doctor_deps):
    """Test run_doctor calls find_godot at most once per run."""
    run_doctor()
    _mock_doctor_deps["godot"].assert_called_once()


@pytest.mark.unit
def test_run_doctor_shares_resolved_godot_with_both_checks():
    """Test binary and version checks share one resolved GodotInfo."""
    pass_result = CheckResult(name="test", passed=True, message="OK")
    info = GodotInfo(path="/usr/bin/godot", version="4.6.2", is_valid=True)
    with (
        patch("gd_tools.doctor.find_project_root", return_value=Path("/p")),
        patch("gd_tools.doctor.load_config", return_value=GdToolsConfig()),
        patch("gd_tools.doctor.find_godot", return_value=info) as mock_godot,
        patch(
            "gd_tools.doctor.check_native_test_addon",
            return_value=pass_result,
        ),
        patch("gd_tools.doctor.check_legacy_gut", return_value=pass_result),
        patch("gd_tools.doctor.check_coverage_addon", return_value=pass_result),
        patch("gd_tools.doctor.check_editor_plugin", return_value=pass_result),
        patch("gd_tools.doctor.check_gd_tools_toml", return_value=pass_result),
        patch("gd_tools.doctor.check_gdtoolkit", return_value=pass_result),
        patch("gd_tools.doctor.check_autoload", return_value=pass_result),
    ):
        result = run_doctor()

    mock_godot.assert_called_once()
    by_name = {check.name: check for check in result.checks}
    assert by_name["Godot Binary"].passed is True
    assert "/usr/bin/godot" in by_name["Godot Binary"].message
    assert "4.6.2" in by_name["Godot Binary"].message
    assert by_name["Godot Version"].passed is True
    assert "4.6.2" in by_name["Godot Version"].message


@pytest.mark.unit
def test_run_doctor_runs_checks_concurrently_in_canonical_order(
    _mock_doctor_deps,
):
    """Checks run concurrently while results keep canonical order."""
    keys = [
        "binary",
        "version",
        "native_addon",
        "legacy_gut",
        "cov",
        "editor_addon",
        "toml",
        "gdtoolkit",
        "autoload",
    ]
    canonical_names = [
        "Godot Binary",
        "Godot Version",
        "Native Test Addon",
        "Legacy GUT",
        "Coverage Addon",
        "Editor Plugin",
        "gd-tools.toml",
        "GD Toolkit",
        "Autoload",
    ]
    barrier = threading.Barrier(len(keys), timeout=3)

    def make_check(name, delay):
        def _check(*args, **kwargs):
            barrier.wait()
            time.sleep(delay)
            return CheckResult(name=name, passed=True, message="OK")

        return _check

    for index, (key, name) in enumerate(zip(keys, canonical_names)):
        delay = (len(keys) - index) * 0.005
        _mock_doctor_deps[key].side_effect = make_check(name, delay)

    result = run_doctor()

    assert [c.name for c in result.checks] == canonical_names
    assert all(c.passed for c in result.checks)
    assert all(c.message == "OK" for c in result.checks)


@pytest.mark.unit
def test_run_doctor_handles_project_root_not_found(_mock_doctor_deps):
    """Test run_doctor falls back to cwd when project root not found."""
    from gd_tools.errors import ConfigError

    _mock_doctor_deps["root"].side_effect = ConfigError("not found")
    result = run_doctor()
    assert isinstance(result, DoctorResult)
    assert len(result.checks) == 9


@pytest.mark.unit
def test_run_doctor_handles_config_load_failure(_mock_doctor_deps):
    """Test run_doctor uses default config when load_config fails."""
    from gd_tools.errors import ConfigError

    _mock_doctor_deps["config"].side_effect = ConfigError("bad config")
    result = run_doctor()
    assert isinstance(result, DoctorResult)
    assert len(result.checks) == 9


def test_optional_missing_autoload_is_non_blocking(tmp_path):
    """Native mode does not fail doctor for the optional legacy autoload."""
    result = check_autoload(tmp_path, required=False)

    assert result.passed is True
    assert result.severity == "warning"


# --- format_doctor_table ---


def _render_table(table):
    """Render a rich Table to string for testing."""
    console = Console(width=120)
    with console.capture() as capture:
        console.print(table)
    return capture.get()


@pytest.mark.unit
def test_format_doctor_table_has_4_columns():
    """Test format_doctor_table creates a table with 4 columns."""
    result = DoctorResult(checks=[], all_passed=True)
    table = format_doctor_table(result)
    assert len(table.columns) == 4


@pytest.mark.unit
def test_format_doctor_table_shows_checkmark_for_pass():
    """Test format_doctor_table shows checkmark for passing checks."""
    result = DoctorResult(
        checks=[
            CheckResult(name="Test Check", passed=True, message="All good"),
        ],
        all_passed=True,
    )
    table = format_doctor_table(result)
    output = _render_table(table)
    assert "\u2713" in output


@pytest.mark.unit
def test_format_doctor_table_shows_x_for_critical_fail():
    """Test format_doctor_table shows X for critical failures."""
    result = DoctorResult(
        checks=[
            CheckResult(
                name="Test Check",
                passed=False,
                message="Failed",
                severity="critical",
            ),
        ],
        all_passed=False,
    )
    table = format_doctor_table(result)
    output = _render_table(table)
    assert "\u2717" in output


@pytest.mark.unit
def test_format_doctor_table_shows_warning_for_warning_fail():
    """Test format_doctor_table shows warning symbol for warning failures."""
    result = DoctorResult(
        checks=[
            CheckResult(
                name="Test Check",
                passed=False,
                message="Warning issue",
                severity="warning",
            ),
        ],
        all_passed=False,
    )
    table = format_doctor_table(result)
    output = _render_table(table)
    assert "\u26a0" in output


@pytest.mark.unit
def test_format_doctor_table_includes_fix_hints():
    """Test format_doctor_table includes fix hints for failures."""
    result = DoctorResult(
        checks=[
            CheckResult(
                name="Test Check",
                passed=False,
                message="Failed",
                fix_hint="Run this command to fix",
                severity="critical",
            ),
        ],
        all_passed=False,
    )
    table = format_doctor_table(result)
    output = _render_table(table)
    assert "Run this command to fix" in output


@pytest.mark.unit
def test_format_doctor_table_shows_summary_line():
    """Test format_doctor_table shows X/9 checks passed summary."""
    checks = [
        CheckResult(name=f"Check {i}", passed=True, message="OK")
        for i in range(9)
    ]
    result = DoctorResult(checks=checks, all_passed=True)
    table = format_doctor_table(result)
    output = _render_table(table)
    assert "9/9" in output
    assert "passed" in output.lower()


# --- check_editor_plugin ---


@pytest.mark.unit
def test_check_editor_plugin_missing_files(tmp_path: Path):
    """Doctor warns when the editor plugin addon is not deployed."""
    result = check_editor_plugin(tmp_path)

    assert result.name == "Editor Plugin"
    assert result.passed is False
    assert result.severity == "warning"
    assert "missing" in result.message.lower()
    assert "gd-tools init" in result.fix_hint


@pytest.mark.unit
def test_check_editor_plugin_current(tmp_path: Path):
    """Doctor reports the editor plugin as installed when current."""
    from gd_tools import __version__

    addon_dir = tmp_path / "addons" / "gd-tools-editor"
    addon_dir.mkdir(parents=True)
    for name in ("plugin.cfg", "plugin.gd", "dock.gd", "coverage_overlay.gd"):
        (addon_dir / name).write_text("# stub\n", encoding="utf-8")
    (addon_dir / "_version.txt").write_text(
        f"{__version__}\n", encoding="utf-8"
    )

    result = check_editor_plugin(tmp_path)

    assert result.passed is True
    assert "installed" in result.message.lower()


@pytest.mark.unit
def test_check_editor_plugin_stale(tmp_path: Path):
    """Doctor warns when the deployed editor plugin is outdated."""
    addon_dir = tmp_path / "addons" / "gd-tools-editor"
    addon_dir.mkdir(parents=True)
    for name in ("plugin.cfg", "plugin.gd", "dock.gd", "coverage_overlay.gd"):
        (addon_dir / name).write_text("# stub\n", encoding="utf-8")
    (addon_dir / "_version.txt").write_text("0.0.1\n", encoding="utf-8")

    result = check_editor_plugin(tmp_path)

    assert result.passed is True
    assert result.severity == "warning"
    assert "outdated" in result.message.lower()


@pytest.mark.unit
def test_check_editor_plugin_missing_version_file(tmp_path: Path):
    """Doctor warns (non-blocking) when the version file is absent."""
    addon_dir = tmp_path / "addons" / "gd-tools-editor"
    addon_dir.mkdir(parents=True)
    for name in ("plugin.cfg", "plugin.gd", "dock.gd", "coverage_overlay.gd"):
        (addon_dir / name).write_text("# stub\n", encoding="utf-8")

    result = check_editor_plugin(tmp_path)

    assert result.passed is True
    assert result.severity == "warning"
    assert "version file missing" in result.message


@pytest.mark.unit
def test_run_doctor_includes_editor_plugin_check(_mock_doctor_deps):
    """Doctor lists the editor plugin check among its diagnostics."""
    _mock_doctor_deps["editor_addon"].return_value = CheckResult(
        name="Editor Plugin", passed=True, message="OK"
    )

    result = run_doctor()

    names = [c.name for c in result.checks]
    assert "Editor Plugin" in names
    _mock_doctor_deps["editor_addon"].assert_called_once_with(
        Path("/fake/project")
    )


@pytest.mark.unit
def test_check_editor_plugin_after_init_reports_current(tmp_path: Path):
    """Doctor accepts a project right after init deployed the plugin."""
    from gd_tools import __version__

    install_editor_plugin(tmp_path)

    result = check_editor_plugin(tmp_path)

    assert result.name == "Editor Plugin"
    assert result.passed is True
    assert result.severity == "critical"
    assert f"v{__version__}" in result.message
    assert __version__ == "1.0.0"


@pytest.mark.unit
def test_check_editor_plugin_version_parity_with_plugin_cfg(tmp_path: Path):
    """Doctor's version check uses the same stamp init writes from plugin.cfg."""
    install_editor_plugin(tmp_path)
    addon_dir = tmp_path / "addons" / "gd-tools-editor"
    cfg = (addon_dir / "plugin.cfg").read_text(encoding="utf-8")
    stamp = (addon_dir / "_version.txt").read_text(encoding="utf-8").strip()

    assert f'version="{stamp}"' in cfg
    assert check_editor_plugin(tmp_path).passed is True

    # A stamp behind the bundled plugin.cfg version reads as outdated.
    (addon_dir / "_version.txt").write_text("0.0.1\n", encoding="utf-8")
    stale = check_editor_plugin(tmp_path)
    assert stale.passed is True
    assert stale.severity == "warning"
    assert "outdated" in stale.message.lower()


@pytest.mark.unit
def test_check_editor_plugin_managed_files_match_init(tmp_path: Path):
    """Doctor checks exactly the file set that init deploys."""
    addon_dir = tmp_path / "addons" / "gd-tools-editor"
    addon_dir.mkdir(parents=True)
    for name in EDITOR_PLUGIN_FILES:
        (addon_dir / name).write_text("# stub\n", encoding="utf-8")
    (addon_dir / "_version.txt").write_text("1.0.0\n", encoding="utf-8")

    assert check_editor_plugin(tmp_path).passed is True

    (addon_dir / EDITOR_PLUGIN_FILES[-1]).unlink()
    missing = check_editor_plugin(tmp_path)
    assert missing.passed is False
    assert EDITOR_PLUGIN_FILES[-1] in missing.message


# --- doctor --fix remediation ---


def _make_fix_project(tmp_path: Path) -> Path:
    """Create a minimal Godot project with one user script."""
    (tmp_path / "project.godot").write_text(
        '[application]\n\nconfig/name="TestGame"\n',
        encoding="utf-8",
    )
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "player.gd").write_text(
        "extends Node\n# user-authored code, never touched\n",
        encoding="utf-8",
    )
    return scripts / "player.gd"


@pytest.mark.unit
def test_fix_creates_missing_addons_and_scaffolding(tmp_path: Path):
    """--fix installs managed addons and creates owned scaffolding."""
    from gd_tools import __version__

    user_script = _make_fix_project(tmp_path)

    result = fix_doctor_issues(tmp_path)

    assert result.outside_project is False
    assert result.config_error is None
    assert result.errors == []
    for check_name in (
        "Coverage Addon",
        "Native Test Addon",
        "Editor Plugin",
        "gd-tools.toml",
        "gdlintrc",
        "gdformatrc",
        ".gd-tools/",
    ):
        assert check_name in result.fixed_names
    assert (tmp_path / "gd-tools.toml").exists()
    assert (tmp_path / "gdlintrc").exists()
    assert (tmp_path / "gdformatrc").exists()
    assert (tmp_path / ".gd-tools").is_dir()
    stamp = (
        (tmp_path / "addons" / "gd-tools-coverage" / "_version.txt")
        .read_text(encoding="utf-8")
        .strip()
    )
    assert stamp == __version__
    # User-authored scripts and project.godot are never modified.
    assert "user-authored code" in user_script.read_text(encoding="utf-8")
    assert 'config/name="TestGame"' in (tmp_path / "project.godot").read_text(
        encoding="utf-8"
    )


@pytest.mark.unit
def test_fix_recognizes_dot_prefixed_rc_files(tmp_path: Path):
    """Existing .gdlintrc/.gdformatrc satisfy the rc checks (no duplicates)."""
    _make_fix_project(tmp_path)
    (tmp_path / ".gdlintrc").write_text("# my lint config\n", encoding="utf-8")
    (tmp_path / ".gdformatrc").write_text(
        "# my format config\n", encoding="utf-8"
    )

    result = fix_doctor_issues(tmp_path)

    assert "gdlintrc" not in result.fixed_names
    assert "gdformatrc" not in result.fixed_names
    assert not (tmp_path / "gdlintrc").exists()
    assert not (tmp_path / "gdformatrc").exists()
    assert (tmp_path / ".gdlintrc").read_text(encoding="utf-8") == (
        "# my lint config\n"
    )
    assert (tmp_path / ".gdformatrc").read_text(encoding="utf-8") == (
        "# my format config\n"
    )


@pytest.mark.unit
def test_fix_is_idempotent_second_run_fixes_nothing(
    tmp_path: Path,
):
    """A second --fix run reports nothing newly fixed."""
    _make_fix_project(tmp_path)

    first = fix_doctor_issues(tmp_path)
    second = fix_doctor_issues(tmp_path)

    assert first.fixed_names
    assert second.fixed == []
    assert second.fixed_names == []
    assert second.errors == []


@pytest.mark.unit
def test_fix_updates_stale_addon_and_preserves_backup(
    tmp_path: Path,
):
    """--fix refreshes an outdated addon, keeping the .backups/ copy."""
    from gd_tools import __version__

    _make_fix_project(tmp_path)
    fix_doctor_issues(tmp_path)
    coverage_dir = tmp_path / "addons" / "gd-tools-coverage"
    (coverage_dir / "coverage.gd").write_text(
        "# user-modified managed file\n", encoding="utf-8"
    )
    (coverage_dir / "_version.txt").write_text("0.0.1\n")

    result = fix_doctor_issues(tmp_path)

    assert result.fixed_names == ["Coverage Addon"]
    backup = coverage_dir / ".backups" / "coverage.gd.bak"
    assert backup.read_text(encoding="utf-8") == (
        "# user-modified managed file\n"
    )
    assert (coverage_dir / "_version.txt").read_text(
        encoding="utf-8"
    ).strip() == __version__


@pytest.mark.unit
def test_fix_does_not_downgrade_newer_addon(tmp_path: Path):
    """A deployed addon newer than the CLI is compatible: no downgrade."""
    _make_fix_project(tmp_path)
    fix_doctor_issues(tmp_path)
    coverage_dir = tmp_path / "addons" / "gd-tools-coverage"
    (coverage_dir / "_version.txt").write_text("999.0.0\n")

    result = fix_doctor_issues(tmp_path)

    assert "Coverage Addon" not in result.fixed_names
    assert (coverage_dir / "_version.txt").read_text(
        encoding="utf-8"
    ).strip() == "999.0.0"


@pytest.mark.unit
def test_fix_leaves_invalid_toml_untouched(tmp_path: Path):
    """--fix never overwrites an existing (even invalid) gd-tools.toml."""
    _make_fix_project(tmp_path)
    toml_path = tmp_path / "gd-tools.toml"
    toml_path.write_text("this is = not valid toml [\n")

    result = fix_doctor_issues(tmp_path)

    assert toml_path.read_text(encoding="utf-8") == (
        "this is = not valid toml [\n"
    )
    assert "gd-tools.toml" not in result.fixed_names


@pytest.mark.unit
def test_fix_outside_project_creates_no_files(tmp_path: Path):
    """Outside a Godot project --fix is a clean critical report only."""
    empty = tmp_path / "empty"
    empty.mkdir()

    result = fix_doctor_issues(empty)

    assert result.outside_project is True
    assert result.project_root is None
    assert result.config_error is not None
    assert result.config_error.exit_code == 2
    assert result.fixed == []
    assert list(empty.iterdir()) == []


@pytest.mark.unit
def test_doctor_command_fix_reports_fixed_and_remaining(
    tmp_path: Path,
    monkeypatch,
):
    """CLI --fix reports fixed items and the remaining Godot failure."""
    from click.testing import CliRunner

    from gd_tools.cli import cli

    _make_fix_project(tmp_path)
    toolkit_ok = CheckResult(
        name="GD Toolkit",
        passed=True,
        message="gdtoolkit available",
        fix_hint="",
        severity="critical",
    )
    monkeypatch.chdir(tmp_path)
    with (
        patch(
            "gd_tools.doctor.find_godot",
            side_effect=GodotNotFoundError("not found here"),
        ),
        patch("gd_tools.doctor.check_gdtoolkit", return_value=toolkit_ok),
    ):
        runner = CliRunner()
        result = runner.invoke(cli, ["doctor", "--fix"])

        assert result.exit_code == 1
        assert (tmp_path / "gd-tools.toml").exists()
        assert (tmp_path / "addons" / "gd-tools-coverage").is_dir()
        assert "Fixed Coverage Addon" in result.output
        assert "Remaining failure: Godot Binary" in result.output

        second = runner.invoke(cli, ["doctor", "--fix"])
        assert second.exit_code == 1
        assert "Fixed Coverage Addon" not in second.output


@pytest.mark.unit
def test_doctor_command_without_fix_creates_nothing(
    tmp_path: Path,
    monkeypatch,
):
    """Plain doctor (no --fix) never writes files."""
    from click.testing import CliRunner

    from gd_tools.cli import cli

    _make_fix_project(tmp_path)
    monkeypatch.chdir(tmp_path)
    runner = CliRunner()
    runner.invoke(cli, ["doctor"])

    assert not (tmp_path / "addons").exists()
    assert not (tmp_path / "gd-tools.toml").exists()
    assert not (tmp_path / ".gd-tools").exists()
