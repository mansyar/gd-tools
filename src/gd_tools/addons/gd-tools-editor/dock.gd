@tool
extends Panel

## gd-tools dock panel.
##
## Provides Run Tests / Run Coverage / Run File / Run Selected / Lint / Format
## / Stop buttons and a results area that
## shows captured CLI stdout/stderr, run diagnostics, and a coverage summary
## calculated with the CLI reporter's schema v10 semantics. The CLI is spawned
## with OS.execute_with_pipe() and drained non-blockingly from _process(), so
## the editor stays responsive and output is never lost on a fast failure.
## Test results appear in an interactive Suite > Test tree with per-suite
## pass/fail/skip counts; activating a row jumps the Script Editor to its
## source line using diagnostics or a `func <method>` fallback. Lint and
## format completion preserves that tree.

const CLI_NAME := "gd-tools"
## Run modes distinguish test invocations (which produce artifacts.json) from
## lint/format invocations (which do not). Only test completion may render
## results from the artifact index.
const RUN_MODE_TEST := "test"
const RUN_MODE_LINT := "lint"
const RUN_MODE_FORMAT := "format"
const MISSING_CLI_MESSAGE := (
	"gd-tools CLI not found.\n"
	+ "Install it with:\n"
	+ "    pip install gd-tools-cli\n"
	+ "and make sure the script is on your PATH,\n"
	+ "then restart the Godot editor."
)
const COVERAGE_DIR := "res://.gd-tools/coverage"
const CONFIG_PATH := "res://gd-tools.toml"
const ARTIFACTS_DIR := "res://.gd-tools/artifacts"

## Optional EditorSettings override; unset by default (zero configuration).
const EDITOR_SETTING_CLI_PATH := "gd_tools/cli_path"
## Project-relative venv candidates in resolution order (POSIX, then Windows).
const VENV_CANDIDATES := [
	".venv/bin/gd-tools",
	".venv/Scripts/gd-tools.exe",
	"venv/bin/gd-tools",
	"venv/Scripts/gd-tools.exe",
]
## Upper bound of pipe lines consumed per frame so a burst cannot stall the UI.
const MAX_LINES_PER_FRAME := 256
## Exit code reported for a missing executable.
const EXIT_NOT_FOUND := 127

## Status styling for the interactive Suite > Test tree. Colors are tuned for
## the editor's dark theme; the ASCII labels keep the tree text unambiguous.
const TREE_STATUS_COLORS := {
	"passed": Color(0.30, 0.77, 0.42),
	"failed": Color(0.96, 0.26, 0.21),
	"error": Color(1.0, 0.68, 0.0),
	"timeout": Color(1.0, 0.68, 0.0),
	"crashed": Color(0.78, 0.30, 0.85),
	"skipped": Color(0.62, 0.62, 0.62),
	"empty": Color(0.62, 0.62, 0.62),
}
const TREE_STATUS_LABELS := {
	"passed": "[pass]",
	"failed": "[fail]",
	"error": "[err]",
	"timeout": "[time]",
	"crashed": "[crash]",
	"skipped": "[skip]",
	"empty": "[empty]",
}

## Emitted after a coverage run finishes and the artifacts were read —
## the plugin connects this to the heatmap overlay's refresh.
signal coverage_updated

var _run_button: Button = null
var _coverage_button: Button = null
var _run_file_button: Button = null
var _run_selected_button: Button = null
var _lint_button: Button = null
var _format_button: Button = null
var _stop_button: Button = null
var _status_label: Label = null
var _results_label: RichTextLabel = null
var _log_label: RichTextLabel = null
var _stale_label: Label = null
var _tree: Tree = null
## The first failing test item is pre-selected so Enter/double-click jumps to
## the most relevant failure immediately.
var _first_failure_item: TreeItem = null

var _process_id: int = -1
var _stdout_file: FileAccess = null
var _stderr_file: FileAccess = null
var _captured_output: String = ""
# Text read from each pipe that has not yet reached a newline. A live pipe
# hands back partial lines and a final line may never be terminated, so the
# tail is held here until the rest arrives or the process exits (N1).
var _stream_partials := {"stdout": "", "stderr": ""}
var _pending_coverage := false
var _run_cancelled := false
## Mode of the active CLI invocation; reset to test for ordinary runs.
var _run_mode: String = RUN_MODE_TEST

# Launch-time snapshot for the stale-artifact guard (FR-4): a run that fails
# early must never display artifacts.json or coverage.json from an older run.
var _launch_index_path: String = ""
var _launch_index_mtime: int = 0
var _launch_coverage_mtime: int = 0


func _ready() -> void:
	custom_minimum_size = Vector2(320.0, 220.0)
	_build_ui()


func _process(_delta: float) -> void:
	_drain_pipes()
	if _process_id > 0 and not OS.is_process_running(_process_id):
		var exit_code := OS.get_process_exit_code(_process_id)
		# One final unbounded drain collects everything written just before
		# the exit; only then is it safe to close the pipes (F1).
		_drain_pipes(-1)
		_process_id = -1
		_close_pipes()
		_on_run_finished(exit_code)


## Drains both pipes without blocking. A negative limit means "drain every
## currently buffered line" and is used only by the final pre-close drain;
## the per-frame limit keeps a large output burst from stalling the UI.
func _drain_pipes(limit: int = MAX_LINES_PER_FRAME) -> void:
	_append_available_lines(_stdout_file, "stdout", limit)
	_append_available_lines(_stderr_file, "stderr", limit)
	if limit < 0:
		# The process has exited: a tail with no trailing newline is a real
		# line of output, not a partial read, so emit it now (N1).
		_flush_stream_partials()
	if _log_label != null and _log_label.text != _captured_output:
		_log_label.text = _captured_output


## Emits any buffered unterminated tail as its own line.
func _flush_stream_partials() -> void:
	for key: String in ["stdout", "stderr"]:
		var pending := str(_stream_partials[key])
		if pending.is_empty():
			continue
		_captured_output += pending + "\n"
		_stream_partials[key] = ""


## Reads from a non-blocking pipe. An empty string alone is NOT an EOF:
## blank lines are legitimate output, while "no data right now" and a real
## EOF are distinguished by get_error() (ERR_BUSY / ERR_FILE_EOF). A non-OK
## read that still returned text is an unterminated line, which is buffered
## rather than dropped (N1).
func _append_available_lines(
	file: FileAccess,
	key: String,
	limit: int = MAX_LINES_PER_FRAME,
) -> void:
	if file == null:
		return
	var consumed := 0
	while limit < 0 or consumed < limit:
		var line := file.get_line()
		var error := file.get_error()
		if error == OK:
			_captured_output += str(_stream_partials[key]) + line + "\n"
			_stream_partials[key] = ""
			consumed += 1
			continue
		if not line.is_empty():
			_stream_partials[key] = str(_stream_partials[key]) + line
			consumed += 1
			continue
		break


func _close_pipes() -> void:
	if _stdout_file != null:
		_stdout_file.close()
		_stdout_file = null
	if _stderr_file != null:
		_stderr_file.close()
		_stderr_file = null


## Escapes a literal BBCode opening bracket so test names and messages that
## contain e.g. ``Array[int]`` render verbatim instead of injecting a tag.
func _escape_bbcode(text: String) -> String:
	# "[lb]" is RichTextLabel's escape for a literal opening bracket and
	# round-trips through get_parsed_text(); a backslash does not (F2).
	return text.replace("[", "[lb]")


## Records what existed before a launch so freshness can be decided later.
## Only a test run owns artifacts or a Suite > Test tree: lint/format keep the
## developer's current test navigation intact (F3).
func _snapshot_launch() -> void:
	_run_cancelled = false
	_captured_output = ""
	_stream_partials = {"stdout": "", "stderr": ""}
	if _log_label != null:
		_log_label.text = ""
	set_stale_indicator(false)
	if _run_mode != RUN_MODE_TEST:
		return
	_launch_index_path = _latest_artifact_index()
	_launch_index_mtime = 0
	if not _launch_index_path.is_empty():
		_launch_index_mtime = FileAccess.get_modified_time(
			_launch_index_path
		)
	var coverage_path := _coverage_dir() + "/coverage.json"
	_launch_coverage_mtime = 0
	if FileAccess.file_exists(coverage_path):
		_launch_coverage_mtime = FileAccess.get_modified_time(
			coverage_path
		)
	# A new test launch must never leave the previous run's Suite > Test tree
	# visible (empty run / CLI config error edge case).
	_clear_tree()


## Resolves the CLI across three sources, in order: EditorSettings override,
## project .venv/venv candidates, then PATH. Returns "" for the UI fallback.
func _resolve_cli_executable() -> String:
	var settings := EditorInterface.get_editor_settings()
	var configured: Variant = null
	if settings.has_setting(EDITOR_SETTING_CLI_PATH):
		configured = settings.get_setting(EDITOR_SETTING_CLI_PATH)
	if typeof(configured) == TYPE_STRING:
		var override := str(configured).strip_edges()
		if not override.is_empty() and FileAccess.file_exists(override):
			return override
	var project_path := ProjectSettings.globalize_path("res://")
	for relative: String in VENV_CANDIDATES:
		var candidate := project_path.path_join(relative)
		if FileAccess.file_exists(candidate):
			return candidate
	return _find_on_path()


## Scans PATH for the CLI executable. OS.find_executable() was removed in
## Godot 4.7, so the directories come from the PATH environment variable;
## Windows also probes its executable extensions.
func _find_on_path() -> String:
	var path_value := OS.get_environment("PATH")
	if path_value.is_empty():
		return ""
	var windows := OS.get_name() == "Windows"
	var separator := ";" if windows else ":"
	var extensions: Array[String] = [""]
	if windows:
		extensions = [".exe", ".cmd", ".bat", ""]
	for directory: String in path_value.split(separator):
		var base := directory.strip_edges().replace('"', "")
		if base.is_empty():
			continue
		for extension: String in extensions:
			var candidate := base.path_join(CLI_NAME + extension)
			if FileAccess.file_exists(candidate):
				return candidate
	return ""


## Spawns a gd-tools CLI invocation with captured stdout/stderr.
##
## Uses the argument-list form only (NFR-3): arguments are passed verbatim,
## never concatenated into a shell string. Returns ``true`` when spawned.
func _start_cli(
	arguments: Array,
	mode: String = RUN_MODE_TEST,
) -> bool:
	_run_mode = mode
	_snapshot_launch()
	var executable := _resolve_cli_executable()
	if executable.is_empty():
		_run_mode = RUN_MODE_TEST
		_set_buttons_disabled(false)
		_status_label.text = "gd-tools not found"
		_results_label.text = MISSING_CLI_MESSAGE
		return false
	_status_label.text = "Running gd-tools %s ..." % " ".join(arguments)
	_results_label.text = ""
	_set_buttons_disabled(true)
	_stop_button.disabled = false
	var project_path := ProjectSettings.globalize_path("res://")
	var full_arguments := ["--project", project_path]
	full_arguments.append_array(arguments)
	var args := PackedStringArray()
	for argument: Variant in full_arguments:
		args.append(str(argument))
	# Non-blocking mode keeps the editor responsive while the CLI runs (F1).
	var pipe: Dictionary = OS.execute_with_pipe(executable, args, false)
	if pipe.is_empty() or not pipe.has("pid") or int(pipe["pid"]) <= 0:
		_run_mode = RUN_MODE_TEST
		_set_buttons_disabled(false)
		_stop_button.disabled = true
		_status_label.text = "gd-tools not found"
		_results_label.text = MISSING_CLI_MESSAGE
		return false
	_process_id = int(pipe["pid"])
	_stdout_file = pipe.get("stdio") as FileAccess
	_stderr_file = pipe.get("stderr") as FileAccess
	return true


## True only when the artifact index was written by this run, not an earlier
## one. A new run directory or a newer mtime both prove freshness.
func _artifacts_are_fresh() -> bool:
	var current := _latest_artifact_index()
	if current.is_empty():
		return false
	if current != _launch_index_path:
		return true
	return FileAccess.get_modified_time(current) > _launch_index_mtime


## True only when coverage.json was rewritten after the launch snapshot.
func _coverage_is_fresh() -> bool:
	var path := _coverage_dir() + "/coverage.json"
	if not FileAccess.file_exists(path):
		return false
	return FileAccess.get_modified_time(path) > _launch_coverage_mtime


## Builds the additive diagnostic lines carried by the artifacts index plus
## the CLI exit status. Callers escape each line before rendering.
func _format_diagnostics(
	index: Dictionary,
	exit_code: int,
) -> Array[String]:
	var lines: Array[String] = []
	if exit_code != 0:
		lines.append("CLI exited with code %d." % exit_code)
	if str(index.get("status", "")) == "error":
		lines.append("Run status: error")
	var preflight: Variant = index.get("preflight", {})
	if typeof(preflight) == TYPE_DICTIONARY:
		var result_path := str((preflight as Dictionary).get("result", ""))
		if not result_path.is_empty():
			lines.append("Preflight result: " + result_path)
	var omitted: Variant = index.get("omitted", [])
	if typeof(omitted) == TYPE_ARRAY and not (omitted as Array).is_empty():
		lines.append("Omitted coverage targets: %d" % (omitted as Array).size())
	var skipped := 0
	for suite: Dictionary in index.get("suites", []):
		if str(suite.get("fail_fast", "")) == "skipped":
			skipped += 1
	if skipped > 0:
		lines.append("Skipped suites (fail-fast): %d" % skipped)
	return lines


func _on_run_finished(exit_code: int) -> void:
	_set_buttons_disabled(false)
	_stop_button.disabled = true
	var log_text := _captured_output.strip_edges()
	if exit_code == EXIT_NOT_FOUND:
		_run_mode = RUN_MODE_TEST
		_status_label.text = "gd-tools not found"
		_results_label.text = MISSING_CLI_MESSAGE
		return
	# Lint and format write no test artifacts. Completing one of them must not
	# run the freshness/artifact path, which would emit a false
	# "No test artifacts found" failure banner (FR-4 / AC-4).
	if _run_mode != RUN_MODE_TEST:
		# A cancelled quality command still shows Stop status rather than an
		# exit code, and must not clear the test tree (F8 / F3).
		if _run_cancelled:
			_render_non_test_cancelled()
		else:
			_render_non_test_finished(exit_code)
		return
	var fresh := _artifacts_are_fresh()
	var index: Dictionary = {}
	if fresh:
		index = _load_json(_latest_artifact_index())
	var index_status := str(index.get("status", ""))
	var diagnostics := _format_diagnostics(index, exit_code)
	# Cancellation, staleness and an explicit failure status must never render
	# a prior run's artifacts.json or coverage.json (FR-4 / AC-4). A nonzero
	# exit code alone is NOT a reason to skip: a fresh run that wrote "failed"
	# results must still render them (F3). The code stays visible via the
	# diagnostics line produced by _format_diagnostics().
	if (
		_run_cancelled
		or not fresh
		or index_status in ["error", "incomplete", "cancelled"]
	):
		_render_failure(exit_code, log_text, index_status, diagnostics)
		return
	var coverage_results: Dictionary = {}
	if _pending_coverage and _coverage_is_fresh():
		coverage_results = _read_coverage_summary()
	_pending_coverage = false
	coverage_updated.emit()
	# Load every suite result once and reuse the parsed dictionaries for both
	# the summary and the tree, instead of re-reading each JSON twice (F7).
	var suite_results := _load_suite_results(index)
	var suite_scripts := _suite_scripts_from_artifacts(index)
	var summary := _read_test_summary(
		index, _latest_artifact_index(), suite_results
	)
	# Populate the interactive Suite > Test tree from the same fresh artifacts
	# the summary came from (FR-1). A fresh run with no readable suites yields
	# an empty tree rather than stale items from a prior run.
	_populate_tree_from_index(index, suite_results, suite_scripts)
	_render_results(summary, coverage_results, exit_code, diagnostics)


## Completion path for lint/format runs. These commands never write
## artifacts.json, so the artifact/freshness path is deliberately skipped and
## the captured CLI output is shown directly instead.
func _render_non_test_finished(exit_code: int) -> void:
	var log_text := _captured_output.strip_edges()
	_status_label.text = _non_test_status_text(_run_mode, exit_code)
	_results_label.text = (
		_escape_bbcode(log_text)
		if not log_text.is_empty()
		else _non_test_result_text(_run_mode, exit_code)
	)
	_run_mode = RUN_MODE_TEST


## Completion path for a cancelled lint/format run. The Stop action must read
## "Run stopped by user" rather than an exit code, and the test tree is left
## untouched (F8 / F3).
func _render_non_test_cancelled() -> void:
	_status_label.text = "Run stopped by user"
	var log_text := _captured_output.strip_edges()
	_results_label.text = (
		_escape_bbcode(log_text)
		if not log_text.is_empty()
		else "[color=#ffb300]Run stopped by user.[/color]"
	)
	_run_mode = RUN_MODE_TEST


## Pure status-line text for a non-test completion.
func _non_test_status_text(mode: String, exit_code: int) -> String:
	if exit_code == 0:
		return "gd-tools %s completed successfully" % mode
	return "gd-tools %s exited with code %d" % [mode, exit_code]


## Fallback results text when a non-test command produced no captured output.
func _non_test_result_text(mode: String, exit_code: int) -> String:
	if exit_code == 0:
		return "gd-tools %s found no issues." % mode
	return "gd-tools %s reported issues (exit %d). See log." % [mode, exit_code]


func _render_failure(
	exit_code: int,
	log_text: String,
	index_status: String,
	diagnostics: Array[String],
) -> void:
	# A failed launch keeps no stale test tree from an earlier run.
	_clear_tree()
	if _run_cancelled:
		_status_label.text = "Run stopped by user"
	elif index_status == "error":
		_status_label.text = "Run failed (status: error)"
	else:
		_status_label.text = "Run failed (exit %d)" % exit_code
	var lines: Array[String] = []
	if _run_cancelled:
		lines.append("[color=#ffb300]Run stopped by user.[/color]")
	else:
		lines.append("[color=#f44336]Run failed.[/color]")
	for diagnostic: String in diagnostics:
		lines.append("- " + _escape_bbcode(diagnostic))
	if not log_text.is_empty():
		lines.append("")
		lines.append("[b]Captured CLI output[/b]")
		for line: String in log_text.split("\n"):
			lines.append(_escape_bbcode(line))
	_results_label.text = "\n".join(lines)


func _read_test_summary(
	index: Dictionary,
	index_path: String,
	suite_results: Dictionary = {},
) -> Dictionary:
	if index.is_empty():
		return {}
	# A completion passes freshly parsed results in; a direct headless call may
	# omit them and let the helper load them once (F7, NFR-1).
	if suite_results.is_empty():
		suite_results = _load_suite_results(index)
	var totals := {"passed": 0, "failed": 0, "skipped": 0}
	var total_duration := 0.0
	var failures: Array = []
	for suite_entry: Dictionary in index.get("suites", []):
		var result_path: String = suite_entry.get("result", "")
		if result_path.is_empty():
			continue
		var suite_result: Dictionary = suite_results.get(result_path, {})
		if suite_result.is_empty():
			continue
		for test: Dictionary in suite_result.get("tests", []):
			var status: String = test.get("status", "")
			match status:
				"passed":
					totals["passed"] += 1
				"failed", "error", "timeout", "crashed":
					totals["failed"] += 1
					failures.append(
						{
							"name": "%s.%s" % [
								test.get("suite", "?"),
								test.get("name", "?"),
							],
							"message": test.get("message", ""),
						}
					)
				"skipped", "pending":
					totals["skipped"] += 1
			total_duration += float(test.get("duration_seconds", 0.0))
	return {
		"passed": totals["passed"],
		"failed": totals["failed"],
		"skipped": totals["skipped"],
		"duration": total_duration,
		"failures": failures,
		"artifact_path": index_path.get_base_dir(),
	}


## Maps a raw test status to a rollup bucket. "error"/"timeout"/"crashed" are
## failures for aggregation; "pending" counts as skipped. The raw status is
## still preserved on each test node for display/styling.
func _status_bucket(status: String) -> String:
	if status == "passed":
		return "passed"
	if status in ["failed", "error", "timeout", "crashed"]:
		return "failed"
	if status in ["skipped", "pending"]:
		return "skipped"
	return ""


## Loads each suite result JSON exactly once per run completion so the summary
## and the tree share the parsed dictionaries (F7).
func _load_suite_results(index: Dictionary) -> Dictionary:
	var suite_results := {}
	for suite_entry: Dictionary in index.get("suites", []):
		var result_path := str(suite_entry.get("result", ""))
		if result_path.is_empty():
			continue
		suite_results[result_path] = _load_json(result_path)
	return suite_results


## Reads the suite script path from a real native manifest or preflight result.
## NativeManifest.suites[0].path is where orchestrator.py records the
## ``res://...gd`` suite script (F2).
func _suite_script_from_manifest(
	manifest: Dictionary,
	suite_name: String,
) -> String:
	for suite: Variant in manifest.get("suites", []):
		if typeof(suite) != TYPE_DICTIONARY:
			continue
		var script := str((suite as Dictionary).get("path", ""))
		if script.is_empty():
			continue
		if (
			suite_name.is_empty()
			or str((suite as Dictionary).get("name", "")) == suite_name
		):
			return script
	return ""


## Derives each suite's click-to-jump script from its real artifacts. Real
## artifacts.json entries carry ``manifest`` but no ``script``, and suite
## result JSONs carry no ``path``; the per-suite manifest is authoritative,
## with the preflight result as a fallback (F2).
func _suite_scripts_from_artifacts(index: Dictionary) -> Dictionary:
	var scripts := {}
	var preflight: Variant = index.get("preflight", {})
	var preflight_result := {}
	if typeof(preflight) == TYPE_DICTIONARY:
		var preflight_path := str((preflight as Dictionary).get("result", ""))
		if not preflight_path.is_empty():
			preflight_result = _load_json(preflight_path)
	for suite_entry: Dictionary in index.get("suites", []):
		var suite_name := str(suite_entry.get("suite", ""))
		var script := str(suite_entry.get("script", ""))
		if script.is_empty():
			script = _suite_script_from_manifest(
				_load_json(str(suite_entry.get("manifest", ""))), suite_name
			)
		if script.is_empty():
			script = _suite_script_from_manifest(preflight_result, suite_name)
		if not script.is_empty():
			scripts[suite_name] = script
	return scripts


## Pure builder for the Suite > Test tree model (FR-1, NFR-1). ``index`` is
## the artifacts.json dictionary; ``suite_results`` maps each suite's result
## path to its parsed result dictionary and ``suite_scripts`` holds scripts
## derived from real manifests. No EditorInterface is used, so this runs
## unchanged inside a headless SceneTree probe.
func _build_test_tree_model(
	index: Dictionary,
	suite_results: Dictionary,
	suite_scripts: Dictionary = {},
) -> Array[Dictionary]:
	var model: Array[Dictionary] = []
	for suite_entry: Dictionary in index.get("suites", []):
		var result_path := str(suite_entry.get("result", ""))
		var result: Dictionary = suite_results.get(result_path, {})
		if result.is_empty():
			continue
		var counts := {"passed": 0, "failed": 0, "skipped": 0}
		var duration := 0.0
		var tests: Array[Dictionary] = []
		for test: Dictionary in result.get("tests", []):
			var status := str(test.get("status", ""))
			var bucket := _status_bucket(status)
			if counts.has(bucket):
				counts[bucket] += 1
			var test_duration := float(test.get("duration_seconds", 0.0))
			duration += test_duration
			tests.append(
				{
					"name": str(test.get("name", "?")),
					"suite": str(
						test.get("suite", suite_entry.get("suite", "?"))
					),
					"status": status,
					"duration": test_duration,
					"message": str(test.get("message", "")),
					"first_failure_message": str(
						test.get("first_failure_message", "")
					),
					"diagnostics": test.get("diagnostics", {}),
				}
			)
		var suite_status := "empty"
		if int(counts["failed"]) > 0:
			suite_status = "failed"
		elif int(counts["passed"]) > 0:
			suite_status = "passed"
		elif int(counts["skipped"]) > 0:
			suite_status = "skipped"
		var suite_name := str(
			suite_entry.get("suite", result.get("suite", "?"))
		)
		var script := str(suite_entry.get("script", result.get("path", "")))
		if script.is_empty():
			script = str(suite_scripts.get(suite_name, ""))
		model.append(
			{
				"name": suite_name,
				"script": script,
				"status": suite_status,
				"passed": counts["passed"],
				"failed": counts["failed"],
				"skipped": counts["skipped"],
				"duration": duration,
				"tests": tests,
			}
		)
	return model


## True for a single character that can belong to a script path. Keeping this
## explicit avoids locale-dependent character classes in GDScript.
func _is_path_char(character: String) -> bool:
	if character >= "a" and character <= "z":
		return true
	if character >= "A" and character <= "Z":
		return true
	if character >= "0" and character <= "9":
		return true
	return character in ["/", "\\", ":", ".", "-", "_", "~"]


func _is_digit_char(character: String) -> bool:
	return character >= "0" and character <= "9"


## Finds the first ``<script>.gd:<line>`` occurrence in free text and returns
## ``{"path": ..., "line": int}`` (empty when none). Used for failure messages
## and stack frames that embed a source location inline (FR-2).
func _extract_location(text: String) -> Dictionary:
	var search_from := 0
	while search_from < text.length():
		var marker := text.find(".gd", search_from)
		if marker < 0:
			break
		var colon := marker + 3
		if colon < text.length() and text[colon] == ":":
			var digit_start := colon + 1
			var cursor := digit_start
			while cursor < text.length() and _is_digit_char(text[cursor]):
				cursor += 1
			if cursor > digit_start:
				var line := int(text.substr(digit_start, cursor - digit_start))
				var start := marker
				while start > 0 and _is_path_char(text[start - 1]):
					start -= 1
				var path := text.substr(start, marker + 3 - start)
				if not path.is_empty():
					return {"path": path, "line": line}
				search_from = cursor
			else:
				# A ".gd:" without a line number must still advance the scan.
				search_from = marker + 3
		else:
			search_from = marker + 3
	return {"path": "", "line": 0}


## Reads a structured source location from a test ``diagnostics`` value,
## recursing through dictionaries and arrays one level at a time. Recognises
## ``file``/``source``/``path``/``script`` plus ``line``/``line_number``.
func _location_from_diagnostics(value: Variant) -> Dictionary:
	if typeof(value) == TYPE_DICTIONARY:
		var dictionary := value as Dictionary
		var path := ""
		var line := 0
		for key: String in ["file", "source", "path", "script"]:
			if dictionary.has(key):
				path = str(dictionary[key])
				break
		for key: String in ["line", "line_number", "source_line"]:
			if dictionary.has(key):
				line = int(dictionary[key])
				break
		if not path.is_empty() and line > 0:
			return {"path": path, "line": line}
		for key: Variant in dictionary:
			var nested := _location_from_diagnostics(dictionary[key])
			if not nested.is_empty():
				return nested
	elif typeof(value) == TYPE_ARRAY:
		for item: Variant in value:
			var nested := _location_from_diagnostics(item)
			if not nested.is_empty():
				return nested
	return {}


## Normalises a reported path to a ``res://`` script path. Handles ``res://``
## directly, project-relative paths, and absolute filesystem paths that sit
## inside the project root (Windows vs POSIX separator difference included).
## Returns "" for anything that cannot map to an editable project script.
func _normalize_script_path(raw: String) -> String:
	var path := raw.strip_edges().replace("\\", "/")
	if path.is_empty():
		return ""
	if path.begins_with("res://"):
		return path
	if path.begins_with("user://"):
		return ""
	if path.begins_with("./"):
		path = path.substr(2)
	if not path.ends_with(".gd"):
		return ""
	var root := ProjectSettings.globalize_path("res://").replace(
		"\\", "/"
	).trim_suffix("/")
	if path.begins_with(root + "/"):
		path = path.substr(root.length() + 1)
	elif path.begins_with("/") or (path.length() >= 3 and path[1] == ":"):
		# An absolute path outside the project root cannot be edited here.
		# A sibling sharing only the root prefix (e.g. /proj-other/x.gd for
		# root /proj) must not be mistaken for an in-project path (F5).
		return ""
	return "res://" + path.trim_prefix("./")


## Returns the 1-based line of ``func <method_name>(`` in ``source``. The
## ``[...]`` case suffix of parameterized tests is stripped before matching.
func _method_line(source: String, method_name: String) -> int:
	var name := method_name.strip_edges()
	var bracket := name.find("[")
	if bracket > 0:
		name = name.substr(0, bracket)
	if name.is_empty():
		return 0
	var needle := "func " + name + "("
	var lines := source.split("\n")
	for index in range(lines.size()):
		if lines[index].strip_edges().begins_with(needle):
			return index + 1
	return 0


## Pure jump-target resolution (FR-2, NFR-1). Order of preference: structured
## diagnostics, an inline ``<path>.gd:<line>`` in the failure message, then a
## fallback to the suite script at the matching ``func <method>`` line. Returns
## ``{"script": String, "line": int, "source": String}``.
func _parse_jump_target(
	failure: Dictionary,
	fallback_script: String = "",
	script_source: String = "",
) -> Dictionary:
	var found := _location_from_diagnostics(failure.get("diagnostics", {}))
	if found.is_empty():
		var text := str(failure.get("message", "")) + "\n" + str(
			failure.get("first_failure_message", "")
		)
		found = _extract_location(text)
	if not found.is_empty():
		var script := _normalize_script_path(str(found.get("path", "")))
		var line := int(found.get("line", 0))
		if not script.is_empty() and line > 0:
			return {"script": script, "line": line, "source": "diagnostic"}
	if fallback_script.is_empty():
		return {"script": "", "line": 0, "source": "none"}
	var line := _method_line(script_source, str(failure.get("name", "")))
	if line <= 0:
		line = 1
	return {"script": fallback_script, "line": line, "source": "fallback"}


## Matches ``reporter.compute_file_summary`` under schema v10: several plan
## points (statement/branch/site) can share one source line, so lines are
## deduplicated with max hits, excluded lines are ignored, and only points
## whose ``type`` is exactly ``branch`` count toward the branch total.
func _read_coverage_summary() -> Dictionary:
	var coverage_dir := _coverage_dir()
	var plan := _load_json(coverage_dir + "/plan.json")
	var data := _load_json(coverage_dir + "/coverage.json")
	if plan.is_empty() or data.is_empty():
		return {}
	var hits_by_id := {}
	for entry: Dictionary in data.get("files", []):
		hits_by_id[_json_id_key(entry.get("file_id"))] = entry.get(
			"hits", {}
		)
	var covered_lines := 0
	var total_lines := 0
	var covered_branches := 0
	var total_branches := 0
	for file_plan: Dictionary in plan.get("files", []):
		var hits: Dictionary = hits_by_id.get(
			_json_id_key(file_plan.get("file_id")), {}
		)
		var excluded := {}
		for line_no: Variant in file_plan.get("excluded_lines", []):
			excluded[int(line_no)] = true
		var max_hits_by_line := {}
		for line_plan: Dictionary in file_plan.get("lines", []):
			var line_no := int(line_plan.get("line", 0))
			if excluded.has(line_no):
				continue
			var key := _json_id_key(line_plan.get("id", ""))
			var hit := int(hits.get(key, 0))
			max_hits_by_line[line_no] = max(
				int(max_hits_by_line.get(line_no, 0)), hit
			)
			# v10: ``site`` points measure operand outcomes, not branches.
			if str(line_plan.get("type", "")) == "branch":
				total_branches += 1
				if hit > 0:
					covered_branches += 1
		for line_no: int in max_hits_by_line:
			total_lines += 1
			if int(max_hits_by_line[line_no]) > 0:
				covered_lines += 1
	if total_lines == 0:
		return {}
	return {
		"line_rate": float(covered_lines) / float(total_lines),
		"branch_rate": (
			float(covered_branches) / float(total_branches)
			if total_branches > 0
			else -1.0
		),
	}


func _render_results(
	summary: Dictionary,
	coverage_results: Dictionary,
	exit_code: int,
	diagnostics: Array[String],
) -> void:
	var lines: Array[String] = []
	for diagnostic: String in diagnostics:
		lines.append("- " + _escape_bbcode(diagnostic))
	# "All tests passed" must reflect the actual result, not the absence of
	# diagnostics: a run can exit nonzero without a diagnostic line (F6).
	var failed := int(summary.get("failed", 0))
	# Only claim success for a real summary: an empty result set also has
	# no failures, and it must not print a green header above "No test
	# artifacts found." (N3)
	if not summary.is_empty() and failed == 0 and exit_code == 0:
		lines.append("[color=#4caf50]All tests passed.[/color]")
	if summary.is_empty():
		_status_label.text = "Run finished (exit %d)" % exit_code
		_clear_tree()
		lines.append(
			"No test artifacts found. Did the run complete?\n"
			+ "Artifacts are written to .gd-tools/artifacts/."
		)
		_results_label.text = "\n".join(lines)
		return
	_status_label.text = (
		"Finished: %d passed, %d failed, %d skipped in %.1fs"
		% [
			summary["passed"],
			failed,
			summary["skipped"],
			summary["duration"],
		]
	)
	if failed > 0:
		lines.append("[color=#f44336]%d failed test(s):[/color]" % failed)
		for failure: Dictionary in summary["failures"]:
			lines.append(
				"[color=#f44336]FAIL[/color] "
				+ _escape_bbcode(str(failure["name"]))
			)
			var message: String = failure["message"]
			if not message.is_empty():
				lines.append(
					"  " + _escape_bbcode(message).replace("\n", "\n  ")
				)
	if not coverage_results.is_empty():
		var branch_text := "n/a"
		var branch_rate: float = coverage_results["branch_rate"]
		if branch_rate >= 0.0:
			branch_text = "%.1f%%" % (branch_rate * 100.0)
		lines.append(
			"Coverage: lines %.1f%%, branches %s"
			% [coverage_results["line_rate"] * 100.0, branch_text]
		)
	lines.append(
		"Artifacts: " + _escape_bbcode(str(summary["artifact_path"]))
	)
	_results_label.text = "\n".join(lines)


## Clears the Suite > Test tree. Called on launch, failure, and empty result
## so an earlier run's items can never linger (stale/failed clearing).
func _clear_tree() -> void:
	_first_failure_item = null
	if _tree != null:
		_tree.clear()


## Rebuilds the tree from the artifact index. Parsed ``suite_results`` and
## manifest-derived ``suite_scripts`` are passed in by the completion handler
## so result JSON is not read twice (F7); direct headless calls may omit them.
func _populate_tree_from_index(
	index: Dictionary,
	suite_results: Dictionary = {},
	suite_scripts: Dictionary = {},
) -> void:
	if suite_results.is_empty():
		suite_results = _load_suite_results(index)
	if suite_scripts.is_empty():
		suite_scripts = _suite_scripts_from_artifacts(index)
	_populate_tree(_build_test_tree_model(index, suite_results, suite_scripts))


## Renders the pure model into the Tree control with per-status styling and
## stores the whole node payload as item metadata for click-to-jump.
func _populate_tree(model: Array[Dictionary]) -> void:
	if _tree == null:
		return
	_tree.clear()
	_first_failure_item = null
	var root := _tree.create_item()
	for suite: Dictionary in model:
		var suite_status := str(suite.get("status", "empty"))
		var suite_item := _tree.create_item(root)
		suite_item.set_text(
			0,
			_tree_suite_display(
				suite_status,
				str(suite.get("name", "?")),
				int(suite.get("passed", 0)),
				int(suite.get("failed", 0)),
				int(suite.get("skipped", 0)),
				float(suite.get("duration", 0.0))
			)
		)
		_apply_tree_status(suite_item, suite_status)
		var suite_data: Dictionary = suite.duplicate()
		suite_data["kind"] = "suite"
		suite_item.set_metadata(0, suite_data)
		for test: Dictionary in suite.get("tests", []):
			var status := str(test.get("status", ""))
			var test_item := _tree.create_item(suite_item)
			test_item.set_text(
				0,
				_tree_display(
					status,
					str(test.get("name", "?")),
					float(test.get("duration", 0.0))
				)
			)
			_apply_tree_status(test_item, status)
			var test_data: Dictionary = test.duplicate()
			test_data["kind"] = "test"
			test_data["script"] = str(suite.get("script", ""))
			test_item.set_metadata(0, test_data)
			if (
				_first_failure_item == null
				and status in ["failed", "error", "timeout", "crashed"]
			):
				_first_failure_item = test_item
	if _first_failure_item != null and is_instance_valid(_first_failure_item):
		_tree.set_selected(_first_failure_item, 0)


func _tree_display(status: String, name: String, duration: float) -> String:
	var label := str(TREE_STATUS_LABELS.get(status, "[?]"))
	var timing := "  (%.2fs)" % duration if duration > 0.0 else ""
	return "%s %s%s" % [label, name, timing]


## Suite rows show the aggregate pass/fail/skip rollup alongside status and
## duration so counts are visible without expanding the suite (F4).
func _tree_suite_display(
	status: String,
	name: String,
	passed: int,
	failed: int,
	skipped: int,
	duration: float,
) -> String:
	var label := str(TREE_STATUS_LABELS.get(status, "[?]"))
	var counts := "(%d passed, %d failed, %d skipped)" % [
		passed,
		failed,
		skipped,
	]
	var timing := "  (%.2fs)" % duration if duration > 0.0 else ""
	return "%s %s %s%s" % [label, name, counts, timing]


func _apply_tree_status(item: TreeItem, status: String) -> void:
	if TREE_STATUS_COLORS.has(status):
		item.set_custom_color(0, TREE_STATUS_COLORS[status])


## Resolves the jump target for a tree node's metadata. A suite item opens its
## script at line 1; a test item reuses the pure failure-location helper and
## reads the suite source only when a ``func <method>`` fallback is needed.
func _resolve_item_jump_target(data: Dictionary) -> Dictionary:
	if str(data.get("kind", "")) == "suite":
		var suite_script := str(data.get("script", ""))
		if suite_script.is_empty():
			return {"script": "", "line": 0, "source": "none"}
		return {"script": suite_script, "line": 1, "source": "suite"}
	var failure := {
		"name": data.get("name", ""),
		"message": data.get("message", ""),
		"first_failure_message": data.get("first_failure_message", ""),
		"diagnostics": data.get("diagnostics", {}),
	}
	var fallback := str(data.get("script", ""))
	var source := ""
	if not fallback.is_empty():
		var file := FileAccess.open(fallback, FileAccess.READ)
		if file != null:
			source = file.get_as_text()
			file.close()
	return _parse_jump_target(failure, fallback, source)


## Resolves a tree node's jump target and optionally performs the navigation.
## ``perform_navigation=false`` keeps the resolution testable in a headless
## SceneTree probe where EditorInterface is not available (NFR-1).
func _resolve_and_jump(
	data: Dictionary,
	perform_navigation: bool = true,
) -> Dictionary:
	var target := _resolve_item_jump_target(data)
	if target.script.is_empty() or not perform_navigation:
		return target
	_navigate_to_script(target)
	return target


## Opens the resolved script in Godot's Script Editor at the 1-based line
## (converted to the 0-based index edit_script expects).
func _navigate_to_script(target: Dictionary) -> void:
	var script_path := str(target["script"])
	var script := load(script_path) as Script
	if script == null:
		return
	EditorInterface.edit_script(script, max(0, int(target["line"]) - 1))


func _on_tree_item_activated(item: TreeItem) -> void:
	if item == null:
		return
	var metadata: Variant = item.get_metadata(0)
	if typeof(metadata) != TYPE_DICTIONARY:
		return
	_resolve_and_jump(metadata as Dictionary, true)


func _latest_artifact_index() -> String:
	var artifacts_dir := DirAccess.open(ARTIFACTS_DIR)
	if artifacts_dir == null:
		return ""
	var best_path := ""
	var best_time := -1
	artifacts_dir.list_dir_begin()
	var run_id := artifacts_dir.get_next()
	while not run_id.is_empty():
		if artifacts_dir.current_is_dir():
			var candidate := "%s/%s/artifacts.json" % [
				ARTIFACTS_DIR,
				run_id,
			]
			if FileAccess.file_exists(candidate):
				var modified := FileAccess.get_modified_time(candidate)
				if modified > best_time:
					best_time = modified
					best_path = candidate
		run_id = artifacts_dir.get_next()
	artifacts_dir.list_dir_end()
	return best_path


## Normalizes a numeric JSON value to its string key form.
##
## Godot parses JSON integers as floats, and ``str(0.0)`` yields
## ``"0.0"`` — which would never match the ``"0"`` object keys in
## coverage.json. Normalizing through ``int()`` first guarantees a
## stable key on both sides of the lookup.
func _json_id_key(value: Variant) -> String:
	return str(int(value))


## Resolves the coverage artifact directory: ``[coverage] output_dir`` from
## ``res://gd-tools.toml`` when set, otherwise the zero-config default.
## ConfigFile cannot parse TOML, so a small line reader handles just the one
## key we need (# comments, $schema and quoted values included) and falls
## back safely to the default on anything malformed (F4).
func _coverage_dir() -> String:
	if not FileAccess.file_exists(CONFIG_PATH):
		return COVERAGE_DIR
	var file := FileAccess.open(CONFIG_PATH, FileAccess.READ)
	if file == null:
		return COVERAGE_DIR
	var section := ""
	var configured := ""
	while not file.eof_reached():
		var line := file.get_line().strip_edges()
		if line.is_empty() or line.begins_with("#"):
			continue
		if line.begins_with("["):
			var close := line.find("]")
			if close > 0:
				section = line.substr(1, close - 1).strip_edges()
				continue
		if section != "coverage":
			continue
		var equal := line.find("=")
		if equal < 0 or line.substr(0, equal).strip_edges() != "output_dir":
			continue
		configured = _toml_scalar(line.substr(equal + 1))
		break
	file.close()
	var dir := configured.trim_suffix("/")
	if dir.is_empty():
		return COVERAGE_DIR
	if dir.begins_with("res://") or dir.begins_with("user://"):
		return dir
	return "res://" + dir.trim_prefix("./")


## Decodes one TOML scalar: a single- or double-quoted value (optionally
## followed by an inline comment), or a bare value up to a "#" comment.
## The first closing quote always ends the value, even when a trailing
## comment itself ends with the same quote character (N2).
func _toml_scalar(raw: String) -> String:
	var value := raw.strip_edges()
	if value.length() >= 2:
		var quote := value[0]
		if quote == '"' or quote == "'":
			var closing := value.find(quote, 1)
			return value.substr(1, closing - 1) if closing > 0 else ""
	var comment := value.find("#")
	if comment >= 0:
		value = value.substr(0, comment).strip_edges()
	return value


func _load_json(path: String) -> Dictionary:
	var file := FileAccess.open(path, FileAccess.READ)
	if file == null:
		return {}
	var parsed: Variant = JSON.parse_string(file.get_as_text())
	if typeof(parsed) != TYPE_DICTIONARY:
		return {}
	return parsed


func _set_buttons_disabled(disabled: bool) -> void:
	# Every launch action is locked while a CLI child is active. Stop is
	# deliberately excluded so the user can still cancel the run.
	_run_button.disabled = disabled
	_coverage_button.disabled = disabled
	_run_file_button.disabled = disabled
	_run_selected_button.disabled = disabled
	_lint_button.disabled = disabled
	_format_button.disabled = disabled


func _on_run_tests_pressed() -> void:
	if _process_id > 0:
		return
	_pending_coverage = false
	_start_cli(["test"])


func _on_run_coverage_pressed() -> void:
	if _process_id > 0:
		return
	_pending_coverage = true
	_start_cli(["test", "--coverage"])


## Current Script Editor script, or null outside the editor / with no script.
func _current_editor_script() -> Script:
	if not Engine.is_editor_hint():
		return null
	var script_editor := EditorInterface.get_script_editor()
	if script_editor == null:
		return null
	return script_editor.get_current_script() as Script


func _current_editor_script_path() -> String:
	var script := _current_editor_script()
	if script == null:
		return ""
	return script.resource_path


func _current_editor_script_source() -> String:
	var script := _current_editor_script()
	if script == null:
		return ""
	return script.get_source_code()


## A script is runnable as a test when it extends GdToolsTest or follows the
## test_*.gd naming convention used by discovery.
func _is_test_script(
	script_path: String,
	script_source: String,
) -> bool:
	if script_path.is_empty():
		return false
	if script_source.contains("extends GdToolsTest"):
		return true
	return script_path.get_file().begins_with("test_")


## Converts a Godot resource path into the OS filesystem path the CLI needs.
## A ``res://`` path is virtual: ``gd-tools test`` joins positional paths to
## the project root and lint/format discovery treats it as missing (silently
## scanning zero files). globalize_path() works headlessly, so pure argument
## builders stay safe in a SceneTree probe (F1).
func _globalize_cli_path(path: String) -> String:
	if path.is_empty() or not path.begins_with("res://"):
		return path
	return ProjectSettings.globalize_path(path)


## Run File scopes a test run to the active script via the positional path
## argument. An empty result means there is nothing runnable.
func _build_test_file_arguments(
	script_path: String,
	script_source: String,
) -> Array:
	if not _is_test_script(script_path, script_source):
		return []
	return ["test", _globalize_cli_path(script_path)]


## Metadata of the currently selected Suite > Test tree item.
func _selected_tree_data() -> Dictionary:
	if _tree == null:
		return {}
	var selected := _tree.get_selected()
	if selected == null:
		return {}
	var metadata: Variant = selected.get_metadata(0)
	if typeof(metadata) != TYPE_DICTIONARY:
		return {}
	return metadata as Dictionary


## Run Selected turns tree metadata into a path-independent selector:
## --suite for a suite, --test for a single test, falling back to path scoping.
func _build_selected_arguments(data: Dictionary) -> Array:
	var kind := str(data.get("kind", ""))
	var name := str(data.get("name", ""))
	var script_path := str(data.get("script", ""))
	if kind == "suite" and not name.is_empty():
		return ["test", "--suite", name]
	if kind == "test" and not name.is_empty():
		return ["test", "--test", name]
	if not script_path.is_empty():
		return ["test", _globalize_cli_path(script_path)]
	return []


## Lint scopes to the active script when one is open, else to the project.
func _build_lint_arguments(path: String) -> Array:
	var args := ["lint"]
	if not path.is_empty():
		args.append(_globalize_cli_path(path))
	return args


## Formatting is non-destructive by default: --check reports what would
## change instead of rewriting files.
func _build_format_arguments(path: String) -> Array:
	var args := ["format", "--check"]
	if not path.is_empty():
		args.append(_globalize_cli_path(path))
	return args


## Shows a graceful message when an action has no script/selection to act on;
## no CLI child is started in that case.
func _report_no_action(message: String) -> void:
	_status_label.text = message
	_results_label.text = message


func _on_run_file_pressed() -> void:
	if _process_id > 0:
		return
	var path := _current_editor_script_path()
	var source := _current_editor_script_source()
	var arguments := _build_test_file_arguments(path, source)
	if arguments.is_empty():
		_report_no_action(
			"Run File: open a GdToolsTest script in the Script Editor first."
		)
		return
	_pending_coverage = false
	_start_cli(arguments)


func _on_run_selected_pressed() -> void:
	if _process_id > 0:
		return
	var arguments := _build_selected_arguments(_selected_tree_data())
	if arguments.is_empty():
		_report_no_action("Run Selected: select a suite or test in the tree first.")
		return
	_pending_coverage = false
	_start_cli(arguments)


func _on_lint_pressed() -> void:
	if _process_id > 0:
		return
	_start_cli(_build_lint_arguments(_current_editor_script_path()), RUN_MODE_LINT)


func _on_format_pressed() -> void:
	if _process_id > 0:
		return
	_start_cli(
		_build_format_arguments(_current_editor_script_path()),
		RUN_MODE_FORMAT,
	)


## Cancels the active child without touching stale artifact files. The
## completion handler sees _run_cancelled and renders the captured log only.
func _on_stop_pressed() -> void:
	if _process_id <= 0:
		return
	_run_cancelled = true
	OS.kill(_process_id)
	_status_label.text = "Stopping gd-tools..."
	_stop_button.disabled = true


## Called by plugin.gd:_exit_tree() so no child survives plugin unload.
func terminate_running_process() -> void:
	_run_cancelled = true
	if _process_id > 0:
		OS.kill(_process_id)
		_process_id = -1
	_close_pipes()


## Shows the stale banner forwarded from EditorPlugin.resource_saved.
func set_stale_indicator(stale: bool) -> void:
	if _stale_label == null:
		return
	_stale_label.visible = stale
	_stale_label.text = (
		"Coverage data is stale for the saved script — re-run coverage."
		if stale
		else ""
	)


func _build_ui() -> void:
	var margin := MarginContainer.new()
	margin.name = "Margin"
	margin.set_anchors_preset(Control.PRESET_FULL_RECT)
	margin.add_theme_constant_override("margin_left", 8)
	margin.add_theme_constant_override("margin_top", 8)
	margin.add_theme_constant_override("margin_right", 8)
	margin.add_theme_constant_override("margin_bottom", 8)
	add_child(margin)

	var layout := VBoxContainer.new()
	layout.name = "Layout"
	layout.size_flags_vertical = Control.SIZE_EXPAND_FILL
	margin.add_child(layout)

	# Seven actions do not fit on one row of a narrow dock. A two-column
	# grid wraps them into logical pairs. This is a plain container tree,
	# so the layout stays headless-buildable in a SceneTree probe.
	var buttons := GridContainer.new()
	buttons.name = "Buttons"
	buttons.columns = 2
	layout.add_child(buttons)

	_run_button = Button.new()
	_run_button.name = "RunTestsButton"
	_run_button.text = "Run Tests"
	_run_button.tooltip_text = "Run the full test suite (gd-tools test)"
	_run_button.pressed.connect(_on_run_tests_pressed)
	buttons.add_child(_run_button)

	_coverage_button = Button.new()
	_coverage_button.name = "RunCoverageButton"
	_coverage_button.text = "Run Coverage"
	_coverage_button.tooltip_text = (
		"Run tests with coverage and refresh the heatmap "
		+ "(gd-tools test --coverage)"
	)
	_coverage_button.pressed.connect(_on_run_coverage_pressed)
	buttons.add_child(_coverage_button)

	_run_file_button = Button.new()
	_run_file_button.name = "RunFileButton"
	_run_file_button.text = "Run File"
	_run_file_button.tooltip_text = (
		"Run tests in the script currently open in the Script Editor"
	)
	_run_file_button.pressed.connect(_on_run_file_pressed)
	buttons.add_child(_run_file_button)

	_run_selected_button = Button.new()
	_run_selected_button.name = "RunSelectedButton"
	_run_selected_button.text = "Run Selected"
	_run_selected_button.tooltip_text = (
		"Run the suite or test selected in the test tree"
	)
	_run_selected_button.pressed.connect(_on_run_selected_pressed)
	buttons.add_child(_run_selected_button)

	_lint_button = Button.new()
	_lint_button.name = "LintButton"
	_lint_button.text = "Lint"
	_lint_button.tooltip_text = (
		"Lint the current script, or the whole project when no script is open"
	)
	_lint_button.pressed.connect(_on_lint_pressed)
	buttons.add_child(_lint_button)

	_format_button = Button.new()
	_format_button.name = "FormatButton"
	_format_button.text = "Format"
	# Non-destructive by default: --check reports issues without rewriting.
	_format_button.tooltip_text = (
		"Check formatting without rewriting files "
		+ "(gd-tools format --check)"
	)
	_format_button.pressed.connect(_on_format_pressed)
	buttons.add_child(_format_button)

	_stop_button = Button.new()
	_stop_button.name = "StopButton"
	_stop_button.text = "Stop"
	_stop_button.tooltip_text = "Cancel the running gd-tools process"
	_stop_button.disabled = true
	_stop_button.pressed.connect(_on_stop_pressed)
	buttons.add_child(_stop_button)

	_status_label = Label.new()
	_status_label.name = "StatusLabel"
	_status_label.text = "Idle"
	_status_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	layout.add_child(_status_label)

	_stale_label = Label.new()
	_stale_label.name = "StaleLabel"
	_stale_label.visible = false
	_stale_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	layout.add_child(_stale_label)

	_tree = Tree.new()
	_tree.name = "TestTree"
	# Tree.headers_visible was removed in Godot 4.7; there are no columns, so
	# there is no header to hide. Assigning it aborted the rest of _build_ui().
	_tree.hide_root = true
	_tree.custom_minimum_size = Vector2(0.0, 140.0)
	_tree.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_tree.item_activated.connect(_on_tree_item_activated)
	layout.add_child(_tree)

	_results_label = RichTextLabel.new()
	_results_label.name = "ResultsLabel"
	_results_label.bbcode_enabled = true
	_results_label.selection_enabled = true
	_results_label.size_flags_vertical = Control.SIZE_EXPAND_FILL
	layout.add_child(_results_label)

	_log_label = RichTextLabel.new()
	_log_label.name = "LogLabel"
	# Raw CLI output is plain text, so BBCode stays disabled on the log.
	_log_label.bbcode_enabled = false
	_log_label.selection_enabled = true
	_log_label.custom_minimum_size = Vector2(0.0, 100.0)
	_log_label.size_flags_vertical = Control.SIZE_EXPAND_FILL
	layout.add_child(_log_label)
