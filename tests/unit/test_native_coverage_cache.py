"""Unit tests for the precomputed instrumented-source cache (FR-7)."""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from gd_tools.coverage import plan_generator
from gd_tools.coverage.plan_generator import (
    INSTRUMENT_CACHE_FILENAME,
    INSTRUMENT_CACHE_VERSION,
    InstrumentedCacheStatus,
    LinePlan,
    NATIVE_TRACKER_NAME,
    PLAYTEST_TRACKER_NAME,
    FilePlan,
    generate_plan,
    instrument_source,
    instrumented_cache_path,
    prepare_instrumented_cache,
    write_plan_json,
)
from gd_tools.native_test.command import _prepare_coverage

pytestmark = pytest.mark.unit

APP_SOURCE = (
    "extends Node\n\n\n"
    "func classify(a: int, cond: bool) -> int:\n"
    "\tif a > 0:\n"
    "\t\treturn 10 if cond else 20\n"
    "\treturn 0\n"
)

SECOND_SOURCE = (
    "extends Node\n\n\n"
    "func other(value: int) -> int:\n"
    "\treturn value + 1\n"
)

ASSERT_SOURCE = (
    "extends Node\n\n\n"
    "func check(a: int, cond: bool) -> int:\n"
    "\tassert(a > 0)\n"
    "\tvar x := 10 if cond else 20\n"
    "\treturn x\n"
)

ADDON_VERSION = "0.9.0"
GODOT_VERSION = "4.5.1"


def _make_project(tmp_path: Path, sources: dict[str, str] | None = None):
    """Create a small Godot project with app scripts and addon version."""
    project = tmp_path / "project"
    (project / "scripts").mkdir(parents=True)
    (project / "project.godot").write_text(
        '[application]\nconfig/name="cache-test"\n', encoding="utf-8"
    )
    paths: dict[str, Path] = {}
    for relative, source in (sources or {"app.gd": APP_SOURCE}).items():
        path = project / "scripts" / relative
        path.write_text(source, encoding="utf-8")
        paths[relative] = path
    addon_dir = project / "addons" / "gd-tools-coverage"
    addon_dir.mkdir(parents=True)
    (addon_dir / "_version.txt").write_text(
        ADDON_VERSION + "\n", encoding="utf-8"
    )
    return project, paths


def _prepare(
    project: Path,
    *,
    plan=None,
    addon_version: str = ADDON_VERSION,
    godot_version: str = GODOT_VERSION,
    use_cache: bool = True,
    tracker_name: str = NATIVE_TRACKER_NAME,
) -> tuple[object, InstrumentedCacheStatus, Path]:
    """Generate a plan if needed and prepare its instrumented cache."""
    plan_path = project / ".gd-tools" / "coverage" / "plan.json"
    plan_path.parent.mkdir(parents=True, exist_ok=True)
    if plan is None:
        plan = generate_plan(str(project))
    write_plan_json(plan, str(plan_path))
    status = prepare_instrumented_cache(
        plan,
        project,
        plan_path,
        addon_version=addon_version,
        godot_version=godot_version,
        tracker_name=tracker_name,
        use_cache=use_cache,
    )
    return plan, status, instrumented_cache_path(plan_path)


def _read_cache(cache_path: Path) -> dict:
    return json.loads(cache_path.read_text(encoding="utf-8"))


def _config() -> SimpleNamespace:
    return SimpleNamespace(
        coverage=SimpleNamespace(
            output_dir=".gd-tools/coverage",
            exclude=["addons", ".godot", ".gd-tools", ".git"],
            test_dirs=["test", "tests"],
        )
    )


def test_prepare_instrumented_cache_writes_artifact_alongside_plan(
    tmp_path,
):
    project, _ = _make_project(tmp_path)

    plan, status, cache_path = _prepare(project)

    assert status.hit is False
    assert cache_path == project / ".gd-tools" / "coverage" / (
        INSTRUMENT_CACHE_FILENAME
    )
    data = _read_cache(cache_path)
    assert data["cache_version"] == INSTRUMENT_CACHE_VERSION
    assert data["plan_version"] == plan.version
    assert data["addon_version"] == ADDON_VERSION
    assert data["godot_version"] == GODOT_VERSION
    assert data["tracker"] == NATIVE_TRACKER_NAME
    assert isinstance(data["plan_digest"], str) and data["plan_digest"]
    assert len(data["files"]) == 1
    entry = data["files"][0]
    assert entry["path"] == "res://scripts/app.gd"
    assert entry["file_id"] == plan.files[0].file_id
    assert entry["source_hash"] == plan.files[0].source_hash
    raw_bytes = (project / "scripts" / "app.gd").read_bytes()
    assert entry["raw_sha256"] == (
        "sha256:" + hashlib.sha256(raw_bytes).hexdigest()
    )
    assert isinstance(entry["mtime_ns"], int)
    assert isinstance(entry["size"], int)
    assert "GdToolsNativeCoverage.hit(" in entry["instrumented"]
    assert "GdToolsNativeCoverage.hit_ret(" in entry["instrumented"]


def test_prepare_instrumented_cache_reuses_valid_cache(tmp_path, monkeypatch):
    project, _ = _make_project(tmp_path)
    _, first, cache_path = _prepare(project)
    assert first.hit is False
    contents = cache_path.read_bytes()

    def _fail(*args, **kwargs):
        raise AssertionError("cache hit must not re-instrument sources")

    monkeypatch.setattr(plan_generator, "instrument_source", _fail)
    plan = generate_plan(str(project))
    _, second, _ = _prepare(project, plan=plan)

    assert second.hit is True
    assert "cached" in second.reason
    assert cache_path.read_bytes() == contents


def test_instrumented_cache_invalidates_on_plan_schema_version(tmp_path):
    project, _ = _make_project(tmp_path)
    plan, _, cache_path = _prepare(project)
    data = _read_cache(cache_path)
    data["plan_version"] = 0
    cache_path.write_text(json.dumps(data), encoding="utf-8")

    _, status, _ = _prepare(project, plan=plan)

    assert status.hit is False
    assert "plan_version" in status.reason
    assert _read_cache(cache_path)["plan_version"] == plan.version


def test_instrumented_cache_invalidates_on_plan_digest(tmp_path):
    project, _ = _make_project(tmp_path)
    plan, _, cache_path = _prepare(project)
    data = _read_cache(cache_path)
    data["plan_digest"] = "sha256:stale"
    cache_path.write_text(json.dumps(data), encoding="utf-8")

    _, status, _ = _prepare(project, plan=plan)

    assert status.hit is False
    assert "plan_digest" in status.reason


def test_instrumented_cache_invalidates_when_plan_points_change(tmp_path):
    project, _ = _make_project(tmp_path)
    plan, _, cache_path = _prepare(project)
    original = _read_cache(cache_path)
    plan.files[0].lines.append(
        LinePlan(line=7, id=99, type="statement", branch_type=None)
    )

    _, status, _ = _prepare(project, plan=plan)

    assert status.hit is False
    assert "plan_digest" in status.reason
    assert _read_cache(cache_path)["plan_digest"] != original["plan_digest"]


def test_instrumented_cache_invalidates_on_addon_version(tmp_path):
    project, _ = _make_project(tmp_path)
    plan, _, cache_path = _prepare(project)

    _, status, _ = _prepare(project, plan=plan, addon_version="0.10.0")

    assert status.hit is False
    assert "addon_version" in status.reason
    assert _read_cache(cache_path)["addon_version"] == "0.10.0"


def test_instrumented_cache_invalidates_on_godot_version(tmp_path):
    project, _ = _make_project(tmp_path)
    plan, _, cache_path = _prepare(project)

    _, status, _ = _prepare(project, plan=plan, godot_version="4.6.0")

    assert status.hit is False
    assert "godot_version" in status.reason
    assert _read_cache(cache_path)["godot_version"] == "4.6.0"


def test_instrumented_cache_invalidates_on_source_metadata(tmp_path):
    project, paths = _make_project(tmp_path)
    plan, _, cache_path = _prepare(project)
    original = _read_cache(cache_path)
    script = paths["app.gd"]
    stat_result = script.stat()
    os.utime(
        script,
        ns=(stat_result.st_atime_ns, stat_result.st_mtime_ns + 1_000_000),
    )

    _, status, _ = _prepare(project, plan=plan)

    assert status.hit is False
    assert "source" in status.reason
    updated = _read_cache(cache_path)
    assert updated["files"][0]["mtime_ns"] != original["files"][0]["mtime_ns"]
    assert updated["files"][0]["mtime_ns"] == script.stat().st_mtime_ns


def test_instrumented_cache_invalidates_on_source_content_change(tmp_path):
    project, paths = _make_project(tmp_path)
    plan, _, cache_path = _prepare(project)
    old_instrumented = _read_cache(cache_path)["files"][0]["instrumented"]

    paths["app.gd"].write_text(SECOND_SOURCE, encoding="utf-8")
    new_plan = generate_plan(str(project))
    _, status, _ = _prepare(project, plan=new_plan)

    assert status.hit is False
    new_entry = _read_cache(cache_path)["files"][0]
    assert new_entry["source_hash"] == new_plan.files[0].source_hash
    assert new_entry["instrumented"] != old_instrumented
    assert new_entry["source_hash"] != plan.files[0].source_hash


def test_instrumented_cache_skips_stale_plan_source_entries(tmp_path):
    project, paths = _make_project(tmp_path)
    plan = generate_plan(str(project))
    plan_path = project / ".gd-tools" / "coverage" / "plan.json"
    plan_path.parent.mkdir(parents=True)
    write_plan_json(plan, str(plan_path))
    first = prepare_instrumented_cache(
        plan,
        project,
        plan_path,
        addon_version=ADDON_VERSION,
        godot_version=GODOT_VERSION,
    )
    assert first.hit is False
    paths["app.gd"].write_text(SECOND_SOURCE, encoding="utf-8")

    status = prepare_instrumented_cache(
        plan,
        project,
        plan_path,
        addon_version=ADDON_VERSION,
        godot_version=GODOT_VERSION,
    )

    assert status.hit is False
    assert "source" in status.reason
    assert _read_cache(instrumented_cache_path(plan_path))["files"] == []


def test_instrumented_cache_rebuilds_corrupt_cache(tmp_path):
    project, _ = _make_project(tmp_path)
    plan, _, cache_path = _prepare(project)
    cache_path.write_text('{"cache_version": 1', encoding="utf-8")

    _, status, _ = _prepare(project, plan=plan)

    assert status.hit is False
    assert "corrupt" in status.reason
    rebuilt = _read_cache(cache_path)
    assert rebuilt["cache_version"] == INSTRUMENT_CACHE_VERSION
    assert len(rebuilt["files"]) == 1


def test_instrumented_cache_rebuilds_partial_cache(tmp_path):
    project, _ = _make_project(
        tmp_path, {"app.gd": APP_SOURCE, "other.gd": SECOND_SOURCE}
    )
    plan, _, cache_path = _prepare(project)
    data = _read_cache(cache_path)
    assert len(data["files"]) == 2
    data["files"] = data["files"][:1]
    cache_path.write_text(json.dumps(data), encoding="utf-8")

    _, status, _ = _prepare(project, plan=plan)

    assert status.hit is False
    assert "incomplete" in status.reason
    assert len(_read_cache(cache_path)["files"]) == 2


def test_instrumented_cache_rebuilds_empty_instrumented_entry(tmp_path):
    project, _ = _make_project(tmp_path)
    plan, _, cache_path = _prepare(project)
    data = _read_cache(cache_path)
    data["files"][0]["instrumented"] = ""
    cache_path.write_text(json.dumps(data), encoding="utf-8")

    _, status, _ = _prepare(project, plan=plan)

    assert status.hit is False
    assert "incomplete" in status.reason
    assert _read_cache(cache_path)["files"][0]["instrumented"]


def test_instrumented_cache_write_failure_fails_open(tmp_path, monkeypatch):
    project, _ = _make_project(tmp_path)
    plan = generate_plan(str(project))
    plan_path = project / ".gd-tools" / "coverage" / "plan.json"
    plan_path.parent.mkdir(parents=True)
    write_plan_json(plan, str(plan_path))

    def _raise(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(plan_generator, "atomic_write_text", _raise)

    status = prepare_instrumented_cache(
        plan,
        project,
        plan_path,
        addon_version=ADDON_VERSION,
        godot_version=GODOT_VERSION,
    )

    assert status.hit is False
    assert "failed open" in status.reason
    assert not instrumented_cache_path(plan_path).exists()


def test_instrumented_cache_no_cache_bypass_rebuilds(tmp_path):
    project, _ = _make_project(tmp_path)
    plan, _, cache_path = _prepare(project)
    data = _read_cache(cache_path)
    data["files"][0]["instrumented"] = "poisoned"
    cache_path.write_text(json.dumps(data), encoding="utf-8")

    _, status, _ = _prepare(project, plan=plan, use_cache=False)

    assert status.hit is False
    assert "disabled" in status.reason
    assert (
        "GdToolsNativeCoverage.hit"
        in _read_cache(cache_path)["files"][0]["instrumented"]
    )


def test_prepare_coverage_writes_instrumented_cache_with_versions(tmp_path):
    project, _ = _make_project(tmp_path)
    config = _config()

    settings, output_dir = _prepare_coverage(
        config,
        project,
        coverage=True,
        no_cache=False,
        godot_version=GODOT_VERSION,
    )

    assert settings is not None and settings.enabled
    assert output_dir == project / ".gd-tools" / "coverage"
    cache_path = output_dir / INSTRUMENT_CACHE_FILENAME
    data = _read_cache(cache_path)
    assert data["addon_version"] == ADDON_VERSION
    assert data["godot_version"] == GODOT_VERSION
    assert data["tracker"] == NATIVE_TRACKER_NAME
    assert data["cache_version"] == INSTRUMENT_CACHE_VERSION


def test_prepare_coverage_no_cache_bypasses_and_rebuilds_cache(tmp_path):
    project, _ = _make_project(tmp_path)
    config = _config()
    _prepare_coverage(
        config,
        project,
        coverage=True,
        no_cache=False,
        godot_version=GODOT_VERSION,
    )
    cache_path = project / ".gd-tools" / "coverage" / INSTRUMENT_CACHE_FILENAME
    data = _read_cache(cache_path)
    data["files"][0]["instrumented"] = "poisoned"
    cache_path.write_text(json.dumps(data), encoding="utf-8")

    _prepare_coverage(
        config,
        project,
        coverage=True,
        no_cache=True,
        godot_version=GODOT_VERSION,
    )

    rebuilt = _read_cache(cache_path)
    assert "GdToolsNativeCoverage.hit(" in rebuilt["files"][0]["instrumented"]
    assert rebuilt["files"][0]["instrumented"] != "poisoned"


def test_prepare_coverage_fails_open_on_cache_error(tmp_path, monkeypatch):
    project, _ = _make_project(tmp_path)
    config = _config()

    def _raise(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(plan_generator, "prepare_instrumented_cache", _raise)

    settings, output_dir = _prepare_coverage(
        config,
        project,
        coverage=True,
        no_cache=False,
        godot_version=GODOT_VERSION,
    )

    assert settings is not None and settings.enabled
    assert output_dir == project / ".gd-tools" / "coverage"
    assert (output_dir / "plan.json").exists()


def test_shard_runs_share_the_same_instrumentation_cache(tmp_path):
    project, _ = _make_project(tmp_path)
    config = _config()
    _prepare_coverage(
        config,
        project,
        coverage=True,
        no_cache=False,
        godot_version=GODOT_VERSION,
    )
    cache_path = project / ".gd-tools" / "coverage" / INSTRUMENT_CACHE_FILENAME
    before_bytes = cache_path.read_bytes()
    before_mtime = cache_path.stat().st_mtime_ns
    time.sleep(0.01)

    settings, _ = _prepare_coverage(
        config,
        project,
        coverage=True,
        no_cache=False,
        godot_version=GODOT_VERSION,
    )

    assert settings is not None
    assert cache_path.read_bytes() == before_bytes
    assert cache_path.stat().st_mtime_ns == before_mtime


def test_instrument_source_wraps_assert_pair_and_inferred_warning(tmp_path):
    project, paths = _make_project(tmp_path, {"check.gd": ASSERT_SOURCE})
    plan = generate_plan(str(project))
    entry = plan.files[0]
    assert paths["check.gd"].exists()

    instrumented = instrument_source(ASSERT_SOURCE, entry)

    assert "GdToolsNativeCoverage.hit_bool(" in instrumented, instrumented
    true_ids = [
        point.id for point in entry.lines if point.branch_type == "assert_true"
    ]
    false_ids = [
        point.id for point in entry.lines if point.branch_type == "assert_false"
    ]
    assert len(true_ids) == 1 and len(false_ids) == 1
    assert (
        f"GdToolsNativeCoverage.hit_bool(0, {true_ids[0]}, "
        f"{false_ids[0]}, a > 0)" in instrumented
    )
    assert entry.warning_ignores, "inferred wrapped var needs annotation"
    for annotation in entry.warning_ignores:
        assert (
            f'@warning_ignore("{annotation["warning"]}")' in instrumented
        ), instrumented


def test_instrument_source_uses_requested_tracker_and_skips_short_arms():
    entry = FilePlan(
        file_id=3,
        path="res://scripts/app.gd",
        source_hash="sha256:test",
        lines=[
            LinePlan(line=1, id=1, type="statement", branch_type=None),
            LinePlan(line=2, id=2, type="branch", branch_type="and_short"),
        ],
    )
    source = "extends Node\n\tprint(1)\n"

    native = instrument_source(source, entry, PLAYTEST_TRACKER_NAME)

    assert "GdToolsCoverage.hit(3, 1)" in native
    assert "GdToolsNativeCoverage" not in native
    assert "hit(3, 2)" not in native


@pytest.mark.skipif(
    os.environ.get("GD_TOOLS_RUN_BENCHMARK") != "1",
    reason="set GD_TOOLS_RUN_BENCHMARK=1 to run instrumentation benchmarks",
)
def test_benchmark_instrumentation_cache_hit_vs_rebuild(tmp_path, capsys):
    """Record Python precompute cost: cold rebuild vs warm cache hit."""
    sources = {
        f"file_{index:02d}.gd": (
            "extends Node\n\n\n"
            f"func f_{index}(a: int, cond: bool) -> int:\n"
            "\tif a > 0:\n"
            f"\t\treturn {index} if cond else {index + 1}\n"
            "\treturn 0\n"
        )
        for index in range(40)
    }
    project, _ = _make_project(tmp_path, sources)
    plan_path = project / ".gd-tools" / "coverage" / "plan.json"
    plan_path.parent.mkdir(parents=True)
    plan = generate_plan(str(project))
    write_plan_json(plan, str(plan_path))

    cold_start = time.perf_counter()
    cold = prepare_instrumented_cache(
        plan,
        project,
        plan_path,
        addon_version=ADDON_VERSION,
        godot_version=GODOT_VERSION,
        use_cache=False,
    )
    cold_seconds = time.perf_counter() - cold_start
    warm_start = time.perf_counter()
    warm = prepare_instrumented_cache(
        plan,
        project,
        plan_path,
        addon_version=ADDON_VERSION,
        godot_version=GODOT_VERSION,
    )
    warm_seconds = time.perf_counter() - warm_start

    print(
        "INSTRUMENTATION_BENCHMARK "
        + json.dumps(
            {
                "files": len(plan.files),
                "cold_seconds": round(cold_seconds, 6),
                "warm_seconds": round(warm_seconds, 6),
                "speedup": round(cold_seconds / max(warm_seconds, 1e-9), 2),
                "cold_hit": cold.hit,
                "warm_hit": warm.hit,
            }
        )
    )
    assert warm.hit is True
    # Timing is reported as evidence only; under load the warm path can appear
    # slower than a cold rebuild without indicating a cache failure.


def test_res_to_fs_path_handles_plain_relative_paths(tmp_path):
    assert plan_generator._res_to_fs_path(tmp_path, "res://scripts/app.gd") == (
        tmp_path / "scripts" / "app.gd"
    )
    assert plan_generator._res_to_fs_path(tmp_path, "scripts/app.gd") == (
        tmp_path / "scripts" / "app.gd"
    )


def test_gd_detect_body_indent_without_body_falls_back_to_header_indent():
    assert plan_generator._gd_detect_body_indent(["if x:", "   "], 0) == "\t"


def test_gd_find_header_end_handles_escapes_strings_and_continuations():
    find = plan_generator._gd_find_header_end

    assert find(["if x:"], -1) == -1
    assert find(["if x:"], 1) == -1
    triple = ['if call("""open\\"still open', 'closed"""):']
    assert find(triple, 0) == 1
    single = ["if call(\"a\\\"b\") and 'c\\'d': # comment"]
    assert find(single, 0) == 0
    comment = ["if call( # trailing", "x):"]
    assert find(comment, 0) == 1
    continuation = ["if call(x) \\", "and y:"]
    assert find(continuation, 0) == 1
    assert find(['var x = "unterminated'], 0) == -1
    assert find(['if call("unterminated'], 0) == -1


def test_gd_offset_helpers_and_wrap_span_edge_cases():
    offsets = [0, 2, 4]
    offset_from = plan_generator._gd_offset_from_offsets
    assert offset_from(5, offsets, 0, 1) == -1
    assert offset_from(5, offsets, 4, 1) == -1
    assert offset_from(5, offsets, 1, 0) == -1
    assert offset_from(3, offsets, 3, 1) == -1
    assert offset_from(5, offsets, 3, 2) == 5
    assert plan_generator._gd_offset_of("abc", 1, 1) == 0

    spans = [
        {"start": 5, "end": 8, "kind": "ret", "id": 1},
        {"start": 0, "end": 6, "kind": "ret", "id": 2},
        {"start": 20, "end": 21, "kind": "ret", "id": 3},
    ]
    wrapped = plan_generator._gd_wrap_spans(
        "abcdefghij", 1, spans, 0, 0, 10, "T"
    )
    assert wrapped == "abcdeT.hit_ret(1, 1, fgh)ij"


def test_gd_wrap_expression_operands_skips_invalid_and_unpaired_spans():
    source = "if cond:\n\treturn 1\n"
    lines = [
        LinePlan(
            line=1,
            id=1,
            type="branch",
            branch_type="ternary_true",
            operand_span=(0, 1, 1, 1),
        ),
        LinePlan(
            line=1,
            id=2,
            type="branch",
            branch_type="assert_true",
            operand_span=(1, 1, 1, 5),
        ),
        LinePlan(
            line=1,
            id=3,
            type="branch",
            branch_type="assert_true",
            operand_span=(9, 1, 9, 5),
        ),
        LinePlan(
            line=1,
            id=4,
            type="branch",
            branch_type="assert_false",
            operand_span=(9, 1, 9, 5),
        ),
    ]

    result = plan_generator._gd_wrap_expression_operands(source, 1, lines, "T")

    assert result == source


def test_inject_trackers_py_ignores_invalid_metadata_and_missing_header_body():
    source = "extends Node\nif x:\n\tprint(1)\n"
    lines = [
        LinePlan(line=0, id=0, type="statement"),
        LinePlan(line=3, id=1, type="branch", branch_type="if_true"),
    ]
    warnings = [
        {"line": 0, "warning": "UNUSED_VARIABLE"},
        {"line": 2, "warning": ""},
        {"line": 3, "warning": "UNUSED_VARIABLE"},
    ]

    result = plan_generator._inject_trackers_py(source, 0, lines, warnings)

    assert '@warning_ignore("UNUSED_VARIABLE") print(1)' in result
    assert "GdToolsNativeCoverage.hit(0, 1)" in result


def test_build_instrumented_cache_skips_unreadable_and_non_utf8_sources(
    tmp_path,
):
    (tmp_path / "bad.gd").write_bytes(b"\xff\xfe\x00")
    plan = plan_generator.CoveragePlan(
        version=plan_generator.PLAN_VERSION,
        generated_by="test",
        files=[
            FilePlan(
                file_id=0,
                path="res://missing.gd",
                source_hash="sha256:missing",
            ),
            FilePlan(
                file_id=1,
                path="res://bad.gd",
                source_hash="sha256:bad",
            ),
        ],
    )

    payload = plan_generator.build_instrumented_cache(
        plan, tmp_path, addon_version="1.0.0", godot_version="4.5.1"
    )

    assert payload["files"] == []


def test_instrumented_cache_miss_reason_rejects_malformed_cache_shapes(
    tmp_path,
):
    project, paths = _make_project(
        tmp_path, {"app.gd": APP_SOURCE, "other.gd": SECOND_SOURCE}
    )
    plan, _, cache_path = _prepare(project)
    original = _read_cache(cache_path)
    miss_reason = plan_generator._instrumented_cache_miss_reason

    def reason_for(data):
        cache_path.write_text(json.dumps(data), encoding="utf-8")
        return miss_reason(
            cache_path,
            plan,
            project,
            addon_version=ADDON_VERSION,
            godot_version=GODOT_VERSION,
            tracker_name=NATIVE_TRACKER_NAME,
        )

    cache_path.write_text("[]", encoding="utf-8")
    assert "corrupt" in miss_reason(
        cache_path,
        plan,
        project,
        addon_version=ADDON_VERSION,
        godot_version=GODOT_VERSION,
        tracker_name=NATIVE_TRACKER_NAME,
    )

    data = json.loads(json.dumps(original))
    data["cache_version"] = -1
    assert "cache_version" in reason_for(data)

    data = json.loads(json.dumps(original))
    data["files"][1]["file_id"] = data["files"][0]["file_id"]
    assert "incomplete" in reason_for(data)

    data = json.loads(json.dumps(original))
    data["files"][1]["file_id"] = 99
    assert "incomplete" in reason_for(data)

    data = json.loads(json.dumps(original))
    app_entry = next(
        entry for entry in data["files"] if entry["path"].endswith("app.gd")
    )
    app_entry["path"] = "res://scripts/other.gd"
    assert "stale for source" in reason_for(data)

    data = json.loads(json.dumps(original))
    data["files"][0]["raw_sha256"] = ""
    assert "incomplete" in reason_for(data)

    cache_path.write_text(json.dumps(original), encoding="utf-8")
    paths["other.gd"].unlink()
    assert "stale for source" in miss_reason(
        cache_path,
        plan,
        project,
        addon_version=ADDON_VERSION,
        godot_version=GODOT_VERSION,
        tracker_name=NATIVE_TRACKER_NAME,
    )
