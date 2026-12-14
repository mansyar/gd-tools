extends GdToolsTest

class_name NativeOrphanLeakSuite

# Deliberately leaking fixtures (FR-2, FR-3). These methods are only ever
# selected by name from tests/e2e/test_native_runtime.py, never run as part
# of a passing suite: one fails its own assert_no_new_orphans() call, the
# other leaks without asserting anything so the runner-level per-test
# orphan delta (warning by default, failure under strict orphans) is what
# the E2E test observes.

func test_assert_no_new_orphans_fails_on_untracked_leak() -> void:
	var leaked := Node.new()
	assert_no_new_orphans("untracked leak must be reported")
	# Free after recording the failure so the leak does not poison the
	# runner-level delta for this (already failed) test.
	leaked.free()

func test_leaks_orphan_node() -> void:
	var leaked_node := Node.new()
	assert_true(leaked_node != null, "the leaked node exists")
