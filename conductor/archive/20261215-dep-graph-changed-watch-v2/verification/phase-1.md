# Phase 1 Verification — Static GDScript, Scene & Autoload Dependency Graph

- Track: `20261215-dep-graph-changed-watch-v2`
- Phase: 1 — Static GDScript, Scene & Autoload Dependency Graph
- Date: 2026-12-15
- Branch: `t3/implement-dep-graph-changed-watch-v2`
- Base commit: `85116543`
- Head commit (task changes): `010a3876`
- Result: **verified**

## Commands

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | 0 | All checks passed. |
| static | `black --check src/ tests/` | 0 | 212 files would be left unchanged. |
| unit | `CI=true pytest tests/unit/ -k "dep_graph or watch" --no-cov` | 0 | 103 passed, 1939 deselected (19 new `dep_graph` tests + 84 existing watch tests). |

The phase verification was run as one chained command exactly as configured.
On this Windows/PowerShell host the `CI=true` shell prefix was applied as
`$env:CI='true';` immediately before the identical chain; lint, format, and
test behavior are unchanged.

## Acceptance criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| FR-1 / AC-1 | Static graph across `.gd`, `.tscn`, `.tres`, `project.godot` with transitive cycle-safe reverse queries | `tests/unit/test_dep_graph.py`: `test_gd_to_gd_to_test_multi_hop`, `test_gd_to_scene_to_test`, `test_tres_to_scene_to_test`, `test_class_name_references_create_edges`, `test_autoload_reference_from_project_godot`, `test_circular_references_terminate`, `test_affected_suites_filters_by_impacted_nodes` | pass |
| NFR-1 | Purely static, no Godot launch; tolerant of malformed/partially edited files | `test_malformed_files_are_tolerated`, `test_refresh_updates_changed_and_deleted_files`; implementation uses only `os.walk` + regex, no subprocess calls | pass |
| NFR-2 | Windows/POSIX、`res://`、`./`、absolute and deleted paths normalize identically | `test_normalize_res_path` (6 params), `test_normalize_absolute_path_uses_project_root`, `test_impacted_nodes_handles_deleted_and_res_paths` | pass |
| AC-1 | Multi-hop GDScript/scene/resource/autoload impact, malformed tolerance, cycle termination | All 19 tests in `tests/unit/test_dep_graph.py` pass under the exact verification command | pass |

## Evidence paths

- `src/gd_tools/watch/dep_graph.py` — graph builder, normalizer, cycle-safe queries, incremental `refresh`.
- `src/gd_tools/watch/__init__.py` — public API exports (`DependencyGraph`, `build_dependency_graph`, `normalize_res_path`).
- `tests/unit/test_dep_graph.py` — 19 unit tests, `pytestmark = pytest.mark.unit` (NFR-3).
- Task commits: `cb7a49c4` (P1.T1 + P1.T2), `010a3876` (P1.T3).

## Deviations

- None in code scope. All changes are confined to the phase Touches.
- The verification command's `CI=true` prefix was expressed as `$env:CI='true';`
  for the Windows/PowerShell shell (documented above).
- This evidence file is committed in a separate `chore(conductor)` commit after
  the task commits so the recorded task head remains exact.

## Notes

- `mapping.py`, `scope.py`, `session.py`, `observer.py`, `loop.py`,
  `commands/test.py`, plan/spec/state files and docs were left untouched.
- `WATCH_EXCLUDES` is imported from `watch/scope.py` (alignment without
  modifying it); `.godot`, `.gd-tools`, `.git` and the two deployed gd-tools
  addon trees are pruned during the scan.
- `impacted_nodes()` always includes the normalized changed path itself, so
  `--changed`/watch deleted-events and Phase 2 naming-stem fallbacks keep
  working even when the file no longer exists.
- No timing assertions were added (avoids flaky performance tests); the
  scanner performs one filesystem walk plus regex passes and launches no
  external process.

## Primary verification

Independent primary verification on checkpoint `38687890`:

| Layer | Command | Exit | Result |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | 0 | All checks passed! |
| static | `black --check src/ tests/` | 0 | 212 files would be left unchanged. |
| unit | `$env:CI='true'; pytest tests/unit/ -k "dep_graph or watch" --no-cov -q` | 0 | 103 passed, 1939 deselected in 2.52s |
| unit (targeted) | `$env:CI='true'; pytest tests/unit/test_dep_graph.py --no-cov -q` | 0 | 19 passed |

Diff scope inspected: only `src/gd_tools/watch/dep_graph.py`, `src/gd_tools/watch/__init__.py`, `tests/unit/test_dep_graph.py`, and this evidence file changed. No state or secret violations. AC-1 evidence confirmed in `tests/unit/test_dep_graph.py` (multi-hop `.gd -> .gd -> test`, `.gd -> .tscn -> test`, `.tres -> .tscn -> test`, `class_name`, autoloads, cycles, malformed tolerance, path normalization, deleted paths).
