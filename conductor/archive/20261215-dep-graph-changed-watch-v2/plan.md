# Build GDScript/scene dependency graph for --changed and interactive --watch v2 — Implementation Plan

> **Branch:** `feat/20261215-dep-graph-changed-watch-v2`
> **Base:** `main` @ `71f67f7c904b3dbffae4c917b641c22f3adbb6eb`
>
> Phase states are `pending`, `in_progress`, `verified`, `failed`, or `blocked`.
> Only the primary agent writes this file. Phase subagents report results and the
> primary records them.

## Phase 1: Static GDScript, Scene & Autoload Dependency Graph

- **Goal:** Build a fast, cycle-safe static dependency graph across `.gd`, `.tscn`, `.tres`, and `project.godot` supporting forward/reverse transitive impact queries.
- **Depends on:** none
- **Covers:** FR-1, NFR-1, NFR-2, AC-1
- **Touches:** `src/gd_tools/watch/dep_graph.py`, `src/gd_tools/watch/__init__.py`, `tests/unit/**`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/ -k "dep_graph or watch" --no-cov`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** 38687890
- **Evidence:** conductor/tracks/20261215-dep-graph-changed-watch-v2/verification/phase-1.md

- [x] **P1.T1: Parse static GDScript dependency edges (`preload`, `load`, `extends`, `class_name` references) into normalized `res://` graph nodes** — covers: FR-1, NFR-1, NFR-2
- [x] **P1.T2: Parse `.tscn`/`.tres` `ext_resource` references and `project.godot` autoloads, plus cycle-safe transitive reverse-dependent queries** — covers: FR-1, NFR-1
- [x] **P1.T3: Add unit tests for multi-hop GDScript/scene/resource/autoload impact, malformed tolerance, and cycle termination** — covers: AC-1

## Phase 2: `--changed` Integration & Watch v2 Pipeline

- **Goal:** Wire the dependency graph into `watch/mapping.py` and `--changed`, expand `watch/scope.py` + `watch/observer.py`, fix multi-file narrowing + `--min-branch` in `watch/session.py`, and add interactive `--watch` v2 hotkeys.
- **Depends on:** Phase 1
- **Covers:** FR-2, FR-3, FR-4, FR-5, AC-2, AC-3, AC-4
- **Touches:** `src/gd_tools/watch/mapping.py`, `src/gd_tools/watch/scope.py`, `src/gd_tools/watch/observer.py`, `src/gd_tools/watch/session.py`, `src/gd_tools/watch/loop.py`, `src/gd_tools/native_test/command.py`, `src/gd_tools/commands/test.py`, `tests/unit/**`, `tests/integration/**`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/ -k "watch or changed" --no-cov`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** fd82021b
- **Evidence:** conductor/tracks/20261215-dep-graph-changed-watch-v2/verification/phase-2.md

- [x] **P2.T1: Upgrade `watch/mapping.py` and `--changed` narrowing (`native_test/command.py`) to resolve transitive dependents and policy-correct global/non-runtime changes** — covers: FR-2
- [x] **P2.T2: Upgrade `watch/scope.py`, `observer.py`, `session.py`, `loop.py`, and `commands/test.py` for `.tscn`/`.tres`/`project.godot`, `moved` events, multi-file narrowing, `--min-branch`, and interactive TTY hotkeys (`a`/`f`/`r`/`q`)** — covers: FR-3, FR-4, FR-5
- [x] **P2.T3: Add unit & integration tests covering `--changed` graph narrowing, `moved` atomic saves, multi-file watch batches, `--min-branch`, and interactive key dispatch** — covers: AC-2, AC-3, AC-4

## Phase 3: Polish, Docs Sync & Full Verification

- **Goal:** Polish watch/--changed user messaging, sync docs for dependency-graph `--changed` and `--watch` v2, and pass full verification.
- **Depends on:** Phase 2
- **Covers:** NFR-1, NFR-2, NFR-3, AC-5
- **Touches:** `src/gd_tools/watch/**`, `src/gd_tools/native_test/command.py`, `tests/**`, `docs/**`, `README.md`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** a61f4bae
- **Evidence:** conductor/tracks/20261215-dep-graph-changed-watch-v2/verification/phase-3.md

- [x] **P3.T1: Polish `--changed` / `--watch` summary diagnostics and edge-case messaging** — covers: FR-2, FR-5
- [x] **P3.T2: Update documentation (`docs/` / `README.md`) describing dependency-graph `--changed` and interactive `--watch` v2** — covers: NFR-3
- [x] **P3.T3: Run full static checks and complete `CI=true pytest` verification suite** — covers: NFR-3, AC-5

## Phase R1: Review Fixes

- **Goal:** Resolve review findings F1, F2, F3, F4, F5, F6.
- **Depends on:** Phase 3
- **Covers:** F1, F2, F3, F4, F5, F6
- **Touches:** `src/gd_tools/watch/session.py`, `src/gd_tools/watch/loop.py`, `src/gd_tools/watch/dep_graph.py`, `src/gd_tools/watch/scope.py`, `src/gd_tools/watch/mapping.py`, `src/gd_tools/commands/test.py`, `tests/unit/**`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/ -k "watch or changed or dep_graph" --no-cov`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** f8f7e9a6
- **Evidence:** conductor/tracks/20261215-dep-graph-changed-watch-v2/verification/phase-R1.md

- [x] **R1.T1: Resolve F1 — preserve `--suite` filter in watch full runs** — covers: F1
- [x] **R1.T2: Resolve F2 — POSIX cbreak single-key hotkey reading** — covers: F2
- [x] **R1.T3: Resolve F3-F6 — dedupe graph scan, root-only global config, docstring, `--changed` help** — covers: F3, F4, F5, F6
