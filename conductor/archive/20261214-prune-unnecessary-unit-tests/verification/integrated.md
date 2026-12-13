# Integrated Verification — Track `20261214-prune-unnecessary-unit-tests`

- **Track:** 20261214-prune-unnecessary-unit-tests — Prune unnecessary, dead-legacy, and brittle unit tests
- **Branch:** `chore/20261214-prune-unnecessary-unit-tests`
- **Base SHA:** `1a372c7230d50fb7fb37afef603d30c48fa21053`
- **Final Code Checkpoint:** `5a9e275` (`git diff --name-only 5a9e275..HEAD -- . ':!conductor'` is empty)
- **Date:** 2026-12-14
- **Result:** PASS

## Verification Strategy Coverage

| Layer | Command | Source / Execution | Exit | Summary |
| --- | --- | --- | --- | --- |
| static (lint) | `ruff check src/ tests/` | Reused from Phase 2 primary verification (checkpoint `5a9e275`, [phase-2.md](./phase-2.md)) | 0 | All checks passed |
| static (format) | `black --check src/ tests/` | Reused from Phase 2 primary verification (checkpoint `5a9e275`, [phase-2.md](./phase-2.md)) | 0 | 201 files would be left unchanged |
| unit (clean env) | `$env:CI="true"; pytest tests/unit -q` (with `TERM`/`NO_COLOR` cleared) | Reused from Phase 2 primary verification (checkpoint `5a9e275`, [phase-2.md](./phase-2.md)) | 0 | 1844 passed, 3 skipped; total line/branch coverage 94.91% (gate >= 80% line / >= 70% branch met) |
| unit (hostile env + warnings) | `$env:CI="true"; $env:NO_COLOR="1"; $env:TERM="dumb"; python -W error::SyntaxWarning -m pytest tests/unit -q` | Reused from Phase 2 primary verification (checkpoint `5a9e275`, [phase-2.md](./phase-2.md)) | 0 | 1844 passed, 3 skipped; coverage 94.91%; zero `SyntaxWarning` emitted |
| integration | `$env:CI="true"; pytest tests/integration -q --no-cov` (with `TERM`/`NO_COLOR` cleared) | Executed fresh at `c306ba7` (identical code tree to `5a9e275`) | 0 | 104 passed in 34.79s (`--no-cov` used solely because `pyproject.toml` `addopts` applies `fail_under = 80` to partial-suite runs) |
| e2e | `e2e_smoke` | Not required (only `src/gd_tools/schema.py` changed under `src/`; no runtime flows touched) | n/a | Scoped per `conductor/workflow.md` |

## Acceptance Criteria Summary

| ID | Criterion | Status | Evidence |
| --- | --- | --- | --- |
| AC-1 | `docs/gd-tools.schema.json` matches `generate_schema_text()` with no version in `description`; hardcoded `0.8.0` and `PLAN_VERSION == 9` pins removed; live Python ↔ GDScript `PROTOCOL_VERSION` parity check added | PASS | [phase-1.md](./phase-1.md), `5a9e275` |
| AC-2 | `spike/` has 0 tracked files; dead `conftest.py` GUT helpers and `test_gut_removal_guards.py` / `test_bridge_removal.py` / `test_removal_phase2.py` deleted; NFR-2 behaviors covered in owning unit suites | PASS | [phase-1.md](./phase-1.md), `ad8b7e6` |
| AC-3 | `tests/unit/test_ci_matrix.py` deleted | PASS | [phase-1.md](./phase-1.md), `ad8b7e6` |
| AC-4 | Boilerplate `*_test_stub_exit_code_2` and duplicate tests trimmed; `SyntaxWarning` eliminated; `tests/unit` passes with 0 failures normally and under `NO_COLOR=1 TERM=dumb` | PASS | [phase-2.md](./phase-2.md), `5a9e275` |
| NFR-1 | `ruff`, `black`, `tests/unit`, and `tests/integration` exit 0 | PASS | Static/unit (`5a9e275`), integration (`c306ba7`) |
| NFR-2 | Unique behavioral coverage retained for `runtime="gut"`, `GutTest` discovery, `doctor` legacy GUT advisory, `check_autoload` hint, `render_migration_report` guidance | PASS | [phase-1.md](./phase-1.md) |

## Out-of-Scope Follow-Ups

- `RM-20` captured in `conductor/roadmap.md`: `tests/integration/test_coverage_playtest_cli.py::test_coverage_run_reports_after_clean_exit` fails when `TERM=dumb` clamps Rich table width to 80 columns and truncates `playtest_subject.gd`. Left out of scope for this unit-test pruning track.
