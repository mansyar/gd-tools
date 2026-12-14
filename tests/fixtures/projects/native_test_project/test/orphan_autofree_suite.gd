extends GdToolsTest

class_name NativeOrphanAutofreeSuite

# Passing fixtures for the auto_free helpers (FR-1) and orphan accounting
# (FR-2). Every method here must PASS: the interesting evidence (teardown
# actually freed the registered objects, in LIFO order) is asserted by the
# Python E2E tests from the runner payload, because teardown runs after the
# test body and cannot be observed from inside the test that registered the
# objects. Leaking/failing counterparts live in orphan_leak_suite.gd.

const ORDER_LOG := "res://autofree_lifo_order.log"

func _record_free(label: String) -> void:
	var log_file = FileAccess.open(ORDER_LOG, FileAccess.READ_WRITE)
	if log_file == null:
		log_file = FileAccess.open(ORDER_LOG, FileAccess.WRITE)
	log_file.seek_end()
	log_file.store_line(label)
	log_file.close()

func test_auto_free_returns_target_and_defers_free() -> void:
	var node := Node.new()
	var returned = auto_free(node)
	assert_true(returned == node, "auto_free returns the registered instance")
	assert_true(is_instance_valid(node), "auto_free defers freeing to teardown")

func test_autofree_alias_returns_target() -> void:
	var node := Node.new()
	var returned = autofree(node)
	assert_true(returned == node, "autofree is an alias returning its target")
	assert_true(is_instance_valid(node), "autofree defers freeing to teardown")

func test_auto_free_out_of_tree_subtree_passes_orphan_assertion() -> void:
	# A whole pending out-of-tree subtree is owned by teardown, so it must
	# not count as a leak even though every node in it is an orphan right now.
	var baseline := get_orphan_node_count()
	var parent: Node = auto_free(Node.new())
	var child := Node.new()
	parent.add_child(child)
	child.add_child(Node.new())
	assert_eq(get_orphan_node_count(), baseline + 3, "subtree is pending")
	assert_no_new_orphans("pending auto_free subtree is not a leak")

func test_add_child_auto_free_adds_child_and_returns_it() -> void:
	var node := Node.new()
	node.name = "TrackedChild"
	var returned := add_child_auto_free(node)
	assert_true(returned == node, "add_child_auto_free returns the node")
	assert_true(node.get_parent() == self, "node was added as a child")
	assert_true(node in get_children(), "node is among the test children")
	assert_no_new_orphans("in-tree auto_free child is not an orphan")

func test_add_child_autofree_alias() -> void:
	var node := Node.new()
	node.name = "TrackedAliasChild"
	var returned := add_child_autofree(node)
	assert_true(returned == node, "add_child_autofree returns the node")
	assert_true(node.get_parent() == self, "alias also adds the child")

func test_add_child_auto_free_with_legible_unique_name() -> void:
	var node := Node.new()
	node.name = "LegibleChild"
	var returned = add_child_auto_free(node, true)
	assert_true(returned == node, "returns the node")
	assert_eq(node.name, "LegibleChild", "readable name is kept")

func test_auto_free_cleanup_is_lifo() -> void:
	# Registration order is first, second; LIFO teardown must free second
	# first. tree_exiting fires for these in-tree nodes during teardown and
	# records the order to a file the next test reads back, because the
	# teardown itself happens after this test body has finished.
	var first := add_child_auto_free(Node.new())
	first.name = "first"
	first.tree_exiting.connect(_record_free.bind("first"))
	var second := add_child_auto_free(Node.new())
	second.name = "second"
	second.tree_exiting.connect(_record_free.bind("second"))
	assert_true(is_instance_valid(first) and is_instance_valid(second))

func test_auto_free_cleanup_lifo_order_is_reverse_registration() -> void:
	var lines: Array = []
	var log_file = FileAccess.open(ORDER_LOG, FileAccess.READ)
	assert_true(log_file != null, "teardown recorded the free order")
	if log_file != null:
		while not log_file.eof_reached():
			var line := log_file.get_line()
			if line != "":
				lines.append(line)
		log_file.close()
	DirAccess.remove_absolute(ORDER_LOG)
	assert_eq(lines, ["second", "first"], "teardown frees in LIFO order")

func test_auto_free_refcounted_target_is_returned_and_skipped() -> void:
	# RefCounted instances release themselves; teardown must skip them
	# instead of calling free(). If it did call free(), the run would
	# surface a script/engine error and the E2E payload would not be clean.
	var resource := RefCounted.new()
	var returned = auto_free(resource)
	assert_true(returned == resource, "auto_free returns the RefCounted target")
	assert_true(is_instance_valid(resource), "RefCounted target stays valid")

func test_auto_free_non_node_object_is_returned() -> void:
	var undo_redo := UndoRedo.new()
	var returned = auto_free(undo_redo)
	assert_true(returned == undo_redo, "non-Node Objects can be registered")

func test_auto_free_already_freed_target_is_ignored() -> void:
	var node := Node.new()
	auto_free(node)
	node.free()
	assert_false(is_instance_valid(node), "target was freed manually")

func test_auto_free_passed_already_freed_target_is_ignored() -> void:
	var node := Node.new()
	node.free()
	var returned = auto_free(node)
	assert_false(is_instance_valid(returned), "passing freed object does not error")

func test_auto_free_queued_target_is_ignored() -> void:
	var node := add_child_auto_free(Node.new())
	node.queue_free()
	assert_true(
		node.is_queued_for_deletion(), "target is already queued for deletion"
	)

func test_auto_free_null_is_ignored() -> void:
	assert_true(auto_free(null) == null, "null registers nothing, errors never")

func test_get_orphan_node_count_tracks_untracked_nodes() -> void:
	var baseline := get_orphan_node_count()
	var node := Node.new()
	assert_eq(
		get_orphan_node_count(), baseline + 1, "untracked node raises the count"
	)
	node.free()
	assert_eq(
		get_orphan_node_count(), baseline, "freeing it lowers the count back"
	)
