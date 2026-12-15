# Add universal --json CLI envelope, strict stdout/stderr hygiene, and compact agent failure & uncovered-coverage output — Implementation Plan

> **Branch:** `feat/20261215-universal-json-envelope-agent-output`
> **Base:** `main` @ `71f67f7c904b3dbffae4c917b641c22f3adbb6eb`
>
> Phase states are `pending`, `in_progress`, `verified`, `failed`, or `blocked`.
> Only the primary agent writes this file. Phase subagents report results and the
> primary records them.

## Phase 1: Root `--json` Envelope & Stdout/Stderr Hygiene

- **Goal:** Implement the root `--json` CLI option, structured JSON envelope builder/emitter, error capture, and strict stdout/stderr hygiene across shared output/runner/update helpers.
- **Depends on:** none
- **Covers:** FR-1, FR-2, FR-5, NFR-1, NFR-2
- **Touches:** `src/gd_tools/cli.py`, `src/gd_tools/output.py`, `src/gd_tools/update_check.py`, `src/gd_tools/addon_check.py`, `src/gd_tools/errors.py`, `src/gd_tools/json_envelope.py`, `tests/unit/**`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/ -k "cli or output or json or update_check" --no-cov`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** 3a025e30
- **Evidence:** conductor/tracks/20261215-universal-json-envelope-agent-output/verification/phase-1.md

- [x] **P1.T1: Create the JSON envelope model (`schema_version`, `command`, `ok`, `exit_code`, `data`, `warnings`, `errors`) and root `--json` flag in `cli.py`** - covers: FR-1, FR-5
- [x] **P1.T2: Enforce stdout/stderr hygiene when `--json` is enabled across `output.py`, `cli.py`, `update_check.py`, `addon_check.py`, and runners** - covers: FR-2, NFR-2
- [x] **P1.T3: Add unit tests validating JSON envelope structure, error envelopes, `--help` pass-through, and zero stdout pollution** - covers: AC-1, AC-2

## Phase 2: Subcommand `--json` Payloads Across the CLI Surface

- **Goal:** Wire every `gd-tools` subcommand (`test`, `coverage`, `lint`, `format`, `doctor`, `init`, `clean`, `config`, `install-hooks`, `migrate`, `version`) to emit structured `data` inside the universal `--json` envelope without altering default human output.
- **Depends on:** Phase 1
- **Covers:** FR-1, FR-3, FR-5, NFR-1, AC-1, AC-2
- **Touches:** `src/gd_tools/commands/**`, `src/gd_tools/doctor.py`, `src/gd_tools/lint_runner.py`, `src/gd_tools/format_runner.py`, `src/gd_tools/clean.py`, `src/gd_tools/init.py`, `src/gd_tools/native_test/command.py`, `src/gd_tools/coverage/reporter.py`, `tests/unit/**`, `tests/integration/**`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/ --no-cov`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** 37c06a20
- **Evidence:** conductor/tracks/20261215-universal-json-envelope-agent-output/verification/phase-2.md

- [x] **P2.T1: Wire `doctor`, `lint`, `format`, `config`, `version`, `init`, `clean`, `install-hooks`, and `migrate` commands to populate `--json` envelope payloads** — covers: FR-3, FR-5
- [x] **P2.T2: Wire `test` and `coverage` subcommands (`plan`, `report`, `run`, `diff`, `save-baseline`) to populate `--json` envelope payloads cleanly** — covers: FR-3, NFR-1
- [x] **P2.T3: Add comprehensive CLI tests parsing `json.loads(stdout)` on success and failure for every subcommand** — covers: AC-1, AC-2

## Phase 3: Compact Failure Output, Uncovered Range Summaries & Full Verification

- **Goal:** Implement compact agent failure formatting and collapsed uncovered-line/branch range reporting for JSON payloads and compact terminal output, sync docs, and pass full verification.
- **Depends on:** Phase 2
- **Covers:** FR-4, NFR-1, NFR-3, AC-3, AC-4
- **Touches:** `src/gd_tools/test_results.py`, `src/gd_tools/coverage/**`, `src/gd_tools/commands/test.py`, `src/gd_tools/commands/coverage.py`, `src/gd_tools/output.py`, `tests/unit/**`, `tests/integration/**`, `docs/**`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** 3859d4d3
- **Evidence:** conductor/tracks/20261215-universal-json-envelope-agent-output/verification/phase-3.md

- [x] **P3.T1: Implement compact test-failure formatter and uncovered-line/branch range coalescing (`12-15, 22 [branch 28]`) for JSON `data` and `--compact` terminal mode** — covers: FR-4
- [x] **P3.T2: Add regression unit/integration tests for compact failures, uncovered ranges, and unchanged default output** — covers: AC-3, NFR-1
- [x] **P3.T3: Update CLI reference docs for `--json` / compact flags and run full static, unit, integration, and E2E verification** — covers: NFR-3, AC-4

## Phase R1: Review Fixes

- **Goal:** Resolve review findings F1, F2, F3, F4, F5, F6, F7.
- **Depends on:** Phase 3
- **Covers:** F1, F2, F3, F4, F5, F6, F7
- **Touches:** `src/gd_tools/cli.py`, `src/gd_tools/json_envelope.py`, `src/gd_tools/commands/**`, `src/gd_tools/native_test/command.py`, `src/gd_tools/coverage/reporter.py`, `tests/unit/**`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest`
- **Status:** verified
- **Result:** verified
- **Checkpoint:** 42bab157
- **Evidence:** conductor/tracks/20261215-universal-json-envelope-agent-output/verification/phase-R1.md

- [x] **R1.T1: Resolve F1 and F5 - root pre-body `--json` parse errors emit envelopes and `--help` handling matches supported help flags** - covers: F1, F5
- [x] **R1.T2: Resolve F2 - preserve executed test results and coverage threshold/uncovered details on `test --coverage --min` failure** - covers: F2
- [x] **R1.T3: Resolve F3 - preserve structured error code/message/hint from subcommands in the JSON envelope** - covers: F3
- [x] **R1.T4: Resolve F4 - set `data.status` to `error` on `coverage show`/`coverage run` failure paths** - covers: F4
- [x] **R1.T5: Resolve F6 - keep uncovered branch entries aligned when branch types are missing** - covers: F6
- [x] **R1.T6: Resolve F7 - use list-typed diffs and assert `data["diffs"]` in the format JSON test** - covers: F7
