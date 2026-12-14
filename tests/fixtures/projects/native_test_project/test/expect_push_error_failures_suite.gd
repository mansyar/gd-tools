extends GdToolsTest

class_name NativeExpectPushErrorFailuresSuite

# Failing/escalating fixtures for expect_push_error() (FR-4), selected by
# name from tests/e2e/test_native_runtime.py in isolated manifest runs:
# unmet expectations fail their test (exit 1), while errors beyond the
# matched expectations and script errors escalate the whole run (exit 2).
# Never run this suite wholesale.

func test_unmet_expectation_fails() -> void:
	expect_push_error("never emitted")
	assert_true(true, "the body passes; the unmet expectation must fail it")

func test_partially_met_expectations_fail() -> void:
	expect_push_error("dup")
	expect_push_error("dup")
	push_error("dup")

func test_unexpected_push_error_escalates_run() -> void:
	push_error("unexpected boom")

func test_extra_error_beyond_expectation_escalates_run() -> void:
	expect_push_error("dup")
	push_error("dup")
	push_error("dup")

func test_script_error_is_not_swallowed_by_expectation() -> void:
	# The variable is deliberately UNTYPED (see engine_error_suite.gd): a
	# typed var would resolve the bad call at parse time and the suite
	# would fail to load instead of aborting at runtime.
	expect_push_error("anything")
	var target = get_tree()
	target.no_such_method_exists()
