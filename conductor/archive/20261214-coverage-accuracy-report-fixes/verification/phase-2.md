# Phase 2 Verification — Plan Generator: Boolop Sites as Site Points & Plan v10

- Track: 20261214-coverage-accuracy-report-fixes — Fix coverage line/branch accuracy, JSON clobbering, and LCOV/Cobertura compliance
- Phase: 2 — Plan Generator: Boolop Sites as Site Points & Plan v10
- Date: 2026-12-14
- Branch: `fix/20261214-coverage-accuracy-report-fixes`
- Base: `c2c2fb0be494a94db9a6dde697e892a7fa64b784`
- Head (code): `5d00d26482077956e5c47c9399eb9f1eb0c88e0f` (this evidence file is committed on top)
- Result: **verified**

## Commits

| Commit | Message | Tasks |
|---|---|---|
| `0e5bf5c6` | feat(coverage): emit boolop sites as site points and bump plan version to 10 | P2.T1, P2.T2 |
| `5d00d264` | test(coverage): pin site typing, plan v10, and stale-v9 cache regeneration | P2.T3 |

## Commands

| Layer | Command | Exit | Summary |
|---|---|---|---|
| Lint / format / unit (brief verification) | `$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest tests/unit -q` | 0 | ruff: all checks passed. black: 201 files would be left unchanged. pytest: **1861 passed, 3 skipped** (94.98% total coverage, 80% gate reached). |
| Targeted plan-generator tests (diagnostic, pre-commit) | `$env:CI='true'; pytest tests/unit/test_plan_generator.py tests/unit/test_plan_generator_boolops.py -q` | 1 (coverage gate only) | **97 passed**; exit 1 solely from the repo-global `--cov-fail-under=80` gate on a subset run (27.78%). Not a test failure. Replaced by the clean full-suite run above. |

## Acceptance criteria

| ID | Criterion | Evidence | Status |
|---|---|---|---|
| FR-2 / AC-2 (generator half) | `<op>_site` points emitted with `type="site"`; `<op>_right`/`<op>_short` remain `"branch"` so branch metrics measure conditional outcomes only | `CoverageVisitor._add_boolop_points()` in `src/gd_tools/coverage/plan_generator.py` now passes `point_type="site"` for the `<op>_site` call only. Pinned by `test_site_points_are_site_type_and_outcomes_are_branch` and `test_chained_site_is_site_type_and_outcomes_are_branch` in `tests/unit/test_plan_generator_boolops.py` (`and_site`/`or_site` == `["site"]`, right/short == `["branch"]`). | verified |
| FR-2 / AC-2 (version half) | `PLAN_VERSION` bumped to `10` with a v9->v10 history note; stale v9 cached plans regenerate via `generate_plan_cached()` | `PLAN_VERSION = 10` plus history paragraph (sites changed `"branch"` -> `"site"`; stale v9 plans regenerate and do not inflate branch denominators). Pinned by `test_plan_version_is_10`, `test_generate_plan_cached_regenerates_stale_v9_plan` (literal v9 cache misses, regenerated plan carries `and_site` as `"site"`), `test_cache_v9_plan_is_regenerated_with_outdated_reason` in `tests/unit/test_plan_generator.py`, and `PLAN_VERSION == 10` assertions in `test_generate_plan_emits_current_version`. | verified |
| NFR-2 | Fixtures encoding plan version match v10 so generator/reporter fixture tests pass unchanged in shape | `tests/fixtures/coverage_plans/test_plan.json` and all 8 `tests/fixtures/plans/*.expected.json` bumped `"version": 9` -> `10` (no `<op>_site` entries exist in those fixtures; grep-verified). Full unit suite (1861 passed) covers `test_plan_generation_matches_expected`, `test_generate_expected_plans`, and the reporter tests loading `test_plan.json`. | verified |

## Evidence paths

- `src/gd_tools/coverage/plan_generator.py` — `PLAN_VERSION` 9 -> 10 with v9->v10 history paragraph; `LinePlan`/`_add_point` docstrings now document `"site"`; `_add_boolop_points()` emits `<op>_site` with `type="site"` (docstring updated; right/short unchanged).
- `tests/fixtures/coverage_plans/test_plan.json` — version 9 -> 10.
- `tests/fixtures/plans/{simple,branches,loops,match_stmt,nested,edge_cases,edge_cases_advanced,ternary_anchors}.expected.json` — version 9 -> 10.
- `tests/unit/test_plan_generator_boolops.py` — `_types_by_branch_type` helper; site-typing tests for `and`/`or` and chained ops; `test_plan_version_is_10`; explicit stale-v9 `generate_plan_cached()` regeneration test.
- `tests/unit/test_plan_generator.py` — `test_line_plan_type_field_values` includes `"site"`; `PLAN_VERSION == 10` assertions; `test_cache_v9_plan_is_regenerated_with_outdated_reason`.

## Deviations

- None. `tests/unit/test_expression_branch_reporting.py` was left unchanged: it hand-builds its plan with `type="branch"` for `and_site`/`or_site` (Phase 3 owns updating it to the site model, P3.T6), and the full unit suite passes without touching it, so the brief's smallest-change condition for editing it was not met.
- `tests/e2e/test_boolop_coverage_e2e.py` checked only: its `<op>_site` assertions key on `branch_type` names (collector hits), not on `type`, so the generator change needs no e2e edit. E2E suite not re-run; brief verification is unit-scoped and Phase 1 already verified the collector half of AC-2.

## Notes

- Python reporters counting `type == "branch"` (`reporter.py`, `cobertura_reporter.py`, `lcov_reporter.py`, `html_reporter.py`) automatically drop `<op>_site` from branch denominators; reporter-side fixes remain Phase 3 scope.
- GDScript collectors key boolop handling on `branch_type` suffixes and `operand_span` presence, not on `type == "branch"`, so `type="site"` does not affect instrumentation or the Phase 1 chained-short derivation.
- `htmlcov/` output from the verification runs is gitignored; working tree clean apart from this evidence file.

## Primary verification

- **Verified by:** Primary agent (Conductor Orchestrator)
- **Deviation accepted:** `tests/integration/test_coverage_playtest_cli.py` (`test_coverage_run_measures_expression_arms`) updated from `assert plan["version"] == 9` to `assert plan["version"] == 10` (`61df8d3f`, folded into Phase 2 squash) so the integration suite passes under `PLAN_VERSION == 10`.
- **Commands run:**
  - `ruff check src/ tests/` — exit 0 (`All checks passed!`)
  - `black --check src/ tests/` — exit 0 (`201 files would be left unchanged`)
  - `$env:CI='true'; pytest tests/unit -q` — exit 0 (`1861 passed, 3 skipped`, 94.98% total coverage)
  - `$env:CI='true'; $env:TERM=''; pytest tests/integration -q --no-cov` — exit 0 (`110 passed in 52.63s`; `TERM` cleared in the T3 Code shell so Rich honors `width=120` in `test_coverage_run_reports_after_clean_exit`)
- **Result:** Accepted (`verified`)
