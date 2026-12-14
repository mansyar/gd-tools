## Summary

Fix critical coverage instrumentation, metric aggregation, output-file collision, and format-compliance bugs across the GDScript collectors, plan generator (`PLAN_VERSION = 10`), and coverage reporters so line and branch metrics accurately reflect runtime execution across Summary, JSON, Terminal, HTML, LCOV, Cobertura, and GitHub Actions patch annotations without overwriting raw `coverage.json`.

## Track

- **ID:** `20261214-coverage-accuracy-report-fixes`
- **Type:** `bug`
- **Spec:** [`conductor/archive/20261214-coverage-accuracy-report-fixes/spec.md`](conductor/archive/20261214-coverage-accuracy-report-fixes/spec.md)
- **Plan:** [`conductor/archive/20261214-coverage-accuracy-report-fixes/plan.md`](conductor/archive/20261214-coverage-accuracy-report-fixes/plan.md)
- **Review:** [`conductor/archive/20261214-coverage-accuracy-report-fixes/review.md`](conductor/archive/20261214-coverage-accuracy-report-fixes/review.md)

## What happened

| Phase | Goal | Result | Checkpoint | Notes |
| --- | --- | --- | --- | --- |
| 1: Collectors | Post-header `if_true`/`loop_body` injection + `_find_header_end` in `coverage.gd` + chained boolop `_short` derivation | verified | `deeda850` | Deviation: updated `_AFTER_LINE_BRANCH_TYPES` in `tests/integration/test_coverage_instrumentation_parses.py` for drift guard |
| 2: Plan Generator | Emit `<op>_site` with `type="site"` and bump `PLAN_VERSION` to `10` | verified | `46bc3d54` | Deviation: updated `plan["version"] == 10` in `tests/integration/test_coverage_playtest_cli.py` |
| 3: Reporters & Docs | Line deduplication with max hits, `coverage_report.json`, plain `coverage_report.txt`, HTML `covered` class, patch `::<message>`, per-arm LCOV/Cobertura, docs sync | verified | `179ed153` | Cross-format parity verified across Summary/JSON/Terminal/HTML/LCOV/Cobertura |
| R1: Review Fixes | Resolve Round 1 review findings (`MED-1`..`MED-3`, `LOW-1`..`LOW-3`) | verified | `708d48e8` | Trailing-colon header guard, native `_detect_body_indent`, HTML multi-point max aggregation, doc/docstring fixes |

## Requirements

- [x] `FR-1` — Post-header `if_true` and `loop_body` injection via `_find_header_end` + `_detect_body_indent` in both collectors (test: `tests/integration/test_coverage_playtest.py`, `tests/integration/test_coverage_instrumentation_parses.py`)
- [x] `FR-2` — `<op>_site` emitted as `type="site"`, `PLAN_VERSION = 10`, and chained `_short` derivation `prev_arm - right_k` (test: `tests/unit/test_plan_generator_boolops.py`, `tests/e2e/test_boolop_coverage_e2e.py`)
- [x] `FR-3` — Unique-line deduplication (`max` hits) in `compute_file_summary()` while counting each `type == "branch"` arm individually (test: `tests/unit/test_reporter.py`)
- [x] `FR-4` — `--report-format json` writes `coverage_report.json` without clobbering raw `coverage.json` (test: `tests/unit/test_reporter.py`)
- [x] `FR-5` — ANSI-free `coverage_report.txt` (`color=False`), HTML `covered` vs `partial` classification + all-point max hits, and `::<message>` in `build_patch_annotations()` (test: `tests/unit/test_terminal_reporter.py`, `tests/unit/test_html_reporter.py`, `tests/unit/test_patch_coverage.py`)
- [x] `FR-6` — Per-arm `BRDA:{line},0,{idx},{hits}` records in `lcov_reporter.py` aligned with `compute_file_summary()` (test: `tests/unit/test_reporter.py`, `tests/unit/test_expression_branch_reporting.py`)
- [x] `FR-7` — `res://`-free `<class filename>` and per-line arm `condition-coverage` in `cobertura_reporter.py` (test: `tests/unit/test_cobertura_reporter.py`, `tests/unit/test_reporter.py`)
- [x] `NFR-1` — Cross-format line/branch count and rate parity across Summary, JSON, Terminal, HTML, LCOV, and Cobertura
- [x] `NFR-2` — `PLAN_VERSION = 10` invalidates stale cached v9 plans automatically (`tests/unit/test_plan_generator.py`)
- [x] `AC-1`..`AC-7` — All seven acceptance criteria verified by automated tests

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| static (lint) | `ruff check src/ tests/` | pass | `conductor/archive/20261214-coverage-accuracy-report-fixes/verification/integrated.md` |
| static (format) | `black --check src/ tests/` | pass | `conductor/archive/20261214-coverage-accuracy-report-fixes/verification/integrated.md` |
| unit + coverage | `$env:CI='true'; $env:TERM=''; pytest tests/unit -q` | pass (1867 passed, 3 skipped; 94.98% coverage) | `conductor/archive/20261214-coverage-accuracy-report-fixes/verification/integrated.md` |
| integration | `$env:CI='true'; $env:TERM=''; pytest tests/integration -q --no-cov` | pass (117 passed) | `conductor/archive/20261214-coverage-accuracy-report-fixes/verification/integrated.md` |
| e2e_smoke | `$env:CI='true'; $env:TERM=''; pytest -m e2e_smoke -q --no-cov` | pass (5 passed) | `conductor/archive/20261214-coverage-accuracy-report-fixes/verification/integrated.md` |
| e2e boolop | `$env:CI='true'; $env:TERM=''; pytest tests/e2e/test_boolop_coverage_e2e.py -q --no-cov` | pass (10 passed) | `conductor/archive/20261214-coverage-accuracy-report-fixes/verification/integrated.md` |
| build | `python -m build` | pass | `conductor/archive/20261214-coverage-accuracy-report-fixes/verification/integrated.md` |

## Review

- **Verdict:** `PASS`
- **Rounds:** 2 (`PASS WITH FINDINGS` -> `PASS`)
- **Fixed:** 6 findings (`MED-1`, `MED-2`, `MED-3`, `LOW-1`, `LOW-2`, `LOW-3`)
- **Accepted/deferred:** 0 (out-of-scope `patch.py` raw-point counting noted in `review.md` `## Out of scope`; `RM-18` tracks future patch coverage enhancements)

## Deviations and risks

- `tests/integration/test_coverage_instrumentation_parses.py` (Phase 1): updated `_AFTER_LINE_BRANCH_TYPES` mirror set for the drift guard (`test_injection_port_tracks_the_collector`).
- `tests/integration/test_coverage_playtest_cli.py` (Phase 2): updated `plan["version"] == 10` assertion after the `PLAN_VERSION = 10` bump.
- Low risk: `PLAN_VERSION` bump automatically invalidates stale v9 cached plans cleanly on next run; `coverage_report.json` preserves raw `coverage.json` compatibility for `show`/`diff`/`merge`/`save-baseline`.

## Follow-ups

- none (future patch coverage work already tracked in `RM-18` in `conductor/roadmap.md`)

## Rollback

```bash
# Merge commit
git revert --no-edit -m 1 <merge-commit>

# Squash commit
git revert --no-edit <squash-commit>
```

Reverting restores `PLAN_VERSION = 9` (triggering automatic cache regeneration back to v9) and legacy reporter/collector behavior; no persistent data migration is involved.
