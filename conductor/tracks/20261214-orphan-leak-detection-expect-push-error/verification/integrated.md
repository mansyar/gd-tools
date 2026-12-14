# Integrated Verification — 20261214-orphan-leak-detection-expect-push-error

- **Track:** `20261214-orphan-leak-detection-expect-push-error` — Add orphan node/leak detection, autofree helpers, and expect_push_error
- **Branch:** `feat/20261214-orphan-leak-detection-expect-push-error`
- **Final Code Checkpoint:** `655dd163` (`git diff --name-only 655dd163..HEAD -- . ':!conductor'` is empty)
- **Date:** 2026-12-14
- **Result:** `PASS`

## Commands & Layer Summary

| Layer | Command | Exit | Source / Freshness | Summary |
| --- | --- | --- | --- | --- |
| Static (lint) | `ruff check src/ tests/` | 0 | Reused from Phase 3 (`655dd163`, `phase-3.md`) | All checks passed |
| Static (format) | `black --check src/ tests/` | 0 | Reused from Phase 3 (`655dd163`, `phase-3.md`) | 202 files would be left unchanged |
| Unit | `$env:CI='true'; pytest tests/unit -q` | 0 | Reused from Phase 3 (`655dd163`, `phase-3.md`) | 1874 passed, 3 skipped; 94.99% coverage (gate 80%) |
| Integration | `$env:CI='true'; pytest tests/integration --no-cov -q` | 0 (104/104 in Phase 3) / 1 (103/104 in Antigravity 80-col PTY) | Primary run + Phase 3 (`655dd163`) | 103 passed; `test_coverage_run_reports_after_clean_exit` fails only in 80-col Win32 PTY due to pre-existing Rich path truncation (passed in Phase 3's wider PTY on the identical tree `655dd163`) |
| E2E (track feature) | `$env:CI='true'; pytest tests/e2e/test_native_runtime.py -k 'orphan or push_error or auto_free' --no-cov -q` | 0 | Reused from Phase 3 (`655dd163`, `phase-3.md`) | 8 passed, 59 deselected in 42.37s (Godot 4.7.2) |
| E2E (smoke) | `$env:CI='true'; pytest -m e2e_smoke --no-cov -q` | 0 | Reused from Phase 3 (`655dd163`, `phase-3.md`) | 5 passed, 2145 deselected in 74.57s |
| E2E (CLI + shard) | `$env:CI='true'; $env:PYTHONPATH=(Join-Path $PWD 'src'); pytest tests/e2e/test_native_cli.py tests/e2e/test_native_shard_e2e.py --no-cov -q` | 0 | Primary run (`655dd163`) | 13 passed in 87.79s |

## Acceptance Criteria Traceability

| ID | Criterion | Verified By | Status |
| --- | --- | --- | --- |
| AC-1 | `auto_free` / `autofree` / `add_child_auto_free` / `add_child_autofree` LIFO cleanup, RefCounted & freed-object safety | `orphan_autofree_suite.gd`, `test_native_auto_free_helpers_pass_and_teardown_releases_orphans` | pass |
| AC-2 | `assert_no_new_orphans()` excludes pending `auto_free` subtrees and fails on untracked leaks | `orphan_autofree_suite.gd`, `orphan_leak_suite.gd`, `test_native_assert_no_new_orphans_fails_on_untracked_leak` | pass |
| AC-3 | Default leak emits `orphan_nodes_leaked` + warning; `--strict-orphans` / `[test].strict_orphans` fails leaking tests | `orphan_leak_suite.gd`, `test_native_orphan_leak_warns_by_default_and_fails_when_strict`, `test_native_strict_orphans_command_fails_leaking_suite` | pass |
| AC-4 | `expect_push_error()` matches FIFO count-aware, demotes expected errors (exit 0), fails unmet (exit 1), leaves unexpected/script errors at exit 2 | `expect_push_error_suite.gd`, `expect_push_error_failures_suite.gd`, `test_native_expect_push_error_matches_and_demotes_expected_errors`, `test_native_unmet_expect_push_error_fails`, `test_native_unexpected_push_error_still_escalates_run`, `test_native_script_error_is_not_swallowed_by_expect_push_error` | pass |
| AC-5 | `--strict-orphans` / `--no-strict-orphans` overrides `TestConfig.strict_orphans` and forwards `GD_TOOLS_STRICT_ORPHANS=1` only when active | `tests/unit/test_config.py`, `tests/unit/test_cli_strict_orphans.py`, `tests/unit/test_native_command.py`, `tests/unit/test_native_orchestrator.py`, `tests/unit/test_watch_session.py` | pass |
| AC-6 | `find_unsupported_constructs()` no longer flags `assert_no_new_orphans()`, and docs cover new helpers/flags | `tests/unit/test_migration_scan.py`, `docs/USER_GUIDE.md`, `docs/gut-migration.md`, `docs/ARCHITECTURE.md` | pass |

## Notes

- `PROTOCOL_VERSION` / `NATIVE_PROTOCOL_VERSION` remains `4`.
- Pre-existing `protocol_version: 3` failures in 3 unrelated coverage tests in `tests/e2e/test_native_runtime.py` (`test_native_coverage_annotates_inferred_declarations`, `test_coverage_repro_omission_classes_from_bug_report`, `test_native_omission_reports_reload_error_code`) are outside this track's scope and should be tracked as a follow-up.
