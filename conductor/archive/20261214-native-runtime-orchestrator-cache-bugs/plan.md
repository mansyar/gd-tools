# Fix critical native test runtime, orchestrator, and cache bugs — Implementation Plan

> **Branch:** `fix/20261214-native-runtime-orchestrator-cache-bugs`
> **Base:** `main` @ `9b5b1266e5c8f599acf0494c53d9bba95eba63e8`
>
> Phase states are `pending`, `in_progress`, `verified`, `failed`, or `blocked`.
> Only the primary agent writes this file. Phase subagents report results and the
> primary records them.
>
> *Pre-existing baseline note:* Two unrelated unit tests on `main`
> (`tests/unit/test_version.py::test_package_version_is_0_8_0` and
> `tests/unit/test_schema.py::test_checked_in_schema_snapshot_is_current`) are
> pre-existing failures tracked in `RM-6`; do not modify `pyproject.toml`,
> `schema.py`, or those unrelated tests in this track.

## Phase 1: GDScript Runtime Signals, Argument Assertions, Diff & `%` Precedence

- **Goal:** Fix parameterized `wait_for_signal`, strict empty `[]` argument matching, LCS snapshot diff direction, and `%` operator precedence crashes in `gd_tools_test.gd` and `gd_tools_test_context.gd`.
- **Depends on:** none
- **Covers:** FR-1, FR-2, FR-3, FR-4, NFR-1, NFR-2, AC-1, AC-2, AC-3, AC-4
- **Touches:** `src/gd_tools/addons/gd-tools-test/gd_tools_test.gd`, `src/gd_tools/addons/gd-tools-test/gd_tools_test_context.gd`, `tests/e2e/test_native_runtime.py`, `tests/e2e/test_native_integration.py`, `tests/e2e/test_native_snapshot.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/integration/test_coverage_instrumentation_parses.py tests/e2e/test_native_runtime.py tests/e2e/test_native_integration.py tests/e2e/test_native_snapshot.py -q`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** 9d88719
- **Evidence:** conductor/tracks/20261214-native-runtime-orchestrator-cache-bugs/verification/phase-1.md

- [x] **P1.T1: Support parameterized signals in `GdToolsTest.wait_for_signal` and `GdToolsTestContext.wait_for_signal`** — covers: FR-1, AC-1
  - [x] **P1.T1.1: Write failing E2E regression tests for 0-arg, 1-arg, and multi-arg signals (plus timeout cleanup) in `tests/e2e/test_native_runtime.py` and `tests/e2e/test_native_integration.py`**
  - [x] **P1.T1.2: Implement signal arity inspection, `.unbind(arg_count)` binding, and stored-callable disconnect cleanup in `gd_tools_test.gd` and `gd_tools_test_context.gd`**
- [x] **P1.T2: Enforce strict zero-arg matching for `[]` in spy/signal assertions and fix `%` precedence crashes** — covers: FR-2, FR-4, AC-2, AC-4
  - [x] **P1.T2.1: Write failing E2E regression tests in `tests/e2e/test_native_runtime.py` for `assert_call_arguments(..., [])`, `assert_signal_emitted_with_args(..., [])`, default `stub()` fallback, and unwatched-target `assert_signal_emitted` guidance failure**
  - [x] **P1.T2.2: Fix `_gd_tools_args_match()`, `assert_signal_emitted_with_args()`, and `%` parenthesization in `gd_tools_test.gd`**
- [x] **P1.T3: Fix inverted LCS snapshot diff direction** — covers: FR-3, AC-3
  - [x] **P1.T3.1: Write/update failing E2E regression tests in `tests/e2e/test_native_snapshot.py` verifying `- <stored>` and `+ <rendered>` output on line replacement and deletion**
  - [x] **P1.T3.2: Swap the inverted LCS backtrack branches in `_gd_tools_snapshot_diff()` in `gd_tools_test.gd`**

<!--
The primary appends after acceptance:
**Result:** verified
**Checkpoint:** <short-sha>
**Evidence:** conductor/tracks/20261214-native-runtime-orchestrator-cache-bugs/verification/phase-1.md
-->

## Phase 2: Preflight `use_parameters` Case Selector & Runner Error Precedence

- **Goal:** Fix single-case `--test "test_foo[case]"` selection for `use_parameters` tests and ensure suite `error` status dominates `failed`/`timeout` in `gd_tools_test_runner.gd`.
- **Depends on:** none
- **Covers:** FR-5, FR-6, NFR-1, NFR-2, AC-5, AC-6
- **Touches:** `src/gd_tools/addons/gd-tools-test/gd_tools_test_preflight.gd`, `src/gd_tools/addons/gd-tools-test/gd_tools_test_runner.gd`, `tests/unit/test_native_preflight.py`, `tests/e2e/test_native_preflight.py`, `tests/e2e/test_native_cli.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/integration/test_coverage_instrumentation_parses.py tests/unit/test_native_preflight.py tests/e2e/test_native_preflight.py tests/e2e/test_native_cli.py -q`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** 1f96f36
- **Evidence:** conductor/tracks/20261214-native-runtime-orchestrator-cache-bugs/verification/phase-2.md

- [x] **P2.T1: Parse base method name in `_resolve_test_use_parameters()` for `method[case]` selectors** — covers: FR-5, AC-5
  - [x] **P2.T1.1: Write failing E2E regression test in `tests/e2e/test_native_preflight.py` selecting a single `use_parameters` case with `--test "test_foo[case]"`**
  - [x] **P2.T1.2: Update `_resolve_test_use_parameters()` in `gd_tools_test_preflight.gd` to strip `[case]` via `_parse_case_selector()`**
- [x] **P2.T2: Give `"error"` higher precedence than `"failed"`/`"timeout"` in `_record_test_result()`** — covers: FR-6, AC-6
  - [x] **P2.T2.1: Write failing E2E regression test in `tests/e2e/test_native_cli.py` running a suite with both `"failed"` and `"error"` tests in both orders and asserting suite `status == "error"` and exit code `2`**
  - [x] **P2.T2.2: Update `_record_test_result()` in `gd_tools_test_runner.gd` so `"error"` dominates `"failed"` and `"timeout"`**

<!--
The primary appends after acceptance:
**Result:** verified
**Checkpoint:** <short-sha>
**Evidence:** conductor/tracks/20261214-native-runtime-orchestrator-cache-bugs/verification/phase-2.md
-->

## Phase 3: Orchestrator Fail-Fast, Report/Shard Handling, and Preflight/Import Caches

- **Goal:** Fix `--exitfirst --parallel` in-flight drain, always render test results & JUnit XML before `CoverageThresholdError`, reject 0-shard coverage merges, hash resolved `INTEGRATION` assets in `preflight_cache`, and validate `.godot/` + uppercase extensions in `import_cache`.
- **Depends on:** none
- **Covers:** FR-7, FR-8, FR-9, FR-10, NFR-2, NFR-3, AC-7, AC-8, AC-9, AC-10
- **Touches:** `src/gd_tools/native_test/orchestrator.py`, `src/gd_tools/native_test/command.py`, `src/gd_tools/native_test/preflight_cache.py`, `src/gd_tools/native_test/import_cache.py`, `tests/unit/test_native_exitfirst.py`, `tests/unit/test_native_orchestrator.py`, `tests/unit/test_native_command.py`, `tests/unit/test_native_preflight_cache.py`, `tests/unit/test_native_preflight_cache_integration.py`, `tests/unit/test_native_import_cache.py`, `tests/unit/test_native_import_cache_pipeline.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_native_exitfirst.py tests/unit/test_native_orchestrator.py tests/unit/test_native_command.py tests/unit/test_native_preflight_cache.py tests/unit/test_native_preflight_cache_integration.py tests/unit/test_native_import_cache.py tests/unit/test_native_import_cache_pipeline.py tests/integration -q`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** 2c948ed7
- **Evidence:** conductor/tracks/20261214-native-runtime-orchestrator-cache-bugs/verification/phase-3.md

- [x] **P3.T1: Stop setting `abort_event` on `--exitfirst --parallel` and reject 0-shard coverage merges** — covers: FR-7, FR-8, AC-7, AC-8
  - [x] **P3.T1.1: Write failing unit tests in `tests/unit/test_native_exitfirst.py` and `tests/unit/test_native_orchestrator.py` verifying in-flight suites are not aborted on fail-fast and `_merge_coverage_shards()` returns `False` when 0 shard files exist**
  - [x] **P3.T1.2: Remove `context.abort_event.set()` from the fail-fast branch and require >= 1 loaded shard in `src/gd_tools/native_test/orchestrator.py`**
- [x] **P3.T2: Always render test results, JUnit XML, seed, and fail-fast notices before raising `CoverageThresholdError`** — covers: FR-8, AC-8
  - [x] **P3.T2.1: Write failing unit tests in `tests/unit/test_native_command.py` asserting test table rendering, JUnit XML creation, seed/fail-fast output, and error precedence (`infrastructure > TestFailureError > CoverageThresholdError`) on coverage threshold failure**
  - [x] **P3.T2.2: Reorder reporting and exception handling in `src/gd_tools/native_test/command.py`**
- [x] **P3.T3: Persist and re-verify resolved `INTEGRATION` scene/resource hashes in `preflight_cache.py`** — covers: FR-9, AC-9
  - [x] **P3.T3.1: Write failing unit/integration tests in `tests/unit/test_native_preflight_cache.py` and `tests/unit/test_native_preflight_cache_integration.py` verifying cache invalidation when an `INTEGRATION` scene or resource (suite default or per-test override) is modified or deleted**
  - [x] **P3.T3.2: Remove dead `suite.integration` loop, bump `PREFLIGHT_CACHE_SCHEMA_VERSION`, store resolved dependency hashes in `_CachedPreflightPayload`, and validate them on lookup in `src/gd_tools/native_test/preflight_cache.py`**
- [x] **P3.T4: Match uppercase extensions and check `.godot/` existence in `import_cache.py`** — covers: FR-10, AC-10
  - [x] **P3.T4.1: Write failing unit tests in `tests/unit/test_native_import_cache.py` and `tests/unit/test_native_import_cache_pipeline.py` for uppercase extensions (`.PNG`, `.TSCN`, `.GD`) and `.godot/` deletion invalidation**
  - [x] **P3.T4.2: Lowercase `path.suffix` in `_iter_import_inputs()`, validate `(project_root / ".godot").is_dir()` in `import_cache.py`, and pass `project_root` from `src/gd_tools/native_test/command.py`**

<!--
The primary appends after acceptance:
**Result:** verified
**Checkpoint:** <short-sha>
**Evidence:** conductor/tracks/20261214-native-runtime-orchestrator-cache-bugs/verification/phase-3.md
-->

## Phase R1: Review Fixes

- **Goal:** Resolve review findings F1 and F2.
- **Depends on:** Phase 3
- **Covers:** F1, F2, FR-5, FR-8, AC-5, AC-8
- **Touches:** `src/gd_tools/native_test/protocol.py`, `src/gd_tools/addons/gd-tools-test/gd_tools_test_preflight.gd`, `src/gd_tools/addons/gd-tools-test/gd_tools_test_runner.gd`, `src/gd_tools/native_test/orchestrator.py`, `tests/unit/test_native_protocol.py`, `tests/unit/test_native_orchestrator.py`, `tests/unit/test_native_command.py`, `tests/e2e/test_native_preflight.py`, `tests/e2e/test_native_cli.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest --no-cov tests/integration/test_coverage_instrumentation_parses.py tests/unit/test_native_protocol.py tests/unit/test_native_preflight.py tests/unit/test_native_orchestrator.py tests/unit/test_native_command.py tests/e2e/test_native_preflight.py tests/e2e/test_native_cli.py -q`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** bc8832cd
- **Evidence:** conductor/tracks/20261214-native-runtime-orchestrator-cache-bugs/verification/phase-R1.md

- [x] **R1.T1: Resolve F1 — preserve original case index across `_apply_case_selectors()` and `_expand_test_cases()`** — covers: F1, FR-5, AC-5
  - [x] **R1.T1.1: Write failing E2E regression test in `tests/e2e/test_native_cli.py` selecting a non-zero-index `use_parameters` case (`--test "test_item[beta]"`) where index 0 passes and index 1 fails (or vice versa), plus unit protocol test in `tests/unit/test_native_protocol.py` for `NativeTestParameters.indices`**
  - [x] **R1.T1.2: Add optional `indices: list[int] | None = None` to `NativeTestParameters` in `src/gd_tools/native_test/protocol.py`, record `selected_indices` in `gd_tools_test_preflight.gd`, update `gd_tools_test_runner.gd` `_expand_test_cases()` to use original indices, and update preflight selector assertions in `tests/e2e/test_native_preflight.py`**
- [x] **R1.T2: Resolve F2 — keep `coverage_data_path = None` when `_merge_coverage_shards()` fails** — covers: F2, FR-8, AC-8
  - [x] **R1.T2.1: Write failing unit tests in `tests/unit/test_native_orchestrator.py` and `tests/unit/test_native_command.py` verifying `coverage_data_path is None` when 0 shards load and `run_native_test_command()` still renders results/JUnit XML and raises the `<coverage>` error**
  - [x] **R1.T2.2: Assign `merged_coverage_path = coverage_output` only when `_merge_coverage_shards()` returns `True` in `src/gd_tools/native_test/orchestrator.py`**
