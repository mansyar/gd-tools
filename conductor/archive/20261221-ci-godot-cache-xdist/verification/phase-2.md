# Phase 2 Verification — Session-Imported Native E2E Fixture and xdist Verification

- **Track:** 20261221-ci-godot-cache-xdist
- **Phase:** 2
- **Date:** 2026-12-21
- **Branch:** t3/ci-godot-cache-xdist
- **Base commit:** 0e065a9f
- **Head commit (code):** d0776865
- **Result:** verified

## Commands

PowerShell does not parse the POSIX `CI=true` prefix, so `CI=true` was set via
`$env:CI='true'` before running pytest, with `GODOT_BIN=C:\Godot\godot.exe` and
`C:\Godot` prepended to `PATH` for the E2E conftest. Lint and format commands
ran unchanged from the repository root.

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | 0 | All checks passed! |
| static | `black --check src/ tests/` | 0 | 235 files would be left unchanged. |
| e2e (smoke, xdist) | `CI=true pytest tests/e2e/test_native_runtime.py -m "e2e and e2e_smoke" --no-cov -n 2 -q` | 0 | 2 passed in 10.66s |
| e2e (fixture regression) | `CI=true pytest tests/e2e/test_native_runtime.py::test_native_fixture_loads_without_gut --no-cov -q` | 0 | 1 passed in 3.73s |
| e2e (4-test xdist import measurement) | `CI=true pytest tests/e2e/test_native_runtime.py --no-cov -n 2 -q -p import_count_plugin -k "fixture_loads_without_gut or native_runner_executes_manifest or native_skipped_tests_report_status_and_reason or native_all_skipped_suite_exits_zero"` | 0 | 4 passed in 5.55s; 2 fixture imports logged (one per worker) |
| collection | `pytest tests/e2e/test_native_runtime.py --collect-only -q --no-cov` | 0 | 75 tests collected |
| collection | `pytest tests/e2e/test_native_runtime.py -m "e2e and e2e_smoke" --collect-only -q --no-cov` | 0 | 2/75 tests collected (73 deselected) |

## Import-Count Reduction

Before this phase, `_prepare_project` copied the raw fixture and called
`import_godot_project` on every test; `test_native_fixture_loads_without_gut`
duplicated that setup and imported again. All 75 collected tests imported the
project for their own copy, so a full run performed **75 imports** (per-test,
independent of worker count).

After this phase, the session-scoped `native_project_template` fixture builds
the pristine fixture (fixture project + `gd-tools-test` addon +
`gd-tools-coverage/coverage_core.gd`) and calls `import_godot_project` once
per pytest worker session; `_prepare_project` copies that imported template
with `shutil.copytree(..., symlinks=False)` into each test's `tmp_path`.
`test_native_fixture_loads_without_gut` also routes through the shared template
copy.

| Scope | Before | After |
| --- | --- | --- |
| Full module, serial | 75 imports | 1 import (1 worker session) |
| Full module, `-n 2` | 75 imports | at most 2 imports (1 per worker session) |
| Measured 4-test sample, `-n 2` | 4 imports | 2 imports (one per worker: `popen-gw0`, `popen-gw1`) |
| E2E smoke subset (2 tests), `-n 2` | 2 imports | 2 imports total, one per worker session (each worker owns one test; no per-test import inside a session) |

The instrumented smoke run logged two imports at worker template paths
`popen-gw0\native_template0\native_test_project` and
`popen-gw1\native_template0\native_test_project` (pytest temp run
`pytest-3433`). The 4-test measurement logged two imports for four tests
(`pytest-3435`), confirming imports scale with worker sessions, not tests.

## Fixture Isolation Evidence

After the instrumented smoke run (`pytest-3433`):

- Both worker templates contained the original fixture `test/` suite files plus
  Godot-generated `.uid` files and imported `.godot/`, and had **no**
  `.gd-tools/` directory.
- The worker copy used by `test_native_command_runs_real_coverage`
  (`popen-gw0\test_native_command_runs_real_0\native_test_project`) contained
  `.gd-tools/` created by that test; the template did not.
- The worker copy used by `test_native_parallel_run_matches_sequential_outcomes`
  (`popen-gw1\test_native_parallel_run_match0\native_test_project`) had its
  `test/` directory replaced with three `parallel_*_suite.gd` files and
  contained `.gd-tools/` plus `junit-*.xml` artifacts; the template still held
  the pristine fixture suite files and no artifacts.

This confirms mutations and artifacts stay in per-test copies while the
session template remains pristine and reusable by subsequent tests in the same
worker.

## Acceptance Criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| AC-3 | Native E2E suite invokes the shared template import at most once per pytest worker session; `_prepare_project` copies the imported template per test without calling `import_godot_project` per test; PR E2E smoke passes. | `tests/e2e/test_native_runtime.py` (`native_project_template`, `_prepare_project`); instrumented smoke and 4-test runs; verification command `2 passed` | passed |
| AC-4 | E2E commands include `-n 2`; xdist-enabled jobs complete without fixture/artifact collisions or new flakes. | Phase 1 workflow contract; local E2E smoke subset passes under `-n 2`; template/copy isolation inspection above; 4-test `-n 2` sample passes | passed (local; live CI matrix tracked in Phase 3) |

FR-2 (session template with `.godot/` and addons, isolated per-test copies) and
FR-3/NFR-5 (deterministic xdist behavior, maintainable helper, no new brittle
wall-clock assertions) are covered by the same code and verification runs.

## Evidence Paths

- `tests/e2e/test_native_runtime.py`
- `.conductor/evidence/import_count_plugin.py`
- `.conductor/evidence/import-count-smoke.log`
- `.conductor/evidence/import-count-4tests.log`

## Deviations

- None outside Touches. Only `tests/e2e/test_native_runtime.py` and this
  evidence file are tracked changes; measurement plugin and logs live under
  the gitignored `.conductor/evidence/` directory.
- PowerShell verification used `$env:CI='true'` and set `GODOT_BIN` /
  `C:\Godot` on `PATH` instead of a POSIX `CI=true` prefix, per the brief's
  Windows instruction; the checks run are identical.

## Notes

- No production (`src/`) or documentation changes were made.
- `native_project_template` is session-scoped and uses `tmp_path_factory`, so
  each xdist worker gets its own pre-imported template; no hardlinks or shared
  mutable state are copied between tests.
- No worker temp/artifact collisions were observed under `-n 2`, so P2.T2.2
  required no additional helper changes.

## Primary verification

- **Date:** 2026-12-21
- **Base:** `0e065a9f`
- **Commands (PowerShell):**
  - `ruff check src/ tests/` — exit 0; all checks passed.
  - `black --check src/ tests/` — exit 0; 235 files unchanged.
  - `$env:CI='true'; $env:GODOT_BIN='C:\Godot\godot.exe'; $env:PATH="C:\Godot;$env:PATH"; pytest tests/e2e/test_native_runtime.py -m "e2e and e2e_smoke" --no-cov -n 2 -q` — exit 0; 2 passed in 10.10s.
- **Scope:** Diff reviewed against the Phase 2 brief; only `tests/e2e/test_native_runtime.py` and this evidence file changed.
- **Result:** verified.
