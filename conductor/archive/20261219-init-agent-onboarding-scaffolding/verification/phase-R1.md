# Phase R1 Verification — Review Fixes (round 1)

- **Track:** 20261219-init-agent-onboarding-scaffolding
- **Phase:** R1
- **Date:** 2026-12-19
- **Branch:** `feat/20261219-init-agent-onboarding-scaffolding`
- **Base:** `b0b03e536d9c705e416e37797524f3e829be46f0`
- **Head (fixes):** `ab9171186f6690ada20499df6c69230fe4feb9d9`
  (this evidence file is committed on top as a follow-up docs commit)
- **Result:** verified

## Commands

| Layer | Command | Exit | Summary |
|---|---|---|---|
| Format/lint (touched files) | `black src/gd_tools/agent_scaffolding.py tests/unit/test_agent_scaffolding.py tests/integration/test_init_integration.py` then `ruff check` on the same files | 0 | 2 files reformatted (additions only); ruff: all checks passed |
| Targeted tests | `$env:CI='true'; pytest tests/unit/test_agent_scaffolding.py tests/integration/test_init_integration.py -q --no-cov` | 0 | 56 passed, 8 skipped (symlink tests; creation unavailable on this Windows host) |
| Symlink-escape simulation | `$env:PYTHONPATH='src'; python <temp>/r1_symlink_sim.py` (`Path.resolve` shim mapping link paths to outside files) | 0 | All 4 simulated escapes rejected with `ConfigError` exit 2 and outside/target bytes unchanged (first run tripped a bug in the simulation script's own assertion; corrected and re-ran clean) |
| Full verification (brief) | `$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest tests/unit tests/integration -q` | 0 | Ruff clean; black: 221 files unchanged; **2421 passed, 11 skipped** in 163.46s; coverage 94.42% (gate 80%) |

## Findings

| ID | Fix | Test evidence | Status |
|---|---|---|---|
| F1 / R1.T1 | Final-component symlink containment in `src/gd_tools/agent_scaffolding.py`: `AGENTS.md` and `.backups` dir must resolve inside the resolved project root, `SKILL.md` inside the resolved skill dir, backup `.bak` inside the resolved backups dir; `ConfigError` (exit 2) with files untouched on escape; in-project symlinks allowed | Unit: AGENTS.md→outside, SKILL.md→outside (install + scaffold preflight), `.backups`→outside, `.bak`→outside rejected with outside bytes unchanged; AGENTS/SKILL/`.backups` in-project symlinks work (8 skipped locally, creation unavailable; verified via resolve-shim simulation above) | done |
| F2 / R1.T2 | `OSError`/`UnicodeDecodeError` from AGENTS.md read/write and skill mkdir/copy wrapped in `ConfigError` naming the path; `_preflight_skill_install` (bundled asset exists, skill dir creatable/is-dir, containment) runs before `upsert_agents_md` in `scaffold_agent_onboarding` | Unit: non-UTF-8 AGENTS.md → ConfigError exit 2, bytes unchanged; `--skill-dir` naming an existing file / under a file ancestor → ConfigError, no AGENTS.md. Integration: non-UTF-8 AGENTS.md and `--skill-dir` file → CLI `--json` exit_code 2 envelope, bytes/no-AGENTS.md preserved | done |
| F3 / R1.T3 | Customized `SKILL.md` backup now warns `Warning: SKILL.md was modified. Backed up to <path> before overwriting.` mirroring `src/gd_tools/init.py`: `capture_warning` (existing `src/gd_tools/json_envelope.py` helper, reused unchanged) plus `click.echo(..., err=True)` so stdout stays envelope-only under `--json` | Unit: human mode warning on stderr not stdout + backup contents; JSON mode warning captured via `drain_warnings()`, stdout empty. Integration: CLI `--json` envelope `warnings` carry the message and stdout parses as one envelope; CLI human mode warning present; backup contents asserted both modes | done |
| F4 / R1.T3 | `README.md` and `docs/USER_GUIDE.md` (§3.2 flag table + scaffolding prose, plus SKILL.md backup-warning mention) qualify invalid `--skill-dir` as failing "when agent scaffolding runs; ignored with `--no-agent-setup`" | Integration: `--no-agent-setup` + escaping `--skill-dir ../outside` → exit 0 with null `agents_md`/`skill_path`, nothing written | done |

## Deviations

None. No changes were needed in `src/gd_tools/commands/init.py` (it already
surfaces `ConfigError` as a `--json` exit-2 envelope) or
`src/gd_tools/json_envelope.py` (existing `capture_warning` reused).

## Notes

- The known timing flake `test_performance_100_files` passed inside the
  full-suite run; no standalone rerun was needed.
- Symlink tests follow the repo skip pattern
  (`tests/unit/test_native_artifacts.py`): they skip when symlink creation
  is unavailable (this Windows host) and execute on POSIX CI. The
  resolve-shim simulation above exercised the same containment branches
  locally.
- `htmlcov/` and `.coverage` artifacts from the verification run were
  removed; the working tree contains only the commits listed for this phase.

## Primary verification

- Command: `ruff check src/ tests/ && CI=true pytest tests/unit/test_agent_scaffolding.py tests/integration/test_init_integration.py -q`
  (run by the primary agent on squashed checkpoint `fff3748a`; full
  unit+integration run by the fixer: 2421 passed, 11 skipped, coverage
  94.42%, exit 0)
- Exit code: 0 (ruff no issues; 56 passed, 8 skipped — symlink tests skip
  on this Windows host per the repo pattern and run on POSIX CI)
- Result: pass.
