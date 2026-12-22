# Review: Resolve debt and docs drift: RM-26 roadmap, RM-30 CI evidence, and stale docs

- **Track:** `20261222-debt-docs-cleanup`
- **Type:** `chore`
- **Branch:** `chore/20261222-debt-docs-cleanup`
- **Range:** `0a2841cd5734d831e94e4a26b3810ea2b3bdd1b7..eed5aac3b0eae6c1a0576922d515765e1ccaf125`
- **Date:** `2026-12-22`
- **Verdict:** `PASS` (round 2 fast-path fix of round 1 `PASS WITH FINDINGS` Low F1)

## Summary

Ready with one Low documentation-accuracy finding. All FRs, NFRs, and ACs are covered with traceable evidence: the RM-26 row is removed from the forward-looking roadmap without disturbing adjacent rows or `next-rm-id`, the archived RM-30 phase-3 evidence records three completed green runs with per-job timings, runner-minute methodology, cache-hit facts, and honest shortfall notes, and the three named docs are corrected. The reviewer returned no Critical, High, or Medium findings. Low F1 flags stale `file:line` citations copied from the archived RM-26 review into `docs/PERFORMANCE_ROADMAP.md`; it is mechanical and fixed before PR.

## Verification

Checks reused via freshness reuse from `verification/integrated.md` (head `eed5aac`, no non-`conductor/` code changes after `e17f5ec`).

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| lint | `ruff check src/ tests/` | pass (exit 0) | `verification/integrated.md`, reused from checkpoint `e17f5ec` |
| format | `black --check src/ tests/` | pass (exit 0, 243 unchanged) | `verification/integrated.md`, reused from checkpoint `e17f5ec` |
| unit | `$env:CI='true'; pytest tests/unit -q` | pass (2667 passed, 12 skipped) | `verification/integrated.md` |
| coverage | pytest-cov via unit run | pass (93.86% line >= 80%; branch gate passed) | `verification/integrated.md` |
| integration | not triggered | n/a | docs/evidence-only track; no `src/` or `.gd` changes |
| e2e | not triggered | n/a | no runtime-flow changes |
| typecheck | none configured | n/a | `conductor/workflow.md` |
| build | none configured | n/a | `conductor/workflow.md` |

## Requirements

| ID | Implemented by | Verified by | Status |
| --- | --- | --- | --- |
| FR-1 | P1.T1 | `conductor/roadmap.md` diff; `verification/phase-1.md` | covered |
| FR-2 | P2.T1-P2.T3 | archived RM-30 `verification/phase-3.md`; `verification/phase-2.md` | covered |
| FR-3 | P1.T2 | `docs/TESTING_STRATEGY.md` header; `verification/phase-1.md` | covered |
| FR-4 | P1.T3 | `docs/ARCHITECTURE.md` editor-plugin wording; `verification/phase-1.md` | covered |
| FR-5 | P1.T4 | `docs/PERFORMANCE_ROADMAP.md` RM-26 debt mapping; `verification/phase-1.md` (Low F1 citation fix in review fix round) | covered |
| NFR-1 | P1.T5, P2.T4 | diff scope limited to planned docs/evidence/conductor state; `verification/phase-1.md`, `verification/phase-2.md` | covered |
| NFR-2 | P2.T1-P2.T4 | run IDs, URLs, SHAs, per-job timings, cache logs, methodology recorded in archived `phase-3.md` | covered |
| NFR-3 | P1.T5, P2.T4 | static checks pass; surgical Markdown edits | covered |
| NFR-4 | P1.T5, P2.T4 | no secrets/credentials/unrelated archive rewrites | covered |
| AC-1 | P1.T1, P1.T5 | roadmap RM-26 row absent; `next-rm-id: 34` retained | covered |
| AC-2 | P2.T1-P2.T4 | archived `phase-3.md` live CI evidence; pending-watch wording removed | covered |
| AC-3 | P1.T2, P1.T5 | TESTING_STRATEGY non-draft v1.0.0 header | covered |
| AC-4 | P1.T3, P1.T5 | ARCHITECTURE mentions optional `gd-tools-editor` addon | covered |
| AC-5 | P1.T4, P1.T5 | PERFORMANCE_ROADMAP maps F9/NFR-1 gaps to RM-31/RM-32/RM-33 | covered |
| AC-6 | P1.T5, P2.T4 | planned diff scope; static and unit checks pass | covered |

## Findings

### Critical

- none

### High

- none

### Medium

- none

### Low

- **F1 - Stale `file:line` citations for F9 `FileAccess.get_sha256` calls**
  - **File:** `docs/PERFORMANCE_ROADMAP.md:52`
  - **What:** Cites `gd_tools_native_coverage.gd:184` and `coverage.gd:343` for the per-worker `FileAccess.get_sha256` integrity-hash check; in the current tree those calls are at `gd_tools_native_coverage.gd:194` and `coverage.gd:362`.
  - **Why:** Lines `184` and `343` point at unrelated source; numbers were copied from the read-only archived RM-26 review.
  - **Fix:** Update `docs/PERFORMANCE_ROADMAP.md:52` to `gd_tools_native_coverage.gd:194`, `coverage.gd:362`.
  - **Requirement:** FR-5, NFR-3 (documentation accuracy)
  - **Test gap:** none (docs-only)
  - **Resolution (round 2):** fixed in the trivial fast-path fix round — citations updated to `gd_tools_native_coverage.gd:194`, `coverage.gd:362`; see `verification/phase-R1.md`.

## Overrides

- none

## Plan compliance

- Phase 1 (`Roadmap and docs truth cleanup`): `Result: verified`, `Checkpoint: 22c819f`, all tasks `P1.T1`-`P1.T5` checked `[x]`; checkpoint modifies exactly its declared Touches plus `verification/phase-1.md`.
- Phase 2 (`RM-30 live CI evidence closure`): `Result: verified`, `Checkpoint: e17f5ec`, all tasks `P2.T1`-`P2.T4` checked `[x]`; checkpoint modifies its declared Touches plus `verification/phase-2.md`.
- Final diff stays within the union of phase Touches plus allowed Conductor track-state/registry/evidence files; no unreported deviations.

## Out of scope

- `conductor/archive/20261222-batched-native-test-workers/review.md` carries the same pre-R1 line numbers (`:184` / `:343`); RM-26 archive files are read-only in this track.
- Pre-existing `conductor/tracks/20261221-ci-godot-cache-xdist/...` links in the original Evidence Paths section of archived RM-30 `phase-3.md` are unchanged by this diff.
- Remaining RM-26 performance gaps (`RM-31`, `RM-32`, `RM-33`) and RM-30 wall-time shortfall remain documented debt, not fixed here.

## Debt

- No new GitHub issue requested per spec; RM-26 accepted debt remains tracked through the cross-reference in `docs/PERFORMANCE_ROADMAP.md`.
- Archived RM-30 `review.md` F2 debt is closed by the live CI evidence appended to archived `verification/phase-3.md`.
- Low F1 fixed in review fix round 1.

## Doc sync

`none` - doc sync evaluated after review fixes: `product.md`, `tech-stack.md`, and `product-guidelines.md` need no edits; the Track's planned docs (`TESTING_STRATEGY.md`, `ARCHITECTURE.md`, `PERFORMANCE_ROADMAP.md`) already carry the corrected content.

## History

| Round | Verdict | Critical | High | Medium | Low | Fixed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | PASS WITH FINDINGS | 0 | 0 | 0 | 1 | 0 |
| 2 | PASS (trivial fast-path fix) | 0 | 0 | 0 | 0 | 1 |
