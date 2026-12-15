## Summary

Upgrades the Godot editor plugin dock with an interactive Suite > Test tree, click-to-jump navigation from failures to GDScript source lines, targeted Run File / Run Selected actions, and Lint / Format actions that preserve the test tree. The CLI integration uses OS-globalized paths and manifest-derived suite script paths so actions work on real native artifacts.

## Track

- **ID:** `20261214-editor-plugin-test-tree-actions`
- **Type:** `feature`
- **Spec:** [`conductor/archive/20261214-editor-plugin-test-tree-actions/spec.md`](conductor/archive/20261214-editor-plugin-test-tree-actions/spec.md)
- **Plan:** [`conductor/archive/20261214-editor-plugin-test-tree-actions/plan.md`](conductor/archive/20261214-editor-plugin-test-tree-actions/plan.md)
- **Review:** [`conductor/archive/20261214-editor-plugin-test-tree-actions/review.md`](conductor/archive/20261214-editor-plugin-test-tree-actions/review.md)

## What happened

| Phase | Goal | Result | Checkpoint | Notes |
| --- | --- | --- | --- | --- |
| 1: Suite > Test Tree Browser & Click-to-Jump Navigation | Build tree model, interactive Tree, and click-to-jump | verified | `b7ded84b` | Tree rollups/statuses, failure preselection, diagnostics and `func <method>` fallback |
| 2: Targeted Test Runs (Run File / Run Selected) & Lint/Format Actions | Add targeted test runs and lint/format actions with mode-aware completion | verified | `a5f91923` | Seven-button shared lock with Stop excluded; non-test completion never consults artifacts |
| 3: Layout Polish, Plugin Integration & Full Verification | Two-column button layout, tooltips, plugin cleanup, docs and full verification | verified | `cf051b50` | Seven buttons in grid, null-safe signal disconnect, USER_GUIDE §7.2 updated |
| R1: Review Fixes | Resolve review round-1 findings F1-F10 | verified | `480bee6a` | Globalized CLI paths, manifest-derived suite scripts, tree preservation, rollup counts, docs/tests |

## Requirements

- [x] `FR-1` — Interactive Suite > Test Tree from fresh artifacts with rollup counts, statuses, durations, failure previews, and stale/empty safety (`tests/e2e/test_editor_plugin.py`, `tests/unit/test_editor_plugin_capture_polish.py`)
- [x] `FR-2` — Click-to-jump from diagnostics or suite method/path fallback via `EditorInterface.edit_script()` (`tests/e2e/test_editor_plugin.py`, `tests/unit/test_editor_plugin_capture_polish.py`)
- [x] `FR-3` — Run File and Run Selected with OS-globalized paths and clear empty-selection guidance (`tests/e2e/test_editor_plugin.py`, `tests/unit/test_editor_plugin_capture_polish.py`)
- [x] `FR-4` — Lint/Format actions through the pipe runner with mode-aware completion, tree preservation, and cancellation handling (`tests/e2e/test_editor_plugin.py`, `tests/unit/test_editor_plugin_capture_polish.py`)
- [x] `FR-5` — Preserve pipe drain, BBcode escaping, stale guard, Stop/cancel, overlay, and button-state behavior (`tests/e2e/test_editor_plugin.py`, plugin unit tests)
- [x] `NFR-1` — Pure helpers run headless without a live EditorInterface (`tests/e2e/test_editor_plugin.py` SceneTree probe)
- [x] `NFR-2` — Godot 4.5-4.7 compatibility by stable-API review, zero warnings in probe, buttons disabled while running, Stop enabled (`tests/e2e/test_editor_plugin.py`)
- [x] `NFR-3` — Existing tests continue passing
- [x] `AC-1` — E2E tree populate/rollup/status/duration/failure tests
- [x] `AC-2` — Jump parsing, path normalization, manifest suite path and method fallback tests
- [x] `AC-3` — Targeted run arguments and empty-case tests
- [x] `AC-4` — Lint/format completion and cancelled-run rendering tests
- [x] `AC-5` — `ruff check src/ tests/`, `black --check src/ tests/`, full `CI=true pytest` pass

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| lint | `ruff check src/ tests/` | pass | `conductor/archive/20261214-editor-plugin-test-tree-actions/verification/integrated.md` |
| format | `black --check src/ tests/` | pass (210 files unchanged) | `conductor/archive/20261214-editor-plugin-test-tree-actions/verification/integrated.md` |
| unit / integration / e2e | `CI=true pytest` | pass — 2396 passed, 10 skipped in 1617.46s | `conductor/archive/20261214-editor-plugin-test-tree-actions/verification/integrated.md` |
| coverage | Coverage gate inside `CI=true pytest` | pass — 95.53% (line 80%, branch 70%) | `conductor/archive/20261214-editor-plugin-test-tree-actions/verification/integrated.md` |

## Review

- **Verdict:** `PASS`
- **Rounds:** 2
- **Fixed:** 10 findings
- **Accepted/deferred:** 0 (see `review.md`)

## Deviations and risks

- Only Godot 4.7.2 is installed in this environment; Godot 4.5 and 4.6 compatibility was checked by stable-API review rather than a multi-version run.
- PowerShell does not support the `CI=true <command>` prefix, so verification used `$env:CI = 'true'; ...` with the identical environment variable and commands.
- `tests/unit/test_editor_plugin_capture_polish.py` and `tests/e2e/test_editor_plugin.py` were formatted with `black` during implementation.
- `Tree.headers_visible` was removed in Godot 4.7; the dock now uses `Tree.hide_root = true` and has no columns/header.
- No browser-renderable UI exists for this Godot editor dock track; visual media was skipped because the host browser capture tools cannot render the Godot editor plugin.

## Follow-ups

- none

## Rollback

```bash
# Merge commit
git revert --no-edit -m 1 <merge-commit>

# Squash commit
git revert --no-edit <squash-commit>
```

No migration, feature flag, or data rollback is required. `plugin.cfg` remains `0.10.0`; no new dependencies or config keys were added.
