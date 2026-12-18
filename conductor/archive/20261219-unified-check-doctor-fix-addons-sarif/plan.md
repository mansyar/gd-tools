# Add unified check command, doctor --fix, addons update, and JSON/SARIF parity — Implementation Plan

> **Branch:** `feat/20261219-unified-check-doctor-fix-addons-sarif`
> **Base:** `main` @ `d5dd0f3dfc35623f307c6b00f9e9a13dbf31b78f`
>
> Phase states are `pending`, `in_progress`, `verified`, `failed`, or `blocked`.
> Only the primary agent writes this file. Phase subagents report results and the
> primary records them.

## Phase 1: SARIF 2.1.0 Formatter and Lint Parity

- **Goal:** Add a shared SARIF 2.1.0 serializer and wire `--report-format sarif` into `gd-tools lint`.
- **Depends on:** none
- **Covers:** FR-4, NFR-1, NFR-2, AC-4
- **Touches:** `src/gd_tools/sarif.py`, `src/gd_tools/lint_runner.py`, `src/gd_tools/commands/lint.py`, `tests/unit/test_sarif.py`, `tests/unit/test_lint_runner.py`, `tests/unit/test_cli_json_payloads.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit -q`
- **Status:** verified
- **Result:** `format_sarif_report()` in `src/gd_tools/sarif.py` (valid SARIF 2.1.0, POSIX URIs, empty `results: []`) and `format_lint_sarif()` wired to `lint --report-format sarif`; defaults and root `--json` unchanged. Delegate range `55e5d365..ebe550e1` kept as fallback (no local reset per tower mandate).
- **Checkpoint:** `ebe550e1`
- **Evidence:** `conductor/tracks/20261219-unified-check-doctor-fix-addons-sarif/verification/phase-1.md`

- [x] **P1.T1: Add shared SARIF 2.1.0 builder** — covers: FR-4, NFR-2
  - [x] **P1.T1.1: Write failing unit tests for SARIF schema, rules, locations, severities, and empty results**
  - [x] **P1.T1.2: Implement `src/gd_tools/sarif.py` with lint and check-format result conversion**
- [x] **P1.T2: Wire `--report-format sarif` into `lint_runner` and `commands/lint.py`** — covers: FR-4, NFR-1, AC-4
  - [x] **P1.T2.1: Add `format_lint_sarif()` helper and CLI choice `"sarif"`**
  - [x] **P1.T2.2: Verify default text/json/github-actions behavior is unchanged and root `--json` payload stays valid**

## Phase 2: `doctor --fix` and `addons status|update`

- **Goal:** Add safe idempotent `doctor --fix` remediation and the `gd-tools addons` command group reusing `init.py` installers without editing `init.py`.
- **Depends on:** Phase 1
- **Covers:** FR-2, FR-3, FR-4, NFR-1, AC-2, AC-3, AC-5
- **Touches:** `src/gd_tools/doctor.py`, `src/gd_tools/commands/doctor.py`, `src/gd_tools/addons_manager.py`, `src/gd_tools/commands/addons.py`, `src/gd_tools/cli.py`, `tests/unit/test_doctor.py`, `tests/unit/test_addons_command.py`, `tests/unit/test_cli_json_payloads.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit tests/integration -q`
- **Status:** verified
- **Result:** `fix_doctor_issues()` + `doctor --fix` (safe, idempotent, tool-owned scaffolding only, before/after reporting) and `gd-tools addons status|update` via `addons_manager.py` (init installers reused read-only; `--check`/`--dry-run`; newer-than-CLI never downgraded). Delegate range `e1417841..169ce7ec` kept as fallback.
- **Checkpoint:** `169ce7ec`
- **Evidence:** `conductor/tracks/20261219-unified-check-doctor-fix-addons-sarif/verification/phase-2.md`

- [x] **P2.T1: Implement safe idempotent `doctor --fix`** — covers: FR-2, NFR-1, AC-2
  - [x] **P2.T1.1: Add `fix_doctor_issues()` mapping fixable checks to existing `init.py` / `config.py` helpers**
  - [x] **P2.T1.2: Wire `--fix` into `commands/doctor.py` with before/after reporting and `--json` payload fields**
- [x] **P2.T2: Implement `gd-tools addons status` and `gd-tools addons update`** — covers: FR-3, FR-4, AC-3, AC-5
  - [x] **P2.T2.1: Add `src/gd_tools/addons_manager.py` inspecting and updating coverage, native test, and editor addons via `init.py`**
  - [x] **P2.T2.2: Add `src/gd_tools/commands/addons.py` with `--check`, `--dry-run`, and root `--json` envelope parity, and register in `cli.py`**

## Phase 3: Unified `gd-tools check` Command and Documentation

- **Goal:** Add `gd-tools check` aggregating format check, lint, and test with `--json` and SARIF parity, then update living docs.
- **Depends on:** Phase 2
- **Covers:** FR-1, FR-4, FR-5, AC-1, AC-4, AC-5, AC-6
- **Touches:** `src/gd_tools/commands/check.py`, `src/gd_tools/cli.py`, `tests/unit/test_check_command.py`, `tests/integration/test_check_cli.py`, `README.md`, `docs/USER_GUIDE.md`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit tests/integration -q`
- **Status:** verified
- **Result:** `gd-tools check` (format -> lint -> test, exit 0/1/2, `--fail-fast`, skip flags, `--report-format text|json|sarif|github-actions`, root `--json` parity) plus README/USER_GUIDE docs for check, doctor --fix, addons, SARIF. Delegate range `73599301..4fd092bf` kept as fallback.
- **Checkpoint:** `36c11620`
- **Evidence:** `conductor/tracks/20261219-unified-check-doctor-fix-addons-sarif/verification/phase-3.md`

- [x] **P3.T1: Implement `gd-tools check` command** — covers: FR-1, FR-4, AC-1, AC-4, AC-5
  - [x] **P3.T1.1: Write failing unit and integration tests for stage orchestration, skip flags, `--fail-fast`, exit codes `0`/`1`/`2`, `--json`, and `--report-format sarif`**
  - [x] **P3.T1.2: Implement `src/gd_tools/commands/check.py` reusing `run_format`, `run_lint`, native test runner, and `sarif.py`, and register in `cli.py`**
- [x] **P3.T2: Document `check`, `doctor --fix`, `addons`, and SARIF** — covers: FR-5, AC-6
  - [x] **P3.T2.1: Update `README.md` command table and examples**
  - [x] **P3.T2.2: Update `docs/USER_GUIDE.md` with flags, exit codes, and CI/SARIF recipes**
