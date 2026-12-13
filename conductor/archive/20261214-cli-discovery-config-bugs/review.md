# Review: Fix critical CLI, file discovery, and config-generation bugs

- **Track:** `20261214-cli-discovery-config-bugs`
- **Type:** `bug`
- **Branch:** `fix/20261214-cli-discovery-config-bugs`
- **Range:** `9b5b1266e5c8f599acf0494c53d9bba95eba63e8..0dc681a`
- **Date:** `2026-12-14`
- **Verdict:** `PASS`

## Summary

All ten functional requirements (`FR-1`..`FR-10`), three non-functional requirements (`NFR-1`..`NFR-3`), and ten acceptance criteria (`AC-1`..`AC-10`) are implemented and covered by behavioral unit and integration tests across Phases 1–3 and `docs/USER_GUIDE.md`. Volume strategy was **Large** (24 files, 919 insertions, 58 deletions excluding `conductor/`); reviewed per phase checkpoint (`53092f5`, `b40b5cd`, `7ebbbe6`) plus the doc sync (`0dc681a`). Zero Critical, High, or Medium findings were identified; both Low findings (`F1`, `F2`) were resolved and verified in `verification/phase-R1.md`.

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| test (unit) | `$env:CI='true'; $env:TERM='xterm-256color'; pytest tests/unit -k "not test_package_version_is_0_8_0 and not test_checked_in_schema_snapshot_is_current" -q` | pass | `verification/integrated.md` (1909 passed, 3 skipped, 2 deselected) |
| coverage | Included in unit run above | pass | `verification/integrated.md` (94.96% total; line >= 80%, branch >= 70%) |
| integration | `$env:CI='true'; pytest tests/integration -k "not test_coverage_run_reports_after_clean_exit" -q --no-cov` | pass | `verification/integrated.md` (103 passed, 1 deselected) |
| e2e (`e2e_smoke`) | `$env:CI='true'; pytest -m e2e_smoke -q --no-cov` | pass | `verification/integrated.md` (5 passed) |
| lint | `ruff check src/ tests/` | pass | `verification/integrated.md` |
| format | `black --check src/ tests/` | pass | `verification/integrated.md` (205 files unchanged) |
| typecheck | `echo 'no typecheck configured'` | pass | Not configured in `workflow.md` |
| build | `python -m build` | pass | `verification/integrated.md` |

## Requirements

| ID | Implemented by | Verified by | Status |
| --- | --- | --- | --- |
| FR-1 | P1.T1 | `tests/unit/test_file_discovery.py` (12 single-file tests) | covered |
| FR-2 | P1.T2 | `tests/unit/test_config.py`, `tests/unit/test_init.py`, `tests/integration/test_format_integration.py` | covered |
| FR-3 | P2.T1 | `tests/unit/test_cli_clean.py` (`clean --snapshots`, `--dry-run`) | covered |
| FR-4 | P2.T2 | `tests/unit/test_lint_runner.py`, `tests/unit/test_format_runner.py`, `tests/unit/test_cli.py` | covered |
| FR-5 | P2.T2 | `tests/unit/test_lint_runner.py`, `tests/unit/test_cli.py::test_lint_json_stdout_clean_on_unreadable_file` | covered |
| FR-6 | P2.T3 | `tests/unit/test_format_runner.py`, `tests/unit/test_cli.py`, `tests/integration/test_format_integration.py` | covered |
| FR-7 | P3.T1 | `tests/unit/test_doctor.py` (`test_run_doctor_all_passed_*`) | covered |
| FR-8 | P3.T1 | `tests/unit/test_doctor.py` (`test_check_gd_tools_toml_fails_when_schema_invalid`, `test_check_autoload_reads_non_ascii_utf8`) | covered |
| FR-9 | P3.T2 | `tests/unit/test_cli_migrate.py`, `tests/unit/test_migration_reporter.py` | covered |
| FR-10 | P3.T3 | `tests/unit/test_version.py` (`honors_configured_godot_binary`, `falls_back_to_default_config_on_config_error`) | covered |
| NFR-1 | P1.T1..P3.T3 | `verification/integrated.md` (1909 unit, 103 integration, 5 e2e_smoke passing) | covered |
| NFR-2 | P1.T1, P3.T1 | `tests/unit/test_file_discovery.py`, `tests/unit/test_doctor.py::test_check_autoload_reads_non_ascii_utf8` | covered |
| NFR-3 | P1.T1..P3.T3 | `ruff check src/ tests/`, `black --check src/ tests/` | covered |
| AC-1 | P1.T1 | `tests/unit/test_file_discovery.py`, `tests/unit/test_cli.py` | covered |
| AC-2 | P1.T2 | `tests/unit/test_config.py::test_generate_gdformatrc_loadable_by_bare_gdformat`, `tests/unit/test_init.py` | covered |
| AC-3 | P2.T1 | `tests/unit/test_cli_clean.py` | covered |
| AC-4 | P2.T2 | `tests/unit/test_cli.py::test_lint_project_flag_*`, `::test_format_project_flag_*` | covered |
| AC-5 | P2.T2 | `tests/unit/test_cli.py`, `tests/unit/test_lint_runner.py` | covered |
| AC-6 | P2.T3 | `tests/unit/test_format_runner.py`, `tests/unit/test_cli.py`, `tests/integration/test_format_integration.py` | covered |
| AC-7 | P3.T1 | `tests/unit/test_doctor.py` | covered |
| AC-8 | P3.T1 | `tests/unit/test_doctor.py` | covered |
| AC-9 | P3.T2 | `tests/unit/test_cli_migrate.py`, `tests/unit/test_migration_reporter.py` | covered |
| AC-10 | P3.T3 | `tests/unit/test_version.py` | covered |

## Findings

### Critical

- none

### High

- none

### Medium

- none

### Low

- **F1 — Segment-sequence fallback runs on absolute paths inside `cwd` [RESOLVED — `verification/phase-R1.md`]**
  - **File:** `src/gd_tools/file_discovery.py:140`
  - **What:** `_is_excluded_single_file` runs `_contains_segment_sequence(dir_segments, prefix_segments)` for any `_is_absolute_path(path)`, even when `path` is inside `os.getcwd()`.
  - **Why:** Contradicts the helper's docstring ("for absolute paths outside the cwd the prefix is matched as a contiguous segment sequence") and causes an absolute path like `<cwd>/other/scripts/generated/x.gd` to be excluded by `scripts/generated`, whereas relative `other/scripts/generated/x.gd` and directory walks from `cwd` keep it.
  - **Fix:** Compute `outside_cwd = not cwd_relative or cwd_relative[0] == ".."` and gate the segment-sequence fallback on `_is_absolute_path(path) and outside_cwd`.
  - **Requirement:** `FR-1`
  - **Test gap:** No unit test passes an absolute path inside `cwd` whose subdirectory matches a path-prefix exclude (e.g. `<tmp_path>/other/scripts/generated/x.gd` with `cwd=tmp_path` and `excludes=["scripts/generated"]`).

- **F2 — `FormatResult.files_skipped` docstring omits safety violations [RESOLVED — `verification/phase-R1.md`]**
  - **File:** `src/gd_tools/format_runner.py:40`
  - **What:** `FormatResult.files_skipped` docstring still states `"Number of files skipped due to I/O or syntax errors."`
  - **Why:** `FR-6` extended `files_skipped` to also count `gdtoolkit` formatting safety violations (`TreeInvariantViolation`, `FormattingStabilityViolation`, `CommentPersistenceViolation`).
  - **Fix:** Update the attribute docstring to `"Number of files skipped due to I/O, syntax, or formatting safety errors."`
  - **Requirement:** `FR-6`
  - **Test gap:** none (docstring only)

## Overrides

- none

## Plan compliance

All three phases in `plan.md` record `Result: verified`, a `Checkpoint` SHA (`53092f5`, `b40b5cd`, `7ebbbe6`), and a `verification/phase-<n>.md` evidence file. All 24 tasks are `[x]`. Primary orchestrator verified `git diff --stat 9b5b1266e5c8f599acf0494c53d9bba95eba63e8..0dc681a -- . ':!conductor'` (24 files, all within `Touches` plus documented deviations `tests/integration/test_format_integration.py` and `docs/USER_GUIDE.md`) and confirmed `git status --porcelain` is clean.

## Out of scope

- none

## Debt

- none

## Doc sync

`none` — F1 and F2 align internal path-prefix scoping and `FormatResult.files_skipped` docstring with existing `spec.md` contracts; no doc changes needed after review.

## History

| Round | Verdict | Critical | High | Medium | Low | Fixed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | PASS WITH FINDINGS | 0 | 0 | 0 | 2 | 2 |
| 1 (post-fix) | PASS | 0 | 0 | 0 | 0 | 0 |
