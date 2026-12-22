# Phase 5 Verification — Batched Native Test Workers

- **Track:** 20261222-batched-native-test-workers
- **Phase:** 5 (runner event stream and frame-stall reduction)
- **Date:** 2026-12-22
- **Branch:** feat/20261222-batched-native-test-workers
- **Base commit:** 1173485d152b5e9632ec01257e27554c03c5a654
- **Implementation head commit:** a11eebdb6adf824d7d9183c040a7b558e870acf6
- **Result:** verified

## Task status

| Task | Status | Summary |
| --- | --- | --- |
| P5.T1 | done | The runner opens one NDJSON `FileAccess` handle per run with `WRITE` (truncating stale bytes), flushes each line, and closes on both finish paths. |
| P5.T2 | done | Unconditional `await process_frame` stalls were replaced with conditional progression for integration scenes, windowed runs, queued deletions, and tests/hooks that yielded to frames or timers. |
| P5.T3 | done | Added runner event-stream unit contracts, runtime edge-case e2e tests, an opt-in stall benchmark, and completed the exact verification command. |

## Commands

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| Lint | `ruff check src/ tests/` | 0 | `All checks passed!` |
| Format | `black --check src/ tests/` | 0 | `243 files would be left unchanged.` |
| Unit + E2E | `CI=true pytest tests/unit/test_native_protocol.py tests/unit/test_native_runner_events.py tests/e2e/test_native_runtime.py tests/e2e/test_native_integration.py tests/e2e/test_native_integration_cli.py --no-cov -q` | 0 | `161 passed in 177.93s (0:02:57)` |
| Performance (opt-in) | `GD_TOOLS_RUN_BENCHMARK=1 CI=true pytest tests/performance/test_runner_stall_benchmark.py --no-cov -q -s` | 0 | `1 passed in 3.69s`; `runner stall benchmark: {"elapsed_seconds": 1.101188, "events": 402, "microseconds_per_test": 5505.9, "tests": 200, "tests_per_second": 181.6}` |

Requested verification command (POSIX):

```sh
ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_native_protocol.py tests/unit/test_native_runner_events.py tests/e2e/test_native_runtime.py tests/e2e/test_native_integration.py tests/e2e/test_native_integration_cli.py --no-cov -q
```

PowerShell form actually executed:

```powershell
$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest tests/unit/test_native_protocol.py tests/unit/test_native_runner_events.py tests/e2e/test_native_runtime.py tests/e2e/test_native_integration.py tests/e2e/test_native_integration_cli.py --no-cov -q
```

Performance benchmark executed with:

```powershell
$env:GD_TOOLS_RUN_BENCHMARK='1'; $env:CI='true'; pytest tests/performance/test_runner_stall_benchmark.py --no-cov -q -s
```

## Acceptance criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| AC-10 / FR-10 | NDJSON event schema and ordering are preserved while using one open `FileAccess` handle for the whole run. | `tests/unit/test_native_runner_events.py` source contracts; `tests/e2e/test_native_runtime.py` structured-event, Unicode/truncation, failure-run, and protocol-error tests. | met |
| FR-10 | The event stream is truncated on open, flushed per event, and closed on success, failure, protocol error, and forced termination without partial lines. | `_open_event_stream`, `_emit_event`, `_close_event_stream` and both finish paths in `gd_tools_test_runner.gd`; forced-termination e2e test. | met |
| FR-10 | No unnecessary frame waits when no integration scene is active, while integration, windowed, hooks, timers, and deferred cleanup keep progressing. | Conditional guards in `_run_suite`, `_run_test_attempt`, `_teardown_integration`, `_await_test_frame_if_needed`; mixed runtime and existing integration/windowed e2e tests. | met |
| FR-5 / AC-10 | Result and event parity across native runtime, integration, and CLI paths remains intact. | Exact verification run: 161 passed, including `test_native_protocol.py`, runtime, integration, and integration CLI suites. | met |
| NFR-4 | Forced-stop test cleans up the child process and temporary project; no leaked processes or temp files. | Forced-termination test kills and waits for the Godot process; all tests use isolated `tmp_path` directories. | met |
| P5.T3 | Opt-in stall benchmark exists and reports throughput/event integrity without timing thresholds. | `tests/performance/test_runner_stall_benchmark.py`; benchmark run passed with 402 events for 200 tests. | met |

## Evidence paths

- `src/gd_tools/addons/gd-tools-test/gd_tools_test_runner.gd`
- `tests/unit/test_native_runner_events.py`
- `tests/e2e/test_native_runtime.py`
- `tests/performance/test_runner_stall_benchmark.py`
- `conductor/tracks/20261222-batched-native-test-workers/verification/phase-5.md`

## Deviations

None.

## Notes

- `_emit_event` no longer opens, seeks, or closes per event; `_open_event_stream` uses `FileAccess.WRITE` once so an interrupted predecessor's stale bytes cannot survive into the new stream.
- Synchronous test bodies and hooks complete inside `_invoke_test` before callers reach the signal await; `_run_optional_call` and `_await_test_call` now check `_test_completed` first to avoid a lost-wakeup hang.
- Frame progression is marked for windowed runs, integration scenes, and test bodies/hooks that advanced `Engine.get_process_frames()`; teardown and suite cleanup await a frame only when a scene was removed or a queued deletion remains.
- On Windows, an open event handle blocks readers while Godot is alive; the forced-termination e2e test waits on a closed marker file and then verifies complete flushed NDJSON lines after killing the process.
- The performance benchmark is opt-in (`GD_TOOLS_RUN_BENCHMARK=1`) and intentionally has no pass/fail timing assertion; its measurement is evidence only.

## Primary verification

- Reviewed `phase_guard.py --track 20261222-batched-native-test-workers --phase 5 --reported-commits a11eebdb,9ae48632`: `ok: true`, clean tree, no state/secret violations; `outside_touches` only false positives for `tests/performance/test_runner_stall_benchmark.py` and `tests/unit/test_native_runner_events.py` due to literal ` (new)` suffixes in plan Touches.
- Phase-scoped verification command executed by primary: PowerShell `$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest tests/unit/test_native_protocol.py tests/unit/test_native_runner_events.py tests/e2e/test_native_runtime.py tests/e2e/test_native_integration.py tests/e2e/test_native_integration_cli.py --no-cov -q` -> exit 0, ruff/black clean, `161 passed in 178.97s`.
- Workflow `verify_phase` command executed by primary: PowerShell `$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest -q` -> exit 0, ruff/black clean, `3083 passed, 26 skipped, 11 warnings in 744.87s`, coverage gate 80% reached (93.53%).
- Acceptance criteria review: AC-10/FR-10 satisfied by single open handle source contracts, runtime event schema/order/teardown e2e tests, conditional frame-wait guards, integration/windowed preservation, and opt-in stall benchmark; no files outside Touches changed.
