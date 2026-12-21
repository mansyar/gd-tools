"""Tests for the terminal reporter."""

from pathlib import Path

import pytest

from gd_tools.coverage.plan_generator import read_plan_json
from gd_tools.coverage.reporter import read_coverage_json
from gd_tools.coverage.terminal_reporter import generate_terminal_report

pytestmark = pytest.mark.unit

_FIXTURES_DIR = Path(__file__).parent.parent / "fixtures"
_PLAN_FIXTURE = _FIXTURES_DIR / "coverage_plans" / "test_plan.json"
_FULL_COV = _FIXTURES_DIR / "coverage_data" / "full_coverage.json"
_PARTIAL_COV = _FIXTURES_DIR / "coverage_data" / "partial_coverage.json"
_ZERO_COV = _FIXTURES_DIR / "coverage_data" / "zero_coverage.json"


@pytest.fixture(autouse=True)
def _clean_terminal_env(monkeypatch):
    """Isolate Rich rendering from ``NO_COLOR``/``TERM`` in the env.

    ``generate_terminal_report()`` builds its own
    ``Console(file=..., force_terminal=True, width=120)`` per call.
    Rich consults the environment at construction: ``NO_COLOR``
    strips the ANSI rate colors, and on Windows ``TERM=dumb``
    clamps the table to 80 columns, truncating the column headers
    and full ``res://`` paths. Clearing both variables before each
    test makes the width-120 colored table deterministic.
    """
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("TERM", raising=False)


def test_terminal_report_returns_string():
    """generate_terminal_report returns a non-empty string."""
    plan = read_plan_json(_PLAN_FIXTURE)
    data = read_coverage_json(_FULL_COV)
    result = generate_terminal_report(plan, data)
    assert isinstance(result, str)
    assert len(result) > 0


def test_terminal_report_contains_table_columns():
    """Output contains all required column headers."""
    plan = read_plan_json(_PLAN_FIXTURE)
    data = read_coverage_json(_FULL_COV)
    result = generate_terminal_report(plan, data)
    assert "File" in result
    assert "Lines Found" in result
    assert "Lines Hit" in result
    assert "Line %" in result
    assert "Branches Found" in result
    assert "Branches Hit" in result
    assert "Branch %" in result


def test_terminal_report_contains_overall_summary():
    """Output contains overall summary at the bottom."""
    plan = read_plan_json(_PLAN_FIXTURE)
    data = read_coverage_json(_FULL_COV)
    result = generate_terminal_report(plan, data)
    # Full coverage = 100.0% line rate, 100.0% branch rate
    assert "100.0%" in result


def test_terminal_report_includes_zero_coverage_files():
    """Zero-coverage files appear in the table with 0% metrics."""
    plan = read_plan_json(_PLAN_FIXTURE)
    data = read_coverage_json(_ZERO_COV)
    result = generate_terminal_report(plan, data)
    assert "res://player.gd" in result
    assert "res://enemy.gd" in result
    assert "0.0%" in result


def test_terminal_report_includes_all_files():
    """Output includes all files from the plan."""
    plan = read_plan_json(_PLAN_FIXTURE)
    data = read_coverage_json(_FULL_COV)
    result = generate_terminal_report(plan, data)
    assert "res://player.gd" in result
    assert "res://enemy.gd" in result


def test_terminal_report_color_coding_green():
    """Green color markers present for >=80% coverage (full coverage)."""
    plan = read_plan_json(_PLAN_FIXTURE)
    data = read_coverage_json(_FULL_COV)
    result = generate_terminal_report(plan, data)
    # ANSI green: \x1b[32m
    assert "\x1b[32m" in result


def test_terminal_report_color_coding_yellow():
    """Yellow color markers present for 50-79% coverage (partial)."""
    plan = read_plan_json(_PLAN_FIXTURE)
    data = read_coverage_json(_PARTIAL_COV)
    result = generate_terminal_report(plan, data)
    # ANSI yellow: \x1b[33m
    # File 0 line rate = 60% (yellow), file 1 line rate = 66.7% (yellow)
    assert "\x1b[33m" in result


def test_terminal_report_no_color_has_no_ansi_escapes():
    """color=False yields plain text with zero ANSI escapes (AC-5/NFR-1)."""
    plan = read_plan_json(_PLAN_FIXTURE)
    data = read_coverage_json(_PARTIAL_COV)
    result = generate_terminal_report(plan, data, color=False)
    assert "\x1b[" not in result
    assert "Coverage Report" in result


def test_text_format_file_has_no_ansi_escapes(tmp_path):
    """generate_report(format='text') file content is ANSI-free."""
    from gd_tools.coverage.reporter import generate_report

    plan = read_plan_json(_PLAN_FIXTURE)
    data = read_coverage_json(_PARTIAL_COV)
    result = generate_report(plan, data, tmp_path, format="text")
    content = result.output_path.read_text(encoding="utf-8")
    assert result.output_path.name == "coverage_report.txt"
    assert "\x1b[" not in content


def test_terminal_report_color_coding_red():
    """Red color markers present for <50% coverage (zero coverage)."""
    plan = read_plan_json(_PLAN_FIXTURE)
    data = read_coverage_json(_ZERO_COV)
    result = generate_terminal_report(plan, data)
    # ANSI red: \x1b[31m
    assert "\x1b[31m" in result


def test_terminal_report_computes_each_file_summary_once(monkeypatch):
    """Each file summary is computed once for the table and totals."""
    from gd_tools.coverage import reporter

    plan = read_plan_json(_PLAN_FIXTURE)
    data = read_coverage_json(_PARTIAL_COV)
    calls: list[int] = []
    real_compute = reporter.compute_file_summary

    def counting_compute(file_plan, file_data):
        calls.append(file_plan.file_id)
        return real_compute(file_plan, file_data)

    monkeypatch.setattr(reporter, "compute_file_summary", counting_compute)

    generate_terminal_report(plan, data, color=False)

    assert calls == [file_plan.file_id for file_plan in plan.files]


def test_terminal_precomputed_summaries_match_default():
    """Passing precomputed summaries produces identical terminal text."""
    from gd_tools.coverage import reporter

    plan = read_plan_json(_PLAN_FIXTURE)
    data = read_coverage_json(_PARTIAL_COV)
    default_text = generate_terminal_report(plan, data, color=False)
    file_summaries = reporter.compute_file_summaries(plan, data)
    summary = reporter.compute_summary(
        plan, data, file_summaries=file_summaries
    )
    cached_text = generate_terminal_report(
        plan,
        data,
        color=False,
        file_summaries=file_summaries,
        summary=summary,
    )

    assert cached_text == default_text
