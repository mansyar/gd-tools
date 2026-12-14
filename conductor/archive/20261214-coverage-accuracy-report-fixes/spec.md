# Fix coverage line/branch accuracy, JSON clobbering, and LCOV/Cobertura compliance — Specification

> Requirements are stable. Once an `FR`, `NFR`, or `AC` ID is approved, do not
> renumber it. If a requirement is removed, mark it `Withdrawn` instead of
> deleting it.

## Overview

Fix critical coverage instrumentation, metric aggregation, output-file collision, and format-compliance bugs across the GDScript coverage collectors, plan generator, and coverage reporters so line and branch metrics accurately reflect runtime execution and downstream CI/analysis tools receive valid, non-destructive outputs.

## Problem / Motivation

Code coverage is `gd-tools`'s flagship differentiator, yet several silent correctness defects undermine developer trust: unentered `if` and loop bodies report covered because trackers inject before headers; boolean-operator entry sites inflate branch counts and chained short-circuit arms misattribute counts; branch points on a shared line inflate `total_lines` and cause terminal/JSON/HTML rates to diverge from LCOV/Cobertura; `--report-format json` overwrites raw runtime `coverage.json`; LCOV and Cobertura collapse multi-arm branch lines into single `0/1` / `1/1` records while Cobertura keeps `res://` paths; HTML marks fully covered branch lines yellow; `coverage_report.txt` embeds ANSI escape codes; and `build_patch_annotations()` omits the required `::<message>` suffix.

## Goals & Success Metrics

- **Goal:** Guarantee accurate branch/line accounting across collectors, plan schema, and all report formats while preserving raw runtime coverage artifacts.
- **Metric:** All new/updated collector, plan-generator, and reporter unit/E2E regression tests pass with identical line and branch counts/rates across Summary, JSON, Terminal, HTML, LCOV, and Cobertura.

## Scope

### In Scope

- Post-header tracker placement for `if_true` and `loop_body` in both `gd_tools_native_coverage.gd` and `coverage.gd` (adding `_find_header_end` to `coverage.gd`).
- Emitting `<op>_site` points with `type="site"` and bumping `PLAN_VERSION` to `10` (updating plan fixtures and unit tests).
- Fixing chained boolop `<op>_short` derivation (`site - right_0`, then `right_{k-1} - right_k`) in both GDScript collectors.
- Deduplicating source lines by line number in `compute_file_summary()` (preserving `max` hit per line) while counting every `type == "branch"` point individually.
- Changing `--report-format json` output path to `coverage_report.json` so raw `coverage.json` is never overwritten.
- Stripping ANSI escape sequences when writing `coverage_report.txt` while keeping default colored terminal output in `generate_terminal_report()`.
- Classifying HTML branch lines as `partial` only when at least one arm is uncovered (`covered` otherwise) and using `max` hit per line in `build_line_views()`.
- Appending `::<message>` to GitHub Actions workflow warning lines in `build_patch_annotations()`.
- Emitting per-arm `BRDA:{line},0,{idx},{hits}` records in `lcov_reporter.py` aligned with `compute_file_summary()`.
- Stripping `res://` from Cobertura `<class filename>` and reporting true per-line ratios in `condition-coverage="{pct}% ({covered}/{total})"`.
- Updating `docs/ARCHITECTURE.md` and `docs/USER_GUIDE.md` where affected (`coverage_report.json`, header placement rules, LCOV/Cobertura behavior, `PLAN_VERSION = 10`).

### Out of Scope

- Unifying `coverage.gd` and `gd_tools_native_coverage.gd` or fixing playtest `coverage run` gating parity (tracked in `RM-4`).
- Editor plugin heatmap/dock fixes (`RM-5`).
- Rewriting single-line inline blocks (`if x: return 1`, `set(v):`) or lambda AST coverage.
- Rendering full non-tracked source file context in HTML reports (`RM-13`).

## Bug Details

- **Reproduction steps:**
  1. Run native or playtest coverage on a function containing an unentered `if false:` block or 0-iteration `for x in []:` / `while false:` loop.
  2. Plan and run coverage on `a and b` (one path executed) or `a and b and c` (first operand false) with boolop branch tracking enabled.
  3. Generate `--report-format json` into `.gd-tools/coverage/` and then run `gd-tools coverage show` or `save-baseline`.
  4. Render LCOV (`coverage.info`), Cobertura (`cobertura.xml`), HTML (`file_*.html`), text file (`coverage_report.txt`), or `coverage diff --patch --emit-annotations` on a file with multi-arm branch lines.
- **Expected behavior:**
  1. Unentered `if_true` and `loop_body` blocks record `0` hits; multiline headers inject after `:` inside the body.
  2. `<op>_site` does not inflate branch denominators or covered counts (`1/2` = `50%` for one arm); chained `and`/`or` short-circuit arms compute `short_k = prev_hits - right_k` so skipped downstream operators record `0`.
  3. `compute_file_summary()` counts each unique source line once (using `max` hit on that line), matching LCOV (`LF`/`LH`) and Cobertura.
  4. `--report-format json` writes `coverage_report.json`, leaving raw `coverage.json` intact.
  5. `coverage_report.txt` contains plain text without ANSI escapes; fully covered HTML branch lines use `css_class == "covered"`; `build_patch_annotations()` emits `::warning file=...,line=...,end_line=...,title=...::<message>`.
  6. LCOV emits one `BRDA` per branch arm on a line and Cobertura strips `res://` with `condition-coverage="50% (1/2)"` when 1 of 2 arms on a line is covered.
- **Actual behavior:**
  1. `gd_tools_native_coverage.gd:360` and `coverage.gd:460` only inject after headers for `["match_case", "if_false", "elif_true"]`, placing `if_true`/`loop_body` trackers before the statement header and marking untaken branches hit.
  2. `<op>_site` uses `type="branch"` (`66.7%` for 1/2 path) and `_derive_short_arms` subtracts from `site` for every chained operator.
  3. `compute_file_summary()` counts every `LinePlan` entry as a line (`total_lines` inflated by branch arms).
  4. `generate_report(..., format="json")` overwrites `<output_dir>/coverage.json`.
  5. `coverage_report.txt` embeds ANSI codes; HTML marks all hit branch lines `partial`; `patch.py` omits `::<message>`; LCOV/Cobertura collapse shared-line arms to 1 record / `100% (1/1)` and Cobertura leaves `res://` in filenames.
- **Root-cause hypothesis:** Collector placement allowlist omitted `if_true`/`loop_body`; boolop site helper shared `type="branch"` and flattened chain derivation onto `site`; `compute_file_summary` iterated raw points instead of grouping by line; LCOV/Cobertura grouped to boolean per-line flags instead of keeping per-arm records; `reporter.py` reused `coverage.json` and `force_terminal=True` output.
- **Regression test:** GDScript injection tests verifying `if_true`/`loop_body` placement after headers + unentered `0` hits; chained `a=false` boolop test verifying `short[1] == 0`; plan tests verifying `and_site`/`or_site` have `type == "site"` and `PLAN_VERSION == 10`; reporter unit tests verifying distinct-line counts, `coverage_report.json`, plain-text `coverage_report.txt`, HTML `covered` class, `::warning ...::<message>`, LCOV multi-arm `BRDA`, and Cobertura `res://`-free filenames + `condition-coverage`.

## Functional Requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-1 | Inject `if_true` and `loop_body` trackers after the statement header (`_find_header_end`) inside the block body in both `gd_tools_native_coverage.gd` and `coverage.gd`. | must |
| FR-2 | Emit `<op>_site` (`and_site`, `or_site`) with `type="site"` and `PLAN_VERSION = 10` in `plan_generator.py`, and derive chained `<op>_short` hits in both GDScript collectors as `site - right_0` for the first chain operator and `right_{k-1} - right_k` for subsequent operators. | must |
| FR-3 | Group `file_plan.lines` by unique source line number in `compute_file_summary()` (`total_lines` = distinct lines, `covered_lines` = distinct lines with `max(hits) > 0`, `uncovered_lines` = deduplicated sorted lines) while counting every `type == "branch"` arm individually. | must |
| FR-4 | Write JSON coverage reports (`format="json"`) to `<output_dir>/coverage_report.json` so raw `<output_dir>/coverage.json` is preserved intact. | must |
| FR-5 | Write `coverage_report.txt` without ANSI escape codes (via an opt-out parameter on `generate_terminal_report()`), classify HTML branch lines in `build_line_views()` as `partial` only when at least one arm is uncovered (`covered` when all arms are covered, with line hits using `max` across points on that line), and append `::<message>` to `build_patch_annotations()` output. | must |
| FR-6 | Emit one `BRDA:{line},0,{idx},{hits}` record per `type == "branch"` point on each line in `lcov_reporter.py`, ensuring `BRF`, `BRH`, `LF`, and `LH` match `compute_file_summary()`. | must |
| FR-7 | Strip any `res://` prefix from `<class filename>` and emit per-line `condition-coverage="{pct}% ({covered}/{total})"` across all `type == "branch"` points on each line in `cobertura_reporter.py`, matching `compute_file_summary()` line and branch totals/rates. | must |

## Non-Functional Requirements

| ID | Requirement |
| --- | --- |
| NFR-1 | Cross-format metric consistency: Summary, JSON, Terminal, HTML, LCOV, and Cobertura produce identical `total_lines`, `covered_lines`, `total_branches`, `covered_branches`, and corresponding rates for any valid plan and coverage dataset. |
| NFR-2 | Cache safety: Bumping `PLAN_VERSION` to `10` causes `generate_plan_cached()` to automatically invalidate stale v9 plans on next run. |

## Acceptance Criteria

| ID | Criterion | Verifies |
| --- | --- | --- |
| AC-1 | Unentered `if false:` and 0-iteration `for`/`while` loops place their trackers inside the body after single- or multi-line headers and record `0` hits when not entered. | FR-1 |
| AC-2 | Executing one branch of `a and b` yields `1/2` (50%) branch coverage; executing `a and b and c` with `a=false` yields `and_short == [1, 0]`; `<op>_site` points have `type == "site"` under `PLAN_VERSION == 10`. | FR-2, NFR-2 |
| AC-3 | A source line containing multiple statement/branch points counts as `1` line in `total_lines` across Summary, JSON, Terminal, HTML, LCOV, and Cobertura. | FR-3, NFR-1 |
| AC-4 | Generating `--report-format json` writes `coverage_report.json` and leaves an existing raw `coverage.json` in `output_dir` unmodified. | FR-4 |
| AC-5 | `coverage_report.txt` contains zero `\x1b[` escapes while `generate_terminal_report()` retains color by default; HTML sets `css_class == "covered"` when all arms on a branch line are hit; `build_patch_annotations()` lines include `::<message>`. | FR-5 |
| AC-6 | LCOV emits separate indexed `BRDA` records for every branch arm sharing a line, with `BRF`/`BRH` equal to `total_branches`/`covered_branches`. | FR-6, NFR-1 |
| AC-7 | Cobertura `<class filename>` omits `res://`, `<line condition-coverage>` reflects true covered/total branch arms per line, and root/class rates match `compute_summary()` / `compute_file_summary()`. | FR-7, NFR-1 |

## Edge Cases

- Nested and mixed boolean operators (e.g. `(a and b) and (c and d)` or `a or b and c`) reset per-operator tracking whenever `<op>_site` starts a new AST operator node, while flat chains step `site -> right_0 -> right_1 -> ...` cleanly.
- Lines holding only expression arms (no explicit `statement` point, or only `type == "site"` + `type == "branch"`) report `covered_lines` consistently using `max` hits across all points on that line (`site` hits or covered arm hits).
- Branch-free lines and zero-branch files continue to report `branch="false"` in Cobertura, zero `BRDA` records in LCOV, and zero division-by-zero errors.
- Header scanning in `coverage.gd` fails open (`target_index + 1` or `_find_header_end` fallback) when colons appear inside strings, comments, or open brackets on multi-line conditions.

## Dependencies

- **Tracks:** none
- **External:** Godot 4.5+ binary for runtime GDScript instrumentation / E2E tests (runs in CI Stage 2/3 when present locally or in GitHub Actions).

## Open Questions & Assumptions

- **Decision (confirmed):** `--report-format json` writes `coverage_report.json` (parallel to `coverage_report.txt`).
- **Assumption:** Preserving raw `<output_dir>/coverage.json` as the sole runtime hit artifact keeps `coverage show`, `coverage diff`, `coverage merge`, and `coverage save-baseline` 100% compatible without extra flags.
- **Assumption:** Updating existing unit/fixture assertions that codified the old buggy behavior (such as `test_expression_branch_reporting.py`, `test_cobertura_reporter.py` `res://` expectations, `test_reporter.py` `coverage.json` report name, `test_patch_coverage.py` annotation string, and `test_coverage_instrumentation.gd` `if_true` placement) is part of the fix.

## References

- Roadmap item `RM-3` in `conductor/roadmap.md`
- `src/gd_tools/addons/gd-tools-test/gd_tools_native_coverage.gd`
- `src/gd_tools/addons/gd-tools-coverage/coverage.gd`
- `src/gd_tools/coverage/plan_generator.py`
- `src/gd_tools/coverage/reporter.py`
- `src/gd_tools/coverage/terminal_reporter.py`
- `src/gd_tools/coverage/html_reporter.py`
- `src/gd_tools/coverage/patch.py`
- `src/gd_tools/coverage/lcov_reporter.py`
- `src/gd_tools/coverage/cobertura_reporter.py`
