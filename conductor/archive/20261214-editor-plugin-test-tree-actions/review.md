# Review: Upgrade Godot Editor Plugin with test tree, click-to-jump, and lint/format actions

- **Track:** `20261214-editor-plugin-test-tree-actions`
- **Type:** `feature`
- **Branch:** `t3/editor-plugin-test-tree-actions`
- **Range:** `b7f345ca0e566f8d522617165b77f5db73342776..HEAD` (code diff excludes `conductor/`)
- **Date:** `2026-12-15`
- **Verdict:** `PASS` (round 2) — round 1 was `BLOCK` with 2 High (F1, F2), 3 Medium (F3-F5), and 5 Low (F6-F10) findings; Phase R1 resolved all ten and the delta re-review found nothing new.

## Summary

Round 1 found two high-severity integration contract mismatches: Run File,
single-file Lint/Format, and the Run Selected path fallback passed `res://`
virtual paths that the `gd-tools` CLI does not resolve, and the tree model
never read real native suite script paths because real `artifacts.json` entries
carry `manifest` rather than `script`. Three medium and five low findings
covered tree clearing on lint/format, missing suite rollup counts in item text,
path-prefix normalization, and polish/docs.

Phase R1 (checkpoint `480bee6a`) resolved all ten findings without regressions:
CLI argument builders globalize `res://` through `ProjectSettings.globalize_path()`,
suite scripts come from per-suite manifests (`NativeManifest.suites[0].path`)
with preflight fallback, Lint/Format preserve the existing TestTree and reset
run mode/cancel state correctly, suite rows show inline pass/fail/skip counts
with the root hidden, sibling-prefix paths are rejected, suite results load once
per completion, and docs/helper annotations were refreshed. Round 2 re-reviewed
the `3bdf72e7..HEAD` delta and returned **PASS** with 0 Critical, 0 High,
0 Medium, 0 Low findings; all FR/NFR/AC requirements are covered.

## Verification

Checks were reused from `verification/integrated.md` (updated commit `719572e8`;
`git diff --name-only 480bee6a..HEAD -- . ':!conductor'` was empty at review
time, and review added only `review.md`).

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| lint | `ruff check src/ tests/` | pass | `verification/integrated.md` and `verification/phase-R1.md` (`480bee6a`) |
| format | `black --check src/ tests/` | pass (210 files unchanged) | `verification/integrated.md` and `verification/phase-R1.md` (`480bee6a`) |
| test | `CI=true pytest` | pass — 2396 passed, 10 skipped | `verification/phase-R1.md` (`480bee6a`) |
| integration | Full `pytest` (includes `tests/integration`) | pass | `verification/phase-R1.md` (`480bee6a`) |
| e2e | Full `pytest` (includes 24 real-Godot editor-plugin tests) | pass | `verification/phase-R1.md` (`480bee6a`) |
| coverage | Project coverage gate inside `CI=true pytest` | pass — 95.53% (line gate 80%, branch gate 70%) | `verification/integrated.md` |

## Requirements

| ID | Implemented by | Verified by | Status |
| --- | --- | --- | --- |
| FR-1 | `dock.gd` (`_load_suite_results`, `_build_test_tree_model`, `_populate_tree_from_index`, `_populate_tree`, `_tree_suite_display`, `_clear_tree`, `_build_ui` `hide_root`) | `tests/e2e/test_editor_plugin.py` (`test_tree_renders_items_styles_and_preselects_first_failure`, `test_dock_layout_and_tooltips_are_polished`) and `tests/unit/test_editor_plugin_capture_polish.py` | covered |
| FR-2 | `dock.gd` (`_suite_script_from_manifest`, `_suite_scripts_from_artifacts`, `_parse_jump_target`, `_normalize_script_path`, `_resolve_item_jump_target`, `_navigate_to_script`, `_on_tree_item_activated`) | `tests/e2e/test_editor_plugin.py` (`test_real_artifacts_resolve_suite_scripts_and_fallbacks`, `test_jump_targets_resolve_message_diagnostic_and_fallback`, `test_jump_normalizes_paths_and_resolves_tree_item`) and `tests/unit/test_editor_plugin_capture_polish.py` | covered |
| FR-3 | `dock.gd` (`_globalize_cli_path`, `_build_test_file_arguments`, `_build_selected_arguments`, `_on_run_file_pressed`, `_on_run_selected_pressed`, `_report_no_action`) | `tests/e2e/test_editor_plugin.py` (`test_run_file_and_selected_build_path_independent_args`, `test_cli_paths_are_real_files_the_discovery_can_scan`, `test_action_buttons_lock_and_no_action_is_graceful`) and `tests/unit/test_editor_plugin_capture_polish.py` | covered |
| FR-4 | `dock.gd` (`RUN_MODE_*`, `_snapshot_launch`, `_build_lint_arguments`, `_build_format_arguments`, `_render_non_test_finished`, `_render_non_test_cancelled`) | `tests/e2e/test_editor_plugin.py` (`test_lint_and_format_use_non_destructive_check`, `test_non_test_finish_skips_artifact_path`, `test_non_test_runs_preserve_the_test_tree`) and `tests/unit/test_editor_plugin_capture_polish.py` | covered |
| FR-5 | `dock.gd` (`_start_cli`, `_on_run_finished`, `_render_non_test_cancelled`, `_drain_pipes`, `_escape_bbcode`, `terminate_running_process`) and `plugin.gd` | 24 real-Godot E2E tests including cancellation and exit-127 mode resets; plugin unit tests | covered |
| NFR-1 | `dock.gd` headless-safe pure helpers, `_globalize_cli_path` via `ProjectSettings`, `_build_ui` | `tests/e2e/test_editor_plugin.py` SceneTree probe on Godot 4.7.2 | covered |
| NFR-2 | `dock.gd` (`_set_buttons_disabled`, GridContainer, tooltips, `Tree.hide_root` without removed `headers_visible`) and `plugin.gd` | `tests/e2e/test_editor_plugin.py` (`test_dock_layout_and_tooltips_are_polished`, `test_action_buttons_lock_and_no_action_is_graceful`) on Godot 4.7.2 + stable-API review for 4.5-4.7 | covered |
| NFR-3 | `tests/e2e/test_editor_plugin.py`, `tests/unit/test_editor_plugin_capture_polish.py`, `tests/unit/test_editor_plugin_coverage_parity.py` | `verification/phase-R1.md` (2396 passed, 10 skipped, 95.53% coverage) | covered |
| AC-1 | `dock.gd` tree model, rendering, rollups | `tests/e2e/test_editor_plugin.py` (`test_tree_model_builds_accurate_rollups_and_statuses`, `test_tree_renders_items_styles_and_preselects_first_failure`) and unit tests | covered |
| AC-2 | `dock.gd` jump resolution, manifest paths, normalization, method fallback | `tests/e2e/test_editor_plugin.py` (`test_real_artifacts_resolve_suite_scripts_and_fallbacks`, `test_jump_targets_resolve_message_diagnostic_and_fallback`, `test_jump_normalizes_paths_and_resolves_tree_item`) and unit tests | covered |
| AC-3 | `dock.gd` targeted run builders and graceful empty actions | `tests/e2e/test_editor_plugin.py` (`test_run_file_and_selected_build_path_independent_args`, `test_cli_paths_are_real_files_the_discovery_can_scan`, `test_action_buttons_lock_and_no_action_is_graceful`) and unit tests | covered |
| AC-4 | `dock.gd` non-test completion rendering and tree preservation | `tests/e2e/test_editor_plugin.py` (`test_lint_and_format_use_non_destructive_check`, `test_non_test_finish_skips_artifact_path`, `test_non_test_runs_preserve_the_test_tree`) and unit tests | covered |
| AC-5 | Full static and pytest verification | `verification/phase-R1.md`, `verification/integrated.md` | covered |

## Findings

### Critical

- none

### High

#### F1 — Run File, Lint, and Format pass `res://` virtual paths that the gd-tools CLI rejects or silently skips

- **File:** `src/gd_tools/addons/gd-tools-editor/dock.gd:1275-1333`
- **What:** `_current_editor_script_path()` returns `script.resource_path` (e.g.
  `res://test/test_math.gd`), and the CLI argument builders passed that `res://`
  string directly to `gd-tools` via `OS.execute_with_pipe`.
- **Why:** `gd-tools test` resolves positional paths with
  `project_root / Path("res://...")` in `src/gd_tools/native_test/command.py`
  and raises `ConfigError`; `discover_gd_files` in
  `src/gd_tools/file_discovery.py` treats `res://...` as a missing filesystem
  path, so `lint` checks 0 files and `format --check` exits 0 with no files.
- **Fix:** Convert `res://` paths to OS filesystem paths with
  `ProjectSettings.globalize_path(path)` inside `_build_test_file_arguments`,
  `_build_lint_arguments`, `_build_format_arguments`, and
  `_build_selected_arguments` (shared helper); update tests to assert real
  filesystem paths accepted by CLI discovery.
- **Requirement:** FR-3
- **Test gap:** tests only asserted `res://test/test_math.gd` in arguments.
- **Resolution (round 2):** fixed in `480bee6a` — `_globalize_cli_path()` uses
  `ProjectSettings.globalize_path()` for `res://` paths and is applied in all
  four builders. E2E and unit tests assert the globalized path exists and
  `discover_gd_files(generated) == [generated]`; `test_dock_source_adds_actions_with_mode_aware_completion`
  covers the wiring.

#### F2 — `_build_test_tree_model` never reads suite script paths from real native artifacts

- **File:** `src/gd_tools/addons/gd-tools-editor/dock.gd:562-672`
- **What:** `_build_test_tree_model` set each suite's `script` field using
  `suite_entry.get("script", result.get("path", ""))`, and
  `_populate_tree_from_index` only loaded `suite_entry["result"]`.
- **Why:** Real native test runs write `artifacts.json` via
  `publish_artifact_index` with keys `suite`, `manifest`, `result`, `events`,
  `log` (no `script` key), and `suite-*.result.json` has no `path` key. The
  suite's `path` lives in the manifest (`NativeManifest.suites[0].path`).
  Consequently `suite["script"]` was empty in real runs, breaking suite
  click-to-jump and `func <method>` fallback.
- **Fix:** Load `suite_entry.get("manifest", "")` (and preflight fallback),
  derive the suite script path from `manifest.suites[0].path`, and pass it into
  `_build_test_tree_model`.
- **Requirement:** FR-2
- **Test gap:** E2E/unit fixtures injected synthetic `script` and `path` keys.
- **Resolution (round 2):** fixed in `480bee6a` — `_suite_script_from_manifest()`
  and `_suite_scripts_from_artifacts()` read real per-suite manifest paths with
  preflight fallback, passed into `_build_test_tree_model` through
  `_populate_tree_from_index`; real-shape fixtures (index has `manifest`, no
  `script`; result has no `path`) cover suite jumps and method fallback in E2E
  and unit tests.

### Medium

#### F3 — Running Lint or Format unconditionally cleared the existing Suite > Test tree

- **File:** `src/gd_tools/addons/gd-tools-editor/dock.gd:199-222`
- **What:** `_start_cli` called `_snapshot_launch()` for all modes, and
  `_snapshot_launch()` unconditionally called `_clear_tree()`.
- **Why:** Spec scope states Lint and Format should execute without clearing test
  trees unnecessarily; clearing wiped test navigation while inspecting failures.
- **Fix:** Only clear the tree and snapshot artifact/coverage mtimes when
  `_run_mode == RUN_MODE_TEST`; add a test that lint/format preserves a
  populated TestTree.
- **Requirement:** FR-4
- **Test gap:** no test verified TestTree preservation across lint/format.
- **Resolution (round 2):** fixed in `480bee6a` — `_snapshot_launch()` resets
  run-local output/cancel/stale state and returns before snapshotting/clearing
  when `_run_mode != RUN_MODE_TEST`; E2E `test_non_test_runs_preserve_the_test_tree`
  checks the populated tree survives Lint and Format.

#### F4 — Suite rows in TestTree did not display aggregate pass/fail/skip counts

- **File:** `src/gd_tools/addons/gd-tools-editor/dock.gd:980-1044`
- **What:** `_populate_tree` rendered suite items using
  `_tree_display(suite_status, name, duration)`, omitting counts computed in
  `_build_test_tree_model`.
- **Why:** FR-1 specifies displaying per-suite aggregate status/counts in the
  Tree; counts existed only in metadata and were not visible.
- **Fix:** Include rollup counts in suite item text and assert displayed text in
  E2E.
- **Requirement:** FR-1
- **Test gap:** E2E only asserted test item status labels, not suite text.
- **Resolution (round 2):** fixed in `480bee6a` — `_tree_suite_display()`
  renders `(N passed, N failed, N skipped)` on suite rows; E2E asserts exact
  rendered suite text (`[fail] MathSuite (1 passed, 2 failed, 0 skipped)  (0.40s)`),
  plus source guard in unit tests.

#### F5 — `_normalize_script_path` stripped the project root prefix without a separator guard

- **File:** `src/gd_tools/addons/gd-tools-editor/dock.gd:772-778`
- **What:** The `elif path.begins_with(root):` branch matched sibling directories
  whose names start with the project root folder name.
- **Why:** For root `/tmp/proj`, a failure reporting `/tmp/proj-other/test.gd`
  became `res://-other/test.gd` instead of being rejected with `""`.
- **Fix:** Remove the `elif path.begins_with(root):` branch so sibling paths fall
  through to out-of-root rejection; add a sibling-prefix test.
- **Requirement:** FR-2
- **Test gap:** path normalization test only covered `C:/elsewhere/test.gd`.
- **Resolution (round 2):** fixed in `480bee6a` — branch removed; E2E and unit
  tests cover sibling paths sharing the root prefix returning `""`.

### Low

#### F6 — TestTree did not hide its root row

- **File:** `src/gd_tools/addons/gd-tools-editor/dock.gd:1515-1520`
- **What:** `_build_ui` assigned removed property `_tree.headers_visible = false`
  (Godot 4.7) and omitted `_tree.hide_root = true`.
- **Why:** Blank root row and aborted UI setup on Godot 4.7.
- **Fix:** Remove `headers_visible` assignment and set `_tree.hide_root = true`;
  cover in probe/test.
- **Requirement:** FR-1
- **Test gap:** probe did not assert `hide_root`.
- **Resolution (round 2):** fixed in `480bee6a` — `_tree.hide_root = true` set;
  probe key `tree_hide_root` and unit source guard cover it.

#### F7 — `_populate_tree_from_index` re-parsed suite result JSON already loaded by `_read_test_summary`

- **File:** `src/gd_tools/addons/gd-tools-editor/dock.gd:401-409,549-556,957-966`
- **What:** `_on_run_finished` called `_read_test_summary` then
  `_populate_tree_from_index`, each reading and parsing every suite result file.
- **Why:** Duplicate disk I/O and parsing on every test completion.
- **Fix:** Load suite result JSONs once per completion and share dictionaries.
- **Requirement:** none
- **Test gap:** none.
- **Resolution (round 2):** fixed in `480bee6a` — `_load_suite_results(index)`
  runs once in `_on_run_finished` and is passed to both summary and tree
  builders; source guards verify single shared load.

#### F8 — `_run_mode` was not reset on early errors and canceling Lint/Format skipped Stop status

- **File:** `src/gd_tools/addons/gd-tools-editor/dock.gd:279,297,361,368-375,430-438`
- **What:** `_start_cli` set `_run_mode = mode` before executable resolution/pipe
  launch and did not reset on failure; `_on_run_finished` checked non-test mode
  before `_run_cancelled`.
- **Why:** Cancelling Lint/Format showed an exit code instead of
  `Run stopped by user`, and failed launches left `_run_mode` set.
- **Fix:** Reset `_run_mode = RUN_MODE_TEST` on early returns and
  `EXIT_NOT_FOUND`; handle `_run_cancelled` before non-test finished; add tests.
- **Requirement:** FR-5
- **Test gap:** no cancellation test for lint/format.
- **Resolution (round 2):** fixed in `480bee6a` — resets added on missing CLI,
  pipe failure, and exit 127; `_render_non_test_cancelled()` handles cancelled
  quality runs; E2E/unit tests cover mode resets and cancelled non-test status.

#### F9 — USER_GUIDE.md §7.2 omitted click-to-jump and misstated Run Selected empty behavior

- **File:** `docs/USER_GUIDE.md:2799-2811`
- **What:** Section stated Run Selected "does nothing" with no selection and did
  not document double-click/Enter click-to-jump.
- **Why:** `dock.gd` shows guidance `Run Selected: select a suite or test in the
  tree first.` and click-to-jump is a primary workflow.
- **Fix:** Update §7.2 to document activation jump, suite counts, and guidance.
- **Requirement:** none
- **Test gap:** none.
- **Resolution (round 2):** fixed in `480bee6a` — USER_GUIDE §7.2 now documents
  empty-selection guidance, inline suite counts, double-click/Enter jump
  (diagnostic `path:line` preference and `func <method>` fallback), and
  TestTree preservation during Lint/Format.

#### F10 — Test helper lacked type annotations and module docstring was stale

- **File:** `tests/unit/test_editor_plugin_capture_polish.py:11-15,394-395`
- **What:** `gd_location_from_diagnostics(value)` omitted parameter/return type
  annotations; module docstring referred only to RM-5 Phase 2/3.
- **Why:** Minor style/documentation consistency.
- **Fix:** Add `value: object` and `-> dict` annotations and refresh docstring.
- **Requirement:** none
- **Test gap:** none.
- **Resolution (round 2):** fixed in `480bee6a` — annotations added, module
  docstring and dock header refreshed.

## Overrides

- none

## Plan compliance

All 3 phases plus review-fix phase R1 in `plan.md` are marked verified with
checkpoints (`b7ded84b`, `a5f91923`, `cf051b50`, `480bee6a`) and evidence
(`phase-1.md`, `phase-2.md`, `phase-3.md`, `phase-R1.md`, `integrated.md`), and
all tasks (`P1.T1`-`P3.T2`, `R1.T1`-`R1.T5`) are checked. The code diff
`b7f345ca..HEAD -- . ':!conductor'` touches exactly 5 files within the union of
Touches (`dock.gd`, `plugin.gd`, `test_editor_plugin.py`,
`test_editor_plugin_capture_polish.py`, `docs/USER_GUIDE.md`), with no
non-conductor changes after the R1 checkpoint `480bee6a` (state/integrated
commits `5e4421e8` and `719572e8` only).

## Out of scope

- none

## Debt

- none

## Doc sync

`updated` — `conductor/tech-stack.md` gained a dated post-review R1 note recording the OS-globalized CLI paths, manifest-derived suite script paths, visible suite rollup counts/hidden root, and Lint/Format tree preservation with cancelled-run status. No product or product-guideline change was needed; `docs/USER_GUIDE.md` had already been updated in Phase R1. Verification is unchanged: the R1 full-suite run at checkpoint `480bee6a` still applies with no non-conductor changes after it.

## History

| Round | Verdict | Critical | High | Medium | Low | Fixed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | BLOCK | 0 | 2 | 3 | 5 | 0 |
| 2 | PASS | 0 | 0 | 0 | 0 | F1-F10 |
