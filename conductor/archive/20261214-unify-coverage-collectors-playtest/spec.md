# Unify GDScript coverage collectors and fix playtest/addon parity — Specification

> Requirements are stable. Once an `FR`, `NFR`, or `AC` ID is approved, do not
> renumber it. If a requirement is removed, mark it `Withdrawn` instead of
> deleting it.

## Overview

Eliminate ~500 lines of duplicated GDScript instrumentation logic between `coverage.gd` and `gd_tools_native_coverage.gd` by extracting a single canonical `coverage_core.gd` module under `src/gd_tools/addons/gd-tools-coverage/`, while fixing playtest/native/startup parity (`static func` support, `warning_ignores`, atomic JSON writes, blank-line `_detect_body_indent`, `coverage run` omission/addon/Godot gates, and `gd-tools-test` startup version check).

## Problem / Motivation

The native collector (`gd_tools_native_coverage.gd`) and playtest collector (`coverage.gd`) duplicate hundreds of lines of tracker injection, span wrapping, short-circuit derivation, and header parsing logic. Because every bug fix has to be ported twice, dangerous drift persists: playtest `coverage.gd` breaks `static func` methods (autoload Node singleton lookup), drops `warning_ignores` (`:=` variant inference failures), and writes JSON non-atomically, while native `gd_tools_native_coverage.gd` lacks blank-line `_detect_body_indent`. Meanwhile `gd-tools coverage run` skips addon, autoload, Godot version, and omission reconciliation gates, and CLI startup (`addon_check.py`) checks only `gd-tools-coverage` instead of both addons.

## Goals & Success Metrics

- **Goal:** Establish a single shared GDScript instrumentation core with full feature parity across native tests, playtest coverage, and startup addon validation.
- **Metric:** Zero duplicated instrumentation/wrapping/short-circuit code between `.gd` collectors; all unit, playtest integration, and E2E collector suites pass.

## Scope

### In Scope

- Extracting `src/gd_tools/addons/gd-tools-coverage/coverage_core.gd` containing shared branch constants, branch-type validation, operand wrapping, header scanning, `_detect_body_indent`, `_inject_trackers` (`warning_ignores` + tracker symbol), `_derive_short_arms`/`_derive_short_hits`, payload assembly, and atomic JSON writes.
- Refactoring both `coverage.gd` (`class_name GdToolsCoverage` with static hit entrypoints backed by static hit storage shared with `_GDTCoverage`, `warning_ignores`, and atomic writes) and `gd_tools_native_coverage.gd` (inheriting `_detect_body_indent`) to preload and delegate to `res://addons/gd-tools-coverage/coverage_core.gd`.
- Adding `"coverage_core.gd"` to `COVERAGE_ADDON_FILES` in `src/gd_tools/init.py` (deployment & `doctor.py`) and provisioning `coverage_core.gd` in isolated `NATIVE_ADDON` test helpers under `tests/`.
- Updating `commands/coverage.py` and `coverage/playtest.py` to enforce `check_coverage_addon_gate()`, `_GDTCoverage` autoload check, `godot_info.is_valid` warning, and `reconcile_omissions(plan, data)` (including `--min` / `--min-branch` exit-2 partial-measurement refusal).
- Extending `check_addon_version()` in `addon_check.py` to check both `gd-tools-coverage/_version.txt` and `gd-tools-test/_version.txt`.
- Updating affected unit, integration, E2E tests and docs (`ARCHITECTURE.md`, `USER_GUIDE.md`).

### Out of Scope

- Editor plugin heatmap/dock fixes (`RM-5`).
- Rewriting single-line inline blocks or multi-line lambda AST coverage (`RM-16`).
- Changing `PLAN_VERSION` (`10`) or `NATIVE_PROTOCOL_VERSION` (`4`).

## Functional Requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-1 | Extract shared coverage constants (`KNOWN_BRANCH_TYPES`), branch-type validation, expression operand wrapping, `_find_header_end`, `_detect_body_indent`, `_inject_trackers` (supporting `warning_ignores` and configurable tracker call target), `_derive_short_arms`/`_derive_short_hits`, and atomic JSON write into one canonical `src/gd_tools/addons/gd-tools-coverage/coverage_core.gd` module. | must |
| FR-2 | Refactor `gd_tools_native_coverage.gd` and `coverage.gd` to preload `res://addons/gd-tools-coverage/coverage_core.gd` and delegate shared logic; preserve `_detect_body_indent` in native instrumentation; enable `static func` tracking (`class_name GdToolsCoverage` static hit entrypoints shared with `_GDTCoverage`), `warning_ignores`, and atomic JSON writes in `coverage.gd`. | must |
| FR-3 | Register `"coverage_core.gd"` in `COVERAGE_ADDON_FILES` in `src/gd_tools/init.py` so `gd-tools init` and `doctor.py` deploy and verify it, and update isolated `NATIVE_ADDON`-only test helpers in `tests/` to include `addons/gd-tools-coverage/coverage_core.gd`. | must |
| FR-4 | Update `commands/coverage.py` and `coverage/playtest.py` so `gd-tools coverage run` enforces `check_coverage_addon_gate()`, verifies `_GDTCoverage` autoload registration in `project.godot`, warns when `not godot_info.is_valid`, and runs `reconcile_omissions(plan, data)` with instrumented-set reporting and exit-2 gating on partial `--min` runs. | must |
| FR-5 | Update `check_addon_version()` in `addon_check.py` to check both `gd-tools-coverage/_version.txt` and `gd-tools-test/_version.txt` on CLI startup (respecting `GD_TOOLS_NO_UPDATE_CHECK=1`). | must |

## Non-Functional Requirements

| ID | Requirement |
| --- | --- |
| NFR-1 | Single-source maintainability: zero duplicate copies of `_inject_trackers`, `_wrap_expression_operands`, `_find_header_end`, `_detect_body_indent`, or `_derive_short_arms` across `.gd` files. |
| NFR-2 | Backward compatibility: playtest driver access via `root.get_node("_GDTCoverage")` (`get_hits()`, `set_active()`, `reset()`, `get_omitted()`, `notification()`) continues working seamlessly, and `PLAN_VERSION` / `NATIVE_PROTOCOL_VERSION` remain unchanged. |

## Acceptance Criteria

| ID | Criterion | Verifies |
| --- | --- | --- |
| AC-1 | Both `coverage.gd` and `gd_tools_native_coverage.gd` preload `res://addons/gd-tools-coverage/coverage_core.gd` with shared instrumentation/wrapping/short-circuit logic residing in `coverage_core.gd`. | FR-1, NFR-1 |
| AC-2 | Playtest coverage instruments `static func` methods, `:=` declarations carrying `warning_ignores`, and blank-line bodies accurately with zero spurious omissions, writing output atomically; native coverage injects blank-line bodies using `_detect_body_indent`. | FR-2, NFR-2 |
| AC-3 | `gd-tools init`, `gd-tools doctor`, package tests, and standalone E2E/integration suites deploy/find `coverage_core.gd` and pass. | FR-3 |
| AC-4 | `gd-tools coverage run` enforces `check_coverage_addon_gate()`, checks `_GDTCoverage` autoload registration and Godot version validity, and runs `reconcile_omissions()` identically to `gd-tools test --coverage`. | FR-4, NFR-2 |
| AC-5 | `check_addon_version()` warns on missing or outdated `gd-tools-test` addon in addition to `gd-tools-coverage`. | FR-5 |

## Edge Cases

- Calling `GdToolsCoverage.hit(...)` inside a `static func` before `_GDTCoverage` is active returns early via static `_active` without touching Node instance state; activating playtest/hook enables static collection identically for both instance and static callers.
- Running `coverage.gd` `_notification(NOTIFICATION_WM_CLOSE_REQUEST)` or periodic snapshot flushes concurrently with file reads uses atomic `.tmp` + `DirAccess.rename_absolute` without truncating `coverage.json`.
- Test suites calling `init` vs isolated `shutil.copytree(COVERAGE_ADDON)` vs isolated `NATIVE_ADDON` setup all resolve `res://addons/gd-tools-coverage/coverage_core.gd`.

## Dependencies

- **Tracks:** `20261214-coverage-accuracy-report-fixes` (`RM-3`, merged on `main`)
- **External:** Godot 4.5+ binary for playtest integration and E2E collector verification.

## Open Questions & Assumptions

- **Decision (confirmed):** Canonical `coverage_core.gd` resides at `src/gd_tools/addons/gd-tools-coverage/coverage_core.gd` (no duplicate file in `gd-tools-test/`).
- **Decision (confirmed):** Full playtest gate parity (`playtest.py` + `commands/coverage.py`) and dual-addon `check_addon_version()` in `addon_check.py` are included.
- **Assumption:** Updating legacy GDScript unit expectations in `tests/fixtures/gdscript/test_coverage_instrumentation.gd` (if tracker call target changes from `_GDTCoverage.hit` to `GdToolsCoverage.hit`) keeps all collector instrumentation specs aligned cleanly.

## References

- Roadmap item `RM-4` in `conductor/roadmap.md`
- `src/gd_tools/addons/gd-tools-coverage/coverage.gd`
- `src/gd_tools/addons/gd-tools-test/gd_tools_native_coverage.gd`
- `src/gd_tools/init.py`
- `src/gd_tools/coverage/playtest.py`
- `src/gd_tools/commands/coverage.py`
- `src/gd_tools/addon_check.py`
