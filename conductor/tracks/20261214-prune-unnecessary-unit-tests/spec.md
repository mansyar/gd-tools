# Prune unnecessary, dead-legacy, and brittle unit tests — Specification

> Requirements are stable. Once an `FR`, `NFR`, or `AC` ID is approved, do not
> renumber it. If a requirement is removed, mark it `Withdrawn` instead of
> deleting it.

## Overview

This chore track cleans up `tests/unit/`, `conftest.py`, `src/gd_tools/schema.py`,
`docs/gd-tools.schema.json`, and leftover `spike/` fixtures to remove stale
version pins, dead v0.6.0 GUT-era guard/fixture code, over-prescriptive CI YAML
meta-tests, redundant boilerplate tests, and `NO_COLOR`/`TERM=dumb` environment
fragility. Restoring a green, noise-free `tests/unit` suite unblocks Stage 1 CI
on `main` and prevents routine version bumps and CI updates from breaking tests.

## Problem / Motivation

Two pre-existing unit tests (`test_package_version_is_0_8_0` and
`test_checked_in_schema_snapshot_is_current`) are actively failing on `main`
(v0.10.0), failing GitHub Actions Stage 1 and causing Stages 2–3 to skip on every
PR. In addition, 21 Rich/ANSI terminal tests fail whenever `NO_COLOR=1` or
`TERM=dumb` is set in the runner environment, 268 leftover GUT `spike/` files
remain git-tracked solely for dead helpers in `conftest.py`, and historical
GUT-removal / CI-matrix meta-tests add friction without testing live product
behavior.

## Goals & Success Metrics

- **Goal:** Restore a 100% passing, environment-resilient `tests/unit` suite
  and remove obsolete legacy GUT fixtures/guards.
- **Metric:**
  - `CI=true pytest tests/unit -q` passes with `0` failures under both default
    environment variables and `NO_COLOR=1 TERM=dumb`.
  - Zero `SyntaxWarning` emitted during pytest collection/execution of `tests/`.
  - `ruff check src/ tests/`, `black --check src/ tests/`, and
    `CI=true pytest tests/integration -q` exit `0`.

## Scope

### In Scope

- Decouple `src/gd_tools/schema.py` (`generate_schema`) from `__version__` and
  regenerate `docs/gd-tools.schema.json` once while retaining
  `test_checked_in_schema_snapshot_is_current`.
- Remove hardcoded version/constant pin tests (`test_package_version_is_0_8_0`,
  `test_generate_schema_description_names_version`, 3x `PLAN_VERSION == 9`
  assertions), and replace `test_protocol_v4_is_current` with a Python ↔
  GDScript `PROTOCOL_VERSION` parity test.
- Remove dead vendored-GUT compatibility tests/helpers (`conftest.py`,
  `test_godot_requirement.py`), remove the git-tracked `spike/` directory (268
  files), delete `test_gut_removal_guards.py`, and consolidate non-duplicate
  behavioral coverage from `test_bridge_removal.py` and `test_removal_phase2.py`
  into their owning module test files before deleting both files.
- Delete `tests/unit/test_ci_matrix.py`.
- Trim misleading/duplicate boilerplate in `test_main.py`, `test_package.py`,
  and `test_errors.py`; fix the `\?` `SyntaxWarning` in
  `test_watch_observer.py`; and isolate ANSI/Rich tests from `NO_COLOR` /
  `TERM=dumb`.

### Out of Scope

- Editing `.github/workflows/ci.yml` or creating `LICENSE` (tracked in `RM-7`).
- Altering coverage calculation, instrumentation, or CLI feature behavior (`RM-3`).
- Refactoring production Rich output logic beyond test isolation and
  `schema.py` description decoupling.

## Functional Requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-1 | Decouple `generate_schema()` in `src/gd_tools/schema.py` from `__version__`, regenerate `docs/gd-tools.schema.json`, remove hardcoded `0.8.0` and `PLAN_VERSION == 9` pin tests while preserving config-drift and cache-invalidation tests, and replace `test_protocol_v4_is_current` with a live Python ↔ GDScript `PROTOCOL_VERSION` parity check against `gd_tools_test_runner.gd` and `gd_tools_test_preflight.gd`. | must |
| FR-2 | Delete dead vendored-GUT compatibility helpers in `conftest.py` and `test_godot_requirement.py`, remove tracked `spike/` fixtures, delete `test_gut_removal_guards.py`, and relocate any non-duplicate behavioral tests from `test_bridge_removal.py` and `test_removal_phase2.py` into `test_native_discovery.py`, `test_config.py`, `test_doctor.py`, and `test_migration_reporter.py` before deleting both historical files. | must |
| FR-3 | Delete the over-prescriptive CI YAML meta-test suite `tests/unit/test_ci_matrix.py`. | must |
| FR-4 | Trim misleading `*_test_stub_exit_code_2` and duplicate `TestMain` / trivial boilerplate in `test_main.py`, `test_package.py`, and `test_errors.py`; fix the `\?` `SyntaxWarning` in `test_watch_observer.py`; and isolate ANSI/Rich assertions in `test_output.py`, `test_cli.py`, `test_lint_runner.py`, `test_orchestrator.py`, `test_terminal_reporter.py`, and `test_test_results.py` from `NO_COLOR` and `TERM=dumb`. | must |

## Non-Functional Requirements

| ID | Requirement |
| --- | --- |
| NFR-1 | `ruff check src/ tests/`, `black --check src/ tests/`, `CI=true pytest tests/unit -q`, and `CI=true pytest tests/integration -q` must all exit `0` after the track completes. |
| NFR-2 | Preserving behavioral test coverage: deleting historical guard/bridge files must not drop unique coverage of `runtime = "gut"` rejection, `extends GutTest` discovery rejection, `doctor` legacy GUT advisory, `check_autoload` hint text, or `render_migration_report` guidance. |

## Acceptance Criteria

| ID | Criterion | Verifies |
| --- | --- | --- |
| AC-1 | `docs/gd-tools.schema.json` matches `generate_schema_text()` with no version string in `description`; `test_package_version_is_0_8_0`, `test_generate_schema_description_names_version`, and all 3 `PLAN_VERSION == 9` tests are removed; `test_native_protocol.py` verifies live Python ↔ GDScript `PROTOCOL_VERSION` parity. | FR-1 |
| AC-2 | `spike/` has 0 tracked files; `conftest.py` contains no `VENDORED_GUT_DIR` / `compatible_gut` helpers; `test_gut_removal_guards.py`, `test_bridge_removal.py`, and `test_removal_phase2.py` are deleted; all non-duplicate behavioral checks remain passing in owning unit test files. | FR-2 |
| AC-3 | `tests/unit/test_ci_matrix.py` is deleted and CI matrix YAML is not pinned by unit tests. | FR-3 |
| AC-4 | No `*_test_stub_exit_code_2` tests remain; no `SyntaxWarning` is emitted in `tests/unit/test_watch_observer.py`; `CI=true pytest tests/unit -q` passes with `0` failures both normally and with `NO_COLOR=1 TERM=dumb`. | FR-4 |

## Edge Cases

- Running Rich `Console(force_terminal=True, width=120)` on Windows with `TERM=dumb` enables `legacy_windows=True`, clamping table width to 80 columns and stripping ANSI color codes even when `NO_COLOR` is unset; terminal tests must clear both `NO_COLOR` and `TERM` (or construct consoles with `no_color=False, color_system="standard"`) as needed.
- Removing helpers from `conftest.py` and tests from `test_version.py` may leave unused imports (`re`, `PYPROJECT`, `tomllib`), which `ruff check` must validate cleanly.

## Dependencies

- **Tracks:** none
- **External:** none

## Open Questions & Assumptions

- **Assumption:** Historical `docs/` documents (`SPIKE_coverage_instrumentation.md`, `ARCHITECTURE.md`) may still mention the 2026-07 spike historically and are left untouched here (`RM-7` owns the docs truth pass).

## References

- `conductor/roadmap.md` (`RM-6`)
- `src/gd_tools/schema.py`, `docs/gd-tools.schema.json`, `conftest.py`, `tests/unit/`
