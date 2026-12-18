## Summary

`gd-tools init` now scaffolds agent onboarding by default: an idempotent, marker-delimited `AGENTS.md` block teaching agents the `--json` envelope, `--compact` output, and exit-code contract, plus a bundled `gd-tools` skill (`SKILL.md`, shipped as package data) deployed to `.agents/skills/gd-tools/`. `--no-agent-setup` opts out cleanly and `--skill-dir` relocates the skill; both are reflected in the `init` `--json` payload (`agent_setup`, `agents_md`, `skill_path`).

## Track

- **ID:** `20261219-init-agent-onboarding-scaffolding`
- **Type:** `feature`
- **Spec:** [`conductor/archive/20261219-init-agent-onboarding-scaffolding/spec.md`](conductor/archive/20261219-init-agent-onboarding-scaffolding/spec.md)
- **Plan:** [`conductor/archive/20261219-init-agent-onboarding-scaffolding/plan.md`](conductor/archive/20261219-init-agent-onboarding-scaffolding/plan.md)
- **Review:** [`conductor/archive/20261219-init-agent-onboarding-scaffolding/review.md`](conductor/archive/20261219-init-agent-onboarding-scaffolding/review.md)

## What happened

| Phase | Goal | Result | Checkpoint | Notes |
| --- | --- | --- | --- | --- |
| 1: Bundled Skill Asset and `agent_scaffolding.py` | Ship `SKILL.md` package data + idempotent AGENTS.md/skill helpers | verified | `512f6aa7` | `ConfigError` (exit 2) used as the exit-2 class — `errors.py` has no `InitError`; customized-skill backups follow init.py's per-directory `.backups/` convention |
| 2: `gd-tools init` Wiring, Integration Tests, and Docs | Default-on scaffolding, flags, `--json` fields, docs | verified | `192cc9a4` | One accepted outside-Touches assertion update in `tests/unit/test_cli.py` (mock call kwargs) |
| R1: Review Fixes | F1 symlink containment, F2 exit-2 wrapping/preflight, F3 backup warning, F4 docs qualification | verified | `fff3748a` | Delta re-review PASS; symlink tests skip on Windows hosts (repo pattern) and run on POSIX CI |

## Requirements

- [x] `FR-1` — Bundled `SKILL.md` as package data documenting commands, `--json` envelope, `--compact`, exit codes (test: `tests/unit/test_agent_scaffolding.py`)
- [x] `FR-2` — Idempotent marker-delimited `AGENTS.md` upsert + skill installer with backup-safe updates (test: `tests/unit/test_agent_scaffolding.py`)
- [x] `FR-3` — Default-on init wiring with `--no-agent-setup` / `--skill-dir` and `--json` fields (test: `tests/unit/test_init.py`, `tests/unit/test_cli_json_payloads.py`, `tests/integration/test_init_integration.py`)
- [x] `FR-4` — README + USER_GUIDE documentation
- [x] `NFR-1` — Explicit UTF-8 writes, user content preserved outside the managed block
- [x] `NFR-2` — `--skill-dir` traversal (including symlink escapes) rejected with exit-2 `ConfigError`
- [x] `AC-1` … `AC-5` — covered by the tests above (see `verification/integrated.md`)

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| lint | `ruff check src/ tests/` | pass | `conductor/archive/20261219-init-agent-onboarding-scaffolding/verification/integrated.md` |
| format | `black --check src/ tests/` | pass | same |
| unit+integration | `CI=true pytest tests/unit tests/integration -q` | pass (2421 passed, 11 skipped; post-review re-run) | same, incl. post-review update section |

## Review

- **Verdict:** `PASS`
- **Rounds:** 2
- **Fixed:** 4 findings (2 Medium, 2 Low) in Phase R1
- **Accepted/deferred:** 0 (see `review.md`)

## Deviations and risks

- Malformed `AGENTS.md` markers and skill-dir traversal raise `ConfigError` (exit 2): `errors.py` defines no `InitError`, so the existing exit-2 subclass is used directly.
- Customized `SKILL.md` backups land in `<skill_dir>/.backups/` (init.py's per-directory convention) instead of `.gd-tools/backups/`.
- One pre-existing timing flake (`test_performance_100_files`, untouched by this track) failed once in a full local run; it passes standalone and in the post-review full run. Not fixed here (outside this track's scope).

## Follow-ups

- none

## Rollback

```bash
# Merge commit
git revert --no-edit -m 1 <merge-commit>

# Squash commit
git revert --no-edit <squash-commit>
```

No migration or data rollback needed; scaffolding files written into user projects are the user's to remove.
