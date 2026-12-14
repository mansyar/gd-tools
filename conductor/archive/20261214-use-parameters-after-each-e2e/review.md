# Review: Fix pre-existing E2E failures: use_parameters case preflight and after_each error-status classification

- **Track:** `20261214-use-parameters-after-each-e2e`
- **Type:** `bug`
- **Branch:** `t3/use-parameters-after-e2e`
- **Range:** `fd7d5a96..HEAD` (code diff excludes `conductor/`)
- **Date:** `2026-12-15`
- **Verdict: PASS** (round 2) — round 1 was `BLOCK` with one High (F3) and two Medium (F1, F2) findings; all three are resolved and the delta review found nothing new.

## Summary

The diagnosis holds and the harness fix is the right shape: `pyproject.toml`'s
`pythonpath = ["src"]` only applies in-process to pytest, so every E2E subprocess
was importing the globally installed `gd_tools` 0.10.0. Preferring
`python -m gd_tools` with the checkout's `src` first on the child `PYTHONPATH`
makes Godot receive this checkout's addon, and the new integration regression
pins `after_each` assertion failures after an already-failing body in both the
message and `diagnostics["failures"]`. Volume was small (3 files, 113 insertions),
reviewed in one pass; the full suite was not re-run because the code tree is
byte-identical to the primary's green run.

Three gaps remain under FR-2 and its own regression pin. F3 is reclassified from
the reviewer's Medium to **High**: FR-2 names script errors explicitly, and a
script error raised in `after_each()` currently leaves the offending test entry at
`"passed"`/`"failed"` while only the suite escalates — a `must` requirement's
per-test clause is unimplemented. F1 and F2 are genuine test-adequacy gaps
(a vacuous pin and an untested timeout branch). All three are objective and
in scope, so they go to Phase R1 rather than to issues.

Round 2 re-reviewed the `ef57102b..HEAD` delta after Phase R1 and returned
**PASS** with no findings. F3 is now fixed in the runner (`after_each` consumes
its error trap and folds script errors into that test's own `error` status and
message, alongside any body failure), and F1/F2 are pinned by tests that fail
without their fix: the harness pin competes a fake console script against
checkout-first resolution and covers the installed fallback, and the timeout
case pins `after_each timed out` after a failing body. The delta reviewer also
confirmed `before_each`, ordinary body failures, clean hooks and suite-level
`error` dominance are unaffected.

## Verification

| Layer | Command | Result | Evidence |
|---|---|---|---|
| lint | `ruff check src/ tests/` | pass (0) | `verification/integrated.md` |
| format | `black --check src/ tests/` | pass (0) | `verification/integrated.md` |
| unit | full `pytest` (includes `tests/unit`) | pass (2349 passed, 10 skipped) | `verification/integrated.md` |
| integration | full `pytest` | pass | `verification/integrated.md` |
| e2e | full `pytest` (Godot 4.7.2) | pass | `verification/integrated.md` |
| coverage | coverage gate | pass (95.53% ≥ 80% line / 70% branch) | `verification/integrated.md` |
| build | `python -m build` | not run — no packaging surface changed | n/a |

Reused rather than re-run: `git diff --name-only 47ee1f39..HEAD -- . ':!conductor'`
is empty, so the code tree matches the primary's full-suite run exactly.

## Requirements

| ID | Implemented by | Verified by | Status |
|---|---|---|---|
| FR-1 | preflight/runner case-selector resolution; harness checkout resolution (`tests/e2e/test_native_cli.py`) | `test_native_cli_selects_use_parameters_case_by_original_index`; `tests/e2e/test_native_preflight.py` negatives; `tests/unit/test_native_cli_harness.py` | covered |
| FR-2 | `gd_tools_test_runner.gd::_run_test_attempt` (assertion failures, timeouts, body and `after_each` script errors) | `test_native_integration_cleanup_failure_is_infrastructure_error`, `..._cleanup_error_after_failing_body_keeps_body_diagnostics`, `..._cleanup_timeout_...`, `..._after_each_script_error_...`, AC-3 E2E | covered |
| FR-3 | runner record/finish precedence, `orchestrator.py`, `native_test/command.py` | AC-3 E2E, `test_native_command.py`, `test_native_orchestrator.py` | covered |
| NFR-1 | preflight rejection path | preflight negatives: `is not parameterized`, `has no case '[nobody]'` | covered |
| NFR-2 | runner diagnostics for body failure / hook timeout / engine escalation | `tests/e2e/test_native_integration.py`, `test_native_cli.py`, `test_native_runtime.py` | covered |
| NFR-3 | full suite, no deselections | `verification/integrated.md` | covered |
| AC-1 | phase 1 harness fix | phase-1 evidence (exit 1, only `test_item[beta]` failed) | covered |
| AC-2 | unchanged preflight rejection | phase-1 evidence (`5 passed`) | covered |
| AC-3 | runner precedence | phase-2 evidence (`1 passed`, both orders exit 2) | covered |
| AC-4 | full static + full pytest | `verification/integrated.md` | covered |

## Findings

### Critical

- none

### High

#### F3 — `after_each()` script errors do not classify the test itself as `"error"`

- **File:** `src/gd_tools/addons/gd-tools-test/gd_tools_test_runner.gd:450` (with
  `:445-454`, `:983`, `:1016-1028`)
- **What:** the `after_each` error trap's result is discarded (`_end_error_trap()`),
  so `script_errors` from the hook never reach the per-test status block. A script
  runtime error in `after_each()` escalates only the suite via the post-run log
  scan; the offending test entry keeps `"passed"`/`"failed"`.
- **Why:** FR-2 says a test whose `after_each()` records assertion failures,
  script errors, or times out must classify that test's status as `"error"`. The
  per-test clause is unimplemented for script errors, so a consumer reading the
  artifact index sees a passing test inside an errored suite.
- **Fix:** capture `var cleanup_trap := _end_error_trap()`, take
  `cleanup_trap.get("script_errors", [])`, and escalate the test to `"error"`
  with `_script_error_message(...)` merged alongside any body failure and cleanup
  assertion failure, in the style already used for body `script_errors` and
  `cleanup_failures`. Add a test raising a real script error inside `after_each()`
  that asserts the test's own `status == "error"`.
- **Requirement:** FR-2.
- **Test gap:** no coverage for a script error raised in `after_each()`.
- **Resolution (round 2):** fixed in `0849ec4e` — `_run_test_attempt` captures
  `cleanup_trap_result = _end_error_trap()`, takes `cleanup_script_errors`, and
  escalates the test to `"error"` with `_script_error_message(...)` merged into
  `cleanup_parts`/`message`; `_begin_error_trap()` clears prior hits so body and
  hook errors are not duplicated. Regression:
  `test_native_integration_after_each_script_error_marks_test_error` asserts the
  offending test's own `status == "error"`, exit `2`, and the error text.

### Medium

#### F1 — the harness regression pin passes even if checkout-first resolution is removed

- **File:** `tests/unit/test_native_cli_harness.py:23-27`
- **What:** the test calls `_gd_tools_command()` with no competing console script
  next to `sys.executable`; the function's own fallback returns
  `[sys.executable, "-m", "gd_tools"]` in that situation (the console scripts live
  in `Scripts/`, not beside `python.exe`), so deleting the checkout-first branch
  would leave the test green. The installed-CLI fallback branch is also untested.
- **Why:** a regression pin that cannot fail is not a pin.
- **Fix:** put fake `gd-tools`/`gd-tools.exe` in `tmp_path`, monkeypatch
  `sys.executable` to a sibling path, assert the module form is still returned;
  then monkeypatch `SRC_DIR` to a missing directory and assert the installed-CLI
  fallback is returned.
- **Requirement:** FR-1.
- **Test gap:** the pin itself.
- **Resolution (round 2):** fixed in `c24022d5` — fake `gd-tools`/`gd-tools.exe`
  sit beside a monkeypatched `sys.executable`, so checkout-first must still
  return `[sys.executable, "-m", "gd_tools"]`, and pointing `SRC_DIR` at a missing
  directory must return the sibling console script.

#### F2 — `after_each()` timeout classification has no test

- **File:** `src/gd_tools/addons/gd-tools-test/gd_tools_test_runner.gd:446-453`,
  `:481-492`
- **What:** `cleanup_timed_out` → `"error"` plus
  `"after_each timed out after ..."` is implemented but never exercised; existing
  timeout tests time out in the body or `before_all`.
- **Why:** FR-2 names timeouts explicitly; an untested branch is unverified.
- **Fix:** integration test whose `after_each()` awaits past the per-test timeout
  after a failing body; assert run `error`, test `error`, and both the body
  failure and the timeout text in the message.
- **Requirement:** FR-2.
- **Test gap:** `cleanup_timed_out`.
- **Resolution (round 2):** fixed in `2b62ceae` —
  `test_native_integration_after_each_timeout_marks_test_error` drives a failing
  body followed by an `after_each` await past `test_timeout=0.5` and pins run
  `error`, test `error`, and both `body failed first` and `after_each timed out`
  in the message.

### Low

- none

## Plan compliance

- All phases are `verified` with `Result`, `Checkpoint`, `Evidence`; all eight
  tasks `[x]` and backed by commits `5f32d6a3`, `9214efcf`, `2bbf284a`,
  `c24022d5`, `2b62ceae`, `0849ec4e`.
- Deviations: the Phase 2 regression lives in
  `tests/e2e/test_native_integration.py`, recorded in `phase-2.md` as sanctioned
  by its own task text.
- Dropped tasks: none.
- Out-of-scope note (not a finding): sibling E2E modules
  (`test_changed_e2e.py`, `test_native_shard_e2e.py`,
  `test_ternary_coverage_e2e.py`, `test_boolop_coverage_e2e.py`) still resolve
  `bin_dir / gd-tools(.exe)` themselves. That pre-dates this track and is recorded
  as a roadmap follow-up rather than fixed here.

## Debt

- Deferred: sibling E2E modules' duplicated CLI resolution (out of scope; see
  above). Candidate for a roadmap item if it ever masks a stale-install failure
  again.

## History

| Round | Verdict | Critical | High | Medium | Low | Fixed |
|---|---:|---:|---:|---:|---:|---|
| 1 | BLOCK | 0 | 1 | 2 | 0 | — |
| 2 | PASS | 0 | 0 | 0 | 0 | F1, F2, F3 |

## Doc sync

updated — `conductor/tech-stack.md` §9 gained a dated bullet recording that an
`after_each()` assertion failure, timeout, or script error now classifies the
test itself as `"error"` (body diagnostics retained), alongside the existing
harness-resolution bullet from the pre-review sync. No product or guideline
document needed a change: the native runtime contract is unchanged and no
user-facing CLI surface moved.
