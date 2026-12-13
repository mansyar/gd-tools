# Phase 3 Verification — Orchestrator Fail-Fast, Report/Shard Handling, and Preflight/Import Caches

- Track: 20261214-native-runtime-orchestrator-cache-bugs
- Phase: 3
- Date: 2026-12-14
- Branch: `fix/20261214-native-runtime-orchestrator-cache-bugs`
- Base commit: `cf7a5f8794b6124f6c9405cd6ccdc03e717e6984`
- Head commit (code): `a3db634d2664f2280fea79c23a8b5b13ee15133f`
- Result: verified

## Commands

All commands ran synchronously in the foreground on Windows `pwsh` with
`$env:CI="true"` and `$env:PYTHONPATH="$PWD\src"` set. Per the brief's
coverage-gate note, subset pytest runs add `--no-cov` so the configured
`fail_under = 80` gate does not fail partial-suite runs.

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| RED (targeted, pre-fix) | `python -m pytest --no-cov -q tests/unit/test_native_exitfirst.py::test_exitfirst_parallel_stops_dispatch_and_drains_inflight tests/unit/test_native_orchestrator.py::test_merge_coverage_shards_rejects_when_no_shard_loads tests/unit/test_native_command.py::test_run_native_command_prioritizes_test_failure_over_coverage_threshold tests/unit/test_native_command.py::test_run_native_command_renders_results_before_coverage_threshold tests/unit/test_native_preflight_cache.py tests/unit/test_native_preflight_cache_integration.py::test_changed_integration_asset_invalidates_cached_preflight tests/unit/test_native_import_cache.py tests/unit/test_native_import_cache_pipeline.py` | 1 | 10 failed, 42 passed — every new/updated regression test failed against the unfixed code for the expected reason |
| Lint | `ruff check src/ tests/` | 0 | All checks passed |
| Format | `black --check src/ tests/` | 0 | 204 files would be left unchanged (one touched test file reformatted with `black` before the final check) |
| GREEN (targeted) | Same targeted pytest command as RED | 0 | 52 passed |
| Full verification | `python -m pytest --no-cov -q tests/unit/test_native_exitfirst.py tests/unit/test_native_orchestrator.py tests/unit/test_native_command.py tests/unit/test_native_preflight_cache.py tests/unit/test_native_preflight_cache_integration.py tests/unit/test_native_import_cache.py tests/unit/test_native_import_cache_pipeline.py tests/integration` | 0 | 253 passed, 2 skipped |

## Acceptance criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| AC-7 | `--exitfirst --parallel 2` lets an in-flight suite finish normally without setting `abort_event` or producing an exit-2 kill error, while skipping queued suites | `test_exitfirst_parallel_stops_dispatch_and_drains_inflight` — failing in-flight suite observed `abort_event.is_set() is False`, its result was collected as passed, and queued suites were never spawned | verified |
| AC-8 | `CoverageThresholdError` still prints the test table, writes `--junit-xml`, prints random seed/fail-fast notices, and preserves precedence (infrastructure > `TestFailureError` > `CoverageThresholdError`); `_merge_coverage_shards([missing], out)` returns `False` and creates no file | `test_run_native_command_renders_results_before_coverage_threshold` (JUnit file exists, `format_test_results` called, seed + fail-fast lines printed); `test_run_native_command_prioritizes_test_failure_over_coverage_threshold`; pre-existing `test_run_native_command_infrastructure_error_dominates_test_failure`; `test_merge_coverage_shards_rejects_when_no_shard_loads` | verified |
| AC-9 | Modifying or deleting a suite-default or per-test-override `INTEGRATION` scene/resource invalidates the preflight cache (miss), unchanged files hit, and old schema entries miss cleanly | `test_store_records_resolved_integration_dependencies` (schema v2 payload records suite-default + effective per-test paths, non-null `res://` only); `test_cached_preflight_invalidated_when_integration_inputs_change`; `test_changed_integration_asset_invalidates_cached_preflight`; pre-existing wrong-schema test now exercises the v1→v2 bump | verified |
| AC-10 | Uppercase extensions (`.PNG`, `.GD`) affect the import cache key and deleting `.godot/` turns a valid entry into a miss | `test_import_cache_key_tracks_uppercase_extensions`; `test_check_reports_miss_when_godot_directory_is_missing`; `test_deleted_godot_directory_imports_again` | verified |

## Evidence paths

- This report: `conductor/tracks/20261214-native-runtime-orchestrator-cache-bugs/verification/phase-3.md`
- Source changes: `src/gd_tools/native_test/orchestrator.py`, `src/gd_tools/native_test/command.py`, `src/gd_tools/native_test/preflight_cache.py`, `src/gd_tools/native_test/import_cache.py`
- Test changes: `tests/unit/test_native_exitfirst.py`, `tests/unit/test_native_orchestrator.py`, `tests/unit/test_native_command.py`, `tests/unit/test_native_preflight_cache.py`, `tests/unit/test_native_preflight_cache_integration.py`, `tests/unit/test_native_import_cache.py`, `tests/unit/test_native_import_cache_pipeline.py`

## Deviations

- `src/gd_tools/native_test/command.py` carries both the P3.T2 reporting reorder and the P3.T4.2 `project_root` pass to `check_import_cache()`; they landed in one task commit (`a3db634`) because both edit the same file. No files outside the phase Touches list were modified.
- `load_cached_preflight()` / `store_cached_preflight()` gained an optional `project_root: Path | None = None` parameter (backward-compatible for existing positional callers); when omitted, the root is inferred by walking up from `cache_dir` to `project.godot`, and if that fails stored dependencies are not recorded/checked. `run_preflight_cached()` always passes the explicit root.
- The import-cache pipeline test helper `_write_project()` now creates `.godot/` to simulate an already-imported project, since the pipeline always passes `project_root` and the fake import mock never creates the directory. First-run tests still miss via the missing freshness entry.
- The parallel drain test's synchronization no longer waits on `abort_event` (the fix removes that signal); it uses started/finished events plus a brief yield in the in-flight suite and asserts the abort event was never set.

## Notes

- Pre-existing RM-6 baseline failures (`test_version`, `test_schema`, `NO_COLOR` ANSI tests) were left untouched per the brief and are outside this phase's verification file set.
- `context.abort_event.set()` remains in the KeyboardInterrupt path (`_abort_run`); only the fail-fast branch stopped setting it.
- Coverage merge now counts loaded shards and returns `False` without writing output when zero shards load; a single valid shard still merges normally (pre-existing union test).
- Preflight schema bumped 1 → 2; v1 entries fail open as a miss via the existing incompatible-entry check.

## Primary verification

- **Command:** `Remove-Item Env:TERM -ErrorAction SilentlyContinue; ruff check src/ tests/; black --check src/ tests/; $env:CI='true'; $env:PYTHONPATH="$PWD\src"; pytest --no-cov tests/unit/test_native_exitfirst.py tests/unit/test_native_orchestrator.py tests/unit/test_native_command.py tests/unit/test_native_preflight_cache.py tests/unit/test_native_preflight_cache_integration.py tests/unit/test_native_import_cache.py tests/unit/test_native_import_cache_pipeline.py tests/integration -q`
- **Exit code:** `0`
- **Result:** `verified` — `ruff` and `black` passed (204 files unchanged), and `253 passed, 2 skipped` in 36.28s (2 existing platform skips in `tests/integration`; `--no-cov` avoids the global 80% `fail_under` gate on a subset run). All Phase 3 acceptance criteria (AC-7..AC-10) and Touches boundaries are verified.
