# Add orphan node/leak detection, autofree helpers, and expect_push_error — Specification

> Requirements are stable. Once an `FR`, `NFR`, or `AC` ID is approved, do not
> renumber it. If a requirement is removed, mark it `Withdrawn` instead of
> deleting it.

## Overview

Add Godot-native orphan-node leak detection (`assert_no_new_orphans()`, automatic per-test leak diagnostics/warnings, and opt-in `--strict-orphans` / `[test].strict_orphans`), fluent cleanup helpers (`auto_free()`, `autofree()`, `add_child_auto_free()`, `add_child_autofree()`), and `expect_push_error()` expectation + logger interception to `GdToolsTest` and `gd_tools_test_runner.gd` so Godot 4.5+ suites match GUT/GdUnit4 ergonomics without false-positive exit-2 engine crashes or undetected node leaks.

## Problem / Motivation

Teams migrating from GUT or GdUnit4 hit two major functional gaps in `GdToolsTest`:
1. Tests have no built-in `auto_free()` / `autofree()` lifecycle cleanup or orphan-node leak detection (`assert_no_new_orphans()`), making node/scene memory leaks silent until production.
2. Any call to `push_error()` during a test writes `ERROR:` to Godot's log file and causes `gd_tools_test_runner.gd` to abort the entire run with exit code `2` (`"Godot engine errors were reported"`), making it impossible to test defensive error-handling paths without failing CI.

## Goals & Success Metrics

- **Goal:** Give `GdToolsTest` users zero-boilerplate `auto_free` teardown, accurate orphan leak visibility/enforcement, and first-class `expect_push_error()` assertions.
- **Metric:** All unit and live Godot E2E tests for `auto_free`, `assert_no_new_orphans`, `--strict-orphans`, and `expect_push_error` pass with `NativeManifest` / `PROTOCOL_VERSION` unchanged at `4` and zero regressions in existing suites.

## Scope

### In Scope

- `auto_free(obj)`, `autofree(obj)`, `add_child_auto_free(node, legible_unique_name := false)`, and `add_child_autofree(...)` on `GdToolsTest` with safe LIFO cleanup during per-test teardown.
- `get_orphan_node_count()` and `assert_no_new_orphans(message := "")` on `GdToolsTest`, accurately accounting for pending unfreed out-of-tree `auto_free` node subtrees.
- Runner-level per-test orphan delta tracking in `gd_tools_test_runner.gd`, emitting `diagnostics["orphan_nodes_leaked"]` + warning by default and failing the test (`status = "failed"`) when `GD_TOOLS_STRICT_ORPHANS=1`.
- `expect_push_error(pattern := "")` and `get_captured_push_errors()` on `GdToolsTest`, extending the runner's `Logger` trap to intercept `Logger.ERROR_TYPE_ERROR`, match queued expectations FIFO by substring, fail on unmet expectations, and demote expected log errors count-aware so expected `push_error()` calls do not escalate to exit `2`.
- `TestConfig.strict_orphans: bool = False`, `--strict-orphans / --no-strict-orphans` on `gd-tools test`, and `GD_TOOLS_STRICT_ORPHANS=1` forwarding in `native_test/command.py` and `orchestrator.py`.
- Removing `"assert_no_new_orphans"` from `_UNSUPPORTED_NAMES` in `bridge_scan.py` and syncing docs (`USER_GUIDE.md`, `gut-migration.md`, `ARCHITECTURE.md`).

### Out of Scope

- Changing `NATIVE_PROTOCOL_VERSION` / `PROTOCOL_VERSION` (remains `4`).
- Failing existing suites on unmanaged `Node.new()` orphans when `--strict-orphans` is not enabled.
- Adding `expect_push_warning()` or GUT property assertions (`assert_setget`, `assert_exports`, `assert_freed`).

## Functional Requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-1 | Provide `auto_free(obj)`, `autofree(obj)`, `add_child_auto_free(node, legible_unique_name := false)`, and `add_child_autofree(...)` on `GdToolsTest`, returning the registered instance and freeing valid non-`RefCounted` entries in LIFO order during per-test teardown after `after_each`. | must |
| FR-2 | Provide `get_orphan_node_count()` and `assert_no_new_orphans(message := "")` on `GdToolsTest`, measuring orphan delta against per-test baseline minus pending unfreed out-of-tree `auto_free` node subtrees so `auto_free` objects do not cause false positives. | must |
| FR-3 | Track per-test orphan baseline (`Performance.OBJECT_ORPHAN_NODE_COUNT`) before `before_each` and re-measure after `after_each`, `auto_free` cleanup, integration teardown, and `test_context.queue_free()` + `process_frame`; when `delta > 0`, record `diagnostics["orphan_nodes_leaked"] = delta` and an engine warning by default, or fail the test (`status = "failed"`) when `GD_TOOLS_STRICT_ORPHANS=1`. | must |
| FR-4 | Provide `expect_push_error(pattern := "")` and `get_captured_push_errors()` on `GdToolsTest`; extend the runner's `Logger` trap to capture `Logger.ERROR_TYPE_ERROR` alongside `ERROR_TYPE_SCRIPT`, match queued expectations FIFO by substring (`""` matches any), fail tests (`status = "failed"`) when expectations go unmet, and demote matched log errors count-aware in `_finish_with_status()` so expected `push_error()` calls exit `0`. | must |
| FR-5 | Add `strict_orphans: bool = False` to `TestConfig`, add `--strict-orphans / --no-strict-orphans` to `gd-tools test`, and forward `GD_TOOLS_STRICT_ORPHANS=1` when effective strict orphan checking is enabled. | must |
| FR-6 | Remove `"assert_no_new_orphans"` from `_UNSUPPORTED_NAMES` in `bridge_scan.py` and document `auto_free`/`autofree`/`add_child_auto_free`, `assert_no_new_orphans`, `--strict-orphans`, and `expect_push_error` in `docs/USER_GUIDE.md`, `docs/gut-migration.md`, and `docs/ARCHITECTURE.md`. | must |

## Non-Functional Requirements

| ID | Requirement |
| --- | --- |
| NFR-1 | Backward compatibility: existing suites retain current passing behavior in default warning mode, and `NativeManifest` / `PROTOCOL_VERSION` remains `4`. |
| NFR-2 | Teardown safety: `auto_free` cleanup ignores already-freed instances (`not is_instance_valid`) and skips manual `free()` on `RefCounted` instances cleanly. |

## Acceptance Criteria

| ID | Criterion | Verifies |
| --- | --- | --- |
| AC-1 | `auto_free`, `autofree`, `add_child_auto_free`, and `add_child_autofree` return their registered target, free nodes/non-`RefCounted` objects in LIFO order on teardown, and ignore `RefCounted` or already-freed targets without errors. | FR-1, NFR-2 |
| AC-2 | `assert_no_new_orphans()` passes when nodes are registered via `auto_free()` and fails with leak count when an untracked `Node.new()` is left unfreed. | FR-2 |
| AC-3 | A test leaking orphan nodes emits a warning + `orphan_nodes_leaked` diagnostic by default and fails (`status = "failed"`, exit `1`) under `--strict-orphans` or `[test].strict_orphans = true`. | FR-3, NFR-1 |
| AC-4 | A test calling `expect_push_error("bad")` followed by `push_error("bad input")` passes with exit `0`; missing an expected `push_error` fails (`status = "failed"`, exit `1`); unexpected `push_error` or script errors still trigger exit `2`. | FR-4 |
| AC-5 | `--strict-orphans` / `--no-strict-orphans` cleanly overrides `TestConfig.strict_orphans` and passes `GD_TOOLS_STRICT_ORPHANS=1` only when active. | FR-5 |
| AC-6 | `find_unsupported_constructs()` no longer flags `assert_no_new_orphans()`, and docs describe the new helpers and options accurately. | FR-6 |

## Edge Cases

- An already-queued (`is_queued_for_deletion()`) or already-freed `auto_free` object does not double-free or emit engine errors during teardown.
- Nested out-of-tree subtrees (e.g., `var parent = auto_free(Node.new()); parent.add_child(Node.new())`) do not cause `assert_no_new_orphans()` false positives while still freeing the whole subtree on teardown.
- Multiple `expect_push_error("pat")` calls in one test match one occurrence per call (count-aware), so emitting 1 error when 2 were expected fails, and emitting 2 errors when 1 was expected leaves the second unexpected error to trigger `<engine>` exit `2`.
- Script errors (`Logger.ERROR_TYPE_SCRIPT`) continue to abort and mark the test `error` (exit `2`), never swallowed by `expect_push_error()`.

## Dependencies

- **Tracks:** `20261214-native-runtime-orchestrator-cache-bugs` (`RM-2`, merged on `main`)
- **External:** Godot 4.5+ binary for native runtime E2E verification.

## Open Questions & Assumptions

- **Decision (confirmed):** Default orphan detection emits `diagnostics["orphan_nodes_leaked"]` + engine warning and only fails tests on explicit `assert_no_new_orphans()` or `--strict-orphans` / `[test].strict_orphans = true`.
- **Decision (confirmed):** Full ergonomic API (`auto_free` / `autofree` / `add_child_auto_free` / `add_child_autofree`, `assert_no_new_orphans`, `expect_push_error`) and removal of `"assert_no_new_orphans"` from `bridge_scan.py`.
- **Assumption:** Using `GD_TOOLS_STRICT_ORPHANS=1` (matching `GD_TOOLS_SNAPSHOT_UPDATE=1`) avoids unnecessary `PROTOCOL_VERSION` churn across protocol unit tests.

## References

- Roadmap item `RM-8` in `conductor/roadmap.md`
- `src/gd_tools/addons/gd-tools-test/gd_tools_test.gd`
- `src/gd_tools/addons/gd-tools-test/gd_tools_test_runner.gd`
- `src/gd_tools/native_test/bridge_scan.py`
- `src/gd_tools/config.py`
- `src/gd_tools/commands/test.py`
- `src/gd_tools/native_test/command.py`
- `src/gd_tools/native_test/orchestrator.py`
