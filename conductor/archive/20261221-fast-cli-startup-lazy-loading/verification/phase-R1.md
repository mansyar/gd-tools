# Phase R1: Review Fixes

- **Track:** `20261221-fast-cli-startup-lazy-loading`
- **Phase:** R1 (Trivial-Fix Fast Path)
- **Date:** `2026-12-21T09:21:01Z`
- **Branch:** `t3/fast-cli-startup-lazy-loading`
- **Base:** `045292ca`
- **Result:** verified
- **Findings resolved:** F1 (Medium)

## Changes

- `src/gd_tools/update_check.py`: `_spawn_refresh` on Windows now passes only `subprocess.CREATE_NO_WINDOW` (no `DETACHED_PROCESS`), matching Win32 semantics where `CREATE_NO_WINDOW` is ignored when combined with `DETACHED_PROCESS`; docstring updated.
- `tests/unit/test_update_check.py::test_spawn_refresh_windows_uses_no_console_flags`: asserts the single non-conflicting `CREATE_NO_WINDOW` policy (without `DETACHED_PROCESS`).

## Verification

| Command | Exit | Summary |
| --- | --- | --- |
| `ruff check src/ tests/` | 0 | All checks passed |
| `black --check src/ tests/` | 0 | 234 files would be left unchanged |
| `CI=true pytest tests/unit/test_update_check.py tests/unit/test_cli.py -q --no-cov` | 0 | 193 passed in 3.63s |

NFR-6 status updated from partial to covered.

## Notes

We used the Classical Trivial-Fix Fast Path for one Medium mechanical finding across two files. The remaining Low findings F2-F5 are non-blocking; F5 is addressed in post-review doc sync.
