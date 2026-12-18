# Upgrade HTML coverage report with full source context and multi-format output — Specification

> Requirements are stable. Once an `FR`, `NFR`, or `AC` ID is approved, do not
> renumber it. If a requirement is removed, mark it `Withdrawn` instead of
> deleting it.

## Overview

This track upgrades the HTML coverage report to render full source context (`1..N` lines instead of only plan/excluded lines) with self-contained view controls and per-line anchor links, and adds multi-format output support to `gd-tools coverage report` (repeatable and/or comma-separated `--report-format`) so CI and local workflows can emit HTML, LCOV, Cobertura, JSON, text, and GitHub Actions annotations in a single pass.

## Problem / Motivation

Currently `build_line_views()` in `src/gd_tools/coverage/html_reporter.py` omits non-executable lines (comments, declarations, blank lines, function headers), which breaks code reading context when inspecting uncovered or partial branches. Separately, `gd-tools coverage report` accepts only one format per invocation, forcing users and CI jobs to invoke the CLI repeatedly to generate both human-browsable HTML and machine-readable LCOV/Cobertura/JSON reports.

## Goals & Success Metrics

- **Goal:** Give developers full readable GDScript source context in HTML coverage reports with instant filtering between full source and tracked/uncovered lines.
- **Goal:** Enable emitting multiple coverage report formats in one `gd-tools coverage report` invocation while keeping single-format CLI and JSON output backward-compatible.
- **Metric:** All HTML view-model, template, and multi-format CLI tests pass with line coverage >= 80% and branch coverage >= 70%, zero external JS/CDN dependencies, and intact existing HTML coverage stats.

## Scope

### In Scope

- Upgrade `build_line_views()` and `src/gd_tools/coverage/templates/file.html` (and `index.html` if helpful for navigation/summary badges) to render all source lines (`1..len(source_lines)`) with neutral `context` styling for non-tracked lines, existing `covered`/`uncovered`/`partial`/`excluded` states, per-line `#L<n>` anchors, and jump links from the uncovered panel.
- Add lightweight self-contained client-side controls in `file.html` (no external CDN/JS deps) toggling **Full source** vs **Tracked only** vs **Uncovered / partial only**.
- Graceful fallback to plan/excluded lines when a source file is missing or unreadable on disk.
- Multi-format output on `gd-tools coverage report`: accept repeatable and/or comma-separated `--report-format` (e.g., `--report-format html,lcov` or `--report-format html --report-format cobertura`), deduplicate preserving order, validate every token against supported formats, write each report to `--output-dir`, and emit `output_paths` (plus `output_path` pointing to the first/primary report for backward compatibility) in root `--json` mode. Preserve `--format` hidden deprecated alias semantics.
- Documentation updates in `README.md` and `docs/USER_GUIDE.md`.

### Out of Scope

- Changing instrumentation plan generation or GDScript coverage collectors (`RM-16`).
- Working-tree patch coverage, shift-aware diffs, or playtest merging (`RM-18`).
- Editing `src/gd_tools/cli.py`, `src/gd_tools/init.py`, or `src/gd_tools/doctor.py` (keeping this track disjoint from `RM-9` and `RM-22`).

## Functional Requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-1 | `build_line_views()` renders all source lines `1..len(source_lines)` when `source_lines` is provided, assigning non-tracked, non-excluded lines `css_class="context"`, `hits=None`, `excluded=False`, `branches=[]`, while preserving exact existing hit aggregation, branch arm labels, and exclusion annotations on tracked/excluded lines. When `source_lines` is empty/absent, fall back to plan + excluded lines only. | must |
| FR-2 | `file.html` renders per-line `#L<n>` anchors, neutral styling for `context` lines, jump links from uncovered/branch panels, and lightweight self-contained inline JS controls toggling **Full source**, **Tracked only**, and **Uncovered / partial**. | must |
| FR-3 | `gd-tools coverage report` accepts repeatable and/or comma-separated `--report-format` values (case-insensitive, deduplicated in order, validated against supported formats; invalid token exits `2`), generates all requested formats into `--output-dir` in one pass, prints each written path, and populates `output_paths` (list) alongside backward-compatible `output_path` (first path) and `format` / `formats` in root `--json` data. `--format` remains a hidden deprecated single-format alias mutually exclusive with `--report-format`. | must |
| FR-4 | Document full-source HTML coverage view controls and multi-format `gd-tools coverage report` usage in `README.md` and `docs/USER_GUIDE.md`. | should |

## Non-Functional Requirements

| ID | Requirement |
| --- | --- |
| NFR-1 | HTML reports remain 100% self-contained (inline CSS and JS only, zero external CDN or network requests) and auto-escape all GDScript source lines via Jinja2 (`autoescape=True`). |
| NFR-2 | Single-format `gd-tools coverage report --report-format <fmt>` and `coverage.format` config default behavior remain fully backward-compatible, including `--html-open` (opens HTML report whenever `"html"` is among the generated formats in an interactive terminal). |

## Acceptance Criteria

| ID | Criterion | Verifies |
| --- | --- | --- |
| AC-1 | Unit tests prove `build_line_views()` includes all source lines `1..N` with `css_class="context"` for non-tracked lines, preserves covered/uncovered/partial/excluded classifications and hit counts, and falls back to plan-only lines when `source_lines` is empty. | FR-1 |
| AC-2 | Unit tests prove generated `file_<id>.html` contains full source lines, `#L<n>` anchors, view-toggle controls, properly HTML-escaped source code, and zero external `http://`/`https://` asset links. | FR-2, NFR-1 |
| AC-3 | Unit and integration tests prove `gd-tools coverage report` supports `--report-format html,lcov`, repeatable `--report-format html --report-format cobertura`, deduplication, invalid-format exit `2`, `--format` conflict exit `2`, and `--html-open` when `html` is included. | FR-3, NFR-2 |
| AC-4 | Unit tests verify root `--json` envelope on `coverage report` exposes `format`, `formats`, `output_path`, and `output_paths` cleanly for both single- and multi-format runs. | FR-3, NFR-2 |
| AC-5 | `README.md` and `docs/USER_GUIDE.md` document full-source HTML view and multi-format `coverage report`. | FR-4 |

## Edge Cases

- Empty source file (`source_lines == []`) or unreadable/deleted file on disk: gracefully fall back to plan + excluded lines without failing report generation.
- Trailing newline vs no trailing newline in source file: `splitlines()` keeps exact 1-indexed line numbers matching `LinePlan.line`.
- Source line contains `<`, `>`, `&`, or quotes (e.g., typed arrays `Array[String]` or comparisons): Jinja2 auto-escaping prevents broken HTML/XSS.
- Duplicate formats (`--report-format html,HTML,lcov`): deduplicate case-insensitively preserving first-seen order (`["html", "lcov"]`) and generate each once.
- Empty token (`--report-format html,,lcov` or `--report-format ""`): reject cleanly with exit `2` usage error.
- `github-actions` included in a multi-format invocation: emit the annotation file and print annotations without breaking `--json` stdout hygiene (group wrapper already routes human output to stderr in JSON mode).

## Dependencies

- **Tracks:** `20261214-coverage-accuracy-report-fixes` (merged, PR #60)
- **External:** none (no new Python runtime dependencies)

## Open Questions & Assumptions

- **Assumption:** Coverage percentage denominators and totals are unchanged — `context` lines are purely visual and never enter `compute_file_summary()` or `compute_summary()`.
- **Assumption:** Existing callers of `build_line_views(file_plan, file_data, source_lines=None)` with `source_lines=None` keep returning plan/excluded lines unchanged, ensuring zero surprise breakage for tests that omit `source_lines`.
- **Assumption:** For multi-format runs, `coverage report` computes the coverage summary once (or delegates per format cleanly through `generate_report()`), keeping performance linear in the number of requested formats.

## References

- `conductor/roadmap.md` (`RM-13`)
- `src/gd_tools/coverage/html_reporter.py`
- `src/gd_tools/coverage/templates/file.html`
- `src/gd_tools/coverage/templates/index.html`
- `src/gd_tools/coverage/reporter.py`
- `src/gd_tools/commands/coverage.py`
