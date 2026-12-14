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

const TRACKER_NAME = "_GDTCoverage"

## Every branch_type this collector knows how to measure. A plan that
## carries anything else was produced by a newer plan generator than
## this collector implements; instrumenting it would silently
## mis-measure the unknown arms, so the plan is rejected instead.
const KNOWN_BRANCH_TYPES: Array[String] = [
	"if_true",
	"elif_true",
	"if_false",
	"loop_body",
	"match_case",
	"ternary_true",
	"ternary_false",
	"and_site",
	"and_right",
	"and_short",
	"or_site",
	"or_right",
	"or_short",
	"assert_true",
	"assert_false",
]

const PLAYTEST_ENV = "GD_TOOLS_COVERAGE_PLAYTEST"

const PLAYTEST_INTERVAL_ENV = "GD_TOOLS_COVERAGE_PLAYTEST_INTERVAL"

const DEFAULT_PLAYTEST_INTERVAL: float = 5.0

var _hits: Dictionary = {}
var _derived: Dictionary = {}

var _active: bool = false

var _plan: Dictionary = {}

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


func hit(file_id: int, line_id: int) -> void:
	# Single bool check for minimal overhead when inactive.
	if not _active:
		return
	if not _hits.has(file_id):
		_hits[file_id] = {}
	if not _hits[file_id].has(line_id):
		_hits[file_id][line_id] = 0
	_hits[file_id][line_id] += 1


func hit_ret(file_id: int, line_id: int, value: Variant) -> Variant:
	## Record one instrumented hit and pass the tracked value through.
	##
	## Injected around ternary operands and boolean-operator sites/right
	## operands so each arm is measured exactly when it evaluates, without
	## re-evaluating the condition.
	hit(file_id, line_id)
	return value


func hit_bool(file_id: int, true_id: int, false_id: int, value: Variant) -> Variant:
	## Record exactly one boolean-arm hit and pass the value through.
	##
	## Injected around assert conditions: the condition's truth decides
	## which of the two arms is recorded, and the value continues into
	## the assert itself. One wrapper call therefore records exactly one
	## of assert_true / assert_false per evaluation.
	hit(file_id, true_id if value else false_id)
	return value


func get_hits() -> Dictionary:
	return _hits


func get_omitted() -> Array:
	## Targets that could not be instrumented, as {file_id, path, reason, fix}.
	return _omitted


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


func _build_coverage_json(hits: Dictionary, omitted: Array = []) -> Dictionary:
	# Matches the post-run hook output contract exactly so every
	# reporter consumes playtest sessions unchanged.
	var files: Array = []
	_derive_short_hits(hits)
	for file_id in hits:
		var file_hits: Dictionary = hits[file_id]
		var hits_dict: Dictionary = {}
		for line_id in file_hits:
			hits_dict[str(line_id)] = file_hits[line_id]
		files.append({"file_id": int(file_id), "hits": hits_dict})
	var data := {
		"version": 1,
		"generated_at": Time.get_datetime_string_from_system(true, false) + "Z",
		"files": files
	}
	if not omitted.is_empty():
		data["omitted"] = omitted
	return data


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

	var file = FileAccess.open(path, FileAccess.WRITE)
	if file == null:
		_log_error(
			"Cannot write coverage output.",
			"Cannot open file for writing: " + path,
			"Check file permissions and path validity."
		)
		return false

	file.store_string(JSON.stringify(data, "  "))
	file = null
	return true


func _log_summary(hits: Dictionary, output_path: String) -> String:
	var total_files: int = hits.size()
	var total_lines: int = 0
	for file_id in hits:
		total_lines += hits[file_id].size()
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

	var original_source: String = script.source_code
	var instrumented: String = _inject_trackers(original_source, file_id, lines)
	script.source_code = instrumented
	var err: int = script.reload(true)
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

	# R3: seed an empty entry so files[] is the instrumented set rather than
	# the hit set. Without it an instrumented-but-unexecuted file is absent
	# from the output and cannot be told apart from one that failed to
	# instrument at all. Phase 1 verified an empty hits object scores
	# identically to an absent entry in every renderer, so this reports no
	# change to any percentage.
	if not _hits.has(file_id):
		_hits[file_id] = {}
	_derive_short_arms(file_id, lines)
	return true


func _derive_short_arms(file_id: int, lines: Array) -> void:
	## Pair each ``<op>_short`` point with its operator's site and right
	## point ids so coverage aggregation can derive short-circuit hits.
	##
	## Short-circuit arms have no span of their own: the collector records
	## the site whenever the whole expression evaluates and each right arm
	## whenever that right operand evaluates. The plan emits, per operator
	## node, ``site -> right_0 -> short_0 -> right_1 -> short_1 -> ...``,
	## so each short arm is the evaluations its preceding link reached but
	## the next right operand never did: ``short_0 = site - right_0`` and,
	## for ``k >= 1``, ``short_k = right_{k-1} - right_k``. Pairing every
	## short with the site would overcount later links in a chain (with
	## ``a`` false in ``a and b and c``, both shorts would fire although
	## the second operator was never reached). So ``prev_arm`` starts at
	## the site for a new operator node (reset on each ``<op>_site``,
	## which also drops any stale right from a nested or mixed operator)
	## and advances to each right operand after its short arm is paired.
	var prev_arm_by_operator: Dictionary = {}
	var last_right: Dictionary = {}
	var pairs: Dictionary = {}
	for entry in lines:
		var branch_type := str(entry.get("branch_type", ""))
		if branch_type.ends_with("_site"):
			var site_operator := branch_type.trim_suffix("_site")
			prev_arm_by_operator[site_operator] = int(entry["id"])
			last_right.erase(site_operator)
		elif branch_type.ends_with("_right"):
			last_right[branch_type.trim_suffix("_right")] = int(entry["id"])
		elif branch_type.ends_with("_short"):
			var operator := branch_type.trim_suffix("_short")
			if prev_arm_by_operator.has(operator) and last_right.has(operator):
				pairs[int(entry["id"])] = [
					prev_arm_by_operator[operator],
					last_right[operator],
				]
				prev_arm_by_operator[operator] = last_right[operator]
	if not pairs.is_empty():
		_derived[file_id] = pairs


func _derive_short_hits(hits: Dictionary) -> void:
	## Fold derived short-circuit arm hits into the recorded hit counts.
	##
	## ``short = site - right`` clamped at zero: a negative result would
	## mean the wrap double-fired, which is a defect, not a measurement.
	for file_id in _derived:
		if not hits.has(file_id):
			continue
		var pairs: Dictionary = _derived[file_id]
		for short_id in pairs:
			var site_hits := int(hits[file_id].get(pairs[short_id][0], 0))
			var right_hits := int(hits[file_id].get(pairs[short_id][1], 0))
			var short_hits := maxi(0, site_hits - right_hits)
			if short_hits > 0:
				hits[file_id][short_id] = short_hits


static func _extract_indent(line: String) -> String:
	var indent: String = ""
	for c in line:
		if c == " " or c == "\t":
			indent += c
		else:
			break
	return indent


static func _detect_body_indent(source_lines: PackedStringArray, pattern_index: int) -> String:
	# Scan lines after the pattern line to find the next non-empty line
	# and use its indentation as the body indent.
	var i: int = pattern_index + 1
	while i < source_lines.size():
		var line: String = source_lines[i]
		if not line.strip_edges().is_empty():
			return _extract_indent(line)
		i += 1
	# Fallback: if no non-empty line found, use the pattern indent plus one tab.
	return _extract_indent(source_lines[pattern_index]) + "\t"


static func _find_header_end(source_lines: PackedStringArray, start_index: int) -> int:
	## Scan forward from a branch header start line to its terminating colon.
	##
	## Returns the 0-based line index holding the trailing `:` at
	## bracket-depth 0 outside strings and comments, or -1 when it cannot
	## be resolved. The
	## caller fails open on -1 by keeping the historical insertion position
	## rather than corrupting the source. Port of the native collector's
	## `_find_header_end` in `gd_tools_native_coverage.gd`.
	var size := source_lines.size()
	if start_index < 0 or start_index >= size:
		return -1
	var depth := 0
	var in_single := ""
	var in_triple := ""
	var escaped := false
	var i := start_index
	while i < size:
		var line := source_lines[i]
		var last_code := ""
		var j := 0
		var length := line.length()
		while j < length:
			if not in_triple.is_empty():
				if escaped:
					escaped = false
					j += 1
					continue
				if line.substr(j, 1) == "\\":
					escaped = true
					j += 1
					continue
				if line.substr(j, 3) == in_triple:
					in_triple = ""
					j += 3
					continue
				j += 1
				continue
			if not in_single.is_empty():
				if escaped:
					escaped = false
					j += 1
					continue
				if line.substr(j, 1) == "\\":
					escaped = true
					j += 1
					continue
				if line.substr(j, 1) == in_single:
					in_single = ""
					j += 1
					continue
				j += 1
				continue
			var ch := line.substr(j, 1)
			if ch == "#":
				break
			if ch == "\"" or ch == "'":
				var triple := ch + ch + ch
				if line.substr(j, 3) == triple:
					in_triple = triple
					escaped = false
					j += 3
					continue
				in_single = ch
				escaped = false
				j += 1
				continue
			if ch == "(" or ch == "[" or ch == "{":
				depth += 1
				last_code = ch
				j += 1
				continue
			if ch == ")" or ch == "]" or ch == "}":
				depth = maxi(0, depth - 1)
				last_code = ch
				j += 1
				continue
			if ch == ":":
				if depth == 0:
					# MED-1: only a trailing header colon terminates the
					# header. A colon with more code after it on the line
					# is a type annotation (`for x: int in [...]`) or an
					# inline block; keep scanning and fail open to -1 for
					# single-line inline statements.
					var rest := line.substr(j + 1).strip_edges()
					if rest.is_empty() or rest.begins_with("#"):
						return i
				last_code = ch
				j += 1
				continue
			if ch == " " or ch == "\t" or ch == "\r":
				j += 1
				continue
			if ch == "\\":
				last_code = ch
				j += 1
				continue
			last_code = ch
			j += 1
		if not in_single.is_empty():
			in_single = ""
			escaped = false
		else:
			escaped = false
		if depth > 0 or last_code == "\\":
			i += 1
			continue
		return -1
	return -1


static func _inject_trackers(source: String, file_id: int, lines: Array) -> String:
	var wrapped := _wrap_expression_operands(source, file_id, lines)
	var source_lines: PackedStringArray = wrapped.split("\n")
	var sorted_lines: Array = lines.duplicate(true)
	sorted_lines.sort_custom(func(a, b): return int(a["line"]) > int(b["line"]))
	for entry in sorted_lines:
		# Ternary and boolean-operator arms are instrumented by wrapping
		# their operand text (see _wrap_expression_operands); a
		# line-inserted hit() on the shared anchor line fires both arms
		# in lockstep and can never report an uncovered arm.
		if entry.get("operand_span") != null:
			continue
		# Short-circuit arms are derived at aggregation as site - right; a
		# line-inserted hit() would fire whenever the statement runs
		# rather than when the operator skipped its right operand.
		if str(entry.get("branch_type", "")).ends_with("_short"):
			continue
		var target_line_num: int = int(entry["line"])
		var line_id: int = int(entry["id"])
		var target_index: int = target_line_num - 1
		if target_index < 0 or target_index >= source_lines.size():
			continue
		var target_line: String = source_lines[target_index]
		var branch_type = entry.get("branch_type", "")
		if branch_type == null:
			branch_type = ""
		var insert_index: int
		var indent: String
		if branch_type in ["match_case", "if_false", "elif_true", "if_true", "loop_body"]:
			# Inject AFTER the branch header (inside the body).
			# match_case patterns, if/elif/else headers, and loop headers
			# must have trackers placed inside their body — injecting before
			# these lines would record a hit even when the branch or loop
			# body never runs, and inserting a statement between an
			# if/elif/else keyword chain and its body breaks the GDScript
			# block structure (orphaned else/elif = syntax error). A
			# multiline header is resolved to its terminating colon line;
			# when that cannot be resolved (-1), fail open to just after
			# the recorded line.
			var header_end := _find_header_end(source_lines, target_index)
			var pattern_index: int = target_index
			if header_end >= 0:
				pattern_index = header_end
				insert_index = header_end + 1
			else:
				insert_index = target_index + 1
			indent = _detect_body_indent(source_lines, pattern_index)
		else:
			# Inject BEFORE the tracked line (existing behavior)
			insert_index = target_index
			indent = _extract_indent(target_line)
		var tracker_call: String = "%s%s.hit(%d, %d)" % [indent, TRACKER_NAME, file_id, line_id]
		source_lines.insert(insert_index, tracker_call)
	return "\n".join(source_lines)


static func _offset_of(source: String, line: int, col: int) -> int:
	## Absolute character offset of a 1-based line/column position, or -1.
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


static func _wrap_expression_operands(source: String, file_id: int, lines: Array) -> String:
	## Replace each tracked operand with a value-preserving tracker call.
	##
	## The plan records the source span of every ternary arm operand and
	## boolean-operator site/right operand. Wrapping the operand records
	## the arm's hit exactly when that operand evaluates, keeping values,
	## evaluation order, and single evaluation intact. Line numbers are
	## unchanged: a wrapper never adds or removes a newline, so the
	## line-based insertion that follows stays valid.
	##
	## Assert conditions carry two arm ids (assert_true/assert_false)
	## over one shared span: the pair becomes a single value-aware
	## hit_bool wrap that records exactly one arm per evaluation.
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
		var start := _offset_of(source, int(span[0]), int(span[1]))
		var end := _offset_of(source, int(span[2]), int(span[3]))
		if start < 0 or end < 0 or start >= end or end > source.length():
			# Fail open: an unusable span leaves the arm uninstrumented
			# rather than corrupting the source.
			continue
		spans.append({"start": start, "end": end, "kind": "ret", "id": int(entry["id"])})
	for key in assert_pairs:
		var pair: Dictionary = assert_pairs[key]
		if int(pair["assert_true"]) < 0 or int(pair["assert_false"]) < 0:
			# Fail open: an incomplete pair leaves the assert uninstrumented.
			continue
		var span: Array = pair["span"]
		var start := _offset_of(source, int(span[0]), int(span[1]))
		var end := _offset_of(source, int(span[2]), int(span[3]))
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
	return _wrap_spans(source, file_id, spans, 0, 0, source.length())


static func _wrap_spans(
		source: String,
		file_id: int,
		spans: Array,
		index: int,
		from: int,
		to: int
) -> String:
	## Emit source[from:to] with spans[index..] wrapped in place.
	##
	## Spans are sorted ascending by start (outer span before inner on a
	## tie), so a span's children are the following entries fully contained
	## in it; they are wrapped recursively inside the operand text.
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
		var operand := _wrap_spans(source, file_id, children, 0, start, end)
		if str(span.get("kind", "ret")) == "bool":
			result += "%s.hit_bool(%d, %d, %d, %s)" % [
				TRACKER_NAME,
				file_id,
				int(span["true_id"]),
				int(span["false_id"]),
				operand,
			]
		else:
			result += "%s.hit_ret(%d, %d, %s)" % [
				TRACKER_NAME,
				file_id,
				int(span["id"]),
				operand,
			]
		cursor = end
		i = j
	result += source.substr(cursor, to - cursor)
	return result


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
	var branch_type: Variant = line_entry.get("branch_type")
	if branch_type == null:
		return true
	var type_name := str(branch_type)
	if type_name.is_empty() or type_name in KNOWN_BRANCH_TYPES:
		return true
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
