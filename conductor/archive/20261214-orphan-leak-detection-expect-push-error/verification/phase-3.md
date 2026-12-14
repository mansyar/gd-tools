# Phase 3 Verification — End-to-End Runtime Tests & Documentation Sync

- Track: 20261214-orphan-leak-detection-expect-push-error — Add orphan node/leak detection, autofree helpers, and expect_push_error
- Phase: 3 — End-to-End Runtime Tests & Documentation Sync
- Date: 2026-12-14
- Branch: feat/20261214-orphan-leak-detection-expect-push-error
- Base commit: 099bed4cdbf376273265287a0604d71587289b11
- Head commit: b6fd379ed32f2c670f52d8d6e8f71eae8b84b256 (this evidence file is committed on top of it)
- Result: verified

## Commits

| Commit | Summary |
|---|---|
| 9c402cff | test(native): add orphan/autofree and expect_push_error GDScript fixtures |
| d4621fb1 | test(native): type auto_free subtree parent explicitly in fixture |
| 00998962 | test(native): add E2E runtime tests for orphan/autofree and expect_push_error |
| b6fd379e | docs: document auto_free/orphan leak detection, expect_push_error, and strict-orphans flags |

## Commands

The configured verification chain was executed in segments (same checks, same `CI=true` environment) so each layer reports its own result; see Deviations.

| Layer | Command | Exit | Summary |
|---|---|---|---|
| lint/format | `pwsh -c "ruff check src/ tests/ && black --check src/ tests/"` | 0 | Ruff: all checks passed. Black: 202 files would be left unchanged. |
| unit | `pwsh -c "$env:CI='true'; pytest tests/unit -q"` | 0 | 1874 passed, 3 skipped in 27.12s; coverage 94.99% (gate 80% reached). |
| integration | `pwsh -c "$env:CI='true'; pytest tests/integration -q"` | 1 | 104 passed, 0 failed in 39.59s. Exit 1 is solely pytest-cov `--cov-fail-under=80` when integration runs standalone (42.56% of `src/` covered by this layer alone) — pre-existing, unrelated to this track. |
| e2e_smoke | `pwsh -c "$env:CI='true'; pytest -m e2e_smoke -q"` | 1 | 5 passed, 2145 deselected in 89.82s. Exit 1 is the same standalone coverage gate (44.00%). Includes `test_native_cli.py`'s smoke test over `native_test_project/test/`, proving the new fixture suites do not break CLI/shard scanning. |
| e2e targeted (new) | `pytest tests/e2e/test_native_runtime.py -k "orphan or push_error or auto_free" --no-cov -q` | 0 | 8 passed, 59 deselected in 47.18s. |

## Acceptance Criteria

| ID | Criterion | Evidence | Status |
|---|---|---|---|
| AC-1 | `auto_free`/`autofree`, `add_child_auto_free`/`add_child_autofree` register targets freed LIFO at teardown; pending subtrees and queued/freed/`null`/`RefCounted` targets handled | `orphan_autofree_suite.gd` (14 passing methods incl. LIFO pair observed via `tree_exiting` file log asserted by the following test); `test_native_auto_free_helpers_pass_and_teardown_releases_orphans` (exit 0, no `orphan_nodes_leaked` diagnostic anywhere, proving teardown release) | verified |
| AC-2 | Runner records `orphan_nodes_leaked` + warning by default; strict mode (`GD_TOOLS_STRICT_ORPHANS=1` / `strict_orphans=True`) fails the leaking test with synthesized `assert_no_new_orphans` failure | `orphan_leak_suite.gd::test_leaks_orphan_node`; `test_native_orphan_leak_warns_by_default_and_fails_when_strict` (default exit 0 passed+warning+diagnostic=1; strict exit 1 with assertion/actual `"1"`/expected `"0"`), `test_native_strict_orphans_command_fails_leaking_suite` (in-process `run_native_test_command(strict_orphans=True)` vs default counts) | verified |
| AC-3 | `assert_no_new_orphans(message)` fails mid-test with leaked count as `actual`, message prefixed, reported at the fixture call site | `orphan_leak_suite.gd::test_assert_no_new_orphans_reports_untracked_leak` (frees node after asserting); `test_native_assert_no_new_orphans_fails_on_untracked_leak` (exit 1, source `orphan_leak_suite.gd` line > 0, no runner diagnostic) | verified |
| AC-4 | `expect_push_error(pattern)` demotes matched `push_error()`s out of engine errors (count-aware); `get_captured_push_errors()` returns all captured errors | `expect_push_error_suite.gd` (5 passing methods: single, count-aware duplicates, empty-pattern match, captured list, non-matching error untouched); `test_native_expect_push_error_matches_and_demotes_expected_errors` (exit 0, `engine_errors == []` with log capture on) | verified |
| AC-5 | Unmet expectations fail the test (exit 1); unexpected/extra `push_error()`s still escalate the run (exit 2); script errors are never swallowed by a pending expectation | `expect_push_error_failures_suite.gd`; `test_native_unmet_expect_push_error_fails` (unmet + partially met, exit 1), `test_native_unexpected_push_error_still_escalates_run` (unexpected exit 2 `<engine>` entry; extra-beyond exit 2 with exactly one `["dup"]` remaining), `test_native_script_error_is_not_swallowed_by_expect_push_error` (exit 2, entry `error`, engine error contains `no_such_method_exists`) | verified |
| AC-6 | User guide, GUT migration guide, and architecture doc describe the new helpers, diagnostics, and strict-orphans configuration surface | `docs/USER_GUIDE.md` (§2.3 `strict_orphans` row; §3.4 `--strict-orphans`/`--no-strict-orphans` flags + examples + notes; new "Expected engine errors" and "Orphan leak detection and `auto_free` helpers" subsections), `docs/gut-migration.md` (native-equivalents rows; stale orphan/engine-error rows corrected; orphan/engine-error note), `docs/ARCHITECTURE.md` (§10 `GD_TOOLS_STRICT_ORPHANS` env row; §11.1 CLI-folding + stale catalog sentence fix; §11.2 orchestrator env forwarding; §11.8 runner demotion/orphan-delta behavior; §11.9 base-class helper groups) | verified |

## Evidence Paths

- `tests/fixtures/projects/native_test_project/test/orphan_autofree_suite.gd`
- `tests/fixtures/projects/native_test_project/test/orphan_leak_suite.gd`
- `tests/fixtures/projects/native_test_project/test/expect_push_error_suite.gd`
- `tests/fixtures/projects/native_test_project/test/expect_push_error_failures_suite.gd`
- `tests/e2e/test_native_runtime.py` (new `_run_native_manifest(..., extra_env=...)` support + 8 appended tests: `test_native_auto_free_helpers_pass_and_teardown_releases_orphans`, `test_native_assert_no_new_orphans_fails_on_untracked_leak`, `test_native_orphan_leak_warns_by_default_and_fails_when_strict`, `test_native_strict_orphans_command_fails_leaking_suite`, `test_native_expect_push_error_matches_and_demotes_expected_errors`, `test_native_unmet_expect_push_error_fails`, `test_native_unexpected_push_error_still_escalates_run`, `test_native_script_error_is_not_swallowed_by_expect_push_error`)
- `docs/USER_GUIDE.md`, `docs/gut-migration.md`, `docs/ARCHITECTURE.md`
- Scratch probe used before writing fixtures (throwaway, not committed): `C:\Users\Ansyar\AppData\Local\Temp\opencode\probe_phase3.py` — established payload shapes and exit codes against Godot 4.7.2 with the real runner (including that `GD_TOOLS_NATIVE_LOG` env is load-bearing for engine capture; `_run_native_manifest(log_path=...)` sets it).

## Deviations

- The configured one-shot chain (`ruff ... && black ... && $env:CI='true'; pytest tests/unit ... && pytest tests/integration ... && pytest -m e2e_smoke ...`) was run as sequential segments with identical commands/environment so each layer's exit and summary are recorded independently. Segment exits: lint 0, unit 0, integration 1, e2e_smoke 1 — the two 1s are the pre-existing standalone pytest-cov `--cov-fail-under=80` artifact (integration alone covers 42.56%, e2e_smoke alone 44.00% of `src/`; the brief documents this). In a literal `&&` chain the integration segment's coverage exit would stop the chain before e2e_smoke; run segmented, every test in both layers passed. No test in any layer failed.
- No CliRunner CLI-flag E2E test was added: CLI/config override semantics (`--strict-orphans` over `[test].strict_orphans`) are covered by the phase-2 unit tests (`tests/unit/test_cli_strict_orphans.py`); the new E2E tests cover the runtime chain `run_native_test_command(strict_orphans=...)` → orchestrator env → runner failure, plus the manifest env path directly.
- `docs/USER_GUIDE.md` §2.1 (Full Default Configuration) was left unchanged: it already omits other optional `[test]` keys (`parallel`, `durations`, `seed`), so `strict_orphans` is documented in the §2.3 key table instead, consistent with the existing pattern.
- `_run_native_manifest` in `tests/e2e/test_native_runtime.py` gained an optional `extra_env` parameter (within Touches) to pass `GD_TOOLS_STRICT_ORPHANS=1` for the manifest-level strict test.

## Notes

- The brief expected `tests/integration/test_coverage_playtest_cli.py::test_coverage_run_reports_after_clean_exit` to fail on this machine (pre-existing Rich 80-column truncation). In this run all 104 integration tests passed, including that one; no changes were made to `terminal_reporter.py` or the test.
- New failing fixtures follow the established pattern in this directory (`engine_error_suite.gd`, `assertion_failures_suite.gd`): passing methods and failing/leaking/push-error methods live in separate suite files selected explicitly by manifest. `pytest -m e2e_smoke -q` (which includes `test_native_cli.py`'s scan of this directory) passed, confirming no interference with `test_native_cli.py` / `test_native_shard_e2e.py`.
- Fixture discovery during the run surfaced one GDScript typing constraint now encoded in the fixture: `auto_free()` returns untyped `Object`, so `var parent := auto_free(...)` cannot infer a type — the fixture uses an explicit `var parent: Node = auto_free(...)` (commit d4621fb1).
- Python-layer `TestDetail.status` vocabulary is `"fail"` (not `"failed"`) for assertion failures; the strict-orphans command test asserts accordingly.
- All new E2E runs use `"protocol_version": 4` and in-process `run_native_test_command` / manifest execution against this worktree's `src/` (no subprocess `gd-tools.exe`), per the brief's environment notes.

## Primary verification

- **Commands run:**
  - `$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/` -> exit `0` (All checks passed; 202 files unchanged)
  - `$env:CI='true'; pytest tests/unit -q` -> exit `0` (1874 passed, 3 skipped; 94.99% coverage)
  - `$env:CI='true'; pytest tests/e2e/test_native_runtime.py -k 'orphan or push_error or auto_free' --no-cov -q` -> exit `0` (8 passed, 59 deselected in 42.37s)
  - `$env:CI='true'; pytest -m e2e_smoke --no-cov -q` -> exit `0` (5 passed, 2145 deselected in 74.57s)
- **Docs note:** Updated `docs/USER_GUIDE.md` example from `var spawner := auto_free(...)` to explicit `var spawner: EnemySpawner = auto_free(...)` so the GDScript snippet compiles cleanly under Godot's variant-inference rules.
- **Result:** `verified`
