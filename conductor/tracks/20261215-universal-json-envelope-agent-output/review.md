# Review: Add universal --json CLI envelope, strict stdout/stderr hygiene, and compact agent failure & uncovered-coverage output

- **Track:** `20261215-universal-json-envelope-agent-output`
- **Type:** `feature`
- **Branch:** `feat/20261215-universal-json-envelope-agent-output`
- **Range:** `71f67f7c..71b9ec18 -- . ':!conductor'` (28 files, +2593/-111; checkpoints `3a025e30`, `37c06a20`, `3859d4d3`)
- **Date:** 2026-12-15
- **Verdict:** `BLOCK`

## Summary

The track builds the `gd_tools.json_envelope` infrastructure, routes Rich/output helpers to stderr in `--json` mode while suppressing network update and addon checks, populates `data` payloads across the CLI command groups, and adds well-tested compact test-failure and coalesced uncovered-range summaries (`test --compact`, `coverage show --compact`). Static checks and the full 2434-test suite pass with 95.59% coverage on the current non-conductor tree.

Three High findings block acceptance: root-level pre-body Click parse errors bypass the envelope; `test --coverage --min` threshold failures overwrite executed test results with an empty error payload; and subcommands catching `GdToolsError`/`ConfigError`/`TestFailureError`/`CoverageThresholdError` and calling `ctx.exit()` discard the structured error code/message/hint. One Medium and three Low findings are also recorded.

## Verification

Reused from `conductor/tracks/20261215-universal-json-envelope-agent-output/verification/integrated.md` (`d4b69763..HEAD -- . ':!conductor'` empty):

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| lint | `ruff check src/ tests/` | pass — All checks passed | `verification/integrated.md` |
| format | `black --check src/ tests/` | pass — 215 files unchanged | `verification/integrated.md` |
| test + coverage | `$env:CI='true'; $env:PYTHONPATH='src'; python -m pytest` | pass — 2434 passed, 10 skipped; 95.59% total coverage (80% line / 70% branch gates met) | `verification/integrated.md` |
| typecheck | not configured | n/a | `conductor/workflow.md` |
| build | not required for this track | n/a | `conductor/workflow.md` |

## Requirements

| ID | Implemented by | Verified by | Status |
| --- | --- | --- | --- |
| FR-1 | `json_envelope.py`, `cli.py` | `tests/unit/test_json_envelope.py`, `test_cli_json.py`, `test_cli_json_payloads.py` | partial (F1, F5) |
| FR-2 | `output.py`, `update_check.py`, `addon_check.py`, `cli.py` | `test_cli_json.py`, `test_output.py`, Phase 1/2 smoke runs | covered |
| FR-3 | `commands/*.py`, `json_envelope.py` | `test_cli_json_payloads.py`, `test_cli_json.py` | partial (F2, F4) |
| FR-4 | `test_results.py`, `coverage/reporter.py`, `coverage/orchestrator.py`, `output.py`, `commands/test.py`, `commands/coverage.py` | `tests/unit/test_compact_output.py`, `docs/USER_GUIDE.md` | covered |
| FR-5 | `errors.py`, `json_envelope.py`, `cli.py`, `commands/*.py` | `test_errors.py`, `test_json_envelope.py`, `test_cli_json.py`, `test_cli_json_payloads.py` | partial (F1, F3) |
| NFR-1 | `cli.py`, `output.py`, `commands/*.py`, `test_results.py`, `coverage/orchestrator.py` | `test_cli_json.py::TestDefaultOutputUnchanged`, `test_compact_output.py`, full suite | covered |
| NFR-2 | `json_envelope.py`, `cli.py`, `output.py` | `test_json_envelope.py::TestEmitEnvelope`, `test_cli_json.py` | partial (F1, F5) |
| NFR-3 | All new test modules, `tests/unit/conftest.py` | `pytestmark = pytest.mark.unit` in all 4 new test files; 95.59% coverage | covered |
| AC-1 | `cli.py`, `commands/*.py` | `test_cli_json.py`, `test_cli_json_payloads.py` | covered |
| AC-2 | `output.py`, `commands/*.py`, `test_results.py` | `TestDefaultOutputUnchanged`, `test_test_default_output_unchanged`, `test_coverage_show_default_output_unchanged` | covered |
| AC-3 | `coverage/reporter.py`, `test_results.py`, `commands/test.py`, `commands/coverage.py` | `test_compact_output.py` (18 tests) | covered |
| AC-4 | All phases | `verification/integrated.md` | covered |

## Findings

### Critical

- <none>

### High

- **F1 — Pre-body root option parse errors (e.g., bad `--project` path) bypass the `--json` envelope**
  - **File:** `src/gd_tools/cli.py:141-240`, `src/gd_tools/cli.py:263-271`
  - **What:** Root options (`--project`, `--verbose`, `--quiet`, `--json`) are parsed inside Click's `make_context()` / `parse_args()` before `GdToolsGroup.invoke(ctx)` runs. Running `python -m gd_tools --json --project /nonexistent_dir_xyz doctor` prints Click's usage error to stderr, exits 2, and writes nothing to stdout. Same for any unknown root option (`gd-tools --json --badflag`).
  - **Why:** Violates FR-1, FR-5, NFR-2, and the explicit spec edge case (`spec.md:69`: bad `--project` path still produces a valid JSON error envelope on stdout when `--json` was passed).
  - **Fix:** Override `main()` on `GdToolsGroup` to detect `--json` in `args` (when `--help`/`--version` are not present before a subcommand error), invoke `super().main(..., standalone_mode=False)` inside `try/except click.ClickException` with stdout redirected to stderr, and emit the structured error envelope on stdout before exiting with `exit_code_from_exception(exc)`.
  - **Requirement:** FR-1, FR-5, NFR-2
  - **Test gap:** `tests/unit/test_cli_json.py:204-213` tests `--verbose --quiet` caught inside `cli()`, but does not test `gd-tools --json --project /nonexistent doctor` or unknown root options.

- **F2 — `gd-tools --json test --coverage --min <N>` discards test results with `_error_payload("error")` on threshold failure**
  - **File:** `src/gd_tools/commands/test.py:448-469`, `src/gd_tools/native_test/command.py:446-476`
  - **What:** When tests pass and only the coverage threshold fails (`CoverageThresholdError` at `native_test/command.py:475`), `set_data_payload(_result_payload(test_result))` at `commands/test.py:448` is skipped and `except GdToolsError` sets `data` to `_error_payload("error")` (`status: "error"`, `total: 0`, `passed: 0`, `failed: 0`, `duration: 0.0`, `failures: []`), erasing executed results and omitting coverage threshold/uncovered details.
  - **Why:** Violates FR-3 and the explicit spec edge case (`spec.md:68`: `gd-tools --json test --coverage --min 95` when threshold fails or tests fail still emits one valid JSON envelope with failure/coverage details and exits 1).
  - **Fix:** Attach `result` (or `e.result = result`) on `coverage_error` in `native_test/command.py:474-475` and handle `except CoverageThresholdError as e:` in `commands/test.py` so `_result_payload(e.result, status="failed")` (plus coverage summary/uncovered info from `e.report_result` when available) is stored in `data` while exiting `e.exit_code` (1 or 2).
  - **Requirement:** FR-3, FR-4
  - **Test gap:** Neither `tests/unit/test_cli_json_payloads.py` nor `test_compact_output.py` tests `gd-tools --json test --coverage --min 95` when `CoverageThresholdError` is raised.

- **F3 — Subcommands catch `GdToolsError` / `ConfigError` / `TestFailureError` / `CoverageThresholdError` and call `ctx.exit(...)`, collapsing `errors` to generic `CommandError`**
  - **File:** `src/gd_tools/cli.py:194-228`, `src/gd_tools/commands/test.py:449-469`, `src/gd_tools/commands/coverage.py:105-254`, `src/gd_tools/commands/coverage.py:337-485`, `src/gd_tools/commands/config.py:65-77`, `src/gd_tools/commands/config.py:133-145`, `src/gd_tools/commands/init.py:20-23`, `src/gd_tools/commands/install_hooks.py:113-116`, `src/gd_tools/commands/lint.py:70-73`, `src/gd_tools/commands/format.py:37-40`, `src/gd_tools/commands/migrate.py:56-67`
  - **What:** `GdToolsGroup.invoke` only calls `error_from_exception(failure)` when an exception escapes `super().invoke(ctx)`. Because subcommands catch `ConfigError`, `GodotNotFoundError`, `CoveragePlanError`, `CoverageThresholdError`, `CoveragePlaytestError`, and `TestFailureError` and convert them to `ctx.exit(e.exit_code)`, the group receives `click.exceptions.Exit` and fabricates `{"code": "CommandError", "message": "Command '<cmd>' exited with status <N>.", "hint": None}`, discarding the exception class name, message, and hint.
  - **Why:** Violates FR-5 (`{code, message, hint}` entries in `errors`) and contradicts `errors.py:140-145` and `docs/USER_GUIDE.md:317-319`.
  - **Fix:** Add `capture_error(exc_or_entry)` / `drain_errors()` to `json_envelope.py` (cleared in `reset_json_mode()`), record `error_from_exception(e)` in subcommand `except` blocks (or re-raise in JSON mode after `set_data_payload`), and fall back to `CommandError` in `GdToolsGroup.invoke` only when `drain_errors()` is empty on a nonzero exit. Update `tests/unit/test_cli_json_payloads.py:337-339`.
  - **Requirement:** FR-5
  - **Test gap:** `tests/unit/test_cli_json.py:169-181` only tests `GdToolsError` raised by `doctor` (which does not catch it); no test asserts `ConfigError`, `CoverageThresholdError`, or `TestFailureError` codes/messages in `envelope["errors"]` for commands that catch them.

### Medium

- **F4 — `coverage show` and `coverage run` leave `data["status"] == "ok"` when `GdToolsError` / `CoveragePlaytestError` fails**
  - **File:** `src/gd_tools/commands/coverage.py:202-235`, `src/gd_tools/commands/coverage.py:427-485`
  - **What:** Both commands pre-populate `data["status"] = "ok"` before invoking the runner and update only on `CoverageThresholdError`. When `CoveragePlanError`, `CoveragePlaytestError`, or another `GdToolsError` is caught, the envelope has `ok: false`, `exit_code: 2`, but `data.status == "ok"`.
  - **Why:** Contradictory status field for machine consumers on exit-2 failures.
  - **Fix:** Update `set_data_payload` with `"status": "error"` in the `except (CoveragePlaytestError, GdToolsError)` paths of `coverage show` and `coverage run`.
  - **Requirement:** FR-3
  - **Test gap:** `tests/unit/test_cli_json_payloads.py:388-492` does not test exit-2 `GdToolsError` / `CoveragePlaytestError` paths for `coverage show` or `coverage run`.

### Low

- **F5 — `help_requested` checks `-h` even though the CLI only enables `--help`**
  - **File:** `src/gd_tools/cli.py:180`
  - **What:** `help_requested = any(arg in ("-h", "--help") for arg in ctx.args)` matches `-h`, which Click does not accept on the group (no `help_option_names` configured). `python -m gd_tools --json doctor -h` exits 2 with `Error: No such option: -h` on stderr and no JSON envelope on stdout.
  - **Why:** Passing `-h` under `--json` fails without an envelope.
  - **Fix:** Check only `"--help"` (or support `-h` via `context_settings={"help_option_names": ["-h", "--help"]}`).
  - **Requirement:** FR-1, NFR-2
  - **Test gap:** `tests/unit/test_cli_json.py:52-65` only tests `--help`, not `-h`.

- **F6 — `build_uncovered_summary` drops branch entries when `uncovered_branch_types` is shorter than `uncovered_branches`**
  - **File:** `src/gd_tools/coverage/reporter.py:635-645`
  - **What:** `uncovered_branches` uses `zip(..., strict=False)`, while `branch_annotation` uses `fs.uncovered_branches` directly. If a `FileSummary` omits `uncovered_branch_types` (default `[]`), annotation renders `[branch 28]` while `uncovered_branches` is `[]`.
  - **Why:** Potential mismatch between annotation and structured branch entries for callers constructing `FileSummary` without branch types.
  - **Fix:** Use `itertools.zip_longest(fs.uncovered_branches, fs.uncovered_branch_types, fillvalue="unknown")`.
  - **Requirement:** FR-4
  - **Test gap:** `tests/unit/test_compact_output.py:130-156` passes matching `branch_types` in all helper tests.

- **F7 — `test_format_json_payload` stubs `FormatResult.diffs` as a `dict` instead of `list[str]`**
  - **File:** `tests/unit/test_cli_json_payloads.py:143`
  - **What:** `test_format_json_payload` constructs `FormatResult(..., diffs={"res://a.gd": "diff"})`, whereas `format_runner.py:69` defines `diffs: list[str]`. `commands/format.py:65` calls `list(result.diffs)`, turning a dict into its keys and hiding the mismatch because `data["diffs"]` is unasserted.
  - **Why:** Weakens test fidelity for `format --diff` JSON payloads.
  - **Fix:** Pass `diffs=["--- a.gd\n+++ a.gd\n..."]` and assert `data["diffs"]`.
  - **Requirement:** FR-3
  - **Test gap:** `data["diffs"]` is unasserted in `test_format_json_payload`.

## Overrides

- <none>

## Plan compliance

All three phases in `plan.md` are marked `verified` with checkpoints (`3a025e30`, `37c06a20`, `3859d4d3`), evidence files (`phase-1.md`, `phase-2.md`, `phase-3.md`, `integrated.md`), and all 9 tasks (`P1.T1`–`P3.T3`) checked off. Phase 1 and Phase 3 diffs stayed strictly within their `Touches` contracts; Phase 2 modified `src/gd_tools/json_envelope.py` and `src/gd_tools/cli.py` outside its `Touches` list and documented both (plus the absence of a `coverage plan` subcommand) under Deviations in `verification/phase-2.md:76-81`.

## Out of scope

- Pre-existing `Console()` warning print in `src/gd_tools/commands/test_validation.py:212-220` (not touched in this diff): `RuleSeverity.WARNING` prints directly via `Console().print(...)` instead of `output.print_warning(...)`, so soft flag warnings like `--min` without `--coverage` are not captured into `envelope["warnings"]`.

## Debt

- <none>

## Doc sync

`pending` — to be updated after review fixes.

## History

| Round | Verdict | Critical | High | Medium | Low | Fixed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | BLOCK | 0 | 3 | 1 | 3 | 0 |
