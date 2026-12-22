# Batched multi-suite native test workers, smart import cache, and flat-array coverage collector - Implementation Plan

> **Branch:** `feat/20261222-batched-native-test-workers`
> **Base:** `main` @ `93cfde513d50bcac7a6d8059260caa416d916042`
>
> Phase states are `pending`, `in_progress`, `verified`, `failed`, or `blocked`.
> Only the primary agent writes this file. Phase subagents report results and the
> primary records them.

## Phase 1: Baseline capture, batched multi-suite workers, isolation, and retry

- **Goal:** Compatible headless unit suites batch by default into deterministic K worker processes with `--parallel` capping workers, `--isolate=suite`/`ISOLATED=true`/integration isolation, single-suite retry on crash/hang, and reporting/CLI parity; pre-change multi-suite baselines are recorded.
- **Depends on:** none
- **Covers:** FR-1, FR-2, FR-3, FR-4, FR-5, FR-11, NFR-2, NFR-4, NFR-6, AC-1, AC-2, AC-3, AC-4, AC-5, AC-11
- **Touches:** `src/gd_tools/native_test/orchestrator.py`, `src/gd_tools/native_test/discovery.py`, `src/gd_tools/native_test/command.py`, `src/gd_tools/native_test/artifacts.py`, `src/gd_tools/native_test/protocol.py`, `src/gd_tools/commands/test.py`, `tests/unit/test_native_batching.py` (new), `tests/unit/test_native_orchestrator.py`, `tests/unit/test_native_discovery.py`, `tests/unit/test_native_command.py`, `tests/unit/test_native_cli.py`, `tests/unit/test_native_exitfirst.py`, `tests/unit/test_native_shard.py`, `tests/unit/test_native_interrupt.py`, `tests/unit/test_native_artifacts.py`, `tests/e2e/test_native_isolate_e2e.py` (new), `tests/e2e/test_native_exitfirst_e2e.py`, `tests/e2e/test_native_shard_e2e.py`, `tests/performance/test_native_batching_benchmark.py` (new), `conductor/tracks/20261222-batched-native-test-workers/verification/`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_native_batching.py tests/unit/test_native_orchestrator.py tests/unit/test_native_discovery.py tests/unit/test_native_command.py tests/unit/test_native_cli.py tests/unit/test_native_exitfirst.py tests/unit/test_native_shard.py tests/unit/test_native_interrupt.py tests/unit/test_native_artifacts.py tests/e2e/test_native_isolate_e2e.py tests/e2e/test_native_exitfirst_e2e.py tests/e2e/test_native_shard_e2e.py --no-cov -q`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** 531abbf8
- **Evidence:** `conductor/tracks/20261222-batched-native-test-workers/verification/phase-1.md`

- [x] **P1.T1: Capture baseline with a deterministic multi-suite fixture** - covers: NFR-1
  - [x] **P1.T1.1:** Add a deterministic synthetic multi-suite headless unit fixture/helper (50-100 generated suites) and benchmark harness that measures wall time and Godot process count on the pre-change sequential path.
  - [x] **P1.T1.2:** Record baseline commands, Python/Godot versions, fixture size, raw timings, and process counts in `verification/benchmarks.md` before production code edits.
- [x] **P1.T2: Detect batch compatibility and isolation markers** - covers: FR-3
  - [x] **P1.T2.1:** Parse `ISOLATED = true` from suite sources in discovery, expose batch-eligibility metadata on `NativeSuite`/discovery results, and keep integration/scene suites classified as isolated; treat declared-but-non-false markers conservatively.
  - [x] **P1.T2.2:** Add unit tests for marker parsing, integration isolation, mixed unit/integration selection, and missing/malformed markers.
- [x] **P1.T3: Implement deterministic batch scheduler and worker result mapping** - covers: FR-1, FR-2, FR-5
  - [x] **P1.T3.1:** Implement deterministic grouping of compatible headless unit suites, `K = min(cpu_count, ceil(N / batch_size))` worker calculation, `--parallel N` cap semantics, and `--parallel 1` as one worker that may batch suites.
  - [x] **P1.T3.2:** Run each batch as one worker process manifest with multiple `suites`, split combined runner results/events/logs/screenshots/coverage shards back into per-suite artifact layout, and preserve discovery-order summaries, JUnit XML, artifact index, durations, random-order replay, and NDJSON event identity.
  - [x] **P1.T3.3:** Add unit tests for K/batch-size math (0/1/many suites, low cpu count), deterministic assignment, manifest contents, multi-suite result ordering, artifact mapping, and `--parallel 1` batching.
- [x] **P1.T4: Recover crashed or hung batch workers with single-suite retry** - covers: FR-4, NFR-4
  - [x] **P1.T4.1:** Detect worker crash/timeout/hang, retry affected suites individually once in isolated processes, use a passing retry result, and report persistent/retry crashes with existing failure/exit-code classification; cap retries to one.
  - [x] **P1.T4.2:** Preserve process-tree kill on timeout/interrupt (exit 130), avoid leaked Godot processes/temp files, and test crash-before-output, crash-mid-batch, timeout, retry-pass, retry-fail, and retry-crash cases.
- [x] **P1.T5: Expose CLI isolation flag and verbose batch diagnostics** - covers: FR-11
  - [x] **P1.T5.1:** Add `--isolate=suite` with validation/help and update `--parallel` help text to describe worker capping and batch-by-default behavior.
  - [x] **P1.T5.2:** Add verbose reporting of batch layout and isolation retries without changing normal output or `--json` envelope shapes; add CLI/help tests.
- [x] **P1.T6: Verify composition parity across existing test modes** - covers: FR-5
  - [x] **P1.T6.1:** Adapt and test `--exitfirst` (stop dispatching new batches after first failure; drain in-flight batch), `--shard`, `--suite`/`--test`/`--tag`, `--random-order`/`--seed`, `--durations`, `--watch`, and `--changed` under batching.
  - [x] **P1.T6.2:** Add/extend e2e coverage for `--isolate=suite`, integration suite isolation, sharded batches, and exit-first behavior; verify reporting/artifact parity.

## Phase 2: Smart import cache with fast-stat index and declaration-only `.gd` hashing

- **Goal:** Repeat import freshness checks use an `(mtime_ns, size)` fast-stat index with SHA-256 fallback and only `.gd` declaration edits trigger reimport; `--no-cache` forces import and failures fail open.
- **Depends on:** Phase 1
- **Covers:** FR-6, NFR-3, NFR-4, AC-6
- **Touches:** `src/gd_tools/native_test/import_cache.py`, `tests/unit/test_native_import_cache.py`, `tests/unit/test_native_import_cache_pipeline.py`, `tests/performance/test_native_import_cache_benchmark.py`, `conductor/tracks/20261222-batched-native-test-workers/verification/`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_native_import_cache.py tests/unit/test_native_import_cache_pipeline.py tests/performance/test_native_import_cache_benchmark.py --no-cov -q`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** 6d66d930
- **Evidence:** `conductor/tracks/20261222-batched-native-test-workers/verification/phase-2.md`

- [x] **P2.T1: Add persisted fast-stat cache index with atomic updates** - covers: FR-6, NFR-4
  - [x] **P2.T1.1:** Add an `(mtime_ns, size)` per-file fast-stat index persisted atomically in the existing import-cache directory; skip SHA-256 on stat hit, fall back to SHA-256 and refresh on mismatch/missing metadata, and fail open on corrupt/unwritable caches.
  - [x] **P2.T1.2:** Add unit tests for stat-hit skip, mtime-only change, size/content change, corrupt/missing cache, atomic/concurrent writes, and `--no-cache` handling.
- [x] **P2.T2: Hash only declaration-affecting `.gd` constructs** - covers: FR-6
  - [x] **P2.T2.1:** Replace full-file `.gd` hashing with a declaration projection covering `class_name`, `extends`, `@icon`, `tool`/`@tool` (the inputs that affect `.godot/global_script_class_cache.cfg`), with tolerant parsing and full-hash fallback for malformed sources.
  - [x] **P2.T2.2:** Add tests proving comment/body-only `.gd` edits do not force import while declaration changes (`class_name`, `extends`, `@icon`, `tool`/`@tool`) and `.tscn`/`.tres`/binary asset changes still invalidate.
- [x] **P2.T3: Benchmark import-cache fast path and verify pipeline parity** - covers: FR-6, NFR-1
  - [x] **P2.T3.1:** Update `tests/performance/test_native_import_cache_benchmark.py` to measure warm stat-hit and edit-test import stages; verify pipeline behavior with `--no-cache` and suite runs.
  - [x] **P2.T3.2:** Record before/after import-cache evidence in `verification/phase-2.md`.

## Phase 3: Precomputed/cached coverage instrumentation reused across suites and workers

- **Goal:** Instrumented coverage source is precomputed and cached alongside `plan.json`, reused across suites/workers, invalidated correctly, bypassed by `--no-cache`, and produces identical coverage results.
- **Depends on:** Phase 1
- **Covers:** FR-7, NFR-3, NFR-4, AC-7
- **Touches:** `src/gd_tools/coverage/plan_generator.py`, `src/gd_tools/native_test/command.py`, `src/gd_tools/addons/gd-tools-test/gd_tools_native_coverage.gd`, `src/gd_tools/addons/gd-tools-coverage/coverage.gd`, `tests/unit/test_native_coverage_cache.py` (new), `tests/unit/test_coverage_addon_gate.py`, `tests/unit/test_native_coverage.py`, `tests/integration/test_coverage_instrumentation_parses.py`, `conductor/tracks/20261222-batched-native-test-workers/verification/`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_native_coverage_cache.py tests/unit/test_coverage_addon_gate.py tests/unit/test_native_coverage.py tests/integration/test_coverage_instrumentation_parses.py --no-cov -q`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** e379d421
- **Evidence:** `conductor/tracks/20261222-batched-native-test-workers/verification/phase-3.md`

- [x] **P3.T1: Precompute and cache instrumented source in Python** - covers: FR-7, NFR-4
  - [x] **P3.T1.1:** Extend coverage plan generation/command to precompute instrumented sources and write cache artifacts alongside `plan.json` with invalidation keys covering plan schema, addon version, Godot version, and source metadata; write atomically and fail open on errors.
  - [x] **P3.T1.2:** Add unit tests for cache creation, reuse, invalidation on each key, corrupt/partial cache rebuild, and `--no-cache` bypass.
- [x] **P3.T2: Reuse cached instrumentation in the native coverage addon** - covers: FR-7
  - [x] **P3.T2.1:** Update `gd_tools_native_coverage.gd`/`coverage.gd` to consume cached instrumented source when valid and fall back to live instrumentation otherwise; ensure batched suites/workers do not reload/transform every project file per suite.
  - [x] **P3.T2.2:** Add tests for multi-suite/worker reuse counts, fallback on missing/partial cache, shard parity, and unchanged playtest fallback.
- [x] **P3.T3: Prove coverage output parity and record startup benchmark** - covers: FR-7, NFR-1
  - [x] **P3.T3.1:** Add cached-vs-`--no-cache` coverage parity tests across native and playtest paths; benchmark edit-test instrumentation/import stage and record target evidence.
  - [x] **P3.T3.2:** Record results and methodology in `verification/phase-3.md`.

## Phase 4: Flat-array coverage hits and linear coverage source builder

- **Goal:** Coverage hot loops use flat packed-array hit tables and `coverage_core.gd` builds instrumented source linearly with precomputed offsets, preserving exact coverage semantics and reporting.
- **Depends on:** Phase 3
- **Covers:** FR-8, FR-9, NFR-1, NFR-3, AC-8, AC-9
- **Touches:** `src/gd_tools/addons/gd-tools-coverage/coverage_core.gd`, `src/gd_tools/addons/gd-tools-test/gd_tools_native_coverage.gd`, `src/gd_tools/addons/gd-tools-coverage/coverage.gd`, `tests/unit/test_native_coverage.py`, `tests/unit/test_coverage_playtest.py`, `tests/unit/test_match_coverage.py`, `tests/integration/test_coverage_instrumentation_parses.py`, `tests/integration/test_coverage_playtest.py`, `tests/e2e/test_boolop_coverage_e2e.py`, `tests/e2e/test_ternary_coverage_e2e.py`, `tests/performance/test_coverage_hot_paths_benchmark.py` (new), `conductor/tracks/20261222-batched-native-test-workers/verification/`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_native_coverage.py tests/unit/test_coverage_playtest.py tests/unit/test_match_coverage.py tests/integration/test_coverage_instrumentation_parses.py tests/integration/test_coverage_playtest.py tests/e2e/test_boolop_coverage_e2e.py tests/e2e/test_ternary_coverage_e2e.py tests/performance/test_coverage_hot_paths_benchmark.py --no-cov -q`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** eb7abbdf
- **Evidence:** conductor/tracks/20261222-batched-native-test-workers/verification/phase-4.md

- [x] **P4.T1: Replace nested hit dictionaries with flat packed arrays** - covers: FR-8
  - [x] **P4.T1.1:** Implement `Array[PackedInt64Array]` file/line hit tracking in `coverage_core.gd` and native coverage call sites, removing per-line nested dictionary lookups while preserving exclusions and coverage JSON schema.
  - [x] **P4.T1.2:** Add native/playtest/report parity tests and a tight-loop hit microbenchmark.
- [x] **P4.T2: Precompute line offsets and build instrumented source linearly** - covers: FR-9
  - [x] **P4.T2.1:** Precompute `line_offsets` and replace `PackedStringArray.insert()`, full-source `_offset_of` splits, and loop `result += ...` with a linear builder in `coverage_core.gd`, preserving output for native and playtest/fallback modes.
  - [x] **P4.T2.2:** Add parity/snapshot tests for nested, multiline, ternary, `and`/`or`, `assert`, exclusion markers, and playtest fallback cases.
- [x] **P4.T3: Benchmark coverage hot paths and verify end-to-end coverage parity** - covers: FR-8, FR-9, NFR-1
  - [x] **P4.T3.1:** Add `tests/performance/test_coverage_hot_paths_benchmark.py` measuring hit-loop and instrumentation-stage improvements against the recorded baseline; verify >=5x target or document actual.
  - [x] **P4.T3.2:** Run coverage report/format parity checks and record evidence in `verification/phase-4.md`.

## Phase 5: Runner single-handle NDJSON events and conditional frame waits

- **Goal:** The native runner writes NDJSON events through one open `FileAccess` handle and skips unnecessary `await process_frame` stalls when no integration scene/deferred queue is active, preserving event schema/ordering and integration behavior.
- **Depends on:** Phase 1
- **Covers:** FR-5, FR-10, NFR-4, AC-10
- **Touches:** `src/gd_tools/addons/gd-tools-test/gd_tools_test_runner.gd`, `tests/unit/test_native_protocol.py`, `tests/unit/test_native_runner_events.py` (new), `tests/e2e/test_native_runtime.py`, `tests/e2e/test_native_integration.py`, `tests/e2e/test_native_integration_cli.py`, `tests/performance/test_runner_stall_benchmark.py` (new), `conductor/tracks/20261222-batched-native-test-workers/verification/`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_native_protocol.py tests/unit/test_native_runner_events.py tests/e2e/test_native_runtime.py tests/e2e/test_native_integration.py tests/e2e/test_native_integration_cli.py --no-cov -q`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** 84bdb9a8
- **Evidence:** conductor/tracks/20261222-batched-native-test-workers/verification/phase-5.md

- [x] **P5.T1: Keep one open NDJSON handle for runner events** - covers: FR-10
  - [x] **P5.T1.1:** Open the NDJSON event file once per run, truncate/write/flush/close correctly on success, failure, crash, and interrupt, and preserve event schema/order and Windows path/newline behavior.
  - [x] **P5.T1.2:** Add unit tests proving no per-event reopen/seek/close and correct event stream on failure/interrupt teardown.
- [x] **P5.T2: Skip unconditional process frame awaits when no scene is active** - covers: FR-10
  - [x] **P5.T2.1:** Replace unconditional `await process_frame` stalls at the identified runner sites with conditional waits only when an integration scene/deferred queue/timers require frame progression; preserve integration/windowed execution.
  - [x] **P5.T2.2:** Add tests for unit lifecycle/teardown/timers and verify integration/windowed e2e behavior is unchanged.
- [x] **P5.T3: Verify event parity and benchmark runner stall reduction** - covers: FR-10, NFR-1
  - [x] **P5.T3.1:** Run protocol, runtime, and integration parity checks; add `tests/performance/test_runner_stall_benchmark.py` measuring runner event/stall overhead.
  - [x] **P5.T3.2:** Record evidence in `verification/phase-5.md`.

## Phase 6: Deterministic benchmark evidence, living docs sync, and integrated verification

- **Goal:** Final before/after benchmarks against all RM-26 targets are recorded and reproducible; behavior-facing docs/product/CHANGELOG are updated; full static, unit, integration, and e2e verification passes with coverage gate met.
- **Depends on:** Phases 1-5
- **Covers:** FR-12, NFR-1, NFR-3, NFR-5, AC-12, AC-13, AC-14
- **Touches:** `tests/performance/test_native_batching_benchmark.py`, `tests/performance/test_native_import_cache_benchmark.py`, `tests/performance/test_coverage_hot_paths_benchmark.py`, `tests/performance/test_runner_stall_benchmark.py`, `conductor/product.md`, `README.md`, `docs/USER_GUIDE.md`, `docs/ARCHITECTURE.md`, `docs/TESTING_STRATEGY.md`, `CHANGELOG.md`, `conductor/tracks/20261222-batched-native-test-workers/verification/`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** 8f4c7423
- **Evidence:** conductor/tracks/20261222-batched-native-test-workers/verification/phase-6.md

- [x] **P6.T1: Run final benchmarks against RM-26 targets** - covers: NFR-1, AC-13
  - [x] **P6.T1.1:** Run the deterministic multi-suite, import-cache, coverage instrumentation, coverage hot-loop, and runner-stall benchmarks; record before/after comparisons against the 20x/10x/5x targets in `verification/benchmarks.md` without adding wall-clock CI failure gates.
  - [x] **P6.T1.2:** Harden performance tests to be deterministic/tolerant (no flaky timing assertions) and document measurement methodology and fixture sizes.
- [x] **P6.T2: Synchronize living documentation and changelog** - covers: FR-12, AC-12
  - [x] **P6.T2.1:** Update `conductor/product.md` native runtime default (batch-by-default, `--isolate=suite`, `ISOLATED=true`), `README.md`, `docs/USER_GUIDE.md`, `docs/ARCHITECTURE.md`, and `docs/TESTING_STRATEGY.md` for execution, caching, and coverage behavior.
  - [x] **P6.T2.2:** Add `CHANGELOG.md` entry covering the new default, worker cap semantics, isolation escape hatches, cache behavior, and performance improvements.
- [x] **P6.T3: Integrated regression hardening and full verification** - covers: NFR-3, NFR-5, AC-14
  - [x] **P6.T3.1:** Run the cross-feature composition matrix and full static/unit/integration/e2e suite; confirm coverage gate (line >=80%, branch >=70%) and no leaked processes/temp files in failure tests.
  - [x] **P6.T3.2:** Record integrated evidence in `verification/phase-6.md` and update `verification/benchmarks.md` with final reproduction commands.

## Phase R1: Review Fixes

- **Goal:** Resolve review findings F1-F8 from review round 1 (F9 is a Low performance follow-up accepted for downstream optimization tracks).
- **Depends on:** Phase 6 (verified)
- **Covers:** F1, F2, F3, F4, F5, F6, F7, F8
- **Touches:** `src/gd_tools/addons/gd-tools-test/gd_tools_test_runner.gd`, `src/gd_tools/native_test/command.py`, `src/gd_tools/native_test/orchestrator.py`, `src/gd_tools/coverage/plan_generator.py`, `src/gd_tools/addons/gd-tools-test/gd_tools_native_coverage.gd`, `src/gd_tools/addons/gd-tools-coverage/coverage.gd`, `tests/unit/test_native_batching.py`, `tests/unit/test_native_command.py`, `tests/unit/test_native_runner_events.py`, `tests/e2e/test_native_integration.py`, `tests/unit/test_native_coverage_cache.py`, `tests/integration/test_coverage_instrumentation_parses.py`, `tests/integration/test_coverage_playtest.py`, `conductor/tracks/20261222-batched-native-test-workers/verification/phase-R1.md`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** bbc8be34
- **Evidence:** conductor/tracks/20261222-batched-native-test-workers/verification/phase-R1.md

- [x] **R1.T1: Fix F1 and F6 runner orphan frame wait and duplicate teardown wait** — covers: F1, F6. In `gd_tools_test_runner.gd`, make `_await_test_frame_if_needed` report whether it awaited; if `orphan_delta > 0` and no frame was awaited, await one `process_frame`, mark frame progression, and recompute `orphan_delta` before warning/strict failure. Remove the redundant `await process_frame` inside `_teardown_integration` so callers await once. Add unit/e2e coverage for a synchronous unit test calling `queue_free()` on a detached `Node.new()` with and without `--strict-orphans`, and confirm integration teardown still works.
- [x] **R1.T2: Fix F2 discovery metadata keyed by unique suite path** — covers: F2. In `command.py`, key and look up `discovered_metadata` by `suite.path` instead of `suite.name`. Add a test with two suite files sharing fallback `suite.name` in different directories where one declares `ISOLATED = true` or integration metadata, proving the flag survives preflight merge and the suite stays isolated.
- [x] **R1.T3: Fix F3 batch unattributed runner/engine error handling** — covers: F3. In `orchestrator.py` `_execute_batch`, stop assigning tests whose `suite` is not in the batch's suite map to `batch.suites[0]`. Treat unattributed `<runner>/<engine>` entries as a retryable batch infrastructure failure so isolated retries attribute results to the correct suites (or preserve them without misattribution). Add a batch test feeding a worker result with a `<runner>`/`<engine>` entry and assert no misattribution and correct retry/exit behavior.
- [x] **R1.T4: Fix F4 singleton retry scope and F5 attempted lock** — covers: F4, F5. In `orchestrator.py`, only retry singleton work items when they are batch work (`not batch.isolated`), so `--isolate=suite`, `ISOLATED = true`, and integration suites fail immediately on crash/timeout without doubling timeout waits; update/add tests pinning isolated no-retry and batch retry. Add a `threading.Lock` on `_SuiteContext` guarding check-and-append and snapshot iteration of `attempted`, including `_abort_run`.
- [x] **R1.T5: Fix F7 Python instrumentation linear builder and F8 hit parity probe** — covers: F7, F8. In `plan_generator.py`, replace quadratic per-span splits/`result +=`/`insert()` in `_gd_offset_of`, `_gd_wrap_spans`, and `_inject_trackers_py` with precomputed line offsets, a parts buffer, and per-index insertion buckets mirroring `coverage_core.gd`, preserving identical output. Add a direct parity probe/assertion that collector inline `hit()` matches `CORE.record_hit()` behavior. Run the configured full verification command and record evidence in `verification/phase-R1.md`.
