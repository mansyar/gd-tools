extends GdToolsTest

class_name NativeSnapshotCheckModeSuite

# FR-5 (GDScript side): with GD_TOOLS_SNAPSHOT_CHECK=1 a missing snapshot is a
# failure and must never be silently created. Update mode always wins so the
# CLI's snapshot-update flow keeps working.


const STORE := preload("res://addons/gd-tools-test/gd_tools_snapshot_store.gd")

const BASE_DIR := "res://.gd-tools/snapshots"
const SUITE := "NativeSnapshotCheckModeSuite"


func test_check_mode_fails_missing_snapshot() -> void:
	var path := STORE.snapshot_path(
		BASE_DIR,
		SUITE,
		"test_check_mode_fails_missing_snapshot",
		"missing"
	)
	assert_false(FileAccess.file_exists(path))
	assert_snapshot(123, "missing")
	assert_false(
		FileAccess.file_exists(path),
		"check mode must never create a missing snapshot file"
	)
	assert_eq(get_failures().size(), 1)
	var failure := get_failures()[0]
	assert_eq(str(failure.get("assertion", "")), "assert_snapshot")
	assert_true(
		str(failure.get("message", "")).contains("check mode"),
		str(failure.get("message", ""))
	)
	clear_failures()


func test_check_mode_accepts_existing_snapshot() -> void:
	STORE.write(
		BASE_DIR,
		SUITE,
		"test_check_mode_accepts_existing_snapshot",
		"stored",
		"\"ok\""
	)
	assert_snapshot("ok", "stored")
	assert_eq(get_failures().size(), 0)
	clear_failures()
