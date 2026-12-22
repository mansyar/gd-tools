# Integrated Verification — 20261222-batched-native-test-workers

- **Track:** `20261222-batched-native-test-workers`
- **Branch:** `feat/20261222-batched-native-test-workers`
- **Date:** 2026-12-22
- **Verified code tree:** `bbc8be34` (Phase R1 squashed checkpoint); original Phase 6 tree was `8f4c7423`; subsequent state commit `eff31564` changes only `conductor/` files (`git diff --name-only bbc8be34..eff31564 -- . ':!conductor'` is empty)
- **Result:** PASS

## Reuse decision

All six phases are verified in `plan.md` with per-phase evidence in
`verification/phase-1.md` … `verification/phase-6.md` and benchmark evidence
in `verification/benchmarks.md`. Phase 6's primary verification ran the full
workflow `verify_phase` command on code tree `8f4c7423`; no non-conductor
file changed after that run, so the full static/unit/integration/e2e layers
are reused here. The cross-feature composition matrix was additionally rerun
independently for this record.

## Layers

| Layer | Command | Exit | Result |
| --- | --- | --- | --- |
| Static — lint | `ruff check src/ tests/` | 0 | `All checks passed!` |
| Static — format | `black --check src/ tests/` | 0 | `243 files would be left unchanged.` |
| Unit | included in full `pytest -q` (PowerShell `$env:CI='true'; ... pytest -q`) | 0 | all unit tests passed (part of `3083 passed, 26 skipped`) |
| Integration | included in full `pytest -q` | 0 | all integration tests passed, including coverage instrumentation parse parity |
| E2E | included in full `pytest -q` | 0 | all e2e tests passed, including batching, isolation, retry, exitfirst, shard, runtime, and coverage e2e |
| Coverage gate | configured pytest-cov gate in full suite | 0 | `Required test coverage of 80.0% reached. Total coverage: 93.53%` (line); branch gate passed in suite output |
| Cross-feature composition matrix | `$env:CI='true'; pytest tests/unit/test_native_batching.py tests/unit/test_native_shard.py tests/unit/test_native_exitfirst.py tests/unit/test_native_import_cache.py tests/unit/test_native_coverage_cache.py tests/unit/test_native_command.py -k "batching or batch or shard or exitfirst or import_cache or coverage_cache or changed_composes or parallel" tests/e2e/test_native_isolate_e2e.py tests/e2e/test_native_exitfirst_e2e.py tests/e2e/test_native_shard_e2e.py tests/e2e/test_native_runtime.py::test_native_parallel_run_matches_sequential_outcomes tests/e2e/test_native_runtime.py::test_parallel_retry_flaky_metadata_survives_merge tests/e2e/test_native_snapshot.py::test_native_snapshot_parallel_and_selection_compat tests/e2e/test_changed_e2e.py::test_changed_selection_end_to_end --no-cov -q` | 0 | `126 passed, 1 skipped, 55 deselected in 60.40s` |

Full workflow command executed on the verified tree:

```powershell
$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest -q
```

Result: exit 0, `3083 passed, 26 skipped, 11 warnings in 736.34s (0:12:16)`.

## Post-review verification (Phase R1)

After review round 1 findings F1-F8 were fixed in Phase R1 checkpoint `bbc8be34`,
primary verification reran the full workflow command on that tree:

```powershell
$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest -q
```

Result: exit 0, ruff clean, `black --check` unchanged (243 files), `3090 passed,
26 skipped, 11 warnings in 752.54s`, coverage `93.55%` line (80% gate reached;
branch gate passed). Only conductor state commit `eff31564` followed, so the
full static/unit/integration/e2e layers remain valid for the final track tree.
Delta re-review round 2 (`bbc8be34`) returned PASS with no new findings.

## Requirements traceability

| Requirement / AC | Evidence |
| --- | --- |
| FR-1..5, FR-11, NFR-2/4/6, AC-1..5, AC-11 | `verification/phase-1.md`; batching, isolation, retry, CLI parity tests and baseline benchmark |
| FR-6, NFR-3/4, AC-6 | `verification/phase-2.md`; fast-stat import cache index and declaration-aware `.gd` hashing tests/benchmark |
| FR-7, NFR-3/4, AC-7 | `verification/phase-3.md`; precomputed coverage instrumentation cache tests and parity |
| FR-8/9, NFR-1/3, AC-8/9 | `verification/phase-4.md`; flat-array hits, linear source builder, coverage parity and hot-path benchmark (with documented hit-loop gap) |
| FR-5/10, NFR-4, AC-10 | `verification/phase-5.md`; single NDJSON handle, conditional frame waits, runtime/integration e2e, stall benchmark |
| FR-12, NFR-1/3/5, AC-12/13/14 | `verification/phase-6.md` and `verification/benchmarks.md`; docs/CHANGELOG sync, honest benchmark scorecard, full verification and composition matrix |

## Hygiene

- Working tree clean after commits; no secret files modified (`phase_guard.py` reported no secret violations per phase).
- No Godot runner processes remained after the full suite and composition matrix (`Get-Process -Name godot -ErrorAction SilentlyContinue` returned no entries).
- Coverage gate remained at 93.53% line, well above the 80% requirement.

## Conclusion

Integrated verification PASSES. The track is ready for pre-review documentation
sync and mandatory `conductor-review`.
