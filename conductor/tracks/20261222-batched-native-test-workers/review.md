# Review: Batched multi-suite native test workers, smart import cache, and flat-array coverage collector

- **Track:** `20261222-batched-native-test-workers`
- **Type:** `feature`
- **Branch:** `feat/20261222-batched-native-test-workers`
- **Range:** `93cfde513d50bcac7a6d8059260caa416d916042..0860276f`
- **Date:** `2026-12-22`
- **Verdict:** `PASS WITH FINDINGS`

## Summary

The track delivers batched headless native test workers with isolation escape hatches and retries, a persisted fast-stat import cache with declaration-only `.gd` hashing, a precomputed coverage instrumentation cache, flat packed-array coverage hits with a linear coverage source builder, a single-handle NDJSON runner event stream with conditional frame waits, and deterministic benchmark evidence plus living docs. No Critical or High findings were found. Five Medium edge-case/contract findings (detached `queue_free()` orphan detection, duplicate fallback `suite.name` discovery metadata forwarding, `<runner>/<engine>` attribution inside batches, singleton isolation retry scope, and unsynchronized `context.attempted` mutation) and four Low findings remain for review-fix/debt disposition. Measured NFR-1 benchmark gaps are honestly documented in `verification/benchmarks.md`.

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | pass (reused; zero non-conductor changes since `bced6617`) | `verification/integrated.md` |
| static | `black --check src/ tests/` | pass (reused) | `verification/integrated.md` |
| unit/integration/e2e | `CI=true pytest -q` | pass — 3083 passed, 26 skipped, 11 warnings; coverage 93.53% line / 91.61% branch | `verification/integrated.md`, `verification/phase-6.md` |
| composition | composition matrix (`126 passed, 1 skipped, 55 deselected`) | pass | `verification/integrated.md` |
| typecheck | no typecheck configured | n/a | `conductor/workflow.md` |
| build | no build configured for this track | n/a | `conductor/workflow.md` |

Reviewer read-only compliance confirmed: `git status --porcelain` remained clean and `git diff --name-only bced6617..HEAD -- . ':!conductor'` is empty. Large-diff strategy: per-phase checkpoint review then cross-phase integration over 37 files, 7,894 insertions, 419 deletions outside `conductor/`.

## Requirements

| ID | Implemented by | Verified by | Status |
| --- | --- | --- | --- |
| FR-1 | P1.T2, P1.T3 | `test_native_batching.py`, `test_native_isolate_e2e.py`, `phase-1.md` | covered |
| FR-2 | P1.T3 | `test_native_batching.py` | covered |
| FR-3 | P1.T2, P1.T3, P1.T5 | `test_native_batching.py`, `test_native_isolate_e2e.py` | partial (F2) |
| FR-4 | P1.T4 | `test_native_batching.py`, `test_native_interrupt.py` | covered (F4 scope clarification) |
| FR-5 | P1.T3, P1.T6 | composition matrix, native e2e tests | partial (F1, F3) |
| FR-6 | P2.T1–T3 | `test_native_import_cache*.py`, `phase-2.md` | covered |
| FR-7 | P3.T1–T3 | `test_native_coverage_cache.py`, `test_coverage_instrumentation_parses.py`, `phase-3.md` | covered |
| FR-8 | P4.T1, P4.T3 | coverage parity tests, `phase-4.md` | covered |
| FR-9 | P4.T2, P4.T3 | instrumentation parity tests, `test_coverage_hot_paths_benchmark.py` | covered |
| FR-10 | P5.T1–T3 | `test_native_runner_events.py`, `test_native_runtime.py`, `phase-5.md` | partial (F1, F6) |
| FR-11 | P1.T5 | `test_native_cli.py`, `commands/test.py` | covered |
| FR-12 | P6.T2 | product/README/docs/CHANGELOG, `phase-6.md` | covered |
| NFR-1 | P1.T1, P2.T3, P3.T3, P4.T3, P5.T3, P6.T1 | `verification/benchmarks.md` | partial (documented gaps) |
| NFR-2 | P1–P6 | Windows/Godot 4.8 pass, no new runtime deps | covered |
| NFR-3 | P1–P6 | full suite, fail-open tests, composition matrix | partial (F1, F3) |
| NFR-4 | P1.T4, P2.T1, P3.T1, P5.T1, P6.T3 | atomic writes, temp cleanup, zero leftover Godot PIDs | covered (F5 hardening) |
| NFR-5 | P6.T3 | 93.53% line, branch gate passed, runner stall stable | covered |
| NFR-6 | P1.T3, P1.T6 | deterministic batch/random-order tests | covered |
| AC-1 | P1.T3 | `test_native_batching.py`, `test_native_isolate_e2e.py` | covered |
| AC-2 | P1.T3 | `test_native_batching.py` | covered |
| AC-3 | P1.T2, P1.T5, P1.T6 | `test_native_batching.py`, `test_native_isolate_e2e.py` | partial (F2) |
| AC-4 | P1.T4 | `test_native_batching.py`, `test_native_interrupt.py` | covered |
| AC-5 | P1.T6, P6.T3 | composition matrix, `phase-1.md`, `integrated.md` | covered |
| AC-6 | P2.T1, P2.T2 | import cache unit/pipeline tests | covered |
| AC-7 | P3.T1–T3 | coverage cache tests | covered |
| AC-8 | P4.T1, P4.T3 | parity passes; hit-loop 1.37x documented honestly | partial (documented target gap) |
| AC-9 | P4.T2, P4.T3 | parity tests; injection 5.94x | covered |
| AC-10 | P5.T1–T3 | runner event/runtime tests | covered |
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

- **F1 - Detached `queue_free()` false orphan warning** — `src/gd_tools/addons/gd-tools-test/gd_tools_test_runner.gd:560-569` and `713-721`
  - **What:** `_has_queued_deletion(get_root())` only walks nodes inside the `SceneTree`; a detached `Node.new().queue_free()` does not trigger a frame wait before orphan measurement.
  - **Why:** False orphan leak warning and false failure under `--strict-orphans`, regressing pre-Phase-5 behavior.
  - **Fix:** If `orphan_delta > 0` and no frame was awaited in teardown yet, await one `process_frame` and recompute `orphan_delta` before warning/failing.
  - **Requirement:** FR-10, FR-5, NFR-3.
  - **Test gap:** Synchronous unit test calling `queue_free()` on a detached node with and without `--strict-orphans`.

- **F2 - Duplicate fallback `suite.name` drops isolation metadata** — `src/gd_tools/native_test/command.py:351-368`
  - **What:** `discovered_metadata` keys by `suite.name`, which falls back to `path.stem`; same-named suites in different directories collide.
  - **Why:** `ISOLATED = true` / `INTEGRATION` can be silently dropped and an isolated suite batched (FR-3/AC-3).
  - **Fix:** Key and look up by unique `suite.path`.
  - **Requirement:** FR-3, AC-3.
  - **Test gap:** Two suites sharing fallback `suite.name`, one declaring `ISOLATED = true` or `INTEGRATION`.

- **F3 - `<runner>/<engine>` error misattributed to first suite in batch** — `src/gd_tools/native_test/orchestrator.py:1409-1415`
  - **What:** Unknown `test.suite` values are redirected to `batch.suites[0]` as `"error"`.
  - **Why:** Per-suite result/events/JUnit attribution is wrong for runner/engine errors (FR-5/FR-4).
  - **Fix:** Treat unknown-suite entries as retryable batch infrastructure failure (or preserve separate attribution) so isolation retries attribute accurately.
  - **Requirement:** FR-5, FR-4.
  - **Test gap:** Batch worker result containing a `<runner>/<engine>` entry.

- **F4 - Singleton isolated suites retried once** — `src/gd_tools/native_test/orchestrator.py:348-362`
  - **What:** `_execute_work_item` retries any singleton work item on `retryable`, including already-isolated suites (`--isolate=suite`, `ISOLATED=true`, integration).
  - **Why:** FR-4 scopes retry to batch workers; retrying isolated suites doubles timeout waits on genuine hangs.
  - **Fix:** Retry only batch work items (`not batch.isolated`) on retryable failure; pin with a test.
  - **Requirement:** FR-4, AC-4, NFR-3.
  - **Test gap:** Pin singleton isolated no-retry vs batch retry behavior.

- **F5 - Unsynchronized `context.attempted` mutation** — `src/gd_tools/native_test/orchestrator.py:196,365-366,819-820`
  - **What:** Worker threads check-then-append shared list; `_abort_run` iterates it concurrently.
  - **Why:** Duplicate entries or race with interrupt snapshot (NFR-4).
  - **Fix:** Add a lock on `_SuiteContext` guarding membership/append and snapshot reads.
  - **Requirement:** NFR-4.
  - **Test gap:** Minor concurrency hardening; no direct test required.

### Low

- **F6 - Redundant integration teardown frame wait** — `gd_tools_test_runner.gd:700-702,563-564`
  - **What:** `_teardown_integration` awaits `process_frame` and callers await again via `_await_test_frame_if_needed`.
  - **Why:** One redundant frame per integration teardown (harmless).
  - **Fix:** Remove internal wait and let callers await once.
  - **Requirement:** FR-10.
  - **Test gap:** none.

- **F7 - Python instrumentation port still uses quadratic source building** — `src/gd_tools/coverage/plan_generator.py:2102-2205`
  - **What:** `_gd_offset_of`/`_gd_wrap_spans`/`_inject_trackers_py` use full-source splits, `result +=`, and `source_lines.insert(...)` loops.
  - **Why:** Quadratic cache rebuild on large files; Phase 4 only linearized GDScript.
  - **Fix:** Mirror `coverage_core.gd` with line offsets, parts buffer, and insertion buckets.
  - **Requirement:** FR-7.

- **F8 - Inlined coverage `hit()` lacks direct parity probe** — `gd_tools_native_coverage.gd:104-114`, `coverage.gd:110-120`
  - **What:** Both collectors inline `CORE.record_hit` logic to avoid a static call.
  - **Why:** Maintenance risk if flat-table invariants change.
  - **Fix:** Add a parity assertion comparing `hit()` and `CORE.record_hit()` behavior.
  - **Requirement:** FR-8.

- **F9 - Per-worker `FileAccess.get_sha256` validation cost** — `gd_tools_native_coverage.gd:184`, `coverage.gd:343`
  - **What:** Every worker hashes every source file to validate `raw_sha256`.
  - **Why:** Re-reads every source per worker; contributes to 1.02x native activation benchmark.
  - **Fix:** Consider trusting Python-validated metadata in a follow-up optimization; retain raw validation for unvalidated callers.
  - **Requirement:** FR-7, NFR-1.

## Overrides

- none

## Plan compliance

All six phases have `Result: verified`, `Checkpoint`, and `Evidence`; all 64 tasks are implemented and accounted for; all 37 files outside `conductor/` fall within the union of phase `Touches` plus documented deviations (`src/gd_tools/watch/session.py` optional isolate forwarding; Phase 6 removal of flaky timing assertions in two tests). No task was silently dropped.

## Out of scope

- Remaining NFR-1 performance gaps (cold batching 10.91x, end-to-end import/coverage startup 3.0–5.3x / 3.42x, hit loop 1.37x) align with downstream roadmap tracks RM-31/RM-32/RM-33.
- Pre-existing `conductor/product.md` text mentioning coverage plan schema `(v4)` (not introduced by this diff).

## Debt

- F7, F8, F9 (Low): to be fixed or accepted with rationale in the review-fix phase; no Critical/High debt.

## Doc sync

`pending` - post-review sync will confirm docs after fixes.

## History

| Round | Verdict | Critical | High | Medium | Low | Fixed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | PASS WITH FINDINGS | 0 | 0 | 5 | 4 | 0 |
