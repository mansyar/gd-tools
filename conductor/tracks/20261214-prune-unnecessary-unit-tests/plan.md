# Prune unnecessary, dead-legacy, and brittle unit tests — Implementation Plan

> **Branch:** `chore/20261214-prune-unnecessary-unit-tests`
> **Base:** `main` @ `1a372c7230d50fb7fb37afef603d30c48fa21053`
>
> Phase states are `pending`, `in_progress`, `verified`, `failed`, or `blocked`.
> Only the primary agent writes this file. Phase subagents report results and the
> primary records them.

## Phase 1: Version/Schema Decoupling, Dead Legacy-GUT Cleanup, and CI Matrix Removal

- **Goal:** Decouple schema snapshots from `__version__`, remove hardcoded version/constant pin tests and CI matrix meta-tests, delete dead GUT fixtures/guards/files (`spike/`, `conftest.py` helpers), and keep unique behavioral checks in their owning unit suites.
- **Depends on:** none
- **Covers:** FR-1, FR-2, FR-3, NFR-1, NFR-2, AC-1, AC-2, AC-3
- **Touches:** `src/gd_tools/schema.py`, `docs/gd-tools.schema.json`, `conftest.py`, `spike/**`, `tests/unit/test_version.py`, `tests/unit/test_schema.py`, `tests/unit/test_plan_generator.py`, `tests/unit/test_plan_generator_inference_ignores.py`, `tests/unit/test_plan_generator_ternary_spans.py`, `tests/unit/test_native_protocol.py`, `tests/unit/test_godot_requirement.py`, `tests/unit/test_gut_removal_guards.py`, `tests/unit/test_bridge_removal.py`, `tests/unit/test_removal_phase2.py`, `tests/unit/test_native_discovery.py`, `tests/unit/test_config.py`, `tests/unit/test_doctor.py`, `tests/unit/test_migration_reporter.py`, `tests/unit/test_ci_matrix.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit -k "version or schema or plan_generator or native_protocol or godot_requirement or native_discovery or config or doctor or migration" -q && CI=true pytest tests/integration -q`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** ad8b7e6
- **Evidence:** conductor/tracks/20261214-prune-unnecessary-unit-tests/verification/phase-1.md

- [x] **P1.T1: Decouple schema from `__version__` and remove hardcoded `0.8.0` version/schema tests** — covers: FR-1
  - [x] **P1.T1.1: Remove `__version__` from `generate_schema()` `description` in `src/gd_tools/schema.py` and regenerate `docs/gd-tools.schema.json`**
  - [x] **P1.T1.2: Delete `test_generate_schema_description_names_version` from `tests/unit/test_schema.py` while keeping `test_checked_in_schema_snapshot_is_current`**
  - [x] **P1.T1.3: Delete `test_package_version_is_0_8_0` and unused `PYPROJECT`/`tomllib` imports from `tests/unit/test_version.py`**
- [x] **P1.T2: Remove hardcoded `PLAN_VERSION == 9` pins and add live Python ↔ GDScript `PROTOCOL_VERSION` parity check** — covers: FR-1
  - [x] **P1.T2.1: Delete the three hardcoded `assert PLAN_VERSION == 9` tests from `test_plan_generator.py`, `test_plan_generator_inference_ignores.py`, and `test_plan_generator_ternary_spans.py`**
  - [x] **P1.T2.2: Replace `test_protocol_v4_is_current` in `tests/unit/test_native_protocol.py` with a parity check comparing `NATIVE_PROTOCOL_VERSION` against `const PROTOCOL_VERSION := <N>` in `gd_tools_test_runner.gd` and `gd_tools_test_preflight.gd`**
- [x] **P1.T3: Remove dead vendored-GUT fixtures/helpers, guard files, and consolidate historical removal tests** — covers: FR-2
  - [x] **P1.T3.1: Delete the 7 vendored-GUT tests in `tests/unit/test_godot_requirement.py`, remove `VENDORED_GUT_DIR` / `gut_required_godot_minor` / `require_gut_compatible` / `compatible_gut` (and unused `re` import) from `conftest.py`, and delete tracked `spike/` directory**
  - [x] **P1.T3.2: Delete `tests/unit/test_gut_removal_guards.py`**
  - [x] **P1.T3.3: Verify or relocate any non-duplicated behavioral checks from `test_bridge_removal.py` and `test_removal_phase2.py` into `test_native_discovery.py`, `test_config.py`, `test_doctor.py`, and `test_migration_reporter.py`, then delete both files**
- [x] **P1.T4: Delete `tests/unit/test_ci_matrix.py`** — covers: FR-3

## Phase 2: Boilerplate Trimming, Warning Fix, and `TERM=dumb`/`NO_COLOR` Isolation

- **Goal:** Trim misleading stub/duplicate boilerplate tests, fix the `SyntaxWarning` in `test_watch_observer.py`, and make all ANSI/Rich terminal unit tests pass deterministically regardless of `NO_COLOR` or `TERM=dumb`.
- **Depends on:** Phase 1
- **Covers:** FR-4, NFR-1, AC-4
- **Touches:** `tests/unit/test_main.py`, `tests/unit/test_package.py`, `tests/unit/test_errors.py`, `tests/unit/test_watch_observer.py`, `tests/unit/test_output.py`, `tests/unit/test_cli.py`, `tests/unit/test_lint_runner.py`, `tests/unit/test_orchestrator.py`, `tests/unit/test_terminal_reporter.py`, `tests/unit/test_test_results.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit -q`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** 5a9e275
- **Evidence:** conductor/tracks/20261214-prune-unnecessary-unit-tests/verification/phase-2.md

- [x] **P2.T1: Trim boilerplate tests and fix `SyntaxWarning`** — covers: FR-4
  - [x] **P2.T1.1: Remove `*_test_stub_exit_code_2` and duplicate `--version`/`--help` checks from `tests/unit/test_main.py`, plus trivial `test_version` (`test_package.py`) and `test_gd_tools_error_is_exception` (`test_errors.py`)**
  - [x] **P2.T1.2: Convert line 205 docstring in `tests/unit/test_watch_observer.py` to a raw string (`r"""..."""`) to eliminate the `SyntaxWarning`**
- [x] **P2.T2: Isolate ANSI color and Rich width tests from `NO_COLOR` and `TERM=dumb`** — covers: FR-4
  - [x] **P2.T2.1: Isolate `tests/unit/test_output.py` ANSI tests with clean env / explicit console options (`no_color=False, color_system="standard"`) and remove redundant raw-ANSI assertions from `test_cli.py`, `test_lint_runner.py`, `test_orchestrator.py`, and `test_test_results.py` (keeping all semantic text assertions)**
  - [x] **P2.T2.2: Isolate `tests/unit/test_terminal_reporter.py` against `NO_COLOR` and `TERM=dumb` so column headers, full `res://` filenames, and ANSI rate color assertions pass deterministically**
