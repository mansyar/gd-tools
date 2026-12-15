# Phase 3 Verification - Universal JSON Envelope: Compact Agent Output

- **Track:** `20261215-universal-json-envelope-agent-output`
- **Phase:** Phase 3 - Compact failure formatting and collapsed uncovered ranges
- **Date:** 2026-12-15
- **Branch:** `feat/20261215-universal-json-envelope-agent-output`
- **Base commit:** `177c24c7` (phase-3 base)
- **Head commit:** `6b7f9c18` (implementation head; verification ran against this tree)
- **Result:** PASS

## Primary verification

The brief's `&&` chain was run as three sequential foreground commands with
explicit exit-code checks (PowerShell, so `$env:CI='true'` replaces the inline
`CI=true` assignment):

| Layer | Command | Exit | Summary |
|---|---|---:|---|
| static | `ruff check src/ tests/` | 0 | `All checks passed!` |
| static | `black --check src/ tests/` | 0 | `215 files would be left unchanged.` |
| full suite | `$env:CI='true'; $env:PYTHONPATH='src'; python -m pytest` | 0 | `2434 passed, 10 skipped in 1179.09s (0:19:39)` |

Coverage gate: `TOTAL 6691 statements, 2110 branches, 95.60%` — required
80.0% line / 70.0% branch coverage reached. Notable changed modules:
`src/gd_tools/output.py` 100%, `src/gd_tools/commands/test.py` 99%,
`src/gd_tools/coverage/reporter.py` 98%, `src/gd_tools/test_results.py` 96%,
`src/gd_tools/coverage/orchestrator.py` 83%,
`src/gd_tools/commands/coverage.py` 95%.

Targeted runs before the full suite:

| Command | Exit | Summary |
|---|---:|---|
| `$env:CI='true'; $env:PYTHONPATH='src'; python -m pytest tests/unit/test_compact_output.py -q --no-header --no-cov` | 0 | `18 passed in 0.69s` |
| targeted + adjacent unit suites (`test_test_results`, `test_reporter`, `test_orchestrator`, `test_cli_json_payloads`, `test_cli_json`, `test_cli`, `test_compact_output`) | 0 | `355 passed in 4.43s` |

## Acceptance criteria

| Criterion | Status | Evidence |
|---|---|---|
| FR-4 - compact failure entries in JSON `data.failures` and opt-in terminal output | PASS | `build_compact_failures` / `print_compact_failures` in `src/gd_tools/test_results.py`; `test --compact` flag in `src/gd_tools/commands/test.py`; `tests/unit/test_compact_output.py` |
| NFR-1 - default human output unchanged | PASS | compact mode defaults to `False`; `test_test_default_output_unchanged` and existing `test_test_results.py` tests pass |
| NFR-3 - new tests marked and covered | PASS | `pytestmark = pytest.mark.unit` in `tests/unit/test_compact_output.py`; autouse reset fixture in `tests/unit/conftest.py` |
| AC-3 - `[1,2,3,7]` -> `1-3,7`, branch annotations, token-compact failures in JSON and terminal | PASS | `_line_range_tokens` / `build_uncovered_summary` in `reporter.py`; compact failure rendering tests; full suite green |
| AC-4 - ruff, black, full pytest with coverage gates | PASS | primary verification table above |

## Payload changes

| Command | New `data` fields |
|---|---|
| `test` | `failures`: compact `{suite, test, location?, message, snippet?}` entries, empty on success |
| `coverage show` | `summary`: `{line_rate, branch_rate, covered_lines, total_lines, covered_branches, total_branches}`; `uncovered`: per-file collapsed range summaries, empty when fully covered |
| `coverage run` | `uncovered`: same collapsed summaries from the generated report (empty on early failure) |

## Evidence paths

- `tests/unit/test_compact_output.py` - 18 tests for range coalescing, uncovered summaries, compact failures, JSON payload fields, compact terminal output, flag propagation, and unchanged defaults.
- `src/gd_tools/output.py` - compact-mode flag plus `print_compact` routing through `_render_text` (stderr under `--json`).
- `src/gd_tools/coverage/reporter.py` - `_line_range_tokens`, `build_uncovered_summary`, `build_uncovered_summaries`.
- `src/gd_tools/coverage/orchestrator.py` - `show_coverage_summary(..., uncovered_out, summary_out)` and compact printing.
- `docs/USER_GUIDE.md` - universal `--json` envelope, stream hygiene, `{code, message, hint}` errors, `test --compact`, `coverage show --compact` with collapsed range example.

## Deviations

- `src/gd_tools/cli.py` - not touched; compact mode is a process-wide flag set in the `test` and `coverage show` callbacks, so the root group and `native_test/command.py` (outside Touches) remain unchanged.
- `show_coverage_summary` gained two optional keyword-only-style parameters with `None` defaults; all existing positional/threshold callers remain source-compatible.
- Targeted runs used `--no-cov` to avoid the project's 80% line gate failing on a deliberately narrow selection; the full run had coverage enabled.

## Notes

- Compact test output suppresses the Rich table, per-test diagnostics, Godot stdout/stderr dump, and uncovered panels, while retaining the summary footer.
- Uncovered summaries are collected before threshold checks so `coverage show` reports them in both the success and threshold-failure envelope.
- Commits: `7bb85994` (core helpers and command wiring), `2bb3580e` (regression tests), `6b7f9c18` (docs), plus this evidence commit.

## Primary verification (primary rerun)

Independently re-run by the primary agent in the foreground on the reported tree:

| Layer | Command | Exit | Summary |
|---|---|---:|---|
| static | `ruff check src/ tests/` | 0 | `All checks passed!` |
| static | `black --check src/ tests/` | 0 | `215 files would be left unchanged.` |
| full suite | `$env:CI='true'; $env:PYTHONPATH='src'; python -m pytest` | 0 | `2434 passed, 10 skipped in 1226.57s`; total coverage `95.59%`, gates \(80%\) line / \(70%\) branch reached |

Result: PASS — phase verification confirmed independently.
