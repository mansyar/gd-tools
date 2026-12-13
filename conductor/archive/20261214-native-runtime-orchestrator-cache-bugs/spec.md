# Fix critical native test runtime, orchestrator, and cache bugs — Specification

> Requirements are stable. Once an `FR`, `NFR`, or `AC` ID is approved, do not
> renumber it. If a requirement is removed, mark it `Withdrawn` instead of
> deleting it.

## Overview

This track fixes ten verified correctness bugs across `gd-tools`'s Godot-native test runtime (`addons/gd-tools-test/`), Python test orchestrator & command pipeline (`src/gd_tools/native_test/`), and preflight/import caches. These bugs cause silent false-positive assertions, timeouts on parameterized signals, runtime crashes on error paths, killed in-flight suites under `--exitfirst --parallel`, missing test tables/JUnit XML on coverage failure, and stale cache hits.

## Problem / Motivation

Today on `main` (v0.10.0):
- `wait_for_signal()` and `assert_signal_emitted_after()` fail to fire on **any** signal carrying parameters (missing `.unbind()`), causing guaranteed timeouts.
- `assert_call_arguments(..., [])` and `assert_signal_emitted_with_args(..., [])` silently pass regardless of actual arguments because they delegate to `_gd_tools_stub_specificity()` where `[]` is a default wildcard.
- `_gd_tools_snapshot_diff()` has its LCS backtrack branches swapped, printing deleted lines as `+` and added lines as `-`.
- Two error-path format strings in `gd_tools_test.gd` suffer from GDScript `%` binding tighter than `+`, crashing instead of recording the intended failure message.
- `--test "test_foo[case]"` fails on `use_parameters` tests because `_resolve_test_use_parameters()` looks up `"test_foo[case]"` instead of the base method name `"test_foo"`.
- `gd_tools_test_runner.gd` downgrades suite `_run_status` from `"error"` to `"failed"` when both occur, masking script/infrastructure errors (exit `2`) as assertion failures (exit `1`).
- `--exitfirst --parallel` sets `context.abort_event`, causing racing in-flight suite spawns to be killed with exit-2 process errors instead of draining cleanly.
- `CoverageThresholdError` is raised before rendering the test result table, writing `--junit-xml`, or printing seed/fail-fast notices; and `_merge_coverage_shards()` returns `True` with an empty file when 0 shard files exist on disk.
- `preflight_cache.py` checks `suite.integration` before preflight runs (always `None`), so `INTEGRATION` scene/resource changes never invalidate the preflight cache.
- `import_cache.py` uses case-sensitive suffix checks (missing `.PNG`/`.TSCN`/`.GD`) and never checks whether `.godot/` still exists, returning stale cache hits after `.godot/` is deleted.

## Goals & Success Metrics

- **Goal:** Eliminate silent assertion false positives, signal-wait failures, parallel fail-fast race kills, dropped test reports, and stale cache hits in the native test pipeline.
- **Metric:** Each bug has a regression test failing before the fix and passing after; `ruff check src/ tests/`, `black --check src/ tests/`, touched unit/integration/E2E suites, and Godot parse checks pass with project coverage gates met (line >= 80%, branch >= 70%).

## Scope

### In Scope

1. Parameterized signal support in `GdToolsTest.wait_for_signal()` (and `assert_signal_emitted_after()`) and `GdToolsTestContext.wait_for_signal()`.
2. Strict zero-argument matching for `[]` in `_gd_tools_args_match()` and `assert_signal_emitted_with_args()`, preserving `[]` wildcard semantics only for `stub()` fallback dispatch.
3. Corrected LCS diff branch direction in `GdToolsTest._gd_tools_snapshot_diff()`.
4. Parenthesized `%` formatting on error paths in `gd_tools_test.gd` (lines 479–480 and 1069–1071).
5. Base method-name parsing in `gd_tools_test_preflight.gd`'s `_resolve_test_use_parameters()` for `method[case]` selectors.
6. Error-dominates-failed precedence in `gd_tools_test_runner.gd`'s `_record_test_result()`.
7. Removing `context.abort_event.set()` from the fail-fast branch in `orchestrator.py` and requiring >= 1 loaded shard in `_merge_coverage_shards()`.
8. Rendering test results, JUnit XML, random-order seed, and fail-fast notices before raising `CoverageThresholdError` / `TestFailureError` in `native_test/command.py`.
9. Persisting and re-verifying resolved `INTEGRATION` scene/resource hashes in `preflight_cache.py`.
10. Case-insensitive extension matching and `.godot/` directory presence validation in `import_cache.py` (and its caller in `command.py`).

### Out of Scope

- New assertions, Doubler fixes, Godot-type snapshot serialization, or `--snapshot-check` (`RM-11`).
- Orphan node/leak detection or `expect_push_error` (`RM-8`).
- Coverage line/branch accuracy or editor plugin `%` crash in `coverage_overlay.gd` (`RM-3`, `RM-5`).
- Pruned/legacy unit tests (`RM-6`).

## Bug Details

- **Reproduction steps:**
  1. Emit `signal hit(amount: int)` while awaiting `wait_for_signal(obj.hit, 0.5)` or `ctx.wait_for_signal(obj.hit, 0.5)`.
  2. Call `mock.fn(42)` or emit `obj.sig(42)` then assert `assert_call_arguments(mock, "fn", [])` or `assert_signal_emitted_with_args(obj, "sig", [])`.
  3. Trigger `assert_snapshot()` mismatch where a line is replaced or removed.
  4. Call `assert_signal_emitted(unwatched_node, "ready")` or trigger double script reload failure.
  5. Run `gd-tools test --test "test_foo[case_a]"` on a test using `use_parameters(...)`.
  6. Run a suite with one test failing an assertion and another raising a script error (in either order).
  7. Run `gd-tools test --exitfirst --parallel 2` where suite 1 fails while suite 2 is spawning/running.
  8. Run `gd-tools test --coverage --min 100 --junit-xml report.xml`; call `_merge_coverage_shards([missing_path], out)`.
  9. Run preflight twice with caching enabled, modifying or deleting an `INTEGRATION` scene/resource between runs.
  10. Run import twice with caching enabled after deleting `.godot/` or modifying `ASSETS/HERO.PNG`.
- **Expected behavior:** Parameterized signals resolve immediately; `[]` matches only 0-arg calls/emissions; snapshot diffs mark removed lines `-` and added lines `+`; error paths format messages cleanly; `use_parameters` single-case selectors select that single case; suite `error` dominates `failed` (exit `2`); `--exitfirst --parallel` drains in-flight suites cleanly; test table and JUnit XML always render before raising threshold/test errors and 0-shard merge returns `False`; `INTEGRATION` asset changes invalidate preflight cache; `.godot/` deletion and uppercase extensions invalidate import cache.
- **Actual behavior:** Parameterized signals time out; `[]` matches any args; snapshot diffs swap `+`/`-`; `%` precedence crashes; `use_parameters` case selector reports `"not parameterized"`; `failed` masks `error`; `abort_event.set()` kills racing in-flight suites; `CoverageThresholdError` skips test table & JUnit XML and 0-shard merge returns `True`; `suite.integration` is always `None` at key computation; `.godot/` deletion and uppercase suffixes hit stale import cache.
- **Root-cause hypothesis:** Verified in `src/gd_tools/addons/gd-tools-test/gd_tools_test.gd` (lines 479–480, 581–604, 999, 1069–1071, 1311–1322, 1505–1510), `src/gd_tools/addons/gd-tools-test/gd_tools_test_context.gd` (line 169), `src/gd_tools/addons/gd-tools-test/gd_tools_test_preflight.gd` (line 374), `src/gd_tools/addons/gd-tools-test/gd_tools_test_runner.gd` (lines 769–772), `src/gd_tools/native_test/orchestrator.py` (lines 396, 831–880), `src/gd_tools/native_test/command.py` (lines 406–452, 586–592), `src/gd_tools/native_test/preflight_cache.py` (lines 91–98), and `src/gd_tools/native_test/import_cache.py` (lines 104, 132–164).
- **Regression test:** Unit, integration, and Godot E2E regression tests for every `AC-1`–`AC-10` that fail before the fix and pass after.

## Functional Requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-1 | `GdToolsTest.wait_for_signal()` (and `assert_signal_emitted_after()`) and `GdToolsTestContext.wait_for_signal()` determine the target signal's argument count from `target_signal.get_object().get_signal_list()` and connect an `.unbind(arg_count)` callable when `arg_count > 0`, storing the connected callable so timeout/completion disconnects cleanly with no leaked connections. | must |
| FR-2 | `GdToolsTest._gd_tools_args_match()` and `assert_signal_emitted_with_args()` treat an empty expected array `[]` as matching only 0-argument calls/emissions (`call_args.is_empty()`), while `stub()` dispatch continues to treat empty `pattern` as the default fallback tier (`specificity == 0`). | must |
| FR-3 | `GdToolsTest._gd_tools_snapshot_diff(stored, rendered)` emits `"- " + old_lines[i]` and increments `i` when `table[i + 1][j] >= table[i][j + 1]`, and emits `"+ " + new_lines[j]` and increments `j` otherwise. | must |
| FR-4 | Parenthesize concatenated format strings before `%` in `gd_tools_test.gd` (double reload failure and `_gd_tools_assert_target_is_watched`), eliminating `%`-precedence runtime errors on both failure paths. | must |
| FR-5 | `gd_tools_test_preflight.gd`'s `_resolve_test_use_parameters()` resolves the base method name via `_parse_case_selector(str(test.get("name", "")))["method"]`, enabling single-case `--test "test_foo[case]"` selection for `use_parameters` tests. | must |
| FR-6 | `gd_tools_test_runner.gd`'s `_record_test_result()` gives `"error"` higher precedence than `"failed"` and `"timeout"` so `_run_status` is `"error"` whenever any test in the suite records `"error"`, regardless of test execution order. | must |
| FR-7 | `native_test/orchestrator.py` does **not** set `context.abort_event` when `fail_fast_trigger` fires under `--exitfirst --parallel`; it simply stops dispatching queued suites and drains already-submitted futures to normal completion. | must |
| FR-8 | `native_test/command.py` executes `_to_test_result()` (including `--junit-xml` generation), `format_test_results()`, `--random-order` seed output, and `--exitfirst` warning **before** raising `CoverageThresholdError`, `TestFailureError`, or infrastructure error (preserving precedence: infrastructure error > `TestFailureError` > `CoverageThresholdError`). `orchestrator._merge_coverage_shards()` returns `False` without writing output when 0 shard files exist/load. | must |
| FR-9 | `native_test/preflight_cache.py` removes the dead pre-preflight `suite.integration` loop, bumps `PREFLIGHT_CACHE_SCHEMA_VERSION`, records resolved `INTEGRATION` scene and resource paths (suite defaults + per-test overrides) and their SHA-256 hashes in `_CachedPreflightPayload`, and re-hashes every recorded dependency against `project_root` during cache lookup — missing if any file changed or vanished. | must |
| FR-10 | `native_test/import_cache.py` matches file extensions case-insensitively (`path.suffix.lower() in _IMPORT_FILE_SUFFIXES`) and treats a missing `.godot/` directory at `project_root` as a cache miss (failing open and triggering re-import). | must |

## Non-Functional Requirements

| ID | Requirement |
| --- | --- |
| NFR-1 | All modified `.gd` scripts pass Godot's headless parse check (`tests/integration/test_coverage_instrumentation_parses.py` / Godot `--check-only`), `gdlint`, and `gdformat` conventions without introducing Godot 4.5–4.7 warnings. |
| NFR-2 | All existing passing unit, integration, and E2E tests remain green; cache schema changes fail open safely on older cache files on disk. |
| NFR-3 | Python changes adhere to `ruff`, `black`, and project type-hint/docstring standards. |

## Acceptance Criteria

| ID | Criterion | Verifies |
| --- | --- | --- |
| AC-1 | Godot E2E runtime tests confirm `await wait_for_signal(obj.sig_with_args, 1.0)`, `await assert_signal_emitted_after(obj.sig_with_args, 1.0)`, and `await ctx.wait_for_signal(obj.sig_with_args, 1.0)` return `true` for 0-arg, 1-arg, and multi-arg signals and return `false` cleanly on timeout with no residual signal connections. | FR-1 |
| AC-2 | Godot E2E runtime tests confirm `assert_call_arguments(mock, "fn", [])` and `assert_signal_emitted_with_args(obj, "sig", [])` pass for 0-arg invocations/emissions and fail for non-empty `[42]` invocations/emissions, while default `stub(mock, "fn").to_return(7)` still matches calls with arguments. | FR-2 |
| AC-3 | Godot E2E snapshot test confirms replacing or deleting lines produces `- <stored>` and `+ <rendered>` lines in the right direction. | FR-3 |
| AC-4 | Godot E2E runtime test confirms calling `assert_signal_emitted(unwatched, "sig")` records a clean assertion failure (status `failed`, not script `error`) containing both the assertion name and target; double reload error path formats cleanly. | FR-4 |
| AC-5 | Godot E2E preflight/runtime test confirms `--test "test_foo[case]"` on a `use_parameters` test runs only that selected case and passes. | FR-5 |
| AC-6 | Godot E2E runtime test confirms a suite with one `"failed"` test and one `"error"` test — tested in both orders — reports suite `status == "error"` and exits `2`. | FR-6 |
| AC-7 | Unit/E2E orchestrator test confirms `--exitfirst --parallel 2` lets an in-flight suite finish normally (even if its spawn starts after suite 1 fails) without setting `abort_event` or producing an exit-2 kill error, while skipping queued suites. | FR-7 |
| AC-8 | Unit tests for `command.py` confirm `CoverageThresholdError` still prints the test table, writes `--junit-xml`, prints random seed/fail-fast notices, and preserves precedence (`infrastructure > TestFailureError > CoverageThresholdError`); unit test confirms `_merge_coverage_shards([missing], out)` returns `False` and creates no file. | FR-8 |
| AC-9 | Unit and integration tests for `preflight_cache.py` confirm modifying or deleting a suite-default or per-test-override `INTEGRATION` scene/resource invalidates the cache (miss), while unchanged files remain a hit and old schema entries miss cleanly. | FR-9 |
| AC-10 | Unit tests for `import_cache.py` confirm uppercase extensions (`.PNG`, `.TSCN`, `.GD`) affect the cache key and deleting `.godot/` turns a previously valid import cache entry into a miss. | FR-10 |

## Edge Cases

- **Signal on freed or invalid object / dynamic signal not in `get_signal_list()`:** If `target_signal.get_object()` is null or the signal name isn't found in `get_signal_list()`, fall back to connecting directly without `.unbind()` rather than crashing.
- **Signal with default/optional parameters or built-in Node signals:** Built-in signals (e.g., `tree_entered`, `child_entered_tree(node)`) are returned by `Object.get_signal_list()` with accurate `args.size()`.
- **`assert_call_arguments` with `["any"]` vs `[]`:** `["any"]` matches any 1-argument call; `[]` matches only 0-argument calls.
- **`INTEGRATION` per-test override removing a scene (`null`):** Only non-null scene/resource `res://` paths are recorded and hashed in the preflight cache payload.
- **Backward compatibility of `check_import_cache` signature:** Adding an optional `project_root: Path | None = None` parameter to `check_import_cache()` keeps existing callers compatible while `command.py` always passes `project_root`.
- **Pre-existing unrelated test failures on `main`:** Known `RM-6` failures (`test_package_version_is_0_8_0`, `test_checked_in_schema_snapshot_is_current`, `NO_COLOR=1` ANSI tests) are out of scope.

## Dependencies

- **Tracks:** none
- **External:** Godot 4.5+ binary for GDScript parse checks and E2E runtime tests (per `conductor/workflow.md`)

## Open Questions & Assumptions

- **Assumption:** Checking `(project_root / ".godot").is_dir()` in `import_cache.py` is sufficient for `.godot/` deletion detection without hashing `.godot/` contents (which change on every Godot run).
- **Assumption:** `PREFLIGHT_CACHE_SCHEMA_VERSION` increments from `1` to `2` when adding `integration_dependencies: dict[str, str]` to `_CachedPreflightPayload`, ensuring any v1 cache files on disk fail open cleanly as a miss.

## References

- Roadmap item `RM-2` in `conductor/roadmap.md`
