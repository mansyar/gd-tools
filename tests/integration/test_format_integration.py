"""Integration tests for the format command.

Tests the full CLI flow: load_config → run_format → render output → exit code.
Uses fixture .gd files from tests/fixtures/ and the real run_format function
(only load_config is mocked since no project.godot exists in the test env).

Also verifies gdformatrc integration: generate_gdformatrc() creates a valid
file whose exclude list matches the config, and format respects those excludes.
"""

import shutil
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml
from click.testing import CliRunner

from gd_tools.cli import cli
from gd_tools.config import DEFAULT_EXCLUDES, GdToolsConfig, generate_gdformatrc

pytestmark = pytest.mark.integration

FIXTURES_DIR = Path(__file__).parent.parent / "fixtures"


def _copy_fixture(tmp_path: Path, name: str, dest_name: str | None = None):
    """Copy a fixture file into tmp_path, optionally renaming it."""
    src = FIXTURES_DIR / name
    dst = tmp_path / (dest_name or name)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(src, dst)
    return dst


def _pad_for_process_pool(tmp_path: Path) -> None:
    """Pad root fixtures past the aggregate process-work threshold."""
    pad = ("# " + "x" * 197 + "\n") * 50
    for gd_file in tmp_path.rglob("*.gd"):
        gd_file.write_text(
            gd_file.read_text(encoding="utf-8") + pad, encoding="utf-8"
        )


# --- Full format runs (default mode) ---


def test_format_full_run_default_mode(tmp_path):
    """Full format run in default mode formats unformatted files in place."""
    bad_file = _copy_fixture(tmp_path, "bad.gd")
    clean_file = _copy_fixture(tmp_path, "clean.gd")
    original_bad = bad_file.read_text()

    runner = CliRunner()
    mock_config = GdToolsConfig()
    with patch(
        "gd_tools.commands.format.load_config", return_value=mock_config
    ):
        result = runner.invoke(cli, ["format", str(tmp_path)])

    assert result.exit_code == 0
    assert "Formatted 1 of 2 file(s)" in result.output
    # bad.gd was reformatted (content changed)
    assert bad_file.read_text() != original_bad
    # clean.gd was not changed
    assert clean_file.read_text() == "extends Node\n"


def test_format_full_run_all_formatted(tmp_path):
    """Full format run when all files are already formatted."""
    _copy_fixture(tmp_path, "clean.gd")

    runner = CliRunner()
    mock_config = GdToolsConfig()
    with patch(
        "gd_tools.commands.format.load_config", return_value=mock_config
    ):
        result = runner.invoke(cli, ["format", str(tmp_path)])

    assert result.exit_code == 0
    assert "already formatted" in result.output


# --- Full format runs (--check mode) ---


def test_format_full_run_check_needs_formatting(tmp_path):
    """Full format --check run reports files needing formatting, exit 1."""
    bad_file = _copy_fixture(tmp_path, "bad.gd")
    _copy_fixture(tmp_path, "clean.gd")
    original_bad = bad_file.read_text()

    runner = CliRunner()
    mock_config = GdToolsConfig()
    with patch(
        "gd_tools.commands.format.load_config", return_value=mock_config
    ):
        result = runner.invoke(cli, ["format", "--check", str(tmp_path)])

    assert result.exit_code == 1
    assert "bad.gd" in result.output
    assert "1 file(s) need formatting" in result.output
    assert "2 files checked" in result.output
    # Files not modified in check mode
    assert bad_file.read_text() == original_bad


def test_format_full_run_check_all_formatted(tmp_path):
    """Full format --check run when all files are formatted, exit 0."""
    _copy_fixture(tmp_path, "clean.gd")

    runner = CliRunner()
    mock_config = GdToolsConfig()
    with patch(
        "gd_tools.commands.format.load_config", return_value=mock_config
    ):
        result = runner.invoke(cli, ["format", "--check", str(tmp_path)])

    assert result.exit_code == 0
    assert "All 1 file(s) are formatted" in result.output


# --- Full format runs (--diff mode) ---


def test_format_full_run_diff_mode(tmp_path):
    """Full format --diff run shows diffs, does not modify files."""
    bad_file = _copy_fixture(tmp_path, "bad.gd")
    original_bad = bad_file.read_text()

    runner = CliRunner()
    mock_config = GdToolsConfig()
    with patch(
        "gd_tools.commands.format.load_config", return_value=mock_config
    ):
        result = runner.invoke(cli, ["format", "--diff", str(tmp_path)])

    assert result.exit_code == 0
    # Diff output contains the changed content (diff headers use full
    # paths which rich Console may truncate, so assert on diff body)
    assert "BadFunctionName" in result.output
    # File not modified in diff mode
    assert bad_file.read_text() == original_bad


# --- Excludes ---


def test_format_excludes_addons_directory(tmp_path):
    """Files in excluded directories (addons/) are not formatted."""
    bad_file = _copy_fixture(tmp_path, "bad.gd")
    addon_file = _copy_fixture(tmp_path, "addons/plugin.gd")
    original_bad = bad_file.read_text()
    original_addon = addon_file.read_text()

    runner = CliRunner()
    mock_config = GdToolsConfig()
    with patch(
        "gd_tools.commands.format.load_config", return_value=mock_config
    ):
        result = runner.invoke(cli, ["format", str(tmp_path)])

    assert result.exit_code == 0
    # Only bad.gd was checked (addons excluded by default)
    assert "Formatted 1 of 1 file(s)" in result.output
    # bad.gd was reformatted
    assert bad_file.read_text() != original_bad
    # addons/plugin.gd was NOT touched
    assert addon_file.read_text() == original_addon


# --- Syntax error handling ---


def test_format_syntax_error_skipped(tmp_path):
    """Syntax-error files are skipped, other files are still formatted."""
    broken_file = _copy_fixture(tmp_path, "broken.gd")
    bad_file = _copy_fixture(tmp_path, "bad.gd")
    original_broken = broken_file.read_text()
    original_bad = bad_file.read_text()

    runner = CliRunner()
    mock_config = GdToolsConfig()
    with patch(
        "gd_tools.commands.format.load_config", return_value=mock_config
    ):
        result = runner.invoke(cli, ["format", str(tmp_path)])

    # A skipped (syntax-error) file fails the run with exit 1 (FR-6).
    assert result.exit_code == 1
    # 1 file checked (1 skipped), 1 formatted
    assert "Formatted 1 of 1 file(s)" in result.output
    # Syntax error reported with file path
    assert "broken.gd" in result.output
    assert "Warning" in result.output
    # broken.gd not modified (syntax error, skipped)
    assert broken_file.read_text() == original_broken
    # bad.gd was reformatted
    assert bad_file.read_text() != original_bad


# --- No files found ---


def test_format_no_files_found(tmp_path):
    """Format on empty directory prints graceful message, exit 0."""
    runner = CliRunner()
    mock_config = GdToolsConfig()
    with patch(
        "gd_tools.commands.format.load_config", return_value=mock_config
    ):
        result = runner.invoke(cli, ["format", str(tmp_path)])

    assert result.exit_code == 0
    assert "No .gd files found" in result.output


# --- gdformatrc integration ---


def test_gdformatrc_generated_matches_config_excludes(tmp_path):
    """generate_gdformatrc creates a file whose excludes match the config."""
    config = GdToolsConfig()
    generate_gdformatrc(config, project_root=tmp_path)

    rc_file = tmp_path / "gdformatrc"
    assert rc_file.is_file()

    content = rc_file.read_text(encoding="utf-8")
    parsed = yaml.load(content, Loader=yaml.Loader)
    assert parsed["excluded_directories"] == set(DEFAULT_EXCLUDES)
    assert parsed["line_length"] == config.format.max_line_length


def test_format_respects_same_excludes_as_gdformatrc(tmp_path):
    """Format runner respects the same excludes that gdformatrc contains."""
    # Generate gdformatrc in tmp_path
    config = GdToolsConfig()
    generate_gdformatrc(config, project_root=tmp_path)

    # Create an unformatted file in addons/ (excluded)
    addon_file = _copy_fixture(tmp_path, "addons/plugin.gd")
    original_addon = addon_file.read_text()

    # Create an unformatted file at root (not excluded)
    bad_file = _copy_fixture(tmp_path, "bad.gd")
    original_bad = bad_file.read_text()

    runner = CliRunner()
    with patch("gd_tools.commands.format.load_config", return_value=config):
        result = runner.invoke(cli, ["format", str(tmp_path)])

    assert result.exit_code == 0
    # Only bad.gd checked (addons excluded)
    assert "Formatted 1 of 1 file(s)" in result.output
    # addons file untouched
    assert addon_file.read_text() == original_addon
    # root file formatted
    assert bad_file.read_text() != original_bad


# --- Parallel execution and cache via the CLI (FR-3 / FR-4 / AC-3) ---


def test_format_jobs_flag_matches_serial(tmp_path):
    """``--jobs 4`` produces the same report as ``--jobs 1``."""
    _copy_fixture(tmp_path, "clean.gd")
    _copy_fixture(tmp_path, "bad.gd")
    _copy_fixture(tmp_path, "clean.gd", "clean2.gd")
    _copy_fixture(tmp_path, "bad.gd", "bad2.gd")
    _pad_for_process_pool(tmp_path)
    runner = CliRunner()
    mock_config = GdToolsConfig()

    with patch(
        "gd_tools.commands.format.load_config", return_value=mock_config
    ):
        serial = runner.invoke(
            cli,
            ["format", "--check", "--no-cache", "--jobs", "1", str(tmp_path)],
        )
        parallel = runner.invoke(
            cli,
            ["format", "--check", "--no-cache", "--jobs", "4", str(tmp_path)],
        )

    assert serial.exit_code == parallel.exit_code == 1
    assert parallel.output == serial.output


def test_format_short_jobs_flag(tmp_path):
    """The ``-j`` shorthand is accepted by the format command."""
    _copy_fixture(tmp_path, "clean.gd")
    runner = CliRunner()

    with patch(
        "gd_tools.commands.format.load_config", return_value=GdToolsConfig()
    ):
        result = runner.invoke(
            cli, ["format", "--check", "-j", "2", str(tmp_path)]
        )

    assert result.exit_code == 0, result.output
    assert "All 1 file(s) are formatted" in result.output


@pytest.mark.parametrize("value", ["0", "-2"])
def test_format_invalid_jobs_exits_2(tmp_path, value):
    """Non-positive job counts are argument errors (exit 2)."""
    runner = CliRunner()
    result = runner.invoke(cli, ["format", str(tmp_path), "--jobs", value])
    assert result.exit_code == 2


def test_format_no_cache_flag_forces_reformat(tmp_path, monkeypatch):
    """A warm run hits the format cache; ``--no-cache`` reformats again."""
    import gd_tools.format_runner as format_runner

    _copy_fixture(tmp_path, "clean.gd")
    real = format_runner.format_code
    calls = []

    def counted(code, **kwargs):
        calls.append(code)
        return real(code, **kwargs)

    monkeypatch.setattr(format_runner, "format_code", counted)
    runner = CliRunner()
    args = ["format", str(tmp_path)]

    with patch(
        "gd_tools.commands.format.load_config", return_value=GdToolsConfig()
    ):
        first = runner.invoke(cli, args)
        second = runner.invoke(cli, args)
        third = runner.invoke(cli, args + ["--no-cache"])

    assert first.exit_code == second.exit_code == third.exit_code == 0
    assert len(calls) == 2
    assert "already formatted" in first.output
    assert "already formatted" in second.output
    assert "already formatted" in third.output


def test_format_check_repeated_runs_cache_safe(tmp_path):
    """Repeated cached --check runs agree and leave files untouched."""
    bad_file = _copy_fixture(tmp_path, "bad.gd")
    original = bad_file.read_text()
    runner = CliRunner()

    with patch(
        "gd_tools.commands.format.load_config", return_value=GdToolsConfig()
    ):
        first = runner.invoke(cli, ["format", "--check", str(tmp_path)])
        second = runner.invoke(cli, ["format", "--check", str(tmp_path)])

    assert first.exit_code == second.exit_code == 1
    assert first.output == second.output
    assert bad_file.read_text() == original


def test_format_diff_parallel_matches_serial(tmp_path):
    """Parallel ``--diff`` output is byte-identical to serial output."""
    _copy_fixture(tmp_path, "clean.gd")
    bad_file = _copy_fixture(tmp_path, "bad.gd")
    _copy_fixture(tmp_path, "clean.gd", "clean2.gd")
    _copy_fixture(tmp_path, "bad.gd", "bad2.gd")
    _pad_for_process_pool(tmp_path)
    original = bad_file.read_text()
    runner = CliRunner()

    with patch(
        "gd_tools.commands.format.load_config", return_value=GdToolsConfig()
    ):
        serial = runner.invoke(
            cli,
            ["format", "--diff", "--no-cache", "--jobs", "1", str(tmp_path)],
        )
        parallel = runner.invoke(
            cli,
            ["format", "--diff", "--no-cache", "--jobs", "4", str(tmp_path)],
        )
        repeated = runner.invoke(
            cli, ["format", "--diff", "--jobs", "4", str(tmp_path)]
        )

    assert serial.exit_code == parallel.exit_code == repeated.exit_code == 0
    assert parallel.output == serial.output
    assert repeated.output == serial.output
    assert bad_file.read_text() == original


def test_format_cli_uses_sqlite_cache_and_cleans_legacy_json(tmp_path):
    """The CLI writes the SQLite cache and deletes legacy JSON entries."""
    import sqlite3

    _copy_fixture(tmp_path, "clean.gd")
    cache = tmp_path / ".gd-tools" / "cache" / "format"
    cache.mkdir(parents=True)
    legacy = cache / ("a" * 64 + ".json")
    legacy.write_text("{not json", encoding="utf-8")
    runner = CliRunner()

    with patch(
        "gd_tools.commands.format.load_config", return_value=GdToolsConfig()
    ):
        first = runner.invoke(cli, ["format", "--check", str(tmp_path)])
        second = runner.invoke(cli, ["format", "--check", str(tmp_path)])

    assert first.exit_code == second.exit_code == 0
    assert first.output == second.output
    assert not legacy.exists()
    assert not list(cache.glob("*.json"))
    db_path = cache / "cache.sqlite3"
    assert db_path.is_file()
    with sqlite3.connect(str(db_path)) as conn:
        count = conn.execute("SELECT COUNT(*) FROM cache_entries").fetchone()[0]
    assert count == 1
