# Phase R1 Verification — Review Fixes (F1, F2, F3)

- **Track:** `20261214-use-parameters-after-each-e2e`
- **Phase:** R1 (review-fix loop, round 1 of max 2)
- **Branch:** `t3/use-parameters-after-each-e2e`
- **Phase base:** `ef57102b`
- **Date:** 2026-12-15
- **Result:** verified

## F1 — Make the harness regression pin meaningful

### Root cause

`tests/unit/test_native_cli_harness.py::test_e2e_harness_invokes_checkout_module`
called `_gd_tools_command()` with no competing `gd-tools` / `gd-tools.exe`
beside `sys.executable`. Because `_gd_tools_command()` falls back to
`[sys.executable, "-m", "gd_tools"]` when no console script exists, the two
branches produced the identical value: the test still passed if the
checkout-first branch in `tests/e2e/test_native_cli.py` were deleted.

### Change

Rewrote the test using `tmp_path`:

- Create fake `gd-tools` and `gd-tools.exe` files in `tmp_path`.
- Monkeypatch `harness.sys.executable` to a path inside `tmp_path`, making the
  fake scripts its siblings.
- Assert the checkout-first branch still returns
  `[harness.sys.executable, "-m", "gd_tools"]` while `harness.SRC_DIR` points
  at a real `src/gd_tools` (asserted explicitly).
- Monkeypatch `harness.SRC_DIR` to a missing directory and assert the
  installed-CLI fallback returns the fake console script (`gd-tools.exe`).

All filesystem activity stays inside `tmp_path`. The existing PYTHONPATH
ordering test was left unchanged.

### Test that pins it

`tests/unit/test_native_cli_harness.py::test_e2e_harness_invokes_checkout_module`
now distinguishes the branches: deleting the checkout-first branch makes the
first assertion see the fake console script instead of `-m gd_tools`, and
deleting the fallback makes the second assertion fail.

Scoped run:

```powershell
$env:CI="true"; python -m pytest tests/unit/test_native_cli_harness.py --no-cov -q
```

Result: exit **0**, `2 passed in 0.99s`.

## F2 — Cover `after_each()` timeout classification

### Root cause

`gd_tools_test_runner.gd::_run_test_attempt()` already set `cleanup_timed_out`
and classified the test `"error"` with an `after_each timed out after ...`
message, but no test exercised that path. Coverage, not behavior, was missing.

### Change

Added to `tests/e2e/test_native_integration.py`:

- `_after_each_timeout_files()` — a suite whose body asserts
  `false, "body failed first"` and whose `after_each()` awaits a `1.0s` timer.
- `test_native_integration_after_each_timeout_after_failing_body_is_error` —
  drives the runner with `_run_native(..., test_timeout=0.5)`, i.e. the
  file's existing `test_timeout` helper, which sets the per-test timeout in
  the manifest. No new configuration mechanism was introduced. Asserts run
  status `"error"`, the test's own status `"error"`, and that both the body
  failure and `after_each timed out` remain in `message`.

### Test that pins it

`tests/e2e/test_native_integration.py::test_native_integration_after_each_timeout_after_failing_body_is_error`

Scoped run:

```powershell
$env:CI="true"; python -m pytest tests/e2e/test_native_integration.py::test_native_integration_after_each_timeout_after_failing_body_is_error --no-cov -q
```

Result: exit **0**, `1 passed in 8.37s`.

## F3 — Classify an `after_each()` script error as that test's `"error"`

### Root cause

In `_run_test_attempt()` the `after_each` error-trap result was discarded
(`_end_error_trap()` was called without capturing its return value, unlike the
test body a few lines above). A real GDScript runtime error raised inside
`after_each()` therefore never reached the per-test verdict: at most the
post-run engine-log scan escalated the suite through a synthetic `<engine>`
entry while the offending test kept `"passed"`/`"failed"`. FR-2 requires the
test whose `after_each()` records a script error to be classified `"error"`.

### Change

`src/gd_tools/addons/gd-tools-test/gd_tools_test_runner.gd`:

- Capture the `after_each` `_end_error_trap()` result into
  `cleanup_trap_result` and extract its `script_errors` into
  `cleanup_script_errors`.
- Extend the cleanup escalation condition to also fire when
  `cleanup_script_errors` is non-empty, keeping `status = "error"`.
- Compose `cleanup_message` from every actionable cause (cleanup timeout,
  cleanup assertion failure, and `after_each script error:` via
  `_script_error_message(...)`), joined with `"; "`, then merge it with any
  preceding body-failure message using the same composition style as the
  body `script_errors` branch above. When the pre-fix runner is used with the
  pre-fix message logic, the timeout-only and assertion-only messages are
  unchanged in the common case.

### Test that pins it

`tests/e2e/test_native_integration.py::test_native_integration_after_each_script_error_is_the_tests_error`
uses `_after_each_script_error_files()`, whose `after_each()` calls a
nonexistent method through a `Variant` — a real `ERROR_TYPE_SCRIPT` runtime
error, not `push_error()` — while the body passes. It drives the bundled
runner via the file's existing `_run_runner_headless()` helper to obtain the
real process exit code, and asserts:

- `result.status == "error"` (suite/run status),
- `returncode == 2`,
- the offending test entry's own `status == "error"`,
- the message retains `nonexistent_method_in_after_each`.

**Regression proof:** with the pre-fix runner temporarily restored from
`HEAD`, the test failed with `AssertionError: assert 'passed' == 'error'`
(exit 1), confirming it pins the fix; after restoring the fixed runner it
passed again.

Scoped runs:

```powershell
$env:CI="true"; python -m pytest tests/e2e/test_native_integration.py::test_native_integration_after_each_script_error_is_the_tests_error --no-cov -q
```

Result: exit **0**, `1 passed in 7.62s` (`1 passed in 7.71s` after the
negative-proof restore).

No existing test asserted the old hook-script-error behaviour, so no existing
expectations were changed.

## Full verification

Exact phase verification command, run verbatim once in the foreground after
the scoped runs were green:

```powershell
ruff check src/ tests/; black --check src/ tests/; $env:CI="true"; python -m pytest
```

No `--deselect`, no `-k` filter, no `-o addopts` override, no retries.

| Command | Exit code | Result |
| --- | ---: | --- |
| `ruff check src/ tests/` | 0 | `All checks passed!` |
| `black --check src/ tests/` | 0 | `210 files would be left unchanged.` |
| `$env:CI="true"; python -m pytest` | 0 | `2351 passed, 10 skipped in 1156.36s (0:19:16)` |
| **Overall** | **0** | green — all three commands succeeded |

Summary line (verbatim):

```
================ 2351 passed, 10 skipped in 1156.36s (0:19:16) ================
```

Collected **2361** items = 2351 passed + 10 skipped; **0 failed, 0
deselected**. The 10 skips are the pre-existing `tests/performance/`
benchmarks, unrelated to this phase. Relative to Phase 2 (2349 passed), the
two added regressions account for the +2.

Coverage totals (against the 80% line / 70% branch gate):

```
TOTAL                                          6405    233   2032    130    96%
Required test coverage of 80.0% reached. Total coverage: 95.53%
```

Godot `4.7.2.stable.mono.official.ed1daf0bf` ran all E2E tests; the modified
runner was parsed and executed by the new integration test. Coverage HTML was
written to `htmlcov`.

## Files changed

- `tests/unit/test_native_cli_harness.py` — F1 (rewrite of the checkout pin, `c24022d5`)
- `tests/e2e/test_native_integration.py` — F2 + F3 regressions (`2b62ceae`)
- `src/gd_tools/addons/gd-tools-test/gd_tools_test_runner.gd` — F3 root-cause fix (`0849ec4e`)
- `conductor/tracks/20261214-use-parameters-after-each-e2e/verification/phase-R1.md` — this evidence file

## Deviations

None. All code and test changes stayed inside the brief's `Touches` list. No
existing test expectation was changed, no plan/spec/metadata/registry file was
edited, no branch switch, push, merge, rebase, reset, clean, tag or stash was
performed, and no background job was started.

## Blockers

None. The one product change (F3) is required by FR-2; F1 and F2 were coverage
gaps with no behavior change needed.

## JSON report

```json
{
  "phase": "R1",
  "status": "ok",
  "tasks": [
    {"id": "R1.T1", "status": "done", "commits": ["c24022d5"], "finding": "F1"},
    {"id": "R1.T2", "status": "done", "commits": ["2b62ceae"], "finding": "F2"},
    {"id": "R1.T3", "status": "done", "commits": ["2b62ceae", "0849ec4e"], "finding": "F3"}
  ],
  "commits": ["c24022d5", "2b62ceae", "0849ec4e"],
  "files_changed": [
    "tests/unit/test_native_cli_harness.py",
    "tests/e2e/test_native_integration.py",
    "src/gd_tools/addons/gd-tools-test/gd_tools_test_runner.gd",
    "conductor/tracks/20261214-use-parameters-after-each-e2e/verification/phase-R1.md"
  ],
  "verification": {
    "command": "ruff check src/ tests/; black --check src/ tests/; $env:CI=\"true\"; python -m pytest",
    "exit_code": 0,
    "summary_line": "2351 passed, 10 skipped in 1156.36s (0:19:16)",
    "coverage": "TOTAL 6405 stmts, 233 miss, 2032 branches, 130 partial, 96% cover; Required test coverage of 80.0% reached. Total coverage: 95.53%"
  },
  "deviations": [],
  "blockers": [],
  "notes": "F1 pinned checkout-first CLI resolution with a competing console script and covered the installed fallback; F2 added the untested after_each timeout path; F3 captured the after_each error-trap result and classified its script errors as the test's own error (negative proof: test failed with 'passed' == 'error' on the pre-fix runner). Full suite green with 0 failures and 0 deselections."
}
```

## Primary verification

Re-ran the phase verification command on this tree after the executor's run, at `82bdeae4` (working tree clean), before marking the phase complete.

| Layer | Command | Exit | Result |
| --- | --- | --- | --- |
| Static lint | `ruff check src/ tests/` | 0 | All checks passed |
| Static format | `black --check src/ tests/` | 0 | 210 files would be left unchanged |
| Unit + integration + E2E | `$env:CI="true"; python -m pytest` | 0 | `2351 passed, 10 skipped in 1008.78s (0:16:48)` |
| Coverage gate | included in the pytest run | 0 | `TOTAL 6405 233 2032 130 96%`, `Total coverage: 95.53%` (gate 80% line / 70% branch) |

Scoped checks run first, all green: `tests/unit/test_native_cli_harness.py --no-cov` -> `2 passed in 0.64s`; the whole `tests/e2e/test_native_integration.py` file -> `19 passed in 105.66s`.

Logs: `.conductor/evidence/phaseR1-primary-summary.txt`, `.conductor/evidence/phaseR1-primary-pytest.log`, `.conductor/evidence/phaseR1-primary-ruff.log`, `.conductor/evidence/phaseR1-primary-black.log` (runtime evidence, not committed).

Non-conductor diff since the phase base `ef57102b`: 3 files, 164 insertions, 12 deletions — inside the phase `Touches`, with the runner change limited to capturing the `after_each` error-trap result and folding its script errors into that test's status and message.
