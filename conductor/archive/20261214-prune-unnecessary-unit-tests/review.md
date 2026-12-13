# Review: Prune unnecessary, dead-legacy, and brittle unit tests

- **Track:** `20261214-prune-unnecessary-unit-tests`
- **Type:** `chore`
- **Branch:** `chore/20261214-prune-unnecessary-unit-tests`
- **Range:** `1a372c7230d50fb7fb37afef603d30c48fa21053..fabc0a554f889225b0b4e475d492686b183b0814`
- **Date:** `2026-12-14T02:31:00+11:00`
- **Verdict:** `PASS`

## Summary

Independent read-only review verified all 28 non-conductor/non-spike file changes (`24` modified, `4` deleted) plus the complete removal of `spike/` (268 tracked files deleted). `generate_schema()` in `src/gd_tools/schema.py` is decoupled from `__version__` and matches `docs/gd-tools.schema.json`; stale `0.8.0` and `PLAN_VERSION == 9` pins are removed while `test_native_protocol.py` enforces live Python ↔ GDScript `PROTOCOL_VERSION` parity; dead vendored-GUT helpers, `test_gut_removal_guards.py`, `test_bridge_removal.py`, `test_removal_phase2.py`, and `test_ci_matrix.py` are removed with all NFR-2 behaviors retained in their owning unit suites; boilerplate stub/duplicate tests are trimmed; the `\?` `SyntaxWarning` in `test_watch_observer.py` is fixed; and all 1844 unit tests pass deterministically under both clean and `NO_COLOR=1 TERM=dumb` environments. Volume strategy: small/medium code diff (`151` insertions, `1025` deletions excluding the wholesale `spike/` deletion and `conductor/` artifacts), reviewed in full.

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| test (unit, clean env) | `CI=true pytest tests/unit -q` | pass (1844 passed, 3 skipped) | [integrated.md](./verification/integrated.md) / [phase-2.md](./verification/phase-2.md) |
| test (unit, `NO_COLOR=1 TERM=dumb` + `-W error::SyntaxWarning`) | `CI=true NO_COLOR=1 TERM=dumb python -W error::SyntaxWarning -m pytest tests/unit -q` | pass (1844 passed, 3 skipped, 0 warnings) | [integrated.md](./verification/integrated.md) / [phase-2.md](./verification/phase-2.md) |
| test (integration) | `CI=true pytest tests/integration -q --no-cov` | pass (104 passed) | [integrated.md](./verification/integrated.md) |
| coverage | `CI=true pytest tests/unit -q` | pass (94.91% total; >=80% line, >=70% branch) | [phase-2.md](./verification/phase-2.md) |
| lint | `ruff check src/ tests/` | pass | [integrated.md](./verification/integrated.md) |
| format check | `black --check src/ tests/` | pass (201 files unchanged) | [integrated.md](./verification/integrated.md) |
| typecheck | `echo 'no typecheck configured'` (none configured in `workflow.md`) | n/a | `conductor/workflow.md` |
| build | `python -m build --outdir .conductor/evidence/dist` | pass (`gd_tools_cli-0.10.0` sdist + wheel) | Primary run |

## Requirements

| ID | Implemented by | Verified by | Status |
| --- | --- | --- | --- |
| FR-1 | P1.T1, P1.T2 | `src/gd_tools/schema.py:38`, `docs/gd-tools.schema.json:197`, `tests/unit/test_schema.py:74-92`, `tests/unit/test_version.py`, `tests/unit/test_native_protocol.py:195-211` | covered |
| FR-2 | P1.T3 | `conftest.py`, `tests/unit/test_godot_requirement.py`, `git ls-files spike` (0), `tests/unit/test_native_discovery.py:141-151`, `tests/unit/test_config.py:97-116`, `tests/unit/test_doctor.py:519-597`, `tests/unit/test_migration_reporter.py:142-151` | covered |
| FR-3 | P1.T4 | `tests/unit/test_ci_matrix.py` deleted | covered |
| FR-4 | P2.T1, P2.T2 | `tests/unit/test_main.py`, `tests/unit/test_package.py`, `tests/unit/test_errors.py`, `tests/unit/test_watch_observer.py:205`, `tests/unit/test_output.py:28-46`, `tests/unit/test_terminal_reporter.py:20-33`, `test_cli.py`, `test_lint_runner.py`, `test_orchestrator.py`, `test_test_results.py` | covered |
| NFR-1 | P1.T1–P2.T2 | [integrated.md](./verification/integrated.md) (`ruff`, `black`, `tests/unit`, `tests/integration` exit 0) | covered |
| NFR-2 | P1.T3 | `test_config.py:97-116`, `test_native_cli.py:103-120`, `test_native_discovery.py:141-151`, `test_doctor.py:519-597,713-725`, `test_migration_reporter.py:142-151` | covered |
| AC-1 | P1.T1, P1.T2 | [phase-1.md](./verification/phase-1.md) | covered |
| AC-2 | P1.T3 | [phase-1.md](./verification/phase-1.md) | covered |
| AC-3 | P1.T4 | [phase-1.md](./verification/phase-1.md) | covered |
| AC-4 | P2.T1, P2.T2 | [phase-2.md](./verification/phase-2.md) | covered |

## Findings

### Critical

- <none>

### High

- <none>

### Medium

- <none>

### Low

- <none>

## Overrides

- <none>

## Plan compliance

- Phase 1 (`ad8b7e6`) and Phase 2 (`5a9e275`) are both `verified` with checkpoints and evidence files; all 18 tasks are `[x]`.
- `git diff --name-status 1a372c7..HEAD -- . ':!conductor' ':!spike'` matches the union of Phase 1 and Phase 2 `Touches` exactly (24 modified, 4 deleted, plus 268 deleted `spike/` files).

## Out of scope

- Integration test `tests/integration/test_coverage_playtest_cli.py::test_coverage_run_reports_after_clean_exit` under `TERM=dumb` (captured as follow-up `RM-20` in `conductor/roadmap.md`).

## Debt

- <none>

## Doc sync

none — no review fixes were required; no behavior or contract changes.

## History

| Round | Verdict | Critical | High | Medium | Low | Fixed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | PASS | 0 | 0 | 0 | 0 | 0 |
