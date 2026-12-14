extends GdToolsTest

class_name NativeGodotTypeAssertionsSuite

## FR-1 acceptance fixtures: every new Godot-type assertion on satisfying input.

const SUBJECT := preload("res://test/type_assertion_subject.gd")
const SUBCLASS := preload("res://test/type_assertion_subclass.gd")


func test_almost_eq_vector2_passes() -> void:
	assert_almost_eq(Vector2(1, 2), Vector2(1.05, 2.04), 0.1)


func test_almost_eq_vector3_passes() -> void:
	assert_almost_eq(Vector3(1, 2, 3), Vector3(1.05, 2.04, 3.02), 0.1)


func test_almost_eq_vector4_passes() -> void:
	assert_almost_eq(Vector4(1, 2, 3, 4), Vector4(1.05, 2.04, 3.02, 4.01), 0.1)


func test_almost_eq_color_passes() -> void:
	assert_almost_eq(Color(1, 0, 0, 1), Color(1.01, 0, 0, 0.99), 0.1)


func test_almost_eq_quaternion_passes() -> void:
	assert_almost_eq(
		Quaternion(0, 0, 0, 1), Quaternion(0.01, 0, 0, 0.99), 0.1
	)


func test_almost_eq_basis_passes() -> void:
	var actual := Basis(Vector3(1, 0, 0), Vector3(0, 1, 0), Vector3(0, 0, 1))
	var expected := Basis(
		Vector3(1.01, 0, 0), Vector3(0, 0.99, 0), Vector3(0, 0, 1.02)
	)
	assert_almost_eq(actual, expected, 0.1)


func test_almost_eq_transform2d_passes() -> void:
	var actual := Transform2D(Vector2(1, 0), Vector2(0, 1), Vector2(0, 0))
	var expected := Transform2D(Vector2(1.01, 0), Vector2(0, 0.99), Vector2(0.02, 0))
	assert_almost_eq(actual, expected, 0.1)


func test_almost_eq_transform3d_passes() -> void:
	var actual := Transform3D(Basis(), Vector3(0, 0, 0))
	var expected := Transform3D(Basis(), Vector3(0.02, 0, 0))
	assert_almost_eq(actual, expected, 0.1)


func test_almost_eq_rect2_passes() -> void:
	assert_almost_eq(
		Rect2(Vector2(0, 0), Vector2(10, 20)),
		Rect2(Vector2(0.01, 0), Vector2(10.02, 19.99)),
		0.1
	)


func test_almost_eq_aabb_passes() -> void:
	assert_almost_eq(
		AABB(Vector3(0, 0, 0), Vector3(1, 2, 3)),
		AABB(Vector3(0.01, 0, 0), Vector3(1.02, 1.99, 3)),
		0.1
	)


func test_almost_eq_plane_passes() -> void:
	assert_almost_eq(
		Plane(Vector3(0, 1, 0), 0.0), Plane(Vector3(0.01, 1, 0), 0.02), 0.1
	)


func test_almost_eq_numeric_still_passes() -> void:
	assert_almost_eq(1.0, 1.05, 0.1)


func test_almost_eq_mixed_numeric_passes() -> void:
	assert_almost_eq(1, 1.05, 0.1)


func test_almost_ne_mixed_numeric_passes() -> void:
	assert_almost_ne(1, 2.0, 0.1)


func test_almost_ne_math_types_pass() -> void:
	assert_almost_ne(Vector2(1, 2), Vector2(3, 4), 0.1)
	assert_almost_ne(Vector3(1, 2, 3), Vector3(4, 5, 6), 0.1)
	assert_almost_ne(Vector4(1, 2, 3, 4), Vector4(5, 6, 7, 8), 0.1)
	assert_almost_ne(Color(1, 0, 0, 1), Color(0, 1, 0, 1), 0.1)
	assert_almost_ne(
		Quaternion(0, 0, 0, 1), Quaternion(1, 0, 0, 0), 0.1
	)
	assert_almost_ne(
		AABB(Vector3(0, 0, 0), Vector3(1, 1, 1)),
		AABB(Vector3(10, 0, 0), Vector3(1, 1, 1)),
		0.1
	)
	assert_almost_ne(1.0, 2.0, 0.1)


func test_is_instance_of_accepts_script() -> void:
	assert_is_instance_of(SUBJECT.new(), SUBJECT)


func test_is_instance_of_accepts_class_name() -> void:
	assert_is_instance_of(auto_free(Node.new()), "Node")
	assert_is_instance_of(SUBJECT.new(), "NativeTypeAssertionSubject")


func test_is_instance_of_accepts_subclass_script() -> void:
	assert_is_instance_of(SUBCLASS.new(), SUBJECT)


func test_is_instance_of_accepts_base_class_name() -> void:
	assert_is_instance_of(SUBCLASS.new(), "NativeTypeAssertionSubject")


func test_typeof_passes() -> void:
	assert_typeof(3, TYPE_INT)
	assert_typeof("text", TYPE_STRING)
	assert_typeof(Vector2.ZERO, TYPE_VECTOR2)


func test_not_in_passes_when_absent() -> void:
	assert_not_in(99, [1, 2, 3])


func test_does_not_have_passes_when_absent() -> void:
	assert_does_not_have([1, 2, 3], 99)


func test_not_has_method_passes_when_absent() -> void:
	assert_not_has_method(auto_free(Node.new()), "definitely_not_a_method")


func test_has_signal_passes_when_present() -> void:
	assert_has_signal(SUBJECT.new(), "ready_to_run")


func test_empty_passes_when_empty() -> void:
	assert_empty([])
	assert_empty({})
	assert_empty("")
	assert_empty(PackedInt32Array())


func test_not_empty_passes_when_populated() -> void:
	assert_not_empty([1])
	assert_not_empty({"a": 1})
	assert_not_empty("text")


func test_freed_passes_for_null_and_freed_instance() -> void:
	var node: Node = auto_free(Node.new())
	node.free()
	assert_freed(node)
	assert_freed(null)


func test_string_contains_passes() -> void:
	assert_string_contains("hello world", "world")


func test_match_passes() -> void:
	assert_match("hello world", "hello *")


func test_packed_vector4_membership_passes() -> void:
	var packed := PackedVector4Array([Vector4(1, 2, 3, 4)])
	assert_has(packed, Vector4(1, 2, 3, 4))
	assert_in(Vector4(1, 2, 3, 4), packed)
