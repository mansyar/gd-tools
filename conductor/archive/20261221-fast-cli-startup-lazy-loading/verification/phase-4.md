# Phase 4 Verification — Idempotent Init Copies and Full Regression Gate

- **Track:** 20261221-fast-cli-startup-lazy-loading
- **Phase:** 4 — Idempotent Init Copies and Full Regression Gate
- **Date:** 2026-12-21
- **Branch:** t3/fast-cli-startup-lazy-loading
- **Base commit:** 924219b2
- **Head commit:** dd953c17 (evidence file committed on top)
- **Result:** verified

## Commands

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| test-first | `pytest tests/unit/test_init.py tests/integration/test_init_integration.py -q --no-cov` | 1 | 4 new mtime-preservation tests failed as expected (84 passed) |
| unit/integration | `pytest tests/unit/test_init.py tests/integration/test_init_integration.py -q --no-cov` | 0 | 88 passed in 2.58s |
| static | `ruff check src/ tests/` | 0 | All checks passed |
| static | `black --check src/ tests/` | 0 | 234 files unchanged |
| full gate | `ruff check src/ tests/ && black --check src/ tests/ && pytest` (`CI=true`) | 0 | 2843 passed, 18 skipped in 972.98s (16:12); coverage 94.72% (gate 80%) |
| evidence | `init` idempotency harness + warm CLI/doctor re-measurement | 0 | Identical re-init: 18 tracked files, 0 mtime changes, 0 backups, 0 `copy2` calls; modified file: backup + overwrite (2 `copy2` calls) |

### Verification command note

Run in PowerShell as `$env:CI='true'` followed by the exact chain
`ruff check src/ tests/ && black --check src/ tests/ && pytest`. The command
ran synchronously in the foreground, exceeded the 600 s tool timeout, was
moved to the background by the harness, and was waited on until completion;
the recorded exit code is 0 from the full test run.

## Acceptance Criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| FR-7 | `init` avoids rewriting byte-identical managed addon files while preserving backup-on-diff, overwrite-on-diff, missing-file copy, stale removal, and version stamping across coverage, native-test, and editor installers. | `src/gd_tools/init.py`: shared `_install_addon_file` byte comparison and `_write_version_file` skip-when-current used by `install_coverage_addon`, `install_native_test_addon`, `install_editor_plugin`; existing backup/missing/stale/version tests plus new idempotency tests all pass. | passed |
| NFR-7 | Line coverage >= 80% and branch coverage >= 70% (global gate). | Full `pytest` run: total coverage 94.72%, `Required test coverage of 80.0% reached`; `src/gd_tools/init.py` 99% (2 missed statements, 1 partial branch). | passed |
| AC-10 | Byte-identical re-init preserves file mtimes and creates no backups; modified files are backed up and overwritten; missing files copied; stale files removed; version stamps intact. | New tests `test_install_coverage_addon_preserves_mtime_when_identical`, `test_install_coverage_addon_updates_mtime_when_modified`, `test_install_native_test_addon_preserves_mtime_when_identical`, `test_install_editor_plugin_preserves_mtime_when_identical`, `test_install_editor_plugin_backs_up_and_overwrites_modified_file`, `test_init_identical_rerun_preserves_addon_mtimes`; harness recorded in `.conductor/evidence/phase-4-perf-evidence.txt`. | passed |
| AC-12 | Full static/unit/integration/e2e suite passes and before/after performance evidence is recorded. | Exit 0 full gate: 2843 passed, 18 skipped, coverage 94.72%; consolidated evidence `.conductor/evidence/phase-4-perf-evidence.txt` (reuses Phase 1-3 baselines plus Phase 4 re-measurements). | passed |

## Evidence Paths

- `conductor/tracks/20261221-fast-cli-startup-lazy-loading/verification/phase-4.md` (this file)
- `.conductor/evidence/phase-4-perf-evidence.txt` (consolidated baseline vs final perf and init idempotency evidence)
- `.conductor/evidence/phase-4-verification.log` (full verification command output; gitignored)
- `.conductor/evidence/phase-1-startup-timing.txt`, `.conductor/evidence/phase-2-update-check.txt`, `.conductor/evidence/phase-3-doctor-timing.json` (prior-phase baselines reused)

## Deviations

None. All edits are within the phase Touches: `src/gd_tools/init.py`, `tests/unit/test_init.py`, `tests/integration/test_init_integration.py`.

## Notes

- A shared `_install_addon_file` helper reads bundled bytes once and skips the copy iff the destination exists and its bytes match exactly; differing destinations are backed up to `.backups/<name>.bak` with the existing warning text before overwrite; missing destinations are copied.
- A shared `_write_version_file` helper skips writing `_version.txt` only when it already equals the current `"{version}\n"` stamp, so re-init over an up-to-date addon rewrites nothing while a stale/missing stamp is still written.
- Final warm timings re-measured: `python -m gd_tools --version` median 134.4 ms (target <= 250 ms), `gd-tools --version` median 156.6 ms; in-process `doctor.run_doctor()` median 20.39 ms over 9 checks (target <= 400 ms); `import gd_tools.update_check` does not load `requests`.
- Task commit: `dd953c17` (`perf(init): skip rewriting byte-identical addon files`), plus this evidence file commit.

## Primary verification

- Reviewed full-gate evidence: `ruff check src/ tests/`, `black --check src/ tests/`, and `CI=true pytest` exited 0 with 2843 passed, 18 skipped in 972.98s and total coverage 94.72% (gate 80% reached).
- `phase_guard.py --phase 4 --reported-commits dd953c17,a3d42f9e --phase-base 924219b2`: `ok: true`, clean tree, no touches/state/secret violations.
- Confirmed consolidated evidence `.conductor/evidence/phase-4-perf-evidence.txt`: warm `--version` final median 134.4 ms (target <= 250 ms), in-process doctor median 20.39 ms (target <= 400 ms), update check stdlib/non-blocking, and init identical re-init changes 0 mtimes / 0 backups / 0 copy2 calls while modified files back up and overwrite.
- Verdict: verified; all four phases complete.