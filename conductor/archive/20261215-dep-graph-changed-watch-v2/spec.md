# Build GDScript/scene dependency graph for --changed and interactive --watch v2 — Specification

> Requirements are stable. Once an `FR`, `NFR`, or `AC` ID is approved, do not
> renumber it. If a requirement is removed, mark it `Withdrawn` instead of
> deleting it.

## Overview

Replace the current filename-stem heuristic in `gd-tools test --changed` and `gd-tools test --watch` with a static GDScript + Godot scene/resource dependency graph, expand watch scope to `.tscn`/`.tres`/`project.godot` and atomic-save `moved` events, fix watch multi-file narrowing and `--min-branch` propagation, and add interactive keyboard controls (`--watch` v2).

## Problem / Motivation

Currently `src/gd_tools/watch/` and `--changed` narrowing suffer from structural accuracy and usability limits:
- `watch/mapping.py` relies on a single-match naming stem heuristic (`foo.gd -> test_foo.gd` / `foo_test.gd`), missing transitive dependencies (e.g., editing a helper script, autoload, `.tscn` scene, or `.tres` resource used by another script under test) and triggering overly broad full-suite fallbacks on unrelated edits (e.g. docs/assets).
- `watch/session.py` drops into a full-suite run whenever `2+` files change at once and drops coverage options like `--min-branch`.
- `watch/observer.py` ignores `moved` filesystem events (missing atomic writes from editors/IDEs), and `watch/scope.py` ignores `.tscn`, `.tres`, and `project.godot`.
- Watch mode lacks interactive hotkeys (`a` run all, `f` re-run failed only, `c` clear/rerun, `q` quit) when attached to an interactive TTY.

## Goals & Success Metrics

- **Goal:** Deliver accurate transitive affected-suite selection for `--changed` and `--watch` via a static GDScript/scene/resource dependency graph, paired with an interactive `--watch` v2 loop.
- **Metric:** Unit and integration tests verify multi-hop script/scene/autoload reverse-dependency resolution, atomic `moved` & scene/resource event handling, multi-file incremental narrowing without full-suite degradation, `--min-branch` preservation, and deterministic non-TTY / `CI=true` safety.

## Scope

### In Scope

- Static GDScript & Godot scene/resource dependency graph builder (`res://` & project-relative normalization):
  - Parse `preload("res://...")`, `load("res://...")`, `extends ...`, and `class_name` / static type references in `.gd` files.
  - Parse `ext_resource` script/scene/resource edges in `.tscn` and `.tres` files, plus autoload entries in `project.godot`.
  - Compute transitive reverse dependents (plus naming-stem matches as fallback edges) safely under cycles.
- Upgrade `--changed` narrowing (`watch/mapping.py` / `native_test/command.py`): resolve all suites transitively impacted by changed `.gd`/`.tscn`/`.tres` files (while distinguishing global config changes like `project.godot`/`gd-tools.toml` -> full run vs non-Godot files -> ignored cleanly or scoped accurately).
- Upgrade `--watch` (`watch/scope.py`, `watch/observer.py`, `watch/session.py`, `watch/loop.py`):
  - Watch `.gd`, `.tscn`, `.tres`, and `project.godot`; handle `moved` events (dest path) for atomic editor saves.
  - Resolve multi-file change batches through the dependency graph instead of naively running all suites when `2+` files change; preserve `--min-branch` alongside `--min-line` / coverage flags.
  - Add interactive keyboard commands in TTY mode (`a` run all, `f` re-run last failed suites, `r` / `Enter` re-run last selection, `q` quit) with clean, immediate degradation in `CI=true` or non-TTY streams.

### Out of Scope

- Running full Godot runtime scene parsing to build the graph (graph must stay fast, static, and work even without launching Godot).
- Changing `gd-tools.toml` schema or breaking existing `--changed --base` git change collection.

## Functional Requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-1 | Build a static dependency graph across project `.gd`, `.tscn`, `.tres`, and `project.godot` files capturing `preload`/`load`/`extends`/`class_name` references, scene/resource `ext_resource` links, and autoloads, with cycle-safe transitive reverse-dependency queries. | must |
| FR-2 | Integrate dependency-graph suite selection into `--changed` (`watch/mapping.py` & `native_test/command.py`) so editing a leaf helper script, scene, or resource selects every transitively dependent test suite, global config changes (`project.godot`, `gd-tools.toml`) select all suites, and non-runtime files (`README.md`, etc.) do not force false full-suite runs. | must |
| FR-3 | Upgrade watch scope and filesystem observer (`watch/scope.py`, `watch/observer.py`) to include `.gd`, `.tscn`, `.tres`, and `project.godot` and translate `moved` events (`dest_path`) into watch triggers for atomic editor saves. | must |
| FR-4 | Upgrade watch session (`watch/session.py`, `watch/loop.py`, `commands/test.py`) to batch multi-file changes through the dependency graph rather than falling back to all suites on 2+ files, and preserve `--min-branch` and coverage settings on watch reruns. | must |
| FR-5 | Implement interactive `--watch` v2 TTY keyboard controls (`a` run all, `f` run failed only, `r`/`Enter` rerun, `q` quit) rendered clearly in the watch status prompt, cleanly disabled/bypassed when `stdin` is non-TTY or `CI=true`. | must |

## Non-Functional Requirements

| ID | Requirement |
| --- | --- |
| NFR-1 | Graph construction and incremental refresh must be fast (< 100ms on typical projects), purely static Python, and tolerant of malformed/partially-edited files while the user is typing. |
| NFR-2 | Windows/POSIX paths (`res://`, `\` vs `/`, symlinks) normalize identically across platforms. |
| NFR-3 | All new test files declare `pytestmark = pytest.mark.<unit|integration|e2e>` and satisfy >= 80% line / >= 70% branch coverage. |

## Acceptance Criteria

| ID | Criterion | Verifies |
| --- | --- | --- |
| AC-1 | Unit tests verify transitive dependency chains (`.gd -> .gd -> test`, `.gd -> .tscn -> test`, `.tres -> .tscn -> test`, `class_name` lookup, autoloads, and circular imports without infinite recursion). | FR-1, NFR-1, NFR-2 |
| AC-2 | Unit/integration tests verify `--changed` selects transitively impacted suites on multi-hop edits, triggers full run on `project.godot`/`gd-tools.toml`, and avoids unnecessary full runs on unrelated non-project files. | FR-2 |
| AC-3 | Unit tests verify `watch/scope.py` and `watch/observer.py` handle `.tscn`/`.tres`/`project.godot` and `moved` events, and `watch/session.py` narrows multi-file batches accurately while preserving `--min-branch`. | FR-3, FR-4 |
| AC-4 | Unit tests verify interactive `--watch` v2 command dispatch (`a`, `f`, `r`, `q`) including non-TTY / `CI=true` mode safety. | FR-5 |
| AC-5 | `ruff check src/ tests/`, `black --check src/ tests/`, and full `CI=true pytest` pass cleanly with coverage gates met. | NFR-3 |

## Edge Cases & Failure Modes

- Cyclic `preload` / `load` / `class_name` references across `.gd` scripts or `.tscn` sub-scenes (must terminate cleanly via visited sets).
- Partially saved/syntax-invalid `.gd` or `.tscn` file while editing in watch mode (graph builder degrades gracefully instead of crashing the watch loop).
- `f` (re-run failed) pressed when no prior run had failures (prints helpful message rather than crashing or running empty manifest).
- Renamed/deleted files in `--changed` or `moved` watch events where the source path moved outside/inside watched directories.

## Dependencies

- `20261214-native-runtime-orchestrator-cache-bugs` (`RM-2`, complete and merged on `main`).

## Open Questions & Assumptions

- Assumption: Keep `gd-tools.toml` configuration unchanged (`--watch` and `--changed` automatically gain dependency-graph resolution with zero extra config required).

## References

- [src/gd_tools/watch/](../../../src/gd_tools/watch/)
- [src/gd_tools/changes.py](../../../src/gd_tools/changes.py)
- [src/gd_tools/native_test/command.py](../../../src/gd_tools/native_test/command.py)
- [src/gd_tools/commands/test.py](../../../src/gd_tools/commands/test.py)
