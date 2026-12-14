# Phase 1 verification — native runtime (FR-1..FR-4, NFR-1, NFR-2)

## Scope delivered

Touched only the two files allowed by the phase-1 brief:

- `src/gd_tools/addons/gd-tools-test/gd_tools_test.gd`
  - FR-1: `auto_free(obj)` / `autofree(obj)` / `add_child_auto_free(node, legible_unique_name := false)` / `add_child_autofree(...)` return the registered target; per-test LIFO cleanup after `after_each` frees valid non-`RefCounted` entries (in `gd_tools_test_runner.gd`).
  - FR-2: `get_orphan_node_count()`; `assert_no_new_orphans(message := "")` measures the delta from the per-test baseline minus pending unfreed out-of-tree `auto_free` subtrees and records an `assert_no_new_orphans` failure when > 0.
  - FR-4 (test side): `expect_push_error(pattern := "")` (FIFO substring matching, empty pattern matches any), `get_captured_push_errors()`, unmet expectations recorded as `expect_push_error` failures.
- `src/gd_tools/addons/gd-tools-test/gd_tools_test_runner.gd`
  - FR-3: per-test orphan baseline before `before_each`; re-measure after `after_each` + `auto_free` cleanup + integration teardown + `queue_free()`/`process_frame`; delta > 0 records `diagnostics["orphan_nodes_leaked"]` + engine warning by default, fails the test when `GD_TOOLS_STRICT_ORPHANS=1`.
  - FR-4 (runner side): logger trap (`Logger.ERROR_TYPE_ERROR`, excluding script errors) is armed around `before_each`, the body, and `after_each`; matched errors are demoted count-aware in `_finish_with_status()` so an expected `push_error()` exits 0, while unexpected errors still exit 2.
- `PROTOCOL_VERSION` / `NATIVE_PROTOCOL_VERSION` remain 4 (no protocol change).

## Manual Godot verification (Godot 4.7.2, headless native runner)

A scratch project (copy of `tests/fixtures/projects/native_test_project` + the
addon, plus a manual suite) was run through the real
`gd_tools_test_runner.gd` manifest protocol. Scenarios and outcomes:

| Scenario | Expected | Observed |
| --- | --- | --- |
| pending out-of-tree `auto_free` subtree + nested duplicate registration, `assert_no_new_orphans` | passed, no false leak | exit 0, passed |
| `autofree` alias; `RefCounted` target skipped by cleanup | passed | exit 0, passed |
| `add_child_auto_free` + `add_child_autofree` aliases | passed | exit 0, passed |
| manually freed / queued registered targets | passed (no double-free) | exit 0, passed |
| LIFO cleanup order | `["second", "first"]` | exit 0, passed |
| `expect_push_error` matched / empty pattern / 2-of-2 count | passed, exit 0 | exit 0, passed |
| leaked orphan, default mode | passed, `orphan_nodes_leaked: 1` | exit 0, passed |
| leaked orphan, `GD_TOOLS_STRICT_ORPHANS=1` | failed test | exit 1, failed (`assert_no_new_orphans` failure) |
| `assert_no_new_orphans` on a real leak | failed test | exit 1, failed |
| unmet `expect_push_error` | failed test | exit 1, failed |
| unexpected `push_error` (no expectation) | exit 2, `<engine>` error | exit 2, `engine_errors: ["unexpected boom"]` |
| 2 emitted for 1 expected (count-aware) | exit 2, one `dup` remains | exit 2, `engine_errors: ["dup"]` |
| regression: `NativeScriptErrorSuite` | exit 2, error status, rest runs | exit 2, as expected |
| regression: `NativeEngineErrorSuite` | exit 2, error status, rest runs | exit 2, as expected |
| regression: `NativeEngineDiagnosticsSuite` (unmatched `push_error`) | exit 2 | exit 2, `engine_errors: ["native engine error"]` |
| regression: `NativeLifecycleSuite` | exit 0 | exit 0, passed |

## Required verification command

```
ruff check src/ tests/ && black --check src/ tests/ && $env:CI='true'; pytest tests/unit -q
```

(run as sequenced pwsh steps with `$env:CI='true'` set first)

- `ruff check`: all checks passed.
- `black --check`: 201 files would be left unchanged.
- `pytest tests/unit -q`: **1856 passed, 3 skipped** (39.16s), coverage 94.98%.

## Notes / risks

- Default orphan mode never fails a test (AC-3/NFR-1): leak recorded in
  `diagnostics["orphan_nodes_leaked"]` plus a `push_warning`.
- Script errors keep their existing path: trap `script_errors` turn the test
  into `error` and the run into exit 2 (AC-4).
- `clear_failures()` (called mid-test by fixture suites) deliberately does not
  reset per-test `auto_free`/baseline/expectation state.
- Two GDScript pitfalls found and handled during verification: `is` on a freed
  instance raises a script error, and `"x".contains("")` is false — both are
  guarded explicitly.

## Primary verification

- **Commands run:**
  - `ruff check src/ tests/` -> exit `0` (All checks passed)
  - `black --check src/ tests/` -> exit `0` (201 files would be left unchanged)
  - `$env:CI='true'; pytest tests/unit -q` -> exit `0` (1856 passed, 3 skipped; 94.98% total coverage)
  - `$env:CI='true'; pytest tests/integration -k native --no-cov -q` -> exit `0` (3 passed, 101 deselected)
  - `$env:CI='true'; pytest -m e2e_smoke --no-cov -q` -> exit `0` (5 passed in 72.32s)
- **Result:** `verified` (note: pre-existing unrelated `protocol_version: 3` failures in 3 coverage tests in `tests/e2e/test_native_runtime.py` and Rich width truncation in `tests/integration/test_coverage_playtest_cli.py::test_coverage_run_reports_after_clean_exit` are unaffected by Phase 1 and logged as out-of-scope observations).
