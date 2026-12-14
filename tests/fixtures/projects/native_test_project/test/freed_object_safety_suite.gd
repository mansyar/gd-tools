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


## R1 (NFR-2): freed values passed as arguments must fail the test cleanly
## rather than raising a script error at an assertion's call boundary.

func test_stub_on_freed_node() -> void:
	var node := Node.new()
	node.free()
	stub(node, "get_name")


func test_spy_on_freed_node() -> void:
	var node := Node.new()
	node.free()
	spy(node)


func test_assert_called_on_freed_node() -> void:
	var node := Node.new()
	node.free()
	assert_called(node, "get_name")


func test_watch_signals_on_freed_node() -> void:
	var node := Node.new()
	node.free()
	watch_signals(node)


func test_assert_has_on_freed_node() -> void:
	var node := Node.new()
	node.free()
	assert_has(node, 1)


func test_assert_not_in_on_freed_node() -> void:
	var node := Node.new()
	node.free()
	assert_not_in(1, node)


func test_assert_string_contains_on_freed_node() -> void:
	var node := Node.new()
	node.free()
	assert_string_contains(node, "x")


func test_assert_match_on_freed_node() -> void:
	var node := Node.new()
	node.free()
	assert_match(node, "x*")


func test_assert_gt_on_freed_node() -> void:
	var node := Node.new()
	node.free()
	assert_gt(node, 1)
