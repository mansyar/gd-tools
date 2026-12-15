# Phase R1 Verification — Editor Plugin Test Tree Actions (review fixes)

- **Track:** 20261214-editor-plugin-test-tree-actions
- **Phase:** R1 — Review findings F1–F10
- **Date:** 2026-12-15
- **Branch:** `t3/editor-plugin-test-tree-actions`
- **Phase base:** `3bdf72e7`
- **Result:** VERIFIED

## Commands

| Layer | Command | Exit | Summary |
|---|---|---|---|
| Targeted unit | `python -m pytest tests/unit/test_editor_plugin_capture_polish.py -q --no-cov` | 0 | 54 passed |
| Targeted E2E | `python -m pytest tests/e2e/test_editor_plugin.py -q --no-cov` | 0 | 24 passed |
| Lint | `ruff check src/ tests/` | 0 | All checks passed |
| Format | `black --check src/ tests/` | 0 | 210 files unchanged (after `black` reformatted the two edited test files) |
| Full verification | `$env:CI = 'true'; ruff check src/ tests/ && black --check src/ tests/ && pytest` | 0 | 2396 passed, 10 skipped in 1602.73s; total coverage 95.53% (required 80%, gate satisfied) |
| Post-docstring re-check | `$env:CI = 'true'; ruff check src/ tests/ && black --check src/ tests/ && pytest tests/unit/test_editor_plugin_capture_polish.py tests/e2e/test_editor_plugin.py -q --no-cov` | 0 | 78 passed in 2.19s; lint/format clean |

> PowerShell execution note: `CI=true <cmd>` shell-prefix syntax is not
> supported by pwsh, so the configured verification command was run as
> `$env:CI = 'true'; ruff check src/ tests/ && black --check src/ tests/ && pytest`.
> This is a shell adaptation only — same env var, same selection, no behavior
> change. Targeted layer runs added `--no-cov` because the repository-wide
> `fail_under = 80` gate applies to the full suite; the configured verification
> ran with coverage enabled.

## Findings resolved

| ID | Finding | Fix | Coverage |
|---|---|---|---|
| F1 | `res://` CLI args are virtual and silently scan zero files | `_globalize_cli_path()` in `_build_test_file_arguments`, `_build_selected_arguments` fallback, `_build_lint_arguments`, `_build_format_arguments`; `ProjectSettings.globalize_path` is headless-safe | E2E probe emits `globalized_math_path`/`globalized_math_exists`; Python test asserts the path is a real file returned by `discover_gd_files` |
| F2 | Real artifacts have no `script`/result `path`; jump target missing | `_suite_script_from_manifest()` / `_suite_scripts_from_artifacts()` read `NativeManifest.suites[0].path`, falling back to `preflight.result.json`; passed to the tree builder | Real-shape fixtures in E2E; unit ports assert suite and `func <method>` fallback jumps |
| F3 | `_snapshot_launch()` cleared the tree for lint/format | Common resets run for all modes, but index/coverage snapshot and `_clear_tree()` only for `RUN_MODE_TEST` | E2E probe captures tree child counts before lint, after lint and after test |
| F4 | Suite rows hid aggregate counts | `_tree_suite_display()` shows `(N passed, N failed, N skipped)` plus duration | E2E asserts exact suite item text; unit source guard checks the helper |
| F5 | Sibling-prefix path (e.g. `/proj-other/x.gd` for `/proj`) was treated as in-project | Removed the `elif path.begins_with(root)` branch in `_normalize_script_path` | E2E `jump_sibling_path == ""`; unit parametrization includes the sibling case |
| F6 | `Tree.headers_visible` was removed in Godot 4.7 and aborted `_build_ui()` before `hide_root` | Removed the stale assignment and set `_tree.hide_root = true` | E2E layout probe asserts `tree_hide_root is True`; unit source guard checks `hide_root` |
| F7 | Every suite result JSON was parsed twice per completion | `_load_suite_results()` parses once; result map passed to `_read_test_summary()` and `_populate_tree_from_index()` | Unit source guards assert both call sites use the shared map |
| F8 | Run mode stayed `lint`/`format` on early returns and `EXIT_NOT_FOUND`; cancelled non-test runs showed exit codes | `_run_mode = RUN_MODE_TEST` on all early returns and exit 127; `_render_non_test_cancelled()` shows "Run stopped by user" without touching the tree | E2E probe asserts cancelled status, mode reset and exit-127 mode reset |
| F9 | §7.2 did not document click-to-jump and said Run Selected "does nothing" | Documented activate/double-click navigation, diagnostics/`func` fallback, inline counts, tree preservation and the selection guidance message | `docs/USER_GUIDE.md` §7.2 |
| F10 | Untyped diagnostic helper and stale module docstring | `gd_location_from_diagnostics(value: object) -> dict`; dock docstring refreshed for tree/counts/jump behavior | Unit port annotations; dock.gd header |

## Changes

- `src/gd_tools/addons/gd-tools-editor/dock.gd`
- `tests/e2e/test_editor_plugin.py`
- `tests/unit/test_editor_plugin_capture_polish.py`
- `docs/USER_GUIDE.md`
- This evidence file (the only file outside Touches)

## Deviations

- PowerShell `CI=true` prefix adaptation (`$env:CI = 'true'; ...`). Shell only.
- Layer-by-layer pytest runs used `--no-cov` to avoid the repository-wide
  coverage gate on partial selections; the configured full verification ran
  with coverage enabled.
- `black --check` initially flagged the two edited test files; `black` was
  applied to them, after which the full check passed.
- The E2E probe needed explicit GDScript types (`Dictionary`/`Array`) because
  `:=` cannot infer from untyped dock helpers, and `Tree.headers_visible` had
  to be removed because Godot 4.7 no longer exposes it (F6).
- After the full verification started, a comment-only refresh of the dock.gd
  module docstring (F10) was applied; the exact configured command and a
  targeted 78-test re-check both passed against the final files.
- No files outside Touches were modified except this evidence file. No
  product/design decision was required; no blockers.

## Notes

- Environment: Godot 4.7.2 headless (`C:\Godot\godot.exe`), Python 3.13.5,
  pytest 9.0.2.
- Fixed root causes only; no opportunistic refactors.
- Implementation commit: 36cbc0b6 (fix(editor-plugin): resolve review round 1 findings).


## Primary verification

- Date: 2026-12-15
- Checkpoint: 480bee6a (ix(editor-plugin): resolve review round 1 findings)
- Command: $env:CI = 'true'; ruff check src/ tests/ && black --check src/ tests/ && pytest (PowerShell equivalent of the configured CI=true command)
- Exit code: 0
- Result: ruff All checks passed!; black 210 files would be left unchanged.; pytest 2396 passed, 10 skipped in 1617.46s, total coverage 95.53% (required 80.0% reached).
- Independence checks: clean working tree at checkpoint; files changed only within Phase R1 Touches plus the permitted evidence file; no state or secret violations.
- Result: PASS
