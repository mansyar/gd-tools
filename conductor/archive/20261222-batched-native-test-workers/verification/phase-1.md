# Phase 1 verification evidence

- Track: `20261222-batched-native-test-workers`
- Phase: 1
- Branch: `feat/20261222-batched-native-test-workers`
- Base commit: `9b6093dc`
- Pre-squash task commit: `60573547` (`feat(native): batch headless unit test suites with isolation retries`)
- Pre-squash baseline harness commit: `a8560cee` (`test(native): add batching benchmark harness and baseline`)
- Date: 2026-12-22
- Platform: Windows PowerShell (win32), Python 3.13.5, Godot `4.8.stable.official.6b1d9928d`, `os.cpu_count() == 20`

## Task status

| Task | Status | Summary |
| --- | --- | --- |
| P1.T1 | Done | Added opt-in deterministic 100-suite synthetic benchmark harness (`tests/performance/test_native_batching_benchmark.py`) and recorded the pre-change sequential baseline (`115.4101 s`, 100 Godot runner processes) in `verification/benchmarks.md` before production edits. |
| P1.T2 | Done | Added `NativeSuite.isolated`, `NativeSuite.integration_declared`, and `batch_eligible`; discovery conservatively parses `ISOLATED` (only explicit `false` is batchable; absent also batchable) and `INTEGRATION` declarations; preflight-resolved integration scene/resources/windowed suites stay isolated; command merges discovery flags onto preflight suites. Unit coverage added in `test_native_discovery.py`, `test_native_batching.py`, `test_native_command.py`. |
| P1.T3 | Done | Implemented deterministic batching: `DEFAULT_BATCH_SIZE = 12`, default `K = min(cpu_count, ceil(N / batch_size))` (floor 1), explicit `--parallel N` cap semantics, consecutive batch chunks in discovery order, isolated suites as singleton items, multi-suite manifests, per-suite result/events/log/coverage/manifest/screenshot splitting, discovery-order aggregation, artifact index/JUnit/NDJSON identity, `--parallel 1` batching, and random-order input determinism. Unit coverage in `test_native_batching.py` and adapted orchestrator tests. |
| P1.T4 | Done | Worker-level infrastructure failures (crash before output, mid-batch crash, timeout, invalid/missing result, exit-code mismatch) retry each affected suite individually once in an isolated process; passing retry replaces batch outcome; persistent failure preserves error/failed classification; retries capped at one; process-tree kill and interrupt abort cleanup preserved with temp `batch-*` cleanup. Unit coverage in `test_native_batching.py` (crash-before-output, mid-batch crash, timeout, retry-pass/fail/crash, cap) and existing interrupt/timeout tests. |
| P1.T5 | Done | Added CLI `--isolate=suite` with `click.Choice(["suite"])` validation/help; updated `--parallel` and `--exitfirst` help for batching/worker caps; verbose-only batch layout and isolation retry messages via `print_verbose`; normal output and `--json` envelope shapes unchanged. Unit coverage in `test_native_cli.py`. Out-of-Touches watch forwarding noted under deviations. |
| P1.T6 | Done | Adapted `--exitfirst` e2e to isolate mode for its exact pre-batch expectations and added batching exit-first coverage; added `tests/e2e/test_native_isolate_e2e.py` covering default batching, `ISOLATED = true` + `INTEGRATION` scene isolation, `--isolate=suite`, sharded batches, and exit-first stopping queued batches; verified shard/exitfirst/CLI composition and artifact/report parity. |

## Verification command

Requested exact command:

```text
ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_native_batching.py tests/unit/test_native_orchestrator.py tests/unit/test_native_discovery.py tests/unit/test_native_command.py tests/unit/test_native_cli.py tests/unit/test_native_exitfirst.py tests/unit/test_native_shard.py tests/unit/test_native_interrupt.py tests/unit/test_native_artifacts.py tests/e2e/test_native_isolate_e2e.py tests/e2e/test_native_exitfirst_e2e.py tests/e2e/test_native_shard_e2e.py --no-cov -q
```

Execution note: this shell is PowerShell, where the POSIX `CI=true` command
prefix is not valid (the literal command exited 1 at that token before running
pytest). Ran the same chain with the environment variable set in PowerShell:

```powershell
$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest tests/unit/test_native_batching.py tests/unit/test_native_orchestrator.py tests/unit/test_native_discovery.py tests/unit/test_native_command.py tests/unit/test_native_cli.py tests/unit/test_native_exitfirst.py tests/unit/test_native_shard.py tests/unit/test_native_interrupt.py tests/unit/test_native_artifacts.py tests/e2e/test_native_isolate_e2e.py tests/e2e/test_native_exitfirst_e2e.py tests/e2e/test_native_shard_e2e.py --no-cov -q
```

Result: exit code 0.

```text
All checks passed!
All done!
239 files would be left unchanged.
235 passed, 3 skipped in 60.19s (0:01:00)
```

Additional regression checks:

- `pytest tests/unit/test_native_diagnostics.py tests/unit/test_cli.py --no-cov -q` -> `169 passed in 2.51s`.
- Earlier full native unit sweep including diagnostics/cli: `353 passed, 3 skipped in 14.21s`.

## Benchmark summary (NFR-1)

Harness: `tests/performance/test_native_batching_benchmark.py` (opt-in via
`GD_TOOLS_RUN_BENCHMARK=1`; no wall-clock CI assertion). Deterministic fixture:
100 generated headless unit suites, two passing tests each.

| Metric | Baseline (pre-change) | Post-change cold | Post-change warm |
| --- | --- | --- | --- |
| Wall-clock | 115.4101 s | 9.9001 s | 2.7597 s |
| Godot runner processes | 100 | 9 | 9 |
| Speedup vs baseline | 1x | ~11.7x | ~41.8x |

Post-change worker count with `DEFAULT_BATCH_SIZE = 12`: `K = min(20, ceil(100 / 12)) = 9`.
Warm steady-state run is 2.7597 s, inside the 1.5-3 s target; full baseline
details and raw output are in `verification/benchmarks.md`.

## Files changed

- `src/gd_tools/native_test/protocol.py`
- `src/gd_tools/native_test/discovery.py`
- `src/gd_tools/native_test/orchestrator.py`
- `src/gd_tools/native_test/command.py`
- `src/gd_tools/commands/test.py`
- `src/gd_tools/watch/session.py` (deviation, see below)
- `tests/unit/test_native_batching.py` (new)
- `tests/unit/test_native_orchestrator.py`
- `tests/unit/test_native_discovery.py`
- `tests/unit/test_native_command.py`
- `tests/unit/test_native_cli.py`
- `tests/unit/test_native_exitfirst.py`
- `tests/unit/test_native_interrupt.py`
- `tests/e2e/test_native_isolate_e2e.py` (new)
- `tests/e2e/test_native_exitfirst_e2e.py`
- `tests/e2e/test_native_shard_e2e.py`
- `tests/performance/test_native_batching_benchmark.py` (new benchmark harness)
- `conductor/tracks/20261222-batched-native-test-workers/verification/benchmarks.md`
- `conductor/tracks/20261222-batched-native-test-workers/verification/phase-1.md`

## Deviations

- `src/gd_tools/watch/session.py`: small out-of-Touches change adding an
  optional `isolate` parameter to `run_watch_mode` and forwarding it to
  `run_native_test_command` when non-`None`. Required so the new CLI
  `--isolate=suite` flag keeps working in `--watch` mode (FR-5/FR-11) without
  altering existing call signatures or behavior when omitted.
- E2E and benchmark CLI helpers (`tests/e2e/test_native_exitfirst_e2e.py`,
  `tests/e2e/test_native_shard_e2e.py`, new isolate e2e, benchmark) now prefer
  checkout `src/` via `PYTHONPATH` and `python -m gd_tools` when run from a
  worktree, avoiding a stale globally installed `gd-tools` package. All these
  files are inside Touches.
- `tests/performance/test_native_batching_benchmark.py` prints both cold and
  warm measurements; the original single fresh baseline measurement remains
  recorded unchanged above in `benchmarks.md`.

## Primary verification

- Reviewed `git diff --name-only 9b6093dc..HEAD`: only Touches paths plus the
  reported `src/gd_tools/watch/session.py` deviation (accepted as the smallest
  necessary change to forward `--isolate=suite` under `--watch`). No secret or
  `.env*` files.
- `phase_guard.py --track 20261222-batched-native-test-workers --phase 1
  --reported-commits a8560cee,60573547,1176bb07`: working tree clean, no secret
  violations, squash guard allowed. The initial run flagged
  `verification/benchmarks.md` as a conductor state violation because the guard
  hardcodes only `verification/phase-<n>.md`; that plan-required evidence
  artifact is owned by the primary and committed with the plan state commit
  rather than in the phase commit range.
- Phase verification command (PowerShell env form):
  `$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest tests/unit/test_native_batching.py tests/unit/test_native_orchestrator.py tests/unit/test_native_discovery.py tests/unit/test_native_command.py tests/unit/test_native_cli.py tests/unit/test_native_exitfirst.py tests/unit/test_native_shard.py tests/unit/test_native_interrupt.py tests/unit/test_native_artifacts.py tests/e2e/test_native_isolate_e2e.py tests/e2e/test_native_exitfirst_e2e.py tests/e2e/test_native_shard_e2e.py --no-cov -q`
  -> exit 0; `235 passed, 3 skipped in 60.75s`; ruff and black clean.
- Workflow `verify_phase`:
  `$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest -q`
  -> exit 0; `2973 passed, 20 skipped, 11 warnings in 969.28s (0:16:09)`;
  coverage gate 80% line reached (94.49% total).
- Acceptance criteria reviewed against tests and evidence: AC-1..5 and AC-11
  covered by batching/isolation/retry unit and e2e tests and the recorded
  multi-suite baseline.

