# Fix pre-existing E2E failures: use_parameters case preflight and after_each error-status classification — Implementation Plan

> **Branch:** `t3/use-parameters-after-e2e`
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
- **Status:** verified
- **Result:** Root cause was not in the product code: the E2E harness preferred a globally installed `gd-tools.exe` (released `0.10.0`, 150 commits behind this checkout) over the tree under test, contradicting `pyproject.toml`'s `pythonpath = ["src"]` intent, so `use_parameters` selectors were resolved by a stale addon copy. The harness now runs `python -m gd_tools` with the checkout's `src` prepended to the subprocess `PYTHONPATH`; a unit test pins that resolution. AC-1 passes (only `test_item[beta]` fails, exit 1) and both AC-2 negatives still produce `is not parameterized` / `has no case`.
- **Checkpoint:** `851170a0` (phase 1 primary verification; implementation `5f32d6a3`, `9214efcf`, `7f3c66f3`)
- **Evidence:** [verification/phase-1.md](./verification/phase-1.md)

- [x] **P1.T1: Diagnose and fix `use_parameters` case-selector resolution across discovery/preflight/runner** — covers: FR-1, NFR-1
- [x] **P1.T2: Verify `test_native_cli_selects_use_parameters_case_by_original_index` and add unit/preflight regression tests (including negative non-parameterized / missing-case checks)** — covers: AC-1, AC-2

## Phase 2: Fix `after_each` Error-Status Classification & Full Verification

- **Goal:** Diagnose and fix why an `after_each()` cleanup failure is classified as `"failed"` (exit `1`) rather than `"error"` (exit `2`), and verify both E2E fixes and the entire test suite with zero deselections.
- **Depends on:** Phase 1
- **Covers:** FR-2, FR-3, NFR-2, NFR-3, AC-3, AC-4
- **Touches:** `src/gd_tools/addons/gd-tools-test/gd_tools_test_runner.gd`, `src/gd_tools/addons/gd-tools-test/gd_tools_test.gd`, `src/gd_tools/native_test/**`, `tests/e2e/test_native_cli.py`, `tests/unit/**`, `tests/integration/**`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest`
- **Status:** verified
- **Result:** Same negative finding as Phase 1: once the harness stopped exercising the stale installed release, AC-3 passed on this checkout unchanged, so no product code was modified. `gd_tools_test_runner.gd` already escalates `after_each` failures to `"error"`, keeps body diagnostics in the combined message, and `_record_test_result()` treats `"error"` as dominant over `"failed"`/`"timeout"`. The genuine gap was coverage, not behavior: a new `tests/e2e/test_native_integration.py` regression pins an `after_each()` failure that follows an already-failing body, asserting the test is `"error"` while both the body assertion and the cleanup failure stay visible in `message` and `diagnostics["failures"]`. Full suite: 2349 passed, 10 skipped, 0 failed, 0 deselected, 95.53% coverage.
- **Checkpoint:** `4d9fdc90` (implementation `2bbf284a`; primary verification re-ran the full suite green)
- **Evidence:** [verification/phase-2.md](./verification/phase-2.md)

- [x] **P2.T1: Diagnose and fix `after_each` cleanup failure `"error"` classification and suite error precedence** — covers: FR-2, FR-3, NFR-2
- [x] **P2.T2: Verify `test_native_cli_error_status_dominates_failed_in_both_orders` and add regression tests for hook failure classification** — covers: AC-3
- [x] **P2.T3: Run full static, unit, integration, and E2E verification suite without deselections** — covers: NFR-3, AC-4

## Phase R1: Review Fixes

- **Goal:** Resolve review findings F1, F2, F3: make the harness regression pin actually fail if checkout-first resolution regresses, cover the untested `after_each()` timeout classification, and classify a script error raised inside `after_each()` as that test's own `"error"` status rather than only escalating the suite.
- **Depends on:** Phase 2
- **Covers:** F1, F2, F3
- **Touches:** `tests/unit/test_native_cli_harness.py`, `tests/e2e/test_native_integration.py`, `src/gd_tools/addons/gd-tools-test/gd_tools_test_runner.gd`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest`
- **Status:** verified
- **Result:** F1 now pins checkout-first resolution against a competing console script beside `sys.executable` and covers the installed-script fallback; F2 covers the `after_each()` timeout path; F3 captures the `after_each` error trap so a hook script error marks that test `"error"` (body diagnostics preserved) instead of only escalating the suite.
- **Checkpoint:** 82bdeae4
- **Evidence:** [verification/phase-R1.md](./verification/phase-R1.md)

- [x] **R1.T1: Resolve F1 - pin checkout-first resolution against a competing console script and cover the installed-CLI fallback** - covers: F1
- [x] **R1.T2: Resolve F2 - cover `after_each()` timeout classification after a failing body** - covers: F2
- [x] **R1.T3: Resolve F3 - classify `after_each()` script errors as the test's own `"error"` status** - covers: F3
