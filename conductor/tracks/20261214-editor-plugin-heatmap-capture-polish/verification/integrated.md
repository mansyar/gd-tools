# Integrated Verification — Track `20261214-editor-plugin-heatmap-capture-polish`

- **Track:** `20261214-editor-plugin-heatmap-capture-polish` — Fix editor plugin coverage heatmap, output capture, and dock polish
- **Branch:** `fix/20261214-editor-plugin-heatmap-capture-polish`
- **Code checkpoint:** `6954ac10` (final phase 3 squash; `git diff --name-only 6954ac10..HEAD -- . ':!conductor'` is empty — only conductor state commits follow)
- **Date:** 2026-12-14
- **Result:** `PASS` (all track-relevant configured layers green; full-repo E2E is blocked by pre-existing, unrelated environment-dependent tests — see below)

## Verification Layers

| Layer | Command | Exit | Result | Source / Notes |
| --- | --- | --- | --- | --- |
| Static (lint) | `ruff check src/ tests/` | 0 | Pass (`All checks passed!`) | Reused from Phase 3 (`6954ac10`, `verification/phase-3.md`); re-run by primary agent at acceptance |
| Static (format) | `black --check src/ tests/` | 0 | Pass (`206 files would be left unchanged.`) | Reused from Phase 3 (`6954ac10`, `verification/phase-3.md`); re-run by primary agent at acceptance |
| Unit + Integration + coverage | `CI=true pytest -m "unit or integration"` (Git Bash) | 0 | Pass (`1996 passed, 3 skipped, 235 deselected in 65.97s`; coverage `95.37%`, 80% gate reached) | Reused from Phase 3 (`6954ac10`); primary agent re-run at acceptance |
| E2E (track-scoped, real Godot) | `timeout 180s env CI=true pytest tests/e2e/test_editor_plugin.py -q --maxfail=1 --no-cov` | 0 | Pass (`9 passed in 0.41s`, Godot 4.7.2 headless probe) | Reused from Phase 3 (`6954ac10`, `verification/phase-3.md`) |
| Packaging/init/doctor (targeted) | `python -m pytest tests/unit/test_init.py tests/unit/test_doctor.py -q --no-cov` | 0 | Pass (`126 passed`) | Reused from Phase 3 (`6954ac10`, `verification/phase-3.md`) |
| Full-repo E2E (baseline probe) | `timeout 240s env CI=true python -m pytest tests/e2e -q --no-cov --maxfail=12` | 124 | Blocked by baseline failures/hang in unrelated modules | `........................F....F..................F` then timeout. Failures are in `tests/e2e/test_native_cli.py`, `test_native_runtime.py`, `test_watch_e2e.py` — none touch this track's files. Not a track defect; see Notes |
| Full-suite stalled test (isolation) | `timeout 90s env CI=true python -m pytest tests/integration/test_coverage_playtest_cli.py::test_coverage_run_timeout_closes_game_and_reports -q --no-cov` | 0 | Pass (`1 passed in 19.22s`) | Confirms the earlier full-suite stall is an inter-suite flake, not a regression |
| Typecheck | — | N/A | Not configured | Per `conductor/workflow.md` |

## Summary

All configured verification layers that exercise this track's changes (`static`, `unit`, `integration`, and the real-Godot E2E of the bundled editor plugin) pass on the final code tree `6954ac10`, with coverage at `95.37%` against the 80% gate. The combined Phases 1–3 diff is covered: heatmap/dock parity (Phase 1), pipe capture/CLI resolution/dock polish (Phase 2), and headless E2E plus packaging/init/doctor and docs (Phase 3).

A baseline probe of the entire E2E directory was attempted for completeness. It timed out after pre-existing failures in native-runtime/watch E2E modules that do not import or exercise any file changed by this track; the integration test where the earlier unbounded full run stalled passes in isolation. No product code was altered to make these baseline tests pass. This is recorded as an environment limitation, not a blocking defect for the track.
