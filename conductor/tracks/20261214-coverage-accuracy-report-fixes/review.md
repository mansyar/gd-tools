# Review: Fix coverage line/branch accuracy, JSON clobbering, and LCOV/Cobertura compliance

- **Track:** `20261214-coverage-accuracy-report-fixes`
- **Type:** `bug`
- **Branch:** `fix/20261214-coverage-accuracy-report-fixes`
- **Range:** `4aba026b0d390c80fe5ad42031ea26cefaa452b4..325c6935` (code at `179ed153`)
- **Date:** `2026-12-14T10:55:00+11:00`
- **Verdict:** `PASS WITH FINDINGS`

## Summary

All functional and non-functional requirements (`FR-1`..`FR-7`, `NFR-1`..`NFR-2`, `AC-1`..`AC-7`) are implemented and verified across static checks, 1866 unit tests (94.99% coverage), 110 integration tests, 5 E2E smoke tests, 10 boolop E2E tests, and package build. Review used the Large volume strategy (each phase checkpoint plus cross-phase inspection; the read-only reviewer read all touched files directly from the workspace because `.git` worktree metadata sits outside the read-only sandbox). Zero Critical or High findings were found; three Medium edge-case findings (`MED-1` typed `for` multiline header colon, `MED-2` native collector body-indent detection across blank lines, `MED-3` HTML `build_line_views` multi-non-branch-point max hits) and three Low documentation/comment nits (`LOW-1`..`LOW-3`) are scheduled in `Phase R1: Review Fixes`.

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| test (unit) | `$env:CI='true'; $env:TERM=''; pytest tests/unit -q` | pass | `verification/integrated.md` (1866 passed, 3 skipped) |
| test (integration) | `$env:CI='true'; $env:TERM=''; pytest tests/integration -q --no-cov` | pass | `verification/integrated.md` (110 passed) |
| test (e2e_smoke) | `$env:CI='true'; $env:TERM=''; pytest -m e2e_smoke -q --no-cov` | pass | `verification/integrated.md` (5 passed) |
| test (e2e boolop) | `$env:CI='true'; $env:TERM=''; pytest tests/e2e/test_boolop_coverage_e2e.py -q --no-cov` | pass | `verification/integrated.md` (10 passed) |
| coverage | `CI=true pytest` (unit suite) | pass | 94.99% total line coverage (>= 80% gate) |
| lint | `ruff check src/ tests/` | pass | `All checks passed!` |
| format | `black --check src/ tests/` | pass | `201 files would be left unchanged` |
| typecheck | `echo 'no typecheck configured'` | N/A | Not configured in `conductor/workflow.md` |
| build | `python -m build` | pass | Built `gd_tools_cli-0.10.0` sdist + wheel |

## Requirements

| ID | Implemented by | Verified by | Status |
| --- | --- | --- | --- |
| FR-1 | P1.T1, P1.T2 | `tests/integration/test_coverage_playtest.py::test_playtest_unentered_branches_record_no_hits`, `tests/fixtures/gdscript/test_coverage_instrumentation.gd` | covered |
| FR-2 | P1.T3, P2.T1 | `tests/e2e/test_boolop_coverage_e2e.py::test_chained_and_short_arms_derive_from_preceding_link`, `tests/unit/test_plan_generator_boolops.py` | covered |
| FR-3 | P3.T1 | `tests/unit/test_reporter.py::test_shared_line_dedup_max_hit_and_cross_format_parity` | covered |
| FR-4 | P3.T2 | `tests/unit/test_reporter.py::test_generate_report_json_format`, sentinel check in parity test | covered |
| FR-5 | P3.T3 | `tests/unit/test_terminal_reporter.py`, `tests/unit/test_html_reporter.py`, `tests/unit/test_patch_coverage.py` | covered |
| FR-6 | P3.T4 | `tests/unit/test_reporter.py`, `tests/unit/test_expression_branch_reporting.py` | covered |
| FR-7 | P3.T5 | `tests/unit/test_cobertura_reporter.py`, `tests/unit/test_reporter.py`, `tests/unit/test_expression_branch_reporting.py` | covered |
| NFR-1 | P3.T1, P3.T4, P3.T5 | `tests/unit/test_reporter.py::test_shared_line_dedup_max_hit_and_cross_format_parity` | covered |
| NFR-2 | P2.T2, P2.T3 | `tests/unit/test_plan_generator.py::test_cache_v9_plan_is_regenerated_with_outdated_reason`, `tests/unit/test_plan_generator_boolops.py` | covered |
| AC-1 | P1.T1, P1.T2, P1.T4 | `tests/integration/test_coverage_playtest.py`, `tests/fixtures/gdscript/test_coverage_instrumentation.gd` | covered |
| AC-2 | P1.T3, P1.T4, P2.T1–P2.T3 | `tests/e2e/test_boolop_coverage_e2e.py`, `tests/unit/test_plan_generator_boolops.py` | covered |
| AC-3 | P3.T1, P3.T6 | `tests/unit/test_reporter.py`, `tests/unit/test_html_reporter.py` | covered |
| AC-4 | P3.T2, P3.T6 | `tests/unit/test_reporter.py` | covered |
| AC-5 | P3.T3, P3.T6 | `tests/unit/test_terminal_reporter.py`, `tests/unit/test_html_reporter.py`, `tests/unit/test_patch_coverage.py` | covered |
| AC-6 | P3.T4, P3.T6 | `tests/unit/test_reporter.py`, `tests/unit/test_expression_branch_reporting.py` | covered |
| AC-7 | P3.T5, P3.T6 | `tests/unit/test_cobertura_reporter.py`, `tests/unit/test_reporter.py` | covered |

## Findings

### Critical

- none

### High

- none

### Medium

- **MED-1 — `_find_header_end` stops on `for x: Type in ...:` type-annotation colon**
  - **File:** `src/gd_tools/addons/gd-tools-test/gd_tools_native_coverage.gd:608-613`, `src/gd_tools/addons/gd-tools-coverage/coverage.gd:518-523`, `tests/integration/test_coverage_instrumentation_parses.py:463-468`
  - **What:** `_find_header_end()` returns immediately on the first `:` at bracket `depth == 0` outside strings and comments, even when non-comment code follows that `:` on the same line.
  - **Why:** With `loop_body` using `_find_header_end()` (FR-1), a multiline typed `for` loop (`for x: int in [\n\t1,\n]:`) has a type-annotation `:` at `depth == 0` on line 0; stopping there injects `hit(...)` inside the iterable expression and breaks GDScript compilation.
  - **Fix:** Accept a `:` at `depth == 0` only when the remainder of the line contains nothing but whitespace and an optional `# ...` comment before EOL (failing open to `target_index + 1` on inline single-line blocks). Add a multiline `for_stmt_typed` test case.
  - **Requirement:** `FR-1`, `AC-1`
  - **Test gap:** No multiline `for_stmt_typed` header test in `tests/integration/test_coverage_playtest.py` or `tests/integration/test_coverage_instrumentation_parses.py`.

- **MED-2 — `gd_tools_native_coverage.gd` lacks `_detect_body_indent` across blank lines after `:`**
  - **File:** `src/gd_tools/addons/gd-tools-test/gd_tools_native_coverage.gd:376-380`
  - **What:** After-header injection falls back to `_extract_indent(source_lines[target_index])` (the header's indent) when `source_lines[insert_index]` is empty, instead of scanning forward past blank lines to the body's indent (as `coverage.gd:429-440` does).
  - **Why:** An `if`/`for`/`while` block with a blank line immediately after `:` gets a `hit(...)` call at header indent before the indented body, causing a GDScript `Expected an indented block` syntax error.
  - **Fix:** Port `_detect_body_indent` into `gd_tools_native_coverage.gd` (and mirror in `tests/integration/test_coverage_instrumentation_parses.py`) and add a regression test with a blank line after `:`.
  - **Requirement:** `FR-1`
  - **Test gap:** No test exercises an `if`/`for`/`while` block with a blank line immediately after `:`.

- **MED-3 — `build_line_views()` ignores additional non-branch points on a shared line**
  - **File:** `src/gd_tools/coverage/html_reporter.py:216-258`
  - **What:** `primary.setdefault(lp.line, lp)` keeps only the first non-branch point per line and computes `hits = max(...)` over `[lp] + branch_points.get(line, [])` instead of all plan points on that line (line 232 is also a dead assignment overwritten on line 255).
  - **Why:** If two non-branch points share a line (e.g. an uncalled inline lambda `return_stmt` + enclosing `func_var_assigned` statement), HTML renders `0x`/`uncovered` while `compute_file_summary()`, LCOV, and Cobertura report the line as covered via `max`.
  - **Fix:** Collect `all_points_by_line: dict[int, list[LinePlan]]`, compute `hits` as `max` across all points on `line`, remove dead assignment at line 232, and add a unit test in `tests/unit/test_html_reporter.py`.
  - **Requirement:** `FR-3`, `FR-5`, `NFR-1`
  - **Test gap:** `tests/unit/test_html_reporter.py` does not test multiple non-branch points sharing one line.

### Low

- **LOW-1 — `generate_terminal_report()` docstring omits `color` parameter**
  - **File:** `src/gd_tools/coverage/terminal_reporter.py:50-56`
  - **What:** Docstring `Args:` omits `color: bool = True` and `Returns:` still claims ANSI codes are always included.
  - **Why:** Inaccurate public API docstring.
  - **Fix:** Document `color` in `Args:` and note conditional ANSI output in `Returns:`.
  - **Requirement:** `FR-5`
  - **Test gap:** none

- **LOW-2 — `docs/USER_GUIDE.md` still lists `and_site`/`site` as branch arms**
  - **File:** `docs/USER_GUIDE.md:397`, `docs/USER_GUIDE.md:1205-1206`
  - **What:** `--min-branch` description and HTML branch-arm list still include `and_site` / `site` alongside conditional branch arms.
  - **Why:** Under `PLAN_VERSION = 10` (`type="site"`), `<op>_site` points are excluded from branch counts and uncovered-branch panels.
  - **Fix:** Remove `and_site` / `site` from the branch-arm lists at lines 397 and 1206.
  - **Requirement:** `FR-2`, `FR-3`
  - **Test gap:** none

- **LOW-3 — Stale `"with v7 plans"` docstring in `test_coverage_playtest_cli.py`**
  - **File:** `tests/integration/test_coverage_playtest_cli.py:273`
  - **What:** Docstring says `"with v7 plans"` while line 289 asserts `plan["version"] == 10`.
  - **Why:** Minor stale comment after Phase 2 bump.
  - **Fix:** Update docstring to `"with v10 plans"`.
  - **Requirement:** `NFR-2`
  - **Test gap:** none

## Overrides

- none

## Plan compliance

Phases 1–3 and all 13 planned tasks (`P1.T1`–`P3.T6`) are verified with checkpoints (`deeda850`, `46bc3d54`, `179ed153`) and evidence (`phase-1.md`, `phase-2.md`, `phase-3.md`, `integrated.md`). Two minimal deviations (`tests/integration/test_coverage_instrumentation_parses.py` drift guard in Phase 1; `tests/integration/test_coverage_playtest_cli.py` `PLAN_VERSION == 10` assertion in Phase 2) were reviewed and accepted.

## Out of scope

- `src/gd_tools/coverage/patch.py:110-136` (`compute_patch_coverage`) counts raw `LinePlan` points per changed line (pinned by `test_patch_coverage.py::test_statement_and_branch_point_on_same_line_both_counted`) rather than deduplicating by distinct source line or excluding `type == "site"`. Left untouched outside `FR-3` scope; candidate for roadmap follow-up capture after review.

## Debt

- none (all 6 Round 1 findings scheduled in `Phase R1: Review Fixes`; out-of-scope `patch.py` observation to be evaluated at §8 if still relevant after Round 2).

## Doc sync

`pending` — `tech-stack.md` synced before review (`325c6935`); post-review sync will run after `Phase R1` and Round 2 delta re-review.

## History

| Round | Verdict | Critical | High | Medium | Low | Fixed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | PASS WITH FINDINGS | 0 | 0 | 3 | 3 | 0 |
