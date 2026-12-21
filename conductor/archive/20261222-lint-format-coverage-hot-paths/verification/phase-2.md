# Phase 2 Verification — ProcessPoolExecutor for lint, format, and coverage plan generation

- **Track:** 20261222-lint-format-coverage-hot-paths — Fix lint/format/coverage cache hot paths and add ProcessPoolExecutor + parallel check stages
- **Phase:** 2 — ProcessPoolExecutor for lint, format, and coverage plan generation
- **Date:** 2026-12-22
- **Branch:** refactor/20261222-lint-format-coverage-hot-paths
- **Base commit:** 9c085cdf31d15e2f81856cf8f54dda11448f5b34
- **Head commit:** 0ba9c1e065c904e99d09db6f85c54d4fe5fa0488
- **Result:** verified

## Commands

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| Lint | `ruff check src/ tests/` | 0 | All checks passed! |
| Format | `black --check src/ tests/` | 0 | 236 files would be left unchanged |
| Tests | `$env:CI='true'; pytest tests/unit/test_lint_runner.py tests/unit/test_format_runner.py tests/unit/test_plan_generator.py tests/integration/test_lint_integration.py tests/integration/test_format_integration.py --no-cov -q` | 0 | 279 passed in 14.85s |
| Combined verification | PowerShell sequence equivalent to `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest ... --no-cov -q` | 0 | All checks passed; 236 files unchanged; 279 passed in 14.85s |

## Acceptance criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| AC-1 | A warm lint/format run over many unchanged files performs at most one tool-version metadata lookup per process and serves cached results without invoking `lint_code`/`format_code` or rewriting entries. | `@lru_cache(maxsize=1)` on `_tool_versions()` in `lint_runner.py`, `format_runner.py`, and `coverage/plan_generator.py`. Tests: `test_tool_versions_cached_once_per_process` (lint/format), `test_plan_tool_versions_cached_per_process`, `test_missing_tool_metadata_uses_stable_unknown`, `test_plan_missing_tool_metadata_uses_stable_unknown`, `test_warm_cache_hit_skips_lint_code`, `test_warm_cache_hit_skips_format_code`, `test_parallel_warm_cache_hits` (lint/format), `test_warm_cache_hit_does_not_read_file`. | pass |
| AC-4 | Lint/format/plan tests and parity tests prove `ProcessPoolExecutor` is used only for `jobs > 1` with >=4 uncached files, worker results preserve discovery order and match serial results, and `jobs == 1` or <4 uncached files stay serial. | Process paths in all three modules dispatch only when `jobs > 1` and `len(uncached/pending) >= 4`; module-level picklable workers use `_worker_init` to import gdtoolkit once per worker and chunk contiguous work. New tests: `test_process_pool_threshold_uses_serial_for_small_or_single_job_batches` (lint/format), `test_process_worker_chunks_preserve_discovery_order` (lint/format), `test_process_worker_error_propagates_without_partial_cache_writes` (lint/format), `test_generate_plan_process_workers_match_serial`, `test_generate_plan_cached_cold_process_matches_serial_sidecar`, `test_cached_plan_process_threshold_uses_serial_for_small_batches`, `test_cached_plan_partial_miss_process_matches_serial`; existing real-process parity tests (`test_parallel_results_match_serial_discovery_order`) and expanded CLI parity tests (`test_lint_jobs_flag_matches_serial`, `test_format_jobs_flag_matches_serial`, `test_format_diff_parallel_matches_serial`) now cover >=4 files on Windows spawn. | pass |

## Evidence paths

- `src/gd_tools/lint_runner.py` — process pool helpers (`_worker_init`, `_create_process_executor`, `_chunk_work`, `_lint_worker_chunk`, `_lint_uncached`), parent-side cache preparation/writes, threshold gating.
- `src/gd_tools/format_runner.py` — process pool helpers (`_worker_init`, `_create_process_executor`, `_chunk_work`, `_format_worker_chunk`, `_format_uncached`), parent-side cache preparation/writes, `--check` safety skip and `_FORMAT_LOCK` invariants preserved.
- `src/gd_tools/coverage/plan_generator.py` — `@lru_cache(maxsize=1)` `_tool_versions()`, `jobs` keyword on `generate_plan`/`generate_plan_cached`, picklable `_ParsedPlanFile` workers, ordered warning emission, pending changed/added parsing through process pool.
- `tests/unit/test_lint_runner.py`, `tests/unit/test_format_runner.py`, `tests/unit/test_plan_generator.py`, `tests/integration/test_lint_integration.py`, `tests/integration/test_format_integration.py` — regression, threshold, parity, ordering, error propagation, cache-sidecar and tool-version caching tests.

## Deviations

None. All edits stayed within the phase Touches paths plus this verification file.

## Notes

- Workers receive plain data only (no `ToolCacheStore` handles); cache reads and SQLite writes remain in the parent in deterministic discovery order, so worker exceptions abort before any partial cache entries are written.
- `generate_plan` and `generate_plan_cached` gained an optional keyword `jobs` (default `min(8, os.cpu_count() or 1)`); existing callers remain source-compatible and get parallel parsing for cold/partial batches.
- Deterministic discovery order, warning ordering, skip handling (`syntax_skip`/`empty_skip`), exit codes/JSON output, and `--check`/`_FORMAT_LOCK` safety semantics are preserved.
- Full multi-file parity tests spawn real worker processes under Windows `spawn`; unit tests that monkeypatch in-process functions install an `_create_process_executor` test seam to run deterministically without spawning.

## Primary verification

- **Date:** 2026-12-22
- **Command:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_lint_runner.py tests/unit/test_format_runner.py tests/unit/test_plan_generator.py tests/integration/test_lint_integration.py tests/integration/test_format_integration.py --no-cov -q`
- **Windows PowerShell equivalent run:** `ruff check src/ tests/` → exit 0 (`All checks passed!`); `black --check src/ tests/` → exit 0 (`236 files would be left unchanged.`); `$env:CI='true'; pytest tests/unit/test_lint_runner.py tests/unit/test_format_runner.py tests/unit/test_plan_generator.py tests/integration/test_lint_integration.py tests/integration/test_format_integration.py --no-cov -q` → exit 0 (`279 passed in 14.74s`).
- **Result:** PASS.

