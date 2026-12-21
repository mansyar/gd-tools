# Phase 4 Verification Report — Parallel Check Stages, Shared Discovery, Docs Sync, and Final Benchmarks

- **Track:** `20261222-lint-format-coverage-hot-paths` — Fix lint/format/coverage cache hot paths and add ProcessPoolExecutor + parallel check stages
- **Phase:** 4 — Parallel check stages, shared discovery, documentation sync, and final benchmark evidence
- **Date:** 2026-12-22
- **Branch:** `refactor/20261222-lint-format-coverage-hot-paths`
- **Phase base commit:** `0f3004cd67056f75d698cd4736b96046bd82a9cc`
- **Head commit (measured source state):** `2c44907b` (Phase 4 code, docs, perf-test, and benchmark commits on top of phase base)
- **Covers:** FR-5, FR-7, FR-8, AC-5, AC-7, AC-8
- **Result:** verified

## Summary

- `gd-tools check` now discovers matching `.gd` files once and shares the resulting list between the format and lint stages when both run with the same excludes. When excludes differ, each stage still discovers with its own excludes.
- With `--fail-fast` off, `check` runs the test stage on a thread concurrently with sequential format+lint, buffers each stage's captured stdout/stderr, and emits sections deterministically in format, lint, test order. Text, JSON envelope, SARIF, and github-actions output, skip flags, the coverage addon gate, exception handling, and exit-code aggregation are preserved. `--fail-fast` remains sequential with early exit.
- `conductor/tech-stack.md` and `docs/TESTING_STRATEGY.md` were updated for SQLite WAL tool caches, cached tool versions, process-worker threshold/fallback, check concurrency, shared discovery, and legacy JSON cleanup. `tests/performance/test_warm_cache_benchmark.py` asserts SQLite cache layout/process paths and remains opt-in.
- Post-change benchmarks were captured on the final branch with the Phase 1 harness/environment and appended to `verification/benchmarks.md` with before/after timings, deltas, speedups, and honest target shortfalls.

## Commands

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| Lint | `ruff check src/ tests/` | 0 | All checks passed. |
| Format | `black --check src/ tests/` | 0 | 236 files would be left unchanged. |
| Unit/integration tests | `$env:CI='true'; pytest tests/unit/test_check_command.py tests/integration/test_check_cli.py tests/unit/test_sarif.py --no-cov -q` | 0 | 86 passed in 2.80s. |
| Performance benchmarks (opt-in) | `$env:GD_TOOLS_RUN_BENCHMARK='1'; pytest tests/performance/test_warm_cache_benchmark.py -m slow --no-cov -q` | 0 | 4 passed in 4.94s (includes SQLite cache layout/process-worker warm-vs-cold test). |
| Benchmark harness | `$env:PYTHONPATH="src"; python .conductor/evidence/bench/harness.py` | 0 | Ran Phase 1 scenario matrix on final branch; raw results saved to gitignored `.conductor/evidence/bench/results.json`. |

The verification command from the phase brief was executed as its four PowerShell-safe steps listed above because the shell does not support `&&` chaining. Each step exited 0.

## Acceptance Criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| AC-5 | `check` tests prove non-fail-fast overlap of test with format+lint, deterministic text/JSON/SARIF/github-actions output, identical exit-code aggregation, sequential `--fail-fast`, and shared format/lint discovery. | `tests/unit/test_check_command.py` barrier overlap, completion-order independence, stage-order JSON key, error aggregation, skip-flag, fail-fast, and shared-discovery tests; `tests/integration/test_check_cli.py::test_check_integration_shares_discovery_and_respects_excludes`; 86 tests passing. | met |
| AC-7 | `verification/benchmarks.md` records base and post-change timings, commands, environment, and measured speedups/shortfalls against the metrics in Goals & Success Metrics. | Phase 1 baseline retained; appended "Post-change results (Phase 4 final branch)" with raw/median/min, deltas, speedups, target status, and shortfall explanations; harness rerun on final state. | met |
| AC-8 | Directly affected documentation is updated and checked for stale per-file JSON cache or serial-check claims. | `conductor/tech-stack.md` gdtoolkit row + 2026-12-22 note; `docs/TESTING_STRATEGY.md` §4.6 rewritten; grep of the two in-scope docs found no remaining stale per-file JSON cache or serial-check claims. | met |

## Evidence Paths

- Phase report: `conductor/tracks/20261222-lint-format-coverage-hot-paths/verification/phase-4.md`
- Before/after benchmarks: `conductor/tracks/20261222-lint-format-coverage-hot-paths/verification/benchmarks.md`
- Benchmark harness artifact (gitignored): `.conductor/evidence/bench/harness.py`, `.conductor/evidence/bench/plan_bench.py`, `.conductor/evidence/bench/results.json`
- Source and tests: `src/gd_tools/commands/check.py`, `src/gd_tools/file_discovery.py`, `src/gd_tools/format_runner.py`, `src/gd_tools/lint_runner.py`, `tests/unit/test_check_command.py`, `tests/integration/test_check_cli.py`, `tests/performance/test_warm_cache_benchmark.py`
- Docs: `conductor/tech-stack.md`, `docs/TESTING_STRATEGY.md`

## Deviations

- `.conductor/evidence/bench/plan_bench.py` (gitignored benchmark artifact under allowed `.conductor/evidence/`, not tracked source): added an `if __name__ == "__main__":` guard so the Phase 3 process pool can spawn Windows workers from the in-process plan-generation benchmark. The timed call, arguments, environment, and comparison methodology are unchanged; this is recorded in `benchmarks.md`.
- No tracked files outside the phase `Touches` were modified.

## Notes

- Benchmark target shortfalls are recorded honestly in `verification/benchmarks.md`: warm caches gained 2.3x–2.6x on the bundled fixture (below 3x target on small fixtures), `check` met/exceeded 2x–3x on bundled (3.93x cold, 6.94x warm) but not on `synthetic100`, coverage reporting reached 1.94x/1.27x (just under 2x), and cold runs on 100 tiny synthetic files regressed (0.48x–0.66x) because Windows `ProcessPoolExecutor` spawn overhead dominates their small per-file work. The `<4` files / `jobs == 1` serial path avoids this overhead and is unit-tested; no threshold change was made beyond the Phase 2/3 contract.
- The check benchmarks use `--skip-test` because the fixtures are not Godot test suites; test-stage overlap is demonstrated by barrier-based unit/integration tests rather than benchmark wall time.
- Out-of-scope docs still containing historical/per-file-cache wording were intentionally not edited: `docs/ARCHITECTURE.md` and `docs/PERFORMANCE_ROADMAP.md` (RM-28 problem statements); only `conductor/tech-stack.md`, `docs/TESTING_STRATEGY.md`, and `verification/benchmarks.md` were in scope.
- Commits: `60e32ccf` (check/discovery implementation + tests), `97ddbf00` (tech-stack/TESTING_STRATEGY docs), `7f20e3dc` (performance benchmark test alignment), `2c44907b` (post-change benchmark results). This report is committed separately.

## Primary verification

- **Date:** 2026-12-22
- **Command:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_check_command.py tests/integration/test_check_cli.py tests/unit/test_sarif.py --no-cov -q && GD_TOOLS_RUN_BENCHMARK=1 pytest tests/performance/test_warm_cache_benchmark.py -m slow --no-cov -q` (PowerShell steps)
- **Result:** PASS — ruff all checks passed; black 236 files unchanged; 86 targeted tests passed in 3.04s; 4 opt-in performance tests passed in 5.49s.
- **Deviation review:** `.conductor/evidence/bench/plan_bench.py` is a gitignored benchmark driver; the `__main__` guard is required for Windows spawn and does not change measured behavior. Accepted.
- **Benchmark review:** before/after medians, deltas, speedups, target shortfalls, and explanations are recorded in `verification/benchmarks.md` with identical fixtures and harness; no accuracy issues found.

## Integrated verification rework

- Initial integrated run (`CI=true pytest tests/unit tests/integration -q`) caught one stale unit test: `tests/unit/test_format_runner.py::test_run_format_default_paths` still monkeypatched `gd_tools.format_runner.discover_gd_files` after Phase 4 switched to `discover_gd_files_many`.
- Rework commit `a4ce2a79` (`test(format): update default-path discovery monkeypatch`) updated the monkeypatch target. No source changes were required.
- Re-run of static, full unit+integration, e2e smoke, and opt-in performance layers passed; see `verification/integrated.md`.
