# Integrated Verification — Add unified check command, doctor --fix, addons update, and JSON/SARIF parity

- Track: `20261219-unified-check-doctor-fix-addons-sarif`
- Date: 2026-12-19
- Branch: `feat/20261219-unified-check-doctor-fix-addons-sarif`
- Head: `3dd8e3599151966e148a4a2223489b0b8f328b76` (code head `36c11620`; intervening commits are conductor state/evidence only)
- Base: `d5dd0f3dfc35623f307c6b00f9e9a13dbf31b78f` (`main`)

## Result

Pass. All three phases verified independently by the primary agent; the
full static/unit/integration/e2e-smoke layers run green on the integrated
tree. `src/gd_tools/init.py` is untouched across the whole track
(empty diff from base), keeping this track disjoint from RM-22/RM-13.

## Commands (primary agent, foreground, Windows pwsh)

| Layer | Command | Exit | Observed |
|---|---|---|---|
| static | `ruff check src/ tests/` | 0 | All checks passed! |
| static | `black --check src/ tests/` | 0 | 226 files left unchanged |
| unit+integration | `$env:CI='true'; pytest tests/unit tests/integration -q` | 0 | 2461 passed, 3 skipped; coverage 94.04% (gate 80%) |
| e2e smoke | `$env:CI='true'; pytest -m e2e_smoke -q --no-cov` | 0 | 5 passed, 2671 deselected |

Per-phase primary verification (in each `verification/phase-<n>.md`):
Phase 1 full unit suite 2250 passed; Phase 2 targeted doctor/addons/payload
suites 136 passed with delegate full run 2427 passed; Phase 3 targeted
check suites 34 passed with delegate full run 2461 passed. Integrated run
above re-confirms the final tree end-to-end.

## Acceptance criteria roll-up

| ID | Criterion | Evidence | Status |
|---|---|---|---|
| AC-1 | `check` runs format -> lint -> test and aggregates status | `tests/unit/test_check_command.py`, `tests/integration/test_check_cli.py` (phase-3.md) | Pass |
| AC-2 | `doctor --fix` safe/idempotent, fixed vs remaining after re-check | `tests/unit/test_doctor.py` fix tests (phase-2.md) | Pass |
| AC-3 | `addons status --check` / `update` semantics, no downgrade, backups preserved | `tests/unit/test_addons_command.py` (phase-2.md) | Pass |
| AC-4 | SARIF 2.1.0 valid for lint and check; exit codes 0/1/2 | `tests/unit/test_sarif.py`, payload + check SARIF tests (phase-1.md, phase-3.md) | Pass |
| AC-5 | Root `--json` envelope parity on all new surfaces | `tests/unit/test_cli_json_payloads.py`, check envelope tests | Pass |
| AC-6 | Docs: README + USER_GUIDE cover check/doctor --fix/addons/SARIF | `README.md`, `docs/USER_GUIDE.md` (phase-3.md P3.T2) | Pass |
| NFR-1 | Backward compatibility (defaults unchanged) | Full suite green; payload-key parity in phase evidence | Pass |
| NFR-2 | POSIX URIs, `res://` stripped, empty `results: []` | `tests/unit/test_sarif.py` | Pass |

## Scope

`git diff --name-only <base>..HEAD` for this track is limited to the three
phases' Touches lists (check/doctor/addons/SARIF sources, their tests,
README/USER_GUIDE) plus conductor state and the recorded one-line Phase 1
deviation in `tests/unit/test_cli.py` (unknown-format example `sarif` ->
`xml`). No `src/gd_tools/init.py` changes; no Godot download; no user
`.gd` modifications.

## Doc sync

Living docs (`README.md`, `docs/USER_GUIDE.md`) were updated in Phase 3
(P3.T2) and match the shipped flags/exit codes. No post-phase doc drift
found at integrated verification; post-review sync runs after review per
the conductor flow.
