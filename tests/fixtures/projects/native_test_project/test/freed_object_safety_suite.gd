extends GdToolsTest

class_name NativeFreedObjectSafetySuite

## NFR-2: a null or freed target records a test failure, never a script error.

const SUBJECT := preload("res://test/type_assertion_subject.gd")


func test_has_method_on_freed_node() -> void:
	var node := Node.new()
	node.free()
	assert_has_method(node, "get_name")


func test_has_signal_on_null() -> void:
	assert_has_signal(null, "changed")


func test_is_instance_of_on_freed_node() -> void:
	var node := Node.new()
	node.free()
	assert_is_instance_of(node, "Node")


func test_not_has_method_on_freed_node() -> void:
	var node := Node.new()
	node.free()
	assert_not_has_method(node, "get_name")


func test_property_is_on_freed_node() -> void:
	var node := Node.new()
	node.free()
	assert_property_is(node, "name", "anything")


func test_empty_on_null() -> void:
	assert_empty(null)


func test_is_on_freed_node() -> void:
	var first := Node.new()
	first.free()
	var second := Node.new()
	second.free()
	assert_is(first, second)
