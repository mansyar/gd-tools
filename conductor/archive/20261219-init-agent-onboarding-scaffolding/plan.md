# Add agent onboarding scaffolding (AGENTS.md snippet and bundled gd-tools skill) in gd-tools init — Implementation Plan

> **Branch:** `feat/20261219-init-agent-onboarding-scaffolding`
> **Base:** `main` @ `d5dd0f3dfc35623f307c6b00f9e9a13dbf31b78f`
>
> Phase states are `pending`, `in_progress`, `verified`, `failed`, or `blocked`.
> Only the primary agent writes this file. Phase subagents report results and the
> primary records them.

## Phase 1: Bundled Skill Asset and `agent_scaffolding.py`

- **Goal:** Ship the bundled `gd-tools` `SKILL.md` asset via package data and implement idempotent `AGENTS.md` + skill scaffolding helpers with full unit coverage.
- **Depends on:** none
- **Covers:** FR-1, FR-2, NFR-1, NFR-2, AC-1, AC-2, AC-3
- **Touches:** `src/gd_tools/assets/__init__.py`, `src/gd_tools/assets/agent_skill/SKILL.md`, `src/gd_tools/agent_scaffolding.py`, `pyproject.toml`, `tests/unit/test_agent_scaffolding.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit -q`
- **Status:** verified
**Result:** verified
**Checkpoint:** 512f6aa7
**Evidence:** conductor/tracks/20261219-init-agent-onboarding-scaffolding/verification/phase-1.md

- [x] **P1.T1: Add bundled `gd-tools` skill asset and package data** — covers: FR-1, AC-1
  - [x] **P1.T1.1: Create `src/gd_tools/assets/agent_skill/SKILL.md` documenting CLI commands, `--json` envelope, `--compact`, and exit codes**
  - [x] **P1.T1.2: Declare `gd_tools.assets` package data in `pyproject.toml`**
- [x] **P1.T2: Implement `src/gd_tools/agent_scaffolding.py`** — covers: FR-2, NFR-1, NFR-2, AC-2, AC-3
  - [x] **P1.T2.1: Write failing unit tests for `AGENTS.md` create/append/update/idempotency/malformed markers and skill deployment/traversal guard**
  - [x] **P1.T2.2: Implement `upsert_agents_md()`, `install_agent_skill()`, and `scaffold_agent_onboarding()` with UTF-8 writes and backup-safe updates**

## Phase 2: `gd-tools init` Wiring, Integration Tests, and Docs

- **Goal:** Integrate default-on agent onboarding scaffolding (with `--no-agent-setup` and `--skill-dir`) into `gd-tools init`, expose `--json` fields, and update docs.
- **Depends on:** Phase 1
- **Covers:** FR-3, FR-4, AC-4, AC-5
- **Touches:** `src/gd_tools/init.py`, `src/gd_tools/commands/init.py`, `tests/unit/test_init*.py`, `tests/integration/test_init*.py`, `tests/unit/test_cli_json_payloads.py`, `README.md`, `docs/USER_GUIDE.md`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit tests/integration -q`
- **Status:** verified
**Result:** verified
**Checkpoint:** 192cc9a4
**Evidence:** conductor/tracks/20261219-init-agent-onboarding-scaffolding/verification/phase-2.md

- [x] **P2.T1: Wire scaffolding flags and `--json` payload into `init`** — covers: FR-3, AC-4
  - [x] **P2.T1.1: Add `agent_setup: bool = True` and `skill_dir: str = ".agents/skills/gd-tools"` to `run_init()` and return summary paths**
  - [x] **P2.T1.2: Add `--no-agent-setup` and `--skill-dir` options in `commands/init.py` and populate `agent_setup`, `agents_md`, and `skill_path` in `--json` payload**
- [x] **P2.T2: Add integration tests and update docs** — covers: FR-3, FR-4, AC-4, AC-5
  - [x] **P2.T2.1: Update/add `init` unit and integration tests for default-on, `--no-agent-setup`, custom `--skill-dir`, and idempotency**
  - [x] **P2.T2.2: Document agent onboarding scaffolding in `README.md` and `docs/USER_GUIDE.md`**

## Phase R1: Review Fixes

- **Goal:** Resolve review findings F1, F2, F3, F4 from `review.md` round 1.
- **Depends on:** Phase 2
- **Covers:** F1, F2, F3, F4
- **Touches:** `src/gd_tools/agent_scaffolding.py`, `src/gd_tools/commands/init.py`, `src/gd_tools/json_envelope.py` (only if a warning-capture helper is needed and none exists), `tests/unit/test_agent_scaffolding.py`, `tests/unit/test_init*.py`, `tests/integration/test_init*.py`, `tests/unit/test_cli_json_payloads.py`, `README.md`, `docs/USER_GUIDE.md`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit tests/integration -q`
- **Status:** verified
**Result:** verified
**Checkpoint:** fff3748a
**Evidence:** conductor/tracks/20261219-init-agent-onboarding-scaffolding/verification/phase-R1.md

- [x] **R1.T1: Resolve F1 (final-component symlink containment)** — covers: F1
- [x] **R1.T2: Resolve F2 (IO/decode exit-2 wrapping + preflight)** — covers: F2
- [x] **R1.T3: Resolve F3 (backup warning) and F4 (docs qualification)** — covers: F3, F4
