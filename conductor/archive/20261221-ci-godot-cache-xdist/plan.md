# Cache Godot binaries in CI, session-import E2E fixtures, and enable xdist on integration/E2E - Implementation Plan

> **Branch:** `chore/20261221-ci-godot-cache-xdist`
> **Base:** `main` @ `f147451f7d90d141674d8940dbcbfd05d6827681`
>
> Phase states are `pending`, `in_progress`, `verified`, `failed`, or `blocked`.
> Only the primary agent writes this file. Phase subagents report results and the
> primary records them.

## Phase 1: CI Action Caching, Workflow Layout, uv Installs, xdist Flags, and Coverage Defaults

- **Goal:** CI configuration uses a cached Godot binary action, parallel integration/E2E jobs with xdist, uv installs, a trimmed duplicate unit matrix cell, and default pytest addopts without HTML coverage output.
- **Depends on:** none
- **Covers:** FR-1, FR-3, FR-4, FR-5, FR-6, NFR-2, NFR-3, NFR-4, AC-1, AC-2, AC-5, AC-6, AC-7
- **Touches:** `.github/actions/install-godot/action.yml`, `.github/workflows/ci.yml`, `.github/workflows/e2e-nightly.yml`, `pyproject.toml`, `tests/unit/test_ci_config.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_ci_config.py --no-cov -q`
- **Status:** verified

- [x] **P1.T1: Add Godot binary cache to install-godot action** - covers: FR-1
  - [x] **P1.T1.1: Add `actions/cache@v4` step** keyed on `godot-${{ runner.os }}-${{ runner.arch }}-${{ inputs.version }}`, caching the `.godot-bin` install directory; make download/extract/sign conditional on cache miss or missing binary while keeping PATH, `GODOT_BIN`, `godot-bin`, and `godot --version` verification on cache hits.
  - [x] **P1.T1.2: Add `tests/unit/test_ci_config.py` contract tests** asserting the cache action/key, cache-hit export/verify steps, and graceful miss fallback.
- [x] **P1.T2: Update CI workflow topology and uv installs** - covers: FR-4, FR-5
  - [x] **P1.T2.1: Remove `e2e.needs: integration`** so E2E runs in parallel with integration; exclude the duplicate `ubuntu-latest` + Python `3.12` cell in `matrix-unit`; add `astral-sh/setup-uv` and `uv pip install --system -e ".[dev]"` to all CI and nightly jobs.
  - [x] **P1.T2.2: Extend `test_ci_config.py`** with assertions for job dependencies, the 8-cell unit matrix, and uv setup/install steps.
- [x] **P1.T3: Enable xdist flags and move HTML coverage out of defaults** - covers: FR-3, FR-6
  - [x] **P1.T3.1: Add xdist flags** (`-n auto` for integration; `-n 2` for PR E2E smoke and nightly full E2E) to workflow pytest commands and contract tests.
  - [x] **P1.T3.2: Remove `--cov-report=html`** from `pyproject.toml` default addopts; add it explicitly to the Stage 1 CI unit command; add contract assertions for both.

**Result:** verified
**Checkpoint:** 01e57c63
**Evidence:** conductor/tracks/20261221-ci-godot-cache-xdist/verification/phase-1.md
-->

## Phase 2: Session-Imported Native E2E Fixture and xdist Verification

- **Goal:** The native E2E suite shares one pre-imported fixture template per pytest worker session and passes under `-n 2` with isolated per-test copies.
- **Depends on:** Phase 1
- **Covers:** FR-2, FR-3, NFR-5, AC-3, AC-4
- **Touches:** `tests/e2e/test_native_runtime.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/e2e/test_native_runtime.py -m "e2e and e2e_smoke" --no-cov -n 2 -q`
- **Status:** verified

- [x] **P2.T1: Add session-scoped pre-imported native fixture template** - covers: FR-2
  - [x] **P2.T1.1: Create a session fixture** using `tmp_path_factory` that builds the pristine fixture copy (fixture project + `gd-tools-test` addon + `gd-tools-coverage/coverage_core.gd`) and calls `import_godot_project` once per worker session, including `.godot/`.
  - [x] **P2.T1.2: Change `_prepare_project`** to copy the imported template into each test's `tmp_path` as a fresh isolated copy without calling `import_godot_project` per test; keep `test_native_fixture_loads_without_gut` behavior intact.
- [x] **P2.T2: Validate fixture under xdist** - covers: FR-3
  - [x] **P2.T2.1: Run the E2E smoke subset with `-n 2`** and verify the shared template remains pristine while per-test copies isolate mutations/artifacts; record the import-count reduction in phase evidence.
  - [x] **P2.T2.2: Resolve any worker temp/artifact collisions** by fixing only the E2E helper if needed; do not change production code.

<!--
The primary appends after acceptance:
**Result:** verified
**Checkpoint:** d0776865
**Evidence:** conductor/tracks/20261221-ci-godot-cache-xdist/verification/phase-2.md
-->

## Phase 3: Documentation Sync, Full Regression Gate, and CI Performance Evidence

- **Goal:** Testing/CI documentation matches the new configuration; the full local regression gate passes; baseline and post-change CI/local measurements are captured in evidence.
- **Depends on:** Phase 2
- **Covers:** FR-7, NFR-1, NFR-2, NFR-3, NFR-4, NFR-5, NFR-6, AC-2, AC-8, AC-9, AC-10
- **Touches:** `docs/TESTING_STRATEGY.md`, `docs/CONTRIBUTING.md`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest`
- **Status:** verified

- [x] **P3.T1: Update directly affected documentation** - covers: FR-7
  - [x] **P3.T1.1: Update `docs/TESTING_STRATEGY.md`** workflow snippets, default pytest addopts list, uv installs, xdist flags, and parallel stage layout.
  - [x] **P3.T1.2: Update `docs/CONTRIBUTING.md`** only where it quotes changed CI install commands, stage dependencies, or default pytest coverage flags.
- [x] **P3.T2: Run the full local regression gate and record evidence** - covers: NFR-1, NFR-6
  - [x] **P3.T2.1: Run `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest`** and record pass counts, coverage, and any skips in phase evidence.
  - [x] **P3.T2.2: Capture local measurements** (default pytest no longer emits `htmlcov/`, E2E smoke under `-n 2`, import count once per worker) and add baseline comparisons to evidence.
- [x] **P3.T3: Capture CI cache-hit and timing evidence** - covers: NFR-1
  - [x] **P3.T3.1: After the PR workflow runs, record per-job wall times, runner-minute estimate, and Godot cache hit/miss status** versus the ~15–25 min / 32 min baseline in verification evidence; confirm all 3×3 integration and E2E smoke cells and 8 unit cells pass.

<!--
**Result:** verified
**Checkpoint:** b4d087d3
**Evidence:** conductor/tracks/20261221-ci-godot-cache-xdist/verification/phase-3.md
-->

## Phase R1: Review Fixes

- **Goal:** Resolve review findings F1, F3, F4, F5 (F2 live PR CI evidence remains deferred to post-PR CI watch).
- **Depends on:** Phase 3
- **Covers:** F1, F3, F4, F5
- **Touches:** `.github/actions/install-godot/action.yml`, `.github/workflows/ci.yml`, `.github/workflows/e2e-nightly.yml`, `docs/TESTING_STRATEGY.md`, `tests/unit/test_ci_config.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest`
- **Status:** verified

- [x] **R1.T1: Resolve F1 — harden `check-godot` cache probe** — covers: F1
  - [x] **R1.T1.1:** In `install-godot` `check-godot`, verify the cached binary is executable on POSIX and passes a `--version` probe before setting `ready=true`, falling back to download when invalid; add/update contract assertions in `tests/unit/test_ci_config.py`.
- [x] **R1.T2: Resolve F3 and F4 — remove stale `cache: pip` and fix docs typo** — covers: F3, F4
  - [x] **R1.T2.1:** Remove `cache: pip` from all five uv-based jobs in `ci.yml` and `e2e-nightly.yml`, mirror removal in the `docs/TESTING_STRATEGY.md` snippet, and change "both OSes" to "all three OSes".
- [x] **R1.T3: Resolve F5 — strengthen contract test assertions** — covers: F5
  - [x] **R1.T3.1:** Add JUnit artifact name, `matrix-unit` `-n auto`, and coverage `fail_under >= 80` assertions to `tests/unit/test_ci_config.py` (and forbid stale `cache: pip` if straightforward).

<!--
**Result:** verified
**Checkpoint:** 7873e269
**Evidence:** conductor/tracks/20261221-ci-godot-cache-xdist/verification/phase-R1.md
-->
