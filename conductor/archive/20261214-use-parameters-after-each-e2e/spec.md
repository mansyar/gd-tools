# Fix pre-existing E2E failures: use_parameters case preflight and after_each error-status classification — Specification

> Requirements are stable. Once an `FR`, `NFR`, or `AC` ID is approved, do not
> renumber it. If a requirement is removed, mark it `Withdrawn` instead of
> deleting it.

## Overview

Fix two pre-existing native CLI E2E test failures on `main` captured as roadmap item `RM-25` during `20261214-assertions-doubler-snapshots-godot-types`:
1. `tests/e2e/test_native_cli.py::test_native_cli_selects_use_parameters_case_by_original_index` fails during preflight with exit code `2` and `Suite 'res://test/use_parameters_suite.gd' test method 'test_item' is not parameterized` instead of executing only the `[beta]` case and exiting `1`.
2. `tests/e2e/test_native_cli.py::test_native_cli_error_status_dominates_failed_in_both_orders` reports an `after_each` cleanup failure as `"failed"` (CLI exit code `1`) rather than `"error"` (CLI exit code `2`).

## Problem / Motivation

Default `pytest` / `CI=true pytest` runs exit `1` on `main` because both `tests/e2e/test_native_cli.py` tests fail reliably when Godot is installed. Restoring green default E2E runs unblocks clean full-suite verification prior to `v1.0.0` release hardening (`RM-7`) and ensures both `use_parameters` case filtering and `after_each` cleanup error precedence uphold the native test runtime contract.

## Reproduction Steps

1. **Bug 1 (`use_parameters` case preflight):**
   - Run `pytest tests/e2e/test_native_cli.py -k test_native_cli_selects_use_parameters_case_by_original_index` (invokes `gd-tools --quiet test --suite NativeUseParametersSuite --test test_item[beta]`).
   - **Expected:** Preflight recognizes `test_item` in `tests/fixtures/projects/native_test_project/test/use_parameters_suite.gd` as parameterized via `use_parameters(["alpha", "beta"])`, selects index `1` (`beta`), runs `test_item[beta]`, fails its assertion, and exits `1` with `[("test_item[beta]", "failed")]`.
   - **Actual:** CLI exits `2` reporting `Suite 'res://test/use_parameters_suite.gd' test method 'test_item' is not parameterized`.
2. **Bug 2 (`after_each` error-status classification):**
   - Run `pytest tests/e2e/test_native_cli.py -k test_native_cli_error_status_dominates_failed_in_both_orders` (runs `NativeMixedFailedFirstSuite` and `NativeMixedErrorFirstSuite` where one test fails cleanly and another passes its body but triggers a failure in `after_each()`).
   - **Expected:** The test whose `after_each()` fails is classified as `"error"`, elevating suite and artifact index status to `"error"` and exiting `2` regardless of test declaration order.
   - **Actual:** The `after_each()` failure yields `"failed"` (exit code `1`).

## Goals & Success Metrics

- **Goal:** Eliminate both pre-existing `tests/e2e/test_native_cli.py` failures with minimal, root-cause fixes and durable regression tests.
- **Metric:** Both `test_native_cli_selects_use_parameters_case_by_original_index` and `test_native_cli_error_status_dominates_failed_in_both_orders` pass consistently against Godot, and the full `CI=true pytest` suite passes with zero deselections and >= 80% line / >= 70% branch coverage.

## Scope

### In Scope

- Root-cause investigation and fix for `use_parameters` single-case selection (`method[case]`) across native preflight/runner and any Python manifest/discovery handling involved.
- Root-cause investigation and fix for `after_each` failure classification as `"error"` (and suite-level `error` > `failed` precedence) across `gd_tools_test_runner.gd` / `gd_tools_test.gd` / Python result processing as needed.
- Focused unit/runtime regression tests ensuring neither bug can silently regress when Godot is absent or present.

### Out of Scope

- Fixing unrelated roadmap test issues (`RM-20` `TERM=dumb` Rich width clamping in `test_coverage_playtest_cli.py`, `RM-24` stale `protocol_version 3` manifests in `test_native_runtime.py`).
- Refactoring `parameterize` or adding new parameterization APIs (`RM-17`).

## Functional Requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-1 | Preflight and runner must recognize `use_parameters(...)` declarations on test methods when targeted by a `method[case]` selector (such as `test_item[beta]`), preserve original case indices (`indices`), and execute only the selected case with exit/result status matching that case's outcome. | must |
| FR-2 | A test whose `after_each()` hook records assertion failures, script errors, or times out must classify that test's status as `"error"` (not `"failed"`), while keeping any preceding test-body failure diagnostics visible. | must |
| FR-3 | Suite and run summary aggregation must classify any suite containing at least one `"error"` test as `"error"` (CLI exit code `2`) regardless of whether failed tests precede or follow errored tests. | must |

## Non-Functional Requirements

| ID | Requirement |
| --- | --- |
| NFR-1 | Fixes must keep non-parameterized `method[case]` rejection working properly (unparameterized methods still fail preflight with `"is not parameterized"`). |
| NFR-2 | Preserves existing normal test-body failure (`"failed"`, exit `1`) and `before_each` / `after_each` timeout/script-error diagnostics across Godot 4.5+. |
| NFR-3 | Full test suite (`ruff check`, `black --check`, `CI=true pytest`) passes cleanly without `--deselect`. |

## Acceptance Criteria

| ID | Criterion | Verifies |
| --- | --- | --- |
| AC-1 | `test_native_cli_selects_use_parameters_case_by_original_index` passes (CLI exits `1`, JUnit and native result contain only `test_item[beta]` as `failed`). | FR-1, NFR-1 |
| AC-2 | Unparameterized `method[case]` selectors still fail preflight with `"is not parameterized"`. | NFR-1 |
| AC-3 | `test_native_cli_error_status_dominates_failed_in_both_orders` passes (both `NativeMixedFailedFirstSuite` and `NativeMixedErrorFirstSuite` exit `2` with `status == "error"` and exact per-test statuses). | FR-2, FR-3, NFR-2 |
| AC-4 | `ruff check src/ tests/`, `black --check src/ tests/`, and full `CI=true pytest` pass with zero failures and no deselections. | NFR-3 |

## Edge Cases & Failure Modes

- Case selection with `use_parameters` declared using dictionary keys vs. array literals, or multi-line formatting inside the test body.
- Case selection where `method[unknown_case]` targets a parameterized `use_parameters` method (must report `"has no case '[...]'"`, not `"is not parameterized"`).
- `after_each()` failure occurring after a passing test body vs. after an already-failing test body, and when paired with `auto_free` cleanup or `expect_push_error()` checks.

## Dependencies

- None (`depends_on: []`). Origin: `implement:20261214-assertions-doubler-snapshots-godot-types` (`RM-25`).

## Open Questions & Assumptions

- Assumption: No changes to public CLI flags or `gd-tools.toml` configuration schema are required; this track only repairs runtime/preflight/classification behavior to match existing E2E contracts.

## References

- [tests/e2e/test_native_cli.py](../../../tests/e2e/test_native_cli.py)
- [tests/fixtures/projects/native_test_project/test/use_parameters_suite.gd](../../../tests/fixtures/projects/native_test_project/test/use_parameters_suite.gd)
- [src/gd_tools/addons/gd-tools-test/gd_tools_test_preflight.gd](../../../src/gd_tools/addons/gd-tools-test/gd_tools_test_preflight.gd)
- [src/gd_tools/addons/gd-tools-test/gd_tools_test_runner.gd](../../../src/gd_tools/addons/gd-tools-test/gd_tools_test_runner.gd)
