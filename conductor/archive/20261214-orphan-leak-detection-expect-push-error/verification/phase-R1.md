# Phase R1 Verification — Review Fixes (`M-1`, `L-1`, `L-2`)

- **Track:** `20261214-orphan-leak-detection-expect-push-error`
- **Branch:** `feat/20261214-orphan-leak-detection-expect-push-error`
- **Date:** `2026-12-14`
- **Result:** `verified`

## Findings Resolved

- **`M-1` (`src/gd_tools/native_test/orchestrator.py`):** `_execute_suite()` now pops `GD_TOOLS_STRICT_ORPHANS` when `context.strict_orphans` is `False`, preventing inherited parent-environment leakage. Added regression test `test_suite_env_clears_inherited_strict_orphans_when_disabled` in `tests/unit/test_native_orchestrator.py`.
- **`L-1` (`src/gd_tools/addons/gd-tools-test/gd_tools_test.gd`):** `auto_free(obj)` now checks `obj == null or typeof(obj) != TYPE_OBJECT or not is_instance_valid(obj)` before any `is` check, avoiding GDScript script errors when passed an already-freed instance. Added `test_auto_free_passed_already_freed_target_is_ignored` in `orphan_autofree_suite.gd` and `ORPHAN_AUTOFREE_PASSING_METHODS` in `tests/e2e/test_native_runtime.py`.
- **`L-2` (`docs/gut-migration.md`):** Restored `assert_push_error()` in the "Constructs" column of the "What has no native equivalent" table to match `bridge_scan.py` (`_UNSUPPORTED_NAMES` still flags `assert_push_`).

## Verification Commands

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| Static (lint) | `ruff check src/ tests/` | 0 | All checks passed |
| Static (format) | `black --check src/ tests/` | 0 | 202 files would be left unchanged |
| Unit | `$env:CI='true'; pytest tests/unit -q` | 0 | 1875 passed, 3 skipped; 94.99% coverage |
| E2E (feature) | `$env:CI='true'; pytest tests/e2e/test_native_runtime.py -k 'orphan or push_error or auto_free' --no-cov -q` | 0 | 8 passed, 59 deselected in 41.14s |
| E2E (smoke) | `$env:CI='true'; pytest -m e2e_smoke --no-cov -q` | 0 | 5 passed, 2146 deselected in 78.26s |
