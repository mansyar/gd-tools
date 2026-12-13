# Phase 2 Verification — Boilerplate-Unit-Test Trim and ANSI/Rich Terminal Determinism

- **Track:** 20261214-prune-unnecessary-unit-tests — Prune unnecessary, dead-legacy, and brittle unit tests
- **Phase:** 2
- **Date:** 2026-12-14
- **Branch:** chore/20261214-prune-unnecessary-unit-tests
- **Base commit:** 87edd7590530b6afc5dd4c236bc04f661e642372
- **Head commit (code):** 2552906fe65b5873b0b4e168b2db5084b35382be (this evidence file is committed separately on top)
- **Result:** verified — all exact verification commands exit 0, including the full unit suite under `NO_COLOR=1 TERM=dumb`, with zero `SyntaxWarning`s.

## Commits

| Task | Commit | Subject |
| --- | --- | --- |
| P2.T1 | 680d5bd5415d6fcacb4d82193477be0f7ac4d6d0 | test(unit): Trim boilerplate stub tests and fix SyntaxWarning |
| P2.T2 | 2552906fe65b5873b0b4e168b2db5084b35382be | test(unit): Isolate ANSI tests from NO_COLOR and TERM=dumb |

## Commands

Exact phase verification (PowerShell: `$env:CI='true'` set before each `pytest` invocation, commands run synchronously in the foreground):

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | 0 | All checks passed |
| static | `black --check src/ tests/` | 0 | 201 files would be left unchanged |
| unit | `$env:CI='true'; pytest tests/unit -q` (with `NO_COLOR`/`TERM` cleared) | 0 | 1844 passed, 3 skipped in 23.62s; coverage 94.91% (fail-under 80 reached) |
| unit (hostile env) | `$env:CI='true'; $env:NO_COLOR='1'; $env:TERM='dumb'; pytest tests/unit -q` | 0 | 1844 passed, 3 skipped in 18.40s; coverage 94.91% — identical counts to the default-env run |
| syntax | `python -c` compile of every `tests/unit/test_*.py` with `warnings.simplefilter('error', SyntaxWarning)` | 0 | All unit test files compile with zero SyntaxWarning |
| syntax | `$env:CI='true'; python -W error::SyntaxWarning -m pytest tests/unit/test_watch_observer.py -q --no-cov` | 0 | 11 passed |

Pre-fix reproduction (before any Phase 2 edits), targeted selection under `$env:CI='true'; $env:NO_COLOR='1'; $env:TERM='dumb'`:

`pytest tests/unit/test_output.py tests/unit/test_terminal_reporter.py tests/unit/test_cli.py::test_format_check_dim_file_paths tests/unit/test_lint_runner.py tests/unit/test_orchestrator.py tests/unit/test_test_results.py -q` → **21 failed / 145 passed** (7 in `test_output` colour tests, 6 in `test_terminal_reporter`, 1 in `test_cli`, 3 in `test_lint_runner`, 2 in `test_orchestrator`, 2 in `test_test_results`), matching the spec's AC-4 failure list exactly.

Targeted post-fix runs (all with `--no-cov`): the six ANSI-touched files pass under both the default env and `NO_COLOR=1 TERM=dumb` (319 passed each way); `test_main`/`test_package`/`test_errors`/`test_watch_observer` pass with `-W error::SyntaxWarning` (25 passed).

## Acceptance Criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| FR-4 | Stub/duplicate boilerplate unit tests trimmed; `SyntaxWarning` in `test_watch_observer.py` fixed | `test_main.py`: both `*_test_stub_exit_code_2` tests and `TestMain.test_main_version`/`test_main_help` removed; `TestPythonDashM` `python -m` version/help and `TestMain.test_main_catches_gd_tools_error` kept. `test_package.py::test_version` and `test_errors.py::test_gd_tools_error_is_exception` removed. `test_watch_observer.py:205` docstring converted to raw `r"""..."""`. Zero SyntaxWarnings by compile check and `-W error::SyntaxWarning` run above. | pass |
| AC-4 | ANSI/Rich terminal unit tests pass deterministically regardless of `NO_COLOR` or `TERM=dumb` | Full `tests/unit` run under `NO_COLOR=1 TERM=dumb` exits 0 with counts identical to the default-env run (1844 passed, 3 skipped). `test_output.py` ANSI tests install a forced console via `_install_forced_console()` (clears both env vars, then `Console(force_terminal=True, no_color=False, color_system="standard")`). `test_terminal_reporter.py` gets an autouse `_clean_terminal_env` fixture clearing both vars before each `generate_terminal_report()` call, so column headers, full `res://` paths, and ANSI rate colours hold. Redundant raw-ANSI assertions removed from `test_cli.py`, `test_lint_runner.py`, `test_orchestrator.py`, and `test_test_results.py` (details below); no bare `Console(force_terminal=True)` remains in those files. | pass |
| NFR-1 | `ruff`, `black`, and the unit suite exit 0 after the track (phase scope) | All exact commands in the table above exit 0; no retries were needed. | pass |

### ANSI-removal accounting (P2.T2.1)

Tests whose only purpose was a raw-ANSI assertion were deleted whole, because their semantic behaviour is already asserted by named neighbouring tests; mixed tests keep their semantic assertions with only the forced-colour sections removed:

| Removed/changed test | Disposition |
| --- | --- |
| `test_cli.py::test_format_check_dim_file_paths` | Deleted (was ANSI-only plus `test.gd` rendering/exit 1, already covered by `test_format_check_needs_formatting` asserting `a.gd`/`b.gd`, exit 1, and both count lines). Unused `rich.console.Console` import removed. |
| `test_lint_runner.py::test_format_lint_text_color_coding` | Deleted (ANSI-only; error/warning line rendering already covered by `test_format_lint_text_with_violations`). |
| `test_lint_runner.py::test_format_lint_text_summary` | Forced-terminal red/yellow summary sections removed; semantic assertions (`1 errors`, `1 warnings`, `5 files checked`) kept. `monkeypatch` parameter and "colored by severity" docstring wording dropped. |
| `test_lint_runner.py::test_format_lint_text_clean` | Forced-terminal green section removed; semantic assertions (`[OK]`, `No lint issues found.`) kept. `monkeypatch` parameter and "green-colored" docstring wording dropped. Unused `Console` import removed. |
| `test_orchestrator.py::test_show_coverage_summary_color_coded_above_threshold` / `..._below_threshold` | Both deleted (ANSI-only; threshold pass/fail semantics already covered by `test_show_coverage_summary_threshold_at_or_above_no_error` and `test_show_coverage_summary_threshold_below_raises_error`). Section comment renamed to `# --- Coverage summary footer ---`. |
| `test_test_results.py::test_format_test_results_color_coding` / `test_format_test_results_success_color` | Both deleted (ANSI-only; `[OK]`/counts already covered by `test_format_test_results_all_pass`, `1 failed` by `test_format_test_results_with_failures`). Unused `Console` import removed. |

ANSI coverage itself is consolidated in the two places that assert it deterministically: `tests/unit/test_output.py` (seven forced-console colour tests via `_install_forced_console`) and `tests/unit/test_terminal_reporter.py` (ANSI rate colours under the autouse env-clearing fixture).

## Evidence Paths

- This report: `conductor/tracks/20261214-prune-unnecessary-unit-tests/verification/phase-2.md`
- Code commits: 680d5bd (P2.T1), 2552906 (P2.T2) on `chore/20261214-prune-unnecessary-unit-tests`
- No binary/screenshot evidence required for this phase.

## Deviations

- **ANSI-only tests deleted whole rather than converted to semantic duplicates:** The plan calls for removing redundant raw-ANSI assertions while keeping semantic text assertions. For tests whose only assertion was ANSI (listed above), there was no unique semantic assertion to keep — each is itemised against the neighbouring test that already covers the behaviour — so the tests were deleted instead of retained as duplicates. Mixed tests kept all semantic assertions verbatim.
- **Terminal-reporter isolation is test-side only:** `src/gd_tools/coverage/terminal_reporter.py` builds its own `Console(file=..., force_terminal=True, width=120)` per call and is outside Phase 2 Touches, so determinism is achieved by the autouse fixture clearing `NO_COLOR`/`TERM` before each call (verified: Rich reads the environment at console construction, which happens inside `generate_terminal_report()`). No production code changed.
- **Docstring/signature tidy-ups:** Dropped now-misleading colour claims and unused `monkeypatch` parameters in the two `test_lint_runner` tests, and renamed the orchestrator section comment after the colour-coding tests were deleted. All within touched files and required for accuracy/ruff cleanliness.
- Verification commands used the PowerShell env equivalents specified in the brief (`$env:CI='true'`, `$env:NO_COLOR='1'`, `$env:TERM='dumb'`); targeted runs used `python -m pytest ... --no-cov` to avoid the subset coverage fail-under noise documented in Phase 1. The full-suite exact commands were run as `pytest tests/unit -q` without `--no-cov`.

## Notes

- Root causes verified experimentally before editing: on Windows, `Console(force_terminal=True)` alone emits no ANSI under `NO_COLOR=1`/`TERM=dumb`, while explicit `no_color=False, color_system="standard"` restores colour, and clearing both variables before `generate_terminal_report()` restores the full-width (120-column) table with headers, `res://` paths, and ANSI codes intact.
- The full-suite result is identical in both environments (1844 passed, 3 skipped, 94.91% coverage), so no other unit file depended on the hostile-env behaviour.
- Working tree clean after the code commits (`git status --short` empty apart from this evidence file); `htmlcov/` and coverage artifacts from verification runs are gitignored.

## Primary verification

- **Squashed checkpoint:** `5a9e275` (`chore(tests): Trim boilerplate unit tests, fix SyntaxWarning, and isolate Rich/ANSI tests`)
- **Commands run by primary:**
  - `ruff check src/ tests/` → exit `0` (`All checks passed!`)
  - `black --check src/ tests/` → exit `0` (`201 files would be left unchanged`)
  - `$env:CI="true"; pytest tests/unit -q` (with `TERM`/`NO_COLOR` cleared) → exit `0` (`1844 passed, 3 skipped`, coverage `94.91%`)
  - `$env:CI="true"; $env:NO_COLOR="1"; $env:TERM="dumb"; python -W error::SyntaxWarning -m pytest tests/unit -q` → exit `0` (`1844 passed, 3 skipped`, coverage `94.91%`, zero `SyntaxWarning`)
- **Result:** verified
