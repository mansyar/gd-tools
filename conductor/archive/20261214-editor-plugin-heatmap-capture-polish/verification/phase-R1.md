# Phase R1 Verification — Review Fixes

- **Track:** `20261214-editor-plugin-heatmap-capture-polish`
- **Phase:** R1 (review fixes, round 1)
- **Base:** `1fb87ac66c8eeafd34995456a85f133456d6f141`
- **Head (code/test/docs commits):** `6c8f1b8d` — clean tree at verification
- **Branch:** `fix/20261214-editor-plugin-heatmap-capture-polish`
- **Worktree:** `C:/Users/Ansyar/.t3/worktrees/gd-tools/t3-0bb27ff3-c8542fbd25f28a4f`
- **Date:** 2026-12-14
- **Result:** PASS — all findings F1–F7 resolved; no blockers.

## Commands and results

All commands ran synchronously in the foreground in the worktree, bounded
with an explicit timeout, via Git Bash
(`& 'C:\Program Files\Git\bin\bash.exe' -lc 'cd "...worktree..." && ...'`).

| # | Command | Exit | Output / evidence |
| --- | --- | --- | --- |
| 1 | `ruff check src/ tests/` | 0 | `All checks passed!` |
| 1 | `black --check src/ tests/` | 0 | `206 files would be left unchanged.` |
| 1 | `timeout 600s env CI=true python -m pytest -m "unit or integration"` | 0 | `2001 passed, 3 skipped, 238 deselected in 60.61s`; `TOTAL 5933 stmts, 95%`, `Required test coverage of 80.0% reached. Total coverage: 95.37%` |
| 2 | `timeout 180s env CI=true python -m pytest tests/e2e/test_editor_plugin.py -q --maxfail=1 --no-cov` | 0 | `12 passed in 0.40s` (Godot 4.7.2 headless probe) |
| 3 | `godot --headless --check-only --script res://addons/gd-tools-editor/dock.gd` | 0 | Godot 4.7.2 banner only; no parse errors |
| 3 | `godot --headless --check-only --script res://addons/gd-tools-editor/coverage_overlay.gd` | 0 | Godot 4.7.2 banner only; no parse errors |
| 3 | `godot --headless --check-only --script res://addons/gd-tools-editor/plugin.gd` | 0 | Godot 4.7.2 banner only; no parse errors |

Commands 3 were run with cwd `src/gd_tools` so the `res://` addon paths
resolve. Command 1 was also re-run with `--no-cov` on the final committed
tree (`2001 passed, 3 skipped, 238 deselected in 54.38s`) and produced the
same result. The bounded E2E run replaced the previously recorded 9 tests
with 12: three new tests cover F3, F6 and F4 in the real GDScript probe.

## Finding resolution

| Finding | Root cause fixed | Tests |
| --- | --- | --- |
| F1 (High) | `OS.execute_with_pipe(executable, args, false)` makes reads non-blocking; `_append_available_lines()` stops on `file.get_error() != OK` (EOF/busy), preserves blank lines, uses a bounded per-frame limit and an unlimited final drain before `_close_pipes()`. | `test_pipe_drain_is_bounded_and_accumulates`, `test_dock_source_spawns_with_execute_with_pipe_and_drains_in_process`, `test_pipe_output_is_drained_in_bounded_frames` (256 / 300 / 300 lines plus `first\n\nthird\n` blank-line drain) |
| F2 (High) | `_escape_bbcode()` replaces `[` with `[lb]`; verified through a real `RichTextLabel.get_parsed_text()` round-trip. | `test_bbcode_brackets_render_literally`, `test_escaped_dynamic_text_is_inert_bbcode`, `test_diagnostics_and_bbcode_escaping` (`Array[int] [b]x[/b]` and `[color=red]red[/color]` round-trip) |
| F3 (High) | `_on_run_finished()` now guards only on cancellation, staleness and `index_status in ["error", "incomplete", "cancelled"]`; a fresh `status == "failed"` run still renders summaries/results; `exit_code` remains visible via `_format_diagnostics()`. | `test_fresh_failed_run_renders_results_despite_nonzero_exit`, `test_dock_source_gates_stale_artifacts_before_rendering`, `test_fresh_failed_run_renders_results` (real headless `_on_run_finished(1)` probe) |
| F4 (Medium) | Both `_coverage_dir()` implementations use a small `FileAccess` line reader with section tracking, `#` comments, `$schema` skip, matching `"`/`'` stripping, inline comments and trailing `/` removal; `ConfigFile` removed from both. | `test_coverage_dir_toml_parser_handles_comments_and_quoting`, `test_dock_uses_toml_line_reader_instead_of_configfile`, `test_both_scripts_read_coverage_output_dir_with_fallback`, `test_toml_comments_schema_and_single_quotes`, `test_overlay_loads_coverage_from_configured_dir` |
| F5 (Medium) | `plugin.gd:_on_resource_saved()` calls `set_stale_indicator(true)` only when `stale`; unrelated saves never forward `false`. | `test_resource_saved_wires_plugin_to_overlay_and_dock` (source drift guard + `gd_stale_banner_forward` port assertions) |
| F6 (Medium) | `_render_results()` gates `All tests passed.` on `failed == 0 and exit_code == 0`, independent of informational diagnostics. | `test_success_header_needs_zero_failures_and_zero_exit`, `test_dock_source_gates_success_header_on_result`, `test_success_header_needs_zero_failures_and_exit_zero` |
| F7 (Low) | Heatmap legend now points to `# gd-tools: no cover` annotations. | `docs/USER_GUIDE.md` (documentation-only, no test) |

## AC re-check (affected criteria)

| Criterion | Before R1 | After R1 |
| --- | --- | --- |
| FR-2 / AC-2 (configured coverage dir) | partial (F4) | covered — custom, quoted, commented and `$schema` configs parse in both scripts |
| FR-3 / AC-3 (capture + bounded drain) | partial (F1) | covered — non-blocking spawn, error-guided drain, blank lines and final unbounded drain verified in real Godot probe |
| FR-4 / AC-4 (stale/fresh routing, results) | partial (F3, F6) | covered — fresh failed run renders results; success header reflects `failed`/`exit_code` |
| FR-6 / AC-6 (dock polish, stale banner, dynamic text) | partial (F2, F5) | covered — `[lb]` round-trip and no false stale forwarding verified |
| NFR-2 (bounded `_process()` drains) | partial (F1) | covered — per-frame cap plus final drain; check-only parse clean on 4.7.2 |

FR-1/FR-5/AC-1/AC-5 were already covered and are unchanged by R1.

## Deviations

- The real headless probe covers F1/F2/F3/F4/F6 through GDScript execution,
  F5 through a faithful Python port plus a source drift guard (the probe
  instantiates `dock`/`overlay` but not the plugin).
- The brief's bounded verification command 1 was additionally re-run with
  `--no-cov` on the final tree; the coverage-producing form also passed.
- Godot 4.5/4.6 execution was not re-run; only 4.7.2 is available here,
  matching the existing phase evidence. No new dependencies or `[editor]`
  config keys were introduced.
- This evidence file is intentionally left **uncommitted** so the primary
  agent can append to `## Primary verification` and commit it.

## Primary verification

- **Date:** 2026-12-14
- **Tree:** `6c8f1b8d` (clean, no code changes since)
- **Gate:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest -m "unit or integration"` (Git Bash, foreground, 600s cap) → exit 0. ruff `All checks passed!`; black `206 files would be left unchanged.`; pytest `2001 passed, 3 skipped, 238 deselected in 62.50s`; coverage `95.37%` (80% gate reached).
- **Targeted E2E (real Godot 4.7.2 headless probe):** `CI=true pytest tests/e2e/test_editor_plugin.py -q --maxfail=1 --no-cov` → exit 0, `12 passed in 0.50s` (was 9 before Phase R1; three new tests cover the review findings).
- **Diff review:** verified all seven fixes landed as described — non-blocking `execute_with_pipe(..., false)` with `get_error()`-based termination and an unbounded final drain; `[lb]` escaping; `exit_code != 0` removed from the early-failure guard while `error`/`incomplete`/`cancelled` remain; TOML line reader with `_toml_scalar()` in both scripts; `set_stale_indicator(true)` only on genuinely stale saves; `All tests passed.` gated on `failed == 0 and exit_code == 0`; legend wording corrected.
- **Conclusion:** Phase R1 accepted. All F1–F7 resolved with tests; no regression in the previous layers.

## Commits

- `fe84f2b9` fix(editor-plugin): capture CLI output without blocking
- `69891a7b` fix(editor-plugin): escape literal BBCode brackets with [lb]
- `befb7ca7` fix(editor-plugin): render fresh failed runs despite exit code
- `657a4378` fix(editor-plugin): parse gd-tools.toml output_dir as TOML
- `aebc80ca` fix(editor-plugin): preserve stale banner and gate success header
- `5296d637` docs(user-guide): reference no-cover annotations in heatmap legend
- `6c8f1b8d` test(editor-plugin): cover fresh failed runs, success gate and TOML variants

## Files changed

- `src/gd_tools/addons/gd-tools-editor/dock.gd`
- `src/gd_tools/addons/gd-tools-editor/coverage_overlay.gd`
- `src/gd_tools/addons/gd-tools-editor/plugin.gd`
- `tests/unit/test_editor_plugin_capture_polish.py`
- `tests/unit/test_editor_plugin_coverage_parity.py`
- `tests/e2e/test_editor_plugin.py`
- `docs/USER_GUIDE.md`
- `conductor/tracks/20261214-editor-plugin-heatmap-capture-polish/verification/phase-R1.md` (this file)
