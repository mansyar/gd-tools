# Phase 6 Verification — Batched Native Test Workers

- **Track:** 20261222-batched-native-test-workers
- **Phase:** 6 (deterministic benchmark evidence, living docs sync, and integrated verification)
- **Date:** 2026-12-22
- **Branch:** feat/20261222-batched-native-test-workers
- **Base commit:** 846728dfb8c025fd0869f0079050439cd58671c4
- **Head commit:** 54452c9063d48ffe7bd05150a8ce12c712353beb
- **Result:** verified

## Task status

| Task | Status | Summary |
| --- | --- | --- |
| P6.T1 | done | Ran all deterministic benchmarks (multi-suite, import-cache/fast-stat/edit-test, coverage instrumentation/activation/edit stage, coverage hot loops, runner stall), recorded before/after comparisons and honest target gaps in `verification/benchmarks.md`, hardened timing assertions to evidence-only, and documented methodology/fixture sizes. |
| P6.T2 | done | Updated `conductor/product.md`, `README.md`, `docs/USER_GUIDE.md`, `docs/ARCHITECTURE.md`, `docs/TESTING_STRATEGY.md`, and added the `CHANGELOG.md` Unreleased entry covering batch-by-default execution, worker caps, isolation escape hatches, caches, coverage behavior, and performance results. |
| P6.T3 | done | Ran the cross-feature composition matrix and the full static/unit/integration/e2e verification command; coverage gate met at 93.54% line; no leaked Godot processes or temp files; evidence recorded here and final reproduction commands recorded in `verification/benchmarks.md`. |

## Commands

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| Lint | `ruff check src/ tests/` | 0 | `All checks passed!` |
| Format | `black --check src/ tests/` | 0 | `243 files would be left unchanged.` |
| Composition matrix | `$env:CI='true'; pytest tests/unit/test_native_batching.py tests/unit/test_native_shard.py tests/unit/test_native_exitfirst.py tests/unit/test_native_import_cache.py tests/unit/test_native_coverage_cache.py tests/unit/test_native_command.py -k "batching or batch or shard or exitfirst or import_cache or coverage_cache or changed_composes or parallel" tests/e2e/test_native_isolate_e2e.py tests/e2e/test_native_exitfirst_e2e.py tests/e2e/test_native_shard_e2e.py tests/e2e/test_native_runtime.py::test_native_parallel_run_matches_sequential_outcomes tests/e2e/test_native_runtime.py::test_parallel_retry_flaky_metadata_survives_merge tests/e2e/test_native_snapshot.py::test_native_snapshot_parallel_and_selection_compat tests/e2e/test_changed_e2e.py::test_changed_selection_end_to_end --no-cov -q` | 0 | `126 passed, 1 skipped, 55 deselected in 60.55s (0:01:00)` |
| Benchmark — batching | `$env:GD_TOOLS_RUN_BENCHMARK='1'; $env:GD_TOOLS_BENCHMARK_SUITES='100'; pytest tests/performance/test_native_batching_benchmark.py -s -q --no-cov` | 0 | `1 passed in 14.10s`; cold 10.5808 s / 9 PIDs (10.91x vs baseline), warm 2.7424 s / 9 PIDs (42.08x vs 115.4101 s baseline) |
| Benchmark — import cache | `$env:GD_TOOLS_RUN_BENCHMARK='1'; pytest tests/performance/test_native_import_cache_benchmark.py -s -q --no-cov` | 0 | `3 passed in 29.47s`; fast-stat 48.42x (66 files, 134,217,728 asset bytes); CLI cold 5.206077 s -> warm 1.495321 s (3.48x); edit pipeline cold 5.954658 s, warm 1.292917 s, body edit 1.870174 s (hit), declaration edit 3.932141 s (miss), settled 1.130218 s, bypass 3.916631 s |
| Benchmark — coverage hot paths | `pytest tests/performance/test_coverage_hot_paths_benchmark.py -s -q --no-cov` | 0 | `1 passed in 1.40s`; hit loop 1.37x (25,630.0 vs 35,144.0 us); injection 5.94x (8,716.0 vs 51,793.0 us); 758 lines, 936 plan points |
| Benchmark — runner stall | `$env:GD_TOOLS_RUN_BENCHMARK='1'; $env:CI='true'; pytest tests/performance/test_runner_stall_benchmark.py --no-cov -q -s` | 0 | passed; `runner stall benchmark: {"elapsed_seconds": 1.130441, "events": 402, "microseconds_per_test": 5652.2, "tests": 200, "tests_per_second": 176.9}` |
| Benchmark — coverage instrumentation | `$env:GD_TOOLS_RUN_BENCHMARK='1'; pytest tests/unit/test_native_coverage_cache.py::test_benchmark_instrumentation_cache_hit_vs_rebuild tests/integration/test_coverage_instrumentation_parses.py::test_benchmark_native_activation_cached_vs_live tests/integration/test_coverage_instrumentation_parses.py::test_benchmark_edit_test_coverage_stage --no-cov -q -s` | 0 | `3 passed in 34.30s`; Python cache cold 0.004878 s/warm 0.006018 s (0.81x, noise; hits verified); native activation cached median 1,981,610 us vs live 2,027,551 us (1.02x, hits 40 vs 40); coverage edit stage cold 4.8944 s, warm 1.4324 s, edit 1.5276 s, settled 1.6719 s, bypass 4.6845 s, warm_speedup_vs_bypass 3.27x |
| Full verification | `$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest` | 0 | `All checks passed!`, `243 files would be left unchanged.`, `3083 passed, 26 skipped, 11 warnings in 735.40s (0:12:15)`; coverage `Required test coverage of 80.0% reached. Total coverage: 93.54%` |

Requested verification command (POSIX):

```sh
ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest
```

PowerShell form actually executed:

```powershell
$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest
```

Benchmark reproduction commands are recorded in `verification/benchmarks.md`.

## Acceptance criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| FR-12 / AC-12 | Behavior-facing docs and CHANGELOG updated for batch-by-default, worker/isolation semantics, cache behavior, coverage behavior, and performance results; doc checks pass. | Updated `conductor/product.md`, `README.md`, `docs/USER_GUIDE.md`, `docs/ARCHITECTURE.md`, `docs/TESTING_STRATEGY.md`, `CHANGELOG.md`; full verification suite passed exit 0. | met |
| FR-12 | Product native-runtime direction states batch-by-default, worker count/caps, `--isolate=suite`, `ISOLATED = true`, caches, and coverage hot paths. | `conductor/product.md` §9 Native Test Runtime Direction; `README.md` CLI/flag/caching/known-limitations sections; `docs/USER_GUIDE.md` §2, §3.4, native notes, plan caching section. | met |
| NFR-1 / AC-13 | Deterministic benchmark fixture/evidence records before/after measurements against >=20x multi-suite, >=10x-50x import/coverage startup, >=5x-15x tight-loop targets (or explains measured variance); no wall-clock CI failure gate added. | `verification/benchmarks.md`; batching warm 42.08x vs 115.4101 s baseline (cold 10.91x gap recorded), fast-stat index 48.42x, injection 5.94x, hit loop 1.37x gap recorded, coverage startup/edit stage 3.42x gap recorded; all timing assertions removed from Phase 6 performance tests and benchmarks are opt-in/evidence-only. | met (gaps honestly recorded) |
| P6.T1.2 | Performance tests deterministic/tolerant; measurement methodology and fixture sizes documented. | Timing assertions removed from `test_native_import_cache_benchmark.py` (`warm_median < cold`) and `test_coverage_hot_paths_benchmark.py` (`hit_speedup > 1.0`, `inject_speedup > 1.0`); deterministic assertions retained (cache-hit counts/flags, digest-call counts, parity, event sequence); module docstrings plus `docs/TESTING_STRATEGY.md` §6.1 and `verification/benchmarks.md` document fixtures/rounds/methodology. | met |
| P6.T2.1 | Living docs synchronized for execution, caching, and coverage behavior across product, README, user guide, architecture, and testing strategy. | All five files updated in commit `54452c90`; Verified content mentions batch sizes, worker cap formula, `--isolate=suite`, `ISOLATED = true`, integration isolation, batch retry behavior, import/preflight/plan/instrumentation caches, `--no-cache` scope, flat hit tables, linear instrumentation builder, and protocol v4. | met |
| P6.T2.2 | CHANGELOG entry covers new default, worker cap semantics, isolation escape hatches, cache behavior, and performance improvements. | `CHANGELOG.md` `## Unreleased` Added/Changed/Performance sections; includes batch default/caps, isolation escape hatches/retry/exitfirst, caches, runner I/O/frame waits, flat arrays/linear builder, benchmark results and hit-loop gap. | met |
| NFR-3 / AC-14 | Full static, unit, integration, and e2e verification passes with result/reporting/artifact/coverage parity; cache failures fail open and never corrupt results. | Full verification command exit 0: 3083 passed, 26 skipped, 11 warnings in 735.40s; composition matrix 126 passed, 1 skipped; parity/cache tests in unit/integration/e2e all passed. | met |
| NFR-4 | No leaked Godot processes or temp files after crash, hang, retry, or interrupt; cache writes atomic/safe. | Failure/retry/interrupt e2e tests passed in full suite and exercise isolated `tmp_path` projects and process-tree cleanup; post-suite `Get-Process -Name godot -ErrorAction SilentlyContinue` returned no matches; atomic cache write/fail-open tests passed. | met |
| NFR-5 | Coverage gate remains line >=80%, branch >=70%; single-suite cold/warm performance does not regress beyond noise. | Pytest output: `Required test coverage of 80.0% reached. Total coverage: 93.54%`; branch `(3408 - 286) / 3408 = 91.61%`; suite passed its configured branch gate; runner stall ~1.13 s (Phase 5 ~1.10 s) and batching warm ~2.74 s are noise-equivalent. | met |
| AC-14 / P6.T3.1 | Cross-feature composition matrix and full static/unit/integration/e2e suite run; coverage gate confirmed; no leaked processes/temp files in failure tests. | Composition matrix command exit 0 (126 passed, 1 skipped, 55 deselected in 60.55s) covering `--changed --shard --exitfirst --parallel --coverage`, batching/isolate/markers/integration combinations, parallel parity/retry/snapshot compatibility, coverage cache and import cache pipelines; full verification command exit 0 (3083 passed, 26 skipped, 11 warnings in 735.40s). | met |
| P6.T3.2 | Integrated evidence recorded in `verification/phase-6.md`; `verification/benchmarks.md` updated with final reproduction commands. | This file and `verification/benchmarks.md` (target scorecard, methodology, all reproduction commands, honest target gaps). | met |

## Evidence paths

- `conductor/tracks/20261222-batched-native-test-workers/verification/phase-6.md`
- `conductor/tracks/20261222-batched-native-test-workers/verification/benchmarks.md`
- `conductor/product.md`
- `README.md`
- `docs/USER_GUIDE.md`
- `docs/ARCHITECTURE.md`
- `docs/TESTING_STRATEGY.md`
- `CHANGELOG.md`
- `tests/performance/test_native_batching_benchmark.py`
- `tests/performance/test_native_import_cache_benchmark.py`
- `tests/performance/test_coverage_hot_paths_benchmark.py`
- `tests/performance/test_runner_stall_benchmark.py`
- `tests/unit/test_native_coverage_cache.py` (deviation: timing assertion removal)
- `tests/integration/test_coverage_instrumentation_parses.py` (deviation: timing assertion removal)

## Deviations

- `tests/unit/test_native_coverage_cache.py`: outside the literal Phase 6 Touches list; removed the opts-in timing assertion `assert warm_seconds < cold_seconds` from `test_benchmark_instrumentation_cache_hit_vs_rebuild` after it failed under load solely because the warm timing measured 0.010410 s vs cold 0.007275 s (cache-hit flags were correct). Replaced with an evidence-only comment; deterministic `cold_hit=False`/`warm_hit=True` assertions remain. Smallest change required to satisfy P6.T1.2 (no flaky timing assertions) for the coverage instrumentation benchmark P6.T1.1 requires running.
- `tests/integration/test_coverage_instrumentation_parses.py`: outside the literal Phase 6 Touches list; removed the opts-in timing assertion `assert summary["cached"]["median_usec"] < summary["live"]["median_usec"]` from `test_benchmark_native_activation_cached_vs_live` after it failed under load (cached 2,128,221 us vs live 2,099,503 us; cache-hit counts were correct 40 vs 0/40). Replaced with an evidence-only comment; deterministic hit-count assertions remain.

No `src/` files were changed; no conductor state files (`plan.md`, `spec.md`, `metadata.json`, `tracks.md`, `conductor/index.md`, `review.md`, `pr.md`) were touched.

## Notes

- Benchmarks are opt-in (`GD_TOOLS_RUN_BENCHMARK=1`) or direct evidence-only probes; no wall-clock pass/fail gate was added to CI. The full verification suite ran without `GD_TOOLS_RUN_BENCHMARK` so wall-clock performance tests skipped as designed (26 skipped total, including slow/opt-in benchmarks).
- Honest target gaps recorded in `verification/benchmarks.md`: multi-suite cold run is 10.91x (<20x) while warm is 42.08x (met); end-to-end CLI/edit import stages are 3.0-5.3x and coverage edit stage 3.42x/native activation cache 1.02x/Python cache 0.81x noise (<10x) while the fast-stat index lane is 48.42x (met 10x-50x); hit loop is 1.37x (<5x) while instrumentation injection is 5.94x (met 5x-15x).
- After the full suite, `Get-Process -Name godot -ErrorAction SilentlyContinue` produced no output (exit 1 is PowerShell's not-found result), confirming no Godot runner processes remained. All tests use isolated `tmp_path` directories and failure/retry/interrupt e2e tests passed.
- Commit `5b43c61d` contains P6.T1 test hardening + `verification/benchmarks.md` (including the two deviation files); commit `54452c90` contains P6.T2 docs/product/CHANGELOG; the final evidence commit adds this `phase-6.md`.
- No blockers; no product/design decisions were required.

## Primary verification

- Reviewed `phase_guard.py --track 20261222-batched-native-test-workers --phase 6 --reported-commits 5b43c61d,54452c90,cbe5a87d`: working tree clean, no secret violations, `can_squash: true`, no merge or unreported commits. Guard's two state-path flags (`conductor/product.md`, `conductor/tracks/20261222-batched-native-test-workers/verification/benchmarks.md`) are plan-listed Touches for Phase 6 and are owned by primary during squash/state acceptance, matching Phase 1 handling.
- Accepted deviations: timing assertions removed from `tests/unit/test_native_coverage_cache.py` and `tests/integration/test_coverage_instrumentation_parses.py` are the smallest necessary changes to satisfy P6.T1.2 (no flaky wall-clock gates) while keeping deterministic cache-hit assertions; no `src/` changes.
- Independently executed Phase 6 / workflow `verify_phase` command: PowerShell `$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest -q` -> exit 0, ruff `All checks passed!`, black `243 files would be left unchanged.`, `3083 passed, 26 skipped, 11 warnings in 736.34s (0:12:16)`, coverage gate reached with total coverage `93.53%`.
- Acceptance criteria review: AC-12/FR-12 docs and CHANGELOG updated; AC-13/NFR-1 benchmark evidence honestly records warm batching 42.08x and gaps on cold batching, end-to-end import/coverage startup, and hit-loop; AC-14/NFR-3/4/5 full suite and composition matrix pass, coverage gate met, no leaked Godot processes. Plan tasks P6.T1–T3 accepted as verified.
