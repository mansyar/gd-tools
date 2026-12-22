"""Coverage hot-path benchmarks: flat hit tables and linear injection.

Measures the Phase 4 hot paths in a real Godot process against the
pre-Phase-4 algorithms embedded in the probe:

- the hit loop: a flat ``Array[PackedInt64Array]`` table versus the old
  nested ``Dictionary`` lookup (FR-8); and
- the instrumentation stage: precomputed line offsets with a linear source
  builder versus split-based ``_offset_of``, quadratic string concatenation
  and ``PackedStringArray.insert()`` (FR-9).

The probe compares both new outputs to the Python reference instrumentation
so the timing comparison is never vacuous. Fixture sizes are deterministic:
the synthetic source has 36 functions (about 758 lines) with 12 statements
each, the hit loop records 100,000 hits across 1,000 lines, hit timing uses
the median of 5 rounds, and instrumentation timing uses the median of 3
rounds. Both speedups are reported as evidence only; only output parity is
asserted because the track's NFR-1 records wall-clock numbers without a
wall-clock CI failure gate.
"""

import json
import statistics
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from gd_tools.coverage.plan_generator import generate_plan, instrument_source

pytestmark = [pytest.mark.slow, pytest.mark.usefixtures("godot_bin")]

_SRC_DIR = Path(__file__).resolve().parents[2] / "src"
_COVERAGE_CORE = (
    _SRC_DIR / "gd_tools" / "addons" / "gd-tools-coverage" / "coverage_core.gd"
)
_PROJECT_FILE = (
    "[application]\n"
    'config/name="coverage-hot-paths-benchmark"\n'
    "\n"
    "[rendering]\n"
    'renderer/rendering_method="gl_compatibility"\n'
)
_MARKER = "COVERAGE_HOT_PATHS_JSON:"
_ROUNDS = 5
_INSTRUMENT_ROUNDS = 3
_HIT_ITERATIONS = 100000
_HIT_LINES = 1000


def _synthetic_source(function_count: int = 36) -> str:
    """Build a valid GDScript fixture with statements and ternaries."""
    chunks = ["extends Node\n"]
    for func_index in range(function_count):
        chunks.append(f"\n\nfunc bench_{func_index}(cond: bool) -> int:\n")
        chunks.append(f"\tvar total_{func_index}: int = 0\n")
        for statement_index in range(12):
            if statement_index % 3 == 0:
                chunks.append(
                    f"\tvar value_{statement_index} = "
                    f"{statement_index + 1} if cond else {statement_index + 2}\n"
                )
                chunks.append(
                    f"\ttotal_{func_index} += value_{statement_index}\n"
                )
            else:
                chunks.append(
                    f"\ttotal_{func_index} += "
                    f"{func_index + statement_index}\n"
                )
        chunks.append(f"\treturn total_{func_index}\n")
    return "".join(chunks)


_PROBE = r"""extends SceneTree

const CORE = preload("res://coverage_core.gd")
const HIT_ITERATIONS := __HIT_ITERATIONS__
const HIT_LINES := __HIT_LINES__


static func legacy_record_hit(hits: Dictionary, file_id: int, line_id: int) -> void:
	if not hits.has(file_id):
		hits[file_id] = {}
	if not hits[file_id].has(line_id):
		hits[file_id][line_id] = 0
	hits[file_id][line_id] += 1


static func legacy_offset_of(source: String, line: int, col: int) -> int:
	var source_lines := source.split("\n")
	if line < 1 or line > source_lines.size() or col < 1:
		return -1
	var offset := 0
	for i in range(line - 1):
		offset += source_lines[i].length() + 1
	var target := offset + (col - 1)
	if target > source.length():
		return -1
	return target


static func legacy_wrap_spans(
		source: String,
		file_id: int,
		spans: Array,
		index: int,
		from: int,
		to: int,
		tracker_name: String
) -> String:
	var result := ""
	var cursor := from
	var i := index
	while i < spans.size():
		var span: Dictionary = spans[i]
		var start := int(span["start"])
		var end := int(span["end"])
		if start >= to or end > to:
			break
		if start < cursor:
			i += 1
			continue
		var children: Array = []
		var j := i + 1
		while j < spans.size() and int(spans[j]["end"]) <= end:
			children.append(spans[j])
			j += 1
		result += source.substr(cursor, start - cursor)
		var operand := legacy_wrap_spans(
			source, file_id, children, 0, start, end, tracker_name
		)
		if str(span.get("kind", "ret")) == "bool":
			result += "%s.hit_bool(%d, %d, %d, %s)" % [
				tracker_name,
				file_id,
				int(span["true_id"]),
				int(span["false_id"]),
				operand,
			]
		else:
			result += "%s.hit_ret(%d, %d, %s)" % [
				tracker_name,
				file_id,
				int(span["id"]),
				operand,
			]
		cursor = end
		i = j
	result += source.substr(cursor, to - cursor)
	return result


static func legacy_wrap_expression_operands(
		source: String, file_id: int, lines: Array, tracker_name: String
) -> String:
	var spans: Array = []
	var assert_pairs: Dictionary = {}
	for entry in lines:
		var branch_type := str(entry.get("branch_type", ""))
		var span: Variant = entry.get("operand_span")
		if span == null:
			continue
		if branch_type == "assert_true" or branch_type == "assert_false":
			var key := str(span)
			if not assert_pairs.has(key):
				assert_pairs[key] = {
					"span": span,
					"assert_true": -1,
					"assert_false": -1,
				}
			assert_pairs[key][branch_type] = int(entry["id"])
			continue
		var start := legacy_offset_of(source, int(span[0]), int(span[1]))
		var end := legacy_offset_of(source, int(span[2]), int(span[3]))
		if start < 0 or end < 0 or start >= end or end > source.length():
			continue
		spans.append({
			"start": start,
			"end": end,
			"kind": "ret",
			"id": int(entry["id"]),
		})
	for key in assert_pairs:
		var pair: Dictionary = assert_pairs[key]
		if int(pair["assert_true"]) < 0 or int(pair["assert_false"]) < 0:
			continue
		var span: Array = pair["span"]
		var start := legacy_offset_of(source, int(span[0]), int(span[1]))
		var end := legacy_offset_of(source, int(span[2]), int(span[3]))
		if start < 0 or end < 0 or start >= end or end > source.length():
			continue
		spans.append({
			"start": start,
			"end": end,
			"kind": "bool",
			"true_id": int(pair["assert_true"]),
			"false_id": int(pair["assert_false"]),
		})
	if spans.is_empty():
		return source
	spans.sort_custom(func(a, b):
		if int(a["start"]) != int(b["start"]):
			return int(a["start"]) < int(b["start"])
		return int(a["end"]) > int(b["end"])
	)
	return legacy_wrap_spans(
		source, file_id, spans, 0, 0, source.length(), tracker_name
	)


static func legacy_inject_trackers(
		source: String,
		file_id: int,
		lines: Array,
		warning_ignores: Array,
		tracker_name: String
) -> String:
	var wrapped := legacy_wrap_expression_operands(
		source, file_id, lines, tracker_name
	)
	var source_lines: PackedStringArray = wrapped.split("\n")
	for annotation in warning_ignores:
		var target_index := int(annotation.get("line", 0)) - 1
		var warning := str(annotation.get("warning", ""))
		if target_index < 0 or target_index >= source_lines.size():
			continue
		if warning.is_empty():
			continue
		var indent := CORE._extract_indent(source_lines[target_index])
		var line := source_lines[target_index]
		source_lines[target_index] = (
			indent
			+ '@warning_ignore("%s") ' % warning
			+ line.substr(indent.length())
		)
	var entries: Array = lines.duplicate()
	entries.sort_custom(func(a, b): return int(a["line"]) > int(b["line"]))
	for entry in entries:
		if entry.get("operand_span") != null:
			continue
		if str(entry.get("branch_type", "")).ends_with("_short"):
			continue
		var target_index := int(entry["line"]) - 1
		if target_index < 0 or target_index >= source_lines.size():
			continue
		var branch_type = str(entry.get("branch_type", ""))
		var insert_index := target_index
		var pattern_index := -1
		if branch_type in ["match_case", "if_false", "elif_true", "if_true", "loop_body"]:
			var header_end := CORE._find_header_end(source_lines, target_index)
			pattern_index = target_index
			if header_end >= 0:
				pattern_index = header_end
				insert_index = header_end + 1
			else:
				insert_index = target_index + 1
		var indent := ""
		if pattern_index >= 0:
			indent = CORE._detect_body_indent(source_lines, pattern_index)
		elif insert_index >= 0 and insert_index < source_lines.size():
			indent = CORE._extract_indent(source_lines[insert_index])
		if indent.is_empty():
			indent = CORE._extract_indent(source_lines[target_index])
		var tracker := "%s%s.hit(%d, %d)" % [
			indent,
			tracker_name,
			file_id,
			int(entry["id"]),
		]
		source_lines.insert(insert_index, tracker)
	return "\n".join(source_lines)


func _initialize() -> void:
	var item: Dictionary = JSON.parse_string(
		FileAccess.get_file_as_string("res://bench_input.json")
	)
	var source: String = item["source"]
	var lines: Array = item["lines"]
	var ignores: Array = item["warning_ignores"]
	var expected: String = item["expected"]

	var warm_flat: Array[PackedInt64Array] = []
	var warm_legacy: Dictionary = {}
	for i in range(2000):
		CORE.record_hit(warm_flat, i % 4, i % 9)
		legacy_record_hit(warm_legacy, i % 4, i % 9)

	var flat_times: Array = []
	var legacy_times: Array = []
	for round_index in range(__ROUNDS__):
		var flat: Array[PackedInt64Array] = []
		var started := Time.get_ticks_usec()
		for i in range(HIT_ITERATIONS):
			CORE.record_hit(flat, i % 4, i % HIT_LINES)
		flat_times.append(Time.get_ticks_usec() - started)
		var legacy: Dictionary = {}
		started = Time.get_ticks_usec()
		for i in range(HIT_ITERATIONS):
			legacy_record_hit(legacy, i % 4, i % HIT_LINES)
		legacy_times.append(Time.get_ticks_usec() - started)

	var new_inject_times: Array = []
	var legacy_inject_times: Array = []
	var new_output := ""
	var legacy_output := ""
	for round_index in range(__INSTRUMENT_ROUNDS__):
		var started := Time.get_ticks_usec()
		new_output = CORE._inject_trackers(
			source, 0, lines, ignores, "GdToolsNativeCoverage"
		)
		new_inject_times.append(Time.get_ticks_usec() - started)
		started = Time.get_ticks_usec()
		legacy_output = legacy_inject_trackers(
			source, 0, lines, ignores, "GdToolsNativeCoverage"
		)
		legacy_inject_times.append(Time.get_ticks_usec() - started)

	var payload := {
		"flat_times_usec": flat_times,
		"legacy_times_usec": legacy_times,
		"new_inject_times_usec": new_inject_times,
		"legacy_inject_times_usec": legacy_inject_times,
		"new_matches": new_output == expected,
		"legacy_matches": legacy_output == expected,
		"source_lines": source.split("\n").size(),
		"plan_points": lines.size(),
	}
	print("__MARKER__" + JSON.stringify(payload))
	quit(0)
"""


def _line_payload(line) -> dict:
    return {
        "line": line.line,
        "id": line.id,
        "type": line.type,
        "branch_type": line.branch_type,
        "operand_span": list(line.operand_span) if line.operand_span else None,
    }


def _run_probe(project: Path, godot_bin: str) -> dict:
    probe = (
        _PROBE.replace("__HIT_ITERATIONS__", str(_HIT_ITERATIONS))
        .replace("__HIT_LINES__", str(_HIT_LINES))
        .replace("__ROUNDS__", str(_ROUNDS))
        .replace("__INSTRUMENT_ROUNDS__", str(_INSTRUMENT_ROUNDS))
        .replace("__MARKER__", _MARKER)
    )
    (project / "probe.gd").write_text(probe, encoding="utf-8")
    result = subprocess.run(
        [
            godot_bin,
            "--headless",
            "--path",
            str(project),
            "--script",
            "res://probe.gd",
        ],
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    output = result.stdout + result.stderr
    for line in reversed(output.splitlines()):
        if line.startswith(_MARKER):
            return json.loads(line[len(_MARKER) :])
    raise AssertionError(f"hot-path probe emitted no payload:\n{output}")


def _median(values: list[int]) -> float:
    return float(statistics.median(values))


def test_coverage_hot_paths_beat_legacy_baseline(
    tmp_path, godot_bin, record_property
):
    """Flat hits and linear injection beat the legacy algorithms."""
    project = tmp_path / "hot-paths"
    project.mkdir()
    (project / "project.godot").write_text(_PROJECT_FILE, encoding="utf-8")
    source = _synthetic_source()
    (project / "bench_subject.gd").write_text(source, encoding="utf-8")
    (project / "coverage_core.gd").write_text(
        _COVERAGE_CORE.read_text(encoding="utf-8"), encoding="utf-8"
    )
    plan = generate_plan(str(project))
    entry = next(
        f for f in plan.files if Path(f.path).name == "bench_subject.gd"
    )
    expected = instrument_source(source, replace(entry, file_id=0))
    payload = {
        "source": source,
        "lines": [_line_payload(line) for line in entry.lines],
        "warning_ignores": entry.warning_ignores,
        "expected": expected,
    }
    (project / "bench_input.json").write_text(
        json.dumps(payload), encoding="utf-8"
    )

    result = _run_probe(project, godot_bin)

    assert result["new_matches"] is True
    assert result["legacy_matches"] is True
    assert result["plan_points"] > 0

    flat_median = _median(result["flat_times_usec"])
    legacy_median = _median(result["legacy_times_usec"])
    new_inject_median = _median(result["new_inject_times_usec"])
    legacy_inject_median = _median(result["legacy_inject_times_usec"])
    hit_speedup = legacy_median / flat_median if flat_median else float("inf")
    inject_speedup = (
        legacy_inject_median / new_inject_median
        if new_inject_median
        else float("inf")
    )
    metrics = {
        "hit_iterations": _HIT_ITERATIONS,
        "hit_lines": _HIT_LINES,
        "flat_hit_median_usec": flat_median,
        "legacy_hit_median_usec": legacy_median,
        "hit_speedup": hit_speedup,
        "new_inject_median_usec": new_inject_median,
        "legacy_inject_median_usec": legacy_inject_median,
        "inject_speedup": inject_speedup,
        "source_lines": result["source_lines"],
        "plan_points": result["plan_points"],
    }
    for name, value in metrics.items():
        record_property(name, value)
    print("coverage hot paths benchmark:", json.dumps(metrics, sort_keys=True))

    # Output parity above is the deterministic gate. Timing comparisons are
    # evidence only: under load a slower-but-correct result must not fail CI.
