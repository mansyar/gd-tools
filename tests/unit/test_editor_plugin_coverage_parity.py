"""Regression tests for the editor plugin's coverage parity logic.

Phase 1 aligns ``coverage_overlay.gd`` and ``dock.gd`` with the schema v10
semantics implemented by ``html_reporter.build_line_views`` and
``reporter.compute_file_summary``. The GDScript helpers are pure dictionary
functions, so this module keeps faithful Python ports of them, asserts the
ports against the real Python reporters, and guards the GDScript source
against silently drifting away from the ported algorithm. The headless Godot
execution of the real scripts is covered by the Phase 3 E2E suite.
"""

from pathlib import Path

import pytest

from gd_tools.coverage.html_reporter import build_line_views
from gd_tools.coverage.plan_generator import (
    CoveragePlan,
    FilePlan,
    LinePlan,
)
from gd_tools.coverage.reporter import (
    CoverageData,
    FileCoverage,
    compute_summary,
)

pytestmark = pytest.mark.unit

SRC = (
    Path(__file__).resolve().parents[2]
    / "src"
    / "gd_tools"
    / "addons"
    / "gd-tools-editor"
)
OVERLAY = SRC / "coverage_overlay.gd"
DOCK = SRC / "dock.gd"


def gd_statuses_for_file(file_plan, hits):
    """Port of ``coverage_overlay.gd::_statuses_for_file`` (schema v10)."""
    points_by_line = {}
    branches_by_line = {}
    for point in file_plan.get("lines", []):
        line_no = int(point.get("line", 0))
        points_by_line.setdefault(line_no, []).append(point)
        if str(point.get("type", "")) == "branch":
            branches_by_line.setdefault(line_no, []).append(point)
    excluded = {int(n) for n in file_plan.get("excluded_lines", [])}

    statuses = {}
    for line_no, points in points_by_line.items():
        if line_no in excluded:
            statuses[line_no] = "excluded"
            continue
        max_hits = max(
            int(hits.get(str(int(p.get("id", 0))), 0)) for p in points
        )
        if max_hits == 0:
            statuses[line_no] = "uncovered"
            continue
        partial = any(
            int(hits.get(str(int(b.get("id", 0))), 0)) == 0
            for b in branches_by_line.get(line_no, [])
        )
        statuses[line_no] = "partial" if partial else "covered"
    for line_no in excluded:
        statuses.setdefault(line_no, "excluded")
    return statuses


def gd_coverage_summary(plan, data):
    """Port of ``dock.gd::_read_coverage_summary`` (schema v10)."""
    hits_by_id = {
        str(int(entry.get("file_id", 0))): entry.get("hits", {})
        for entry in data.get("files", [])
    }
    covered_lines = total_lines = 0
    covered_branches = total_branches = 0
    for file_plan in plan.get("files", []):
        hits = hits_by_id.get(str(int(file_plan.get("file_id", 0))), {})
        excluded = {int(n) for n in file_plan.get("excluded_lines", [])}
        max_hits_by_line = {}
        for point in file_plan.get("lines", []):
            line_no = int(point.get("line", 0))
            if line_no in excluded:
                continue
            key = str(int(point.get("id", 0)))
            hit = int(hits.get(key, 0))
            max_hits_by_line[line_no] = max(
                max_hits_by_line.get(line_no, 0), hit
            )
            if str(point.get("type", "")) == "branch":
                total_branches += 1
                if hit > 0:
                    covered_branches += 1
        for count in max_hits_by_line.values():
            total_lines += 1
            if count > 0:
                covered_lines += 1
    if total_lines == 0:
        return {}
    return {
        "line_rate": covered_lines / total_lines,
        "branch_rate": (
            covered_branches / total_branches if total_branches > 0 else -1.0
        ),
    }


def _point(line, point_id, kind, branch_type=None):
    return {
        "line": line,
        "id": point_id,
        "type": kind,
        "branch_type": branch_type,
    }


# One file exercising every status: multi-point statement/branch lines,
# short-circuit "site" points, a zero-hit line, excluded lines with and
# without a point, and two statements sharing a line.
V10_PLAN = {
    "version": 10,
    "files": [
        {
            "file_id": 0,
            "path": "res://scripts/player.gd",
            "excluded_lines": [8, 9],
            "lines": [
                _point(5, 1, "statement"),
                _point(5, 2, "branch", "if_true"),
                _point(5, 3, "branch", "if_false"),
                _point(6, 4, "site", "and_site"),
                _point(6, 5, "site", "and_right"),
                _point(7, 6, "statement"),
                _point(8, 7, "statement"),
                _point(10, 8, "statement"),
                _point(10, 9, "statement"),
            ],
        }
    ],
}
V10_HITS = {
    "files": [
        {
            "file_id": 0,
            "hits": {
                "1": 3,
                "2": 0,
                "3": 2,
                "4": 1,
                "5": 0,
                "6": 0,
                "7": 0,
                "8": 0,
                "9": 2,
            },
        }
    ]
}


def test_statuses_match_html_reporter_across_point_types():
    """Port renders every v10 status with html_reporter's exact rules."""
    statuses = gd_statuses_for_file(
        V10_PLAN["files"][0], V10_HITS["files"][0]["hits"]
    )
    assert statuses == {
        5: "partial",
        6: "covered",
        7: "uncovered",
        8: "excluded",
        9: "excluded",
        10: "covered",
    }

    file_plan = FilePlan(
        file_id=0,
        path="res://scripts/player.gd",
        source_hash="sha256:x",
        lines=[
            LinePlan(line=5, id=1, type="statement"),
            LinePlan(line=5, id=2, type="branch", branch_type="if_true"),
            LinePlan(line=5, id=3, type="branch", branch_type="if_false"),
            LinePlan(line=6, id=4, type="site", branch_type="and_site"),
            LinePlan(line=6, id=5, type="site", branch_type="and_right"),
            LinePlan(line=7, id=6, type="statement"),
            # Plan generator never records a point on an excluded line;
            # the exclusion guard is defensive for hand-built plans.
            LinePlan(line=10, id=8, type="statement"),
            LinePlan(line=10, id=9, type="statement"),
        ],
        excluded_lines=[8, 9],
    )
    data = CoverageData(
        version=1,
        files=[
            FileCoverage(
                file_id=0,
                hits={
                    "1": 3,
                    "2": 0,
                    "3": 2,
                    "4": 1,
                    "5": 0,
                    "6": 0,
                    "8": 0,
                    "9": 2,
                },
            )
        ],
    )
    views = {
        view["number"]: view["css_class"]
        for view in build_line_views(file_plan, data.files[0])
    }
    assert {
        line: status for line, status in statuses.items() if line in views
    } == views
    assert views[9] == "excluded"


def test_partial_requires_an_uncovered_branch_point():
    """All covered arms render covered; one missed arm renders partial."""
    file_plan = {
        "lines": [
            _point(1, 1, "statement"),
            _point(1, 2, "branch", "if_true"),
            _point(1, 3, "branch", "if_false"),
        ]
    }
    assert gd_statuses_for_file(file_plan, {"1": 3, "2": 1, "3": 1}) == {
        1: "covered"
    }
    assert gd_statuses_for_file(file_plan, {"1": 3, "2": 1, "3": 0}) == {
        1: "partial"
    }


def test_max_hits_rescues_multi_point_line():
    """A hit on any sibling point covers the shared source line."""
    file_plan = {
        "lines": [
            _point(3, 1, "statement"),
            _point(3, 2, "statement"),
        ]
    }
    assert gd_statuses_for_file(file_plan, {"1": 0, "2": 4}) == {3: "covered"}


def test_summary_matches_reporter_on_multi_point_v10_plan():
    """Dedup, exclusions and branch filter match compute_summary."""
    summary = gd_coverage_summary(V10_PLAN, V10_HITS)
    assert summary["line_rate"] == pytest.approx(0.75)
    assert summary["branch_rate"] == pytest.approx(0.5)

    file_plan = FilePlan(
        file_id=0,
        path="res://scripts/player.gd",
        source_hash="sha256:x",
        lines=[
            LinePlan(line=5, id=1, type="statement"),
            LinePlan(line=5, id=2, type="branch", branch_type="if_true"),
            LinePlan(line=5, id=3, type="branch", branch_type="if_false"),
            LinePlan(line=6, id=4, type="site", branch_type="and_site"),
            LinePlan(line=6, id=5, type="site", branch_type="and_right"),
            LinePlan(line=7, id=6, type="statement"),
            LinePlan(line=10, id=8, type="statement"),
            LinePlan(line=10, id=9, type="statement"),
        ],
        excluded_lines=[8, 9],
    )
    plan = CoveragePlan(version=10, generated_by="gd-tools", files=[file_plan])
    data = CoverageData(
        version=1,
        files=[
            FileCoverage(
                file_id=0,
                hits={
                    "1": 3,
                    "2": 0,
                    "3": 2,
                    "4": 1,
                    "5": 0,
                    "6": 0,
                    "8": 0,
                    "9": 2,
                },
            )
        ],
    )
    expected = compute_summary(plan, data)
    assert summary["line_rate"] == pytest.approx(expected.line_rate)
    assert summary["branch_rate"] == pytest.approx(expected.branch_rate)
    assert (expected.covered_lines, expected.total_lines) == (3, 4)
    assert (expected.covered_branches, expected.total_branches) == (1, 2)


def test_summary_without_branches_reports_na():
    """A plan with only statement/site points has no branch rate."""
    summary = gd_coverage_summary(
        {
            "files": [
                {
                    "file_id": 0,
                    "lines": [_point(1, 1, "statement")],
                    "excluded_lines": [],
                }
            ]
        },
        {"files": [{"file_id": 0, "hits": {"1": 1}}]},
    )
    assert summary["branch_rate"] == -1.0


def test_overlay_source_has_v10_aggregation_and_guards():
    """The real overlay still implements the ported algorithm."""
    source = OVERLAY.read_text(encoding="utf-8")
    status_fn = source.split("func _statuses_for_file(")[1].split(
        "\nfunc _color_for"
    )[0]
    assert "excluded_lines" in status_fn
    assert 'str(line_plan.get("type", "")) == "branch"' in status_fn
    assert "max_hits" in status_fn
    assert '"excluded"' in status_fn
    assert 'ends_with("_short")' not in status_fn

    clear_fn = source.split("func clear() -> void:")[1].split("\n\n## Loads")[0]
    assert "get_line_count()" in clear_fn
    assert "line >= 0 and line < line_count" in clear_fn

    # The parenthesized format string fixes the %-vs-+ precedence bug.
    assert '("gd-tools: skipping coverage overlay for %s "' in source
    assert "COLOR_EXCLUDED" in source

    # apply_to_current_script must not reset the painted signature cache.
    apply_fn = source.split("func apply_to_current_script() -> void:")[1].split(
        "\n\nfunc _on_script_changed"
    )[0]
    assert "_painted_signature" not in apply_fn


def test_dock_source_has_v10_summary_without_branch_type_check():
    """The real dock summary still dedupes and filters by type."""
    source = DOCK.read_text(encoding="utf-8")
    summary_fn = source.split("func _read_coverage_summary() -> Dictionary:")[
        1
    ].split("\n\nfunc _render_results")[0]
    assert "excluded" in summary_fn
    assert "max_hits_by_line" in summary_fn
    assert 'str(line_plan.get("type", "")) == "branch"' in summary_fn
    assert "branch_type" not in summary_fn
    assert "_coverage_dir()" in summary_fn


@pytest.mark.parametrize("script", [OVERLAY, DOCK])
def test_both_scripts_read_coverage_output_dir_with_fallback(script):
    """Both scripts read [coverage] output_dir and fall back safely.

    ConfigFile cannot parse TOML, so the value comes from a minimal line
    reader that honours comments and quoting (F4).
    """
    source = script.read_text(encoding="utf-8")
    assert 'const CONFIG_PATH := "res://gd-tools.toml"' in source
    assert "ConfigFile.new()" not in source
    assert "config.get_value(" not in source
    assert "func _toml_scalar(" in source
    coverage_fn = source.split("func _coverage_dir(")[1].split("\n\nfunc ")[0]
    assert "FileAccess.open(CONFIG_PATH" in coverage_fn
    assert 'begins_with("#")' in coverage_fn
    assert '"output_dir"' in coverage_fn
    assert 'begins_with("res://")' in coverage_fn
    assert 'begins_with("user://")' in coverage_fn
    assert "return COVERAGE_DIR" in coverage_fn
