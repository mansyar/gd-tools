# Phase 1 Baseline Benchmarks

- **Track:** `20261222-lint-format-coverage-hot-paths`
- **Phase:** 1 — Capture baseline, cache tool versions, SQLite WAL cache stores, and check-mode safety skip
- **Date:** 2026-12-22
- **Branch:** `refactor/20261222-lint-format-coverage-hot-paths`
- **Phase base commit:** `894de26e16ae5d09dce8941e4e744a53989c176a`
- **State measured:** unmodified phase base working tree (before any source edits)
- **Covers:** FR-7 (baseline timings)

## Environment

| Item | Value |
| --- | --- |
| OS | Windows-11-10.0.26300-SP0 |
| Logical CPUs | 20 |
| Python | 3.13.5 (`C:\Users\Ansyar\AppData\Local\Programs\Python\Python313\python.exe`) |
| gd-tools | 1.0.0, imported from this checkout's `src/` via `PYTHONPATH=src` and `python -m gd_tools` |
| gdtoolkit | 4.8.0 |
| Godot | `4.8.stable.official.6b1d9928d` |
| Test/lint tooling | ruff 0.15.21, black (project config), pytest |

`gd-tools` is invoked as `PYTHONPATH=src python -m gd_tools` from the repo
root so every run uses the checkout under test (the global console script
installs a separate copy of `gd_tools` in `site-packages`).

## Fixtures

Both fixtures are created fresh under the gitignored benchmark workspace
`.conductor/evidence/bench/` by the harness; generated `.gd-tools/` artifacts
live only inside those fixture copies, never in tracked source trees.

| Fixture | Contents | Files | Lines |
| --- | --- | --- | --- |
| `bundled` | The 14 bundled addon `.gd` files from `src/**/*.gd`, copied flat into `scripts/` (flat so the default `addons` exclude does not skip them) plus an empty `project.godot` | 14 | 9,621 |
| `synthetic100` | 100 generated `scripts/script_NNN.gd` files matching `tests/performance/test_warm_cache_benchmark.py` (`extends Node` + one `compute` function) plus an empty `project.godot` | 100 | 800 |
| `bundled-dirty` | `bundled` files mutated for a dirty `format --check` run (non-empty lines get trailing spaces, a valid change that `gdformat` normalizes) | 14 | 9,621 |
| `synthetic100-dirty` | `synthetic100` files written in unformatted style (missing blank lines around `func`) so `gdformat` changes every file | 100 | 600 |
| `bundled-clean` | `bundled` formatted with `gdformat` at `max_line_length=100` so every file is already clean | 14 | 9,621 |
| `synthetic100-clean` | `synthetic100` formatted with `gdformat` at `max_line_length=100` so every file is already clean | 100 | 800 |

## Harness and commands

Harness: `.conductor/evidence/bench/harness.py` (gitignored artifact, not
committed). It recreates each fixture fresh per scenario, clears `.gd-tools/`
for cold measurements, warms once before warm measurements, runs each
scenario 3 timed iterations, and records raw wall timings in milliseconds,
median, minimum, file counts, exit codes, and trimmed command output.

Run:

```powershell
$env:PYTHONPATH="src"
python .conductor/evidence/bench/harness.py
```

Underlying commands timed by the harness (all with
`cwd=<fixture dir>`, `PYTHONPATH=<repo>/src`, `--project <fixture dir>`):

| Scenario | Command / call | Cache state |
| --- | --- | --- |
| Cold lint (`bundled`, `synthetic100`) | `python -m gd_tools -q --project <fixture> lint` | `.gd-tools/cache` removed before each iteration |
| Warm lint (`bundled`, `synthetic100`) | `python -m gd_tools -q --project <fixture> lint` | warmed once, then measured with cache intact |
| Dirty/cold format check (`bundled-dirty`, `synthetic100-dirty`) | `python -m gd_tools -q --project <fixture> format --check` | `.gd-tools/cache` removed before each iteration; every file differs from `gdformat` output |
| Clean/cold format check (`bundled-clean`, `synthetic100-clean`) | `python -m gd_tools -q --project <fixture> format --check` | `.gd-tools/cache` removed before each iteration; every file is already clean |
| Clean/warm format check (`bundled-clean`, `synthetic100-clean`) | `python -m gd_tools -q --project <fixture> format --check` | warmed once, then measured with cache intact |
| Cold `check` (`bundled`, `synthetic100`) | `python -m gd_tools -q --project <fixture> check --skip-test` | `.gd-tools/cache` removed before each iteration |
| Warm `check` (`bundled`, `synthetic100`) | `python -m gd_tools -q --project <fixture> check --skip-test` | warmed once, then measured with cache intact |
| Coverage plan generation (`bundled`, `synthetic100`) | In-process `generate_plan_cached(root, cache_path=<fixture>/.gd-tools/coverage/plan.json)` + `write_plan_json`, timed with `time.perf_counter()` in a fresh Python process (`PYTHONPATH=src`), cold sidecar removed before each iteration | cold (no `plan.json`/`plan.meta.json`) |
| Warm coverage plan generation (`bundled`, `synthetic100`) | Same call with intact `plan.json`/`plan.meta.json` | warm |
| Coverage reporting (`bundled`, `synthetic100`) | Prebuilt `plan.json` + synthetic all-covered `coverage.json`; `python -m gd_tools -q --project <fixture> coverage report --report-format text --output-dir .gd-tools/coverage` | cold process each iteration |

Notes:

- `check` runs with `--skip-test` because neither fixture is a Godot test
  suite; the format and lint stages still run in full and populate the same
  caches the default `check` command uses.
- Coverage plan JSON/coverage data are produced once by the harness before the
  coverage-reporting timing so that the reporting stage is measured in
  isolation.
- Environment overrides (`GD_TOOLS_RUN_BENCHMARK`, etc.) are not required for
  this harness.

## Baseline results (pre-change, `894de26e`)

Captured on the unmodified phase base tree with the harness above on
2026-12-22. All timings are wall-clock milliseconds (3 timed iterations;
`raw` lists each iteration in order).

### Fixture sizes at capture

| Fixture | Files | Lines |
| --- | --- | --- |
| `bundled` | 14 | 9,621 |
| `bundled-dirty` | 14 | 9,621 |
| `bundled-clean` | 14 | 9,375 |
| `synthetic100` | 100 | 800 |
| `synthetic100-dirty` | 100 | 600 |
| `synthetic100-clean` | 100 | 800 |

### Lint

| Scenario | Fixture | Raw (ms) | Median (ms) | Min (ms) | Exit | Summary |
| --- | --- | --- | --- | --- | --- | --- |
| Cold lint | `bundled` | 5800.9, 6611.4, 5196.9 | 5800.9 | 5196.9 | 1 | 29 lint errors, 14 files checked |
| Warm lint | `bundled` | 1497.3, 1262.3, 1323.1 | 1323.1 | 1262.3 | 1 | 29 lint errors, 14 files checked; warm-up exit 1 |
| Cold lint | `synthetic100` | 1184.6, 1343.2, 991.3 | 1184.6 | 991.3 | 0 | No lint issues, 100 files |
| Warm lint | `synthetic100` | 641.0, 569.6, 589.4 | 589.4 | 569.6 | 0 | No lint issues, 100 files; warm-up exit 0 |

### Format

| Scenario | Fixture | Raw (ms) | Median (ms) | Min (ms) | Exit | Summary |
| --- | --- | --- | --- | --- | --- | --- |
| Dirty/cold `format --check` | `bundled-dirty` | 6761.8, 6274.8, 6171.8 | 6274.8 | 6171.8 | 1 | 14 files need formatting (every file) |
| Dirty/cold `format --check` | `synthetic100-dirty` | 1503.3, 1643.9, 1545.3 | 1545.3 | 1503.3 | 1 | 100 files need formatting (every file) |
| Clean/cold `format --check` | `bundled-clean` | 5335.5, 4514.7, 4454.2 | 4514.7 | 4454.2 | 0 | All 14 files formatted |
| Clean/warm `format --check` | `bundled-clean` | 1410.4, 1141.5, 1132.0 | 1141.5 | 1132.0 | 0 | All 14 files formatted; warm-up exit 0 |
| Clean/cold `format --check` | `synthetic100-clean` | 858.1, 893.7, 962.4 | 893.7 | 858.1 | 0 | All 100 files formatted |
| Clean/warm `format --check` | `synthetic100-clean` | 680.7, 606.9, 636.1 | 636.1 | 606.9 | 0 | All 100 files formatted; warm-up exit 0 |

### `gd-tools check --skip-test`

| Scenario | Fixture | Raw (ms) | Median (ms) | Min (ms) | Exit | Summary |
| --- | --- | --- | --- | --- | --- | --- |
| Cold `check` | `bundled` | 14002.4, 14895.4, 16304.4 | 14895.4 | 14002.4 | 1 | format failed (11 files), lint failed (29 errors) |
| Warm `check` | `bundled` | 13541.0, 14628.3, 17548.7 | 14628.3 | 13541.0 | 1 | format failed, lint failed; warm-up exit 1 |
| Cold `check` | `synthetic100` | 2339.6, 3201.8, 2876.6 | 2876.6 | 2339.6 | 1 | format failed (100 files), lint passed |
| Warm `check` | `synthetic100` | 1597.5, 1816.9, 2068.5 | 1816.9 | 1597.5 | 1 | format failed, lint passed; warm-up exit 1 |

### Coverage plan generation

In-process `generate_plan_cached` + `write_plan_json` timing (fresh
interpreter); `wall` is total subprocess wall time including interpreter
startup.

| Scenario | Fixture | In-process raw (ms) | Median (ms) | Subprocess wall median (ms) | Cache hits | Plan files |
| --- | --- | --- | --- | --- | --- | --- |
| Cold plan generation | `bundled` | 3384.3, 2788.1, 2197.2 | 2788.1 | 3920.4 | none (reason: `cache file missing`) | 14 |
| Warm plan generation | `bundled` | 142.1, 65.3, 64.7 | 65.3 | 1102.8 | 3/3 (`14 files unchanged`) | 14 |
| Cold plan generation | `synthetic100` | 516.0, 527.8, 582.2 | 527.8 | 1307.7 | none (reason: `cache file missing`) | 100 |
| Warm plan generation | `synthetic100` | 64.2, 52.8, 30.0 | 52.8 | 751.9 | 3/3 (`100 files unchanged`) | 100 |

### Coverage reporting

Prebuilt `plan.json` + all-covered `coverage.json`;
`python -m gd_tools -q --project <fixture> coverage report --report-format text --output-dir .gd-tools/coverage`.

| Scenario | Fixture | Raw (ms) | Median (ms) | Min (ms) | Exit |
| --- | --- | --- | --- | --- | --- |
| Coverage report | `bundled` | 994.7, 897.7, 686.5 | 897.7 | 686.5 | 0 |
| Coverage report | `synthetic100` | 618.6, 540.4, 662.3 | 618.6 | 540.4 | 0 |

### Baseline observations relevant to Phase 1

- Warm lint on 100 unchanged files still costs ~589 ms and on the 14 bundled
  files ~1,323 ms, which is dominated by per-file JSON cache reads plus the
  uncached `_tool_versions()` metadata lookups in the workers.
- Warm clean `format --check` costs ~636 ms (100 files) and ~1,142 ms (14
  bundled files) for the same per-file JSON cache reason.
- Dirty/cold `format --check` pays for formatting every file and (on the
  current base) the safety validation of each changed result; this is the
  benchmark FR-3 targets.
- Coverage plan generation is already ~53–65 ms warm but subprocess startup
  adds ~0.7–1.1 s; coverage reporting is ~0.5–0.9 s per run.
- Exit codes of 1 in lint/format/check scenarios are expected fixture content
  outcomes (the bundled addons exceed the default `max-file-lines` rule and
  11 bundled files are not gdformat-canonical; the synthetic fixtures use
  spaces, which `gdformat` rewrites to tabs). Timings are still complete.

## Post-change results (Phase 4 final branch)

- **Date:** 2026-12-22
- **Branch:** `refactor/20261222-lint-format-coverage-hot-paths`
- **State measured:** final Phase 4 source state on top of `0f3004cd`
  (Phases 1–4 applied; includes SQLite WAL caches, cached tool versions,
  process workers, coverage deduplication, shared check discovery, and
  overlap of the check test stage with format+lint when `--fail-fast` is off)
- **Covers:** FR-7, AC-7

### Environment and harness parity

Same environment as the Phase 1 baseline: Windows-11-10.0.26300-SP0, 20
logical CPUs, Python 3.13.5, gd-tools 1.0.0 via `PYTHONPATH=src` +
`python -m gd_tools`, gdtoolkit 4.8.0, Godot
`4.8.stable.official.6b1d9928d`, ruff 0.15.21, black, pytest. Fixture sizes
were identical to the baseline table above (14 / 9,621 lines bundled; 14 /
9,375 lines bundled-clean; 100 / 800 lines synthetic100; 100 / 600 lines
synthetic100-dirty). The same `.conductor/evidence/bench/harness.py` was run
with `$env:PYTHONPATH="src"; python .conductor/evidence/bench/harness.py`
(3 timed iterations per scenario, fresh fixtures, cold caches cleared).

One harness-driver-only adjustment was required for Windows `spawn`:
`.conductor/evidence/bench/plan_bench.py` (gitignored artifact) gained an
`if __name__ == "__main__":` guard so its in-process call to
`generate_plan_cached` can spawn `ProcessPoolExecutor` workers without the
spawned children re-executing the top-level script. The timed operation,
arguments, interpreter, and environment are unchanged from the baseline.

### Post-change raw timings

| Scenario | Fixture | Raw (ms) | Median (ms) | Min (ms) | Exit |
| --- | --- | --- | --- | --- | --- |
| Cold lint | `bundled` | 2429.6, 2262.2, 2164.2 | 2262.2 | 2164.2 | 1 |
| Warm lint | `bundled` | 503.0, 520.2, 511.5 | 511.5 | 503.0 | 1 |
| Cold lint | `synthetic100` | 1811.7, 1805.8, 1787.2 | 1805.8 | 1787.2 | 0 |
| Warm lint | `synthetic100` | 518.9, 611.9, 502.3 | 518.9 | 502.3 | 0 |
| Dirty/cold `format --check` | `bundled-dirty` | 2095.3, 2133.5, 2173.9 | 2133.5 | 2095.3 | 1 |
| Dirty/cold `format --check` | `synthetic100-dirty` | 1661.2, 1718.8, 1651.6 | 1661.2 | 1651.6 | 1 |
| Clean/cold `format --check` | `bundled-clean` | 2276.3, 2343.5, 2132.0 | 2276.3 | 2132.0 | 0 |
| Clean/warm `format --check` | `bundled-clean` | 487.6, 487.1, 452.0 | 487.1 | 452.0 | 0 |
| Clean/cold `format --check` | `synthetic100-clean` | 2104.2, 1823.0, 1869.5 | 1869.5 | 1823.0 | 0 |
| Clean/warm `format --check` | `synthetic100-clean` | 511.0, 491.2, 498.6 | 498.6 | 491.2 | 0 |
| Cold `check --skip-test` | `bundled` | 3785.8, 3793.7, 3926.8 | 3793.7 | 3785.8 | 1 |
| Warm `check --skip-test` | `bundled` | 2107.3, 2068.8, 2129.8 | 2107.3 | 2068.8 | 1 |
| Cold `check --skip-test` | `synthetic100` | 3019.4, 3204.9, 2999.7 | 3019.4 | 2999.7 | 1 |
| Warm `check --skip-test` | `synthetic100` | 1674.5, 1733.3, 1706.4 | 1706.4 | 1674.5 | 1 |
| Cold plan generation | `bundled` | 1381.7, 1481.4, 1474.9 | 1474.9 | 1381.7 | 0 |
| Warm plan generation | `bundled` | 39.5, 25.3, 23.7 | 25.3 | 23.7 | 0 |
| Cold plan generation | `synthetic100` | 1080.2, 1061.2, 1124.0 | 1080.2 | 1061.2 | 0 |
| Warm plan generation | `synthetic100` | 41.2, 22.3, 22.6 | 22.6 | 22.3 | 0 |
| Coverage report | `bundled` | 473.2, 462.2, 461.9 | 462.2 | 461.9 | 0 |
| Coverage report | `synthetic100` | 533.7, 481.2, 485.9 | 485.9 | 481.2 | 0 |

Plan-generation subprocess wall medians: cold `bundled` 1915.5 ms, warm
`bundled` 450.0 ms, cold `synthetic100` 1508.6 ms, warm `synthetic100`
525.2 ms. Cache hits were `false`/`cache file missing` for every cold run and
`true` with `14 files unchanged` / `100 files unchanged` for every warm run.

### Before/after comparison

Speedup = baseline median / post-change median; values below 1.00x indicate a
slowdown.

| Scenario | Fixture | Baseline median (ms) | Post median (ms) | Delta (ms) | Speedup | Target | Target status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Cold lint | `bundled` | 5800.9 | 2262.2 | -3538.7 | 2.56x | 6x–12x | shortfall |
| Warm lint | `bundled` | 1323.1 | 511.5 | -811.6 | 2.59x | 3x–10x | shortfall |
| Cold lint | `synthetic100` | 1184.6 | 1805.8 | +621.2 | 0.66x (slower) | 6x–12x | shortfall/regression |
| Warm lint | `synthetic100` | 589.4 | 518.9 | -70.5 | 1.14x | 3x–10x | shortfall |
| Dirty/cold `format --check` | `bundled-dirty` | 6274.8 | 2133.5 | -4141.3 | 2.94x | ~2.4x | met |
| Dirty/cold `format --check` | `synthetic100-dirty` | 1545.3 | 1661.2 | +115.9 | 0.93x (slower) | ~2.4x | shortfall/regression |
| Clean/cold `format --check` | `bundled-clean` | 4514.7 | 2276.3 | -2238.4 | 1.98x | 6x–12x | shortfall |
| Clean/warm `format --check` | `bundled-clean` | 1141.5 | 487.1 | -654.4 | 2.34x | 3x–10x | shortfall |
| Clean/cold `format --check` | `synthetic100-clean` | 893.7 | 1869.5 | +975.8 | 0.48x (slower) | 6x–12x | shortfall/regression |
| Clean/warm `format --check` | `synthetic100-clean` | 636.1 | 498.6 | -137.5 | 1.28x | 3x–10x | shortfall |
| Cold `check --skip-test` | `bundled` | 14895.4 | 3793.7 | -11101.7 | 3.93x | 2x–3x | met |
| Warm `check --skip-test` | `bundled` | 14628.3 | 2107.3 | -12521.0 | 6.94x | 2x–3x | met |
| Cold `check --skip-test` | `synthetic100` | 2876.6 | 3019.4 | +142.8 | 0.95x (slower) | 2x–3x | shortfall/regression |
| Warm `check --skip-test` | `synthetic100` | 1816.9 | 1706.4 | -110.5 | 1.06x | 2x–3x | shortfall |
| Cold plan generation | `bundled` | 2788.1 | 1474.9 | -1313.2 | 1.89x | 6x–12x | shortfall |
| Warm plan generation | `bundled` | 65.3 | 25.3 | -40.0 | 2.58x | 3x–10x | shortfall |
| Cold plan generation | `synthetic100` | 527.8 | 1080.2 | +552.4 | 0.49x (slower) | 6x–12x | shortfall/regression |
| Warm plan generation | `synthetic100` | 52.8 | 22.6 | -30.2 | 2.34x | 3x–10x | shortfall |
| Coverage report | `bundled` | 897.7 | 462.2 | -435.5 | 1.94x | 2x–3x | shortfall (near target) |
| Coverage report | `synthetic100` | 618.6 | 485.9 | -132.7 | 1.27x | 2x–3x | shortfall |

### Target assessment and shortfall explanation

- **Warm caches (3x–10x target):** warm lint/format/plan runs are 2.3x–2.6x
  faster on the bundled fixture and 1.1x–2.3x on the 100-file synthetic
  fixture. SQLite WAL lookups and cached tool versions removed the dominant
  per-file JSON/cache-metadata costs, but remaining per-run process startup
  and in-process file reads keep these below 3x, especially on `synthetic100`
  where the warm absolute time is already ~0.5 s (mostly interpreter/CLI
  startup).
- **Dirty `format --check` (~2.4x target):** met on `bundled-dirty` at 2.94x;
  shortfall on `synthetic100-dirty` at 0.93x because 100 tiny files are
  dominated by process-pool startup.
- **Cold lint/format/coverage plan generation (6x–12x target):** shortfall on
  every fixture. On the 14 large bundled files the measured gains are
  2.0x–2.6x; on 100 tiny synthetic files the `ProcessPoolExecutor` spawn
  overhead on Windows (one fresh interpreter per worker) exceeds the small
  per-file parse/lint/format work, producing 0.48x–0.66x regressions. This is
  the NFR-1 process-spawn tradeoff for small inputs, amplified here because
  the synthetic fixture has many files with almost no content. Raising the
  process-pool threshold would require tuning beyond the Phase 2/3 contract
  (`jobs > 1` and >=4 pending files); no threshold change was made in Phase 4.
- **`check` and coverage reporting (2x–3x target):** `check` exceeds the target
  on the bundled fixture (3.93x cold, 6.94x warm) thanks to shared discovery
  and cache wins; the synthetic fixture is 0.95x cold / 1.06x warm because
  format/lint cold work is dominated by process spawn and the `--skip-test`
  benchmark does not exercise the new test-stage overlap. Coverage reporting
  is 1.94x on bundled and 1.27x on synthetic, just under 2x.
- **NFR-1 small inputs:** the `<4` uncached-file path and `jobs == 1` run
  in-process with no process-spawn overhead (covered by unit tests); the
  synthetic100 regressions are a 100-file case that exceeds the threshold and
  are recorded above rather than attributed to small-input overhead.
- **Test-stage overlap:** the benchmark fixtures are not Godot test suites, so
  the timed `check` runs use `--skip-test` and measure shared discovery plus
  the cache/format/lint path; overlap of test with format+lint is covered by
  unit/integration tests with barriers rather than wall-clock benchmark data.
- **Correctness:** exit codes and outputs matched the baseline expectations for
  every fixture (lint bundled 29 errors; dirty format fixtures report all
  files needing formatting; clean scenarios exit 0; matching non-dirty format
  baseline behavior; consistent cache hit reports).

## Post-completion rework: ProcessPoolExecutor work threshold (2026-12-22)

- **Covers:** FR-4, NFR-1, AC-4, AC-7; addresses tower rework request on
  PR #76 for the synthetic100 cold regressions in the table above.
- **Change:** lint, format, and plan parsing now spawn process workers only
  when `jobs > 1`, at least 4 files need work, and aggregate pending source
  size reaches 32 KiB. The bundled fixture (14 files, ~343 KiB) still uses
  workers; the 100-file synthetic fixture (~15 KiB total) stays in-process
  and avoids Windows spawn/IPC overhead. Cache writes remain in the parent
  with unchanged discovery-order parity.

### Environment and harness parity

Same machine and interpreter as the previous run: Windows-11-10.0.26300-SP0,
20 logical CPUs, Python 3.13.5, gdtoolkit 4.8.0, Godot
`4.8.stable.official.6b1d9928d`, ruff 0.15.21, black, pytest. Fixtures and
harness were unchanged from the baseline/previous post-change runs; the
fresh run used `python .conductor/evidence/bench/harness.py` from the repo
root with 3 timed iterations per scenario and cold caches cleared. Previous
post-change results were saved to
`.conductor/evidence/bench/results-pre-rework.json` before the rerun.

### Rework raw timings

| Scenario | Fixture | Raw (ms) | Median (ms) | Min (ms) | Exit |
| --- | --- | --- | --- | --- | --- |
| Cold lint | `bundled` | 2134.7, 2137.9, 2226.6 | 2137.9 | 2134.7 | 1 |
| Warm lint | `bundled` | 508.3, 486.7, 509.4 | 508.3 | 486.7 | 1 |
| Cold lint | `synthetic100` | 1131.1, 1034.1, 981.5 | 1034.1 | 981.5 | 0 |
| Warm lint | `synthetic100` | 554.0, 547.5, 511.2 | 547.5 | 511.2 | 0 |
| Dirty/cold `format --check` | `bundled-dirty` | 2054.1, 2084.8, 2134.5 | 2084.8 | 2054.1 | 1 |
| Dirty/cold `format --check` | `synthetic100-dirty` | 922.3, 823.6, 874.5 | 874.5 | 823.6 | 1 |
| Clean/cold `format --check` | `bundled-clean` | 2102.5, 2264.3, 2159.2 | 2159.2 | 2102.5 | 0 |
| Clean/warm `format --check` | `bundled-clean` | 477.9, 467.9, 483.2 | 477.9 | 467.9 | 0 |
| Clean/cold `format --check` | `synthetic100-clean` | 950.6, 849.8, 862.5 | 862.5 | 849.8 | 0 |
| Clean/warm `format --check` | `synthetic100-clean` | 464.0, 500.4, 517.1 | 500.4 | 464.0 | 0 |
| Cold `check --skip-test` | `bundled` | 3682.0, 3899.5, 3717.8 | 3717.8 | 3682.0 | 1 |
| Warm `check --skip-test` | `bundled` | 2131.5, 2102.5, 2083.0 | 2102.5 | 2083.0 | 1 |
| Cold `check --skip-test` | `synthetic100` | 1062.0, 1037.4, 1039.0 | 1039.0 | 1037.4 | 1 |
| Warm `check --skip-test` | `synthetic100` | 786.2, 777.7, 804.6 | 786.2 | 777.7 | 1 |
| Cold plan generation | `bundled` | 1359.1, 1433.9, 1560.4 | 1433.9 | 1359.1 | 0 |
| Warm plan generation | `bundled` | 54.1, 32.4, 30.2 | 32.4 | 30.2 | 0 |
| Cold plan generation | `synthetic100` | 308.4, 320.8, 320.9 | 320.8 | 308.4 | 0 |
| Warm plan generation | `synthetic100` | 42.5, 22.7, 23.1 | 23.1 | 22.7 | 0 |
| Coverage report | `bundled` | 553.9, 515.2, 494.2 | 515.2 | 494.2 | 0 |
| Coverage report | `synthetic100` | 502.0, 508.3, 491.1 | 502.0 | 491.1 | 0 |

Plan-generation subprocess wall medians: cold `bundled` 1875.4 ms, warm
`bundled` 532.4 ms, cold `synthetic100` 757.5 ms, warm `synthetic100`
438.3 ms. Cache hits were `false` for every cold run and `true` for every
warm run (`14 files unchanged` / `100 files unchanged`).

### Rework before/after comparison

Baseline medians are from the Phase 1 baseline table above; rework medians are
from this fresh run. Speedup = baseline median / rework median.

| Scenario | Fixture | Baseline median (ms) | Previous post (ms) | Rework median (ms) | Speedup | Target | Target status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Cold lint | `bundled` | 5800.9 | 2262.2 | 2137.9 | 2.71x | 6x-12x | shortfall (gain preserved) |
| Warm lint | `bundled` | 1323.1 | 511.5 | 508.3 | 2.60x | 3x-10x | shortfall |
| Cold lint | `synthetic100` | 1184.6 | 1805.8 | 1034.1 | 1.15x | 6x-12x | no longer regressed; shortfall vs target |
| Warm lint | `synthetic100` | 589.4 | 518.9 | 547.5 | 1.08x | 3x-10x | shortfall |
| Dirty/cold `format --check` | `bundled-dirty` | 6274.8 | 2133.5 | 2084.8 | 3.01x | ~2.4x | met (gain preserved) |
| Dirty/cold `format --check` | `synthetic100-dirty` | 1545.3 | 1661.2 | 874.5 | 1.77x | ~2.4x | no longer regressed; shortfall vs target |
| Clean/cold `format --check` | `bundled-clean` | 4514.7 | 2276.3 | 2159.2 | 2.09x | 6x-12x | shortfall (gain preserved) |
| Clean/warm `format --check` | `bundled-clean` | 1141.5 | 487.1 | 477.9 | 2.39x | 3x-10x | shortfall |
| Clean/cold `format --check` | `synthetic100-clean` | 893.7 | 1869.5 | 862.5 | 1.04x | 6x-12x | no longer regressed; shortfall vs target |
| Clean/warm `format --check` | `synthetic100-clean` | 636.1 | 498.6 | 500.4 | 1.27x | 3x-10x | shortfall |
| Cold `check --skip-test` | `bundled` | 14895.4 | 3793.7 | 3717.8 | 4.01x | 2x-3x | met |
| Warm `check --skip-test` | `bundled` | 14628.3 | 2107.3 | 2102.5 | 6.96x | 2x-3x | met |
| Cold `check --skip-test` | `synthetic100` | 2876.6 | 3019.4 | 1039.0 | 2.77x | 2x-3x | met |
| Warm `check --skip-test` | `synthetic100` | 1816.9 | 1706.4 | 786.2 | 2.31x | 2x-3x | met |
| Cold plan generation | `bundled` | 2788.1 | 1474.9 | 1433.9 | 1.94x | 6x-12x | shortfall (gain preserved) |
| Warm plan generation | `bundled` | 65.3 | 25.3 | 32.4 | 2.02x | 3x-10x | shortfall (within noise of previous) |
| Cold plan generation | `synthetic100` | 527.8 | 1080.2 | 320.8 | 1.65x | 6x-12x | no longer regressed; shortfall vs target |
| Warm plan generation | `synthetic100` | 52.8 | 22.6 | 23.1 | 2.29x | 3x-10x | shortfall |
| Coverage report | `bundled` | 897.7 | 462.2 | 515.2 | 1.74x | 2x-3x | shortfall (near target) |
| Coverage report | `synthetic100` | 618.6 | 485.9 | 502.0 | 1.23x | 2x-3x | shortfall |

### Rework assessment

- **Synthetic100 regressions eliminated:** cold lint improved from 0.66x to
  1.15x, dirty format from 0.93x to 1.77x, clean cold format from 0.48x to
  1.04x, and cold plan from 0.49x to 1.65x vs baseline. Synthetic cold
  `check --skip-test` moved from 0.95x to 2.77x (target met) and warm from
  1.06x to 2.31x (target met).
- **Bundled gains preserved:** bundled medians remain within run-to-run noise
  of the previous post-change results and keep check targets met (4.01x
  cold / 6.96x warm), dirty format target met (3.01x), and the warm/cold
  lint/format/plan speedups recorded above.
- **Remaining shortfalls vs aspirational targets:** bundled warm caches stay
  at ~2x-2.6x (target 3x-10x), bundled cold lint/format/plan at 1.9x-2.7x
  (target 6x-12x), and synthetic warm/cold scenarios at 1.0x-2.3x where
  interpreter/CLI startup dominates; coverage reporting is 1.23x-1.74x.
  These are unchanged from the Phase 4 assessment and are not spawn-overhead
  regressions.
- **Threshold contract:** >=4 pending files is still required, plus `jobs > 1`
  and >=32 KiB aggregate pending source size; unit tests cover serial for
  `jobs == 1`, <4 files, and many-tiny-file batches, worker use for large
  batches, and warm hits skipping workers.
