@tool
extends Node

## In-editor coverage heatmap overlay.
##
## Loads ``plan.json`` + ``coverage.json`` from ``.gd-tools/coverage/``
## and paints per-line background colors on the active script editor's
## ``CodeEdit``: green = covered, red = uncovered, yellow = partial
## branch (the same semantics as the HTML reporter). When a script
## file's modification time is newer than the coverage data, colors are
## rendered muted — stale results are never shown as fresh, and stale
## markings are never silently cleared.

signal coverage_data_changed

const COVERAGE_DIR := "res://.gd-tools/coverage"
const CONFIG_PATH := "res://gd-tools.toml"
const COLOR_COVERED := Color(0.2, 0.85, 0.3, 0.18)
const COLOR_UNCOVERED := Color(0.95, 0.2, 0.2, 0.16)
const COLOR_PARTIAL := Color(1.0, 0.8, 0.0, 0.2)
const COLOR_EXCLUDED := Color(0.5, 0.5, 0.5, 0.12)
const STALE_ALPHA_FACTOR := 0.4
const TRANSPARENT := Color(0.0, 0.0, 0.0, 0.0)

## Responsiveness guard: files with more planned lines than this are
## skipped (with a notice) so opening them never lags the editor.
const MAX_OVERLAY_LINES := 5000

## res:// path -> {line (1-based) -> "covered"|"uncovered"|"partial"|"excluded"}
var _line_statuses: Dictionary = {}
var _data_modified_time: int = 0
var _painted_lines: Array[int] = []
var _painted_code_edit: CodeEdit = null
var _painted_signature := ""


func _ready() -> void:
	if not Engine.is_editor_hint():
		return
	load_coverage()
	var script_editor := EditorInterface.get_script_editor()
	script_editor.editor_script_changed.connect(_on_script_changed)
	apply_to_current_script()


## Reloads the coverage artifacts and repaints the active script.
func refresh() -> void:
	load_coverage()
	coverage_data_changed.emit()
	apply_to_current_script()


## Removes all painted colors (used when the plugin is disabled or
## immediately before a repaint). Line indices are re-checked against the
## current line count: the script may have been shortened since painting.
func clear() -> void:
	if (
		_painted_code_edit != null
		and is_instance_valid(_painted_code_edit)
	):
		var line_count := _painted_code_edit.get_line_count()
		for line: int in _painted_lines:
			if line >= 0 and line < line_count:
				_painted_code_edit.set_line_background_color(
					line, TRANSPARENT
				)
	_painted_code_edit = null
	_painted_lines = []
	_painted_signature = ""


## Loads plan.json + coverage.json into the per-file status map.
func load_coverage() -> Dictionary:
	_line_statuses = {}
	_data_modified_time = 0
	var coverage_dir := _coverage_dir()
	var plan := _load_json(coverage_dir + "/plan.json")
	var data := _load_json(coverage_dir + "/coverage.json")
	if plan.is_empty() or data.is_empty():
		return _line_statuses
	_data_modified_time = FileAccess.get_modified_time(
		coverage_dir + "/coverage.json"
	)
	var hits_by_id := {}
	for entry: Dictionary in data.get("files", []):
		hits_by_id[_json_id_key(entry.get("file_id"))] = entry.get(
			"hits", {}
		)
	for file_plan: Dictionary in plan.get("files", []):
		var res_path := str(file_plan.get("path", ""))
		if res_path.is_empty():
			continue
		var hits: Dictionary = hits_by_id.get(
			_json_id_key(file_plan.get("file_id")), {}
		)
		var statuses := _statuses_for_file(file_plan, hits)
		if statuses.is_empty():
			continue
		_line_statuses[res_path] = statuses
	return _line_statuses


## True when the given res:// source file was modified after the
## coverage data was written (its colors would be stale).
func is_stale(res_path: String) -> bool:
	if _data_modified_time <= 0:
		return false
	if not FileAccess.file_exists(res_path):
		return false
	var source_time := FileAccess.get_modified_time(res_path)
	return source_time > _data_modified_time


## Called from EditorPlugin.resource_saved. Repaints so a just-saved script
## never keeps the previous (now stale) heatmap colors.
func on_resource_saved(resource: Resource) -> void:
	if resource == null:
		return
	var res_path: String = resource.resource_path
	if res_path.is_empty() or not _line_statuses.has(res_path):
		return
	apply_to_current_script()
	coverage_data_changed.emit()


## True when a saved resource has coverage older than its source file.
func is_stale_for_resource(resource: Resource) -> bool:
	if resource == null:
		return false
	var res_path: String = resource.resource_path
	if res_path.is_empty() or not _line_statuses.has(res_path):
		return false
	return is_stale(res_path)


## Paints the heatmap for the currently edited script, if any.
## Clearing is delegated to `_apply_to_script` so an unchanged script keeps
## its painted colors and cache instead of being repainted on every signal.
func apply_to_current_script() -> void:
	if not Engine.is_editor_hint():
		return
	var script_editor := EditorInterface.get_script_editor()
	var current_script := script_editor.get_current_script()
	if current_script == null:
		clear()
		return
	var res_path := current_script.resource_path
	_apply_to_script(script_editor, res_path)


func _on_script_changed(_script: Script) -> void:
	apply_to_current_script()


func _apply_to_script(script_editor: Variant, res_path: String) -> void:
	var statuses: Dictionary = _line_statuses.get(res_path, {})
	var editor_base: Variant = script_editor.get_current_editor()
	if editor_base == null:
		return
	var code_edit := _find_code_edit(editor_base)
	if code_edit == null:
		return
	var stale := is_stale(res_path)
	var signature := "%s|%d|%s" % [res_path, _data_modified_time, stale]
	# Keep the painted colors when nothing changed. ``%`` binds tighter than
	# ``+`` in GDScript, so the old unparenthesized message mixed a two-field
	# format string with three arguments and threw on oversized files.
	if (
		signature == _painted_signature
		and _painted_code_edit != null
		and is_instance_valid(_painted_code_edit)
		and _painted_code_edit == code_edit
	):
		return
	clear()
	if statuses.is_empty():
		return
	if statuses.size() > MAX_OVERLAY_LINES:
		print(
			("gd-tools: skipping coverage overlay for %s "
			+ "(%d planned lines exceeds the %d-line guard)")
			% [res_path, statuses.size(), MAX_OVERLAY_LINES]
		)
		return
	_painted_signature = signature
	_painted_code_edit = code_edit
	for line_no: int in statuses:
		var color := _color_for(str(statuses[line_no]), stale)
		var index := line_no - 1
		if index < 0 or index >= code_edit.get_line_count():
			continue
		code_edit.set_line_background_color(index, color)
		_painted_lines.append(index)


## Aggregates every plan point on a source line the way
## ``html_reporter.build_line_views`` does under schema v10:
## ``statement``, ``branch`` and ``site`` points on one line share the
## maximum hit count, a line is ``partial`` only when a ``branch`` point on
## it is uncovered, and excluded lines render as ``excluded``.
func _statuses_for_file(
	file_plan: Dictionary,
	hits: Dictionary,
) -> Dictionary:
	var points_by_line := {}
	var branches_by_line := {}
	for line_plan: Dictionary in file_plan.get("lines", []):
		var line_no := int(line_plan.get("line", 0))
		if not points_by_line.has(line_no):
			points_by_line[line_no] = []
		points_by_line[line_no].append(line_plan)
		if str(line_plan.get("type", "")) == "branch":
			if not branches_by_line.has(line_no):
				branches_by_line[line_no] = []
			branches_by_line[line_no].append(line_plan)
	var excluded := {}
	for line_no: Variant in file_plan.get("excluded_lines", []):
		excluded[int(line_no)] = true

	var statuses := {}
	for line_no: int in points_by_line:
		if excluded.has(line_no):
			statuses[line_no] = "excluded"
			continue
		var max_hits := 0
		for line_plan: Dictionary in points_by_line[line_no]:
			var key := _json_id_key(line_plan.get("id", ""))
			var hit := int(hits.get(key, 0))
			if hit > max_hits:
				max_hits = hit
		if max_hits == 0:
			statuses[line_no] = "uncovered"
			continue
		var partial := false
		for branch_plan: Dictionary in branches_by_line.get(line_no, []):
			var key := _json_id_key(branch_plan.get("id", ""))
			if int(hits.get(key, 0)) == 0:
				partial = true
				break
		statuses[line_no] = "partial" if partial else "covered"

	# An excluded line without a plan point still renders as excluded.
	for line_no: int in excluded:
		if not statuses.has(line_no):
			statuses[line_no] = "excluded"
	return statuses


func _color_for(status: String, stale: bool) -> Color:
	var color := COLOR_UNCOVERED
	match status:
		"covered":
			color = COLOR_COVERED
		"partial":
			color = COLOR_PARTIAL
		"excluded":
			color = COLOR_EXCLUDED
	if stale:
		color.a *= STALE_ALPHA_FACTOR
	return color


func _find_code_edit(editor_base: Variant) -> CodeEdit:
	var found: Array = editor_base.find_children(
		"", "CodeEdit", true, false
	)
	for child: Variant in found:
		if child is CodeEdit:
			return child
	return null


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
## Relative paths are interpreted under ``res://``; malformed config falls
## back safely so a bad TOML file never hides the heatmap. ConfigFile cannot
## parse TOML, so a small line reader handles the one key we need (F4).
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
