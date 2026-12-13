# Phase 2 Verification — Preflight `use_parameters` Case Selector & Runner Error Precedence

- Track: 20261214-native-runtime-orchestrator-cache-bugs — Fix critical native test runtime, orchestrator, and cache bugs
- Phase: 2
- Date: 2026-12-14
- Branch: fix/20261214-native-runtime-orchestrator-cache-bugs
- Base commit: 2d1eb3479fe77ba0746a9b4cf4a3e5d79197489d
- Head commit: 2fa24cf4f5c650075f5341ab5a917c69969605f5 (evidence file committed separately after)
- Result: verified — both fixes are in place, both new regression tests pass post-fix (and failed pre-fix), and the full phase verification command exits 0 (108 passed).

## Commits

| Commit | Message |
|---|---|
| fdf290c | fix(preflight): Resolve use_parameters body by base method for case selectors |
| 2fa24cf | fix(runner): Give error precedence over failed and timeout in run status |

## Commands

| Layer | Command | Exit | Summary |
|---|---|---|---|
| Lint | `ruff check src/ tests/` | 0 | All checks passed |
| Format | `black --check src/ tests/` | 0 | 204 files would be left unchanged |
| E2E (phase verification, pwsh-adapted) | `$env:CI="true"; $env:GODOT_BIN="C:\Godot\godot.exe"; $env:PYTHONPATH="$PWD\src"; pytest --no-cov tests/integration/test_coverage_instrumentation_parses.py tests/unit/test_native_preflight.py tests/e2e/test_native_preflight.py tests/e2e/test_native_cli.py -q` | 0 | 108 passed in 204.40s |
| Targeted T1 (pre-fix) | `$env:CI="true"; $env:GODOT_BIN="C:\Godot\godot.exe"; pytest --no-cov tests/e2e/test_native_preflight.py::test_preflight_trims_use_parameters_case_selector -q` | 1 | Failed as expected pre-fix: preflight exited 1 with `test_item[alpha] is not parameterized` |
| Targeted T1 (post-fix) | same as above | 0 | 1 passed |
| Targeted T2 (pre-fix) | `$env:CI="true"; $env:GODOT_BIN="C:\Godot\godot.exe"; $env:PYTHONPATH="$PWD\src"; pytest --no-cov tests/e2e/test_native_cli.py::test_native_cli_error_status_dominates_failed_in_both_orders -q` | 1 | Failed as expected pre-fix: `assert 1 == 2` on CLI returncode; suite reported `failed` instead of `error` |
| Targeted T2 (post-fix) | same as above | 0 | 1 passed |

Exact verification command (as specified in the brief, pwsh-adapted with `--no-cov` for the subset run per the brief's coverage-gate note, and `$env:PYTHONPATH` set so the CLI subprocess imports this worktree's `src/` — see Notes):

```powershell
ruff check src/ tests/ && black --check src/ tests/ && $env:CI="true"; $env:GODOT_BIN="C:\Godot\godot.exe"; $env:PYTHONPATH="$PWD\src"; pytest --no-cov tests/integration/test_coverage_instrumentation_parses.py tests/unit/test_native_preflight.py tests/e2e/test_native_preflight.py tests/e2e/test_native_cli.py -q
```

Exit code: `0` (`ruff` and `black` run separately above, both exit 0; pytest: 108 passed).

## Acceptance Criteria

| ID | Criterion | Evidence | Status |
|---|---|---|---|
| AC-5 | `--test "test_foo[case]"` on a `use_parameters` test runs only that case and passes (preflight resolves the declaration and trims values to the selected case) | New `test_preflight_trims_use_parameters_case_selector` in `tests/e2e/test_native_preflight.py`: manifest selector `test_item[alpha]` yields exactly one test named `test_item` with `parameters.values == [["alpha"]]`; failed pre-fix with `is not parameterized`, passes post-fix. Runner-side single-case expansion for `use_parameters` already covered by `test_native_runner_expands_use_parameters_cases` in `tests/e2e/test_native_runtime.py` (not in this phase's verification set) | verified |
| AC-6 | Suite with one `"failed"` and one `"error"` test, in both execution orders, reports suite `status == "error"` and exits `2` | New `test_native_cli_error_status_dominates_failed_in_both_orders` in `tests/e2e/test_native_cli.py`: runs both source orders (failed-first and error-first) through the real CLI, asserts exit code `2`, artifacts-index and native-payload suite status `"error"`, and exact per-test statuses (`failed` for the assertion test, `error` for the cleanup-failure test) in both orders. Failed pre-fix with exit `1` (suite `failed`), passes post-fix | verified |

## Evidence Paths

- `tests/e2e/test_native_preflight.py` — `test_preflight_trims_use_parameters_case_selector`
- `tests/e2e/test_native_cli.py` — `_mixed_status_suite_source()`, `test_native_cli_error_status_dominates_failed_in_both_orders`
- `src/gd_tools/addons/gd-tools-test/gd_tools_test_preflight.gd` — `_resolve_test_use_parameters()`: `method_name` now `_parse_case_selector(str(test.get("name", "")))["method"]`
- `src/gd_tools/addons/gd-tools-test/gd_tools_test_runner.gd` — `_record_test_result()`: `"error"` sets `_run_status = "error"` unconditionally; `"failed"`/`"timeout"` only set `"failed"` when `_run_status != "error"`

## Deviations

- None within Touches. Diff `2d1eb34..2fa24cf` = the 4 changed Touches files only (`gd_tools_test_preflight.gd`, `gd_tools_test_runner.gd`, `tests/e2e/test_native_preflight.py`, `tests/e2e/test_native_cli.py`); `tests/unit/test_native_preflight.py` (also in Touches) needed no changes. Two scope notes:
  - T2 test mechanism: the `"error"` test is produced by an armed `after_each` cleanup failure (test body passes, cleanup asserts false), not by a script error. A script-error test would not exercise FR-6: `_finish_with_status()` in `gd_tools_test_runner.gd` unconditionally forces `_run_status = "error"` whenever `_engine_errors` is non-empty (and appends a synthetic `<engine>` entry), which masks the `_record_test_result` precedence bug in both orders. The cleanup-failure path records per-test status `"error"` solely through `_record_test_result()`. The generated suite source documents this in its docstring/comments.
  - Verification environment: `$env:PYTHONPATH="$PWD\src"` was set for the pytest runs. `pyproject.toml` sets `pythonpath = ["src"]` for the pytest process only; the CLI subprocess (`python -m gd_tools`, cwd = tmp project) otherwise resolves `gd_tools` from the non-editable site-packages install (0.10.0), whose copied runner still contained the pre-fix `_record_test_result()` logic — the first post-fix T2 run failed with exit 1 for exactly this reason (stale copied addon confirmed in the tmp project). No global environment changes were made (no `pip install -e .`).

## Notes

- Fix 1 (FR-5): `_resolve_test_use_parameters()` previously looked the method body up by the full manifest name including `[case]`, so `_method_body()` found nothing for `test_item[alpha]`, no `parameters` were attached, and `_apply_case_selectors()` then errored `test_item[alpha] is not parameterized`. Stripping via `_parse_case_selector(...)["method"]` matches the existing handling in `_validate_manifest_tests()` and `_resolve_parameterization()` in the same file. No runner change was needed for T1: after preflight trimming, the manifest entry carries the base name plus the single selected value, which the runner already expands (same mechanism as `parameterize` case selectors).
- Fix 2 (FR-6): `_record_test_result()` previously downgraded: `failed`/`timeout` unconditionally set `_run_status = "failed"`, and `error` only set `_run_status = "error"` when `_run_status != "failed"` — both orders (error-then-failed and failed-then-error) ended as `failed` with exit 1. Now `error` dominates in both directions, including preserving a pre-set `_run_status = "error"` from direct assignments (`_record_suite_error`, engine-error finish) when a later `failed`/`timeout` records.
- Test-first: both regression tests were written and run red before their respective fixes (T1: `is not parameterized` preflight failure; T2: CLI exit 1 / suite `failed`), then green after. Commits are per-task: `fdf290c` (T1 test + fix), `2fa24cf` (T2 test + fix).
- The two pre-existing unrelated `RM-6` failures noted in the brief (`test_package_version_is_0_8_0`, `test_checked_in_schema_snapshot_is_current`, `NO_COLOR=1` ANSI tests) are outside this phase's verification set and were not modified; the verification command exit 0 above does not include them.
- `--no-cov` was required for the subset pytest run per the brief (global 80% `fail_under` gate cannot pass on a 4-file subset).

## Primary verification

- **Command:** `ruff check src/ tests/; black --check src/ tests/; $env:CI='true'; $env:PYTHONPATH="$PWD\src"; pytest --no-cov tests/integration/test_coverage_instrumentation_parses.py tests/unit/test_native_preflight.py tests/e2e/test_native_preflight.py tests/e2e/test_native_cli.py -q`
- **Exit code:** `0`
- **Result:** `verified` — `ruff` and `black` passed (204 files unchanged), and `108 passed in 190.52s`. All Phase 2 acceptance criteria (AC-5, AC-6) and Touches boundaries are verified.
