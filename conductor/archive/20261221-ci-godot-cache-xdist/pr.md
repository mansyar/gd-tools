## Summary

Caches installed Godot binaries in the shared `install-godot` action (with hardened cache validation and fallback), session-imports the native E2E fixture once per pytest worker and copies it per test, enables pytest-xdist on integration (`-n auto`) and E2E (`-n 2`) jobs, runs E2E concurrently with integration, trims the duplicate unit matrix cell, switches CI installs to `uv`, removes default HTML coverage from local pytest addopts, and updates the affected testing docs.

## Track

- **ID:** `20261221-ci-godot-cache-xdist`
- **Type:** `chore`
- **Spec:** [`conductor/archive/20261221-ci-godot-cache-xdist/spec.md`](conductor/archive/20261221-ci-godot-cache-xdist/spec.md)
- **Plan:** [`conductor/archive/20261221-ci-godot-cache-xdist/plan.md`](conductor/archive/20261221-ci-godot-cache-xdist/plan.md)
- **Review:** [`conductor/archive/20261221-ci-godot-cache-xdist/review.md`](conductor/archive/20261221-ci-godot-cache-xdist/review.md)

## What happened

| Phase | Goal | Result | Checkpoint | Notes |
| --- | --- | --- | --- | --- |
| 1: CI Action Cache, Workflow Layout, uv, xdist, and Coverage Defaults | Cache Godot binary; parallelize integration/E2E; trim duplicate unit cell; uv installs; remove default HTML coverage | verified | `01e57c63` | CI contract tests added in `tests/unit/test_ci_config.py` |
| 2: Session-Imported Native E2E Fixture and xdist Verification | Import fixture once per worker session; copy per test; verify `-n 2` isolation | verified | `d0776865` | 4-test sample logged 2 imports under `-n 2`; template stayed pristine |
| 3: Documentation Sync, Full Regression Gate, and CI Performance Evidence | Update testing docs; full regression; record baseline/expected CI metrics | verified | `b4d087d3` | Full suite 2855 passed, 18 skipped, 94.72% coverage, no `htmlcov/` |
| R1: Review Fixes | Resolve F1, F3, F4, F5 | verified | `7873e269` | Hardened `check-godot` executable/version probe; removed stale `cache: pip`; strengthened contract assertions |
| R2: Review Fixes (fast path) | Resolve F6, F7 | verified | `25d1dddf` | Clear stale cached binary before fallback copy; fix probe-ordering assertion |

## Requirements

- [x] `FR-1` — `install-godot` caches the installed Godot binary per OS/arch/version via `actions/cache@v4`; hits skip download/extraction while still exporting PATH/`GODOT_BIN`/`godot-bin` and verifying `godot --version`; corrupt/non-executable cached binaries fall back to clean download (test: `tests/unit/test_ci_config.py`)
- [x] `FR-2` — Native E2E suite creates one pristine pre-imported template per session and copies it into each test's `tmp_path` without per-test `import_godot_project` (test: `tests/e2e/test_native_runtime.py`)
- [x] `FR-3` — Integration uses `-n auto`, PR/nightly E2E use `-n 2`, deterministic under xdist (test: `tests/unit/test_ci_config.py`)
- [x] `FR-4` — `e2e` no longer waits on `integration`; unit matrix excludes duplicate `ubuntu-latest` + Python 3.12 (8 cells remain) (test: `tests/unit/test_ci_config.py`)
- [x] `FR-5` — CI/nightly jobs install with `astral-sh/setup-uv` and `uv pip install --system -e ".[dev]"` across Linux/Windows/macOS (test: `tests/unit/test_ci_config.py`)
- [x] `FR-6` — Default addopts omit `--cov-report=html`; Stage 1 explicitly requests XML/HTML and uploads `htmlcov/` (test: `tests/unit/test_ci_config.py`)
- [x] `FR-7` — Docs updated to match workflow layout, uv usage, xdist flags, and default addopts (`docs/TESTING_STRATEGY.md`, `docs/CONTRIBUTING.md`)
- [x] `NFR-1` — Local HTML-report savings and expected CI wall-time/runner-minute estimates recorded; live PR CI timing/cache-hit evidence tracked in `review.md` F2 during post-PR watch
- [x] `NFR-2` — Coverage gates (line ≥80%, branch ≥70%), XML/HTML/JUnit uploads, 9 integration cells, 9 PR E2E smoke cells, nightly E2E matrix, and 8 unit cells preserved (`tests/unit/test_ci_config.py`)
- [x] `NFR-3` — Workflows retain least-privilege `contents: read`, no new secrets, no new runtime dependencies
- [x] `NFR-4` — Action/workflow changes remain OS-aware for Linux/Windows/macOS shells; local CI-contract tests cover guards and exports
- [x] `NFR-5` — Fixture helper is documented and deterministic under parallel workers; no brittle wall-clock assertions
- [x] `NFR-6` — `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest` passes (2855 passed, 18 skipped; coverage 94.72%)
- [x] `AC-1` — Cache key includes `runner.os`, `runner.arch`, `inputs.version`; hit path exports and verifies; miss installs and saves (`tests/unit/test_ci_config.py`)
- [x] `AC-2` — Cache action/config verified locally; repeat-run live cache-hit logs pending post-PR CI watch (F2)
- [x] `AC-3` — Import count at most once per worker session; `_prepare_project` copies template without per-test import; E2E smoke passes
- [x] `AC-4` — `-n auto` integration, `-n 2` E2E commands asserted; local `-n 2` E2E smoke passes; live matrix pending CI
- [x] `AC-5` — `e2e.needs` excludes `integration`; 8 unit cells asserted
- [x] `AC-6` — All CI jobs use `setup-uv` + system-python uv install asserted; live Linux/Windows/macOS runs pending CI
- [x] `AC-7` — Default addopts omit HTML; Stage 1 includes `--cov-report=html`; local default run produced no `htmlcov/`
- [x] `AC-8` — Docs match new layout, uv, xdist flags, and addopts
- [x] `AC-9` — Baseline (~32 min PR #74) and expected estimate (~65–85 vs ~110–150 runner-min) recorded; live PR CI measurement pending post-PR watch (F2)
- [x] `AC-10` — Full local verification passes; coverage gates and artifacts/matrix cells intact

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | pass | `conductor/archive/20261221-ci-godot-cache-xdist/verification/integrated.md` |
| static | `black --check src/ tests/` | pass — 235 files unchanged | `conductor/archive/20261221-ci-godot-cache-xdist/verification/integrated.md` |
| unit/integration/e2e | `CI=true pytest -n auto -q` (default addopts incl. coverage) | pass — 2855 passed, 18 skipped in 244.51s; 94.72% coverage; no `htmlcov/` | `conductor/archive/20261221-ci-godot-cache-xdist/verification/phase-R2.md` |
| unit/integration/e2e | `CI=true pytest` (default addopts serial) | pass — 2855 passed, 18 skipped in 626.18s; 94.72% coverage | `conductor/archive/20261221-ci-godot-cache-xdist/verification/phase-R1.md` |
| CI contract | `pytest tests/unit/test_ci_config.py --no-cov -q` | pass — 12 passed | `conductor/archive/20261221-ci-godot-cache-xdist/verification/phase-R2.md` |
| E2E smoke | `pytest tests/e2e/test_native_runtime.py -m "e2e and e2e_smoke" --no-cov -n 2 -q` | pass — 2 passed in 10.23s, 2 imports | `conductor/archive/20261221-ci-godot-cache-xdist/verification/phase-3.md` |

## Review

- **Verdict:** `PASS WITH FINDINGS`
- **Rounds:** 2
- **Fixed:** 6 findings (F1, F3, F4, F5 in R1; F6, F7 in R2)
- **Accepted/deferred:** 1 (F2 live PR CI evidence captured during post-PR CI watch; see `review.md`)

## Deviations and risks

- On Windows PowerShell, `CI=true` was supplied via `$env:CI='true'`; all checks used the equivalent environment variable.
- Live PR CI cache-hit and wall-time/runner-minute measurements (AC-2, AC-9, NFR-1) cannot be proven locally and are deferred to post-PR CI watch as recorded in `review.md` F2.

## Follow-ups

- Capture repeat-run Godot cache-hit status, per-job durations, and runner-minute totals during post-PR CI watch and append to `conductor/archive/20261221-ci-godot-cache-xdist/verification/phase-3.md` (F2).

## Rollback

```bash
# Merge commit
git revert --no-edit -m 1 <merge-commit>

# Squash commit
git revert --no-edit <squash-commit>
```

No data or migration rollback required; reverting restores prior CI workflow, pytest addopts, and E2E fixture behavior.
