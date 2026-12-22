## Summary

Resolves post-RM-26 documentation debt and drift without changing production code: removes the completed RM-26 row from the forward-looking roadmap, records live completed green CI evidence for the archived RM-30 cache/xdist track (three runs, per-job timings, runner-minute methodology, 54/54 observed cache hits, honest wall-time shortfall), promotes `TESTING_STRATEGY.md` out of draft, corrects `ARCHITECTURE.md` editor-integration wording, and maps RM-26 accepted F9/NFR-1 debt to RM-31/RM-32/RM-33 in the performance roadmap.

## Track

- **ID:** `20261222-debt-docs-cleanup`
- **Type:** `chore`
- **Spec:** [`conductor/archive/20261222-debt-docs-cleanup/spec.md`](conductor/archive/20261222-debt-docs-cleanup/spec.md)
- **Plan:** [`conductor/archive/20261222-debt-docs-cleanup/plan.md`](conductor/archive/20261222-debt-docs-cleanup/plan.md)
- **Review:** [`conductor/archive/20261222-debt-docs-cleanup/review.md`](conductor/archive/20261222-debt-docs-cleanup/review.md)

## What happened

| Phase | Goal | Result | Checkpoint | Notes |
| --- | --- | --- | --- | --- |
| 1: Roadmap and docs truth cleanup | Remove stale RM-26 row; correct TESTING_STRATEGY, ARCHITECTURE, PERFORMANCE_ROADMAP | verified | `22c819f` | Plan-authorized `conductor/roadmap.md` edit documented as guard exception |
| 2: RM-30 live CI evidence closure | Capture completed green post-RM-30 run evidence into archived phase-3 | verified | `e17f5ec` | Runs `50961490950`, `50905484037`, `50968579280`; wall time 10.32-54.80 min vs 3-5 min target recorded honestly |
| Review fix R1 | Resolve Low F1 stale F9 line citations | verified | `f4622aa` | Trivial fast-path one-line doc fix; no production code changes |

## Requirements

- [x] `FR-1` - Remove only the completed RM-26 row from `conductor/roadmap.md` (`conductor/archive/20261222-debt-docs-cleanup/verification/phase-1.md`)
- [x] `FR-2` - Append live CI evidence and close pending-watch items in archived RM-30 `phase-3.md` (`conductor/archive/20261221-ci-godot-cache-xdist/verification/phase-3.md`)
- [x] `FR-3` - Promote `docs/TESTING_STRATEGY.md` to non-draft 1.0.0 header
- [x] `FR-4` - Replace stale `docs/ARCHITECTURE.md` "No editor integration" claim with optional `gd-tools-editor` wording
- [x] `FR-5` - Map RM-26 F9/NFR-1 debt to RM-31/RM-32/RM-33 in `docs/PERFORMANCE_ROADMAP.md`
- [x] `NFR-1` - Diff limited to planned docs/roadmap/archive paths and Conductor state; no `src/`, tests, CI, or runtime changes
- [x] `NFR-2` - Every CI metric traceable to run ID, SHA, job, log/command; cache hits from logs only; shortfalls recorded honestly
- [x] `NFR-3` - Surgical Markdown edits; `ruff` and `black --check` pass
- [x] `NFR-4` - No secrets, credentials, or unrelated archive rewrites
- [x] `AC-1` - RM-26 row absent; headers, adjacent rows, and `next-rm-id: 34` intact
- [x] `AC-2` - Archived RM-30 phase-3 has run metadata, timings, cache facts, methodology, comparison, updated rows; no pending-watch wording
- [x] `AC-3` - `TESTING_STRATEGY.md` has no draft marker; carries current non-draft version/date/status
- [x] `AC-4` - `ARCHITECTURE.md` no longer claims no editor integration; accurately mentions optional addon/dock/heatmap
- [x] `AC-5` - `PERFORMANCE_ROADMAP.md` contains RM-26 debt mapping to RM-31/RM-32/RM-33 with archive evidence; no new issue
- [x] `AC-6` - Planned diff scope only; static checks and unit suite pass; no `src/` or test changes

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| lint | `ruff check src/ tests/` | pass | `conductor/archive/20261222-debt-docs-cleanup/verification/integrated.md` |
| format | `black --check src/ tests/` | pass | `conductor/archive/20261222-debt-docs-cleanup/verification/integrated.md` |
| unit | `$env:CI='true'; pytest tests/unit -q` | pass (2667 passed, 12 skipped) | `conductor/archive/20261222-debt-docs-cleanup/verification/integrated.md` |
| coverage | pytest-cov via unit run | pass (93.86% line >= 80% gate; branch gate passed) | `conductor/archive/20261222-debt-docs-cleanup/verification/integrated.md` |
| integration | not triggered | n/a | docs/evidence-only track; no `src/` or `.gd` changes |
| e2e | not triggered | n/a | no runtime-flow changes |

## Review

- **Verdict:** `PASS`
- **Rounds:** 2 (round 1 `PASS WITH FINDINGS` with 1 Low; round 2 trivial fast-path fix)
- **Fixed:** 1 finding
- **Accepted/deferred:** 0 (see `review.md`)

## Deviations and risks

- Phase 1 edits `conductor/roadmap.md` as explicitly authorized by the approved plan; the generic phase-state guard flags this as a conductor-state exception, accepted and documented in `verification/phase-1.md`.
- RM-30 observed wall-time shortfall (10.32-54.80 min due to macOS runner queuing vs 3-5 min target) remains a live CI observation documented rather than fixed.
- Remaining RM-26 performance gaps are intentionally tracked via RM-31/RM-32/RM-33.

## Follow-ups

- none

## Rollback

```bash
# Merge commit
git revert --no-edit -m 1 <merge-commit>

# Squash commit
git revert --no-edit <squash-commit>
```

Docs/evidence-only change; rollback restores prior roadmap/doc wording and archived RM-30 pending-watch status without runtime impact.
