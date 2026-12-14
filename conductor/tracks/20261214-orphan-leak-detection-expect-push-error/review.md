# Review: Add orphan node/leak detection, autofree helpers, and expect_push_error

- **Track:** `20261214-orphan-leak-detection-expect-push-error`
- **Type:** `feature`
- **Branch:** `feat/20261214-orphan-leak-detection-expect-push-error`
- **Range:** `9d1a6ee9bd4c9c66ce583ac408897919c63f0e6a..7975d6c9`
- **Date:** `2026-12-14T12:20:00+11:00`
- **Verdict:** `PASS`

## Summary

The implementation delivers `GdToolsTest` cleanup helpers (`auto_free`, `autofree`, `add_child_auto_free`, `add_child_autofree`), `get_orphan_node_count()` and `assert_no_new_orphans()`, per-test runner orphan delta tracking with opt-in `GD_TOOLS_STRICT_ORPHANS=1` enforcement, `expect_push_error()` / `get_captured_push_errors()` logger trapping and count-aware demotion, `TestConfig.strict_orphans` and `--strict-orphans/--no-strict-orphans` CLI/watch/orchestrator wiring, `bridge_scan.py` parity, and updated documentation while preserving `PROTOCOL_VERSION` / `NATIVE_PROTOCOL_VERSION` at `4`. Large-volume strategy was used across phase checkpoints (`726264de`, `77b46a42`, `655dd163`) and the combined diff (`23 files changed, 1431 insertions(+), 24 deletions(-)`). No Critical or High findings were found; one Medium finding (`M-1`) and two Low findings (`L-1`, `L-2`) are queued for fix.

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| test (unit) | `$env:CI='true'; pytest tests/unit -q` | pass | [integrated.md](./verification/integrated.md) (1874 passed, 3 skipped) |
| coverage | `$env:CI='true'; pytest tests/unit -q` (gate 80%) | pass | [integrated.md](./verification/integrated.md) (94.99%) |
| lint | `ruff check src/ tests/` | pass | [integrated.md](./verification/integrated.md) |
| format | `black --check src/ tests/` | pass | [integrated.md](./verification/integrated.md) (202 files unchanged) |
| typecheck | `echo 'no typecheck configured'` | n/a | [workflow.md](../../workflow.md) |
| build | `python -m build --outdir .conductor/evidence/dist` | pass | `gd_tools_cli-0.10.0` sdist + wheel built |
| integration | `$env:CI='true'; pytest tests/integration --no-cov -q` | pass (104/104 in Phase 3; 103/104 in 80-col Win32 PTY) | [integrated.md](./verification/integrated.md) |
| e2e (feature) | `pytest tests/e2e/test_native_runtime.py -k 'orphan or push_error or auto_free' --no-cov -q` | pass | [integrated.md](./verification/integrated.md) (8 passed) |
| e2e (smoke) | `pytest -m e2e_smoke --no-cov -q` | pass | [integrated.md](./verification/integrated.md) (5 passed) |
| e2e (CLI/shard) | `PYTHONPATH=src pytest tests/e2e/test_native_cli.py tests/e2e/test_native_shard_e2e.py --no-cov -q` | pass | [integrated.md](./verification/integrated.md) (13 passed) |

## Requirements

| ID | Implemented by | Verified by | Status |
| --- | --- | --- | --- |
| FR-1 | P1.T1 | `orphan_autofree_suite.gd`, `test_native_auto_free_helpers_pass_and_teardown_releases_orphans` | covered |
| FR-2 | P1.T2 | `orphan_autofree_suite.gd`, `orphan_leak_suite.gd`, `test_native_assert_no_new_orphans_fails_on_untracked_leak` | covered |
| FR-3 | P1.T3 | `orphan_leak_suite.gd`, `test_native_orphan_leak_warns_by_default_and_fails_when_strict`, `test_native_strict_orphans_command_fails_leaking_suite` | covered |
| FR-4 | P1.T4 | `expect_push_error_suite.gd`, `expect_push_error_failures_suite.gd`, `test_native_runtime.py` (`expect_push_error` tests) | covered |
| FR-5 | P2.T1, P2.T2, P2.T4 | `test_config.py`, `test_cli_strict_orphans.py`, `test_native_command.py`, `test_native_orchestrator.py`, `test_watch_session.py` | covered |
| FR-6 | P2.T3, P3.T3 | `test_migration_scan.py`, `docs/USER_GUIDE.md`, `docs/gut-migration.md`, `docs/ARCHITECTURE.md` | covered |
| NFR-1 | P1.T3, P2.T2 | `test_native_orphan_leak_warns_by_default_and_fails_when_strict`, `protocol.py` (`PROTOCOL_VERSION == 4`) | covered |
| NFR-2 | P1.T1 | `orphan_autofree_suite.gd` (`RefCounted`, freed, queued, `null`) | covered |
| AC-1 | P1.T1, P3.T1, P3.T2 | `orphan_autofree_suite.gd`, `test_native_auto_free_helpers_pass_and_teardown_releases_orphans` | covered |
| AC-2 | P1.T2, P3.T1, P3.T2 | `orphan_autofree_suite.gd`, `orphan_leak_suite.gd`, `test_native_assert_no_new_orphans_fails_on_untracked_leak` | covered |
| AC-3 | P1.T3, P3.T1, P3.T2 | `test_native_orphan_leak_warns_by_default_and_fails_when_strict`, `test_native_strict_orphans_command_fails_leaking_suite` | covered |
| AC-4 | P1.T4, P3.T1, P3.T2 | `expect_push_error_suite.gd`, `expect_push_error_failures_suite.gd`, `test_native_runtime.py` | covered |
| AC-5 | P2.T1, P2.T2, P2.T4 | `test_config.py`, `test_cli_strict_orphans.py`, `test_native_command.py`, `test_native_orchestrator.py` | covered |
| AC-6 | P2.T3, P2.T4, P3.T3 | `test_migration_scan.py`, `docs/USER_GUIDE.md`, `docs/gut-migration.md`, `docs/ARCHITECTURE.md` | covered |

## Findings

### Critical

- none

### High

- none

### Medium

- **M-1 — Parent-environment `GD_TOOLS_STRICT_ORPHANS` leaks when `strict_orphans=False` (Resolved in Round 1)**
  - **File:** `src/gd_tools/native_test/orchestrator.py:678-683`
  - **What:** `_execute_suite()` copies `os.environ` and sets `env["GD_TOOLS_STRICT_ORPHANS"] = "1"` only when `context.strict_orphans` is `True`, without clearing any inherited `GD_TOOLS_STRICT_ORPHANS` when `context.strict_orphans` is `False`.
  - **Why:** Violates the invariant documented in `docs/ARCHITECTURE.md:1175-1179` (*"when disabled the variable is left unset, so the runner's default (warn-only) applies and no stale value can leak in from the parent environment"*); a parent shell variable would silently override `--no-strict-orphans` or `[test].strict_orphans = false`.
  - **Fix:** Added `else: env.pop("GD_TOOLS_STRICT_ORPHANS", None)` in `_execute_suite()` and regression test `test_suite_env_clears_inherited_strict_orphans_when_disabled` in `tests/unit/test_native_orchestrator.py`.
  - **Requirement:** `FR-5`, `AC-5`
  - **Test gap:** Resolved.

### Low

- **L-1 — `auto_free(obj)` checks `obj is Object` before `is_instance_valid(obj)` (Resolved in Round 1)**
  - **File:** `src/gd_tools/addons/gd-tools-test/gd_tools_test.gd:148`
  - **What:** `if obj == null or not (obj is Object):` evaluates `is Object` before `is_instance_valid(obj)`.
  - **Why:** In GDScript, evaluating `is` on an already-freed instance triggers a script error rather than safely ignoring it per NFR-2.
  - **Fix:** Updated guard to `if obj == null or typeof(obj) != TYPE_OBJECT or not is_instance_valid(obj): return obj` and added `test_auto_free_passed_already_freed_target_is_ignored` in `orphan_autofree_suite.gd` + `ORPHAN_AUTOFREE_PASSING_METHODS` in `tests/e2e/test_native_runtime.py`.
  - **Requirement:** `FR-1`, `NFR-2`
  - **Test gap:** Resolved.

- **L-2 — `docs/gut-migration.md` dropped `assert_push_error()` from the scanner-flagged constructs column (Resolved in Round 1)**
  - **File:** `docs/gut-migration.md:69`
  - **What:** `assert_push_error()` was removed from the "Constructs" column of the "What has no native equivalent" table even though `bridge_scan.py:32` intentionally still flags `"assert_push_"` for manual migration to `expect_push_error()`.
  - **Why:** Leaves the table inaccurate about what `gd-tools migrate` reports.
  - **Fix:** Restored `assert_push_error()` in the "Constructs" column on line 69 alongside the note pointing to `expect_push_error(pattern)`.
  - **Requirement:** `FR-6`, `AC-6`
  - **Test gap:** none

## Overrides

- none

## Plan compliance

All 3 phases (11 tasks) are marked `[x]` with verified checkpoints (`726264de`, `77b46a42`, `655dd163`) and evidence files (`phase-1.md`, `phase-2.md`, `phase-3.md`, `integrated.md`). Phase 1 and Phase 3 stayed strictly within `Touches`; Phase 2's four deviations (`docs/gd-tools.schema.json`, `src/gd_tools/watch/session.py`, `tests/unit/test_cli_strict_orphans.py`, `tests/unit/test_watch_session.py`) are minimal, justified, and recorded in `phase-2.md`.

## Out of scope

- `GD_TOOLS_SNAPSHOT_UPDATE` in `src/gd_tools/native_test/orchestrator.py:676-677` uses the same `os.environ.copy()` pattern without `env.pop(...)`.
- Pre-existing unrelated failures recorded in `integrated.md`: 3 `protocol_version: 3` coverage tests in `tests/e2e/test_native_runtime.py` and 80-col Rich path truncation in `tests/integration/test_coverage_playtest_cli.py::test_coverage_run_reports_after_clean_exit`.

## Debt

- none (all three findings `M-1`, `L-1`, `L-2` queued for fix in Round 1)

## Doc sync

`updated` — restored `assert_push_error()` in `docs/gut-migration.md` table (`L-2`); `phase-R1.md` verified updated behavior and tests.

## History

| Round | Verdict | Critical | High | Medium | Low | Fixed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | PASS WITH FINDINGS | 0 | 0 | 1 | 2 | 3 |
| 2 | PASS | 0 | 0 | 0 | 0 | 0 |
