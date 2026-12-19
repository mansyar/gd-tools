# Review: Prepare v1.0.0 release readiness, CI hardening, and docs truth pass

- **Track:** `20261219-v1-0-0-release-readiness`
- **Type:** `chore`
- **Branch:** `chore/20261219-v1-0-0-release-readiness`
- **Range:** `main...HEAD` (`686e66125d6bcbc7536e35c3b19431b5a973a38e..3b08a8b3`; 29 total files, 19 non-conductor files: `+341 / -31`)
- **Date:** 2026-12-19
- **Verdict:** `PASS WITH FINDINGS`

## Summary

Track `20261219-v1-0-0-release-readiness` cleanly prepares `gd-tools-cli` for its `v1.0.0` Production/Stable release across all 16 PRs merged since `v0.10.0` (PRs #57–#72):

- **CI hardening (`FR-1`, `NFR-2`):** The brittle `elapsed < 0.05` timing assertion and unused `time` import are removed from `tests/unit/test_native_ordering.py` while retaining permutation integrity assertions for 1,000 suites / 10,000 tests. `.github/workflows/e2e-nightly.yml` raises `timeout-minutes` from `20` to `30`. `.github/workflows/release.yml` was audited and confirmed tag-only (`v*`), building with `python -m build`, and validating with `twine check dist/*`.
- **PR #69 residual fixes (`FR-2`):** `R2-M1` is resolved via `_has_root_json_flag()` in `src/gd_tools/cli.py:163-191`, scanning only tokens before the first positional subcommand token while skipping `--project`/`-p` values (matching `_command_from_args()` and all root options defined on `cli`). `R2-M2` is resolved by adding `capture_error(e)` to both downstream `except MigrationScanError as e:` blocks in `src/gd_tools/commands/migrate.py:108-111,132-135`. Both have targeted regression tests.
- **Version bump (`FR-3`):** `pyproject.toml` (`version`, `[tool.commitizen] version`, `Development Status :: 5 - Production/Stable`) and `src/gd_tools/addons/gd-tools-editor/plugin.cfg` (`version="1.0.0"`) are aligned, installed metadata reports `1.0.0`, all pinned unit tests are updated to `1.0.0`, and `NEWER_VERSION` in `tests/unit/test_coverage_addon_gate.py:20` is `1.1.0` (`> 1.0.0`).
- **Changelog & living docs (`FR-4`):** `CHANGELOG.md` adds `## v1.0.0 (2026-12-19)` accurately summarizing all 16 merged PRs (#57–#72) verified against `git log v0.10.0..main --first-parent` and archived specs, plus the CI fix and R2-M1/R2-M2 resolutions. Living doc headers (`README.md`, `docs/PRD.md`, `docs/TDD.md`, `docs/ROADMAP.md`, `docs/ARCHITECTURE.md`, `docs/USER_GUIDE.md`) are refreshed to `1.0.0` without prematurely claiming PyPI publication; the stray blank line inside `conductor/roadmap.md`'s `## Next` table is removed; `test_checked_in_schema_snapshot_is_current` passes inside the full suite.
- **Packaging & release safety (`FR-5`, `NFR-1`, `AC-6`):** `python -m build` and `twine check dist/*` passed per `verification/integrated.md`; `dist/` is absent, `src/gd_tools_cli.egg-info` is gitignored, `git tag -l v1.0.0` is empty (latest tag remains `v0.10.0`), and nothing was tagged or uploaded.

**Volume strategy:** Large (>15 non-conductor files / >300 changed lines: 19 files, `+341 / -31`). Reviewed the full non-track diff plus phase verification records (`phase-1.md`, `phase-2.md`, `phase-3.md`, `integrated.md`), source files for `R2-M1`/`R2-M2`, workflows, version files, and `git log` history.

## Verification

Freshness reuse applied per `conductor-review` §3.1: `git diff --name-only a897bef8c499d9ce7ce9f8027d1d77459a294158..HEAD -- . ':!conductor'` is empty, so zero application, workflow, doc, or test files changed after integrated verification ran at `a897bef8`.

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| lint | `ruff check src/ tests/` | pass — All checks passed | `verification/integrated.md` (`a897bef8`) |
| format | `black --check src/ tests/` | pass — 231 files would be left unchanged | `verification/integrated.md` (`a897bef8`) |
| unit/integration/e2e | `$env:CI='true'; pytest` | pass — 2791 passed, 18 skipped; 94.70% coverage (gates: line 80%, branch 70%) | `verification/integrated.md` (`a897bef8`) |
| typecheck | not configured | n/a | `conductor/workflow.md` |
| build | `python -m build` | pass — built `gd_tools_cli-1.0.0.tar.gz` and `gd_tools_cli-1.0.0-py3-none-any.whl` | `verification/integrated.md` (`a897bef8`) |
| packaging | `twine check dist/*` | pass — PASSED for both artifacts | `verification/integrated.md` (`a897bef8`) |
| reviewer smoke checks | `git tag -l v1.0.0`; `importlib.metadata.version('gd-tools-cli')`; `gd_tools.__version__`; `CliRunner().invoke(cli, ["--project", "/nonexistent-dir-xyz", "version", "--json"])`; `git check-ignore -v src/gd_tools_cli.egg-info` | pass — no `v1.0.0` tag (latest `v0.10.0`); version `1.0.0`; root error + subcommand `--json` exited 2 with empty stdout and plain Click stderr; `egg-info` ignored, `dist/` absent | Direct review run |

## Requirements

| ID | Implemented by | Verified by | Status |
| --- | --- | --- | --- |
| FR-1 | `tests/unit/test_native_ordering.py`, `.github/workflows/e2e-nightly.yml` (`timeout-minutes: 30`), `.github/workflows/release.yml` (audited) | `verification/phase-1.md`, `verification/integrated.md` | covered |
| FR-2 | `src/gd_tools/cli.py` (`_has_root_json_flag`, `GdToolsGroup.main`), `src/gd_tools/commands/migrate.py:109,133` (`capture_error`) | `tests/unit/test_cli_json.py`, `tests/unit/test_cli_json_payloads.py`, `verification/phase-1.md`, reviewer smoke check | covered |
| FR-3 | `pyproject.toml:7,16,114`, `src/gd_tools/addons/gd-tools-editor/plugin.cfg:6`, `tests/unit/test_doctor.py`, `tests/unit/test_init.py`, `tests/unit/test_editor_plugin_capture_polish.py`, `tests/unit/test_coverage_addon_gate.py` | `verification/phase-2.md`, `verification/integrated.md`, reviewer version check (`1.0.0`) | covered |
| FR-4 | `CHANGELOG.md`, `README.md`, `docs/PRD.md`, `docs/TDD.md`, `docs/ROADMAP.md`, `docs/ARCHITECTURE.md`, `docs/USER_GUIDE.md`, `conductor/roadmap.md`, `docs/gd-tools.schema.json` (unchanged, verified current) | `tests/unit/test_schema.py::test_checked_in_schema_snapshot_is_current` (in full suite), `verification/phase-3.md`, `git log v0.10.0..main --first-parent` check | covered |
| FR-5 | `pyproject.toml`, `python -m build`, `twine check dist/*` | `verification/phase-3.md`, `verification/integrated.md` | covered |
| NFR-1 | No tag created, no upload performed, `dist/` cleaned | `git tag -l v1.0.0` (empty), `Test-Path dist` (`False`), `verification/phase-3.md`, `verification/integrated.md` | covered |
| NFR-2 | `tests/unit/test_native_ordering.py` (timing assertion and `time` import removed) | `verification/phase-1.md`, `verification/integrated.md` | covered |
| AC-1 | `tests/unit/test_native_ordering.py`, `.github/workflows/e2e-nightly.yml`, `.github/workflows/release.yml` audit | `verification/phase-1.md` | covered |
| AC-2 | `src/gd_tools/cli.py`, `src/gd_tools/commands/migrate.py` | `TestSubcommandLocalJsonFlag`, root-after-`--project`/`-p` tests, `test_migrate_json_{plan,apply}_scan_error_is_captured`, reviewer smoke check | covered |
| AC-3 | `pyproject.toml`, `plugin.cfg`, updated unit tests | `verification/phase-2.md`, `verification/integrated.md` | covered |
| AC-4 | `CHANGELOG.md`, living docs, `docs/gd-tools.schema.json`, `conductor/roadmap.md` | `verification/phase-3.md`, `test_checked_in_schema_snapshot_is_current`, reviewer stale-header scan | covered |
| AC-5 | `python -m build`, `twine check dist/*`, clean working tree | `verification/phase-3.md`, `verification/integrated.md`, `Test-Path dist` (`False`) | covered |
| AC-6 | No `v1.0.0` git tag created or pushed | `git tag -l v1.0.0` (empty; latest tag `v0.10.0`) | covered |

## Findings

### Critical

- <none>

### High

- <none>

### Medium

- <none>

### Low

- **F1 — Shifted AC-4/AC-5/AC-6 descriptions in `verification/integrated.md`**
  - **File:** `conductor/tracks/20261219-v1-0-0-release-readiness/verification/integrated.md:29-31`
  - **What:** `integrated.md` maps `AC-4` to changelog only, `AC-5` to living docs/schema/roadmap, and `AC-6` to build/twine/no-tag. In `spec.md:64-66`, `AC-4` covers changelog + living docs + schema + roadmap, `AC-5` covers build/twine/clean tree, and `AC-6` covers no `v1.0.0` tag.
  - **Why:** All underlying requirements are satisfied and evidenced, but mismatched AC IDs weaken audit traceability.
  - **Fix:** Align the AC-4/AC-5/AC-6 table rows in `verification/integrated.md` with `spec.md:64-66`.
  - **Requirement:** Documentation / traceability (`AC-4`–`AC-6`)
  - **Test gap:** none

- **F2 — Missing `Checkpoint` and `Evidence` fields on phases in `plan.md`**
  - **File:** `conductor/tracks/20261219-v1-0-0-release-readiness/plan.md:17,33,47` (and `metadata.json:36`)
  - **What:** Phases 1–3 record `- **Status:** complete` without `Checkpoint` SHA or `Evidence` file links, and `metadata.json` keeps `"last_checkpoint": null`.
  - **Why:** Evidence files exist under `verification/phase-{1,2,3}.md` and `verification/integrated.md`, so no verification is missing, but `conductor/workflow.md` §"Guiding Principles" #1 and `conductor-review` §3.4 expect checkpoints and evidence links in `plan.md`.
  - **Fix:** Record phase status (`verified`), checkpoint SHAs (`236fef1b`, `57bffb3f`, `a897bef8`), and `verification/phase-<n>.md` links in `plan.md` during track completion.
  - **Requirement:** Plan compliance (`conductor/workflow.md`)
  - **Test gap:** none

- **F3 — Stale `plugin.cfg` version mentions in `conductor/tech-stack.md`**
  - **File:** `conductor/tech-stack.md:54,56`
  - **What:** Two notes still state ``plugin.cfg` declares `0.10.0` `` and ``plugin.cfg` remains `0.10.0` ``.
  - **Why:** `plugin.cfg` is now `1.0.0`. Left untouched in Phase 3 as outside Phase 3 `Touches` (already noted in `verification/phase-3.md:88-90`).
  - **Fix:** Update/annotate during post-review doc sync to reflect the v1.0.0 bump (keeping historical note dates accurate).
  - **Requirement:** Living-doc consistency (post-review doc sync)
  - **Test gap:** none

- **F4 — No explicit regression test for root parse error combined with subcommand `--json`**
  - **File:** `tests/unit/test_cli_json.py:442-470`
  - **What:** `TestSubcommandLocalJsonFlag` covers `config show --json --bad-flag` and `config show --json` success, but not `gd-tools --project /missing version --json`, which `R2-M1` explicitly cited in `conductor/archive/20261215-universal-json-envelope-agent-output/review.md:73`.
  - **Why:** The fix handles it correctly (confirmed via direct reviewer smoke check: exit `2`, empty stdout, plain Click stderr), and `test_config_show_json_bad_flag_is_not_root_envelope` exercises the same `return False` branch. Adding one test pins the cross-boundary case explicitly.
  - **Fix:** Optionally add a test asserting `["--project", str(missing), "version", "--json"]` produces exit `2`, empty stdout, and plain Click error on stderr.
  - **Requirement:** `FR-2`, `AC-2` (`R2-M1`)
  - **Test gap:** Minor — cross-boundary root-error + subcommand-`--json` case not directly asserted.

- **F5 — Stale `# --- performance ---` comment in `test_native_ordering.py`**
  - **File:** `tests/unit/test_native_ordering.py:213`
  - **What:** The section header still reads `# --- performance ---` above `test_ordering_handles_a_large_suite_set()`, which is now explicitly correctness-only with no timing bound.
  - **Why:** Minor readability mismatch against `conductor/code_styleguides/general.md` ("Keep documentation up-to-date with code changes").
  - **Fix:** Rename the comment to `# --- scale ---` or `# --- large inputs ---`.
  - **Requirement:** Style (`conductor/code_styleguides/general.md`)
  - **Test gap:** none

## Overrides

- <none>

## Plan compliance

- All 6 tasks (`P1.T1`, `P1.T2`, `P2.T1`, `P2.T2`, `P3.T1`, `P3.T2`) marked `[x]` are actually implemented and verified.
- Every non-conductor file in `git diff --name-only main...HEAD -- . ':!conductor'` (19 files) is inside the union of Phases 1–3 `Touches`.
- `.github/workflows/release.yml` and `docs/gd-tools.schema.json` were intentionally unchanged after audit/verification confirmed no changes were required.
- Phase 3's deviation on non-existent brief filenames (`AGENTS.md`, `docs/getting-started.md`, `docs/cli-reference.md`) and `## v1.0.0 (2026-12-19)` heading convention is accurately documented in `verification/phase-3.md` and `verification/integrated.md`.
- Minor bookkeeping gap noted as **F2** (`Checkpoint`/`Evidence` fields omitted from `plan.md`).

## Out of scope

- Pre-existing `setuptools` deprecation warnings on `project.license` TOML table / license classifier reported in `verification/phase-3.md:111-114` (future metadata cleanup; removal targeted after 2027-02-18).
- Historical v0.x references in `docs/ROADMAP_v1.md`, `docs/AUDIT_REPORT.md`, `conductor/archive/**`, and illustrative `0.1.0`/`0.2.0` example payloads inside `docs/PRD.md`, `docs/TDD.md`, `docs/USER_GUIDE.md`.
- Mocked `"0.10.0"` fixture literals in `tests/unit/test_cli_json_payloads.py` (per spec edge case, not live `__version__` assertions).
- Handling `--` (end-of-options marker) in `_has_root_json_flag()` (`src/gd_tools/cli.py:163-191`); `gd-tools` has no root positional arguments other than subcommand names.

## Debt

- None blocking; F1–F5 are Low, optional mechanical cleanups or post-review doc sync items.

## Doc sync

`pending` — Update `conductor/tech-stack.md:54,56` (`F3`) during post-review doc sync if desired.

## History

| Round | Verdict | Critical | High | Medium | Low | Fixed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | PASS WITH FINDINGS | 0 | 0 | 0 | 5 | 0 |

## Round 1 disposition (primary)

- Fixed in f0663bc5: integrated.md AC-4/AC-5/AC-6 labels aligned to spec; plan.md phase checkpoints/evidence added; tech-stack.md plugin.cfg notes updated to 1.0.0; stale '# --- performance ---' comment corrected.
- Accepted debt: no explicit regression test for root parse error + subcommand --json (smoke-verified by reviewer; tracked as follow-up).

