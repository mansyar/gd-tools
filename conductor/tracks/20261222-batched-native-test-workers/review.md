# Review: Batched multi-suite native test workers, smart import cache, and flat-array coverage collector

- **Track:** `20261222-batched-native-test-workers`
- **Type:** `feature`
- **Branch:** `feat/20261222-batched-native-test-workers`
- **Range:** `93cfde513d50bcac7a6d8059260caa416d916042..bbc8be34` (round 1 reviewed through `0860276f`; round 2 delta reviewed `6b6b1b82..bbc8be34`; conductor-only state commit `eff31564` followed)
- **Date:** `2026-12-22`
- **Verdict:** `PASS`

## Summary

The track delivers batched headless native test workers with isolation escape hatches and retries, a persisted fast-stat import cache with declaration-only `.gd` hashing, a precomputed coverage instrumentation cache, flat packed-array coverage hits with a linear coverage source builder, a single-handle NDJSON runner event stream with conditional frame waits, and deterministic benchmark evidence plus living docs. Round 1 found no Critical or High findings and raised five Medium edge-case/contract findings and four Low findings. Phase R1 (`bbc8be34`) resolved F1-F8 with root-cause fixes and tests; delta re-review round 2 returned `PASS` with no new findings. F9 (Low per-worker integrity hashing cost) is accepted as non-blocking performance debt for downstream RM-31/RM-32/RM-33 follow-up. Measured NFR-1 benchmark gaps are honestly documented in `verification/benchmarks.md`.

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | pass (primary run on `bbc8be34`) | `verification/phase-R1.md`, `verification/integrated.md` |
| static | `black --check src/ tests/` | pass (243 files unchanged, primary run on `bbc8be34`) | `verification/phase-R1.md`, `verification/integrated.md` |
| unit/integration/e2e | `CI=true pytest -q` | pass - 3090 passed, 26 skipped, 11 warnings; coverage 93.55% line | `verification/phase-R1.md`, `verification/integrated.md` |
| composition | composition matrix (`126 passed, 1 skipped, 55 deselected`) | pass (pre-R1; delta adds focused tests only) | `verification/integrated.md` |
| typecheck | no typecheck configured | n/a | `conductor/workflow.md` |
| build | no build configured for this track | n/a | `conductor/workflow.md` |

Reviewer read-only compliance confirmed in both rounds: `git status --porcelain` remained clean. Large-diff strategy: per-phase checkpoint review then cross-phase integration over 37 files, 7,894 insertions, 419 deletions outside `conductor/`; round 2 delta re-review inspected `6b6b1b82..bbc8be34` (11 files) with no new findings. No non-conductor change occurred after `bbc8be34` (`eff31564` is conductor-only).

## Requirements

| ID | Implemented by | Verified by | Status |
| --- | --- | --- | --- |
| FR-1 | P1.T2, P1.T3 | `test_native_batching.py`, `test_native_isolate_e2e.py`, `phase-1.md` | covered |
| FR-2 | P1.T3 | `test_native_batching.py` | covered |
| FR-3 | P1.T2, P1.T3, P1.T5, R1.T2 | `test_native_batching.py`, `test_native_isolate_e2e.py`, `test_native_command.py` | covered |
| FR-4 | P1.T4, R1.T4 | `test_native_batching.py`, `test_native_interrupt.py`, `test_native_orchestrator.py` | covered |
| FR-5 | P1.T3, P1.T6, R1.T1, R1.T3 | composition matrix, native e2e tests, `test_native_runner_events.py`, `test_native_batching.py` | covered |
| FR-6 | P2.T1-T3 | `test_native_import_cache*.py`, `phase-2.md` | covered |
| FR-7 | P3.T1-T3, R1.T5 | `test_native_coverage_cache.py`, `test_coverage_instrumentation_parses.py`, `phase-3.md` | covered (F9 deferred Low debt) |
| FR-8 | P4.T1, P4.T3, R1.T5 | coverage parity tests, live `CORE.record_hit` probe, `phase-4.md` | covered |
| FR-9 | P4.T2, P4.T3 | instrumentation parity tests, `test_coverage_hot_paths_benchmark.py` | covered |
| FR-10 | P5.T1-T3, R1.T1 | `test_native_runner_events.py`, `test_native_runtime.py`, `test_native_integration.py`, `phase-5.md` | covered |
| FR-11 | P1.T5 | `test_native_cli.py`, `commands/test.py` | covered |
| FR-12 | P6.T2 | product/README/docs/CHANGELOG, `phase-6.md` | covered |
| NFR-1 | P1.T1, P2.T3, P3.T3, P4.T3, P5.T3, P6.T1 | `verification/benchmarks.md` | partial (documented gaps) |
| NFR-2 | P1-P6 | Windows/Godot 4.8 pass, no new runtime deps | covered |
| NFR-3 | P1-P6, R1 | full suite, fail-open tests, composition matrix | covered |
| NFR-4 | P1.T4, P2.T1, P3.T1, P5.T1, P6.T3, R1.T4 | atomic writes, temp cleanup, locked attempted snapshots, zero leftover Godot PIDs | covered |
| NFR-5 | P6.T3, R1 | 93.55% line, branch gate passed, runner stall stable | covered |
| NFR-6 | P1.T3, P1.T6 | deterministic batch/random-order tests | covered |
| AC-1 | P1.T3 | `test_native_batching.py`, `test_native_isolate_e2e.py` | covered |
| AC-2 | P1.T3 | `test_native_batching.py` | covered |
| AC-3 | P1.T2, P1.T5, P1.T6, R1.T2 | `test_native_batching.py`, `test_native_isolate_e2e.py`, `test_native_command.py` | covered |
| AC-4 | P1.T4, R1.T4 | `test_native_batching.py`, `test_native_interrupt.py` | covered |
| AC-5 | P1.T6, P6.T3 | composition matrix, `phase-1.md`, `integrated.md` | covered |
| AC-6 | P2.T1, P2.T2 | import cache unit/pipeline tests | covered |
| AC-7 | P3.T1-T3 | coverage cache tests | covered |
| AC-8 | P4.T1, P4.T3 | parity passes; hit-loop 1.37x documented honestly | partial (documented target gap) |
| AC-9 | P4.T2, P4.T3 | parity tests; injection 5.94x | covered |
| AC-10 | P5.T1-T3 | runner event/runtime tests | covered |
| AC-11 | P1.T5 | CLI tests | covered |
| AC-12 | P6.T2 | docs/CHANGELOG, `phase-6.md`, `integrated.md` | covered |
| AC-13 | P6.T1 | `verification/benchmarks.md` | covered |
| AC-14 | P6.T3 | `integrated.md` | covered |

## Findings

### Critical

- none

### High

- none

### Medium

- **F1 - Detached `queue_free()` false orphan warning** - `src/gd_tools/addons/gd-tools-test/gd_tools_test_runner.gd:560-569` and `713-721` - **Resolved in `bbc8be34`**
  - **What:** `_has_queued_deletion(get_root())` only walks nodes inside the `SceneTree`; a detached `Node.new().queue_free()` does not trigger a frame wait before orphan measurement.
  - **Why:** False orphan leak warning and false failure under `--strict-orphans`, regressing pre-Phase-5 behavior.
  - **Fix:** Capture whether a frame was awaited; if `orphan_delta > 0` and no frame was awaited, await one `process_frame` and recompute before warning/failing.
  - **Requirement:** FR-10, FR-5, NFR-3.
  - **Test gap:** Covered by `test_native_detached_queue_free_is_not_reported_as_orphan` and runner guards.

- **F2 - Duplicate fallback `suite.name` drops isolation metadata** - `src/gd_tools/native_test/command.py:351-368` - **Resolved in `bbc8be34`**
  - **What:** `discovered_metadata` keyed by fallback `suite.name`; same-named suites in different directories collide.
  - **Why:** `ISOLATED = true` / `INTEGRATION` could be silently dropped and an isolated suite batched (FR-3/AC-3).
  - **Fix:** Key and look up by unique `suite.path`.
  - **Requirement:** FR-3, AC-3.
  - **Test gap:** Covered by duplicate-name preflight merge test.

- **F3 - `<runner>/<engine>` error misattributed to first suite in batch** - `src/gd_tools/native_test/orchestrator.py:1409-1415` - **Resolved in `bbc8be34`**
  - **What:** Unknown `test.suite` values were redirected to `batch.suites[0]` as `"error"`.
  - **Why:** Per-suite result/events/JUnit attribution is wrong for runner/engine errors (FR-5/FR-4).
  - **Fix:** Treat unknown-suite entries as retryable batch infrastructure failure so retries attribute accurately.
  - **Requirement:** FR-5, FR-4.
  - **Test gap:** Covered by unattributed batch worker error test.

- **F4 - Singleton isolated suites retried once** - `src/gd_tools/native_test/orchestrator.py:348-362` - **Resolved in `bbc8be34`**
  - **What:** `_execute_work_item` retried any singleton work item on `retryable`, including isolated suites.
  - **Why:** FR-4 scopes retry to batch workers; retrying isolated suites doubles timeout waits on genuine hangs.
  - **Fix:** Retry only batch work items (`not batch.isolated`) on retryable failure; pin with test.
  - **Requirement:** FR-4, AC-4, NFR-3.
  - **Test gap:** Covered by isolated singleton no-retry and batch retry tests.

- **F5 - Unsynchronized `context.attempted` mutation** - `src/gd_tools/native_test/orchestrator.py:196,365-366,819-820` - **Resolved in `bbc8be34`**
  - **What:** Worker threads did check-then-append on shared list; `_abort_run` iterated concurrently.
  - **Why:** Duplicate entries or race with interrupt snapshot (NFR-4).
  - **Fix:** Add `attempted_lock`, `mark_attempted()`, and `attempted_snapshot()` on `_SuiteContext`.
  - **Requirement:** NFR-4.
  - **Test gap:** Concurrency hardening verified by inspection and existing interrupt/orchestrator tests.

### Low

- **F6 - Redundant integration teardown frame wait** - `gd_tools_test_runner.gd:700-702,563-564` - **Resolved in `bbc8be34`**
  - **What:** `_teardown_integration` awaited `process_frame` and callers awaited again.
  - **Why:** One redundant frame per integration teardown (harmless).
  - **Fix:** Remove internal wait and let callers await once.
  - **Requirement:** FR-10.

- **F7 - Python instrumentation port still used quadratic source building** - `src/gd_tools/coverage/plan_generator.py:2102-2205` - **Resolved in `bbc8be34`**
  - **What:** `_gd_offset_of`/`_gd_wrap_spans`/`_inject_trackers_py` used full-source splits, `result +=`, and `source_lines.insert(...)` loops.
  - **Why:** Quadratic cache rebuild on large files; Phase 4 only linearized GDScript.
  - **Fix:** Mirror `coverage_core.gd` with line offsets, parts buffer, and insertion buckets.
  - **Requirement:** FR-7.

- **F8 - Inlined coverage `hit()` lacked direct parity probe** - `gd_tools_native_coverage.gd:104-114`, `coverage.gd:110-120` - **Resolved in `bbc8be34`**
  - **What:** Both collectors inline `CORE.record_hit` logic to avoid a static call.
  - **Why:** Maintenance risk if flat-table invariants change.
  - **Fix:** Added live Godot parity probe comparing `hit()` and `CORE.record_hit()` behavior.
  - **Requirement:** FR-8.

- **F9 - Per-worker `FileAccess.get_sha256` validation cost** - `gd_tools_native_coverage.gd:184`, `coverage.gd:343` - **Deferred (accepted Low debt)**
  - **What:** Every worker hashes every source file to validate `raw_sha256`.
  - **Why:** Re-reads every source per worker; contributes to 1.02x native activation benchmark.
  - **Fix:** Consider trusting Python-validated metadata in a follow-up optimization; retain raw validation for unvalidated callers.
  - **Requirement:** FR-7, NFR-1.

## Review Fixes (Phase R1 -> Round 2)

Phase R1 (`bbc8be34`) resolved:
- **F1, F6:** `gd_tools_test_runner.gd` awaits one frame when a non-zero orphan delta is seen without a prior awaited frame, recomputes the delta, and removes the duplicate teardown await. Covered by `test_native_detached_queue_free_is_not_reported_as_orphan` (both strict-orphans modes) and runner static guards.
- **F2:** `command.py` keys discovery metadata by unique `suite.path`; covered by duplicate-name preflight merge test.
- **F3:** `orchestrator.py` treats unattributed `<runner>/<engine>` batch entries as retryable infrastructure failure instead of assigning them to the first suite; covered by batch attribution test.
- **F4, F5:** isolated singleton work items no longer retry (only batch work items retry); `attempted` mutation/snapshot is guarded by `attempted_lock`. Covered by isolated no-retry tests and existing orchestrator/interrupt tests.
- **F7, F8:** Python instrumentation builder is linear (line offsets, shared parts buffer, insertion buckets); live Godot probe verifies inline collector `hit()` matches `CORE.record_hit()`.

Delta re-review round 2 (`bbc8be34`) returned **PASS**: all F1-F8 resolved, zero new findings, F9 accepted as deferred Low debt.

## Overrides

- none

## Plan compliance

All six phases plus Phase R1 have `Result: verified`, `Checkpoint`, and `Evidence`; all 64 original tasks and all Phase R1 tasks are implemented and accounted for; all 37 files outside `conductor/` fall within the union of phase `Touches` plus documented deviations (`src/gd_tools/watch/session.py` optional isolate forwarding; Phase 6 removal of flaky timing assertions in two tests; Phase R1 update of two pre-existing isolated-retry expectations in `test_native_orchestrator.py`). No task was silently dropped.

## Out of scope

- Remaining NFR-1 performance gaps (cold batching 10.91x, end-to-end import/coverage startup 3.0-5.3x / 3.42x, hit loop 1.37x) and F9 integrity-hash cost align with downstream roadmap tracks RM-31/RM-32/RM-33.
- Pre-existing `conductor/product.md` text mentioning coverage plan schema `(v4)` (not introduced by this diff).

## Debt

- F1-F6 and F8: resolved in Phase R1 (`bbc8be34`) and verified by delta re-review round 2.
- F7: resolved in Phase R1 (`bbc8be34`) with linear offsets/parts-buffer/insertion-bucket builder in `plan_generator.py`.
- F9 (Low, accepted non-blocking debt): per-worker `FileAccess.get_sha256(path)` integrity validation remains intentionally fail-closed; moving to a trust contract for Python-validated runs belongs with downstream performance work RM-31/RM-32/RM-33.

## Doc sync

`updated` - post-review sync corrected `docs/ARCHITECTURE.md` retry scope wording for isolated singletons, updated `verification/integrated.md` with post-R1 full verification, and closed review/metadata state. No product-behavior change beyond the round-1 reviewed fixes.

## History

| Round | Verdict | Critical | High | Medium | Low | Fixed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | PASS WITH FINDINGS | 0 | 0 | 5 | 4 | 0 |
| 2 (delta) | PASS | 0 | 0 | 0 | 0 | 8 resolved, 1 accepted debt |
