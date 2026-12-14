## Summary

Eliminates ~500 lines of duplicated GDScript instrumentation logic between `coverage.gd` and `gd_tools_native_coverage.gd` by extracting a single stateless `coverage_core.gd` module under `src/gd_tools/addons/gd-tools-coverage/`. Fixes playtest/native/startup parity across `static func` tracking (`class_name GdToolsCoverage` static storage), `warning_ignores` injection, atomic JSON writes, blank-line-tolerant `_detect_body_indent`, `gd-tools coverage run` addon/autoload/Godot/omission gates, and dual-addon `check_addon_version()` checks.

## Track

- **ID:** `20261214-unify-coverage-collectors-playtest`
- **Type:** `refactor`
- **Spec:** [`conductor/archive/20261214-unify-coverage-collectors-playtest/spec.md`](conductor/archive/20261214-unify-coverage-collectors-playtest/spec.md)
- **Plan:** [`conductor/archive/20261214-unify-coverage-collectors-playtest/plan.md`](conductor/archive/20261214-unify-coverage-collectors-playtest/plan.md)
- **Review:** [`conductor/archive/20261214-unify-coverage-collectors-playtest/review.md`](conductor/archive/20261214-unify-coverage-collectors-playtest/review.md)

## What happened

| Phase | Goal | Result | Checkpoint | Notes |
| --- | --- | --- | --- | --- |
| 1: Core Extraction & Collector Unification | Extract `coverage_core.gd`, delegate both collectors, add `GdToolsCoverage` static storage / `warning_ignores` / atomic writes, update `init.py` & E2E helpers | verified | `24cc2c39` | Only Touches-listed `NATIVE_ADDON` E2E helpers needed updates |
| 2: Playtest Gate & Startup Addon Version Parity | Enforce `check_coverage_addon_gate()`, `_GDTCoverage` autoload check, `godot_info.is_valid` warning, `reconcile_omissions()` partial exit-2 gate, and dual-addon `check_addon_version()` | verified | `b6d598b8` | Added `GD_TOOLS_NO_UPDATE_CHECK=1` to `test_coverage_playtest_cli.py` `_run_cli` fixture |
| 3: Live Playtest Regression Tests & Documentation Sync | Verify playtest `static func`, `warning_ignores`, blank-line body indent, and CLI omission gates against Godot; sync `ARCHITECTURE.md` & `USER_GUIDE.md` | verified | `9b400b49` | Live Godot integration + CLI omission tests added |
| R1: Review Fixes | Resolve Round 1 finding `F1` (`--min-branch` flag name in partial-measurement refusal message) | verified | `187497f7` | Trivial-Fix Fast Path (`omissions.py`, `playtest.py`, `test_coverage_playtest.py`) |

## Requirements

- [x] `FR-1` — Shared `coverage_core.gd` module (`KNOWN_BRANCH_TYPES`, wrapping, header/indent detection, `_inject_trackers`, short-circuit derivation, atomic JSON write) (test: `tests/integration/test_coverage_instrumentation_parses.py`)
- [x] `FR-2` — Both collectors preload `coverage_core.gd`; `GdToolsCoverage` static hit entrypoints/storage, `warning_ignores`, atomic write, native `_detect_body_indent` (test: `tests/integration/test_coverage_playtest.py`)
- [x] `FR-3` — `"coverage_core.gd"` in `COVERAGE_ADDON_FILES` (`init.py`) and standalone `NATIVE_ADDON` E2E helpers (test: `tests/unit/test_init.py`, `tests/unit/test_doctor.py`, `tests/unit/test_package.py`)
- [x] `FR-4` — `gd-tools coverage run` addon gate, `_GDTCoverage` autoload verification, Godot version warning, and `reconcile_omissions()` partial exit-2 gate (test: `tests/unit/test_cli_coverage.py`, `tests/unit/test_coverage_playtest.py`, `tests/integration/test_coverage_playtest_cli.py`)
- [x] `FR-5` — `check_addon_version()` checks both `gd-tools-coverage/_version.txt` and `gd-tools-test/_version.txt` (test: `tests/unit/test_addon_check.py`)
- [x] `NFR-1` — Zero duplicate instrumentation/wrapping/short-circuit logic across `.gd` collectors
- [x] `NFR-2` — Backward-compatible `_GDTCoverage` node API and unchanged `PLAN_VERSION` (`10`) / `NATIVE_PROTOCOL_VERSION` (`4`)
- [x] `AC-1`–`AC-5` — All acceptance criteria verified across unit, integration, and E2E suites

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| Static (lint) | `ruff check src/ tests/` | pass | `conductor/archive/20261214-unify-coverage-collectors-playtest/verification/integrated.md` |
| Static (format) | `black --check src/ tests/` | pass (202 files unchanged) | `conductor/archive/20261214-unify-coverage-collectors-playtest/verification/integrated.md` |
| Unit + coverage | `$env:CI="true"; pytest tests/unit -q` | pass (1881 passed, 3 skipped, 94.97% >= 80%) | `conductor/archive/20261214-unify-coverage-collectors-playtest/verification/phase-R1.md` |
| Integration | `$env:CI="true"; pytest tests/integration -q --no-cov` | pass (122 passed; `test_coverage_playtest_cli.py` re-verified 5 passed post-R1) | `conductor/archive/20261214-unify-coverage-collectors-playtest/verification/integrated.md` |
| E2E smoke | `$env:CI="true"; pytest -m e2e_smoke -q --no-cov` | pass (5 passed) | `conductor/archive/20261214-unify-coverage-collectors-playtest/verification/integrated.md` |
| Collector E2E | `$env:CI="true"; pytest tests/e2e/test_boolop_coverage_e2e.py tests/e2e/test_ternary_coverage_e2e.py -q --no-cov` | pass (16 passed) | `conductor/archive/20261214-unify-coverage-collectors-playtest/verification/integrated.md` |
| Build | `python -m build` | pass (`gd_tools_cli-0.10.0` wheel includes `coverage_core.gd`) | `conductor/archive/20261214-unify-coverage-collectors-playtest/verification/integrated.md` |

## Review

- **Verdict:** `PASS`
- **Rounds:** 1
- **Fixed:** 1 finding (`F1`: `--min-branch` flag name in partial-measurement refusal message)
- **Accepted/deferred:** 0

## Deviations and risks

- `tests/integration/test_coverage_playtest_cli.py` (`_run_cli`): passes `GD_TOOLS_NO_UPDATE_CHECK=1` so the fixture deploying the coverage addon without `_version.txt` or `gd-tools-test` exercises playtest launch end to end (same pattern as E2E suites).
- Extended E2E check on `tests/e2e/test_native_runtime.py` surfaced pre-existing `"protocol_version": 3` manifests failing against `NATIVE_PROTOCOL_VERSION = 4` (unrelated to this track; captured as `RM-24`).

## Follow-ups

- `RM-24` in `conductor/roadmap.md`: Update stale `protocol_version: 3` manifests in `tests/e2e/test_native_runtime.py` to `protocol_version: 4`.

## Rollback

```bash
# Merge commit
git revert --no-edit -m 1 <merge-commit>

# Squash commit
git revert --no-edit <squash-commit>
```

No schema, config, or protocol migrations (`PLAN_VERSION` remains `10`, `NATIVE_PROTOCOL_VERSION` remains `4`). Existing projects should run `gd-tools init` so `addons/gd-tools-coverage/coverage_core.gd` is deployed before running coverage.
