# Phase R1 Verification — Review Fixes F1 (Trimmed Case Index) and F2 (Coverage Merge Path)

- Track: 20261214-native-runtime-orchestrator-cache-bugs
- Phase: R1 (review fixes)
- Date: 2026-12-14
- Branch: `fix/20261214-native-runtime-orchestrator-cache-bugs`
- Base commit: `1536059617157ce9adfef565ee9c2c82ea64ea70`
- Head commit (code): `dd832b8ad3df82c0e6ef24f885853d3b9c55c35a`
  - F1: `5f031521a5ad241d74cbc64a6b3668bc365d560b` — fix(native): Carry original case indices for trimmed parameter selectors
  - F2: `dd832b8ad3df82c0e6ef24f885853d3b9c55c35a` — fix(native): Leave coverage path unset when shard merge fails
- Result: verified

## Commands

All commands ran synchronously in the foreground on Windows `pwsh` with
`Remove-Item Env:TERM -ErrorAction SilentlyContinue`, `$env:CI="true"`,
`$env:PYTHONPATH="$PWD\src"`, and `$env:GODOT_BIN="C:\Godot\godot.exe"` set.
Subset pytest runs add `--no-cov` so the configured coverage gate does not
fail partial-suite runs.

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| RED (targeted, pre-fix) | `python -m pytest --no-cov -q tests/unit/test_native_protocol.py -k "indices or allows_empty_value_sets"` | 1 | 2 failed (`indices` extra-forbidden / attribute missing), 2 passed |
| RED (targeted, pre-fix) | `python -m pytest --no-cov -q tests/unit/test_native_orchestrator.py -k coverage_path_none` | 1 | 1 failed — `coverage_data_path` was the unwritten merged path instead of `None` |
| RED (E2E discrimination) | GDScript preflight/runner changes temporarily stashed, then `python -m pytest --no-cov -q tests/e2e/test_native_cli.py -k original_index` | 1 | 1 failed — `test_item[beta]` wrongly **passed** (exit 0, 1 passed) because the trimmed list resolved index 0 (`alpha`); stash popped and fix restored unchanged |
| GREEN (targeted) | `python -m pytest --no-cov -q tests/unit/test_native_protocol.py tests/unit/test_native_orchestrator.py tests/unit/test_native_command.py` | 0 | 138 passed, 2 skipped |
| GREEN (targeted) | `python -m pytest --no-cov -q tests/e2e/test_native_preflight.py -k case_selector` | 0 | 4 passed (both updated `[0]` assertions, new `[1]` beta test, invalid-selector rejection) |
| GREEN (targeted) | `python -m pytest --no-cov -q tests/e2e/test_native_cli.py -k original_index` | 0 | 1 passed |
| Lint | `ruff check src/ tests/` | 0 | All checks passed |
| Format | `black --check src/ tests/` | 0 | 204 files would be left unchanged (two touched test files reformatted with `black` before the final check) |
| Full verification | `ruff check src/ tests/ && black --check src/ tests/ && python -m pytest --no-cov tests/integration/test_coverage_instrumentation_parses.py tests/unit/test_native_protocol.py tests/unit/test_native_preflight.py tests/unit/test_native_orchestrator.py tests/unit/test_native_command.py tests/e2e/test_native_preflight.py tests/e2e/test_native_cli.py -q` | 0 | 248 passed, 2 skipped in 174.86s |

## Acceptance criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| F1 | A trimmed `name[case]` declaration carries each selected value set's original index; the runner resolves `use_parameters` and case naming against that index, so selecting a non-first case executes that case | `NativeTestParameters.indices` (protocol) with length/non-negative validation (`test_parameterization_accepts_original_indices`, `test_parameterization_rejects_indices_length_mismatch`, `test_parameterization_rejects_negative_indices`); preflight `_apply_case_selectors` records `selected_indices` (`test_preflight_trims_use_parameters_selector_to_original_index` expects `values == [["beta"]]`, `indices == [1]`; existing `[0]` assertions updated); runner `_expand_test_cases` resolves `original_index` from `indices` for both `case_suffix` and `parameters_index`; CLI E2E `test_native_cli_selects_use_parameters_case_by_original_index` — `test_item[beta]` fails (exit 1, JUnit/artifact payload name `test_item[beta]` with status `failed`, no `test_item[alpha]`) | verified |
| F1 (no regression) | First-case selectors and full (untrimmed) declarations keep working | Existing `test_preflight_trims_case_selector_to_matching_value_set` and `test_preflight_trims_use_parameters_case_selector` pass with `indices == [0]`; full-declaration runtime tests unchanged and green in the full verification run; runner falls back to the loop index when `indices` is absent/invalid | verified |
| F2 | When no coverage shard loads and the merge writes no output, the native result does not claim the unwritten merged path (`coverage_data_path is None`) | `test_run_native_tests_coverage_path_none_when_no_shards_load` — status `error`, `<coverage>` error test present ("Unable to merge native coverage shards"), `coverage_data_path is None`, merged file absent; orchestrator now assigns `merged_coverage_path = coverage_output` only when `_merge_coverage_shards` returns `True` (contrast pre-existing `test_run_native_tests_merges_coverage_shards`, still green) | verified |
| F2 | With `coverage_data_path=None` and a `<coverage>` error, the command still renders JUnit XML and formatted results, then raises the coverage `GdToolsError` (not `CoveragePlanError`) | `test_run_native_command_failed_coverage_merge_renders_and_raises` — deliberately does **not** mock `_generate_native_report`; asserts `.gd-tools/results.xml` exists, `format_test_results` called once, and `pytest.raises(GdToolsError, match="Unable to merge native coverage shards")` | verified |

## Evidence paths

- This report: `conductor/tracks/20261214-native-runtime-orchestrator-cache-bugs/verification/phase-R1.md`
- F1 source: `src/gd_tools/native_test/protocol.py`, `src/gd_tools/addons/gd-tools-test/gd_tools_test_preflight.gd`, `src/gd_tools/addons/gd-tools-test/gd_tools_test_runner.gd`
- F2 source: `src/gd_tools/native_test/orchestrator.py`
- Test changes: `tests/unit/test_native_protocol.py`, `tests/unit/test_native_orchestrator.py`, `tests/unit/test_native_command.py`, `tests/e2e/test_native_preflight.py`, `tests/e2e/test_native_cli.py`

## Deviations

- None from the brief's fix shapes. F1 adds `indices` exactly as specified (protocol field + shape validation, preflight recording, runner resolution to both `case_suffix` and `parameters_index`) and updates the two preflight `[0]` assertions, plus one additional non-zero-index preflight test. F2 assigns the merged coverage path only on a successful merge, exactly as specified; `command.py` needed no change.
- The command-level F2 test pins the fixed contract (`coverage_data_path=None` → renders, then raises `GdToolsError`); the pre-fix discrimination for F2 is carried by the orchestrator test, which failed before the fix with the unwritten path claimed.

## Notes

- Review finding F3 (Low) is deferred and untouched, per the brief.
- Spec, plan, and review artifacts were not edited.
- The F2 fix keeps the `<coverage>` infrastructure error test and error status identical; only `coverage_data_path` changes from the unwritten path to `None`, so downstream reporting early-returns instead of failing to read a nonexistent coverage file before rendering results.

## Primary verification

- **Command:** `Remove-Item Env:TERM -ErrorAction SilentlyContinue; ruff check src/ tests/; black --check src/ tests/; $env:CI='true'; $env:PYTHONPATH="$PWD\src"; pytest --no-cov tests/integration/test_coverage_instrumentation_parses.py tests/unit/test_native_protocol.py tests/unit/test_native_preflight.py tests/unit/test_native_orchestrator.py tests/unit/test_native_command.py tests/e2e/test_native_preflight.py tests/e2e/test_native_cli.py -q`
- **Exit code:** `0`
- **Result:** `verified` — `ruff` and `black` passed (204 files unchanged), and `248 passed, 2 skipped` in 175.80s. Both review findings F1 and F2 are fixed and covered by discriminating regression tests.
