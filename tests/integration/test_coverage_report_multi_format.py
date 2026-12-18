"""Integration tests for multi-format ``coverage report`` output.

These tests drive the real CLI -> orchestrator -> reporter path against
on-disk ``plan.json`` / ``coverage.json`` data (no Godot launch needed):
one invocation must write every requested artifact into the output
directory.
"""

from pathlib import Path

import pytest
from click.testing import CliRunner

from gd_tools.cli import cli
from gd_tools.coverage.plan_generator import (
    PLAN_VERSION,
    CoveragePlan,
    FilePlan,
    LinePlan,
    write_plan_json,
)
from gd_tools.coverage.reporter import (
    CoverageData,
    FileCoverage,
    write_coverage_json,
)

pytestmark = pytest.mark.integration

SOURCE = "extends RefCounted\n\nfunc value() -> int:\n\treturn 1\n"


def _write_project(tmp_path: Path) -> Path:
    """Create a minimal project with plan/coverage data; return out dir."""
    (tmp_path / "project.godot").write_text("", encoding="utf-8")
    (tmp_path / "script.gd").write_text(SOURCE, encoding="utf-8")
    out_dir = tmp_path / ".gd-tools" / "coverage"
    out_dir.mkdir(parents=True)
    plan = CoveragePlan(
        version=PLAN_VERSION,
        generated_by="gd-tools",
        files=[
            FilePlan(
                file_id=0,
                path="res://script.gd",
                source_hash="sha256:abc123",
                lines=[LinePlan(line=4, id=0, type="statement")],
            )
        ],
    )
    write_plan_json(plan, str(out_dir / "plan.json"))
    data = CoverageData(
        version=1,
        generated_at="2025-01-01T00:00:00",
        files=[FileCoverage(file_id=0, hits={"0": 2})],
    )
    write_coverage_json(data, out_dir / "coverage.json")
    return out_dir


def test_coverage_report_comma_separated_writes_both_artifacts(
    tmp_path, monkeypatch
):
    """--report-format html,lcov writes the HTML and LCOV artifacts."""
    out_dir = _write_project(tmp_path)
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(
        cli,
        [
            "coverage",
            "report",
            "--report-format",
            "html,lcov",
            "--output-dir",
            str(out_dir),
        ],
    )
    assert result.exit_code == 0, result.output
    assert (out_dir / "index.html").is_file()
    assert (out_dir / "coverage.info").is_file()
    assert result.output.count("Report written to:") == 2


def test_coverage_report_repeatable_writes_both_artifacts(
    tmp_path, monkeypatch
):
    """Repeated --report-format flags write both artifacts in one run."""
    out_dir = _write_project(tmp_path)
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(
        cli,
        [
            "coverage",
            "report",
            "--report-format",
            "html",
            "--report-format",
            "cobertura",
            "--output-dir",
            str(out_dir),
        ],
    )
    assert result.exit_code == 0, result.output
    assert (out_dir / "index.html").is_file()
    assert (out_dir / "cobertura.xml").is_file()
    assert result.output.count("Report written to:") == 2


def test_coverage_report_invalid_second_token_writes_nothing(
    tmp_path, monkeypatch
):
    """--report-format html,bogus exits 2 and writes no artifacts."""
    out_dir = _write_project(tmp_path)
    before = set(p.name for p in out_dir.iterdir())
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(
        cli,
        [
            "coverage",
            "report",
            "--report-format",
            "html,bogus",
            "--output-dir",
            str(out_dir),
        ],
    )
    assert result.exit_code == 2, result.output
    assert set(p.name for p in out_dir.iterdir()) == before
    assert not (out_dir / "index.html").exists()


def test_coverage_report_whitespace_token_writes_nothing(tmp_path, monkeypatch):
    """--report-format '   ' exits 2 and writes no artifacts."""
    out_dir = _write_project(tmp_path)
    before = set(p.name for p in out_dir.iterdir())
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(
        cli,
        [
            "coverage",
            "report",
            "--report-format",
            "   ",
            "--output-dir",
            str(out_dir),
        ],
    )
    assert result.exit_code == 2, result.output
    assert set(p.name for p in out_dir.iterdir()) == before
