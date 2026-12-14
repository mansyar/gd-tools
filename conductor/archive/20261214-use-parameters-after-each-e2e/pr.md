## Summary

Restores green default E2E runs by removing the two long-standing `tests/e2e/test_native_cli.py` failures from `main`. The root cause turned out to be environmental rather than structural: the E2E harness resolved `gd-tools` from the interpreter's script directory, so it exercised a globally installed 0.10.0 release instead of the checkout, reporting an old `use_parameters` preflight bug and an old `after_each` misclassification that this tree had already fixed.

The harness now runs the checkout (`python -m gd_tools` with the repo's `src` first on the child `PYTHONPATH`), with the installed console script kept only as a fallback. Review found genuine gaps behind the false alarms — an `after_each()` script error never set the offending test's own status to `"error"`, and two branches were untested — so this track also closes those with the runner fix and regression tests.

## Track

- **ID:** `20261214-use-parameters-after-each-e2e`
- **Type:** `bug`
- **Spec:** [`conductor/archive/20261214-use-parameters-after-each-e2e/spec.md`](conductor/archive/20261214-use-parameters-after-each-e2e/spec.md)
- **Plan:** [`conductor/archive/20261214-use-parameters-after-each-e2e/plan.md`](conductor/archive/20261214-use-parameters-after-each-e2e/plan.md)
- **Review:** [`conductor/archive/20261214-use-parameters-after-each-e2e/review.md`](conductor/archive/20261214-use-parameters-after-each-e2e/review.md)

## What happened

| Phase | Goal | Result | Checkpoint | Notes |
| --- | --- | --- | --- | --- |
| 1: `use_parameters` case-selector preflight resolution | Make `method[case]` selection work end to end | verified | `851170a0` | Product code needed no change; the harness was testing a stale installed release. Harness resolution fixed and pinned. |
| 2: `after_each` error-status classification and full verification | Confirm `error` dominance and green the whole suite | verified | `4d9fdc90` | Negative finding: classification was already correct on this tree. Added the missing `after_each`-after-failing-body regression. |
| R1: Review fixes | Close F1, F2, F3 | verified | `82bdeae4` | F3 was a real FR-2 gap: `after_each` script errors now mark the test itself `error`. |

## Requirements

- [x] `FR-1` - `method[case]` selectors work with `use_parameters(...)`, preserving original indices and selecting only that case (phases 1 + 2 E2E).
- [x] `FR-2` - `after_each()` assertion failures, timeouts and script errors classify the test as `"error"` while keeping body diagnostics visible (`tests/e2e/test_native_integration.py`).
- [x] `FR-3` - Suite/run aggregation keeps `"error"` dominant over `"failed"` (exit 2) regardless of order (E2E + `tests/unit/test_native_command.py`, `test_native_orchestrator.py`).
- [x] `NFR-1` - Unparameterized `method[case]` still fails preflight with `is not parameterized`; unknown cases report `has no case '[...]'`.
- [x] `NFR-2` - Ordinary body failures still yield `"failed"`/exit 1; `before_each` and engine-level escalation untouched.
- [x] `NFR-3` - Full suite green with zero deselections.
- [x] `AC-1` - `test_native_cli_selects_use_parameters_case_by_original_index` passes (exit 1, only `test_item[beta]` failed).
- [x] `AC-2` - Preflight negatives still reject unparameterized selectors.
- [x] `AC-3` - `test_native_cli_error_status_dominates_failed_in_both_orders` passes for both orders with exact per-test statuses.
- [x] `AC-4` - `ruff check src/ tests/`, `black --check src/ tests/` and full `CI=true pytest` all pass.

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | pass (exit 0) | `conductor/archive/20261214-use-parameters-after-each-e2e/verification/integrated.md` |
| format | `black --check src/ tests/` | pass (exit 0) | `conductor/archive/20261214-use-parameters-after-each-e2e/verification/integrated.md` |
| unit | `CI=true pytest` | pass | `conductor/archive/20261214-use-parameters-after-each-e2e/verification/integrated.md` |
| integration | `CI=true pytest` | pass | same |
| e2e (Godot 4.7.2) | `CI=true pytest` | pass — `2351 passed, 10 skipped in 1008.78s` | `.conductor/evidence/phaseR1-primary-pytest.log` (runtime) |
| coverage | gate 80% line / 70% branch | pass — 95.53% | integrated evidence |
| build | `python -m build` | not run — no packaging surface changed | n/a |

## Review

- **Verdict:** `PASS`
- **Rounds:** 2
- **Fixed:** 3 findings (F1 harness pin adequacy, F2 `after_each` timeout coverage, F3 `after_each` script-error classification)
- **Accepted/deferred:** 0 — one out-of-scope observation (sibling E2E modules still resolve their own console script) is recorded as debt in `review.md`

## Deviations and risks

- Phase 2's regression test was placed in `tests/e2e/test_native_integration.py` rather than the plan's literal `Touches` list, because the existing cleanup-error fixtures live there; recorded in phase evidence.
- Risk: E2E now depends on `src/gd_tools` existing in the repo root. A wheel-only checkout without `src/` still falls back to the installed console script, which is the pre-existing behavior.
- The `after_each` runner change is narrow: it consumes the existing error trap for the hook and merges its script errors into that test's status/message; `before_each`, body handling and suite precedence are unchanged.

## Follow-ups

- none (sibling E2E harness duplication is noted as debt in `review.md`)

## Rollback

```bash
# Merge commit
git revert --no-edit -m 1 <merge-commit>
```

No migration, feature flag or data changes are involved.
