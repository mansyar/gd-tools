# Add orphan node/leak detection, autofree helpers, and expect_push_error — Implementation Plan

> **Branch:** `feat/20261214-orphan-leak-detection-expect-push-error`
> **Base:** `main` @ `9d1a6ee9bd4c9c66ce583ac408897919c63f0e6a`
>
> Phase states are `pending`, `in_progress`, `verified`, `failed`, or `blocked`.
> Only the primary agent writes this file. Phase subagents report results and the
> primary records them.

## Phase 1: GDScript Runtime — auto_free Helpers, Orphan Tracking & expect_push_error Trap

- **Goal:** Implement `auto_free`/`autofree`/`add_child_auto_free` cleanup helpers, `assert_no_new_orphans()`, per-test orphan leak detection (`GD_TOOLS_STRICT_ORPHANS`), and `expect_push_error()` + `ERROR_TYPE_ERROR` interception & count-aware demotion in the native GDScript runtime.
- **Depends on:** none
- **Covers:** FR-1, FR-2, FR-3, FR-4, NFR-1, NFR-2, AC-1, AC-2, AC-3, AC-4
- **Touches:** `src/gd_tools/addons/gd-tools-test/gd_tools_test.gd`, `src/gd_tools/addons/gd-tools-test/gd_tools_test_runner.gd`
- **Verification:** `pwsh -c "ruff check src/ tests/ && black --check src/ tests/ && $env:CI='true'; pytest tests/unit -q"`
- **Status:** verified

- [x] **P1.T1: Add auto_free, autofree, add_child_auto_free, and add_child_autofree helpers with safe LIFO teardown in gd_tools_test.gd** — covers: FR-1
- [x] **P1.T2: Implement get_orphan_node_count() and assert_no_new_orphans() accounting for pending out-of-tree auto_free node subtrees** — covers: FR-2
- [x] **P1.T3: Track per-test orphan baseline/end delta in gd_tools_test_runner.gd, record diagnostics/warnings, and enforce GD_TOOLS_STRICT_ORPHANS** — covers: FR-3
- [x] **P1.T4: Implement expect_push_error() / get_captured_push_errors() and expand logger trap to match and count-aware demote expected ERROR_TYPE_ERROR hits** — covers: FR-4

**Result:** verified
**Checkpoint:** 726264de
**Evidence:** conductor/tracks/20261214-orphan-leak-detection-expect-push-error/verification/phase-1.md

## Phase 2: Python CLI, Config, Orchestrator & Migration Scanner

- **Goal:** Wire `TestConfig.strict_orphans`, `--strict-orphans / --no-strict-orphans` CLI flag, `GD_TOOLS_STRICT_ORPHANS=1` forwarding, `bridge_scan.py` unsupported-list update, and unit tests.
- **Depends on:** Phase 1
- **Covers:** FR-5, FR-6, AC-5, AC-6
- **Touches:** `src/gd_tools/config.py`, `src/gd_tools/commands/test.py`, `src/gd_tools/native_test/command.py`, `src/gd_tools/native_test/orchestrator.py`, `src/gd_tools/native_test/bridge_scan.py`, `tests/unit/test_config.py`, `tests/unit/test_native_command.py`, `tests/unit/test_native_orchestrator.py`, `tests/unit/test_migration_scan.py`
- **Verification:** `pwsh -c "ruff check src/ tests/ && black --check src/ tests/ && $env:CI='true'; pytest tests/unit -q"`
- **Status:** verified

- [x] **P2.T1: Add strict_orphans: bool = False to TestConfig in config.py** — covers: FR-5
- [x] **P2.T2: Add --strict-orphans / --no-strict-orphans CLI flag and forward GD_TOOLS_STRICT_ORPHANS=1 through command.py and orchestrator.py** — covers: FR-5
- [x] **P2.T3: Remove assert_no_new_orphans from _UNSUPPORTED_NAMES in bridge_scan.py** — covers: FR-6
- [x] **P2.T4: Add unit tests for TestConfig.strict_orphans, CLI flag, env forwarding, and migration scanner parity** — covers: FR-5, FR-6

**Result:** verified
**Checkpoint:** 77b46a42
**Evidence:** conductor/tracks/20261214-orphan-leak-detection-expect-push-error/verification/phase-2.md

## Phase 3: End-to-End Runtime Tests & Documentation Sync

- **Goal:** Verify `auto_free`, orphan leak warnings/strict failures, `assert_no_new_orphans()`, and `expect_push_error()` end-to-end against Godot and update user/migration/architecture docs.
- **Depends on:** Phase 2
- **Covers:** FR-1, FR-2, FR-3, FR-4, FR-5, FR-6, NFR-1, NFR-2, AC-1, AC-2, AC-3, AC-4, AC-5, AC-6
- **Touches:** `tests/fixtures/projects/native_test_project/test/`, `tests/e2e/test_native_runtime.py`, `docs/USER_GUIDE.md`, `docs/gut-migration.md`, `docs/ARCHITECTURE.md`
- **Verification:** `pwsh -c "ruff check src/ tests/ && black --check src/ tests/ && $env:CI='true'; pytest tests/unit -q && pytest tests/integration -q && pytest -m e2e_smoke -q"`
- **Status:** verified

- [x] **P3.T1: Add native GDScript fixture suite testing auto_free/autofree, add_child_auto_free, assert_no_new_orphans, orphan leak warning vs strict failure, and expect_push_error cases** — covers: FR-1, FR-2, FR-3, FR-4
- [x] **P3.T2: Add E2E tests in tests/e2e/test_native_runtime.py verifying all orphan, autofree, strict-orphans, and expect_push_error behaviors** — covers: FR-1, FR-2, FR-3, FR-4, FR-5
- [x] **P3.T3: Sync docs/USER_GUIDE.md, docs/gut-migration.md, and docs/ARCHITECTURE.md for the new runtime helpers and flags** — covers: FR-6

**Result:** verified
**Checkpoint:** 655dd163
**Evidence:** conductor/tracks/20261214-orphan-leak-detection-expect-push-error/verification/phase-3.md
