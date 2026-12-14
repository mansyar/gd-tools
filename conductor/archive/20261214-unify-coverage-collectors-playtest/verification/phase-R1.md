# Phase R1 Verification — Review Fix (F1)

- **Track:** `20261214-unify-coverage-collectors-playtest` — Unify GDScript coverage collectors and fix playtest/addon parity
- **Round:** 1 (Trivial-Fix Fast Path)
- **Date:** `2026-12-14`
- **Result:** `verified`

## Findings Resolved

- **F1 (Low):** Added optional `flag_name: str = "--min"` parameter to `omission_gate_message()` in `src/gd_tools/coverage/omissions.py` and passed `flag_name="--min-branch"` from `src/gd_tools/coverage/playtest.py` when `min_percent is None` and `min_branch_percent is not None`. Strengthened assertions in `tests/unit/test_coverage_playtest.py` (`test_playtest_omission_with_min_gate_raises_exit_2` and `test_playtest_omission_with_min_branch_gate_raises_exit_2`) to assert `"--min 1"` and `"--min-branch 1"` respectively.

## Commands

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| Static (lint) | `ruff check src/ tests/` | 0 | All checks passed |
| Static (format) | `black --check src/ tests/` | 0 | 202 files unchanged |
| Unit + coverage | `$env:CI="true"; pytest tests/unit -q` | 0 | 1881 passed, 3 skipped (94.97% coverage >= 80%) |
| Affected integration | `$env:CI="true"; pytest tests/integration/test_coverage_playtest_cli.py -q --no-cov` | 0 | 5 passed in 28.48s |
