# Phase R1 Verification — Review Fixes (MED-1, MED-2, MED-3, LOW-1, LOW-2, LOW-3)

- Track: 20261214-coverage-accuracy-report-fixes — Fix coverage line/branch accuracy, JSON clobbering, and LCOV/Cobertura compliance
- Phase: R1 — Review Fixes
- Date: 2026-12-14
- Branch: `fix/20261214-coverage-accuracy-report-fixes`
- Base: `62e1259891992a11ba6e24ebbe6fa571a3f2db4b`
- Head (code): `5f12921e` (evidence commit on top)
- Result: **verified**

## Commits

| Commit | Message | Tasks |
|---|---|---|
| `9e1cae08` | fix(coverage): Require trailing colon to terminate multiline headers | R1.T1 (MED-1) |
| `8663c4db` | fix(coverage): Port body-indent detection to the native collector | R1.T2 (MED-2) |
| `efde869c` | fix(coverage): Aggregate all plan points per line in HTML views | R1.T3 (MED-3) |
| `18cabde3` | docs(coverage): Correct terminal docstring and branch-arm lists | R1.T4 (LOW-1, LOW-2, LOW-3) |
| `5f12921e` | style(tests): Format coverage instrumentation tests with Black | formatting only (layer-1 gate) |
| this commit | docs(conductor): add phase R1 verification evidence | this file |

## Commands

| Layer | Command | Exit | Summary |
|---|---|---|---|
| Lint / format / unit (brief) | `$env:CI='true'; $env:TERM=''; ruff check src/ tests/ && black --check src/ tests/ && pytest tests/unit -q` | 0 | ruff: all checks passed. black: 201 files unchanged (after one Black reformat of `tests/integration/test_coverage_instrumentation_parses.py`, committed as `5f12921e`). pytest: **1867 passed, 3 skipped** (94.98% total coverage, 80% gate reached). |
| Integration (brief) | `$env:CI='true'; $env:TERM=''; pytest tests/integration -q --no-cov` | 0 | **117 passed** in 42.67s. |
| E2E smoke (brief) | `$env:CI='true'; $env:TERM=''; pytest -m e2e_smoke -q --no-cov` | 0 | **5 passed, 2144 deselected** in 105.80s. |
| Targeted, pre-fix (diagnostic) | `pytest tests/integration/test_coverage_instrumentation_parses.py -k "typed_for or inline_single or typed or for_stmt_typed" ...` | 1 | 4 failed — direct `_find_header_end` units, tracker placement, and the Godot batch (`for_stmt_typed_ml.gd`: `Expected closing "]" after array elements`). Confirms MED-1 reproduction. |
| Targeted, pre-fix (diagnostic) | `pytest tests/integration/test_coverage_instrumentation_parses.py -k "blank_line_after_colon or tracks_the_collector" -q --no-cov` | 1 | 3 failed — `blank_line_after_colon.gd` parse: `Expected indented block after "if" block`; indent unit; parity asserts. Confirms MED-2 reproduction. |
| Targeted, pre-fix (diagnostic) | `pytest tests/unit/test_html_reporter.py -k "max_across_multiple" -q --no-cov` | 1 | 1 failed — `lines[5]["hits"] == 0`, expected `3`. Confirms MED-3 reproduction. |
| Targeted, post-fix | parses typed/inline units + playtest `for_zero_iterations_typed_multiline_header`; blank-line units + parity; full `tests/unit/test_html_reporter.py` | 0 | All pass (5 selected parses/playtest checks incl. Godot load; 3 blank/parity checks; 34 html_reporter unit tests, lint-clean). |

## Acceptance criteria

| ID | Criterion | Evidence | Status |
|---|---|---|---|
| MED-1 / R1.T1 | `_find_header_end` accepts a depth-0 `:` as header terminator only when the rest of the line is whitespace/comment; typed-for annotation colons are skipped; inline single-line blocks fail open to `-1` | Trailing-colon guard added in `src/gd_tools/addons/gd-tools-test/gd_tools_native_coverage.gd`, `src/gd_tools/addons/gd-tools-coverage/coverage.gd`, and the Python port in `tests/integration/test_coverage_instrumentation_parses.py` (non-trailing colons set `last_code` and scanning continues; depth>0 handling unchanged). Pinned by `test_find_header_end_skips_typed_for_annotation_colon`, `test_find_header_end_fails_open_for_inline_single_line_block`, `test_multiline_typed_for_tracker_lands_after_terminator`, the `for_stmt_typed_ml` CASE in the Godot parse/load batch, and the `for_zero_iterations_typed_multiline_header` playtest case in `tests/integration/test_coverage_playtest.py` (0 loop-body hits on an empty typed iterable; Godot compiles/loads cleanly). | verified |
| MED-2 / R1.T2 | `_detect_body_indent(source_lines, pattern_index)` ported from `coverage.gd` into `gd_tools_native_coverage.gd` (pattern = `header_end`, or `target_index` when `-1`) and mirrored in the Python port; blank line after `:` no longer breaks compilation | Native collector now computes body-tracker indent via `_detect_body_indent` (scans past blank lines to the first non-empty line; fallback = pattern indent + one tab), matching `coverage.gd` line 599 semantics; the port mirrors it in `_inject`. Pinned by the `blank_line_after_colon` CASE (if/for/while each with a blank line after `:`; Godot loads cleanly — was `Expected indented block`), `test_blank_line_after_colon_tracker_takes_body_indent`, and `_detect_body_indent` parity asserts added to `test_injection_port_tracks_the_collector`. | verified |
| MED-3 / R1.T3 | `build_line_views()` aggregates all plan points per line; line `hits` = max over every point on the line; dead `lp.id` assignment removed | `all_points_by_line` collected across every `lp` in `file_plan.lines`; `hits = max((file_data.hits.get(str(p.id), 0) for p in all_points_by_line[line]), default=0)`; dead assignment at former line 232 removed; docstring updated to state the max rule. Pinned by `test_line_hits_are_max_across_multiple_statement_points` (two `statement` points + one `site` point on line 5, hits 0/3/1 → `hits == 3`, `css_class == "covered"`). | verified |
| LOW-1 / R1.T4 | `generate_terminal_report()` docstring documents `color` and conditional ANSI output | `Args:` gains `color` (default `True`; `False` = plain text, no ANSI); `Returns:` now reads "containing ANSI color codes only when ``color`` is enabled" in `src/gd_tools/coverage/terminal_reporter.py`. | verified |
| LOW-2 / R1.T4 | `and_site` / `site` removed from USER_GUIDE branch-arm lists | `--min-branch` row (line 397): `` `and_site`/`and_right`/`and_short` `` → `` `and_right`/`and_short` ``. HTML branch-arm detail (line 1206): `site/right-operand/short-circuit arm` → `right-operand/short-circuit arm`. No other `site` arm listings remain (only the unrelated "Prerequisites" heading matches a `site` grep). | verified |
| LOW-3 / R1.T4 | `test_coverage_run_measures_expression_arms` docstring says "with v10 plans" | Docstring at `tests/integration/test_coverage_playtest_cli.py:273` updated from `"with v7 plans"` to `"with v10 plans"`, matching the plan version the test asserts. | verified |

## Evidence paths

- `src/gd_tools/addons/gd-tools-test/gd_tools_native_coverage.gd` — MED-1 trailing-colon guard in `_find_header_end`; MED-2 `_detect_body_indent` port + `pattern_index` use in `_inject_trackers`.
- `src/gd_tools/addons/gd-tools-coverage/coverage.gd` — MED-1 trailing-colon guard in `_find_header_end` (its `_detect_body_indent` already existed and is the MED-2 source).
- `tests/integration/test_coverage_instrumentation_parses.py` — Python ports of both fixes; `for_stmt_typed_ml` and `blank_line_after_colon` CASES; direct `_find_header_end` units; tracker placement/indent units; parity asserts.
- `tests/integration/test_coverage_playtest.py` — `empty_for_typed_multiline` subject method + `for_zero_iterations_typed_multiline_header` case (appended at the end of `SUBJECT_SOURCE`; existing line numbers unchanged).
- `src/gd_tools/coverage/html_reporter.py` — MED-3 `all_points_by_line` aggregation in `build_line_views()`.
- `tests/unit/test_html_reporter.py` — MED-3 multi-point line test.
- `src/gd_tools/coverage/terminal_reporter.py` — LOW-1 docstring.
- `docs/USER_GUIDE.md` — LOW-2 arm lists.
- `tests/integration/test_coverage_playtest_cli.py` — LOW-3 docstring.

## Deviations

- One formatting-only commit (`5f12921e`) beyond the four task commits: Black reformatted two spots in `tests/integration/test_coverage_instrumentation_parses.py` (within `Touches`) so the brief's `black --check src/ tests/` gate passes. No behavior change.
- The `_find_header_end` docstrings in both `.gd` collectors were reworded from "first `:`" to "trailing `:`" to stay accurate after MED-1 (same files, same functions). No other files outside `Touches` were changed.

## Notes

- Pre-fix reproductions were captured for MED-1/MED-2/MED-3 (see Commands, diagnostic rows) before each fix; all targeted tests pass post-fix and the full brief suites are green.
- `htmlcov/` from the unit run is gitignored; working tree clean apart from touched files and this evidence.

## Primary verification

- **Verified by:** Primary agent (Conductor Orchestrator)
- **Deviations:** None outside `Touches`.
- **Commands run:**
  - `ruff check src/ tests/` — exit 0 (`All checks passed!`)
  - `black --check src/ tests/` — exit 0 (`201 files would be left unchanged`)
  - `$env:CI='true'; $env:TERM=''; pytest tests/unit -q` — exit 0 (`1867 passed, 3 skipped`, 94.98% total coverage)
  - `$env:CI='true'; $env:TERM=''; pytest tests/integration -q --no-cov` — exit 0 (`117 passed in 40.71s`)
  - `$env:CI='true'; $env:TERM=''; pytest -m e2e_smoke -q --no-cov` — exit 0 (`5 passed, 2144 deselected in 88.00s`)
- **Result:** Accepted (`verified`)
