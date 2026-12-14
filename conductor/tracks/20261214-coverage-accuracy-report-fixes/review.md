# Review: Fix coverage line/branch accuracy, JSON clobbering, and LCOV/Cobertura compliance

- **Track:** `20261214-coverage-accuracy-report-fixes`
- **Type:** `bug`
- **Branch:** `fix/20261214-coverage-accuracy-report-fixes`
- **Range:** `4aba026b0d390c80fe5ad42031ea26cefaa452b4..e520c368` (code at `708d48e8`)
- **Date:** `2026-12-14T11:10:00+11:00`
- **Verdict:** `PASS`

## Summary

All functional and non-functional requirements (`FR-1`..`FR-7`, `NFR-1`..`NFR-2`, `AC-1`..`AC-7`) are implemented and verified across static checks, 1867 unit tests (94.98% coverage), 117 integration tests, 5 E2E smoke tests, 10 boolop E2E tests, and package build. Round 1 returned `PASS WITH FINDINGS` with three Medium edge-case findings (`MED-1` typed `for` multiline header colon, `MED-2` native collector body-indent detection across blank lines, `MED-3` HTML `build_line_views` multi-non-branch-point max hits) and three Low documentation/comment nits (`LOW-1`..`LOW-3`). All six findings were resolved in `Phase R1: Review Fixes` (`708d48e8`), and Round 2 delta re-review returned `PASS` with zero new findings.

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| test (unit) | `$env:CI='true'; $env:TERM=''; pytest tests/unit -q` | pass | `verification/phase-R1.md` / `verification/integrated.md` (1867 passed, 3 skipped) |
| test (integration) | `$env:CI='true'; $env:TERM=''; pytest tests/integration -q --no-cov` | pass | `verification/phase-R1.md` / `verification/integrated.md` (117 passed) |
| test (e2e_smoke) | `$env:CI='true'; $env:TERM=''; pytest -m e2e_smoke -q --no-cov` | pass | `verification/phase-R1.md` / `verification/integrated.md` (5 passed) |
| test (e2e boolop) | `$env:CI='true'; $env:TERM=''; pytest tests/e2e/test_boolop_coverage_e2e.py -q --no-cov` | pass | `verification/integrated.md` (10 passed on `708d48e8`) |
| coverage | `CI=true pytest` (unit suite) | pass | 94.98% total line coverage (>= 80% gate) |
| lint | `ruff check src/ tests/` | pass | `All checks passed!` |
| format | `black --check src/ tests/` | pass | `201 files would be left unchanged` |
| typecheck | `echo 'no typecheck configured'` | N/A | Not configured in `conductor/workflow.md` |
| build | `python -m build` | pass | Built `gd_tools_cli-0.10.0` sdist + wheel (`verification/integrated.md`) |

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

- **MED-1 — `_find_header_end` stops on `for x: Type in ...:` type-annotation colon** — **RESOLVED in Phase R1 (`708d48e8`)**
  - **File:** `src/gd_tools/addons/gd-tools-test/gd_tools_native_coverage.gd:630-642`, `src/gd_tools/addons/gd-tools-coverage/coverage.gd:519-531`, `tests/integration/test_coverage_instrumentation_parses.py:510-522`
  - **What:** `_find_header_end()` returned on the first `:` at bracket `depth == 0` outside strings and comments, even when non-comment code followed that `:` on the same line.
  - **Resolution:** Added trailing-colon check (`rest.is_empty() or rest.begins_with("#")`) in both collectors and the Python port; verified with `for_stmt_typed_ml` Godot load test and `for_zero_iterations_typed_multiline_header` playtest test.
  - **Requirement:** `FR-1`, `AC-1`

- **MED-2 — `gd_tools_native_coverage.gd` lacks `_detect_body_indent` across blank lines after `:`** — **RESOLVED in Phase R1 (`708d48e8`)**
  - **File:** `src/gd_tools/addons/gd-tools-test/gd_tools_native_coverage.gd:370-385,538-551`
  - **What:** After-header injection fell back to header indent when `source_lines[insert_index]` was empty.
  - **Resolution:** Ported `_detect_body_indent` into `gd_tools_native_coverage.gd` and mirrored in `tests/integration/test_coverage_instrumentation_parses.py`; verified with `blank_line_after_colon` Godot load test and `test_blank_line_after_colon_tracker_takes_body_indent`.
  - **Requirement:** `FR-1`

- **MED-3 — `build_line_views()` ignores additional non-branch points on a shared line** — **RESOLVED in Phase R1 (`708d48e8`)**
  - **File:** `src/gd_tools/coverage/html_reporter.py:217-220,251-257`
  - **What:** `primary.setdefault(lp.line, lp)` kept only the first non-branch point per line and left a dead assignment.
  - **Resolution:** Aggregated `all_points_by_line` across all `LinePlan` entries per line, computed `hits` via `max`, removed dead assignment, and verified with `test_line_hits_are_max_across_multiple_statement_points`.
  - **Requirement:** `FR-3`, `FR-5`, `NFR-1`

### Low

- **LOW-1 — `generate_terminal_report()` docstring omits `color` parameter** — **RESOLVED in Phase R1 (`708d48e8`)**
  - **File:** `src/gd_tools/coverage/terminal_reporter.py:50-59`
  - **Resolution:** Documented `color: bool = True` in `Args:` and conditional ANSI output in `Returns:`.
  - **Requirement:** `FR-5`

- **LOW-2 — `docs/USER_GUIDE.md` still lists `and_site`/`site` as branch arms** — **RESOLVED in Phase R1 (`708d48e8`)**
  - **File:** `docs/USER_GUIDE.md:397`, `docs/USER_GUIDE.md:1206`
  - **Resolution:** Removed `and_site` and `site/` from the branch-arm lists.
  - **Requirement:** `FR-2`, `FR-3`

- **LOW-3 — Stale `"with v7 plans"` docstring in `test_coverage_playtest_cli.py`** — **RESOLVED in Phase R1 (`708d48e8`)**
  - **File:** `tests/integration/test_coverage_playtest_cli.py:273`
  - **Resolution:** Updated docstring to `"with v10 plans"`.
  - **Requirement:** `NFR-2`

## Overrides

- none

## Plan compliance

Phases 1–3 (`deeda850`, `46bc3d54`, `179ed153`) and `Phase R1: Review Fixes` (`708d48e8`) are all `verified` with checkpoints and evidence (`phase-1.md`, `phase-2.md`, `phase-3.md`, `phase-R1.md`, `integrated.md`). Two minimal deviations (`tests/integration/test_coverage_instrumentation_parses.py` drift guard in Phase 1; `tests/integration/test_coverage_playtest_cli.py` `PLAN_VERSION == 10` assertion in Phase 2) were reviewed and accepted.

## Out of scope

- `src/gd_tools/coverage/patch.py:110-136` (`compute_patch_coverage`) counts raw `LinePlan` points per changed line (pinned by `test_patch_coverage.py::test_statement_and_branch_point_on_same_line_both_counted`) rather than deduplicating by distinct source line or excluding `type == "site"`. Left untouched outside `FR-3` scope (future patch coverage evolution is tracked in `RM-18`).

## Debt

- none (all 6 Round 1 findings fixed and verified in `Phase R1`; `review.issues.auto_create` is `false` — out-of-scope `patch.py` observation documented above).

## Doc sync

`updated` — `conductor/tech-stack.md` synced for `PLAN_VERSION = 10` (`325c6935`); `docs/ARCHITECTURE.md` and `docs/USER_GUIDE.md` updated in Phase 3 (`179ed153`) and Phase R1 (`708d48e8`).

## History

| Round | Verdict | Critical | High | Medium | Low | Fixed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | PASS WITH FINDINGS | 0 | 0 | 3 | 3 | 0 |
| 2 | PASS | 0 | 0 | 0 | 0 | 6 |
