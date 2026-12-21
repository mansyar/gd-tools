# Phase 3 Verification — Documentation Sync, Full Regression Gate, and CI Performance Evidence

- **Track:** 20261221-ci-godot-cache-xdist
- **Phase:** 3
- **Date:** 2026-12-21
- **Branch:** t3/ci-godot-cache-xdist
- **Base commit:** 0498cb6f
- **Head commit (docs):** d40ee640
- **Result:** verified

## Commands

PowerShell does not parse the POSIX `CI=true` prefix, so `CI=true` was set via
`$env:CI='true'` before `ruff`, `black`, and `pytest`, with
`GODOT_BIN=C:\Godot\godot.exe` and `C:\Godot` prepended to `PATH`.

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | 0 | All checks passed! |
| static | `black --check src/ tests/` | 0 | 235 files would be left unchanged. |
| full regression | `CI=true pytest` (default addopts, `$env:CI='true'` set) | 0 | 2855 passed, 18 skipped in 650.11s; coverage 94.72% (line+branch), gate 80% reached; no `htmlcov/` emitted |
| CI contract | `CI=true pytest tests/unit/test_ci_config.py --no-cov -q` | 0 | 12 passed in 0.20s (cache action/key, 3×3 integration/E2E matrices, 8 unit cells, uv installs, xdist flags, addopts) |
| local measurement (E2E smoke, serial) | `CI=true pytest tests/e2e/test_native_runtime.py -m "e2e and e2e_smoke" --no-cov -q` | 0 | 2 passed, 73 deselected in 13.10s |
| local measurement (E2E smoke, xdist) | `CI=true pytest tests/e2e/test_native_runtime.py -m "e2e and e2e_smoke" --no-cov -n 2 -q` | 0 | 2 passed in 10.23s |
| local measurement (import count) | `CI=true pytest tests/e2e/test_native_runtime.py --no-cov -n 2 -q -p import_count_plugin -k "fixture_loads_without_gut or native_runner_executes_manifest or native_skipped_tests_report_status_and_reason or native_all_skipped_suite_exits_zero"` | 0 | 4 passed in 5.88s; 2 `import_godot_project` calls (one per worker) |

Full pytest output is captured in `.conductor/evidence/phase3-full-pytest.log`.
Skips were the pre-existing performance benchmarks (7 items) and unrelated
environment/feature skips in unit tests (11 items: 8 in
`test_agent_scaffolding.py`, 1 in `test_native_artifacts.py`, 2 in
`test_native_orchestrator.py`); no new skips were introduced.

## Acceptance Criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| AC-2 | Integration and E2E jobs across all three OSes install Godot through the cached action; live repeat-run cache hits to be confirmed in CI. | `.github/actions/install-godot/action.yml` (`actions/cache@v4` key `godot-${{ runner.os }}-${{ runner.arch }}-${{ inputs.version }}`, `.godot-bin`); `ci.yml` integration/e2e `Install Godot` steps use `./.github/actions/install-godot`; `test_ci_config.py` passes. Live cache-hit logs are captured during post-PR CI watch (subagent cannot open the PR). | local config verified; live CI pending post-PR watch |
| AC-8 | `docs/TESTING_STRATEGY.md` and updated docs match the new CI layout, `uv` usage, xdist flags, and default addopts. | Commit `d40ee640`: `docs/TESTING_STRATEGY.md` workflow snippet, pytest addopts block, uv installs, xdist flags (`-n auto` integration/unit, `-n 2` E2E smoke/nightly), parallel stage layout and gating diagram; `docs/CONTRIBUTING.md` coverage/HTML opt-in note and E2E `-n 2` commands. | passed |
| AC-9 | Representative PR CI run demonstrates reduced wall time toward ~3–5 min and ≥50% fewer runner minutes vs baseline, with measurements recorded in evidence. | CI baseline and expected layout/cache/runner-minute estimate recorded below. Live PR workflow timing/cache-hit logs are captured during post-PR CI watch (phase subagent cannot open the PR). | baseline + expected recorded; live CI measurement pending post-PR watch |
| AC-10 | Full local verification passes; coverage gates and existing CI artifacts/matrix cells (except the deliberate duplicate) remain intact. | Verification chain exit 0 above; coverage 94.72% ≥ 80% line and branch gate met; `test_ci_config.py` 12 passed confirms 3×3 integration/E2E cells, 8 unit cells, XML/HTML/JUnit artifact uploads retained. | passed |

FR-7 is satisfied by commit `d40ee640`; NFR-1/NFR-6 are covered by the local
measurements and verification run below; NFR-2/NFR-3/NFR-4/NFR-5 remain intact
via the passing workflow contract tests and full regression/smoke runs.

## Local Baseline vs Post-Change Measurements

### Default pytest HTML coverage output

| Measurement | Baseline (`431b7019` `pyproject.toml`) | Post-change (`d40ee640`) |
| --- | --- | --- |
| Default `addopts` HTML report | `--cov-report=html` present | absent; `addopts` keep `--cov-report=term-missing` |
| `htmlcov/` after full default `pytest` | emitted by default | `Test-Path htmlcov` = `False` after full 2873-collected-item run |
| Explicit HTML opt-in | implicit | `pytest --cov-report=html` (Stage 1 CI passes `--cov-report=xml --cov-report=html` explicitly and still uploads `htmlcov/`) |

### Native E2E smoke under xdist (`-n 2`)

| Measurement | Serial baseline | `-n 2` post-change |
| --- | --- | --- |
| 2 smoke tests (`test_native_runtime.py -m "e2e and e2e_smoke"`) | 13.10s (process elapsed 13.98s) | 10.23s (process elapsed 11.12s), ~22% faster |

Phase 2 also measured `-n 2` smoke at 10.66s/10.10s with both tests passing.

### Native fixture import count

| Scope | Baseline (per-test import) | Post-change |
| --- | --- | --- |
| 4-test sample, `-n 2` | 4 imports (one per test) | 2 imports total, one per worker session (`popen-gw0`, `popen-gw1`) |
| Full module, serial | 75 imports | 1 import (1 worker session) |
| Full module, `-n 2` | 75 imports | at most 2 imports (1 per worker session) |

Phase 3 instrumented run logged exactly two imports in
`.conductor/evidence/import-count-phase3.log`, at worker template paths
`pytest-3440\popen-gw1\native_template0\native_test_project` and
`pytest-3440\popen-gw0\native_template0\native_test_project`.

## CI Baseline and Expected Performance Evidence

### Baseline

- PR CI typical wall time ~15–25 min; **~32 min observed on PR #74**.
- 9 integration cells + 9 E2E cells, each downloading Godot fresh
  (60–115 MB per cell).
- E2E was serialized behind integration via `e2e.needs: integration`.
- Unit matrix had 9 cells (`ubuntu-latest` + Python 3.12 duplicated Stage 1).
- Stage 1 install used `pip install -e ".[dev]"`; no Godot cache.

### Expected layout and cache-key behavior (from workflows)

- **Stage 1 `lint-format-unit`:** 1 job, `astral-sh/setup-uv@v6` +
  `uv pip install --system -e ".[dev]"`, explicit
  `--cov-report=xml --cov-report=html` plus JUnit upload.
- **`matrix-unit`:** 3 OSes × 3 Python versions minus `ubuntu-latest` + 3.12
  = **8 cells**, uv install, `-n auto`, JUnit upload. Total unit jobs: 9
  (1 Stage 1 + 8 matrix) vs 10 baseline (removed one duplicate cell).
- **`integration`:** 3 OSes × 3 Godot versions = **9 cells**,
  `-n auto`, cached `install-godot`, `needs: lint-format-unit`.
- **`e2e`:** 3 OSes × 3 Godot versions = **9 PR smoke cells**,
  `-n 2`, cached `install-godot`, `needs: lint-format-unit` — runs
  **concurrently** with integration.
- **Nightly `e2e-nightly.yml`:** 3 Godot versions × 2 OSes = 6 full-E2E cells,
  uv install, cached `install-godot`, `-n 2`.
- **Cache:** `actions/cache@v4` path `.godot-bin`, key
  `godot-${{ runner.os }}-${{ runner.arch }}-${{ inputs.version }}`
  (distinct per OS, architecture, and requested version). On hit,
  download/extract/sign is skipped while `PATH`, `GODOT_BIN`, `godot-bin`, and
  `godot --version` verification still run; misses download/extract/sign and
  populate the cache for repeat runs.
- **Job count:** 28 baseline jobs (1 + 9 + 9 + 9) → 27 post-change
  (1 + 8 + 9 + 9).
- **Runner-minute estimate (assumption-based, from workflow structure):**
  baseline ≈ 110–150 runner-min (Stage 1 ≈ 3; 9 unit cells ≈ 18;
  9 integration cells ≈ 63 at ~7 min each incl. download; 9 E2E cells ≈ 45 at
  ~5 min each). Post-change ≈ 65–85 runner-min (Stage 1 ≈ 3; 8 unit cells
  ≈ 16; 9 integration cells ≈ 36 at ~4 min each; 9 E2E cells ≈ 22 at
  ~2.5 min each) if cache hits and xdist meet expectations; reaching the
  ≥50% target requires measured integration/E2E cells near ~3 min / ~2 min.
  Critical-path wall time becomes Stage 1 + max(matrix-unit, integration, e2e)
  instead of Stage 1 + matrix + integration + E2E serial; target ~3–5 min.
- **Live confirmation:** per-job wall times, cache hit/miss status, and
  runner-minute totals from an actual PR workflow run will be recorded during
  post-PR CI watch; this phase subagent cannot open the PR.
- **Contract confirmation:** `tests/unit/test_ci_config.py` (12 passed)
  verifies the 3×3 integration and E2E smoke matrices and the 8-cell unit
  matrix remain intact.

## Evidence Paths

- `docs/TESTING_STRATEGY.md`
- `docs/CONTRIBUTING.md`
- `conductor/tracks/20261221-ci-godot-cache-xdist/verification/phase-1.md`
- `conductor/tracks/20261221-ci-godot-cache-xdist/verification/phase-2.md`
- `.github/actions/install-godot/action.yml`
- `.github/workflows/ci.yml`
- `.github/workflows/e2e-nightly.yml`
- `pyproject.toml`
- `tests/unit/test_ci_config.py`
- `.conductor/evidence/phase3-full-pytest.log`
- `.conductor/evidence/import-count-phase3.log`
- `.conductor/evidence/import_count_plugin.py`

## Deviations

- None outside Touches. Only `docs/TESTING_STRATEGY.md`,
  `docs/CONTRIBUTING.md`, and this evidence file are tracked changes.
- PowerShell verification used `$env:CI='true'` and set `GODOT_BIN` /
  `C:\Godot` on `PATH` instead of a POSIX `CI=true` prefix, per the brief's
  Windows instruction; the checks run are identical. The full suite exceeded
  the tool's single foreground-command timeout and was waited on to completion
  synchronously before any subsequent command ran; its exit code and full log
  were captured.

## Notes

- No production (`src/`) or test code changes were made in Phase 3.
- The full regression gate passed with 2855 passed, 18 skipped, 0 failed, and
  94.72% total coverage (gate 80%). The default run produced no `htmlcov/`.
- Live PR CI timing and cache-hit logs remain the only evidence item deferred
  to the post-PR CI watch window (AC-2/AC-9 live portion).

## Primary verification

- **Date:** 2026-12-21
- **Base:** `0498cb6f`
- **Commands (PowerShell, `$env:CI='true'`, `$env:GODOT_BIN='C:\Godot\godot.exe'`, `C:\Godot` prepended to `PATH`):**
  - `ruff check src/ tests/` — exit 0; all checks passed.
  - `black --check src/ tests/` — exit 0; 235 files unchanged.
  - `pytest -n auto -q --no-cov` — exit 0; 2855 passed, 18 skipped in 242.77s (independent primary full-regression run; the child's default-addopts run is recorded above at 650.11s with 94.72% coverage and no `htmlcov/`).
- **Scope:** Diff reviewed against the Phase 3 brief; tracked changes in `d40ee640` are limited to `docs/TESTING_STRATEGY.md` and `docs/CONTRIBUTING.md`.
- **Result:** verified.
