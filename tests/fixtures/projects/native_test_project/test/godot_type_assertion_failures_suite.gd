extends GdToolsTest

class_name NativeGodotTypeAssertionFailuresSuite

## FR-1 acceptance fixtures: each method records exactly one deliberate failure.

const SUBJECT := preload("res://test/type_assertion_subject.gd")


func test_almost_eq_vector2_fails_outside_delta() -> void:
	assert_almost_eq(Vector2(1, 2), Vector2(2, 2), 0.1, "vector2 apart")


func test_almost_eq_vector3_fails_outside_delta() -> void:
	assert_almost_eq(Vector3(1, 2, 3), Vector3(1, 2, 9), 0.1, "vector3 apart")


func test_almost_eq_vector4_fails_outside_delta() -> void:
	assert_almost_eq(Vector4(1, 2, 3, 4), Vector4(1, 2, 3, 9), 0.1, "vector4 apart")


func test_almost_eq_color_fails_outside_delta() -> void:
	assert_almost_eq(Color(1, 0, 0, 1), Color(1, 1, 0, 1), 0.1, "color apart")


func test_almost_eq_quaternion_fails_outside_delta() -> void:
	assert_almost_eq(
		Quaternion(0, 0, 0, 1), Quaternion(1, 0, 0, 0), 0.1, "quaternion apart"
	)


func test_almost_eq_basis_fails_outside_delta() -> void:
	assert_almost_eq(Basis(), Basis().scaled(Vector3(2, 2, 2)), 0.1, "basis apart")


func test_almost_eq_transform2d_fails_outside_delta() -> void:
	assert_almost_eq(
		Transform2D(), Transform2D().translated(Vector2(5, 0)), 0.1, "transform2d apart"
	)


func test_almost_eq_transform3d_fails_outside_delta() -> void:
	assert_almost_eq(
		Transform3D(),
		Transform3D().translated(Vector3(5, 0, 0)),
		0.1,
		"transform3d apart"
	)


func test_almost_eq_rect2_fails_outside_delta() -> void:
	assert_almost_eq(
		Rect2(Vector2(0, 0), Vector2(1, 1)),
		Rect2(Vector2(9, 0), Vector2(1, 1)),
		0.1,
		"rect2 apart"
	)


func test_almost_eq_aabb_fails_outside_delta() -> void:
	assert_almost_eq(
		AABB(Vector3(0, 0, 0), Vector3(1, 1, 1)),
		AABB(Vector3(0, 0, 9), Vector3(1, 1, 1)),
		0.1,
		"aabb apart"
	)


func test_almost_eq_plane_fails_outside_delta() -> void:
	assert_almost_eq(
		Plane(Vector3(0, 1, 0), 0.0),
		Plane(Vector3(0, 1, 0), 5.0),
		0.1,
		"plane apart"
	)


func test_almost_ne_fails_when_values_match() -> void:
	assert_almost_ne(Vector2(1, 2), Vector2(1, 2), 0.1, "vector2 too close")


func test_almost_ne_fails_numeric_when_values_match() -> void:
	assert_almost_ne(1.0, 1.05, 0.1, "numbers too close")


func test_is_instance_of_fails_wrong_script() -> void:
	assert_is_instance_of(auto_free(Node.new()), SUBJECT, "wrong script")


func test_is_instance_of_fails_wrong_class_name() -> void:
	assert_is_instance_of(auto_free(Node.new()), "RefCounted", "wrong class name")


func test_typeof_fails_wrong_type() -> void:
	assert_typeof("text", TYPE_INT, "wrong type")


func test_not_in_fails_when_present() -> void:
	assert_not_in(2, [1, 2, 3], "element is present")


func test_does_not_have_fails_when_present() -> void:
	assert_does_not_have([1, 2, 3], 2, "element is present")


func test_not_has_method_fails_when_present() -> void:
	assert_not_has_method(auto_free(Node.new()), "get_name", "method is present")


func test_has_signal_fails_when_absent() -> void:
	assert_has_signal(SUBJECT.new(), "missing_signal", "signal is absent")


func test_empty_fails_when_populated() -> void:
	assert_empty([1, 2], "not empty")


func test_not_empty_fails_when_empty() -> void:
	assert_not_empty([], "empty")


func test_freed_fails_for_live_object() -> void:
	assert_freed(auto_free(Node.new()), "still alive")


func test_string_contains_fails_when_absent() -> void:
	assert_string_contains("hello world", "goodbye", "substring absent")


func test_match_fails_when_no_match() -> void:
	assert_match("hello world", "goodbye *", "pattern mismatch")


func test_eq_formats_string_failure() -> void:
	assert_eq("hello", "world", "string values differ")


func test_eq_formats_float_failure() -> void:
	assert_eq(1.5, 2.5, "float values differ")


func test_eq_formats_node_failure() -> void:
	var actual: Node = auto_free(Node.new())
	actual.name = "ActualNode"
	var expected: Node = auto_free(Node.new())
	expected.name = "ExpectedNode"
	assert_eq(actual, expected, "node values differ")


func test_eq_formats_object_failure() -> void:
	assert_eq(SUBJECT.new(), SUBJECT.new(), "object values differ")


func test_typeof_formats_freed_failure() -> void:
	var actual := Node.new()
	actual.free()
	assert_typeof(actual, TYPE_INT, "freed values differ")
