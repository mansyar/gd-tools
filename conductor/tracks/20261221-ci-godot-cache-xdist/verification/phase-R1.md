# Phase R1 Verification — Review Fixes

- **Track:** 20261221-ci-godot-cache-xdist
- **Phase:** R1 (Review Fixes: F1, F3, F4, F5)
- **Date:** 2026-12-21
- **Branch:** t3/ci-godot-cache-xdist
- **Base commit:** 5aa2608d
- **Head commit:** 7873e269
- **Result:** verified

## Commands

PowerShell does not parse the POSIX `CI=true` prefix, so `$env:CI='true'` was
set before `ruff`, `black`, and `pytest`, with `GODOT_BIN=C:\Godot\godot.exe`
and `C:\Godot` prepended to `PATH`.

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | 0 | All checks passed! |
| static | `black --check src/ tests/` | 0 | 235 files would be left unchanged. |
| full regression | `CI=true pytest` (default addopts, `$env:CI='true'` set) | 0 | 2855 passed, 18 skipped in 626.18s; coverage 94.72% (line+branch), 80% gate reached |
| targeted contract | `pytest tests/unit/test_ci_config.py --no-cov -q` | 0 | 12 passed in 0.21s |
| lint/format on edits (pre-commit) | `black tests/unit/test_ci_config.py` | 0 | reformatted once, then `black --check` clean |

Full verification output: `.conductor/evidence/phaseR1-full-pytest.log`.

## Findings Resolved

| Finding | File / lines | Fix summary |
| --- | --- | --- |
| F1 | `.github/actions/install-godot/action.yml:33-49` | `check-godot` now requires the cached binary to be executable on POSIX (`[ -x "$cached_bin" ]`, skipped only on Windows) and to pass a `--version` probe before setting `ready=true`; corrupt/truncated/non-executable cached entries set `ready=false`, triggering clean download/extract. Hit-path `PATH`/`GODOT_BIN`/`godot-bin` exports and unconditional `godot --version` verification are preserved. Contract assertions added in `tests/unit/test_ci_config.py:82-88`. |
| F3 | `.github/workflows/ci.yml` jobs `lint-format-unit`, `matrix-unit`, `integration`, `e2e`; `.github/workflows/e2e-nightly.yml` job `e2e-full`; `docs/TESTING_STRATEGY.md` workflow snippet | Removed stale `cache: pip` from all five uv-based jobs and from the four snippet occurrences in `docs/TESTING_STRATEGY.md`. Contract test now forbids `cache: pip` on setup-python steps in all CI/nightly jobs (`tests/unit/test_ci_config.py:186-190`). |
| F4 | `docs/TESTING_STRATEGY.md:1377` | Changed "both OSes run pytest with -n auto" to "all three OSes run pytest with -n auto". |
| F5 | `tests/unit/test_ci_config.py:275-326` | `test_godot_matrix_and_artifact_names_are_preserved` now asserts JUnit artifact names for Stage 1, matrix-unit, integration, e2e, and nightly e2e-full; `matrix-unit` `-n auto`; and `[tool.coverage.report].fail_under >= 80`. |

## Evidence Paths

- `.github/actions/install-godot/action.yml`
- `.github/workflows/ci.yml`
- `.github/workflows/e2e-nightly.yml`
- `docs/TESTING_STRATEGY.md`
- `tests/unit/test_ci_config.py`
- `.conductor/evidence/phaseR1-full-pytest.log`

## Deviations

- None. All code, test, and documentation changes stayed within declared
  `Touches`.

## Notes

- F2 (live PR CI cache-hit/timing evidence for AC-2/AC-9) remains deferred to
  post-PR CI watch per the phase brief and is out of scope for R1.
- Task commits: `d3161568` (action/workflows/docs F1, F3, F4) and `95f9dbb7`
  (contract test assertions F1, F3, F5). Evidence committed separately.
- No `htmlcov/` directory was produced by the default pytest run.

## Primary verification

- **Date:** 2026-12-21
- **Base:** `5aa2608d`
- **Commands (PowerShell, `$env:CI='true'`, `$env:GODOT_BIN='C:\Godot\godot.exe'`, `C:\Godot` prepended to `PATH`):**
  - `ruff check src/ tests/` — exit 0; all checks passed.
  - `black --check src/ tests/` — exit 0; 235 files unchanged.
  - `pytest -n auto -q --no-cov` — exit 0; 2855 passed, 18 skipped in 239.97s (independent primary full-regression run on the R1 tree; child default-addopts run recorded above at 626.18s with 94.72% coverage and no `htmlcov/`).
- **Scope:** Diff reviewed against findings F1, F3, F4, F5 and the Phase R1 brief; changes stayed within five declared Touches files plus this evidence file. Cache probe now runs `--version` before `ready=true`, install condition falls back on corrupt cache, all five `cache: pip` lines removed, docs typo fixed, contract test assertions strengthened.
- **Result:** verified.
