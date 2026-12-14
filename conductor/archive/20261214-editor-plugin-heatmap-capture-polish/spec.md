# Fix editor plugin coverage heatmap, output capture, and dock polish — Specification

> Requirements are stable. Once an `FR`, `NFR`, or `AC` ID is approved, do not
> renumber it. If a requirement is removed, mark it `Withdrawn` instead of
> deleting it.

## Overview

Fix correctness bugs and UX gaps in the bundled `gd-tools-editor` Godot editor plugin (`src/gd_tools/addons/gd-tools-editor/`). This track aligns the script editor coverage heatmap and dock coverage summary with `gd-tools`'s coverage schema v10 reporting semantics, adds pipe-based stdout/stderr capture and process cancellation, improves CLI discovery outside activated virtual environments, prevents stale artifact display on early failures, polishes the dock layout/BBCode safety/stale feedback, and adds automated tests.

## Problem / Motivation

The initial `gd-tools-editor` plugin ships with several silent correctness and usability bugs:
- The script editor overlay paints every hit branch line yellow (`partial`) even when all branch arms are covered, overwrites multi-point lines with whichever `LinePlan` comes last, ignores `excluded_lines`, crashes at runtime on `%` operator precedence when skipping oversized files, clears its signature cache on every redraw, lacks `clear()` bounds checks, and ignores script saves until tab switching.
- The dock's coverage summary checks `str(line_plan.get("branch_type", "")) != ""` (which converts JSON `null` to `"<null>"`, counting every statement as a branch) and counts points rather than deduplicated lines.
- Process execution uses `OS.create_process()` without capturing stdout/stderr, loses CLI/config/preflight errors, reads stale `artifacts.json` / `coverage.json` files from earlier runs on failure, hardcodes `gd-tools` on `PATH` and `res://.gd-tools/coverage`, fails to escape BBCode in test names/messages, lacks a Stop button and clean unload teardown, and displays `version="0.5.0"` in `plugin.cfg`.

## Goals & Success Metrics

- **Goal:** Make the editor plugin's coverage heatmap, summary numbers, process output capture, and failure reporting accurate and reliable on Godot 4.5+.
- **Metric:** Automated GDScript/E2E tests verify heatmap per-line aggregation (`covered`/`partial`/`uncovered`/`excluded`), summary math parity, BBCode escaping, stale-artifact gating, and pipe process output capture with zero GDScript errors.

## Scope

### In Scope

- Per-line status aggregation, `%` precedence fix, bounds-safe `clear()`, non-dead signature caching, save-event staleness refresh (`resource_saved`), and visible stale-data indicator in `coverage_overlay.gd` and `plugin.gd`.
- Dock coverage summary parity (`type == "branch"`, deduplicated line numbers, `excluded_lines`), `coverage.output_dir` lookup from `gd-tools.toml`, live stdout/stderr capture via `OS.execute_with_pipe()` with Stop/Cancel support, stale-artifact guard, `exit_code` / `status == "error"` / preflight / omitted / skipped surfacing, `EditorSettings` + `.venv`/`PATH` CLI resolution, BBCode escaping, selectable `RichTextLabel`, `MarginContainer`/`PRESET_FULL_RECT` layout, and `plugin.cfg` version sync (`0.10.0`).
- Automated headless Godot GDScript/E2E tests and Python unit tests covering plugin logic and packaging.

### Out of Scope

- Suite/test tree browser, click-to-jump from failures, Run Current File/Test, and Lint/Format dock buttons (reserved for `RM-14`).
- Configurable heatmap colors or a new `[editor]` section in `gd-tools.toml`.

## Bug Details

- **Reproduction steps:**
  1. Run `gd-tools test --coverage` on a script with fully-covered `if/else` or `and/or` expressions and `# gd-tools: no cover` exclusions, then open it with `gd-tools-editor` enabled.
  2. Trigger a CLI failure (missing config, preflight error, or parse error) or run tests whose output contains `[...]` (e.g. `Array[int]`).
- **Expected behavior:** Fully-covered branches paint green, partial branches paint yellow, excluded lines stay excluded, dock coverage matches CLI percentages, failures show captured stdout/stderr without reusing old run artifacts, and `[...]` renders literally.
- **Actual behavior:** Hit branches paint yellow (`partial`), multi-point lines overwrite one another, `dock.gd` counts `"<null>"` branch types, `dock.gd` drops stdout/stderr and shows stale previous results on failure, `%` precedence throws on large files, and raw BBCode corrupts output.
- **Root-cause hypothesis:** `coverage_overlay.gd` and `dock.gd` were written against early coverage plan assumptions and used detached `OS.create_process()` without output pipes or run-freshness tracking.
- **Regression test:** Headless GDScript/E2E test suite driving `coverage_overlay.gd` and `dock.gd` pure/headless helpers across multi-point v10 plans (`line`, `branch`, `site`, `excluded_lines`), stale artifact rejection, BBCode escaping, and pipe output rendering.

## Functional Requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-1 | Fix `coverage_overlay.gd` to aggregate per line across all plan points (`max` hits; skip `excluded_lines`; `uncovered` at 0 hits; `partial` iff `max > 0` and any `branch` point on the line has 0 hits; else `covered`), fix the `%` precedence bug, guard `clear()` line bounds, preserve `_painted_signature`, and add visible stale-data indication. | must |
| FR-2 | Fix `dock.gd:_read_coverage_summary` to match `reporter.py` (deduplicate lines by line number, ignore `excluded_lines`, compute branches strictly from `type == "branch"`) and resolve `coverage.output_dir` from `gd-tools.toml` (falling back to `res://.gd-tools/coverage`). | must |
| FR-3 | Capture live CLI stdout and stderr in `dock.gd` via `OS.execute_with_pipe()`, drain pipes non-blockingly in `_process()`, add a Stop/Cancel control, and terminate any running child process cleanly on `plugin.gd:_exit_tree()`. | must |
| FR-4 | Guard against reading stale artifacts/coverage from earlier runs when a run fails early; surface non-zero `exit_code`, `artifacts.json` `status == "error"`, `preflight` diagnostics, `omitted` partial-coverage notes, and skipped/fail-fast counts. | must |
| FR-5 | Resolve the `gd-tools` CLI across an optional `EditorSettings` path override, project `.venv` / venv candidates, and `PATH` before displaying `MISSING_CLI_MESSAGE`. | must |
| FR-6 | Polish dock UX & wiring: escape BBCode in dynamic text, enable text selection in `RichTextLabel`, add `PRESET_FULL_RECT` + `MarginContainer` layout + live output section, connect `EditorPlugin.resource_saved` to refresh/mark stale overlays, and update `plugin.cfg` version to `0.10.0`. | should |

## Non-Functional Requirements

| ID | Requirement |
| --- | --- |
| NFR-1 | Maintain full compatibility with Godot 4.5, 4.6, and 4.7 without introducing new Python runtime dependencies or `[editor]` config keys. |
| NFR-2 | Keep pipe reading and overlay painting non-blocking so the editor UI remains responsive and pipes never deadlock. |
| NFR-3 | Invoke processes strictly via argument arrays (no shell string interpolation). |
| NFR-4 | Preserve zero-config out-of-the-box behavior when no `EditorSettings` override or custom `output_dir` is set. |

## Acceptance Criteria

| ID | Criterion | Verifies |
| --- | --- | --- |
| AC-1 | Automated GDScript/E2E tests prove `_statuses_for_file` renders covered, partial, uncovered, and excluded lines matching `html_reporter.py`, and large-file skip formatting, `clear()` bounds, signature caching, and staleness detection succeed without error. | FR-1 |
| AC-2 | `_read_coverage_summary` matches `reporter.py` line/branch totals on multi-point v10 plans with exclusions, and respects `coverage.output_dir` in `gd-tools.toml`. | FR-2 |
| AC-3 | Running CLI commands via the dock helper captures stdout/stderr, supports Stop cancellation, and cleans up active processes on plugin teardown. | FR-3 |
| AC-4 | Early CLI failures do not display previous runs' `artifacts.json` or `coverage.json`; exit codes, preflight errors, and omitted/skipped diagnostics appear in rendered output. | FR-4 |
| AC-5 | CLI lookup checks `EditorSettings`, project venv candidates, and `PATH`, falling back cleanly to `MISSING_CLI_MESSAGE` when absent. | FR-5 |
| AC-6 | Dock layout fills panel cleanly, BBCode brackets render literally, `resource_saved` triggers stale overlay refresh, `plugin.cfg` declares `0.10.0`, and `gd-tools init` / `doctor` tests pass. | FR-6 |

## Edge Cases

- `coverage.json` or `plan.json` missing, corrupt, empty, or lacking branch entries (`branch_rate` renders `"n/a"` instead of dividing by zero).
- Multi-branch lines where 1 arm is covered and 1 is missed (`partial`), vs all arms covered (`covered`), vs mixed `"site"` + `"branch"` + `"statement"` points on one line.
- Scripts edited shorter before `clear()` runs, or deleted/unsaved buffers with empty `resource_path`.
- Process returning non-zero quickly before pipes close, producing large output bursts, or running on Windows vs POSIX venv paths (`.venv/Scripts/gd-tools.exe` vs `.venv/bin/gd-tools`).
- Missing `gd-tools.toml` or malformed `[coverage].output_dir` falls back safely to `res://.gd-tools/coverage`.

## Dependencies

- **Tracks:** `20261214-coverage-accuracy-report-fixes` (complete and merged into `main`).
- **External:** Godot 4.5+ binary for headless E2E validation (`tests/e2e/`).

## Open Questions & Assumptions

- **Assumption:** Using `OS.execute_with_pipe()` (available in Godot 4.5+) with periodic non-blocking reads in `_process()` is safe across Linux, macOS, and Windows; exact `EditorSettings` key uses a namespaced `gd_tools/cli_path` setting without requiring user setup.

## References

- [Product Definition](../../product.md)
- [Product Critique](C:/Users/Ansyar/.t3/userdata/providers/antigravity/ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32/antigravity-acp/brain/9a521cf8-b855-440e-b465-bea25a693309/product_critique.md)
- [Original Editor Plugin Track](../../archive/editor_plugin_20260930/spec.md)
