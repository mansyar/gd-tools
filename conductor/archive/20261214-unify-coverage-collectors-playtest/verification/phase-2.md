# Phase 2 Verification — Playtest Gate & Startup Addon Version Parity

- Track: 20261214-unify-coverage-collectors-playtest — Unify GDScript coverage collectors and fix playtest/addon parity
- Phase: 2
- Date: 2026-12-14
- Branch: t3/unify-coverage-collectors-playtest
- Base: 310b8162329dc5248d1248ea765ef6515429daa6
- Head (at writing): ed3c6790 (evidence commit follows)
- Result: **verified**

## Summary of changes

- `src/gd_tools/commands/coverage.py`: `coverage run` now calls
  `check_coverage_addon_gate()` after config load (mirroring
  `gd-tools test --coverage`); a refusal echoes to stderr and exits 2
  before any session launches. The `CoverageThresholdError` handler now
  respects `e.exit_code` (percent failures stay exit 1; the partial
  omission gate exits 2).
- `src/gd_tools/coverage/playtest.py`: warns when
  `not godot_info.is_valid` (mirroring `init.detect_godot_version`);
  verifies the `_GDTCoverage` autoload is registered in
  `project.godot` `[autoload]` before launching (exit 2 with
  Cause/Fix); reconciles plan-vs-data omissions via
  `reconcile_omissions()`, prints the instrumented-set figure beside
  the plan-wide figure and a warning per omitted target, and refuses
  partial measurements under a `--min`/`--min-branch` gate with
  `CoverageThresholdError(exit_code=2)` after the report is written.
- `src/gd_tools/addon_check.py`: `check_addon_version()` now checks
  both `gd-tools-coverage` and `gd-tools-test` `_version.txt` files,
  warning once per missing/stale addon and continuing to the next.

## Commands

| Layer | Command | Exit | Summary |
|-------|---------|------|---------|
| lint | `ruff check src/ tests/` | 0 | All checks passed |
| format | `black --check src/ tests/` | 0 | 202 files would be left unchanged |
| test | `$env:CI='true'; pytest tests/unit -q` | 0 | 1881 passed, 3 skipped (94.97% coverage) |

The brief's single-string form
`pwsh -c "ruff check src/ tests/ && black --check src/ tests/ && $env:CI='true'; pytest tests/unit -q"`
fails PowerShell parsing when nested; the equivalent foreground pwsh
steps in one session were run instead (see Deviations). The first full
run showed one unrelated load-sensitive timing failure
(`test_ordering_is_fast_for_a_large_suite_set`, 0.066s vs 0.050s
budget); it passed standalone and the full re-run passed.

## Acceptance criteria

| ID | Criterion | Evidence | Status |
|----|-----------|----------|--------|
| AC-4 | `gd-tools coverage run` enforces the same addon gate, autoload verification, Godot validity handling, and omission reconciliation / partial-gate refusal (exit 2) as `gd-tools test --coverage` | Command-layer gate + `e.exit_code` propagation in `commands/coverage.py`; warning, autoload check, reconciliation and exit-2 partial gate in `coverage/playtest.py`; tests: `test_coverage_run_addon_gate_refusal_exits_2_without_launching`, `test_coverage_run_partial_gate_failure_exits_2`, `test_playtest_missing_autoload_raises_exit_2_before_launch`, `test_playtest_invalid_godot_version_warns_and_continues`, `test_playtest_omission_warns_with_instrumented_figure`, `test_playtest_omission_with_min_gate_raises_exit_2`, `test_playtest_omission_with_min_branch_gate_raises_exit_2`; full unit suite green | Pass |
| AC-5 | Startup `check_addon_version()` checks both `gd-tools-coverage` and `gd-tools-test` `_version.txt` files | `_warn_if_addon_stale()` looped over both addons in `addon_check.py`; tests: `test_stale_native_addon_warns`, `test_missing_native_addon_warns`, `test_both_stale_addons_each_warn`, `test_unparseable_native_addon_warns_stale`, plus updated match/newer cases deploying both addons | Pass |

## Evidence paths

- This file: `conductor/tracks/20261214-unify-coverage-collectors-playtest/verification/phase-2.md`
- Commits: `2b8695b7` (feat: playtest gates), `66628b3a` (feat: dual-addon startup check), `ed3c6790` (test: gate/addon coverage)

## Deviations

- `tests/integration/test_coverage_playtest_cli.py` (outside Touches):
  `_run_cli` now passes `env={"GD_TOOLS_NO_UPDATE_CHECK": "1"}`,
  mirroring the e2e suites. The fixture copies the coverage addon
  without `_version.txt` stamps and has no `gd-tools-test` addon, so
  the new command-layer gate would refuse every fixture run; the
  change keeps the launch path exercised end to end.
- Branch-only partial gate: where the reference orchestrator passes
  only `min_percent` to `omission_gate_message`, playtest passes
  `min_branch_percent` when `min_percent` is None, so a
  `--min-branch`-only run also refuses a partial measurement with exit
  2, per FR-4 ("--min or --min-branch").
- Godot validity: FR-4 says "warn when not `godot_info.is_valid`";
  implemented as a warning mirroring `init.detect_godot_version`,
  not the native command's hard `GdToolsError`.
- Autoload failure format: raises `CoveragePlaytestError` (exit 2)
  with the established `[Error]` / Cause / Fix shape used by
  `_read_main_scene`, rather than surfacing a doctor `CheckResult`.
- Verification invocation: the brief's nested `pwsh -c "..."` string
  does not parse under PowerShell; the equivalent foreground steps
  were run in-session (exit codes above).

## Notes

- The addon gate lives at the command layer only (as in
  `commands/test.py`); `run_playtest_coverage()` itself does not call
  it, so API-level integration fixtures that bypass the CLI are
  unaffected.
- Without a `--min`/`--min-branch` gate, omissions warn (naming each
  omitted target with cause and fix) but do not fail the run; the
  report is still written before any partial-gate refusal.
- `check_addon_version()` keeps its fail-silently contract: the
  per-addon loop runs inside the existing blanket `try/except`.

## Primary verification

- `ruff check src/ tests/` -> exit 0 (`All checks passed!`)
- `black --check src/ tests/` -> exit 0 (`202 files would be left unchanged.`)
- `$env:CI="true"; pytest tests/unit -q` -> exit 0 (`1881 passed, 3 skipped in 26.16s`, total coverage `94.97%`)
- `$env:CI="true"; pytest tests/integration -q --no-cov` -> exit 0 (`117 passed in 41.46s`)
- Reviewed `src/` diff and accepted the single outside-`Touches` deviation in `tests/integration/test_coverage_playtest_cli.py` (`env={"GD_TOOLS_NO_UPDATE_CHECK": "1"}` in `_run_cli` so the integration fixture without `_version.txt` or `gd-tools-test` exercises playtest launch end to end).
- Result: verified (checkpoint `b6d598b8`).
