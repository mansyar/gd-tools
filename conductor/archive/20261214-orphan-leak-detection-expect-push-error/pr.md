## Summary

Adds Godot-native orphan-node leak detection (`assert_no_new_orphans()`, per-test `orphan_nodes_leaked` diagnostics/warnings, and opt-in `--strict-orphans` / `[test].strict_orphans`), fluent LIFO cleanup helpers (`auto_free()`, `autofree()`, `add_child_auto_free()`, `add_child_autofree()`), and `expect_push_error()` / `get_captured_push_errors()` logger trapping with count-aware engine-error demotion to `GdToolsTest` and `gd_tools_test_runner.gd` while keeping `PROTOCOL_VERSION` / `NATIVE_PROTOCOL_VERSION` at `4`.

## Track

- **ID:** `20261214-orphan-leak-detection-expect-push-error`
- **Type:** `feature`
- **Spec:** [`conductor/archive/20261214-orphan-leak-detection-expect-push-error/spec.md`](conductor/archive/20261214-orphan-leak-detection-expect-push-error/spec.md)
- **Plan:** [`conductor/archive/20261214-orphan-leak-detection-expect-push-error/plan.md`](conductor/archive/20261214-orphan-leak-detection-expect-push-error/plan.md)
- **Review:** [`conductor/archive/20261214-orphan-leak-detection-expect-push-error/review.md`](conductor/archive/20261214-orphan-leak-detection-expect-push-error/review.md)

## What happened

| Phase | Goal | Result | Checkpoint | Notes |
| --- | --- | --- | --- | --- |
| 1: GDScript Runtime — auto_free Helpers, Orphan Tracking & expect_push_error Trap | Implement `auto_free` helpers, `assert_no_new_orphans()`, runner orphan tracking, and `expect_push_error()` trap/demotion | verified | `726264de` | `PROTOCOL_VERSION` unchanged at `4` |
| 2: Python CLI, Config, Orchestrator & Migration Scanner | Wire `TestConfig.strict_orphans`, `--strict-orphans/--no-strict-orphans`, `GD_TOOLS_STRICT_ORPHANS=1`, `bridge_scan.py`, and unit tests | verified | `77b46a42` | Regenerated `docs/gd-tools.schema.json`; forwarded `strict_orphans` in `watch/session.py` |
| 3: End-to-End Runtime Tests & Documentation Sync | Verify behaviors end-to-end against Godot 4.7.2 and sync `USER_GUIDE.md`, `gut-migration.md`, `ARCHITECTURE.md` | verified | `655dd163` | 4 GDScript fixture suites, 8 E2E tests |
| R1: Review Fixes | Resolve review findings `M-1`, `L-1`, `L-2` | verified | `128f5a59` | Clear inherited `GD_TOOLS_STRICT_ORPHANS`, guard freed object in `auto_free()`, restore `assert_push_error()` in migration table |

## Requirements

- [x] `FR-1` — `auto_free`, `autofree`, `add_child_auto_free`, `add_child_autofree` with LIFO teardown (test: `tests/fixtures/projects/native_test_project/test/orphan_autofree_suite.gd`)
- [x] `FR-2` — `get_orphan_node_count()` and `assert_no_new_orphans()` accounting for pending out-of-tree `auto_free` subtrees (test: `tests/e2e/test_native_runtime.py`)
- [x] `FR-3` — Per-test orphan delta diagnostics/warnings and `GD_TOOLS_STRICT_ORPHANS=1` failure enforcement (test: `tests/e2e/test_native_runtime.py`)
- [x] `FR-4` — `expect_push_error()` / `get_captured_push_errors()` and `ERROR_TYPE_ERROR` trap with count-aware demotion (test: `tests/e2e/test_native_runtime.py`)
- [x] `FR-5` — `TestConfig.strict_orphans`, `--strict-orphans / --no-strict-orphans`, and `GD_TOOLS_STRICT_ORPHANS=1` forwarding (tests: `tests/unit/test_config.py`, `tests/unit/test_cli_strict_orphans.py`, `tests/unit/test_native_command.py`, `tests/unit/test_native_orchestrator.py`, `tests/unit/test_watch_session.py`)
- [x] `FR-6` — Remove `assert_no_new_orphans` from `bridge_scan.py` and sync docs (test: `tests/unit/test_migration_scan.py`)
- [x] `NFR-1` — Backward compatibility in default mode and `PROTOCOL_VERSION` unchanged at `4`
- [x] `NFR-2` — Teardown safety for already-freed, queued, null, and `RefCounted` objects
- [x] `AC-1`..`AC-6` — All acceptance criteria verified across unit and Godot 4.7.2 E2E suites

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| unit | `$env:CI='true'; pytest tests/unit -q` | pass (1875 passed, 3 skipped; 94.99% coverage) | `conductor/archive/20261214-orphan-leak-detection-expect-push-error/verification/phase-R1.md` |
| lint | `ruff check src/ tests/` | pass | `conductor/archive/20261214-orphan-leak-detection-expect-push-error/verification/phase-R1.md` |
| format | `black --check src/ tests/` | pass (202 files unchanged) | `conductor/archive/20261214-orphan-leak-detection-expect-push-error/verification/phase-R1.md` |
| integration | `$env:CI='true'; pytest tests/integration --no-cov -q` | pass (104/104 in Phase 3; 103/104 in 80-col Win32 PTY due to pre-existing Rich truncation in `test_coverage_run_reports_after_clean_exit`) | `conductor/archive/20261214-orphan-leak-detection-expect-push-error/verification/integrated.md` |
| e2e (feature) | `$env:CI='true'; pytest tests/e2e/test_native_runtime.py -k 'orphan or push_error or auto_free' --no-cov -q` | pass (8 passed) | `conductor/archive/20261214-orphan-leak-detection-expect-push-error/verification/phase-R1.md` |
| e2e (smoke) | `$env:CI='true'; pytest -m e2e_smoke --no-cov -q` | pass (5 passed) | `conductor/archive/20261214-orphan-leak-detection-expect-push-error/verification/phase-R1.md` |
| e2e (CLI/shard) | `$env:CI='true'; $env:PYTHONPATH=(Join-Path $PWD 'src'); pytest tests/e2e/test_native_cli.py tests/e2e/test_native_shard_e2e.py --no-cov -q` | pass (13 passed) | `conductor/archive/20261214-orphan-leak-detection-expect-push-error/verification/integrated.md` |
| build | `python -m build --outdir .conductor/evidence/dist` | pass (`gd_tools_cli-0.10.0` sdist + wheel) | `conductor/archive/20261214-orphan-leak-detection-expect-push-error/review.md` |

## Review

- **Verdict:** `PASS`
- **Rounds:** 2 (Round 1 `PASS WITH FINDINGS` -> Round 1 fixes verified -> Round 2 `PASS`)
- **Fixed:** 3 findings (`M-1`, `L-1`, `L-2`)
- **Accepted/deferred:** 0

## Deviations and risks

- `docs/gd-tools.schema.json` was regenerated to satisfy `tests/unit/test_schema.py` after adding `TestConfig.strict_orphans`.
- `src/gd_tools/watch/session.py` and `tests/unit/test_watch_session.py` were updated alongside `commands/test.py` so `--strict-orphans / --no-strict-orphans` propagates in `--watch` mode.
- `tests/unit/test_cli_strict_orphans.py` was added following the repo's per-flag CLI test module pattern.
- Pre-existing `protocol_version: 3` failures in 3 unrelated coverage tests in `tests/e2e/test_native_runtime.py` and 80-col Rich path truncation in `tests/integration/test_coverage_playtest_cli.py` remain outside this track's scope.

## Follow-ups

- none

## Rollback

```bash
# Merge commit
git revert --no-edit -m 1 <merge-commit>

# Squash commit
git revert --no-edit <squash-commit>
```

No schema-breaking protocol changes (`PROTOCOL_VERSION` remains `4`). Reverting removes `[test].strict_orphans` and `--strict-orphans`; projects that set `[test].strict_orphans` in `gd-tools.toml` would fail strict Pydantic validation (`extra='forbid'`) until removed.
