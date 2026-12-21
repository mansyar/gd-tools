# Phase R2 Verification — Review Fixes (Fast Path)

- **Track:** 20261221-ci-godot-cache-xdist
- **Phase:** R2 (Review Fixes: F6, F7; trivial fast path)
- **Date:** 2026-12-21
- **Branch:** t3/ci-godot-cache-xdist
- **Base commit:** 186e2bd8
- **Head commit:** R2 fast-path commit (`fix(conductor): Resolve review findings F6,F7`)
- **Result:** verified

## Commands

PowerShell does not parse the POSIX `CI=true` prefix, so `$env:CI='true'` was
set before `ruff`, `black`, and `pytest`, with `GODOT_BIN=C:\Godot\godot.exe`
and `C:\Godot` prepended to `PATH`.

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | 0 | All checks passed! |
| static | `black --check src/ tests/` | 0 | 235 files would be left unchanged after formatting R2 test edit |
| targeted contract | `pytest tests/unit/test_ci_config.py --no-cov -q` | 0 | 12 passed in 0.23s |
| full regression | `CI=true pytest -n auto -q` (default addopts incl. coverage) | 0 | 2855 passed, 18 skipped in 244.51s; coverage 94.72% (line+branch), 80% gate reached |

## Findings Resolved

| Finding | File / lines | Fix summary |
| --- | --- | --- |
| F6 | `.github/actions/install-godot/action.yml:121-125` | Remove any stale/corrupt cached destination with `rm -f "${install_dir}/${target_name}"` before `cp "$extracted" "${install_dir}/${target_name}"`, so fallback healing adopts the extracted executable mode (and clears stale read-only/signature state) instead of preserving a non-executable cached inode's mode. |
| F7 | `tests/unit/test_ci_config.py:85-87` | Ordering assertion now searches for the probe command `'"$cached_bin" --version'` rather than the bare `--version` substring in the preceding comment. |
| F6 regression guard | `tests/unit/test_ci_config.py:100-105` | `test_install_godot_download_falls_back_for_all_platforms` now asserts `rm -f "${install_dir}/${target_name}"` precedes the install `cp`. |

## Evidence Paths

- `.github/actions/install-godot/action.yml`
- `tests/unit/test_ci_config.py`

## Deviations

- None. Both edited files are within the Phase R1/R2 review-fix `Touches`
  (`.github/actions/install-godot/action.yml`, `tests/unit/test_ci_config.py`).

## Notes

- F2 (live PR CI evidence for AC-2/AC-9/NFR-1) remains deferred to post-PR CI
  watch as non-blocking Medium debt.
- Fast path used per `conductor-review` §7.2 (2 Low mechanical findings across
  2 files).
