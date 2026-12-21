# Phase 1 Verification Report

- **Track:** `20261222-lint-format-coverage-hot-paths` — Fix lint/format/coverage cache hot paths and add ProcessPoolExecutor + parallel check stages
- **Phase:** 1 — Capture baseline, cache tool versions, SQLite WAL cache stores, and check-mode safety skip
- **Date:** 2026-12-22
- **Branch:** `refactor/20261222-lint-format-coverage-hot-paths`
- **Base commit:** `894de26e16ae5d09dce8941e4e744a53989c176a`
- **Head commit (code/tests):** `f5962401`
- **Initial code/test commit:** `627ce1a5`
- **Baseline evidence commit:** `3036955c`
- **Result:** verified

## Summary

- Captured pre-change baseline timings on the unmodified base tree before any source edits (`verification/benchmarks.md`).
- Cached lint and format tool-version lookups with process-local `lru_cache(maxsize=1)` while preserving the `"unknown"` fallback and exposing `_tool_versions.cache_clear()` for tests.
- Replaced per-file JSON lint/format caches with a shared stdlib SQLite WAL store (`src/gd_tools/tool_cache_store.py`) under the existing `.gd-tools/cache/{lint,format}/` directories, including schema versioning, busy timeout, atomic transactions, fail-open handling, and lazy legacy JSON cleanup.
- Gated format safety validation so `--check` returns changed without calling `check_formatting_safety`, while write and diff modes still validate before writing/emitting diffs. Safety validation is held under `_FORMAT_LOCK` so gdtoolkit's shared parser state is not accessed concurrently with `format_code` (fix commit `f5962401`, with a lock regression test).
- Added unit and integration coverage for caching, invalidation, corrupt/locked/unwritable stores, concurrent processes, legacy cleanup, safety skip, and clean parity.

## Commands

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| Baseline | Benchmark harness commands documented in `verification/benchmarks.md` | 0 | Baseline captured on base `894de26e` before source edits for warm lint, dirty/cold format check, cold lint, plan generation, `check --skip-test`, and coverage reporting on bundled and synthetic 100-file fixtures. |
| Lint | `ruff check src/ tests/` | 0 | `All checks passed!` |
| Format | `black --check src/ tests/` | 0 | `236 files would be left unchanged.` |
| Tests (phase verification, initial) | `CI=true pytest tests/unit/test_lint_runner.py tests/unit/test_format_runner.py tests/integration/test_lint_integration.py tests/integration/test_format_integration.py tests/unit/test_clean.py --no-cov -q` | 0 | Executed on Windows PowerShell as `$env:CI = 'true'; pytest ...` (see Notes); initial run `213 passed in 9.59s`. An independent rerun later exposed a race in format safety validation. |
| Tests (phase verification, fix `f5962401`) | `ruff check src/ tests/` and `black --check src/ tests/` and `$env:CI = 'true'; pytest tests/unit/test_lint_runner.py tests/unit/test_format_runner.py tests/integration/test_lint_integration.py tests/integration/test_format_integration.py tests/unit/test_clean.py --no-cov -q` | 0 | `All checks passed!`; `236 files would be left unchanged.`; `215 passed in 5.77s`. |
| Tests (regression) | `$env:CI = 'true'; pytest tests/unit --no-cov -q` | 0 | `2505 passed, 11 skipped in 87.02s` (run before the safety-lock fix). |

## Acceptance Criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| AC-1 | Warm lint/format run over many unchanged files performs at most one tool-version metadata lookup per process and serves cached results without invoking `lint_code`/`format_code` or rewriting entries. | `test_tool_versions_cached_once_per_process`, `test_missing_tool_metadata_uses_stable_unknown` in both `tests/unit/test_lint_runner.py` and `tests/unit/test_format_runner.py`; `test_warm_cache_hit_skips_lint_code`, `test_warm_cache_hit_does_not_rewrite_entries`, `test_parallel_warm_cache_hits`; format `test_warm_cache_hit_skips_format_code`, `test_warm_format_cache_hit_does_not_read_file`, `test_parallel_warm_cache_hits`. | met |
| AC-2 | Lint/format entries persist in SQLite WAL DBs under the existing cache dirs; repeated and concurrent runs are identical; warm hits do not rewrite rows; corrupt/unwritable/locked caches fail open; legacy JSON is cleaned lazily; `clean --cache`/`--all` still removes cache dirs and reports them in inventory. | New tests: `test_sqlite_cache_uses_wal_and_schema_version`, `test_legacy_json_entries_are_ignored_and_removed`, `test_cache_invalidates_on_tool_version_change`, `test_corrupt_database_fails_open`, `test_locked_database_write_fails_open`, `test_locked_cache_connection_fails_open`, `test_schema_version_mismatch_resets_store`, `test_concurrent_processes_share_cache`, plus CLI tests `test_lint_cli_uses_sqlite_cache_and_cleans_legacy_json` / `test_format_cli_uses_sqlite_cache_and_cleans_legacy_json`; SQLite/WAL clean parity tests in `tests/unit/test_clean.py`; unchanged invalidation tests for file/config/max-line changes. | met |
| AC-3 | Unit test proves `format --check` on a changed file skips `check_formatting_safety`, while write mode still calls it before writing. | `test_run_format_check_skips_safety_validation` asserts safety is not called in check mode; `test_run_format_safety_violation_skips_file` (write and diff modes) asserts safety is called once before skipping; `test_run_format_safety_validation_runs_under_format_lock` asserts write/diff validation holds the parser lock. | met |

## Requirements Covered

| ID | Coverage | Status |
| --- | --- | --- |
| FR-1 | Process-local `lru_cache(maxsize=1)` tool-version cache in `lint_runner.py` and `format_runner.py` with `"unknown"` fallback and `_tool_versions.cache_clear()`. (Coverage plan generation version caching is Phase 2 per plan.) | met |
| FR-2 | `tool_cache_store.py` SQLite WAL store integrated into lint and format runners with preserved cache identity/fast-hit/corrupt-entry behavior and legacy JSON cleanup. | met |
| FR-3 | `--check` returns changed before `check_formatting_safety`; write and diff modes still validate. | met |
| FR-7 | Pre-change baseline recorded in `verification/benchmarks.md` on base `894de26e`. | met |

## Evidence Paths

- `conductor/tracks/20261222-lint-format-coverage-hot-paths/verification/benchmarks.md` (pre-change baseline; committed in `3036955c`)
- `conductor/tracks/20261222-lint-format-coverage-hot-paths/verification/phase-1.md` (this report)
- `.conductor/evidence/bench/` (gitignored benchmark harness and raw results)
- Code/test commits `627ce1a5` (initial implementation) and `f5962401` (safety parse lock fix and regression test)

## Deviations

- None. All changes stayed within the brief's Touches; `src/gd_tools/clean.py` was not modified because its existing `tool_cache` target already removes the `.gd-tools/cache` directory tree and measures all files (verified by new SQLite/WAL parity tests).

## Notes

- On Windows PowerShell the literal prefix `CI=true pytest ...` is not valid syntax; `ruff check` and `black --check` were run exactly as written, and the pytest portion was run with the equivalent PowerShell environment assignment `$env:CI = 'true'; pytest ...` (exit 0, 215 passed after the fix).
- Independent verification caught a flaky `test_run_format_multiple_files` failure: the safety check had been moved outside `_FORMAT_LOCK`, racing with `format_code` over gdtoolkit's shared parser state. Commit `f5962401` holds `_FORMAT_LOCK` around `check_formatting_safety` in write and diff modes (while `--check` still skips it) and adds the lock-state regression test.
- `tests/performance/test_warm_cache_benchmark.py` still asserts legacy `*.json` cache files; that file is outside Phase 1 Touches and its assertions are slated for update in Phase 4.
- `plan_generator.py` coverage plan tool-version caching is explicitly Phase 2 (P2.T2.1); it was left untouched.
- Baseline benchmark harness scripts and raw output live under `.conductor/evidence/bench/` (gitignored) and are referenced by `verification/benchmarks.md`.

## Primary verification

- **Date:** 2026-12-22
- **Command:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_lint_runner.py tests/unit/test_format_runner.py tests/integration/test_lint_integration.py tests/integration/test_format_integration.py tests/unit/test_clean.py --no-cov -q`
- **Windows PowerShell equivalent run:** `ruff check src/ tests/` → exit 0 (`All checks passed!`); `black --check src/ tests/` → exit 0 (`236 files would be left unchanged.`); `$env:CI='true'; pytest tests/unit/test_lint_runner.py tests/unit/test_format_runner.py tests/integration/test_lint_integration.py tests/integration/test_format_integration.py tests/unit/test_clean.py --no-cov -q` → exit 0 (`215 passed in 8.95s`).
- **Initial attempt:** failed once on `tests/unit/test_format_runner.py::test_run_format_multiple_files` due to `check_formatting_safety` racing outside `_FORMAT_LOCK`; fixed in `f5962401` and re-verified above.
- **Result:** PASS.
- **Guard note:** `verification/benchmarks.md` is plan-mandated Phase 1 evidence (task P1.T1.2) explicitly covered by the phase's `verification/` Touches entry; the guard's generic conductor-state check flags it, so it was reviewed and accepted as required phase evidence.

