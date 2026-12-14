class_name GdToolsSnapshotSerializer
extends RefCounted

## Canonical, deterministic text rendering for snapshot values.
##
## The snapshot subsystem stores one rendered string per assertion, so the
## output must be byte-identical across platforms and Godot 4.5–4.7. Primitives,
## every Godot built-in value/math/`Packed*Array` type, and bounded spatial
## properties of scriptless `Resource`/`Node` values are rendered deterministically.
## Reference-type values use an identity path so cycles render as `<ref>`, and
## engine references (RID/Callable/Signal) use opaque placeholders instead of
## platform-specific runtime ids.

const _INDENT := "  "

const _PACKED_NAMES := {
	TYPE_PACKED_BYTE_ARRAY: "PackedByteArray",
	TYPE_PACKED_INT32_ARRAY: "PackedInt32Array",
	TYPE_PACKED_INT64_ARRAY: "PackedInt64Array",
	TYPE_PACKED_FLOAT32_ARRAY: "PackedFloat32Array",
	TYPE_PACKED_FLOAT64_ARRAY: "PackedFloat64Array",
	TYPE_PACKED_STRING_ARRAY: "PackedStringArray",
	TYPE_PACKED_VECTOR2_ARRAY: "PackedVector2Array",
	TYPE_PACKED_VECTOR3_ARRAY: "PackedVector3Array",
	TYPE_PACKED_COLOR_ARRAY: "PackedColorArray",
	TYPE_PACKED_VECTOR4_ARRAY: "PackedVector4Array",
}


## Render a value into its canonical snapshot text.
static func render(value) -> String:
	return _render_value(value, 0, [])


static func _render_value(value, depth: int, path: Array) -> String:
	if value == null:
		return "null"
	match typeof(value):
		TYPE_BOOL:
			return "true" if value else "false"
		TYPE_INT:
			return str(value)
		TYPE_FLOAT:
			return _render_float(value)
		TYPE_STRING, TYPE_STRING_NAME:
			return _quote(str(value))
		TYPE_NODE_PATH:
			return "NodePath(%s)" % _quote(str(value))
		TYPE_VECTOR2:
			return _tuple(
				"Vector2", [_render_float(value.x), _render_float(value.y)]
			)
		TYPE_VECTOR2I:
			return _tuple("Vector2i", [str(value.x), str(value.y)])
		TYPE_VECTOR3:
			return _tuple(
				"Vector3",
				[
					_render_float(value.x),
					_render_float(value.y),
					_render_float(value.z),
				],
			)
		TYPE_VECTOR3I:
			return _tuple("Vector3i", [str(value.x), str(value.y), str(value.z)])
		TYPE_VECTOR4:
			return _tuple(
				"Vector4",
				[
					_render_float(value.x),
					_render_float(value.y),
					_render_float(value.z),
					_render_float(value.w),
				],
			)
		TYPE_VECTOR4I:
			return _tuple(
				"Vector4i",
				[str(value.x), str(value.y), str(value.z), str(value.w)],
			)
		TYPE_RECT2:
			return _tuple(
				"Rect2",
				[
					_render_float(value.position.x),
					_render_float(value.position.y),
					_render_float(value.size.x),
					_render_float(value.size.y),
				],
			)
		TYPE_RECT2I:
			return _tuple(
				"Rect2i",
				[
					str(value.position.x),
					str(value.position.y),
					str(value.size.x),
					str(value.size.y),
				],
			)
		TYPE_AABB:
			return _tuple(
				"AABB",
				[
					_render_float(value.position.x),
					_render_float(value.position.y),
					_render_float(value.position.z),
					_render_float(value.size.x),
					_render_float(value.size.y),
					_render_float(value.size.z),
				],
			)
		TYPE_PLANE:
			return _tuple(
				"Plane",
				[
					_render_float(value.normal.x),
					_render_float(value.normal.y),
					_render_float(value.normal.z),
					_render_float(value.d),
				],
			)
		TYPE_BASIS:
			return _tuple(
				"Basis",
				[
					_render_float(value.x.x),
					_render_float(value.x.y),
					_render_float(value.x.z),
					_render_float(value.y.x),
					_render_float(value.y.y),
					_render_float(value.y.z),
					_render_float(value.z.x),
					_render_float(value.z.y),
					_render_float(value.z.z),
				],
			)
		TYPE_QUATERNION:
			return _tuple(
				"Quaternion",
				[
					_render_float(value.x),
					_render_float(value.y),
					_render_float(value.z),
					_render_float(value.w),
				],
			)
		TYPE_TRANSFORM2D:
			return _tuple(
				"Transform2D",
				[
					_render_float(value.x.x),
					_render_float(value.x.y),
					_render_float(value.y.x),
					_render_float(value.y.y),
					_render_float(value.origin.x),
					_render_float(value.origin.y),
				],
			)
		TYPE_TRANSFORM3D:
			return _tuple(
				"Transform3D",
				[
					_render_float(value.basis.x.x),
					_render_float(value.basis.x.y),
					_render_float(value.basis.x.z),
					_render_float(value.basis.y.x),
					_render_float(value.basis.y.y),
					_render_float(value.basis.y.z),
					_render_float(value.basis.z.x),
					_render_float(value.basis.z.y),
					_render_float(value.basis.z.z),
					_render_float(value.origin.x),
					_render_float(value.origin.y),
					_render_float(value.origin.z),
				],
			)
		TYPE_PROJECTION:
			return _tuple(
				"Projection",
				[
					_render_float(value.x.x),
					_render_float(value.x.y),
					_render_float(value.x.z),
					_render_float(value.x.w),
					_render_float(value.y.x),
					_render_float(value.y.y),
					_render_float(value.y.z),
					_render_float(value.y.w),
					_render_float(value.z.x),
					_render_float(value.z.y),
					_render_float(value.z.z),
					_render_float(value.z.w),
					_render_float(value.w.x),
					_render_float(value.w.y),
					_render_float(value.w.z),
					_render_float(value.w.w),
				],
			)
		TYPE_COLOR:
			return _tuple(
				"Color",
				[
					_render_float(value.r),
					_render_float(value.g),
					_render_float(value.b),
					_render_float(value.a),
				],
			)
		TYPE_RID:
			return "<RID>"
		TYPE_CALLABLE:
			return "<Callable>"
		TYPE_SIGNAL:
			return "<Signal>"
		TYPE_ARRAY, TYPE_DICTIONARY, TYPE_OBJECT:
			if _is_on_path(value, path):
				return "<ref>"
			var next_path := path + [value]
			match typeof(value):
				TYPE_ARRAY:
					return _render_array(value, depth, next_path)
				TYPE_DICTIONARY:
					return _render_dictionary(value, depth, next_path)
				_:
					if value is Node:
						return _render_node_tree(value, depth, "", next_path)
					return _render_object(value, depth, next_path)
		_:
			if _PACKED_NAMES.has(typeof(value)):
				return _render_packed(
					value, str(_PACKED_NAMES[typeof(value)]), depth
				)
			return "<unsupported %s>" % type_string(typeof(value))


## Floats normalize -0.0 to 0.0; nan/inf already stringify deterministically.
static func _render_float(value: float) -> String:
	if value == 0.0:
		return "0.0"
	return str(value)


static func _tuple(type_name: String, parts: Array[String]) -> String:
	return "%s(%s)" % [type_name, ", ".join(parts)]


static func _render_packed(value, type_name: String, depth: int) -> String:
	var items := Array(value)
	if items.is_empty():
		return "%s([])" % type_name
	var lines: Array[String] = []
	var inner := _INDENT.repeat(depth + 1)
	for item in items:
		lines.append(inner + _render_value(item, depth + 1, []))
	return "%s([\n%s\n%s])" % [
		type_name,
		",\n".join(lines),
		_INDENT.repeat(depth),
	]


## Report whether a reference-type value is already on the active render path.
## Identity comparison (never content equality) keeps cyclic structures safe.
static func _is_on_path(value, path: Array) -> bool:
	for ancestor in path:
		if is_same(ancestor, value):
			return true
	return false


static func _render_array(value: Array, depth: int, path: Array) -> String:
	if value.is_empty():
		return "[]"
	var lines: Array[String] = []
	var inner := _INDENT.repeat(depth + 1)
	for item in value:
		lines.append(inner + _render_value(item, depth + 1, path))
	return "[\n" + ",\n".join(lines) + "\n" + _INDENT.repeat(depth) + "]"


static func _render_dictionary(
	value: Dictionary, depth: int, path: Array
) -> String:
	if value.is_empty():
		return "{}"
	var keys := value.keys()
	keys.sort_custom(_key_order)
	var lines: Array[String] = []
	var inner := _INDENT.repeat(depth + 1)
	for key in keys:
		lines.append(
			inner
			+ _render_key(key)
			+ ": "
			+ _render_value(value[key], depth + 1, path)
		)
	return "{\n" + ",\n".join(lines) + "\n" + _INDENT.repeat(depth) + "}"


## Tie-break by type first, then text, so keys like 1 and "1" keep a stable
## order across platforms (Dictionary iteration order is not guaranteed).
static func _key_order(a, b) -> bool:
	var ta := typeof(a)
	var tb := typeof(b)
	if ta != tb:
		return ta < tb
	return str(a) < str(b)


## Render one object as a header line plus its stored script properties.
static func _render_object(value: Object, depth: int, path: Array) -> String:
	var script: Script = value.get_script()
	var lines := _render_stored_properties(value, script, depth, path)
	var header := "Object:%s" % _object_type_name(value, script)
	if lines.is_empty():
		return header
	return header + "\n" + "\n".join(lines)


static func _render_node_tree(
	node: Node, depth: int, path: String, seen: Array
) -> String:
	var node_path := path if path != "" else "/"
	var header := "Node:%s (%s)" % [node_path, node.get_class()]
	var lines := _render_stored_properties(node, node.get_script(), depth, seen)
	var inner := _INDENT.repeat(depth + 1)
	for child in node.get_children():
		var child_path := path + "/" + str(child.name)
		lines.append(inner + _render_node_tree(child, depth + 1, child_path, seen))
	if lines.is_empty():
		return header
	return header + "\n" + "\n".join(lines)


static func _render_stored_properties(
	value: Object, script: Script, depth: int, path: Array
) -> Array[String]:
	if script == null:
		# Scriptless values have no user variables; expose only a bounded set
		# of stable spatial/identity properties so plain Nodes still render as
		# a bare header (backward compatible with v1 snapshots).
		return _render_builtin_properties(value, depth)
	var lines: Array[String] = []
	var names: Array[String] = []
	for prop in script.get_script_property_list():
		if int(prop.usage) & PROPERTY_USAGE_SCRIPT_VARIABLE:
			names.append(str(prop.name))
	names.sort()
	var inner := _INDENT.repeat(depth + 1)
	for prop_name in names:
		lines.append(
			inner
			+ prop_name
			+ ": "
			+ _render_value(value.get(prop_name), depth + 1, path)
		)
	return lines


## Only exact known classes are included, so no platform-specific runtime
## addresses or engine-internal state can leak into a snapshot.
static func _render_builtin_properties(value: Object, depth: int) -> Array[String]:
	var lines: Array[String] = []
	var inner := _INDENT.repeat(depth + 1)
	if value is Resource:
		var resource_name := str(value.get("resource_name"))
		if resource_name != "":
			lines.append(inner + "resource_name: " + _quote(resource_name))
		var resource_path := str(value.get("resource_path"))
		if resource_path != "":
			lines.append(inner + "resource_path: " + _quote(resource_path))
	elif value is Node2D:
		lines.append(inner + "position: " + _render_value(value.position, depth + 1, []))
		lines.append(inner + "rotation: " + _render_float(value.rotation))
		lines.append(inner + "scale: " + _render_value(value.scale, depth + 1, []))
	elif value is Node3D:
		lines.append(inner + "position: " + _render_value(value.position, depth + 1, []))
		lines.append(inner + "rotation: " + _render_value(value.rotation, depth + 1, []))
		lines.append(inner + "scale: " + _render_value(value.scale, depth + 1, []))
	elif value is Control:
		lines.append(inner + "position: " + _render_value(value.position, depth + 1, []))
		lines.append(inner + "size: " + _render_value(value.size, depth + 1, []))
	return lines


static func _object_type_name(value: Object, script: Script) -> String:
	if script != null and str(script.resource_path) != "":
		return str(script.resource_path)
	return value.get_class()


static func _render_key(key) -> String:
	if key is String:
		return _quote(key)
	return _render_value(key, 0, [])


static func _quote(text: String) -> String:
	var escaped := text
	escaped = escaped.replace("\\", "\\\\")
	escaped = escaped.replace("\"", "\\\"")
	escaped = escaped.replace("\n", "\\n")
	escaped = escaped.replace("\r", "\\r")
	escaped = escaped.replace("\t", "\\t")
	return "\"%s\"" % escaped
