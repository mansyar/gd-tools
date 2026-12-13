## Summary

Fixes eight correctness bugs across `gd-tools`'s CLI commands, `.gd` file discovery, standalone config generation, diagnostics, migration, and Godot version detection — restoring single-file `lint`/`format` and `pre-commit` hook support, bare-`gdformat`-compatible YAML `gdformatrc` generation, `clean --snapshots`, `--project` default resolution, clean JSON/CI `stdout` on lint warnings, `gdtoolkit` safety checks and exit-code `1` error handling in `format`, critical-only `doctor` exit codes with Pydantic schema validation and UTF-8 `project.godot` reading, clean `migrate` outside-project errors and deduplicated alias reporting, and `[godot].binary` honor in `version`.

## Track

- **ID:** `20261214-cli-discovery-config-bugs`
- **Type:** `bug`
- **Spec:** [`conductor/archive/20261214-cli-discovery-config-bugs/spec.md`](conductor/archive/20261214-cli-discovery-config-bugs/spec.md)
- **Plan:** [`conductor/archive/20261214-cli-discovery-config-bugs/plan.md`](conductor/archive/20261214-cli-discovery-config-bugs/plan.md)
- **Review:** [`conductor/archive/20261214-cli-discovery-config-bugs/review.md`](conductor/archive/20261214-cli-discovery-config-bugs/review.md)

## What happened

| Phase | Goal | Result | Checkpoint | Notes |
| --- | --- | --- | --- | --- |
| 1: File Discovery & Standalone `gdformatrc` Generation | Support single `.gd` file discovery with exclude filtering and generate bare-`gdformat`-compatible YAML `gdformatrc` files | verified | `53092f5` | Updated `tests/integration/test_format_integration.py` for YAML `gdformatrc`; added cross-drive `ValueError` guard in `file_discovery.py` |
| 2: `clean`, `lint`, and `format` CLI Correctness | Fix `clean --snapshots`, `--project` default root resolution, `lint_runner` stderr warnings, and `format` safety checks + exit-code `1` handling | verified | `b40b5cd` | Updated `test_format_syntax_error_skipped` to expect exit `1`; default-path resolution lives in `lint_runner.py` / `format_runner.py` |
| 3: `doctor`, `migrate`, and `version` Reliability | Fix `doctor` critical-only exit codes, Pydantic validation, and UTF-8 `project.godot` reading; fix `migrate` errors and alias rendering; honor `[godot].binary` in `version` | verified | `7ebbbe6` | Created `tests/unit/test_cli_migrate.py` |
| R1: Review Fixes | Fix absolute-path-inside-cwd prefix matching (`F1`) and update `FormatResult.files_skipped` docstring (`F2`) | verified | `88777ef` | Trivial-fix fast path; added regression test in `tests/unit/test_file_discovery.py` |

## Requirements

- [x] `FR-1` — Single `.gd` file support with bare-dir and path-prefix exclude filtering in `discover_gd_files()` (test: `tests/unit/test_file_discovery.py`)
- [x] `FR-2` — Valid YAML `gdformatrc` (`excluded_directories` `!!set` + `line_length`) compatible with bare `gdformat` (test: `tests/unit/test_config.py`, `tests/unit/test_init.py`, `tests/integration/test_format_integration.py`)
- [x] `FR-3` — `clean --snapshots` inventory flag fix (test: `tests/unit/test_cli_clean.py`)
- [x] `FR-4` — `--project` / project-root default path resolution in `lint` and `format` (test: `tests/unit/test_lint_runner.py`, `tests/unit/test_format_runner.py`, `tests/unit/test_cli.py`)
- [x] `FR-5` — `lint_runner` file-skip warnings routed to `stderr` (test: `tests/unit/test_lint_runner.py`, `tests/unit/test_cli.py`)
- [x] `FR-6` — `check_formatting_safety()` enforcement and exit `1` on parse/safety/I/O errors in `format` across default/`--check`/`--diff` modes (test: `tests/unit/test_format_runner.py`, `tests/unit/test_cli.py`, `tests/integration/test_format_integration.py`)
- [x] `FR-7` — Critical-only exit-code calculation in `doctor.run_doctor()` (test: `tests/unit/test_doctor.py`)
- [x] `FR-8` — Pydantic `GdToolsConfig.model_validate()` in `check_gd_tools_toml()` and explicit UTF-8 `project.godot` read in `check_autoload()` (test: `tests/unit/test_doctor.py`)
- [x] `FR-9` — `find_project_root()` caught inside `try ... except` in `commands/migrate.py` and `if suite.aliases:` dedented out of `unsupported` loop in `migration/reporter.py` (test: `tests/unit/test_cli_migrate.py`, `tests/unit/test_migration_reporter.py`)
- [x] `FR-10` — `version.collect_versions()` loads `GdToolsConfig` via `load_config()` with fallback to `GodotConfig()` (test: `tests/unit/test_version.py`)
- [x] `NFR-1`..`NFR-3` — Cross-platform path handling, `ruff`/`black` cleanliness, and full test suite parity
- [x] `AC-1`..`AC-10` — All acceptance criteria covered by unit and integration regression tests

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| static (`ruff`, `black`) | `ruff check src/ tests/ && black --check src/ tests/` | pass | `conductor/archive/20261214-cli-discovery-config-bugs/verification/integrated.md` |
| unit + coverage | `$env:CI='true'; $env:TERM='xterm-256color'; pytest tests/unit -k "not test_package_version_is_0_8_0 and not test_checked_in_schema_snapshot_is_current" -q` | pass | `1910 passed, 3 skipped, 2 deselected`, **95.00%** coverage (`verification/integrated.md`) |
| integration | `$env:CI='true'; pytest tests/integration -k "not test_coverage_run_reports_after_clean_exit" -q --no-cov` | pass | `103 passed, 1 deselected` at `93698a7`; `17 passed` affected format/lint post-fix (`verification/integrated.md`) |
| e2e (`e2e_smoke`) | `$env:CI='true'; pytest -m e2e_smoke -q --no-cov` | pass | `5 passed` (`verification/integrated.md`) |
| build | `python -m build` | pass | `gd_tools_cli-0.10.0` sdist + wheel (`verification/integrated.md`) |

## Review

- **Verdict:** `PASS`
- **Rounds:** 1
- **Fixed:** 2 findings (`F1`, `F2` — both Low, verified in `verification/phase-R1.md`)
- **Accepted/deferred:** 0

## Deviations and risks

- `tests/integration/test_format_integration.py` (outside Phase 1/2 `Touches`): updated `test_gdformatrc_generated_matches_config_excludes` for the new YAML `gdformatrc` format and `test_format_syntax_error_skipped` to expect exit `1` per `FR-6`/`NFR-1`.
- `lint_runner.py` / `format_runner.py` hold the default `find_project_root()` fallback rather than `commands/lint.py`, giving both CLI and direct Python callers identical behavior.
- Pre-existing unrelated baseline failures on `main` (`RM-6`: `test_package_version_is_0_8_0`, `test_checked_in_schema_snapshot_is_current`, and 80-col PTY Rich truncation in `test_coverage_run_reports_after_clean_exit`) remain out of scope.

## Follow-ups

- none

## Rollback

```bash
# Merge commit
git revert --no-edit -m 1 <merge-commit>

# Squash commit
git revert --no-edit <squash-commit>
```
