# Phase 2 Verification — Editor Plugin Test Tree Actions

- **Track:** 20261214-editor-plugin-test-tree-actions
- **Phase:** 2 — Run File / Run Selected / Lint / Format dock actions
- **Date:** 2026-12-15
- **Branch:** `t3/editor-plugin-test-tree-actions`
- **Phase base:** `54f33c74`
- **Result:** ✅ VERIFIED

## Commands

| Layer | Command | Exit | Summary |
|---|---|---|---|
| Lint | `ruff check src/ tests/` | 0 | All checks passed |
| Format | `black --check src/ tests/` | 0 | 210 files unchanged (after formatting 2 changed files) |
| E2E + Unit | `CI=true pytest tests/e2e/test_editor_plugin.py tests/unit/test_editor_plugin_capture_polish.py tests/unit/test_editor_plugin_coverage_parity.py --no-cov` | 0 | 76 passed in 1.18s |

> PowerShell execution note: `CI=true <cmd>` shell-prefix syntax is not supported by pwsh; the verification was run as `$env:CI = 'true'; pytest ... --no-cov`. This is a shell adaptation only — same env var, same test selection, no behavior change. The `&&`-chained command from the brief was therefore executed as two foreground steps (`ruff check src/ tests/ && black --check src/ tests/`, then the pytest invocation with the env var set) and both exited 0. No blocking, no escalation.

## What changed

- `src/gd_tools/addons/gd-tools-editor/dock.gd`
  - Added `RUN_MODE_TEST` / `RUN_MODE_LINT` / `RUN_MODE_FORMAT` constants and `_run_mode` state; `_start_cli(arguments, mode = RUN_MODE_TEST)` records the mode on launch.
  - Added four actions to the toolbar: **Run File**, **Run Selected**, **Lint**, **Format**, with `RunFileButton` / `RunSelectedButton` / `LintButton` / `FormatButton` node names.
  - Run File scopes a test run to the active script via the positional CLI path (`_build_test_file_arguments`), guarded by `_is_test_script` so a non-test script is a no-op.
  - Run Selected uses `_selected_tree_data()` on the tree selection and emits `test --suite <name>` for a suite row, `test --test <name>` for a test row, and a path fallback (`_build_selected_arguments`).
  - Lint is path-scoped (`lint [path]`); Format is non-destructive by default (`format --check [path]`, never `--diff`).
  - `_on_run_finished` branches on `_run_mode` before any freshness/artifact work via `_render_non_test_finished`; lint/format completion therefore cannot emit a false "No test artifacts found" failure or populate a stale test tree. Mode resets to test after completion.
  - `_set_buttons_disabled` locks all six launch actions together; Stop is deliberately excluded so a run can still be cancelled.
  - `_report_no_action` gives a graceful status/results message when no script is open or no tree row is selected — no CLI launch.
- `tests/e2e/test_editor_plugin.py`
  - Extended `PROBE_GDSCRIPT` (headless Godot) with 27 new probe keys covering argument builders, selection metadata, lock/unlock, no-op paths, non-test completion text and artifact-independence, plus non-test finish status/results and mode reset.
  - Added four `@pytest.mark.slow` E2E tests reading those keys.
- `tests/unit/test_editor_plugin_capture_polish.py`
  - Added faithful Python ports of the new pure GDScript helpers and parametrized tests, plus source-token guard tests for the new dock symbols, the six-button lock (excluding Stop), the non-test branch and the non-destructive `--check` default.
- `tests/unit/test_editor_plugin_coverage_parity.py` — unchanged regression guard, still passing.

## Acceptance criteria

| ID | Criterion | Evidence | Status |
|---|---|---|---|
| FR-3 | Run File and Run Selected dock actions | `_build_test_file_arguments`, `_build_selected_arguments`, `_selected_tree_data`, `_is_test_script`, `_on_run_file_pressed`, `_on_run_selected_pressed`; E2E path/suite/test/fallback/no-op assertions + unit ports | PASS |
| FR-4 | Lint dock action | `_build_lint_arguments`, `_on_lint_pressed`; E2E `lint_args` / `lint_args_project` assertions + unit port | PASS |
| FR-5 | Format dock action | `_build_format_arguments` with `--check`, `_on_format_pressed`; E2E `format_args` / `format_args_project` assertions + unit port | PASS |
| NFR-1 | All launch actions lock together while a run is active; Stop stays available | `_set_buttons_disabled` (six buttons, no `_stop_button`); E2E `buttons_busy` / `stop_stays_enabled_busy` / `buttons_idle` | PASS |
| NFR-2 | Non-test completion never consults test artifacts | `_render_non_test_finished`, `_non_test_status_text`, `_non_test_result_text`, `_run_mode` branch before freshness; E2E `non_test_*` keys incl. `non_test_no_artifact_alarm` and `non_test_mode_reset`; unit source guard forbids artifact/tree symbols in the non-test body | PASS |
| AC-3 | Run Selected selector is path-independent and degrades to a path fallback | E2E suite/test/path/empty cases + `selected_tree_data` / `selected_tree_args`; parametrized `gd_build_selected_arguments` port tests | PASS |
| AC-4 | Lint/Format finish reports success or issues without an artifact false alarm | E2E `non_test_status_ok/fail`, `non_test_result_ok/fail`, `non_test_finish_status/results`, `non_test_no_artifact_alarm`; unit `gd_non_test_*` text tests | PASS |

## Evidence paths

- `src/gd_tools/addons/gd-tools-editor/dock.gd` (mode state, four actions, builders, non-test completion, shared lock)
- `tests/e2e/test_editor_plugin.py` (`PROBE_GDSCRIPT` additions + four new tests)
- `tests/unit/test_editor_plugin_capture_polish.py` (ports + Phase 2 source guards)
- `tests/unit/test_editor_plugin_coverage_parity.py` (regression, unchanged)

## Deviations

- PowerShell shell-prefix adaptation for `CI=true` (see command note above). Shell-only; no product behavior changed.
- `black --check` initially failed on the two edited test files; `black` was applied to those two files, after which the full check passed. No source behavior changed.
- Design choices (recorded, not deviations): Run File scopes by positional path; Run Selected uses `--suite` / `--test` with path fallback; Format defaults to non-destructive `format --check`. All match the brief's documented assumptions.
- No files outside the Phase 2 Touches were modified except this evidence file. No product/design decision was required; no blockers.

## Notes

- Headless Godot binary: `C:\Godot\godot.exe` (4.7.2 stable mono). Python 3.13.5, pytest 9.0.2.
- Callbacks touching `EditorInterface` are exercised only through the pure builders and the headless-safe no-op paths; no button press or real `_start_cli` spawn is performed by the probe.
- The E2E probe disables Stop in earlier `_on_run_finished` cases, so the lock test explicitly re-enables Stop before `_set_buttons_disabled(true)` to prove the lock leaves it enabled.
- Verification was run synchronously in the foreground and fully completed; no backgrounded work remains.

## Primary verification

- **Date:** 2026-12-15
- **Checkpoint:** `a5f91923`
- **Targeted verification:** `ruff check src/ tests/` exit 0; `black --check src/ tests/` exit 0; `CI=true pytest tests/e2e/test_editor_plugin.py tests/unit/test_editor_plugin_capture_polish.py tests/unit/test_editor_plugin_coverage_parity.py --no-cov` exit 0 — 76 passed in 1.22s (PowerShell `$env:CI='true'` adaptation).
- **Configured `verify_phase`:** `ruff check src/ tests/` exit 0; `black --check src/ tests/` exit 0; `CI=true pytest` exit 0 — 2385 passed, 10 skipped in 1060.15s; total coverage 95.53% (required 80%).
- **Independence checks:** `phase_guard` reported `ok: true`, clean working tree, no state or secret violations, no changes outside Touches, evidence present; commits reported `69250c1`, `dcf5660`, `can_squash: true`.
- **Result:** PASS.
