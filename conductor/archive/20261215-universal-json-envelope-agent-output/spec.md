# Add universal --json CLI envelope, strict stdout/stderr hygiene, and compact agent failure & uncovered-coverage output — Specification

> Requirements are stable. Once an `FR`, `NFR`, or `AC` ID is approved, do not
> renumber it. If a requirement is removed, mark it `Withdrawn` instead of
> deleting it.

## Overview

Make `gd-tools` an agent-ready, machine-parseable CLI across every command by adding a universal top-level `--json` flag (`gd-tools --json <subcommand> ...`) emitting a versioned JSON envelope, enforcing strict stdout/stderr stream hygiene when JSON mode is active, and providing compact, high-signal failure and uncovered-line/branch summaries for AI coding agents and CI logs.

## Problem / Motivation

Currently `gd-tools` lacks consistent machine-readable output across its CLI surface:
- Only `test --report-format json` and `coverage diff --report-format json` emit JSON, using ad-hoc top-level payloads with no shared envelope (`schema_version`, `command`, `ok`, `exit_code`, `data`, `warnings`, `errors`). Commands like `lint`, `format`, `doctor`, `coverage run/report/plan`, `clean`, `config`, `init`, `migrate`, `install-hooks`, and `version` cannot produce structured JSON at all.
- Informational banners, Rich spinners/tables, update notices, addon version warnings, and `lint_runner` diagnostics print directly to stdout (`print_warning`, `print_info`, `console.print`), breaking `jq` / JSON parsing whenever they fire.
- Test failures and coverage reports optimize for wide Rich terminal tables rather than token-efficient `file:line` failure summaries and collapsed uncovered-line/branch ranges (`12-15, 22 [branch 28]`).

## Goals & Success Metrics

- **Goal:** Guarantee that `gd-tools --json <subcommand>` emits exactly one valid JSON envelope to stdout on both success and failure (including CLI/preflight/tool errors), while keeping default human output backward-compatible and adding compact failure + uncovered-range views.
- **Metric:** Every public CLI subcommand has unit/integration tests asserting valid single-JSON-object stdout with zero stray banner/warning pollution under `gd-tools --json ...`, plus regression tests for compact failure and uncovered-coverage range formatting.

## Scope

### In Scope

- Root `--json` global flag on `gd_tools.cli:cli` (propagated via CLI context/output mode so `gd-tools --json <subcommand>` works universally without conflicting with existing `--quiet` / `--verbose` / subcommand flags).
- Versioned JSON envelope module (`schema_version: 1`, `command`, `ok`, `exit_code`, `data`, `warnings`, `errors`) and structured error capture for Click/runtime exceptions.
- Strict stdout/stderr hygiene in JSON mode: route warnings/progress/banners to stderr or capture them into envelope `warnings`/`errors`; suppress blocking update checks cleanly when `--json` is enabled; ensure Rich console rendering never leaks non-JSON text onto stdout during JSON runs.
- Structured `data` payloads across all CLI subcommands (`test`, `coverage` subcommands, `lint`, `format`, `doctor`, `init`, `clean`, `config`, `install-hooks`, `migrate`, `version`).
- Compact agent-friendly failure reporting (`--compact` or `--failures-compact` / compact formatter) and collapsed uncovered-line/branch range summaries (`file.gd: 12-15, 22 [branch 28]`), surfaced both in JSON `data` and concise terminal mode.

### Out of Scope

- Adding the new `gd-tools check`, `doctor --fix`, or `addons update` commands (`RM-9`), `init` agent onboarding scaffolding (`RM-22`), or `gd-tools mcp` server (`RM-23`).
- Breaking existing `--report-format json` file/artifact outputs or existing exit-code semantics (`0`/`1`/`2`).

## Functional Requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-1 | Support global `gd-tools --json <command> ...` emitting a single JSON object to stdout (`schema_version`, `command`, `ok`, `exit_code`, `data`, `warnings`, `errors`) for both exit `0` and nonzero (`1`/`2`) outcomes. | must |
| FR-2 | Enforce strict stdout/stderr hygiene in `--json` mode: no Rich progress, update check banners, addon warnings, or plain log text may appear on stdout outside the single JSON envelope; suppress network update checks in `--json` mode. | must |
| FR-3 | Populate typed, documented `data` payloads for all CLI commands (`test`, `coverage`, `lint`, `format`, `doctor`, `init`, `clean`, `config`, `install-hooks`, `migrate`, `version`) without breaking existing `--report-format` or default terminal output. | must |
| FR-4 | Provide compact agent-oriented failure formatting (test/suite name, `file:line` when available, concise failure message, capped snippet) and uncovered-coverage range summaries (coalesced consecutive line ranges + uncovered branch/site lines per file), surfaced in JSON payloads and opt-in compact terminal output. | must |
| FR-5 | Ensure structured error handling in `--json` mode catches `GdToolsError` / `ClickException` / runtime failures cleanly, recording structured `{code, message, hint}` entries in `errors` while preserving exact CLI exit codes (`1` or `2`). | must |

## Non-Functional Requirements

| ID | Requirement |
| --- | --- |
| NFR-1 | Keep default (non-`--json`) human output and existing `--report-format json` / JUnit / LCOV / Cobertura / HTML outputs 100% backward-compatible. |
| NFR-2 | Stdout in `--json` mode must pass `json.loads(stdout)` unconditionally on Windows, Linux, and macOS (UTF-8 clean, no ANSI escape sequences inside stdout JSON). |
| NFR-3 | All new test files declare `pytestmark = pytest.mark.<unit|integration|e2e>` and maintain >= 80% line / >= 70% branch coverage. |

## Acceptance Criteria

| ID | Criterion | Verifies |
| --- | --- | --- |
| AC-1 | Unit/integration tests parse `json.loads(result.stdout)` cleanly across all CLI subcommands for both passing and failing invocations under `--json`, including when update checks or warnings fire. | FR-1, FR-2, FR-3, FR-5, NFR-2 |
| AC-2 | Default (non-`--json`) tests confirm existing Rich tables, verbosity behavior, and `--report-format json` / artifact schemas remain intact. | NFR-1 |
| AC-3 | Compact failure and uncovered-coverage range helper tests verify range coalescing (`[1, 2, 3, 7]` -> `1-3, 7`), uncovered branch line annotations, and token-compact failure formatting in both JSON `data` and terminal compact mode. | FR-4 |
| AC-4 | `ruff check src/ tests/`, `black --check src/ tests/`, and full `CI=true pytest` pass cleanly with coverage >= 80% line / >= 70% branch. | NFR-3 |

## Edge Cases & Failure Modes

- Invoking `gd-tools --json <subcommand> --help`: `--help` still prints readable CLI help text normally before command execution.
- Invoking `gd-tools --json test --coverage --min 95` when threshold fails or tests fail: stdout still emits one valid JSON envelope with failure/coverage details and exits `1` (or `2` on error).
- Errors raised before subcommand body runs (bad `--project` path, mutually exclusive flags, invalid config `gd-tools.toml`) still produce a valid JSON error envelope on stdout when `--json` was passed.
- Empty uncovered lines (100% covered file) or zero files produce empty `uncovered` summaries without crashing or fabricating ranges.

## Dependencies

- `20261214-coverage-accuracy-report-fixes` (`RM-3`, complete and merged on `main`).

## Open Questions & Assumptions

- Assumption: Global `--json` is placed on the root `cli` group (`gd-tools --json ...`) and optionally exposed consistently if needed without breaking subcommands that accept `--report-format json` (when `--json` is set, `--json` governs stdout while `--report-format` / `--output` artifact generation continues writing files as configured).

## References

- [src/gd_tools/cli.py](../../../src/gd_tools/cli.py)
- [src/gd_tools/output.py](../../../src/gd_tools/output.py)
- [src/gd_tools/test_results.py](../../../src/gd_tools/test_results.py)
- [src/gd_tools/commands/](../../../src/gd_tools/commands/)
