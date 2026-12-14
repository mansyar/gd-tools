# Review: Unify GDScript coverage collectors and fix playtest/addon parity

- **Track:** `20261214-unify-coverage-collectors-playtest`
- **Type:** `refactor`
- **Branch:** `t3/unify-coverage-collectors-playtest`
- **Range:** `4ee1fdce067798b22139c4f629164696435ff259..75b1eac1` (`-- . ':!conductor'`)
- **Date:** `2026-12-14T12:43:00+11:00`
- **Verdict:** `PASS`

## Summary

Reviewed across all 3 phase checkpoint diffs (`2573f245..24cc2c39`, `310b8162..b6d598b8`, `dbffea89..9b400b49`) and the full code diff (`24 files, +1794/-969`, Large volume strategy). The extraction of `coverage_core.gd`, unification of `coverage.gd` (`class_name GdToolsCoverage`, static storage/entrypoints, `warning_ignores`, atomic JSON writes) and `gd_tools_native_coverage.gd` (shared `_detect_body_indent`), `init.py` and standalone E2E deployment, `coverage run` startup/omission gates, dual-addon `check_addon_version()`, tests, and documentation satisfy FR-1..FR-5, NFR-1..NFR-2, and AC-1..AC-5. The single Round 1 Low finding (`F1`, `--min-branch` flag name in partial-measurement refusal text) was resolved and verified in `verification/phase-R1.md`, bringing the final verdict to `PASS`.

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| static (lint) | `ruff check src/ tests/` | pass (exit 0) | Reused from `verification/integrated.md` @ `9b400b49` |
| static (format) | `black --check src/ tests/` | pass (exit 0, 202 files) | Reused from `verification/integrated.md` @ `9b400b49` |
| unit + coverage | `$env:CI="true"; pytest tests/unit -q` | pass (1881 passed, 3 skipped, 94.97% >= 80%) | Reused from `verification/integrated.md` @ `9b400b49` |
| integration | `$env:CI="true"; pytest tests/integration -q --no-cov` | pass (122 passed) | Reused from `verification/integrated.md` @ `9b400b49` |
| e2e_smoke | `$env:CI="true"; pytest -m e2e_smoke -q --no-cov` | pass (5 passed) | Reused from `verification/integrated.md` @ `9b400b49` |
| collector e2e | `$env:CI="true"; pytest tests/e2e/test_boolop_coverage_e2e.py tests/e2e/test_ternary_coverage_e2e.py -q --no-cov` | pass (16 passed) | `verification/integrated.md` @ `9b400b49` |
| typecheck | `echo 'no typecheck configured'` | n/a | Not configured in `conductor/workflow.md` |
| build | `python -m build` | pass (exit 0, wheel includes `coverage.gd` + `coverage_core.gd`) | `verification/integrated.md` @ `9b400b49` |

## Requirements

| ID | Implemented by | Verified by | Status |
| --- | --- | --- | --- |
| FR-1 | P1.T1 (`coverage_core.gd`) | `test_package.py`, `test_coverage_instrumentation_parses.py` | covered |
| FR-2 | P1.T2 (`coverage.gd`, `gd_tools_native_coverage.gd`), P3.T1 | `test_coverage_playtest.py`, `test_coverage_instrumentation_parses.py`, `test_coverage_instrumentation.gd` | covered |
| FR-3 | P1.T3 (`init.py`, 5 `NATIVE_ADDON` E2E modules) | `test_init.py`, `test_doctor.py`, `test_package.py`, `python -m build`, `e2e_smoke`, boolop/ternary E2E | covered |
| FR-4 | P2.T1 (`commands/coverage.py`, `coverage/playtest.py`), P3.T2 | `test_cli_coverage.py`, `test_coverage_playtest.py`, `test_coverage_playtest_cli.py` | covered |
| FR-5 | P2.T2 (`addon_check.py`) | `test_addon_check.py` | covered |
| NFR-1 | P1.T1, P1.T2 | Static inspection (`coverage_core.gd`, `coverage.gd`, `gd_tools_native_coverage.gd`) | covered |
| NFR-2 | P1.T2, P2.T1 | `test_coverage_playtest.py`, `test_coverage_playtest_cli.py`, `test_coverage_instrumentation_parses.py` | covered |
| AC-1 | P1.T1, P1.T2 | `test_package.py::test_coverage_addon_is_bundled`, `test_injection_port_tracks_the_collector` | covered |
| AC-2 | P1.T2, P1.T4, P3.T1 | `test_playtest_static_func_is_instrumented`, `test_playtest_warning_ignores_on_inferred_ternary`, `test_playtest_blank_line_body_indent` | covered |
| AC-3 | P1.T3, P1.T4 | `test_init.py`, `test_doctor.py`, `test_package.py`, `python -m build`, `e2e_smoke` | covered |
| AC-4 | P2.T1, P2.T3, P3.T2 | `test_cli_coverage.py`, `test_coverage_playtest.py`, `test_coverage_playtest_cli.py` | covered |
| AC-5 | P2.T2, P2.T3, P3.T3 | `test_addon_check.py`, `docs/USER_GUIDE.md` | covered |

## Findings

### Critical

- <none>

### High

- <none>

### Medium

- <none>

### Low

- <none> (Round 1 `F1` resolved in `verification/phase-R1.md`)

## Overrides

- <none>

## Plan compliance

All 3 phases (`24cc2c39`, `b6d598b8`, `9b400b49`) and 10 tasks (`P1.T1`–`P3.T3`) are verified with checkpoints and evidence reports. One outside-`Touches` deviation in Phase 2 (`tests/integration/test_coverage_playtest_cli.py` adding `GD_TOOLS_NO_UPDATE_CHECK=1` to `_run_cli`) was documented and accepted as the minimal fixture fix. Three pre-existing `"protocol_version": 3` test manifests in `tests/e2e/test_native_runtime.py` were captured out-of-scope as `RM-24`.

## Out of scope

- Pre-existing `protocol_version: 3` manifests in `tests/e2e/test_native_runtime.py` (captured in `conductor/roadmap.md` as `RM-24`).

## Debt

- <none>

## Doc sync

`none` — F1 only updated the CLI flag name (`--min-branch`) in the partial-measurement error text (`omissions.py` / `playtest.py`); `docs/USER_GUIDE.md` and `docs/ARCHITECTURE.md` already match.

## History

| Round | Verdict | Critical | High | Medium | Low | Fixed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | PASS WITH FINDINGS | 0 | 0 | 0 | 1 | 1 |
| 1 (post-fix) | PASS | 0 | 0 | 0 | 0 | 0 |
