# Prepare v1.0.0 release readiness, CI hardening, and docs truth pass — Implementation Plan

> **Branch:** `chore/20261219-v1-0-0-release-readiness`
> **Base:** `main` @ `686e66125d6bcbc7536e35c3b19431b5a973a38e`
>
> Phase states are `pending`, `in_progress`, `verified`, `failed`, or `blocked`.
> Only the primary agent writes this file. Phase subagents report results and the
> primary records them.

## Phase 1: CI Hardening and PR #69 Residual Fixes

- **Goal:** Eliminate the `test_native_ordering.py` CI timing flake, raise nightly E2E timeout to stop Windows cancellations, audit `release.yml`, and fix `R2-M1` and `R2-M2` with regression tests.
- **Depends on:** none
- **Covers:** FR-1, FR-2, NFR-2, AC-1, AC-2
- **Touches:** `tests/unit/test_native_ordering.py`, `.github/workflows/e2e-nightly.yml`, `.github/workflows/release.yml`, `src/gd_tools/cli.py`, `src/gd_tools/commands/migrate.py`, `tests/unit/test_cli_json.py`, `tests/unit/test_cli_json_payloads.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit -q`
- **Status:** complete (checkpoint `236fef1b`; evidence `verification/phase-1.md`)

- [x] **P1.T1: Harden CI timing and nightly timeout** — covers: FR-1, NFR-2, AC-1
  - [x] **P1.T1.1: Replace brittle `< 0.05` assertion in `tests/unit/test_native_ordering.py` while keeping large-suite correctness checks**
  - [x] **P1.T1.2: Bump `timeout-minutes` from `20` to `30` in `.github/workflows/e2e-nightly.yml` and record `.github/workflows/release.yml` audit**
- [x] **P1.T2: Resolve PR #69 deferred findings `R2-M1` and `R2-M2`** — covers: FR-2, AC-2
  - [x] **P1.T2.1: Write failing regression tests for subcommand-local `--json` (`config show --json`) and downstream `MigrationScanError` capture**
  - [x] **P1.T2.2: Fix root `--json` scanning in `src/gd_tools/cli.py` and add `capture_error(e)` in `src/gd_tools/commands/migrate.py:108,131`**

## Phase 2: v1.0.0 Version Bump and Test Pin Alignment

- **Goal:** Bump `gd-tools-cli` and editor plugin metadata to `1.0.0` (`Production/Stable`) and update every version-pinned test assertion.
- **Depends on:** Phase 1
- **Covers:** FR-3, AC-3
- **Touches:** `pyproject.toml`, `src/gd_tools/addons/gd-tools-editor/plugin.cfg`, `tests/unit/test_doctor.py`, `tests/unit/test_init.py`, `tests/unit/test_editor_plugin_capture_polish.py`, `tests/unit/test_coverage_addon_gate.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit tests/integration -q`
- **Status:** complete (checkpoint `57bffb3f`; evidence `verification/phase-2.md`)

- [x] **P2.T1: Bump package and editor plugin version to `1.0.0`** — covers: FR-3
  - [x] **P2.T1.1: Update `pyproject.toml` (`version`, `[tool.commitizen] version`, `Development Status :: 5 - Production/Stable`) and `src/gd_tools/addons/gd-tools-editor/plugin.cfg`**
- [x] **P2.T2: Update version-pinned test assertions** — covers: FR-3, AC-3
  - [x] **P2.T2.1: Update `tests/unit/test_doctor.py`, `tests/unit/test_init.py`, `tests/unit/test_editor_plugin_capture_polish.py`, and `tests/unit/test_coverage_addon_gate.py` (ensuring `NEWER_VERSION` stays > `1.0.0` where compared against `__version__`)**

## Phase 3: Changelog, Docs Truth Pass, and Packaging Verification

- **Goal:** Document `v1.0.0` across `CHANGELOG.md` and living docs, confirm schema snapshot freshness, fix the `conductor/roadmap.md` blank line, and verify `python -m build` succeeds without leaving untracked artifacts or tags.
- **Depends on:** Phase 2
- **Covers:** FR-4, FR-5, NFR-1, AC-4, AC-5, AC-6
- **Touches:** `CHANGELOG.md`, `README.md`, `docs/USER_GUIDE.md`, `docs/PRD.md`, `docs/TDD.md`, `docs/ROADMAP.md`, `docs/ARCHITECTURE.md`, `docs/gd-tools.schema.json`, `conductor/roadmap.md`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_schema.py -q && python -m build`
- **Status:** complete (checkpoint `a897bef8`; evidence `verification/phase-3.md`)

- [x] **P3.T1: Write `v1.0.0` changelog and refresh living docs** — covers: FR-4, AC-4
  - [x] **P3.T1.1: Add `## v1.0.0 (2026-12-19)` to `CHANGELOG.md` summarizing PRs #57–#72**
  - [x] **P3.T1.2: Refresh stale headers/status in `docs/PRD.md`, `docs/TDD.md`, `docs/ROADMAP.md`, `docs/ARCHITECTURE.md`, `README.md`, and `docs/USER_GUIDE.md`; verify `docs/gd-tools.schema.json` matches the model; fix blank line in `conductor/roadmap.md:25`**
- [x] **P3.T2: Verify `v1.0.0` packaging build** — covers: FR-5, NFR-1, AC-5, AC-6
  - [x] **P3.T2.1: Run `python -m build` (and `twine check dist/*` if installed), record results in evidence, clean untracked `dist/` artifacts, and confirm no `v1.0.0` tag was created**
