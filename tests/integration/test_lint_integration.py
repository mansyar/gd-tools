"""Integration tests for the lint command.

Tests the full CLI flow: load_config → run_lint → format output → exit code.
Uses fixture .gd files from tests/fixtures/ and the real run_lint function
(only load_config is mocked since no project.godot exists in the test env).
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from click.testing import CliRunner

from gd_tools.cli import cli
from gd_tools.config import GdToolsConfig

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


def test_lint_full_run_text_output(tmp_path):
    """Full lint run with text output on a project with errors."""
    _copy_fixture(tmp_path, "clean.gd")
    _copy_fixture(tmp_path, "bad.gd")

    runner = CliRunner()
    mock_config = GdToolsConfig()
    with patch("gd_tools.commands.lint.load_config", return_value=mock_config):
        result = runner.invoke(cli, ["lint", str(tmp_path)])

    assert result.exit_code == 1
    # Flat line format: file:line:col: rule: message  [SEVERITY]
    assert "function-name" in result.output
    assert "BadFunctionName" in result.output
    assert "[ERROR]" in result.output
    # Summary line
    assert "errors" in result.output
    assert "files checked" in result.output


def test_lint_full_run_json_output(tmp_path):
    """Full lint run with JSON output on a project with errors."""
    _copy_fixture(tmp_path, "clean.gd")
    _copy_fixture(tmp_path, "bad.gd")

    runner = CliRunner()
    mock_config = GdToolsConfig()
    with patch("gd_tools.commands.lint.load_config", return_value=mock_config):
        result = runner.invoke(
            cli, ["lint", str(tmp_path), "--report-format", "json"]
        )

    assert result.exit_code == 1
    data = json.loads(result.output.strip())
    assert data["files_checked"] == 2
    assert len(data["errors"]) >= 1
    assert data["errors"][0]["rule"] == "function-name"
    assert "BadFunctionName" in data["errors"][0]["message"]
    assert data["warnings"] == []


def test_lint_excludes_respected(tmp_path):
    """Files in excluded directories (addons/) are not linted."""
    _copy_fixture(tmp_path, "clean.gd")
    _copy_fixture(tmp_path, "addons/plugin.gd")

    runner = CliRunner()
    mock_config = GdToolsConfig()
    with patch("gd_tools.commands.lint.load_config", return_value=mock_config):
        result = runner.invoke(cli, ["lint", str(tmp_path)])

    # Only clean.gd was checked — no errors, exit 0
    assert result.exit_code == 0
    assert "[OK]" in result.output


def test_lint_fix_flag_noop(tmp_path):
    """--fix flag prints warning and does not modify files."""
    bad_file = _copy_fixture(tmp_path, "bad.gd")
    original_content = bad_file.read_text()

    runner = CliRunner()
    mock_config = GdToolsConfig()
    with patch("gd_tools.commands.lint.load_config", return_value=mock_config):
        result = runner.invoke(cli, ["lint", str(tmp_path), "--fix"])

    # Warning message present
    assert "gdlint is read-only" in result.output
    assert "--fix has no effect" in result.output
    # File content unchanged
    assert bad_file.read_text() == original_content
    # Lint still ran (exit 1 because bad.gd has errors)
    assert result.exit_code == 1


def test_lint_matches_bare_gdlint_on_gdlintrc_disable(tmp_path, monkeypatch):
    """gd-tools lint and bare gdlint agree on a gdlintrc disable list.

    Regression for the adoption report: a ``disable:`` entry in
    gdlintrc was honored by bare gdlint but ignored by
    ``gd-tools lint`` because ``run_lint`` called ``lint_code``
    without a config.
    """
    source = "extends Node\n\nvar later = 1\nconst EARLIER = 1\n"
    (tmp_path / "order.gd").write_text(source, encoding="utf-8")
    (tmp_path / "gdlintrc").write_text(
        "disable:\n  - class-definitions-order\n", encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)

    # Bare gdlint honors the disable list.
    bare = subprocess.run(
        [sys.executable, "-m", "gdtoolkit.linter", "order.gd"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    assert bare.returncode == 0, bare.stdout + bare.stderr
    assert "class-definitions-order" not in bare.stdout

    # gd-tools lint honors it too.
    runner = CliRunner()
    mock_config = GdToolsConfig()
    with patch("gd_tools.commands.lint.load_config", return_value=mock_config):
        result = runner.invoke(cli, ["lint", str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert "class-definitions-order" not in result.output


def test_lint_matches_bare_gdlint_without_disables(tmp_path, monkeypatch):
    """With nothing disabled both tools report the rule violation.

    An explicit empty ``disable:`` list keeps the test hermetic — an
    ambient gdlintrc above the tmp tree must not influence gdlint.
    """
    source = "extends Node\n\nvar later = 1\nconst EARLIER = 1\n"
    (tmp_path / "order.gd").write_text(source, encoding="utf-8")
    (tmp_path / "gdlintrc").write_text("disable: []\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    bare = subprocess.run(
        [sys.executable, "-m", "gdtoolkit.linter", "order.gd"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    assert bare.returncode == 1, bare.stdout + bare.stderr

    runner = CliRunner()
    mock_config = GdToolsConfig()
    with patch("gd_tools.commands.lint.load_config", return_value=mock_config):
        result = runner.invoke(cli, ["lint", str(tmp_path)])

    assert result.exit_code == 1
    assert "class-definitions-order" in result.output


def test_lint_explicit_config_path_flag(tmp_path, monkeypatch):
    """--lint-config points at a config outside the discovered search."""
    source = "extends Node\n\nvar later = 1\nconst EARLIER = 1\n"
    project = tmp_path / "proj"
    project.mkdir()
    (project / "order.gd").write_text(source, encoding="utf-8")
    rc = tmp_path / "elsewhere.yaml"
    rc.write_text("disable:\n  - class-definitions-order\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    runner = CliRunner()
    mock_config = GdToolsConfig()
    with patch("gd_tools.commands.lint.load_config", return_value=mock_config):
        result = runner.invoke(
            cli, ["lint", str(project), "--lint-config", str(rc)]
        )

    assert result.exit_code == 0, result.output
    assert "class-definitions-order" not in result.output


# --- Parallel / cached lint CLI (FR-2 / AC-2) ---


def _count_lint_calls(monkeypatch):
    """Wrap ``lint_code`` with the real implementation and a call counter."""
    import gd_tools.lint_runner as runner

    real = runner.lint_code
    calls = []

    def counted(code, config):
        calls.append(code)
        return real(code, config)

    monkeypatch.setattr(runner, "lint_code", counted)
    return calls


def test_lint_jobs_flag_matches_serial(tmp_path):
    """``--jobs 4`` produces byte-identical JSON to ``--jobs 1``."""
    _copy_fixture(tmp_path, "clean.gd")
    _copy_fixture(tmp_path, "bad.gd")
    _copy_fixture(tmp_path, "clean.gd", "clean2.gd")
    _copy_fixture(tmp_path, "bad.gd", "bad2.gd")
    _pad_for_process_pool(tmp_path)
    runner = CliRunner()
    mock_config = GdToolsConfig()

    with patch("gd_tools.commands.lint.load_config", return_value=mock_config):
        serial = runner.invoke(
            cli,
            [
                "lint",
                str(tmp_path),
                "--report-format",
                "json",
                "--jobs",
                "1",
                "--no-cache",
            ],
        )
        parallel = runner.invoke(
            cli,
            [
                "lint",
                str(tmp_path),
                "--report-format",
                "json",
                "--jobs",
                "4",
                "--no-cache",
            ],
        )

    assert serial.exit_code == 1
    assert parallel.exit_code == 1
    assert json.loads(serial.output)["files_checked"] == 4
    assert json.loads(parallel.output) == json.loads(serial.output)


def test_lint_short_jobs_flag(tmp_path):
    """The ``-j`` shorthand is accepted and linting still works."""
    _copy_fixture(tmp_path, "clean.gd")
    runner = CliRunner()
    mock_config = GdToolsConfig()
    args = [
        "lint",
        str(tmp_path),
        "--report-format",
        "json",
        "-j",
        "2",
        "--no-cache",
    ]

    with patch("gd_tools.commands.lint.load_config", return_value=mock_config):
        result = runner.invoke(cli, args)

    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["files_checked"] == 1


@pytest.mark.parametrize("value", ["0", "-2"])
def test_lint_invalid_jobs_exits_2(tmp_path, value):
    """Non-positive job counts are argument errors (exit 2)."""
    runner = CliRunner()
    result = runner.invoke(cli, ["lint", str(tmp_path), "--jobs", value])
    assert result.exit_code == 2


def test_lint_no_cache_flag_forces_relint(tmp_path, monkeypatch):
    """A warm run hits the cache; ``--no-cache`` re-lints the files."""
    _copy_fixture(tmp_path, "clean.gd")
    calls = _count_lint_calls(monkeypatch)
    runner = CliRunner()
    mock_config = GdToolsConfig()
    args = ["lint", str(tmp_path), "--report-format", "json"]

    with patch("gd_tools.commands.lint.load_config", return_value=mock_config):
        first = runner.invoke(cli, args)
        second = runner.invoke(cli, args)
        third = runner.invoke(cli, args + ["--no-cache"])

    assert len(calls) == 2
    assert json.loads(first.output) == json.loads(second.output)
    assert json.loads(third.output) == json.loads(first.output)


def test_lint_fix_flag_bypasses_cache(tmp_path, monkeypatch):
    """``--fix`` re-lints instead of returning stale cached issues."""
    bad_file = _copy_fixture(tmp_path, "bad.gd")
    original = bad_file.read_text(encoding="utf-8")
    calls = _count_lint_calls(monkeypatch)
    runner = CliRunner()
    mock_config = GdToolsConfig()
    args = ["lint", str(tmp_path), "--report-format", "json"]

    with patch("gd_tools.commands.lint.load_config", return_value=mock_config):
        first = runner.invoke(cli, args)
        fixed = runner.invoke(cli, args + ["--fix"])

    assert len(calls) == 2
    assert "gdlint is read-only" in fixed.output
    assert bad_file.read_text(encoding="utf-8") == original
    # CliRunner mixes stderr into output, so skip the --fix warning line.
    payload = fixed.output[fixed.output.index("{") :]
    assert json.loads(payload) == json.loads(first.output)


def test_lint_cli_uses_sqlite_cache_and_cleans_legacy_json(tmp_path):
    """The CLI writes the SQLite cache and deletes legacy JSON entries."""
    import sqlite3

    _copy_fixture(tmp_path, "clean.gd")
    cache = tmp_path / ".gd-tools" / "cache" / "lint"
    cache.mkdir(parents=True)
    legacy = cache / ("a" * 64 + ".json")
    legacy.write_text("{not json", encoding="utf-8")
    runner = CliRunner()
    mock_config = GdToolsConfig()
    args = ["lint", str(tmp_path), "--report-format", "json"]

    with patch("gd_tools.commands.lint.load_config", return_value=mock_config):
        first = runner.invoke(cli, args)
        second = runner.invoke(cli, args)

    assert first.exit_code == second.exit_code == 0
    assert json.loads(first.output) == json.loads(second.output)
    assert not legacy.exists()
    assert not list(cache.glob("*.json"))
    db_path = cache / "cache.sqlite3"
    assert db_path.is_file()
    with sqlite3.connect(str(db_path)) as conn:
        count = conn.execute("SELECT COUNT(*) FROM cache_entries").fetchone()[0]
    assert count == 1
