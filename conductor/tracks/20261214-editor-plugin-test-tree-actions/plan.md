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

## Phase R1: Review Fixes

- **Goal:** Resolve review findings F1, F2, F3, F4, F5, F6, F7, F8, F9, F10.
- **Depends on:** Phase 3
- **Covers:** F1, F2, F3, F4, F5, F6, F7, F8, F9, F10
- **Touches:** src/gd_tools/addons/gd-tools-editor/dock.gd, 	ests/e2e/test_editor_plugin.py, 	ests/unit/test_editor_plugin_capture_polish.py, docs/USER_GUIDE.md
- **Verification:** 
uff check src/ tests/ && black --check src/ tests/ && CI=true pytest
- **Status:** verified

**Result:** verified
**Checkpoint:** 480bee6a
**Evidence:** conductor/tracks/20261214-editor-plugin-test-tree-actions/verification/phase-R1.md

- [x] **R1.T1: Fix CLI path globalization for Run File, Lint, Format, and Run Selected fallback (F1)** — covers: F1
- [x] **R1.T2: Read real suite manifest script paths when building the test tree and fix path-prefix normalization (F2, F5)** — covers: F2, F5
- [x] **R1.T3: Preserve the test tree during Lint/Format, render suite rollup counts, hide the Tree root, and avoid duplicate result parsing (F3, F4, F6, F7)** — covers: F3, F4, F6, F7
- [x] **R1.T4: Fix run-mode reset/cancel handling, update USER_GUIDE click-to-jump/Run Selected docs, and refresh unit test helper typing/docstring (F8, F9, F10)** — covers: F8, F9, F10
- [x] **R1.T5: Add or update E2E and unit tests for every review fix and run the configured verification** — covers: F1, F2, F3, F4, F5, F6, F7, F8, F9, F10
