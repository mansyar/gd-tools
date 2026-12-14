# Integrated Verification - Fix pre-existing E2E failures: use_parameters case preflight and after_each error-status classification

- **Track:** `20261214-use-parameters-after-each-e2e`
- **Branch:** `t3/use-parameters-after-e2e`
- **Date:** 2026-12-15
- **Range:** `fd7d5a96` (track base, `main`) .. `ef2ac284` (phase 2 plan checkpoint)
- **Final phase checkpoint:** `4d9fdc90` (Phase 2 evidence); HEAD `ef2ac284` is
  conductor-only above it (`git diff --name-only 4d9fdc90..HEAD -- . ':!conductor'`
  is empty), so the code tree is byte-identical to the tree that was verified.
- **Result:** **pass** — every configured verification layer is green, including the
  full suite with zero deselections. Both tracked E2E failures now pass.

## Commands

The full suite was run by the primary agent on the final code tree (HEAD
`4d9fdc90` + conductor-only commits) with the phase verification command exactly as
the plan specifies. `CI=true <cmd>` is not valid PowerShell, so the equivalent
`$env:CI="true"; python -m pytest` spelling was used.

| Layer | Command | Exit | Result | Evidence |
|---|---|---:|---|---|
| static (lint) | `ruff check src/ tests/` | 0 | `All checks passed!` | `phase-2.md` → Primary verification; `.conductor/evidence/phase2-primary-summary.txt` |
| static (format) | `black --check src/ tests/` | 0 | `210 files would be left unchanged.` | same |
| unit | `$env:CI="true"; python -m pytest` (full suite includes `tests/unit`) | 0 | 2349 passed, 10 skipped | `.conductor/evidence/phase2-primary-pytest.log` |
| integration | `$env:CI="true"; python -m pytest` (full suite includes `tests/integration`, `tests/e2e/test_native_integration.py`) | 0 | 2349 passed, 10 skipped | same |
| e2e | `$env:CI="true"; python -m pytest` (full suite includes `tests/e2e/**`, Godot `4.7.2.stable.mono.official.ed1daf0bf`) | 0 | 2349 passed, 10 skipped | same |
| coverage | coverage gate inside the same run | 0 | `TOTAL 6405 233 2032 130 96%`; `Required test coverage of 80.0% reached. Total coverage: 95.53%` | same |
| full suite | `$env:CI="true"; python -m pytest` | 0 | `2349 passed, 10 skipped in 1880.89s (0:31:20)` | same |

Configured layers are static / unit / integration / e2e, all satisfied by one full-suite
run plus the two static commands. **0 failed, 0 deselected, 0 retries.** The 10 skips are
the pre-existing `tests/performance/` benchmarks, unrelated to this track.

## Layer reuse

The final phase's layers were reused rather than re-run a third time, which the skill
permits because the code tree has not changed since they ran:

```text
git diff --name-only 4d9fdc90..HEAD -- . ':!conductor'   # (empty)
```

The primary's full-suite run above was executed on that exact code tree, so it *is* the
track-wide integrated run: no diff in `src/` or `tests/` followed it.

## Coverage of the track's acceptance criteria

| ID | Criterion | Evidence | Status |
|---|---|---|---|
| AC-1 | `test_native_cli_selects_use_parameters_case_by_original_index` passes (exit 1, only `test_item[beta]` failed) | Phase 1 evidence: `1 passed` selected; primary re-run on the fixed harness | pass |
| AC-2 | Unparameterized `method[case]` selectors still fail with `is not parameterized` | Phase 1 evidence: preflight selection `5 passed` (unknown-case → `has no case '[nobody]'`, non-parameterized → `is not parameterized`) | pass |
| AC-3 | `test_native_cli_error_status_dominates_failed_in_both_orders` passes (both orders exit 2, status `error`, exact per-test statuses) | Phase 2 evidence: `1 passed`; full suite green | pass |
| AC-4 | `ruff`, `black --check`, full `CI=true pytest` pass with no deselections | table above | pass |

## Phase evidence

| Phase | Scoped verification | Primary result | Evidence |
|---|---|---|---|
| 1 | `ruff` + `black` + `pytest tests/e2e/test_native_cli.py -k test_native_cli_selects_use_parameters_case_by_original_index` | ruff 0, black 0, 1 passed (exit 1 only from the scoped coverage gate) | `verification/phase-1.md` |
| 2 | `ruff` + `black` + full `$env:CI="true"; python -m pytest` | ruff 0, black 0, 2349 passed / 10 skipped, exit 0, 95.53% coverage | `verification/phase-2.md` |

## What changed

Both tracked failures shared one non-product root cause: `tests/e2e/test_native_cli.py`
preferred a globally installed `gd-tools.exe` (release `0.10.0`, far behind this
checkout) over the tree under test, so the E2E suite exercised stale addon code. The
harness now runs `python -m gd_tools` with this checkout's `src` first on the subprocess
`PYTHONPATH`, pinned by `tests/unit/test_native_cli_harness.py`. No product code was
modified: `gd_tools_test_preflight.gd` and `gd_tools_test_runner.gd` on this tree already
implement FR-1/FR-2/FR-3. The behavioural gap that remained was coverage, and it is now
pinned by
`tests/e2e/test_native_integration.py::test_native_integration_cleanup_error_after_failing_body_keeps_body_diagnostics`.

## Residual risks

- **CI differs from this worktree.** The harness now prefers the checkout whenever
  `<repo>/src/gd_tools` exists, which is the intent stated in `pyproject.toml`
  (`pythonpath = ["src"]`). A CI job that deliberately installs the wheel and runs the
  E2E suite from a directory without `src/` still falls back to the console script, so
  the wheel path keeps its own coverage.
- **Environment-dependent E2E.** The Godot-dependent E2E tests remain opt-in on Godot
  being present; on a machine without Godot they are skipped exactly as before. The new
  regression is in that same group.
- **No public surface changed.** No CLI flag, exit-code contract, or `gd-tools.toml`
  schema was touched, matching the spec's assumption.
