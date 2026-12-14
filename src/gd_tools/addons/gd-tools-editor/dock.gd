@tool
extends Panel

## gd-tools dock panel.
##
## Provides Run Tests / Run Coverage / Stop buttons and a results area that
## shows captured CLI stdout/stderr, run diagnostics, and a coverage summary
## calculated with the CLI reporter's schema v10 semantics. The CLI is spawned
## with OS.execute_with_pipe() and drained non-blockingly from _process(), so
## the editor stays responsive and output is never lost on a fast failure.

const CLI_NAME := "gd-tools"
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

## Emitted after a coverage run finishes and the artifacts were read —
## the plugin connects this to the heatmap overlay's refresh.
signal coverage_updated

var _run_button: Button = null
var _coverage_button: Button = null
var _stop_button: Button = null
var _status_label: Label = null
var _results_label: RichTextLabel = null
var _log_label: RichTextLabel = null
var _stale_label: Label = null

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
func _snapshot_launch() -> void:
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
	_run_cancelled = false
	_captured_output = ""
	_stream_partials = {"stdout": "", "stderr": ""}
	if _log_label != null:
		_log_label.text = ""
	set_stale_indicator(false)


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
func _start_cli(arguments: Array) -> bool:
	_snapshot_launch()
	var executable := _resolve_cli_executable()
	if executable.is_empty():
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
		_status_label.text = "gd-tools not found"
		_results_label.text = MISSING_CLI_MESSAGE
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
	var summary := _read_test_summary(index, _latest_artifact_index())
	_render_results(summary, coverage_results, exit_code, diagnostics)


func _render_failure(
	exit_code: int,
	log_text: String,
	index_status: String,
	diagnostics: Array[String],
) -> void:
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


func _read_test_summary(index: Dictionary, index_path: String) -> Dictionary:
	if index.is_empty():
		return {}
	var totals := {"passed": 0, "failed": 0, "skipped": 0}
	var total_duration := 0.0
	var failures: Array = []
	for suite_entry: Dictionary in index.get("suites", []):
		var result_path: String = suite_entry.get("result", "")
		if result_path.is_empty():
			continue
		var suite_result := _load_json(result_path)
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
	_run_button.disabled = disabled
	_coverage_button.disabled = disabled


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

	var buttons := HBoxContainer.new()
	buttons.name = "Buttons"
	layout.add_child(buttons)

	_run_button = Button.new()
	_run_button.name = "RunTestsButton"
	_run_button.text = "Run Tests"
	_run_button.pressed.connect(_on_run_tests_pressed)
	buttons.add_child(_run_button)

	_coverage_button = Button.new()
	_coverage_button.name = "RunCoverageButton"
	_coverage_button.text = "Run Coverage"
	_coverage_button.pressed.connect(_on_run_coverage_pressed)
	buttons.add_child(_coverage_button)

	_stop_button = Button.new()
	_stop_button.name = "StopButton"
	_stop_button.text = "Stop"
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
