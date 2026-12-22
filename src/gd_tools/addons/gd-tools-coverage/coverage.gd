class_name GdToolsCoverage
extends Node

## Coverage tracker autoload for gd-tools.
## Instruments GDScript source files with coverage tracking calls
## in _ready() using reload(true) (keep_state) so existing autoload
## instances pick up the instrumented code. Records line hit counts
## during GUT test execution. Tracker activation happens via
## pre_run_hook.gd's set_active(true) call after all autoloads have
## initialized.
##
## Playtest mode: when GD_TOOLS_COVERAGE_PLAYTEST=1 is set, the tracker
## activates itself (no test runtime or hook involved) and writes the
## coverage output periodically (GD_TOOLS_COVERAGE_PLAYTEST_INTERVAL,
## default 5s) and once more when the game exits, so a plain game run
## collects coverage while a human plays. The JSON output matches the
## post-run hook contract exactly.

## Shared instrumentation core (branch validation, operand wrapping,
## header scanning, tracker injection, short-circuit derivation,
## payload assembly, atomic writes). The native collector preloads
## the same module; this autoload only owns playtest-vs-hook lifecycle.
const CORE := preload("res://addons/gd-tools-coverage/coverage_core.gd")

## Tracker symbol injected into instrumented source. A ``class_name``
## static callable (not the ``_GDTCoverage`` autoload singleton) so
## instrumented ``static func`` bodies compile: autoload singleton
## lookup is not available inside static functions.
const TRACKER_NAME = "GdToolsCoverage"

## Instrumented-source cache written beside ``plan.json`` when a producer
## precomputed it for this tracker; otherwise files are instrumented live.
const INSTRUMENTED_CACHE_FILE := "plan.instrumented.json"
const INSTRUMENTED_CACHE_VERSION := 1

const PLAYTEST_ENV = "GD_TOOLS_COVERAGE_PLAYTEST"

const PLAYTEST_INTERVAL_ENV = "GD_TOOLS_COVERAGE_PLAYTEST_INTERVAL"

const DEFAULT_PLAYTEST_INTERVAL: float = 5.0

## Hit storage is class-level (static) so the ``GdToolsCoverage.hit``
## static entrypoints used by instrumented code — including inside
## ``static func`` bodies, where the autoload node is unreachable —
## record into exactly the storage the ``_GDTCoverage`` instance
## reads via ``get_hits()``. Instance methods below access the same
## static storage.
static var _hits: Array[PackedInt64Array] = []
static var _derived: Dictionary = {}

static var _active: bool = false

static var _cache_hits: int = 0
static var _live_instrumentations: int = 0

var _plan: Dictionary = {}

var _cached_files: Dictionary = {}

var _omitted: Array = []

var _playtest_active: bool = false

var _playtest_output_path: String = ""

var _playtest_timer: Timer = null


func _ready() -> void:
	# Instrument files when GD_TOOLS_COVERAGE_PLAN is set.
	# Uses reload(true) (keep_state) so scripts with existing instances
	# (e.g. other autoloads) are reloaded without discarding them.
	var plan_path: String = OS.get_environment("GD_TOOLS_COVERAGE_PLAN")
	if plan_path.is_empty():
		return

	_plan = _load_plan(plan_path)
	if _plan.is_empty():
		return

	if not _validate_plan(_plan):
		_plan = {}
		return

	_cached_files = _load_instrumented_cache(plan_path, _plan)
	_cache_hits = 0
	_live_instrumentations = 0

	var files: Array = _plan.get("files", [])
	if files.is_empty():
		print("[gd-tools] [Warning] Coverage plan has no files to instrument.")
		return

	_instrument_files()

	if OS.get_environment(PLAYTEST_ENV) == "1":
		_start_playtest_mode()
		return

	# _active remains false — the pre-run hook will activate the tracker
	# via set_active(true) after all autoloads have initialized.


static func hit(file_id: int, line_id: int) -> void:
	# Single bool check for minimal overhead when inactive. Static so
	# instrumented `static func` bodies can record hits before (and
	# without) any autoload instance being reachable.
	if not _active:
		return
	# Hot path: flat packed-array increment inlined to avoid a second static
	# call per executed line. Mirrors CORE.record_hit.
	if file_id < 0 or line_id < 0:
		return
	if file_id >= _hits.size():
		_hits.resize(file_id + 1)
	var file_hits: PackedInt64Array = _hits[file_id]
	if line_id >= file_hits.size():
		file_hits.resize(line_id + 1)
		_hits[file_id] = file_hits
	_hits[file_id][line_id] = _hits[file_id][line_id] + 1


static func hit_ret(file_id: int, line_id: int, value: Variant) -> Variant:
	## Record one instrumented hit and pass the tracked value through.
	##
	## Injected around ternary operands and boolean-operator sites/right
	## operands so each arm is measured exactly when it evaluates, without
	## re-evaluating the condition.
	hit(file_id, line_id)
	return value


static func hit_bool(file_id: int, true_id: int, false_id: int, value: Variant) -> Variant:
	## Record exactly one boolean-arm hit and pass the value through.
	##
	## Injected around assert conditions: the condition's truth decides
	## which of the two arms is recorded, and the value continues into
	## the assert itself. One wrapper call therefore records exactly one
	## of assert_true / assert_false per evaluation.
	hit(file_id, true_id if value else false_id)
	return value


func get_hits() -> Array:
	## Flat hit table indexed by file id, then point id (PackedInt64Array).
	return _hits


func get_omitted() -> Array:
	## Targets that could not be instrumented, as {file_id, path, reason, fix}.
	return _omitted


func get_instrumentation_stats() -> Dictionary:
	## Count how files were instrumented by the last _ready() call.
	return {"cache_hits": _cache_hits, "live": _live_instrumentations}


func reset() -> void:
	_hits.clear()
	_derived.clear()
	_omitted.clear()


func set_active(active: bool) -> void:
	_active = active


func is_active() -> bool:
	return _active


# === Playtest mode ===


func _notification(what: int) -> void:
	# The windowed game closing is the primary exit path during play.
	if what == NOTIFICATION_WM_CLOSE_REQUEST:
		_stop_playtest(true)


func _exit_tree() -> void:
	# Covers SceneTree.quit() and editor/engine shutdown, where the
	# window-close notification is not delivered.
	_stop_playtest(true)


func _start_playtest_mode() -> void:
	# Self-activate: there is no test runtime to call set_active(true),
	# and the pre-run hook is never involved in a plain game run.
	_playtest_active = true
	set_active(true)
	_playtest_output_path = OS.get_environment("GD_TOOLS_COVERAGE_OUTPUT")
	if _playtest_output_path.is_empty():
		_log_warning(
			"Playtest coverage cannot write output.",
			"GD_TOOLS_COVERAGE_OUTPUT environment variable is not set.",
			"Set GD_TOOLS_COVERAGE_OUTPUT to a writable file path."
		)
		return

	var timer := Timer.new()
	timer.wait_time = _resolve_playtest_interval()
	timer.timeout.connect(_write_playtest_snapshot)
	add_child(timer)
	timer.start()
	_playtest_timer = timer


func _resolve_playtest_interval() -> float:
	var raw: String = OS.get_environment(PLAYTEST_INTERVAL_ENV)
	if raw.is_empty():
		return DEFAULT_PLAYTEST_INTERVAL
	var value: float = raw.to_float()
	if value <= 0.0:
		_log_warning(
			"Invalid playtest flush interval.",
			"GD_TOOLS_COVERAGE_PLAYTEST_INTERVAL is not a positive number: " + raw,
			"Set a positive number of seconds, or unset the variable to use "
			+ "the %.1fs default." % DEFAULT_PLAYTEST_INTERVAL
		)
		return DEFAULT_PLAYTEST_INTERVAL
	return value


func _stop_playtest(flush: bool) -> void:
	# One-shot: both the window-close notification and tree exit funnel
	# here, so the final write happens exactly once.
	if not _playtest_active:
		return
	_playtest_active = false
	if _playtest_output_path.is_empty():
		# _start_playtest_mode already warned about the missing output
		# path; do not spam another error on every shutdown flush.
		return
	if _playtest_timer != null:
		_playtest_timer.stop()
		_playtest_timer.queue_free()
		_playtest_timer = null
	if flush:
		_write_playtest_snapshot(true)


func _write_playtest_snapshot(final: bool = false) -> void:
	var data: Dictionary = _build_coverage_json(_hits, _omitted)
	if not _write_json(_playtest_output_path, data):
		return
	if final:
		_log_summary(_hits, _playtest_output_path)


func _build_coverage_json(
		hits: Array[PackedInt64Array], omitted: Array = []
) -> Dictionary:
	# Matches the post-run hook output contract exactly so every
	# reporter consumes playtest sessions unchanged. Payload assembly
	# and short-circuit derivation live in the shared core.
	return CORE.build_coverage_json(hits, omitted, _derived)


func _write_json(path: String, data: Dictionary) -> bool:
	var dir_path: String = path.get_base_dir()
	if not dir_path.is_empty() and not DirAccess.dir_exists_absolute(dir_path):
		var err: int = DirAccess.make_dir_recursive_absolute(dir_path)
		if err != OK:
			_log_error(
				"Cannot create output directory.",
				"Failed to create directory: " + dir_path,
				"Check permissions and path validity."
			)
			return false

	# Atomic write (``.tmp`` sibling renamed over the target) via the
	# shared core, so a killed playtest cannot leave a truncated
	# payload that reporters would read as a valid session.
	if not CORE.write_json_atomic(path, data):
		_log_error(
			"Cannot write coverage output.",
			"Cannot open file for writing: " + path,
			"Check file permissions and path validity."
		)
		return false
	return true


func _log_summary(hits: Array[PackedInt64Array], output_path: String) -> String:
	var total_files: int = 0
	var total_lines: int = 0
	for file_id in range(hits.size()):
		var file_hits: PackedInt64Array = hits[file_id]
		if file_hits.is_empty():
			continue
		total_files += 1
		for count in file_hits:
			if count > 0:
				total_lines += 1
	var summary := (
		"[gd-tools] Coverage summary: %d files, %d lines tracked, output: %s"
		% [total_files, total_lines, output_path]
	)
	print(summary)
	return summary


# === Instrumentation logic (moved from pre_run_hook.gd) ===


func _instrument_files() -> int:
	var files: Array = _plan.get("files", [])
	var count: int = 0
	for file_entry in files:
		if _instrument_file(file_entry):
			count += 1
	return count


func _instrument_file(file_entry: Dictionary) -> bool:
	var path: String = file_entry.get("path", "")
	var file_id: int = int(file_entry.get("file_id", -1))
	var lines: Array = file_entry.get("lines", [])

	if lines.is_empty():
		return false

	# R4: a path that does not exist and a file that will not load are the
	# same control flow but different problems. One means the plan is stale;
	# the other means the script is a real defect. FileAccess.file_exists is
	# what separates them -- load() returns null for both.
	if not FileAccess.file_exists(path):
		_record_omission(
			file_id,
			path,
			"Skipped uninstrumentable script.",
			"The coverage plan references a file that no longer exists: " + path,
			"The plan is stale. Re-run with --no-cache to regenerate it."
		)
		return false

	var script = load(path) as GDScript
	if script == null:
		_record_omission(
			file_id,
			path,
			"Skipped uninstrumentable script.",
			"The file exists but does not load as GDScript: " + path,
			"Fix the script, or exclude it from the plan."
		)
		return false

	var warning_ignores: Array = file_entry.get("warning_ignores", [])
	var original_source: String = script.source_code
	var instrumented := ""
	var used_cache := false
	var cached_entry: Variant = _cached_files.get(path)
	if cached_entry is Dictionary:
		var plan_hash := str(file_entry.get("source_hash", ""))
		var raw_hash := str(cached_entry.get("raw_sha256", ""))
		if (
				int(cached_entry.get("file_id", -1)) == file_id
				and plan_hash == str(cached_entry.get("source_hash", ""))
				and not raw_hash.is_empty()
				and "sha256:" + FileAccess.get_sha256(path) == raw_hash
		):
			var cached_source := str(cached_entry.get("instrumented", ""))
			if not cached_source.is_empty():
				instrumented = cached_source
				used_cache = true
	if not used_cache:
		instrumented = _inject_trackers(
				original_source, file_id, lines, warning_ignores
		)
	script.source_code = instrumented
	var err: int = script.reload(true)
	if err != OK and used_cache:
		script.source_code = original_source
		script.reload(true)
		used_cache = false
		instrumented = _inject_trackers(
				original_source, file_id, lines, warning_ignores
		)
		script.source_code = instrumented
		err = script.reload(true)
	if err != OK:
		_record_omission(
			file_id,
			path,
			"Skipped uninstrumentable script.",
			"Trackers could not be injected, so the script did not reload: " + path,
			"Fix the script's own syntax, or exclude it from the plan."
		)
		script.source_code = original_source
		script.reload(true)
		return false

	if used_cache:
		_cache_hits += 1
	else:
		_live_instrumentations += 1

	# R3: seed an empty entry so files[] is the instrumented set rather than
	# the hit set. Without it an instrumented-but-unexecuted file is absent
	# from the output and cannot be told apart from one that failed to
	# instrument at all. Phase 1 verified an empty hits object scores
	# identically to an absent entry in every renderer, so this reports no
	# change to any percentage.
	CORE.seed_file(_hits, file_id)
	_derive_short_arms(file_id, lines)
	return true


func _derive_short_arms(file_id: int, lines: Array) -> void:
	## Pair each ``<op>_short`` point with its operator's site and right
	## point ids so coverage aggregation can derive short-circuit hits.
	## Pairing logic lives in the shared core; this wrapper only stores
	## the resulting pairs in the collector-owned ``_derived`` map.
	var pairs: Dictionary = CORE._derive_short_arms(lines)
	if not pairs.is_empty():
		_derived[file_id] = pairs


func _derive_short_hits(hits: Array[PackedInt64Array]) -> void:
	## Fold derived short-circuit arm hits into the recorded hit counts.
	CORE._derive_short_hits(hits, _derived)


# === Shared instrumentation delegations ===

# The implementations live in coverage_core.gd; these thin static
# wrappers keep the collector's historical helper names callable
# (including via the _GDTCoverage instance) and pin the tracker
# symbol to GdToolsCoverage.


static func _extract_indent(line: String) -> String:
	return CORE._extract_indent(line)


static func _detect_body_indent(
		source_lines: PackedStringArray, pattern_index: int
) -> String:
	return CORE._detect_body_indent(source_lines, pattern_index)


static func _find_header_end(
		source_lines: PackedStringArray, start_index: int
) -> int:
	return CORE._find_header_end(source_lines, start_index)


static func _inject_trackers(
		source: String,
		file_id: int,
		lines: Array,
		warning_ignores: Array = []
) -> String:
	return CORE._inject_trackers(
			source, file_id, lines, warning_ignores, TRACKER_NAME
	)


static func _offset_of(source: String, line: int, col: int) -> int:
	return CORE._offset_of(source, line, col)


static func _wrap_expression_operands(
		source: String,
		file_id: int,
		lines: Array,
		tracker_name: String = TRACKER_NAME
) -> String:
	return CORE._wrap_expression_operands(source, file_id, lines, tracker_name)


static func _wrap_spans(
		source: String,
		file_id: int,
		spans: Array,
		index: int,
		from: int,
		to: int,
		tracker_name: String = TRACKER_NAME
) -> String:
	return CORE._wrap_spans(source, file_id, spans, index, from, to, tracker_name)


func _load_instrumented_cache(
		plan_path: String, plan: Dictionary
) -> Dictionary:
	## Load the instrumented-source cache beside plan_path when it matches
	## this plan, tracker, addon, Godot version and per-file metadata.
	var cache_path := plan_path.get_base_dir().path_join(INSTRUMENTED_CACHE_FILE)
	if not FileAccess.file_exists(cache_path):
		return {}
	var cache_file := FileAccess.open(cache_path, FileAccess.READ)
	if cache_file == null:
		return {}
	var parsed_cache: Variant = JSON.parse_string(cache_file.get_as_text())
	cache_file = null
	if typeof(parsed_cache) != TYPE_DICTIONARY:
		return {}
	if int(parsed_cache.get("cache_version", -1)) != INSTRUMENTED_CACHE_VERSION:
		return {}
	if int(parsed_cache.get("plan_version", -1)) != int(plan.get("version", -1)):
		return {}
	if str(parsed_cache.get("tracker", "")) != TRACKER_NAME:
		return {}
	if str(parsed_cache.get("addon_version", "")) != _addon_version_string():
		return {}
	if str(parsed_cache.get("godot_version", "")) != _godot_version_string():
		return {}
	var entries: Variant = parsed_cache.get("files")
	if not (entries is Array):
		return {}
	var by_path: Dictionary = {}
	for entry in entries:
		if not (entry is Dictionary):
			continue
		var path := str(entry.get("path", ""))
		if path.is_empty():
			continue
		var instrumented: Variant = entry.get("instrumented")
		if not (instrumented is String) or str(instrumented).is_empty():
			continue
		by_path[path] = entry
	return by_path


static func _addon_version_string() -> String:
	var version_path := "res://addons/gd-tools-coverage/_version.txt"
	if not FileAccess.file_exists(version_path):
		return ""
	return FileAccess.get_file_as_string(version_path).strip_edges()


static func _godot_version_string() -> String:
	var info := Engine.get_version_info()
	return "%d.%d.%d" % [
		int(info.get("major", 0)),
		int(info.get("minor", 0)),
		int(info.get("patch", 0)),
	]


func _load_plan(path: String) -> Dictionary:
	if not FileAccess.file_exists(path):
		_log_error(
			"Failed to load coverage plan.",
			"File not found: " + path,
			"Ensure GD_TOOLS_COVERAGE_PLAN points to a valid plan JSON file."
		)
		return {}

	var f = FileAccess.open(path, FileAccess.READ)
	if f == null:
		_log_error(
			"Failed to load coverage plan.",
			"Cannot open file: " + path,
			"Check file permissions and try again."
		)
		return {}

	var content: String = f.get_as_text()
	f = null

	var parsed = JSON.parse_string(content)
	if not (parsed is Dictionary):
		_log_error(
			"Failed to parse coverage plan JSON.",
			"Invalid JSON in file: " + path,
			"Validate the JSON syntax and try again."
		)
		return {}

	return parsed


func _validate_plan(plan: Dictionary) -> bool:
	if not plan.has("version"):
		_log_error(
			"Invalid coverage plan structure.",
			"Missing 'version' key.",
			"Ensure the plan JSON has a 'version' field."
		)
		return false

	if not plan.has("files") or not (plan["files"] is Array):
		_log_error(
			"Invalid coverage plan structure.",
			"Missing or invalid 'files' key.",
			"Ensure the plan JSON has a 'files' array."
		)
		return false

	for file_entry in plan["files"]:
		if not _validate_file_entry(file_entry):
			return false

	return true


func _validate_file_entry(file_entry: Variant) -> bool:
	if not (file_entry is Dictionary):
		_log_error(
			"Invalid coverage plan structure.",
			"File entry is not an object.",
			"Ensure each file in 'files' is a JSON object."
		)
		return false

	if not file_entry.has("file_id"):
		_log_error(
			"Invalid coverage plan structure.",
			"File entry missing 'file_id'.",
			"Ensure each file has a 'file_id' field."
		)
		return false

	if not file_entry.has("path"):
		_log_error(
			"Invalid coverage plan structure.",
			"File entry missing 'path'.",
			"Ensure each file has a 'path' field."
		)
		return false

	if not file_entry.has("lines") or not (file_entry["lines"] is Array):
		_log_error(
			"Invalid coverage plan structure.",
			"Missing or invalid 'lines' key.",
			"Ensure each file has a 'lines' array."
		)
		return false

	return _validate_line_entries(file_entry["lines"])


func _validate_line_entries(lines: Array) -> bool:
	for line_entry in lines:
		if not (line_entry is Dictionary) or not line_entry.has("line") or not line_entry.has("id"):
			_log_error(
				"Invalid coverage plan structure.",
				"Line entry missing 'line' or 'id' key.",
				"Ensure each line entry has 'line' and 'id' fields."
			)
			return false
		if not _validate_branch_type(line_entry):
			return false

	return true


func _validate_branch_type(line_entry: Dictionary) -> bool:
	## Reject plans carrying branch types this collector cannot measure.
	##
	## Loud-failure handshake: instrumenting an unknown branch type would
	## silently mis-measure the unknown arms, so the plan is rejected
	## instead of reporting numbers that look trustworthy but are not.
	if CORE._validate_branch_type(line_entry):
		return true
	var type_name := str(line_entry.get("branch_type", ""))
	_log_error(
		"Unsupported coverage plan.",
		(
			"Branch type '%s' (point id %s) is not implemented by this "
			+ "collector."
		) % [type_name, str(line_entry.get("id", "?"))],
		"Update the gd-tools addons so the collector matches the plan "
		+ "version."
	)
	return false


func _log_error(what: String, cause: String, fix: String) -> void:
	push_error(
		"[gd-tools] [Error] " + what + "\n\n" + "  Cause: " + cause + "\n" + "  Fix:   " + fix
	)


func _log_warning(what: String, cause: String, fix: String) -> void:
	# R1: report an uninstrumentable target as a warning, never an error.
	# push_error escalates Godot to a non-zero exit, and test_runner.py turns
	# any returncode above 1 into a hard failure -- so one unrelated broken
	# script failed every test in the project. _log_error is deliberately left
	# intact for the plan-level failures above, which really are fatal.
	push_warning(
		"[gd-tools] [Warning] " + what + "\n\n" + "  Cause: " + cause + "\n" + "  Fix:   " + fix
	)


func _record_omission(
		file_id: int, path: String, what: String, cause: String, fix: String
) -> void:
	# R5: record the omission structurally so the additive `omitted` key in
	# the coverage JSON carries the reason the collector derived, while the
	# console keeps the same warning it has always printed.
	_omitted.append({"file_id": file_id, "path": path, "reason": cause, "fix": fix})
	_log_warning(what, cause, fix)
