# Resolve debt and docs drift: RM-26 roadmap, RM-30 CI evidence, and stale docs - Specification

> Requirements are stable. Once an `FR`, `NFR`, or `AC` ID is approved, do not
> renumber it. If a requirement is removed, mark it `Withdrawn` instead of
> deleting it.

## Overview

Post-RM-26 maintenance track that resolves documented debt and documentation
drift without changing production code. It removes the completed RM-26 entry
from the roadmap, records live CI evidence for the archived RM-30 track,
corrects stale documentation claims, and makes the mapping from RM-26 accepted
debt to downstream roadmap tracks explicit.

## Problem / Motivation

- **Stale roadmap row:** `conductor/roadmap.md` still lists `RM-26` in the
  `Next` bucket even though RM-26 merged in PR #77 and was archived; the
  roadmap is meant to describe forward-looking work and had already stopped
  tracking RM-26.
- **Unclosed accepted debt (RM-30 F2):** the archived RM-30 review accepted a
  Medium finding that live CI cache-hit logs and wall-time/runner-minute
  measurements were never appended to
  `conductor/archive/20261221-ci-godot-cache-xdist/verification/phase-3.md`,
  leaving AC-2/AC-9 and NFR-1 marked as pending post-PR watch.
- **Stale docs:** `docs/TESTING_STRATEGY.md` is still marked `0.2.0 (draft)`
  despite being the documented current testing strategy; `docs/ARCHITECTURE.md`
  still claims "No editor integration" even though the bundled optional
  `gd-tools-editor` addon provides a dock and coverage heatmap.
- **Debt traceability:** RM-26's accepted F9 low-severity per-worker integrity
  hash cost and remaining NFR-1 performance gaps are recorded in the RM-26
  archive, but their cross-reference to downstream tracks RM-31/RM-32/RM-33 is
  not explicit in the performance roadmap.

## Goals & Success Metrics

- **Goal:** Make roadmap, archive evidence, and living docs accurately reflect
  the completed RM-26/RM-30 work and the remaining RM-26 debt.
- **Metric:** RM-26 absent from forward-looking roadmap; RM-30 phase-3 evidence
  contains traceable run IDs, timings, cache hit/miss facts, and runner-minute
  methodology with pending-watch statuses removed; no draft/stale claims
  remain in the named docs; RM-26 debt mapping exists; static checks pass;
  changes stay limited to docs/roadmap/archive paths.

## Scope

### In Scope

- Remove only the completed RM-26 row from `conductor/roadmap.md`.
- Capture existing completed green post-RM-30 CI evidence into
  `conductor/archive/20261221-ci-godot-cache-xdist/verification/phase-3.md`
  and close its AC-2/AC-9/NFR-1/FR-3 pending-watch items honestly.
- Promote `docs/TESTING_STRATEGY.md` from draft to a current non-draft
  version/date/status consistent with the other v1.0.0 docs.
- Correct the `docs/ARCHITECTURE.md` Known Limitations editor-integration
  statement using `docs/USER_GUIDE.md` Section 7 and the bundled
  `src/gd_tools/addons/gd-tools-editor/` addon as the source of truth.
- Add an explicit RM-26 debt cross-reference to RM-31/RM-32/RM-33 in
  `docs/PERFORMANCE_ROADMAP.md`.

### Out of Scope

- No changes to `src/`, tests, CI workflows, runtime behavior, or commands.
- No new performance implementation work (RM-29, RM-31, RM-32, RM-33 remain
  separate tracks).
- No new GitHub tech-debt issue or other external tracker changes (user chose
  no new issue).
- No new CI workflow runs or waiting on queued runs; use existing completed
  green runs only.
- No edits to unrelated historical docs (`AUDIT_REPORT.md`, `TDD.md`,
  `ROADMAP_v1.md`) or to the RM-26 archive files.
- No CHANGELOG entry required because this is docs/process hygiene with no
  user-facing behavior change.

## Functional Requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-1 | Remove only the completed RM-26 row from the `Next` bucket of `conductor/roadmap.md`, leaving the table headers, remaining rows, and `<!-- next-rm-id: 34 -->` intact. | must |
| FR-2 | Append live CI evidence for RM-30 to `conductor/archive/20261221-ci-godot-cache-xdist/verification/phase-3.md`: representative existing completed green post-RM-30 run ID(s)/URL(s)/commit SHA(s)/date(s), per-job wall times, Godot cache hit/miss log facts, runner-minute total with methodology, and actual-vs-baseline/estimate comparison; update AC-2, AC-9, NFR-1, and FR-3 evidence/status cells to close pending-watch items honestly. | must |
| FR-3 | Promote `docs/TESTING_STRATEGY.md` from `0.2.0 (draft)` to a current non-draft version/date/status consistent with the other v1.0.0 docs (`1.0.0 (2026-12-22)`-style) and remove draft wording. | must |
| FR-4 | Replace the stale `docs/ARCHITECTURE.md` Known Limitations bullet "No editor integration" with an accurate statement that the CLI/runtime remains headless and script-driven while the optional bundled `gd-tools-editor` addon provides editor dock/coverage heatmap integration (per `docs/USER_GUIDE.md` Section 7). | must |
| FR-5 | Add an explicit RM-26 debt follow-up mapping in `docs/PERFORMANCE_ROADMAP.md` linking accepted F9 per-worker integrity-hash cost and remaining NFR-1 performance gaps to downstream RM-31/RM-32/RM-33 and the archived RM-26 review/benchmark evidence; do not create a GitHub issue. | must |

## Non-Functional Requirements

| ID | Requirement |
| --- | --- |
| NFR-1 | No changes to `src/`, tests, CI workflows, or runtime behavior; the diff is limited to the planned docs/roadmap/archive files and Conductor track state. |
| NFR-2 | Every recorded CI metric is traceable to a concrete run ID, commit SHA, job, and command/log; cache hits are never inferred without log evidence; measured results that miss prior estimates/targets are recorded honestly without editing baselines. |
| NFR-3 | Minimal surgical edits matching existing Markdown/project style; `ruff check src/ tests/` and `black --check src/ tests/` pass. |
| NFR-4 | No secrets, credentials, or unrelated archive/rewrite changes are committed. |

## Acceptance Criteria

| ID | Criterion | Verifies |
| --- | --- | --- |
| AC-1 | `conductor/roadmap.md` contains no `RM-26` row; all other roadmap rows, headers, and `next-rm-id` remain intact. | FR-1 |
| AC-2 | Archived RM-30 `verification/phase-3.md` includes run metadata, per-job timings, cache hit/miss facts, runner-minute methodology, actual-vs-baseline comparison, and updated AC-2/AC-9/NFR-1/FR-3 rows/notes with pending-watch wording removed and shortfalls reported honestly. | FR-2 |
| AC-3 | `docs/TESTING_STRATEGY.md` has no `(draft)` marker and carries a current non-draft version, date, and status aligned with the other v1.0.0 docs. | FR-3 |
| AC-4 | `docs/ARCHITECTURE.md` no longer says "No editor integration" and accurately states the optional `gd-tools-editor` addon/dock/heatmap while the CLI/runtime remains headless. | FR-4 |
| AC-5 | `docs/PERFORMANCE_ROADMAP.md` contains the RM-26 debt mapping to RM-31/RM-32/RM-33 and archive evidence; no new GitHub issue was created. | FR-5 |
| AC-6 | The final diff touches only planned docs/roadmap/archive paths; static checks pass; no `src/` or test changes exist. | NFR-1, NFR-2, NFR-3, NFR-4 |

## Edge Cases

- A selected green run may show cache misses for first-run/uncached keys, or a
  job/step log may be unavailable; record each observed hit/miss/missing fact
  per OS/version cell, use an additional existing green repeat run where it
  provides cache-hit evidence, and never infer a hit from configuration alone.
- Measured wall time or runner-minute totals may differ from the phase-3
  baseline estimates or miss the ~3-5 minute / >=50% target; report actual
  numbers with methodology and note any shortfall rather than changing
  baselines or hiding results.
- Runner-minute totals are computed as a sum of completed job durations using
  a documented method; queued/cancelled jobs and billing-vs-wall differences
  are stated explicitly.
- Roadmap removal must not disturb markdown table alignment, adjacent rows, or
  the `<!-- next-rm-id: 34 -->` marker.
- Documentation edits must not overstate editor capabilities beyond what
  `docs/USER_GUIDE.md` Section 7 and the bundled addon document.

## Dependencies

- **Tracks:** none (RM-26 and RM-30 are complete; RM-31/RM-32/RM-33 are only
  referenced, not executed).
- **External:** existing GitHub CLI/API access to completed CI workflow runs and
  job logs for evidence capture; no new credentials.

## Open Questions & Assumptions

- **Assumption:** Existing completed green post-RM-30 CI runs are accessible
  through `gh run view`/log APIs and provide enough timing/cache detail; the
  latest fully green candidates include runs after RM-30 such as `50968579280`
  and `50961490950`.
- **Assumption:** No new GitHub issue is desired; RM-26 debt remains documented
  in the roadmap/archive mapping.
- **Assumption:** `docs/TESTING_STRATEGY.md` should align with the v1.0.0 docs
  set; the implementer may use the closest non-draft current version/date
  convention (`1.0.0 (2026-12-22)` recommended).
- **Question:** none.

## References

- `conductor/roadmap.md`
- `docs/PERFORMANCE_ROADMAP.md` (`RM-26`, `RM-31`, `RM-32`, `RM-33`)
- `conductor/archive/20261221-ci-godot-cache-xdist/verification/phase-3.md`
- `conductor/archive/20261221-ci-godot-cache-xdist/review.md`
- `conductor/archive/20261222-batched-native-test-workers/review.md`
- `conductor/archive/20261222-batched-native-test-workers/verification/benchmarks.md`
- `docs/TESTING_STRATEGY.md`
- `docs/ARCHITECTURE.md` (`Known Limitations`)
- `docs/USER_GUIDE.md` Section 7 (`Editor Plugin`)
- `src/gd_tools/addons/gd-tools-editor/`
