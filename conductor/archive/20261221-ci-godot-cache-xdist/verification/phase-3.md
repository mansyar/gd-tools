# Phase 3 Verification — Documentation Sync, Full Regression Gate, and CI Performance Evidence

- **Track:** 20261221-ci-godot-cache-xdist
- **Phase:** 3
- **Date:** 2026-12-21
- **Branch:** t3/ci-godot-cache-xdist
- **Base commit:** 0498cb6f
- **Head commit:** b4d087d3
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
| AC-2 | Integration and E2E jobs across all three OSes install Godot successfully through the cached action, with repeat-run logs showing cache hits and no 60–115 MB download. | `.github/actions/install-godot/action.yml` (`actions/cache@v4` key `godot-${{ runner.os }}-${{ runner.arch }}-${{ inputs.version }}`, `.godot-bin`); `ci.yml` integration/e2e `Install Godot` steps use `./.github/actions/install-godot`; `test_ci_config.py` passes. Live evidence in "Live Post-RM-30 CI Evidence" below: runs `50961490950`, `50905484037`, and `50968579280` each show 18/18 Godot cells restored from the expected key (54/54 hits, 0 misses); completed logs for `50961490950` and `50905484037` contain no `Downloading https` or `Installed Godot` lines, and `Verify Godot installation` still prints the expected Godot version. | passed (live verified) |
| AC-8 | `docs/TESTING_STRATEGY.md` and updated docs match the new CI layout, `uv` usage, xdist flags, and default addopts. | Commit `d40ee640`: `docs/TESTING_STRATEGY.md` workflow snippet, pytest addopts block, uv installs, xdist flags (`-n auto` integration/unit, `-n 2` E2E smoke/nightly), parallel stage layout and gating diagram; `docs/CONTRIBUTING.md` coverage/HTML opt-in note and E2E `-n 2` commands. | passed |
| AC-9 | Representative PR CI run demonstrates reduced wall time toward ~3–5 min and ≥50% fewer runner minutes vs baseline, with measurements recorded in evidence. | CI baseline and expected layout/runner-minute estimate recorded below, plus measured evidence in "Live Post-RM-30 CI Evidence" below. Run `50961490950` (`fb6da3a9f123e1a612834de2900b4db3ee142787`): 43.68 runner-min (sum of 27 completed job durations) vs 110–150 baseline estimate (60.3–70.9% fewer) and 65–85 post-change estimate; workflow wall time 10.32 min (619 s) vs ~32 min observed PR #74 baseline (~68% lower) but above the ~3–5 min target (shortfall recorded). Repeat runs: `50905484037` = 42.30 runner-min, 29.00 min wall; `50968579280` = 43.17 runner-min, 54.80 min wall. | measured; runner-minute target met vs baseline estimate; wall-time ~3–5 min target missed (shortfall recorded) |
| AC-10 | Full local verification passes; coverage gates and existing CI artifacts/matrix cells (except the deliberate duplicate) remain intact. | Verification chain exit 0 above; coverage 94.72% ≥ 80% line and branch gate met; `test_ci_config.py` 12 passed confirms 3×3 integration/E2E cells, 8 unit cells, XML/HTML/JUnit artifact uploads retained. | passed |

FR-3 live behavior is confirmed by the green 3×3 integration (`-n auto`) and
E2E (`-n 2`) matrices in the live evidence below. FR-7 is satisfied by commit
`d40ee640`. NFR-1 is measured below: 43.68 runner-min on `50961490950` is a
60.3–70.9% reduction against the 110–150 baseline estimate, while the ~3–5 min
wall-time target was missed (best observed wall time 10.32 min; repeat runs
honestly recorded at 29.00 and 54.80 min). NFR-6 is covered by the local
measurements and verification run below; NFR-2/NFR-3/NFR-4/NFR-5 remain intact
via the passing workflow contract tests, full regression/smoke runs, and green
live matrices (all three OSes passed across 54/54 cache-hit Godot cells over
three runs).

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
- **Live confirmation:** see "Live Post-RM-30 CI Evidence" below for per-job wall
  times, cache hit/miss status, and runner-minute totals from completed green
  post-RM-30 runs.
- **Contract confirmation:** `tests/unit/test_ci_config.py` (12 passed)
  verifies the 3×3 integration and E2E smoke matrices and the 8-cell unit
  matrix remain intact.

## Live Post-RM-30 CI Evidence

Captured from existing completed green pull-request CI runs after RM-30 merged
in PR #75 (main `262c17e1dfde3102d1d2d810d1e54be1f475d1d1`, 2026-12-21) via
read-only `gh run view` queries and job logs. All three runs completed with
`conclusion: success` and 27/27 jobs green.

### Selected runs

| Role | Run ID | URL | Commit SHA | Date (UTC) | Event / branch | Wall time |
| --- | --- | --- | --- | --- | --- | --- |
| Representative | `50961490950` | https://github.com/mansyar/gd-tools/actions/runs/50961490950 | `fb6da3a9f123e1a612834de2900b4db3ee142787` | 2026-12-22 03:15:57 → 03:26:16 | `pull_request` / `feat/20261222-batched-native-test-workers` | 10.32 min (619 s) |
| Repeat run | `50905484037` | https://github.com/mansyar/gd-tools/actions/runs/50905484037 | `89bf38434df53c7a83d26fd3add36e6c03a9e41c` | 2026-12-21 21:39:42 → 22:08:42 | `pull_request` / `refactor/20261222-lint-format-coverage-hot-paths` | 29.00 min (1740 s) |
| Additional green run | `50968579280` | https://github.com/mansyar/gd-tools/actions/runs/50968579280 | `899d012d925b1298eceba5cce56cfb94f903a2c8` | 2026-12-22 04:03:37 → 04:58:25 | `pull_request` / `feat/20261222-batched-native-test-workers` | 54.80 min (3288 s) |

### Methodology

- **Runner-minute total** is the sum of completed job wall durations over all
  27 jobs in a run: `Σ (completedAt − startedAt) / 60`, using the GitHub
  Actions run/job timestamps exposed by `gh run view`. It includes per-job setup
  and post steps (for example `Set up job`, `Post Install Godot`) and all
  matrix cells; it excludes queue/scheduling gaps between jobs and is a
  wall-duration sum, not a GitHub billing-minutes calculation (billing
  rounding and OS multipliers are not applied).
- **Workflow wall time** is `run.updatedAt − run.createdAt`; **active job span**
  is earliest job `startedAt` to latest job `completedAt`.
- **Per-job wall time** is `completedAt − startedAt`; **Install Godot step
  time** is the duration of the `Install Godot` composite step in that job.

### Actual vs baseline/estimate comparison

| Metric | Baseline | Post-change estimate | Actual (`50961490950`) | Outcome |
| --- | --- | --- | --- | --- |
| Job count | 28 (1 + 9 unit + 9 integration + 9 E2E) | 27 (1 + 8 + 9 + 9) | 27 (1 + 8 unit + 9 integration + 9 E2E) | met |
| Sum of job durations | 110–150 runner-min (assumption-based) | 65–85 runner-min (assumption-based) | **43.68 runner-min** (2621 s) | below estimate; 60.3–70.9% fewer vs baseline estimate |
| Workflow wall time | ~15–25 min typical; ~32 min observed PR #74 | target ~3–5 min | **10.32 min** (619 s; active span 10.12 min) | 67.8% lower than observed PR #74 wall time, but **misses ~3–5 min target** |
| Repeat-run sum of job durations | 110–150 runner-min (assumption-based) | 65–85 runner-min | `50905484037`: 42.30 runner-min (2538 s); `50968579280`: 43.17 runner-min (2590 s) | consistent with representative run |
| Repeat-run workflow wall time | ~15–25 min typical; ~32 min observed PR #74 | target ~3–5 min | `50905484037`: 29.00 min (1740 s); `50968579280`: 54.80 min (3288 s) | **wall-time target missed**; excess comes from macOS runner queue/scheduling gaps, not job durations |

Category breakdown of the sum-of-job-durations metric (all 27 jobs per run):

| Category | Jobs | `50961490950` | `50905484037` | `50968579280` |
| --- | --- | --- | --- | --- |
| Stage 1 lint/format/unit | 1 | 73 s (1.22 min) | 72 s (1.20 min) | 46 s (0.77 min) |
| Unit matrix | 8 | 445 s (7.42 min) | 448 s (7.47 min) | 451 s (7.52 min) |
| Integration matrix | 9 | 1559 s (25.98 min) | 1369 s (22.82 min) | 1491 s (24.85 min) |
| E2E smoke matrix | 9 | 544 s (9.07 min) | 649 s (10.82 min) | 602 s (10.03 min) |
| **Total** | **27** | **2621 s (43.68 min)** | **2538 s (42.30 min)** | **2590 s (43.17 min)** |

Shortfall note: the ≥50% runner-minute reduction target is met only against the
assumption-based 110–150 baseline estimate (no measured baseline runner-minute
sum exists; PR #74's ~32 min was wall time). The ~3–5 min wall-time target was
not met on any observed run: best was 10.32 min (`50961490950`), and the
repeat runs were 29.00 min and 54.80 min because macOS matrix jobs sat queued
between 03:18 and 03:22 (`50961490950`) or across a ~30-minute gap
(`50968579280`) while individual job durations stayed short (longest single job
230 s).

### Per-job wall times — representative run `50961490950`

All timestamps are UTC; `Install Godot` is `—` for jobs without that step.

| Job | Start (UTC) | End (UTC) | Wall (s) | Install Godot (s) |
| --- | --- | --- | --- | --- |
| Stage 1 - Lint, Format & Unit Tests | 2026-12-22 03:16:08 | 2026-12-22 03:17:21 | 73 | — |
| Unit Tests (macos-latest, Python 3.10) | 2026-12-22 03:17:24 | 2026-12-22 03:18:22 | 58 | — |
| Unit Tests (macos-latest, Python 3.11) | 2026-12-22 03:22:24 | 2026-12-22 03:22:55 | 31 | — |
| Unit Tests (macos-latest, Python 3.12) | 2026-12-22 03:23:06 | 2026-12-22 03:23:46 | 40 | — |
| Unit Tests (ubuntu-latest, Python 3.10) | 2026-12-22 03:18:10 | 2026-12-22 03:18:42 | 32 | — |
| Unit Tests (ubuntu-latest, Python 3.11) | 2026-12-22 03:17:28 | 2026-12-22 03:18:02 | 34 | — |
| Unit Tests (windows-latest, Python 3.10) | 2026-12-22 03:17:24 | 2026-12-22 03:19:19 | 115 | — |
| Unit Tests (windows-latest, Python 3.11) | 2026-12-22 03:17:24 | 2026-12-22 03:18:31 | 67 | — |
| Unit Tests (windows-latest, Python 3.12) | 2026-12-22 03:17:26 | 2026-12-22 03:18:34 | 68 | — |
| Stage 2 - Integration Tests (4.5.2, macos-latest) | 2026-12-22 03:22:25 | 2026-12-22 03:26:15 | 230 | 6 |
| Stage 2 - Integration Tests (4.5.2, ubuntu-latest) | 2026-12-22 03:17:43 | 2026-12-22 03:20:07 | 144 | 4 |
| Stage 2 - Integration Tests (4.5.2, windows-latest) | 2026-12-22 03:17:24 | 2026-12-22 03:20:15 | 171 | 3 |
| Stage 2 - Integration Tests (4.6.1, macos-latest) | 2026-12-22 03:22:25 | 2026-12-22 03:25:50 | 205 | 6 |
| Stage 2 - Integration Tests (4.6.1, ubuntu-latest) | 2026-12-22 03:17:40 | 2026-12-22 03:20:11 | 151 | 3 |
| Stage 2 - Integration Tests (4.6.1, windows-latest) | 2026-12-22 03:17:24 | 2026-12-22 03:20:11 | 167 | 3 |
| Stage 2 - Integration Tests (4.7.1, macos-latest) | 2026-12-22 03:19:46 | 2026-12-22 03:23:04 | 198 | 5 |
| Stage 2 - Integration Tests (4.7.1, ubuntu-latest) | 2026-12-22 03:17:27 | 2026-12-22 03:19:37 | 130 | 1 |
| Stage 2 - Integration Tests (4.7.1, windows-latest) | 2026-12-22 03:17:24 | 2026-12-22 03:20:07 | 163 | 4 |
| Stage 3 - E2E Smoke Tests (4.5.2, macos-latest) | 2026-12-22 03:22:24 | 2026-12-22 03:23:29 | 65 | 3 |
| Stage 3 - E2E Smoke Tests (4.5.2, ubuntu-latest) | 2026-12-22 03:17:28 | 2026-12-22 03:18:15 | 47 | 3 |
| Stage 3 - E2E Smoke Tests (4.5.2, windows-latest) | 2026-12-22 03:17:25 | 2026-12-22 03:18:54 | 89 | 4 |
| Stage 3 - E2E Smoke Tests (4.6.1, macos-latest) | 2026-12-22 03:22:57 | 2026-12-22 03:23:40 | 43 | 3 |
| Stage 3 - E2E Smoke Tests (4.6.1, ubuntu-latest) | 2026-12-22 03:17:27 | 2026-12-22 03:18:05 | 38 | 1 |
| Stage 3 - E2E Smoke Tests (4.6.1, windows-latest) | 2026-12-22 03:17:24 | 2026-12-22 03:18:32 | 68 | 3 |
| Stage 3 - E2E Smoke Tests (4.7.1, macos-latest) | 2026-12-22 03:18:26 | 2026-12-22 03:19:41 | 75 | 5 |
| Stage 3 - E2E Smoke Tests (4.7.1, ubuntu-latest) | 2026-12-22 03:18:24 | 2026-12-22 03:19:05 | 41 | 2 |
| Stage 3 - E2E Smoke Tests (4.7.1, windows-latest) | 2026-12-22 03:17:24 | 2026-12-22 03:18:42 | 78 | 3 |

All 27 jobs reported `conclusion: success`.

### Godot cache hit/miss evidence

Facts below are read directly from the `Cache Godot binary` action output in
each job log (`Cache restored from key: ...` means a hit; a miss would log
`Cache not found for input keys` and `Cache saved with key: ...`).

| OS (runner label) | Godot | Observed cache key | Integration (`50961490950`) | E2E (`50961490950`) | Install Godot step (s, integration / E2E) |
| --- | --- | --- | --- | --- | --- |
| Linux (`ubuntu-latest`) | 4.5.2 | `godot-Linux-X64-4.5.2` | hit — restored from key | hit — restored from key | 4 / 3 |
| Linux (`ubuntu-latest`) | 4.6.1 | `godot-Linux-X64-4.6.1` | hit — restored from key | hit — restored from key | 3 / 1 |
| Linux (`ubuntu-latest`) | 4.7.1 | `godot-Linux-X64-4.7.1` | hit — restored from key | hit — restored from key | 1 / 2 |
| Windows (`windows-latest`) | 4.5.2 | `godot-Windows-X64-4.5.2` | hit — restored from key | hit — restored from key | 3 / 4 |
| Windows (`windows-latest`) | 4.6.1 | `godot-Windows-X64-4.6.1` | hit — restored from key | hit — restored from key | 3 / 3 |
| Windows (`windows-latest`) | 4.7.1 | `godot-Windows-X64-4.7.1` | hit — restored from key | hit — restored from key | 4 / 3 |
| macOS (`macos-latest`) | 4.5.2 | `godot-macOS-ARM64-4.5.2` | hit — restored from key | hit — restored from key | 6 / 3 |
| macOS (`macos-latest`) | 4.6.1 | `godot-macOS-ARM64-4.6.1` | hit — restored from key | hit — restored from key | 6 / 3 |
| macOS (`macos-latest`) | 4.7.1 | `godot-macOS-ARM64-4.7.1` | hit — restored from key | hit — restored from key | 5 / 5 |

Cache facts by run:

| Run | Godot cells inspected | Hits | Misses / saves logged | Download-step evidence |
| --- | --- | --- | --- | --- |
| `50961490950` | 18 (9 integration + 9 E2E) | 18 | 0 | 0 `Downloading https` lines and 0 `Installed Godot` lines in the full run log; `Verify Godot installation` printed expected versions (for example `4.5.2.stable.official.6ce3de25a`, `4.6.1.stable.official.14d19694e`, `4.7.1.stable.official.a13da4feb`) |
| `50905484037` | 18 (9 integration + 9 E2E) | 18 | 0 | 0 `Downloading https` lines and 0 `Installed Godot` lines in the full run log; `Verify Godot installation` version output present |
| `50968579280` | 18 (9 integration + 9 E2E; per-job logs) | 18 | 0 | Cache restore lines confirmed per job; full-run log was not fetched in one request (narrowed to per-job logs) |

No cell was missing or ambiguous: every one of the 54 integration/E2E Godot
cells across the three runs restored from its expected OS/arch/version key.
Captured raw logs for the first two runs are under
`.conductor/evidence/phase2-run-50961490950.log`,
`.conductor/evidence/phase2-run-50905484037.log`, and the additional-run query
is recorded in `conductor/tracks/20261222-debt-docs-cleanup/verification/phase-2.md`.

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
- `conductor/tracks/20261222-debt-docs-cleanup/verification/phase-2.md`
- `.conductor/evidence/phase2-run-50961490950.log`
- `.conductor/evidence/phase2-run-50905484037.log`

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
- Live PR CI cache-hit and timing evidence is recorded in "Live Post-RM-30 CI
  Evidence" above from completed green runs `50961490950`, `50905484037`, and
  `50968579280` (AC-2/AC-9/NFR-1 closure). The measured wall time missed the
  ~3–5 min target (best 10.32 min) and is reported honestly rather than
  re-stated as met; runner minutes dropped 60.3–70.9% against the
  assumption-based baseline estimate. The archived RM-30 `review.md` F2 debt
  entry is closed by this evidence.

## Primary verification

- **Date:** 2026-12-21
- **Base:** `0498cb6f`
- **Commands (PowerShell, `$env:CI='true'`, `$env:GODOT_BIN='C:\Godot\godot.exe'`, `C:\Godot` prepended to `PATH`):**
  - `ruff check src/ tests/` — exit 0; all checks passed.
  - `black --check src/ tests/` — exit 0; 235 files unchanged.
  - `pytest -n auto -q --no-cov` — exit 0; 2855 passed, 18 skipped in 242.77s (independent primary full-regression run; the child's default-addopts run is recorded above at 650.11s with 94.72% coverage and no `htmlcov/`).
- **Scope:** Diff reviewed against the Phase 3 brief; tracked changes in `d40ee640` are limited to `docs/TESTING_STRATEGY.md` and `docs/CONTRIBUTING.md`.
- **Result:** verified.
