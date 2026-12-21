# Phase 1 Verification — CI Action Caching, Workflow Layout, uv Installs, xdist Flags, and Coverage Defaults

- **Track:** 20261221-ci-godot-cache-xdist
- **Phase:** 1
- **Date:** 2026-12-21
- **Branch:** t3/ci-godot-cache-xdist
- **Base commit:** 431b7019
- **Head commit (code):** 01e57c63
- **Result:** verified

## Commands

PowerShell does not parse the POSIX `CI=true` prefix, so `CI=true` was set
via `$env:CI='true'` before running the verification chain (`ruff check`,
`black --check`, `pytest tests/unit/test_ci_config.py --no-cov -q`).

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | 0 | All checks passed! |
| static | `black --check src/ tests/` | 0 | 235 files would be left unchanged. |
| unit | `CI=true pytest tests/unit/test_ci_config.py --no-cov -q` | 0 | 12 passed in 0.24s |

## Acceptance Criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| AC-1 | `install-godot` uses `actions/cache@v4` with key containing `runner.os`, `runner.arch`, `inputs.version`; hit skips download/extract yet still exports PATH/`GODOT_BIN`/`godot-bin` and verifies `godot --version`; miss installs and saves cache. | `.github/actions/install-godot/action.yml`; `tests/unit/test_ci_config.py` (`test_install_godot_action_caches_installed_binary`, `test_install_godot_download_skips_on_valid_cache_hit`, `test_install_godot_exports_and_verifies_on_cache_hit`, `test_install_godot_download_falls_back_for_all_platforms`) | passed |
| AC-2 | Integration/E2E jobs across 3 OSes install Godot through the cached action (workflow contract verified locally; live repeat-run cache hits pending Phase 3). | `.github/workflows/ci.yml` `Install Godot` steps still use `./.github/actions/install-godot`; cache is inside the shared action | passed (local config); live run tracked in Phase 3 |
| AC-5 | `e2e.needs` no longer includes `integration`; `matrix-unit` excludes `ubuntu-latest` + Python `3.12`, retaining 8 cells. | `tests/unit/test_ci_config.py` (`test_e2e_runs_in_parallel_with_integration`, `test_matrix_unit_excludes_duplicate_ubuntu_python_312_cell`) | passed |
| AC-6 | Every CI job and nightly job uses `astral-sh/setup-uv` and `uv pip install --system -e ".[dev]"`. | `tests/unit/test_ci_config.py` (`test_every_ci_and_nightly_job_installs_with_uv`) | passed |
| AC-7 | Default pytest addopts omit `--cov-report=html`; Stage 1 CI explicitly includes `--cov-report=html` and uploads `htmlcov/`. | `pyproject.toml`; `.github/workflows/ci.yml`; `tests/unit/test_ci_config.py` (`test_pyproject_default_addopts_omit_html_coverage`, `test_stage1_requests_xml_and_html_coverage_explicitly`) | passed |

FR-3 xdist flags are also pinned by `test_integration_and_e2e_jobs_enable_xdist`
(integration `-n auto` on Linux and non-Linux commands; PR E2E smoke and
nightly full E2E `-n 2`).

## Evidence Paths

- `.github/actions/install-godot/action.yml`
- `.github/workflows/ci.yml`
- `.github/workflows/e2e-nightly.yml`
- `pyproject.toml`
- `tests/unit/test_ci_config.py`

## Deviations

- None outside Touches.
- PowerShell verification used `$env:CI='true'` instead of the POSIX
  `CI=true` prefix, per the brief's Windows instruction; the checks run are
  identical.

## Notes

- `astral-sh/setup-uv@v6` was chosen as the stable major for the new uv setup
  steps.
- `e2e.needs` was set to `lint-format-unit` so E2E runs concurrently with
  integration while still waiting for Stage 1, matching FR-4.
- `actions/cache@v4` uses the default post-job save behavior, so a miss
  populates the cache keyed by OS, architecture, and Godot version.
- The action now separates conditional install from unconditional
  environment export (`GITHUB_PATH`, `GITHUB_ENV`, `GITHUB_OUTPUT` with
  Windows `cygpath -w`) and version verification, preserving all outputs on
  cache hits and corrupt/missing-cache fallbacks.
- No `src/` changes and no documentation edits were made in Phase 1.

## Primary verification

- **Date:** 2026-12-21
- **Base:** `431b7019`
- **Commands (PowerShell):**
  - `ruff check src/ tests/` — exit 0; all checks passed.
  - `black --check src/ tests/` — exit 0; 235 files unchanged.
  - `$env:CI='true'; pytest tests/unit/test_ci_config.py --no-cov -q` — exit 0; 12 passed.
- **Scope:** Diff reviewed against the Phase 1 brief; changes limited to the
  declared Touches plus this evidence file.
- **Result:** verified.
