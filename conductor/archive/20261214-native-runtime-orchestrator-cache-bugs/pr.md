## Summary

Fixes ten verified correctness bugs across `gd-tools`'s Godot-native test runtime (`addons/gd-tools-test/`), Python test orchestrator & command pipeline (`src/gd_tools/native_test/`), and preflight/import caches. Eliminates parameterized-signal timeouts, silent `[]` argument-matching false positives, inverted LCS snapshot diffs, `%`-precedence runtime crashes, `use_parameters` single-case selector bugs (including non-zero-index execution), `error`-status masking, premature `abort_event` kills under `--exitfirst --parallel`, suppressed test tables/JUnit XML on coverage threshold failures, silent 0-shard coverage merges, and stale preflight/import cache hits.

## Track

- **ID:** `20261214-native-runtime-orchestrator-cache-bugs`
- **Type:** `bug`
- **Spec:** [`conductor/archive/20261214-native-runtime-orchestrator-cache-bugs/spec.md`](conductor/archive/20261214-native-runtime-orchestrator-cache-bugs/spec.md)
- **Plan:** [`conductor/archive/20261214-native-runtime-orchestrator-cache-bugs/plan.md`](conductor/archive/20261214-native-runtime-orchestrator-cache-bugs/plan.md)
- **Review:** [`conductor/archive/20261214-native-runtime-orchestrator-cache-bugs/review.md`](conductor/archive/20261214-native-runtime-orchestrator-cache-bugs/review.md)

## What happened

| Phase | Goal | Result | Checkpoint | Notes |
| --- | --- | --- | --- | --- |
| 1: GDScript Runtime Signals, Argument Assertions, Diff & `%` Precedence | Parameterized `wait_for_signal`, strict `[]` matching, LCS diff direction, `%` parenthesization | verified | `9d88719` | Also fixed `gd_tools_test_context.gd` timeout `signal_name` capture before disconnect |
| 2: Preflight `use_parameters` Case Selector & Runner Error Precedence | Base method resolution for `name[case]` and `error` precedence over `failed`/`timeout` | verified | `1f96f36` | |
| 3: Orchestrator Fail-Fast, Report/Shard Handling, and Preflight/Import Caches | `--exitfirst --parallel` drain, reporting before `CoverageThresholdError`, `>0` shard merge, v2 preflight `INTEGRATION` hashing, case-insensitive + `.godot/` import cache | verified | `2c948ed7` | Bumped `PREFLIGHT_CACHE_SCHEMA_VERSION` 1 → 2 (fail-open on v1) |
| R1: Review Fixes | Preserve original case index across `_apply_case_selectors()`/`_expand_test_cases()` (`F1`) and keep `coverage_data_path=None` on failed shard merge (`F2`) | verified | `bc8832cd` | Added optional `NativeTestParameters.indices` field |

## Requirements

- [x] `FR-1` / `AC-1` — Parameterized signal support via `.unbind(arg_count)` and clean disconnect in `GdToolsTest.wait_for_signal()` and `GdToolsTestContext.wait_for_signal()` (test: `tests/e2e/test_native_runtime.py`, `tests/e2e/test_native_integration.py`)
- [x] `FR-2` / `AC-2` — Strict zero-arg matching for `[]` in `_gd_tools_args_match()` and `assert_signal_emitted_with_args()` while keeping `stub()` tier-0 default fallback (test: `tests/e2e/test_native_runtime.py`)
- [x] `FR-3` / `AC-3` — Corrected LCS backtrack branch direction in `_gd_tools_snapshot_diff()` (test: `tests/e2e/test_native_snapshot.py`)
- [x] `FR-4` / `AC-4` — Parenthesized `%` format strings on error paths in `gd_tools_test.gd` (test: `tests/e2e/test_native_runtime.py`; double-reload path verified by inspection)
- [x] `FR-5` / `AC-5` — Base method lookup in `_resolve_test_use_parameters()` and original case index preservation across `_apply_case_selectors()` / `_expand_test_cases()` (test: `tests/unit/test_native_protocol.py`, `tests/e2e/test_native_preflight.py`, `tests/e2e/test_native_cli.py`)
- [x] `FR-6` / `AC-6` — `"error"` precedence over `"failed"`/`"timeout"` in `_record_test_result()` (test: `tests/e2e/test_native_cli.py`)
- [x] `FR-7` / `AC-7` — Removed `context.abort_event.set()` from fail-fast branch in `orchestrator.py` so in-flight suites drain cleanly (test: `tests/unit/test_native_exitfirst.py`)
- [x] `FR-8` / `AC-8` — Render test table, JUnit XML, seed, and fail-fast notices before raising `CoverageThresholdError`; reject 0-shard merges in `_merge_coverage_shards()` and keep `coverage_data_path=None` on merge failure (test: `tests/unit/test_native_orchestrator.py`, `tests/unit/test_native_command.py`)
- [x] `FR-9` / `AC-9` — Schema v2 preflight cache stores and re-validates resolved `INTEGRATION` asset SHA-256 hashes (test: `tests/unit/test_native_preflight_cache.py`, `tests/unit/test_native_preflight_cache_integration.py`)
- [x] `FR-10` / `AC-10` — Case-insensitive extension matching and `.godot/` directory presence check in `import_cache.py` (test: `tests/unit/test_native_import_cache.py`, `tests/unit/test_native_import_cache_pipeline.py`)
- [x] `NFR-1`..`NFR-3` — Godot parse checks, `ruff`, `black`, and fail-open cache schema handling

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| static (lint) | `ruff check src/ tests/` | pass | `conductor/archive/20261214-native-runtime-orchestrator-cache-bugs/verification/integrated.md` |
| static (format) | `black --check src/ tests/` | pass | `204 files unchanged` (`integrated.md`) |
| unit + coverage | `pytest tests/unit -k 'not (test_checked_in_schema_snapshot_is_current or test_package_version_is_0_8_0)' -q` | pass | `1862 passed, 3 skipped, 2 deselected`; **94.91%** total coverage (`80/70` gate met) |
| integration + R1 | `pytest --no-cov ... tests/integration -q` | pass | `248 passed, 2 skipped` (R1); `253 passed, 2 skipped` (`tests/integration`, includes Godot parse checks) |
| e2e | `pytest --no-cov -m e2e_smoke -q` + Phase 1–2 E2E suites | pass | `5 passed` smoke; `133 passed` Phase 1 (`3` pre-existing `protocol_version: 3` deselected); `108 passed` Phase 2 |

## Review

- **Verdict:** `PASS WITH FINDINGS`
- **Rounds:** 2
- **Fixed:** 2 findings (`F1` High, `F2` Medium) in Phase R1
- **Accepted/deferred:** 1 Low finding (`F3` — double-reload `%` path lacks automated test; below `review.issues.min_severity: "medium"`, recorded in `review.md` Debt)

## Deviations and risks

- Optional `project_root: Path | None = None` parameters on `load_cached_preflight()`, `store_cached_preflight()`, and `check_import_cache()` preserve backward compatibility with existing unit-test callers while production callers (`run_preflight_cached()`, `command.py`) pass `project_root` explicitly.
- Optional `NativeTestParameters.indices: list[int] | None = None` keeps protocol v4 backward-compatible when omitted; `gd_tools_test_runner.gd` falls back to loop index if `indices` is absent.
- Pre-existing `RM-6` baseline failures (`test_package_version_is_0_8_0`, `test_checked_in_schema_snapshot_is_current`) and 3 pre-existing `protocol_version: 3` E2E tests on `main` remain untouched and out of scope.

## Follow-ups

- none (Low `F3` documented in `review.md` Debt; below issue threshold)

## Rollback

```bash
# Merge commit
git revert --no-edit -m 1 <merge-commit>

# Squash commit
git revert --no-edit <squash-commit>
```
