# Review: Build GDScript/scene dependency graph for --changed and interactive --watch v2

- **Track:** `20261215-dep-graph-changed-watch-v2`
- **Type:** `feature`
- **Branch:** `t3/implement-dep-graph-changed-watch-v2`
- **Range:** `71f67f7c904b3dbffae4c917b641c22f3adbb6eb..5dd51acd`
- **Date:** `2026-12-15`
- **Verdict:** `PASS`

## Summary

Round 1 (`BLOCK`) found one High, one Medium, and four Low issues in the initial implementation; all six findings (F1–F6) were resolved at root cause in Phase R1 (`f8f7e9a6`) with targeted regression tests, and the full configured suite re-passed afterwards (`ruff`, `black`, `CI=true pytest`: 2421 passed, 10 skipped, 94.99% line coverage). The round-2 delta re-review confirmed every finding fixed and reported zero new findings: `PASS`. The dependency-graph builder, `--changed` selection policy, expanded watch scope and atomic-save `moved` event handling, multi-suite watch narrowing, `--suite` and `--min-branch` preservation, interactive hotkeys with POSIX cbreak restore, documentation sync, and full verification are ready for completion.

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| test | `CI=true pytest` | pass (2411 passed, 10 skipped) | `conductor/tracks/20261215-dep-graph-changed-watch-v2/verification/phase-3.md`, `verification/integrated.md` |
| coverage | `CI=true pytest` (coverage gate) | pass (94.86% line >= 80%, ~93% branch >= 70%) | `verification/phase-3.md`, `verification/integrated.md` |
| lint | `ruff check src/ tests/` | pass | `verification/phase-3.md`, `verification/integrated.md` |
| format | `black --check src/ tests/` | pass (213 files unchanged) | `verification/phase-3.md`, `verification/integrated.md` |
| typecheck | none configured | n/a | `conductor/workflow.md` |
| build | none configured for phase verification | n/a | `conductor/workflow.md` |

## Requirements

| ID | Implemented by | Verified by | Status |
| --- | --- | --- | --- |
| FR-1 | P1.T1, P1.T2 | `tests/unit/test_dep_graph.py` (19 tests) | covered |
| FR-2 | P2.T1 | `tests/unit/test_watch_mapping.py`, `tests/unit/test_native_command.py`, `tests/integration/test_native_changed_graph.py`, `tests/e2e/test_changed_e2e.py` | covered |
| FR-3 | P2.T2 | `tests/unit/test_watch_scope.py`, `tests/unit/test_watch_observer.py` | covered |
| FR-4 | P2.T2 | `tests/unit/test_watch_session.py` | partial (F1) |
| FR-5 | P2.T2 | `tests/unit/test_watch_loop.py`, `tests/unit/test_cli_watch.py` | partial (F2) |
| NFR-1 | P1.T1, P1.T2 | `tests/unit/test_dep_graph.py` | covered |
| NFR-2 | P1.T1 | `tests/unit/test_dep_graph.py` | covered |
| NFR-3 | P1.T3, P2.T3, P3.T3 | `tests/unit/test_dep_graph.py`, full `CI=true pytest` | covered |
| AC-1 | P1.T3 | `tests/unit/test_dep_graph.py` | covered |
| AC-2 | P2.T3 | mapping/command/integration/changed e2e tests | covered |
| AC-3 | P2.T3 | scope/observer/session unit tests | covered |
| AC-4 | P2.T3 | loop/CLI unit tests | covered |
| AC-5 | P3.T3 | `ruff`, `black`, full `CI=true pytest` | covered |

## Findings

All round-1 findings below were fixed in Phase R1 (`f8f7e9a6`) and verified fixed in the round-2 delta re-review.

### Critical

- none

### High

- **F1 — `--watch --suite` filter is dropped on initial and full watch runs**
  - **File:** `src/gd_tools/watch/session.py:208`
  - **What:** In `run_watch_mode`'s `runner()`, `suite_filter` is initialized to `None` and only populated inside `if not is_full:`. Because `discover()` filters `last_discovered` using the session's `suite` argument, `selected_paths == all_paths` evaluates `is_full = True` when `--suite` is active, so `run_native_test_command` is invoked with `suite=None, suite_paths=None` and runs every suite in the project.
  - **Why:** Breaks the existing `--watch --suite <name>` contract (tested at the CLI layer in `tests/unit/test_cli_watch.py:54-86`) and silently widens watch runs to unrelated suites on startup, `a`, and fallback runs.
  - **Fix:** Initialize `suite_filter: str | None = suite` instead of `None` so full runs within the watch session preserve the caller's `--suite` filter, and add a unit test in `tests/unit/test_watch_session.py` verifying `run_watch_mode(..., suite="EnemySuite")` forwards `suite="EnemySuite"`.
  - **Requirement:** FR-4
  - **Test gap:** `tests/unit/test_watch_session.py` has no test calling `run_watch_mode` with a non-`None` `suite` parameter.

### Medium

- **F2 — POSIX `_read_key` polls stdin in canonical mode, breaking single-key hotkeys**
  - **File:** `src/gd_tools/watch/loop.py:109`
  - **What:** On POSIX, `_read_key()` calls `select.select([sys.stdin], [], [], 0)` while the terminal is still in canonical (line-buffered) mode, and only calls `tty.setraw()` inside the read branch for a single byte before restoring termios.
  - **Why:** In canonical mode, single keypresses (`a`, `f`, `r`, `q`) are buffered by the kernel until Enter is pressed, so `select` never reports stdin readable on bare keypresses. Pressing a hotkey followed by Enter reads the key on one tick and leaves `\n` in stdin, which `dispatch_watch_key("\n")` treats as `WatchCommand.RERUN` on the next tick, triggering a duplicate run.
  - **Fix:** Put `sys.stdin` into cbreak mode (`tty.setcbreak`) for the duration of an interactive POSIX `watch_loop` (restoring original termios attributes in a `finally` block so Ctrl+C still generates SIGINT and single keys arrive without Enter).
  - **Requirement:** FR-5
  - **Test gap:** `tests/unit/test_watch_loop.py` only tests interactive mode with an injected `ScriptedKeys` callable; `_read_key` is unexercised.

### Low

- **F3 — Duplicate directory walk and `WATCH_EXCLUDES` filtering in `dep_graph.py`**
  - **File:** `src/gd_tools/watch/dep_graph.py:595`
  - **What:** `build_dependency_graph` re-implements the `os.walk` directory pruning, `WATCH_EXCLUDES` prefix matching, and extension checks already implemented in `resolve_watched_files` (`src/gd_tools/watch/scope.py:80`).
  - **Why:** Duplicates traversal and exclusion logic across two modules in `watch/`, risking drift if watch scope rules evolve.
  - **Fix:** Call `resolve_watched_files(root)` inside `build_dependency_graph` (or extract a shared file-enumeration helper in `watch/scope.py`) and parse each returned path.
  - **Requirement:** none
  - **Test gap:** none

- **F4 — Nested `project.godot` / `gd-tools.toml` matched as watch/global config**
  - **File:** `src/gd_tools/watch/scope.py:70`
  - **What:** `is_watched_path` (`scope.py:70`) accepts `lower.endswith("/project.godot")` and `classify_changed_paths` (`mapping.py:134`) inspects only the basename for `project.godot` and `gd-tools.toml`, whereas `resolve_watched_files` (`scope.py:119`) and `build_dependency_graph` (`dep_graph.py:607`) restrict `project.godot` to the project root.
  - **Why:** Editing a nested fixture or subproject `subdir/project.godot` or `subdir/gd-tools.toml` triggers a global full-suite run even though root-only config is intended.
  - **Fix:** Match `project.godot` and `gd-tools.toml` in `is_watched_path` and `classify_changed_paths` only when at the project root (`"/" not in relative`).
  - **Requirement:** FR-2
  - **Test gap:** No unit test checks nested `sub/project.godot` exclusion in `is_watched_path` or `classify_changed_paths`.

- **F5 — `classify_changed_paths` docstring claims absolute-path support that `_normalize_relative` corrupts**
  - **File:** `src/gd_tools/watch/mapping.py:104`
  - **What:** `classify_changed_paths` docstring states it accepts `relative, absolute, res://` paths, but `_normalize_relative` simply strips `res://`, `./`, and leading `/`, turning `/abs/proj/src/enemy.gd` into `abs/proj/src/enemy.gd`.
  - **Why:** Any caller passing an absolute filesystem path to `classify_changed_paths` gets a bogus relative path that fails graph/stem lookup and triggers false full-suite fallbacks.
  - **Fix:** Either accept an optional `project_root` and delegate to `normalize_res_path`, or narrow the `classify_changed_paths` docstring to project-relative and `res://` paths.
  - **Requirement:** NFR-2
  - **Test gap:** none

- **F6 — `--changed` CLI help text lags behind shipped graph behavior**
  - **File:** `src/gd_tools/commands/test.py:173`
  - **What:** The `--watch` option help string was updated in Phase 3 for expanded scope and hotkeys, but the `--changed` option help string still reads `Run only the suites mapped from git-changed files (uncommitted vs HEAD). A change that maps to no suite runs the full suite.`
  - **Why:** Omits dependency-graph transitive selection, global config handling, and clean ignoring of non-runtime files documented in `README.md` and `docs/USER_GUIDE.md`.
  - **Fix:** Update the `--changed` help text in `src/gd_tools/commands/test.py` to mention dependency-graph suite selection and ignored non-runtime changes.
  - **Requirement:** none
  - **Test gap:** none

## Overrides

- none

## Plan compliance

All three phases and all tasks (P1.T1-T3, P2.T1-T3, P3.T1-T3) are accounted for with checkpoints (`38687890`, `fd82021b`, `a61f4bae`) and verification reports (`phase-1.md`, `phase-2.md`, `phase-3.md`, `integrated.md`). One out-of-Touches edit in Phase 3 (`src/gd_tools/commands/test.py` `--watch` help text update for P3.T1) was explicitly recorded and reviewed under Deviations in `verification/phase-3.md`. Non-conductor code is identical between checkpoint `a61f4bae` and HEAD `5dd51acd`.

## Out of scope

- none

## Debt

- Consider keeping a cached `DependencyGraph` in `watch_loop` and updating it via `DependencyGraph.refresh(changed)` instead of rescanning the workspace from disk on every coalesced watch batch (acceptable now since static scan is fast, <100ms on typical projects).

## Doc sync

`updated` — README.md, docs/USER_GUIDE.md, and docs/ARCHITECTURE.md updated in Phase 3; `conductor/tech-stack.md` updated with a dated note for the expanded watch scope and dependency-graph selection. No `product.md`/`product-guidelines.md` changes (product changes require explicit user approval); no additional docs changes were required after the review fixes beyond the CLI `--changed` help text already updated in Phase R1.

## History

| Round | Verdict | Critical | High | Medium | Low | Fixed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | BLOCK | 0 | 1 | 1 | 4 | 0 |
| 2 | PASS | 0 | 0 | 0 | 0 | 6 |
