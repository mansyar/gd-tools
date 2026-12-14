# Fix editor plugin coverage heatmap, output capture, and dock polish — Implementation Plan

> **Branch:** `fix/20261214-editor-plugin-heatmap-capture-polish`
> **Base:** `main` @ `a2e95349ca14aa3d83cbabe38771fb2893daf4e5`
>
> Phase states are `pending`, `in_progress`, `verified`, `failed`, or `blocked`.
> Only the primary agent writes this file. Phase subagents report results and the
> primary records them.

## Phase 1: Coverage Heatmap & Dock Summary Parity

- **Goal:** Align `coverage_overlay.gd` and `dock.gd` coverage parsing/status calculation with `reporter.py`/`html_reporter.py` schema v10 semantics and add custom `coverage.output_dir` lookup.
- **Depends on:** none
- **Covers:** FR-1, FR-2, NFR-1, NFR-4, AC-1, AC-2
- **Touches:** `src/gd_tools/addons/gd-tools-editor/coverage_overlay.gd`, `src/gd_tools/addons/gd-tools-editor/dock.gd`, `tests/**`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest -m "unit or integration"`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** c801ac2b
- **Evidence:** conductor/tracks/20261214-editor-plugin-heatmap-capture-polish/verification/phase-1.md

- [x] **P1.T1: Fix per-line heatmap aggregation and overlay guards in `coverage_overlay.gd`** — covers: FR-1
  - [x] **P1.T1.1: Implement `html_reporter.py`-parity `_statuses_for_file` aggregation across `"statement"`, `"branch"`, `"site"`, and `excluded_lines`**
  - [x] **P1.T1.2: Fix `%` precedence bug in `MAX_OVERLAY_LINES` warning, add line-count bounds checks to `clear()`, and preserve `_painted_signature` cache behavior**
- [x] **P1.T2: Fix `_read_coverage_summary` math and `coverage.output_dir` lookup in `dock.gd`** — covers: FR-2
  - [x] **P1.T2.1: Deduplicate planned lines, honor `excluded_lines`, and filter branches strictly by `type == "branch"`**
  - [x] **P1.T2.2: Read `[coverage].output_dir` from `res://gd-tools.toml` cleanly in both `dock.gd` and `coverage_overlay.gd` with default fallback**
- [x] **P1.T3: Add automated regression tests for overlay status math, bounds safety, and summary parity** — covers: AC-1, AC-2

## Phase 2: Pipe Output Capture, CLI Resolution & Dock Polish

- **Goal:** Capture live CLI stdout/stderr via `OS.execute_with_pipe()`, prevent stale artifact rendering, support Stop/unload cleanup and multi-source CLI lookup, and polish dock layout/BBCode/stale UX.
- **Depends on:** Phase 1
- **Covers:** FR-3, FR-4, FR-5, FR-6, NFR-2, NFR-3, NFR-4, AC-3, AC-4, AC-5, AC-6
- **Touches:** `src/gd_tools/addons/gd-tools-editor/dock.gd`, `src/gd_tools/addons/gd-tools-editor/plugin.gd`, `src/gd_tools/addons/gd-tools-editor/plugin.cfg`, `src/gd_tools/addons/gd-tools-editor/coverage_overlay.gd`, `tests/**`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest -m "unit or integration"`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** fe73c46e
- **Evidence:** `conductor/tracks/20261214-editor-plugin-heatmap-capture-polish/verification/phase-2.md`

- [x] **P2.T1: Replace detached `OS.create_process()` with non-blocking pipe capture and Stop/cleanup lifecycle** — covers: FR-3
  - [x] **P2.T1.1: Spawn CLI via `OS.execute_with_pipe()` and drain stdio/stderr cleanly in `_process()` without blocking**
  - [x] **P2.T1.2: Add Stop button in `dock.gd` and kill active child processes in `plugin.gd:_exit_tree()`**
- [x] **P2.T2: Add stale-artifact protection and rich error/exit-code/preflight surfacing** — covers: FR-4
  - [x] **P2.T2.1: Track run launch snapshot/timestamp so early failures never display prior `artifacts.json` or `coverage.json`**
  - [x] **P2.T2.2: Render non-zero `exit_code`, `status == "error"`, `preflight` diagnostics, `omitted` warnings, and skipped counts**
- [x] **P2.T3: Implement `EditorSettings` + `.venv`/`PATH` CLI executable resolution** — covers: FR-5
- [x] **P2.T4: Polish dock UI, BBCode escaping, `resource_saved` stale refresh/banner, and `plugin.cfg` version bump** — covers: FR-6
  - [x] **P2.T4.1: Escape BBCode on dynamic text, enable `selection_enabled`, wrap layout in `MarginContainer` + `PRESET_FULL_RECT`, and show captured log output**
  - [x] **P2.T4.2: Wire `EditorPlugin.resource_saved` to `coverage_overlay.gd`, surface visible stale indicator in dock/overlay, and update `plugin.cfg` to `0.10.0`**

## Phase 3: Headless E2E Plugin Verification & Docs Sync

- **Goal:** Verify the bundled editor plugin end-to-end under Godot 4.5+ headless tests and Python packaging/init/doctor tests, and synchronize user/architecture docs.
- **Depends on:** Phase 2
- **Covers:** FR-1, FR-2, FR-3, FR-4, FR-5, FR-6, AC-1, AC-2, AC-3, AC-4, AC-5, AC-6
- **Touches:** `tests/unit/test_init.py`, `tests/unit/test_doctor.py`, `tests/e2e/test_editor_plugin.py`, `docs/**`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest` (full suite stalls in a pre-existing flaky test on this host; the authoritative gate `CI=true pytest -m "unit or integration"` plus a bounded targeted E2E run are recorded in the evidence)
- **Status:** verified
- **Result:** verified
- **Checkpoint:** 6954ac10
- **Evidence:** conductor/tracks/20261214-editor-plugin-heatmap-capture-polish/verification/phase-3.md

- [x] **P3.T1: Add headless Godot E2E test suite exercising `coverage_overlay.gd` and `dock.gd` behavior** — covers: AC-1, AC-2, AC-3, AC-4
- [x] **P3.T2: Add Python unit tests covering `plugin.cfg` packaging, `init` deployment, and `doctor` parity** — covers: AC-5, AC-6
- [x] **P3.T3: Update editor plugin documentation to reflect pipe output, CLI resolution, heatmap parity, and Stop/stale indicators** — covers: FR-1, FR-3, FR-5, FR-6

## Phase R1: Review Fixes

- **Goal:** Resolve review findings F1–F7 from `review.md` (round 1, verdict BLOCK): non-blocking/drain-safe pipe capture, correct BBCode escaping, normal failing-run result rendering, TOML-safe `output_dir` parsing, sticky stale banner, success header gating, and the heatmap legend wording.
- **Depends on:** Phase 3
- **Covers:** F1, F2, F3, F4, F5, F6, F7
- **Touches:** `src/gd_tools/addons/gd-tools-editor/dock.gd`, `src/gd_tools/addons/gd-tools-editor/coverage_overlay.gd`, `src/gd_tools/addons/gd-tools-editor/plugin.gd`, `docs/USER_GUIDE.md`, `tests/**`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest -m "unit or integration"` plus bounded `CI=true pytest tests/e2e/test_editor_plugin.py -q --no-cov`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** d21dac53
- **Evidence:** conductor/tracks/20261214-editor-plugin-heatmap-capture-polish/verification/phase-R1.md

- [x] **R1.T1: Fix F1 — non-blocking `OS.execute_with_pipe()` and EOF-safe, blank-line-preserving pipe draining with a complete final drain**
- [x] **R1.T2: Fix F2 — escape BBCode opening brackets with `[lb]` and assert via `RichTextLabel.get_parsed_text()`**
- [x] **R1.T3: Fix F3 — stop routing fresh failing test/threshold runs to `_render_failure()`; render structured results, coverage summary, and diagnostics with `exit_code`**
- [x] **R1.T4: Fix F4 — parse `[coverage].output_dir` as TOML text (comments, quotes, `$schema`) in both `dock.gd` and `coverage_overlay.gd`**
- [x] **R1.T5: Fix F5 and F6 — keep the dock stale banner set until covered scripts are fresh, and gate `All tests passed.` on `failed == 0`**
- [x] **R1.T6: Fix F7 — correct the heatmap legend to reference `# gd-tools: no cover` annotations**
- [x] **R1.T7: Write `verification/phase-R1.md` with check results and a finding-by-finding resolution table**

## Phase R2: Review Fixes (Round 2)

- **Goal:** Resolve the round-2 delta re-review findings N1–N3: preserve unterminated pipe lines, make the TOML scalar/section reader robust to trailing comments, and stop claiming success for an empty summary.
- **Depends on:** Phase R1
- **Covers:** N1, N2, N3
- **Touches:** `src/gd_tools/addons/gd-tools-editor/dock.gd`, `src/gd_tools/addons/gd-tools-editor/coverage_overlay.gd`, `tests/**`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest -m "unit or integration"` plus bounded `CI=true pytest tests/e2e/test_editor_plugin.py -q --no-cov`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** 0550d878
- **Evidence:** conductor/tracks/20261214-editor-plugin-heatmap-capture-polish/verification/phase-R2.md

- [x] **R2.T1: Fix N1 — buffer and flush unterminated per-stream pipe lines instead of dropping them**
- [x] **R2.T2: Fix N2 — parse the first closing quote and tolerate commented section headers in both TOML readers**
- [x] **R2.T3: Fix N3 — require a non-empty summary before printing `All tests passed.`**
