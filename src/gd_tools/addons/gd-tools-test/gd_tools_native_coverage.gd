class_name GdToolsNativeCoverage
extends RefCounted

## Transient native coverage collector for the gd-tools test runner.
##
## The Python side supplies the existing instrumentation plan. This
## class instruments scripts in memory, tracks hits through a static class
## callable, and writes the same JSON shape consumed by the Python reporter.

## Shared instrumentation core (branch validation, operand wrapping,
## header scanning, tracker injection, short-circuit derivation,
## payload assembly, atomic writes), deployed by ``gd-tools init``
## alongside the playtest autoload. This collector only owns native
## runner lifecycle: activate/write against static hit storage.
const CORE := preload("res://addons/gd-tools-coverage/coverage_core.gd")

## Instrumented-source cache written by the Python planner beside
## ``plan.json``. Reused across suites/workers when its header and source
## metadata still match; otherwise the collector falls back to live
## instrumentation from ``coverage_core.gd``.
const INSTRUMENTED_CACHE_FILE := "plan.instrumented.json"
const INSTRUMENTED_CACHE_VERSION := 1
const TRACKER_NAME := "GdToolsNativeCoverage"

static var _hits: Array[PackedInt64Array] = []
static var _active := false
static var _output_path := ""
static var _omitted: Array = []
static var _derived: Dictionary = {}
static var _cached_files: Dictionary = {}
static var _cache_hits := 0
static var _live_instrumentations := 0


static func activate(plan_path: String, output_path: String) -> bool:
	## Instrument all files in a plan and enable hit collection.
	_hits.clear()
	_active = false
	_output_path = output_path
	_omitted.clear()
	_derived.clear()
	_cached_files.clear()
	_cache_hits = 0
	_live_instrumentations = 0

	if plan_path.is_empty() or not FileAccess.file_exists(plan_path):
		push_error("[gd-tools] Native coverage plan not found: %s" % plan_path)
		return false

	var plan_file := FileAccess.open(plan_path, FileAccess.READ)
	if plan_file == null:
		push_error("[gd-tools] Unable to read native coverage plan: %s" % plan_path)
		return false
	var parsed: Variant = JSON.parse_string(plan_file.get_as_text())
	# Accept any schema version >= 1: the plan gained fields over time
	# (excluded_lines in v2) but the instrumentation contract is stable.
	if typeof(parsed) != TYPE_DICTIONARY or int(parsed.get("version", -1)) < 1:
		push_error("[gd-tools] Unsupported native coverage plan format")
		return false

	# Loud-failure handshake: refuse to activate on branch types this
	# collector does not implement. Instrumenting them would silently
	# mis-measure (unknown span entries wrap as ternary arms, unknown
	# spanless entries fire as line trackers), so the whole run must
	# fail instead of reporting numbers that look trustworthy but are
	# not.
	for file_data in parsed.get("files", []):
		for line_entry in file_data.get("lines", []):
			if CORE._validate_branch_type(line_entry):
				continue
			var type_name := str(line_entry.get("branch_type", ""))
			push_error(
				(
					"[gd-tools] Coverage plan uses unsupported branch type "
					+ "'%s' (point id %s in %s). The installed collector is "
					+ "older than the plan that produced it; update the "
					+ "gd-tools addons so instrumentation matches the plan."
				)
				% [
					type_name,
					str(line_entry.get("id", "?")),
					str(file_data.get("path", "?")),
				]
			)
			return false

	_cached_files = _load_instrumented_cache(plan_path, parsed)

	# R2: a target that cannot be instrumented is reported and skipped, not
	# fatal. This loop used to return on the first failure, which discarded
	# every file already instrumented and left _active false so nothing was
	# written at all -- one broken script cost the project its whole coverage.
	for file_data in parsed.get("files", []):
		_instrument_file(file_data)

	_active = true
	return true


static func hit(file_id: int, line_id: int) -> void:
	## Record one instrumented hit when coverage is active.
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


static func write() -> bool:
	## Write collected hits using the existing coverage JSON schema.
	if not _active or _output_path.is_empty():
		return false

	# Payload assembly (incl. short-circuit derivation) and the atomic
	# ``.tmp``-rename write live in the shared core.
	var data: Dictionary = CORE.build_coverage_json(_hits, _omitted, _derived)
	return CORE.write_json_atomic(_output_path, data)


static func _derive_short_hits() -> void:
	## Fold derived short-circuit arm hits into the recorded hit counts.
	CORE._derive_short_hits(_hits, _derived)


static func _instrument_file(file_data: Dictionary) -> bool:
	var path := str(file_data.get("path", ""))
	var file_id := int(file_data.get("file_id", -1))
	var lines: Array = file_data.get("lines", [])
	var warning_ignores: Array = file_data.get("warning_ignores", [])
	if path.is_empty() or file_id < 0 or lines.is_empty():
		return false

	if not FileAccess.file_exists(path):
		_record_omission(
			file_id,
			path,
			"Skipped uninstrumentable coverage target.",
			"The coverage plan references a file that no longer exists: " + path,
			"The plan is stale. Re-run with --no-cache to regenerate it."
		)
		return false

	var script := load(path) as GDScript
	if script == null:
		_record_omission(
			file_id,
			path,
			"Skipped uninstrumentable coverage target.",
			"The file exists but does not load as GDScript: " + path,
			"Fix the script, or exclude it from the plan."
		)
		return false

	var original_source := script.source_code
	var instrumented := ""
	var used_cache := false
	var cached_entry: Variant = _cached_files.get(path)
	if cached_entry is Dictionary:
		var plan_hash := str(file_data.get("source_hash", ""))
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
				original_source,
				file_id,
				lines,
				warning_ignores
		)
	script.source_code = instrumented
	var reload_error: int = script.reload(true)
	if reload_error != OK and used_cache:
		# The cached source failed to reload (for example a stale entry
		# that matched metadata): retry with live instrumentation before
		# reporting an omission.
		script.source_code = original_source
		script.reload(true)
		used_cache = false
		instrumented = _inject_trackers(
				original_source,
				file_id,
				lines,
				warning_ignores
		)
		script.source_code = instrumented
		reload_error = script.reload(true)
	if reload_error != OK:
		script.source_code = original_source
		script.reload(true)
		_record_omission(
			file_id,
			path,
			"Skipped uninstrumentable coverage target.",
			(
				"Trackers could not be injected, so the script did not reload "
				+ "(Godot error code %d): " % reload_error
			)
				+ path,
			(
				"The engine's SCRIPT ERROR lines logged above this warning name "
				+ "the failing construct in the instrumented source. If the "
				+ "reported line does not exist in the original file, the "
				+ "injected coverage code is at fault -- re-run with "
				+ "--no-cache to regenerate the plan, or exclude the file "
				+ "from the plan."
			)
		)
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


static func _derive_short_arms(file_id: int, lines: Array) -> void:
	## Pair each ``<op>_short`` point with its operator's site and right
	## point ids so :meth:`write` can derive short-circuit hits.
	## Pairing logic lives in the shared core; this wrapper only stores
	## the resulting pairs in the collector-owned ``_derived`` map.
	var pairs: Dictionary = CORE._derive_short_arms(lines)
	if not pairs.is_empty():
		_derived[file_id] = pairs


static func get_omitted() -> Array:
	## Targets that could not be instrumented, as {file_id, path, reason, fix}.
	return _omitted


static func get_instrumentation_stats() -> Dictionary:
	## Counts how files were instrumented in the last activate() call.
	return {
		"cache_hits": _cache_hits,
		"live": _live_instrumentations,
	}


static func _load_instrumented_cache(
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


static func _record_omission(
		file_id: int, path: String, what: String, cause: String, fix: String
) -> void:
	# R1: report an uninstrumentable target as a warning, never an error.
	# push_error escalates Godot to a non-zero exit, and test_runner.py turns
	# any returncode above 1 into a hard failure -- so one unrelated broken
	# script failed every test in the project. The plan-level checks in
	# activate() stay push_error: a missing, unreadable, or wrong-version plan
	# is not a per-target problem and genuinely is fatal.
	# R5: the structured entry rides the additive `omitted` key in the
	# coverage JSON and the runner's diagnostics, so the reason the collector
	# derived outlives the process that derived it.
	_omitted.append({"file_id": file_id, "path": path, "reason": cause, "fix": fix})
	push_warning(
		"[gd-tools] [Warning] " + what + "\n\n"
		+ "  Cause: " + cause + "\n"
		+ "  Fix:   " + fix
	)


# === Shared instrumentation delegations ===

# The implementations live in coverage_core.gd; these thin static
# wrappers keep the collector's historical helper names callable and
# pin the tracker symbol to GdToolsNativeCoverage.


static func _inject_trackers(
		source: String,
		file_id: int,
		lines: Array,
		warning_ignores: Array = []
) -> String:
	return CORE._inject_trackers(source, file_id, lines, warning_ignores)


static func _wrap_expression_operands(
		source: String,
		file_id: int,
		lines: Array
) -> String:
	return CORE._wrap_expression_operands(source, file_id, lines)


static func _wrap_spans(
		source: String,
		file_id: int,
		spans: Array,
		index: int,
		from: int,
		to: int
) -> String:
	return CORE._wrap_spans(source, file_id, spans, index, from, to)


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


static func _offset_of(source: String, line: int, col: int) -> int:
	return CORE._offset_of(source, line, col)
