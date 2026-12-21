## Summary

Refactors the `gd-tools` CLI hot paths without changing user-facing behavior: lazy Click command loading, a static `_version.py`, zero-dependency project-root/config imports, a non-blocking stdlib update check, in-process Godot version caching and parallel `doctor` checks, and idempotent `init` addon copies. Warm `--version` drops from ~1,038 ms to ~134 ms and `doctor` from ~3 s to ~20 ms.

## Track

- **ID:** `20261221-fast-cli-startup-lazy-loading`
- **Type:** `refactor`
- **Spec:** [`conductor/archive/20261221-fast-cli-startup-lazy-loading/spec.md`](conductor/archive/20261221-fast-cli-startup-lazy-loading/spec.md)
- **Plan:** [`conductor/archive/20261221-fast-cli-startup-lazy-loading/plan.md`](conductor/archive/20261221-fast-cli-startup-lazy-loading/plan.md)
- **Review:** [`conductor/archive/20261221-fast-cli-startup-lazy-loading/review.md`](conductor/archive/20261221-fast-cli-startup-lazy-loading/review.md)

## What happened

| Phase | Goal | Result | Checkpoint | Notes |
| --- | --- | --- | --- | --- |
| 1: Lazy CLI Loading, Static Version, Lightweight Config Imports | Lazy Click dispatch, static version, zero-dep project root, lazy config imports | verified | `aefd3a5f` | Warm `--version` 773.5 ms -> 144.2 ms |
| 2: Non-blocking Stdlib Update Check | stdlib `urllib.request` refresh worker, atomic cache, remove `requests`, docs | verified | `3d06457d` | Update check missing/stale/fresh all < 9 ms; `requests` removed |
| 3: Godot Version Cache and Parallel In-Process Doctor | Cache `godot --version` by path/mtime/size; parallel doctor + in-process gdtoolkit | verified | `240c8e9b` | In-process doctor median 23.50 ms |
| 4: Idempotent Init Copies and Full Regression Gate | Skip copy on identical addon files; full static/unit/integration/e2e gate + perf evidence | verified | `a3d42f9e` | 2843 passed, 18 skipped, 94.72% coverage; identical re-init 0 mtime changes |

## Requirements

- [x] `FR-1` — Lazy `GdToolsGroup` resolves commands without importing uninvoked command modules (`tests/unit/test_cli.py`, `tests/unit/test_cli_json.py`)
- [x] `FR-2` — Static `src/gd_tools/_version.py` maintained by Commitizen (`tests/unit/test_version.py`)
- [x] `FR-3` — Zero-dep `project_root.py`, lazy `config.py` imports, `addon_check` avoids `config` (`tests/unit/test_project_root.py`, `tests/unit/test_config.py`, `tests/unit/test_addon_check.py`)
- [x] `FR-4` — Non-blocking stdlib update check with atomic cache refresh (`tests/unit/test_update_check.py`)
- [x] `FR-5` — Godot version cache keyed by `(path, mtime_ns, size)` (`tests/unit/test_godot.py`)
- [x] `FR-6` — Single `GodotInfo` resolution, in-process gdtoolkit check, parallel deterministic doctor (`tests/unit/test_doctor.py`)
- [x] `FR-7` — Idempotent addon copies in `init` across installers (`tests/unit/test_init.py`, `tests/integration/test_init_integration.py`)
- [x] `FR-8` — Removed `requests` runtime dependency and refreshed update-check docs
- [x] `NFR-1` — Warm `--version` 134.4 ms median (target <= 250 ms; baseline 1,038.4 ms)
- [x] `NFR-2` — Warm in-process doctor 20.39 ms median (target <= 400 ms; baseline ~3 s)
- [x] `NFR-3` — Python 3.10+ compatibility, unchanged flags/exit codes/output/JSON schema/public imports
- [x] `NFR-4` — Background refresh never blocks, silent, offline/corrupt tolerant, atomic cache
- [x] `NFR-5` — Deterministic doctor result order/contents and thread-safe Godot cache
- [x] `NFR-6` — Cross-platform process creation flags/fallback and pathlib handling
- [x] `NFR-7` — `ruff`, `black --check`, full `CI=true pytest`, coverage 94.72% (line 80 / branch 70 gates)
- [x] `AC-1` — Import isolation proven for `--version`/`--help` and single subcommand invocation
- [x] `AC-2` — Help/version/completion/unknown-command/JSON root parse behavior preserved
- [x] `AC-3` — `__version__` matches `pyproject.toml`, no `importlib.metadata` at import time
- [x] `AC-4` — `config` re-exports preserved; `project_root` loads no heavy deps
- [x] `AC-5` — Stdlib import, fresh-cache notice without network, one detached refresh on missing/stale/corrupt, suppressions preserved
- [x] `AC-6` — Atomic cache write, silent failures, CLI output/exit unaffected
- [x] `AC-7` — Godot version cached/invalidated on path/mtime/size; error messages preserved
- [x] `AC-8` — Doctor resolves Godot once, no gdlint/gdformat subprocess, concurrent canonical order, exception isolation
- [x] `AC-9` — Doctor human/JSON output, exit codes, and `--fix` behavior preserved
- [x] `AC-10` — Identical re-init preserves mtime and creates no backups; modified/missing/stale/version-stamp behavior preserved
- [x] `AC-11` — `requests` absent from source imports and dependencies; no docs instruct mocking `requests.get`
- [x] `AC-12` — Full quality gates pass and before/after performance evidence recorded

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| unit/integration/e2e | `CI=true pytest` | pass (2843 passed, 18 skipped, 94.72% coverage) | `conductor/archive/20261221-fast-cli-startup-lazy-loading/verification/phase-4.md` |
| e2e smoke | `CI=true pytest -m e2e_smoke -q --no-cov` | pass (5 passed) | `conductor/archive/20261221-fast-cli-startup-lazy-loading/verification/integrated.md` |
| lint | `ruff check src/ tests/` | pass | `conductor/archive/20261221-fast-cli-startup-lazy-loading/verification/phase-4.md` |
| format | `black --check src/ tests/` | pass | `conductor/archive/20261221-fast-cli-startup-lazy-loading/verification/phase-4.md` |
| build | `python -m build` | pass (sdist + wheel) | `conductor/archive/20261221-fast-cli-startup-lazy-loading/verification/integrated.md` |

## Review

- **Verdict:** `PASS WITH FINDINGS`
- **Rounds:** 1
- **Fixed:** 2 findings (F1 Medium Windows creation flag; F5 Low docs dependency graph)
- **Accepted/deferred:** 3 Low (F2, F3, F4 — see `review.md`)

## Deviations and risks

- Phase-local verification used `--no-cov` for targeted subsets because the project-wide `fail_under=80` coverage gate applies to the full suite; the full `CI=true pytest` gate passed in Phase 4 and integrated verification.
- Review fix F1 changed Windows background refresh to `CREATE_NO_WINDOW` alone (Win32 ignores it when combined with `DETACHED_PROCESS`).
- Low follow-ups F2 (lazy help parity test), F3 (dynamic command registration/documentation), F4 (sentinel type cleanup) remain non-blocking.

## Follow-ups

- None blocking; three Low maintainability findings recorded in `review.md`.

## Rollback

```bash
# Merge commit
git revert --no-edit -m 1 <merge-commit>

# Squash commit
git revert --no-edit <squash-commit>
```

Reverting restores eager imports, synchronous `requests` update check, uncached Godot probing, serial doctor checks, and unconditional addon copies. No data migration or persistent state format changed (update-check cache path/format remains compatible).
