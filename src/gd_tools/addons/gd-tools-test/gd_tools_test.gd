class_name GdToolsTest
extends Node

## Base class for gd-tools native GDScript tests.
##
## The runner owns lifecycle and process management. This class only provides
## the assertion surface and Godot-specific waits needed by a test suite.

signal _gd_tools_wait_resolved

var _gd_tools_failures: Array[Dictionary] = []
var _gd_tools_suite_state: Dictionary = {}
var _gd_tools_test_context: GdToolsTestContext = null
var _gd_tools_skipped := false
var _gd_tools_skip_reason := ""
var _gd_tools_wait_received := false
var _gd_tools_wait_signal = null
var _gd_tools_wait_timer: SceneTreeTimer = null
var _gd_tools_wait_callable = null
var _gd_tools_mock_methods: Dictionary = {}
var _gd_tools_typed_array_zeros: Dictionary = {}
var _gd_tools_typed_dictionary_factories: Dictionary = {}
var _gd_tools_stub_registry: Dictionary = {}
var _gd_tools_signal_watchers: Dictionary = {}
var _gd_tools_case_index := 0
var _gd_tools_parameter_names: Array = []
var _gd_tools_parameter_values: Array = []
var _gd_tools_snapshot_suite_name := ""
var _gd_tools_snapshot_test_name := ""
var _gd_tools_snapshot_call_count := 0
var _gd_tools_snapshots_written: Array[String] = []
var _gd_tools_snapshots_updated: Array[String] = []
var _gd_tools_snapshots_matched := 0
var _gd_tools_auto_free_objects: Array = []
# Orphan-node baseline for the current test; -1 means not captured yet. The
# runner re-captures it before `before_each`, so a value set earlier (by
# `clear_failures()` on a fresh instance, or on entering the tree) is only a
# fallback for standalone use outside the runner.
var _gd_tools_orphan_baseline := -1
var _gd_tools_expected_push_errors: Array[String] = []
var _gd_tools_captured_push_errors: Array[String] = []
var _gd_tools_matched_push_errors: Array[String] = []

const _GD_TOOLS_SNAPSHOT_SERIALIZER := preload(
	"res://addons/gd-tools-test/gd_tools_snapshot_serializer.gd"
)
const _GD_TOOLS_SNAPSHOT_STORE := preload(
	"res://addons/gd-tools-test/gd_tools_snapshot_store.gd"
)
const _GD_TOOLS_SNAPSHOT_DEFAULT_BASE := "res://.gd-tools/snapshots"


func _gd_tools_record_failure(
	assertion: String, message: String = "", actual = null, expected = null
) -> void:
	## Record one structured assertion failure for the current test.
	##
	## Failures are discarded once the test has been skipped. The guard lives
	## here rather than in each assertion so that every assertion, present and
	## future, honours a skip without being modified.
	if _gd_tools_skipped:
		return
	var source := ""
	var line := 0
	var stack: Array[Dictionary] = get_stack()
	for frame in stack:
		var frame_source := str(frame.get("source", ""))
		if (
			frame_source.ends_with("gd_tools_test.gd")
			or frame_source.ends_with("gd_tools_test_runner.gd")
		):
			continue
		source = frame_source
		line = int(frame.get("line", 0))
		break
	# Context helpers report failures under non-assertion labels and their
	# consumers pin the plain `str()` rendering, so only enrich failures that
	# originate from an `assert_*` method.
	var actual_text: String = str(actual)
	var expected_text: String = str(expected)
	if assertion.begins_with("assert_"):
		actual_text = _gd_tools_format_value(actual)
		expected_text = _gd_tools_format_value(expected)
	(
		_gd_tools_failures
		. append(
			{
				"assertion": assertion,
				"message": message,
				"actual": actual_text,
				"expected": expected_text,
				"source": source,
				"line": line,
			}
		)
	)


func get_failures() -> Array[Dictionary]:
	## Return a copy of failures recorded by the current test instance.
	return _gd_tools_failures.duplicate(true)


func clear_failures() -> void:
	## Clear per-test assertion state before reusing a test instance.
	_gd_tools_failures.clear()
	_gd_tools_skipped = false
	_gd_tools_skip_reason = ""
	_gd_tools_reset_signal_watch()
	# Capture the orphan baseline only once: suites call `clear_failures()`
	# mid-test to discard recorded failures, and re-capturing there would
	# silently forgive nodes leaked earlier in the same test.
	if _gd_tools_orphan_baseline < 0:
		_gd_tools_orphan_baseline = get_orphan_node_count()


func _enter_tree() -> void:
	if _gd_tools_orphan_baseline < 0:
		_gd_tools_orphan_baseline = get_orphan_node_count()


func _gd_tools_set_suite_state(state: Dictionary) -> void:
	## Share the suite-scoped state dictionary with a fresh test instance.
	_gd_tools_suite_state = state


func _gd_tools_get_suite_state() -> Dictionary:
	## Return the suite-scoped state dictionary.
	return _gd_tools_suite_state


func get_test_context() -> GdToolsTestContext:
	## Return the scene/resource context for the current test attempt.
	return _gd_tools_test_context


func _gd_tools_set_test_context(context: GdToolsTestContext) -> void:
	## Attach an integration context before lifecycle hooks execute.
	_gd_tools_test_context = context


func _gd_tools_clear_test_context() -> void:
	## Detach the completed attempt context before releasing its resources.
	if _gd_tools_test_context != null:
		_gd_tools_test_context.clear()
	_gd_tools_test_context = null


func auto_free(obj):
	## Register `obj` to be freed during per-test teardown and return it.
	##
	## Teardown runs after `after_each`, in LIFO (reverse registration)
	## order, so objects registered later are freed first. Already-freed
	## instances and `RefCounted` instances are skipped silently: a
	## `RefCounted` releases itself when its last reference goes away and
	## must never be freed by hand. Registering a `Node` that stays outside
	## the tree does not count against `assert_no_new_orphans()`.
	if obj == null or typeof(obj) != TYPE_OBJECT or not is_instance_valid(obj):
		# Nothing to register: only live `Object` instances can be freed at
		# teardown, and checking `typeof` + `is_instance_valid` before any `is`
		# test avoids script errors on freed instances while keeping
		# non-Objects out of `_gd_tools_auto_free_objects`.
		return obj
	if _gd_tools_orphan_baseline < 0:
		_gd_tools_orphan_baseline = get_orphan_node_count()
	_gd_tools_auto_free_objects.append(obj)
	return obj


## Alias for `auto_free()`, matching the GUT spelling.
func autofree(obj):
	return auto_free(obj)


func add_child_auto_free(node: Node, legible_unique_name: bool = false) -> Node:
	## Add `node` as a child and register it with `auto_free()`.
	##
	## `legible_unique_name` is forwarded as `force_readable_name` to
	## `add_child()`. Returns the registered node.
	if node == null:
		return null
	add_child(node, legible_unique_name)
	auto_free(node)
	return node


## Alias for `add_child_auto_free()`, matching the GUT spelling.
func add_child_autofree(node: Node, legible_unique_name: bool = false) -> Node:
	return add_child_auto_free(node, legible_unique_name)


func _gd_tools_cleanup_auto_free() -> void:
	## Free every registered object in LIFO order. Called by the runner
	## after `after_each`; safe to call more than once.
	while not _gd_tools_auto_free_objects.is_empty():
		var obj = _gd_tools_auto_free_objects.pop_back()
		# `is_instance_valid` must come before any `is` test: testing a
		# freed instance with `is` is itself a script error in GDScript.
		if obj == null or not is_instance_valid(obj):
			continue
		if obj is RefCounted:
			continue
		if obj is Node and (obj as Node).is_queued_for_deletion():
			# Already scheduled for deletion; freeing again would error.
			continue
		obj.free()


func get_orphan_node_count() -> int:
	## Return the current raw `OBJECT_ORPHAN_NODE_COUNT` monitor value.
	##
	## This is the engine-wide count of nodes created outside the scene
	## tree, not a per-test delta: two tests in one process share the same
	## counter, which is why `assert_no_new_orphans()` compares against the
	## per-test baseline instead.
	return int(Performance.get_monitor(Performance.OBJECT_ORPHAN_NODE_COUNT))


func _gd_tools_begin_orphan_tracking() -> int:
	## Capture the per-test orphan baseline and return it. The runner calls
	## this before `before_each` for every test attempt.
	_gd_tools_orphan_baseline = get_orphan_node_count()
	return _gd_tools_orphan_baseline


func _gd_tools_subtree_node_count(node: Node) -> int:
	## Return the number of nodes in `node`'s subtree, including itself.
	var count := 1
	for child in node.get_children():
		count += _gd_tools_subtree_node_count(child)
	return count


func _gd_tools_pending_auto_free_orphan_count() -> int:
	## Count orphan nodes owned by pending `auto_free` registrations.
	##
	## Only registered `Node` roots outside the tree contribute: an
	## in-tree node is not an orphan, and a registered descendant of another
	## registered root is counted once, as part of that root's subtree, so
	## nested subtrees are neither missed nor double-counted.
	var roots: Array[Node] = []
	var seen: Dictionary = {}
	for obj in _gd_tools_auto_free_objects:
		# Validity first, for the same reason as in `_gd_tools_cleanup_auto_free`.
		if not is_instance_valid(obj) or not (obj is Node):
			continue
		var node := obj as Node
		var instance_id := node.get_instance_id()
		if seen.has(instance_id):
			continue
		seen[instance_id] = true
		roots.append(node)
	var pending := 0
	for node in roots:
		if node.is_inside_tree():
			continue
		var shadowed := false
		var ancestor := node.get_parent()
		while ancestor != null:
			if seen.has(ancestor.get_instance_id()):
				shadowed = true
				break
			ancestor = ancestor.get_parent()
		if shadowed:
			continue
		pending += _gd_tools_subtree_node_count(node)
	return pending


func _gd_tools_new_orphan_count() -> int:
	## Return orphans leaked since the baseline, ignoring pending
	## `auto_free` subtrees that teardown will still free.
	if _gd_tools_orphan_baseline < 0:
		_gd_tools_orphan_baseline = get_orphan_node_count()
	var delta := (
		get_orphan_node_count()
		- _gd_tools_orphan_baseline
		- _gd_tools_pending_auto_free_orphan_count()
	)
	return maxi(delta, 0)


func assert_no_new_orphans(message: String = "") -> void:
	## Assert that no orphan nodes leaked since the per-test baseline.
	##
	## Nodes registered with `auto_free()` and still pending teardown do
	## not count, including whole out-of-tree subtrees below a registered
	## root. An untracked `Node.new()` left unfreed fails with its count.
	var leaked := _gd_tools_new_orphan_count()
	if leaked > 0:
		_gd_tools_record_failure(
			"assert_no_new_orphans",
			_gd_tools_detail(message, "%d new orphan node(s) leaked" % leaked),
			leaked,
			0
		)


func expect_push_error(pattern: String = "") -> void:
	## Queue an expectation that `push_error()` will be called.
	##
	## Each call expects exactly one matching error: captured errors are
	## matched against the queue in registration order by substring, and
	## an empty pattern matches any error. Matched errors are demoted by
	## the runner so they do not escalate the run to exit 2; expectations
	## still queued at teardown fail the test.
	_gd_tools_expected_push_errors.append(pattern)


func get_captured_push_errors() -> Array[String]:
	## Return every `push_error()` message captured during this test.
	return _gd_tools_captured_push_errors.duplicate()


func _gd_tools_capture_push_error(captured_message: String) -> bool:
	## Record one trapped `push_error()` and report whether it matched the
	## earliest queued expectation that contains it as a substring.
	##
	## Called synchronously by the runner's logger trap, so
	## `get_captured_push_errors()` is already up to date on the next line
	## of test code. The empty pattern needs an explicit check because
	## `"text".contains("")` is false in GDScript.
	_gd_tools_captured_push_errors.append(captured_message)
	for index in range(_gd_tools_expected_push_errors.size()):
		var pattern := _gd_tools_expected_push_errors[index]
		if pattern.is_empty() or captured_message.contains(pattern):
			_gd_tools_expected_push_errors.remove_at(index)
			_gd_tools_matched_push_errors.append(captured_message)
			return true
	return false


func _gd_tools_record_unmet_push_error_expectations() -> void:
	## Fail the test for every `expect_push_error()` that never matched.
	## Called by the runner after `after_each` and `auto_free` cleanup.
	if _gd_tools_expected_push_errors.is_empty():
		return
	var unmet := _gd_tools_expected_push_errors.duplicate()
	_gd_tools_expected_push_errors.clear()
	_gd_tools_record_failure(
		"expect_push_error",
		(
			"Expected %d push_error(s) that never occurred: %s"
			% [unmet.size(), unmet]
		),
		unmet,
		[]
	)


## Variant types whose instances answer a membership query. GDScript spells
## membership `has()` on these, except for String, which spells it
## `contains()`. Object values are handled separately by a `has_method` probe
## so a user's own container class is accepted without being listed here.
const _GD_TOOLS_MEMBERSHIP_TYPES := [
	TYPE_ARRAY,
	TYPE_DICTIONARY,
	TYPE_STRING,
	TYPE_PACKED_BYTE_ARRAY,
	TYPE_PACKED_INT32_ARRAY,
	TYPE_PACKED_INT64_ARRAY,
	TYPE_PACKED_FLOAT32_ARRAY,
	TYPE_PACKED_FLOAT64_ARRAY,
	TYPE_PACKED_STRING_ARRAY,
	TYPE_PACKED_VECTOR2_ARRAY,
	TYPE_PACKED_VECTOR3_ARRAY,
	TYPE_PACKED_VECTOR4_ARRAY,
	TYPE_PACKED_COLOR_ARRAY,
]

## Variant types that support component-wise approximate comparison. They all
## expose scalar or nested math components, so one recursive delta walker
## covers every one of them without a special case per assertion.
const _GD_TOOLS_ALMOST_TYPES := [
	TYPE_INT,
	TYPE_FLOAT,
	TYPE_VECTOR2,
	TYPE_VECTOR3,
	TYPE_VECTOR4,
	TYPE_COLOR,
	TYPE_QUATERNION,
	TYPE_BASIS,
	TYPE_TRANSFORM2D,
	TYPE_TRANSFORM3D,
	TYPE_RECT2,
	TYPE_AABB,
	TYPE_PLANE,
]

## Variant types exposing `is_empty()`, accepted by assert_empty/assert_not_empty.
const _GD_TOOLS_EMPTY_TYPES := [
	TYPE_STRING,
	TYPE_STRING_NAME,
	TYPE_ARRAY,
	TYPE_DICTIONARY,
	TYPE_PACKED_BYTE_ARRAY,
	TYPE_PACKED_INT32_ARRAY,
	TYPE_PACKED_INT64_ARRAY,
	TYPE_PACKED_FLOAT32_ARRAY,
	TYPE_PACKED_FLOAT64_ARRAY,
	TYPE_PACKED_STRING_ARRAY,
	TYPE_PACKED_VECTOR2_ARRAY,
	TYPE_PACKED_VECTOR3_ARRAY,
	TYPE_PACKED_VECTOR4_ARRAY,
	TYPE_PACKED_COLOR_ARRAY,
]


func _gd_tools_is_numeric(value) -> bool:
	## Return whether a value can take part in a numeric comparison.
	## `is` would raise on a freed instance, so classify by variant type.
	var value_type := typeof(value)
	return value_type == TYPE_INT or value_type == TYPE_FLOAT


func _gd_tools_is_identity_bearing(value) -> bool:
	## Return whether this type can distinguish two separately created values
	## that compare equal, which is what makes reference identity meaningful.
	return value is Object or value is Array or value is Dictionary


func _gd_tools_can_check_membership(value) -> bool:
	## Return whether a value answers a membership query.
	if _GD_TOOLS_MEMBERSHIP_TYPES.has(typeof(value)):
		return true
	# `is` on a freed instance raises a script error before this guard can
	# report a clean failure, so check validity by variant type first.
	if typeof(value) == TYPE_OBJECT:
		return is_instance_valid(value) and value.has_method("has")
	return false


func _gd_tools_element_fits(container, element) -> bool:
	## Return whether `element` is a type the container can be asked about.
	##
	## Every builtin answers membership with a TYPED parameter, so a mismatched
	## element raises inside `has()`/`contains()` rather than returning false.
	## That is a GDScript runtime error, which the runner captures and escalates
	## to exit 2 -- exactly the outcome spec R4 exists to prevent. Checking the
	## container alone was not enough: `assert_has("abc", 5)` passed the container
	## check and then raised `Invalid type in function 'contains' in base 'String'`.
	## A freed instance must be rejected before the `is` chain below touches it.
	if (
		(typeof(container) == TYPE_OBJECT and not is_instance_valid(container))
		or (typeof(element) == TYPE_OBJECT and not is_instance_valid(element))
	):
		return false
	if container is String or container is PackedStringArray:
		return element is String or element is StringName
	if (
		container is PackedByteArray
		or container is PackedInt32Array
		or container is PackedInt64Array
	):
		return element is int
	if container is PackedFloat32Array or container is PackedFloat64Array:
		return element is int or element is float
	if container is PackedVector2Array:
		return element is Vector2
	if container is PackedVector3Array:
		return element is Vector3
	if container is PackedVector4Array:
		return element is Vector4
	if container is PackedColorArray:
		return element is Color
	# Array and Dictionary accept any Variant, and a user container's own `has`
	# signature is the authority on what it will accept.
	return true


func _gd_tools_membership(container, element) -> bool:
	## Perform a membership query, bridging String's different spelling.
	if container is String:
		return container.contains(element)
	return container.has(element)


func _gd_tools_detail(message: String, detail: String) -> String:
	## Combine a caller-supplied message with assertion-specific detail.
	return detail if message.is_empty() else "%s: %s" % [message, detail]


func _gd_tools_record_type_failure(
	assertion: String, expectation: String, value, position: int, hint: String = ""
) -> void:
	## Record a failure for a wrongly typed argument instead of raising.
	##
	## Spec R4: a GDScript runtime error here would be captured by the runner
	## and escalate the entire run to exit 2, turning one bad call in one test
	## into a run-level environment failure. Naming the type is actionable.
	var message := (
		"%s expects %s at argument %d, got %s"
		% [assertion, expectation, position, type_string(typeof(value))]
	)
	if not hint.is_empty():
		message += ". " + hint
	_gd_tools_record_failure(assertion, message, value, expectation)


func _gd_tools_format_value(value) -> String:
	## Render a value with enough type information to make a failure legible.
	##
	## Plain integers keep their bare `str()` spelling so existing diagnostics
	## remain byte-for-byte compatible. Strings are quoted and typed, floats
	## keep their fractional spelling, and instances carry their identity.
	# A freed instance compares equal to null on Godot 4.7, so it must be
	# identified by type and validity before the null branch below.
	if typeof(value) == TYPE_OBJECT and not is_instance_valid(value):
		return "<freed instance>"
	if value == null:
		return "null (Nil)"
	var value_type := typeof(value)
	if value_type == TYPE_INT:
		return str(value)
	if value_type == TYPE_STRING or value_type == TYPE_STRING_NAME:
		return "\"%s\" (%s)" % [str(value), type_string(value_type)]
	if value_type == TYPE_FLOAT:
		return "%s (float)" % str(value)
	if value_type == TYPE_OBJECT:
		if value is Node:
			return "%s (%s, name=%s)" % [
				str(value), value.get_class(), (value as Node).name
			]
		var class_label: String = value.get_class()
		var script = value.get_script()
		if script is Script:
			var global_name := str((script as Script).get_global_name())
			if not global_name.is_empty():
				class_label = global_name
		return "%s (%s)" % [str(value), class_label]
	return "%s (%s)" % [str(value), type_string(value_type)]


func _gd_tools_is_almost_type(value) -> bool:
	## Return whether a value supports component-wise approximate comparison.
	return _GD_TOOLS_ALMOST_TYPES.has(typeof(value))


func _gd_tools_almost_types_match(actual, expected) -> bool:
	## Numeric scalars may mix int and float; math types must match exactly.
	var actual_type := typeof(actual)
	var expected_type := typeof(expected)
	if actual_type == expected_type:
		return true
	return (
		(actual_type == TYPE_INT or actual_type == TYPE_FLOAT)
		and (expected_type == TYPE_INT or expected_type == TYPE_FLOAT)
	)


func _gd_tools_almost_delta(actual, expected) -> float:
	## Return the largest absolute component difference between two values.
	##
	## Called only with values of the same supported type. Each branch recurses
	## until it reaches scalar components, so one walker covers Basis axes,
	## transforms, rectangles and planes as well as plain vectors.
	if actual is int or actual is float:
		return absf(float(actual) - float(expected))
	if actual is Vector2:
		var a: Vector2 = actual
		var b: Vector2 = expected
		return maxf(
			_gd_tools_almost_delta(a.x, b.x),
			_gd_tools_almost_delta(a.y, b.y)
		)
	if actual is Vector3:
		var a: Vector3 = actual
		var b: Vector3 = expected
		return maxf(
			_gd_tools_almost_delta(a.x, b.x),
			maxf(
				_gd_tools_almost_delta(a.y, b.y),
				_gd_tools_almost_delta(a.z, b.z)
			)
		)
	if actual is Vector4:
		var a: Vector4 = actual
		var b: Vector4 = expected
		return maxf(
			_gd_tools_almost_delta(a.x, b.x),
			maxf(
				_gd_tools_almost_delta(a.y, b.y),
				maxf(
					_gd_tools_almost_delta(a.z, b.z),
					_gd_tools_almost_delta(a.w, b.w)
				)
			)
		)
	if actual is Color:
		var a: Color = actual
		var b: Color = expected
		return maxf(
			_gd_tools_almost_delta(a.r, b.r),
			maxf(
				_gd_tools_almost_delta(a.g, b.g),
				maxf(
					_gd_tools_almost_delta(a.b, b.b),
					_gd_tools_almost_delta(a.a, b.a)
				)
			)
		)
	if actual is Quaternion:
		var a: Quaternion = actual
		var b: Quaternion = expected
		return maxf(
			_gd_tools_almost_delta(a.x, b.x),
			maxf(
				_gd_tools_almost_delta(a.y, b.y),
				maxf(
					_gd_tools_almost_delta(a.z, b.z),
					_gd_tools_almost_delta(a.w, b.w)
				)
			)
		)
	if actual is Basis:
		var a: Basis = actual
		var b: Basis = expected
		return maxf(
			_gd_tools_almost_delta(a.x, b.x),
			maxf(
				_gd_tools_almost_delta(a.y, b.y),
				_gd_tools_almost_delta(a.z, b.z)
			)
		)
	if actual is Transform2D:
		var a: Transform2D = actual
		var b: Transform2D = expected
		return maxf(
			_gd_tools_almost_delta(a.x, b.x),
			maxf(
				_gd_tools_almost_delta(a.y, b.y),
				_gd_tools_almost_delta(a.origin, b.origin)
			)
		)
	if actual is Transform3D:
		var a: Transform3D = actual
		var b: Transform3D = expected
		return maxf(
			_gd_tools_almost_delta(a.basis, b.basis),
			_gd_tools_almost_delta(a.origin, b.origin)
		)
	if actual is Rect2:
		var a: Rect2 = actual
		var b: Rect2 = expected
		return maxf(
			_gd_tools_almost_delta(a.position, b.position),
			_gd_tools_almost_delta(a.size, b.size)
		)
	if actual is AABB:
		var a: AABB = actual
		var b: AABB = expected
		return maxf(
			_gd_tools_almost_delta(a.position, b.position),
			_gd_tools_almost_delta(a.size, b.size)
		)
	if actual is Plane:
		var a: Plane = actual
		var b: Plane = expected
		return maxf(
			_gd_tools_almost_delta(a.normal, b.normal),
			_gd_tools_almost_delta(a.d, b.d)
		)
	return INF


func assert_gt(actual, expected, message: String = "") -> void:
	## Assert that a value is strictly greater than another.
	if not _gd_tools_is_numeric(actual):
		_gd_tools_record_type_failure("assert_gt", "a number", actual, 1)
		return
	if not _gd_tools_is_numeric(expected):
		_gd_tools_record_type_failure("assert_gt", "a number", expected, 2)
		return
	if actual <= expected:
		_gd_tools_record_failure("assert_gt", message, actual, expected)


func assert_gte(actual, expected, message: String = "") -> void:
	## Assert that a value is greater than or equal to another.
	if not _gd_tools_is_numeric(actual):
		_gd_tools_record_type_failure("assert_gte", "a number", actual, 1)
		return
	if not _gd_tools_is_numeric(expected):
		_gd_tools_record_type_failure("assert_gte", "a number", expected, 2)
		return
	if actual < expected:
		_gd_tools_record_failure("assert_gte", message, actual, expected)


func assert_lt(actual, expected, message: String = "") -> void:
	## Assert that a value is strictly less than another.
	if not _gd_tools_is_numeric(actual):
		_gd_tools_record_type_failure("assert_lt", "a number", actual, 1)
		return
	if not _gd_tools_is_numeric(expected):
		_gd_tools_record_type_failure("assert_lt", "a number", expected, 2)
		return
	if actual >= expected:
		_gd_tools_record_failure("assert_lt", message, actual, expected)


func assert_lte(actual, expected, message: String = "") -> void:
	## Assert that a value is less than or equal to another.
	if not _gd_tools_is_numeric(actual):
		_gd_tools_record_type_failure("assert_lte", "a number", actual, 1)
		return
	if not _gd_tools_is_numeric(expected):
		_gd_tools_record_type_failure("assert_lte", "a number", expected, 2)
		return
	if actual > expected:
		_gd_tools_record_failure("assert_lte", message, actual, expected)


func assert_between(value, lower, upper, message: String = "") -> void:
	## Assert that a value falls within a range. BOTH bounds are INCLUSIVE.
	##
	## Inclusive is deliberate: a test ported from GUT must not change meaning
	## on the way across. Do not "fix" this to be exclusive.
	if not _gd_tools_is_numeric(value):
		_gd_tools_record_type_failure("assert_between", "a number", value, 1)
		return
	if not _gd_tools_is_numeric(lower):
		_gd_tools_record_type_failure("assert_between", "a number", lower, 2)
		return
	if not _gd_tools_is_numeric(upper):
		_gd_tools_record_type_failure("assert_between", "a number", upper, 3)
		return
	if value < lower:
		_gd_tools_record_failure(
			"assert_between",
			_gd_tools_detail(message, "value %s is below the lower bound %s" % [value, lower]),
			value,
			lower
		)
	elif value > upper:
		_gd_tools_record_failure(
			"assert_between",
			_gd_tools_detail(message, "value %s is above the upper bound %s" % [value, upper]),
			value,
			upper
		)


func assert_almost_eq(actual, expected, max_delta, message: String = "") -> void:
	## Assert that two values differ by no more than `max_delta`.
	##
	## Numbers and Godot's math types are compared component by component;
	## the largest component difference decides the outcome. Both values must
	## have the same type (int and float may mix), and a wrong type records a
	## clean failure (R4).
	if not _gd_tools_is_almost_type(actual):
		_gd_tools_record_type_failure(
			"assert_almost_eq", "a number or Godot math type", actual, 1
		)
		return
	if not _gd_tools_is_almost_type(expected):
		_gd_tools_record_type_failure(
			"assert_almost_eq", "a Godot math type", expected, 2
		)
		return
	if not _gd_tools_almost_types_match(actual, expected):
		_gd_tools_record_type_failure(
			"assert_almost_eq", "the same type as actual", expected, 2
		)
		return
	if not _gd_tools_is_numeric(max_delta):
		_gd_tools_record_type_failure("assert_almost_eq", "a number", max_delta, 3)
		return
	var delta: float = _gd_tools_almost_delta(actual, expected)
	if delta > max_delta:
		_gd_tools_record_failure(
			"assert_almost_eq",
			_gd_tools_detail(
				message,
				"difference %s exceeds the allowance %s" % [delta, max_delta]
			),
			actual,
			expected
		)


func assert_almost_ne(actual, expected, max_delta, message: String = "") -> void:
	## Assert that two values differ by more than `max_delta`.
	##
	## The inverse of `assert_almost_eq`: values closer than or equal to the
	## allowance fail. The same type table and component-wise delta are used.
	if not _gd_tools_is_almost_type(actual):
		_gd_tools_record_type_failure(
			"assert_almost_ne", "a number or Godot math type", actual, 1
		)
		return
	if not _gd_tools_is_almost_type(expected):
		_gd_tools_record_type_failure(
			"assert_almost_ne", "a Godot math type", expected, 2
		)
		return
	if not _gd_tools_almost_types_match(actual, expected):
		_gd_tools_record_type_failure(
			"assert_almost_ne", "the same type as actual", expected, 2
		)
		return
	if not _gd_tools_is_numeric(max_delta):
		_gd_tools_record_type_failure("assert_almost_ne", "a number", max_delta, 3)
		return
	var delta: float = _gd_tools_almost_delta(actual, expected)
	if delta <= max_delta:
		_gd_tools_record_failure(
			"assert_almost_ne",
			_gd_tools_detail(
				message,
				"difference %s is within the allowance %s" % [delta, max_delta]
			),
			actual,
			expected
		)


func assert_has(container, element, message: String = "") -> void:
	## Assert that a container holds an element.
	if not _gd_tools_can_check_membership(container):
		_gd_tools_record_type_failure("assert_has", "a container", container, 1)
		return
	if not _gd_tools_element_fits(container, element):
		_gd_tools_record_type_failure("assert_has", "an element the container can hold", element, 2)
		return
	if not _gd_tools_membership(container, element):
		_gd_tools_record_failure(
			"assert_has",
			_gd_tools_detail(
				message, "%s does not contain %s" % [type_string(typeof(container)), element]
			),
			container,
			element
		)


func assert_in(element, container, message: String = "") -> void:
	## Assert that an element is present in a container.
	##
	## Note the INVERTED argument order relative to `assert_has`. GUT spells it
	## this way and a migrated test must not silently swap subject and object.
	if not _gd_tools_can_check_membership(container):
		_gd_tools_record_type_failure("assert_in", "a container", container, 2)
		return
	if not _gd_tools_element_fits(container, element):
		_gd_tools_record_type_failure("assert_in", "an element the container can hold", element, 1)
		return
	if not _gd_tools_membership(container, element):
		_gd_tools_record_failure(
			"assert_in",
			_gd_tools_detail(
				message, "%s does not contain %s" % [type_string(typeof(container)), element]
			),
			container,
			element
		)


func assert_has_method(object, method, message: String = "") -> void:
	## Assert that an object exposes a named method.
	if object == null or (typeof(object) == TYPE_OBJECT and not is_instance_valid(object)):
		_gd_tools_record_type_failure(
			"assert_has_method", "a live instance", object, 1,
			"a freed instance cannot be queried"
		)
		return
	if not (object is Object):
		_gd_tools_record_type_failure("assert_has_method", "an Object", object, 1)
		return
	if not (method is String or method is StringName):
		_gd_tools_record_type_failure("assert_has_method", "a method name", method, 2)
		return
	if not object.has_method(method):
		_gd_tools_record_failure(
			"assert_has_method",
			_gd_tools_detail(message, "%s has no method %s" % [object.get_class(), method]),
			object,
			method
		)


func assert_is(actual, expected, message: String = "") -> void:
	## Assert that two values are the SAME instance, not merely equal.
	##
	## The identity semantics are unchanged; this only rejects freed instances
	## before `is_same()` can raise a script error on them.
	if typeof(actual) == TYPE_OBJECT and not is_instance_valid(actual):
		_gd_tools_record_type_failure(
			"assert_is",
			"a live value carrying reference identity",
			actual,
			1,
			"a freed instance cannot be compared"
		)
		return
	if typeof(expected) == TYPE_OBJECT and not is_instance_valid(expected):
		_gd_tools_record_type_failure(
			"assert_is",
			"a live value carrying reference identity",
			expected,
			2,
			"a freed instance cannot be compared"
		)
		return
	if not _gd_tools_is_identity_bearing(actual):
		_gd_tools_record_type_failure(
			"assert_is",
			"a value carrying reference identity",
			actual,
			1,
			"Use assert_eq to compare values."
		)
		return
	if not _gd_tools_is_identity_bearing(expected):
		_gd_tools_record_type_failure(
			"assert_is",
			"a value carrying reference identity",
			expected,
			2,
			"Use assert_eq to compare values."
		)
		return
	if not is_same(actual, expected):
		_gd_tools_record_failure(
			"assert_is",
			_gd_tools_detail(message, "distinct instances of %s" % type_string(typeof(actual))),
			actual,
			expected
		)


func assert_true(value: bool, message: String = "") -> void:
	## Assert that a boolean value is true.
	if not value:
		_gd_tools_record_failure("assert_true", message, value, true)


func assert_false(value: bool, message: String = "") -> void:
	## Assert that a boolean value is false.
	if value:
		_gd_tools_record_failure("assert_false", message, value, false)


func assert_eq(actual, expected, message: String = "") -> void:
	## Assert that two values are equal.
	if actual != expected:
		_gd_tools_record_failure("assert_eq", message, actual, expected)


func assert_ne(actual, expected, message: String = "") -> void:
	## Assert that two values are different.
	if actual == expected:
		_gd_tools_record_failure("assert_ne", message, actual, expected)


func assert_null(value, message: String = "") -> void:
	## Assert that a value is null.
	if value != null:
		_gd_tools_record_failure("assert_null", message, value, null)


func assert_not_null(value, message: String = "") -> void:
	## Assert that a value is not null.
	if value == null:
		_gd_tools_record_failure("assert_not_null", message, value, "not null")


func _gd_tools_script_inherits(actual_script, expected_name: String) -> bool:
	## Walk a GDScript's base-script chain for a matching class name.
	var script = actual_script
	while script is Script:
		var script_resource: Script = script
		var name := str(script_resource.get_global_name())
		if name.is_empty():
			name = script_resource.resource_path.get_file().get_basename()
		if name == expected_name:
			return true
		script = script_resource.get_base_script()
	return false


func assert_is_instance_of(value, expected, message: String = "") -> void:
	## Assert that `value` is an instance of a class name or a script.
	##
	## A null or freed target is rejected before any method call: querying a
	## freed instance would raise a script error instead of failing the test.
	if value == null or (typeof(value) == TYPE_OBJECT and not is_instance_valid(value)):
		_gd_tools_record_type_failure(
			"assert_is_instance_of",
			"a live instance",
			value,
			1,
			"the target is null or freed"
		)
		return
	if not (value is Object):
		_gd_tools_record_type_failure(
			"assert_is_instance_of", "an instance", value, 1
		)
		return
	if not (expected is String or expected is StringName or expected is Script):
		_gd_tools_record_type_failure(
			"assert_is_instance_of", "a class name or script", expected, 2
		)
		return
	var expected_name := ""
	if expected is Script:
		var script: Script = expected
		expected_name = str(script.get_global_name())
		if expected_name.is_empty():
			expected_name = script.resource_path.get_file().get_basename()
	else:
		expected_name = str(expected)
	var actual_name: String = value.get_class()
	var actual_script = value.get_script()
	if actual_script is Script:
		var global_name := str((actual_script as Script).get_global_name())
		if not global_name.is_empty():
			actual_name = global_name
	var matches: bool = (
		actual_name == expected_name
		or value.is_class(expected_name)
		or (expected is Script and is_instance_of(value, expected))
		or (
			(expected is String or expected is StringName)
			and _gd_tools_script_inherits(actual_script, expected_name)
		)
	)
	if not matches:
		_gd_tools_record_failure(
			"assert_is_instance_of",
			_gd_tools_detail(
				message,
				"%s is not an instance of %s" % [actual_name, expected_name]
			),
			value,
			expected_name
		)


func assert_typeof(value, expected_type, message: String = "") -> void:
	## Assert that `value` has the given TYPE_* variant type.
	if not _gd_tools_is_numeric(expected_type):
		_gd_tools_record_type_failure(
			"assert_typeof", "a TYPE_* constant", expected_type, 2
		)
		return
	var expected := int(expected_type)
	var actual_type := typeof(value)
	if actual_type != expected:
		_gd_tools_record_failure(
			"assert_typeof",
			_gd_tools_detail(
				message,
				"expected %s, got %s"
				% [type_string(expected), type_string(actual_type)]
			),
			value,
			type_string(expected)
		)


func _gd_tools_assert_not_in(
	element, container, assertion: String, message: String
) -> void:
	## Shared guard and failure path for the two negative membership spellings.
	if not _gd_tools_can_check_membership(container):
		_gd_tools_record_type_failure(assertion, "a container", container, 2)
		return
	if not _gd_tools_element_fits(container, element):
		_gd_tools_record_type_failure(
			assertion, "an element the container can hold", element, 1
		)
		return
	if _gd_tools_membership(container, element):
		_gd_tools_record_failure(
			assertion,
			_gd_tools_detail(
				message,
				"%s contains %s"
				% [type_string(typeof(container)), element]
			),
			container,
			element
		)


func assert_not_in(element, container, message: String = "") -> void:
	## Assert that an element is absent from a container.
	_gd_tools_assert_not_in(element, container, "assert_not_in", message)


func assert_does_not_have(container, element, message: String = "") -> void:
	## Assert that a container does not hold an element (GUT spelling).
	_gd_tools_assert_not_in(
		element, container, "assert_does_not_have", message
	)


func assert_not_has_method(object, method, message: String = "") -> void:
	## Assert that an object does not expose a named method.
	if object == null or (typeof(object) == TYPE_OBJECT and not is_instance_valid(object)):
		_gd_tools_record_type_failure(
			"assert_not_has_method", "a live instance", object, 1,
			"the target is null or freed"
		)
		return
	if not (object is Object):
		_gd_tools_record_type_failure(
			"assert_not_has_method", "an Object", object, 1
		)
		return
	if not (method is String or method is StringName):
		_gd_tools_record_type_failure(
			"assert_not_has_method", "a method name", method, 2
		)
		return
	if object.has_method(method):
		_gd_tools_record_failure(
			"assert_not_has_method",
			_gd_tools_detail(
				message, "%s has method %s" % [object.get_class(), method]
			),
			object,
			method
		)


func assert_has_signal(object, signal_name, message: String = "") -> void:
	## Assert that an object declares a named signal.
	if object == null or (typeof(object) == TYPE_OBJECT and not is_instance_valid(object)):
		_gd_tools_record_type_failure(
			"assert_has_signal", "a live instance", object, 1,
			"the target is null or freed"
		)
		return
	if not (object is Object):
		_gd_tools_record_type_failure("assert_has_signal", "an Object", object, 1)
		return
	if not (signal_name is String or signal_name is StringName):
		_gd_tools_record_type_failure(
			"assert_has_signal", "a signal name", signal_name, 2
		)
		return
	if not object.has_signal(signal_name):
		_gd_tools_record_failure(
			"assert_has_signal",
			_gd_tools_detail(
				message,
				"%s has no signal %s" % [object.get_class(), signal_name]
			),
			object,
			signal_name
		)


func _gd_tools_can_be_empty(value) -> bool:
	## Return whether a value has a meaningful `is_empty()` query.
	return value != null and _GD_TOOLS_EMPTY_TYPES.has(typeof(value))


func assert_empty(value, message: String = "") -> void:
	## Assert that a container has no elements.
	if not _gd_tools_can_be_empty(value):
		_gd_tools_record_type_failure("assert_empty", "a container", value, 1)
		return
	if not value.is_empty():
		_gd_tools_record_failure(
			"assert_empty",
			_gd_tools_detail(
				message, "%s is not empty" % _gd_tools_format_value(value)
			),
			value,
			"empty"
		)


func assert_not_empty(value, message: String = "") -> void:
	## Assert that a container has at least one element.
	if not _gd_tools_can_be_empty(value):
		_gd_tools_record_type_failure(
			"assert_not_empty", "a container", value, 1
		)
		return
	if value.is_empty():
		_gd_tools_record_failure(
			"assert_not_empty",
			_gd_tools_detail(
				message, "%s is empty" % _gd_tools_format_value(value)
			),
			value,
			"a non-empty value"
		)


func assert_freed(value, message: String = "") -> void:
	## Assert that an instance has been freed. Null counts as already freed.
	if value == null:
		return
	if typeof(value) != TYPE_OBJECT:
		_gd_tools_record_type_failure(
			"assert_freed", "an Object or null", value, 1
		)
		return
	if is_instance_valid(value):
		_gd_tools_record_failure(
			"assert_freed",
			_gd_tools_detail(message, "instance is still valid"),
			value,
			"freed"
		)


func assert_string_contains(value, substring, message: String = "") -> void:
	## Assert that a string contains a substring.
	# Classify by variant type: `is` would raise on a freed instance.
	if typeof(value) != TYPE_STRING and typeof(value) != TYPE_STRING_NAME:
		_gd_tools_record_type_failure(
			"assert_string_contains", "a string", value, 1
		)
		return
	if (
		typeof(substring) != TYPE_STRING
		and typeof(substring) != TYPE_STRING_NAME
	):
		_gd_tools_record_type_failure(
			"assert_string_contains", "a substring", substring, 2
		)
		return
	if not str(value).contains(str(substring)):
		_gd_tools_record_failure(
			"assert_string_contains",
			_gd_tools_detail(
				message,
				"%s does not contain %s"
				% [_gd_tools_format_value(value), _gd_tools_format_value(substring)]
			),
			value,
			substring
		)


func assert_match(value, pattern, message: String = "") -> void:
	## Assert that a string matches a wildcard pattern (`*` and `?`).
	# Classify by variant type: `is` would raise on a freed instance.
	if typeof(value) != TYPE_STRING and typeof(value) != TYPE_STRING_NAME:
		_gd_tools_record_type_failure("assert_match", "a string", value, 1)
		return
	if (
		typeof(pattern) != TYPE_STRING
		and typeof(pattern) != TYPE_STRING_NAME
	):
		_gd_tools_record_type_failure("assert_match", "a pattern", pattern, 2)
		return
	if not str(value).match(str(pattern)):
		_gd_tools_record_failure(
			"assert_match",
			_gd_tools_detail(
				message,
				"%s does not match %s"
				% [_gd_tools_format_value(value), _gd_tools_format_value(pattern)]
			),
			value,
			pattern
		)


## Return a full test double of a GDScript script.
##
## Every doublable script method is redeclared on the generated double as an
## untyped override. Unstubbed double methods return null and never run the
## real implementation (GUT semantics). Accepts a preloaded Script, a script
## resource path, a PackedScene, or a native ClassDB class name. Scripts
## without a resource path (inner/in-memory scripts) and native classes are
## doubled through a forwarding proxy. [param init_args] is passed to the
## double's constructor, preserving the target's `_init` contract.
func double(target: Variant, init_args: Array = []) -> Object:
	return _gd_tools_make_double(target, false, init_args, null)


## Return a partial test double of a GDScript script.
##
## Identical to [method double] except that unstubbed methods forward to the
## real implementation via super(), preserving real behaviour except where a
## later stub overrides it.
func partial_double(target: Variant, init_args: Array = []) -> Object:
	return _gd_tools_make_double(target, true, init_args, null)


## Wrap a live instance in a recording proxy that forwards every call to it.
##
## Unlike a double, a spy exercises the real implementation, so it is the
## tool of choice when the behaviour under test must stay intact while calls
## are observed.
func spy(target, init_args: Array = []) -> Object:
	# Untyped so a freed instance reaches the guard instead of being rejected
	# at the call boundary by Godot's typed-parameter check.
	if (
		target == null
		or typeof(target) != TYPE_OBJECT
		or not is_instance_valid(target)
	):
		_gd_tools_record_type_failure(
			"spy", "a live instance", target, 1, "the target is null or freed"
		)
		return null
	var target_script := target.get_script() as Script
	if target_script == null:
		fail(
			(
				"spy() requires an instance of a GDScript script; got: %s"
				% [target]
			)
		)
		return null
	return _gd_tools_make_proxy(target_script, false, init_args, target)


func _gd_tools_make_double(
		target: Variant, is_partial: bool, init_args: Array, forward_target: Variant
) -> Object:
	var resolved := _gd_tools_resolve_mock_target(target)
	if resolved.is_empty():
		fail(
			(
				"double() and partial_double() require a GDScript script,"
				+ " a script resource path, a PackedScene, or a ClassDB class"
				+ " name; got: %s" % [target]
			)
		)
		return null
	var script: Script = resolved.get("script")
	if script != null and script.resource_path.is_empty():
		return _gd_tools_make_proxy(script, is_partial, init_args, forward_target)
	if script == null:
		return _gd_tools_make_class_double(
				str(resolved.get("class_name", "")),
				is_partial,
				init_args,
				forward_target
		)
	var methods := _gd_tools_mock_methods_for(script)
	var source := GdToolsMock.Doubler.generate(
		script, get_instance_id(), is_partial, methods
	)
	var generated := _gd_tools_compile_double(source, script.resource_path)
	if generated == null:
		return null
	# The generated `_init` declares the target's parameters with default
	# expressions, so `new()` with no arguments remains valid too.
	var instance: Object = generated.callv("new", init_args)
	if instance == null:
		return null
	return _gd_tools_finish_double(instance)


func _gd_tools_make_class_double(
		native_class: String, is_partial: bool, init_args: Array, forward_target: Variant
) -> Object:
	var metadata_path := "gdtools://class_db/%s" % native_class
	# GDScript cannot override native ClassDB methods: doing so is a warning
	# that the runner treats as an error. A native double therefore attaches
	# the mock runtime to a real instance without redeclaring its methods;
	# interceptable behaviour lives in GDScript scripts, which the other
	# double paths handle.
	var methods: Array = []
	_gd_tools_mock_methods[metadata_path] = methods
	var source := GdToolsMock.Doubler.generate_proxy(
		native_class,
		metadata_path,
		get_instance_id(),
		is_partial,
		methods,
		_gd_tools_forward_id(is_partial, forward_target, null, native_class, init_args)
	)
	var generated := _gd_tools_compile_double(source, native_class)
	if generated == null:
		return null
	var instance: Object = generated.new()
	if instance == null:
		return null
	return _gd_tools_finish_double(instance)


func _gd_tools_make_proxy(
		script: Script, is_partial: bool, init_args: Array, forward_target: Variant
) -> Object:
	var metadata_path := "gdtools://proxy/%d" % script.get_instance_id()
	var methods := _gd_tools_mock_methods_for_script(script, metadata_path)
	var real: Variant = forward_target
	if real == null and is_partial:
		real = script.callv("new", init_args)
		# The proxy wraps a real instance created here, not one the caller
		# owns, so register a Node for teardown like other doubles.
		if real is Node:
			auto_free(real)
	var source := GdToolsMock.Doubler.generate_proxy(
		script.get_instance_base_type(),
		metadata_path,
		get_instance_id(),
		is_partial,
		methods,
		(real.get_instance_id() if real != null and is_instance_valid(real) else 0)
	)
	var generated := _gd_tools_compile_double(source, script.resource_path)
	if generated == null:
		return null
	var instance: Object = generated.new()
	if instance == null:
		return null
	return _gd_tools_finish_double(instance)


func _gd_tools_forward_id(
		is_partial: bool, forward_target: Variant, script: Variant,
		native_class: String, init_args: Array
) -> int:
	var target: Variant = forward_target
	if target == null and is_partial:
		if script != null:
			target = (script as Script).callv("new", init_args)
		elif native_class != "":
			target = ClassDB.instantiate(native_class)
	if target != null and is_instance_valid(target):
		return target.get_instance_id()
	return 0


func _gd_tools_resolve_mock_target(target: Variant) -> Dictionary:
	var candidate := target
	if candidate is String:
		var text := str(candidate)
		# A bare class name is not a resource path; checking ClassDB first
		# avoids a spurious "resource not found" engine error.
		if ClassDB.class_exists(text):
			return {"class_name": text}
		var loaded: Variant = load(text)
		if loaded is PackedScene or loaded is Script:
			candidate = loaded
		else:
			return {}
	if candidate is PackedScene:
		var node := (candidate as PackedScene).instantiate()
		if node == null:
			return {}
		auto_free(node)
		var script := node.get_script() as Script
		if script == null:
			return {}
		return {"script": script}
	if candidate is Script:
		return {"script": candidate}
	return {}


func _gd_tools_compile_double(source: String, label: String) -> Script:
	var generated := GDScript.new()
	generated.source_code = source
	var reload_error := generated.reload()
	if reload_error != OK or not generated.can_instantiate():
		fail(
			(
				(
					"Unable to generate a double of '%s': the generated script"
					+ " did not load"
				)
				% label
			)
		)
		return null
	return generated


func _gd_tools_finish_double(instance: Object) -> Object:
	# Node-backed doubles are registered so the runner frees them at test end
	# even when the test itself does not hold a reference.
	if instance is Node:
		auto_free(instance)
	return instance


func _gd_tools_mock_methods_for(target_script: Script) -> Array:
	return _gd_tools_mock_methods_for_script(
		target_script, target_script.resource_path
	)


func _gd_tools_mock_methods_for_script(target_script: Script, path: String) -> Array:
	if not _gd_tools_mock_methods.has(path):
		_gd_tools_mock_methods[path] = (GdToolsMock.Doubler.collect_methods(target_script))
	return _gd_tools_mock_methods[path]


func _gd_tools_typed_array_zero(element_type: String) -> Variant:
	## Produce an empty `Array[<element_type>]` without hard-coding element
	## types. A tiny generated factory carries the compile-time type through
	## `coerce()`, so assigning the zero value to a typed variable never
	## raises a runtime type error. A fresh duplicate is returned each time so
	## tests cannot mutate a shared cached value.
	if not _gd_tools_typed_array_zeros.has(element_type):
		var script := GDScript.new()
		script.source_code = (
			"func make() -> Array[%s]:\n\treturn []\n" % element_type
		)
		var zero: Variant = []
		if script.reload() == OK and script.can_instantiate():
			var factory = script.new()
			zero = factory.call("make")
		_gd_tools_typed_array_zeros[element_type] = zero
	var cached: Array = _gd_tools_typed_array_zeros[element_type]
	return cached.duplicate()


func _gd_tools_typed_dictionary_zero(hint_string: String) -> Variant:
	## Produce an empty `Dictionary[key, value]` carrying Godot's compile-time
	## type. A cached generated factory returns a fresh value on every call so
	## assigning it to a typed variable never raises a runtime type error.
	# Godot reports typed-dictionary element types as "Key;Value"; GDScript
	# spells them "Dictionary[Key, Value]".
	var types := hint_string.replace(";", ", ")
	if not _gd_tools_typed_dictionary_factories.has(types):
		var script := GDScript.new()
		script.source_code = (
			"func make() -> Dictionary[%s]:\n\treturn {}\n" % types
		)
		var factory: Variant = null
		if script.reload() == OK and script.can_instantiate():
			factory = script.new()
		_gd_tools_typed_dictionary_factories[types] = factory
	var factory: Variant = _gd_tools_typed_dictionary_factories[types]
	if factory == null:
		return {}
	return factory.call("make")


func _gd_tools_mock_return_meta(script_path: String, method: String) -> Dictionary:
	var methods: Array = _gd_tools_mock_methods.get(script_path, [])
	for meta in methods:
		if str(meta.get("name", "")) == method:
			return meta.get("return", {})
	return {}


## Start a stub registration on a double.
##
## [param target] must be a double created by [method double] or
## [method partial_double]. The returned builder must be completed with
## [method GdToolsMock.StubBuilder.to_return] or
## [method GdToolsMock.StubBuilder.to_call_super]. When [param args] is
## given, only calls whose arguments match it element-wise are affected,
## with the string `"any"` acting as a wildcard per element; a stub
## registered without arguments is the default fallback for every other
## call. Exact-argument stubs take precedence over wildcard stubs, which
## take precedence over the default fallback; within one tier the most
## recently registered stub wins. Stubs are stored per double instance on
## the test instance, so they never leak into other tests or doubles.
func stub(target, method: String, args: Array = []) -> GdToolsMock.StubBuilder:
	## Create a stub builder for one method of a double.
	##
	## Fails the test immediately when the target is not a double or has no
	## such method, so a typo surfaces at setup time instead of silently
	## registering a stub that can never match.
	## An untyped target is required: a typed `Object` parameter rejects a
	## freed instance at the call boundary on Godot 4.7 before this guard runs.
	if (
		target == null
		or typeof(target) != TYPE_OBJECT
		or not is_instance_valid(target)
	):
		_gd_tools_record_type_failure(
			"stub", "a live instance", target, 1, "the target is null or freed"
		)
		return _gd_tools_disabled_stub_builder()
	var mock: Object = target.get("__gd_tools")
	if mock == null:
		fail(
			(
				"stub() requires a double created by double()"
				+ " or partial_double(); got: %s" % [target]
			)
		)
		return _gd_tools_disabled_stub_builder()
	var script_path := str(mock.get("_script_path"))
	var method_names := []
	# Proxy doubles carry a synthetic metadata path (they have no loadable
	# resource), so consult the suite's metadata cache first and fall back to
	# loading a real script by path.
	var methods: Array = _gd_tools_mock_methods.get(script_path, [])
	if methods.is_empty():
		var target_script := load(script_path) as Script
		if target_script != null:
			methods = _gd_tools_mock_methods_for(target_script)
	for meta in methods:
		method_names.append(str(meta.get("name", "")))
	if not method in method_names:
		fail('stub() cannot stub "%s": %s has no such method' % [method, script_path])
		return _gd_tools_disabled_stub_builder()
	return GdToolsMock.StubBuilder.new(self, target.get_instance_id(), method, args)


func _gd_tools_disabled_stub_builder() -> GdToolsMock.StubBuilder:
	## A no-op builder handed out after a fail-fast stub() error.
	return GdToolsMock.StubBuilder.new(self, 0, "", [], true)


func _gd_tools_stub_register(
	double_id: int, method: String, args: Array, action: String, value: Variant
) -> void:
	var per_double: Dictionary = _gd_tools_stub_registry.get(double_id, {})
	var entries: Array = per_double.get(method, [])
	(
		entries
		. append(
			{
				"args": args.duplicate(),
				"action": action,
				"value": value,
				# Sequence position for `return_seq` stubs; unused otherwise.
				"position": 0,
			}
		)
	)
	per_double[method] = entries
	_gd_tools_stub_registry[double_id] = per_double


static func _gd_tools_stub_specificity(pattern: Array, call_args: Array) -> int:
	## Rank how specifically a stub pattern matches a call.
	##
	## Returns 2 for an exact match, 1 for a match involving "any"
	## wildcards, 0 for the default (empty) pattern, and -1 for no match.
	if pattern.is_empty():
		return 0
	if pattern.size() != call_args.size():
		return -1
	var wildcard := false
	for index in range(pattern.size()):
		var element = pattern[index]
		if element is String and str(element) == "any":
			wildcard = true
			continue
		if element != call_args[index]:
			return -1
	return 1 if wildcard else 2


static func _gd_tools_args_match(pattern: Array, call_args: Array) -> bool:
	## Return whether an argument pattern matches a recorded call.
	##
	## Elements equal to the string "any" act as per-element wildcards,
	## matching any value; every other element must compare equal. The
	## pattern must have the same size as the recorded call. An empty
	## pattern matches only a zero-argument call: assertions ask for
	## arguments explicitly, so `[]` means "no arguments". Stub dispatch
	## does not use this helper; it ranks the empty pattern as the
	## tier-0 default fallback via `_gd_tools_stub_specificity()`.
	if pattern.is_empty():
		return call_args.is_empty()
	return _gd_tools_stub_specificity(pattern, call_args) >= 0


## Maximum number of recorded calls listed in spy assertion failure
## diagnostics. Beyond this, a summary line reports the omitted calls so
## failure output stays readable.
const _GD_TOOLS_CALL_LISTING_LIMIT := 8


func _gd_tools_calls_listing(method: String, calls: Array) -> String:
	## Render a bounded, indexed listing of recorded calls for diagnostics.
	var lines: Array[String] = ['Recorded calls for "%s":' % method]
	var shown := mini(calls.size(), _GD_TOOLS_CALL_LISTING_LIMIT)
	for index in range(shown):
		lines.append("  call %d: %s" % [index, calls[index]])
	if calls.size() > shown:
		lines.append("  ... and %d more call(s)" % (calls.size() - shown))
	return "\n".join(lines)


func _gd_tools_args_diff(expected_args: Array, actual_args: Array) -> String:
	## Render a per-argument expected-vs-actual diff for a failed match.
	##
	## Only concrete mismatched positions are listed; "any" wildcard
	## positions never mismatch and are skipped.
	var lines: Array[String] = []
	var shared := mini(expected_args.size(), actual_args.size())
	for index in range(shared):
		var expected = expected_args[index]
		if expected is String and str(expected) == "any":
			continue
		var actual = actual_args[index]
		if expected != actual:
			lines.append(
				"  argument %d: expected %s, but was %s" % [index, expected, actual]
			)
	return "\n".join(lines)


func _gd_tools_stub_find(double_id: int, method: String, call_args: Array) -> Dictionary:
	var per_double: Dictionary = _gd_tools_stub_registry.get(double_id, {})
	var entries: Array = per_double.get(method, [])
	var best: Dictionary = {}
	var best_tier := -1
	for entry in entries:
		var tier := _gd_tools_stub_specificity(entry["args"], call_args)
		if tier > best_tier:
			best_tier = tier
			best = entry
		elif tier == best_tier and tier >= 0:
			best = entry
	return best


func _gd_tools_mock_default(script_path: String, method: String, index: int) -> Variant:
	var methods: Array = _gd_tools_mock_methods.get(script_path, [])
	for meta in methods:
		if str(meta.get("name", "")) != method:
			continue
		var default_args: Array = meta.get("default_args", [])
		var argument_count: int = meta.get("args", []).size()
		var first_default := argument_count - default_args.size()
		if index >= first_default and index - first_default < default_args.size():
			return default_args[index - first_default]
		return null
	return null


func assert_called(
		target,
		method: String,
		expected_args_or_message: Variant = null,
		message: String = ""
) -> void:
	## Assert that a double recorded at least one call to `method`.
	##
	## Passing an Array as the third argument narrows the assertion to calls
	## whose arguments match it (with "any" as a per-element wildcard). A
	## String there keeps the original message overload, so existing callers
	## remain source-compatible.
	var expected: Array = []
	var detail_message := message
	# An explicit [] is a real argument pattern, not an omitted argument.
	var has_expected_args := false
	if expected_args_or_message is Array:
		expected = expected_args_or_message
		has_expected_args = true
	elif expected_args_or_message is String and detail_message.is_empty():
		detail_message = expected_args_or_message
	if _gd_tools_assert_target_is_double(target, "assert_called"):
		return
	var calls: Array = _gd_tools_double_calls(target, method)
	if not has_expected_args:
		if calls.is_empty():
			_gd_tools_record_failure(
				"assert_called",
				_gd_tools_detail(
					detail_message,
					'Expected "%s" to have been called at least once, but it was never called.'
							% method
				),
				0,
				"at least 1"
			)
		return
	var matches := 0
	for call in calls:
		if _gd_tools_args_match(expected, call):
			matches += 1
	if matches == 0:
		_gd_tools_record_failure(
			"assert_called",
			_gd_tools_detail(
				detail_message,
				(
					'Expected "%s" to have been called with arguments %s at least'
					+ " once, but no such call was recorded."
				)
						% [method, expected]
					+ "\n" + _gd_tools_calls_listing(method, calls)
					+ (
						"\n" + _gd_tools_args_diff(expected, calls.back())
						if not calls.is_empty() else ""
					)
			),
			0,
			1
		)


func assert_not_called(target, method: String, message: String = "") -> void:
	## Assert that a double recorded no calls to `method`.
	if _gd_tools_assert_target_is_double(target, "assert_not_called"):
		return
	var calls: Array = _gd_tools_double_calls(target, method)
	if not calls.is_empty():
		_gd_tools_record_failure(
			"assert_not_called",
			_gd_tools_detail(
				message,
				(
					'Expected "%s" to have never been called, but it was called %d time(s).'
					% [method, calls.size()]
				)
				+ "\n" + _gd_tools_calls_listing(method, calls)
			),
			calls.size(),
			0
		)


func assert_call_count(target, method: String, count: int, message: String = "") -> void:
	## Assert that a double recorded exactly `count` calls to `method`.
	if _gd_tools_assert_target_is_double(target, "assert_call_count"):
		return
	var calls: Array = _gd_tools_double_calls(target, method)
	var actual := calls.size()
	if actual != count:
		_gd_tools_record_failure(
			"assert_call_count",
			_gd_tools_detail(
				message,
				(
					'Expected "%s" to have been called %d time(s), but it was called %d time(s).'
					% [method, count, actual]
				)
				+ "\n" + _gd_tools_calls_listing(method, calls)
			),
			actual,
			count
		)


func assert_call_arguments(
	target, method: String, expected_args: Array, call_index: int = -1, message: String = ""
) -> void:
	## Assert the arguments of one recorded call on a double.
	##
	## `call_index` selects the recorded call (0 is the first); -1, the
	## default, selects the most recent call. Elements of `expected_args`
	## equal to the string "any" act as per-element wildcards, matching
	## any recorded value, mirroring `stub()` argument patterns.
	if _gd_tools_assert_target_is_double(target, "assert_call_arguments"):
		return
	var calls: Array = _gd_tools_double_calls(target, method)
	if call_index < 0:
		call_index = calls.size() + call_index
	if call_index < 0 or call_index >= calls.size():
		_gd_tools_record_failure(
			"assert_call_arguments",
			_gd_tools_detail(
				message,
				(
					'Expected "%s" call %d to exist, but only %d call(s) were recorded.'
					% [method, call_index, calls.size()]
				)
			),
			calls.size(),
			call_index + 1
		)
		return
	var actual_args: Array = calls[call_index]
	if not _gd_tools_args_match(expected_args, actual_args):
		_gd_tools_record_failure(
			"assert_call_arguments",
			_gd_tools_detail(
				message,
				(
					'Expected "%s" call %d arguments %s, but was %s.'
					% [method, call_index, expected_args, actual_args]
				)
				+ "\n" + _gd_tools_args_diff(expected_args, actual_args)
			),
			actual_args,
			expected_args
		)


func assert_property_is(
	target, property: String, expected: Variant, message: String = ""
) -> void:
	## Assert that `target` currently holds `expected` in `property`.
	##
	## Works on any Object, including doubles and real instances: the value
	## is read via `get()` after the code under test ran. There is no
	## property-access interception in GDScript (declared members bypass
	## `_get`/`_set`), so this asserts values rather than access events.
	if target == null or not is_instance_valid(target):
		_gd_tools_record_type_failure(
			"assert_property_is", "a live instance", target, 1,
			"a freed instance cannot be inspected"
		)
		return
	if not property in target:
		_gd_tools_record_failure(
			"assert_property_is",
			_gd_tools_detail(
				message,
				'Expected property "%s" to exist, but the object has no such property.'
				% property
			),
			null,
			expected
		)
		return
	var actual: Variant = target.get(property)
	if actual != expected:
		_gd_tools_record_failure(
			"assert_property_is",
			_gd_tools_detail(
				message,
				'Expected property "%s" to be %s, but was %s.'
				% [property, str(expected), str(actual)]
			),
			actual,
			expected
		)


func assert_call_order(target, methods: Array, message: String = "") -> void:
	## Assert that a double's calls happened in the expected relative order.
	##
	## The check is subsequence-based: every listed method must appear in the
	## recorder in the given order, while calls to methods that are not
	## listed are ignored. Repeated methods are consumed first-match. On
	## failure the message shows the actual recorded order (bounded).
	if _gd_tools_assert_target_is_double(target, "assert_call_order"):
		return
	var mock: Object = target.get("__gd_tools")
	var recorded: Array = []
	for call in mock.get("calls"):
		recorded.append(str(call.get("method", "")))
	var expected: Array = []
	for method in methods:
		expected.append(str(method))
	var cursor := 0
	for check in expected:
		var found := false
		while cursor < recorded.size():
			if recorded[cursor] == check:
				found = true
				cursor += 1
				break
			cursor += 1
		if not found:
			var detail: String
			if not recorded.has(check):
				detail = (
					'Expected calls in order %s, but "%s" was never called; the actual order was %s.'
					% [expected, check, _gd_tools_order_listing(recorded)]
				)
			else:
				detail = (
					"Expected calls in order %s, but the actual order was %s."
					% [expected, _gd_tools_order_listing(recorded)]
				)
			_gd_tools_record_failure(
				"assert_call_order", _gd_tools_detail(message, detail), expected, recorded
			)
			return


func _gd_tools_order_listing(recorded: Array) -> String:
	## Render the recorded method order for failure diagnostics, capped so
	## long streams stay readable.
	if recorded.size() <= _GD_TOOLS_CALL_LISTING_LIMIT:
		return str(recorded)
	var shown: Array = recorded.slice(0, _GD_TOOLS_CALL_LISTING_LIMIT)
	return "%s ... and %d more call(s)" % [
		str(shown), recorded.size() - _GD_TOOLS_CALL_LISTING_LIMIT
	]


func _gd_tools_assert_target_is_double(target, assertion: String) -> bool:
	## Record a failure and return true when `target` is not a double.
	## The parameter stays untyped so a freed instance reaches this guard.
	if (
		target == null
		or typeof(target) != TYPE_OBJECT
		or not is_instance_valid(target)
	):
		_gd_tools_record_type_failure(
			assertion, "a live instance", target, 1,
			"call double() first; a freed instance cannot be inspected"
		)
		return true
	if target.get("__gd_tools") != null:
		return false
	_gd_tools_record_failure(
		assertion,
		(
			"%s() requires a double created by double() or partial_double(); got: %s"
			% [assertion, target]
		)
	)
	return true


## Maximum number of signal arguments a watched emission can capture per
## signal. Signals declaring more arguments than this are not captured;
## assertions against them will report no emissions.
const _GD_TOOLS_SIGNAL_ARG_SLOTS := 10


func watch_signals(target) -> void:
	## Start recording every signal emission of `target` for this test.
	##
	## Recordings are scoped to the current test: watchers disconnect
	## automatically at test end and never leak into other tests. Any Object
	## can be watched, including doubles. Assertions on an unwatched object
	## fail with guidance instead of silently passing. Note that watching
	## keeps a reference to `target` until test end, extending the lifetime
	## of RefCounted objects.
	if (
		target == null
		or typeof(target) != TYPE_OBJECT
		or not is_instance_valid(target)
	):
		_gd_tools_record_type_failure(
			"watch_signals", "an Object to watch", target, 1,
			"the target is null or freed"
		)
		return
	var target_id: int = target.get_instance_id()
	if _gd_tools_signal_watchers.has(target_id):
		return
	var connections: Dictionary = {}
	for signal_info in target.get_signal_list():
		var signal_name := str(signal_info.get("name", ""))
		var arg_count: int = signal_info.get("args").size()
		if arg_count > _GD_TOOLS_SIGNAL_ARG_SLOTS:
			continue
		var callable := (
			Callable(self, "_gd_tools_on_watched_emission_%d" % arg_count)
			. bind(target_id, signal_name)
		)
		if target.connect(signal_name, callable) != OK:
			continue
		connections[signal_name] = callable
	_gd_tools_signal_watchers[target_id] = {
		"object": target,
		"connections": connections,
		"emissions": [],
	}


func assert_signal_emitted(target, signal_name: String, message: String = "") -> void:
	## Assert that a watched object emitted `signal_name` at least once.
	if _gd_tools_assert_target_is_watched(target, "assert_signal_emitted"):
		return
	if _gd_tools_signal_emissions(target, signal_name).is_empty():
		_gd_tools_record_failure(
			"assert_signal_emitted",
			_gd_tools_detail(
				message,
				(
					'Expected "%s" to have been emitted at least once, but no emission was captured.'
					% signal_name
				)
			),
			0,
			"at least 1"
		)


func assert_signal_not_emitted(target, signal_name: String, message: String = "") -> void:
	## Assert that a watched object emitted `signal_name` never.
	if _gd_tools_assert_target_is_watched(target, "assert_signal_not_emitted"):
		return
	var count := _gd_tools_signal_emissions(target, signal_name).size()
	if count > 0:
		_gd_tools_record_failure(
			"assert_signal_not_emitted",
			_gd_tools_detail(
				message,
				(
					'Expected "%s" to have never been emitted, but it was emitted %d time(s).'
					% [signal_name, count]
				)
			),
			count,
			0
		)


func assert_signal_emit_count(
	target, signal_name: String, count: int, message: String = ""
) -> void:
	## Assert that a watched object emitted `signal_name` exactly `count` times.
	if _gd_tools_assert_target_is_watched(target, "assert_signal_emit_count"):
		return
	var actual := _gd_tools_signal_emissions(target, signal_name).size()
	if actual != count:
		_gd_tools_record_failure(
			"assert_signal_emit_count",
			_gd_tools_detail(
				message,
				(
					'Expected "%s" to have been emitted %d time(s), but it was emitted %d time(s).'
					% [signal_name, count, actual]
				)
			),
			actual,
			count
		)


func assert_signal_emitted_with_args(
	target, signal_name: String, expected_args: Array, message: String = ""
) -> void:
	## Assert that a watched object emitted `signal_name` with matching args.
	##
	## Any-match semantics: passes when at least ONE captured emission
	## matches element-wise. The string `"any"` acts as a per-element
	## wildcard, mirroring the stub system's argument convention.
	if _gd_tools_assert_target_is_watched(
		target, "assert_signal_emitted_with_args"
	):
		return
	var emissions := _gd_tools_signal_emissions(target, signal_name)
	for emission in emissions:
		if _gd_tools_args_match(expected_args, emission["args"]):
			return
	if emissions.is_empty():
		_gd_tools_record_failure(
			"assert_signal_emitted_with_args",
			_gd_tools_detail(
				message,
				(
					'Expected "%s" to have been emitted with arguments %s, but no emission was captured.'
					% [signal_name, expected_args]
				)
			),
			_gd_tools_format_emissions(emissions),
			expected_args
		)
	else:
		_gd_tools_record_failure(
			"assert_signal_emitted_with_args",
			_gd_tools_detail(
				message,
				(
					'Expected "%s" to have been emitted with arguments %s, but none of the %d captured emission(s) matched: %s'
					% [
						signal_name,
						expected_args,
						emissions.size(),
						_gd_tools_format_emissions(emissions),
					]
				)
			),
			_gd_tools_format_emissions(emissions),
			expected_args
		)


func assert_signal_emitted_after(
	target_signal: Signal, timeout_seconds: float = 5.0, message: String = ""
) -> void:
	## Await one emission of `target_signal`, asserting it arrives in time.
	##
	## Unlike the watched-object assertions this takes the signal itself,
	## so no watch_signals() setup is required. `wait_for_signal`'s
	## `-> bool` contract is untouched.
	var fired: bool = await wait_for_signal(target_signal, timeout_seconds)
	if not fired:
		_gd_tools_record_failure(
			"assert_signal_emitted_after",
			_gd_tools_detail(
				message,
				(
					'Expected "%s" to be emitted within %s seconds, but the wait timed out.'
					% [target_signal.get_name(), timeout_seconds]
				)
			),
			"timed out",
			"emitted within %s seconds" % timeout_seconds
		)


func _gd_tools_assert_target_is_watched(target, assertion: String) -> bool:
	## Record a guidance failure and return true when `target` is unwatched.
	if (
		target != null
		and is_instance_valid(target)
		and _gd_tools_signal_watchers.has(target.get_instance_id())
	):
		return false
	_gd_tools_record_failure(
		assertion,
		(
			(
				"%s() requires an object registered with watch_signals();"
				+ " object not watched - call watch_signals(%s) first"
			)
			% [assertion, target]
		)
	)
	return true


func _gd_tools_signal_emissions(target: Object, signal_name: String) -> Array:
	## Return the emissions recorded for one signal on a watched object.
	var entry: Dictionary = _gd_tools_signal_watchers.get(
		target.get_instance_id(), {}
	)
	var matching: Array = []
	if entry.is_empty():
		return matching
	for emission in entry["emissions"]:
		if str(emission.get("signal", "")) == signal_name:
			matching.append(emission)
	return matching


func _gd_tools_format_emissions(emissions: Array) -> String:
	## Render captured emissions compactly for failure diagnostics.
	if emissions.is_empty():
		return "none"
	var parts: Array = []
	for emission in emissions:
		parts.append("%s(%s)" % [emission["signal"], str(emission["args"])])
	return ", ".join(parts)


func _gd_tools_reset_signal_watch() -> void:
	## Disconnect every watcher and drop recordings for a fresh test state.
	for watcher_id in _gd_tools_signal_watchers:
		var entry: Dictionary = _gd_tools_signal_watchers[watcher_id]
		var watched = entry.get("object")
		if not is_instance_valid(watched):
			continue
		var connections: Dictionary = entry.get("connections", {})
		for signal_name in connections:
			watched.disconnect(signal_name, connections[signal_name])
	_gd_tools_signal_watchers.clear()


func _gd_tools_on_watched_emission_0(instance_id, signal_name) -> void:
	_gd_tools_record_watched_emission(instance_id, signal_name, [])


func _gd_tools_on_watched_emission_1(p1, instance_id, signal_name) -> void:
	_gd_tools_record_watched_emission(instance_id, signal_name, [p1])


func _gd_tools_on_watched_emission_2(p1, p2, instance_id, signal_name) -> void:
	_gd_tools_record_watched_emission(instance_id, signal_name, [p1, p2])


func _gd_tools_on_watched_emission_3(
	p1, p2, p3, instance_id, signal_name
) -> void:
	_gd_tools_record_watched_emission(instance_id, signal_name, [p1, p2, p3])


func _gd_tools_on_watched_emission_4(
	p1, p2, p3, p4, instance_id, signal_name
) -> void:
	_gd_tools_record_watched_emission(
		instance_id, signal_name, [p1, p2, p3, p4]
	)


func _gd_tools_on_watched_emission_5(
	p1, p2, p3, p4, p5, instance_id, signal_name
) -> void:
	_gd_tools_record_watched_emission(
		instance_id, signal_name, [p1, p2, p3, p4, p5]
	)


func _gd_tools_on_watched_emission_6(
	p1, p2, p3, p4, p5, p6, instance_id, signal_name
) -> void:
	_gd_tools_record_watched_emission(
		instance_id, signal_name, [p1, p2, p3, p4, p5, p6]
	)


func _gd_tools_on_watched_emission_7(
	p1, p2, p3, p4, p5, p6, p7, instance_id, signal_name
) -> void:
	_gd_tools_record_watched_emission(
		instance_id, signal_name, [p1, p2, p3, p4, p5, p6, p7]
	)


func _gd_tools_on_watched_emission_8(
	p1, p2, p3, p4, p5, p6, p7, p8, instance_id, signal_name
) -> void:
	_gd_tools_record_watched_emission(
		instance_id, signal_name, [p1, p2, p3, p4, p5, p6, p7, p8]
	)


func _gd_tools_on_watched_emission_9(
	p1, p2, p3, p4, p5, p6, p7, p8, p9, instance_id, signal_name
) -> void:
	_gd_tools_record_watched_emission(
		instance_id, signal_name, [p1, p2, p3, p4, p5, p6, p7, p8, p9]
	)


func _gd_tools_on_watched_emission_10(
	p1, p2, p3, p4, p5, p6, p7, p8, p9, p10, instance_id, signal_name
) -> void:
	_gd_tools_record_watched_emission(
		instance_id, signal_name, [p1, p2, p3, p4, p5, p6, p7, p8, p9, p10]
	)


func _gd_tools_record_watched_emission(
	instance_id: int, signal_name: String, args: Array
) -> void:
	## Store one captured emission on the watcher entry for `instance_id`.
	var entry: Dictionary = _gd_tools_signal_watchers.get(instance_id, {})
	if entry.is_empty():
		return
	entry["emissions"].append({"signal": signal_name, "args": args})


func _gd_tools_double_calls(target: Object, method: String) -> Array:
	## Return the arguments of every recorded call to `method` on a double.
	var mock: Object = target.get("__gd_tools")
	var recorded: Array = []
	for call in mock.get("calls"):
		if str(call.get("method", "")) == method:
			recorded.append(call.get("args", []))
	return recorded


func fail(message: String = "Test failed") -> void:
	## Record an unconditional test failure.
	_gd_tools_record_failure("fail", message)


func skip_test(reason: String = "") -> void:
	## Skip the current test.
	##
	## The runner reports the test as `skipped` rather than `passed`. Any
	## assertion recorded after this call is discarded, so an early guard is
	## safe mid-test:
	##
	##     if not client.is_connected():
	##         skip_test("no socket in headless")
	##
	## A failure recorded *before* the skip still fails the test: a skip never
	## masks a real failure.
	_gd_tools_skipped = true
	_gd_tools_skip_reason = "Test skipped." if reason.is_empty() else reason


func pending_test(reason: String = "") -> void:
	## Skip the current test. Alias for `skip_test`, matching the GUT spelling.
	skip_test(reason)


func is_skipped() -> bool:
	## Return whether this test called `skip_test` or `pending_test`.
	return _gd_tools_skipped


func get_skip_reason() -> String:
	## Return the reason given to `skip_test`. Never empty.
	return _gd_tools_skip_reason


func parameterize(param_names, values) -> void:
	## Declare the parameter sets for the suite's parameterized tests.
	##
	## Called once from `before_all`. The preflight validates the declaration
	## statically and the runner expands each matching `test_*` method into
	## one case per value set. Runtime expansion is provided by the runner;
	## this method only records the declaration. The arguments stay untyped
	## so that malformed declarations are reported by the preflight instead
	## of refusing to compile the suite.
	_gd_tools_parameter_names = param_names.duplicate(true)
	_gd_tools_parameter_values = values.duplicate(true)


func use_parameters(params: Variant) -> Variant:
	## Return the current case's value from a ``use_parameters`` declaration.
	##
	## The preflight statically resolves the literal argument into per-case
	## metadata and the runner advances the case index before each case body
	## runs, so repeated calls observe one value per case (the GUT legacy
	## convention). Declare at most one ``use_parameters`` call per test
	## method; the preflight rejects additional calls. An index past the end
	## of ``params`` yields ``null`` instead of failing the run.
	if typeof(params) == TYPE_DICTIONARY:
		var values: Array = (params as Dictionary).values()
		if _gd_tools_case_index < values.size():
			return values[_gd_tools_case_index]
		return null
	if typeof(params) == TYPE_ARRAY:
		if _gd_tools_case_index < (params as Array).size():
			return (params as Array)[_gd_tools_case_index]
		return null
	return null


func wait_process_frame() -> void:
	## Wait for one process frame.
	await get_tree().process_frame


func wait_physics_frames(frame_count: int = 1) -> void:
	## Wait for one or more physics frames.
	for _frame in range(max(frame_count, 0)):
		await get_tree().physics_frame


func wait_seconds(seconds: float) -> void:
	## Wait for a scene-tree timer.
	await get_tree().create_timer(seconds).timeout


static func _gd_tools_signal_arg_count(target_signal: Signal) -> int:
	## Return the declared argument count of a signal, or 0 when unknown.
	##
	## Falls back to 0 (connect directly, without `.unbind()`) when the
	## signal's object is missing or freed, or when the signal is not listed
	## by `get_signal_list()`, so dynamic signals keep working instead of
	## crashing the wait. Built-in signals are listed with accurate arity.
	var target_object := target_signal.get_object()
	if target_object == null or not is_instance_valid(target_object):
		return 0
	for entry in target_object.get_signal_list():
		if str(entry.get("name", "")) == str(target_signal.get_name()):
			var args: Array = entry.get("args", [])
			return args.size()
	return 0


func wait_for_signal(target_signal: Signal, timeout_seconds: float = 5.0) -> bool:
	## Wait for a signal with a bounded timeout; return whether it was emitted.
	##
	##     if not wait_for_signal(door.door_opened, 1.0):
	##         fail("door never opened")
	##
	## Returns the moment the signal fires rather than when the budget runs
	## out, so a generous budget does not become a mandatory wait. The default
	## budget matches the runner's per-test default, so an unbounded wait that
	## would hang now surfaces as a `false` instead of a test timeout.
	##
	## Records no failure of its own: whether a missed signal is a defect is the
	## test's call to make. That is what distinguishes it from
	## `GdToolsTestContext.wait_for_signal`, which is scoped to an integration
	## context and records the miss for you.
	_gd_tools_wait_received = false
	_gd_tools_wait_signal = target_signal
	var wait_callable: Callable = _gd_tools_on_wait_signal
	var arg_count := _gd_tools_signal_arg_count(target_signal)
	if arg_count > 0:
		wait_callable = wait_callable.unbind(arg_count)
	_gd_tools_wait_callable = wait_callable
	_gd_tools_wait_signal.connect(_gd_tools_wait_callable, CONNECT_ONE_SHOT)
	_gd_tools_wait_timer = get_tree().create_timer(max(timeout_seconds, 0.001))
	_gd_tools_wait_timer.timeout.connect(_gd_tools_wait_resolved.emit, CONNECT_ONE_SHOT)
	await _gd_tools_wait_resolved
	var received := _gd_tools_wait_received
	_gd_tools_disconnect_wait()
	return received


func _gd_tools_on_wait_signal() -> void:
	_gd_tools_wait_received = true
	_gd_tools_wait_resolved.emit()


func _gd_tools_disconnect_wait() -> void:
	## Drop whichever side of the race did not win, so a later wait in the same
	## test is not resolved by this one's leftover timer.
	if (
		_gd_tools_wait_signal != null
		and _gd_tools_wait_callable != null
		and _gd_tools_wait_signal.is_connected(_gd_tools_wait_callable)
	):
		_gd_tools_wait_signal.disconnect(_gd_tools_wait_callable)
	if (
		_gd_tools_wait_timer != null
		and _gd_tools_wait_timer.timeout.is_connected(_gd_tools_wait_resolved.emit)
	):
		_gd_tools_wait_timer.timeout.disconnect(_gd_tools_wait_resolved.emit)
	_gd_tools_wait_signal = null
	_gd_tools_wait_timer = null
	_gd_tools_wait_callable = null


## Assert that a value matches its stored snapshot, writing it on first run.
##
## The first run for a given snapshot name stores the canonical rendering of
## [param value] and passes; later runs compare against the stored file and
## fail with a line diff when the rendering drifts. I/O problems and
## malformed snapshot files fail closed: they record a failure instead of
## silently passing. Automatic names follow the ``<test>_<call_index>``
## convention; pass [param name] to override it.
func assert_snapshot(value, name: String = "") -> void:
	var suite_name := _gd_tools_snapshot_suite_name
	var test_name := _gd_tools_snapshot_test_name
	if suite_name.is_empty() or test_name.is_empty():
		_gd_tools_record_failure(
			"assert_snapshot",
			"Expected a snapshot context, but assert_snapshot requires the native runner.",
			str(value),
			""
		)
		return
	var snapshot_name := name
	if snapshot_name.is_empty():
		_gd_tools_snapshot_call_count += 1
		snapshot_name = "%s_%d" % [test_name, _gd_tools_snapshot_call_count]
	if (
		"/" in snapshot_name
		or "\\" in snapshot_name
		or snapshot_name == "."
		or snapshot_name == ".."
	):
		_gd_tools_record_failure(
			"assert_snapshot",
			"Expected a snapshot name without path separators, but \"%s\" contains one." % snapshot_name,
			snapshot_name,
			""
		)
		return
	var rendered := _GD_TOOLS_SNAPSHOT_SERIALIZER.render(value)
	var existing := _GD_TOOLS_SNAPSHOT_STORE.read(
		_gd_tools_snapshot_base_dir(), suite_name, test_name, snapshot_name
	)
	if bool(existing.get("ok", false)):
		var stored := str(existing.get("value", ""))
		if stored == rendered:
			_gd_tools_snapshots_matched += 1
			return
		if _gd_tools_snapshot_update_mode():
			if _gd_tools_rewrite_snapshot(
				suite_name, test_name, snapshot_name, rendered
			):
				_gd_tools_snapshots_updated.append(
					"%s/%s/%s" % [suite_name, test_name, snapshot_name]
				)
			return
		_gd_tools_record_failure(
			"assert_snapshot",
			(
				"Expected snapshot %s to match the stored snapshot, but the rendered output differs.\n%s\n"
				+ "Run gd-tools test --snapshot-update to accept the new output."
			)
				% [snapshot_name, _gd_tools_snapshot_diff(stored, rendered)],
			rendered,
			stored,
		)
		return
	var read_error := str(existing.get("error", "io"))
	if read_error == "not_found":
		# CI check mode: a missing baseline is a failure, never an implicit
		# write. Update mode still wins so --snapshot-update can bootstrap.
		if _gd_tools_snapshot_check_mode() and not _gd_tools_snapshot_update_mode():
			_gd_tools_record_failure(
				"assert_snapshot",
				(
					"Expected snapshot %s to exist, but it is missing in check mode.\n"
					+ "Run gd-tools test to create it, or set "
					+ "GD_TOOLS_SNAPSHOT_UPDATE=1."
				) % snapshot_name,
				rendered,
				""
			)
			return
		pass
	elif _gd_tools_snapshot_update_mode() and read_error == "malformed":
		# A broken stored snapshot cannot be trusted as a baseline, so
		# update mode replaces it the same way as a mismatch.
		if _gd_tools_rewrite_snapshot(
			suite_name, test_name, snapshot_name, rendered
		):
			_gd_tools_snapshots_updated.append(
				"%s/%s/%s" % [suite_name, test_name, snapshot_name]
			)
		return
	else:
		_gd_tools_record_failure(
			"assert_snapshot",
			"Snapshot read failed: %s" % str(existing.get("message", "unknown error")),
			rendered,
			""
		)
		return
	var write_result := _GD_TOOLS_SNAPSHOT_STORE.write(
		_gd_tools_snapshot_base_dir(), suite_name, test_name, snapshot_name, rendered
	)
	if not bool(write_result.get("ok", false)):
		_gd_tools_record_failure(
			"assert_snapshot",
			"Snapshot write failed: %s" % str(write_result.get("message", "unknown error")),
			rendered,
			""
		)
		return
	_gd_tools_snapshots_written.append("%s/%s/%s" % [suite_name, test_name, snapshot_name])


## Snapshots updated (rewritten) by this test attempt, as ``suite/test/name``.
func get_snapshots_updated() -> Array[String]:
	return _gd_tools_snapshots_updated.duplicate()


func _gd_tools_snapshot_update_mode() -> bool:
	return OS.get_environment("GD_TOOLS_SNAPSHOT_UPDATE") == "1"


## When GD_TOOLS_SNAPSHOT_CHECK=1 a missing snapshot fails instead of being
## written on first use. This is the GDScript half of FR-5; the Python CLI/config
## propagation is handled separately.
func _gd_tools_snapshot_check_mode() -> bool:
	return OS.get_environment("GD_TOOLS_SNAPSHOT_CHECK") == "1"


func _gd_tools_rewrite_snapshot(
	suite_name: String, test_name: String, snapshot_name: String, rendered: String
) -> bool:
	var write_result := _GD_TOOLS_SNAPSHOT_STORE.write(
		_gd_tools_snapshot_base_dir(), suite_name, test_name, snapshot_name, rendered
	)
	if bool(write_result.get("ok", false)):
		return true
	_gd_tools_record_failure(
		"assert_snapshot",
		"Snapshot write failed: %s" % str(write_result.get("message", "unknown error")),
		rendered,
		""
	)
	return false


## Snapshots written by this test attempt, as ``suite/test/name`` paths.
func get_snapshots_written() -> Array[String]:
	return _gd_tools_snapshots_written.duplicate()


func _gd_tools_snapshot_base_dir() -> String:
	var base_dir := OS.get_environment("GD_TOOLS_SNAPSHOT_BASE")
	if base_dir.is_empty():
		return _GD_TOOLS_SNAPSHOT_DEFAULT_BASE
	return base_dir


## Render a unified-style line diff between stored and rendered snapshots.
func _gd_tools_snapshot_diff(stored: String, rendered: String) -> String:
	var old_lines := stored.split("\n")
	var new_lines := rendered.split("\n")
	var rows := old_lines.size()
	var cols := new_lines.size()
	var table: Array = []
	for _row in range(rows + 1):
		var line := []
		line.resize(cols + 1)
		line.fill(0)
		table.append(line)
	for i in range(rows - 1, -1, -1):
		for j in range(cols - 1, -1, -1):
			if old_lines[i] == new_lines[j]:
				table[i][j] = int(table[i + 1][j + 1]) + 1
			else:
				table[i][j] = max(int(table[i + 1][j]), int(table[i][j + 1]))
	var out: Array[String] = []
	var i := 0
	var j := 0
	while i < rows and j < cols:
		if old_lines[i] == new_lines[j]:
			out.append("  " + str(old_lines[i]))
			i += 1
			j += 1
		elif int(table[i + 1][j]) >= int(table[i][j + 1]):
			out.append("- " + str(old_lines[i]))
			i += 1
		else:
			out.append("+ " + str(new_lines[j]))
			j += 1
	while i < rows:
		out.append("- " + str(old_lines[i]))
		i += 1
	while j < cols:
		out.append("+ " + str(new_lines[j]))
		j += 1
	return "\n".join(PackedStringArray(out))
