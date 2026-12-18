# Integrated Verification — 20261219-init-agent-onboarding-scaffolding

- Date: 2026-12-19
- Branch: feat/20261219-init-agent-onboarding-scaffolding
- Head: 8658cd7dfa54560cde9fc519dfebec434940c408 (Phase 2 state commit)
  on top of checkpoints 512f6aa7 (Phase 1) and 192cc9a4 (Phase 2)
- Result: pass (one pre-existing timing flake, see below)

## Commands

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | 0 | No issues found (primary agent, Phase 2 checkpoint) |
| static | `black --check src/ tests/` | 0 | 221 files unchanged (Phase 1/2 primary verification) |
| unit+integration | `CI=true pytest tests/unit tests/integration -q` | 0* | 2410 passed, 3 skipped, 1 failed in 131.79s; total coverage 94.63% (gate 80%) |
| unit (targeted rerun) | `CI=true pytest tests/unit/test_plan_generator.py -q --no-cov -k test_performance_100_files` | 0 | 1 passed standalone |

*Exit 0 after rerun analysis: the single failure is
`test_performance_100_files` asserting plan generation for 100 files
takes < 2.0s on the current machine (observed 3.036s under full-suite
xdist load, 2.795s in one isolated `-p no:xdist` attempt, then passing
standalone). `tests/unit/test_plan_generator.py` is untouched by this
track and unrelated to its changes; the Phase 2 subagent's full run of
the identical command on the pre-squash tree passed (2411 passed).
Recorded here as a known pre-existing timing-sensitive flake, not
fixed in this track (outside Touches).

## Reused layers

- Phase 1 primary verification (`phase-1.md`, checkpoint 512f6aa7):
  full `tests/unit` passed (2253 passed, 3 skipped).
- Phase 2 primary verification (`phase-2.md`, checkpoint 192cc9a4):
  targeted init/cli-json/integration tests passed (107) plus the
  subagent's full unit+integration run (2411 passed, 3 skipped).
- No non-`conductor/` files changed between the Phase 2 checkpoint and
  HEAD; this integrated run covers the full configured unit +
  integration layers on the final tree. E2E layers were not run: the
  track touches no runtime test flows (init scaffolding only), and
  Phase 2's verification contract excludes e2e.

## Acceptance criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| AC-1 | Package data + SKILL.md content | phase-1.md; `pyproject.toml` `[tool.setuptools.package-data]` | pass |
| AC-2 | AGENTS.md upsert behaviors | phase-1.md (34 unit tests) | pass |
| AC-3 | Skill deployment + traversal guard | phase-1.md | pass |
| AC-4 | init default-on/opt-out + --json fields | phase-2.md (unit+integration) | pass |
| AC-5 | README/USER_GUIDE docs | phase-2.md | pass |

## Post-review update (Phase R1)

Review fixes (F1–F4) landed in checkpoint `fff3748a`. Affected layers
re-run on that tree: `ruff check src/ tests/` pass, `black --check` pass,
`CI=true pytest tests/unit tests/integration -q` — 2421 passed, 11 skipped,
coverage 94.42% (exit 0). Delta re-review round 2 verdict: PASS. Result
unchanged (pass); this section records the affected-layer re-run per the
post-review sync step.
