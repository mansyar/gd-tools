# Phase R1 Verification - Universal JSON Envelope: Review Fixes

- **Track:** `20261215-universal-json-envelope-agent-output`
- **Phase:** R1 - Resolve review findings F1-F7
- **Date:** 2026-12-15
- **Branch:** `feat/20261215-universal-json-envelope-agent-output`
- **Base commit:** `f1f68d0d` (phase base)
- **Head commit:** `9f1786bb` (implementation head; verification ran against this tree)
- **Result:** PASS

## Primary verification

The brief's mandated checks were run from the repository root in PowerShell
(`$env:CI='true'` replaces the inline `CI=true` assignment on Windows):

| Layer | Command | Exit | Summary |
|---|---|---:|---|
| static | `ruff check src/ tests/` | 0 | `All checks passed!` |
| static | `black --check src/ tests/` | 0 | `215 files would be left unchanged.` |
| full suite | `$env:CI='true'; $env:PYTHONPATH='src'; python -m pytest` | 0 | `2448 passed, 10 skipped in 1296.77s (0:21:36)` |

Coverage gate: `TOTAL 6788 statements, 2126 branches, 96%`;
`Required test coverage of 80.0% reached. Total coverage: 95.62%`.
Changed modules: `src/gd_tools/cli.py` 93%,
`src/gd_tools/json_envelope.py` 100%, `src/gd_tools/commands/test.py` 99%,
`src/gd_tools/commands/coverage.py` 96%,
`src/gd_tools/coverage/reporter.py` 98%,
`src/gd_tools/native_test/command.py` 96%.

Targeted checks before the full suite (run with `--no-cov` so the project's
global gate does not fail on a narrow selection):

| Command | Exit | Summary |
|---|---:|---|
| `$env:PYTHONPATH='src'; python -m pytest -q -p no:cacheprovider --no-cov tests/unit/test_cli_json.py tests/unit/test_cli_json_payloads.py tests/unit/test_json_envelope.py tests/unit/test_compact_output.py` | 0 | `93 passed` |

## Real-process smoke checks

Run as real processes with `$env:PYTHONPATH='src'`; stdout and stderr were
captured separately. Each produced exactly one parseable JSON line on stdout
and human-readable `Error:` text on stderr.

| Command | Exit | stdout (JSON envelope) | stderr |
|---:|---:|---|---|
| `python -m gd_tools --json --project C:\definitely-no-such-project doctor` | 2 | `errors[0].code=BadParameter`, `command=doctor`, `ok=false`, `exit_code=2` | `Error: Directory 'C:\definitely-no-such-project' does not exist.` |
| `python -m gd_tools --json doctor -h` | 2 | `errors[0].code=NoSuchOption`, `ok=false`, `exit_code=2` | `Error: No such option: -h` |
| `python -m gd_tools --json config validate` (from a directory with no `project.godot`) | 2 | `errors[0].code=ConfigError`, `data.status` payload present, `ok=false` | `Error: project.godot not found in any parent directory ...` |

Help pass-through (`--json --help`, `--json doctor --help`, `--json --version`)
remains plain readable text with no envelope, covered by
`tests/unit/test_cli_json.py::TestHelpPassThrough`.

## Findings resolved

| Finding | Fix | Regression evidence |
|---|---|---|
| F1 - root Click parse errors bypass envelope | `GdToolsGroup.main()` detects raw `--json`, parses with `standalone_mode=False`, and converts `ClickException` to one envelope on stdout with exit 2; non-JSON path is unchanged | `TestRootParseErrorsJson::test_bad_project_path_emits_envelope`, `::test_unknown_root_option_emits_envelope` |
| F5 - `-h` incorrectly treated as help | `help_requested` now checks only `--help`, so `-h` is a `NoSuchOption` usage error | `TestRootParseErrorsJson::test_unknown_short_subcommand_flag_emits_envelope` |
| F2 - coverage threshold failure loses result and totals | `run_native_test_command` attaches `result` to `CoverageThresholdError`; `commands/test.py` handles it before `GdToolsError` via `_threshold_payload`, preserving totals/failures and coverage status/summary/uncovered | `test_test_json_payload_coverage_threshold_failure` |
| F3 - caught errors flattened to `CommandError` | `json_envelope.capture_error` / `drain_errors` (cleared by `reset_json_mode`); caught-error paths in commands record the structured error; group uses `drain_errors()` with generic `CommandError` only as fallback | `TestCapturedErrors` (4 tests), `test_test_json_payload_failure`, `test_test_json_payload_config_error`, `test_coverage_*_json_payload_error` |
| F4 - coverage show/run leave `data.status=ok` on failure | `show()` and `run()` set `status=error` for generic `GdToolsError` / `CoveragePlaytestError`; threshold failures keep `status=failed` | `test_coverage_show_json_payload_error`, `test_coverage_run_json_payload_error` |
| F6 - uncovered branch summaries drop entries | `build_uncovered_summary` uses `itertools.zip_longest(..., fillvalue="unknown")` | `test_uncovered_summary_keeps_branches_with_missing_types`, `test_uncovered_summary_keeps_extra_branch_types` |
| F7 - format diff test uses wrong type | Test passes `diffs=["--- a.gd\n+++ a.gd\n..."]` and asserts `data["diffs"]` | `test_format_json_payload` |

## Notes

- Error precedence in `native_test/command.py` stays
  infrastructure > `TestFailureError` > `CoverageThresholdError`.
- Envelope emission in `GdToolsGroup.invoke` remains outside the inner
  `redirect_stdout(sys.stderr)`; `main()` deliberately adds no outer redirect,
  which would route the envelope to stderr.
- `GdToolsGroup.main()` raises `SystemExit(exit_code)` for nonzero integer
  returns so both console scripts and `CliRunner` observe the same status.
- `commands/clean.py` was inspected but not changed: its `ConfigError` handler
  falls back to `Path.cwd()` and does not exit, so no structured error is
  captured there.
- No `conductor/**` files other than this evidence file were modified; no
  push, merge, rebase, reset, clean, switch, checkout, tag, or stash was run.
- Commits: `9f1786bb` (F1-F7 source fixes and regression tests), plus this
  evidence commit.

## Primary verification (primary rerun)

The primary agent independently re-ran the required checks against
`9f1786bb` before accepting the phase:

| Layer | Command | Exit | Summary |
|---|---|---:|---|
| static | `ruff check src/ tests/` | 0 | `All checks passed!` |
| static | `black --check src/ tests/` | 0 | `215 files would be left unchanged.` |
| targeted | `$env:PYTHONPATH='src'; python -m pytest -q -p no:cacheprovider --no-cov tests/unit/test_cli_json.py tests/unit/test_cli_json_payloads.py tests/unit/test_json_envelope.py tests/unit/test_compact_output.py` | 0 | `93 passed in 0.89s` |
| full suite | `$env:CI='true'; $env:PYTHONPATH='src'; python -m pytest` | 0 | `2448 passed, 10 skipped in 1020.93s (0:17:00)`; coverage `95.62%` (gate 80.0% reached) |

Real-process smoke rerun confirmed `--json --project <missing> doctor` and
`--json doctor -h` each exit 2 with exactly one JSON line on stdout
(`BadParameter` / `NoSuchOption`) and `Error:` text on stderr.
