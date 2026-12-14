# Integrated Verification — Upgrade assertions, Doubler, and snapshot serializer for Godot types & CI check mode

- **Track:** `20261214-assertions-doubler-snapshots-godot-types`
- **Branch:** `t3/assertions-doubler-snapshots-godot-types`
- **Date:** 2026-12-14
- **Range:** `a2e95349` (track base) .. `d8f496f6` (final phase checkpoint commit)
- **Final phase checkpoint:** `f6dd4ad9` (Phase 4 evidence); code tree HEAD `a84d406c`
- **Result:** **pass with recorded pre-existing failures** — every layer required by the
  Verification Strategy is green on this tree; the only red is two E2E tests that were
  proven to fail identically at the track base, before any track commit.

## Commands

Run by the primary on the clean tree at `d8f496f6` (conductor-only commits above
`f6dd4ad9`; `git diff --name-only f6dd4ad9..HEAD -- . ':!conductor'` is empty, so the
code tree is byte-identical to the final phase's tree).

| Layer | Command | Exit | Result | Evidence |
|---|---|---:|---|---|
| static (lint) | `ruff check src/ tests/` | 0 | All checks passed | Phase 4 evidence; re-run at phase 4 acceptance |
| static (format) | `black --check src/ tests/` | 0 | 205 files unchanged | Phase 4 evidence |
| unit | `CI=true pytest` (full suite, unit included) | 1 | 2229 passed, 7 skipped | this file, table below |
| integration | `CI=true pytest` (full suite) | 1 | 2229 passed, 7 skipped | this file |
| e2e | `CI=true pytest` (full suite) | 1 | 2229 passed, 7 skipped | this file |
| coverage | `CI=true pytest` coverage gate | 0 | **96.19% ≥ 80%** — `Required test coverage of 80.0% reached` | this file |
| full suite | `$env:CI="true"; python -m pytest -q` | 1 | `2 failed, 2229 passed, 7 skipped in 913.55s (0:15:13)` | this file |

Configured verification layers are static / unit / integration / e2e; the single
`CI=true pytest` gate covers unit, integration, and e2e, so no layer was skipped.
`CI=true <cmd>` is not valid in Windows PowerShell, so the equivalent
`$env:CI="true"; python -m pytest` spelling was used throughout.

## The two failures, and why they are not this track's

| Test | Symptom | Attribution |
|---|---|---|
| `tests/e2e/test_native_cli.py::test_native_cli_selects_use_parameters_case_by_original_index` | CLI exits `2` with `Suite 'res://test/use_parameters_suite.gd' test method 'test_item' is not parameterized`; test expects `1` | Pre-existing |
| `tests/e2e/test_native_cli.py::test_native_cli_error_status_dominates_failed_in_both_orders` | an `after_each` failure yields `failed` (exit `1`) rather than `error` (exit `2`) | Pre-existing |

**Baseline proof (primary, independent of any subagent):** both tests were run against the
track base commit `a2e95349` in a throwaway detached worktree
(`%TEMP%\opencode\gd-baseline-check`, since removed):

```text
python -m pytest tests/e2e/test_native_cli.py -o addopts="" -q \
  -k "test_native_cli_selects_use_parameters_case_by_original_index or test_native_cli_error_status_dominates_failed_in_both_orders"
→ 2 failed, 8 deselected in 10.99s
```

Identical assertions (`assert 1 == 2`, and the same `test_item is not parameterized`
message) fail on the base commit, so neither is caused by Phases 1–4. Neither test, nor the
code paths they exercise (`use_parameters` preflight, hook-failure status classification),
appears in any phase's `Touches`.

Disposition: captured as roadmap follow-up **RM-25** (bug, high — it keeps the default
branch's full suite red) rather than absorbed into this track, which is what the
out-of-scope rule requires.

## Phase evidence reuse

Each phase's own scoped verification is recorded and was independently re-run by the
primary at acceptance:

| Phase | Scoped verification | Primary result | Evidence |
|---|---|---|---|
| 1 | `ruff` + `black` + `pytest tests/unit/test_native_protocol.py tests/e2e/test_native_runtime.py` | 123 passed; exit 1 only from the scoped coverage gate | `verification/phase-1.md` |
| 2 | `ruff` + `black` + `pytest tests/e2e/test_native_runtime.py` | 74 passed; exit 1 only from the scoped coverage gate | `verification/phase-2.md` |
| 3 | `ruff` + `black` + `pytest tests/e2e/test_native_snapshot.py` | 11 passed; exit 1 only from the scoped coverage gate (0% Python data) | `verification/phase-3.md` |
| 4 | `ruff` + `black` + `pytest` (full) | 2229 passed; exit 1 only from the two pre-existing failures above | `verification/phase-4.md` |

The scoped single-file runs in Phases 1–3 tripped the repo-wide `fail_under = 80` gate
because only a fraction of `gd_tools` is imported by those selections. The full-suite run
above clears that gate at 96.19%, which is the authoritative coverage result.

## Cross-phase integration checks

- Phase 1's assertion upgrades and Phase 2's Doubler/spy work share `gd_tools_test.gd`;
  Phase 2's suite runs the file with Phase 1's tests included (74/74) and the full suite
  runs both together (2229/2229 passing) with no interaction regressions.
- Phase 3's GDScript check mode keys strictly on `GD_TOOLS_SNAPSHOT_CHECK == "1"`;
  Phase 4's Python propagation sets exactly that variable, and `--snapshot-update`
  precedence is asserted on both sides (`snapshot_check_mode_suite.gd`, Phase 4 unit
  tests), so the two halves agree on the contract.
- Phase 4 regenerated `docs/gd-tools.schema.json` from `config.py`; `tests/unit/test_schema.py`
  passes, confirming the schema snapshot tracks the new `[test].snapshot_check` key.

## Summary

All four phases are implemented, individually verified, and integrated cleanly on one
tree. Static checks pass, the full suite passes 2229/2230 executed tests with 96.19%
coverage, and the two failures that keep the exit code at `1` are pre-existing on the
base branch and tracked as RM-25.
