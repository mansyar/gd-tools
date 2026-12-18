# Add unified check command, doctor --fix, addons update, and JSON/SARIF parity — Specification

> Requirements are stable. Once an `FR`, `NFR`, or `AC` ID is approved, do not
> renumber it. If a requirement is removed, mark it `Withdrawn` instead of
> deleting it.

## Overview

This track adds a unified `gd-tools check` quality gate command, safe idempotent `gd-tools doctor --fix` remediation, `gd-tools addons status|update` lifecycle management reusing the existing `init.py` installers, and SARIF 2.1.0 output parity (`--report-format sarif`) for `lint` and `check` alongside full root `--json` envelope coverage on every new command.

## Problem / Motivation

Developers and CI pipelines currently have to chain `gd-tools format --check`, `gd-tools lint`, and `gd-tools test` separately, re-run full `gd-tools init` when bundled addons fall behind the installed CLI version, and manually fix routine environment drift reported by `gd-tools doctor`. GitHub Code Scanning and other security/quality tools expect SARIF 2.1.0 rather than custom JSON or text output.

## Goals & Success Metrics

- **Goal:** Provide a single-command local and CI quality gate (`gd-tools check`) with consistent exit codes and machine-readable output.
- **Goal:** Make routine `gd-tools doctor` failures and stale bundled addons self-healing without touching user game scripts.
- **Metric:** All 3 new workflows (`check`, `doctor --fix`, `addons status|update`) and SARIF output pass unit and integration tests with line coverage >= 80% and branch coverage >= 70%.

## Scope

### In Scope

- `src/gd_tools/sarif.py`: SARIF 2.1.0 formatter converting `LintResult` (and optional `CheckResult` metadata) into valid SARIF JSON.
- `gd-tools lint --report-format sarif`: wire SARIF output through `lint_runner.py` and `commands/lint.py`.
- `gd-tools doctor --fix`: safe, idempotent auto-remediation for fixable failed checks (missing/stale addons, missing `gd-tools.toml`, `gdlintrc`, `gdformatrc`, `.gd-tools/`, coverage autoload if needed), re-running checks afterward.
- `gd-tools addons status` and `gd-tools addons update`: inspect and update deployed `gd-tools-coverage`, `gd-tools-test`, and `gd-tools-editor` addons via existing `init.py` installers (no edits to `init.py`). Support `--check` and `--dry-run`.
- `gd-tools check`: unified command orchestrating `format --check` -> `lint` -> `test` with skip flags, `--coverage`, `--changed`, `--fail-fast`, `--no-cache`, `--jobs`/`-j`, and `--report-format text|json|sarif|github-actions`.
- Root `--json` envelope parity on `check`, `doctor --fix`, `addons status`, and `addons update`.
- Documentation updates in `README.md` and `docs/USER_GUIDE.md`.

### Out of Scope

- Editing `src/gd_tools/init.py` (reuse its exported installer functions only, keeping this track disjoint from `RM-22`).
- Automatically downloading or installing Godot binaries (`RM-19`).
- Modifying user `.gd` source files or game logic during `doctor --fix` or `addons update`.
- Changes to `src/gd_tools/coverage/html_reporter.py` or multi-format coverage reports (`RM-13`).

## Functional Requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-1 | `gd-tools check` runs `format --check`, `lint`, and `test` sequentially and returns exit `0` when all enabled stages pass, `1` when any stage reports formatting/lint/test/coverage failures, and `2` on config/environment errors. Supports `--skip-format`, `--skip-lint`, `--skip-test`, `--coverage`, `--changed`, `--fail-fast`, `--no-cache`, `--jobs`/`-j`, and `--report-format text|json|sarif|github-actions`. | must |
| FR-2 | `gd-tools doctor --fix` attempts safe, idempotent auto-fixes for fixable failed checks (missing/stale `gd-tools-coverage`, `gd-tools-test`, `gd-tools-editor` addons; missing `gd-tools.toml`, `gdlintrc`, `gdformatrc`, `.gd-tools/`), re-runs `run_doctor()`, prints fixed vs remaining checks, and never installs Godot or modifies user `.gd` scripts. | must |
| FR-3 | `gd-tools addons status` reports installed CLI version vs deployed versions for `gd-tools-coverage`, `gd-tools-test`, and `gd-tools-editor` (`--check` exits `1` when any addon is missing, unparseable, or outdated). `gd-tools addons update` updates missing/outdated addons by reusing `init.py` installers (preserving backup behavior; `--dry-run` reports planned updates without writing). | must |
| FR-4 | `gd-tools lint --report-format sarif` and `gd-tools check --report-format sarif` emit valid SARIF 2.1.0 JSON (`$schema`, `version: "2.1.0"`, `runs[0].tool.driver`, `runs[0].results`). All new commands (`check`, `doctor --fix`, `addons status`, `addons update`) populate structured `set_data_payload(...)` and call `capture_error(...)` on caught errors for root `--json` envelope parity. | must |
| FR-5 | Document `gd-tools check`, `gd-tools doctor --fix`, `gd-tools addons status|update`, and `--report-format sarif` in `README.md` and `docs/USER_GUIDE.md`. | should |

## Non-Functional Requirements

| ID | Requirement |
| --- | --- |
| NFR-1 | Existing CLI defaults and exit codes for `lint`, `format`, `test`, and `doctor` (without `--fix`) remain backward-compatible. |
| NFR-2 | SARIF output uses POSIX-normalized relative URIs (`res://` stripped where applicable) and handles empty issue lists as valid SARIF with `results: []`. |

## Acceptance Criteria

| ID | Criterion | Verifies |
| --- | --- | --- |
| AC-1 | Unit and integration tests prove `gd-tools check` runs format check, lint, and test, honors skip flags and `--fail-fast`, propagates exit codes `0`/`1`/`2`, and emits structured data under root `--json`. | FR-1, FR-4 |
| AC-2 | Unit tests prove `gd-tools doctor --fix` fixes missing/stale addons and config files idempotently, leaves non-fixable checks (missing Godot) failing cleanly with hints, and preserves `doctor` default behavior when `--fix` is omitted. | FR-2, NFR-1 |
| AC-3 | Unit tests prove `gd-tools addons status` detects matching/outdated/missing/unparseable versions (`--check` exits `1` when stale) and `gd-tools addons update` updates addons via `init.py` helpers while `--dry-run` makes zero filesystem writes. | FR-3 |
| AC-4 | Unit tests validate SARIF 2.1.0 structure (schema URI, version, driver name/version, rules, result locations, severity mapping, empty results) for both `lint --report-format sarif` and `check --report-format sarif`. | FR-4, NFR-2 |
| AC-5 | Unit tests verify root `--json` envelopes for `check`, `doctor --fix`, `addons status`, and `addons update` return valid single-line JSON on stdout with structured `data` and `errors`. | FR-4 |
| AC-6 | `README.md` and `docs/USER_GUIDE.md` document the new commands, flags, exit codes, and SARIF workflow. | FR-5 |

## Edge Cases

- All three stages skipped (`--skip-format --skip-lint --skip-test`): exit `2` with actionable usage error.
- `gd-tools check --fail-fast`: stops before running subsequent stages once an earlier stage fails, while still reporting skipped/not-run stages in summary and `--json` payload.
- `gd-tools doctor --fix` run outside a Godot project (`project.godot` missing): returns clean critical error without crashing or creating files outside a project.
- `gd-tools addons status|update` when an addon version file is newer than the installed CLI: treat as compatible / do not downgrade unless explicitly forced (none forced by default).
- `gd-tools check --report-format sarif` with lint issues and failing tests/format: emits valid SARIF on stdout (for lint issues; format issues may also be represented as SARIF results with rule IDs) and keeps non-SARIF chatter off stdout.

## Dependencies

- **Tracks:** `20261214-cli-discovery-config-bugs` (merged, PR #57)
- **External:** none (no new Python runtime dependencies)

## Open Questions & Assumptions

- **Assumption:** `gd-tools check` invokes existing Python runner functions (`run_format`, `run_lint`, native test runner) directly in-process rather than spawning nested `gd-tools` subprocesses, keeping execution fast and JSON payloads structured.
- **Assumption:** `gd-tools addons update` updates all managed addons (`gd-tools-coverage`, `gd-tools-test`, `gd-tools-editor`) when missing or outdated, and preserves existing `.backups/` safety inside `init.py`.
- **Assumption:** `gd-tools check --report-format json` emits the aggregated check payload on stdout even without root `--json`, matching `lint --report-format json` conventions, while root `--json` wraps it in the universal envelope.

## References

- `conductor/roadmap.md` (`RM-9`)
- `src/gd_tools/doctor.py`
- `src/gd_tools/commands/doctor.py`
- `src/gd_tools/commands/lint.py`
- `src/gd_tools/lint_runner.py`
- `src/gd_tools/init.py` (read-only reuse)
- `src/gd_tools/json_envelope.py`
