# Phase 2 Verification — Python CLI, Config, Orchestrator & Migration Scanner

- Track: 20261214-orphan-leak-detection-expect-push-error
- Phase: 2
- Date: 2026-12-14
- Branch: feat/20261214-orphan-leak-detection-expect-push-error
- Base: 2bcc2de5cb0d793897c9415133999f84db65d0b5
- Head (code): c9605b8c35e9ab512585faee665595226097c7c4
- Result: verified

## Commits

- 8c156c0a feat(config): Add strict_orphans to TestConfig
- 9e9f9fb6 feat(test): Forward strict_orphans through CLI and suites
- 1fb7091d feat(native-test): Support assert_no_new_orphans in bridge scan
- c9605b8c test(test): Cover strict_orphans config, CLI, and env forwarding

## Commands

| Layer | Command | Exit | Summary |
|-------|---------|------|---------|
| lint | `ruff check src/ tests/` | 0 | All checks passed |
| lint | `black --check src/ tests/` | 0 | 202 files would be left unchanged |
| test | `pytest tests/unit -q` (with `$env:CI='true'`) | 0 | 1874 passed, 3 skipped in 29.68s; coverage 94.99% (required 80%) |

Verification command as run (PowerShell requires the assignment before
`&&`, per brief Environment Notes):
`$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest tests/unit -q`
This is the brief's command
(`pwsh -c "ruff check src/ tests/ && black --check src/ tests/ && $env:CI='true'; pytest tests/unit -q"`)
with the `$env:CI='true';` assignment moved to the front; lint and test
steps are otherwise identical and ran in order, chained with `&&`.

Before the full run, `black` was applied to `tests/unit/test_config.py`
only (formatting of the newly added test section); `git diff --stat`
for that file confirmed insertions only (48 lines), no unrelated
reformats.

## Acceptance criteria

| ID | Criterion | Evidence | Status |
|----|-----------|----------|--------|
| AC-5 | `--strict-orphans` / `--no-strict-orphans` cleanly overrides `TestConfig.strict_orphans` and passes `GD_TOOLS_STRICT_ORPHANS=1` only when active. | `TestConfig.strict_orphans` + regenerated schema (8c156c0a); CLI flag with `default=None` resolution `effective_strict_orphans = strict_orphans if strict_orphans is not None else config.test.strict_orphans` forwarded to both watch and native paths; `strict_orphans` param threaded `run_native_test_command` -> `_run_native_test_command` -> `run_native_tests` -> `_SuiteContext` -> `_execute_suite` env `GD_TOOLS_STRICT_ORPHANS=1` only when true (9e9f9fb6). Tests: `tests/unit/test_cli_strict_orphans.py` (help surface, flag forwarded, absent defaults False, `--no-strict-orphans` overrides config True and alone is False, config used when flag absent, watch forwarding), `test_run_native_command_forwards_strict_orphans_to_orchestrator`, `test_suite_env_carries_strict_orphans_flag` / `test_suite_env_omits_strict_orphans_by_default`, `test_watch_forwards_strict_orphans_to_re_runs`, config tests in `tests/unit/test_config.py` (c9605b8c). Full unit suite green. | pass |
| AC-6 | `find_unsupported_constructs()` no longer flags `assert_no_new_orphans()`, and docs describe the new helpers and options accurately. | Phase 2 scope: `"assert_no_new_orphans"` removed from `_UNSUPPORTED_NAMES` in `src/gd_tools/native_test/bridge_scan.py` (1fb7091d); `test_assert_no_new_orphans_is_supported` in `tests/unit/test_migration_scan.py` asserts both `scan_source` and `find_unsupported_constructs` flag `assert_freed` but not `assert_no_new_orphans` (c9605b8c). Docs portion is Phase 3 (not in Phase 2 Touches). | pass (scanner); docs deferred to Phase 3 |

## Evidence paths

- `src/gd_tools/config.py` (`TestConfig.strict_orphans`)
- `docs/gd-tools.schema.json` (regenerated)
- `src/gd_tools/commands/test.py` (`--strict-orphans/--no-strict-orphans`)
- `src/gd_tools/native_test/command.py`, `src/gd_tools/native_test/orchestrator.py` (env forwarding)
- `src/gd_tools/native_test/bridge_scan.py` (unsupported-list removal)
- `tests/unit/test_config.py`, `tests/unit/test_cli_strict_orphans.py`, `tests/unit/test_native_command.py`, `tests/unit/test_native_orchestrator.py`, `tests/unit/test_migration_scan.py`, `tests/unit/test_watch_session.py`

## Deviations

- `docs/gd-tools.schema.json`: regenerated after adding
  `strict_orphans` to `TestConfig`, required by
  `tests/unit/test_schema.py` byte-identical snapshot. Regeneration
  must run with `PYTHONPATH=src`
  (`$env:PYTHONPATH='src'; python -m gd_tools config schema --output docs/gd-tools.schema.json`);
  without it, the installed gd-tools 0.10.0 in site-packages shadows
  `src/` and produces a stale schema (wrong version description, no
  `strict_orphans`). Committed in 8c156c0a.
- `src/gd_tools/watch/session.py`: outside Touches. `run_watch_mode`
  gained `strict_orphans: bool = False`, docstring, and forwarding to
  `run_native_test_command`; required so the CLI flag reaches suites
  in watch mode (brief anticipated this check). Committed in 9e9f9fb6.
- `tests/unit/test_cli_strict_orphans.py`: outside Touches. New
  dedicated CliRunner test file mirroring `test_cli_random_order.py`
  (repo precedent: per-feature CLI test files). Committed in c9605b8c.
- `tests/unit/test_watch_session.py`: outside Touches. Extended
  `_run_watch` helper with `strict_orphans` and added
  `test_watch_forwards_strict_orphans_to_re_runs` to cover the
  `watch/session.py` change. Committed in c9605b8c.

## Notes

- `PROTOCOL_VERSION` / `NATIVE_PROTOCOL_VERSION` unchanged at 4; no
  protocol fields added.
- Env var name/value mirrors the existing snapshot-update path
  exactly: set to `"1"` only when effective strict mode is on, absent
  otherwise; the GDScript runner (Phase 1) treats only `"1"` as on.
- Default behavior unchanged: `strict_orphans` defaults to `False`
  in config, CLI, command, orchestrator, and watch session, so
  orphan leaks warn (Phase 1 behavior) unless explicitly enabled.

## Primary verification

- **Commands run:**
  - `$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest tests/unit -q` -> exit `0` (All checks passed; 202 files unchanged; 1874 passed, 3 skipped; 94.99% total coverage)
- **Deviations reviewed:** `docs/gd-tools.schema.json` (required by `test_schema.py`), `src/gd_tools/watch/session.py` + `tests/unit/test_watch_session.py` (watch-mode forwarding), `tests/unit/test_cli_strict_orphans.py` (dedicated CLI flag test module matching repo convention). All accepted as minimal and necessary.
- **Result:** `verified`
