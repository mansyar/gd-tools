## Summary

Brings the bundled Godot editor plugin in line with the CLI: the coverage heatmap
and dock summary now compute v10 statuses exactly like `html_reporter.py`, the CLI
runs through a non-blocking pipe with live output, Stop, and a stale-artifact
guard, and the dock handles CLI resolution, BBCode-safe rendering, and stale
banners. Adds a headless Godot E2E suite plus unit coverage for the plugin and the
docs to match.

## Track

- **ID:** `20261214-editor-plugin-heatmap-capture-polish`
- **Type:** `bug`
- **Spec:** [`conductor/archive/20261214-editor-plugin-heatmap-capture-polish/spec.md`](conductor/archive/20261214-editor-plugin-heatmap-capture-polish/spec.md)
- **Plan:** [`conductor/archive/20261214-editor-plugin-heatmap-capture-polish/plan.md`](conductor/archive/20261214-editor-plugin-heatmap-capture-polish/plan.md)
- **Review:** [`conductor/archive/20261214-editor-plugin-heatmap-capture-polish/review.md`](conductor/archive/20261214-editor-plugin-heatmap-capture-polish/review.md)

## What happened

| Phase | Goal | Result | Checkpoint | Notes |
| --- | --- | --- | --- | --- |
| 1 | Coverage heatmap & dock summary parity | verified | `c801ac2b` | `_statuses_for_file` mirrors `html_reporter.py`; dock summary dedupes lines and honours `[coverage].output_dir` |
| 2 | Pipe output capture, CLI resolution & dock polish | verified | `fe73c46e` | `OS.execute_with_pipe()`, Stop + `_exit_tree()` kill, stale-artifact guard, EditorSettings → venv → PATH resolution, `plugin.cfg` 0.10.0 |
| 3 | Headless E2E plugin verification & docs sync | verified | `6954ac10` | Real Godot headless probe (9 tests initially), init/doctor packaging tests, `docs/USER_GUIDE.md` §7 |
| R1 | Review fixes (round 1) | verified | `d21dac53` | 3 High + 3 Medium + 1 Low: non-blocking pipes, `[lb]` escaping, failing-run rendering, TOML reader, sticky stale banner, success gate, legend |
| R2 | Review fixes (round 2) | verified | `0550d878` | 1 Medium + 2 Low: unterminated pipe tails preserved, TOML scalar/header edges, empty-summary header |

## Requirements

- [x] `FR-1` — Heatmap status aggregation parity with schema v10 (`tests/unit/test_editor_plugin_coverage_parity.py`, `tests/e2e/test_editor_plugin.py`)
- [x] `FR-2` — Dock summary parity and configured `output_dir` including TOML comments/quotes (`tests/unit/test_editor_plugin_coverage_parity.py`, `tests/unit/test_editor_plugin_capture_polish.py`)
- [x] `FR-3` — Non-blocking pipe capture, Stop, and child cleanup (`tests/unit/test_editor_plugin_capture_polish.py`, E2E pipe drains)
- [x] `FR-4` — Stale-artifact guard plus exit-code/status/preflight/omitted/skipped surfacing (`tests/unit/test_editor_plugin_capture_polish.py`)
- [x] `FR-5` — EditorSettings → project venv → PATH CLI resolution (`tests/unit/test_editor_plugin_capture_polish.py`, E2E PATH probe)
- [x] `FR-6` — BBCode escaping, selectable output, full-rect layout, `resource_saved` refresh, `plugin.cfg` 0.10.0 (`tests/unit/test_init.py`, `tests/unit/test_doctor.py`, E2E dock probes)
- [x] `NFR-1` — Godot 4.5/4.6/4.7, no new dependencies, no `[editor]` config keys
- [x] `NFR-2` — Non-blocking editor (`_process()` drains, no blocking reads)
- [x] `NFR-3` — Argument arrays only (no shell string interpolation)
- [x] `NFR-4` — Zero-config defaults (`res://.gd-tools/coverage`)
- [x] `AC-1`–`AC-6` — Verified by the phase evidence tables in `verification/phase-1.md`, `phase-2.md`, `phase-3.md`, `phase-R1.md`, `phase-R2.md`

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| unit + integration + coverage | `CI=true pytest -m "unit or integration"` | pass — `2002 passed, 3 skipped`, 95.37% (80% gate) | `conductor/archive/20261214-editor-plugin-heatmap-capture-polish/verification/integrated.md` |
| e2e (real Godot headless) | `CI=true pytest tests/e2e/test_editor_plugin.py -q --no-cov` | pass — 12 tests | same |
| packaging / init / doctor | `pytest tests/unit/test_init.py tests/unit/test_doctor.py -q --no-cov` | pass — 126 tests | `verification/phase-3.md` |
| lint | `ruff check src/ tests/` | pass — `All checks passed!` | `verification/integrated.md` |
| format | `black --check src/ tests/` | pass — 206 files unchanged | same |
| typecheck / build | not configured for this track | n/a | `conductor/workflow.md` |
| full-repo E2E baseline | `CI=true pytest tests/e2e` | blocked — pre-existing unrelated native/watch E2E failures/hang | same |

## Review

- **Verdict:** `PASS`
- **Rounds:** 3
- **Fixed:** 10 findings (3 High, 4 Medium, 3 Low)
- **Accepted/deferred:** 0

## Deviations and risks

- Godot 4.7 removed `OS.find_executable()` and `String.trim_quotes()` and restricted `EditorSettings.get_setting()`; the plugin uses a `PATH` scan, `replace()`, and a `has_setting()` guard instead. Godot 4.5/4.6 compatibility is by API inspection; 4.7.2 executes.
- The headless E2E probe drives pure helpers only — `EditorInterface` is unavailable headless, so `EditorPlugin._ready()` UI wiring stays covered by source drift guards.
- Real pipe capture spawns a child in the editor; the final-drain path is tested against a real `FileAccess` at EOF rather than a live child.
- The full-repo E2E suite has pre-existing failures and a hang in native-runtime/watch modules unrelated to this track; the track-scoped E2E and the integration test in question pass in isolation.

## Follow-ups

- none

## Rollback

```bash
# Merge commit
git revert --no-edit -m 1 <merge-commit>

# Squash commit
git revert --no-edit <squash-commit>
```

No migrations or data changes: the work is confined to the bundled editor plugin
(`src/gd_tools/addons/gd-tools-editor/`), its tests, and docs. Reverting restores
the previous plugin version (`plugin.cfg` 0.9.x) and prior heatmap/dock behavior.
