# Review — Add unified check command, doctor --fix, addons update, and JSON/SARIF parity

- Track: `20261219-unified-check-doctor-fix-addons-sarif`
- Date: 2026-12-19
- Reviewer: `antigravity:gemini-helium` (read-only delegated review)
- Reviewed head: `8a7ac9f5a4771471ad13afbef983b698820fbb43`
- Diff base: `d5dd0f3dfc35623f307c6b00f9e9a13dbf31b78f` (`main`)
- Verdict: **BLOCK** (round 1) — one major correctness bug (R1) plus minor findings; all fixable in review-fix round 1.

Primary spot-checked R1 (`src/gd_tools/commands/check.py:113-122`): confirmed —
`rsplit(":", 2)` on `res://tests/test_calc.gd:42` yields three parts, neither
branch matches, and the location is returned verbatim with no line number.

## Summary

Track scope, backward compatibility (NFR-1), `init.py` immutability,
`doctor --fix` safety/idempotence, addons update/dry-run/backup semantics,
and core SARIF 2.1.0 formatting are solid. One major correctness bug (R1)
breaks SARIF and GitHub Actions artifact URIs and drops line numbers for real
`res://...:line` (and Windows `C:\...:line`) test failure locations in
`gd-tools check`, alongside one FR-4 parity gap (R2) and several minor/nit
findings.

## Findings

| ID | Severity | Location | Issue | Fix disposition |
|---|---|---|---|---|
| R1 | major | `src/gd_tools/commands/check.py:113-122` | `_parse_location()` uses `rsplit(":", 2)` and only handles exact 2/3-part splits; `res://tests/test_calc.gd:42` → `["res", "//tests/test_calc.gd", "42"]`, returns the raw location as URI (`tests/test_calc.gd:42` after stripping) and drops the line in SARIF + GitHub Actions output. `"line 42"` is forwarded as URI `"line 42"`. Untested path. | Parse trailing numeric `:line`/`:col` segments iteratively with `rsplit(":", 1)`; parse `"line N"` as `("", N, None)`. Add tests for `res://…:42`, `res://…:42:7`, `C:\…:42`, `"line 42"` in SARIF + GitHub Actions. |
| R2 | minor | `src/gd_tools/commands/check.py:550-554` | On `--coverage` addon-gate abort, `capture_error(...)` is not called; root `--json` envelope shows generic `CommandError` instead of the refusal message (FR-4 gap). | Call `capture_error(error_entry("AddonVersionError", refusal))` before recording the error stage; add `--json` assertion to the gate-refusal test. |
| R3 | minor | `src/gd_tools/commands/check.py:537,553,611,620` | Exit-code aggregation only updates when `exit_code == 0`, so an earlier stage failure (1) masks a later config/environment error (2). | Exit 2 takes precedence: `exit_code = max(exit_code, code)`. |
| R4 | minor | `src/gd_tools/commands/check.py:440-447` | All-stages-skipped text mode prints the three skipped lines twice (direct print + `finish(2)` summary). | Remove the redundant pre-`finish` loop. |
| R5 | minor | `src/gd_tools/commands/doctor.py:106-143` | Outside a project, `doctor --fix` swallows `ConfigError` into `DoctorFixResult.config_error` and exits 1, while `docs/USER_GUIDE.md` documents exit 2. The `except GdToolsError` handler is unreachable for `find_project_root()` errors. | Exit `fix_result.config_error.exit_code` (2) when present; update the outside-project payload test. |
| R6 | minor | `src/gd_tools/addons_manager.py:233-245` | `_inspect_one()` checks missing files before the version comparison; a newer-than-CLI addon with a renamed/removed legacy file is classified missing and downgraded by update/`doctor --fix`. | Parse the version stamp first; deployed > CLI → `STATUS_NEWER`, `needs_update=False`, before legacy file checks. |
| R7 | minor | `src/gd_tools/commands/check.py:215-221` | Empty lint annotations (`""`) still appended → spurious blank line in `github-actions` mode. | Append only when non-empty. |
| R8 | nit | `src/gd_tools/doctor.py:759-770` | `doctor --fix` does not recognize dot-prefixed `.gdlintrc`/`.gdformatrc`, so it creates duplicate rc files in projects using them. | Treat existing dot-prefixed rc files as satisfying the check. |
| R9 | nit | `docs/USER_GUIDE.md:2496-2498` | Documented `check --report-format json` payload omits `exit_code` and `error_stages`. | Add both keys to section 3.14. |

## Acceptance-criteria coverage (reviewer-assessed)

| ID | Assessment |
|---|---|
| AC-1 | Pass |
| AC-2 | Pass |
| AC-3 | Pass |
| AC-4 | Partial (R1 breaks SARIF line attribution for test failures) |
| AC-5 | Partial (R2 parity gap) |
| AC-6 | Pass |

Reviewer checks run: `git diff --stat`/`--name-only` from base, log,
`git diff … -- src/gd_tools/init.py` (0 lines, untouched confirmed), source
inspection. No tests were re-run by the reviewer; primary integrated run
(2461 passed, coverage 94.04%) stands.

## Disposition

Review-fix round 1 addresses R1–R9 (code + tests; R9 docs). Re-review of the
fix diff follows; overrides, if any, are recorded here after round 1.

## Round 2 — Re-review: PASS

Re-reviewer (`antigravity:gemini-helium`, read-only) verified the fix diff
`0307652a..974485bc` against every round-1 finding:

| ID | Disposition | Evidence |
|---|---|---|
| R1 | fixed | `_parse_location()` strips up to two trailing numeric segments via `rpartition`, preserving `res://`/drive-letter colons; `"line N"` → `("", N, None)`. Tests cover `res://…:42`, `:42:7`, `C:\…:42`, `"line 42"` in SARIF + GitHub Actions (`test_check_command.py:537-614`). |
| R2 | fixed | `capture_error(error_entry("AddonVersionError", refusal))` at `check.py:560`; `--json` gate test asserts code/message/exit. |
| R3 | fixed | All aggregation sites use `exit_code = max(...)`; tests cover 1-then-2 → exit 2. |
| R4 | fixed | Redundant skipped-lines loop removed; exactly-once assertion. |
| R5 | fixed | `doctor --fix` exits `config_error.exit_code` (2) outside a project; payload + doctor tests updated. |
| R6 | fixed | Newer-than-CLI stamp classified before missing-file checks; 999.0.0-with-missing-file test. |
| R7 | fixed | Empty lint annotations no longer appended; clean-run stdout assertion. |
| R8 | fixed | Dot-prefixed `.gdlintrc`/`.gdformatrc` recognized; no duplicates. |
| R9 | fixed | USER_GUIDE §3.14 documents `exit_code` + `error_stages`. |

New findings: none. AC-4 and AC-5 now assessed **pass**. Verdict: **PASS**
(2 rounds; 9/9 findings fixed; no overrides). `init.py` untouched from both
`0307652a` and base `d5dd0f3d`.
