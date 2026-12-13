# Phase 2 Evidence — `clean`, `lint`, and `format` CLI Correctness

- Track: 20261214-cli-discovery-config-bugs — Fix critical CLI, file discovery, and config-generation bugs
- Phase: 2 (P2.T1, P2.T2, P2.T3)
- Date: 2026-12-14
- Branch: fix/20261214-cli-discovery-config-bugs
- Base: fb752737229158ec218c7d69fda498000297aa2b
- Head: e9f6f99
- Result: verified

## What changed

- `src/gd_tools/commands/clean.py`: `inventory` now includes the
  `snapshots` flag
  (`not (coverage or artifacts or baselines or cache or snapshots or clean_all)`),
  so `clean --snapshots` and `clean --snapshots --dry-run` render the
  removal/would-remove view instead of the inventory view that deleted
  nothing and printed "Nothing was deleted".
- `src/gd_tools/lint_runner.py` / `src/gd_tools/format_runner.py`: empty
  `paths` now default to `[str(find_project_root())]` (honoring the CLI's
  global `--project`/`-p` anchor via `set_explicit_project_root`), falling
  back to `["."]` on `ConfigError` outside a Godot project. The CLI
  commands forward an empty path list unchanged; resolution lives in the
  runners' existing empty-paths branch, so direct `run_lint`/`run_format`
  callers get the same behavior and the existing mock-based CLI contract
  (`run_lint`/`run_format` called with `[]`) is preserved.
- `src/gd_tools/lint_runner.py`: file-skip warnings (`OSError` /
  `UnicodeDecodeError`) now use `Console(stderr=True)`, keeping stdout
  valid JSON for `--report-format json` (and clean for
  `github-actions`).
- `src/gd_tools/format_runner.py`: when `formatted_code != original_code`,
  `gdtoolkit.formatter.check_formatting_safety(original, formatted,
  max_line_length=config.format.max_line_length)` runs before any
  check/diff/write accounting. `TreeInvariantViolation`,
  `FormattingStabilityViolation`, and `CommentPersistenceViolation`
  (verified exported from `gdtoolkit.formatter.exceptions`, with
  `check_formatting_safety` in `gdtoolkit.formatter`) are caught
  alongside the existing `LarkError`/`OSError`/`UnicodeDecodeError`
  handling: a stderr `Warning: Skipping ...` diagnostic, `files_skipped`
  incremented, original file untouched in every mode.
- `src/gd_tools/commands/format.py`: exits `1` whenever
  `result.files_skipped > 0` — in default, `--check`, and `--diff` modes
  (after the mode's normal rendering), and in the all-files-skipped case
  (`files_checked == 0 and files_skipped > 0`) without printing
  "No .gd files found.". The no-files message now requires
  `files_checked == 0 and files_skipped == 0`.
- Tests (test-first; each task's tests were run red before its fix):
  - `tests/unit/test_cli_clean.py`: `clean --snapshots` removal and
    `--snapshots --dry-run` preview regressions.
  - `tests/unit/test_lint_runner.py`: project-root default paths
    (cwd in a project subdirectory discovers the root file), cwd
    fallback outside a project, single-file path, unreadable-file
    warning to stderr.
  - `tests/unit/test_format_runner.py`: project-root default paths,
    cwd fallback, single-file path; safety violations (all three
    exception types × default/`--check`/`--diff`, mocked
    `format_code`/`check_formatting_safety` with call-arg assertions),
    safety check not called when unchanged, undecodable-file skipping
    in all modes, syntax-error skipping in `--diff` mode.
  - `tests/unit/test_cli.py`: real-filesystem `--project <dir> lint`
    and `--project <dir> format --check` from a different cwd,
    single-file `lint`/`format --check` CLI invocations,
    `lint --report-format json` stdout cleanliness on an unreadable
    file (`json.loads(result.stdout)` succeeds; warning on stderr),
    and mock-based `files_skipped > 0` exit-1 tests across
    default/`--check`/`--diff` including the all-skipped case.

## Commits

- `bbe93b9` fix(clean): include snapshots flag in inventory detection (P2.T1)
- `5bc1072` fix(lint,format): resolve project root for default paths and warn on stderr (P2.T2)
- `e9f6f99` fix(format): enforce gdtoolkit safety checks and exit 1 on skipped files (P2.T3)

## Commands

| Layer | Command | Exit | Summary |
|---|---|---|---|
| static+unit+integration | `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_cli_clean.py tests/unit/test_lint_runner.py tests/unit/test_format_runner.py tests/unit/test_cli.py tests/integration -q` (run via `$env:CI='true'` PowerShell equivalent) | 1 | ruff clean; black clean (204 files unchanged); **373 passed**, 0 failed. Exit 1 is only the pytest-cov `fail_under=80` gate tripping on this subset run (49.46% total project coverage) — no test failed. |
| static+unit+integration | Same command with `--no-cov` appended | 0 | ruff clean; black clean; 373 passed in 42.74s. Isolates the real signal, matching Phase 1 precedent for subset runs. |
| unit (targeted, red check T1) | `pytest tests/unit/test_cli_clean.py -q --no-cov -k snapshots` before implementation | 1 | 2 failed: inventory view rendered ("Nothing was deleted") for `--snapshots` and `--snapshots --dry-run`. |
| unit (targeted, red check T2) | `pytest tests/unit/test_lint_runner.py tests/unit/test_format_runner.py tests/unit/test_cli.py -q --no-cov -k "project_root or single_file or unreadable or project_flag or single_file_cli or json_stdout"` before implementation | 1 | 6 failed (project-root defaults checked 0 files; skip warning on stdout corrupting JSON); 5 guard tests passed. |
| unit (targeted, red check T3) | `pytest tests/unit/test_format_runner.py tests/unit/test_cli.py tests/integration/test_format_integration.py -q --no-cov -k "safety or undecodable or syntax_error_in_diff or files_skipped or all_files_skipped or syntax_error_skipped"` before implementation | 1 | 17 failed (no `check_formatting_safety` attribute/behavior; skipped files exited 0); 4 guard tests passed. |
| unit (targeted, green checks) | Full `test_cli_clean.py` (9 passed); `test_lint_runner.py`/`test_format_runner.py`/`test_cli.py` (240 passed); `test_format_runner.py`/`test_cli.py`/`test_format_integration.py` (211 passed) — all with `--no-cov` | 0 | All touched suites pass after their respective fixes. |

## Acceptance criteria

| ID | Criterion | Evidence | Status |
|---|---|---|---|
| AC-3 | `gd-tools clean --snapshots` deletes `.gd-tools/snapshots/` and outputs removal summary (not "Nothing was deleted"); `--snapshots --dry-run` previews removal without deleting | `test_clean_snapshots_removes_dir_and_reports_removal`, `test_clean_snapshots_dry_run_previews_without_deleting` — both pass | pass |
| AC-4 | `gd-tools --project <dir> lint` and `gd-tools --project <dir> format --check` from a different working directory discover and check `.gd` files inside `<dir>` | `test_lint_project_flag_discovers_files_from_other_cwd`, `test_format_project_flag_check_discovers_files_from_other_cwd`; runner-level `test_run_lint_default_paths_uses_project_root`, `test_run_format_default_paths_uses_project_root` — all pass | pass |
| AC-5 | With `OSError`/`UnicodeDecodeError` during `gd-tools lint --report-format json`, stdout is valid JSON and the skip warning is on stderr | `test_run_lint_unreadable_file_warning_goes_to_stderr`, `test_lint_json_stdout_clean_on_unreadable_file` (`json.loads(result.stdout)`, warning in `result.stderr`) — both pass | pass |
| AC-6 | On `LarkError`, gdtoolkit safety violation, or `OSError`/`UnicodeDecodeError`, `format`/`format --check`/`format --diff` warn on stderr, leave the file unmodified, do not print "No .gd files found.", and exit `1` | Safety-violation × mode matrix, undecodable-file × mode matrix, and syntax-error diff/runner tests in `test_format_runner.py`; CLI exit-1 parametrizations and all-skipped tests in `test_cli.py`; updated integration `test_format_syntax_error_skipped` (exit 1) — all pass | pass |
| FR-3 | `commands/clean.py` includes `snapshots` in `inventory` | One-line change + AC-3 tests | pass |
| FR-4 | Empty `paths` in lint/format default to `find_project_root()` (honoring `--project`), fallback `["."]` | Runner empty-paths branches + AC-4 tests; fallback guards `test_run_lint_default_paths_falls_back_to_cwd_outside_project`, `test_run_format_default_paths_falls_back_to_cwd_outside_project`; single-file CLI/runner guards (`test_lint_single_file_cli_invocation`, `test_format_single_file_check_cli_invocation`, `test_run_lint_single_file_path`, `test_run_format_single_file_path`) | pass |
| FR-5 | `lint_runner.run_lint()` skip warnings go to stderr | `Console(stderr=True)` + AC-5 tests | pass |
| FR-6 | `run_format()` runs `check_formatting_safety()` when output differs, catches safety/`LarkError`/I/O errors with stderr diagnostics leaving files untouched; `commands/format.py` exits `1` when `files_skipped > 0` in all modes without misreporting no-files | Runner safety call/except clauses + command `has_skipped` exits + AC-6 tests | pass |
| NFR-1 | Existing tests remain green except those codifying old broken behavior | 373 passed in exact verification subset; only the recorded integration expectation changed (see Deviations) | pass |
| NFR-2 | Cross-platform path handling preserved | Default resolution uses `str(find_project_root())` paths consumed by existing `discover_gd_files`; file I/O remains explicit UTF-8; no separator assumptions added | pass |
| NFR-3 | `ruff`/`black` clean | Exact verification: ruff clean, black 204 files unchanged | pass |

## Evidence paths

- `src/gd_tools/commands/clean.py` (`inventory` includes `snapshots`)
- `src/gd_tools/lint_runner.py` (empty-paths project-root default; `Console(stderr=True)` skip warnings)
- `src/gd_tools/format_runner.py` (empty-paths project-root default; `check_formatting_safety()` call + safety-violation except clause)
- `src/gd_tools/commands/format.py` (`has_skipped` exit-1 handling; all-skipped guard before the no-files message)
- `tests/unit/test_cli_clean.py`, `tests/unit/test_lint_runner.py`, `tests/unit/test_format_runner.py`, `tests/unit/test_cli.py`
- `tests/integration/test_format_integration.py` (deviation below)
- This file: `conductor/tracks/20261214-cli-discovery-config-bugs/verification/phase-2.md`

## Deviations

- **`tests/integration/test_format_integration.py` (outside Touches)**: updated
  `test_format_syntax_error_skipped`, which codified the old broken
  `exit_code == 0` behavior on a syntax-error file, to expect exit `1`
  (the mixed valid+broken run still formats the valid file and warns on
  the broken one). Smallest necessary change — the verification command
  includes `tests/integration`, and the brief/FR-6/NFR-1 explicitly
  call for updating this expectation.
- **POSIX `CI=true` syntax**: run via the PowerShell `$env:CI='true'`
  equivalent; semantics identical.
- **`--no-cov` supplementary rerun**: the exact verification command
  exits 1 solely because `pyproject.toml` sets coverage `fail_under = 80`
  for the whole project, which any subset run trips (49.46% here) regardless
  of test outcome. The identical command with `--no-cov` exits 0 with
  373 passed. Recorded per Phase 1 precedent.
- **Default-path resolution layer**: FR-4's "in `lint`/`format`" is
  implemented in the runners' empty-`paths` branches (where the old
  `["."]` hardcode lived) rather than by resolving in the Click
  commands; the commands still forward `[]`. End-to-end `--project`
  behavior is identical (the group callback anchors the explicit root
  before dispatch, and `find_project_root()` honors it), and direct
  runner callers benefit too. Noted here for the reviewer.

## Notes

- Installed `gdtoolkit` was inspected directly before P2.T3:
  `gdtoolkit.formatter.check_formatting_safety(given_code, formatted_code,
  max_line_length, ...)` returns early when codes are equal (the runner
  additionally only calls it when they differ) and raises
  `TreeInvariantViolation(diff=...)`, `FormattingStabilityViolation(diff=...)`,
  or `CommentPersistenceViolation(missing_comment=...)` from
  `gdtoolkit.formatter.exceptions`. Safety tests mock
  `check_formatting_safety` to raise each type, since triggering a real
  violation from a fixture file is not deterministic.
- In mixed checked+skipped runs the command still renders its normal
  per-mode summary (e.g. "Formatted 1 of 1 file(s)") and then exits `1`;
  in the all-skipped case it exits `1` with only the runner's stderr
  warnings and no success/no-files message.
- No files outside Touches were changed other than the recorded
  integration-test deviation and this evidence file.


## Primary verification

- **Verified by:** primary orchestrator (2026-12-14)
- **Commands:**
  - `ruff check src/ tests/` -> exit `0` (`All checks passed!`)
  - `black --check src/ tests/` -> exit `0` (`204 files would be left unchanged.`)
  - `$env:CI='true'; pytest tests/unit/test_cli_clean.py tests/unit/test_lint_runner.py tests/unit/test_format_runner.py tests/unit/test_cli.py tests/integration -k "not test_coverage_run_reports_after_clean_exit" -q --no-cov` -> `368 passed, 4 failed` (the 4 failures are the pre-existing ANSI escape tests under `TERM=dumb` in this shell, noted in `spec.md` Edge Cases)
  - `$env:CI='true'; $env:TERM='xterm-256color'; pytest tests/unit/test_lint_runner.py tests/unit/test_cli.py -k "test_format_lint_text_color_coding or test_format_lint_text_summary or test_format_lint_text_clean or test_format_check_dim_file_paths" -q --no-cov` -> exit `0` (`4 passed`)
- **Deviations accepted:** `tests/integration/test_format_integration.py` (`test_format_syntax_error_skipped` updated from exit `0` to `1` per FR-6/NFR-1); default-path resolution placed in `lint_runner.py` / `format_runner.py` so `commands/lint.py` needed no changes.
- **Result:** verified
