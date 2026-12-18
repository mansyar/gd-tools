"""Unit tests for ``gd-tools addons`` and the addons manager.

Covers managed-addon status classification (missing / unparseable /
outdated / current / newer), ``addons status [--check]``,
``addons update [--dry-run]``, backup preservation through the
``init`` installers, and the no-downgrade rule for addons deployed
newer than the CLI.
"""

import shutil
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from click.testing import CliRunner

from gd_tools import __version__
from gd_tools.addons_manager import (
    get_addons_status,
    update_addons,
)
from gd_tools.cli import cli
from gd_tools.init import COVERAGE_ADDON_FILES

ADDON_NAMES = ["gd-tools-coverage", "gd-tools-test", "gd-tools-editor"]


def _make_project(tmp_path: Path) -> Path:
    """Create a minimal Godot project root."""
    (tmp_path / "project.godot").write_text(
        '[application]\n\nconfig/name="TestGame"\n',
        encoding="utf-8",
    )
    return tmp_path


def _snapshot(root: Path) -> dict[str, bytes]:
    """Map every file under root (relative posix path) to its bytes."""
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _stamp(root: Path, addon: str, version: str) -> None:
    """Overwrite one addon's version stamp."""
    (root / "addons" / addon / "_version.txt").write_text(
        version + "\n", encoding="utf-8"
    )


def _status_by_name(root: Path, name: str):
    """Return the status row for one addon."""
    return next(s for s in get_addons_status(root) if s.name == name)


# --- Manager status classification ---


@pytest.mark.unit
def test_status_missing_when_no_addons_installed(tmp_path: Path):
    """A fresh project reports every managed addon as missing."""
    root = _make_project(tmp_path)

    statuses = get_addons_status(root)

    assert [s.name for s in statuses] == ADDON_NAMES
    assert all(s.status == "missing" for s in statuses)
    assert all(s.needs_update for s in statuses)
    assert all(s.cli_version == __version__ for s in statuses)
    assert all(s.deployed_version is None for s in statuses)


@pytest.mark.unit
def test_status_current_after_update(tmp_path: Path):
    """After update every addon is current at the CLI version."""
    root = _make_project(tmp_path)
    result = update_addons(root)

    assert sorted(result.updated) == sorted(ADDON_NAMES)
    assert result.skipped == []
    statuses = get_addons_status(root)
    assert all(s.status == "current" for s in statuses)
    assert all(s.deployed_version == __version__ for s in statuses)
    assert not any(s.needs_update for s in statuses)


@pytest.mark.unit
def test_status_outdated_for_older_stamp(tmp_path: Path):
    """A stamp behind the CLI version reads as outdated."""
    root = _make_project(tmp_path)
    update_addons(root)
    _stamp(root, "gd-tools-coverage", "0.0.1")

    entry = _status_by_name(root, "gd-tools-coverage")

    assert entry.status == "outdated"
    assert entry.deployed_version == "0.0.1"
    assert entry.needs_update is True


@pytest.mark.unit
def test_status_unparseable_for_garbage_stamp(tmp_path: Path):
    """A non-version stamp reads as unparseable and needs update."""
    root = _make_project(tmp_path)
    update_addons(root)
    _stamp(root, "gd-tools-test", "not-a-version")

    entry = _status_by_name(root, "gd-tools-test")

    assert entry.status == "unparseable"
    assert entry.deployed_version == "not-a-version"
    assert entry.needs_update is True


@pytest.mark.unit
def test_status_unparseable_when_version_file_missing(
    tmp_path: Path,
):
    """Files present but no stamp reads as unparseable."""
    root = _make_project(tmp_path)
    update_addons(root)
    (root / "addons" / "gd-tools-editor" / "_version.txt").unlink()

    entry = _status_by_name(root, "gd-tools-editor")

    assert entry.status == "unparseable"
    assert entry.deployed_version is None
    assert entry.needs_update is True


@pytest.mark.unit
def test_status_missing_when_a_managed_file_is_absent(
    tmp_path: Path,
):
    """One missing managed file makes the addon missing."""
    root = _make_project(tmp_path)
    update_addons(root)
    victim = COVERAGE_ADDON_FILES[-1]
    (root / "addons" / "gd-tools-coverage" / victim).unlink()

    entry = _status_by_name(root, "gd-tools-coverage")

    assert entry.status == "missing"
    assert victim in entry.detail
    assert entry.needs_update is True


@pytest.mark.unit
def test_status_newer_is_compatible_not_outdated(tmp_path: Path):
    """A deployed version newer than the CLI needs no update."""
    root = _make_project(tmp_path)
    update_addons(root)
    _stamp(root, "gd-tools-coverage", "999.0.0")

    entry = _status_by_name(root, "gd-tools-coverage")

    assert entry.status == "newer"
    assert entry.needs_update is False


@pytest.mark.unit
def test_status_newer_with_missing_legacy_file_is_not_needs_update(
    tmp_path: Path,
):
    """A parseable newer stamp wins over legacy missing-file checks.

    A future CLI may rename/drop a file this CLI still lists; that must
    not reclassify a newer-than-CLI addon as missing (and downgrade it).
    """
    root = _make_project(tmp_path)
    update_addons(root)
    _stamp(root, "gd-tools-coverage", "999.0.0")
    victim = COVERAGE_ADDON_FILES[-1]
    (root / "addons" / "gd-tools-coverage" / victim).unlink()

    entry = _status_by_name(root, "gd-tools-coverage")

    assert entry.status == "newer"
    assert entry.needs_update is False


# --- Manager update behavior ---


@pytest.mark.unit
def test_update_dry_run_writes_nothing(tmp_path: Path):
    """A dry run reports the plan and leaves the tree untouched."""
    root = _make_project(tmp_path)
    update_addons(root)
    _stamp(root, "gd-tools-coverage", "0.0.1")
    before = _snapshot(root)

    result = update_addons(root, dry_run=True)

    assert result.dry_run is True
    assert result.planned == ["gd-tools-coverage"]
    assert result.updated == []
    assert _snapshot(root) == before
    assert result.statuses_after[0].status == "outdated"


@pytest.mark.unit
def test_update_preserves_backup_of_modified_file(
    tmp_path: Path,
):
    """Reinstalling an outdated addon backs up user-modified files."""
    root = _make_project(tmp_path)
    update_addons(root)
    coverage_dir = root / "addons" / "gd-tools-coverage"
    (coverage_dir / "coverage.gd").write_text(
        "# user-modified managed file\n", encoding="utf-8"
    )
    _stamp(root, "gd-tools-coverage", "0.0.1")

    result = update_addons(root)

    assert result.updated == ["gd-tools-coverage"]
    backup = coverage_dir / ".backups" / "coverage.gd.bak"
    assert backup.read_text(encoding="utf-8") == (
        "# user-modified managed file\n"
    )
    assert _status_by_name(root, "gd-tools-coverage").status == ("current")


@pytest.mark.unit
def test_update_does_not_downgrade_newer_addon(tmp_path: Path):
    """update leaves a newer-than-CLI addon untouched."""
    root = _make_project(tmp_path)
    update_addons(root)
    _stamp(root, "gd-tools-coverage", "999.0.0")

    result = update_addons(root)

    assert result.updated == []
    assert "gd-tools-coverage" in result.skipped
    assert _status_by_name(root, "gd-tools-coverage").status == ("newer")


@pytest.mark.unit
def test_update_is_idempotent(tmp_path: Path):
    """A second update installs nothing."""
    root = _make_project(tmp_path)
    update_addons(root)

    second = update_addons(root)

    assert second.updated == []
    assert second.planned == []
    assert sorted(second.skipped) == sorted(ADDON_NAMES)


@pytest.mark.unit
def test_update_dispatches_to_init_installers(tmp_path: Path):
    """Only the needing addon is routed to its init installer."""
    root = _make_project(tmp_path)
    update_addons(root)
    shutil.rmtree(root / "addons" / "gd-tools-coverage")
    coverage_installer = MagicMock()
    with (
        patch(
            "gd_tools.addons_manager.install_coverage_addon",
            coverage_installer,
        ),
        patch(
            "gd_tools.addons_manager.install_native_test_addon"
        ) as test_installer,
        patch(
            "gd_tools.addons_manager.install_editor_plugin"
        ) as editor_installer,
    ):
        result = update_addons(root)

    coverage_installer.assert_called_once_with(root)
    test_installer.assert_not_called()
    editor_installer.assert_not_called()
    assert result.updated == ["gd-tools-coverage"]


# --- CLI: addons status ---


@pytest.mark.unit
def test_addons_status_lists_missing_and_exits_zero(
    tmp_path: Path,
    monkeypatch,
):
    """Plain status reports missing addons but exits 0."""
    _make_project(tmp_path)
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(cli, ["addons", "status"])

    assert result.exit_code == 0
    for name in ADDON_NAMES:
        assert name in result.output
    assert "missing" in result.output


@pytest.mark.unit
def test_addons_status_check_exits_one_when_needing_update(
    tmp_path: Path,
    monkeypatch,
):
    """--check exits 1 while any addon is missing/outdated."""
    _make_project(tmp_path)
    monkeypatch.chdir(tmp_path)
    runner = CliRunner()

    missing = runner.invoke(cli, ["addons", "status", "--check"])
    assert missing.exit_code == 1

    runner.invoke(cli, ["addons", "update"])
    current = runner.invoke(cli, ["addons", "status", "--check"])
    assert current.exit_code == 0


@pytest.mark.unit
def test_addons_status_check_passes_with_newer_addon(
    tmp_path: Path,
    monkeypatch,
):
    """--check treats a newer-than-CLI addon as compatible."""
    root = _make_project(tmp_path)
    update_addons(root)
    _stamp(root, "gd-tools-coverage", "999.0.0")
    monkeypatch.chdir(root)

    result = CliRunner().invoke(cli, ["addons", "status", "--check"])

    assert result.exit_code == 0
    assert "newer" in result.output


@pytest.mark.unit
def test_addons_status_outside_project_is_config_error(
    tmp_path: Path,
    monkeypatch,
):
    """Status outside a Godot project exits 2 and writes nothing."""
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(cli, ["addons", "status"])

    assert result.exit_code == 2
    assert "project.godot" in result.output
    assert list(tmp_path.iterdir()) == []


# --- CLI: addons update ---


@pytest.mark.unit
def test_addons_update_installs_missing_addons(
    tmp_path: Path,
    monkeypatch,
):
    """update installs every missing managed addon."""
    root = _make_project(tmp_path)
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(cli, ["addons", "update"])

    assert result.exit_code == 0
    for name in ADDON_NAMES:
        assert (root / "addons" / name).is_dir()
    assert all(s.status == "current" for s in get_addons_status(root))


@pytest.mark.unit
def test_addons_update_dry_run_writes_nothing(
    tmp_path: Path,
    monkeypatch,
):
    """update --dry-run reports the plan with zero writes."""
    root = _make_project(tmp_path)
    monkeypatch.chdir(tmp_path)
    before = _snapshot(root)

    result = CliRunner().invoke(cli, ["addons", "update", "--dry-run"])

    assert result.exit_code == 0
    assert "Would update" in result.output
    assert _snapshot(root) == before
    assert not (root / "addons").exists()


@pytest.mark.unit
def test_addons_update_second_run_reports_current(
    tmp_path: Path,
    monkeypatch,
):
    """A second update reports everything current."""
    _make_project(tmp_path)
    monkeypatch.chdir(tmp_path)
    runner = CliRunner()
    runner.invoke(cli, ["addons", "update"])

    result = runner.invoke(cli, ["addons", "update"])

    assert result.exit_code == 0
    assert "current" in result.output.lower()
    assert "Updated gd-tools" not in result.output


@pytest.mark.unit
def test_addons_update_outside_project_is_config_error(
    tmp_path: Path,
    monkeypatch,
):
    """Update outside a Godot project exits 2 and writes nothing."""
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(cli, ["addons", "update"])

    assert result.exit_code == 2
    assert "project.godot" in result.output
    assert list(tmp_path.iterdir()) == []
