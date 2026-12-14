# Unify GDScript coverage collectors and fix playtest/addon parity — Implementation Plan

> **Branch:** `refactor/20261214-unify-coverage-collectors-playtest`
> **Base:** `main` @ `4ee1fdce067798b22139c4f629164696435ff259`
>
> Phase states are `pending`, `in_progress`, `verified`, `failed`, or `blocked`.
> Only the primary agent writes this file. Phase subagents report results and the
> primary records them.

## Phase 1: Core Extraction & Collector Unification

- **Goal:** Extract one canonical `coverage_core.gd` module under `src/gd_tools/addons/gd-tools-coverage/`, delegate both collectors to it, fix `static func` / `warning_ignores` / atomic write in `coverage.gd` + `_detect_body_indent` in `gd_tools_native_coverage.gd`, and update deployment and test fixtures.
- **Depends on:** none
- **Covers:** FR-1, FR-2, FR-3, NFR-1, NFR-2, AC-1, AC-2, AC-3
- **Touches:** `src/gd_tools/addons/gd-tools-coverage/coverage_core.gd`, `src/gd_tools/addons/gd-tools-coverage/coverage.gd`, `src/gd_tools/addons/gd-tools-test/gd_tools_native_coverage.gd`, `src/gd_tools/init.py`, `tests/unit/test_init.py`, `tests/unit/test_doctor.py`, `tests/unit/test_package.py`, `tests/fixtures/gdscript/test_coverage_instrumentation.gd`, `tests/integration/test_coverage_instrumentation_parses.py`, `tests/e2e/test_native_runtime.py`, `tests/e2e/test_native_preflight.py`, `tests/e2e/test_native_integration.py`, `tests/e2e/test_native_exitfirst_e2e.py`, `tests/e2e/test_native_snapshot.py`
- **Verification:** `pwsh -c "ruff check src/ tests/ && black --check src/ tests/ && $env:CI='true'; pytest tests/unit -q"`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** 24cc2c39
- **Evidence:** conductor/tracks/20261214-unify-coverage-collectors-playtest/verification/phase-1.md

- [x] **P1.T1: Extract unified coverage constants, branch validation, operand wrapping, _find_header_end, _detect_body_indent, _inject_trackers, _derive_short_arms/hits, and atomic JSON write into coverage_core.gd** — covers: FR-1
- [x] **P1.T2: Delegate gd_tools_native_coverage.gd and coverage.gd to coverage_core.gd and add class_name GdToolsCoverage static hit entrypoints, warning_ignores, and atomic writes in coverage.gd** — covers: FR-2
- [x] **P1.T3: Add coverage_core.gd to COVERAGE_ADDON_FILES in init.py and provision it in standalone NATIVE_ADDON E2E/integration helpers** — covers: FR-3
- [x] **P1.T4: Update init/doctor/package unit tests and GDScript instrumentation fixtures for unified core and GdToolsCoverage static tracking** — covers: FR-1, FR-2, FR-3

<!--
The primary appends after acceptance:
**Result:** verified
**Checkpoint:** <short-sha>
**Evidence:** conductor/tracks/20261214-unify-coverage-collectors-playtest/verification/phase-1.md
-->

## Phase 2: Playtest Gate & Startup Addon Version Parity

- **Goal:** Bring `gd-tools coverage run` (`playtest.py` + `commands/coverage.py`) and `check_addon_version()` (`addon_check.py`) to full parity with `gd-tools test --coverage`.
- **Depends on:** Phase 1
- **Covers:** FR-4, FR-5, AC-4, AC-5
- **Touches:** `src/gd_tools/coverage/playtest.py`, `src/gd_tools/commands/coverage.py`, `src/gd_tools/addon_check.py`, `tests/unit/test_addon_check.py`, `tests/unit/test_coverage_playtest.py`, `tests/unit/test_cli_coverage.py`
- **Verification:** `pwsh -c "ruff check src/ tests/ && black --check src/ tests/ && $env:CI='true'; pytest tests/unit -q"`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** b6d598b8
- **Evidence:** conductor/tracks/20261214-unify-coverage-collectors-playtest/verification/phase-2.md

- [x] **P2.T1: Enforce check_coverage_addon_gate(), _GDTCoverage autoload verification, godot_info.is_valid warning, and reconcile_omissions() partial-gate handling in commands/coverage.py and playtest.py** — covers: FR-4
- [x] **P2.T2: Extend check_addon_version() in addon_check.py to check both gd-tools-coverage and gd-tools-test _version.txt files** — covers: FR-5
- [x] **P2.T3: Add unit tests covering playtest addon/autoload/Godot gates, omission reconciliation, and addon_check gd-tools-test warnings** — covers: FR-4, FR-5

## Phase 3: Live Playtest Regression Tests & Documentation Sync

- **Goal:** Verify playtest `static func` instrumentation, `warning_ignores`, blank-line body indent, and playtest omission/gate behavior against Godot and sync documentation.
- **Depends on:** Phase 2
- **Covers:** FR-2, FR-4, FR-5, AC-2, AC-4, AC-5
- **Touches:** `tests/integration/test_coverage_playtest.py`, `tests/integration/test_coverage_playtest_cli.py`, `docs/ARCHITECTURE.md`, `docs/USER_GUIDE.md`
- **Verification:** `pwsh -c "ruff check src/ tests/ && black --check src/ tests/ && $env:CI='true'; pytest tests/unit -q && pytest tests/integration -q && pytest -m e2e_smoke -q"`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** 9b400b49
- **Evidence:** conductor/tracks/20261214-unify-coverage-collectors-playtest/verification/phase-3.md

- [x] **P3.T1: Add Godot playtest integration tests for static func instrumentation, warning_ignores on := expressions, and blank-line body indentation** — covers: FR-2
- [x] **P3.T2: Add playtest CLI integration tests verifying omission warnings, instrumented summary output, and --min exit-2 refusal on partial runs** — covers: FR-4
- [x] **P3.T3: Update docs/ARCHITECTURE.md and docs/USER_GUIDE.md for coverage_core.gd, playtest gate parity, and dual-addon startup checks** — covers: FR-1, FR-4, FR-5
