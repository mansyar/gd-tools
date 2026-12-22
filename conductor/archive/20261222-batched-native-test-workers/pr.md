## Summary

Batches compatible headless native unit suites into deterministic worker Godot processes by default, with `--isolate=suite` / `ISOLATED = true` / integration isolation and one isolated retry per affected suite when a batch worker crashes or times out. Adds a persisted fast-stat import cache with declaration-only `.gd` hashing, cached coverage instrumentation reused across workers, flat packed-array coverage hits with a linear coverage source builder, and a single-handle NDJSON runner event stream that skips unnecessary frame waits. Deterministic benchmark evidence and living docs are included; measured performance gaps are documented honestly in `verification/benchmarks.md`.

## Track

- **ID:** `20261222-batched-native-test-workers`
- **Type:** `feature`
- **Spec:** [`conductor/archive/20261222-batched-native-test-workers/spec.md`](conductor/archive/20261222-batched-native-test-workers/spec.md)
- **Plan:** [`conductor/archive/20261222-batched-native-test-workers/plan.md`](conductor/archive/20261222-batched-native-test-workers/plan.md)
- **Review:** [`conductor/archive/20261222-batched-native-test-workers/review.md`](conductor/archive/20261222-batched-native-test-workers/review.md)

## What happened

| Phase | Goal | Result | Checkpoint | Notes |
| --- | --- | --- | --- | --- |
| 1: Baseline capture, batched multi-suite workers, isolation, and retry | Batch compatible headless unit suites by default with isolation escape hatches and isolated batch retry | verified | `531abbf8` | Baseline 115.4101s/100 procs; warm 2.7597s/9 procs (~41.8x). Added optional `--isolate` forwarding in `watch/session.py` (documented deviation). |
| 2: Smart import cache with fast-stat index and declaration-only `.gd` hashing | Avoid repeated SHA-256/import work on unchanged projects | verified | `6d66d930` | Fast-stat index 48.42x; CLI/edit stages 3.0-5.3x (gap documented). |
| 3: Precomputed/cached coverage instrumentation reused across suites and workers | Precompute instrumented sources once alongside plan artifacts | verified | `e379d421` | Coverage edit stage 3.42x; native activation ~1.02x (gap documented). |
| 4: Flat-array coverage hits and linear coverage source builder | Flatten per-line hit tracking and linearize GDScript source building | verified | `eb7abbdf` | Injection 5.83-5.94x met; hit loop 1.37x below target (documented gap). |
| 5: Runner single-handle NDJSON events and conditional frame waits | Reuse one event file handle and skip idle frame stalls | verified | `84bdb9a8` | 200-test stall benchmark 1.101s / 402 events; parity preserved. |
| 6: Deterministic benchmark evidence, living docs sync, and integrated verification | Finalize benchmark scorecard, docs, and full verification | verified | `8f4c7423` | Full suite 3083 passed before review; docs/CHANGELOG synced. |
| R1: Review Fixes | Resolve review round 1 findings F1-F8 | verified | `bbc8be34` | F9 accepted as deferred Low performance debt; delta review PASS. |

## Requirements

- [x] `FR-1` - Batch compatible headless unit suites by default with deterministic assignment (`test_native_batching.py`, `test_native_isolate_e2e.py`)
- [x] `FR-2` - Default worker count `min(cpu_count, ceil(N / batch_size))`; `--parallel N` caps workers (`test_native_batching.py`)
- [x] `FR-3` - `--isolate=suite`, `ISOLATED = true`, and integration suites are isolated (`test_native_isolate_e2e.py`, `test_native_command.py`)
- [x] `FR-4` - Crashed/timed-out batch retries affected suites once in isolation; isolated singletons do not retry (`test_native_batching.py`, `test_native_orchestrator.py`)
- [x] `FR-5` - Result/event/JUnit/artifact/flag composition parity, including exitfirst/shard/watch/changed/random-order (`integrated.md`, composition matrix)
- [x] `FR-6` - Fast-stat import cache with declaration-only `.gd` hashing, SHA-256 fallback, `--no-cache`, fail-open (`test_native_import_cache*.py`)
- [x] `FR-7` - Cached coverage instrumentation reused across workers with invalidation and parity (`test_native_coverage_cache.py`, `test_coverage_instrumentation_parses.py`)
- [x] `FR-8` - Flat packed-array coverage hits preserve JSON contract and native/playtest parity (`test_native_coverage.py`, live collector parity probe)
- [x] `FR-9` - Linear coverage source builder in GDScript and Python port (`test_coverage_instrumentation_parses.py`, `test_coverage_hot_paths_benchmark.py`)
- [x] `FR-10` - Runner single NDJSON handle and conditional frame waits with schema/order parity (`test_native_runner_events.py`, `test_native_runtime.py`, `test_native_integration.py`)
- [x] `FR-11` - CLI help/tests for `--isolate=suite` and updated `--parallel` semantics; verbose layout/retries; JSON shape unchanged (`test_native_cli.py`)
- [x] `FR-12` - Living docs and CHANGELOG updated (`README.md`, `docs/USER_GUIDE.md`, `docs/ARCHITECTURE.md`, `docs/TESTING_STRATEGY.md`, `CHANGELOG.md`, `conductor/product.md`, `conductor/tech-stack.md`)
- [~] `NFR-1` - Performance evidence recorded: warm batching 42.08x, fast-stat index 48.42x, coverage injection 5.94x met; cold batching 10.91x, end-to-end import/coverage startup 3.0-5.3x / 3.42x, hit loop 1.37x remain documented gaps (no CI wall-clock gate added)
- [x] `NFR-2` - Windows/macOS/Linux, Godot 4.5+, standard-library only worker pool
- [x] `NFR-3` - Result/reporting/coverage parity; cache failures fail open
- [x] `NFR-4` - No leaked Godot processes/temp files; atomic cache writes; locked attempt snapshots
- [x] `NFR-5` - Coverage gate met: 93.55% line (>=80%), branch gate passed (>=70%)
- [x] `NFR-6` - Random-order/seed and deterministic batch assignment preserved
- [x] `AC-1` - Multi-suite fixture runs in K workers with deterministic batches
- [x] `AC-2` - `--parallel` cap, `--parallel 1` single batching worker, K formula tested
- [x] `AC-3` - Isolated modes each run one suite per process
- [x] `AC-4` - Worker crash/hang retries affected batch suites once; passing retry used; failures classified; interrupt kills children (exit 130)
- [x] `AC-5` - Composition parity across parallel/shard/exitfirst/watch/changed/filters/random-order/durations/coverage
- [x] `AC-6` - Import cache hit/edit/invalidation/bypass/corrupt-fail-open tests
- [x] `AC-7` - Coverage instrumentation cache reuse/invalidation/bypass/parity tests
- [~] `AC-8` - Native/playtest flat-array coverage parity passes; tight-loop benchmark measured 1.37x, below the >=5x target and documented honestly
- [x] `AC-9` - Instrumentation parity tests pass; instrumentation benchmark 5.94x >= 5x
- [x] `AC-10` - Runner NDJSON schema/order and reduced frame waits verified
- [x] `AC-11` - CLI help/tests and verbose reporting verified; JSON shape unchanged
- [x] `AC-12` - Docs and CHANGELOG updated
- [x] `AC-13` - Deterministic before/after benchmark fixture and evidence recorded
- [x] `AC-14` - Full static/unit/integration/e2e verification passes with coverage gate and no leaked processes/temp files

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| static/unit/integration/e2e | `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest -q` (PowerShell `$env:CI='true'`) | pass - 3090 passed, 26 skipped, 11 warnings in 752.54s; coverage 93.55% line | `conductor/archive/20261222-batched-native-test-workers/verification/integrated.md`, `verification/phase-R1.md` |
| composition | `$env:CI='true'; pytest ...` composition matrix (see `integrated.md`) | pass - 126 passed, 1 skipped, 55 deselected in 60.40s | `conductor/archive/20261222-batched-native-test-workers/verification/integrated.md` |
| benchmarks | opt-in `GD_TOOLS_RUN_BENCHMARK=1` performance suites | evidence recorded; NFR-1 gaps documented | `conductor/archive/20261222-batched-native-test-workers/verification/benchmarks.md` |
| typecheck | no typecheck configured | n/a | `conductor/workflow.md` |
| build | no build configured for this track | n/a | `conductor/workflow.md` |

## Review

- **Verdict:** `PASS`
- **Rounds:** 2
- **Fixed:** 8 findings (F1-F8)
- **Accepted/deferred:** 1 (F9 Low per-worker integrity-hash cost, non-blocking perf debt; see `review.md`)

## Deviations and risks

- `src/gd_tools/watch/session.py`: added optional `isolate` forwarding so `--isolate=suite` works under `--watch`; existing call shape unchanged when omitted.
- Phase 6 removed two opt-in wall-clock timing assertions in `tests/unit/test_native_coverage_cache.py` and `tests/integration/test_coverage_instrumentation_parses.py` that were flaky under load; deterministic cache-hit/parity assertions remain and benchmark evidence records timings.
- Phase R1 updated two pre-existing isolated-retry expectations in `tests/unit/test_native_orchestrator.py` to match the intentional FR-4 behavior that isolated singletons do not retry.
- NFR-1 performance gaps remain documented rather than hidden: cold batching, end-to-end import/coverage startup, and tight-loop hit tracking are below their stretch targets; warm batching, fast-stat index, and instrumentation stages meet targets. No CI wall-clock gate was added.

## Follow-ups

- None filed in this track. F9 and remaining NFR-1 performance gaps align with downstream roadmap items RM-31/RM-32/RM-33.

## Rollback

```bash
# Merge commit
git revert --no-edit -m 1 <merge-commit>

# Squash commit
git revert --no-edit <completion-commit>
```

No data migration or feature flag is required. Cache sidecars (`stat-index.json`, `plan.instrumented.json`) are safe to delete; `--no-cache` bypasses them and corrupt caches fail open. Reverting restores one-process-per-suite native test behavior and the prior runner/coverage collectors.
