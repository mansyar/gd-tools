# Upgrade HTML coverage report with full source context and multi-format output — Implementation Plan

> **Branch:** `feat/20261219-html-coverage-full-source-multi-format`
> **Base:** `main` @ `d5dd0f3dfc35623f307c6b00f9e9a13dbf31b78f`
>
> Phase states are `pending`, `in_progress`, `verified`, `failed`, or `blocked`.
> Only the primary agent writes this file. Phase subagents report results and the
> primary records them.

## Phase 1: Full Source Context in HTML Coverage Report

- **Goal:** Upgrade `build_line_views()` and HTML templates to display full source context (`1..N`) with `#L<n>` anchors and self-contained view-toggle controls without altering coverage totals.
- **Depends on:** none
- **Covers:** FR-1, FR-2, NFR-1, AC-1, AC-2
- **Touches:** `src/gd_tools/coverage/html_reporter.py`, `src/gd_tools/coverage/templates/file.html`, `src/gd_tools/coverage/templates/index.html`, `tests/unit/test_html_reporter.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit -q`
- **Status:** verified

- [x] **P1.T1: Upgrade `build_line_views()` for full source lines** — covers: FR-1, AC-1
  - [x] **P1.T1.1: Write failing unit tests for full `1..N` context lines, neutral styling, preserved hit/branch/exclusion state, and empty-source fallback**
  - [x] **P1.T1.2: Update `build_line_views()` to fill non-tracked source lines with `css_class="context"` when `source_lines` is non-empty**
- [x] **P1.T2: Upgrade `file.html` anchors, context styles, and view toggles** — covers: FR-2, NFR-1, AC-2
  - [x] **P1.T2.1: Add neutral `context` line styles, `#L<n>` anchors, uncovered jump links, and inline Full / Tracked / Uncovered toggle controls**
  - [x] **P1.T2.2: Add template tests verifying full source rendering, escaping, anchor links, and zero external asset URLs**

## Phase 2: Multi-Format `coverage report` Output and Documentation

- **Goal:** Accept repeatable and/or comma-separated `--report-format` values in `gd-tools coverage report`, preserve full backward compatibility and `--json` parity, and update docs.
- **Depends on:** Phase 1
- **Covers:** FR-3, FR-4, NFR-2, AC-3, AC-4, AC-5
- **Touches:** `src/gd_tools/commands/coverage.py`, `src/gd_tools/coverage/reporter.py`, `tests/unit/test_coverage_cli*.py`, `tests/unit/test_cli_json_payloads.py`, `tests/integration/test_coverage*.py`, `README.md`, `docs/USER_GUIDE.md`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit tests/integration -q`
- **Status:** verified

- [x] **P2.T1: Add multi-format parsing and dispatch in `coverage report`** — covers: FR-3, NFR-2, AC-3, AC-4
  - [x] **P2.T1.1: Write failing unit/integration tests for comma-separated and repeatable `--report-format`, deduplication, invalid/empty tokens, `--format` conflict, `--html-open`, and `--json` `output_paths`**
  - [x] **P2.T1.2: Implement format-list parser and multi-format dispatch in `commands/coverage.py` (keeping `generate_report()` single-format API backward-compatible)**
- [x] **P2.T2: Update documentation** — covers: FR-4, AC-5
  - [x] **P2.T2.1: Document full-source HTML controls and multi-format `coverage report` in `README.md` and `docs/USER_GUIDE.md`**
