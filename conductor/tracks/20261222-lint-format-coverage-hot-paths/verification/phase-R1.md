# Phase R1 Verification Report — Review Fixes

- **Track:** `20261222-lint-format-coverage-hot-paths` — Fix lint/format/coverage cache hot paths and add ProcessPoolExecutor + parallel check stages
- **Phase:** R1 — Review Fixes (findings F1, F2, F3)
- **Date:** 2026-12-22
- **Branch:** `refactor/20261222-lint-format-coverage-hot-paths`
- **Phase base commit:** `363bc978`
- **Head commit (measured source state):** `b043a4a1` (review-fix commit on top of phase base; this report is committed separately)
- **Covers:** FR-5, FR-8, NFR-2, AC-5, AC-8
- **Result:** verified

## Summary

- **F1:** Non-fail-fast `gd-tools check` now runs the native test stage on the main thread and sequential format+lint on a daemon worker thread (`gd-tools-check-format-lint`). Native test SIGTERM->KeyboardInterrupt handling and interrupt cleanup run on the main thread exactly as in serial/fail-fast mode; the interrupt path no longer blocks joining a test thread. Buffered per-stage output is still emitted deterministically in format, lint, test order, and JSON/SARIF/github-actions/text output and exit-code aggregation are unchanged. Fail-fast remains sequential with early exit.
- **F2:** Shared discovery is wrapped in exception handling. A discovery failure is captured as error stage outcome(s) for format/lint with exit code 2 (fail-fast attributes it to format and marks later stages skipped), finishes through the normal report envelope, and no longer escapes as an uncaught exception.
- **F3:** `docs/ARCHITECTURE.md` Caching Architecture was updated from per-file `<key>.json` lint/format caches to `.gd-tools/cache/{lint,format}/cache.sqlite3` via `ToolCacheStore` (SQLite WAL, path-keyed entries, content hash/tool version/config hash or max line length validation, `mtime_ns`+size fast hit, legacy `*.json` cleanup on open, fail-open, single-transaction writes, optional `ProcessPoolExecutor` only for `jobs > 1` and >=4 pending files).

## Commands

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| Lint | `ruff check src/ tests/` | 0 | All checks passed. |
| Format | `black --check src/ tests/` | 0 | 236 files would be left unchanged. |
| Unit/integration tests | `$env:CI='true'; pytest tests/unit/test_check_command.py tests/integration/test_check_cli.py tests/unit/test_sarif.py tests/unit/test_native_command.py --no-cov -q` | 0 | 148 passed in 5.20s. |

The verification command from the phase brief was executed as its PowerShell-safe steps (separate ruff and black, then CI=true pytest) because the shell does not support `&&` chaining. Each step exited 0. One retry fixed the new interrupt test's direct callback invocation (it no longer passes the `click.Context` twice); final rerun passed.

## Findings Resolution

| ID | Severity | Change | Tests | Status |
| --- | --- | --- | --- | --- |
| F1 | High | `src/gd_tools/commands/check.py`: `run_buffered_stages` now runs `_run_test_stage` on the main thread and format+lint sequentially on a daemon worker thread; removed the finally-block test-thread join; `_StageCapture` thread-local sinks still buffer per-stage stdout/stderr and chunks emit in `format, lint, test` order. | `tests/unit/test_check_command.py::test_check_non_fail_fast_interrupt_propagates_and_cleans_up` blocks the test stage on the main thread, interrupts via `_thread.interrupt_main()`, and asserts KeyboardInterrupt propagation, prompt completion (<1s), test-stage cleanup, main-thread execution, and stdout/stderr restoration for both non-fail-fast and fail-fast. Existing overlap/barrier, buffered-output ordering, completion-order independence, error-ordering, and output-format tests still pass. | fixed |
| F2 | Medium | `src/gd_tools/commands/check.py`: wrapped `_discover_shared_files` in `try/except Exception`, record `discovery_error`, synthesize stage error outcomes (code 2) for format/lint via `discovery_failure`, run test normally in non-fail-fast mode, and attribute the failure to format in fail-fast mode before existing early-exit handling. | `tests/unit/test_check_command.py::test_check_shared_discovery_error_is_recorded_as_stage_error` patches `discover_gd_files_many` to raise `OSError`, expects `check --json` exit 2, valid envelope, format/lint error stages, test passed, runners not called; `test_check_fail_fast_shared_discovery_error_stops_sequence` expects format error and lint/test skipped fail-fast. | fixed |
| F3 | Low | `docs/ARCHITECTURE.md` Caching Architecture section: refreshed lint/format rows and prose for SQLite `ToolCacheStore` caches, validation/fast-hit rules, legacy JSON cleanup, fail-open behavior, SQLite transaction writes, and process-pool threshold; removed stale per-file JSON/atomic JSON write claims for lint/format. | Static documentation change; reviewed diff against `tool_cache_store.py`, `format_runner.py`, and `lint_runner.py` implementation. | fixed |

## Evidence Paths

- Phase report: `conductor/tracks/20261222-lint-format-coverage-hot-paths/verification/phase-R1.md`
- Source: `src/gd_tools/commands/check.py`
- Tests: `tests/unit/test_check_command.py`
- Docs: `docs/ARCHITECTURE.md`
- Review findings: `conductor/tracks/20261222-lint-format-coverage-hot-paths/review.md`

## Deviations

- None: only files listed in the phase `Touches` were modified.

## Primary verification

- **Date:** 2026-12-22
- **Command:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_check_command.py tests/integration/test_check_cli.py tests/unit/test_sarif.py tests/unit/test_native_command.py --no-cov -q` (PowerShell steps)
- **Result:** PASS — ruff all checks passed; black 236 files unchanged; 148 tests passed in 4.90s.
- **Finding review:** F1 root cause fixed by keeping native tests on the main thread and moving sequential format+lint to a daemon worker, with regression test asserting prompt `KeyboardInterrupt` propagation and cleanup; F2 discovery errors captured with JSON envelope exit 2 tests; F3 `docs/ARCHITECTURE.md` caching section now matches SQLite implementation. No deviations from R1 Touches.
- **Follow-up:** `conductor/tech-stack.md` line 29 still says the test stage runs on a thread; update during post-review doc sync to reflect main-thread native tests + threaded format/lint.

## Notes

- `src/gd_tools/native_test/command.py` and `src/gd_tools/native_test/orchestrator.py` needed no changes once the test stage returned to the main thread; their existing main-thread SIGTERM/interrupt handling is restored by the check orchestration change.
- `conductor/tech-stack.md` (not in R1 `Touches`) still describes the concurrent `check` test stage as running "on a thread alongside sequential format+lint". The overlap/output-ordering behavior it documents remains true, but the thread assignment is now inverted; the primary may want to refresh that sentence during docs sync.
- Commit: `b043a4a1` (`fix(check): keep native tests on main thread and report discovery errors`).
