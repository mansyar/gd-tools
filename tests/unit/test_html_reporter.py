"""Unit tests for the HTML reporter module.

Covers HTML report generation: index page with summary table, per-file
source listing pages, CSS coverage classes, zero-coverage file inclusion,
``res://`` path convention, and HTML validity.
"""

from html.parser import HTMLParser
from pathlib import Path

import pytest

from gd_tools.coverage.plan_generator import (
    CoveragePlan,
    FilePlan,
    LinePlan,
    read_plan_json,
)
from gd_tools.coverage.reporter import (
    CoverageData,
    FileCoverage,
    OmittedTarget,
    read_coverage_json,
)

pytestmark = pytest.mark.unit

_FIXTURES_DIR = Path(__file__).parent.parent / "fixtures"
_PLAN_FIXTURE = _FIXTURES_DIR / "coverage_plans" / "test_plan.json"
_FULL_COV = _FIXTURES_DIR / "coverage_data" / "full_coverage.json"
_PARTIAL_COV = _FIXTURES_DIR / "coverage_data" / "partial_coverage.json"
_ZERO_COV = _FIXTURES_DIR / "coverage_data" / "zero_coverage.json"


class _ValidHTMLChecker(HTMLParser):
    """HTML parser that records unclosed or mismatched tags."""

    def __init__(self):
        super().__init__()
        self.stack: list[str] = []
        self.errors: list[str] = []

    def handle_starttag(self, tag, attrs):
        void_tags = {"meta", "link", "br", "hr", "input", "img"}
        if tag not in void_tags:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()
        elif tag in self.stack:
            while self.stack and self.stack[-1] != tag:
                self.errors.append(f"Unclosed tag: {self.stack[-1]}")
                self.stack.pop()
            if self.stack:
                self.stack.pop()
        else:
            self.errors.append(f"Unexpected closing tag: {tag}")


def _assert_valid_html(content: str):
    """Assert that *content* is well-formed HTML."""
    checker = _ValidHTMLChecker()
    checker.feed(content)
    checker.close()
    assert not checker.errors, f"HTML errors: {checker.errors}"
    assert not checker.stack, f"Unclosed tags: {checker.stack}"


def test_html_creates_index_file(tmp_path):
    """generate_html_report creates index.html in the output directory."""
    from gd_tools.coverage.html_reporter import generate_html_report

    plan = read_plan_json(_PLAN_FIXTURE)
    data = read_coverage_json(_FULL_COV)
    result = generate_html_report(plan, data, tmp_path)

    assert result.name == "index.html"
    assert result.exists()


def test_html_creates_file_per_source(tmp_path):
    """generate_html_report creates one HTML page per source file."""
    from gd_tools.coverage.html_reporter import generate_html_report

    plan = read_plan_json(_PLAN_FIXTURE)
    data = read_coverage_json(_FULL_COV)
    generate_html_report(plan, data, tmp_path)

    html_files = list(tmp_path.glob("file_*.html"))
    assert len(html_files) == 2


def test_html_index_has_summary_table(tmp_path):
    """Index page contains a summary table with file, line %, branch % columns."""
    from gd_tools.coverage.html_reporter import generate_html_report

    plan = read_plan_json(_PLAN_FIXTURE)
    data = read_coverage_json(_FULL_COV)
    result = generate_html_report(plan, data, tmp_path)

    content = result.read_text(encoding="utf-8")
    assert "<table" in content
    assert "File" in content
    assert "Line %" in content
    assert "Branch %" in content


def test_html_index_shows_overall_coverage(tmp_path):
    """Index page displays overall line and branch coverage percentages."""
    from gd_tools.coverage.html_reporter import generate_html_report

    plan = read_plan_json(_PLAN_FIXTURE)
    data = read_coverage_json(_FULL_COV)
    result = generate_html_report(plan, data, tmp_path)

    content = result.read_text(encoding="utf-8")
    assert "100.0%" in content


def test_html_file_page_has_line_numbers(tmp_path):
    """Per-file page contains line numbers from the plan."""
    from gd_tools.coverage.html_reporter import generate_html_report

    plan = read_plan_json(_PLAN_FIXTURE)
    data = read_coverage_json(_FULL_COV)
    generate_html_report(plan, data, tmp_path)

    file_page = (tmp_path / "file_0.html").read_text(encoding="utf-8")
    assert "5" in file_page
    assert "7" in file_page
    assert "10" in file_page
    assert "12" in file_page
    assert "15" in file_page


def test_html_file_page_has_css_classes(tmp_path):
    """Per-file page has covered, uncovered, and partial CSS classes."""
    from gd_tools.coverage.html_reporter import generate_html_report

    plan = read_plan_json(_PLAN_FIXTURE)
    data = read_coverage_json(_PARTIAL_COV)
    generate_html_report(plan, data, tmp_path)

    file_page = (tmp_path / "file_0.html").read_text(encoding="utf-8")
    assert "covered" in file_page
    assert "uncovered" in file_page
    assert "partial" in file_page


def test_html_zero_coverage_files_in_index(tmp_path):
    """Zero-coverage files appear in the index with 0% metrics."""
    from gd_tools.coverage.html_reporter import generate_html_report

    plan = read_plan_json(_PLAN_FIXTURE)
    data = read_coverage_json(_ZERO_COV)
    result = generate_html_report(plan, data, tmp_path)

    content = result.read_text(encoding="utf-8")
    assert "0.0%" in content
    assert "res://player.gd" in content
    assert "res://enemy.gd" in content


def test_html_uses_res_protocol_paths(tmp_path):
    """File paths in the report use the res:// convention."""
    from gd_tools.coverage.html_reporter import generate_html_report

    plan = read_plan_json(_PLAN_FIXTURE)
    data = read_coverage_json(_FULL_COV)
    result = generate_html_report(plan, data, tmp_path)

    content = result.read_text(encoding="utf-8")
    assert "res://player.gd" in content
    assert "res://enemy.gd" in content


def test_html_output_is_valid(tmp_path):
    """HTML output is well-formed (no unclosed or mismatched tags)."""
    from gd_tools.coverage.html_reporter import generate_html_report

    plan = read_plan_json(_PLAN_FIXTURE)
    data = read_coverage_json(_FULL_COV)
    generate_html_report(plan, data, tmp_path)

    for html_file in tmp_path.glob("*.html"):
        content = html_file.read_text(encoding="utf-8")
        _assert_valid_html(content)


# --- Enriched view model (HTML report overhaul) ---


def _view_model_plan() -> CoveragePlan:
    """Plan exercising every branch type, exclusions, and a zero-branch file."""
    return CoveragePlan(
        version=7,
        generated_by="gd-tools",
        files=[
            FilePlan(
                file_id=0,
                path="res://branches.gd",
                source_hash="sha256:aaa",
                lines=[
                    LinePlan(line=5, id=0, type="statement"),
                    LinePlan(
                        line=10, id=1, type="branch", branch_type="if_true"
                    ),
                    LinePlan(
                        line=10, id=2, type="branch", branch_type="if_false"
                    ),
                    LinePlan(
                        line=14, id=3, type="branch", branch_type="and_site"
                    ),
                    LinePlan(
                        line=14, id=4, type="branch", branch_type="and_right"
                    ),
                    LinePlan(
                        line=14, id=5, type="branch", branch_type="and_short"
                    ),
                    LinePlan(
                        line=18, id=6, type="branch", branch_type="ternary_true"
                    ),
                    LinePlan(
                        line=18,
                        id=7,
                        type="branch",
                        branch_type="ternary_false",
                    ),
                    LinePlan(
                        line=22, id=8, type="branch", branch_type="assert_true"
                    ),
                    LinePlan(
                        line=22, id=9, type="branch", branch_type="assert_false"
                    ),
                    LinePlan(
                        line=26, id=10, type="branch", branch_type="elif_true"
                    ),
                ],
                excluded_lines=[3, 30],
            ),
            FilePlan(
                file_id=1,
                path="res://plain.gd",
                source_hash="sha256:bbb",
                lines=[LinePlan(line=2, id=0, type="statement")],
            ),
        ],
    )


def _view_model_data(hits: dict[str, int], file_id: int = 0) -> FileCoverage:
    """Coverage data for one file with the given hit counts."""
    return FileCoverage(file_id=file_id, hits=hits)


def _generate_data(hits: dict[str, int]) -> CoverageData:
    """Full coverage data for file 0 with the given hit counts."""
    return CoverageData(version=4, files=[FileCoverage(file_id=0, hits=hits)])


def test_branch_lines_expose_arms_with_labels_and_state():
    """Branch lines carry per-arm entries with terminal-parity labels."""
    from gd_tools.coverage.html_reporter import build_line_views

    plan = _view_model_plan()
    data = _view_model_data({"1": 1, "3": 5, "6": 2, "8": 1})

    lines = {
        entry["number"]: entry
        for entry in build_line_views(plan.files[0], data)
    }

    line10 = lines[10]["branches"]
    assert [(a["label"], a["covered"]) for a in line10] == [
        ("if", True),
        ("else", False),
    ]

    line14 = lines[14]["branches"]
    assert [(a["label"], a["covered"]) for a in line14] == [
        ("and site", True),
        ("and right operand", False),
        ("and short-circuit arm", False),
    ]

    line18 = lines[18]["branches"]
    assert [(a["label"], a["covered"]) for a in line18] == [
        ("ternary true", True),
        ("ternary false", False),
    ]

    line22 = lines[22]["branches"]
    assert [(a["label"], a["covered"]) for a in line22] == [
        ("assert_true", True),
        ("assert_false", False),
    ]

    line26 = lines[26]["branches"]
    assert [(a["label"], a["covered"]) for a in line26] == [("elif", False)]


def test_arm_entries_carry_type_and_hits():
    """Arm entries expose the raw branch type and hit count."""
    from gd_tools.coverage.html_reporter import build_line_views

    plan = _view_model_plan()
    data = _view_model_data({"3": 5, "5": 1})

    lines = {
        entry["number"]: entry
        for entry in build_line_views(plan.files[0], data)
    }

    arms = {a["branch_type"]: a for a in lines[14]["branches"]}
    assert arms["and_site"]["hits"] == 5
    assert arms["and_right"]["hits"] == 0
    assert arms["and_short"]["hits"] == 1


def test_statement_lines_have_no_branches():
    """Statement lines carry an empty branch list."""
    from gd_tools.coverage.html_reporter import build_line_views

    plan = _view_model_plan()
    data = _view_model_data({})

    lines = build_line_views(plan.files[0], data)
    statements = [entry for entry in lines if entry["number"] == 5]
    assert len(statements) == 1
    assert statements[0]["branches"] == []


def test_line_hits_are_max_across_multiple_statement_points():
    """MED-3: line hits aggregate every point on the line, not just the first."""
    from gd_tools.coverage.html_reporter import build_line_views

    plan = CoveragePlan(
        version=10,
        generated_by="gd-tools",
        files=[
            FilePlan(
                file_id=0,
                path="res://multi.gd",
                source_hash="sha256:ccc",
                lines=[
                    LinePlan(line=5, id=0, type="statement"),
                    LinePlan(line=5, id=1, type="statement"),
                    LinePlan(line=5, id=2, type="site"),
                ],
            )
        ],
    )
    data = _view_model_data({"0": 0, "1": 3, "2": 1})

    lines = {
        entry["number"]: entry
        for entry in build_line_views(plan.files[0], data)
    }

    assert lines[5]["hits"] == 3
    assert lines[5]["css_class"] == "covered"


def test_excluded_lines_flagged_with_annotation():
    """Excluded lines carry the excluded flag and annotation context."""
    from gd_tools.coverage.html_reporter import build_line_views

    plan = _view_model_plan()
    data = _view_model_data({})

    lines = {
        entry["number"]: entry
        for entry in build_line_views(plan.files[0], data)
    }

    for number in (3, 30):
        assert lines[number]["excluded"] is True
        assert "no cover" in lines[number]["annotation"]
        assert lines[number]["hits"] is None

    assert lines[5]["excluded"] is False


def test_view_lines_are_sorted_by_number():
    """Line views are sorted by line number, excluded lines included in place."""
    from gd_tools.coverage.html_reporter import build_line_views

    plan = _view_model_plan()
    data = _view_model_data({})

    numbers = [
        entry["number"] for entry in build_line_views(plan.files[0], data)
    ]
    assert numbers == sorted(numbers)
    assert 3 in numbers
    assert 30 in numbers


def test_zero_branch_file_is_flagged():
    """Files without branch points are flagged for the no-branch-points note."""
    from gd_tools.coverage.html_reporter import file_has_branch_points

    plan = _view_model_plan()
    assert file_has_branch_points(plan.files[0]) is True
    assert file_has_branch_points(plan.files[1]) is False


def test_unknown_branch_type_label_falls_back_to_raw():
    """Unknown branch types fall back to the raw type string (terminal parity)."""
    from gd_tools.coverage.html_reporter import build_line_views

    plan = _view_model_plan()
    plan.files[0].lines.append(
        LinePlan(line=40, id=11, type="branch", branch_type="future_kind")
    )
    data = _view_model_data({})

    lines = {
        entry["number"]: entry
        for entry in build_line_views(plan.files[0], data)
    }
    assert lines[40]["branches"][0]["label"] == "future_kind"


def test_branch_line_all_arms_covered_is_covered_not_partial():
    """AC-6: branch line with every arm covered renders covered."""
    from gd_tools.coverage.html_reporter import build_line_views

    plan = _view_model_plan()
    data = _view_model_data({"1": 1, "2": 1, "12": 3})
    plan.files[0].lines.insert(0, LinePlan(line=10, id=12, type="statement"))

    lines = {
        entry["number"]: entry
        for entry in build_line_views(plan.files[0], data)
    }
    assert lines[10]["hits"] == 3
    assert lines[10]["css_class"] == "covered"


def test_branch_line_site_hit_counts_toward_line_max():
    """Line hits are max across points incl. uncovered statement."""
    from gd_tools.coverage.html_reporter import build_line_views

    plan = _view_model_plan()
    plan.files[0].lines.insert(0, LinePlan(line=10, id=12, type="statement"))
    data = _view_model_data({"12": 0, "1": 2, "2": 0})

    lines = {
        entry["number"]: entry
        for entry in build_line_views(plan.files[0], data)
    }
    assert lines[10]["hits"] == 2
    assert lines[10]["css_class"] == "partial"


def test_statement_and_branch_on_same_line_merge():
    """A line hosting both a statement and branch points yields one merged entry."""
    from gd_tools.coverage.html_reporter import build_line_views

    plan = _view_model_plan()
    plan.files[0].lines.insert(0, LinePlan(line=10, id=12, type="statement"))
    data = _view_model_data({"12": 3})

    lines = {
        entry["number"]: entry
        for entry in build_line_views(plan.files[0], data)
    }

    merged = lines[10]
    assert merged["hits"] == 3
    assert merged["css_class"] == "partial"
    assert len(merged["branches"]) == 2
    assert len([e for e in lines.values() if e["number"] == 10]) == 1


def test_excluded_plan_line_is_flagged():
    """A plan-point line listed in excluded_lines renders as excluded."""
    from gd_tools.coverage.html_reporter import build_line_views

    plan = _view_model_plan()
    plan.files[0].excluded_lines.append(5)
    data = _view_model_data({"0": 2})

    lines = {
        entry["number"]: entry
        for entry in build_line_views(plan.files[0], data)
    }

    assert lines[5]["excluded"] is True
    assert lines[5]["hits"] is None
    assert lines[5]["css_class"] == "excluded"
    assert "no cover" in lines[5]["annotation"]


def test_covered_statement_line_css_class():
    """A statement line with hits gets the covered class."""
    from gd_tools.coverage.html_reporter import build_line_views

    plan = _view_model_plan()
    data = _view_model_data({"0": 2})

    lines = {
        entry["number"]: entry
        for entry in build_line_views(plan.files[0], data)
    }

    assert lines[5]["css_class"] == "covered"
    assert lines[5]["hits"] == 2


def test_source_lines_populate_source_text():
    """Source lines fill each entry's source text when provided."""
    from gd_tools.coverage.html_reporter import build_line_views

    plan = _view_model_plan()
    data = _view_model_data({})
    source_lines = [f"line {n}" for n in range(1, 31)]

    lines = {
        entry["number"]: entry
        for entry in build_line_views(plan.files[0], data, source_lines)
    }

    assert lines[5]["source"] == "line 5"
    assert lines[3]["source"] == "line 3"
    assert lines[30]["source"] == "line 30"


# --- Full source context (Phase 1: FR-1, FR-2, NFR-1, AC-1, AC-2) ---


def _full_source_file_plan() -> FilePlan:
    """Small plan for full-source tests: covered, uncovered, partial, excluded."""
    return FilePlan(
        file_id=0,
        path="res://full.gd",
        source_hash="sha256:ddd",
        lines=[
            LinePlan(line=2, id=0, type="statement"),
            LinePlan(line=4, id=1, type="statement"),
            LinePlan(line=6, id=2, type="branch", branch_type="if_true"),
            LinePlan(line=6, id=3, type="branch", branch_type="if_false"),
        ],
        excluded_lines=[7],
    )


_FULL_SOURCE_LINES = [
    "# a comment",
    "var a = 1",
    "",
    "var b = 2",
    "# another note",
    "if a < b:",
    "var c = 3  # gd-tools: no cover",
    "return a",
]


def test_build_line_views_includes_all_source_lines():
    """AC-1: non-empty source_lines yields views for every line 1..N."""
    from gd_tools.coverage.html_reporter import build_line_views

    file_plan = _full_source_file_plan()
    data = _view_model_data({"0": 2, "1": 0, "2": 1, "3": 0})

    views = build_line_views(file_plan, data, _FULL_SOURCE_LINES)
    numbers = [entry["number"] for entry in views]

    assert numbers == list(range(1, len(_FULL_SOURCE_LINES) + 1))
    by_number = {entry["number"]: entry for entry in views}
    for number, text in enumerate(_FULL_SOURCE_LINES, start=1):
        assert by_number[number]["source"] == text


def test_build_line_views_context_lines_are_neutral():
    """AC-1: non-tracked lines are context with hits None and no branches."""
    from gd_tools.coverage.html_reporter import build_line_views

    file_plan = _full_source_file_plan()
    data = _view_model_data({"0": 2, "1": 0, "2": 1, "3": 0})

    by_number = {
        entry["number"]: entry
        for entry in build_line_views(file_plan, data, _FULL_SOURCE_LINES)
    }

    for number in (1, 3, 5, 8):
        entry = by_number[number]
        assert entry["css_class"] == "context"
        assert entry["hits"] is None
        assert entry["branches"] == []
        assert entry["excluded"] is False
        assert entry["annotation"] == ""


def test_build_line_views_preserves_tracked_state_with_full_source():
    """AC-1: covered/uncovered/partial/excluded and hits survive full context."""
    from gd_tools.coverage.html_reporter import build_line_views

    file_plan = _full_source_file_plan()
    data = _view_model_data({"0": 2, "1": 0, "2": 1, "3": 0})

    by_number = {
        entry["number"]: entry
        for entry in build_line_views(file_plan, data, _FULL_SOURCE_LINES)
    }

    assert by_number[2]["css_class"] == "covered"
    assert by_number[2]["hits"] == 2
    assert by_number[2]["excluded"] is False

    assert by_number[4]["css_class"] == "uncovered"
    assert by_number[4]["hits"] == 0

    assert by_number[6]["css_class"] == "partial"
    assert by_number[6]["hits"] == 1
    assert [(a["label"], a["covered"]) for a in by_number[6]["branches"]] == [
        ("if", True),
        ("else", False),
    ]

    assert by_number[7]["css_class"] == "excluded"
    assert by_number[7]["hits"] is None
    assert by_number[7]["excluded"] is True
    assert "no cover" in by_number[7]["annotation"]


def test_build_line_views_preserves_tracked_lines_beyond_source():
    """AC-1: plan/excluded lines past the source snapshot are not dropped."""
    from gd_tools.coverage.html_reporter import build_line_views

    file_plan = _full_source_file_plan()
    data = _view_model_data({"0": 2, "2": 1})

    views = build_line_views(file_plan, data, _FULL_SOURCE_LINES[:3])
    by_number = {entry["number"]: entry for entry in views}

    assert [entry["number"] for entry in views] == [1, 2, 3, 4, 6, 7]
    assert by_number[4]["css_class"] == "uncovered"
    assert by_number[4]["source"] == ""
    assert by_number[6]["css_class"] == "partial"
    assert by_number[7]["css_class"] == "excluded"


@pytest.mark.parametrize("source_lines", [[], None])
def test_build_line_views_fallback_without_source_lines(source_lines):
    """AC-1: empty/None source_lines falls back to plan + excluded only."""
    from gd_tools.coverage.html_reporter import build_line_views

    file_plan = _full_source_file_plan()
    data = _view_model_data({"0": 2, "1": 0, "2": 1, "3": 0})

    views = build_line_views(file_plan, data, source_lines)

    assert [entry["number"] for entry in views] == [2, 4, 6, 7]
    assert all(entry["css_class"] != "context" for entry in views)
    assert all(entry["source"] == "" for entry in views)


def _full_source_plan_and_data() -> tuple[CoveragePlan, CoverageData]:
    """Plan/data/source on disk for generated full-source file pages."""
    file_plan = _full_source_file_plan()
    plan = CoveragePlan(version=7, generated_by="gd-tools", files=[file_plan])
    data = CoverageData(
        version=4,
        files=[FileCoverage(file_id=0, hits={"0": 2, "1": 0, "2": 1, "3": 0})],
    )
    return plan, data


_FULL_SOURCE_FILE_LINES = [
    "# comment <b>bold</b> & <script>alert(1)</script>",
    "var a = 1",
    "",
    "var b = 2",
    "# note",
    "if a < b && a > 0:",
    "var c = 3  # gd-tools: no cover",
    "return a",
]


def _write_full_source(tmp_path) -> None:
    path = tmp_path / "full.gd"
    path.write_text("\n".join(_FULL_SOURCE_FILE_LINES), encoding="utf-8")


def test_file_page_renders_full_source_with_context_lines(
    tmp_path, monkeypatch
):
    """AC-2: generated file page shows non-tracked full source lines."""
    from gd_tools.coverage.html_reporter import generate_html_report

    monkeypatch.chdir(tmp_path)
    _write_full_source(tmp_path)
    plan, data = _full_source_plan_and_data()

    generate_html_report(plan, data, tmp_path)
    file_page = (tmp_path / "file_0.html").read_text(encoding="utf-8")

    assert "comment" in file_page
    assert "# note" in file_page
    assert "var a = 1" in file_page
    assert "return a" in file_page
    assert ".context" in file_page
    assert "context" in file_page
    assert 'id="line-1"' in file_page
    assert 'id="line-8"' in file_page
    _assert_valid_html(file_page)


def test_file_page_has_line_anchors_and_uncovered_jump_links(
    tmp_path, monkeypatch
):
    """AC-2: #L<n> anchors exist and uncovered panel links per line."""
    from gd_tools.coverage.html_reporter import generate_html_report

    monkeypatch.chdir(tmp_path)
    _write_full_source(tmp_path)
    plan, data = _full_source_plan_and_data()

    generate_html_report(plan, data, tmp_path)
    file_page = (tmp_path / "file_0.html").read_text(encoding="utf-8")

    assert 'id="L2"' in file_page
    assert 'href="#L2"' in file_page
    assert 'id="L1"' in file_page
    assert 'href="#L2"' in file_page
    # Uncovered line 4 and partial-branch line 6 are jump-linked.
    assert 'href="#line-4"' in file_page
    assert "#L4" in file_page
    assert 'href="#line-6"' in file_page


def test_file_page_has_self_contained_view_toggles(tmp_path, monkeypatch):
    """AC-2/NFR-1: inline view toggles with no external assets."""
    from gd_tools.coverage.html_reporter import generate_html_report

    monkeypatch.chdir(tmp_path)
    _write_full_source(tmp_path)
    plan, data = _full_source_plan_and_data()

    generate_html_report(plan, data, tmp_path)
    file_page = (tmp_path / "file_0.html").read_text(encoding="utf-8")

    assert "Full source" in file_page
    assert "Tracked only" in file_page
    assert "Uncovered / partial" in file_page
    assert "<script" in file_page
    assert "<button" in file_page
    assert "http://" not in file_page
    assert "https://" not in file_page
    assert 'src="http' not in file_page
    assert 'href="http' not in file_page
    assert 'src="//' not in file_page
    assert 'href="//' not in file_page


def test_html_summary_totals_unchanged_with_or_without_source(
    tmp_path, monkeypatch
):
    """AC-1: full-source rendering never changes coverage totals."""
    import re

    from gd_tools.coverage.html_reporter import generate_html_report

    monkeypatch.chdir(tmp_path)
    plan, data = _full_source_plan_and_data()
    percentages = []
    for subdir, write_source in (("with_src", True), ("without_src", False)):
        out_dir = tmp_path / subdir
        out_dir.mkdir()
        if write_source:
            _write_full_source(tmp_path)
        generate_html_report(plan, data, out_dir)
        page = (out_dir / "file_0.html").read_text(encoding="utf-8")
        percentages.append(re.findall(r"\d+(?:\.\d+)?%", page))
    assert percentages[0]
    assert percentages[0] == percentages[1]


def test_file_page_escapes_source_html(tmp_path, monkeypatch):
    """AC-2/NFR-1: source markup is escaped, never rendered raw."""
    from gd_tools.coverage.html_reporter import generate_html_report

    monkeypatch.chdir(tmp_path)
    _write_full_source(tmp_path)
    plan, data = _full_source_plan_and_data()

    generate_html_report(plan, data, tmp_path)
    file_page = (tmp_path / "file_0.html").read_text(encoding="utf-8")

    assert "&lt;b&gt;" in file_page
    assert "&lt;script&gt;" in file_page
    assert "&amp;" in file_page
    assert "<b>bold</b>" not in file_page
    assert "<script>alert(1)</script>" not in file_page
    assert "Nonex" not in file_page


# --- Dashboard (index.html) ---


def test_dashboard_table_has_missed_columns(tmp_path):
    """Index table shows missed line and branch counts per file."""
    from gd_tools.coverage.html_reporter import generate_html_report

    plan = read_plan_json(_PLAN_FIXTURE)
    data = read_coverage_json(_PARTIAL_COV)
    result = generate_html_report(plan, data, tmp_path)

    content = result.read_text(encoding="utf-8")
    assert "Missed Lines" in content
    assert "Missed Branches" in content


def test_dashboard_rows_link_to_file_pages(tmp_path):
    """Index rows link to their per-file pages."""
    from gd_tools.coverage.html_reporter import generate_html_report

    plan = read_plan_json(_PLAN_FIXTURE)
    data = read_coverage_json(_FULL_COV)
    result = generate_html_report(plan, data, tmp_path)

    content = result.read_text(encoding="utf-8")
    assert 'href="file_0.html"' in content
    assert 'href="file_1.html"' in content


def test_dashboard_is_filterable(tmp_path):
    """Index has a filter input that narrows the file table."""
    from gd_tools.coverage.html_reporter import generate_html_report

    plan = read_plan_json(_PLAN_FIXTURE)
    data = read_coverage_json(_FULL_COV)
    result = generate_html_report(plan, data, tmp_path)

    content = result.read_text(encoding="utf-8")
    assert "<input" in content
    assert "filterTable" in content


def test_dashboard_zero_branch_files_show_note(tmp_path):
    """Files without branch points are labeled with a no-branch-points note."""
    from gd_tools.coverage.html_reporter import generate_html_report

    plan = _view_model_plan()
    data = CoverageData(
        version=4,
        files=[
            FileCoverage(file_id=0, hits={"0": 1}),
            FileCoverage(file_id=1, hits={}),
        ],
    )

    result = generate_html_report(plan, data, tmp_path)

    content = result.read_text(encoding="utf-8")
    assert "no branch points" in content


def test_dashboard_lists_omitted_targets(tmp_path):
    """Omitted targets are listed with their reason and fix."""
    from gd_tools.coverage.html_reporter import generate_html_report

    plan = _view_model_plan()
    data = CoverageData(
        version=4,
        files=[FileCoverage(file_id=0, hits={"0": 1})],
        omitted=[
            OmittedTarget(
                file_id=7,
                path="res://unparsed.gd",
                reason="parse error",
                fix="fix the syntax error",
            )
        ],
    )

    result = generate_html_report(plan, data, tmp_path)

    content = result.read_text(encoding="utf-8")
    assert "res://unparsed.gd" in content
    assert "parse error" in content
    assert "fix the syntax error" in content


# --- Per-file pages ---


def test_file_page_shows_uncovered_branch_panel(tmp_path, monkeypatch):
    """Per-file page lists uncovered branches with arm-type labels."""
    from gd_tools.coverage.html_reporter import generate_html_report

    monkeypatch.chdir(tmp_path)
    plan = _view_model_plan()
    data = _generate_data({"1": 1, "3": 5, "8": 1})
    _read_source(tmp_path, plan.files[0])

    generate_html_report(plan, data, tmp_path)
    file_page = (tmp_path / "file_0.html").read_text(encoding="utf-8")

    assert "Uncovered branches:" in file_page
    assert "(and short-circuit arm)" in file_page
    assert "(ternary true)" in file_page
    assert "(assert_false)" in file_page
    assert "(elif)" in file_page


def test_file_page_has_inline_branch_badges(tmp_path, monkeypatch):
    """Lines hosting branch points carry inline per-arm badges."""
    from gd_tools.coverage.html_reporter import generate_html_report

    monkeypatch.chdir(tmp_path)
    plan = _view_model_plan()
    data = _generate_data({"1": 1})
    _read_source(tmp_path, plan.files[0])

    generate_html_report(plan, data, tmp_path)
    file_page = (tmp_path / "file_0.html").read_text(encoding="utf-8")

    assert "branch-badge" in file_page
    assert "badge-uncovered" in file_page
    assert "badge-covered" in file_page


def test_file_page_exclusion_chip_and_tooltip(tmp_path, monkeypatch):
    """Excluded lines show a chip with a tooltip explaining the annotation."""
    from gd_tools.coverage.html_reporter import generate_html_report

    monkeypatch.chdir(tmp_path)
    plan = _view_model_plan()
    data = _generate_data({})
    _read_source(tmp_path, plan.files[0])

    generate_html_report(plan, data, tmp_path)
    file_page = (tmp_path / "file_0.html").read_text(encoding="utf-8")

    assert "exclusion-chip" in file_page
    assert "no cover" in file_page


def test_file_page_has_anchor_jumps(tmp_path, monkeypatch):
    """Uncovered lines and branches are reachable via anchors from the panel."""
    from gd_tools.coverage.html_reporter import generate_html_report

    monkeypatch.chdir(tmp_path)
    plan = _view_model_plan()
    data = _generate_data({"1": 1})
    _read_source(tmp_path, plan.files[0])

    generate_html_report(plan, data, tmp_path)
    file_page = (tmp_path / "file_0.html").read_text(encoding="utf-8")

    assert 'id="line-14"' in file_page
    assert 'href="#line-14"' in file_page


def test_file_page_links_back_to_index(tmp_path):
    """Per-file pages link back to the index page."""
    from gd_tools.coverage.html_reporter import generate_html_report

    plan = read_plan_json(_PLAN_FIXTURE)
    data = read_coverage_json(_FULL_COV)
    generate_html_report(plan, data, tmp_path)
    file_page = (tmp_path / "file_0.html").read_text(encoding="utf-8")

    assert 'href="index.html"' in file_page


# --- Self-containment ---


def test_html_has_no_external_references(tmp_path):
    """Generated pages reference no external assets (fully offline)."""
    from gd_tools.coverage.html_reporter import generate_html_report

    plan = read_plan_json(_PLAN_FIXTURE)
    data = read_coverage_json(_PARTIAL_COV)
    generate_html_report(plan, data, tmp_path)

    for html_file in tmp_path.glob("*.html"):
        content = html_file.read_text(encoding="utf-8")
        for marker in ('src="http', 'href="http', 'src="//', 'href="//'):
            assert (
                marker not in content
            ), f"{html_file.name} contains external reference {marker!r}"


def test_html_report_computes_each_file_summary_once(tmp_path, monkeypatch):
    """Each file summary is computed once for the report and its totals."""
    from gd_tools.coverage import reporter
    from gd_tools.coverage.html_reporter import generate_html_report

    plan = read_plan_json(_PLAN_FIXTURE)
    data = read_coverage_json(_PARTIAL_COV)
    calls: list[int] = []
    real_compute = reporter.compute_file_summary

    def counting_compute(file_plan, file_data):
        calls.append(file_plan.file_id)
        return real_compute(file_plan, file_data)

    monkeypatch.setattr(reporter, "compute_file_summary", counting_compute)

    generate_html_report(plan, data, tmp_path)

    assert calls == [file_plan.file_id for file_plan in plan.files]


def test_html_precomputed_summaries_match_default(tmp_path):
    """Passing precomputed summaries produces identical HTML output."""
    from gd_tools.coverage import reporter
    from gd_tools.coverage.html_reporter import generate_html_report

    plan = read_plan_json(_PLAN_FIXTURE)
    data = read_coverage_json(_PARTIAL_COV)
    default_dir = tmp_path / "default"
    cached_dir = tmp_path / "cached"
    default_dir.mkdir()
    cached_dir.mkdir()

    default_index = generate_html_report(plan, data, default_dir)
    file_summaries = reporter.compute_file_summaries(plan, data)
    summary = reporter.compute_summary(
        plan, data, file_summaries=file_summaries
    )
    cached_index = generate_html_report(
        plan,
        data,
        cached_dir,
        file_summaries=file_summaries,
        summary=summary,
    )

    assert default_index.read_text(encoding="utf-8") == cached_index.read_text(
        encoding="utf-8"
    )
    for default_file in sorted(default_dir.glob("file_*.html")):
        cached_file = cached_dir / default_file.name
        assert default_file.read_text(
            encoding="utf-8"
        ) == cached_file.read_text(encoding="utf-8")


def _read_source(output_dir: Path, file_plan) -> None:
    """Create a stub source file so the reporter can render source text."""
    res_path = file_plan.path.removeprefix("res://")
    path = Path(res_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(f"line {n}" for n in range(1, 40)), encoding="utf-8"
    )
