# Upgrade assertions, Doubler, and snapshot serializer for Godot types & CI check mode — Implementation Plan

> **Branch:** `feat/20261214-assertions-doubler-snapshots-godot-types`
> **Base:** `main` @ `a2e95349ca14aa3d83cbabe38771fb2893daf4e5`
>
> Phase states are `pending`, `in_progress`, `verified`, `failed`, or `blocked`.
> Only the primary agent writes this file. Phase subagents report results and the
> primary records them.

## Phase 1: Godot-Type Assertions, Formatting & Validity Guards

- **Goal:** Upgrade `gd_tools_test.gd` with type-aware failure diagnostics, Godot math/vector `assert_almost_eq`/`assert_almost_ne`, missing ergonomic assertions, `PackedVector4Array` support, and null/freed-instance safety guards.
- **Depends on:** none
- **Covers:** FR-1, NFR-1, NFR-2, AC-1
- **Touches:** `src/gd_tools/addons/gd-tools-test/gd_tools_test.gd`, `tests/fixtures/projects/native_test_project/test/**`, `tests/e2e/test_native_runtime.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_native_protocol.py tests/e2e/test_native_runtime.py`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** ab7e3b1
- **Evidence:** conductor/tracks/20261214-assertions-doubler-snapshots-godot-types/verification/phase-1.md
- **Note:** Task commits retained (no squash) per the no-reset constraint; fallback range `f0784d2..ab7e3b1`. The exact scoped command exits 1 only on the repo-wide coverage gate (42.32% < 80); all 123 tests pass with coverage disabled — see evidence.

- [x] **P1.T1: Add type-aware failure formatting and extend `assert_almost_eq` / add `assert_almost_ne` for Godot math types** — covers: FR-1
  - [x] **P1.T1.1: Enrich `_gd_tools_record_failure` and `assert_eq`/`assert_ne` diagnostics for strings, floats, nodes, and objects**
  - [x] **P1.T1.2: Support `Vector2/3/4`, `Color`, `Quaternion`, `Basis`, `Transform2D/3D`, `Rect2`, `AABB`, and `Plane` tolerances in `assert_almost_eq` & `assert_almost_ne`**
- [x] **P1.T2: Add `assert_is_instance_of`, `assert_typeof`, negative/membership/signal/string/freed assertions, `PackedVector4Array`, and `is_instance_valid` guards** — covers: FR-1
- [x] **P1.T3: Add E2E fixture suites and assertions verifying all new assertion behaviors and freed-object failure paths** — covers: AC-1

## Phase 2: Doubler Fixes, Constructor Args & Spy/Callable Stubs

- **Goal:** Fix Doubler inheritance/coroutine/collection edge cases, support inner scripts/`ClassDB`/`PackedScene`/`_init` args/`Node` auto-free, and add `spy()`, `to_call()`, `to_do_nothing()`, and `assert_called` arg matching.
- **Depends on:** Phase 1
- **Covers:** FR-2, FR-3, NFR-1, NFR-2, AC-2, AC-3
- **Touches:** `src/gd_tools/addons/gd-tools-test/gd_tools_mock.gd`, `src/gd_tools/addons/gd-tools-test/gd_tools_test.gd`, `tests/fixtures/projects/native_test_project/test/**`, `tests/e2e/test_native_runtime.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/e2e/test_native_runtime.py`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** df714d4
- **Evidence:** conductor/tracks/20261214-assertions-doubler-snapshots-godot-types/verification/phase-2.md
- **Note:** Task commits retained (no squash); fallback range `1b04bae..df714d4`. The exact scoped command exits 1 only on the repo-wide coverage gate (32.54% < 80); all 74 tests pass functionally. Accepted deviation: three small support fixtures under `scripts/` and `scenes/` of the same `native_test_project` are necessary for the AC-2 `PackedScene`/inner-script doubling tests, though outside the literal `test/**` glob.

- [x] **P2.T1: Fix `Doubler` method filtering, void `await super()`, `TYPE_SIGNAL`, typed collection coercion, and deep arg capture** — covers: FR-2
- [x] **P2.T2: Support inner/in-memory scripts, native `ClassDB` classes, `PackedScene`, constructor `init_args`, and `Node` `auto_free()` registration** — covers: FR-2
- [x] **P2.T3: Implement `spy(instance)` proxy recorder, `to_call(callable)` / `to_do_nothing()` stubs, and `assert_called` expected-args overload** — covers: FR-3
- [x] **P2.T4: Expand fixture mocking/stubbing/spy suites and E2E verification tests** — covers: AC-2, AC-3

## Phase 3: Godot-Type Snapshot Serializer & GDScript Check Mode

- **Goal:** Extend `gd_tools_snapshot_serializer.gd` to serialize all Godot built-in types and bounded `Resource`/`Node` properties deterministically, and add `GD_TOOLS_SNAPSHOT_CHECK` / `CI=true` handling to `assert_snapshot`.
- **Depends on:** Phase 1
- **Covers:** FR-4, FR-5, NFR-1, NFR-3, AC-4
- **Touches:** `src/gd_tools/addons/gd-tools-test/gd_tools_snapshot_serializer.gd`, `src/gd_tools/addons/gd-tools-test/gd_tools_test.gd`, `tests/fixtures/projects/native_test_project/test/**`, `tests/e2e/test_native_snapshot.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/e2e/test_native_snapshot.py`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** fdbdea4
- **Evidence:** conductor/tracks/20261214-assertions-doubler-snapshots-godot-types/verification/phase-3.md
- **Note:** Task commits retained (no squash); fallback range `f2ba6195..fdbdea4`. The exact scoped command exits 1 only on the repo-wide coverage gate (0% data collected) while all 11 tests pass.

- [x] **P3.T1: Serialize all Godot value, math, `Packed*Array`, `RID`/`Callable`/`Signal`, and bounded `Resource`/`Node` types deterministically** — covers: FR-4
- [x] **P3.T2: Update `assert_snapshot` in `gd_tools_test.gd` to fail missing snapshots when `GD_TOOLS_SNAPSHOT_CHECK=1` is set** — covers: FR-5
- [x] **P3.T3: Expand snapshot serializer and check-mode E2E tests** — covers: AC-4

## Phase 4: Python `--snapshot-check` / CI Mode, Obsolete-Filter Fix & Docs Sync

- **Goal:** Wire `--snapshot-check`, `[test].snapshot_check`, `CI=true` default check mode, and filtered-run obsolete snapshot suppression across the Python CLI, orchestrator, watch mode, schema, tests, and docs.
- **Depends on:** Phase 3
- **Covers:** FR-5, NFR-3, AC-5
- **Touches:** `src/gd_tools/commands/test.py`, `src/gd_tools/commands/test_validation.py`, `src/gd_tools/config.py`, `docs/gd-tools.schema.json`, `src/gd_tools/native_test/command.py`, `src/gd_tools/native_test/orchestrator.py`, `src/gd_tools/watch/session.py`, `src/gd_tools/test_results.py`, `tests/unit/**`, `tests/integration/**`, `docs/**`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** f6dd4ad9
- **Evidence:** conductor/tracks/20261214-assertions-doubler-snapshots-godot-types/verification/phase-4.md
- **Note:** All Phase 4 tests pass (2229 passed / 7 skipped, 96.19% coverage, static checks clean). The mandated full-suite command exits 1 solely from two pre-existing `tests/e2e/test_native_cli.py` failures, reproduced by the primary at track base `a2e95349` in a detached worktree — attributed pre-existing and captured as roadmap follow-up RM-25, not absorbed into this track. Task commits retained (no squash); fallback range `b7b2e959..f6dd4ad9`.

- [x] **P4.T1: Add `--snapshot-check`, `[test].snapshot_check`, validation rules, and regenerated `docs/gd-tools.schema.json`** — covers: FR-5
- [x] **P4.T2: Propagate `GD_TOOLS_SNAPSHOT_CHECK` / `CI=true` resolution and env hygiene across `command.py`, `orchestrator.py`, and `watch/session.py`** — covers: FR-5
- [x] **P4.T3: Suppress false-positive obsolete snapshot warnings on filtered `--test`/`--tag`/`--changed` runs in `test_results.py`** — covers: FR-5
- [x] **P4.T4: Add unit/integration tests and synchronize assertion, Doubler, and snapshot documentation** — covers: AC-5

## Phase R1: Review Fixes

- **Goal:** Resolve review findings F1, F2, F3, F4, F5, F6, F7, F8, F9.
- **Depends on:** Phase 4
- **Covers:** F1, F2, F3, F4, F5, F6, F7, F8, F9
- **Touches:** `src/gd_tools/addons/gd-tools-test/gd_tools_test.gd`, `src/gd_tools/addons/gd-tools-test/gd_tools_mock.gd`, `tests/fixtures/projects/native_test_project/test/**`, `tests/e2e/test_native_runtime.py`, `docs/USER_GUIDE.md`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest --deselect tests/e2e/test_native_cli.py::test_native_cli_selects_use_parameters_case_by_original_index --deselect tests/e2e/test_native_cli.py::test_native_cli_error_status_dominates_failed_in_both_orders`
- **Status:** verified
**Result:** verified
**Checkpoint:** 86eef6ca
**Evidence:** conductor/tracks/20261214-assertions-doubler-snapshots-godot-types/verification/phase-R1.md
**Note:** All nine review findings F1-F9 fixed with named regressions. Accepted deviation: support fixtures scripts/doubler_edge_subject.gd and scripts/mock_subject.gd (outside the test/** glob) provide the types exercised by the typed-Dictionary and freed-guard regressions. RM-25's two pre-existing E2E tests remain deselected and out of scope.

- [x] **R1.T1: Resolve F1 (freed instance through typed `target: Object` doubles API)** — covers: F1
- [x] **R1.T2: Resolve F2 (unguarded `is` checks on freed instances in helper predicates)** — covers: F2
- [x] **R1.T3: Resolve F3 (typed `Dictionary[K, V]` return defaults)** — covers: F3
- [x] **R1.T4: Resolve F4 (`assert_called(..., [])` zero-argument matching)** — covers: F4
- [x] **R1.T5: Resolve F5 (mixed `int`/`float` in `assert_almost_eq`/`assert_almost_ne`)** — covers: F5
- [x] **R1.T6: Resolve F6 (`partial_double` proxy leaks wrapped real `Node`)** — covers: F6
- [x] **R1.T7: Resolve F7 (`assert_is_instance_of` GDScript base-script inheritance)** — covers: F7
- [x] **R1.T8: Resolve F8 and F9 (`USER_GUIDE` auto-free text; freed-instance failure rendering)** — covers: F8, F9
