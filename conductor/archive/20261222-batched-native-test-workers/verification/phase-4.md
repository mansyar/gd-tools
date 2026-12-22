# Phase 4 verification evidence

- Track: `20261222-batched-native-test-workers`
- Phase: 4 — Flat-array coverage hits and linear coverage source builder
- Date: 2026-12-22
- Branch: `feat/20261222-batched-native-test-workers`
- Base commit: `14f87f1a`
- Implementation commits: `b7ea33b8`, `933a55cd`
- Result: verified

## Task status

| Task | Status | Summary |
| --- | --- | --- |
| P4.T1 | Done | Hit storage in `coverage_core.gd`, `gd_tools_native_coverage.gd` and `coverage.gd` is now `Array[PackedInt64Array]` indexed by file id and line id. Added `CORE.seed_file()` so tracked-but-unhit files stay present (and serialize with empty hits) while empty file slots are skipped. `record_hit`, `_derive_short_hits`, `build_coverage_json` and both collectors' `hit()` functions operate on flat packed arrays with bounds checks, preserving exclusions and the v1 coverage JSON schema. Native/playtest/report parity is covered by existing cache probes plus new `test_native_and_playtest_coverage_outputs_match`; the tight-loop hit microbenchmark is part of the new performance test. |
| P4.T2 | Done | `coverage_core.gd` precomputes `line_offsets` (`_compute_line_offsets`, `_offset_from_offsets`) so operand spans and assert spans are resolved without repeated full-source splits. `_inject_trackers` collects per-insertion-index buckets in a `PackedStringArray[]` and assembles output linearly instead of calling `PackedStringArray.insert()` per tracker. `_wrap_spans` shares one `PackedStringArray` parts buffer via `_append_wrapped_spans` instead of quadratic `result +=` concatenation. Added `test_core_injection_matches_python_reference_and_exclusions`, which compares the real GDScript core against `instrument_source` across all 39 parser `CASES` (nested/multiline/ternary/lambda/continuation cases) plus synthetic `boolop_assert` (`and`/`or`/`assert`) and `exclusion_marker` (`# gd-tools: no cover`) sources; playtest fallback cases remain covered by the existing cache fallback tests. |
| P4.T3 | Done | Added `tests/performance/test_coverage_hot_paths_benchmark.py`, a real-Godot probe comparing the new flat hit table and linear instrumentation against embedded pre-Phase-4 algorithms while asserting output parity with `instrument_source`. Ran coverage report/format parity tests (`test_coverage_report_multi_format.py`, `test_coverage_cli_multi_format.py`, `test_native_coverage_cache.py`, `test_coverage_exclusions.py`). Benchmark results below are recorded honestly. |

## Commands

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| Lint | `ruff check src/ tests/` | 0 | `All checks passed!` |
| Format | `black --check src/ tests/` | 0 | `241 files would be left unchanged.` |
| Required verification | `pytest tests/unit/test_native_coverage.py tests/unit/test_coverage_playtest.py tests/unit/test_match_coverage.py tests/integration/test_coverage_instrumentation_parses.py tests/integration/test_coverage_playtest.py tests/e2e/test_boolop_coverage_e2e.py tests/e2e/test_ternary_coverage_e2e.py tests/performance/test_coverage_hot_paths_benchmark.py --no-cov -q` (with `CI=true`) | 0 | `169 passed, 2 skipped in 109.84s (0:01:49)` (2 opt-in `GD_TOOLS_RUN_BENCHMARK` integration benchmarks skipped) |
| Hot-path benchmark (standalone) | `pytest tests/performance/test_coverage_hot_paths_benchmark.py --no-cov -q -s` (with `CI=true`) | 0 | `1 passed in 1.16s`; hit speedup 1.3957x, instrumentation speedup 5.8283x |
| Coverage report/format parity | `pytest tests/integration/test_coverage_report_multi_format.py tests/unit/test_coverage_cli_multi_format.py tests/unit/test_native_coverage_cache.py tests/unit/test_coverage_exclusions.py --no-cov -q` (with `CI=true`) | 0 | `72 passed, 1 skipped in 1.48s` |

Requested verification command (POSIX form):

```text
CI=true ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_native_coverage.py tests/unit/test_coverage_playtest.py tests/unit/test_match_coverage.py tests/integration/test_coverage_instrumentation_parses.py tests/integration/test_coverage_playtest.py tests/e2e/test_boolop_coverage_e2e.py tests/e2e/test_ternary_coverage_e2e.py tests/performance/test_coverage_hot_paths_benchmark.py --no-cov -q
```

Executed in PowerShell as:

```powershell
$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest tests/unit/test_native_coverage.py tests/unit/test_coverage_playtest.py tests/unit/test_match_coverage.py tests/integration/test_coverage_instrumentation_parses.py tests/integration/test_coverage_playtest.py tests/e2e/test_boolop_coverage_e2e.py tests/e2e/test_ternary_coverage_e2e.py tests/performance/test_coverage_hot_paths_benchmark.py --no-cov -q
```

## Acceptance criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| FR-8 | Coverage hot loops use flat packed-array hit tables indexed by file and line, preserving coverage JSON contract and native/playtest parity. | `coverage_core.gd` (`record_hit`, `seed_file`, `_derive_short_hits`, `build_coverage_json`), `gd_tools_native_coverage.gd` / `coverage.gd` (`Array[PackedInt64Array]` hit tables, inlined hit increment), `test_native_and_playtest_coverage_outputs_match`, e2e boolop/ternary hits schema assertions, `collector_probe` `hit_bool` exact-arm test. | Pass |
| FR-9 | `coverage_core.gd` precomputes line offsets and builds instrumented source linearly with identical GDScript output. | `coverage_core.gd` (`_compute_line_offsets`, `_offset_from_offsets`, insertion buckets in `_inject_trackers`, shared-parts `_append_wrapped_spans`); `test_core_injection_matches_python_reference_and_exclusions` over all 39 `CASES` plus `boolop_assert` and `exclusion_marker`; `test_native_and_playtest_coverage_outputs_match`; existing Python-port parity tests. | Pass |
| NFR-1 | Instrumented tight-loop overhead target >=5x against baseline, or actual documented honestly; instrumentation-stage improvement recorded. | Benchmark probe output below: hit loop 1.3957x (target not met; actual documented honestly), instrumentation stage 5.8283x (target met). No wall-clock CI failure gate (parity and positive speedup only are asserted). | Documented actual |
| NFR-3 | Coverage output parity across native, playtest, cached/uncached, and reporter formats. | Full required verification `169 passed`; native vs playtest equal `files`/`hits`; cache fallback tests; report multi-format parity `72 passed, 1 skipped`. | Pass |
| AC-8 | Coverage parity tests native/playtest with flat-array hits and tight-loop hit benchmark. | `test_native_and_playtest_coverage_outputs_match`; e2e `test_hit_bool_records_exactly_one_arm`; benchmark in `test_coverage_hot_paths_benchmark.py` (hit speedup 1.3957x, output parity asserted). Target >=5x is not met; actual is recorded honestly per phase brief. | Pass (parity) / documented gap (1.40x vs >=5x) |
| AC-9 | Instrumentation parity tests for nested, multiline, ternary, `and`/`or`, `assert`, exclusions, fallback; benchmark >=5x. | `test_core_injection_matches_python_reference_and_exclusions`; existing `CASES` parity suite; existing playtest fallback/consumption tests; instrumentation speedup 5.8283x. | Pass |

## Benchmark methodology and results

`tests/performance/test_coverage_hot_paths_benchmark.py` lays out a synthetic GDScript fixture (36 functions, 12 statements each) and runs a real Godot headless probe that embeds the pre-Phase-4 algorithms (nested `Dictionary` hit table; split-based `_offset_of`, quadratic `result +=`, and per-entry `PackedStringArray.insert()` injection). The new path loads the real `coverage_core.gd`. Both paths' instrumented output is compared to `instrument_source` so timing is not vacuous. Five rounds each for the hit loop (100,000 hits across 1,000 line slots), three rounds each for instrumentation (758 source lines, 936 plan points); medians reported in microseconds.

```text
coverage hot paths benchmark: {"flat_hit_median_usec": 22803.0, "hit_iterations": 100000, "hit_lines": 1000, "hit_speedup": 1.395737402973293, "inject_speedup": 5.828259172521467, "legacy_hit_median_usec": 31827.0, "legacy_inject_median_usec": 44796.0, "new_inject_median_usec": 7686.0, "plan_points": 936, "source_lines": 758}
```

- Hit loop: flat `Array[PackedInt64Array]` table is 1.40x faster than the nested dictionary (22.8 ms vs 31.8 ms for 100,000 hits). The >=5x NFR-1 tight-loop target is **not met** in GDScript: per-hit GDScript call and bounds-check overhead dominates dictionary lookup savings. This is documented honestly rather than asserted.
- Instrumentation stage: 5.83x faster (7.69 ms vs 44.80 ms), meeting the >=5x instrumentation target; precomputed offsets plus linear assembly eliminate split scans, quadratic concatenation, and repeated array insertion.

## Coverage report/format parity

- `tests/integration/test_coverage_report_multi_format.py` and `tests/unit/test_coverage_cli_multi_format.py` verify reporter formats over v1 coverage JSON unchanged by the flat-array serialization (`build_coverage_json` still emits `files: [{file_id, hits: {str(line_id): count}}]` with `version: 1`, `generated_at`, optional `omitted`).
- `tests/unit/test_native_coverage_cache.py` and `tests/unit/test_coverage_exclusions.py` passed, confirming cache and exclusion behavior remain intact.
- Required verification includes unit native/playtest/report tests, real-Godot integration probes, and e2e boolop/ternary coverage suites: `169 passed, 2 skipped`.

## Evidence paths

- `src/gd_tools/addons/gd-tools-coverage/coverage_core.gd`
- `src/gd_tools/addons/gd-tools-coverage/coverage.gd`
- `src/gd_tools/addons/gd-tools-test/gd_tools_native_coverage.gd`
- `tests/integration/test_coverage_instrumentation_parses.py`
- `tests/performance/test_coverage_hot_paths_benchmark.py`
- `conductor/tracks/20261222-batched-native-test-workers/verification/phase-4.md`

## Deviations

- None. All changes stayed within the Phase 4 `Touches` paths. `tests/unit/test_native_coverage.py`, `tests/unit/test_coverage_playtest.py`, `tests/unit/test_match_coverage.py`, `tests/integration/test_coverage_playtest.py`, `tests/e2e/test_boolop_coverage_e2e.py` and `tests/e2e/test_ternary_coverage_e2e.py` were already compatible or covered the parity surface and required no edits.

## Notes

- `GdToolsCoverage.get_hits()` now returns the flat `Array` rather than a nested `Dictionary`; the in-repo integration `_PLAYTEST_PROBE` was updated to convert the flat table to a nested dictionary for its JSON payload.
- `_log_summary` in `coverage.gd` counts non-empty file slots and nonzero line hits to avoid reporting spurious tracked-but-unhit entries.
- Flat hit table has faster per-hit increments partly because both collectors inline the bounds/resize/increment in `hit()` instead of calling `record_hit`; `CORE.record_hit` remains for callers that prefer the helper.
- No files outside `Touches` were modified; `conductor/tracks/.../verification/benchmarks.md` and other conductor state files were not touched.

## Primary verification

- Reviewed `phase_guard.py --track 20261222-batched-native-test-workers --phase 4 --reported-commits b7ea33b8,933a55cd,8d7970b4`: `ok: true`, clean tree, no state/secret violations; only `outside_touches` false positive is `tests/performance/test_coverage_hot_paths_benchmark.py` because the plan entry carries the literal ` (new)` suffix.
- Phase-scoped verification command executed by primary: PowerShell `$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest tests/unit/test_native_coverage.py tests/unit/test_coverage_playtest.py tests/unit/test_match_coverage.py tests/integration/test_coverage_instrumentation_parses.py tests/integration/test_coverage_playtest.py tests/e2e/test_boolop_coverage_e2e.py tests/e2e/test_ternary_coverage_e2e.py tests/performance/test_coverage_hot_paths_benchmark.py --no-cov -q` -> exit 0, ruff/black clean, `169 passed, 2 skipped in 102.93s`.
- Workflow `verify_phase` command executed by primary: PowerShell `$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest -q` -> exit 0, ruff/black clean, `3071 passed, 25 skipped, 11 warnings in 752.56s`, coverage gate 80% reached (93.53%).
- Acceptance criteria review: FR-8 flat packed-array hits and native/playtest parity verified; FR-9 precomputed line offsets and linear source builder verified with 39-case Python-reference parity and fallback tests; AC-8 parity passes and the 1.40x hit-loop actual is honestly documented per plan P4.T3.1 ("verify >=5x target or document actual") — the >=5x tight-loop target is recorded as a measured gap, not claimed as met; AC-9 instrumentation parity passes with 5.83x instrumentation speedup (>=5x met). No production or test files outside declared Touches changed.
