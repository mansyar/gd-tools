"""Unit tests for the stale addon detection module."""

import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

pytestmark = pytest.mark.unit


def _write_version(tmp_path, addon_name, version):
    """Deploy an addon version file under ``addons/<addon_name>``."""
    addon_dir = tmp_path / "addons" / addon_name
    addon_dir.mkdir(parents=True, exist_ok=True)
    (addon_dir / "_version.txt").write_text(f"{version}\n", encoding="utf-8")


@patch("gd_tools.addon_check.find_project_root")
@patch("gd_tools.addon_check.__version__", "0.3.0")
def test_no_warning_when_versions_match(mock_find_root, tmp_path, capsys):
    """No warning when addon versions equal the package version."""
    _write_version(tmp_path, "gd-tools-coverage", "0.3.0")
    _write_version(tmp_path, "gd-tools-test", "0.3.0")

    mock_find_root.return_value = tmp_path

    from gd_tools.addon_check import check_addon_version

    check_addon_version()

    captured = capsys.readouterr()
    assert captured.err == ""
    assert captured.out == ""


@patch("gd_tools.addon_check.find_project_root")
@patch("gd_tools.addon_check.__version__", "0.3.0")
def test_stale_warning_when_addon_older(mock_find_root, tmp_path, capsys):
    """Stale warning printed to stderr when addon version < package version."""
    addon_dir = tmp_path / "addons" / "gd-tools-coverage"
    addon_dir.mkdir(parents=True)
    (addon_dir / "_version.txt").write_text("0.2.0\n", encoding="utf-8")

    mock_find_root.return_value = tmp_path

    from gd_tools.addon_check import check_addon_version

    check_addon_version()

    captured = capsys.readouterr()
    assert "WARNING" in captured.err
    assert "outdated" in captured.err
    assert "v0.2.0" in captured.err
    assert "v0.3.0" in captured.err


@patch("gd_tools.addon_check.find_project_root")
@patch("gd_tools.addon_check.__version__", "0.3.0")
def test_missing_file_warning(mock_find_root, tmp_path, capsys):
    """Missing file warning printed when version file is absent."""
    addon_dir = tmp_path / "addons" / "gd-tools-coverage"
    addon_dir.mkdir(parents=True)

    mock_find_root.return_value = tmp_path

    from gd_tools.addon_check import check_addon_version

    check_addon_version()

    captured = capsys.readouterr()
    assert "WARNING" in captured.err
    assert "version file not found" in captured.err
    assert "gd-tools init" in captured.err


@patch("gd_tools.addon_check.find_project_root")
@patch("gd_tools.addon_check.__version__", "0.3.0")
def test_no_warning_when_addon_newer(mock_find_root, tmp_path, capsys):
    """No warning when addon versions > package version (downgrade scenario)."""
    _write_version(tmp_path, "gd-tools-coverage", "0.4.0")
    _write_version(tmp_path, "gd-tools-test", "0.4.0")

    mock_find_root.return_value = tmp_path

    from gd_tools.addon_check import check_addon_version

    check_addon_version()

    captured = capsys.readouterr()
    assert captured.err == ""


@patch("gd_tools.addon_check.find_project_root")
@patch("gd_tools.addon_check.__version__", "0.3.0")
def test_stale_warning_when_unparseable(mock_find_root, tmp_path, capsys):
    """Stale warning printed when version string is unparseable."""
    addon_dir = tmp_path / "addons" / "gd-tools-coverage"
    addon_dir.mkdir(parents=True)
    (addon_dir / "_version.txt").write_text("not-a-version\n", encoding="utf-8")

    mock_find_root.return_value = tmp_path

    from gd_tools.addon_check import check_addon_version

    check_addon_version()

    captured = capsys.readouterr()
    assert "WARNING" in captured.err
    assert "outdated" in captured.err
    assert "not-a-version" in captured.err
    assert "v0.3.0" in captured.err


def test_suppressed_by_env_var(monkeypatch, capsys):
    """Check is fully suppressed when GD_TOOLS_NO_UPDATE_CHECK=1."""
    monkeypatch.setenv("GD_TOOLS_NO_UPDATE_CHECK", "1")

    from gd_tools.addon_check import check_addon_version

    check_addon_version()

    captured = capsys.readouterr()
    assert captured.err == ""


@patch("gd_tools.addon_check.find_project_root")
def test_fails_silently_on_unexpected_error(mock_find_root, capsys):
    """Check fails silently (no exception, no crash) on unexpected file system errors."""
    mock_find_root.side_effect = RuntimeError("Unexpected error")

    from gd_tools.addon_check import check_addon_version

    check_addon_version()  # Should not raise

    captured = capsys.readouterr()
    assert captured.err == ""


@patch("gd_tools.addon_check.find_project_root")
@patch("gd_tools.addon_check.__version__", "0.3.0")
def test_stale_native_addon_warns(mock_find_root, tmp_path, capsys):
    """Stale gd-tools-test addon warns even when coverage addon is current."""
    _write_version(tmp_path, "gd-tools-coverage", "0.3.0")
    _write_version(tmp_path, "gd-tools-test", "0.2.0")

    mock_find_root.return_value = tmp_path

    from gd_tools.addon_check import check_addon_version

    check_addon_version()

    captured = capsys.readouterr()
    assert "WARNING" in captured.err
    assert "Native test" in captured.err
    assert "outdated" in captured.err
    assert "v0.2.0" in captured.err
    assert "v0.3.0" in captured.err
    assert "Coverage addon is outdated" not in captured.err


@patch("gd_tools.addon_check.find_project_root")
@patch("gd_tools.addon_check.__version__", "0.3.0")
def test_missing_native_addon_warns(mock_find_root, tmp_path, capsys):
    """Missing gd-tools-test version file warns when coverage addon is fine."""
    _write_version(tmp_path, "gd-tools-coverage", "0.3.0")

    mock_find_root.return_value = tmp_path

    from gd_tools.addon_check import check_addon_version

    check_addon_version()

    captured = capsys.readouterr()
    assert "WARNING" in captured.err
    assert "Native test" in captured.err
    assert "version file not found" in captured.err
    assert "addons/gd-tools-test/_version.txt" in captured.err


@patch("gd_tools.addon_check.find_project_root")
@patch("gd_tools.addon_check.__version__", "0.3.0")
def test_both_stale_addons_each_warn(mock_find_root, tmp_path, capsys):
    """Both addons are checked: two stale addons produce two warnings."""
    _write_version(tmp_path, "gd-tools-coverage", "0.1.0")
    _write_version(tmp_path, "gd-tools-test", "0.1.0")

    mock_find_root.return_value = tmp_path

    from gd_tools.addon_check import check_addon_version

    check_addon_version()

    captured = capsys.readouterr()
    assert captured.err.count("WARNING") >= 2
    assert "Coverage addon is outdated" in captured.err
    assert "Native test addon is outdated" in captured.err


@patch("gd_tools.addon_check.find_project_root")
@patch("gd_tools.addon_check.__version__", "0.3.0")
def test_unparseable_native_addon_warns_stale(mock_find_root, tmp_path, capsys):
    """Unparseable gd-tools-test version warns as outdated."""
    _write_version(tmp_path, "gd-tools-coverage", "0.3.0")
    _write_version(tmp_path, "gd-tools-test", "not-a-version")

    mock_find_root.return_value = tmp_path

    from gd_tools.addon_check import check_addon_version

    check_addon_version()

    captured = capsys.readouterr()
    assert "WARNING" in captured.err
    assert "Native test" in captured.err
    assert "outdated" in captured.err
    assert "not-a-version" in captured.err


def test_importing_addon_check_does_not_import_config():
    """addon_check uses project_root directly, avoiding config dependencies."""
    repo_root = Path(__file__).resolve().parents[2]
    script = (
        "import sys\n"
        "import gd_tools.addon_check\n"
        "loaded = [m for m in sys.modules if "
        "m == 'gd_tools.config' or m.startswith('gd_tools.config.') "
        "or m == 'pydantic' or m.startswith('pydantic.')]\n"
        "assert not loaded, loaded\n"
    )
    env = os.environ.copy()
    env["PYTHONPATH"] = str(repo_root / "src")
    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        cwd=repo_root,
        env=env,
    )
    assert result.returncode == 0, result.stderr
