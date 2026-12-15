# Upgrade Godot Editor Plugin with test tree, click-to-jump, and lint/format actions — Specification

> Requirements are stable. Once an `FR`, `NFR`, or `AC` ID is approved, do not
> renumber it. If a requirement is removed, mark it `Withdrawn` instead of
> deleting it.

## Overview

Upgrade the bundled `gd-tools-editor` Godot editor plugin (`src/gd_tools/addons/gd-tools-editor/`) from a minimal Run Tests / Run Coverage dock into an interactive test explorer and code-quality dock featuring a live Suite → Test tree, click-to-jump navigation to failing tests/lines, targeted Run Current File / Run Selected execution, and integrated Lint / Format dock actions.

## Problem / Motivation

Following `20261214-editor-plugin-heatmap-capture-polish` (`RM-5`), `gd-tools-editor` accurately captures pipe output, enforces stale-artifact checks, and aligns heatmap/summary semantics with schema v10. However, developers working inside the Godot editor still lack workflow ergonomy compared to CLI usage:
- Test results are shown only as flat text in `ResultsLabel` rather than an interactive Suite → Test tree showing pass/fail/skip status and duration per item.
- Failing tests cannot be clicked to jump directly to the failing line in Godot's Script Editor.
- There is no one-click way to run only the currently open test script, re-run a selected suite/test from the tree, or run `gd-tools lint` / `gd-tools format` inside the editor without opening an external terminal.

## Goals & Success Metrics

- **Goal:** Give Godot editor users fast, self-contained test navigation, targeted re-runs, and lint/format execution directly inside the `gd-tools` dock.
- **Metric:** Headless Godot E2E tests (`tests/e2e/test_editor_plugin.py`) and Python unit tests verify tree model building, jump-target path/line extraction, targeted run command argument generation, lint/format completion rendering, and preservation of all existing heatmap/pipe/staleness guarantees with zero GDScript errors.

## Scope

### In Scope

- Interactive Godot `Tree` control inside `dock.gd` showing hierarchical `Suite -> Test` nodes populated from `artifacts.json` and per-suite result JSONs, with per-status colors/labels, durations, and failure message preview.
- Click-to-jump (`item_activated` / double-click or jump selection) resolving failure `res://...gd:<line>` locations from test failure diagnostics (with fallback to suite script path / method declaration line) and opening the target script/line via `EditorInterface.edit_script(...)`.
- Targeted test actions in `dock.gd`: **Run File** (runs the currently open test script in `EditorInterface.get_script_editor().get_current_script()`) and **Run Selected** (re-runs the selected suite or test from the `Tree` via `--suite` / `--test`).
- **Lint** and **Format** (format check + optional apply/fix or clear check output) dock buttons executing `gd-tools lint` / `gd-tools format` through the existing non-blocking pipe runner without triggering false "No test artifacts found" warnings or clearing test trees unnecessarily.
- Pure, headless-testable GDScript helpers for tree data construction, failure location parsing, CLI argument building, and non-test command output rendering, exercised in `tests/e2e/test_editor_plugin.py` and Python unit tests.

### Out of Scope

- Replacing the CLI or implementing a persistent Godot editor daemon/server (`gd-tools mcp` / `RM-23`).
- Changing the coverage schema v10 format or introducing new `[editor]` config sections in `gd-tools.toml`.

## Functional Requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-1 | Populate an interactive Suite → Test `Tree` in `dock.gd` from fresh `artifacts.json` + suite result JSONs, displaying per-suite aggregate status/counts and per-test status (`passed`, `failed`, `error`, `timeout`, `crashed`, `skipped`) and duration while preserving summary & stale-artifact safety. | must |
| FR-2 | Support click-to-jump on test/failure items: extract script path (`res://...gd` or project-relative path) and 1-based line number from failure diagnostics/stack frames (falling back to suite script path and matching `func <method_name>` line if needed) and open it in Godot's Script Editor via `EditorInterface.edit_script()`. | must |
| FR-3 | Support targeted test execution: **Run File** runs tests for the currently open script in the Script Editor (reporting clear guidance if no test script is open), and **Run Selected** executes the suite/test selected in the `Tree` via `--suite` / `--test` CLI arguments. | must |
| FR-4 | Add **Lint** and **Format** dock actions executing `gd-tools lint` and `gd-tools format --check` (or `format`) via the non-blocking pipe runner, distinguishing non-test quality commands from test/coverage runs so exit `0`/nonzero displays clean pass/findings output instead of looking for `artifacts.json`. | must |
| FR-5 | Preserve all `RM-5` guarantees: bounded pipe draining, `[lb]` BBCode escaping, stale-artifact guard on test/coverage failures, `Stop` cancellation, `_exit_tree()` child termination, and `coverage_overlay.gd` heatmap updates. | must |

## Non-Functional Requirements

| ID | Requirement |
| --- | --- |
| NFR-1 | Pure logic helpers (`_build_test_tree_model`, `_parse_jump_target`, command argument builders, completion handlers) must work both inside `EditorPlugin` and in headless `SceneTree` E2E probes without requiring live `EditorInterface` when invoked as pure helpers. |
| NFR-2 | Compatible with Godot 4.5, 4.6, and 4.7 with zero warnings/errors and full responsiveness (toolbar disables active run buttons cleanly while `Stop` stays enabled). |
| NFR-3 | Existing unit and E2E tests (`test_editor_plugin.py`, `test_editor_plugin_capture_polish.py`, `test_editor_plugin_coverage_parity.py`) continue passing alongside new coverage. |

## Acceptance Criteria

| ID | Criterion | Verifies |
| --- | --- | --- |
| AC-1 | Headless E2E tests verify the Suite → Test `Tree` populates accurate suite rollups, test statuses, durations, and failure messages from `artifacts.json` and suite JSONs. | FR-1, NFR-1 |
| AC-2 | Headless E2E tests verify jump-target extraction resolves `res://...gd:42` and structured diagnostic line numbers as well as suite/method fallback targets accurately. | FR-2, NFR-1 |
| AC-3 | Headless E2E and unit tests verify **Run File** / **Run Selected** CLI argument construction (`--suite`, `--test`, path scoping) and graceful handling when no open test script or selection exists. | FR-3, NFR-1 |
| AC-4 | Headless E2E tests verify **Lint** and **Format** command completions render pass/diagnostic summaries cleanly from captured pipe output without reporting "No test artifacts found" or triggering stale coverage errors. | FR-4, FR-5 |
| AC-5 | `ruff check src/ tests/`, `black --check src/ tests/`, and full `CI=true pytest` (including `tests/e2e/test_editor_plugin.py`) pass across Godot 4.5+ with zero failures. | NFR-2, NFR-3 |

## Edge Cases & Failure Modes

- Empty test run or preflight/CLI configuration error: clear existing stale `Tree` items cleanly rather than keeping an old run's passing/failing tree visible after a failed launch.
- Parameterized test names (`test_item[beta]`): strip `[...]` case suffix when falling back to `func <method_name>` line search in the suite script, and quote/pass `--test` accurately when running selected parameterized tests.
- Running `Lint` / `Format` when `gd-tools lint` exits non-zero due to lint violations vs missing `gdlint`/`gdformat` binary: show captured stderr/stdout directly in the dock results/log view with clear status label.
- Windows vs POSIX path normalization when failure diagnostics report absolute filesystem paths inside the project root vs `res://` paths.

## Dependencies

- `20261214-editor-plugin-heatmap-capture-polish` (`RM-5`, complete and merged on `main`).

## Open Questions & Assumptions

- Assumption: **Format** button defaults to non-destructive `--check` (or provides clear check/apply behavior consistent with CI-safe editor defaults — e.g. `format --check`, or paired check/fix if UX warrants, documented clearly in button tooltip/text and verified in tests). Keep existing `plugin.gd` / `dock.gd` signal and method signatures backward-compatible.

## References

- [src/gd_tools/addons/gd-tools-editor/dock.gd](../../../src/gd_tools/addons/gd-tools-editor/dock.gd)
- [src/gd_tools/addons/gd-tools-editor/plugin.gd](../../../src/gd_tools/addons/gd-tools-editor/plugin.gd)
- [src/gd_tools/addons/gd-tools-editor/coverage_overlay.gd](../../../src/gd_tools/addons/gd-tools-editor/coverage_overlay.gd)
- [tests/e2e/test_editor_plugin.py](../../../tests/e2e/test_editor_plugin.py)
- [tests/unit/test_editor_plugin_capture_polish.py](../../../tests/unit/test_editor_plugin_capture_polish.py)
