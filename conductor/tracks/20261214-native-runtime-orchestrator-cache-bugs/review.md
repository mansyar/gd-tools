# Review: Fix critical native test runtime, orchestrator, and cache bugs

- **Track:** `20261214-native-runtime-orchestrator-cache-bugs`
- **Type:** `bug`
- **Branch:** `fix/20261214-native-runtime-orchestrator-cache-bugs`
- **Range:** `9b5b1266e5c8f599acf0494c53d9bba95eba63e8..78aa2743`
- **Date:** `2026-12-14T02:42:00+11:00`
- **Verdict:** `BLOCK`

## Summary

Eight of the ten bug fixes (`FR-1`–`FR-4`, `FR-6`, `FR-7`, `FR-9`, `FR-10`) are cleanly implemented and backed by passing regression tests. However, review identified one High finding (`F1`, `FR-5`/`AC-5`) where trimmed `use_parameters` case selectors discard the original case index so non-zero-index cases always run index `0` at runtime, and one Medium finding (`F2`, `FR-8`/`AC-8`) where `orchestrator.py` leaves `coverage_data_path` set to an unwritten file when `_merge_coverage_shards()` returns `False`. Both are localized, objective defects scheduled for Phase R1.

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| test (unit) | `Remove-Item Env:TERM -ErrorAction SilentlyContinue; $env:CI='true'; $env:PYTHONPATH="$PWD\src"; pytest tests/unit -k 'not (test_checked_in_schema_snapshot_is_current or test_package_version_is_0_8_0)' -q` | pass | `1857 passed, 3 skipped, 2 deselected` (`integrated.md`) |
| coverage | Included in unit run above (`--cov=gd_tools --cov-branch`) | pass | `94.86%` total (`5806` stmts / `247` miss, `1808` branches / `100` miss; gate `80/70`) |
| integration | `pytest --no-cov ... tests/integration -q` (Phase 3 reuse @ `2c948ed7`) | pass | `253 passed, 2 skipped` (`phase-3.md`, `integrated.md`) |
| e2e | `pytest --no-cov -m e2e_smoke -q` + Phase 1–2 E2E suites | pass | `5 passed` smoke; `133 passed` Phase 1 (`3` pre-existing protocol-3 deselected); `108 passed` Phase 2 |
| lint | `ruff check src/ tests/` | pass | `exit 0` (`integrated.md`) |
| format | `black --check src/ tests/` | pass | `204 files unchanged` (`integrated.md`) |
| typecheck | `echo 'no typecheck configured'` | n/a | Not configured in `workflow.md` |
| build | Not required in phase strategy | n/a | Not configured in Verification Strategy |

## Requirements

| ID | Implemented by | Verified by | Status |
| --- | --- | --- | --- |
| FR-1 / AC-1 | P1.T1 | `tests/e2e/test_native_runtime.py`, `tests/e2e/test_native_integration.py` | covered |
| FR-2 / AC-2 | P1.T2 | `tests/e2e/test_native_runtime.py` | covered |
| FR-3 / AC-3 | P1.T3 | `tests/e2e/test_native_snapshot.py` | covered |
| FR-4 / AC-4 | P1.T2 | `tests/e2e/test_native_runtime.py` (`F3` test gap on double-reload) | partial |
| FR-5 / AC-5 | P2.T1 | `tests/e2e/test_native_preflight.py` (`F1` gap on non-zero-index execution) | partial |
| FR-6 / AC-6 | P2.T2 | `tests/e2e/test_native_cli.py` | covered |
| FR-7 / AC-7 | P3.T1 | `tests/unit/test_native_exitfirst.py` | covered |
| FR-8 / AC-8 | P3.T1, P3.T2 | `tests/unit/test_native_orchestrator.py`, `tests/unit/test_native_command.py` (`F2` gap) | partial |
| FR-9 / AC-9 | P3.T3 | `tests/unit/test_native_preflight_cache.py`, `tests/unit/test_native_preflight_cache_integration.py` | covered |
| FR-10 / AC-10 | P3.T4 | `tests/unit/test_native_import_cache.py`, `tests/unit/test_native_import_cache_pipeline.py` | covered |
| NFR-1..NFR-3 | P1–P3 | `integrated.md` | covered |

## Findings

### Critical

- none

### High

- **F1 — Trimmed `use_parameters` case selectors always execute index `0` at runtime**
  - **File:** `src/gd_tools/addons/gd-tools-test/gd_tools_test_preflight.gd:292-304`, `src/gd_tools/addons/gd-tools-test/gd_tools_test_runner.gd:220-231`
  - **What:** `_apply_case_selectors()` trims `test["parameters"]["values"]` to the single matched value set without recording its original case index. `gd_tools_test_runner.gd` `_expand_test_cases()` then iterates `for case_index in (values as Array).size()` (`case_index = 0`), setting `case_data["parameters_index"] = 0`. Because `GdToolsTest.use_parameters()` indexes into the test body's local array/dict using `_gd_tools_case_index`, selecting any case at original index `N > 0` (e.g., `--test "test_item[beta]"`) executes index `0` (`"alpha"`) while labeling the result `test_item[beta]`.
  - **Why:** Breaks `FR-5` / `AC-5` for every `use_parameters` case after index `0` (and renames index-named non-scalar cases to `[0]`).
  - **Fix:** Add optional `indices: list[int] | None = None` to `NativeTestParameters` (`src/gd_tools/native_test/protocol.py`), record `selected_indices` in `_apply_case_selectors()` (`test["parameters"]["indices"] = selected_indices`), and in `_expand_test_cases()` read `original_index` from `parameters["indices"][case_index]` when present for both `PARAMETER_NAMING.case_suffix(...)` and `case_data["parameters_index"]`.
  - **Requirement:** `FR-5`, `AC-5`
  - **Test gap:** `tests/e2e/test_native_preflight.py:847-883` tests preflight only and selects index `0` (`[alpha]`); add an E2E test executing `--test "test_item[beta]"` (where `alpha` passes and `beta` fails, or vice versa) end-to-end through the runner/CLI.

### Medium

- **F2 — Failed coverage shard merge leaves non-existent `coverage_data_path` set on `NativeRunResult`**
  - **File:** `src/gd_tools/native_test/orchestrator.py:502-506`
  - **What:** `run_native_tests()` sets `merged_coverage_path = coverage_output` before calling `_merge_coverage_shards(coverage_shards, merged_coverage_path)` and never resets it to `None` when `_merge_coverage_shards()` returns `False` (without writing `coverage.json`).
  - **Why:** `command.py:413` calls `_generate_native_report()`, which checks `result.coverage_data_path is None`. When non-`None`, `reporter.read_coverage_json(result.coverage_data_path)` (`command.py:670`) raises `CoveragePlanError` (or reads stale `coverage.json`), aborting before `_to_test_result()`, JUnit XML, and `format_test_results()` render.
  - **Fix:** Assign `merged_coverage_path = coverage_output` only when `_merge_coverage_shards(coverage_shards, coverage_output)` returns `True` (leaving `merged_coverage_path = None` on failure).
  - **Requirement:** `FR-8`, `AC-8`
  - **Test gap:** Add unit tests in `tests/unit/test_native_orchestrator.py` and `tests/unit/test_native_command.py` verifying `coverage_data_path is None` when 0 shards load and that `run_native_test_command()` still renders results/JUnit XML and raises the `<coverage>` error.

### Low

- **F3 — No automated regression test for the double-reload `%` error path**
  - **File:** `src/gd_tools/addons/gd-tools-test/gd_tools_test.gd:478-486`
  - **What:** The parenthesized `%` fix in `_gd_tools_make_double()` is verified by code inspection only; no test forces `generated.reload()` to fail on a generated double.
  - **Why:** Future edits to that line lack automated test feedback.
  - **Fix:** Defer as Low (see Debt): reaching that branch requires a failing generated double script and is below `review.issues.min_severity: "medium"`.
  - **Requirement:** `FR-4`, `AC-4`
  - **Test gap:** `gd_tools_test.gd:478-486` uncovered by automated tests.

## Overrides

- none

## Plan compliance

All phases (`1`–`3`) and all 27 tasks are marked `[x]` with verified checkpoints (`9d88719`, `1f96f36`, `2c948ed7`) and evidence files (`phase-1.md`, `phase-2.md`, `phase-3.md`, `integrated.md`). Recorded deviations stay within the planned `Touches` files.

## Out of scope

- none

## Debt

- **F3 (Low):** `gd_tools_test.gd:478-486` double-reload error message formatting lacks an automated regression test (verified by inspection; not filed as a GitHub issue because severity `Low` is below `review.issues.min_severity: "medium"` in `conductor/workflow.md`).

## Doc sync

`pending`

## History

| Round | Verdict | Critical | High | Medium | Low | Fixed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | BLOCK | 0 | 1 | 1 | 1 | 0 |
