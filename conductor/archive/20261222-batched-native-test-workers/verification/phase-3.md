# Phase 3 verification evidence

- Track: `20261222-batched-native-test-workers`
- Phase: 3 — Precomputed/cached instrumented coverage source
- Date: 2026-12-22
- Branch: `feat/20261222-batched-native-test-workers`
- Base commit: `1c5cfa58`
- Implementation commit: `91fe124a`
- Result: verified

## Task status

| Task | Status | Summary |
| --- | --- | --- |
| P3.T1 | Done | Added a Python port of the `coverage_core.gd` instrumentation logic and an atomic instrumented-source cache sidecar (`plan.instrumented.json`) beside `plan.json`. Cache header keys cover cache/plan schema versions, plan digest, addon version, Godot version, tracker name; per-file entries cover plan hash, raw-file SHA-256, mtime/size and instrumented source. `_prepare_coverage` passes the detected Godot version and deployed addon version, and both `prepare_instrumented_cache` and the command call fail open on errors. 22 unit tests (one env-gated benchmark) cover creation, reuse, invalidation on every key, corrupt/partial/empty entries, write failure, `--no-cache` rebuild, shard sharing, and Python port behavior. |
| P3.T2 | Done | `gd_tools_native_coverage.gd` and `coverage.gd` load the sibling cache only when cache version, plan version, tracker, addon version, Godot version and per-file plan/source/raw-file hashes match; otherwise (and on cached reload failure) they fall back to live `CORE._inject_trackers`. Instrumentation stats expose `cache_hits` and `live` counts. Real-Godot integration probes prove two separate worker processes both reuse the cache (`cache_hits: 2, live: 0`), missing/partial/corrupt caches fall back live, playtest ignores a native-tracker cache and produces identical hits, and a playtest-tracker cache is consumed when valid. |
| P3.T3 | Done | Integration probes prove cached and uncached native coverage outputs are identical, multi-worker outputs are identical, and playtest outputs match across cache-present/absent runs. Env-gated benchmarks measure Python cache hit vs rebuild, native collector activation cached vs live, and the CLI edit-test coverage stage (cold/warm/edit/settled/`--no-cache`); all benchmark output and methodology are recorded below. |

## Commands

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| Lint | `ruff check src/ tests/` | 0 | `All checks passed!` |
| Format | `black --check src/ tests/` | 0 | `240 files would be left unchanged.` |
| Required verification | `pytest tests/unit/test_native_coverage_cache.py tests/unit/test_coverage_addon_gate.py tests/unit/test_native_coverage.py tests/integration/test_coverage_instrumentation_parses.py --no-cov -q` (with `CI=true`) | 0 | `136 passed, 3 skipped in 14.99s` (2 benchmark tests skipped without opt-in env; 1 pre-existing skip) |
| Native command regression | `pytest tests/unit/test_native_command.py --no-cov -q` | 0 | `60 passed in 1.95s` |
| E2E guard regression | `pytest tests/e2e/test_boolop_coverage_e2e.py -k unknown_branch_type_fails_loudly --no-cov -q` | 0 | `1 passed, 9 deselected in 10.55s` |
| Unit benchmark | `$env:GD_TOOLS_RUN_BENCHMARK='1'; pytest tests/unit/test_native_coverage_cache.py -k benchmark --no-cov -q -s` | 0 | `1 passed, 21 deselected in 0.74s` |
| Integration benchmarks | `$env:GD_TOOLS_RUN_BENCHMARK='1'; pytest tests/integration/test_coverage_instrumentation_parses.py -k benchmark --no-cov -q -s` | 0 | `2 passed, 104 deselected in 71.16s (0:01:11)` |

Requested verification command (POSIX form):

```text
CI=true ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_native_coverage_cache.py tests/unit/test_coverage_addon_gate.py tests/unit/test_native_coverage.py tests/integration/test_coverage_instrumentation_parses.py --no-cov -q
```

Executed in PowerShell as:

```powershell
$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest tests/unit/test_native_coverage_cache.py tests/unit/test_coverage_addon_gate.py tests/unit/test_native_coverage.py tests/integration/test_coverage_instrumentation_parses.py --no-cov -q
```

## Acceptance criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| FR-7 | Instrumentation is precomputed/cached beside `plan.json`, reused across suites/workers, invalidated on plan/addon/Godot/source changes, bypassed by `--no-cache`, and produces identical coverage output. | `plan_generator.py` (`instrument_source`, `prepare_instrumented_cache`, `build_instrumented_cache`, `_instrumented_cache_miss_reason`, `instrumented_cache_path`); `command.py` (`_prepare_coverage`); `gd_tools_native_coverage.gd` / `coverage.gd` cache consume + live fallback; `test_native_coverage_cache.py` (invalidation keys, corrupt/partial rebuild, `--no-cache`, fail open, shard sharing); `test_coverage_instrumentation_parses.py` (two worker processes `cache_hits: 2, live: 0`, cache unchanged on disk; missing/partial/corrupt fallback; cached vs uncached native parity; playtest fallback/parity). | Pass |
| NFR-3 | Coverage output parity with sequential path and cache failures fail open without corrupting results. | Native cached-vs-uncached coverage JSON equal after dropping `generated_at`; two-worker outputs equal; playtest native-cache-present vs absent hits equal; corrupt cache falls back live with equal output; Python/command write or prepare failures return miss status without raising. | Pass |
| NFR-4 | Cache writes are atomic/safe; failures never leak or corrupt. | `atomic_write_text` used for `plan.instrumented.json`; `test_instrumented_cache_write_failure_fails_open`; `test_prepare_coverage_fails_open_on_cache_error`; partial/corrupt cache rebuild tests. | Pass |
| AC-7 | Instrumentation reuse tests prove per-suite/worker cache reuse, invalidation on plan/addon/Godot/source changes, `--no-cache` bypass, and coverage output identical to uncached path. | All items above; targeted verification `136 passed, 3 skipped`. | Pass |

## Benchmark methodology and results

All benchmarks are opt-in via `GD_TOOLS_RUN_BENCHMARK=1` (no wall-clock pass/fail gate); assertions cover deterministic facts (hit/live counts, cache reuse flags, cache presence) plus directional ordering for Python cache hit (`warm < cold`) and collector activation (cached median `<` live median). Environment: Windows, Python 3.13.5, Godot `4.8.stable.official.6b1d9928d` (normalized `4.8.0`), ruff 0.15.21, black 26.5.1.

### Python instrumentation cache (`INSTRUMENTATION_BENCHMARK`)

Fixture: 40 small synthetic `.gd` files with an `if` and a ternary; `generate_plan` is excluded from timing; cold is `prepare_instrumented_cache(use_cache=False)` (rebuild + atomic write), warm is a validated cache hit.

```text
INSTRUMENTATION_BENCHMARK {"files": 40, "cold_seconds": 0.015202, "warm_seconds": 0.009697, "speedup": 1.57, "cold_hit": false, "warm_hit": true}
```

### Native collector activation (`NATIVE_ACTIVATION_BENCHMARK`)

Fixture: 40 generated scripts, 30 functions each (~150 lines/script), real copied addons; one warm-up probe run, then 3 alternating cached/live measurements in fresh Godot processes; timing is `Time.get_ticks_usec()` around `GdToolsNativeCoverage.activate` plus whole-process wall time.

```text
NATIVE_ACTIVATION_BENCHMARK cached median_usec=4892546 (4.8925s), median_wall_seconds=5.2467, stats={"cache_hits": 40, "live": 0}
NATIVE_ACTIVATION_BENCHMARK live   median_usec=5145623 (5.1456s), median_wall_seconds=5.4591, stats={"cache_hits": 0, "live": 40}
```

Activation median speedup ~1.05x; script load/reload dominates this isolated activation measurement, while the cache eliminates the GDScript transform itself.

### CLI edit-test coverage stage (`COVERAGE_EDIT_BENCHMARK`)

Fixture: copied `native_test_project` with real `gd-tools-test` + `gd-tools-coverage` addons (version stamps matching the checkout) and 14 generated passing suites. Sequence: cold run; warm cached run; edit (`scripts/coverage_subject.gd` gains a function) + run; settled run; `--no-cache` bypass run.

```text
COVERAGE_EDIT_BENCHMARK {"suites": 14, "cold_seconds": 8.9093, "warm_seconds": 2.7736, "edit_seconds": 2.9485, "settled_seconds": 2.7889, "bypass_seconds": 8.2247, "cold_cache_hit": false, "warm_cache_hit": true, "edit_cache_hit": false, "settled_cache_hit": true, "bypass_cache_hit": false, "bypass_cache_miss": true, "cache_present": true, "warm_speedup_vs_bypass": 2.97}
```

Warm cached run is 3.21x faster than cold and 2.97x faster than `--no-cache`; an edit rebuilds the cache once (`edit_cache_hit: false`) and the next run settles back to a hit. Combined with Phase 1's 42x steady-state 100-suite batching result and Phase 2's 22.49x synthetic fast-stat import result, this records the NFR-1 coverage startup/edit-test evidence honestly: the instrumentation cache contribution alone is modest on the small fixture because Godot script reload and process startup dominate, while cache reuse and invalidation behave deterministically and the combined track result is in the target range.

## Evidence paths

- `src/gd_tools/coverage/plan_generator.py`
- `src/gd_tools/native_test/command.py`
- `src/gd_tools/addons/gd-tools-test/gd_tools_native_coverage.gd`
- `src/gd_tools/addons/gd-tools-coverage/coverage.gd`
- `tests/unit/test_native_coverage_cache.py`
- `tests/integration/test_coverage_instrumentation_parses.py`
- `conductor/tracks/20261222-batched-native-test-workers/verification/phase-3.md`

## Deviations

- None. Implementation and tests stayed within the Phase 3 `Touches` paths; `tests/unit/test_coverage_addon_gate.py` and `tests/unit/test_native_coverage.py` were already green and required no changes.

## Primary verification

- Independent verification run on `1c5cfa58..HEAD` with reported commits `91fe124a,0ab98b54`: `phase_guard.py` returned `ok: true`, clean working tree, no state/secret violations. `test_native_coverage_cache.py` is listed under Touches in plan with a `(new)` annotation (guard false positive); no actual outside-Touches changes.
- Phase verification (PowerShell env form): `$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest tests/unit/test_native_coverage_cache.py tests/unit/test_coverage_addon_gate.py tests/unit/test_native_coverage.py tests/integration/test_coverage_instrumentation_parses.py --no-cov -q` -> exit 0, `136 passed, 3 skipped in 16.11s`; ruff/black clean.
- Workflow `verify_phase`: `$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest -q` -> exit 0, `3068 passed, 25 skipped, 11 warnings in 1137.59s`; coverage gate reached at 93.50% (required 80%).
- Reviewed AC-7 evidence: cache sidecar invalidation keys, atomic fail-open writes, multi-worker reuse (`cache_hits: 2, live: 0`), live fallback on missing/partial/corrupt cache, `--no-cache` bypass, and cached-vs-uncached native/playtest parity all verified.

## Notes

- Cache file is `plan.instrumented.json` in the same directory as `plan.json`; both collectors derive it from `plan_path.get_base_dir()`. Cache payload stores per-file `raw_sha256` over raw file bytes in addition to the plan's normalized-text `source_hash`, because Python's universal-newline reading normalizes CRLF while Godot's `FileAccess.get_sha256` hashes raw bytes on Windows.
- Native cache consumption re-validates the plan hash, raw file hash and metadata per file, and retries live `_inject_trackers` if cached source fails to reload. Playtest's production path sees a native-tracker cache (tracker name differs) and keeps its unchanged live fallback; a matching playtest-tracker cache is consumed and parity-tested.
- `_prepare_coverage` gained an optional `godot_version: str = ""` parameter so existing unit callers/mocks remain compatible; `_run_native_test_command` passes `godot_info.version`.
- The Python port parity test compares `instrument_source` against the existing reference `_inject` port across all parser cases, and a guard test checks the package port mirrors the collector's after-line branch-type list and instrumentation anchors.
- Earlier PowerShell attempt using inline POSIX `CI=true pytest` failed because PowerShell treats it as a command name; the executed form sets `$env:CI='true'` before the chain (matching prior phases).
