# Review: Upgrade Godot Editor Plugin with test tree, click-to-jump, and lint/format actions

- **Track:** `20261214-editor-plugin-test-tree-actions`
- **Type:** `feature`
- **Branch:** `t3/editor-plugin-test-tree-actions`
- **Range:** `b7f345ca0e566f8d522617165b77f5db73342776..54b65987ec443b97bdb034c90a6e577b0925b12c`
- **Date:** `2026-12-15T00:33:42Z`
- **Verdict:** `BLOCK`

## Summary

All static checks and 2388 pytest tests pass on Godot 4.7.2, and the headless
probe exercises the pure helpers cleanly. Two high-severity integration contract
mismatches block completion: Run File, single-file Lint/Format, and the Run
Selected path fallback pass `res://` virtual paths that the `gd-tools` CLI does
not resolve; and the tree model never reads real native suite script paths
because real `artifacts.json` entries carry `manifest` rather than `script`.
Three medium and five low findings cover tree clearing on lint/format, missing
suite rollup counts in item text, path-prefix normalization, and polish/docs.

## Verification

Checks were reused from `verification/integrated.md` (integrated commit
`f87d78cb`; `git diff --name-only f87d78cb..HEAD -- . ':!conductor'` was empty
at review time, and review added only `review.md`).

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| lint | `ruff check src/ tests/` | pass | `verification/integrated.md` and `verification/phase-3.md` (`cf051b50`) |
| format | `black --check src/ tests/` | pass (210 files unchanged) | `verification/phase-3.md` (`cf051b50`) |
| test | `CI=true pytest` | pass — 2388 passed, 10 skipped | `verification/phase-3.md` (`cf051b50`) |
| coverage | Project coverage gate inside `CI=true pytest` | pass — 95.53% (line gate 80%, branch gate 70%) | `verification/integrated.md` |
| e2e (plugin) | Targeted `pytest tests/e2e/test_editor_plugin.py ... --no-cov` | pass — 79 targeted plugin tests | `verification/phase-3.md` |

## Requirements

| ID | Implemented by | Verified by | Status |
| --- | --- | --- | --- |
| FR-1 | P1.T1/P1.T2: `dock.gd` (`_build_test_tree_model`, `_populate_tree`, `_clear_tree`, `_tree_display`) | `tests/e2e/test_editor_plugin.py`, `tests/unit/test_editor_plugin_capture_polish.py` | partial |
| FR-2 | P1.T1/P1.T2: `dock.gd` (`_parse_jump_target`, `_resolve_item_jump_target`, `_navigate_to_script`, `_on_tree_item_activated`) | `tests/e2e/test_editor_plugin.py`, `tests/unit/test_editor_plugin_capture_polish.py` (synthetic fixtures only) | partial |
| FR-3 | P2.T1: `dock.gd` (`_build_test_file_arguments`, `_build_selected_arguments`, `_on_run_file_pressed`, `_on_run_selected_pressed`) | `tests/e2e/test_editor_plugin.py`, `tests/unit/test_editor_plugin_capture_polish.py` (assert `res://` arguments) | partial |
| FR-4 | P2.T2: `dock.gd` (`RUN_MODE_*`, `_build_lint_arguments`, `_build_format_arguments`, `_render_non_test_finished`) | `tests/e2e/test_editor_plugin.py`, `tests/unit/test_editor_plugin_capture_polish.py` | partial |
| FR-5 | P2.T2/P3.T1: `dock.gd`, `plugin.gd` | `tests/e2e/test_editor_plugin.py` (21 E2E tests), plugin unit tests | covered |
| NFR-1 | P1.T1/P2.T1: headless-safe pure helpers and `_build_ui` | `tests/e2e/test_editor_plugin.py` SceneTree probe | covered |
| NFR-2 | P2.T2/P3.T1: `_set_buttons_disabled`, GridContainer, tooltips, `plugin.gd` `_exit_tree` | `tests/e2e/test_editor_plugin.py` on Godot 4.7.2 + stable-API review for 4.5–4.7 | covered |
| NFR-3 | P3.T2: tests | Full suite 2388 passed, 10 skipped; 79 targeted plugin tests | covered |
| AC-1 | P1.T2/P1.T3: tree model and Tree rendering | `tests/e2e/test_editor_plugin.py`, `tests/unit/test_editor_plugin_capture_polish.py` | covered |
| AC-2 | P1.T1/P1.T3: jump resolution, path normalization, method fallback | `tests/e2e/test_editor_plugin.py`, `tests/unit/test_editor_plugin_capture_polish.py` (synthetic fixtures only) | partial |
| AC-3 | P2.T1/P2.T3: targeted run builders and graceful empty actions | `tests/e2e/test_editor_plugin.py`, `tests/unit/test_editor_plugin_capture_polish.py` (expect `res://` arguments) | partial |
| AC-4 | P2.T2/P2.T3: non-test completion rendering | `tests/e2e/test_editor_plugin.py`, `tests/unit/test_editor_plugin_capture_polish.py` | covered |
| AC-5 | P3.T2: full static and pytest verification | `verification/phase-3.md`, `verification/integrated.md` | covered |

## Findings

### Critical

- <none>

### High

- **F1 — Run File, Lint, and Format pass `res://` virtual paths that the gd-tools CLI rejects or silently skips**
  - **File:** `src/gd_tools/addons/gd-tools-editor/dock.gd:1138-1189`
  - **What:** `_current_editor_script_path()` returns `script.resource_path` (e.g. `res://test/test_math.gd`), and `_build_test_file_arguments`, `_build_lint_arguments`, `_build_format_arguments`, and `_build_selected_arguments` (path fallback) pass that `res://` string directly to `gd-tools` via `OS.execute_with_pipe`.
  - **Why:** `gd-tools test` resolves positional paths with `project_root / Path("res://...")` in `src/gd_tools/native_test/command.py:559-564` and raises `ConfigError`; `discover_gd_files` in `src/gd_tools/file_discovery.py:54-65` treats `res://...` as a missing filesystem path, so `lint` checks 0 files (reporting clean on broken scripts) and `format --check` prints `No .gd files found.` and exits 0.
  - **Fix:** Convert `res://` paths to OS filesystem paths with `ProjectSettings.globalize_path(path)` inside `_build_test_file_arguments`, `_build_lint_arguments`, `_build_format_arguments`, and `_build_selected_arguments` (via a shared helper) so arguments work regardless of Godot's working directory; update tests to assert real filesystem paths and that the CLI accepts them.
  - **Requirement:** FR-3
  - **Test gap:** `tests/e2e/test_editor_plugin.py:984-1030` and `tests/unit/test_editor_plugin_capture_polish.py:1118-1157` only assert the argument list contains `res://test/test_math.gd` and never pass the generated arguments to `gd-tools test`, `lint`, or `format`.

- **F2 — `_build_test_tree_model` never reads suite script paths from real native artifacts, breaking suite click-to-jump and method fallback**
  - **File:** `src/gd_tools/addons/gd-tools-editor/dock.gd:554-556`
  - **What:** `_build_test_tree_model` sets each suite's `script` field using `suite_entry.get("script", result.get("path", ""))`, and `_populate_tree_from_index` (`dock.gd:848-855`) only loads `suite_entry["result"]`.
  - **Why:** Real native test runs write `artifacts.json` via `publish_artifact_index` (`src/gd_tools/native_test/artifacts.py:88-100,197`) with keys `suite`, `manifest`, `result`, `events`, `log` (no `script` key), and `suite-*.result.json` has no `path` key. The suite's `path` (`res://...gd`) lives in the manifest (`NativeManifest.suites[0].path`, written by `orchestrator.py:662-668`). Consequently `suite["script"]` is always `""` in real runs, so suite items do not jump and tests without inline/diagnostic locations cannot fall back to the suite script or `func <method_name>`.
  - **Fix:** In `_populate_tree_from_index`, also read `suite_entry.get("manifest", "")` (loading its JSON, and fallback to the preflight result if needed) and derive the suite script path from `manifest.suites[0].path` (or `preflight.result` suites) when `suite_entry.get("script")` and `result.get("path")` are absent; pass that into `_build_test_tree_model`.
  - **Requirement:** FR-2
  - **Test gap:** `TREE_ARTIFACTS_INDEX` and `TREE_MATH_RESULT` in `tests/e2e/test_editor_plugin.py:86-130` (and `_TREE_INDEX`/`_TREE_RESULTS` in `tests/unit/test_editor_plugin_capture_polish.py:826-881`) inject synthetic `script` and `path` keys not emitted by the runtime; add real-shape fixtures with `manifest` files.

### Medium

- **F3 — Running Lint or Format unconditionally clears the existing Suite → Test tree**
  - **File:** `src/gd_tools/addons/gd-tools-editor/dock.gd:193-214` (called from `_start_cli` at line 268)
  - **What:** `_start_cli` calls `_snapshot_launch()` for all modes, and `_snapshot_launch()` unconditionally calls `_clear_tree()`.
  - **Why:** Spec scope states Lint and Format should execute without clearing test trees unnecessarily. Clearing `_tree` wipes the test navigation tree while a developer inspects failures and checks lint/format before re-running tests.
  - **Fix:** Only clear the tree (and snapshot artifact/coverage mtimes) in `_snapshot_launch()` when `_run_mode == RUN_MODE_TEST`; add a test that running lint/format preserves a populated `TestTree`.
  - **Requirement:** FR-4
  - **Test gap:** No test verifies that `RUN_MODE_LINT` or `RUN_MODE_FORMAT` preserves an already-populated `TestTree`.

- **F4 — Suite rows in `TestTree` do not display aggregate pass/fail/skip counts**
  - **File:** `src/gd_tools/addons/gd-tools-editor/dock.gd:868-876`
  - **What:** `_populate_tree` renders suite items using `_tree_display(suite_status, name, duration)` (`[fail] MathSuite  (0.40s)`), omitting the `passed`/`failed`/`skipped` counts computed in `_build_test_tree_model`.
  - **Why:** FR-1 specifies displaying per-suite aggregate status/counts in the Tree; currently counts exist only in item metadata and are not visible.
  - **Fix:** Include rollup counts in suite item text (e.g. `%s %s (%d passed, %d failed, %d skipped)%s`) and assert the displayed text in `test_tree_renders_items_styles_and_preselects_first_failure`.
  - **Requirement:** FR-1
  - **Test gap:** The E2E test only asserts status labels in test item names and counts on the pure model dict, not on suite TreeItem text.

- **F5 — `_normalize_script_path` strips the project root prefix without a separator guard**
  - **File:** `src/gd_tools/addons/gd-tools-editor/dock.gd:662-671`
  - **What:** The `elif path.begins_with(root):` branch at lines 667-668 matches sibling directories whose names start with the project root folder name.
  - **Why:** If the project root is `/tmp/proj` and a failure reports `/tmp/proj-other/test.gd`, `begins_with(root + "/")` is false but `begins_with(root)` is true, turning an out-of-project path into `res://-other/test.gd` instead of rejecting it with `""`.
  - **Fix:** Remove the `elif path.begins_with(root):` branch so sibling paths fall through to the out-of-root rejection; add a sibling-prefix normalization test.
  - **Requirement:** FR-2
  - **Test gap:** `test_jump_path_normalization` only tests `C:/elsewhere/test.gd`, not a sibling path sharing the root prefix.

### Low

- **F6 — `TestTree` does not set `hide_root = true`, leaving a blank root row above suites**
  - **File:** `src/gd_tools/addons/gd-tools-editor/dock.gd:1370-1376`
  - **What:** `_build_ui` configures `_tree.headers_visible = false` but omits `_tree.hide_root = true`.
  - **Why:** `Tree.hide_root` defaults to `false`, so `_populate_tree`'s `create_item()` renders an empty top-level root item above suite rows.
  - **Fix:** Set `_tree.hide_root = true` in `_build_ui()` and cover it in the layout probe/test.
  - **Requirement:** FR-1
  - **Test gap:** Probe checks `tree.get_root().get_children()` rather than `tree.hide_root`.

- **F7 — `_populate_tree_from_index` re-parses every suite result JSON already loaded by `_read_test_summary`**
  - **File:** `src/gd_tools/addons/gd-tools-editor/dock.gd:383-387`
  - **What:** `_on_run_finished` calls `_read_test_summary(index, ...)` and then `_populate_tree_from_index(index)`, each reading and JSON-parsing every suite result file independently.
  - **Why:** Duplicates disk I/O and JSON parsing on every test run completion.
  - **Fix:** Load suite result JSONs once per run completion (and the manifests needed for suite paths) and pass the loaded dictionaries to both summary and tree building.
  - **Requirement:** none
  - **Test gap:** none.

- **F8 — `_run_mode` is not reset on early launch/not-found errors and cancelling Lint/Format skips Stop status**
  - **File:** `src/gd_tools/addons/gd-tools-editor/dock.gd:263-292,346-359`
  - **What:** `_start_cli` sets `_run_mode = mode` before `_resolve_cli_executable()` / `OS.execute_with_pipe()`, and `_on_run_finished` checks `_run_mode != RUN_MODE_TEST` before `_run_cancelled`.
  - **Why:** Cancelling an active Lint/Format run with Stop displays an exit code instead of `Run stopped by user`, and failed launches leave `_run_mode` set to lint/format until the next `_start_cli`.
  - **Fix:** Reset `_run_mode = RUN_MODE_TEST` on early return paths in `_start_cli` and `EXIT_NOT_FOUND`, and handle `_run_cancelled` before `_render_non_test_finished`; add a cancellation test.
  - **Requirement:** FR-5
  - **Test gap:** No test exercises cancelling a Lint/Format run with `_run_cancelled = true`.

- **F9 — `USER_GUIDE.md` §7.2 omits click-to-jump navigation and misstates Run Selected empty behavior**
  - **File:** `docs/USER_GUIDE.md:2799-2801`
  - **What:** Section 7.2 states Run Selected "does nothing" when nothing is selected and does not document double-click/Enter click-to-jump on tree items.
  - **Why:** `dock.gd:1219` actually displays guidance in StatusLabel/ResultsLabel (`Run Selected: select a suite or test in the tree first.`), and click-to-jump is a primary new workflow.
  - **Fix:** Update `docs/USER_GUIDE.md` §7.2 to document double-clicking/activating tree items to jump to source lines and note that Run Selected shows a guidance message when nothing is selected.
  - **Requirement:** none
  - **Test gap:** none.

- **F10 — Python test helper `gd_location_from_diagnostics` lacks type annotations and module docstring is stale**
  - **File:** `tests/unit/test_editor_plugin_capture_polish.py:341` (and docstring lines 1-10)
  - **What:** `gd_location_from_diagnostics(value)` omits parameter/return type annotations, and the module docstring still refers only to RM-5 Phase 2/3.
  - **Why:** Minor style/documentation consistency against `conductor/code_styleguides/python.md`.
  - **Fix:** Add `value: object` and `-> dict` annotations and refresh the module docstring.
  - **Requirement:** none
  - **Test gap:** none.

## Overrides

- <none>

## Plan compliance

All 3 phases in `plan.md` are marked verified with checkpoints (`b7ded84b`,
`a5f91923`, `cf051b50`) and evidence (`phase-1.md`, `phase-2.md`,
`phase-3.md`, `integrated.md`), and all 8 tasks (`P1.T1`–`P3.T2`) are checked.
The code diff `b7f345ca..HEAD -- . ':!conductor'` touches exactly 5 files within
the union of Touches (`dock.gd`, `plugin.gd`, `test_editor_plugin.py`,
`test_editor_plugin_capture_polish.py`, `docs/USER_GUIDE.md`), with no
non-conductor changes after `cf051b50`.

## Out of scope

- <none>

## Debt

- <none>

## Doc sync

`pending` — post-review sync runs after review fixes.

## History

| Round | Verdict | Critical | High | Medium | Low | Fixed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | BLOCK | 0 | 2 | 3 | 5 | 0 |
