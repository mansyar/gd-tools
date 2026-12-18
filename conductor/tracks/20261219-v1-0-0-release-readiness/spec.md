# Prepare v1.0.0 release readiness, CI hardening, and docs truth pass — Specification

> Requirements are stable. Once an `FR`, `NFR`, or `AC` ID is approved, do not
> renumber it. If a requirement is removed, mark it `Withdrawn` instead of
> deleting it.

## Overview

This track prepares `gd-tools-cli` for its `v1.0.0` release across all 16 PRs merged since `v0.10.0` (PRs #57–#72): hardening flaky/cancelled CI checks, resolving the two deferred non-blocking Medium JSON-envelope findings from PR #69 (`R2-M1`, `R2-M2`), bumping package/plugin version metadata and pinned test assertions to `1.0.0`, running a living-docs and changelog truth pass, and verifying packaging builds cleanly.

## Problem / Motivation

PyPI still serves `0.10.0` (`Development Status :: 4 - Beta`) even though 16 major tracks have landed on `main` (native runtime/cache fixes, coverage accuracy/unification, leak detection, incremental/parallel lint & format, editor plugin test tree & actions, dep-graph/`--watch` v2, universal `--json`, HTML full-source & multi-format coverage, unified `check`/`doctor --fix`/`addons`/SARIF, and `init` agent onboarding). Meanwhile `test_native_ordering.py` repeatedly flakes in PR CI (`elapsed < 0.05` on shared runners), nightly `Full E2E (4.6.1, windows-latest)` cancelled at `timeout-minutes: 20`, living docs still carry `0.1.0 (draft)` / `0.5.0` headers, and PR #69 left two small Medium edge-case findings (`R2-M1`, `R2-M2`).

## Goals & Success Metrics

- **Goal:** Land a clean, verified `v1.0.0` release-readiness PR with zero known CI flakes, zero deferred PR #69 Medium findings, and truthful living docs.
- **Metric:** Full `ruff`, `black`, unit, integration, `test_checked_in_schema_snapshot_is_current`, and `python -m build` pass cleanly; `v1.0.0` metadata is consistent across `pyproject.toml`, `plugin.cfg`, `CHANGELOG.md`, and docs.

## Scope

### In Scope

- Fix the flaky wall-clock threshold in `tests/unit/test_native_ordering.py` while keeping the large-suite correctness assertion.
- Increase `.github/workflows/e2e-nightly.yml` `timeout-minutes` from `20` to `30` to stop slow Windows runners from cancelling at ~20m10s.
- Audit `.github/workflows/release.yml` (tag-only trigger, `python -m build`, `twine check dist/*`).
- Resolve PR #69 deferred Medium findings:
  - `R2-M1`: in `src/gd_tools/cli.py`, stop `GdToolsGroup.main()` from misclassifying subcommand-local `--json` flags (e.g., `config show --json`) as root `--json` on parse/runtime errors.
  - `R2-M2`: in `src/gd_tools/commands/migrate.py:108,131`, call `capture_error(e)` in both downstream `MigrationScanError` catch blocks.
- Bump version to `1.0.0`: `pyproject.toml` (`version`, `[tool.commitizen] version`, classifier `Development Status :: 5 - Production/Stable`), `src/gd_tools/addons/gd-tools-editor/plugin.cfg`, and version-pinned unit tests (`test_doctor.py`, `test_init.py`, `test_editor_plugin_capture_polish.py`, `test_coverage_addon_gate.py`).
- Add `## v1.0.0 (2026-12-19)` changelog section summarizing PRs #57–#72; refresh stale headers/status in `docs/PRD.md`, `docs/TDD.md`, `docs/ROADMAP.md`, and `docs/ARCHITECTURE.md`; reconcile `README.md` and `docs/USER_GUIDE.md`; verify `docs/gd-tools.schema.json` snapshot is current; remove stray blank line at `conductor/roadmap.md:25`.
- Verify `python -m build` (and `twine check dist/*` if `twine` is installed); remove `dist/`/`*.egg-info` build outputs if untracked before finishing.

### Out of Scope

- Creating/pushing the `v1.0.0` git tag or publishing to TestPyPI/PyPI (explicit post-merge manual/human release step per `conductor/workflow.md`).
- Creating the `setup-gd-tools` reusable GitHub Action (`RM-15`, which depends on `RM-7`).
- New CLI features or GDScript runtime changes outside `R2-M1`, `R2-M2`, and the `plugin.cfg` version bump.

## Functional Requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-1 | Harden CI: remove or replace the load-sensitive `elapsed < 0.05` assertion in `tests/unit/test_native_ordering.py` (preserving correctness for 1,000 suites / 10,000 tests); increase `.github/workflows/e2e-nightly.yml` `timeout-minutes` from `20` to `30`; verify `.github/workflows/release.yml` triggers only on `v*` tags and validates metadata with `twine check dist/*`. | must |
| FR-2 | Resolve PR #69 residual findings: `R2-M1` (`GdToolsGroup.main()` in `src/gd_tools/cli.py` only enters root `--json` error wrapping when `--json` appears before the first non-option subcommand token) and `R2-M2` (call `capture_error(e)` in both downstream `MigrationScanError` catch blocks in `src/gd_tools/commands/migrate.py`). Add targeted regression tests. | must |
| FR-3 | Bump package and addon versions to `1.0.0`: `pyproject.toml` (`version = "1.0.0"`, `[tool.commitizen] version = "1.0.0"`, `Development Status :: 5 - Production/Stable`) and `src/gd_tools/addons/gd-tools-editor/plugin.cfg` (`version="1.0.0"`). Update version-pinned assertions in `tests/unit/test_doctor.py`, `tests/unit/test_init.py`, `tests/unit/test_editor_plugin_capture_polish.py`, and `tests/unit/test_coverage_addon_gate.py`. | must |
| FR-4 | Run changelog and living-docs truth pass: add `## v1.0.0 (2026-12-19)` to `CHANGELOG.md` summarizing PRs #57–#72; update stale version/date/status headers in `docs/PRD.md`, `docs/TDD.md`, `docs/ROADMAP.md`, and `docs/ARCHITECTURE.md`; reconcile `README.md` and `docs/USER_GUIDE.md` with the shipped CLI; confirm `docs/gd-tools.schema.json` matches the Pydantic model (regenerate if stale); fix the stray blank line in `conductor/roadmap.md:25`. | must |
| FR-5 | Verify `python -m build` produces valid wheel + sdist for `gd_tools_cli-1.0.0` (and run `twine check dist/*` when `twine` is installed; otherwise record availability cleanly in evidence). | must |

## Non-Functional Requirements

| ID | Requirement |
| --- | --- |
| NFR-1 | Do not tag `v1.0.0`, push tags, or publish to TestPyPI/PyPI inside this track PR. |
| NFR-2 | Keep `tests/unit/test_native_ordering.py` fast and deterministic across Linux, Windows, and macOS CI runners with zero wall-clock flakiness. |

## Acceptance Criteria

| ID | Criterion | Verifies |
| --- | --- | --- |
| AC-1 | `tests/unit/test_native_ordering.py` passes with no brittle sub-50ms wall-clock assertion, `e2e-nightly.yml` uses `timeout-minutes: 30`, and `release.yml` audit is recorded in phase evidence. | FR-1, NFR-2 |
| AC-2 | Regression tests prove subcommand-local `--json` (e.g., `config show --json` with an invalid flag) is not treated as root `--json` by `GdToolsGroup.main()`, and both downstream `MigrationScanError` catch blocks in `commands/migrate.py` preserve `MigrationScanError` in root `--json` envelopes. | FR-2 |
| AC-3 | `pyproject.toml`, `plugin.cfg`, and all updated unit tests agree on `1.0.0`, and `pytest tests/unit tests/integration -q` passes. | FR-3 |
| AC-4 | `CHANGELOG.md` includes `v1.0.0` covering PRs #57–#72; `docs/PRD.md`, `docs/TDD.md`, `docs/ROADMAP.md`, `docs/ARCHITECTURE.md`, `README.md`, and `docs/USER_GUIDE.md` reflect shipped `v1.0.0` behavior with no stale `0.1.0`/`0.5.0`/`0.10.0` current-status claims; `test_checked_in_schema_snapshot_is_current` passes; `conductor/roadmap.md` has no broken blank line inside the `## Next` table. | FR-4 |
| AC-5 | `python -m build` exits `0` building `1.0.0` artifacts (and `twine check dist/*` exits `0` if installed), recorded in evidence, with no untracked build outputs left in the working tree. | FR-5, NFR-1 |
| AC-6 | No git tag `v1.0.0` is created or pushed during this track. | NFR-1 |

## Edge Cases

- `gd-tools --project /bad/path --json test` (root `--json` *after* another root option, *before* subcommand): `GdToolsGroup.main()` MUST still detect `--json` as a root flag! Only stop scanning for root `--json` once the first positional subcommand token is seen (skipping values of `--project`/`-p`).
- `gd-tools config show --json --bad-flag`: `--json` appears *after* the subcommand `config`, so `GdToolsGroup.main()` must NOT treat it as root `--json`.
- `tests/unit/test_cli_json_payloads.py` lines with hardcoded `"0.10.0"` mock fixtures (`_addon_status(...)`): leave mocked fixture versions intact unless a test asserts live `__version__` (do not churn unrelated mock literals).
- `tests/unit/test_coverage_addon_gate.py:20` sets `NEWER_VERSION = "0.10.0"` — ensure it is strictly greater than `1.0.0` (e.g., `"1.1.0"` or computed from `__version__`) if the test compares it against installed `__version__`.
- Historical references in `docs/ROADMAP_v1.md` and `conductor/archive/**`: do NOT rewrite historical v0.x archive records — only update living doc headers and current-status sections.

## Dependencies

- **Tracks:** `20261214-cli-discovery-config-bugs`, `20261214-native-runtime-orchestrator-cache-bugs`, `20261214-coverage-accuracy-report-fixes`, `20261214-prune-unnecessary-unit-tests` (all merged)
- **External:** none (PyPI/TestPyPI credentials are only required post-merge when the user tags and publishes `v1.0.0`)

## Open Questions & Assumptions

- **Assumption:** User approved bundling `R2-M1` and `R2-M2` from PR #69 into this track.
- **Assumption:** Release date in `CHANGELOG.md` is `2026-12-19` (current date).
- **Assumption:** `v1.0.0` version bump is applied cleanly on the track branch; `cz bump` / tagging `v1.0.0` happens post-merge as documented in `conductor/workflow.md`.

## References

- `conductor/roadmap.md` (`RM-7`)
- `conductor/workflow.md` (`## Deployment`)
- `.github/workflows/ci.yml`, `.github/workflows/e2e-nightly.yml`, `.github/workflows/release.yml`
- `src/gd_tools/cli.py`, `src/gd_tools/commands/migrate.py`
- `conductor/archive/20261215-universal-json-envelope-agent-output/review.md` (`R2-M1`, `R2-M2`)
