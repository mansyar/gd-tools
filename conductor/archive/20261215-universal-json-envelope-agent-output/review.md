# Review: Add universal --json CLI envelope, strict stdout/stderr hygiene, and compact agent failure & uncovered-coverage output

- **Track:** `20261215-universal-json-envelope-agent-output`
- **Type:** `feature`
- **Branch:** `feat/20261215-universal-json-envelope-agent-output`
- **Range:** `71f67f7c..20daa1ff -- . ':!conductor'` (original review `71f67f7c..71b9ec18`; round-2 fix delta `f1f68d0d..20daa1ff`; checkpoints `3a025e30`, `37c06a20`, `3859d4d3`, `42bab157`)
- **Date:** 2026-12-15
- **Verdict:** `PASS WITH FINDINGS`

## Summary

The track builds the `gd_tools.json_envelope` infrastructure, routes Rich/output helpers to stderr in `--json` mode while suppressing network update and addon checks, populates `data` payloads across the CLI command groups, and adds well-tested compact test-failure and coalesced uncovered-range summaries (`test --compact`, `coverage show --compact`). Static checks and the full 2448-test suite pass with 95.62% coverage on the current non-conductor tree.

Round 1 returned `BLOCK` with 3 High, 1 Medium, and 3 Low findings (F1-F7). All seven were fixed in the Phase R1 checkpoint `42bab157`, independently verified (including full pytest rerun), and confirmed resolved by the Round 2 re-review. Round 2 returned `PASS WITH FINDINGS` with two non-blocking Medium findings (R2-M1, R2-M2) captured as debt; no Critical or High findings remain.

## Verification

Reused from `conductor/tracks/20261215-universal-json-envelope-agent-output/verification/phase-R1.md` (primary rerun on `42bab157`; `20daa1ff` differs only under `conductor/`):

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| lint | `ruff check src/ tests/` | pass — All checks passed! | `verification/phase-R1.md` |
| format | `black --check src/ tests/` | pass — 215 files unchanged | `verification/phase-R1.md` |
| targeted tests | `$env:PYTHONPATH='src'; python -m pytest -q -p no:cacheprovider --no-cov tests/unit/test_cli_json.py tests/unit/test_cli_json_payloads.py tests/unit/test_json_envelope.py tests/unit/test_compact_output.py` | pass — 93 passed in 0.89s | `verification/phase-R1.md` |
| test + coverage | `$env:CI='true'; $env:PYTHONPATH='src'; python -m pytest` | pass — 2448 passed, 10 skipped in 1020.93s; 95.62% total coverage (80% line / 70% branch gates met) | `verification/phase-R1.md` |
| real-process smoke | `--json --project <missing> doctor`, `--json doctor -h` | pass — each exits 2 with one JSON line on stdout (`BadParameter` / `NoSuchOption`) and `Error:` on stderr | `verification/phase-R1.md` |
| typecheck | not configured | n/a | `conductor/workflow.md` |
| build | not required for this track | n/a | `conductor/workflow.md` |

## Requirements

| ID | Implemented by | Verified by | Status |
| --- | --- | --- | --- |
| FR-1 | `json_envelope.py`, `cli.py` | `test_json_envelope.py`, `test_cli_json.py` (`TestRootParseErrorsJson`, `TestSuccessEnvelope`, `TestFailureEnvelope`), `test_cli_json_payloads.py` | covered |
| FR-2 | `output.py`, `update_check.py`, `addon_check.py`, `cli.py` | `test_cli_json.py`, `test_output.py`, smoke runs | covered |
| FR-3 | `commands/*.py`, `native_test/command.py`, `json_envelope.py` | `test_cli_json_payloads.py` (including threshold and coverage error payloads), `test_cli_json.py` | covered |
| FR-4 | `test_results.py`, `coverage/reporter.py`, `coverage/orchestrator.py`, `output.py`, `commands/test.py`, `commands/coverage.py` | `test_compact_output.py` (20 tests), `test_cli_json_payloads.py` | covered |
| FR-5 | `errors.py`, `json_envelope.py`, `cli.py`, `commands/*.py` | `test_errors.py`, `test_json_envelope.py` (`TestCapturedErrors`), `test_cli_json.py`, `test_cli_json_payloads.py` | covered (minor gap in `migrate.py` downstream catch blocks: R2-M2) |
| NFR-1 | `cli.py`, `output.py`, `commands/*.py`, `test_results.py`, `coverage/orchestrator.py` | `TestDefaultOutputUnchanged`, `test_compact_output.py`, full suite | covered (minor gap when subcommand `--json` hits parse errors: R2-M1) |
| NFR-2 | `json_envelope.py`, `cli.py`, `output.py` | `test_json_envelope.py`, `test_cli_json.py`, real-process smoke runs | covered |
| NFR-3 | All test modules, `tests/unit/conftest.py` | `pytestmark = pytest.mark.unit`; 95.62% coverage | covered |
| AC-1 | `cli.py`, `commands/*.py` | `test_cli_json.py`, `test_cli_json_payloads.py` | covered |
| AC-2 | `output.py`, `commands/*.py`, `test_results.py`, `test_compact_output.py` | `TestDefaultOutputUnchanged`, `test_test_default_output_unchanged`, `test_coverage_show_default_output_unchanged` | covered |
| AC-3 | `coverage/reporter.py`, `test_results.py`, `commands/test.py`, `commands/coverage.py` | `test_compact_output.py` | covered |
| AC-4 | All phases + Phase R1 | `verification/phase-R1.md` (`2448 passed, 10 skipped`, `ruff`, `black`) | covered |

## Round 1 findings (resolved)

| Finding | Severity | Resolution in `42bab157` | Verified by |
| --- | --- | --- | --- |
| F1 — root pre-body `--json` parse errors bypass envelope | High | `GdToolsGroup.main()` detects raw `--json`, parses with `standalone_mode=False`, emits one structured envelope with exit code; help/version pass-through preserved | `TestRootParseErrorsJson`; smoke checks |
| F2 — threshold failure erases executed test results | High | `_run_native_test_command` attaches `result` to `CoverageThresholdError`; `commands/test.py` handles it before `GdToolsError` via `_threshold_payload` | `test_test_json_payload_coverage_threshold_failure` |
| F3 — caught errors collapse to generic `CommandError` | High | `capture_error`/`drain_errors` added and cleared by `reset_json_mode`; caught paths record structured errors; group falls back to `CommandError` only when empty | `TestCapturedErrors`; payload tests |
| F4 — coverage show/run leave `data.status="ok"` on exit-2 failure | Medium | `coverage show`/`run` set `status="error"` in `GdToolsError`/`CoveragePlaytestError` catches | `test_coverage_show_json_payload_error`, `test_coverage_run_json_payload_error` |
| F5 — `-h` treated as help and skips envelope | Low | `help_requested` checks only `--help`; `-h` is a `NoSuchOption` envelope with exit 2 | `test_unknown_short_subcommand_flag_emits_envelope` |
| F6 — uncovered branch entries dropped when types shorter than lines | Low | `build_uncovered_summary` uses `itertools.zip_longest(..., fillvalue="unknown")` | `test_uncovered_summary_keeps_branches_with_missing_types` |
| F7 — format diff test uses dict and omits assertion | Low | Test uses `list[str]` diffs and asserts `data["diffs"]` | `test_format_json_payload` |

## Findings

### Critical

- <none>

### High

- <none>

### Medium

- **R2-M1 — `GdToolsGroup.main()` treats subcommand `--json` flags (e.g., `config show --json`) as root `--json` on parse/runtime exceptions**
  - **File:** `src/gd_tools/cli.py:206`
  - **What:** `if "--json" not in raw_args:` scans all tokens rather than only root tokens preceding the subcommand. `gd-tools config show --json --bogus` enters the root JSON error wrapper in `main()` and emits a root JSON envelope on stdout (`command: "config"`) instead of standard Click error output. The same occurs if a root option fails alongside a subcommand `--json` (e.g., `gd-tools --project /missing version --json`).
  - **Why:** Breaks standard non-root-`--json` CLI behavior (NFR-1) when an exception escapes `invoke` on commands that define their own `--json` option (`version --json`, `config show --json`).
  - **Fix:** Check for `"--json"` only among root-position tokens (scanning `raw_args` before the first non-option subcommand token, skipping values of `--project`/`-p`, matching `_command_from_args`), or guard the fallback envelope emission on a root `--json` token check.
  - **Requirement:** FR-1, NFR-1
  - **Test gap:** `tests/unit/test_cli_json.py` tests `version --json` only on success (`test_version_subcommand_json_flag_unchanged`), not with a subcommand parse error or root parse error.

- **R2-M2 — `migrate` omits `capture_error(e)` in two downstream `MigrationScanError` catch blocks**
  - **File:** `src/gd_tools/commands/migrate.py:108-110`, `src/gd_tools/commands/migrate.py:131-133`
  - **What:** `MigrationScanError` subclasses `GdToolsError` (`src/gd_tools/migration/scan.py:27`). While the initial scan block calls `capture_error(e)`, the `plan_rewrites` (line 108) and `apply_migration` (line 131) catch blocks echo to stderr and call `ctx.exit(2)` without `capture_error(e)`.
  - **Why:** Under `gd-tools --json migrate`, a `MigrationScanError` raised during planning or applying collapses `envelope["errors"][0]` to a generic `CommandError` instead of preserving `MigrationScanError` (FR-5).
  - **Fix:** Add `capture_error(e)` to both `except MigrationScanError as e:` blocks in `src/gd_tools/commands/migrate.py`.
  - **Requirement:** FR-5
  - **Test gap:** `tests/unit/test_cli_json_payloads.py` does not test `MigrationScanError` raised from `plan_rewrites` or `apply_migration` under `--json`.

### Low

- <none>

## Overrides

- <none>

## Plan compliance

All four phases in `plan.md` are marked `verified` with checkpoints and evidence:
- Phase 1 (`P1.T1`–`P1.T3`, checkpoint `3a025e30`, `verification/phase-1.md`)
- Phase 2 (`P2.T1`–`P2.T3`, checkpoint `37c06a20`, `verification/phase-2.md`)
- Phase 3 (`P3.T1`–`P3.T3`, checkpoint `3859d4d3`, `verification/phase-3.md`)
- Phase R1 (`R1.T1`–`R1.T6`, checkpoint `42bab157`, `verification/phase-R1.md`)

Phase R1 stayed strictly within its `Touches` contract (`cli.py`, `json_envelope.py`, `commands/**`, `native_test/command.py`, `coverage/reporter.py`, `tests/unit/**`). Phase 1 and Phase 3 diffs stayed within their `Touches` contracts; Phase 2 modified `src/gd_tools/json_envelope.py` and `src/gd_tools/cli.py` outside its `Touches` list and documented both (plus the absence of a `coverage plan` subcommand) under Deviations in `verification/phase-2.md:76-81`.

## Out of scope

- Pre-existing `Console()` warning print in `src/gd_tools/commands/test_validation.py:212-220` (unchanged from Round 1).
- Non-`GdToolsError` / ad-hoc `ctx.exit(...)` validation paths in subcommands such as `config validate` invalid TOML / removed `test.runtime` / write `OSError` (`commands/config.py:189-225, 331-333`), `migrate` `.gutconfig.json` read errors (`commands/migrate.py:76-84`), and `check_coverage_addon_gate` string refusals (`commands/test.py:428-432`, `commands/coverage.py:444-447`), which continue to surface `CommandError` on non-zero exit when no `GdToolsError` is raised.

## Debt

- R2-M1 — Deferred (Medium, non-blocking edge case for subcommand-local `--json` parse errors); no issue created because `review.issues.auto_create` is `false`.
- R2-M2 — Deferred (Medium, non-blocking generic error code on two downstream `migrate` catch blocks); no issue created because `review.issues.auto_create` is `false`.

## Doc sync

`updated` — Added root-level option-error and caught-error envelope notes to `docs/USER_GUIDE.md` and recorded the post-review R1 behavior in `conductor/tech-stack.md`.

## History

| Round | Verdict | Critical | High | Medium | Low | Fixed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | BLOCK | 0 | 3 | 1 | 3 | 0 |
| 2 | PASS WITH FINDINGS | 0 | 0 | 2 | 0 | 7 |
