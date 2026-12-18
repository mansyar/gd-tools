# Review: Add agent onboarding scaffolding in gd-tools init

- **Track:** `20261219-init-agent-onboarding-scaffolding`
- **Type:** feature
- **Branch:** `feat/20261219-init-agent-onboarding-scaffolding`
- **Range:** `d5dd0f3dfc35623f307c6b00f9e9a13dbf31b78f..ba33fe19`
- **Date:** 2026-12-19
- **Verdict:** `PASS`

## Summary

The track implements FR-1..FR-4, NFR-1, and AC-1..AC-5 with passing checks, but final-component symlinks can escape the project root (F1), IO/decode failures bypass the exit-2 `ConfigError` contract and can leave AGENTS.md half-scaffolded (F2), and two documentation/UX inconsistencies remain (F3, F4). No Critical or High findings; all four findings go to the Review Fixes phase (R1).

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| lint | `ruff check src/ tests/` | pass | `verification/integrated.md` |
| format | `black --check src/ tests/` | pass | `verification/integrated.md` |
| test | `CI=true pytest tests/unit tests/integration -q` | pass* | `verification/integrated.md` (2410 passed, 3 skipped, coverage 94.63%) |
| typecheck | `echo 'no typecheck configured'` | n/a | Workflow config |

*One pre-existing timing flake (`test_performance_100_files`, untouched by
this track, passes standalone) — see `verification/integrated.md`.

## Requirements

| ID | Implemented by | Verified by | Status |
| --- | --- | --- | --- |
| FR-1 | P1.T1 | `tests/unit/test_agent_scaffolding.py`, bundled `SKILL.md` | covered |
| FR-2 | P1.T2 | `tests/unit/test_agent_scaffolding.py`, integration init tests | covered |
| FR-3 | P2.T1 | `tests/unit/test_init.py`, `tests/unit/test_cli_json_payloads.py`, integration tests | covered |
| FR-4 | P2.T2 | `README.md`, `docs/USER_GUIDE.md` | covered |
| NFR-1 | P1.T2 | `tests/unit/test_agent_scaffolding.py` | covered |
| NFR-2 | P1.T2 + R1 | `tests/unit/test_agent_scaffolding.py` | covered (F1 fixed in R1) |
| AC-1 | P1.T1 | package-data test + `pyproject.toml` | covered |
| AC-2 | P1.T2 | `tests/unit/test_agent_scaffolding.py` | covered |
| AC-3 | P1.T2 | `tests/unit/test_agent_scaffolding.py` | covered |
| AC-4 | P2.T1 | unit/CLI/integration tests | covered |
| AC-5 | P2.T2 | README/USER_GUIDE | covered |

## Findings

### Critical

- <none>

### High

- <none>

### Medium

- **F1 — Final-component symlinks escape the project-root guard**
  - **File:** `src/gd_tools/agent_scaffolding.py:251-259`
  - **What:** `resolve_skill_dir` resolves the skill directory, but `install_agent_skill` never checks the resolved location of the final `SKILL.md` target or the `.backups` directory before `shutil.copy2`, and `upsert_agents_md` writes through an `AGENTS.md` symlink unchecked. A planted symlink to an outside file is followed and overwritten.
  - **Why:** Defeats the NFR-2 containment promise for a tree-supplied symlink: `gd-tools init` in an untrusted/cloned project can destroy an outside file's contents.
  - **Fix:** Before writing, resolve the `AGENTS.md` path, the `SKILL.md` target, and the backups dir and require them inside the resolved project root (SKILL.md inside the resolved target dir); raise `ConfigError` (exit 2) leaving files untouched on escape. Allow symlinks resolving inside the project.
  - **Requirement:** NFR-2
  - **Test gap:** SKILL.md/AGENTS.md symlink-to-outside rejected with exit 2 and outside bytes unchanged; in-project symlinks still work (skip when symlink creation unavailable).

- **F2 — IO/decode failures bypass `ConfigError`(exit 2) and can half-scaffold**
  - **File:** `src/gd_tools/agent_scaffolding.py:287-289`
  - **What:** Non-UTF-8/unreadable `AGENTS.md` raises raw `UnicodeDecodeError`/`OSError`; a `--skill-dir` path existing as a file raises raw `FileExistsError` — after `AGENTS.md` was already written, leaving partial scaffolding. `commands/init.py` catches only `GdToolsError`.
  - **Why:** Configuration problems should be exit 2 with a clean pre-write abort, not tracebacks/generic exit 1.
  - **Fix:** Wrap `OSError`/`UnicodeDecodeError` from the AGENTS.md read/write and skill mkdir/copy in `ConfigError` naming the path; preflight bundled asset and target-dir creatability in `scaffold_agent_onboarding` before `upsert_agents_md`.
  - **Requirement:** FR-2/NFR-1
  - **Test gap:** Non-UTF-8 AGENTS.md → ConfigError exit 2, bytes unchanged; `--skill-dir` existing file → ConfigError, no AGENTS.md created; CLI `--json` surfaces exit_code 2.

### Low

- **F3 — Customized `SKILL.md` backup is silent, unlike addon installers**
  - **File:** `src/gd_tools/agent_scaffolding.py:255-259`
  - **What:** Backup+overwrite emits no warning anywhere; addon installers print a yellow warning naming file and backup path.
  - **Why:** Users who customized the skill may not discover the overwrite or the `.bak`.
  - **Fix:** Warn when the backup is taken, mirroring addon installers (stderr/human + `capture_warning` for `--json` envelope warnings).
  - **Requirement:** FR-2
  - **Test gap:** Assert backup contents and a warning naming the backup in both modes.

- **F4 — Docs promise exit 2 for invalid `--skill-dir` even with `--no-agent-setup`, but it is ignored**
  - **File:** `docs/USER_GUIDE.md:376-380`
  - **What:** `run_init` ignores `skill_dir` when `agent_setup` is false, so `--no-agent-setup --skill-dir ../outside` succeeds; docs state the failure unconditionally.
  - **Why:** Docs/behavior mismatch; users get no signal that `--skill-dir` was disregarded.
  - **Fix:** Qualify docs with "when agent scaffolding runs; ignored with `--no-agent-setup`" (USER_GUIDE and README) — smaller change, matches `run_init` docstring semantics.
  - **Requirement:** FR-3/NFR-2
  - **Test gap:** CLI test pinning `--no-agent-setup` + escaping `--skill-dir` → exit 0, null paths.

## Overrides

- <none>

## Plan compliance

Both phases verified with checkpoints and evidence. Cross-phase diff stays
within the planned `Touches` union except the reported, accepted
`tests/unit/test_cli.py` assertion update. Recorded deviations (ConfigError
as the exit-2 class; `<skill_dir>/.backups/` backup convention) are
documented in the phase evidence.

## Out of scope

- Pre-existing timing flake in `test_performance_100_files` (unrelated to
  this track; passes standalone). Not fixed here.

## Debt

- F1..F4 fixed in Phase R1 (checkpoint `fff3748a`); delta re-review round 2: **PASS**, no new findings.

## Doc sync

`none` — docs were updated during Phase 2 and reconciled during Phase R1
(F4); spec, `product.md`, `tech-stack.md`, and `product-guidelines.md`
remain accurate, so no post-review doc changes were needed.

## History

| Round | Verdict | Critical | High | Medium | Low | Fixed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | PASS WITH FINDINGS | 0 | 0 | 2 | 2 | 0 |
| 2 | PASS | 0 | 0 | 0 | 0 | 4 |
