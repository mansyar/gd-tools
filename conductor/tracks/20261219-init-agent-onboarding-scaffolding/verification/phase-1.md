# Phase 1 Verification — Bundled Skill Asset and `agent_scaffolding.py`

- **Track:** `20261219-init-agent-onboarding-scaffolding` — Add agent
  onboarding scaffolding (AGENTS.md snippet and bundled gd-tools skill) in
  gd-tools init
- **Phase:** 1 — Bundled Skill Asset and `agent_scaffolding.py`
- **Date:** 2026-12-19
- **Branch:** `feat/20261219-init-agent-onboarding-scaffolding`
- **Base commit:** `b75863fe`
- **Head commit:** `f813a237` (code commits `2c869fc5` + `f813a237`; this
  evidence file is committed on top)
- **Result:** verified

## Commands

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | 0 | All checks passed |
| static | `black --check src/ tests/` | 0 | 221 files would be left unchanged |
| unit | `CI=true pytest tests/unit -q` | 0 | 2253 passed, 3 skipped; total coverage 94.12% (gate 80%) |
| unit (targeted, pre-implementation) | `pytest tests/unit/test_agent_scaffolding.py -q --no-cov` | 2 | TDD red run: `ModuleNotFoundError: gd_tools.agent_scaffolding` (expected before implementation) |
| unit (targeted, post-implementation) | `pytest tests/unit/test_agent_scaffolding.py -q --no-cov` | 0 | 34 passed |

The phase verification command
(`ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit -q`)
was run as one chained foreground command and exited `0`. On this Windows
PowerShell host the POSIX `CI=true` prefix cannot be written inline, so the
environment was set first (`$env:CI='true'`) and the identical ruff/black/pytest
chain was run — same environment variable, same commands, same order.

## Acceptance criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| FR-1 | Bundle `SKILL.md` as package data documenting commands, `--json` envelope, `--compact`, exit codes 0/1/2 | `src/gd_tools/assets/agent_skill/SKILL.md`; `test_bundled_skill_*`, `test_pyproject_declares_agent_skill_package_data` in `tests/unit/test_agent_scaffolding.py` | verified |
| FR-2 | Idempotent marker-delimited `AGENTS.md` upsert (create/append/replace, malformed refused) | `upsert_agents_md()` in `src/gd_tools/agent_scaffolding.py`; create/append/update/idempotency/malformed tests | verified |
| NFR-1 | Explicit UTF-8 writes, preserve line endings/content outside block | `newline=""` UTF-8 reads/writes; CRLF-preservation and UTF-8 prose tests | verified |
| NFR-2 | Reject skill-dir paths escaping the project root (exit 2) | `resolve_skill_dir()` containment check; traversal parametrize tests assert `ConfigError.exit_code == 2` | verified |
| AC-1 | Package-data test: asset exists, declared in `pyproject.toml`, documents `--json`/`--compact`/exit codes | Frontmatter, envelope-field, exit-code, and pyproject package-data tests (`gd_tools.assets` → `agent_skill/SKILL.md`) | verified |
| AC-2 | Unit tests: creation, append-without-markers, update-with-markers, idempotent second run, preserved user content, malformed refusal | Upsert tests incl. 5 malformed-marker parametrizations (file untouched) | verified |
| AC-3 | Unit tests: default `.agents/skills/gd-tools/SKILL.md`, custom dir, idempotent re-run, traversal rejection | Skill deployment tests (helper-level `--skill-dir` param; CLI wiring is Phase 2) | verified |

## Evidence paths

- `src/gd_tools/assets/agent_skill/SKILL.md`
- `src/gd_tools/assets/__init__.py`
- `src/gd_tools/agent_scaffolding.py`
- `pyproject.toml` (`gd_tools.assets` package-data entry)
- `tests/unit/test_agent_scaffolding.py` (34 tests)
- This report:
  `conductor/tracks/20261219-init-agent-onboarding-scaffolding/verification/phase-1.md`

## API for Phase 2

- `upsert_agents_md(project_root, snippet=None) -> Path` — creates,
  appends (blank-line separator), or replaces inside
  `<!-- gd-tools:start -->` / `<!-- gd-tools:end -->`; raises
  `ConfigError` on malformed markers, leaving the file untouched.
- `install_agent_skill(project_root, skill_dir=DEFAULT_SKILL_DIR) -> Path`
  — deploys bundled `SKILL.md`; identical re-runs are no-ops; a customized
  existing file is backed up first.
- `resolve_skill_dir(project_root, skill_dir) -> Path` — resolution +
  containment validation (rejects empty, project-root itself, absolute
  outside, and `..` escapes) with `ConfigError` (exit 2).
- `scaffold_agent_onboarding(project_root, skill_dir=..., snippet=None)
  -> {"agents_md": Path, "skill_path": Path}` — validates the skill dir
  before writing anything, then performs both steps. Keys match Phase 2's
  planned `--json` payload names.

## Deviations

- **Error type:** `src/gd_tools/errors.py` defines no `InitError`; the
  helpers raise `ConfigError` (inherited `exit_code == 2` from
  `GdToolsError`) for malformed markers and skill-dir traversal, which
  Phase 2 can map directly to exit 2 via `exit_code_from_exception`. No
  new exception type was added (outside this phase's `Touches`).
- **Backup location:** a customized `SKILL.md` is backed up to
  `<skill_dir>/.backups/SKILL.md.bak`, following `init.py`'s existing
  per-directory `.backups/` convention for addon files, instead of
  `.gd-tools/backups/`.
- **Root-as-skill-dir:** `resolve_skill_dir` also rejects `.` / any path
  resolving to the project root itself (no skill subdirectory), in
  addition to the spec's empty/escaping cases.
- **Verification invocation (host syntax only):** `CI=true` was applied
  via `$env:CI='true'` in PowerShell before the identical chained command
  (see Commands). No files were changed for this.

## Notes

- `SKILL.md` content was verified against `src/gd_tools/json_envelope.py`
  (envelope fields `schema_version: 1`, `command`, `ok`, `exit_code`,
  `data`, `warnings`, `errors`), `src/gd_tools/errors.py` (exit codes
  0/1/2), `src/gd_tools/cli.py` (registered
  commands and root flags), and `commands/test.py` / `commands/coverage.py`
  (`--compact` is a `test` and `coverage show` option, not a root flag).
- `agent_scaffolding.py` line coverage in the full unit run: 97%.
- No files outside the phase `Touches` were modified, apart from this
  evidence file.

## Primary verification

- Command: `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_agent_scaffolding.py -q`
  (run by the primary agent on squashed checkpoint `512f6aa7`; full
  `tests/unit` suite run by the phase subagent on the pre-squash tree,
  2253 passed / 3 skipped, exit 0)
- Exit code: 0 (ruff no issues; black 221 files unchanged; 34 passed)
- Result: pass. Touches boundary clean (phase_guard `ok: true`, no state/secret violations).
