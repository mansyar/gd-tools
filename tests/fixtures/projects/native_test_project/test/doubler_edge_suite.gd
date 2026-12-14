extends GdToolsTest
class_name NativeDoublerEdgeSuite

## Phase 2 Doubler coverage: method filtering, void coroutine super(), safe
## typed/Signal returns, deep argument capture, and doubling of scripts that
## have no resource path (inner classes and in-memory scripts), native ClassDB
## classes, PackedScene roots, constructor arguments, and Node auto-free.

const EDGE := preload("res://scripts/doubler_edge_subject.gd")
const NODE_SUBJECT := preload("res://scripts/doubler_scene_root.gd")
const SCENE := preload("res://scenes/doubler_scene.tscn")


func test_deep_captured_arguments_are_isolated_from_mutation() -> void:
	var d = double(EDGE)
	var payload := ["a"]
	d.take_payload(payload)
	payload[0] = "b"
	assert_call_arguments(d, "take_payload", [["a"]])


func test_void_coroutine_super_is_awaited() -> void:
	var p = partial_double(EDGE)
	await p.async_note("done")
	assert_eq(p.events.size(), 1)
	assert_eq(p.events[0], "done")


func test_signal_return_default_is_a_signal() -> void:
	var d = double(EDGE)
	assert_eq(typeof(d.signal_value()), TYPE_SIGNAL)


func test_typed_array_return_default_is_typed() -> void:
	var d = double(EDGE)
	var values: Array[int] = d.typed_numbers()
	assert_eq(values.size(), 0)


func test_typed_dictionary_return_default_is_empty() -> void:
	var d = double(EDGE)
	assert_eq(d.mapping().size(), 0)


func test_typed_dictionary_return_default_is_typed() -> void:
	var d = double(EDGE)
	var values: Dictionary[String, int] = d.typed_mapping()
	assert_eq(values.size(), 0)


func test_partial_double_node_proxy_leaves_no_orphan() -> void:
	# An in-memory Node script is doubled through the forwarding proxy; the
	# wrapped real Node must be registered for teardown like the double is.
	var script := GDScript.new()
	script.source_code = "extends Node\n\nfunc ping() -> void:\n\tpass\n"
	assert_eq(script.reload(), OK)
	var p = partial_double(script)
	assert_true(p is Node)
	assert_no_new_orphans("partial double wrapped Node is auto-freed")


func test_collect_methods_filters_synthetic_and_duplicate_names() -> void:
	var methods := GdToolsMock.Doubler.collect_methods(EDGE)
	var seen := {}
	for meta in methods:
		var name := str(meta.get("name", ""))
		assert_false(name.begins_with("@"), "synthetic method leaked: " + name)
		assert_false(seen.has(name), "duplicate method: " + name)
		seen[name] = true


func test_inner_class_script_can_be_doubled() -> void:
	var inner_script: Script = EDGE.Inner
	var d = double(inner_script)
	assert_not_null(d)
	d.describe(5)
	assert_called(d, "describe")


func test_in_memory_script_can_be_doubled() -> void:
	var script := GDScript.new()
	script.source_code = "extends RefCounted\n\nfunc ping() -> int:\n\treturn 7\n"
	assert_eq(script.reload(), OK)
	var d = double(script)
	assert_not_null(d)
	assert_eq(d.ping(), 0)
	assert_called(d, "ping")


func test_class_db_class_can_be_doubled() -> void:
	var d = double("RefCounted")
	assert_not_null(d)
	assert_true(d is RefCounted)
	# Native methods cannot be overridden by a GDScript proxy, so a ClassDB
	# double exposes the real class with the mock runtime attached.
	assert_not_null(d.get("__gd_tools"))


func test_packed_scene_script_can_be_doubled() -> void:
	var d = double(SCENE)
	assert_not_null(d)
	assert_true(d is Node)
	assert_eq(d.scene_ping(), "")


func test_init_args_are_forwarded_to_constructor() -> void:
	var d = double(EDGE, [9, "tag"])
	assert_eq(d.initial, 9)
	assert_eq(d.label, "tag")
	assert_call_arguments(d, "_init", [9, "tag"])


func test_node_double_is_registered_for_auto_free() -> void:
	var d = double(NODE_SUBJECT)
	assert_true(d is Node)
	assert_true(_gd_tools_auto_free_objects.has(d))
