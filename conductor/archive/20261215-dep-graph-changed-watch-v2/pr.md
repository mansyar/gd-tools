## Summary

Replace the filename-stem-only heuristic in `gd-tools test --changed` and `gd-tools test --watch` with a static GDScript/scene/resource dependency graph, expand watch scope to `.gd`/`.tscn`/`.tres` and root `project.godot` (including atomic-save `moved` events), fix multi-file watch narrowing and `--min-branch`/`--suite` preservation, and add interactive `--watch` v2 keyboard controls (`a`, `f`, `r`/Enter, `q`) with safe CI/non-TTY degradation.

## Track

- **ID:** `20261215-dep-graph-changed-watch-v2`
- **Type:** `feature`
- **Spec:** [`conductor/archive/20261215-dep-graph-changed-watch-v2/spec.md`](conductor/archive/20261215-dep-graph-changed-watch-v2/spec.md)
- **Plan:** [`conductor/archive/20261215-dep-graph-changed-watch-v2/plan.md`](conductor/archive/20261215-dep-graph-changed-watch-v2/plan.md)
- **Review:** [`conductor/archive/20261215-dep-graph-changed-watch-v2/review.md`](conductor/archive/20261215-dep-graph-changed-watch-v2/review.md)

## What happened

| Phase | Goal | Result | Checkpoint | Notes |
| --- | --- | --- | --- | --- |
| 1: Static GDScript, Scene & Autoload Dependency Graph | Build a fast, cycle-safe static dependency graph across `.gd`, `.tscn`, `.tres`, and `project.godot` with forward/reverse transitive queries | verified | `38687890` | Purely static, no Godot launch; tolerant of malformed files; 19 new `dep_graph` unit tests; shares watch-scope enumeration via `resolve_watched_files`. |
| 2: `--changed` Integration & Watch v2 Pipeline | Wire graph into `watch/mapping.py` and `--changed`; expand watch scope/observer; fix multi-file narrowing and `--min-branch`; add interactive hotkeys | verified | `fd82021b` | Global root config selects all suites; non-runtime changes ignored; unmapped runtime falls back to full suite; `suite_paths` additive command filter; `min_branch_percent` forwarded; key dispatch and cbreak lifecycle covered by unit/integration tests. |
| 3: Polish, Docs Sync & Full Verification | Polish messaging, sync docs, pass full verification | verified | `a61f4bae` | `--changed` verbose details reflect graph selection; README, `docs/USER_GUIDE.md`, `docs/ARCHITECTURE.md` updated; full suite 2411 passed / 10 skipped. One recorded out-of-Touches change: `src/gd_tools/commands/test.py` `--watch` help text. |
| R1: Review Fixes | Resolve review findings F1–F6 | verified | `f8f7e9a6` | Preserved `--suite` in full watch runs (F1), POSIX cbreak single-key hotkeys with restore (F2), deduped graph scan via shared scope (F3), root-only global config matching (F4), accurate path docstrings (F5), updated `--changed` help (F6); full suite re-passed 2421 passed / 10 skipped. |

## Requirements

- [x] `FR-1` — Static dependency graph across `.gd`, `.tscn`, `.tres`, `project.godot` with cycle-safe transitive reverse queries (tests: `tests/unit/test_dep_graph.py`)
- [x] `FR-2` — Graph-backed `--changed` selection with root global-config full runs, non-runtime ignores, and unmapped runtime fallback (tests: `tests/unit/test_watch_mapping.py`, `tests/unit/test_native_command.py`, `tests/integration/test_native_changed_graph.py`, `tests/e2e/test_changed_e2e.py`)
- [x] `FR-3` — Watch scope includes `.gd`/`.tscn`/`.tres`/root `project.godot`; `moved` events resolve to destination for atomic saves (tests: `tests/unit/test_watch_scope.py`, `tests/unit/test_watch_observer.py`)
- [x] `FR-4` — Multi-file watch batches narrow through the graph; `--min-branch` and `--suite` preserved on reruns (tests: `tests/unit/test_watch_session.py`)
- [x] `FR-5` — Interactive `--watch` v2 hotkeys `a`/`f`/`r`/Enter/`q` with POSIX cbreak and CI/non-TTY bypass (tests: `tests/unit/test_watch_loop.py`, `tests/unit/test_cli_watch.py`)
- [x] `NFR-1` — Static fast Python parsing tolerant of malformed/partially-edited files
- [x] `NFR-2` — Cross-platform `res://`/separator normalization
- [x] `NFR-3` — Test markers and coverage gates met (`94.99%` line, gate `80%`)
- [x] `AC-1` — Multi-hop script/scene/resource/`class_name`/autoload/cycle unit coverage
- [x] `AC-2` — `--changed` transitive, global-config, and unrelated-file unit/integration/e2e coverage
- [x] `AC-3` — Scope/observer/moved/session/min-branch unit coverage
- [x] `AC-4` — Interactive key dispatch and CI/non-TTY safety unit coverage
- [x] `AC-5` — `ruff`, `black`, and full `CI=true pytest` pass

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | pass | `conductor/archive/20261215-dep-graph-changed-watch-v2/verification/integrated.md` |
| static | `black --check src/ tests/` | pass | `conductor/archive/20261215-dep-graph-changed-watch-v2/verification/integrated.md` |
| unit + integration + e2e | `CI=true pytest` | pass (2421 passed, 10 skipped; 94.99% coverage) | `conductor/archive/20261215-dep-graph-changed-watch-v2/verification/integrated.md` |

## Review

- **Verdict:** `PASS`
- **Rounds:** 2
- **Fixed:** 6 findings (F1–F6; round 1 BLOCK then round 2 PASS with zero new findings)
- **Accepted/deferred:** 1 (performance debt note only: cached `DependencyGraph` refresh in watch loop; see `review.md`)

## Deviations and risks

- Phase 3 changed `src/gd_tools/commands/test.py` (`--watch` CLI help text only) outside the plan's Touches list; recorded in `verification/phase-3.md` Deviations. Phase R1 then legitimately included `commands/test.py` in Touches for F6.
- Dependency graph is purely static regex parsing (no Godot scene parsing), by design; malformed files degrade gracefully.
- Watch loop rebuilds the graph each coalesced batch; static scan is fast on typical projects, and a refresh-based cache remains a follow-up optimisation.

## Follow-ups

- none

## Rollback

```bash
# Merge commit
git revert --no-edit -m 1 <merge-commit>

# Squash commit
git revert --no-edit <squash-commit>
```

No migrations or feature flags; revert removes the new CLI behavior and restores prior stem-only mapping.
