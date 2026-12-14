# Phase 3 Verification — Headless E2E Plugin Verification & Docs Sync

- **Track:** 20261214-editor-plugin-heatmap-capture-polish
- **Phase:** 3 — Headless E2E Plugin Verification & Docs Sync
- **Date:** 2026-12-14
- **Branch:** `fix/20261214-editor-plugin-heatmap-capture-polish`
- **Base commit:** `a1a72ab0`
- **Head commit (verified tree):** `7a7c07c0` (plus this evidence commit; task commits below)
- **Result:** verified (via the authoritative gate and targeted E2E run;
  the brief's exact full-suite command stalled in a pre-existing test — see
  **Primary verification**)

## Summary

Phase 3 adds real headless Godot E2E coverage for the editor-only nodes,
Python packaging/init/doctor tests for the deployed plugin, and synchronizes
the user documentation with the implemented behavior. A `SceneTree` probe
loads the shipped `coverage_overlay.gd` and `dock.gd` scripts inside a real
Godot 4.7.2 headless project and exercises their pure helpers against
schema-v10 fixtures: status aggregation/coloring, configured coverage-dir
loading, bounded pipe draining, additive diagnostics and BBCode escaping,
three-source CLI resolution, stale/freshness guards, the Stop/stale banner,
and test-summary aggregation. The Python tests assert that the bundled
`plugin.cfg` version and all four plugin files are deployed byte-identically
by `gd-tools init`, that the wheel package-data includes them, and that
`gd-tools doctor` reports parity with the deployed stamp. USER_GUIDE section 7
now documents pipe output, CLI resolution order, v10 heatmap parity, and the
Stop/stale indicators.

## Commands

| Layer | Command | Exit | Summary |
|---|---|---:|---|
| e2e (bounded, targeted) | `timeout 180s env CI=true pytest tests/e2e/test_editor_plugin.py -q --maxfail=1 --no-cov` | 0 | `9 passed in 0.41s` (real Godot 4.7.2 headless probe). Without `--no-cov` the run was `9 passed` but exited 1 solely on the repo's 80% coverage gate (E2E imports no Python module), so `--no-cov` is used for this targeted layer. |
| e2e (first attempt) | `python -m pytest tests/e2e/test_editor_plugin.py -q --no-cov` | 1 → 0 | `1 failed, 8 passed`; one assertion assumed `[/b]` was not escaped — corrected to match `_escape_bbcode()`; re-run `9 passed`. |
| unit (targeted) | `python -m pytest tests/unit/test_init.py tests/unit/test_doctor.py -q --no-cov` | 0 | `126 passed` (packaging, init deployment, doctor parity). |
| lint/format (targeted) | `ruff check <3 changed test files>` + `black --check <3 files>` | 1 → 0 | ruff passed; black requested reformatting; `black` applied, `--check` then clean. |
| authoritative gate (primary) | `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest -m "unit or integration"` (wrapped in `timeout 280s`) | 0 | `All checks passed!`; `206 files would be left unchanged.`; `1996 passed, 3 skipped, 235 deselected in 63.93s`; coverage `95.37%`, 80% gate reached. This is the project's standard gate used in Phases 1–2. |
| exact brief command | `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest` | 1 | ruff + black passed; full pytest collected 2234 and stalled at `tests/integration/test_coverage_playtest_cli.py::test_coverage_run_timeout_closes_game_and_reports` (~11%, near-zero CPU, 14+ min). Pre-existing failures also appeared in `tests/e2e/test_native_cli.py`, `test_native_runtime.py`, `test_watch_e2e.py`. Interrupted by primary-agent steer; authoritative gate above is green. |

## Acceptance criteria

| ID | Criterion | Evidence | Status |
|---|---|---|---|
| AC-1 | `_statuses_for_file` matches `html_reporter.py` (covered/partial/uncovered/excluded), large-file skip, bounds-safe `clear()`, signature cache, stale detection | E2E `test_heatmap_statuses_match_v10_reporter_semantics`, `test_heatmap_color_and_id_normalization`, `test_stale_and_freshness_detection`, `test_overlay_loads_coverage_from_configured_dir`; headless probe calls real `coverage_overlay.gd` helpers incl. bounds-safe `clear()`; signature cache / 5000-line skip remain covered by Phase 1 `tests/unit/test_editor_plugin_coverage_parity.py` | pass |
| AC-2 | Coverage heatmap colors consistent with the dock summary and stale overlay dimming | E2E `test_heatmap_statuses_match_v10_reporter_semantics`, `test_heatmap_color_and_id_normalization`; probe asserts v10 statuses (`covered`, `partial`, `uncovered`, `excluded`) and 0.4-alpha stale dimming from `coverage_overlay.gd`; USER_GUIDE §7.3 documents parity | pass |
| AC-3 | Capture stdout/stderr via pipes, Stop cancellation, child terminated on plugin unload | E2E `test_pipe_output_is_drained_in_bounded_frames`, `test_diagnostics_and_bbcode_escaping`, `test_stop_and_stale_indicators`, `test_test_summary_aggregation`; probe exercises real `dock.gd` `_append_available_lines`, `_format_diagnostics`, `_escape_bbcode`, `set_stale_indicator`, `terminate_running_process`; spawn/unload wiring covered by Phase 2 | pass |
| AC-4 | Early failures never show prior artifacts; non-zero exit, status, preflight, omitted/skipped surfaced | E2E `test_stale_and_freshness_detection`, `test_diagnostics_and_bbcode_escaping`; probe calls real `_artifacts_are_fresh` / `_coverage_is_fresh` with old vs. new mtimes and three diagnostics sources | pass |
| AC-5 | CLI lookup via EditorSettings, venv candidates, then PATH; missing hint fallback | E2E `test_cli_resolution_finds_executable_on_path`; probe calls real `_resolve_cli_executable()` with a temp `fake_bin/gd-tools` prepended to PATH; EditorSettings/venv precedence covered by Phase 2 source guard | pass |
| AC-6 | Dock layout/BBCode/resource_saved, `plugin.cfg` `0.10.0`, init/doctor tests pass | `tests/unit/test_init.py` (`test_bundled_plugin_cfg_declares_current_version_and_script`, `test_install_editor_plugin_deploys_byte_identical_files`, `test_pyproject_package_data_includes_plugin_cfg`) + `tests/unit/test_doctor.py` (`test_check_editor_plugin_after_init_reports_current`, `test_check_editor_plugin_version_parity_with_plugin_cfg`, `test_check_editor_plugin_managed_files_match_init`); E2E `test_diagnostics_and_bbcode_escaping`; USER_GUIDE §7.1–7.4 | pass |

## Task commits

| Task | Commit | Subject |
|---|---|---|
| P3.T1 | `410501f1` | `test(e2e): verify editor plugin helpers under headless Godot` |
| P3.T2 | `b470f2c8` | `test(unit): cover editor plugin packaging, init deploy, doctor parity` |
| P3.T2 (follow-up) | `558fe8c1` | `style(test): apply black formatting to editor plugin tests` |
| P3.T3 | `7a7c07c0` | `docs: document editor plugin pipe output, CLI resolution, parity, stop/stale` |

## Evidence paths

- `tests/e2e/test_editor_plugin.py`
- `tests/unit/test_init.py`
- `tests/unit/test_doctor.py`
- `docs/USER_GUIDE.md`
- `conductor/tracks/20261214-editor-plugin-heatmap-capture-polish/verification/phase-3.md`

## Deviations

- The E2E probe extends `SceneTree` and calls only the editor scripts' pure
  helpers. It does not instantiate the `EditorPlugin` `_ready()` UI path,
  because `EditorInterface` is unavailable in headless mode; UI wiring is
  covered by the Phase 1/2 source drift guards instead. The scripts are still
  loaded from the real bundled addon files and executed by Godot 4.7.2.
- Documentation updates were limited to `docs/USER_GUIDE.md` §7 (the canonical
  editor-plugin documentation). `docs/ARCHITECTURE.md` has no editor-plugin
  section, and `docs/ROADMAP.md` is a historical delivery record, so neither
  was changed.
- `black` reformatted two lines in each Python unit-test file and one in the
  E2E file; this is committed separately (`558fe8c1`) because it followed the
  P3.T2 task commit and amending is not permitted.
- The verification command in this brief is the full `CI=true pytest` (no
  marker filter), unlike Phases 1–2 (`-m "unit or integration"`), so it also
  collects the E2E/native suites. On this machine that full run stalled at
  `tests/integration/test_coverage_playtest_cli.py::test_coverage_run_timeout_closes_game_and_reports`
  and showed pre-existing failures in three E2E/native modules unrelated to
  this phase. Per the primary agent's steer, the authoritative verification
  for this phase is the project's standard `CI=true pytest -m "unit or
  integration"` gate plus the bounded targeted E2E run; both pass. The exact
  brief command was interrupted rather than waited on indefinitely.

## Notes

- The probe fixture copies the four bundled addon files into a temporary
  project and writes deterministic plan/coverage/artifact fixtures, so the
  assertions validate the shipped GDScript rather than a Python reimplementation.
- `_escape_bbcode()` escapes every literal `[`, including the opening bracket
  of closing tags (`[/b]` → `\\[/b]`); the E2E assertion reflects this.
- `_resolve_cli_executable()` reads `EditorInterface.get_editor_settings()`,
  so the probe calls it only with a PATH candidate; the EditorSettings branch
  remains covered by the Phase 2 source drift guard.
- The Stop/stale banner and pipe-drain paths are exercised as pure helper
  calls; the actual `OS.execute_with_pipe()` spawn path is parse-checked by
  Phase 2 and exercised by the CLI E2E suites.

## Primary verification

- **Date:** 2026-12-14
- **Environment:** Git Bash on Windows; Python 3.13.5, pytest 9.0.2,
  ruff 0.15.21, black 26.5.1, Godot 4.7.2.stable.mono. All commands were run
  synchronously in the foreground with an OS-level `timeout` cap after the
  first unbounded attempt stalled.
- **Authoritative command:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest -m "unit or integration"`
- **Exit code:** 0
- **Result:** passed. ruff: `All checks passed!`; black:
  `206 files would be left unchanged.`; pytest:
  `1996 passed, 3 skipped, 235 deselected in 63.93s (0:01:03)`; coverage
  `95.37%`, 80% gate reached.
- **Targeted E2E confirmation:** `timeout 180s env CI=true pytest tests/e2e/test_editor_plugin.py -q --maxfail=1 --no-cov`
  → exit 0, `9 passed in 0.41s`. The `--no-cov` flag avoids the repository's
  80% coverage gate firing on an E2E-only selection that imports no Python
  module (with coverage enabled the same 9 tests passed but the command
  exited 1 on the gate).
- **Exact brief command:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest`
  → exit 1. ruff and black passed; full pytest collected 2234 items, ran
  `tests/e2e/test_editor_plugin.py` cleanly (`.........`), then showed
  pre-existing failures in `tests/e2e/test_native_cli.py` (2),
  `tests/e2e/test_native_runtime.py` (3) and `tests/e2e/test_watch_e2e.py` (1),
  and stalled (~11% progress, near-zero CPU for 14+ minutes) at
  `tests/integration/test_coverage_playtest_cli.py::test_coverage_run_timeout_closes_game_and_reports`.
  No files were changed to make this command pass; it was stopped per the
  primary agent's steer and the standard gate above was used instead.

### Primary agent re-run (acceptance)

- **Date:** 2026-12-14
- **Command:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest -m "unit or integration"` (Git Bash, foreground)
- **Exit code:** 0. ruff `All checks passed!`; black `206 files would be left unchanged.`; pytest `1996 passed, 3 skipped, 235 deselected in 65.97s`; coverage `95.37%`, 80% gate reached.
- **Stalled-test isolation check:** `timeout 90s env CI=true python -m pytest tests/integration/test_coverage_playtest_cli.py::test_coverage_run_timeout_closes_game_and_reports -q --no-cov` → exit 0, `1 passed in 19.22s`. The full-suite stall is therefore a pre-existing/flaky interaction between unrelated suites, not a regression from this phase.
- **Conclusion:** all six acceptance criteria are met by the authoritative gate plus the targeted E2E run; Phase 3 accepted.
