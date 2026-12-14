extends GdToolsTest

class_name NativeTypeSafetyExtendedSuite

## R4 guard for the newly supported PackedVector4Array membership type.


func test_has_rejects_non_vector4_for_packed_vector4() -> void:
	assert_has(PackedVector4Array([Vector4(1, 2, 3, 4)]), "not a Vector4")
