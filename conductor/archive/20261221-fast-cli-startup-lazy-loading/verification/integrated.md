# Integrated Verification Report

- **Track:** 20261221-fast-cli-startup-lazy-loading
- **Branch:** t3/fast-cli-startup-lazy-loading
- **Date:** 2026-12-21
- **Base:** 5973e0c44522eca3e6eccbbc827d16081396e665 (main)
- **Head at verification:** 2e8dff49 (only `conductor/` files changed since final phase checkpoint `a3d42f9e`)

## Result

**pass**

## Freshness reuse

`git diff --name-only a3d42f9e..HEAD -- . ':!conductor'` was empty. The final phase's primary verification (§4.7) already passed on the exact same code tree, so its layers are reused:

- Static (`ruff check src/ tests/`, `black --check src/ tests/`), full unit/integration/e2e suite (`CI=true pytest`), and coverage gate: **exit 0** — 2843 passed, 18 skipped in 972.98s; total coverage 94.72% (line gate 80% reached). Source: `conductor/tracks/20261221-fast-cli-startup-lazy-loading/verification/phase-4.md` `## Primary verification`, phase 4 checkpoint `a3d42f9e` (code commit `dd953c17`).
- Phase 1-3 evidence and primary verifications remain green on the same tree (`phase-1.md`, `phase-2.md`, `phase-3.md`).

## Fresh checks on the track branch

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| e2e smoke | `CI=true pytest -m e2e_smoke -q --no-cov` | 0 | 5 passed, 2856 deselected in 67.49s |
| build | `python -m build` | 0 | Built `gd_tools_cli-1.0.0.tar.gz` and `gd_tools_cli-1.0.0-py3-none-any.whl` |

## Performance and behavior evidence

- Warm `--version`: final median 134.4 ms (`python -m gd_tools`) and 156.6 ms (`gd-tools`), both under the 250 ms target (baseline 1,038.4 ms).
- In-process `doctor.run_doctor()`: final median 20.39 ms over 9 checks, under the 400 ms target (baseline ~3 s).
- Update check: stdlib-only, non-blocking (missing cache 0.315 ms, stale 8.516 ms, fresh 8.373 ms; `requests` not imported).
- `init`: byte-identical re-init changed 0 mtimes, created 0 backups, and made 0 `copy2` calls; modified files were backed up and overwritten.
- Consolidated artifact: `.conductor/evidence/phase-4-perf-evidence.txt`.

## Evidence paths

- `conductor/tracks/20261221-fast-cli-startup-lazy-loading/verification/phase-1.md`
- `conductor/tracks/20261221-fast-cli-startup-lazy-loading/verification/phase-2.md`
- `conductor/tracks/20261221-fast-cli-startup-lazy-loading/verification/phase-3.md`
- `conductor/tracks/20261221-fast-cli-startup-lazy-loading/verification/phase-4.md`
- `conductor/tracks/20261221-fast-cli-startup-lazy-loading/verification/integrated.md`
- `.conductor/evidence/integrated-build.log` (gitignored)
