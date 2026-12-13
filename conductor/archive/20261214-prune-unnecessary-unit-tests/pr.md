## Summary

Prunes stale version/constant pins, obsolete v0.6.0 GUT-era fixture/guard suites, and over-prescriptive CI matrix meta-tests while isolating ANSI/Rich terminal unit tests from `NO_COLOR` and `TERM=dumb`. Restores a 100% passing, warning-free `tests/unit` suite (1844 passed, 3 skipped, 94.91% coverage) across both clean and hostile terminal environments.

## Track

- **ID:** `20261214-prune-unnecessary-unit-tests`
- **Type:** `chore`
- **Spec:** [`conductor/archive/20261214-prune-unnecessary-unit-tests/spec.md`](conductor/archive/20261214-prune-unnecessary-unit-tests/spec.md)
- **Plan:** [`conductor/archive/20261214-prune-unnecessary-unit-tests/plan.md`](conductor/archive/20261214-prune-unnecessary-unit-tests/plan.md)
- **Review:** [`conductor/archive/20261214-prune-unnecessary-unit-tests/review.md`](conductor/archive/20261214-prune-unnecessary-unit-tests/review.md)

## What happened

| Phase | Goal | Result | Checkpoint | Notes |
| --- | --- | --- | --- | --- |
| 1: Version/Schema Decoupling, Dead Legacy-GUT Cleanup, and CI Matrix Removal | Decouple schema snapshots from `__version__`, remove hardcoded pins and CI matrix meta-tests, delete dead GUT fixtures/guards/files (`spike/`, `conftest.py` helpers), and keep unique behavioral checks in owning suites | verified | `ad8b7e6` | Preserved all `NFR-2` coverage in `test_config.py`, `test_native_discovery.py`, `test_doctor.py`, and `test_migration_reporter.py` |
| 2: Boilerplate Trimming, Warning Fix, and `TERM=dumb`/`NO_COLOR` Isolation | Trim stub/duplicate boilerplate tests, fix `SyntaxWarning` in `test_watch_observer.py`, and make ANSI/Rich unit tests pass deterministically under `NO_COLOR` and `TERM=dumb` | verified | `5a9e275` | `test_output.py` uses `_install_forced_console`; `test_terminal_reporter.py` uses `_clean_terminal_env`; redundant raw-ANSI-only tests consolidated |

## Requirements

- [x] `FR-1` — Decouple `generate_schema()` from `__version__`, regenerate `docs/gd-tools.schema.json`, remove `0.8.0` and `PLAN_VERSION == 9` pins, and add live Python ↔ GDScript `PROTOCOL_VERSION` parity check (test: `tests/unit/test_schema.py`, `tests/unit/test_native_protocol.py`)
- [x] `FR-2` — Remove dead vendored-GUT helpers, tracked `spike/` fixtures (268 files), and historical guard/bridge files while preserving `NFR-2` behavioral checks in owning unit suites (test: `tests/unit/test_config.py`, `tests/unit/test_doctor.py`, `tests/unit/test_native_discovery.py`, `tests/unit/test_migration_reporter.py`)
- [x] `FR-3` — Delete `tests/unit/test_ci_matrix.py`
- [x] `FR-4` — Trim stub/duplicate boilerplate tests, fix `\?` `SyntaxWarning`, and isolate ANSI/Rich unit tests from `NO_COLOR` and `TERM=dumb` (test: `tests/unit/test_output.py`, `tests/unit/test_terminal_reporter.py`, `tests/unit/test_watch_observer.py`)
- [x] `NFR-1` — `ruff check src/ tests/`, `black --check src/ tests/`, `CI=true pytest tests/unit -q`, and `CI=true pytest tests/integration -q` all exit `0`
- [x] `NFR-2` — No unique behavioral coverage dropped (`runtime="gut"`, `GutTest` discovery, `doctor` legacy GUT advisory, `check_autoload` hint, `render_migration_report` guidance)
- [x] `AC-1`..`AC-4` — All acceptance criteria verified in [integrated.md](conductor/archive/20261214-prune-unnecessary-unit-tests/verification/integrated.md)

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| static (lint) | `ruff check src/ tests/` | pass | `conductor/archive/20261214-prune-unnecessary-unit-tests/verification/integrated.md` |
| static (format) | `black --check src/ tests/` | pass | `conductor/archive/20261214-prune-unnecessary-unit-tests/verification/integrated.md` |
| unit (clean env) | `CI=true pytest tests/unit -q` | pass (1844 passed, 3 skipped; 94.91% cov) | `conductor/archive/20261214-prune-unnecessary-unit-tests/verification/integrated.md` |
| unit (`NO_COLOR=1 TERM=dumb`) | `CI=true NO_COLOR=1 TERM=dumb python -W error::SyntaxWarning -m pytest tests/unit -q` | pass (1844 passed, 3 skipped; 0 warnings) | `conductor/archive/20261214-prune-unnecessary-unit-tests/verification/integrated.md` |
| integration | `CI=true pytest tests/integration -q --no-cov` | pass (104 passed) | `conductor/archive/20261214-prune-unnecessary-unit-tests/verification/integrated.md` |
| build | `python -m build --outdir .conductor/evidence/dist` | pass | `conductor/archive/20261214-prune-unnecessary-unit-tests/review.md` |

## Review

- **Verdict:** `PASS`
- **Rounds:** 1
- **Fixed:** 0 findings
- **Accepted/deferred:** 0

## Deviations and risks

- **Subset `--no-cov` during targeted verification:** `pyproject.toml` sets `fail_under = 80` in global `addopts`, so partial `-k` or integration-only invocations exit 1 on coverage unless `--no-cov` is passed; full `tests/unit` passes the gate at `94.91%`.
- **ANSI-only test consolidation:** Standalone raw-ANSI-only tests in `test_cli.py`, `test_lint_runner.py`, `test_orchestrator.py`, and `test_test_results.py` whose semantic behavior was already covered by adjacent tests were deleted whole, keeping ANSI assertions consolidated in `test_output.py` and `test_terminal_reporter.py`.
- **Test-side Rich isolation:** `test_terminal_reporter.py` uses an autouse `_clean_terminal_env` fixture rather than modifying `src/gd_tools/coverage/terminal_reporter.py` (which is out of scope).

## Follow-ups

- `RM-20` (captured in `conductor/roadmap.md`): Isolate `tests/integration/test_coverage_playtest_cli.py::test_coverage_run_reports_after_clean_exit` from `TERM=dumb` Rich width clamping.

## Rollback

```bash
# Squash commit
git revert --no-edit <squash-commit>
```
