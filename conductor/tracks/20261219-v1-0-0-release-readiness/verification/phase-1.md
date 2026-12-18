# Phase 1 Verification — CI Hardening and PR #69 Residual Fixes

- Track: 20261219-v1-0-0-release-readiness — Prepare v1.0.0 release readiness, CI hardening, and docs truth pass
- Phase: 1 — CI Hardening and PR #69 Residual Fixes
- Date: 2026-12-19
- Branch: chore/20261219-v1-0-0-release-readiness
- Base commit: b69e5c6c49a30c2573908d6ca720cd8ae4f9c9cc
- Head commit: 8f1693155a091210c2abb79dc2419ff53627da01
- Result: verified

## Commits

| Commit | Subject | Task |
|---|---|---|
| 3e96098e | test(ci): remove brittle native ordering timing assertion (also carries the e2e-nightly timeout bump) | P1.T1 |
| cfc68aaa | style(test): format native ordering scale test | P1.T1 |
| 8f169315 | fix(cli): scope root --json to pre-subcommand tokens (also carries the migrate capture_error fix and both regression tests) | P1.T2 |

## Commands

| Layer | Command | Exit | Summary |
|---|---|---|---|
| targeted ordering subset (pre-fix sanity) | `$env:CI='true'; pytest tests/unit/test_native_ordering.py -q` | 1 | 16 passed; exit 1 only from the 80% coverage fail-under gate on a single-file subset (19% total). No test failures. |
| regression red (before fixes) | `$env:CI='true'; pytest tests/unit/test_cli_json.py tests/unit/test_cli_json_payloads.py -q --no-cov -k "test_config_show_json or test_root_json_after or test_migrate_json_plan_scan_error_is_captured or test_migrate_json_apply_scan_error_is_captured"` | 1 | 3 failed, 4 passed. Failures: `config show --json --bad-flag` was hijacked into a root envelope on stdout; both downstream migrate `MigrationScanError`s degraded to generic `CommandError`. Root-after-`--project`/`-p` guards and `config show --json` success passed. |
| regression green (after fixes) | same targeted command as the red run | 0 | 7 passed. |
| affected files | `$env:CI='true'; pytest tests/unit/test_cli_json.py tests/unit/test_cli_json_payloads.py tests/unit/test_native_ordering.py -q --no-cov` | 0 | 89 passed. |
| lint/format (changed files, pre-format) | `ruff check <changed files> && black --check <changed files>` | 1 | Ruff passed; `black --check` flagged `tests/unit/test_native_ordering.py`. Fixed by commit cfc68aaa. |
| full verification | `$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest tests/unit -q` | 0 | Ruff: all checks passed. Black: 231 files unchanged. Pytest: 2423 passed, 11 skipped; coverage 93.96% (gate 80%). |

The brief's verification command uses the POSIX `CI=true` prefix, which
PowerShell rejects; `$env:CI='true';` sets the same environment variable in
the same position, and the command order/exit semantics are unchanged.

## Acceptance criteria

| ID | Criterion | Evidence | Status |
|---|---|---|---|
| AC-1 | `test_native_ordering.py` passes with no brittle sub-50ms wall-clock assertion; `e2e-nightly.yml` uses `timeout-minutes: 30`; `release.yml` audit recorded in phase evidence (FR-1, NFR-2) | `elapsed < 0.05` and the `time` import removed; the large-suite test now asserts permutation integrity for 1,000 suites / 10,000 tests with no timing bound. `e2e-nightly.yml:26` is `timeout-minutes: 30`. Release audit below. Full verification exit 0. | verified |
| AC-2 | Regression tests prove subcommand-local `--json` (e.g. `config show --json` with an invalid flag) is not treated as root `--json`, and both downstream `MigrationScanError` catch blocks preserve `MigrationScanError` in root `--json` envelopes (FR-2) | Red run: 3 failures exactly matching R2-M1/R2-M2. Green run: 7 passed, including `config show --json --bad-flag` (plain Click error on stderr, empty stdout), `config show --json` success (local config JSON, no envelope), root `--json` after `--project` and `-p` values (still envelope), and both migrate downstream blocks (`code: MigrationScanError`). | verified |

## Release workflow audit (P1.T1.2)

`.github/workflows/release.yml` inspected; no gap found, no edit made:

- Triggers only on version tags: `on.push.tags: ['v*']` (lines 4–6). No branch or PR triggers.
- Builds the distribution with `python -m build` (line 35).
- Validates metadata with `twine check dist/*` (line 38) before uploading.

## Evidence paths

- `tests/unit/test_native_ordering.py` — correctness-only large-suite test (P1.T1.1)
- `.github/workflows/e2e-nightly.yml` — `timeout-minutes: 30` (P1.T1.2)
- `.github/workflows/release.yml` — audited, unchanged (P1.T1.2)
- `src/gd_tools/cli.py` — `_has_root_json_flag()` root-position scanning, used by `GdToolsGroup.main()` (P1.T2.2, R2-M1)
- `src/gd_tools/commands/migrate.py` — `capture_error(e)` added to the `plan_rewrites` and `apply_migration` `MigrationScanError` blocks (P1.T2.2, R2-M2)
- `tests/unit/test_cli_json.py` — `TestSubcommandLocalJsonFlag` plus root-after-project guards (P1.T2.1)
- `tests/unit/test_cli_json_payloads.py` — downstream migrate scan-error capture tests (P1.T2.1)

## Deviations

- Verification was run with the PowerShell environment syntax
  (`$env:CI='true'; ...`) instead of the POSIX `CI=true ...` prefix, which
  `pwsh` does not accept. Same variable, same value, same command order.
- No files outside the phase Touches list were modified. `release.yml` was
  intentionally not edited because the audit found no gap.

## Notes

- Root `--json` detection now stops scanning at the first positional
  subcommand token and skips `--project`/`-p` values, so
  `gd-tools --project /bad/path --json test` remains root while
  `gd-tools config show --json --bad-flag` stays subcommand-local.
- The first P1.T1 commit subject names the ordering assertion; that commit
  also carries the nightly timeout bump (both are P1.T1). The P1.T2 commit
  subject names the R2-M1 fix; it also carries the R2-M2 fix and tests.
- This evidence file is left uncommitted for the primary state commit, as
  permitted by the phase brief.
- No push, tag, merge, rebase, or branch switch was performed.
