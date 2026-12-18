# Phase 2 Verification — `gd-tools init` Wiring, Integration Tests, and Docs

- **Track:** `20261219-init-agent-onboarding-scaffolding` — Add agent
  onboarding scaffolding in gd-tools init
- **Phase:** 2 — `gd-tools init` Wiring, Integration Tests, and Docs
- **Date:** 2026-12-19
- **Branch:** `feat/20261219-init-agent-onboarding-scaffolding`
- **Base commit:** `ed4a15c88b638ec884a9c89a788cfadc7d562610` (Phase 1
  checkpoint `512f6aa7`)
- **Head commit:** `bd80923d` (code/test/docs commits `26c8aacc` +
  `bd80923d`; this evidence file is committed on top)
- **Result:** verified

## Commands

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| static + unit + integration | `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit tests/integration -q` | 0 | Ruff: all checks passed. Black: 221 files would be left unchanged. Pytest: 2411 passed, 3 skipped; total coverage 94.63% (gate 80%) |
| unit + integration (targeted) | `pytest tests/unit/test_init.py tests/unit/test_cli_json_payloads.py tests/integration/test_init_integration.py -q --no-cov` | 0 | 107 passed |
| unit (targeted CLI init) | `pytest tests/unit/test_cli.py::test_cli_init_calls_run_init tests/unit/test_cli.py::test_cli_init_passes_non_interactive_flag tests/unit/test_cli.py::test_cli_init_exits_zero_on_success tests/unit/test_cli.py::test_cli_init_gdtools_error_exit_code -q --no-cov` | 0 | 4 passed |
| format | `black src/gd_tools/init.py tests/unit/test_init.py tests/integration/test_init_integration.py` | 0 | 3 files reformatted (formatting only; files were `black --check`-clean before this phase's edits) |

The phase verification command was run as one chained foreground command
and exited `0`. On this Windows PowerShell host the POSIX `CI=true`
prefix cannot be written inline, so the environment was set first
(`$env:CI='true'`) and the identical ruff/black/pytest chain was run —
same environment variable, same commands, same order (same host-syntax
approach as Phase 1).

## Acceptance criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| FR-3 | Wire agent scaffolding into `run_init()` and `commands/init.py` (default **on**), with `--no-agent-setup` to skip and `--skill-dir` (default `.agents/skills/gd-tools`) to override; expose `agent_setup`, `agents_md`, `skill_path` in the `init` `--json` payload | `run_init(...)` gains `agent_setup: bool = True` / `skill_dir` and returns `{"agents_md": Path \| None, "skill_path": Path \| None}`; `commands/init.py` adds both options and relativizes returned paths to project-relative POSIX strings (`null` when skipped). Covered by `test_run_init_scaffolds_agent_onboarding_by_default`, `test_run_init_agent_setup_false_skips_scaffolding`, `test_init_json_payload*`, and the integration CLI payload tests | verified |
| FR-4 | Document agent onboarding scaffolding for users | `README.md` (Quick Start paragraph, CLI summary table) and `docs/USER_GUIDE.md` (§1.3 step list, §3.2 usage/flags/examples, new "Agent Onboarding Scaffolding" subsection): managed `<!-- gd-tools:start/end -->` block, default skill location, `--skill-dir` override, `--no-agent-setup`, `--json` fields, malformed-block/traversal exit 2, and skill backup at `<skill_dir>/.backups/SKILL.md.bak` | verified |
| AC-4 | `init` unit/integration tests cover default-on scaffolding, `--no-agent-setup`, custom `--skill-dir`, and idempotency, with Godot-version gating intact | `tests/unit/test_init.py` (mocked + real scaffolding, skip, custom dir, ConfigError exit 2 before deploying, Godot-gating-blocks-scaffolding tests), `tests/integration/test_init_integration.py` (real end-to-end default/skip/custom/idempotent/traversal plus real CLI `--json` payloads and exit 2), `tests/unit/test_cli_json_payloads.py` (payload shape for default/skip/custom/invalid) | verified |
| AC-5 | Docs updated (README + user guide) describing the scaffolding behavior | See FR-4 evidence above; edits confined to the init sections of both files | verified |

## Evidence paths

- `src/gd_tools/init.py` (`run_init` wiring, summary action line, return value)
- `src/gd_tools/commands/init.py` (`--no-agent-setup`, `--skill-dir`, `--json` payload)
- `tests/unit/test_init.py` (updated full-flow mock test + scaffolding section)
- `tests/unit/test_cli_json_payloads.py` (`test_init_json_payload*`)
- `tests/unit/test_cli.py` (`test_cli_init_passes_non_interactive_flag` — see Deviations)
- `tests/integration/test_init_integration.py` (scaffolding + CLI payload integration tests)
- `README.md`, `docs/USER_GUIDE.md`
- This report:
  `conductor/tracks/20261219-init-agent-onboarding-scaffolding/verification/phase-2.md`

## Deviations

- **`tests/unit/test_cli.py` (outside `Touches`):** updated one assertion
  in `test_cli_init_passes_non_interactive_flag` from
  `assert_called_once_with(non_interactive=True)` to the new explicit
  call `run_init(non_interactive=True, agent_setup=True,
  skill_dir=".agents/skills/gd-tools")`. This is the smallest necessary
  change because the command now passes the new options explicitly; no
  other outside-`Touches` files were modified.
- **Verification invocation (host syntax only):** `CI=true` was applied
  via `$env:CI='true'` in PowerShell before the identical chained
  command (see Commands). No files were changed for this.

## Notes

- **Return contract:** `run_init()` returns
  `{"agents_md": Path | None, "skill_path": Path | None}` — absolute
  scaffold paths when enabled, `None` values when `agent_setup=False`.
  Existing callers that ignore the return keep working (the doctor and
  verbosity integration tests call `run_init(non_interactive=True)`
  unchanged). The CLI layer converts these to project-relative POSIX
  strings for `--json`, falling back to values derived from the CLI
  options when a mocked `run_init` returns synthetic paths.
- **Ordering:** scaffolding runs immediately after Godot-version
  detection and before any addon/config deployment, so Godot gating is
  unchanged and an invalid `--skill-dir` (or malformed `AGENTS.md`
  block) aborts `init` with exit 2 before anything else is written.
  The summary gains one action line when scaffolding runs:
  "Set up agent onboarding scaffolding (AGENTS.md and gd-tools skill)".
- **Error surface:** invalid `--skill-dir` raises Phase 1's
  `ConfigError` (exit 2), which `commands/init.py` already maps via
  `capture_error` + `ctx.exit(e.exit_code)` — not swallowed. Covered by
  unit, integration, and `--json` envelope tests.
- **Idempotency:** re-running `init` leaves `AGENTS.md` and `SKILL.md`
  byte-identical (asserted in unit and integration tests). A customized
  `SKILL.md` backup goes to `<skill_dir>/.backups/SKILL.md.bak` per the
  Phase 1 deviation.
- **Coverage:** `src/gd_tools/commands/init.py` 89% (uncovered: the
  `find_project_root` failure fallback and str-path branch in
  `_relative_posix`), `src/gd_tools/init.py` 99%,
  `src/gd_tools/agent_scaffolding.py` 97% in the full run.
- No `plan.md`/`spec.md`/conductor state files were edited; the only
  writes outside `Touches` are the `test_cli.py` assertion above and
  this evidence file.

## Primary verification

- Command: `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_init.py tests/unit/test_cli_json_payloads.py tests/integration/test_init_integration.py -q`
  (run by the primary agent on squashed checkpoint `192cc9a4`; full
  unit+integration run by the phase subagent on the pre-squash tree,
  2411 passed / 3 skipped, exit 0)
- Exit code: 0 (ruff no issues; 107 targeted tests passed)
- Result: pass. Reported deviation (`tests/unit/test_cli.py` mock assertion)
  accepted as smallest necessary change; phase_guard `ok: true`.
