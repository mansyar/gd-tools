# Phase 2 Verification — Universal JSON Envelope: Subcommand Payloads

- **Track:** `20261215-universal-json-envelope-agent-output`
- **Phase:** Phase 2 — Subcommand `--json` Payloads Across the CLI Surface
- **Date:** 2026-12-15
- **Branch:** `feat/20261215-universal-json-envelope-agent-output`
- **Base commit:** `3aed4e932e08e6aab07352871a12888abde0391f`
- **Head commit:** `7e2d5382` (implementation head; verification ran against this tree)
- **Result:** PASS

## Primary verification

Command used (PowerShell; the brief's `&&` chain expressed with explicit exit checks):

```
$env:CI='true'; ruff check src/ tests/; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }; black --check src/ tests/; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }; pytest tests/unit/ --no-cov; exit $LASTEXITCODE
```

| Layer | Command | Exit | Summary |
|---|---|---:|---|
| static | `ruff check src/ tests/` | 0 | `All checks passed!` |
| static | `black --check src/ tests/` | 0 | `214 files would be left unchanged.` |
| unit | `$env:CI='true'; pytest tests/unit/ --no-cov` | 0 | `2085 passed, 3 skipped in 23.22s` |
| primary (combined) | command above | 0 | all three layers green |
| integration | `$env:PYTHONPATH='src'; $env:CI='true'; pytest tests/integration/ --no-cov -q` | 0 | `138 passed in 50.87s` |
| smoke | `$env:PYTHONPATH='src'; python -m gd_tools --json version` | 0 | exactly one JSON line on stdout; Rich table on stderr |
| smoke | `$env:PYTHONPATH='src'; python -m gd_tools --json doctor` | 1 | one JSON line; `data.checks` / `passed` / `total` populated |
| smoke | `$env:PYTHONPATH='src'; python -m gd_tools --json config validate` | 2 | one JSON line; typed `data` with `valid: false` |

Smoke commands ran in a clean temporary project directory (`$env:TEMP/gdtools_phase2_smoke`) with stdout and stderr captured to separate files, confirming no command output pollutes stdout under `--json`.

## Acceptance criteria

| Criterion | Status | Evidence |
|---|---|---|
| AC-1 — `json.loads(result.stdout)` parses for every subcommand, success and failure, including update checks/warnings | PASS | `tests/unit/test_cli_json_payloads.py` (22 tests), `tests/unit/test_cli_json.py` (Phase 1), real-process smoke |
| AC-2 — default non-`--json` human output unchanged | PASS | `TestDefaultOutputUnchanged` and `test_version_subcommand_json_flag_unchanged` in `tests/unit/test_cli_json.py` still pass; no human-output code paths changed |
| FR-1 — universal 7-field envelope unchanged | PASS | `tests/unit/test_json_envelope.py`, Phase 1 tests |
| FR-3 — typed `data` payloads for all commands | PASS | per-command coverage table below |
| FR-5 — structured errors, exit codes 0/1/2 preserved, `{code, message, hint}` entries | PASS | failure-path tests in `test_cli_json_payloads.py` and `test_cli_json.py`; smoke exit codes 0/1/2 |
| NFR-1 — default output and `--report-format` artifacts unchanged | PASS | no report-format/artifact code touched; full unit + integration suites green |
| NFR-3 — new tests marked and covered | PASS | `pytestmark = pytest.mark.unit` in all new/modified test files; targeted and full suites green |

## Per-command coverage

| Command / subcommand | Payload keys (excerpt) | Success | Failure |
|---|---|---|---|
| `version` | `versions` | `test_version_json_payload` | Phase 1 failure tests |
| `doctor` | `all_passed`, `checks`, `passed`, `total` | `test_doctor_json_payload_success` | `test_doctor_json_payload_failure` |
| `lint` | `files_checked`, `error_count`, `warning_count`, `errors`, `warnings` | `test_lint_json_payload` | generic nonzero-exit envelope |
| `format` | `files_checked`, `files_formatted`, `files_needing_format`, `files_needing_format_paths`, `files_skipped`, `diffs`, `check`, `diff` | `test_format_json_payload` | generic nonzero-exit envelope |
| `clean` | `targets`, `freed_bytes`, `failed`, `inventory`, `dry_run` | `test_clean_json_payload` | generic nonzero-exit envelope |
| `config show` | `format`, `config` | `test_config_show_json_payload` | ConfigError payload path |
| `config validate` | `config_file`, `valid`, `schema_errors`, `path_warnings`, `using_defaults` | `test_config_validate_json_payload` | `test_config_validate_failure_json_payload` |
| `config schema` | `output`, `schema` | `test_config_schema_json_payload` | generic nonzero-exit envelope |
| `install-hooks` | `status`, `hooks`, `deselected_present`, `hooks_file`, `config_file` | `test_install_hooks_json_payload` | generic nonzero-exit envelope |
| `init` | `initialized`, `non_interactive` | `test_init_json_payload` | generic nonzero-exit envelope |
| `migrate` | `suites`, `gutconfig_present`, `has_findings`, `applied`, `config_only` | `test_migrate_json_payload_nothing_to_migrate` | ConfigError/scan-error payload path |
| `test` | `status`, `total`, `passed`, `failed`, `skipped`, `duration`, `junit_xml_path`, `coverage_data_path`, `artifact_index_path` | `test_test_json_payload_success` | `test_test_json_payload_failure` |
| `coverage report` | `format`, `output_path` | `test_coverage_report_json_payload` | ConfigError payload path |
| `coverage merge` | `files`, `output` | `test_coverage_merge_json_payload` | generic nonzero-exit envelope |
| `coverage show` | `min`, `min_branch`, `status` | `test_coverage_show_json_payload` | `test_coverage_show_json_payload_threshold_failure` |
| `coverage save-baseline` | `baseline_path` | `test_coverage_save_baseline_json_payload` | generic nonzero-exit envelope |
| `coverage diff` | `base`, `report_format`, `patch`, `show_lines`, `fail_on_regression`, `patch_fail_under`, `status` | `test_coverage_diff_json_payload` | GdToolsError payload path |
| `coverage run` | `scene`, `timeout`, `min_percent`, `min_branch_percent`, `report_format`, `status`, `output_path` | `test_coverage_run_json_payload` | threshold-failure payload path |

## Evidence paths

- `tests/unit/test_cli_json_payloads.py` — 22 payload tests (success + failure) covering every subcommand.
- `tests/unit/test_json_envelope.py` — helper-state tests (`set_data_payload` / `drain_data_payload` / reset).
- `tests/unit/test_cli_json.py` — Phase 1 envelope tests; stale `data == {}` assertion updated for populated doctor payload.
- `C:\Users\Ansyar\AppData\Local\Temp\opencode\phase2_primary.log` — primary verification pytest output.
- `C:\Users\Ansyar\AppData\Local\Temp\opencode\phase2_integration.log` — integration pytest output.
- `C:\Users\Ansyar\AppData\Local\Temp\gdtools_phase2_smoke\` — real-process smoke stdout/stderr captures.

## Deviations

- `src/gd_tools/json_envelope.py` — Phase 2 `Touches` excludes this file, but the brief explicitly permits the minimal data-payload holder (`set_data_payload`, `drain_data_payload`, cleared in `reset_json_mode`); added.
- `src/gd_tools/cli.py` — Phase 2 `Touches` excludes this file, but the brief explicitly permits consuming `drain_data_payload()` in `GdToolsGroup.invoke` for both envelope builds; also added `reset_json_mode()` at invoke start to prevent in-process state leakage.
- `src/gd_tools/commands/coverage.py` — the task list names a `coverage plan` subcommand, but the CLI has no such subcommand; the six real subcommands (`report`, `merge`, `show`, `save-baseline`, `diff`, `run`) were covered instead.
- `tests/unit/test_cli_json.py` / `tests/unit/test_json_envelope.py` — test-first red commit `33380dd9` includes these Phase 1 file updates for the new helper and the updated doctor payload assertion.

## Notes

- Commands never emit their own envelope; `cli.py` is the sole emitter, so stdout contains exactly one JSON object.
- `TestFailureError` is caught by the `test` command layer and converted to `ctx.exit(1)`; the envelope therefore carries the generic `CommandError` entry while `data` remains fully typed. This matches Phase 1 behavior and FR-5.
- Human/Rich output is redirected to stderr in JSON mode; `--report-format json`/JUnit/LCOV/Cobertura/HTML artifact writing was not touched.
- FR-4 / AC-3 (compact failures) were not implemented in this phase; they belong to Phase 3.
- Commits: `33380dd9` (red tests), `31f7902e` (P2.T1 core + command payloads), `b2118af3` (P2.T2 test/coverage payloads), `7e2d5382` (P2.T3 test fixes), plus this evidence commit.
