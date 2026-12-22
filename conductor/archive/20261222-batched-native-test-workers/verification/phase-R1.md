# Phase R1 Verification — Batched Native Test Workers

- **Track:** 20261222-batched-native-test-workers
- **Phase:** R1 (review fixes)
- **Date:** 2026-12-22
- **Branch:** feat/20261222-batched-native-test-workers
- **Base commit:** 6b6b1b82
- **Code head commit at verification:** 3924cdaf
- **Result:** verified

## Task status

| Task | Status | Commits | Summary |
| --- | --- | --- | --- |
| R1.T1 | done | `80afb1d9`, `3924cdaf` | Fixed F1/F6 in `gd_tools_test_runner.gd`: `_await_test_frame_if_needed` reports whether it awaited; when `orphan_delta > 0` and no frame was awaited, `_run_test_attempt` marks frame progression, awaits one `process_frame`, and recomputes `orphan_delta` before warning/strict failure. Removed the redundant internal `await process_frame` from `_teardown_integration` and updated callers/static guard tests. Added e2e coverage for a detached `queue_free()` in a sync unit suite with and without `--strict-orphans`, and confirmed integration teardown tests still pass. |
| R1.T2 | done | `66a0de91` | Fixed F2 in `command.py`: `discovered_metadata` is keyed by `suite.path` and looked up by `resolved_suite.path`, so duplicate fallback `suite.name` values in different dirs keep their own `isolated` / `integration_declared` flags. Added a command test with two same-named suites in different directories and opposite isolation metadata. |
| R1.T3 | done | `8fae08be`, `3924cdaf` | Fixed F3 in `orchestrator.py` `_execute_batch`: unattributed worker result entries (for example `<runner>/<engine>`) are no longer redirected to `batch.suites[0]`; they return retryable batch infrastructure failure outcomes so suites are retried individually. Added a batch test asserting the retry path succeeds without misattributing `<engine>` to a suite. |
| R1.T4 | done | `8fae08be`, `3924cdaf` | Fixed F4/F5 in `orchestrator.py`: singleton work items are retried only when `not batch.isolated`, so `--isolate=suite`, `ISOLATED = true`, and integration suites fail immediately on worker crash/timeout without a second wait; added tests pinning isolated no-retry vs batch retry and updated two pre-existing orchestrator expectations. Added `_SuiteContext.attempted_lock`, `mark_attempted`, and `attempted_snapshot`; all attempted mutations and `_abort_run` index publishing use the lock/snapshot. |
| R1.T5 | done | `e7f32ca3`, `3924cdaf` | Fixed F7 in `plan_generator.py`: precomputed line offsets (`_gd_compute_line_offsets`, `_gd_offset_from_offsets`), parts-buffer span wrapping (`_gd_append_wrapped_spans`), and per-index insertion buckets replace quadratic splits/`result +=`/`list.insert()` while preserving identical output. Fixed F8 with a live Godot parity probe in `test_coverage_instrumentation_parses.py` comparing both collectors' inlined `hit()` behavior (including inactive guard, negative ids, resizing, repeats) against `CORE.record_hit()`, plus static port-tracking assertions. |

## Finding resolutions

| Finding | Severity | Resolution | Evidence |
| --- | --- | --- | --- |
| F1 | Medium | `gd_tools_test_runner.gd` final orphan measurement now ensures one `process_frame` when `orphan_delta > 0` and no frame was awaited, marking frame progression and recomputing the delta before warning/strict failure. Covers detached `Node.new().queue_free()` in sync unit tests. | `tests/e2e/test_native_integration.py::test_native_detached_queue_free_is_not_reported_as_orphan`; `tests/unit/test_native_runner_events.py` guard tests |
| F2 | Medium | `command.py` preflight merge keys discovery metadata by unique `suite.path` instead of fallback `suite.name`. | `tests/unit/test_native_command.py::test_preflight_merge_uses_suite_path_for_duplicate_names` |
| F3 | Medium | `orchestrator.py` `_execute_batch` rejects unattributed result entries as retryable infrastructure failure instead of assigning them to `batch.suites[0]`. | `tests/unit/test_native_batching.py::test_batch_unattributed_worker_error_retries_without_misattribution` |
| F4 | Medium | Singleton retry in `_execute_work_item` requires `not batch.isolated`; batch retry path remains unchanged. | `tests/unit/test_native_batching.py::test_isolated_singleton_crash_is_not_retried` (isolated, integration, forced `--isolate=suite`); batch retry tests unchanged/passing |
| F5 | Medium | `_SuiteContext` now guards attempted-suite check/append and snapshot iteration with a `threading.Lock`; `_abort_run` uses one snapshot for names/paths. | `src/gd_tools/native_test/orchestrator.py`; existing interrupt/exitfirst/orchestrator tests pass |
| F6 | Low | `_teardown_integration` no longer awaits `process_frame`; callers await exactly once through `_await_test_frame_if_needed`, whose first required await is guarded and reported. | `tests/unit/test_native_runner_events.py::test_frame_awaits_are_guarded_by_required_progression`, `test_teardown_and_suite_cleanup_guard_deferred_scene_frames`; e2e teardown tests |
| F7 | Low | `plan_generator.py` GDScript port uses one-pass line offsets, a shared parts buffer for span wrapping, and insertion buckets emitted in reverse-per-index; matches `coverage_core.gd` semantics and `_inject` reference output across all fixtures. | `tests/integration/test_coverage_instrumentation_parses.py` parity tests and static port-tracking assertions; `tests/unit/test_native_coverage_cache.py` |
| F8 | Low | Added live parity probe exercising `GdToolsNativeCoverage.hit`, `GdToolsCoverage.hit`, and `CORE.record_hit` with identical sequences and comparing both serialized files and full hit snapshots. | `tests/integration/test_coverage_instrumentation_parses.py::test_collector_hit_matches_core_record_hit` |

F9 remains deferred as stated in the plan (Low performance follow-up, out of scope for R1).

## Commands

| Scope | Command | Exit | Result |
| --- | --- | --- | --- |
| T1 runner/e2e focused | `pytest -q --no-cov tests/unit/test_native_runner_events.py tests/e2e/test_native_integration.py -k "detached_queue_free or teardown or frame_awaits or cleanup"` | 0 | `5 passed, 22 deselected in 12.73s` |
| T2 command focused | `pytest -q --no-cov tests/unit/test_native_command.py -k "isolate_and_merges_metadata or duplicate_names"` | 0 | `2 passed, 59 deselected in 0.38s` |
| T3/T4 orchestrator focused | `pytest -q --no-cov tests/unit/test_native_batching.py tests/unit/test_native_orchestrator.py tests/unit/test_native_interrupt.py tests/unit/test_native_exitfirst.py` | 0 | `92 passed, 2 skipped in 1.92s` |
| T5 cache/unit focused | `pytest -q --no-cov tests/unit/test_native_coverage_cache.py tests/unit/test_native_coverage.py tests/unit/test_coverage_exclusions.py` | 0 | `47 passed, 1 skipped in 0.99s` |
| T5/T7/T8 instrumentation/parity focused | `pytest -q --no-cov tests/integration/test_coverage_instrumentation_parses.py -k "collector_hit_matches_core_record_hit or precompute_port_tracks_the_collector or python_instrumentation_matches_reference_port or core_injection_matches_python"` | 0 | `42 passed, 67 deselected in 6.30s` |
| Full verification | `$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest -q` | 0 | `All checks passed!`; `243 files would be left unchanged.`; `3090 passed, 26 skipped, 11 warnings in 755.10s (0:12:35)`; coverage `Required test coverage of 80.0% reached. Total coverage: 93.55%` |

Full verification command (PowerShell form actually executed):

```powershell
$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest -q
```

## Files changed

- `src/gd_tools/addons/gd-tools-test/gd_tools_test_runner.gd`
- `src/gd_tools/native_test/command.py`
- `src/gd_tools/native_test/orchestrator.py`
- `src/gd_tools/coverage/plan_generator.py`
- `tests/unit/test_native_runner_events.py`
- `tests/unit/test_native_command.py`
- `tests/unit/test_native_batching.py`
- `tests/unit/test_native_orchestrator.py` (deviation: outside literal Touches list)
- `tests/e2e/test_native_integration.py`
- `tests/integration/test_coverage_instrumentation_parses.py`
- `conductor/tracks/20261222-batched-native-test-workers/verification/phase-R1.md`

## Deviations

- `tests/unit/test_native_orchestrator.py`: outside the literal Phase R1 Touches list. Two pre-existing tests (`test_run_native_tests_continues_after_process_failure` and `test_parallel_timeout_fails_suite_and_queue_continues`) explicitly asserted the old behavior of retrying `--isolate=suite` singletons after a worker failure. R1.T4 intentionally changes that behavior to fail isolated suites immediately without doubling timeout waits, so the smallest necessary change updated their call-count expectations (3 -> 2 calls and removed the duplicate `FirstSuite` retry) and the explanatory comment. All 92 orchestrator/batching/interrupt/exitfirst focused tests pass.

No other files outside Touches were modified. No conductor state files (`plan.md`, `spec.md`, `metadata.json`, `review.md`, `tracks.md`, `conductor/index.md`, `pr.md`) were touched.

## Notes

- Commit `3924cdaf` is a formatting-only follow-up from `black` covering the edited test files; it touches only files already in the Phase R1 Touches list.
- F9 (per-worker `FileAccess.get_sha256` validation cost) is deferred per plan and not addressed here.
- No blockers; no product/design decisions required.

## Primary verification

- Reviewed `phase_guard.py --track 20261222-batched-native-test-workers --phase R1 --reported-commits 80afb1d9,66a0de91,8fae08be,e7f32ca3,3924cdaf,7bf7349f`: `ok: true`, clean tree, no state/secret violations; `outside_touches` only the reported smallest-necessary deviation `tests/unit/test_native_orchestrator.py` updating two pre-existing tests for the intentional isolated no-retry behavior.
- Inspected source diffs for F1/F6 (`gd_tools_test_runner.gd`), F2 (`command.py`), F3/F4/F5 (`orchestrator.py`): fixes match findings and preserve contracts.
- Full configured verification executed by primary: PowerShell `$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest -q` -> exit 0, ruff clean, black unchanged (243 files), `3090 passed, 26 skipped, 11 warnings in 752.54s`, coverage gate 80% reached (93.55%).
- Findings F1-F8 resolved; F9 remains deferred Low performance follow-up.
