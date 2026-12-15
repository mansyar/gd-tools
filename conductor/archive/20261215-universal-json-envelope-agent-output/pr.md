## Summary

Adds a universal root `--json` flag that emits a single versioned JSON envelope on stdout for every `gd-tools` command, while routing all human output to stderr and suppressing network update/addon checks in JSON mode. Every subcommand now supplies a typed `data` payload and preserves structured `{code, message, hint}` errors and existing exit codes. `test` and `coverage show` also gain compact, token-efficient failure/uncovered-range output for agents and CI (both in JSON payloads and via opt-in `--compact`), leaving default human output and `--report-format` artifacts backward compatible.

## Track

- **ID:** `20261215-universal-json-envelope-agent-output`
- **Type:** `feature`
- **Spec:** [`conductor/archive/20261215-universal-json-envelope-agent-output/spec.md`](conductor/archive/20261215-universal-json-envelope-agent-output/spec.md)
- **Plan:** [`conductor/archive/20261215-universal-json-envelope-agent-output/plan.md`](conductor/archive/20261215-universal-json-envelope-agent-output/plan.md)
- **Review:** [`conductor/archive/20261215-universal-json-envelope-agent-output/review.md`](conductor/archive/20261215-universal-json-envelope-agent-output/review.md)

## What happened

| Phase | Goal | Result | Checkpoint | Notes |
| --- | --- | --- | --- | --- |
| 1: Root `--json` Envelope & Stdout/Stderr Hygiene | Envelope module, root `--json` wiring, stream hygiene, update/addon suppression | verified | `3a025e30` | Typed payloads deferred to Phase 2 |
| 2: Subcommand `--json` Payloads Across the CLI Surface | Typed `data` payloads for every subcommand, backward-compatible human/report output | verified | `37c06a20` | Our brief permitted minimal data-payload holder in `json_envelope.py`/`cli.py` (outside Touches). Plan named nonexistent `coverage plan`; covered the six real subcommands. |
| 3: Compact Failure Output, Uncovered Range Summaries & Full Verification | Compact test failures + coalesced uncovered ranges, docs, full verification | verified | `3859d4d3` | Full suite 2434 passed, 95.59% coverage |
| R1: Review Fixes | Resolve review findings F1–F7 | verified | `42bab157` | Root parse-error envelopes, structured caught errors, threshold test payload, coverage error status, branch alignment, test fidelity |

## Requirements

- [x] `FR-1` — universal root `--json` emits one envelope for success and failure, including root parse errors, preserving exit codes (`tests/unit/test_json_envelope.py`, `test_cli_json.py`)
- [x] `FR-2` — strict stdout hygiene/no ANSI and suppressed update/addon checks in JSON mode (`tests/unit/test_cli_json.py`, `test_output.py`)
- [x] `FR-3` — typed documented `data` payloads for all subcommands without breaking default output or `--report-format` artifacts (`tests/unit/test_cli_json_payloads.py`)
- [x] `FR-4` — compact test failures and coalesced uncovered line/branch ranges in JSON and `--compact` terminal output (`tests/unit/test_compact_output.py`, `docs/USER_GUIDE.md`)
- [x] `FR-5` — structured `{code, message, hint}` errors preserving exit 1/2, including caught subcommand errors (`tests/unit/test_errors.py`, `test_json_envelope.py`, `test_cli_json_payloads.py`)
- [x] `NFR-1` — default human and report-format output backward compatible
- [x] `NFR-2` — stdout is unconditional UTF-8 `json.loads` content with no ANSI
- [x] `NFR-3` — new tests marked and coverage gates met
- [x] `AC-1` — one parseable envelope across commands and failures
- [x] `AC-2` — default output, Rich views, and report artifacts unchanged
- [x] `AC-3` — range coalescing `[1,2,3,7] -> "1-3, 7"`, branch annotations, and token-compact failures
- [x] `AC-4` — full static, unit, integration, and E2E verification with coverage gates

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| unit + integration + e2e + coverage | `$env:CI='true'; $env:PYTHONPATH='src'; python -m pytest` | pass — 2448 passed, 10 skipped; 95.62% coverage | `conductor/archive/20261215-universal-json-envelope-agent-output/verification/phase-R1.md` |
| lint | `ruff check src/ tests/` | pass — All checks passed! | `conductor/archive/20261215-universal-json-envelope-agent-output/verification/phase-R1.md` |
| format | `black --check src/ tests/` | pass — 215 files unchanged | `conductor/archive/20261215-universal-json-envelope-agent-output/verification/phase-R1.md` |
| targeted | `$env:PYTHONPATH='src'; python -m pytest -q -p no:cacheprovider --no-cov tests/unit/test_cli_json.py tests/unit/test_cli_json_payloads.py tests/unit/test_json_envelope.py tests/unit/test_compact_output.py` | pass — 93 passed | `conductor/archive/20261215-universal-json-envelope-agent-output/verification/phase-R1.md` |
| real-process smoke | `--json --project <missing> doctor`, `--json doctor -h` | pass — exit 2, one JSON line on stdout, `Error:` on stderr | `conductor/archive/20261215-universal-json-envelope-agent-output/verification/phase-R1.md` |

## Review

- **Verdict:** `PASS WITH FINDINGS`
- **Rounds:** 2
- **Fixed:** Seven Round 1 findings (3 High, 1 Medium, 3 Low) resolved in `42bab157`
- **Accepted/deferred:** Two Round 2 Medium findings captured as debt (R2-M1 subcommand-local `--json` parse-error edge; R2-M2 two downstream `migrate` catch blocks without `capture_error`); no Critical/High open

## Deviations and risks

- Phase 2 touched `src/gd_tools/json_envelope.py` and `src/gd_tools/cli.py` outside its Touches list to add the minimal data-payload holder and consume it in the group envelope; explicitly permitted by the phase brief.
- Plan mentioned a `coverage plan` subcommand that does not exist; covered the six real coverage subcommands (`report`, `merge`, `show`, `save-baseline`, `diff`, `run`).
- Non-`GdToolsError` / ad-hoc `ctx.exit(...)` validation paths continue to report generic `CommandError` when no structured exception was raised (documented as out of scope in review).

## Follow-ups

- None blocking. Deferred non-blocking debt: R2-M1 and R2-M2 recorded in `review.md` (no issues created; `review.issues.auto_create` is `false`).

## Rollback

```bash
# Merge commit
git revert --no-edit -m 1 <merge-commit>

# Squash commit
git revert --no-edit <squash-commit>
```

No migration or persisted data changes; rollback is a code revert.
