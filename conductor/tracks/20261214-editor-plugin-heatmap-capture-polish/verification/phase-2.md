# Phase 2 Verification — Output Capture, CLI Resolution & Dock Polish

- **Track:** 20261214-editor-plugin-heatmap-capture-polish
- **Phase:** 2 — Pipe Output Capture, CLI Resolution & Dock Polish
- **Date:** 2026-12-14
- **Branch:** `fix/20261214-editor-plugin-heatmap-capture-polish`
- **Base commit:** `55fe3218`
- **Head commit (verified tree):** `0f6bb01a` (task commits below; this evidence file is left uncommitted for the primary state commit)
- **Result:** verified

## Summary

`dock.gd` now spawns the CLI with `OS.execute_with_pipe()` and drains stdout
and stderr from `_process()` under a bounded per-frame line budget, with a
Stop button and `terminate_running_process()` for plugin unload. A launch-time
snapshot gates artifact/coverage rendering so early failures never show a
previous run's data, and non-zero exits, `status == "error"`, preflight
results, omissions and fail-fast skips are rendered alongside the captured
log. The CLI is resolved from the `gd_tools/cli_path` EditorSetting, project
`.venv`/`venv` candidates, then `PATH`, with a zero-config install hint. The
dock is wrapped in a full-rect `MarginContainer`, has selectable output and
escaped BBCode, forwards `resource_saved` to stale-aware overlay/dock state,
and `plugin.cfg` is bumped to `0.10.0`.

## Commands

| Layer | Command | Exit | Summary |
|---|---|---:|---|
| lint | `ruff check src/ tests/` | 0 | `All checks passed!` |
| format | `black --check src/ tests/` | 0 | `205 files would be left unchanged.` |
| tests | `CI=true pytest -m "unit or integration"` | 0 | `1990 passed, 3 skipped, 226 deselected in 62.00s`; coverage `95.37%`, 80% gate reached. |
| primary (combined) | `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest -m "unit or integration"` | 0 | All three layers passed on the first attempt; no retries needed. |
| unit (targeted) | `pytest tests/unit/test_editor_plugin_capture_polish.py -q --no-cov` (`CI=true`) | 0 | `15 passed` (after implementation; `7 failed, 8 passed` before, confirming the tests were effective). |
| parse (auxiliary) | `godot --headless --path <project> --check-only --script <each edited .gd>` | 0 | No parse errors in `dock.gd`, `plugin.gd` or `coverage_overlay.gd` (Godot `4.7.2.stable.mono`). |

The verification command was run exactly as written, synchronously in the
foreground from the repository root via Git Bash (which understands the POSIX
`CI=true` prefix). It exited 0 on the first attempt; no source or test was
modified to make it pass.

## Acceptance criteria

| ID | Criterion | Evidence | Status |
|---|---|---|---|
| AC-3 | Non-blocking `OS.execute_with_pipe()` capture; Stop button; child killed on plugin unload | `test_pipe_drain_is_bounded_and_accumulates`, `test_dock_source_spawns_with_execute_with_pipe_and_drains_in_process`, `test_stop_button_and_unload_cleanup_are_wired`; `dock.gd` `_process()` → `_drain_pipes()` → `_append_available_lines()` with `MAX_LINES_PER_FRAME`, `_on_stop_pressed()`, `terminate_running_process()`; `plugin.gd:_exit_tree()` calls it; Godot `--check-only` clean | pass |
| AC-4 | Early failures never render prior `artifacts.json`/`coverage.json`; non-zero exit, `status == "error"`, preflight, `omitted` and skipped counts surfaced | `test_stale_artifact_guard_rejects_prior_run_data`, `test_diagnostics_cover_exit_error_preflight_omitted_and_skipped`, `test_dock_source_gates_stale_artifacts_before_rendering`; `dock.gd` `_snapshot_launch()`, `_artifacts_are_fresh()`, `_coverage_is_fresh()`, `_format_diagnostics()`, `_render_failure()`; full suite exit 0 | pass |
| AC-5 | CLI resolved from `EditorSettings`, project `.venv`, then `PATH`; zero-config fallback | `test_cli_resolution_precedence`, `test_dock_source_resolves_cli_from_three_sources`; `dock.gd` `_resolve_cli_executable()` → `_find_on_path()` with `OS.get_environment("PATH")`, `MISSING_CLI_MESSAGE` when nothing resolves; Godot `--check-only` clean | pass |
| AC-6 | BBCode escaping, selectable RichTextLabel, `MarginContainer` + `PRESET_FULL_RECT`, `resource_saved` stale banner, `plugin.cfg` `0.10.0` | `test_escaped_dynamic_text_is_inert_bbcode` (parametrized), `test_dock_source_has_polished_layout_and_selectable_output`, `test_resource_saved_wires_plugin_to_overlay_and_dock`, `test_plugin_cfg_version_matches_project_version`; `dock.gd` `_escape_bbcode()`/`set_stale_indicator()`, `coverage_overlay.gd` `on_resource_saved()`/`is_stale_for_resource()`, `plugin.gd:_on_resource_saved()` | pass |

## Task commits

| Task | Commit | Subject |
|---|---|---|
| P2.T1–P2.T4 (tests, test-first) | `41d461a8` | `test(editor-plugin): add pipe capture and dock polish regression tests` |
| P2.T1–P2.T4 (implementation) | `0f6bb01a` | `fix(editor-plugin): capture CLI output, guard stale artifacts and polish dock` |

## Evidence paths

- `src/gd_tools/addons/gd-tools-editor/dock.gd`
- `src/gd_tools/addons/gd-tools-editor/plugin.gd`
- `src/gd_tools/addons/gd-tools-editor/coverage_overlay.gd`
- `src/gd_tools/addons/gd-tools-editor/plugin.cfg`
- `tests/unit/test_editor_plugin_capture_polish.py`
- `conductor/tracks/20261214-editor-plugin-heatmap-capture-polish/verification/phase-2.md`

## Deviations

- Godot `4.7.2` removed/renamed APIs used by the original design:
  `EditorSettings.get_setting()` now takes only the setting name (guarded by
  `has_setting()`), `OS.find_executable()` no longer exists (replaced by a
  `PATH` scan via `OS.get_environment("PATH")` with Windows extension
  probing), and `String.trim_quotes()` is unavailable (replaced by
  `replace('"', "")`). All changes stayed inside `dock.gd`.
- Phase 1 helpers (`_read_coverage_summary`, `_coverage_dir`, `_json_id_key`,
  `_load_json`, `clear()` bounds guard, parenthesized `%` formatting and the
  v10 branch-point check) were preserved verbatim through the dock rewrite.
- The new tests are Python `unit` tests: faithful ports of the pure GDScript
  helpers plus source drift guards, matching Phase 1. Real headless Godot
  execution of the editor-only nodes is Phase 3 scope; here the three edited
  scripts were only parse-checked.
- This evidence file is intentionally left uncommitted so the primary agent's
  re-verification and state commit can own its final form.

## Notes

- `_escape_bbcode()` escapes literal `[` only: `]` is already inert outside a
  tag in `RichTextLabel`, while escaping every `[` prevents injected tags such
  as `Array[int]` or `[[b]]`. The log label has `bbcode_enabled = false`, so
  raw CLI output is displayed verbatim without escaping.
- Freshness uses the artifact directory's `run_id` path together with mtimes:
  a new run directory is always fresh, while a rewritten index/coverage file
  in the same directory is detected via a strictly newer mtime.
- `_render_failure()` bypasses both `_read_test_summary()` and
  `_read_coverage_summary()` entirely, so a cancelled or failed run can never
  surface older artifacts. The captured log is still shown for diagnosis.
- The CLI is always invoked with an argument array (`PackedStringArray`) via
  `OS.execute_with_pipe()`; no shell-string concatenation is used (NFR-3).
- `--project <absolute path>` is injected ahead of the caller's arguments, so
  existing `gd-tools test [--coverage]` CLI semantics are unchanged.

## Primary verification

- **Command (re-run by primary agent):** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest -m "unit or integration"`
- **Date:** 2026-12-14
- **Exit code:** 0
- **Result:** passed. ruff: `All checks passed!`; black: `205 files would be left unchanged.`; pytest: `1990 passed, 3 skipped, 226 deselected in 61.91s`; coverage `95.37%`, 80% gate reached.
- Re-run synchronously in the foreground from the repository root via Git Bash
  (POSIX `CI=true` prefix). No source or test files changed; this section is the
  only artifact appended by the primary agent.
