# Batched Native Test Workers — Benchmark Evidence

Track: `20261222-batched-native-test-workers` · Branch:
`feat/20261222-batched-native-test-workers` · Date: 2026-12-22

Environment: Windows PowerShell, Python 3.13.5, Godot
`4.8.stable.official.6b1d9928d`, 20 logical CPUs (`os.cpu_count() == 20`).
Phase 6 measurements were taken from the worktree at base commit `846728df`
with the Phase 6 performance-test hardening applied. All benchmarks are
opt-in or manually invoked; no wall-clock pass/fail gate was added to CI
(NFR-1, AC-13). Deterministic parity, cache-hit, digest-call, and event
checks remain the automated gates.

Targets (spec NFR-1, RM-26):

- **>=20x** multi-suite native test startup versus the sequential
  one-process-per-suite baseline (100-suite class, ~1.5-3 s absolute target).
- **>=10x-50x** coverage startup / edit-test import-stage improvement.
- **>=5x-15x** instrumented tight-loop improvement.
- Runner stall benchmark has no numeric target; it records the cost of the
  native runner's NDJSON event path on a 200-test synthetic suite.

## Sequential baseline (before)

Measured on commit `9b6093dc` before batching, with one headless Godot process
per suite (100 generated suites):

| Metric | Before (sequential) | Phase 1 initial batching (cold / warm) |
|---|---:|---:|
| Wall time (100 suites) | 115.4101 s | 9.9001 s / 2.7597 s |
| Distinct Godot runner PIDs | 100 | 9 / 9 |
| Speedup vs baseline | 1x | ~11.66x / ~41.82x |

Phase 1 reproduction command:

```powershell
$env:GD_TOOLS_RUN_BENCHMARK='1'; $env:GD_TOOLS_BENCHMARK_SUITES='100'; pytest tests/performance/test_native_batching_benchmark.py -s -q --no-cov
```

## Phase 6 final measurements

### 1. Multi-suite batching (100 suites)

Fixture: 100 generated headless unit suites in a copy of
`tests/fixtures/projects/native_test_project`, with the native test addon and
`coverage_core.gd`. Default batching packs 12 suites per work item in
deterministic discovery order; on 20 CPUs that yields 9 worker processes
(`min(cpu_count, ceil(100 / 12))`). The benchmark runs `gd-tools test`
twice: `cold` fills the import/preflight caches, `warm` measures steady state.
Observed Godot PIDs are sampled every 0.03 s.

| Metric | Phase 6 cold | Phase 6 warm | Target | Result |
|---|---:|---:|---|---|
| Wall time | 10.5808 s | 2.7424 s | 1.5-3 s warm | **Met** (warm) |
| Godot runner PIDs | 9 | 9 | &lt; 100 | Met |
| Speedup vs 115.4101 s baseline | 10.91x | 42.08x | >= 20x | **Warm met; cold gap** |

Honest note: the warm steady-state run meets the >=20x target at 42.08x and
sits inside the 1.5-3 s target. The cold run is ~10.9x, below 20x, because it
includes the one-time import/preflight cache population; Phase 1 recorded
cold ~11.66x and warm ~41.82x, so the cold gap is unchanged in nature. Both
runs complete with 9 observed worker PIDs rather than 100.

Reproduction command:

```powershell
$env:GD_TOOLS_RUN_BENCHMARK='1'; $env:GD_TOOLS_BENCHMARK_SUITES='100'; pytest tests/performance/test_native_batching_benchmark.py -s -q --no-cov
```

### 2. Import cache and edit-test import stage (6 suites)

Fixture: 6 generated suites plus synthetic project files. Fast-stat fixture:
66 files total = `project.godot`, `src/player.gd`, and 64 PNG assets of
2 MiB each (134,217,728 asset bytes / 128 MiB). `test_import_cache_speedup`
uses 1 cold run + 3 warm runs and asserts only deterministic cache hits;
`test_fast_stat_index_skips_hashing` takes 3 cold and 6 warm sampled calls;
`test_edit_test_import_stage_pipeline` exercises cold, warm, body/comment edit,
declaration edit, settled warm, and `--no-cache` stages. The cold timings
include full CLI/test-run overhead, not only import hashing.

| Benchmark / stage | Before (cold / hash miss) | After (warm / cache hit) | Speedup | Target | Result |
|---|---:|---:|---:|---|---|
| Fast-stat index (66 files, 128 MiB assets) | 0.159524 s median (66 digest calls) | 0.003295 s median (0 digest calls) | **48.42x** | 10x-50x | **Met** (upper end) |
| CLI import cache, 6 suites | 5.206077 s | 1.495321 s median | 3.48x | 10x-50x | **Gap** |
| Edit-test pipeline cold -> warm | 5.954658 s | 1.292917 s | 4.61x | 10x-50x | **Gap** (end-to-end) |
| Body/comment edit (declaration projection hit) | 5.954658 s (cold) | 1.870174 s | 3.18x vs cold | 10x-50x | **Gap** (end-to-end) |
| Declaration edit (expected cache miss) | 5.954658 s (cold) | 3.932141 s | 1.51x vs cold | n/a | Correct miss |
| Settled run after edits | 5.954658 s (cold) | 1.130218 s | 5.27x vs cold | n/a | Hit |
| `--no-cache` bypass | 3.916631 s | n/a | warm is 3.03x faster than bypass | n/a | Bypass verified |

Deterministic checks passed: warm cache hits equal iterations; fast-stat warm
digest calls are 0 vs 66 cold; edit pipeline flags
`body_edit_import_hit=true`, `declaration_edit_import_miss=true`,
`no_cache_bypassed=true`. Honest note: the pure fast-stat index reaches 48.42x
(within the 10x-50x target), but end-to-end CLI/edit-test stages are 3.0-5.3x
because fixed Python startup, preflight, and Godot execution dominate a
6-suite run. The >=10x end-to-end import-stage target is not met on this
fixture; the earlier Phase 2 run showed the same shape (fast-stat ~22.5x;
CLI cold 7.337 s vs warm 1.911 s ~3.84x).

Reproduction command:

```powershell
$env:GD_TOOLS_RUN_BENCHMARK='1'; pytest tests/performance/test_native_import_cache_benchmark.py -s -q --no-cov
```

### 3. Coverage instrumentation startup / edit-test stage (14 suites)

Benchmarks: Python coverage-plan instrumentation cache (40 files), native
activation cached vs live, and a 14-suite edit-test coverage pipeline. Timing
is evidence only in these tests; cache-hit flags and hit counts are the
deterministic assertions.

| Benchmark | Cold / live | Warm / cached | Ratio | Target | Result |
|---|---:|---:|---:|---|---|
| Python instrumentation cache (40 files) | 0.004878 s (cold_hit=false) | 0.006018 s (warm_hit=true) | 0.81x | 10x-50x | **No reliable speedup** (warm measured slower; timer noise) |
| Native activation | 2,027,551 us median / 2.2165 s wall (live hits 40) | 1,981,610 us median / 2.2130 s wall (cached hits 40) | 1.02x | 10x-50x | **Gap** |
| Coverage edit stage (14 suites) | 4.8944 s cold; 4.6845 s `--no-cache` bypass | 1.4324 s warm; 1.5276 s edit; 1.6719 s settled | 3.42x warm/cold; 3.27x warm vs bypass | 10x-50x | **Gap** (end-to-end) |

Deterministic checks passed: `cold_hit=false`/`warm_hit=true`, cached native
activation reports 40 cache hits vs live 40 live activations, and the edit
stage records
`warm_cache_hit=true`, `edit_cache_hit=false`, `settled_cache_hit=true`,
`bypass_cache_hit=false`, `bypass_cache_miss=true`. Honest note: the earlier
Phase 3 run recorded Python cache 0.015202 s -> 0.009697 s (1.57x) and the
same native activation ~1.05x; the current rerun shows Python 0.81x due to
sub-10 ms timer noise and native activation ~1.02x. End-to-end coverage
startup is 3.4x, not the 10x lower bound; Godot activation and suite run time
mask the cache savings. This target gap is accepted and recorded rather than
papered over.

Reproduction command:

```powershell
$env:GD_TOOLS_RUN_BENCHMARK='1'; pytest tests/unit/test_native_coverage_cache.py::test_benchmark_instrumentation_cache_hit_vs_rebuild tests/integration/test_coverage_instrumentation_parses.py::test_benchmark_native_activation_cached_vs_live tests/integration/test_coverage_instrumentation_parses.py::test_benchmark_edit_test_coverage_stage --no-cov -q -s
```

### 4. Coverage hot paths (instrumented tight loops)

Fixture: synthetic 758-line source with 36 functions and 12 statements each,
936 plan points. Hit loop records 100,000 hits across 1,000 lines; hit timing
is the median of 5 rounds. Instrumentation timing is the median of 3 rounds.
Output parity against the embedded legacy reference is asserted; speedups are
evidence only (the `> 1.0` timing assertions were removed in Phase 6 hardening).

| Operation | Legacy median | New median | Speedup | Target | Result |
|---|---:|---:|---:|---|---|
| Hit-loop (flat `PackedInt64Array` vs nested dictionaries) | 35,144.0 us | 25,630.0 us | **1.37x** | >= 5x (5x-15x) | **Gap** (below 5x) |
| Instrumentation (precomputed offsets + linear builder) | 51,793.0 us | 8,716.0 us | **5.94x** | >= 5x (5x-15x) | **Met** |

Honest note: the injection path meets the >=5x target at 5.94x (Phase 4:
5.83x), but the tight hit loop remains at 1.37x (Phase 4: 1.40x), far below
>=5x. The flat-array layout reduces per-hit overhead but the loop is still
dominated by Godot/GDScript call overhead in this probe; the gap is
documented in `verification/phase-6.md` rather than hidden by a timing gate.
The deterministic parity checks (`new_matches`, `legacy_matches`,
`plan_points > 0`) pass.

Reproduction command:

```powershell
pytest tests/performance/test_coverage_hot_paths_benchmark.py -s -q --no-cov
```

### 5. Runner stall benchmark (200 tests, one suite)

Fixture: one generated suite with 200 synchronous tests (override with
`GD_TOOLS_BENCHMARK_STALL_TESTS`), runner invoked directly with manifest
`protocol_version: 4` and `GD_TOOLS_NATIVE_{MANIFEST,RESULT,EVENTS}`. The test
asserts the exact 402-event sequence, `passed` status, and 200 results; timing
is evidence only.

| Metric | Phase 6 | Phase 5 reference |
|---|---:|---:|
| Wall time | 1.130441 s | 1.101188 s |
| Events | 402 (1 `run_started`, 200 x 2 test events, 1 `run_finished`) | 402 |
| Time per test | 5,652.2 us | 5,505.9 us |
| Throughput | 176.9 tests/s | 181.6 tests/s |

The single open NDJSON handle and conditional frame waits keep per-test event
overhead to ~5.65 ms; the ~2.6% difference from Phase 5 is ordinary run-to-run
variance and is not gated.

Reproduction command:

```powershell
$env:GD_TOOLS_RUN_BENCHMARK='1'; $env:CI='true'; pytest tests/performance/test_runner_stall_benchmark.py --no-cov -q -s
```

## Target scorecard

| RM-26 / NFR-1 target | Measured | Status |
|---|---|---|
| >=20x multi-suite startup vs sequential baseline | Warm 42.08x (2.7424 s, 9 PIDs); cold 10.91x | **Met on warm; cold gap recorded** |
| 100-suite absolute target ~1.5-3 s | warm 2.7424 s | **Met** |
| >=10x-50x import-stage improvement | Fast-stat index 48.42x; end-to-end CLI/edit stages 3.0-5.3x | **Met in index lane; end-to-end gap recorded** |
| >=10x coverage startup/edit-test | End-to-end coverage edit 3.42x; native activation cache 1.02x; Python cache 0.81x (noise) | **Gap recorded** |
| >=5x-15x instrumented tight loops | Instrumentation injection 5.94x; hit loop 1.37x | **Injection met; hit-loop gap recorded** |
| No wall-clock CI failure gate | Benchmarks opt-in or evidence-only; deterministic asserts only | **Met** |

## Methodology and CI policy

- Every benchmark uses deterministic, generated fixtures under `tmp_path` or a
  copied fixture project and reports metrics through pytest output; no
  threshold on wall-clock time can fail a normal CI run.
- Timing assertions were removed from the Phase 6 performance tests and from
  the two opt-in coverage benchmark tests that failed under load solely on
  timing comparisons (see `phase-6.md` Deviations). Deterministic assertions
  retained: output parity, cache-hit booleans/counts, digest-call counts,
  fast-stat key equality, and NDJSON event sequence/status/result count.
- Opt-in performance tests require `GD_TOOLS_RUN_BENCHMARK=1` (the hot-path
  parity benchmark runs directly and is marked `slow`). Full benchmark run
  commands are listed above; the full verification suite runs without
  `GD_TOOLS_RUN_BENCHMARK` so wall-clock benchmarks never gate CI.
- Recorded variance is expected: sub-10 ms Python instrumentation timings and
  Godot activation medians can move by tens of percent between runs; the
  conclusions above compare current Phase 6 evidence with the Phase 1-5
  references recorded in `verification/phase-{1..5}.md`.
