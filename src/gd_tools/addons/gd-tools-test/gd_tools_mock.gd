class_name GdToolsMock
extends RefCounted

## Runtime link between a generated double and the gd-tools mock machinery.
##
## The doubler embeds an instance of this class into every generated double
## script as `__gd_tools`, passing the double itself plus a values dictionary
## captured at generation time. Generated overrides delegate every behavioural
## decision here: whether the call forwards to the real implementation, what a
## parameter default evaluates to, and what value a stub supplies. All mutable
## mock state lives on the test instance that created the double, so doubles
## never outlive the test that made them.

var _is_partial := false
var _suite: Variant = null
var _script_path := ""
var _target_id := 0
var _forward_target: Variant = null
var _method_names: Array[String] = []

## Every call made on the owning double, in call order.
##
## Each entry is a dictionary with "method" and "args" keys. The recorder is
## the foundation for the call-count and call-argument assertions that a
## later phase adds to the test API.
var calls: Array = []


func _init(target: Object, values: Dictionary) -> void:
	_is_partial = bool(values.get("is_partial", false))
	_script_path = str(values.get("path", ""))
	_target_id = target.get_instance_id()
	var suite_id := int(values.get("suite_id", 0))
	if suite_id != 0:
		_suite = instance_from_id(suite_id)
	var forward_id := int(values.get("forward_id", 0))
	if forward_id != 0:
		_forward_target = instance_from_id(forward_id)
	for name in values.get("method_names", []):
		_method_names.append(str(name))


## Record one call made on the owning double.
##
## Generated overrides call this as their first statement so that even
## stubbed and super-forwarded calls are counted.
func record(method: String, args: Array) -> void:
	# Deep-copy so later mutation of a caller-owned Array/Dictionary cannot
	# rewrite what the recorder captured at call time.
	calls.append({"method": method, "args": args.duplicate(true)})


## Evaluate a doubled method's parameter default.
##
## Generated overrides declare every parameter with this call as its default
## expression, so calling a double without arguments never errors. The real
## default lives in the method metadata cached on the creating test instance;
## a parameter without one resolves to null, mirroring GUT semantics.
func default_val(method: String, index: int) -> Variant:
	if _suite == null:
		return null
	return _suite._gd_tools_mock_default(_script_path, method, index)


## Return true when the generated override must forward to super().
##
## A matched stub decides outright; otherwise a partial double forwards every
## call to the real implementation and a full double forwards none.
func calls_super(method: String, args: Array) -> bool:
	if _suite != null:
		var entry: Dictionary = _suite._gd_tools_stub_find(
				_target_id, method, args
		)
		if not entry.is_empty():
			return entry["action"] == "call_super"
	return _is_partial


## Return the value a stub supplies for a call, or null when unstubbed.
##
## Unstubbed doubles answer null (GUT semantics); the [method coerce] layer
## adapts that to typed returns. A matched stub registered with
## `to_return()` supplies its value here; `to_return_seq()` answers with its
## values in order and repeats the final one once exhausted; `to_call()`
## invokes the supplied Callable with the call arguments; `to_do_nothing()`
## and `to_fail()` answer null, which [method coerce] adapts to the return
## type's zero value so the script under test keeps executing.
func respond(method: String, args: Array) -> Variant:
	var entry := _find_stub(method, args)
	if entry.is_empty():
		return null
	return _apply_stub(method, args, entry)


## Answer a call on a proxy double: a matched stub wins; otherwise forward to
## the wrapped real instance (partial doubles and spies) when it is still
## alive. A freed or missing target answers null so assertions fail cleanly
## instead of raising a script error.
func respond_or_forward(method: String, args: Array) -> Variant:
	var entry := _find_stub(method, args)
	if not entry.is_empty():
		return _apply_stub(method, args, entry)
	if _forward_target != null and is_instance_valid(_forward_target):
		return _forward_target.callv(method, args)
	return null


func _find_stub(method: String, args: Array) -> Dictionary:
	if _suite == null:
		return {}
	return _suite._gd_tools_stub_find(_target_id, method, args)


func _apply_stub(method: String, args: Array, entry: Dictionary) -> Variant:
	var action := str(entry.get("action", ""))
	if action == "return":
		return entry["value"]
	if action == "return_seq":
		var values: Array = entry["value"]
		if values.is_empty():
			return null
		var position := int(entry.get("position", 0))
		var answer: Variant = (
			values[position] if position < values.size() else values.back()
		)
		entry["position"] = position + 1
		return answer
	if action == "call":
		var callback: Callable = entry["value"]
		if callback.is_valid():
			return callback.callv(args)
		return null
	if action == "fail" and _suite != null:
		_suite._gd_tools_record_failure(
				"stub",
				'Stub for "%s" recorded a failure: %s' % [method, entry["value"]]
		)
	# "do_nothing", "call_super" (handled by calls_super) and unknown actions
	# all answer null; coerce() adapts that to the declared return type.
	return null


## Adapt a call result to the doubled method's declared return type.
##
## Null is not a legal value for typed primitive returns (`-> int`, `-> String`,
## ...), so an unstubbed double of such a method answers with the return
## type's zero value instead of null (GUT semantics hold wherever null is
## legal: Variant, object, and untyped returns pass through untouched). A
## stub's non-null value always passes through unchanged.
func coerce(method: String, value: Variant) -> Variant:
	if value != null:
		return value
	if _suite == null:
		return null
	var return_meta: Dictionary = _suite._gd_tools_mock_return_meta(
			_script_path, method
	)
	if return_meta.is_empty():
		return null
	var type_id := int(return_meta.get("type", TYPE_NIL))
	if (
			type_id == TYPE_ARRAY
			and int(return_meta.get("hint", 0)) == PROPERTY_HINT_ARRAY_TYPE
			and str(return_meta.get("hint_string", "")) != ""
			and _suite != null
	):
		return _suite._gd_tools_typed_array_zero(
				str(return_meta["hint_string"])
		)
	if (
			type_id == TYPE_DICTIONARY
			and int(return_meta.get("hint", 0)) == PROPERTY_HINT_DICTIONARY_TYPE
			and str(return_meta.get("hint_string", "")) != ""
	):
		return _suite._gd_tools_typed_dictionary_zero(
				str(return_meta["hint_string"])
		)
	return _default_for_return(return_meta)


static func _default_for_return(return_meta: Dictionary) -> Variant:
	var type_id := int(return_meta.get("type", TYPE_NIL))
	match type_id:
		TYPE_OBJECT, TYPE_NIL:
			return null
		TYPE_SIGNAL:
			return Signal()
		TYPE_BOOL:
			return false
		TYPE_INT:
			return 0
		TYPE_FLOAT:
			return 0.0
		TYPE_STRING:
			return ""
		TYPE_STRING_NAME:
			return &""
		TYPE_NODE_PATH:
			return ^""
		TYPE_ARRAY:
			return []
		TYPE_DICTIONARY:
			return {}
		TYPE_VECTOR2:
			return Vector2()
		TYPE_VECTOR2I:
			return Vector2i()
		TYPE_RECT2:
			return Rect2()
		TYPE_RECT2I:
			return Rect2i()
		TYPE_VECTOR3:
			return Vector3()
		TYPE_VECTOR3I:
			return Vector3i()
		TYPE_VECTOR4:
			return Vector4()
		TYPE_VECTOR4I:
			return Vector4i()
		TYPE_TRANSFORM2D:
			return Transform2D()
		TYPE_TRANSFORM3D:
			return Transform3D()
		TYPE_PROJECTION:
			return Projection()
		TYPE_QUATERNION:
			return Quaternion()
		TYPE_PLANE:
			return Plane()
		TYPE_AABB:
			return AABB()
		TYPE_BASIS:
			return Basis()
		TYPE_COLOR:
			return Color()
		TYPE_RID:
			return RID()
		TYPE_CALLABLE:
			return Callable()
		TYPE_PACKED_VECTOR2_ARRAY:
			return PackedVector2Array()
		TYPE_PACKED_VECTOR3_ARRAY:
			return PackedVector3Array()
		TYPE_PACKED_VECTOR4_ARRAY:
			return PackedVector4Array()
		TYPE_PACKED_COLOR_ARRAY:
			return PackedColorArray()
		TYPE_PACKED_INT32_ARRAY:
			return PackedInt32Array()
		TYPE_PACKED_INT64_ARRAY:
			return PackedInt64Array()
		TYPE_PACKED_FLOAT32_ARRAY:
			return PackedFloat32Array()
		TYPE_PACKED_FLOAT64_ARRAY:
			return PackedFloat64Array()
		TYPE_PACKED_STRING_ARRAY:
			return PackedStringArray()
		TYPE_PACKED_BYTE_ARRAY:
			return PackedByteArray()
		_:
			return null


## Fluent builder completing a stub registration started by
## [method GdToolsTest.stub].
##
## The builder writes into the creating test instance's stub registry, so
## stubs live and die with the test that made them.
class StubBuilder:
	var _suite: Variant = null
	var _double_id := 0
	var _method := ""
	var _args: Array = []
	# Disabled builders are returned by stub() after a fail-fast validation
	# error, so chained calls stay safe while the recorded failure fails the
	# test.
	var _disabled := false

	func _init(suite, double_id: int, method: String, args: Array, disabled := false) -> void:
		_suite = suite
		_double_id = double_id
		_method = method
		_args = args.duplicate()
		_disabled = disabled

	## Answer every matching call with the given value.
	func to_return(value: Variant) -> StubBuilder:
		if _disabled:
			return self
		_suite._gd_tools_stub_register(
				_double_id, _method, _args, "return", value
		)
		return self

	## Answer successive matching calls with the given values in order.
	##
	## Once the sequence is exhausted, its final value repeats so late calls
	## never hand null to the script under test.
	func to_return_seq(values: Array) -> StubBuilder:
		if _disabled:
			return self
		_suite._gd_tools_stub_register(
				_double_id, _method, _args, "return_seq", values.duplicate()
		)
		return self

	## Record a test failure through the normal failure path every time a
	## matching call happens.
	##
	## GDScript has no exceptions: the call still answers (the return type's
	## zero value after [method coerce]) so the script under test keeps
	## executing and later calls still reach the recorder.
	func to_fail(message: String) -> StubBuilder:
		if _disabled:
			return self
		_suite._gd_tools_stub_register(
				_double_id, _method, _args, "fail", message
		)
		return self

	## Invoke the given Callable with the call arguments and answer its result.
	## Useful for replacing a method with an inline test implementation.
	func to_call(callback: Callable) -> StubBuilder:
		if _disabled:
			return self
		_suite._gd_tools_stub_register(
				_double_id, _method, _args, "call", callback
		)
		return self

	## Answer matching calls with nothing, never forwarding to super().
	## On a partial double this suppresses the real implementation for just
	## the stubbed method.
	func to_do_nothing() -> StubBuilder:
		if _disabled:
			return self
		_suite._gd_tools_stub_register(
				_double_id, _method, _args, "do_nothing", null
		)
		return self

	## Forward every matching call to the real implementation.
	func to_call_super() -> StubBuilder:
		if _disabled:
			return self
		_suite._gd_tools_stub_register(
				_double_id, _method, _args, "call_super", null
		)
		return self


## Build the GDScript source text for a test double of a target script.
class Doubler:
	const MOCK_SCRIPT_PATH := "res://addons/gd-tools-test/gd_tools_mock.gd"
	const PARAM_PREFIX := "p_"

	## Collect the doublable methods of a target script.
	##
	## Static methods cannot be reached through an instance and variadic
	## methods cannot be redeclared with a fixed signature, so both are
	## excluded from doubling.
	static func collect_methods(target_script: Script) -> Array:
		return collect_methods_from_list(target_script.get_script_method_list())


	## Same filtering for metadata obtained from a source other than a Script,
	## notably ClassDB.class_get_method_list() for native engine classes.
	static func collect_methods_from_list(entries: Array) -> Array:
		var methods: Array = []
		var seen := {}
		for meta in entries:
			var flags := int(meta.get("flags", 0))
			if flags & METHOD_FLAG_VARARG or flags & METHOD_FLAG_STATIC:
				continue
			var name := str(meta.get("name", ""))
			# The editor and GDScript synthesize `@...` helper methods (e.g.
			# "@warning_ignore" and lambda wrappers). They are not callable
			# overrides, and redeclaring them in a generated script is a
			# parse error. Deduplicate overrides reported more than once.
			if name.is_empty() or name.begins_with("@") or seen.has(name):
				continue
			seen[name] = true
			methods.append(meta)
		return methods

	## Generate the full source text of a double script.
	##
	## The generated script extends the target by resource path, embeds the
	## creating test instance's id (so runtime decisions can consult the
	## per-test mock state), and redeclares every doublable method as an
	## untyped override whose body delegates to `__gd_tools`. Overriding
	## without return type annotations is what lets a full double return null
	## from methods with typed returns.
	static func generate(
			target_script: Script,
			suite_id: int,
			is_partial: bool,
			methods: Array
	) -> String:
		var lines: Array[String] = []
		lines.append('extends "%s"' % target_script.resource_path)
		lines.append("")
		lines.append("var __gd_tools_values = {")
		lines.append('\t"suite_id": %d,' % suite_id)
		lines.append(
				'\t"is_partial": %s,' % ("true" if is_partial else "false")
		)
		lines.append('\t"path": "%s",' % target_script.resource_path)
		lines.append("}")
		lines.append(
				'var __gd_tools = load("%s").new(self, __gd_tools_values)'
						% MOCK_SCRIPT_PATH
		)
		for meta in methods:
			lines.append("")
			lines.append(_method_text(meta))
		return "\n".join(lines)

	## Generate a proxy double for a script without a resource path (inner
	## classes, in-memory scripts, native ClassDB classes). The proxy extends
	## the target's base type and forwards calls to a real instance when one
	## is supplied (partial doubles and spies); `metadata_path` is a synthetic
	## key used only to look up cached method metadata on the suite.
	static func generate_proxy(
			base_type: String,
			metadata_path: String,
			suite_id: int,
			is_partial: bool,
			methods: Array,
			forward_id: int
	) -> String:
		var lines: Array[String] = []
		lines.append("extends %s" % base_type)
		lines.append("")
		lines.append("var __gd_tools_values = {")
		lines.append('\t"suite_id": %d,' % suite_id)
		lines.append(
				'\t"is_partial": %s,' % ("true" if is_partial else "false")
		)
		lines.append('\t"path": "%s",' % metadata_path)
		lines.append('\t"forward_id": %d,' % forward_id)
		lines.append('\t"method_names": %s,' % _string_array_literal(methods))
		lines.append("}")
		lines.append(
				'var __gd_tools = load("%s").new(self, __gd_tools_values)'
						% MOCK_SCRIPT_PATH
		)
		for meta in methods:
			lines.append("")
			lines.append(_proxy_method_text(meta))
		return "\n".join(lines)


	static func _string_array_literal(methods: Array) -> String:
		var names: Array[String] = []
		for meta in methods:
			names.append('"%s"' % str(meta.get("name", "")))
		return "[%s]" % ", ".join(names)


	static func _proxy_method_text(meta: Dictionary) -> String:
		var method_name := str(meta["name"])
		if method_name == "_init":
			return _proxy_init_text()
		var params := _params_text(meta)
		var args := _args_text(meta)
		if _is_void_return(meta):
			return "\n".join([
					"func %s(%s):" % [method_name, params],
					'\t__gd_tools.record("%s", [%s])' % [method_name, args],
					'\tawait __gd_tools.respond_or_forward("%s", [%s])'
							% [method_name, args],
			])
		if _is_nullable_return(meta):
			return "\n".join([
					"func %s(%s):" % [method_name, params],
					'\t__gd_tools.record("%s", [%s])' % [method_name, args],
					'\treturn __gd_tools.respond_or_forward("%s", [%s])'
							% [method_name, args],
			])
		return "\n".join([
				"func %s(%s):" % [method_name, params],
				'\t__gd_tools.record("%s", [%s])' % [method_name, args],
				'\treturn __gd_tools.coerce("%s", __gd_tools.respond_or_forward("%s", [%s]))'
						% [method_name, method_name, args],
		])


	static func _proxy_init_text() -> String:
		# The proxy itself has no constructor contract to honour; the real
		# instance behind it, if any, was constructed with init_args already.
		return "\n".join([
				"func _init():",
				'\t__gd_tools.record("_init", [])',
		])


	static func _method_text(meta: Dictionary) -> String:
		var method_name := str(meta["name"])
		if method_name == "_init":
			return _init_text(meta)
		var params := _params_text(meta)
		var args := _args_text(meta)
		if _is_void_return(meta):
			# An override of a void method is itself void: it may not return
			# a value at all. `await super()` also covers void coroutines,
			# whose real implementation must be waited for before the test
			# continues. Awaiting a plain (non-coroutine) super call is legal
			# and simply resumes immediately.
			return "\n".join([
					"func %s(%s):" % [method_name, params],
					'\t__gd_tools.record("%s", [%s])' % [method_name, args],
					'\tif __gd_tools.calls_super("%s", [%s]):'
							% [method_name, args],
					"\t\tawait super(%s)" % args,
					"\telse:",
					'\t\t__gd_tools.respond("%s", [%s])' % [method_name, args],
			])
		if _is_nullable_return(meta):
			return "\n".join([
					"func %s(%s):" % [method_name, params],
					'\t__gd_tools.record("%s", [%s])' % [method_name, args],
					'\tif __gd_tools.calls_super("%s", [%s]):'
							% [method_name, args],
					"\t\treturn await super(%s)" % args,
					'\treturn __gd_tools.respond("%s", [%s])'
							% [method_name, args],
			])
		# Typed primitive returns cannot legally answer null, so the stub
		# result goes through coerce() to become the type's zero value.
		return "\n".join([
				"func %s(%s):" % [method_name, params],
				'\t__gd_tools.record("%s", [%s])' % [method_name, args],
				'\tif __gd_tools.calls_super("%s", [%s]):' % [method_name, args],
				"\t\treturn await super(%s)" % args,
				'\treturn __gd_tools.coerce("%s", __gd_tools.respond("%s", [%s]))'
						% [method_name, method_name, args],
		])

	static func _is_void_return(meta: Dictionary) -> bool:
		var return_meta: Dictionary = meta.get("return", {})
		return (
				int(return_meta.get("type", TYPE_NIL)) == TYPE_NIL
				and (
						int(return_meta.get("usage", 0))
						& PROPERTY_USAGE_NIL_IS_VARIANT
				) == 0
		)

	static func _is_nullable_return(meta: Dictionary) -> bool:
		var return_meta: Dictionary = meta.get("return", {})
		var type_id := int(return_meta.get("type", TYPE_NIL))
		if type_id == TYPE_NIL:
			return (
					(
							int(return_meta.get("usage", 0))
							& PROPERTY_USAGE_NIL_IS_VARIANT
					) != 0
			)
		return type_id == TYPE_OBJECT

	static func _init_text(meta: Dictionary) -> String:
		return "\n".join([
				"func _init(%s):" % _params_text(meta),
				"\tsuper(%s)" % _args_text(meta),
				'\t__gd_tools.record("_init", [%s])' % _args_text(meta),
		])

	static func _params_text(meta: Dictionary) -> String:
		var method_name := str(meta["name"])
		var params: Array[String] = []
		var args: Array = meta.get("args", [])
		for index in range(args.size()):
			params.append(
					'%s = __gd_tools.default_val("%s", %d)'
							% [PARAM_PREFIX + str(args[index]["name"]), method_name, index]
			)
		return ", ".join(params)

	static func _args_text(meta: Dictionary) -> String:
		var names: Array[String] = []
		for arg in meta.get("args", []):
			names.append(PARAM_PREFIX + str(arg["name"]))
		return ", ".join(names)
