# Upgrade Godot Editor Plugin with test tree, click-to-jump, and lint/format actions — Implementation Plan

> **Branch:** `feat/20261214-editor-plugin-test-tree-actions`
> **Base:** `main` @ `b7f345ca0e566f8d522617165b77f5db73342776`
>
> Phase states are `pending`, `in_progress`, `verified`, `failed`, or `blocked`.
> Only the primary agent writes this file. Phase subagents report results and the
> primary records them.

## Phase 1: Suite → Test Tree Browser & Click-to-Jump Navigation

- **Goal:** Add structured suite/test tree building, an interactive `Tree` control in `dock.gd`, and click-to-jump failure/script location resolution & editor navigation.
- **Depends on:** none
- **Covers:** FR-1, FR-2, NFR-1, AC-1, AC-2
- **Touches:** `src/gd_tools/addons/gd-tools-editor/dock.gd`, `tests/e2e/test_editor_plugin.py`, `tests/unit/test_editor_plugin_*.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/e2e/test_editor_plugin.py tests/unit/test_editor_plugin_capture_polish.py tests/unit/test_editor_plugin_coverage_parity.py --no-cov`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** b7ded84b
- **Evidence:** conductor/tracks/20261214-editor-plugin-test-tree-actions/verification/phase-1.md

- [x] **P1.T1: Build pure suite/test tree model and failure jump-target (`res://` path + line) resolution helpers in `dock.gd`** — covers: FR-1, FR-2, NFR-1
- [x] **P1.T2: Render interactive Suite → Test `Tree` in `dock.gd` with status styling, failure selection, and `EditorInterface.edit_script()` jump handler** — covers: FR-1, FR-2
- [x] **P1.T3: Add headless Godot E2E and unit tests for tree population, stale/failed clearing, and click-to-jump target resolution (including parameterized/path-normalized cases)** — covers: AC-1, AC-2

## Phase 2: Targeted Test Runs (Run File / Run Selected) & Lint/Format Actions

- **Goal:** Add **Run File**, **Run Selected**, **Lint**, and **Format** dock actions with mode-aware finish handling and test coverage.
- **Depends on:** Phase 1
- **Covers:** FR-3, FR-4, FR-5, NFR-1, NFR-2, AC-3, AC-4
- **Touches:** `src/gd_tools/addons/gd-tools-editor/dock.gd`, `tests/e2e/test_editor_plugin.py`, `tests/unit/test_editor_plugin_*.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/e2e/test_editor_plugin.py tests/unit/test_editor_plugin_capture_polish.py tests/unit/test_editor_plugin_coverage_parity.py --no-cov`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** a5f91923
- **Evidence:** conductor/tracks/20261214-editor-plugin-test-tree-actions/verification/phase-2.md

- [x] **P2.T1: Implement `Run File` (active ScriptEditor script) and `Run Selected` (selected tree suite/test) command builders and toolbar actions in `dock.gd`** — covers: FR-3
- [x] **P2.T2: Implement `Lint` and `Format` buttons and non-test command completion handling in `dock.gd` without artifact false alarms** — covers: FR-4, FR-5
- [x] **P2.T3: Add headless Godot E2E and unit tests for targeted run arguments, empty/non-test editor script handling, and lint/format output states** — covers: AC-3, AC-4

## Phase 3: Layout Polish, Plugin Integration & Full Verification

- **Goal:** Polish dock layout/sizing/tooltips and `plugin.gd` wiring, and pass full static, unit, integration, and E2E verification.
- **Depends on:** Phase 2
- **Covers:** FR-5, NFR-2, NFR-3, AC-5
- **Touches:** `src/gd_tools/addons/gd-tools-editor/**`, `tests/e2e/test_editor_plugin.py`, `tests/unit/test_editor_plugin_*.py`, `docs/**`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** cf051b50
- **Evidence:** conductor/tracks/20261214-editor-plugin-test-tree-actions/verification/phase-3.md

- [x] **P3.T1: Polish dock layout, button states, tooltips, and `plugin.gd` integration cleanly across Godot 4.5–4.7** — covers: FR-5, NFR-2
- [x] **P3.T2: Run full static checks and complete `CI=true pytest` verification suite** — covers: NFR-3, AC-5
