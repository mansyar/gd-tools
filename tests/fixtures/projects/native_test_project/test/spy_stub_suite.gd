extends GdToolsTest
class_name NativeSpyStubSuite

## Phase 2 Spy/Stub coverage: a spy proxy forwards and records calls on an
## existing instance, callable and no-op stubs override doubles, and
## assert_called accepts optional expected arguments.

const SUBJECT := preload("res://scripts/mock_subject.gd")


func test_spy_forwards_calls_to_the_real_instance() -> void:
	var real = SUBJECT.new()
	var s = spy(real)
	assert_eq(s.add(2, 3), 5)
	assert_eq(real.events.size(), 1)
	assert_eq(real.events[0], "add")


func test_spy_records_forwarded_calls() -> void:
	var real = SUBJECT.new()
	var s = spy(real)
	assert_eq(s.greet("world"), "Hello, world!")
	assert_called(s, "greet", ["world"])


func test_to_call_invokes_the_callable_with_arguments() -> void:
	var d = double(SUBJECT)
	stub(d, "add").to_call(func(a, b): return a * b)
	assert_eq(d.add(3, 4), 12)
	assert_called(d, "add", [3, 4])


func test_to_do_nothing_prevents_partial_super() -> void:
	var p = partial_double(SUBJECT)
	stub(p, "add").to_do_nothing()
	assert_eq(p.add(2, 3), 0)
	assert_eq(p.events.size(), 0)


func test_assert_called_matches_expected_arguments() -> void:
	var d = double(SUBJECT)
	d.add(2, 3)
	d.add(4, 5)
	assert_called(d, "add", [4, 5])


func test_assert_called_expected_arguments_failure_is_clean() -> void:
	var d = double(SUBJECT)
	d.add(2, 3)
	assert_called(d, "add", [9, 9])
	var failures := get_failures()
	clear_failures()
	assert_eq(failures.size(), 1)
	assert_true("add" in str(failures[0]["message"]))


func test_assert_called_empty_args_rejects_calls_with_arguments() -> void:
	var d = double(SUBJECT)
	d.add(2, 3)
	assert_called(d, "add", [])
	var failures := get_failures()
	clear_failures()
	assert_eq(failures.size(), 1)
	assert_true("add" in str(failures[0]["message"]))


func test_assert_called_empty_args_matches_zero_argument_call() -> void:
	var d = double(SUBJECT)
	d.tick()
	assert_called(d, "tick", [])
