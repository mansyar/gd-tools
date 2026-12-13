# Review: Fix critical native test runtime, orchestrator, and cache bugs

- **Track:** `20261214-native-runtime-orchestrator-cache-bugs`
- **Type:** `bug`
- **Branch:** `fix/20261214-native-runtime-orchestrator-cache-bugs`
- **Range:** `9b5b1266e5c8f599acf0494c53d9bba95eba63e8..685571f9`
- **Date:** `2026-12-14T03:10:00+11:00`
- **Verdict:** `PASS WITH FINDINGS`

## Summary

All ten bug fixes (`FR-1`–`FR-10`) are implemented, tested, and verified after Phase R1 (`bc8832cd`) resolved Round 1 findings `F1` (High: preserving original case indices across trimmed `name[case]` selectors) and `F2` (Medium: keeping `coverage_data_path = None` when `_merge_coverage_shards()` fails). Only the previously deferred Low finding (`F3`) remains in Debt below `review.issues.min_severity: "medium"`.

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| test (unit) | `Remove-Item Env:TERM -ErrorAction SilentlyContinue; $env:CI='true'; $env:PYTHONPATH="$PWD\src"; pytest tests/unit -k 'not (test_checked_in_schema_snapshot_is_current or test_package_version_is_0_8_0)' -q` | pass | Re-verified post-R1 (`integrated.md`) |
| coverage | Included in unit run above (`--cov=gd_tools --cov-branch`) | pass | Exceeds `80/70` gate (`integrated.md`) |
| integration + R1 E2E | `pytest --no-cov tests/integration/test_coverage_instrumentation_parses.py tests/unit/test_native_protocol.py tests/unit/test_native_preflight.py tests/unit/test_native_orchestrator.py tests/unit/test_native_command.py tests/e2e/test_native_preflight.py tests/e2e/test_native_cli.py -q` | pass | `248 passed, 2 skipped` (`phase-R1.md`) |
| e2e | `pytest --no-cov -m e2e_smoke -q` + Phase 1–2 E2E suites | pass | Smoke re-verified post-R1 (`integrated.md`) |
| lint | `ruff check src/ tests/` | pass | `exit 0` (`phase-R1.md`) |
| format | `black --check src/ tests/` | pass | `204 files unchanged` (`phase-R1.md`) |
| typecheck | `echo 'no typecheck configured'` | n/a | Not configured in `workflow.md` |
| build | Not required in phase strategy | n/a | Not configured in Verification Strategy |

## Requirements

| ID | Implemented by | Verified by | Status |
| --- | --- | --- | --- |
| FR-1 / AC-1 | P1.T1 | `tests/e2e/test_native_runtime.py`, `tests/e2e/test_native_integration.py` | covered |
| FR-2 / AC-2 | P1.T2 | `tests/e2e/test_native_runtime.py` | covered |
| FR-3 / AC-3 | P1.T3 | `tests/e2e/test_native_snapshot.py` | covered |
| FR-4 / AC-4 | P1.T2 | `tests/e2e/test_native_runtime.py` (`F3` test gap on double-reload) | partial |
| FR-5 / AC-5 | P2.T1, R1.T1 | `tests/unit/test_native_protocol.py`, `tests/e2e/test_native_preflight.py`, `tests/e2e/test_native_cli.py` | covered |
| FR-6 / AC-6 | P2.T2 | `tests/e2e/test_native_cli.py` | covered |
| FR-7 / AC-7 | P3.T1 | `tests/unit/test_native_exitfirst.py` | covered |
| FR-8 / AC-8 | P3.T1, P3.T2, R1.T2 | `tests/unit/test_native_orchestrator.py`, `tests/unit/test_native_command.py` | covered |
| FR-9 / AC-9 | P3.T3 | `tests/unit/test_native_preflight_cache.py`, `tests/unit/test_native_preflight_cache_integration.py` | covered |
| FR-10 / AC-10 | P3.T4 | `tests/unit/test_native_import_cache.py`, `tests/unit/test_native_import_cache_pipeline.py` | covered |
| NFR-1..NFR-3 | P1–P3, R1 | `integrated.md`, `phase-R1.md` | covered |

## Findings

### Critical

- none

### High

- none (Round 1 `F1` resolved in Phase R1 `bc8832cd`: `NativeTestParameters.indices` added, `_apply_case_selectors()` records `selected_indices`, `_expand_test_cases()` resolves `original_index` for `case_suffix` and `parameters_index`, verified by `test_native_cli_selects_use_parameters_case_by_original_index` and preflight/protocol tests.)

### Medium

- none (Round 1 `F2` resolved in Phase R1 `bc8832cd`: `orchestrator.py` assigns `merged_coverage_path = coverage_output` only when `_merge_coverage_shards()` returns `True`, verified by `test_run_native_tests_coverage_path_none_when_no_shards_load` and `test_run_native_command_failed_coverage_merge_renders_and_raises`.)

### Low

- **F3 — No automated regression test for the double-reload `%` error path**
  - **File:** `src/gd_tools/addons/gd-tools-test/gd_tools_test.gd:478-486`
  - **What:** The parenthesized `%` fix in `_gd_tools_make_double()` is verified by code inspection only; no test forces `generated.reload()` to fail on a generated double.
  - **Why:** Future edits to that line lack automated test feedback.
  - **Fix:** Defer as Low (see Debt): reaching that branch requires a failing generated double script and is below `review.issues.min_severity: "medium"`.
  - **Requirement:** `FR-4`, `AC-4`
  - **Test gap:** `gd_tools_test.gd:478-486` uncovered by automated tests.

## Overrides

- none

## Plan compliance

All planned phases (`1`–`3`) and review-fix phase (`R1`) are complete (`[x]`) with verified checkpoints (`9d88719`, `1f96f36`, `2c948ed7`, `bc8832cd`) and evidence files (`phase-1.md`, `phase-2.md`, `phase-3.md`, `phase-R1.md`, `integrated.md`). Recorded deviations stay within planned `Touches`.

## Out of scope

- none

## Debt

- **F3 (Low):** `gd_tools_test.gd:478-486` double-reload error message formatting lacks an automated regression test (verified by inspection; not filed as a GitHub issue because severity `Low` is below `review.issues.min_severity: "medium"` in `conductor/workflow.md`).

## Doc sync

`none` — Phase R1 fixes (`NativeTestParameters.indices` optional field and `coverage_data_path=None` on failed shard merge) restore internal contract behavior without changing CLI flags, config schema, dependencies, or user-facing documentation.

## History

| Round | Verdict | Critical | High | Medium | Low | Fixed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | BLOCK | 0 | 1 | 1 | 1 | 0 |
| 2 | PASS WITH FINDINGS | 0 | 0 | 0 | 1 | 2 |
