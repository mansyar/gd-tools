# Phase R2 Verification — Review Finding F3

- **Track:** `20261214-incremental-plan-cache-parallel-lint-format`
- **Phase:** R2 (trivial-fix fast path, review round 2)
- **Base:** `a487e176b4f72408e44873242de0ba5b692f8f2c`
- **Finding:** F3 (Medium, NFR-1) — a sidecar-only deletion could leave a stale
  `plan.json` entry and be reported as a warm hit on the next call.
- **Date:** 2026-12-14

## Primary verification

| Command | Exit | Result |
| --- | --- | --- |
| `python -m ruff check src/ tests/` | 0 | All checks passed |
| `python -m black --check src/ tests/` | 0 | 204 files unchanged |
| `$env:CI='true'; python -m pytest tests/unit tests/integration --no-cov -q` | 0 | 2088 passed, 3 skipped in 63.08s |
| `$env:GD_TOOLS_RUN_BENCHMARK='1'; python -m pytest tests/performance -q --no-cov` | 0 | 7 passed in 90.74s |

`--no-cov` is used only on subsets because `pyproject.toml` applies a repo-wide
`--cov=gd_tools` `fail_under=80` gate; the full unit+integration run satisfies
that gate at 95.62% (see `verification/integrated.md`). The Windows PowerShell
run exports `$env:CI='true'` instead of prefixing the POSIX `CI=true` form.

## Finding resolution

- **F3 — fixed at root cause** in `src/gd_tools/coverage/plan_generator.py`.
  The deletion check now iterates the union of sidecar paths and cached plan
  paths (`set(meta_files) | set(cached_by_path)`). A file still named by a stale
  `plan.json` but absent from the current file set now sets `plan_changed=True`,
  so the next call rebuilds the plan instead of returning a stale hit.
- **Regression test** `test_deleted_plan_entry_without_plan_write_forces_rebuild`
  in `tests/unit/test_plan_generator.py` deletes a tracked file, refreshes the
  sidecar without writing `plan.json`, and asserts the following call is a miss
  whose plan contains only the surviving file. It failed with
  `assert True is False` before the fix and passes after it.
- The delta re-review (round 2) marked F1, F2, F4–F8 fixed and reported
  `PASS WITH FINDINGS`; F3 was the only unresolved finding and is resolved here.
  The reviewer's minor observation about a redundant `not fast_hit` guard is a
  harmless nit and was not changed (no behavioral impact, no scope expansion).

## Scope

Only `src/gd_tools/coverage/plan_generator.py`,
`tests/unit/test_plan_generator.py`, and this evidence file changed. No
Conductor state files were edited by a subagent; no push, merge, reset, or
checkout was performed.
