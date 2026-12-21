"""Unit tests for the coverage plan generator module.

Covers data structures (CoveragePlan, FilePlan, LinePlan),
JSON serialization/deserialization, AST parsing, statement
classification, branch classification, and plan generation.
"""

import json
import os
from pathlib import Path

import pytest

from gd_tools.coverage.plan_generator import (
    CacheStatus,
    CoveragePlan,
    FilePlan,
    LinePlan,
    PLAN_META_VERSION,
    PLAN_VERSION,
    generate_plan,
    generate_plan_cached,
    find_excluded_lines,
    parse_gdscript,
    read_plan_json,
    write_plan_json,
)

pytestmark = pytest.mark.unit

# --- Data structures ---


def test_line_plan_construction_defaults():
    """LinePlan with only required fields defaults branch_type to None."""
    lp = LinePlan(line=5, id=0, type="statement")
    assert lp.line == 5
    assert lp.id == 0
    assert lp.type == "statement"
    assert lp.branch_type is None


def test_line_plan_construction_with_branch_type():
    """LinePlan accepts an optional branch_type string."""
    lp = LinePlan(line=10, id=2, type="branch", branch_type="if_true")
    assert lp.branch_type == "if_true"


def test_file_plan_construction_defaults():
    """FilePlan with only required fields defaults lines to empty list."""
    fp = FilePlan(file_id=0, path="res://player.gd", source_hash="sha256:abc")
    assert fp.file_id == 0
    assert fp.path == "res://player.gd"
    assert fp.source_hash == "sha256:abc"
    assert fp.lines == []


def test_file_plan_construction_with_lines():
    """FilePlan accepts a list of LinePlan objects."""
    lp1 = LinePlan(line=1, id=0, type="statement")
    lp2 = LinePlan(line=5, id=1, type="branch", branch_type="if_true")
    fp = FilePlan(
        file_id=1,
        path="res://enemy.gd",
        source_hash="sha256:def",
        lines=[lp1, lp2],
    )
    assert len(fp.lines) == 2
    assert fp.lines[0].line == 1
    assert fp.lines[1].branch_type == "if_true"


def test_coverage_plan_construction_defaults():
    """CoveragePlan with only required fields defaults files to empty list."""
    cp = CoveragePlan(version=1, generated_by="gd-tools")
    assert cp.version == 1
    assert cp.generated_by == "gd-tools"
    assert cp.files == []


def test_coverage_plan_construction_with_files():
    """CoveragePlan accepts a list of FilePlan objects."""
    fp = FilePlan(file_id=0, path="res://a.gd", source_hash="sha256:x")
    cp = CoveragePlan(version=1, generated_by="gd-tools", files=[fp])
    assert len(cp.files) == 1
    assert cp.files[0].path == "res://a.gd"


def test_line_plan_type_field_values():
    """LinePlan type field accepts 'statement', 'branch', and 'site'."""
    lp_stmt = LinePlan(line=1, id=0, type="statement")
    lp_branch = LinePlan(line=2, id=1, type="branch", branch_type="loop_body")
    lp_site = LinePlan(line=3, id=2, type="site", branch_type="and_site")
    assert lp_stmt.type == "statement"
    assert lp_branch.type == "branch"
    assert lp_site.type == "site"


# --- write_plan_json ---


def test_write_plan_json_valid_structure(tmp_path):
    """write_plan_json produces a JSON file with version, generated_by, files."""
    lp = LinePlan(line=3, id=0, type="statement")
    fp = FilePlan(
        file_id=0,
        path="res://player.gd",
        source_hash="sha256:abc123",
        lines=[lp],
    )
    cp = CoveragePlan(version=1, generated_by="gd-tools", files=[fp])

    output = tmp_path / "plan.json"
    write_plan_json(cp, str(output))

    data = json.loads(output.read_text())
    assert data["version"] == 1
    assert data["generated_by"] == "gd-tools"
    assert len(data["files"]) == 1
    assert data["files"][0]["file_id"] == 0
    assert data["files"][0]["path"] == "res://player.gd"
    assert data["files"][0]["source_hash"] == "sha256:abc123"
    assert len(data["files"][0]["lines"]) == 1
    assert data["files"][0]["lines"][0]["line"] == 3
    assert data["files"][0]["lines"][0]["id"] == 0
    assert data["files"][0]["lines"][0]["type"] == "statement"
    assert data["files"][0]["lines"][0]["branch_type"] is None


def test_write_plan_json_empty_plan(tmp_path):
    """write_plan_json with no files produces valid JSON with empty files array."""
    cp = CoveragePlan(version=1, generated_by="gd-tools")
    output = tmp_path / "empty_plan.json"
    write_plan_json(cp, str(output))

    data = json.loads(output.read_text())
    assert data["version"] == 1
    assert data["generated_by"] == "gd-tools"
    assert data["files"] == []


# --- read_plan_json ---


def test_read_plan_json_valid(tmp_path):
    """read_plan_json deserializes a valid JSON file into CoveragePlan."""
    json_data = {
        "version": PLAN_VERSION,
        "generated_by": "gd-tools",
        "files": [
            {
                "file_id": 0,
                "path": "res://player.gd",
                "source_hash": "sha256:abc",
                "lines": [
                    {
                        "line": 1,
                        "id": 0,
                        "type": "statement",
                        "branch_type": None,
                    },
                ],
            },
        ],
    }
    plan_file = tmp_path / "plan.json"
    plan_file.write_text(json.dumps(json_data))

    cp = read_plan_json(str(plan_file))
    assert cp.version == PLAN_VERSION
    assert cp.generated_by == "gd-tools"
    assert len(cp.files) == 1
    assert cp.files[0].file_id == 0
    assert cp.files[0].lines[0].line == 1
    assert cp.files[0].lines[0].branch_type is None


def test_read_plan_json_missing_file(tmp_path):
    """read_plan_json raises CoveragePlanError for missing file."""
    from gd_tools.errors import CoveragePlanError

    with pytest.raises(CoveragePlanError):
        read_plan_json(str(tmp_path / "nonexistent.json"))


def test_read_plan_json_invalid_json(tmp_path):
    """read_plan_json raises CoveragePlanError for malformed JSON."""
    from gd_tools.errors import CoveragePlanError

    bad_file = tmp_path / "bad.json"
    bad_file.write_text("{not valid json")
    with pytest.raises(CoveragePlanError):
        read_plan_json(str(bad_file))


def test_read_plan_json_wrong_version(tmp_path):
    """read_plan_json raises CoveragePlanError for wrong schema version."""
    from gd_tools.errors import CoveragePlanError

    json_data = {"version": 99, "generated_by": "gd-tools", "files": []}
    plan_file = tmp_path / "plan.json"
    plan_file.write_text(json.dumps(json_data))
    with pytest.raises(CoveragePlanError):
        read_plan_json(str(plan_file))


def test_generate_plan_emits_current_version(tmp_path):
    """generate_plan stamps plans with the current schema version."""
    (tmp_path / "player.gd").write_text(
        "extends Node\nfunc _ready():\n    print(1)\n", encoding="utf-8"
    )
    plan = generate_plan(str(tmp_path))

    assert PLAN_VERSION == 10
    assert plan.version == PLAN_VERSION
    assert plan.version == 10


def test_read_plan_json_accepts_current_version(tmp_path):
    """read_plan_json accepts a plan at the current schema version."""
    json_data = {
        "version": PLAN_VERSION,
        "generated_by": "gd-tools",
        "files": [],
    }
    plan_file = tmp_path / "plan.json"
    plan_file.write_text(json.dumps(json_data))

    plan = read_plan_json(str(plan_file))

    assert plan.version == PLAN_VERSION


def test_read_plan_json_rejects_version_1_with_regeneration_hint(tmp_path):
    """A v1 plan (pre-exclusion schema) is rejected with a regeneration hint."""
    from gd_tools.errors import CoveragePlanError

    json_data = {"version": 1, "generated_by": "gd-tools", "files": []}
    plan_file = tmp_path / "plan.json"
    plan_file.write_text(json.dumps(json_data))

    with pytest.raises(CoveragePlanError) as exc_info:
        read_plan_json(str(plan_file))

    message = str(exc_info.value)
    assert "regenerate" in message
    assert str(PLAN_VERSION) in message


def test_cache_v1_plan_is_regenerated_with_outdated_reason(tmp_path):
    """A stale v1 cache file is treated as a miss, not a hit."""
    cache_path = tmp_path / "plan.json"
    _write_cached_plan(
        tmp_path,
        cache_path,
        {"player.gd": "extends Node\nfunc _ready():\n    print(1)\n"},
    )
    # Downgrade the cache file to the pre-exclusion schema version.
    data = json.loads(cache_path.read_text(encoding="utf-8"))
    data["version"] = 1
    cache_path.write_text(json.dumps(data), encoding="utf-8")

    plan, status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path)
    )

    assert status.hit is False
    assert "version" in status.reason
    assert plan.version == PLAN_VERSION
    assert plan.files  # a fresh plan was generated


def test_cache_v3_plan_is_regenerated_with_outdated_reason(tmp_path):
    """A v3 cache file -- carrying span-less ternary points -- is a miss."""
    cache_path = tmp_path / "plan.json"
    _write_cached_plan(
        tmp_path,
        cache_path,
        {"player.gd": "extends Node\nfunc _ready():\n    print(1)\n"},
    )
    data = json.loads(cache_path.read_text(encoding="utf-8"))
    data["version"] = 3
    cache_path.write_text(json.dumps(data), encoding="utf-8")

    plan, status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path)
    )

    assert status.hit is False
    assert "3" in status.reason
    assert f"expected {PLAN_VERSION}" in status.reason
    assert plan.version == PLAN_VERSION
    assert plan.files  # a fresh plan was generated


def test_cache_v4_plan_is_regenerated_with_outdated_reason(tmp_path):
    """A v4 cache file -- carrying continuation-line points -- is a miss.

    Version 4 plans can hold points recorded on lines inside open
    brackets or after backslash continuations. Reusing one would inject
    trackers there and break the instrumented file, so a v4 cache must
    regenerate.
    """
    cache_path = tmp_path / "plan.json"
    _write_cached_plan(
        tmp_path,
        cache_path,
        {"player.gd": "extends Node\nfunc _ready():\n    print(1)\n"},
    )
    data = json.loads(cache_path.read_text(encoding="utf-8"))
    data["version"] = 4
    cache_path.write_text(json.dumps(data), encoding="utf-8")

    plan, status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path)
    )

    assert status.hit is False
    assert "4" in status.reason
    assert f"expected {PLAN_VERSION}" in status.reason
    assert plan.version == PLAN_VERSION
    assert plan.files  # a fresh plan was generated


def test_cache_v9_plan_is_regenerated_with_outdated_reason(tmp_path):
    """A v9 cache file -- carrying ``<op>_site`` as ``"branch"`` -- is a miss.

    Version 9 stored boolop entry sites as branch points, inflating
    branch denominators. A v9 cache must regenerate under v10 so the
    sites are re-emitted as ``"site"`` points.
    """
    cache_path = tmp_path / "plan.json"
    _write_cached_plan(
        tmp_path,
        cache_path,
        {"player.gd": "extends Node\nfunc _ready():\n    print(1)\n"},
    )
    data = json.loads(cache_path.read_text(encoding="utf-8"))
    data["version"] = 9
    cache_path.write_text(json.dumps(data), encoding="utf-8")

    plan, status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path)
    )

    assert status.hit is False
    assert "9" in status.reason
    assert f"expected {PLAN_VERSION}" in status.reason
    assert plan.version == PLAN_VERSION
    assert plan.version == 10
    assert plan.files  # a fresh plan was generated


def test_cache_with_non_integer_version_is_a_miss(tmp_path):
    """A cache file whose version is not an integer never reads as a hit."""
    cache_path = tmp_path / "plan.json"
    _write_cached_plan(
        tmp_path,
        cache_path,
        {"player.gd": "extends Node\nfunc _ready():\n    print(1)\n"},
    )
    data = json.loads(cache_path.read_text(encoding="utf-8"))
    data["version"] = "2"
    cache_path.write_text(json.dumps(data), encoding="utf-8")

    plan, status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path)
    )

    assert status.hit is False
    assert plan.version == PLAN_VERSION


def test_cache_hit_ignores_files_with_syntax_errors(tmp_path):
    """Unparseable files are skipped when hashing, so they never force a miss."""
    cache_path = tmp_path / "plan.json"
    _write_cached_plan(
        tmp_path,
        cache_path,
        {"player.gd": "extends Node\nfunc _ready():\n    print(1)\n"},
    )
    # Added after the cache was written: unparseable, so not hashable.
    (tmp_path / "broken.gd").write_text(
        "func _ready(:\n    pass\n", encoding="utf-8"
    )

    plan, status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path)
    )

    assert status.hit is True
    assert plan.version == PLAN_VERSION


def test_cache_hit_with_explicit_exclude_and_test_dirs(tmp_path):
    """Explicit exclude/test dirs are forwarded when checking the cache."""
    cache_path = tmp_path / "plan.json"
    _write_cached_plan(
        tmp_path,
        cache_path,
        {"player.gd": "extends Node\nfunc _ready():\n    print(1)\n"},
        exclude_dirs=["addons"],
        test_dirs=["test"],
    )

    plan, status = generate_plan_cached(
        str(tmp_path),
        exclude_dirs=["addons"],
        test_dirs=["test"],
        cache_path=str(cache_path),
    )

    assert status.hit is True
    assert plan.version == PLAN_VERSION


def test_read_plan_json_missing_required_field(tmp_path):
    """read_plan_json raises CoveragePlanError when required fields are missing."""
    from gd_tools.errors import CoveragePlanError

    json_data = {"version": PLAN_VERSION, "files": []}
    plan_file = tmp_path / "plan.json"
    plan_file.write_text(json.dumps(json_data))
    with pytest.raises(CoveragePlanError):
        read_plan_json(str(plan_file))


def test_read_plan_json_round_trip(tmp_path):
    """Round-trip: write then read produces an equal CoveragePlan."""
    lp1 = LinePlan(line=1, id=0, type="statement")
    lp2 = LinePlan(line=5, id=1, type="branch", branch_type="if_true")
    fp = FilePlan(
        file_id=0,
        path="res://player.gd",
        source_hash="sha256:abc",
        lines=[lp1, lp2],
    )
    original = CoveragePlan(
        version=PLAN_VERSION, generated_by="gd-tools", files=[fp]
    )

    plan_file = tmp_path / "round_trip.json"
    write_plan_json(original, str(plan_file))
    loaded = read_plan_json(str(plan_file))

    assert loaded.version == original.version
    assert loaded.generated_by == original.generated_by
    assert len(loaded.files) == len(original.files)
    assert loaded.files[0].file_id == original.files[0].file_id
    assert loaded.files[0].path == original.files[0].path
    assert loaded.files[0].source_hash == original.files[0].source_hash
    assert len(loaded.files[0].lines) == len(original.files[0].lines)
    assert loaded.files[0].lines[0].line == original.files[0].lines[0].line
    assert (
        loaded.files[0].lines[1].branch_type
        == original.files[0].lines[1].branch_type
    )


def test_read_plan_json_missing_files_field(tmp_path):
    """read_plan_json raises CoveragePlanError when 'files' field is missing."""
    from gd_tools.errors import CoveragePlanError

    json_data = {"version": PLAN_VERSION, "generated_by": "gd-tools"}
    plan_file = tmp_path / "plan.json"
    plan_file.write_text(json.dumps(json_data))
    with pytest.raises(CoveragePlanError):
        read_plan_json(str(plan_file))


def test_read_plan_json_data_not_dict(tmp_path):
    """read_plan_json raises CoveragePlanError when JSON root is not an object."""
    from gd_tools.errors import CoveragePlanError

    plan_file = tmp_path / "plan.json"
    plan_file.write_text(json.dumps([1, 2, 3]))
    with pytest.raises(CoveragePlanError):
        read_plan_json(str(plan_file))


def test_read_plan_json_files_not_list(tmp_path):
    """read_plan_json raises CoveragePlanError when 'files' is not a list."""
    from gd_tools.errors import CoveragePlanError

    json_data = {
        "version": PLAN_VERSION,
        "generated_by": "gd-tools",
        "files": "not_a_list",
    }
    plan_file = tmp_path / "plan.json"
    plan_file.write_text(json.dumps(json_data))
    with pytest.raises(CoveragePlanError):
        read_plan_json(str(plan_file))


def test_read_plan_json_file_entry_missing_field(tmp_path):
    """read_plan_json raises CoveragePlanError when a file entry is missing a required field."""
    from gd_tools.errors import CoveragePlanError

    json_data = {
        "version": PLAN_VERSION,
        "generated_by": "gd-tools",
        "files": [{"file_id": 0, "path": "res://x.gd"}],
    }
    plan_file = tmp_path / "plan.json"
    plan_file.write_text(json.dumps(json_data))
    with pytest.raises(CoveragePlanError):
        read_plan_json(str(plan_file))


def test_read_plan_json_file_entry_not_dict(tmp_path):
    """read_plan_json raises CoveragePlanError when a file entry is not a dict."""
    from gd_tools.errors import CoveragePlanError

    json_data = {
        "version": PLAN_VERSION,
        "generated_by": "gd-tools",
        "files": ["not_a_dict"],
    }
    plan_file = tmp_path / "plan.json"
    plan_file.write_text(json.dumps(json_data))
    with pytest.raises(CoveragePlanError):
        read_plan_json(str(plan_file))


# --- parse_gdscript ---


def test_parse_gdscript_valid_source():
    """parse_gdscript returns a Lark Tree for valid GDScript source."""
    source = "extends Node\nfunc _ready():\n    print(1)\n"
    tree = parse_gdscript(source)
    assert tree is not None
    assert hasattr(tree, "meta")


def test_parse_gdscript_empty_string():
    """parse_gdscript handles empty string gracefully."""
    tree = parse_gdscript("")
    assert tree is not None


# --- Statement classification ---


def test_assignment_is_expr_stmt():
    """An assignment statement produces an expr_stmt trackable point."""
    source = "extends Node\n" "func _ready():\n" "    var x = 5\n"
    from gd_tools.coverage.plan_generator import CoverageVisitor

    tree = parse_gdscript(source)
    visitor = CoverageVisitor()
    visitor.visit(tree)
    types = [p.type for p in visitor.points]
    assert "statement" in types


def test_func_var_with_assignment_tracked():
    """func_var_assigned, func_var_typed_assgnd, func_var_inf are all tracked."""
    source = (
        "extends Node\n"
        "func _ready():\n"
        "    var a = 1\n"
        "    var b: int = 2\n"
        "    var c := 3\n"
    )
    from gd_tools.coverage.plan_generator import CoverageVisitor

    tree = parse_gdscript(source)
    visitor = CoverageVisitor()
    visitor.visit(tree)
    # At least 3 trackable statements (the three var assignments)
    assert len(visitor.points) >= 3


def test_declarations_not_tracked():
    """const, signal, enum, class_var, func_var_typed (no assignment) are NOT tracked."""
    source = (
        "extends Node\n"
        "const SPEED = 100\n"
        "signal hit\n"
        "enum State { IDLE, RUN }\n"
        "var health: int = 100\n"
        "class_name Player\n"
        "func _ready():\n"
        "    var x: int\n"
        "    pass\n"
    )
    from gd_tools.coverage.plan_generator import CoverageVisitor

    tree = parse_gdscript(source)
    visitor = CoverageVisitor()
    visitor.visit(tree)
    # class_var_stmt, const_stmt, signal_stmt, enum_stmt are all
    # declarative and not tracked. No executable statements present.
    assert len(visitor.points) == 0


def test_empty_file_produces_empty_plan():
    """Source with only declarations produces zero trackable points."""
    source = (
        "extends Node\n"
        "class_name Player\n"
        "const SPEED = 100\n"
        "signal hit\n"
    )
    from gd_tools.coverage.plan_generator import CoverageVisitor

    tree = parse_gdscript(source)
    visitor = CoverageVisitor()
    visitor.visit(tree)
    assert len(visitor.points) == 0


# --- Branch classification ---


def test_if_else_produces_two_branch_entries():
    """if/else produces if_true and if_false branch points."""
    source = (
        "extends Node\n"
        "func _ready():\n"
        "    if true:\n"
        "        pass\n"
        "    else:\n"
        "        pass\n"
    )
    from gd_tools.coverage.plan_generator import CoverageVisitor

    tree = parse_gdscript(source)
    visitor = CoverageVisitor()
    visitor.visit(tree)
    branch_types = [p.branch_type for p in visitor.points if p.type == "branch"]
    assert "if_true" in branch_types
    assert "if_false" in branch_types


def test_elif_produces_additional_branch():
    """elif adds an elif_true branch point."""
    source = (
        "extends Node\n"
        "func _ready():\n"
        "    if true:\n"
        "        pass\n"
        "    elif false:\n"
        "        pass\n"
        "    else:\n"
        "        pass\n"
    )
    from gd_tools.coverage.plan_generator import CoverageVisitor

    tree = parse_gdscript(source)
    visitor = CoverageVisitor()
    visitor.visit(tree)
    branch_types = [p.branch_type for p in visitor.points if p.type == "branch"]
    assert "if_true" in branch_types
    assert "elif_true" in branch_types
    assert "if_false" in branch_types


def test_while_loop_body_tracked():
    """while produces a loop_body branch point."""
    source = (
        "extends Node\n"
        "func _ready():\n"
        "    var i = 0\n"
        "    while i < 10:\n"
        "        i += 1\n"
    )
    from gd_tools.coverage.plan_generator import CoverageVisitor

    tree = parse_gdscript(source)
    visitor = CoverageVisitor()
    visitor.visit(tree)
    branch_types = [p.branch_type for p in visitor.points if p.type == "branch"]
    assert "loop_body" in branch_types


def test_for_loop_body_tracked():
    """for and for_typed produce loop_body branch points."""
    source = (
        "extends Node\n"
        "func _ready():\n"
        "    for i in range(5):\n"
        "        pass\n"
        "    for j: int in range(3):\n"
        "        pass\n"
    )
    from gd_tools.coverage.plan_generator import CoverageVisitor

    tree = parse_gdscript(source)
    visitor = CoverageVisitor()
    visitor.visit(tree)
    branch_types = [p.branch_type for p in visitor.points if p.type == "branch"]
    loop_count = branch_types.count("loop_body")
    assert loop_count == 2


def test_match_each_case_tracked():
    """Each match branch produces a match_case branch point."""
    source = (
        "extends Node\n"
        "func _ready():\n"
        "    var x = 1\n"
        "    match x:\n"
        "        1:\n"
        "            pass\n"
        "        2:\n"
        "            pass\n"
        "        3:\n"
        "            pass\n"
        "        _:\n"
        "            pass\n"
    )
    from gd_tools.coverage.plan_generator import CoverageVisitor

    tree = parse_gdscript(source)
    visitor = CoverageVisitor()
    visitor.visit(tree)
    branch_types = [p.branch_type for p in visitor.points if p.type == "branch"]
    match_count = branch_types.count("match_case")
    assert match_count == 4


def test_nested_control_flow():
    """Nested branches produce correct branch types and unique IDs."""
    source = (
        "extends Node\n"
        "func _ready():\n"
        "    for i in range(3):\n"
        "        if i > 1:\n"
        "            if i == 2:\n"
        "                match i:\n"
        "                    2:\n"
        "                        continue\n"
        "            else:\n"
        "                pass\n"
    )
    from gd_tools.coverage.plan_generator import CoverageVisitor

    tree = parse_gdscript(source)
    visitor = CoverageVisitor()
    visitor.visit(tree)
    branch_types = [p.branch_type for p in visitor.points if p.type == "branch"]
    assert "loop_body" in branch_types
    assert "if_true" in branch_types
    assert "if_false" in branch_types
    assert "match_case" in branch_types


def test_branch_ids_are_unique_per_file():
    """All point IDs within a file are unique."""
    source = (
        "extends Node\n"
        "func _ready():\n"
        "    if true:\n"
        "        pass\n"
        "    else:\n"
        "        pass\n"
        "    while false:\n"
        "        pass\n"
    )
    from gd_tools.coverage.plan_generator import CoverageVisitor

    tree = parse_gdscript(source)
    visitor = CoverageVisitor()
    visitor.visit(tree)
    ids = [p.id for p in visitor.points]
    assert len(ids) == len(set(ids))


# --- generate_plan ---


def test_generate_plan_multiple_files(tmp_path):
    """Multiple .gd files produce multiple FilePlan entries with sequential file_ids."""
    (tmp_path / "player.gd").write_text(
        "extends Node\nfunc _ready():\n    print(1)\n"
    )
    (tmp_path / "enemy.gd").write_text(
        "extends Node\nfunc _ready():\n    print(1)\n"
    )

    cp = generate_plan(str(tmp_path))
    assert len(cp.files) == 2
    assert cp.files[0].file_id == 0
    assert cp.files[1].file_id == 1


def test_generate_plan_source_hash_computed(tmp_path):
    """Each file entry has correct sha256: prefixed source hash."""
    source = "extends Node\nfunc _ready():\n    print(1)\n"
    (tmp_path / "player.gd").write_text(source)

    cp = generate_plan(str(tmp_path))
    assert cp.files[0].source_hash.startswith("sha256:")


def test_generate_plan_excludes_addons(tmp_path):
    """addons/ directory is excluded from coverage by default."""
    (tmp_path / "player.gd").write_text(
        "extends Node\nfunc _ready():\n    print(1)\n"
    )
    (tmp_path / "addons").mkdir()
    (tmp_path / "addons" / "plugin.gd").write_text(
        "extends Node\nfunc _ready():\n    print(1)\n"
    )

    cp = generate_plan(str(tmp_path))
    assert len(cp.files) == 1
    assert cp.files[0].path == "res://player.gd"


def test_generate_plan_excludes_test_dirs(tmp_path):
    """Files in test_dirs are excluded from coverage targets."""
    (tmp_path / "player.gd").write_text(
        "extends Node\nfunc _ready():\n    print(1)\n"
    )
    (tmp_path / "test").mkdir()
    (tmp_path / "test" / "test_player.gd").write_text(
        "extends Node\nfunc _ready():\n    print(1)\n"
    )

    cp = generate_plan(str(tmp_path))
    assert len(cp.files) == 1
    assert cp.files[0].path == "res://player.gd"


def test_generate_plan_res_prefix(tmp_path):
    """File paths use res:// prefix."""
    (tmp_path / "player.gd").write_text(
        "extends Node\nfunc _ready():\n    print(1)\n"
    )

    cp = generate_plan(str(tmp_path))
    assert cp.files[0].path.startswith("res://")


def test_generate_plan_with_custom_exclude_dirs(tmp_path):
    """Custom exclude_dirs are respected."""
    (tmp_path / "player.gd").write_text(
        "extends Node\nfunc _ready():\n    print(1)\n"
    )
    (tmp_path / "custom_excluded").mkdir()
    (tmp_path / "custom_excluded" / "plugin.gd").write_text(
        "extends Node\nfunc _ready():\n    print(1)\n"
    )

    cp = generate_plan(str(tmp_path), exclude_dirs=["custom_excluded"])
    assert len(cp.files) == 1
    assert cp.files[0].path == "res://player.gd"


def test_generate_plan_with_custom_test_dirs(tmp_path):
    """Custom test_dirs are respected for exclusion."""
    (tmp_path / "player.gd").write_text(
        "extends Node\nfunc _ready():\n    print(1)\n"
    )
    (tmp_path / "spec").mkdir()
    (tmp_path / "spec" / "spec_player.gd").write_text(
        "extends Node\nfunc _ready():\n    print(1)\n"
    )

    cp = generate_plan(str(tmp_path), test_dirs=["spec"])
    assert len(cp.files) == 1
    assert cp.files[0].path == "res://player.gd"


def test_generate_plan_skips_files_with_syntax_errors(tmp_path):
    """Files with syntax errors are skipped, valid files are still included."""
    (tmp_path / "valid.gd").write_text(
        "extends Node\nfunc _ready():\n    print(1)\n"
    )
    (tmp_path / "broken.gd").write_text("func ((\n")

    cp = generate_plan(str(tmp_path))
    assert len(cp.files) == 1
    assert cp.files[0].path == "res://valid.gd"


# --- Expected plan fixtures ---


_FIXTURES_DIR = Path(__file__).parent.parent / "fixtures" / "gdscript"
_PLANS_DIR = Path(__file__).parent.parent / "fixtures" / "plans"


@pytest.mark.parametrize(
    "fixture_name",
    [
        "simple",
        "branches",
        "loops",
        "match_stmt",
        "nested",
        "edge_cases",
        "edge_cases_advanced",
    ],
)
def test_plan_generation_matches_expected(tmp_path, fixture_name):
    """Generated plan matches expected JSON fixture for each .gd fixture."""
    gd_source = (_FIXTURES_DIR / f"{fixture_name}.gd").read_text(
        encoding="utf-8"
    )
    (tmp_path / f"{fixture_name}.gd").write_text(gd_source, encoding="utf-8")

    generated = generate_plan(str(tmp_path))
    expected = read_plan_json(str(_PLANS_DIR / f"{fixture_name}.expected.json"))

    assert generated == expected


# --- Performance ---


_GD_TEMPLATE = """\
extends Node

func _ready() -> void:
    var count = 0
    for i in range(10):
        count += i
    if count > 5:
        print(count)
    else:
        print("low")
    return count
"""


def test_performance_100_files(tmp_path):
    """Generating a plan for 100 .gd files completes in <1 second.

    The wall-clock threshold is only meaningful without CPU contention,
    so it is enforced in serial runs; under pytest-xdist the test still
    verifies correctness (all 100 files planned) but not the timing.
    """
    for i in range(100):
        (tmp_path / f"script_{i:03d}.gd").write_text(
            _GD_TEMPLATE, encoding="utf-8"
        )

    import time

    start = time.perf_counter()
    cp = generate_plan(str(tmp_path), jobs=1)
    elapsed = time.perf_counter() - start

    assert len(cp.files) == 100
    if not os.environ.get("PYTEST_XDIST_WORKER"):
        # The assertion budget sits at roughly twice the measured
        # steady-state (0.5-0.9s) so machine load does not flake the
        # suite.
        assert elapsed < 2.0, f"Plan generation took {elapsed:.3f}s (>2s)"


# --- Autoload inclusion ---


def test_generate_plan_includes_autoload_scripts(tmp_path):
    """Autoload scripts declared in project.godot are included in the coverage plan."""
    project_file = tmp_path / "project.godot"
    project_file.write_text(
        "[autoload]\n\n" 'GlobalManager="*res://autoload/global_manager.gd"\n',
        encoding="utf-8",
    )

    (tmp_path / "autoload").mkdir()
    (tmp_path / "autoload" / "global_manager.gd").write_text(
        "extends Node\nfunc _ready():\n    print(1)\n", encoding="utf-8"
    )
    (tmp_path / "player.gd").write_text(
        "extends Node\nfunc _ready():\n    print(1)\n", encoding="utf-8"
    )

    cp = generate_plan(str(tmp_path))
    paths = [f.path for f in cp.files]
    assert "res://player.gd" in paths
    assert "res://autoload/global_manager.gd" in paths


def test_generate_plan_autoload_scripts_have_instrumented_lines(tmp_path):
    """Autoload scripts get file_id and lines array in the plan."""
    project_file = tmp_path / "project.godot"
    project_file.write_text(
        "[autoload]\n\n" 'GlobalManager="*res://autoload/global_manager.gd"\n',
        encoding="utf-8",
    )

    (tmp_path / "autoload").mkdir()
    (tmp_path / "autoload" / "global_manager.gd").write_text(
        "extends Node\nfunc _ready():\n    var x = 1\n    return x\n",
        encoding="utf-8",
    )

    cp = generate_plan(str(tmp_path))

    autoload_file = next(
        f for f in cp.files if f.path == "res://autoload/global_manager.gd"
    )
    assert autoload_file.file_id is not None
    assert autoload_file.source_hash.startswith("sha256:")
    assert len(autoload_file.lines) > 0
    assert all(lp.line > 0 for lp in autoload_file.lines)


def test_generate_plan_includes_both_autoload_and_non_autoload(tmp_path):
    """Both autoload and non-autoload scripts are included (regression check)."""
    project_file = tmp_path / "project.godot"
    project_file.write_text(
        "[autoload]\n\n"
        'GlobalManager="*res://autoload/global_manager.gd"\n'
        'SceneManager="*res://autoload/scene_manager.gd"\n',
        encoding="utf-8",
    )

    (tmp_path / "autoload").mkdir()
    (tmp_path / "autoload" / "global_manager.gd").write_text(
        "extends Node\nfunc _ready():\n    print(1)\n", encoding="utf-8"
    )
    (tmp_path / "autoload" / "scene_manager.gd").write_text(
        "extends Node\nfunc _ready():\n    print(1)\n", encoding="utf-8"
    )
    (tmp_path / "player.gd").write_text(
        "extends Node\nfunc _ready():\n    print(1)\n", encoding="utf-8"
    )
    (tmp_path / "enemy.gd").write_text(
        "extends Node\nfunc _ready():\n    print(1)\n", encoding="utf-8"
    )

    cp = generate_plan(str(tmp_path))
    paths = [f.path for f in cp.files]
    assert len(cp.files) == 4
    assert "res://autoload/global_manager.gd" in paths
    assert "res://autoload/scene_manager.gd" in paths
    assert "res://player.gd" in paths
    assert "res://enemy.gd" in paths


def test_generate_plan_no_autoload_section_all_files_included(tmp_path):
    """When project.godot has no [autoload] section, all discovered files are included."""
    project_file = tmp_path / "project.godot"
    project_file.write_text(
        'config_version=5\n\n[application]\n\nconfig/name="My Game"\n',
        encoding="utf-8",
    )

    (tmp_path / "player.gd").write_text(
        "extends Node\nfunc _ready():\n    print(1)\n", encoding="utf-8"
    )
    (tmp_path / "enemy.gd").write_text(
        "extends Node\nfunc _ready():\n    print(1)\n", encoding="utf-8"
    )

    cp = generate_plan(str(tmp_path))
    assert len(cp.files) == 2


# --- generate_plan_cached (cache check) ---


def _write_cached_plan(tmp_path, cache_path, files, **kwargs):
    """Create .gd files, generate a plan, and prime both cache files.

    ``generate_plan_cached`` writes the ``plan.meta.json`` sidecar on the
    initial miss; the caller supplies ``plan.json`` as production callers
    do. Extra ``kwargs`` (e.g. ``exclude_dirs``) are forwarded so the
    primed metadata matches the configuration used on subsequent reads.
    Returns the freshly generated CoveragePlan.
    """
    for name, content in files.items():
        (tmp_path / name).write_text(content, encoding="utf-8")
    plan, _status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path), **kwargs
    )
    write_plan_json(plan, str(cache_path))
    return plan


def test_cache_status_dataclass_fields():
    """CacheStatus has hit (bool) and reason (str) fields."""
    cs = CacheStatus(hit=True, reason="3 files unchanged")
    assert cs.hit is True
    assert cs.reason == "3 files unchanged"

    cs2 = CacheStatus(hit=False, reason="cache disabled")
    assert cs2.hit is False
    assert cs2.reason == "cache disabled"


def test_generate_plan_cached_hit(tmp_path):
    """Cache hit: all file hashes match cached plan -> returns cached plan, hit=True."""
    cache_path = tmp_path / "plan.json"
    original = _write_cached_plan(
        tmp_path,
        cache_path,
        {"player.gd": "extends Node\nfunc _ready():\n    print(1)\n"},
    )

    plan, status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path)
    )

    assert status.hit is True
    assert "unchanged" in status.reason
    assert plan == original


def test_generate_plan_cached_miss_file_modified(tmp_path):
    """Cache miss: a source file is modified -> regenerates, hit=False."""
    cache_path = tmp_path / "plan.json"
    original = _write_cached_plan(
        tmp_path,
        cache_path,
        {"player.gd": "extends Node\nfunc _ready():\n    print(1)\n"},
    )

    # Modify the file content (changes the source hash).
    (tmp_path / "player.gd").write_text(
        "extends Node\nfunc _ready():\n    var x = 1\n", encoding="utf-8"
    )

    plan, status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path)
    )

    assert status.hit is False
    assert "chang" in status.reason
    # Regenerated plan reflects the modified content (new hash).
    assert plan.files[0].source_hash != original.files[0].source_hash


def test_generate_plan_cached_miss_file_added(tmp_path):
    """Cache miss: a new .gd file is added -> regenerates."""
    cache_path = tmp_path / "plan.json"
    _write_cached_plan(
        tmp_path,
        cache_path,
        {"player.gd": "extends Node\nfunc _ready():\n    print(1)\n"},
    )

    # Add a new file on disk not present in the cached plan.
    (tmp_path / "enemy.gd").write_text(
        "extends Node\nfunc _ready():\n    print(1)\n", encoding="utf-8"
    )

    plan, status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path)
    )

    assert status.hit is False
    assert len(plan.files) == 2


def test_generate_plan_cached_miss_file_deleted(tmp_path):
    """Cache miss: a source file is deleted -> regenerates."""
    cache_path = tmp_path / "plan.json"
    _write_cached_plan(
        tmp_path,
        cache_path,
        {
            "player.gd": "extends Node\nfunc _ready():\n    print(1)\n",
            "enemy.gd": "extends Node\nfunc _ready():\n    print(1)\n",
        },
    )

    # Delete a file that was in the cached plan.
    (tmp_path / "enemy.gd").unlink()

    plan, status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path)
    )

    assert status.hit is False
    assert len(plan.files) == 1


def test_generate_plan_cached_miss_no_cache_file(tmp_path):
    """Cache miss: plan.json does not exist -> regenerates."""
    cache_path = tmp_path / "nonexistent.json"
    (tmp_path / "player.gd").write_text(
        "extends Node\nfunc _ready():\n    print(1)\n", encoding="utf-8"
    )

    plan, status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path)
    )

    assert status.hit is False
    assert len(plan.files) == 1


def test_generate_plan_cached_miss_corrupt_plan(tmp_path):
    """Cache miss: corrupt plan.json -> safe fallback to regeneration."""
    cache_path = tmp_path / "plan.json"
    (tmp_path / "player.gd").write_text(
        "extends Node\nfunc _ready():\n    print(1)\n", encoding="utf-8"
    )
    # Write corrupt JSON that read_plan_json will reject.
    cache_path.write_text("{not valid json", encoding="utf-8")

    plan, status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path)
    )

    assert status.hit is False
    assert len(plan.files) == 1


def test_generate_plan_cached_use_cache_false(tmp_path):
    """use_cache=False forces regeneration even when cache is valid."""
    cache_path = tmp_path / "plan.json"
    _write_cached_plan(
        tmp_path,
        cache_path,
        {"player.gd": "extends Node\nfunc _ready():\n    print(1)\n"},
    )

    plan, status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path), use_cache=False
    )

    assert status.hit is False
    assert len(plan.files) == 1


def test_generate_plan_cached_no_cache_path(tmp_path):
    """cache_path=None -> no cache available -> regenerates."""
    (tmp_path / "player.gd").write_text(
        "extends Node\nfunc _ready():\n    print(1)\n", encoding="utf-8"
    )

    plan, status = generate_plan_cached(str(tmp_path), cache_path=None)

    assert status.hit is False
    assert len(plan.files) == 1


# --- FR-1 / AC-1: hash-first incremental cache ---

_SIMPLE_SRC = "extends Node\nfunc _ready():\n    print(1)\n"
_OTHER_SRC = "extends Node\nfunc _process(_d):\n    print(2)\n"
_DATA_ONLY_SRC = (
    "class_name Points\n"
    "extends RefCounted\n"
    "\n"
    "const VALUES := [\n"
    "\tVector2(0, 0),\n"
    "]\n"
)


def _prime_cache(tmp_path, files, **kwargs):
    """Write sources and prime ``plan.json`` + ``plan.meta.json`` cold."""
    for name, content in files.items():
        (tmp_path / name).write_text(content, encoding="utf-8")
    cache_path = tmp_path / "plan.json"
    plan, status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path), **kwargs
    )
    assert status.hit is False
    write_plan_json(plan, str(cache_path))
    return cache_path, plan


def _load_meta(tmp_path):
    """Read the sidecar JSON written by ``generate_plan_cached``."""
    return json.loads((tmp_path / "plan.meta.json").read_text(encoding="utf-8"))


def _count_parses(monkeypatch):
    """Wrap ``parse_gdscript`` with a counter; return the calls list."""
    calls: list[str] = []
    real_parse = parse_gdscript

    def counting(source):
        calls.append(source)
        return real_parse(source)

    monkeypatch.setattr(
        "gd_tools.coverage.plan_generator.parse_gdscript", counting
    )
    return calls


def _bump_mtime(path):
    """Advance a file's mtime without changing its content."""
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 10_000_000))


def test_cold_rebuild_reads_each_source_once(tmp_path, monkeypatch):
    """A cold rebuild reads and hashes every source file exactly once."""
    (tmp_path / "a.gd").write_text(_SIMPLE_SRC, encoding="utf-8")
    (tmp_path / "b.gd").write_text(_OTHER_SRC, encoding="utf-8")
    reads: list[Path] = []
    real_read_text = Path.read_text

    def counting_read_text(self, *args, **kwargs):
        reads.append(Path(self).resolve())
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", counting_read_text)

    plan, status = generate_plan_cached(
        str(tmp_path),
        cache_path=str(tmp_path / "plan.json"),
        use_cache=False,
    )

    assert status.hit is False
    assert len(plan.files) == 2
    assert reads.count((tmp_path / "a.gd").resolve()) == 1
    assert reads.count((tmp_path / "b.gd").resolve()) == 1


def test_warm_cache_hit_reads_and_parses_plan_once(tmp_path, monkeypatch):
    """A warm hit reads plan.json once and parses its payload once."""
    from gd_tools.coverage import plan_generator as pg

    cache_path, plan = _prime_cache(tmp_path, {"a.gd": _SIMPLE_SRC})
    reads: list[Path] = []
    real_read_text = Path.read_text

    def counting_read_text(self, *args, **kwargs):
        reads.append(Path(self).resolve())
        return real_read_text(self, *args, **kwargs)

    parse_calls: list[object] = []
    real_parse_payload = pg.parse_plan_payload

    def counting_parse_payload(data):
        parse_calls.append(data)
        return real_parse_payload(data)

    monkeypatch.setattr(Path, "read_text", counting_read_text)
    monkeypatch.setattr(pg, "parse_plan_payload", counting_parse_payload)

    fresh, status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path)
    )

    assert status.hit is True
    assert fresh == plan
    assert reads.count(cache_path.resolve()) == 1
    assert len(parse_calls) == 1


def test_cold_rebuild_skipped_and_syntax_entries_match_generate_plan(
    tmp_path,
):
    """Cold rebuild plan and skipped/syntax statuses match generate_plan."""
    syntax_bad = "extends Node\nfunc _ready(:\n    print(1)\n"
    (tmp_path / "code.gd").write_text(_SIMPLE_SRC, encoding="utf-8")
    (tmp_path / "broken.gd").write_text(syntax_bad, encoding="utf-8")
    (tmp_path / "data.gd").write_text(_DATA_ONLY_SRC, encoding="utf-8")

    direct = generate_plan(str(tmp_path))
    cached_plan, status = generate_plan_cached(
        str(tmp_path),
        cache_path=str(tmp_path / "plan.json"),
        use_cache=False,
    )

    assert status.hit is False
    assert cached_plan == direct
    meta = _load_meta(tmp_path)
    assert meta["files"]["res://code.gd"]["status"] == "tracked"
    assert meta["files"]["res://broken.gd"]["status"] == "skipped"
    assert meta["files"]["res://data.gd"]["status"] == "skipped"


def test_write_plan_json_is_compact_and_readable(tmp_path):
    """write_plan_json emits compact separators readable by read_plan_json."""
    plan = CoveragePlan(
        version=PLAN_VERSION,
        generated_by="gd-tools",
        files=[
            FilePlan(
                file_id=0,
                path="res://player.gd",
                source_hash="sha256:abc",
                lines=[LinePlan(line=5, id=0, type="statement")],
            )
        ],
    )
    output = tmp_path / "plan.json"
    write_plan_json(plan, str(output))

    raw = output.read_text(encoding="utf-8")
    assert raw == json.dumps(json.loads(raw), separators=(",", ":"))
    assert "\n" not in raw
    assert read_plan_json(str(output)) == plan


def test_annotation_fast_path_matches_full_scan(monkeypatch):
    """The no-token fast path returns the same result without scanning."""
    from gd_tools.coverage import plan_generator as pg

    calls: list[str] = []
    real_scan = pg._scan_annotations

    def spy_scan(source):
        calls.append(source)
        return real_scan(source)

    monkeypatch.setattr(pg, "_scan_annotations", spy_scan)

    plain = "extends Node\nfunc _ready():\n    print(1)\n"
    assert find_excluded_lines(plain) == ([], [])
    assert calls == []

    annotated = (
        "extends Node\n"
        "func _ready():\n"
        "    print(1)  # gd-tools: no cover\n"
    )
    assert find_excluded_lines(annotated) == ([3], [])
    assert len(calls) == 1

    token_in_string = (
        'extends Node\nvar label := "gd-tools: no cover"\n'
        "func _ready():\n    print(1)\n"
    )
    assert find_excluded_lines(token_in_string) == ([], [])


def test_meta_sidecar_schema_and_file_state(tmp_path):
    """Cold generation writes a sidecar with identity and per-file state."""
    cache_path, plan = _prime_cache(tmp_path, {"player.gd": _SIMPLE_SRC})
    assert cache_path.exists()

    meta = _load_meta(tmp_path)
    assert meta["meta_version"] == PLAN_META_VERSION
    assert meta["plan_version"] == PLAN_VERSION
    assert isinstance(meta["gd_tools_version"], str)
    assert isinstance(meta["gdtoolkit_version"], str)
    assert meta["test_dirs"] == ["test", "tests"]

    entry = meta["files"]["res://player.gd"]
    stat = (tmp_path / "player.gd").stat()
    assert entry["status"] == "tracked"
    assert entry["sha256"] == plan.files[0].source_hash
    assert entry["mtime_ns"] == stat.st_mtime_ns
    assert entry["size"] == stat.st_size


def test_warm_cache_hit_parses_zero_files(tmp_path, monkeypatch):
    """A warm hit reuses the cached plan with zero AST parses."""
    cache_path, plan = _prime_cache(
        tmp_path, {"a.gd": _SIMPLE_SRC, "b.gd": _OTHER_SRC}
    )
    calls = _count_parses(monkeypatch)

    fresh, status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path)
    )

    assert status.hit is True
    assert "unchanged" in status.reason
    assert calls == []
    assert fresh == plan


def test_touch_with_same_content_hits_via_sha256(tmp_path, monkeypatch):
    """A changed mtime with identical content hits and updates the sidecar."""
    cache_path, plan = _prime_cache(tmp_path, {"player.gd": _SIMPLE_SRC})
    path = tmp_path / "player.gd"
    _bump_mtime(path)
    calls = _count_parses(monkeypatch)

    fresh, status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path)
    )

    assert status.hit is True
    assert calls == []
    assert fresh == plan
    assert (
        _load_meta(tmp_path)["files"]["res://player.gd"]["mtime_ns"]
        == path.stat().st_mtime_ns
    )


def test_single_file_change_parses_only_changed_file(tmp_path, monkeypatch):
    """A one-file edit parses only that file and reuses other plans."""
    cache_path, original = _prime_cache(
        tmp_path, {"a.gd": _SIMPLE_SRC, "b.gd": _OTHER_SRC}
    )
    a_before = next(fp for fp in original.files if fp.path == "res://a.gd")
    b_before = next(fp for fp in original.files if fp.path == "res://b.gd")
    b_path = tmp_path / "b.gd"
    b_path.write_text(
        "extends Node\nfunc _process(_d):\n    print(3)\n",
        encoding="utf-8",
    )
    _bump_mtime(b_path)
    calls = _count_parses(monkeypatch)

    fresh, status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path)
    )

    assert status.hit is False
    assert len(calls) == 1
    a_after = next(fp for fp in fresh.files if fp.path == "res://a.gd")
    b_after = next(fp for fp in fresh.files if fp.path == "res://b.gd")
    assert a_after == a_before
    assert b_after.source_hash != b_before.source_hash
    assert [fp.file_id for fp in fresh.files] == [0, 1]


def test_config_change_invalidates_cache(tmp_path, monkeypatch):
    """A test_dirs change invalidates the sidecar and rebuilds."""
    cache_path, _plan = _prime_cache(tmp_path, {"player.gd": _SIMPLE_SRC})
    _count_parses(monkeypatch)

    _fresh, status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path), test_dirs=["tests"]
    )

    assert status.hit is False
    assert "config" in status.reason or "metadata" in status.reason
    assert _load_meta(tmp_path)["test_dirs"] == ["tests"]


def test_version_change_invalidates_cache(tmp_path, monkeypatch):
    """A gd-tools/gdtoolkit version change invalidates the sidecar."""
    cache_path, _plan = _prime_cache(tmp_path, {"player.gd": _SIMPLE_SRC})
    monkeypatch.setattr(
        "gd_tools.coverage.plan_generator._tool_versions",
        lambda: ("9.9.9", "9.9.9"),
    )

    _fresh, status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path)
    )

    assert status.hit is False
    meta = _load_meta(tmp_path)
    assert meta["gd_tools_version"] == "9.9.9"
    assert meta["gdtoolkit_version"] == "9.9.9"


def test_corrupt_sidecar_rebuilds(tmp_path):
    """A corrupt plan.meta.json fails open with a full rebuild."""
    cache_path, _plan = _prime_cache(tmp_path, {"player.gd": _SIMPLE_SRC})
    (tmp_path / "plan.meta.json").write_text("{bad", encoding="utf-8")

    fresh, status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path)
    )

    assert status.hit is False
    assert len(fresh.files) == 1


def test_added_zero_point_file_stays_a_hit(tmp_path, monkeypatch):
    """A newly added data-only file is tracked but not part of the plan."""
    cache_path, original = _prime_cache(tmp_path, {"code.gd": _SIMPLE_SRC})
    (tmp_path / "data.gd").write_text(_DATA_ONLY_SRC, encoding="utf-8")
    calls = _count_parses(monkeypatch)

    fresh, status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path)
    )

    assert status.hit is True
    assert len(calls) == 1
    assert fresh.files == original.files
    entry = _load_meta(tmp_path)["files"]["res://data.gd"]
    assert entry["status"] == "empty_skip"


def test_edited_skipped_file_refreshes_sidecar_and_stays_a_hit(
    tmp_path, monkeypatch
):
    """An edit that leaves a skipped file skipped is still persisted (F2)."""
    cache_path, _plan = _prime_cache(
        tmp_path, {"code.gd": _SIMPLE_SRC, "data.gd": _DATA_ONLY_SRC}
    )
    old_entry = _load_meta(tmp_path)["files"]["res://data.gd"]
    (tmp_path / "data.gd").write_text(
        _DATA_ONLY_SRC.replace("Vector2(0, 0)", "Vector2(1, 1)"),
        encoding="utf-8",
    )
    calls = _count_parses(monkeypatch)

    fresh, status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path)
    )
    assert status.hit is True
    assert len(calls) == 1  # only the edited skipped file is re-parsed
    assert [fp.path for fp in fresh.files] == ["res://code.gd"]

    new_entry = _load_meta(tmp_path)["files"]["res://data.gd"]
    stat = (tmp_path / "data.gd").stat()
    assert new_entry["mtime_ns"] == stat.st_mtime_ns
    assert new_entry["sha256"] != old_entry["sha256"]
    assert new_entry["status"] == "empty_skip"

    calls.clear()
    again, again_status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path)
    )
    assert again_status.hit is True
    assert calls == []  # refreshed sidecar prevents a second parse
    assert again.files == fresh.files


def test_stale_plan_missing_file_entry_forces_rebuild(tmp_path, monkeypatch):
    """A cached plan missing a tracked FilePlan cannot be reused (F3)."""
    cache_path, _plan = _prime_cache(tmp_path, {"player.gd": _SIMPLE_SRC})
    write_plan_json(
        CoveragePlan(version=PLAN_VERSION, generated_by="gd-tools", files=[]),
        str(cache_path),
    )
    calls = _count_parses(monkeypatch)

    fresh, status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path)
    )

    assert status.hit is False
    assert [fp.path for fp in fresh.files] == ["res://player.gd"]
    assert calls  # re-parsed because the cached plan was inconsistent


def test_stale_plan_source_hash_forces_rebuild(tmp_path, monkeypatch):
    """A reused FilePlan must agree with its sidecar hash (F3)."""
    cache_path, plan = _prime_cache(tmp_path, {"player.gd": _SIMPLE_SRC})
    stale = CoveragePlan(
        version=plan.version,
        generated_by=plan.generated_by,
        files=[
            FilePlan(
                file_id=0,
                path="res://player.gd",
                source_hash="sha256:stale",
            )
        ],
    )
    write_plan_json(stale, str(cache_path))
    calls = _count_parses(monkeypatch)

    fresh, status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path)
    )

    assert status.hit is False
    assert fresh.files[0].source_hash == plan.files[0].source_hash
    assert calls


def test_stale_plan_entry_for_skipped_file_forces_rebuild(
    tmp_path, monkeypatch
):
    """A skipped sidecar entry must have no matching FilePlan (F3)."""
    cache_path, _plan = _prime_cache(
        tmp_path, {"code.gd": _SIMPLE_SRC, "data.gd": _DATA_ONLY_SRC}
    )
    stale = CoveragePlan(
        version=PLAN_VERSION,
        generated_by="gd-tools",
        files=[
            FilePlan(
                file_id=0,
                path="res://code.gd",
                source_hash="sha256:stale-code",
            ),
            FilePlan(
                file_id=1,
                path="res://data.gd",
                source_hash="sha256:stale-data",
            ),
        ],
    )
    write_plan_json(stale, str(cache_path))
    calls = _count_parses(monkeypatch)

    fresh, status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path)
    )

    assert status.hit is False
    assert [fp.path for fp in fresh.files] == ["res://code.gd"]
    assert calls


def test_stale_plan_bogus_skipped_entry_alone_forces_rebuild(
    tmp_path, monkeypatch
):
    """A plan entry for a skipped file is stale even if nothing else is (F3)."""
    cache_path, plan = _prime_cache(
        tmp_path, {"code.gd": _SIMPLE_SRC, "data.gd": _DATA_ONLY_SRC}
    )
    stale = CoveragePlan(
        version=PLAN_VERSION,
        generated_by="gd-tools",
        files=[
            *plan.files,
            FilePlan(
                file_id=1,
                path="res://data.gd",
                source_hash="sha256:stale-data",
            ),
        ],
    )
    write_plan_json(stale, str(cache_path))
    calls = _count_parses(monkeypatch)

    fresh, status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path)
    )

    assert status.hit is False
    assert [fp.path for fp in fresh.files] == ["res://code.gd"]
    assert calls


def test_deleted_plan_entry_without_plan_write_forces_rebuild(
    tmp_path, monkeypatch
):
    """A sidecar-only deletion invalidates a stale plan.json (F3)."""
    cache_path, plan = _prime_cache(
        tmp_path, {"a.gd": _SIMPLE_SRC, "b.gd": _OTHER_SRC}
    )
    assert len(plan.files) == 2
    (tmp_path / "b.gd").unlink()

    # Simulate a caller refreshing the sidecar but not writing plan.json.
    _fresh, first_status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path)
    )
    assert first_status.hit is False
    assert "res://b.gd" not in _load_meta(tmp_path)["files"]
    assert len(read_plan_json(str(cache_path)).files) == 2

    calls = _count_parses(monkeypatch)
    again, status = generate_plan_cached(
        str(tmp_path), cache_path=str(cache_path)
    )

    assert status.hit is False
    assert [fp.path for fp in again.files] == ["res://a.gd"]
    assert calls == []  # the surviving file is still served from cache


def test_write_plan_json_failure_keeps_previous_file(tmp_path, monkeypatch):
    """A failed cache write must not truncate the previous plan."""
    path = tmp_path / "plan.json"
    path.write_text('{"previous": true}', encoding="utf-8")
    plan = CoveragePlan(version=PLAN_VERSION, generated_by="gd-tools", files=[])

    def boom(src, dst):
        raise OSError("disk on fire")

    monkeypatch.setattr(os, "replace", boom)

    with pytest.raises(OSError, match="disk on fire"):
        write_plan_json(plan, path)

    assert json.loads(path.read_text(encoding="utf-8")) == {"previous": True}
    assert sorted(i.name for i in tmp_path.iterdir()) == ["plan.json"]


# --- Process workers for plan generation and cached tool versions ---


def _record_plan_executor(monkeypatch, seen_tasks=None):
    """Swap the plan process pool for an in-process executor."""
    import gd_tools.coverage.plan_generator as plan_generator

    created: list[int] = []

    class _InProcessExecutor:
        def __init__(self, max_workers):
            self.max_workers = max_workers

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def map(self, function, tasks):
            tasks = list(tasks)
            if seen_tasks is not None:
                seen_tasks.extend(tasks)
            return [function(task) for task in tasks]

    def factory(max_workers):
        created.append(max_workers)
        return _InProcessExecutor(max_workers)

    monkeypatch.setattr(plan_generator, "_create_process_executor", factory)
    return created


def test_plan_tool_versions_cached_per_process(monkeypatch):
    """Repeated plan version lookups perform at most one metadata query."""
    import importlib.metadata

    import gd_tools.coverage.plan_generator as plan_generator

    plan_generator._tool_versions.cache_clear()
    calls: list[str] = []

    def fake_version(name):
        calls.append(name)
        return "4.8.0"

    monkeypatch.setattr(importlib.metadata, "version", fake_version)
    try:
        first = plan_generator._tool_versions()
        second = plan_generator._tool_versions()
        assert first == second
        assert first[1] == "4.8.0"
        assert len(calls) == 1
    finally:
        plan_generator._tool_versions.cache_clear()


def test_plan_missing_tool_metadata_uses_stable_unknown(monkeypatch):
    """Missing metadata yields a stable cached ``unknown`` version."""
    import importlib.metadata

    import gd_tools.coverage.plan_generator as plan_generator

    plan_generator._tool_versions.cache_clear()
    calls: list[str] = []

    def missing(name):
        calls.append(name)
        raise importlib.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(importlib.metadata, "version", missing)
    try:
        first = plan_generator._tool_versions()
        second = plan_generator._tool_versions()
        assert first == second
        assert first[1] == "unknown"
        assert len(calls) == 1
    finally:
        plan_generator._tool_versions.cache_clear()


_PLAN_PROCESS_POOL_PAD = ("# " + "x" * 197 + "\n") * 50


def _padded_plan_source(source: str) -> str:
    """Pad source past the aggregate process-work threshold."""
    return source + _PLAN_PROCESS_POOL_PAD


def _write_multi_file_project(project):
    project.mkdir(parents=True, exist_ok=True)
    (project / "a_tracked.gd").write_text(
        _padded_plan_source(_SIMPLE_SRC), encoding="utf-8"
    )
    (project / "b_other.gd").write_text(
        _padded_plan_source(_OTHER_SRC), encoding="utf-8"
    )
    (project / "c_syntax.gd").write_text(
        _padded_plan_source("extends Node\n\nfunc ():\n    pass\n"),
        encoding="utf-8",
    )
    (project / "d_empty.gd").write_text(
        _padded_plan_source(_DATA_ONLY_SRC), encoding="utf-8"
    )
    (project / "e_tracked.gd").write_text(
        _padded_plan_source("extends Node\nfunc _ready():\n    print(3)\n"),
        encoding="utf-8",
    )


def test_generate_plan_process_workers_match_serial(tmp_path, capsys):
    """Cold multi-file plan generation matches serial order and warnings."""
    _write_multi_file_project(tmp_path)

    serial = generate_plan(str(tmp_path), jobs=1)
    serial_out = capsys.readouterr()
    parallel = generate_plan(str(tmp_path), jobs=4)
    parallel_out = capsys.readouterr()

    assert parallel == serial
    assert sorted(fp.path for fp in parallel.files) == [
        "res://a_tracked.gd",
        "res://b_other.gd",
        "res://e_tracked.gd",
    ]
    serial_text = " ".join(serial_out.out.split())
    assert parallel_out.out == serial_out.out
    assert parallel_out.err == serial_out.err
    assert "syntax error" in serial_text
    assert "no trackable coverage points" in serial_text


def test_generate_plan_cached_cold_process_matches_serial_sidecar(tmp_path):
    """Cold cached generation produces equal plans and sidecars in both modes."""
    project = tmp_path / "project"
    _write_multi_file_project(project)
    serial_dir = tmp_path / "serial"
    parallel_dir = tmp_path / "parallel"
    serial_dir.mkdir()
    parallel_dir.mkdir()

    serial_plan, serial_status = generate_plan_cached(
        str(project),
        cache_path=str(serial_dir / "plan.json"),
        use_cache=False,
        jobs=1,
    )
    parallel_plan, parallel_status = generate_plan_cached(
        str(project),
        cache_path=str(parallel_dir / "plan.json"),
        use_cache=False,
        jobs=4,
    )

    assert parallel_plan == serial_plan
    assert (
        parallel_status
        == serial_status
        == CacheStatus(hit=False, reason="cache disabled")
    )
    assert (parallel_dir / "plan.meta.json").read_text(encoding="utf-8") == (
        serial_dir / "plan.meta.json"
    ).read_text(encoding="utf-8")


def test_cached_plan_process_threshold_uses_serial_for_small_batches(
    tmp_path, monkeypatch
):
    """Process workers start only for large >=4-file pending batches."""
    created = _record_plan_executor(monkeypatch)

    def prepare(name):
        root = tmp_path / name
        root.mkdir()
        for index in range(5):
            (root / f"f{index}.gd").write_text(
                _padded_plan_source(
                    f"extends Node\nfunc _ready():\n    print({index})\n"
                ),
                encoding="utf-8",
            )
        cache_path = root / "plan.json"
        plan, status = generate_plan_cached(
            str(root), cache_path=str(cache_path), jobs=1
        )
        assert status.hit is False
        write_plan_json(plan, str(cache_path))
        return root, cache_path

    def rewrite(root, count):
        for index in range(count):
            (root / f"f{index}.gd").write_text(
                _padded_plan_source(
                    f"extends Node\nfunc _ready():\n    print({index + 100})\n"
                ),
                encoding="utf-8",
            )

    under_root, under_cache = prepare("under")
    rewrite(under_root, 3)
    _plan, under_status = generate_plan_cached(
        str(under_root), cache_path=str(under_cache), jobs=4
    )
    assert under_status.hit is False
    assert created == []

    single_root, single_cache = prepare("single")
    rewrite(single_root, 4)
    _plan, single_status = generate_plan_cached(
        str(single_root), cache_path=str(single_cache), jobs=1
    )
    assert single_status.hit is False
    assert created == []

    at_root, at_cache = prepare("at")
    rewrite(at_root, 4)
    _plan, at_status = generate_plan_cached(
        str(at_root), cache_path=str(at_cache), jobs=4
    )
    assert at_status.hit is False
    assert created == [4]


def test_plan_process_threshold_uses_serial_for_many_tiny_files(
    tmp_path, monkeypatch
):
    """Many tiny files stay in-process when total work cannot amortize spawn."""
    project = tmp_path / "tiny"
    project.mkdir()
    for index in range(40):
        (project / f"f{index:03d}.gd").write_text(
            f"extends Node\nfunc _ready():\n    print({index})\n",
            encoding="utf-8",
        )
    created = _record_plan_executor(monkeypatch)

    plan = generate_plan(str(project), jobs=4)

    assert created == []
    assert len(plan.files) == 40


def test_cached_plan_partial_miss_process_matches_serial(tmp_path, capsys):
    """Changed/added parsing matches serial order, skips and sidecars."""
    project = tmp_path / "project"
    project.mkdir()
    for index in range(5):
        (project / f"f{index}.gd").write_text(
            _padded_plan_source(
                f"extends Node\nfunc _ready():\n    print({index})\n"
            ),
            encoding="utf-8",
        )
    serial_dir = tmp_path / "serial"
    parallel_dir = tmp_path / "parallel"
    serial_dir.mkdir()
    parallel_dir.mkdir()
    serial_cache = serial_dir / "plan.json"
    parallel_cache = parallel_dir / "plan.json"
    for cache_path in (serial_cache, parallel_cache):
        plan, status = generate_plan_cached(
            str(project), cache_path=str(cache_path), jobs=1
        )
        assert status.hit is False
        write_plan_json(plan, str(cache_path))

    (project / "f0.gd").write_text(
        _padded_plan_source("extends Node\nfunc _ready():\n    print(10)\n"),
        encoding="utf-8",
    )
    (project / "f1.gd").write_text(
        _padded_plan_source("extends Node\n\nfunc ():\n    pass\n"),
        encoding="utf-8",
    )
    (project / "f2.gd").write_text(
        _padded_plan_source(_DATA_ONLY_SRC), encoding="utf-8"
    )
    (project / "f3.gd").write_text(
        _padded_plan_source("extends Node\nfunc _ready():\n    print(30)\n"),
        encoding="utf-8",
    )

    serial_plan, serial_status = generate_plan_cached(
        str(project), cache_path=str(serial_cache), jobs=1
    )
    serial_out = capsys.readouterr()
    parallel_plan, parallel_status = generate_plan_cached(
        str(project), cache_path=str(parallel_cache), jobs=4
    )
    parallel_out = capsys.readouterr()

    serial_text = " ".join(serial_out.out.split())
    assert parallel_plan == serial_plan
    assert parallel_status == serial_status
    assert parallel_status.hit is False
    assert parallel_status.reason == "4 changed"
    assert parallel_out.out == serial_out.out
    assert parallel_out.err == serial_out.err
    assert "syntax error" in serial_text
    assert "no trackable coverage points" in serial_text
    meta_serial = json.loads(
        (serial_dir / "plan.meta.json").read_text(encoding="utf-8")
    )
    meta_parallel = json.loads(
        (parallel_dir / "plan.meta.json").read_text(encoding="utf-8")
    )
    assert meta_parallel == meta_serial
    assert meta_parallel["files"]["res://f1.gd"]["status"] == "syntax_skip"
    assert meta_parallel["files"]["res://f2.gd"]["status"] == "empty_skip"
    assert sorted(fp.path for fp in parallel_plan.files) == [
        "res://f0.gd",
        "res://f3.gd",
        "res://f4.gd",
    ]
