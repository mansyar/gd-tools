# Phase 1 batching benchmarks

## Baseline (before production batching edits)

Measured with production code at commit `9b6093dc` (only the new opt-in
benchmark harness existed on top of that commit; no production source files
were changed yet).

### Environment and fixture

- Date: 2026-12-22
- Platform: Windows (win32), 20 logical CPUs (`os.cpu_count() == 20`)
- Python: 3.13.5
- Godot: `4.8.stable.official.6b1d9928d`
- Harness: `tests/performance/test_native_batching_benchmark.py`
- Fixture: deterministic synthetic project copied from
  `tests/fixtures/projects/native_test_project`, with `test/` replaced by
  **100** generated suite files (`bench_000_suite.gd` ... `bench_099_suite.gd`,
  classes `BatchBenchSuite000` ... `BatchBenchSuite099`). Each suite is a
  headless unit suite extending `GdToolsTest` with two passing synchronous
  tests (`test_alpha`, `test_beta`).
- Execution path measured: pre-change default `gd-tools --quiet test
  --no-exit-code` (sequential, one Godot process per suite).
- Process count method: wall-clock time around the CLI subprocess plus a
  30 ms poll of Godot runner processes for the fixture project
  (`gd_tools_test_runner.gd` in the command line, distinct PIDs observed).

### Command

```powershell
$env:GD_TOOLS_RUN_BENCHMARK='1'; $env:GD_TOOLS_BENCHMARK_SUITES='100'; pytest tests/performance/test_native_batching_benchmark.py -s -q --no-cov
```

### Raw baseline result

```text
batching benchmark: {"elapsed_seconds": 115.4101, "observed_godot_processes": 100, "suite_count": 100}
1 passed in 117.79s (0:01:57)
```

| Metric | Baseline value |
| --- | --- |
| Synthetic suites | 100 |
| Wall-clock time | 115.4101 s |
| Observed Godot runner processes | 100 |
| Processes per suite | 1 |

The pre-change sequential orchestrator launched one Godot process per suite,
so the measured 100 distinct runner PIDs match the 100 discovered suites.
(An initial system-wide `tasklist` poll without project/runner filtering
reported 115 unique `godot.exe` PIDs during the run because unrelated Godot
processes on the host were included; the filtered runner-only measurement is
the baseline figure recorded above.)

### Post-change result

Default batch size: `DEFAULT_BATCH_SIZE = 12`; with 100 headless unit suites
and 20 logical CPUs, worker count is
`K = min(20, ceil(100 / 12)) = 9` balanced worker processes (12 suites per
worker, last worker 4 suites).

Command (same harness):

```powershell
$env:GD_TOOLS_RUN_BENCHMARK='1'; $env:GD_TOOLS_BENCHMARK_SUITES='100'; pytest tests/performance/test_native_batching_benchmark.py -s -q --no-cov
```

The harness now measures two consecutive runs on the same fixture: `cold`
(the first CLI run, which also includes project import and preflight cache
population) and `warm` (steady-state batching with those caches populated).
Neither measurement is asserted, so there is no wall-clock CI gate.

Raw result:

```text
batching benchmark: {"elapsed_seconds": 9.9001, "observed_godot_processes": 9, "run": "cold", "suite_count": 100}
batching benchmark: {"elapsed_seconds": 2.7597, "observed_godot_processes": 9, "run": "warm", "suite_count": 100}
1 passed in 13.33s
```

| Metric | Baseline (sequential) | Post-change cold | Post-change warm |
| --- | --- | --- | --- |
| Synthetic suites | 100 | 100 | 100 |
| Wall-clock time | 115.4101 s | 9.9001 s | 2.7597 s |
| Observed Godot runner processes | 100 | 9 | 9 |
| Processes per suite | 1 | 0.09 | 0.09 |
| Speedup vs baseline | 1x | ~11.7x | ~41.8x |

The steady-state 100-suite run is 2.7597 s (42x faster than the recorded
115.4101 s baseline, and inside the 1.5-3 s NFR-1 target); Godot runner
startups drop from 100 to 9 (one per worker process). The cold run remains
~11.7x faster while also paying the one-time import/preflight cache fill on a
fresh project. Baselines are the pre-change sequential figures recorded above
before production edits; post-change figures were measured after the final
batching implementation and default batch-size tuning.
