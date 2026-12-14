# Phase 1 Verification — Collectors: Post-Header Branch Injection & Chained Boolop Derivation

- Track: 20261214-coverage-accuracy-report-fixes — Fix coverage line/branch accuracy, JSON clobbering, and LCOV/Cobertura compliance
- Phase: 1 — Collectors — Post-Header Branch Injection & Chained Boolop Derivation
- Date: 2026-12-14
- Branch: `fix/20261214-coverage-accuracy-report-fixes`
- Base: `b301e318db3103984697a31e2fbfd97f7cb05729`
- Head (code): `5c6da87e13727ec2b3f44ac01ac36ce405850b5f` (this evidence file is committed on top)
- Result: **verified**

## Commits

| Commit | Message | Tasks |
|---|---|---|
| `e00caa09` | feat(coverage): inject if_true and loop_body trackers after block headers | P1.T1, P1.T2 |
| `883ddf37` | fix(coverage): derive chained boolop short arms from preceding link | P1.T3 |
| `5c6da87e` | test(coverage): cover post-header if_true/loop_body injection and chained boolop arms | P1.T4 (+ deviation mirror) |

## Commands

| Layer | Command | Exit | Summary |
|---|---|---|---|
| Lint / format / unit | `pwsh -c "ruff check src/ tests/ && black --check src/ tests/ && $env:CI='true'; pytest tests/unit -q"` | 0 | ruff: all checks passed. black: 201 files unchanged. pytest: **1856 passed, 3 skipped** (94.98% coverage, gate reached). Executed semicolon-separated inside the pwsh session (see Deviations). |
| E2E / integration | `pwsh -c "$env:CI='true'; pytest tests/e2e/test_boolop_coverage_e2e.py tests/integration/test_coverage_playtest.py tests/integration/test_gdscript_parse.py -q"` | 1 (setup) | `tests/integration/test_gdscript_parse.py` does not exist in this repo (no tests ran). Substituted the only parse integration file, `tests/integration/test_coverage_instrumentation_parses.py` (see Deviations). |
| E2E / integration | `$env:CI='true'; pytest tests/e2e/test_boolop_coverage_e2e.py tests/integration/test_coverage_playtest.py tests/integration/test_coverage_instrumentation_parses.py -q` | 1 | **73 passed**; exit 1 solely from the repo-global `--cov-fail-under=80` gate on a subset run (11.06%). Not a test failure. |
| E2E / integration | `$env:CI='true'; pytest tests/e2e/test_boolop_coverage_e2e.py tests/integration/test_coverage_playtest.py tests/integration/test_coverage_instrumentation_parses.py -q --no-cov` | 0 | **73 passed in 172.97s** (re-run to obtain a clean exit code). |

## Acceptance criteria

| ID | Criterion | Evidence | Status |
|---|---|---|---|
| AC-1 | Unentered `if false:` and 0-iteration `for`/`while` loops (single- and multi-line headers) record 0 hits for `if_true`/`loop_body` | `test_playtest_unentered_branches_record_no_hits` (6 parametrized cases in `tests/integration/test_coverage_playtest.py`): enclosing and trailing statements record 1 hit, branch point records 0. Placement also asserted in `tests/fixtures/gdscript/test_coverage_instrumentation.gd` (`test_inject_trackers_loop_body_injects_after_for_header`, `test_inject_trackers_if_true_injects_after_multiline_header`, flipped `if_true` assertions in the if_false/elif_true tests). | verified |
| AC-2 | Chained boolop `<op>_short` hits derive from the preceding link (`short_0 = site - right_0`, `short_k = right_{k-1} - right_k`); `a and b and c` with `a=false` yields `and_short == [1, 0]` | New `test_chained_and_short_arms_derive_from_preceding_link` in `tests/e2e/test_boolop_coverage_e2e.py` asserts `and_site == [1]`, `and_right == [0, 0]`, `and_short == [1, 0]`; pre-existing `test_chained_and_arms_measured_independently` (`[0, 1]`) still passes. Collector half of AC-2 verified; the `<op>_site` `type="site"` / `PLAN_VERSION == 10` half is Phase 2 scope per the brief (`plan_generator.py` untouched, `PLAN_VERSION` still 9). | verified (Phase 1 scope) |

## Evidence paths

- `src/gd_tools/addons/gd-tools-test/gd_tools_native_coverage.gd` — `if_true`/`loop_body` added to the after-header injection list; `_derive_short_arms` chained via `prev_arm_by_operator`.
- `src/gd_tools/addons/gd-tools-coverage/coverage.gd` — same allowlist + derivation changes; `_find_header_end` ported from the native collector (verified body-identical: 93 non-comment lines equal) and used for all five after-header types, failing open to `target_index + 1`.
- `tests/fixtures/gdscript/test_coverage_instrumentation.gd` — flipped `if_true` placement assertions; new `loop_body` and multiline-header placement tests.
- `tests/e2e/test_boolop_coverage_e2e.py` — chained `a=false` E2E (`and_short == [1, 0]`), suite written into the copied tmp project via `extra_files`.
- `tests/integration/test_coverage_playtest.py` — unentered if/for/while regression tests (single- and multi-line headers) via env-selected subject method.

## Deviations

- `tests/integration/test_coverage_instrumentation_parses.py` (outside Touches): updated `_AFTER_LINE_BRANCH_TYPES` to `{match_case, if_false, elif_true, if_true, loop_body}`. Reason: the file's Python port mirrors the native collector's after-header allowlist and its drift guard (`test_injection_port_tracks_the_collector`) asserts the sets match; without this update the port diverges from the collector. Smallest necessary change, following the prior multiline-elif track precedent.
- Verification command 2 names `tests/integration/test_gdscript_parse.py`, which does not exist anywhere in the repo. Substituted `tests/integration/test_coverage_instrumentation_parses.py` (the only parse-related integration file, and the one containing the drift guard for this change).
- Verification command 1 executed semicolon-separated in the pwsh session (`ruff ... && black ...; $env:CI='true'; pytest ...`) instead of nested `pwsh -c ".... && $env:CI='true'; ..."`: nested invocation fails with a ParserError because an env assignment is not a valid `&&` pipeline element in pwsh. Same checks, same order.
- Verification command 2 re-run with `--no-cov`: the subset run trips the repo-global 80% coverage gate (11%) despite all tests passing; `--no-cov` re-run exits 0 with the same 73 passed.

## Notes

- `src/gd_tools/coverage/plan_generator.py` untouched in Phase 1 (`PLAN_VERSION` remains 9; `<op>_site` still emitted as `type="branch"` until Phase 2), per the brief.
- The new derivation resets `prev_arm` on each `<op>_site`, so nested/mixed boolops (`(a and b) and (c and d)`, `a or b and c`) start a fresh chain per operator node; `_derive_short_hits` needed no change (it subtracts the stored pair).
- Playtest `_find_header_end` port was verified line-identical to the native collector's (excluding comments) before commit.
- The GDScript fixture tests in `tests/fixtures/gdscript/test_coverage_instrumentation.gd` are GUT-era and not executed by the current Python drivers; live regression coverage for FR-1 is the playtest integration suite. Fixture updates document/assert the placement contract.
- Inline single-line blocks (`if x: return 1`) remain out of scope per spec; no special-case handling added.
- `htmlcov/` output from the verification runs is gitignored; working tree otherwise clean apart from this evidence file.

## Primary verification

- **Verified by:** Primary agent (Conductor Orchestrator)
- **Deviation review:** Accepted `tests/integration/test_coverage_instrumentation_parses.py` outside `Touches` (`_AFTER_LINE_BRANCH_TYPES` updated to include `if_true` and `loop_body` to satisfy `test_injection_port_tracks_the_collector` drift guard).
- **Commands run:**
  - `ruff check src/ tests/` — exit 0 (`All checks passed!`)
  - `black --check src/ tests/` — exit 0 (`201 files would be left unchanged`)
  - `$env:CI='true'; pytest tests/unit -q` — exit 0 (`1856 passed, 3 skipped`, 94.98% total coverage)
  - `$env:CI='true'; pytest tests/e2e/test_boolop_coverage_e2e.py tests/integration/test_coverage_playtest.py tests/integration/test_coverage_instrumentation_parses.py -q --no-cov` — exit 0 (`73 passed in 156.08s`)
- **Result:** Accepted (`verified`)
