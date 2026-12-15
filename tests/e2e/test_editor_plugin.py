"""Headless Godot E2E tests for the bundled gd-tools editor plugin.

Drives the real ``coverage_overlay.gd`` and ``dock.gd`` scripts under a
headless Godot 4.5+ runtime via a ``SceneTree`` probe. The probe loads the
deployed addon scripts and invokes their pure helpers, writing results to
JSON that these tests assert against. This complements the Python port
unit tests by exercising the actual GDScript the editor runs.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from gd_tools.file_discovery import discover_gd_files

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.usefixtures("godot_bin"),
]

REPO_ROOT = Path(__file__).resolve().parents[2]
ADDON_SOURCE = REPO_ROOT / "src" / "gd_tools" / "addons" / "gd-tools-editor"

# A schema-v10 artifact set: statement/branch/site points share lines,
# one branch is uncovered, one line is excluded, and one line is untouched.
PLAN = {
    "version": 10,
    "files": [
        {
            "file_id": 1,
            "path": "res://subject.gd",
            "excluded_lines": [9],
            "lines": [
                {"line": 2, "id": 100, "type": "statement"},
                {"line": 3, "id": 101, "type": "branch"},
                {"line": 3, "id": 102, "type": "branch"},
                {"line": 4, "id": 103, "type": "site"},
                {"line": 6, "id": 104, "type": "statement"},
            ],
        }
    ],
}
COVERAGE = {
    "version": 10,
    "files": [
        {
            "file_id": 1,
            "hits": {"100": 2, "101": 3, "102": 0, "103": 5, "104": 0},
        }
    ],
}
ARTIFACTS_INDEX = {
    "status": "ok",
    "suites": [
        {"result": "res://.gd-tools/artifacts/run-1/suite.json"},
    ],
}
SUITE_RESULT = {
    "tests": [
        {
            "suite": "S",
            "name": "a",
            "status": "passed",
            "duration_seconds": 0.1,
        },
        {
            "suite": "S",
            "name": "b",
            "status": "failed",
            "message": "boom",
            "duration_seconds": 0.2,
        },
        {
            "suite": "S",
            "name": "c",
            "status": "skipped",
            "duration_seconds": 0.0,
        },
    ]
}

# Phase 1 fixtures: a multi-suite artifact set kept outside .gd-tools/artifacts
# so it cannot become the "latest" index for the earlier stale/fresh checks.
TREE_ARTIFACTS_INDEX = {
    "status": "failed",
    "suites": [
        {
            "suite": "MathSuite",
            "script": "res://test/test_math.gd",
            "result": "res://tree-fixtures/math.json",
        },
        {
            "suite": "StringSuite",
            "script": "res://test/test_string.gd",
            "result": "res://tree-fixtures/string.json",
        },
    ],
}
TREE_MATH_RESULT = {
    "suite": "MathSuite",
    "path": "res://test/test_math.gd",
    "tests": [
        {
            "suite": "MathSuite",
            "name": "test_add",
            "status": "passed",
            "duration_seconds": 0.1,
        },
        {
            "suite": "MathSuite",
            "name": "test_divide",
            "status": "failed",
            "message": "res://test/test_math.gd:42 - expected 2 but got 3",
            "duration_seconds": 0.25,
        },
        {
            "suite": "MathSuite",
            "name": "test_item[beta]",
            "status": "error",
            "message": "assertion failed",
            "diagnostics": {
                "file": "res://test/test_math.gd",
                "line": 17,
            },
            "duration_seconds": 0.05,
        },
    ],
}
TREE_STRING_RESULT = {
    "suite": "StringSuite",
    "path": "res://test/test_string.gd",
    "tests": [
        {
            "suite": "StringSuite",
            "name": "test_trim",
            "status": "skipped",
            "duration_seconds": 0.0,
        },
    ],
}
MATH_SCRIPT = (
    "extends Node\n\n"
    "func test_add():\n\tpass\n\n"
    "func test_divide():\n\tassert(true)\n\n"
    "func test_item(param):\n\tassert(true)\n"
)

# F2 real-shape native artifacts: the index carries "manifest" but no
# "script", the suite result carries no "path", and the suite script lives in
# the per-suite manifest (NativeManifest.suites[0].path).
REAL_ARTIFACTS_INDEX = {
    "status": "failed",
    "suites": [
        {
            "suite": "RealSuite",
            "manifest": "res://real-fixtures/suite.manifest.json",
            "result": "res://real-fixtures/suite.result.json",
            "events": "res://real-fixtures/suite.events.ndjson",
            "log": "res://real-fixtures/suite.log",
        },
    ],
}
REAL_SUITE_MANIFEST = {
    "protocol_version": 4,
    "project_root": ".",
    "runtime": "native",
    "suites": [
        {"name": "RealSuite", "path": "res://test/test_math.gd", "tests": []},
    ],
    "coverage": {},
}
REAL_SUITE_RESULT = {
    "suite": "RealSuite",
    "tests": [
        {
            "suite": "RealSuite",
            "name": "test_divide",
            "status": "failed",
            "message": "res://test/test_math.gd:42 - expected 2 but got 3",
            "duration_seconds": 0.2,
        },
        {
            "suite": "RealSuite",
            "name": "test_item[beta]",
            "status": "failed",
            "message": "assertion failed",
            "duration_seconds": 0.05,
        },
    ],
}
REAL_PREFLIGHT_RESULT = {
    "protocol_version": 4,
    "status": "ok",
    "suites": [
        {"name": "RealSuite", "path": "res://test/test_math.gd", "tests": []},
    ],
    "error": None,
}

PROBE_GDSCRIPT = """extends SceneTree
## Headless probe for the bundled gd-tools editor plugin.
## Loads the deployed addon scripts and exercises their pure helpers.
## Results are written to res://editor_plugin_probe_out.json.

const ADDON := "res://addons/gd-tools-editor/"
const COVERAGE_DIR := "res://.gd-tools/coverage"

var _out: Dictionary = {}


func _initialize() -> void:
\tvar overlay_script = load(ADDON + "coverage_overlay.gd")
\tvar dock_script = load(ADDON + "dock.gd")
\tvar overlay = overlay_script.new()
\tvar dock = dock_script.new()

\t# AC-1: heatmap status aggregation and reporter-parity summary.
\tvar plan: Dictionary = _read_json(COVERAGE_DIR + "/plan.json")
\tvar data: Dictionary = _read_json(COVERAGE_DIR + "/coverage.json")
\tvar file_plan: Dictionary = (plan.get("files", []) as Array)[0]
\tvar hits: Dictionary = (data.get("files", []) as Array)[0].get("hits", {})
\t_out["statuses"] = overlay._statuses_for_file(file_plan, hits)
\t_out["json_id_keys"] = [
\t\toverlay._json_id_key(0.0),
\t\toverlay._json_id_key("5"),
\t\toverlay._json_id_key(7),
\t]
\tvar covered: Color = overlay._color_for("covered", false)
\tvar stale: Color = overlay._color_for("covered", true)
\t_out["covered_alpha"] = covered.a
\t_out["stale_alpha"] = stale.a
\t_out["excluded_alpha"] = overlay._color_for("excluded", false).a
\t_out["loaded_paths"] = (overlay.load_coverage() as Dictionary).keys()
\t_out["overlay_coverage_dir"] = overlay._coverage_dir()

\t# AC-2: bounded pipe drainage, diagnostics, and BBCode escaping.
\tvar lines_file = FileAccess.open("res://pipe_lines.txt", FileAccess.READ)
\toverlay.clear()  # Bounds-safe with no painted lines.
\tdock._append_available_lines(lines_file, "stdout")
\t_out["first_drain_lines"] = _line_count(str(dock._captured_output))
\tdock._append_available_lines(lines_file, "stdout")
\t_out["second_drain_lines"] = _line_count(str(dock._captured_output))
\t# At EOF get_error() is non-OK, so an unbounded final drain adds nothing.
\tdock._append_available_lines(lines_file, "stdout", -1)
\t_out["third_drain_lines"] = _line_count(str(dock._captured_output))
\tlines_file.close()
\t# Blank lines are legitimate output: only get_error() ends a drain (F1).
\tvar blank_file = FileAccess.open("res://pipe_blank.txt", FileAccess.READ)
\tvar saved_output := str(dock._captured_output)
\tdock._captured_output = ""
\tdock._append_available_lines(blank_file, "stdout", -1)
\t_out["blank_lines"] = str(dock._captured_output)
\tdock._captured_output = saved_output
\tblank_file.close()
\t# N1: a final line with no trailing newline is kept and flushed.
\tvar tail_file = FileAccess.open("res://pipe_tail.txt", FileAccess.READ)
\tdock._captured_output = ""
\tdock._stream_partials = {"stdout": "", "stderr": ""}
\tdock._append_available_lines(tail_file, "stdout", -1)
\t_out["tail_pending"] = str(dock._stream_partials["stdout"])
\tdock._flush_stream_partials()
\t_out["tail_flushed"] = str(dock._captured_output)
\ttail_file.close()
\tdock._captured_output = saved_output
\tdock._stream_partials = {"stdout": "", "stderr": ""}
\t_out["diagnostics"] = dock._format_diagnostics(
\t\t{
\t\t\t"status": "error",
\t\t\t"preflight": {"result": "res://preflight.json"},
\t\t\t"omitted": [1, 2],
\t\t\t"suites": [{"fail_fast": "skipped"}],
\t\t},
\t\t3,
\t)
\t# [lb] is RichTextLabel's literal bracket escape and round-trips through
\t# get_parsed_text(); a backslash escape does not (F2).
\tvar escaped: String = dock._escape_bbcode("Array[int] [b]x[/b]")
\t_out["bbcode"] = escaped
\tvar rtl := RichTextLabel.new()
\trtl.bbcode_enabled = true
\trtl.text = escaped
\t_out["bbcode_parsed"] = rtl.get_parsed_text()
\trtl.text = dock._escape_bbcode("[color=red]red[/color]")
\t_out["bbcode_color_parsed"] = rtl.get_parsed_text()
\trtl.free()

\t# AC-3: CLI resolution helpers.
\t_out["found_cli"] = dock._find_on_path()
\t_out["dock_coverage_dir"] = dock._coverage_dir()

\t# AC-4: staleness, artifact freshness, and Stop/stale indicators.
\toverlay._data_modified_time = 1
\t_out["stale_path"] = overlay.is_stale("res://subject.gd")
\tvar resource = load("res://subject.gd")
\t_out["stale_for_resource"] = overlay.is_stale_for_resource(resource)
\tvar label = Label.new()
\tdock._stale_label = label
\tdock.set_stale_indicator(true)
\t_out["stale_banner_visible"] = label.visible
\t_out["stale_banner_text"] = label.text
\tdock.set_stale_indicator(false)
\t_out["stale_banner_cleared"] = not label.visible
\tdock.terminate_running_process()
\t_out["run_cancelled"] = dock._run_cancelled
\tvar index_path := "res://.gd-tools/artifacts/run-1/artifacts.json"
\tvar index: Dictionary = _read_json(index_path)
\t_out["test_summary"] = dock._read_test_summary(index, index_path)
\tdock._launch_index_path = ""
\t_out["artifacts_fresh_new"] = dock._artifacts_are_fresh()
\tdock._launch_index_path = index_path
\tdock._launch_index_mtime = 9999999999
\t_out["artifacts_fresh_old"] = dock._artifacts_are_fresh()
\tdock._launch_coverage_mtime = 0
\t_out["coverage_fresh_new"] = dock._coverage_is_fresh()
\tdock._launch_coverage_mtime = 9999999999
\t_out["coverage_fresh_old"] = dock._coverage_is_fresh()

\t# R1 F3/F6: a fresh "failed" run must render results despite exit 1.
\tvar run_button := Button.new()
\tvar coverage_button := Button.new()
\tvar stop_button := Button.new()
\tvar status_label := Label.new()
\tvar results_label := RichTextLabel.new()
\tdock._run_button = run_button
\tdock._coverage_button = coverage_button
\tdock._stop_button = stop_button
\tdock._status_label = status_label
\tdock._results_label = results_label
\tvar failed_index_path := "res://.gd-tools/artifacts/run-1/artifacts.json"
\tvar failed_index: Dictionary = _read_json(failed_index_path)
\tfailed_index["status"] = "failed"
\t_write_json_gd(failed_index_path, failed_index)
\tdock._launch_index_path = failed_index_path
\tdock._launch_index_mtime = 0
\tdock._launch_coverage_mtime = 0
\tdock._run_cancelled = false
\tdock._pending_coverage = false
\tdock._on_run_finished(1)
\t_out["failed_run_status"] = status_label.text
\t_out["failed_run_results"] = results_label.text
\t_out["failed_run_has_results"] = (
\t\t"S.b" in str(results_label.text)
\t\tand "CLI exited with code 1." in str(results_label.text)
\t)
\t_out["failed_run_no_success"] = (
\t\t"All tests passed." not in str(results_label.text)
\t)
\tvar ok_summary := {
\t\t"failed": 0,
\t\t"passed": 1,
\t\t"skipped": 0,
\t\t"duration": 0.1,
\t\t"failures": [],
\t\t"artifact_path": "res://.gd-tools/artifacts/run-1",
\t}
\tvar no_diagnostics: Array[String] = []
\tdock._render_results(ok_summary, {}, 1, no_diagnostics)
\t_out["success_gated_off"] = (
\t\t"All tests passed." not in str(results_label.text)
\t)
\tdock._render_results(ok_summary, {}, 0, no_diagnostics)
\t_out["success_gated_on"] = (
\t\t"All tests passed." in str(results_label.text)
\t)

\t# R1 F4: TOML with comments, $schema and single quotes resolves correctly.
\tvar cfg_path := "res://gd-tools.toml"
\tvar cfg_read = FileAccess.open(cfg_path, FileAccess.READ)
\tvar original_cfg: String = cfg_read.get_as_text()
\tcfg_read.close()
\tvar alt_cfg := (
\t\t'$schema = "https://json.schemastore.org/gd-tools.json"\\n'
\t\t+ "# output_dir = 'res://ignored'\\n\\n"
\t\t+ "[coverage]\\n"
\t\t+ "output_dir = 'res://custom/coverage/' # inline\\n"
\t)
\tvar cfg_write = FileAccess.open(cfg_path, FileAccess.WRITE)
\tcfg_write.store_string(alt_cfg)
\tcfg_write.close()
\t_out["alt_coverage_dir"] = dock._coverage_dir()
\t_out["alt_overlay_coverage_dir"] = overlay._coverage_dir()
\tcfg_write = FileAccess.open(cfg_path, FileAccess.WRITE)
\tcfg_write.store_string(original_cfg)
\tcfg_write.close()

\t# Phase 1 AC-1: build the Suite > Test model from artifacts.json + suite
\t# JSONs and render it into a real Tree control.
\tvar tree_index := _read_json("res://tree-fixtures/artifacts.json")
\tvar tree_results := {
\t\t"res://tree-fixtures/math.json": _read_json(
\t\t\t"res://tree-fixtures/math.json"
\t\t),
\t\t"res://tree-fixtures/string.json": _read_json(
\t\t\t"res://tree-fixtures/string.json"
\t\t),
\t}
\tvar model: Array = dock._build_test_tree_model(tree_index, tree_results)
\t_out["tree_model"] = model
\tvar tree := Tree.new()
\tdock._tree = tree
\tdock._populate_tree(model)
\tvar suite_nodes: Array = tree.get_root().get_children()
\t_out["tree_suite_names"] = []
\t_out["tree_test_names"] = []
\t_out["tree_suite_statuses"] = []
\t_out["tree_test_statuses"] = []
\t_out["tree_meta_kinds"] = []
\tfor suite_item in suite_nodes:
\t\tvar suite_meta: Dictionary = suite_item.get_metadata(0)
\t\t_out["tree_suite_names"].append(str(suite_item.get_text(0)))
\t\t_out["tree_suite_statuses"].append(str(suite_meta.get("status", "")))
\t\tfor test_item in suite_item.get_children():
\t\t\tvar test_meta: Dictionary = test_item.get_metadata(0)
\t\t\t_out["tree_test_names"].append(str(test_item.get_text(0)))
\t\t\t_out["tree_test_statuses"].append(str(test_meta.get("status", "")))
\t\t\t_out["tree_meta_kinds"].append(str(test_meta.get("kind", "")))
\t_out["tree_selected_text"] = (
\t\tstr(tree.get_selected().get_text(0))
\t\tif tree.get_selected() != null
\t\telse ""
\t)
\t_out["tree_failure_colored"] = (
\t\tdock._first_failure_item != null
\t\tand dock._first_failure_item.get_custom_color(0) != Color(1, 1, 1)
\t)
\t# Stale/failed clearing: the tree is emptied cleanly on clear.
\tdock._clear_tree()
\t_out["tree_cleared_children"] = (
\t\t0 if tree.get_root() == null else tree.get_root().get_child_count()
\t)
\t_out["tree_cleared_first"] = dock._first_failure_item == null
\ttree.free()
\tdock._tree = null

\t# R1 F3: only a test launch clears the tree; lint/format preserve it.
\tvar preserve_tree := Tree.new()
\tdock._tree = preserve_tree
\tdock._populate_tree(model)
\t_out["tree_before_lint"] = preserve_tree.get_root().get_child_count()
\tdock._run_mode = "lint"
\tdock._snapshot_launch()
\t_out["tree_after_lint"] = (
\t\tpreserve_tree.get_root().get_child_count()
\t\tif preserve_tree.get_root() != null
\t\telse 0
\t)
\tdock._run_mode = "test"
\tdock._snapshot_launch()
\t_out["tree_after_test"] = (
\t\tpreserve_tree.get_root().get_child_count()
\t\tif preserve_tree.get_root() != null
\t\telse 0
\t)
\tpreserve_tree.free()
\tdock._tree = null
\tdock._run_mode = "test"

\t# Phase 1 AC-2: jump-target resolution without live EditorInterface.
\tvar math_source := _read_text("res://test/test_math.gd")
\t_out["jump_message_line"] = dock._parse_jump_target(
\t\t{
\t\t\t"name": "test_divide",
\t\t\t"message": "res://test/test_math.gd:42 - expected 2 but got 3",
\t\t}
\t)
\t_out["jump_diagnostic"] = dock._parse_jump_target(
\t\t{
\t\t\t"name": "test_item[beta]",
\t\t\t"message": "assertion failed",
\t\t\t"diagnostics": {"file": "res://test/test_math.gd", "line": 17},
\t\t}
\t)
\t_out["jump_fallback_parameterized"] = dock._parse_jump_target(
\t\t{"name": "test_item[beta]", "message": "no explicit location"},
\t\t"res://test/test_math.gd",
\t\tmath_source,
\t)
\t# An absolute filesystem path inside the project root normalizes to res://
\t# on both Windows and POSIX (the probe's project root is the temp dir).
\tvar absolute := ProjectSettings.globalize_path(
\t\t"res://test/test_math.gd"
\t).replace("\\\\", "/")
\t_out["jump_absolute_path"] = dock._normalize_script_path(absolute)
\t_out["jump_absolute_message"] = dock._parse_jump_target(
\t\t{"name": "test_x", "message": absolute + ":9 - failed"}
\t)
\t_out["jump_relative_path"] = dock._normalize_script_path(
\t\t"test/test_math.gd"
\t)
\t_out["method_line_parameterized"] = dock._method_line(
\t\tmath_source, "test_item[beta]"
\t)
\t_out["method_line_missing"] = dock._method_line(math_source, "test_missing")
\t# A real tree item's metadata resolves through _resolve_and_jump(false).
\tvar first_suite: Dictionary = model[0]
\tvar failed_test: Dictionary = first_suite["tests"][1]
\tvar jump_data: Dictionary = failed_test.duplicate()
\tjump_data["kind"] = "test"
\tjump_data["script"] = "res://test/test_math.gd"
\t_out["item_jump"] = dock._resolve_and_jump(jump_data, false)
\t_out["jump_none"] = dock._parse_jump_target({})

\t# R1 F5: a sibling directory sharing only the project-root prefix is
\t# outside the project and must not normalize to a res:// script.
\tvar project_root := ProjectSettings.globalize_path(
\t\t"res://"
\t).replace("\\\\", "/").trim_suffix("/")
\t_out["jump_sibling_path"] = dock._normalize_script_path(
\t\tproject_root + "-other/test.gd"
\t)

\t# R1 F2: derive suite scripts from real native artifacts. The index has
\t# "manifest" but no "script", and the result has no "path".
\tvar real_index := _read_json("res://real-fixtures/artifacts.json")
\tvar real_scripts: Dictionary = (
\t\tdock._suite_scripts_from_artifacts(real_index)
\t)
\t_out["real_suite_scripts"] = real_scripts
\tvar real_results: Dictionary = dock._load_suite_results(real_index)
\tvar real_model: Array = dock._build_test_tree_model(
\t\treal_index, real_results, real_scripts
\t)
\t_out["real_tree_model"] = real_model
\tvar real_suite_jump: Dictionary = {
\t\t"kind": "suite",
\t\t"script": real_model[0]["script"],
\t}
\t_out["real_suite_jump"] = dock._resolve_and_jump(real_suite_jump, false)
\t_out["real_test_jumps"] = []
\tfor real_test: Dictionary in real_model[0]["tests"]:
\t\tvar real_data: Dictionary = real_test.duplicate()
\t\treal_data["kind"] = "test"
\t\treal_data["script"] = real_model[0]["script"]
\t\t_out["real_test_jumps"].append(
\t\t\tdock._resolve_and_jump(real_data, false)
\t\t)
\t# Preflight result is an optional fallback when the manifest lacks a path.
\tvar preflight_index := {
\t\t"suites": [
\t\t\t{
\t\t\t\t"suite": "RealSuite",
\t\t\t\t"manifest": "",
\t\t\t\t"result": "res://real-fixtures/suite.result.json",
\t\t\t},
\t\t],
\t\t"preflight": {"result": "res://real-fixtures/preflight.result.json"},
\t}
\t_out["preflight_suite_scripts"] = (
\t\tdock._suite_scripts_from_artifacts(preflight_index)
\t)

\t# Phase 2 (FR-3/FR-4/FR-5): action argument builders are path-independent
\t# and gracefully empty when there is no script or tree selection.
\t# R1 F1: res:// is virtual; the CLI receives a real filesystem path.
\tvar globalized_math := ProjectSettings.globalize_path(
\t\t"res://test/test_math.gd"
\t)
\t_out["globalized_math_path"] = globalized_math
\t_out["globalized_math_exists"] = FileAccess.file_exists(globalized_math)
\t_out["run_file_args"] = dock._build_test_file_arguments(
\t\t"res://test/test_math.gd", "extends GdToolsTest\\n"
\t)
\t_out["run_file_args_by_name"] = dock._build_test_file_arguments(
\t\t"res://test/test_math.gd", "extends Node\\n"
\t)
\t_out["run_file_args_empty"] = dock._build_test_file_arguments("", "")
\t_out["run_file_args_non_test"] = dock._build_test_file_arguments(
\t\t"res://subject.gd", "extends Node\\n"
\t)
\t_out["selected_suite_args"] = dock._build_selected_arguments(
\t\t{
\t\t\t"kind": "suite",
\t\t\t"name": "MathSuite",
\t\t\t"script": "res://test/test_math.gd",
\t\t}
\t)
\t_out["selected_test_args"] = dock._build_selected_arguments(
\t\t{
\t\t\t"kind": "test",
\t\t\t"name": "test_divide",
\t\t\t"script": "res://test/test_math.gd",
\t\t}
\t)
\t_out["selected_path_args"] = dock._build_selected_arguments(
\t\t{"kind": "test", "script": "res://test/test_math.gd"}
\t)
\t_out["selected_empty_args"] = dock._build_selected_arguments({})
\t_out["lint_args"] = dock._build_lint_arguments("res://test/test_math.gd")
\t_out["lint_args_project"] = dock._build_lint_arguments("")
\t_out["format_args"] = dock._build_format_arguments(
\t\t"res://test/test_math.gd"
\t)
\t_out["format_args_project"] = dock._build_format_arguments("")
\t_out["non_test_status_ok"] = dock._non_test_status_text("lint", 0)
\t_out["non_test_status_fail"] = dock._non_test_status_text("format", 1)
\t_out["non_test_result_ok"] = dock._non_test_result_text("lint", 0)
\t_out["non_test_result_fail"] = dock._non_test_result_text("format", 1)

\t# A real tree selection supplies Run Selected metadata.
\tvar action_tree := Tree.new()
\tdock._tree = action_tree
\tvar action_root := action_tree.create_item()
\tvar action_suite := action_tree.create_item(action_root)
\taction_suite.set_metadata(
\t\t0,
\t\t{
\t\t\t"kind": "suite",
\t\t\t"name": "MathSuite",
\t\t\t"script": "res://test/test_math.gd",
\t\t},
\t)
\taction_tree.set_selected(action_suite, 0)
\t_out["selected_tree_data"] = dock._selected_tree_data()
\t_out["selected_tree_args"] = dock._build_selected_arguments(
\t\tdock._selected_tree_data()
\t)
\taction_tree.clear()
\t_out["selected_none"] = dock._selected_tree_data()
\tdock._tree = null

\t# All six launch actions lock together while a run is active; Stop is not
\t# one of them.
\tvar action_run_file := Button.new()
\tvar action_run_selected := Button.new()
\tvar action_lint := Button.new()
\tvar action_format := Button.new()
\tdock._run_file_button = action_run_file
\tdock._run_selected_button = action_run_selected
\tdock._lint_button = action_lint
\tdock._format_button = action_format
\tstop_button.disabled = false
\tdock._set_buttons_disabled(true)
\t_out["buttons_busy"] = [
\t\trun_button.disabled,
\t\tcoverage_button.disabled,
\t\taction_run_file.disabled,
\t\taction_run_selected.disabled,
\t\taction_lint.disabled,
\t\taction_format.disabled,
\t]
\t_out["stop_stays_enabled_busy"] = not stop_button.disabled
\tdock._set_buttons_disabled(false)
\t_out["buttons_idle"] = [
\t\trun_button.disabled,
\t\tcoverage_button.disabled,
\t\taction_run_file.disabled,
\t\taction_run_selected.disabled,
\t\taction_lint.disabled,
\t\taction_format.disabled,
\t]

\t# With no Script Editor script and no tree selection, both actions report
\t# gracefully instead of launching anything.
\tvar action_status := Label.new()
\tvar action_results := RichTextLabel.new()
\tdock._status_label = action_status
\tdock._results_label = action_results
\tdock._on_run_file_pressed()
\t_out["run_file_no_script_status"] = action_status.text
\tdock._on_run_selected_pressed()
\t_out["run_selected_no_selection_status"] = action_status.text

\t# Lint/format completion must not inspect artifacts or emit the false
\t# "No test artifacts found" banner, even though a fresh artifact exists.
\tdock._captured_output = "lint clean\\n"
\tdock._launch_index_path = "res://.gd-tools/artifacts/run-1/artifacts.json"
\tdock._launch_index_mtime = 0
\tdock._run_cancelled = false
\tdock._run_mode = "lint"
\tdock._on_run_finished(0)
\t_out["non_test_finish_status"] = action_status.text
\t_out["non_test_finish_results"] = action_results.text
\t_out["non_test_no_artifact_alarm"] = (
\t\t"No test artifacts found" not in str(action_results.text)
\t)
\t_out["non_test_mode_reset"] = dock._run_mode == "test"

\t# R1 F8: a cancelled lint/format finish shows Stop status, not an exit
\t# code; EXIT_NOT_FOUND resets the mode to test as well.
\tdock._captured_output = ""
\tdock._run_cancelled = true
\tdock._run_mode = "format"
\tdock._on_run_finished(2)
\t_out["cancelled_non_test_status"] = action_status.text
\t_out["cancelled_non_test_results"] = action_results.text
\t_out["cancelled_non_test_mode_reset"] = dock._run_mode == "test"
\tdock._run_cancelled = false
\tdock._run_mode = "format"
\tdock._on_run_finished(127)
\t_out["not_found_status"] = action_status.text
\t_out["not_found_mode_reset"] = dock._run_mode == "test"

\t# Phase 3 (FR-5/NFR-2): verify the polished layout headlessly through the
\t# real widget tree. _ready() sets the minimum size and builds the UI; it
\t# does not touch EditorInterface, so it is safe in a SceneTree probe.
\tvar ui_dock = dock_script.new()
\tui_dock._ready()
\t_out["tree_hide_root"] = ui_dock._tree.hide_root
\tvar buttons_node: GridContainer = ui_dock.get_node("Margin/Layout/Buttons") as GridContainer
\t_out["button_grid_columns"] = buttons_node.columns
\t_out["button_grid_class"] = buttons_node.get_class()
\t_out["dock_min_width"] = ui_dock.custom_minimum_size.x
\tvar action_buttons: Array[Dictionary] = []
\tfor child in buttons_node.get_children():
\t\taction_buttons.append({
\t\t\t"name": child.name,
\t\t\t"text": child.text,
\t\t\t"tooltip": child.tooltip_text,
\t\t\t"disabled": child.disabled,
\t\t})
\t_out["action_buttons"] = action_buttons
\tui_dock.free()
 
\taction_run_file.free()
\taction_run_selected.free()
\taction_lint.free()
\taction_format.free()
\taction_tree.free()
\taction_status.free()
\taction_results.free()

\trun_button.free()
\tcoverage_button.free()
\tstop_button.free()
\tstatus_label.free()
\tresults_label.free()
\toverlay.free()
\tdock.free()
\tlabel.free()
\t_write_output()
\tquit()


func _read_json(path: String) -> Dictionary:
\tvar file = FileAccess.open(path, FileAccess.READ)
\tif file == null:
\t\treturn {}
\tvar parsed = JSON.parse_string(file.get_as_text())
\tfile.close()
\tif typeof(parsed) != TYPE_DICTIONARY:
\t\treturn {}
\treturn parsed


func _read_text(path: String) -> String:
\tvar file = FileAccess.open(path, FileAccess.READ)
\tif file == null:
\t\treturn ""
\tvar text := file.get_as_text()
\tfile.close()
\treturn text


func _line_count(text: String) -> int:
\tif text.is_empty():
\t\treturn 0
\tvar parts := text.split("\\n")
\treturn parts.size() - 1 if text.ends_with("\\n") else parts.size()


func _write_json_gd(path: String, payload: Dictionary) -> void:
\tvar file = FileAccess.open(path, FileAccess.WRITE)
\tif file == null:
\t\treturn
\tfile.store_string(JSON.stringify(payload, "\\t"))
\tfile.close()


func _write_output() -> void:
\tvar file = FileAccess.open(
\t\t"res://editor_plugin_probe_out.json", FileAccess.WRITE
\t)
\tif file == null:
\t\tpush_error("editor plugin probe: cannot write output file")
\t\treturn
\tfile.store_string(JSON.stringify(_out, "\\t"))
\tfile.close()
"""


def _write_json(path: Path, payload: dict) -> None:
    """Write a JSON payload with stable UTF-8/newline encoding."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2), encoding="utf-8", newline="\n"
    )


def _write_project(project: Path) -> Path:
    """Create a minimal project with the deployed addon and probe artifacts."""
    project.mkdir(parents=True, exist_ok=True)
    (project / "project.godot").write_text(
        'config_version=5\n\n[application]\nrun/main_scene=""\n',
        encoding="utf-8",
        newline="\n",
    )
    (project / "gd-tools.toml").write_text(
        '$schema = "https://json.schemastore.org/gd-tools.json"\n'
        "# generated by gd-tools init\n\n"
        '[coverage]\noutput_dir = ".gd-tools/coverage"\n',
        encoding="utf-8",
        newline="\n",
    )
    (project / "subject.gd").write_text(
        "extends Node\n\nfunc value() -> int:\n\treturn 1\n",
        encoding="utf-8",
        newline="\n",
    )
    addon_dir = project / "addons" / "gd-tools-editor"
    addon_dir.mkdir(parents=True, exist_ok=True)
    for name in ("plugin.cfg", "plugin.gd", "dock.gd", "coverage_overlay.gd"):
        shutil.copy2(ADDON_SOURCE / name, addon_dir / name)
    coverage_dir = project / ".gd-tools" / "coverage"
    _write_json(coverage_dir / "plan.json", PLAN)
    _write_json(coverage_dir / "coverage.json", COVERAGE)
    _write_json(
        project / ".gd-tools" / "artifacts" / "run-1" / "artifacts.json",
        ARTIFACTS_INDEX,
    )
    _write_json(
        project / ".gd-tools" / "artifacts" / "run-1" / "suite.json",
        SUITE_RESULT,
    )
    (project / "pipe_lines.txt").write_text(
        "".join(f"L{i}\n" for i in range(300)),
        encoding="utf-8",
        newline="\n",
    )
    (project / "pipe_blank.txt").write_text(
        "first\n\nthird\n", encoding="utf-8", newline="\n"
    )
    (project / "pipe_tail.txt").write_text(
        "no-trailing-newline", encoding="utf-8", newline="\n"
    )
    tree_dir = project / "tree-fixtures"
    tree_dir.mkdir(parents=True, exist_ok=True)
    _write_json(tree_dir / "artifacts.json", TREE_ARTIFACTS_INDEX)
    _write_json(tree_dir / "math.json", TREE_MATH_RESULT)
    _write_json(tree_dir / "string.json", TREE_STRING_RESULT)
    real_dir = project / "real-fixtures"
    real_dir.mkdir(parents=True, exist_ok=True)
    _write_json(real_dir / "artifacts.json", REAL_ARTIFACTS_INDEX)
    _write_json(real_dir / "suite.manifest.json", REAL_SUITE_MANIFEST)
    _write_json(real_dir / "suite.result.json", REAL_SUITE_RESULT)
    _write_json(real_dir / "preflight.result.json", REAL_PREFLIGHT_RESULT)
    (real_dir / "suite.events.ndjson").write_text(
        "", encoding="utf-8", newline="\n"
    )
    (real_dir / "suite.log").write_text("", encoding="utf-8", newline="\n")
    test_dir = project / "test"
    test_dir.mkdir(parents=True, exist_ok=True)
    (test_dir / "test_math.gd").write_text(
        MATH_SCRIPT, encoding="utf-8", newline="\n"
    )
    (test_dir / "test_string.gd").write_text(
        "extends Node\n", encoding="utf-8", newline="\n"
    )
    (project / "editor_plugin_probe.gd").write_text(
        PROBE_GDSCRIPT, encoding="utf-8", newline="\n"
    )
    return project


def _run_probe(project: Path, godot_bin: str, fake_cli_dir: Path) -> dict:
    """Run the headless probe and return its JSON results."""
    env = os.environ.copy()
    env["PATH"] = os.pathsep.join([str(fake_cli_dir), env.get("PATH", "")])
    env["PYTHONIOENCODING"] = "utf-8"
    completed = subprocess.run(
        [
            godot_bin,
            "--headless",
            "--path",
            str(project),
            "--script",
            "res://editor_plugin_probe.gd",
        ],
        cwd=project,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=120,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    output_path = project / "editor_plugin_probe_out.json"
    assert output_path.is_file(), completed.stdout + completed.stderr
    return json.loads(output_path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def probe_output(tmp_path_factory, godot_bin) -> tuple[dict, Path]:
    """Build the project once for the module and run the real GDScript probe."""
    project = tmp_path_factory.mktemp("editor_plugin_e2e")
    _write_project(project)
    fake_cli_dir = project / "fake_bin"
    fake_cli_dir.mkdir()
    for name in ("gd-tools", "gd-tools.exe"):
        (fake_cli_dir / name).write_text("", encoding="utf-8")
    return _run_probe(project, godot_bin, fake_cli_dir), project


@pytest.mark.slow
def test_heatmap_statuses_match_v10_reporter_semantics(probe_output):
    """Overlay aggregation matches the HTML reporter under schema v10."""
    out, _ = probe_output
    assert out["statuses"] == {
        "2": "covered",
        "3": "partial",
        "4": "covered",
        "6": "uncovered",
        "9": "excluded",
    }


@pytest.mark.slow
def test_heatmap_color_and_id_normalization(probe_output):
    """JSON id keys normalize floats and stale colors are dimmed."""
    out, _ = probe_output
    assert out["json_id_keys"] == ["0", "5", "7"]
    assert out["covered_alpha"] == pytest.approx(0.18)
    assert out["stale_alpha"] == pytest.approx(0.18 * 0.4)
    assert out["excluded_alpha"] == pytest.approx(0.12)


@pytest.mark.slow
def test_overlay_loads_coverage_from_configured_dir(probe_output):
    """The overlay resolves [coverage].output_dir and loads its statuses."""
    out, _ = probe_output
    assert out["overlay_coverage_dir"] == "res://.gd-tools/coverage"
    assert out["loaded_paths"] == ["res://subject.gd"]


@pytest.mark.slow
def test_pipe_output_is_drained_in_bounded_frames(probe_output):
    """captured output drains at most MAX_LINES_PER_FRAME lines per frame."""
    out, _ = probe_output
    assert out["first_drain_lines"] == 256
    assert out["second_drain_lines"] == 300
    assert out["third_drain_lines"] == 300
    # A blank line is preserved; only get_error() ends a drain (F1).
    assert out["blank_lines"] == "first\n\nthird\n"
    # N1: a tail with no trailing newline is buffered, then flushed as a line.
    assert out["tail_pending"] == "no-trailing-newline"
    assert out["tail_flushed"] == "no-trailing-newline\n"


@pytest.mark.slow
def test_diagnostics_and_bbcode_escaping(probe_output):
    """Diagnostics are additive and literal BBCode brackets are escaped."""
    out, _ = probe_output
    assert out["diagnostics"] == [
        "CLI exited with code 3.",
        "Run status: error",
        "Preflight result: res://preflight.json",
        "Omitted coverage targets: 2",
        "Skipped suites (fail-fast): 1",
    ]
    assert out["bbcode"] == "Array[lb]int] [lb]b]x[lb]/b]"
    # RichTextLabel round-trips [lb] to a literal bracket, not a tag (F2).
    assert out["bbcode_parsed"] == "Array[int] [b]x[/b]"
    assert out["bbcode_color_parsed"] == "[color=red]red[/color]"


@pytest.mark.slow
def test_cli_resolution_finds_executable_on_path(probe_output, tmp_path):
    """The dock resolves a CLI executable via the PATH scan fallback."""
    out, _ = probe_output
    resolved = out["found_cli"]
    assert resolved
    assert Path(resolved).name in ("gd-tools.exe", "gd-tools")
    assert Path(resolved).parent.name == "fake_bin"
    assert out["dock_coverage_dir"] == "res://.gd-tools/coverage"


@pytest.mark.slow
def test_stale_and_freshness_detection(probe_output):
    """Stale detection and launch-relative freshness guards behave as designed."""
    out, _ = probe_output
    assert out["stale_path"] is True
    assert out["stale_for_resource"] is True
    assert out["artifacts_fresh_new"] is True
    assert out["artifacts_fresh_old"] is False
    assert out["coverage_fresh_new"] is True
    assert out["coverage_fresh_old"] is False


@pytest.mark.slow
def test_stop_and_stale_indicators(probe_output):
    """Stop resets run state and the stale banner toggles visibility."""
    out, _ = probe_output
    assert out["run_cancelled"] is True
    assert out["stale_banner_visible"] is True
    assert "stale" in out["stale_banner_text"].lower()
    assert out["stale_banner_cleared"] is True


@pytest.mark.slow
def test_test_summary_aggregation(probe_output):
    """The dock aggregates suite results including failure messages."""
    out, _ = probe_output
    summary = out["test_summary"]
    assert summary["passed"] == 1
    assert summary["failed"] == 1
    assert summary["skipped"] == 1
    assert summary["duration"] == pytest.approx(0.3)
    assert summary["failures"] == [{"name": "S.b", "message": "boom"}]
    assert summary["artifact_path"] == "res://.gd-tools/artifacts/run-1"


@pytest.mark.slow
def test_fresh_failed_run_renders_results(probe_output):
    """A fresh "failed" run renders its results despite exit code 1 (F3)."""
    out, _ = probe_output
    assert out["failed_run_has_results"] is True
    assert out["failed_run_no_success"] is True
    assert "failed" in out["failed_run_status"].lower()


@pytest.mark.slow
def test_success_header_needs_zero_failures_and_exit_zero(probe_output):
    """An empty diagnostics list cannot declare success (F6)."""
    out, _ = probe_output
    assert out["success_gated_off"] is True
    assert out["success_gated_on"] is True


@pytest.mark.slow
def test_toml_comments_schema_and_single_quotes(probe_output):
    """Both scripts parse TOML comments and quoted output_dir values (F4)."""
    out, _ = probe_output
    assert out["overlay_coverage_dir"] == "res://.gd-tools/coverage"
    assert out["dock_coverage_dir"] == "res://.gd-tools/coverage"
    assert out["alt_coverage_dir"] == "res://custom/coverage"
    assert out["alt_overlay_coverage_dir"] == "res://custom/coverage"


@pytest.mark.slow
def test_tree_populates_suite_rollups_statuses_and_durations(probe_output):
    """AC-1: the pure model carries accurate suite/test rollups (FR-1)."""
    out, _ = probe_output
    model = out["tree_model"]
    assert len(model) == 2
    math, string = model
    assert math["name"] == "MathSuite"
    assert math["script"] == "res://test/test_math.gd"
    assert math["status"] == "failed"
    assert (math["passed"], math["failed"], math["skipped"]) == (1, 2, 0)
    assert math["duration"] == pytest.approx(0.4)
    assert [(t["name"], t["status"]) for t in math["tests"]] == [
        ("test_add", "passed"),
        ("test_divide", "failed"),
        ("test_item[beta]", "error"),
    ]
    assert math["tests"][2]["diagnostics"] == {
        "file": "res://test/test_math.gd",
        "line": 17,
    }
    assert string["name"] == "StringSuite"
    assert string["status"] == "skipped"
    assert (string["passed"], string["failed"], string["skipped"]) == (
        0,
        0,
        1,
    )
    assert string["tests"][0]["name"] == "test_trim"


@pytest.mark.slow
def test_tree_renders_items_styles_and_preselects_first_failure(probe_output):
    """AC-1/FR-1: Tree items carry status metadata and the failure is selected."""
    out, _ = probe_output
    assert len(out["tree_suite_names"]) == 2
    assert len(out["tree_test_names"]) == 4
    assert all(
        "[fail]" in name
        or "[pass]" in name
        or "[err]" in name
        or "[skip]" in name
        for name in out["tree_test_names"]
    )
    assert out["tree_suite_statuses"] == ["failed", "skipped"]
    # F4: suite rows carry the aggregate pass/fail/skip rollup.
    assert out["tree_suite_names"] == [
        "[fail] MathSuite (1 passed, 2 failed, 0 skipped)  (0.40s)",
        "[skip] StringSuite (0 passed, 0 failed, 1 skipped)",
    ]
    assert out["tree_test_statuses"] == [
        "passed",
        "failed",
        "error",
        "skipped",
    ]
    assert out["tree_meta_kinds"] == ["test"] * 4
    assert "test_divide" in out["tree_selected_text"]
    assert out["tree_failure_colored"] is True
    # Stale/failed clearing: populated items are removed cleanly.
    assert out["tree_cleared_children"] == 0
    assert out["tree_cleared_first"] is True


@pytest.mark.slow
def test_jump_targets_resolve_message_diagnostic_and_fallback(probe_output):
    """AC-2: inline `:line`, structured diagnostics and method fallback."""
    out, _ = probe_output
    assert out["jump_message_line"] == {
        "script": "res://test/test_math.gd",
        "line": 42,
        "source": "diagnostic",
    }
    assert out["jump_diagnostic"] == {
        "script": "res://test/test_math.gd",
        "line": 17,
        "source": "diagnostic",
    }
    assert out["jump_fallback_parameterized"] == {
        "script": "res://test/test_math.gd",
        "line": 9,
        "source": "fallback",
    }
    assert out["method_line_parameterized"] == 9
    assert out["method_line_missing"] == 0
    assert out["jump_none"] == {"script": "", "line": 0, "source": "none"}


@pytest.mark.slow
def test_jump_normalizes_paths_and_resolves_tree_item(probe_output):
    """AC-2: absolute/relative paths normalize and metadata resolves a jump."""
    out, _ = probe_output
    assert out["jump_absolute_path"] == "res://test/test_math.gd"
    assert out["jump_relative_path"] == "res://test/test_math.gd"
    assert out["jump_absolute_message"]["script"] == "res://test/test_math.gd"
    assert out["jump_absolute_message"]["line"] == 9
    assert out["item_jump"] == {
        "script": "res://test/test_math.gd",
        "line": 42,
        "source": "diagnostic",
    }
    # F5: a sibling directory sharing the root prefix is out of project.
    assert out["jump_sibling_path"] == ""


@pytest.mark.slow
def test_run_file_and_selected_build_path_independent_args(probe_output):
    """FR-3: Run File scopes by path; Run Selected uses --suite/--test."""
    out, project = probe_output
    # F1: the CLI gets an OS path that really exists on disk, not res://.
    generated = out["globalized_math_path"]
    assert generated.startswith("res://") is False
    assert out["globalized_math_exists"] is True
    assert (
        Path(generated).resolve() == (project / "test/test_math.gd").resolve()
    )
    assert Path(generated).is_file() is True
    assert out["run_file_args"] == ["test", generated]
    assert out["run_file_args_by_name"] == ["test", generated]
    assert out["run_file_args_empty"] == []
    assert out["run_file_args_non_test"] == []
    assert out["selected_suite_args"] == [
        "test",
        "--suite",
        "MathSuite",
    ]
    assert out["selected_test_args"] == [
        "test",
        "--test",
        "test_divide",
    ]
    assert out["selected_path_args"] == ["test", generated]
    assert out["selected_empty_args"] == []
    assert out["selected_tree_data"] == {
        "kind": "suite",
        "name": "MathSuite",
        "script": "res://test/test_math.gd",
    }
    assert out["selected_tree_args"] == [
        "test",
        "--suite",
        "MathSuite",
    ]
    assert out["selected_none"] == {}


@pytest.mark.slow
def test_lint_and_format_use_non_destructive_check(probe_output):
    """FR-4/FR-5: lint is path-scoped; format defaults to --check."""
    out, _ = probe_output
    assert out["lint_args"] == ["lint", out["globalized_math_path"]]
    assert out["lint_args_project"] == ["lint"]
    assert out["format_args"] == [
        "format",
        "--check",
        out["globalized_math_path"],
    ]
    assert out["format_args_project"] == ["format", "--check"]


@pytest.mark.slow
def test_non_test_finish_skips_artifact_path(probe_output):
    """AC-4: lint/format completion never reports a missing test artifact."""
    out, _ = probe_output
    assert out["non_test_status_ok"] == "gd-tools lint completed successfully"
    assert out["non_test_status_fail"] == "gd-tools format exited with code 1"
    assert out["non_test_result_ok"] == "gd-tools lint found no issues."
    assert "format reported issues" in out["non_test_result_fail"]
    assert out["non_test_finish_status"].startswith(
        "gd-tools lint completed successfully"
    )
    assert "lint clean" in out["non_test_finish_results"]
    assert out["non_test_no_artifact_alarm"] is True
    assert out["non_test_mode_reset"] is True
    # F8: cancellation shows the Stop message; exit 127 resets the mode.
    assert out["cancelled_non_test_status"] == "Run stopped by user"
    assert "Run stopped by user" in out["cancelled_non_test_results"]
    assert out["cancelled_non_test_mode_reset"] is True
    assert out["not_found_status"] == "gd-tools not found"
    assert out["not_found_mode_reset"] is True


@pytest.mark.slow
def test_action_buttons_lock_and_no_action_is_graceful(probe_output):
    """FR-3: all launch actions lock together; empty inputs are handled."""
    out, _ = probe_output
    assert out["buttons_busy"] == [True] * 6
    assert out["stop_stays_enabled_busy"] is True
    assert out["buttons_idle"] == [False] * 6
    assert out["run_file_no_script_status"].startswith("Run File:")
    assert out["run_selected_no_selection_status"].startswith("Run Selected:")


@pytest.mark.slow
def test_dock_layout_and_tooltips_are_polished(probe_output):
    """FR-5/NFR-2: the real-Godot dock wraps actions and documents buttons."""
    out, _ = probe_output
    assert out["button_grid_class"] == "GridContainer"
    assert out["button_grid_columns"] == 2
    assert out["dock_min_width"] == 320.0
    assert out["tree_hide_root"] is True
    buttons = {item["name"]: item for item in out["action_buttons"]}
    assert list(buttons) == [
        "RunTestsButton",
        "RunCoverageButton",
        "RunFileButton",
        "RunSelectedButton",
        "LintButton",
        "FormatButton",
        "StopButton",
    ]
    for name, item in buttons.items():
        assert item["tooltip"], f"missing tooltip for {name}"
    assert "--check" in buttons["FormatButton"]["tooltip"]
    assert "rewriting" in buttons["FormatButton"]["tooltip"]
    # Stop starts disabled so it cannot cancel a run that is not active;
    # every launch button starts enabled.
    assert buttons["StopButton"]["disabled"] is True
    assert all(
        item["disabled"] is False
        for name, item in buttons.items()
        if name != "StopButton"
    )


@pytest.mark.slow
def test_cli_paths_are_real_files_the_discovery_can_scan(probe_output):
    """F1: a globalized res:// path is an on-disk .gd file the CLI scans."""
    out, project = probe_output
    generated = out["globalized_math_path"]
    assert (
        Path(generated).resolve() == (project / "test/test_math.gd").resolve()
    )
    assert discover_gd_files(generated) == [generated]
    assert out["globalized_math_exists"] is True


@pytest.mark.slow
def test_real_artifacts_resolve_suite_scripts_and_fallbacks(probe_output):
    """F2: real suite entries have no script/path; derive from manifest."""
    out, _ = probe_output
    assert out["real_suite_scripts"] == {"RealSuite": "res://test/test_math.gd"}
    assert len(out["real_tree_model"]) == 1
    suite = out["real_tree_model"][0]
    assert suite["name"] == "RealSuite"
    assert suite["script"] == "res://test/test_math.gd"
    assert (suite["passed"], suite["failed"], suite["skipped"]) == (0, 2, 0)
    assert out["real_suite_jump"] == {
        "script": "res://test/test_math.gd",
        "line": 1,
        "source": "suite",
    }
    assert out["real_test_jumps"] == [
        {
            "script": "res://test/test_math.gd",
            "line": 42,
            "source": "diagnostic",
        },
        {
            "script": "res://test/test_math.gd",
            "line": 9,
            "source": "fallback",
        },
    ]
    assert out["preflight_suite_scripts"] == {
        "RealSuite": "res://test/test_math.gd"
    }


@pytest.mark.slow
def test_non_test_runs_preserve_the_test_tree(probe_output):
    """F3: lint/format completion keeps the populated TestTree intact."""
    out, _ = probe_output
    assert out["tree_before_lint"] == 2
    assert out["tree_after_lint"] == 2
    assert out["tree_after_test"] == 0
