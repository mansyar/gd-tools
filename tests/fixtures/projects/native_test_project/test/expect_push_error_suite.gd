extends GdToolsTest

class_name NativeExpectPushErrorSuite

# Passing fixtures for expect_push_error() (FR-4). Every push_error() here
# is matched by a queued expectation, so a correct run exits 0 with no
# engine errors even though ERROR lines were written to the Godot log: the
# runner demotes matched errors count-aware. The E2E test runs this suite
# with log capture enabled and asserts engine_errors stayed empty, which
# is what makes the demotion non-vacuous. Unmatched/unmet counterparts
# live in expect_push_error_failures_suite.gd.

func test_expect_push_error_matches_substring() -> void:
	expect_push_error("bad")
	push_error("bad input")
	assert_eq(
		get_captured_push_errors(), ["bad input"], "matched error is captured"
	)

func test_expect_push_error_empty_pattern_matches_any() -> void:
	expect_push_error("")
	push_error("anything at all")
	assert_eq(
		get_captured_push_errors(),
		["anything at all"],
		"empty pattern matches any error"
	)

func test_expect_push_error_is_count_aware() -> void:
	expect_push_error("dup")
	expect_push_error("dup")
	push_error("dup")
	push_error("dup")
	assert_eq(
		get_captured_push_errors(),
		["dup", "dup"],
		"one emitted error satisfies exactly one expectation"
	)

func test_get_captured_push_errors_returns_every_error_in_order() -> void:
	expect_push_error("first")
	expect_push_error("second")
	push_error("first error")
	push_error("second error")
	assert_eq(
		get_captured_push_errors(),
		["first error", "second error"],
		"captured errors are returned in emission order"
	)

func test_expect_push_error_matches_earliest_matching_expectation() -> void:
	# The second queued expectation matches the first emitted error; the
	# first expectation must not block it (matching scans the queue in
	# registration order for the earliest pattern that matches).
	expect_push_error("alpha")
	expect_push_error("beta")
	push_error("beta emitted first")
	push_error("alpha emitted second")
	assert_eq(
		get_captured_push_errors(),
		["beta emitted first", "alpha emitted second"],
		"both expectations are eventually matched"
	)
