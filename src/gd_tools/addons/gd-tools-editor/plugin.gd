@tool
extends EditorPlugin

## Editor plugin entry point for the gd-tools dock.
##
## Instantiates the test/coverage dock panel when the plugin is
## enabled and removes it cleanly when disabled. Dock behavior
## (run buttons, async process runner, results parsing) lives in
## ``dock.gd``.

const DOCK_SCRIPT := "res://addons/gd-tools-editor/dock.gd"
const OVERLAY_SCRIPT := "res://addons/gd-tools-editor/coverage_overlay.gd"

var _dock: Panel = null
var _overlay: Node = null


func _enter_tree() -> void:
	_dock = Panel.new()
	_dock.name = "gd-tools"
	_dock.set_script(load(DOCK_SCRIPT))
	add_control_to_dock(DOCK_SLOT_RIGHT_UL, _dock)

	_overlay = Node.new()
	_overlay.name = "gd-tools-overlay"
	_overlay.set_script(load(OVERLAY_SCRIPT))
	add_child(_overlay)
	_dock.coverage_updated.connect(_overlay.refresh)
	resource_saved.connect(_on_resource_saved)


func _exit_tree() -> void:
	# Stop any CLI child before tearing the UI down, so no process survives
	# disabling/uninstalling the plugin (FR-3 / AC-3).
	if _dock and _dock.has_method("terminate_running_process"):
		_dock.terminate_running_process()
	if resource_saved.is_connected(_on_resource_saved):
		resource_saved.disconnect(_on_resource_saved)
	# Both ends must exist before touching the signal; a partially initialised
	# plugin (e.g. a failed load in _enter_tree) can still be torn down.
	if _dock and _overlay and _dock.coverage_updated.is_connected(
		_overlay.refresh
	):
		_dock.coverage_updated.disconnect(_overlay.refresh)
	if _overlay:
		_overlay.clear()
		_overlay.queue_free()
		_overlay = null
	if _dock:
		remove_control_from_docks(_dock)
		_dock.queue_free()
		_dock = null


## Forwards editor saves to the stale-aware overlay and dock. A saved script
## is newer than its coverage data, so its heatmap must be muted and the
## dock must show the stale banner until coverage is re-run.
func _on_resource_saved(resource: Resource) -> void:
	var stale := false
	if _overlay and _overlay.has_method("is_stale_for_resource"):
		stale = bool(_overlay.is_stale_for_resource(resource))
	if _overlay and _overlay.has_method("on_resource_saved"):
		_overlay.on_resource_saved(resource)
	# Only raise the banner for a genuinely stale save; forwarding "false"
	# on every unrelated save would clear a banner raised by another edit (F5).
	if (
		stale
		and _dock
		and _dock.has_method("set_stale_indicator")
	):
		_dock.set_stale_indicator(true)
