# Phase 3 Verification Report — Coverage read/parse/summary deduplication

- **Track:** `20261222-lint-format-coverage-hot-paths`
- **Phase:** 3 — Coverage read/parse/summary deduplication
- **Date:** 2026-12-22
- **Branch:** `refactor/20261222-lint-format-coverage-hot-paths`
- **Base commit:** `d32e463c424634b9b722fcbd22644be755156d03`
- **Head commit (implementation):** `6825c61a`
- **Result:** verified

## Commands

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| Lint | `ruff check src/ tests/` | 0 | All checks passed! |
| Format | `black --check src/ tests/` | 0 | 236 files would be left unchanged. |
| Targeted tests (exact verification) | `$env:CI='true'; pytest tests/unit/test_plan_generator.py tests/unit/test_diff_reporter.py tests/unit/test_html_reporter.py tests/unit/test_terminal_reporter.py tests/unit/test_coverage_cli_multi_format.py tests/unit/test_native_command.py tests/unit/test_coverage_patch_cli.py --no-cov -q` | 0 | 293 passed in 7.63s |
| Related regression tests | `$env:CI='true'; pytest tests/unit/test_orchestrator.py tests/unit/test_compact_output.py tests/unit/test_plan_generator_boolops.py tests/unit/test_plan_generator_inference_ignores.py tests/unit/test_plan_generator_edge_cases.py tests/unit/test_plan_generator_ternary_spans.py tests/integration/test_coverage_report_multi_format.py --no-cov -q` | 0 | 108 passed in 1.29s |
| Full unit suite | `$env:CI='true'; pytest tests/unit --no-cov -q` | 0 | 2535 passed, 11 skipped in 69.70s |

Note: the exact verification specification uses POSIX `&&` and `CI=true`; on Windows PowerShell the equivalent lint, format, and test commands were run individually as directed by the brief.

## Acceptance criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| FR-6 | Coverage plan generation, native command reuse, baseline diffing, multi-format orchestration, and HTML/terminal/diff reporters avoid redundant reads, parses, git subprocess calls, and summary recomputations; observable plan/coverage/diff/report data remains structurally equivalent (compact plan JSON whitespace allowed). | `plan_generator.py`: single-read cold rebuild, single-parse warm cache, in-walk test-dir pruning, annotation fast path, line-indexed `func_var_inf` scan, compact JSON; `native_test/command.py`: in-memory plan reuse; `commands/coverage.py` + `orchestrator.py`: shared `report_cache` across formats; `diff_reporter.py`: in-memory baseline validation and single combined git status call; `reporter.py`/`html_reporter.py`/`terminal_reporter.py`: `compute_file_summaries` once and summary aggregation reuse; `diff_reporter.py`: per-file summaries passed to `compute_summary`. | met |
| AC-6 | Coverage tests prove single read/parse/summary computation behavior across plan generation, native command, baseline diff/save, multi-format orchestration, and reporters, with structurally equivalent outputs and no regressions. | New tests in `test_plan_generator.py`, `test_native_command.py`, `test_coverage_cli_multi_format.py`, `test_diff_reporter.py`, `test_html_reporter.py`, `test_terminal_reporter.py`; 293 targeted tests pass; 108 related regression tests pass; full unit suite 2535 passed, 11 skipped. | met |

## Evidence paths

- `conductor/tracks/20261222-lint-format-coverage-hot-paths/verification/phase-3.md`
- Targeted test files:
  - `tests/unit/test_plan_generator.py`
  - `tests/unit/test_diff_reporter.py`
  - `tests/unit/test_html_reporter.py`
  - `tests/unit/test_terminal_reporter.py`
  - `tests/unit/test_coverage_cli_multi_format.py`
  - `tests/unit/test_native_command.py`
  - `tests/unit/test_coverage_patch_cli.py`

## Deviations

- `src/gd_tools/coverage/reporter.py` was outside the phase `Touches` list, but P3.T4 requires per-file `FileSummary` objects to be computed once and overall summaries to derive from them. The smallest necessary change was made: extracted `parse_coverage_payload`, added `compute_file_summaries`, added optional `file_summaries` to `compute_summary` and optional `file_summaries`/`summary` to `generate_report`, and passed the precomputed values to terminal/HTML reporters. This file is necessary for reuse and in-memory baseline validation. It is recorded here as a deviation.

## Notes

- The coverage subsystem has no SARIF report format; supported formats are `text`, `html`, `lcov`, `cobertura`, `json`, and `github-actions`. Multi-format parity was verified across all supported formats.
- `plan_generator._cached_plan_version` was removed because the warm cache path now reads and parses `plan.json` once and validates the parsed payload directly.
- Existing Phase 2 behavior was preserved: `ProcessPoolExecutor` selection (`jobs > 1` and `>= 4` pending files), picklable module-level workers, parent-side cache writes, `_tool_versions` `lru_cache(maxsize=1)`, and optional `jobs` parameters on plan generation APIs are unchanged.
- Final commits: `a94c65b0` (P3.T1), `6346204f` (P3.T3), `031d5449` (P3.T2), `6825c61a` (P3.T4), followed by the evidence commit for this file.

## Primary verification

- **Date:** 2026-12-22
- **Command:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_plan_generator.py tests/unit/test_diff_reporter.py tests/unit/test_html_reporter.py tests/unit/test_terminal_reporter.py tests/unit/test_coverage_cli_multi_format.py tests/unit/test_native_command.py tests/unit/test_coverage_patch_cli.py --no-cov -q` (PowerShell: lint, format, then `$env:CI='true'; pytest ...`)
- **Result:** PASS — ruff all checks passed; black 236 files unchanged; 293 passed in 7.82s. Working tree clean at `2f0bfb7f`.
- **Deviation review:** `src/gd_tools/coverage/reporter.py` is a minimal, necessary shared-helper change required by P3.T4 (in-memory payload validation, single `FileSummary` computation, optional precomputed summaries) and is explicitly recorded in the phase report. Accepted as a justified Touches delta.
