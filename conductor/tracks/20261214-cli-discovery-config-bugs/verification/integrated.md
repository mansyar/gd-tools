# Integrated Verification — Track `20261214-cli-discovery-config-bugs`

- **Track:** `20261214-cli-discovery-config-bugs` — Fix critical CLI, file discovery, and config-generation bugs
- **Date:** 2026-12-14
- **Branch:** `fix/20261214-cli-discovery-config-bugs`
- **Base:** `main` @ `9b5b1266e5c8f599acf0494c53d9bba95eba63e8`
- **Head:** `88777ef` (updated after `phase-R1` review fixes)
- **Result:** `pass`

## Verification Matrix

| Layer | Command | Exit | Summary |
|---|---|---|---|
| static (lint) | `ruff check src/ tests/` | 0 | All checks passed |
| static (format) | `black --check src/ tests/` | 0 | 205 files would be left unchanged |
| unit + coverage | `$env:CI='true'; $env:TERM='xterm-256color'; pytest tests/unit -k "not test_package_version_is_0_8_0 and not test_checked_in_schema_snapshot_is_current" -q` | 0 | 1910 passed, 3 skipped, 2 deselected; total coverage **95.00%** (5834 stmts, 236 miss; 1808 branches, 102 partial; meets line >= 80%, branch >= 70%) |
| integration (affected post-fix) | `$env:CI='true'; pytest tests/integration/test_format_integration.py tests/integration/test_lint_integration.py -q --no-cov` | 0 | 17 passed in 1.83s (prior full integration run at `93698a7`: 103 passed, 1 deselected in 32.59s) |
| e2e (`e2e_smoke`) | `$env:CI='true'; pytest -m e2e_smoke -q --no-cov` | 0 | 5 passed, 2166 deselected in 77.93s |
| typecheck | `echo 'no typecheck configured'` | 0 | Not configured in `workflow.md` |
| build | `python -m build` | 0 | Built `gd_tools_cli-0.10.0.tar.gz` and `gd_tools_cli-0.10.0-py3-none-any.whl` |

## Pre-existing Environment / Baseline Notes

- `tests/unit/test_version.py::test_package_version_is_0_8_0` and `tests/unit/test_schema.py::test_checked_in_schema_snapshot_is_current` are pre-existing baseline failures on `main` tracked in `RM-6` (explicitly excluded per `plan.md` and `spec.md`).
- `tests/integration/test_coverage_playtest_cli.py::test_coverage_run_reports_after_clean_exit` fails in this Windows 80-column PTY solely because Rich truncates `res://scripts/playtest_subject.gd` to `res://sc…` in `coverage_report.txt`; unrelated to this track.
- `$env:TERM='xterm-256color'` was set for the unit run because the harness defaults `TERM=dumb`, which suppresses Rich ANSI escapes tested by the 4 pre-existing color/dim tests.

## Summary

All phases (`Phase 1` @ `53092f5`, `Phase 2` @ `b40b5cd`, `Phase 3` @ `7ebbbe6`) are verified and integrated cleanly. Every configured verification layer (static, unit + coverage gate, integration, `e2e_smoke`, and package build) passes.
