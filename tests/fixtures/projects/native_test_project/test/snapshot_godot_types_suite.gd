extends GdToolsTest

class_name NativeSnapshotGodotTypesSuite

# Tier 1b: Godot built-in value types. These pin the exact canonical text for
# every family the snapshot serializer must handle deterministically (FR-4).


const SERIALIZER := preload(
	"res://addons/gd-tools-test/gd_tools_snapshot_serializer.gd"
)


func test_renders_string_name_and_node_path() -> void:
	assert_eq(SERIALIZER.render(StringName("hero")), "\"hero\"")
	assert_eq(
		SERIALIZER.render(NodePath("Node2D/Child")),
		"NodePath(\"Node2D/Child\")"
	)


func test_renders_vector_types() -> void:
	assert_eq(SERIALIZER.render(Vector2(1, 2)), "Vector2(1.0, 2.0)")
	assert_eq(SERIALIZER.render(Vector2i(3, 4)), "Vector2i(3, 4)")
	assert_eq(SERIALIZER.render(Vector3(1, 2, 3)), "Vector3(1.0, 2.0, 3.0)")
	assert_eq(SERIALIZER.render(Vector3i(4, 5, 6)), "Vector3i(4, 5, 6)")
	assert_eq(
		SERIALIZER.render(Vector4(1, 2, 3, 4)),
		"Vector4(1.0, 2.0, 3.0, 4.0)"
	)
	assert_eq(
		SERIALIZER.render(Vector4i(5, 6, 7, 8)),
		"Vector4i(5, 6, 7, 8)"
	)


func test_renders_rect_aabb_plane_basis_quaternion() -> void:
	assert_eq(
		SERIALIZER.render(Rect2(1, 2, 3, 4)),
		"Rect2(1.0, 2.0, 3.0, 4.0)"
	)
	assert_eq(SERIALIZER.render(Rect2i(1, 2, 3, 4)), "Rect2i(1, 2, 3, 4)")
	assert_eq(
		SERIALIZER.render(AABB(Vector3(1, 2, 3), Vector3(4, 5, 6))),
		"AABB(1.0, 2.0, 3.0, 4.0, 5.0, 6.0)"
	)
	assert_eq(SERIALIZER.render(Plane(1, 2, 3, 4)), "Plane(1.0, 2.0, 3.0, 4.0)")
	var basis := Basis(
		Vector3(1, 0, 0),
		Vector3(0, 1, 0),
		Vector3(0, 0, 1)
	)
	assert_eq(
		SERIALIZER.render(basis),
		"Basis(1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0)"
	)
	assert_eq(
		SERIALIZER.render(Quaternion(1, 2, 3, 4)),
		"Quaternion(1.0, 2.0, 3.0, 4.0)"
	)


func test_renders_transform_projection_and_color() -> void:
	var t2 := Transform2D(Vector2(1, 0), Vector2(0, 1), Vector2(5, 6))
	assert_eq(
		SERIALIZER.render(t2),
		"Transform2D(1.0, 0.0, 0.0, 1.0, 5.0, 6.0)"
	)
	var basis := Basis(
		Vector3(1, 0, 0),
		Vector3(0, 1, 0),
		Vector3(0, 0, 1)
	)
	var t3 := Transform3D(basis, Vector3(5, 6, 7))
	assert_eq(
		SERIALIZER.render(t3),
		"Transform3D(1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0, 5.0, 6.0, 7.0)"
	)
	assert_eq(
		SERIALIZER.render(Projection()),
		"Projection(1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0)"
	)
	assert_eq(
		SERIALIZER.render(Color(1, 0.5, 0, 1)),
		"Color(1.0, 0.5, 0.0, 1.0)"
	)


func test_renders_opaque_engine_refs() -> void:
	assert_eq(SERIALIZER.render(RID()), "<RID>")
	assert_eq(SERIALIZER.render(Callable()), "<Callable>")
	assert_eq(SERIALIZER.render(Signal()), "<Signal>")


func test_renders_all_packed_arrays() -> void:
	assert_eq(
		SERIALIZER.render(PackedByteArray([1, 2])),
		"PackedByteArray([\n  1,\n  2\n])"
	)
	assert_eq(
		SERIALIZER.render(PackedInt32Array([3, 4])),
		"PackedInt32Array([\n  3,\n  4\n])"
	)
	assert_eq(
		SERIALIZER.render(PackedInt64Array([5, 6])),
		"PackedInt64Array([\n  5,\n  6\n])"
	)
	assert_eq(
		SERIALIZER.render(PackedFloat32Array([1.5, 2.5])),
		"PackedFloat32Array([\n  1.5,\n  2.5\n])"
	)
	assert_eq(
		SERIALIZER.render(PackedFloat64Array([3.5, 4.5])),
		"PackedFloat64Array([\n  3.5,\n  4.5\n])"
	)
	assert_eq(
		SERIALIZER.render(PackedStringArray(["a", "b"])),
		"PackedStringArray([\n  \"a\",\n  \"b\"\n])"
	)
	assert_eq(
		SERIALIZER.render(PackedVector2Array([Vector2(1, 2)])),
		"PackedVector2Array([\n  Vector2(1.0, 2.0)\n])"
	)
	assert_eq(
		SERIALIZER.render(PackedVector3Array([Vector3(1, 2, 3)])),
		"PackedVector3Array([\n  Vector3(1.0, 2.0, 3.0)\n])"
	)
	assert_eq(
		SERIALIZER.render(PackedColorArray([Color(1, 0, 0, 1)])),
		"PackedColorArray([\n  Color(1.0, 0.0, 0.0, 1.0)\n])"
	)
	assert_eq(
		SERIALIZER.render(PackedVector4Array([Vector4(1, 2, 3, 4)])),
		"PackedVector4Array([\n  Vector4(1.0, 2.0, 3.0, 4.0)\n])"
	)


func test_escapes_carriage_return() -> void:
	assert_eq(SERIALIZER.render("a\rb"), "\"a\\rb\"")
	assert_eq(
		SERIALIZER.render({"k": "a\r\nb"}),
		"{\n  \"k\": \"a\\r\\nb\"\n}"
	)


func test_sorts_dictionary_keys_by_type_then_text() -> void:
	var value := {1: "int", "1": "str", true: "bool"}
	assert_eq(
		SERIALIZER.render(value),
		"{\n  true: \"bool\",\n  1: \"int\",\n  \"1\": \"str\"\n}"
	)


func test_renders_scriptless_node_spatial_properties() -> void:
	var node := Node2D.new()
	node.position = Vector2(10, 20)
	node.rotation = 0.5
	node.scale = Vector2(2, 2)
	assert_eq(
		SERIALIZER.render(node),
		"""Node:/ (Node2D)
  position: Vector2(10.0, 20.0)
  rotation: 0.5
  scale: Vector2(2.0, 2.0)"""
	)
	node.free()


func test_renders_scriptless_resource_properties() -> void:
	assert_eq(SERIALIZER.render(Resource.new()), "Object:Resource")
	var res := Resource.new()
	res.resource_name = "meta"
	assert_eq(
		SERIALIZER.render(res),
		"Object:Resource\n  resource_name: \"meta\""
	)


# Round-trip coverage for AC-4: every type above is written as a baseline and
# then matched byte-for-byte on the next run (see the paired Python E2E test).
func test_snapshot_round_trip_for_godot_types() -> void:
	assert_snapshot(StringName("hero"), "string_name")
	assert_snapshot(NodePath("Node2D/Child"), "node_path")
	assert_snapshot(Vector2(1, 2), "vector2")
	assert_snapshot(Vector2i(3, 4), "vector2i")
	assert_snapshot(Vector3(1, 2, 3), "vector3")
	assert_snapshot(Vector3i(4, 5, 6), "vector3i")
	assert_snapshot(Vector4(1, 2, 3, 4), "vector4")
	assert_snapshot(Vector4i(5, 6, 7, 8), "vector4i")
	assert_snapshot(Rect2(1, 2, 3, 4), "rect2")
	assert_snapshot(Rect2i(1, 2, 3, 4), "rect2i")
	assert_snapshot(AABB(Vector3(1, 2, 3), Vector3(4, 5, 6)), "aabb")
	assert_snapshot(Plane(1, 2, 3, 4), "plane")
	assert_snapshot(Basis(), "basis")
	assert_snapshot(Quaternion(1, 2, 3, 4), "quaternion")
	assert_snapshot(Transform2D(), "transform2d")
	assert_snapshot(Transform3D(), "transform3d")
	assert_snapshot(Projection(), "projection")
	assert_snapshot(Color(1, 0.5, 0, 1), "color")
	assert_snapshot(PackedByteArray([1, 2]), "packed_byte_array")
	assert_snapshot(PackedInt32Array([3, 4]), "packed_int32_array")
	assert_snapshot(PackedInt64Array([5, 6]), "packed_int64_array")
	assert_snapshot(PackedFloat32Array([1.5, 2.5]), "packed_float32_array")
	assert_snapshot(PackedFloat64Array([3.5, 4.5]), "packed_float64_array")
	assert_snapshot(PackedStringArray(["a", "b"]), "packed_string_array")
	assert_snapshot(
		PackedVector2Array([Vector2(1, 2)]), "packed_vector2_array"
	)
	assert_snapshot(
		PackedVector3Array([Vector3(1, 2, 3)]), "packed_vector3_array"
	)
	assert_snapshot(
		PackedColorArray([Color(1, 0, 0, 1)]), "packed_color_array"
	)
	assert_snapshot(
		PackedVector4Array([Vector4(1, 2, 3, 4)]), "packed_vector4_array"
	)
	assert_snapshot(RID(), "rid")
	assert_snapshot(Callable(), "callable")
	assert_snapshot(Signal(), "signal")
	assert_snapshot("a\rb", "carriage_return")
	assert_snapshot({1: "int", "1": "str", true: "bool"}, "mixed_keys")
	var node := Node2D.new()
	node.position = Vector2(10, 20)
	assert_snapshot(node, "node2d")
	node.free()
	var res := Resource.new()
	res.resource_name = "meta"
	assert_snapshot(res, "resource")
