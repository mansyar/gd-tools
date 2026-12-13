# Phase 3 Verification — Reporters: Line Dedup, JSON Filename, Per-Arm LCOV/Cobertura

- Track: 20261214-coverage-accuracy-report-fixes — Fix coverage line/branch accuracy, JSON clobbering, and LCOV/Cobertura compliance
- Phase: 3 — Reporters & Formats
- Date: 2026-12-14
- Branch: `fix/20261214-coverage-accuracy-report-fixes`
- Base: `9847db1e9aa28b26415e33dfe20433cc063f5d44`
- Head (code): `8fa2ba7e` (evidence commits on top)
- Result: **verified**

## Commits

| Commit | Message | Tasks |
|---|---|---|
| `8fa2ba7e` | feat(coverage): dedup shared lines and emit per-arm LCOV/Cobertura records | P3.T1–P3.T6 (code, tests, docs) |
| `9e50c7e0` | docs(coverage): add phase 3 verification evidence | this file |

## Commands

| Layer | Command | Exit | Summary |
|---|---|---|---|
| Lint / format / unit (brief) | `$env:CI='true'; $env:TERM=''; ruff check src/ tests/ && black --check src/ tests/ && pytest tests/unit -q` | 0 | ruff: all checks passed. black: 201 files unchanged. pytest: **1866 passed, 3 skipped** (94.99% total coverage, 80% gate reached). |
| Integration (brief) | `pytest tests/integration -q --no-cov` | 0 | **110 passed** in 50.97s. |
| E2E smoke (brief) | `pytest -m e2e_smoke -q --no-cov` | 0 | **5 passed, 2136 deselected** in 74.85s. |
| Targeted reporter files (diagnostic, pre-fix) | `pytest <7 reporter test files> -q --no-cov` | 1 | 8 failed, 153 passed — exactly the stale old-behavior expectations (json filename, patch message, Cobertura `res://` filenames, expression-arm aggregation); all fixed in P3.T6. Re-run after fixes: **166 passed**. |

## Acceptance criteria

| ID | Criterion | Evidence | Status |
|---|---|---|---|
| AC-3 / FR-3, NFR-1 | Shared source line counts once in `total_lines` (max hits wins) across Summary/JSON/Terminal/HTML/LCOV/Cobertura; branches counted per `type="branch"` point | `compute_file_summary()` groups by `line` (`line_to_max_hit`), `total_lines`=distinct, `uncovered_lines` deduped/sorted. Pinned by `test_shared_line_dedup_max_hit_and_cross_format_parity` (4 distinct lines, 3 covered, `[11]` uncovered, 4 branches/1 covered) across lcov/cobertura/json in `tests/unit/test_reporter.py`; HTML max-hit pinned by `test_branch_line_site_hit_counts_toward_line_max`. | verified |
| AC-4 / FR-4 | `--report-format json` writes `coverage_report.json`, raw `coverage.json` unmodified | `generate_report(format="json")` → `coverage_report.json`. Pinned by `test_generate_report_json_format` (name) and the sentinel assertion in `test_shared_line_dedup_max_hit_and_cross_format_parity` (pre-existing `coverage.json` byte-identical after generation). | verified |
| AC-5 / FR-5 | `coverage_report.txt` has zero `\x1b[`; `generate_terminal_report()` keeps color by default; HTML `covered` when all arms hit; patch annotations carry `::<message>` | `generate_terminal_report(..., color=True)` default unchanged; `color=False` uses `no_color` Console (`width=120, height=25`); text format passes `color=False`. Pinned by `test_terminal_report_no_color_has_no_ansi_escapes`, `test_text_format_file_has_no_ansi_escapes` (existing color-coding tests still assert ANSI by default). HTML: `build_line_views()` now `covered` iff hits>0 and all arms covered, else `partial`/`uncovered` — `test_branch_line_all_arms_covered_is_covered_not_partial`. Patch: `::Lines {start}-{end} not covered` appended — updated `test_build_patch_annotations_*` expectations. | verified |
| AC-6 / FR-6, NFR-1 | LCOV separate indexed `BRDA` per arm; `BRF`/`BRH` = branch totals | `_generate_file_records()` collects `line_branches` per-arm hits, emits `BRDA:{ln},0,{idx},{hit}` per point, one `DA` per distinct line (max). Pinned by parity test (`BRDA:10,0,0,2`, `BRDA:10,0,1,0`, `BRDA:12,...`, `BRF:4/BRH:1/LF:4/LH:3`) and updated `test_lcov_branch_counts_include_expression_arms` (`BRF:6/BRH:2`, sites excluded). | verified |
| AC-7 / FR-7, NFR-1 | Cobertura filename omits `res://`; per-arm `condition-coverage`; root/class rates match summaries | `filename=file_plan.path.removeprefix("res://")`; `condition-coverage="{round(covered/total*100)}% ({covered}/{total})"`; totals incremented per arm. Pinned by parity test (`50% (1/2)`, `0% (0/2)`, root 4/3 lines, 4/1 branches), updated `test_cobertura_*` filename lookups, and `test_cobertura_branch_rate_includes_expression_arms` (`branches-valid 6`, `branches-covered 2`). | verified |
| NFR-1 | Identical totals/rates across Summary, JSON, Terminal, HTML, LCOV, Cobertura | All formats derive from the deduped `compute_file_summary()` semantics (HTML uses max-across-points; LCOV/Cobertura collect `line_to_hit` max + per-arm lists). Full parity asserted in `test_shared_line_dedup_max_hit_and_cross_format_parity`; full unit (1866), integration (110), e2e_smoke (5) suites green. | verified |

## Evidence paths

- `src/gd_tools/coverage/reporter.py` — P3.T1 dedup in `compute_file_summary()`; P3.T2 `coverage_report.json`; P3.T3 text passes `color=False`.
- `src/gd_tools/coverage/terminal_reporter.py` — P3.T3 `color` kwarg (default `True`), `no_color` Console.
- `src/gd_tools/coverage/html_reporter.py` — P3.T3 max-hit line views, `covered`/`partial`/`uncovered` by arm state.
- `src/gd_tools/coverage/patch.py` — P3.T3 `::<message>` on `build_patch_annotations()`.
- `src/gd_tools/coverage/lcov_reporter.py` — P3.T4 per-arm `BRDA`, distinct-line `DA`.
- `src/gd_tools/coverage/cobertura_reporter.py` — P3.T5 `res://`-free filenames, per-arm `condition-coverage`.
- `tests/unit/test_reporter.py`, `test_terminal_reporter.py`, `test_html_reporter.py`, `test_patch_coverage.py`, `test_cobertura_reporter.py`, `test_expression_branch_reporting.py` — P3.T6 updated expectations + new AC-3–AC-7/NFR-1 parity tests. `_expression_plan()` now emits `and_site`/`or_site` as `type="site"` (6 branch arms).
- `docs/ARCHITECTURE.md`, `docs/USER_GUIDE.md` — P3.T6: `coverage_report.json` (raw preserved), ANSI-free text, LCOV multi-arm `BRDA`, Cobertura `res://`-free/per-arm, post-header `if_true`/`loop_body` placement (Phase 1), `PLAN_VERSION = 10` & `type="site"` (Phase 2).

## Deviations

- None outside `Touches`. `tests/unit/test_lcov_reporter.py` (in `Touches`) was left unchanged: LCOV per-arm behavior is pinned by the cross-format parity test in `test_reporter.py` and the updated expression-arm test, whose fixture plan already exercises multi-arm lines; no existing assertion in `test_lcov_reporter.py` codified the old single-BRDA aggregation (its fixture lines are distinct), so no edit was needed. `test_html_reporter.py::_view_model_plan()` keeps `and_site` as `type="branch"` intentionally — it is a view-model fixture for arm labels, not a generated plan; the brief's site-typing change targeted `_expression_plan()` only.

## Notes

- Terminal `color=False` Console uses `height=25` so `TERM=dumb`/env does not clamp width or paginate; the autouse env-clearing fixture in `test_terminal_reporter.py` remains for the default colored path.
- `htmlcov/` from the unit run is gitignored; working tree clean apart from touched files and this evidence.

## Primary verification

- **Verified by:** Primary agent (Conductor Orchestrator)
- **Deviations:** None outside `Touches`.
- **Commands run:**
  - `ruff check src/ tests/` — exit 0 (`All checks passed!`)
  - `black --check src/ tests/` — exit 0 (`201 files would be left unchanged`)
  - `$env:CI='true'; $env:TERM=''; pytest tests/unit -q` — exit 0 (`1866 passed, 3 skipped`, 94.99% total coverage)
  - `$env:CI='true'; $env:TERM=''; pytest tests/integration -q --no-cov` — exit 0 (`110 passed in 36.04s`)
  - `$env:CI='true'; $env:TERM=''; pytest -m e2e_smoke -q --no-cov` — exit 0 (`5 passed, 2136 deselected in 67.24s`)
- **Result:** Accepted (`verified`)
