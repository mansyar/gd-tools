# Phase 3 Verification — Unified `gd-tools check` Command and Documentation

- **Track:** 20261219-unified-check-doctor-fix-addons-sarif
- **Phase:** 3 (Unified `gd-tools check` Command and Documentation)
- **Date:** 2026-12-19
- **Branch:** `feat/20261219-unified-check-doctor-fix-addons-sarif`
- **Base:** `aeae783a5217e9dc35836976a52ef52bc5878ee1`
- **Head:** `36c116208b08d906601b6a4300d28cf43f04f42e` (this evidence file is committed on top of it)

## Result

Pass. `gd-tools check` runs format check → lint → test sequentially in-process
(reusing `run_format`, `run_lint`, and the native test runner), registers in
`cli.py`, honors exit codes 0/1/2, `--fail-fast`, skip flags, root `--json`
parity, and `--report-format text|json|sarif|github-actions` (SARIF via the
shared `sarif.py` document). README and the user guide document `check`,
`doctor --fix`, `addons`, and SARIF.

## Commits

| SHA | Subject |
|---|---|
| `73599301` | feat(check): add unified gd-tools check command |
| `7931fdeb` | test(check): add unit and integration tests for check command |
| `36c11620` | docs(check): document gd-tools check, doctor --fix, addons, and SARIF |

## Commands

| # | Command | Exit | Evidence |
|---|---|---|---|
| 1 | `$env:CI='true'; pytest tests/unit/test_check_command.py -q` (test-first, before implementation) | 1 | 28 failed with `AttributeError: module 'gd_tools.commands' has no attribute 'check'` — expected red state confirming tests fail before implementation |
| 2 | `$env:CI='true'; pytest tests/unit/test_check_command.py -q -p no:cacheprovider --no-cov` | 0 | 28 passed |
| 3 | `$env:CI='true'; pytest tests/integration/test_check_cli.py -q --no-cov` | 0 | 6 passed |
| 4 | `$env:CI='true'; pytest tests/unit/test_check_command.py tests/integration/test_check_cli.py -q --no-cov` | 0 | 34 passed |
| 5 | `ruff check src/ tests/ && black --check src/ tests/` | 0 | `All checks passed!`; 226 files left unchanged |
| 6 | `$env:CI='true'; pytest tests/unit tests/integration -q` | 0 | 2461 passed, 3 skipped in 177.98s; coverage 94.04% (gate 80%) |

All verification ran synchronously in the foreground on Windows pwsh
(`$env:CI='true'` applied per command). Targeted runs (commands 2–4) used
`--no-cov` because the pyproject coverage gate measures the full suite;
the full verification (command 6) ran without it and passed the gate.

## Acceptance criteria

| ID | Criterion | Covered by |
|---|---|---|
| AC-1 | `gd-tools check` runs format, lint, test in order and aggregates status | Unit: `test_check_runs_all_stages_in_order_on_success`, `test_check_passed_exit_zero`; Integration: `test_check_integration_clean_project_passes`, `test_check_integration_composes_real_stages_with_test_stage` |
| AC-4 | Exit codes: 0 all pass; 1 any stage fails; 2 config/env errors incl. all-skipped; `--fail-fast` stops at first failure, later stages reported skipped | Unit: `test_check_lint_failure_exit_one`, `test_check_format_needs_formatting_exit_one`, `test_check_test_failure_exit_one`, `test_check_all_skipped_exit_two`, `test_check_fail_fast_stops_at_first_failure`, `test_check_config_error_exit_two`, `test_check_gdtools_error_in_test_stage_exit_two`; Integration: `test_check_integration_all_skipped_exit_two` |
| AC-5 | `--report-format sarif` (and `lint --report-format sarif`) emits valid SARIF 2.1.0 on stdout only; `--json` parity via `set_data_payload`/`capture_error` | Unit: `test_check_sarif_combines_format_and_lint`, `test_check_sarif_clean_run_empty_results`, `test_check_sarif_includes_test_failures`, `test_check_sarif_under_root_json_goes_to_envelope`, `test_check_root_json_envelope`, `test_check_report_format_json_without_root_json`; Integration: `test_check_integration_sarif_with_real_lint`, `test_check_integration_all_test_stage_passing` (existing lint SARIF tests from phase 1 unchanged and green) |
| AC-6 | Docs: README + USER_GUIDE cover `check` flags/exit codes, `doctor --fix`, `addons`, SARIF recipes | `README.md` command table + "One-Command Check" section; `docs/USER_GUIDE.md` §3.3 (`--fix`), §3.5 (SARIF flag/example), new §3.13 (`addons`), §3.14 (`check` incl. CI/SARIF recipes), §4.4/§4.5 cross-references |
| FR-1 | Skip flags, `--coverage`, `--changed`, `--fail-fast`, `--no-cache`, `--jobs`/`-j`, all four report formats | Unit: `test_check_skip_flags`, `test_check_forwards_changed_and_no_cache_to_test_stage`, `test_check_forwards_jobs_and_no_cache`, `test_check_coverage_gate_refusal_exit_two`, `test_check_coverage_threshold_exit_one`, `test_check_github_actions_annotations`, `test_check_help_lists_flags` |
| FR-4 | SARIF 2.1.0 shape (`$schema`, `version`, `runs[0].tool.driver`, `runs[0].results`); POSIX URIs, `res://` stripped | Unit SARIF tests + integration SARIF URI assertions; reused `format_sarif_report`/`SarifResult` from phase 1 |
| FR-5 | Docs updated (see AC-6) | As above |

## Evidence paths

- Implementation: `src/gd_tools/commands/check.py`, registration in `src/gd_tools/cli.py`
- Unit tests: `tests/unit/test_check_command.py` (28 tests)
- Integration tests: `tests/integration/test_check_cli.py` (6 tests; real `run_format`/`run_lint`, native test runner stubbed where exercised)
- Docs: `README.md`, `docs/USER_GUIDE.md`
- This file: `conductor/tracks/20261219-unified-check-doctor-fix-addons-sarif/verification/phase-3.md`

## Deviations

None. Scope stayed within the phase Touches; `src/gd_tools/init.py` and the
planning/metadata files were not edited. One implementation note within
spec: `check --report-format json` emits the aggregate payload on stdout
even without root `--json` (per the spec assumption), and under root
`--json` the payload rides in the envelope `data` instead.

## Notes

- Test stage is invoked in-process with `no_exit_code`-style result capture;
  `TestFailureError`/`CoverageThresholdError` payloads are recovered from the
  exception's attached result, and `GdToolsError` maps to overall exit 2.
  With `--coverage`, the same `check_coverage_addon_gate()` refusal string
  the `test` command uses aborts the stage with exit 2 before the runner.
- In `json`/`sarif`/`github-actions` modes the stage runners' human output
  is redirected to stderr so stdout carries exactly one document
  (the native test runner prints result tables itself).
- GitHub Actions format: format findings emit `::error file=...,line=,col=`
  annotations, lint findings reuse `format_lint_github_actions` (with the
  `res://` prefix stripped from the file property, including its
  percent-encoded spelling), test failures emit plain `::error` lines.
- Not pushed; branch left for the conductor's PR step.

## Primary verification

- Primary re-ran `ruff check src/ tests/` (pass), `black --check src/ tests/`
  (pass, 226 files unchanged), and targeted suites
  `test_check_command.py` + `test_check_cli.py` (34 passed, `--no-cov`).
  Delegate's full run at `36c11620`: 2461 passed, 3 skipped, coverage 94.04%.
- Scope guard: `git diff --name-only aeae783..HEAD` limited to Phase 3
  Touches plus this evidence file; `src/gd_tools/init.py` untouched.
  No deviations recorded.
- Acceptance criteria: AC-1, AC-4, AC-5, AC-6, FR-1, FR-4, FR-5 verified
  by the delegate's tests as tabled above.
- Squash: kept delegate range (`73599301..4fd092bf`) as `fallback_range`
  (local reset prohibited by tower mandate).
