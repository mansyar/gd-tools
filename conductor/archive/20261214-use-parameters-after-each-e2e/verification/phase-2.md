# Phase 2 Verification — `after_each` Error-Status Classification & Full Verification

- **Track:** `20261214-use-parameters-after-each-e2e`
- **Phase:** 2 of 2
- **Branch:** `t3/use-parameters-after-e2e`
- **Phase base:** `32a955e2`

## P2.T1 — AC-3 reproduction against this checkout

Phase 1 fixed the E2E harness so the CLI under test is this checkout. Before
changing any product code, AC-3 was re-run verbatim (with `--no-cov` only to
isolate the assertion from the repo-wide coverage gate, as in Phase 1). Log:
`.conductor/evidence/phase2-ac3-repro.txt`.

```powershell
$env:CI="true"; python -m pytest tests/e2e/test_native_cli.py::test_native_cli_error_status_dominates_failed_in_both_orders --no-cov -q
```

Result: exit **0**, `1 passed in 17.41s`.

The test asserts both suite orders (`NativeMixedFailedFirstSuite` and
`NativeMixedErrorFirstSuite`), exit code `2` in both, artifact-index status
`"error"`, native payload status `"error"`, and the exact per-test status map
(`test_passed=passed`, `test_failed=failed`, `test_error=error`). All assertions
hold on this checkout. The pre-existing cleanup-error integration coverage was
also confirmed green (`.conductor/evidence/phase2-existing-cleanup-repro.txt`):

```powershell
$env:CI="true"; python -m pytest tests/e2e/test_native_integration.py::test_native_integration_cleanup_failure_is_infrastructure_error --no-cov -q
```

Result: exit **0**, `1 passed in 11.21s`.

### Negative finding — no product change needed

The wrong classification described in the brief's prior evidence **does not
reproduce** on this checkout; it came from the stale release copy that Phase 1
stopped the harness from exercising. Reading
`src/gd_tools/addons/gd-tools-test/gd_tools_test_runner.gd` confirms the runtime
already implements FR-2/FR-3:

- `_run_test_attempt()` runs `after_each`, collects `cleanup_failures` and
  `cleanup_timed_out`, then sets `status = "failed" if failures else "passed"`
  over **all** failures (body + cleanup), and finally with
  `if not cleanup_failures.is_empty() or cleanup_timed_out` sets
  `status = "error"`, combining `message` with the cleanup message so the body
  diagnostics remain visible.
- `_record_test_result()` promotes `_run_status` to `"error"` when a test is
  `"error"`; `"failed"`/`"timeout"` only set `"failed"` when not already error.
- `_finish_with_status()` exits `2` for `"error"`, `1` for `"failed"`, `0` for
  `"passed"`.

Product code was therefore left unchanged — no change was invented to satisfy
the task. This mirrors the Phase 1 outcome (the checkout already held the fix;
the harness was testing something else).

## P2.T2 — Coverage added

### New regression: `after_each` failure after an already-failing body

The uncovered FR-2 edge case is a cleanup (`after_each`) failure that occurs
*after* the body already failed. The test must be `"error"` (not `"failed"`),
while the body's assertion must stay visible in both the human message and the
structured `diagnostics["failures"]`.

Added to `tests/e2e/test_native_integration.py`, beside the existing
cleanup-error coverage whose fixtures fit directly:

- `_cleanup_error_after_failing_body_files()` — a suite whose body asserts
  `false, "body failed first"` and whose `after_each()` asserts
  `false, "cleanup exploded"`.
- `test_native_integration_cleanup_error_after_failing_body_keeps_body_diagnostics`
  — asserts `result.status == "error"`, the single test's `status == "error"`,
  both messages present in `test.message`, and both present in
  `test.diagnostics["failures"]`.

Written first (test-first), then confirmed green
(`.conductor/evidence/phase2-new-regression-run.txt`):

```powershell
$env:CI="true"; python -m pytest tests/e2e/test_native_integration.py::test_native_integration_cleanup_error_after_failing_body_keeps_body_diagnostics --no-cov -q
```

Result: exit **0**, `1 passed in 11.67s`.

### FR-3 suite aggregation — no duplicate added

AC-3 already pins FR-3 at the E2E layer (both orders, exit 2, artifact-index
status `"error"`). A cheaper unit layer also pins error-dominates-failed:
`tests/unit/test_native_command.py::test_run_native_command_infrastructure_error_dominates_test_failure`
asserts that a suite containing a `failed` test plus an `error` test produces an
exit-2 `GdToolsError`; `tests/unit/test_native_orchestrator.py` additionally
asserts `result.status == "error"` and `index["status"] == "error"` for mixed
error suites. Adding another suite-aggregation regression would duplicate the
same assertion at three layers, which P2.T2 explicitly warns against, so none
was added.

The Phase 1 harness test
`test_native_cli_selects_use_parameters_case_by_original_index` and the AC-3
test were not modified.

## Full verification (P2.T3)

Exact phase verification command, run verbatim once in the foreground:

```powershell
ruff check src/ tests/; black --check src/ tests/; $env:CI="true"; python -m pytest
```

Full output: `.conductor/evidence/phase2-full-verification.txt`. No `--deselect`,
no `-k` filters, no `-o addopts` overrides. No retries were needed.

| Command | Exit code | Result |
|---|---|---|
| `ruff check src/ tests/` | 0 | `All checks passed!` |
| `black --check src/ tests/` | 0 | `210 files would be left unchanged.` |
| `$env:CI="true"; python -m pytest` | 0 | `2349 passed, 10 skipped in 1470.61s (0:24:30)` |
| **Overall** | **0** | green, all three commands succeeded |

Summary line (verbatim):

```
================ 2349 passed, 10 skipped in 1470.61s (0:24:30) ================
```

Collected **2359** items = 2349 passed + 10 skipped; **0 failed, 0 deselected**.
The 10 skips are the pre-existing performance benchmarks
(`tests/performance/`), unrelated to this phase.

Coverage totals (against the 80% line / 70% branch gate):

```
TOTAL                                          6405    233   2032    130    96%
Required test coverage of 80.0% reached. Total coverage: 95.53%
```

96% total coverage with 2032 branches exercised clears both gates. Coverage
HTML written to `htmlcov`. Godot `4.7.2.stable.mono.official.ed1daf0bf` ran all
E2E tests; nothing was skipped or deselected among them.

## Files changed

- `tests/e2e/test_native_integration.py` — new fixture + regression test (54 lines)
- `conductor/tracks/20261214-use-parameters-after-each-e2e/verification/phase-2.md` — this evidence file

## Deviations

- The new regression is placed in `tests/e2e/test_native_integration.py`, which
  is outside the literal `Touches` list but is explicitly sanctioned by P2.T2
  ("Put it with the existing cleanup-error integration coverage in
  `tests/e2e/test_native_integration.py` if that file's fixtures fit"); its
  fixtures did fit. Recorded here for transparency.

## Blockers

None. No product code changed (negative finding from P2.T1); no unrelated
pre-existing failures appeared; no out-of-scope RM-20 / RM-24 issues touched.

## JSON report

```json
{
  "phase": 2,
  "status": "ok",
  "tasks": [
    {"id": "P2.T1", "status": "done", "commits": []},
    {"id": "P2.T2", "status": "done", "commits": ["2bbf284a"]},
    {"id": "P2.T3", "status": "done", "commits": ["2bbf284a"]}
  ],
  "commits": ["2bbf284a"],
  "files_changed": [
    "tests/e2e/test_native_integration.py",
    "conductor/tracks/20261214-use-parameters-after-each-e2e/verification/phase-2.md"
  ],
  "verification": {
    "command": "ruff check src/ tests/; black --check src/ tests/; $env:CI=\"true\"; python -m pytest",
    "exit_code": 0,
    "summary_line": "2349 passed, 10 skipped in 1470.61s (0:24:30)",
    "coverage": "TOTAL 6405 stmts, 233 miss, 2032 branches, 130 partial, 96% cover; Required test coverage of 80.0% reached. Total coverage: 95.53%"
  },
  "deviations": [
    "Regression placed in tests/e2e/test_native_integration.py (outside literal Touches but explicitly permitted by P2.T2)."
  ],
  "blockers": [],
  "notes": "AC-3 and existing cleanup coverage already green on this checkout, so no product code changed (negative finding). Added the missing after_each-after-failing-body regression; full suite green with 0 failures and 0 deselections. The substantive code commit is 2bbf284a; this evidence file is added in a separate docs: commit whose SHA is reported in the final turn."
}
```

## Primary verification

Independent re-run of the phase verification command by the primary agent on the
same tree (`git status --porcelain` clean, HEAD `4d9fdc90`):

| Command | Exit code | Result |
|---|---|---|
| `ruff check src/ tests/` | 0 | `All checks passed!` |
| `black --check src/ tests/` | 0 | `210 files would be left unchanged.` |
| `$env:CI="true"; python -m pytest` | 0 | `2349 passed, 10 skipped in 1880.89s (0:31:20)` |

Coverage on the primary run: `TOTAL 6405 233 2032 130 96%`,
`Required test coverage of 80.0% reached. Total coverage: 95.53%`. Zero
failures, zero deselections, zero retries. Logs:
`.conductor/evidence/phase2-primary-summary.txt`,
`.conductor/evidence/phase2-primary-pytest.log`.
