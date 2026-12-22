# Resolve debt and docs drift: RM-26 roadmap, RM-30 CI evidence, and stale docs - Implementation Plan

> **Branch:** `chore/20261222-debt-docs-cleanup`
> **Base:** `main` @ `0a2841cd5734d831e94e4a26b3810ea2b3bdd1b7`
>
> Phase states are `pending`, `in_progress`, `verified`, `failed`, or `blocked`.
> Only the primary agent writes this file. Phase subagents report results and the
> primary records them.

## Phase 1: Roadmap and docs truth cleanup

- **Goal:** Remove the stale RM-26 roadmap row, correct the TESTING_STRATEGY and ARCHITECTURE documentation drift, and add the explicit RM-26 debt cross-reference to downstream performance roadmap items.
- **Depends on:** none
- **Covers:** FR-1, FR-3, FR-4, FR-5, AC-1, AC-3, AC-4, AC-5, AC-6, NFR-1, NFR-3, NFR-4
- **Touches:** `conductor/roadmap.md`, `docs/TESTING_STRATEGY.md`, `docs/ARCHITECTURE.md`, `docs/PERFORMANCE_ROADMAP.md`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/`; content assertions: `conductor/roadmap.md` has no `| RM-26 |` row and keeps `<!-- next-rm-id: 34 -->`; `docs/TESTING_STRATEGY.md` has no `(draft)` marker and has current non-draft version/status; `docs/ARCHITECTURE.md` has no `No editor integration` and accurately mentions `gd-tools-editor`; `docs/PERFORMANCE_ROADMAP.md` maps RM-26 F9/NFR-1 gaps to RM-31/RM-32/RM-33; `git diff --name-only` limited to planned files
- **Status:** pending

- [ ] **P1.T1: Remove completed RM-26 row from roadmap** - covers: FR-1, AC-1
  - [ ] **P1.T1.1: Delete only the RM-26 row from the Next bucket in `conductor/roadmap.md`** - preserve headers, adjacent rows, and `<!-- next-rm-id: 34 -->`
  - [ ] **P1.T1.2: Verify no `| RM-26 |` row remains and roadmap table structure is intact**
- [ ] **P1.T2: Promote TESTING_STRATEGY out of draft** - covers: FR-3, AC-3
  - [ ] **P1.T2.1: Update version/date/status in `docs/TESTING_STRATEGY.md` to a current non-draft v1.0.0-aligned header and remove draft wording**
- [ ] **P1.T3: Correct ARCHITECTURE editor-integration limitation** - covers: FR-4, AC-4
  - [ ] **P1.T3.1: Replace "No editor integration" in `docs/ARCHITECTURE.md` with accurate optional `gd-tools-editor` addon/dock/heatmap wording verified against `docs/USER_GUIDE.md` Section 7 and the bundled addon**
- [ ] **P1.T4: Cross-reference RM-26 accepted debt in performance roadmap** - covers: FR-5, AC-5
  - [ ] **P1.T4.1: Add explicit follow-up mapping in `docs/PERFORMANCE_ROADMAP.md` from RM-26 F9 per-worker integrity-hash cost and remaining NFR-1 gaps to RM-31/RM-32/RM-33 and archived review/benchmark evidence; do not create an issue**
- [ ] **P1.T5: Verify Phase 1 static checks and diff scope** - covers: AC-1, AC-3, AC-4, AC-5, AC-6, NFR-1, NFR-3, NFR-4
  - [ ] **P1.T5.1: Run `ruff check src/ tests/` and `black --check src/ tests/`**
  - [ ] **P1.T5.2: Run content/grep assertions and confirm `git diff --name-only` contains only Phase 1 Touches paths plus allowed conductor track state**

<!--
The primary appends after acceptance:
**Result:** verified
**Checkpoint:** <short-sha>
**Evidence:** conductor/tracks/20261222-debt-docs-cleanup/verification/phase-1.md
-->

## Phase 2: RM-30 live CI evidence closure

- **Goal:** Capture existing completed green post-RM-30 CI evidence into the archived RM-30 phase-3 verification and close the pending AC/NFR rows honestly.
- **Depends on:** none
- **Covers:** FR-2, AC-2, AC-6, NFR-1, NFR-2, NFR-3, NFR-4
- **Touches:** `conductor/archive/20261221-ci-godot-cache-xdist/verification/phase-3.md`
- **Verification:** `gh run view`/job-log extraction recorded in the phase evidence; content assertions: run IDs/URLs/SHAs, per-job wall times, cache hit/miss facts, runner-minute total+methodology, actual-vs-baseline comparison, and pending-watch wording removed in archived `phase-3.md`; `ruff check src/ tests/ && black --check src/ tests/`; `git diff --name-only` limited to planned files
- **Status:** pending

- [ ] **P2.T1: Select existing green post-RM-30 CI run(s) and capture timing data** - covers: FR-2, AC-2, NFR-2
  - [ ] **P2.T1.1: Query completed green CI runs after RM-30 (candidates `50968579280`, `50961490950`, `50905484037`) and record run ID(s), URL(s), commit SHA(s), and date(s)**
  - [ ] **P2.T1.2: Extract per-job wall times and compute runner-minute total using a stated sum-of-completed-job-durations methodology**
- [ ] **P2.T2: Capture Godot cache hit/miss log evidence** - covers: FR-2, AC-2, NFR-2
  - [ ] **P2.T2.1: Inspect `Install Godot` step logs per OS/Godot version in the selected run(s) and record observed hit/miss facts without inference**
  - [ ] **P2.T2.2: Note any missing/ambiguous cells and include additional existing green repeat-run evidence where available**
- [ ] **P2.T3: Update archived `phase-3.md` evidence and AC/NFR statuses** - covers: FR-2, AC-2, NFR-2
  - [ ] **P2.T3.1: Append measured live-CI section with baseline/estimate vs actual comparison, per-job table, cache table, methodology, and run links**
  - [ ] **P2.T3.2: Update AC-2, AC-9, NFR-1, and FR-3 rows/notes to remove pending-watch wording while recording honest shortfalls and evidence paths**
- [ ] **P2.T4: Verify Phase 2 evidence and diff scope** - covers: AC-2, AC-6, NFR-1, NFR-2, NFR-3, NFR-4
  - [ ] **P2.T4.1: Run grep/content assertions for required run metadata, timings, cache facts, and removed pending text in archived `phase-3.md`**
  - [ ] **P2.T4.2: Run static checks and confirm `git diff --name-only` contains only Phase 2 Touches path plus allowed conductor track state**

<!--
The primary appends after acceptance:
**Result:** verified
**Checkpoint:** <short-sha>
**Evidence:** conductor/tracks/20261222-debt-docs-cleanup/verification/phase-2.md
-->

<!--
Review fixes are appended by `conductor-review` as:

## Phase R1: Review Fixes

- **Goal:** Resolve review findings ...
- **Depends on:** Phase 2
- **Covers:** review findings
- **Touches:** ...
- **Verification:** ...
- **Status:** pending

- [ ] **R1.T1: Resolve <finding ID>** - covers: <finding ID>
-->
