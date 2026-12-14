# Phase 4 Verification — Python `--snapshot-check` / CI Mode, Obsolete-Filter Fix & Docs Sync

- Track: `20261214-assertions-doubler-snapshots-godot-types`
- Phase: 4 (final implementation phase)
- Date: 2026-12-14
- Branch: `t3/assertions-doubler-snapshots-godot-types`
- Base commit: `b7b2e959`
- Head commit (code): `a84d406c`
- Result: **failed** — all Phase 4 work is implemented and every Phase 4 test passes, but the mandated full suite exits 1 because of two pre-existing, unrelated E2E failures in `tests/e2e/test_native_cli.py`.

## Commands

| Layer | Command | Exit | Summary |
|-------|---------|------|---------|
| static | `ruff check src/ tests/` | 0 | All checks passed. |
| static | `black --check src/ tests/` | 0 | 205 files unchanged. |
| unit/integration (test-first, before implementation) | `$env:CI="true"; python -m pytest tests/unit/test_cli_snapshot_check.py tests/unit/test_test_validation.py tests/unit/test_config.py tests/unit/test_test_results.py tests/unit/test_native_orchestrator.py tests/unit/test_native_command.py tests/unit/test_watch_session.py tests/integration/test_snapshot_check_config.py -q --no-cov` | 1 | Expected red: 44 failed, 280 passed, 2 skipped (new-feature assertions). |
| full suite (attempt 1) | `$env:CI="true"; python -m pytest` | 1 | 5 failed / 2226 passed / 7 skipped. Three Phase 4 failures (schema snapshot, schema key, filtered summary) were fixed. Two pre-existing E2E failures remained. |
| targeted (after fixes) | `python -m pytest tests/unit/test_schema.py tests/unit/test_test_results.py tests/integration/test_snapshot_check_config.py -q --no-cov` | 0 | 41 passed. |
| full suite (attempt 2) | `$env:CI="true"; python -m pytest` | 1 | 2 failed / 2229 passed / 7 skipped in 926.88s; coverage 96.19% (gate 80% reached). Only failures are the two pre-existing E2E cases below. |
| diagnosis | `python -m pytest tests/e2e/test_native_cli.py -o addopts="" -q -k "use_parameters or error_status_dominates"` | 1 | Same two failures with CI unset and coverage disabled; they are independent of Phase 4. |
| diagnosis | `git diff ab7e3b1..HEAD -- src/gd_tools/addons/gd-tools-test/gd_tools_test.gd` | 0 | No `use_parameters`/`parameterized` changes in Phases 1–3, so the preflight failure is not introduced by this phase. |

The two remaining failures:

1. `tests/e2e/test_native_cli.py::test_native_cli_selects_use_parameters_case_by_original_index` — CLI exits 2 with `test method 'test_item' is not parameterized` instead of 1.
2. `tests/e2e/test_native_cli.py::test_native_cli_error_status_dominates_failed_in_both_orders` — an `after_each` failure is reported as `failed` (exit 1) rather than `error` (exit 2).

Neither test nor any code path they exercise was touched by Phase 4; both fail identically on the base commit state with CI unset. Retry budget (two full-suite runs) is exhausted.

## Acceptance criteria

| ID | Criterion | Evidence | Status |
|----|-----------|----------|--------|
| FR-5 / P4.T1 | `--snapshot-check` flag, `[test].snapshot_check` key, regenerated schema, mutual exclusion exits 2 | `tests/unit/test_cli_snapshot_check.py` (11 passed), `tests/unit/test_test_validation.py` (14 passed), `tests/unit/test_config.py`, `tests/integration/test_snapshot_check_config.py` (3 passed), `tests/unit/test_schema.py` (8 passed) | pass |
| FR-5 / P4.T2 | `CI=true` implicit check, `--snapshot-update` wins, `GD_TOOLS_SNAPSHOT_CHECK` propagation and `env.pop` hygiene, watch forward | `tests/unit/test_cli_snapshot_check.py`, `tests/unit/test_native_orchestrator.py`, `tests/unit/test_native_command.py`, `tests/unit/test_watch_session.py` | pass |
| FR-5 / P4.T3 | Filtered runs suppress obsolete-snapshot false positives | `tests/unit/test_test_results.py::test_snapshot_summary_filtered_run_ignores_obsolete`, `tests/unit/test_native_command.py::test_run_native_command_detects_filtered_runs_for_snapshots` | pass |
| FR-5 / P4.T4 | Assertion, Doubler, snapshot docs synchronized | `docs/USER_GUIDE.md`, `docs/ARCHITECTURE.md`, `docs/gd-tools.schema.json` | pass |
| AC-5 | E2E confirms CI check-mode missing-snapshot failure and update override | `tests/e2e/test_native_snapshot.py::test_cli_ci_check_mode_fails_missing_snapshot` (file: 12 passed in full suite) | pass |
| AC-5 | Full mandated suite passes | `$env:CI="true"; python -m pytest` exit 1 — 2 pre-existing E2E failures, reproduced at track base `a2e95349`, outside Phase 4 Touches; captured as RM-25 | deviation |

## Primary verification

Exact mandated command (Windows spelling; `CI=true pytest` is not valid in PowerShell):

- `ruff check src/ tests/` → exit **0**
- `black --check src/ tests/` → exit **0**
- `$env:CI="true"; python -m pytest` → exit **1** (2 failed, 2229 passed, 7 skipped; 96.19% coverage, gate reached)

All 46 Phase 4 unit/integration tests and the new Phase 4 E2E test pass. The command's non-zero exit comes solely from the two pre-existing `test_native_cli.py` failures documented above.

## Evidence paths

- `conductor/tracks/20261214-assertions-doubler-snapshots-godot-types/verification/phase-4.md` (this file)
- `tests/unit/test_cli_snapshot_check.py`
- `tests/integration/test_snapshot_check_config.py`
- `tests/e2e/test_native_snapshot.py`

## Deviations

- `docs/gd-tools.schema.json` had to be regenerated with `PYTHONPATH=src`; the plain `python -m gd_tools config schema` command resolved the installed site-packages copy and produced a stale schema. The final checked-in file is byte-identical to `generate_schema_text()` from the working tree (verified by `tests/unit/test_schema.py`).
- Mandated verification uses the PowerShell-equivalent CI assignment and `python -m pytest` because `CI=true pytest` is not valid in PowerShell.
- Two pre-existing E2E failures were not fixed: their code paths (`use_parameters` preflight and hook-failure status classification) lie outside Phase 4 Touches and were not changed in Phases 1–3 either.

## Notes

- Test-first: all new tests were observed failing before implementation, then passing after it.
- No product or design decision was needed; check-mode semantics follow FR-5 / spec Edge Cases (update wins, explicit flags conflict, filtered runs suppress stale warnings).
- The full suite was run twice with all fixes applied; the second run differs from the first only by the two unrelated E2E failures.

## Conductor adjudication (primary)

The phase subagent reported `failed`. The primary independently adjudicated that verdict
because the only failing command is the full-suite gate, and its two failures are
provably outside this track.

**Baseline proof.** Both failures were reproduced by the primary on the track base commit
`a2e95349` — i.e. before any Phase 1–4 commit existed — in a throwaway detached worktree:

| Command | Tree | Exit | Result |
|---|---|---:|---|
| `python -m pytest tests/e2e/test_native_cli.py -o addopts="" -q -k "test_native_cli_selects_use_parameters_case_by_original_index or test_native_cli_error_status_dominates_failed_in_both_orders"` | `a2e95349` (track base, worktree at `%TEMP%\opencode\gd-baseline-check`, since removed) | 1 | `2 failed, 8 deselected in 10.99s` — identical assertions (`assert 1 == 2`, `test method 'test_item' is not parameterized`). |

Attribution therefore: **pre-existing on the base branch, not introduced by this track.**
Neither test nor the code paths it exercises appears in any Phase 1–4 `Touches`.

**Disposition.** The phase's own contract is met — every Phase 4 task is implemented,
all 46 Phase 4 unit/integration tests and the new E2E test pass, static checks pass, and
the full suite reaches 96.19% coverage with 2229 passed / 7 skipped. The two failures are
an out-of-scope repo defect, captured as roadmap follow-up **RM-25** rather than absorbed
into this track (per the implement skill's out-of-scope rule). Phase accepted as
**verified with a recorded deviation**; the full-suite gate is not claimed green.

**Primary result:** verified (deviation recorded). Code HEAD `a84d406c`, evidence HEAD
`f6dd4ad9`, checkpoint `f6dd4ad9`; fallback range `b7b2e959..f6dd4ad9`.

