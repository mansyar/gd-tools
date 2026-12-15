# Phase 3 Verification — Editor Plugin Test Tree Actions

- **Track:** 20261214-editor-plugin-test-tree-actions
- **Phase:** 3 — Layout Polish, Plugin Integration & Full Verification
- **Date:** 2026-12-15
- **Branch:** `t3/editor-plugin-test-tree-actions`
- **Phase base:** `43970310`
- **Head (verified implementation):** `fe949849` (this evidence file is
  committed on top of it)
- **Result:** ✅ VERIFIED

## Commands

| Layer | Command | Exit | Summary |
|---|---|---|---|
| Lint | `ruff check src/ tests/` | 0 | All checks passed |
| Format | `black --check src/ tests/` | 0 | 210 files unchanged (after `black` reformatted one edited test file) |
| Targeted plugin tests | `$env:CI = 'true'; pytest tests/unit/test_editor_plugin_capture_polish.py tests/unit/test_editor_plugin_coverage_parity.py tests/e2e/test_editor_plugin.py -q --no-cov` | 0 | 79 passed in 1.68s |
| Unit | `$env:CI = 'true'; pytest tests/unit -q --no-cov` | 0 | 2048 passed, 3 skipped in 29.25s |
| Integration | `$env:CI = 'true'; pytest tests/integration -q --no-cov` | 0 | 138 passed in 54.73s |
| E2E smoke | `$env:CI = 'true'; pytest -m e2e_smoke -q --no-cov` | 0 | 5 passed, 2393 deselected in 119.26s |
| Full verification | `$env:CI = 'true'; ruff check src/ tests/ && black --check src/ tests/ && pytest` | 0 | 2388 passed, 10 skipped in 1610.68s; total coverage 95.53% (required 80%, branch gate satisfied) |

> PowerShell execution note: `CI=true <cmd>` shell-prefix syntax is not
> supported by pwsh, so the brief's verification command was run as
> `$env:CI = 'true'; ruff check src/ tests/ && black --check src/ tests/ && pytest`.
> This is a shell adaptation only — same env var, same test selection, no
> behavior change. The layer-by-layer runs added `--no-cov` because the
> project's global `fail_under = 80` gate is a full-suite gate; the complete
> verification ran without it and passed the coverage gate.

## What changed

- `src/gd_tools/addons/gd-tools-editor/dock.gd`
  - Replaced the single-row `HBoxContainer` with a two-column `GridContainer`
    named `Buttons`, keeping all seven actions reachable in the narrow dock.
  - Added `tooltip_text` to Run Tests, Run Coverage, Run File, Run Selected,
    Lint, Format and Stop. The Format tooltip documents the non-destructive
    `gd-tools format --check` default explicitly (never `--diff`).
  - The layout remains a plain container tree — no editor-only API in
    `_build_ui()` — so it stays headless-testable (NFR-1).
- `src/gd_tools/addons/gd-tools-editor/plugin.gd`
  - `_exit_tree()` now guards the coverage-signal disconnect with
    `if _dock and _overlay` plus `is_connected`, so a partially initialised
    plugin can still be torn down without an error. Child termination and
    node freeing are unchanged.
- `tests/e2e/test_editor_plugin.py`
  - Extended the real-Godot `PROBE_GDSCRIPT` to build a fresh dock, call
    `_ready()`, and report the button container's class/column count, dock
    minimum width, and each button's name/text/tooltip/disabled state.
  - Added `test_dock_layout_and_tooltips_are_polished` asserting the grid,
    min width 320, exact button order, non-empty tooltips, the Format
    `--check` wording, Stop disabled and all launch buttons enabled.
- `tests/unit/test_editor_plugin_capture_polish.py`
  - Added source-guard tests for the grid layout, seven tooltips, headless
    `_build_ui()`, the Format `--check` tooltip, and null-safe plugin teardown.
- `docs/USER_GUIDE.md` §7.2
  - Updated the dock description from three controls to seven actions in a
    two-column grid with tooltips, and documented Run File, Run Selected,
    Lint and Format (non-destructive `--check`).

## Acceptance criteria

| ID | Criterion | Evidence | Status |
|---|---|---|---|
| FR-5 | Preserve all RM-5 guarantees (bounded pipe draining, BBCode escaping, stale-artifact guard, Stop cancellation, child termination, heatmap refresh) | No logic in those paths was changed; the full suite passes, including all 21 real-Godot `tests/e2e/test_editor_plugin.py` tests (`pipe_output`, `diagnostics_and_bbcode_escaping`, `stop_and_stale_indicators`, `test_tree`, `action_buttons_lock`, coverage/heatmap cases) and the unit source guards | PASS |
| NFR-2 | Godot 4.5–4.7 compatibility, zero warnings/errors, responsive toolbar while a run is active | `GridContainer`, `tooltip_text`, `is_connected` are stable 4.x APIs; headless Godot 4.7.2 probe builds the real tree with no parse or runtime errors; existing E2E `test_action_buttons_lock_and_no_action_is_graceful` re-verifies six launch buttons disabled and Stop enabled (79 targeted tests pass) | PASS |
| NFR-3 | `test_editor_plugin.py`, `test_editor_plugin_capture_polish.py`, `test_editor_plugin_coverage_parity.py` keep passing | 79 targeted tests passed; all three files also pass in the full 2388-test run | PASS |
| AC-5 | `ruff check src/ tests/`, `black --check src/ tests/`, full `CI=true pytest` (incl. E2E plugin) all pass | Lint/format exit 0; full verification 2388 passed, 10 skipped, 95.53% coverage; E2E plugin module reports 21 passed | PASS |

## Evidence paths

- `src/gd_tools/addons/gd-tools-editor/dock.gd` (grid layout, seven tooltips)
- `src/gd_tools/addons/gd-tools-editor/plugin.gd` (null-safe `_exit_tree()`)
- `tests/e2e/test_editor_plugin.py` (probe extension + layout/tooltip test)
- `tests/unit/test_editor_plugin_capture_polish.py` (Phase 3 source guards)
- `docs/USER_GUIDE.md` §7.2 (dock documentation)
- Implementation commit: `fe949849` — `feat(editor-plugin): polish dock layout and tooltips`

## Deviations

- PowerShell `CI=true` prefix adaptation (`$env:CI = 'true'; ...`). Shell
  only; no product behavior changed.
- Layer-by-layer pytest runs used `--no-cov` so the repository-wide
  `fail_under = 80` gate did not turn a partial selection into a false
  failure; the exact full verification command ran with coverage enabled
  and passed at 95.53%.
- `black --check` initially flagged `tests/unit/test_editor_plugin_capture_polish.py`;
  `black` was applied to that file, after which the full check passed.
- Three verification-found defects were fixed before the final run: a source
  comment in `dock.gd` containing the literal guarded token `EditorInterface`,
  a GDScript `:=` inference error on `get_node()` in the E2E probe (replaced
  with an explicit `GridContainer` cast), and an assertion spelling mismatch
  ("rewrite" vs "rewriting"). No behavior changed beyond making the new
  tests valid.
- No files outside the Phase 3 Touches were modified except this evidence
  file. No product/design decision was required; no blockers.

## Notes

- Environment: Godot `C:\Godot\godot.exe` (4.7.2 stable mono), Python 3.13.5,
  pytest 9.0.2. Only the 4.7.2 binary is installed; 4.5/4.6 compatibility
  is by stable-API review (no 4.6+-only symbols introduced) rather than a
  multi-version matrix run.
- Button ordering and initial enabled/disabled states are asserted against
  the real widget tree, not only source tokens; Stop starts disabled and
  is deliberately excluded from the busy-lock so a run can be cancelled.
- All verification, lint and test commands ran synchronously in the
  foreground and completed; no backgrounded work remains.

## Primary verification

- **Date:** 2026-12-15
- **Checkpoint:** `cf051b50`
- **Targeted verification:** `ruff check src/ tests/` exit 0; `black --check src/ tests/` exit 0; `CI=true pytest tests/unit/test_editor_plugin_capture_polish.py tests/unit/test_editor_plugin_coverage_parity.py tests/e2e/test_editor_plugin.py -q --no-cov` exit 0 — 79 passed in 1.97s (PowerShell `$env:CI='true'` adaptation).
- **Configured `verify_phase`:** `CI=true pytest` (full suite with coverage) exit 0 — 2388 passed, 10 skipped in 1594.29s; total coverage 95.53% (required 80%).
- **Independence checks:** `phase_guard` reported `ok: true`, clean working tree, no state or secret violations, no changes outside Touches, evidence present; commits reported `fe94984`, `7ca6856`, `can_squash: true`.
- **Result:** PASS.
