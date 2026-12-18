# Add agent onboarding scaffolding (AGENTS.md snippet and bundled gd-tools skill) in gd-tools init — Specification

> Requirements are stable. Once an `FR`, `NFR`, or `AC` ID is approved, do not
> renumber it. If a requirement is removed, mark it `Withdrawn` instead of
> deleting it.

## Overview

This track adds agent onboarding scaffolding to `gd-tools init`: a bundled `gd-tools` skill (`SKILL.md`) packaged inside `gd-tools-cli` and deployed to `.agents/skills/gd-tools/` (customizable via `--skill-dir`), plus an idempotent, marker-delimited `AGENTS.md` snippet teaching coding agents how to run `gd-tools --json`, read compact failures/uncovered coverage, and follow project exit codes. Scaffolding is on by default with `--no-agent-setup` opt-out.

## Problem / Motivation

PR #69 shipped universal `--json` envelopes and compact failure/uncovered-coverage output, but newly initialized Godot projects give coding agents no instructions or skill describing these conventions. Without scaffolding, agents fall back to raw Godot invocations or fragile text parsing instead of `gd-tools --json`.

## Goals & Success Metrics

- **Goal:** Give every newly initialized Godot project immediate, accurate coding-agent instructions and a bundled `gd-tools` skill without clobbering user prose.
- **Metric:** Running `gd-tools init` twice is completely idempotent (zero duplicate sections, preserved user text outside markers), `--no-agent-setup` skips agent files cleanly, and unit/integration tests pass with line coverage >= 80% and branch coverage >= 70%.

## Scope

### In Scope

- Bundled skill asset at `src/gd_tools/assets/agent_skill/SKILL.md`, included in wheel/sdist via `[tool.setuptools.package-data]` in `pyproject.toml`.
- `src/gd_tools/agent_scaffolding.py` providing:
  - Marker-delimited `AGENTS.md` upsert (`<!-- gd-tools:start -->` / `<!-- gd-tools:end -->`) that creates `AGENTS.md` if absent, updates only the managed block if present, appends cleanly if the file exists without markers, and preserves all surrounding user content verbatim.
  - Bundled skill installer deploying `SKILL.md` to `<skill_dir>/SKILL.md` (default `.agents/skills/gd-tools`), idempotent with backup protection if an existing unmanaged file differs.
- `gd-tools init` integration: default-on scaffolding with `--no-agent-setup` and `--skill-dir <path>` flags, summary output lines, and root `--json` payload fields (`agents_md`, `skill_path`, `agent_setup`).
- Documentation updates in `README.md` and `docs/USER_GUIDE.md`.

### Out of Scope

- Adding an MCP server (`RM-23`).
- Editing `conductor/**` or injecting Conductor instructions into target user projects' `AGENTS.md`.
- Changing `gd-tools doctor`, `gd-tools lint`, or `gd-tools coverage` behavior (`RM-9`, `RM-13`).
- Writing `SKILL.md` files into multiple agent directories simultaneously by default (single `--skill-dir`, defaulting to `.agents/skills/gd-tools`).

## Functional Requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-1 | Bundle `src/gd_tools/assets/agent_skill/SKILL.md` as package data in `pyproject.toml` accurately documenting `gd-tools` CLI commands, root `--json` envelope (`schema_version: 1`, `ok`, `exit_code`, `data`, `warnings`, `errors`), compact output (`--compact`), and exit codes (`0`, `1`, `2`). | must |
| FR-2 | Implement idempotent `AGENTS.md` managed-block upsert (`<!-- gd-tools:start -->` ... `<!-- gd-tools:end -->`) in `src/gd_tools/agent_scaffolding.py`: creates `AGENTS.md` if missing, appends if markers are absent, replaces only inside markers if present, and rejects malformed/unclosed marker pairs cleanly without corrupting user text. | must |
| FR-3 | Wire agent scaffolding into `run_init()` and `commands/init.py` (default **on**), adding `--no-agent-setup` to skip scaffolding and `--skill-dir` (default `.agents/skills/gd-tools`) to override the skill destination. Expose `agent_setup`, `agents_md`, and `skill_path` in `init`'s `--json` data payload. | must |
| FR-4 | Document agent onboarding scaffolding, `--no-agent-setup`, and `--skill-dir` in `README.md` and `docs/USER_GUIDE.md`. | should |

## Non-Functional Requirements

| ID | Requirement |
| --- | --- |
| NFR-1 | All file writes use explicit UTF-8 encoding and preserve existing line endings/content outside the managed block. |
| NFR-2 | Reject `--skill-dir` paths that escape the project root with an actionable exit-2 `ConfigError` / `InitError` (prevent path traversal outside `project_root`). |

## Acceptance Criteria

| ID | Criterion | Verifies |
| --- | --- | --- |
| AC-1 | Package-data test confirms `gd_tools/assets/agent_skill/SKILL.md` exists, is declared in `pyproject.toml`, and documents `--json`, `--compact`, and exit codes `0`/`1`/`2`. | FR-1 |
| AC-2 | Unit tests cover `AGENTS.md` creation, append-without-markers, in-place update-with-markers, idempotent second run, preserved user content, and malformed marker refusal. | FR-2, NFR-1 |
| AC-3 | Unit tests cover skill deployment to default `.agents/skills/gd-tools/SKILL.md`, custom `--skill-dir`, idempotent re-run, and path-traversal rejection. | FR-2, FR-3, NFR-2 |
| AC-4 | Unit/integration tests verify `gd-tools init` runs agent scaffolding by default, skips it with `--no-agent-setup`, and emits `agent_setup`, `agents_md`, and `skill_path` in `--json` mode. | FR-3 |
| AC-5 | `README.md` and `docs/USER_GUIDE.md` document the managed `AGENTS.md` block, bundled skill location, and CLI flags. | FR-4 |

## Edge Cases

- Existing `AGENTS.md` contains `<!-- gd-tools:start -->` without `<!-- gd-tools:end -->` (or reversed order): leave the file untouched and raise a clear warning/error rather than truncating user prose.
- Existing `SKILL.md` at destination was customized by the user: do not silently lose user edits — back up to `.gd-tools/backups/` or keep consistent backup semantics before overwriting, or warn clearly.
- `--skill-dir` is empty, absolute outside `project_root`, or contains `..` escaping `project_root`: reject cleanly with exit `2`.
- Running `gd-tools init --non-interactive --no-agent-setup`: no prompts and no `AGENTS.md` or skill directory created.
- Existing `tests/unit/test_init*.py` or `tests/integration/test_init*.py` that mock `run_init` or assert action summaries: update cleanly to match the new default behavior while keeping Godot-version gating intact.

## Dependencies

- **Tracks:** `20261215-universal-json-envelope-agent-output` (merged, PR #69)
- **External:** none (no new Python runtime dependencies)

## Open Questions & Assumptions

- **Assumption:** User confirmed default-on scaffolding with `--no-agent-setup` opt-out and `--skill-dir` defaulting to `.agents/skills/gd-tools`.
- **Assumption:** Existing `AGENTS.md` files without markers receive the managed block appended with a blank line separator.
- **Assumption:** The bundled `SKILL.md` stays concise and tool-agnostic (standard YAML frontmatter `name` and `description` + Markdown instructions) so it works across Codex, OpenCode, Claude Code, and Antigravity.

## References

- `conductor/roadmap.md` (`RM-22`)
- `src/gd_tools/init.py`
- `src/gd_tools/commands/init.py`
- `src/gd_tools/json_envelope.py`
- `pyproject.toml`
