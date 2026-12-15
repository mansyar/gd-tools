# Phase 2 Verification — `--changed` Integration & Watch v2 Pipeline

- Track: `20261215-dep-graph-changed-watch-v2`
- Phase: 2 — `--changed` Integration & Watch v2 Pipeline
- Date: 2026-12-15
- Branch: `t3/implement-dep-graph-changed-watch-v2`
- Base commit: `09c8160a`
- Head commit (task changes): `bc6147bb`
- Result: **verified**

## Commands

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | 0 | All checks passed. |
| static | `black --check src/ tests/` | 0 | 213 files would be left unchanged. |
| unit | `CI=true pytest tests/unit/ -k "watch or changed" --no-cov` | 0 | 157 passed, 1922 deselected in 5.71s. |
| integration | `CI=true pytest tests/integration/ --no-cov -q` | 0 | 139 passed in 53.11s. |

The three chained verification commands were run exactly as configured in one
foreground invocation using Git Bash (`C:\Program Files\Git\bin\bash.exe`),
which accepts the `CI=true` prefix on Windows. Integration tests were also
run in the foreground because source files were touched.

## Acceptance criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| FR-2 / AC-2 | `--changed` resolves all transitively impacted suites via the dependency graph, with stem fallbacks, global-config and non-runtime policy | `tests/unit/test_watch_mapping.py` (`TestChangeSelectionPolicy`: transitive `util -> enemy -> test_enemy`, stem matches, global config selects all, non-runtime ignored, unmapped runtime fallback); `tests/unit/test_native_command.py` (`test_changed_global_config_selects_every_suite`, `test_changed_non_runtime_only_runs_nothing`, `test_changed_unmapped_file_falls_back_to_full_suite`); `tests/integration/test_native_changed_graph.py` | pass |
| FR-3 / AC-3 | Watch scope covers `.gd`, `.tscn`, `.tres`, root `project.godot`; `moved` saved files trigger a run; `deleted` stays ignored | `tests/unit/test_watch_scope.py` (`test_is_watched_path_accepts_godot_files_and_config`, `test_resolves_scenes_resources_and_project_config`, moved-parameterized event classification); `tests/unit/test_watch_observer.py` (moved/atomic-save, excluded and out-of-project destinations, non-Godot ignored) | pass |
| FR-4 / AC-3 | Multi-file watch narrowing runs exactly the selected subset; `--min-branch` reaches every native rerun | `tests/unit/test_watch_session.py` (`test_multi_suite_narrowing_uses_exact_suite_paths`, `test_watch_forwards_min_branch_percent_to_re_runs`, `test_watch_forwards_durations_to_re_runs`); `suite_paths` additive parameter on `run_native_test_command` | pass |
| FR-5 / AC-4 | Interactive TTY hotkeys `a`/`f`/`r`/Enter/`q`, `f` with no failures, safe under CI/non-TTY | `tests/unit/test_watch_loop.py` (27 tests including `WatchCommand` dispatch, scripted key source, no-failures message, `q` termination, non-TTY/CI bypass); `tests/unit/test_cli_watch.py` | pass |

## Evidence paths

- `src/gd_tools/watch/mapping.py` — policy classification, graph plus stem
  suite selection, compatibility `map_changed_file` and
  `select_suites_for_changes`.
- `src/gd_tools/native_test/command.py` — `_narrow_changed_suites`,
  `suite_paths` filter, no-op branches for global/non-runtime changes.
- `src/gd_tools/watch/scope.py` — Godot file extensions, root config,
  `moved` -> `RUN`, `deleted` -> `IGNORE`.
- `src/gd_tools/watch/observer.py` — watchdog `moved` -> `dest_path`
  destination handling.
- `src/gd_tools/watch/session.py` — multi-file selection,
  `min_branch_percent` forwarding, injected interactive hooks.
- `src/gd_tools/watch/loop.py` — `WatchCommand`, pure
  `dispatch_watch_key`, `is_interactive`, cross-platform key reader.
- `src/gd_tools/commands/test.py` — `--min-branch` pass-through.
- `tests/unit/test_watch_{mapping,scope,observer,loop,session}.py`,
  `tests/unit/test_native_command.py`,
  `tests/integration/test_native_changed_graph.py`.
- Task commits: `09ccfb61` (P2.T1), `f5416165` (P2.T2),
  `bc6147bb` (P2.T3).

## Deviations

- None in code scope. All source and test changes are confined to the
  phase Touches.
- The verification command's `CI=true` prefix was run under Git Bash rather
  than PowerShell, which cannot parse an inline environment assignment. The
  command text itself is unchanged.
- `select_suites_for_changes` keeps its `(selected, unmapped)` return type and
  `map_changed_file` keeps its single-suite return type; the richer policy is
  exposed additively via `ChangeSelection`/`select_for_changes` and
  `classify_changed_paths` for backward compatibility.

## Notes

- Global config changes (`project.godot`, `gd-tools.toml`) select all suites
  and print `--changed: all N suites selected (global config change)`.
- A change set containing only non-runtime files exits 0 with
  `--changed: no affected suites; nothing to run.` and never launches Godot.
- A genuinely unmapped runtime file still triggers the existing full-suite
  fallback with an explicit per-file notice.
- Multi-suite narrow selections pass exact suite paths via `suite_paths`;
  single-suite selections keep the existing `suite=<name>` filter, and a
  selection equal to all discovered suites uses the full-run path.
- Hotkeys are disabled under `CI=true` or non-TTY stdin, and `q` stops the
  event source for a clean exit 0.
- No `tests/e2e`, conductor state, spec/plan, or product-doc files were
  modified. Temporary faulthandler artifacts were removed.

## Primary verification

Independent primary verification on checkpoint `fd82021b`:

| Layer | Command | Exit | Result |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | 0 | All checks passed! |
| static | `black --check src/ tests/` | 0 | 213 files would be left unchanged. |
| unit | `$env:CI='true'; pytest tests/unit/ -k "watch or changed" --no-cov -q` | 0 | 157 passed, 1922 deselected in 5.56s |
| integration | `$env:CI='true'; pytest tests/integration/ --no-cov -q` | 0 | 139 passed in 56.25s |

Diff scope inspected: only the seven Touches source files, the listed unit/integration tests, and this evidence file changed. No state or secret violations. Reviewed the mapping policy (global config -> all suites, non-runtime ignored, unmapped runtime fallback, graph + stem selection), scope/observer extensions, session multi-suite `suite_paths` narrowing and `min_branch_percent` forwarding, and loop hotkey dispatch/CI-non-TTY bypass; behavior matches AC-2/AC-3/AC-4.
