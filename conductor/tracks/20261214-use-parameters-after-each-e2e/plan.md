# Fix pre-existing E2E failures: use_parameters case preflight and after_each error-status classification — Implementation Plan

> **Branch:** `fix/20261214-use-parameters-after-each-e2e`
> **Base:** `main` @ `fd7d5a969c83df506b4d6df0618e324015e47e1a`
>
> Phase states are `pending`, `in_progress`, `verified`, `failed`, or `blocked`.
> Only the primary agent writes this file. Phase subagents report results and the
> primary records them.

## Phase 1: Fix `use_parameters` Case-Selector Preflight Resolution

- **Goal:** Diagnose and fix why selecting `method[case]` (such as `test_item[beta]` on `NativeUseParametersSuite`) fails preflight with `"is not parameterized"`, while preserving rejection for genuinely non-parameterized methods.
- **Depends on:** none
- **Covers:** FR-1, NFR-1, AC-1, AC-2
- **Touches:** `src/gd_tools/addons/gd-tools-test/gd_tools_test_preflight.gd`, `src/gd_tools/addons/gd-tools-test/gd_tools_test_runner.gd`, `src/gd_tools/native_test/**`, `tests/e2e/test_native_cli.py`, `tests/unit/**`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/e2e/test_native_cli.py -k test_native_cli_selects_use_parameters_case_by_original_index`
- **Status:** pending
- **Result:** none
- **Checkpoint:** none
- **Evidence:** none

- [ ] **P1.T1: Diagnose and fix `use_parameters` case-selector resolution across discovery/preflight/runner** — covers: FR-1, NFR-1
- [ ] **P1.T2: Verify `test_native_cli_selects_use_parameters_case_by_original_index` and add unit/preflight regression tests (including negative non-parameterized / missing-case checks)** — covers: AC-1, AC-2

## Phase 2: Fix `after_each` Error-Status Classification & Full Verification

- **Goal:** Diagnose and fix why an `after_each()` cleanup failure is classified as `"failed"` (exit `1`) rather than `"error"` (exit `2`), and verify both E2E fixes and the entire test suite with zero deselections.
- **Depends on:** Phase 1
- **Covers:** FR-2, FR-3, NFR-2, NFR-3, AC-3, AC-4
- **Touches:** `src/gd_tools/addons/gd-tools-test/gd_tools_test_runner.gd`, `src/gd_tools/addons/gd-tools-test/gd_tools_test.gd`, `src/gd_tools/native_test/**`, `tests/e2e/test_native_cli.py`, `tests/unit/**`, `tests/integration/**`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest`
- **Status:** pending
- **Result:** none
- **Checkpoint:** none
- **Evidence:** none

- [ ] **P2.T1: Diagnose and fix `after_each` cleanup failure `"error"` classification and suite error precedence** — covers: FR-2, FR-3, NFR-2
- [ ] **P2.T2: Verify `test_native_cli_error_status_dominates_failed_in_both_orders` and add regression tests for hook failure classification** — covers: AC-3
- [ ] **P2.T3: Run full static, unit, integration, and E2E verification suite without deselections** — covers: NFR-3, AC-4
