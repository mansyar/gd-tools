# Phase 2 Verification — RM-30 live CI evidence closure

- **Track:** 20261222-debt-docs-cleanup
- **Phase:** 2 — RM-30 live CI evidence closure
- **Date:** 2026-12-22
- **Branch:** chore/20261222-debt-docs-cleanup
- **Base commit:** c8402f98120df727547cf99178ecab40e90eff3e
- **Head commit:** 85299e72e9a12ef7e5e2b6615672d02cf0d90fbb (task commit before this evidence commit)
- **Result:** verified

## Commands

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| CI evidence | `gh run view 50961490950 --json databaseId,url,headSha,createdAt,updatedAt,conclusion,event,headBranch,displayTitle,jobs` | 0 | 27/27 jobs `success`; wall 619 s (10.32 min); sum of job durations 2621 s (43.68 runner-min) |
| CI evidence | `gh run view 50905484037 --json databaseId,url,headSha,createdAt,updatedAt,conclusion,event,headBranch,displayTitle,jobs` | 0 | 27/27 jobs `success`; wall 1740 s (29.00 min); sum of job durations 2538 s (42.30 runner-min) |
| CI evidence | `gh run view 50968579280 --json databaseId,url,headSha,createdAt,updatedAt,conclusion,event,headBranch,displayTitle,jobs` | 0 | 27/27 jobs `success`; wall 3288 s (54.80 min); sum of job durations 2590 s (43.17 runner-min) |
| CI log evidence | `gh run view 50961490950 --log` (saved to `.conductor/evidence/phase2-run-50961490950.log`) | 0 | 18/18 Godot cells `Cache restored from key: godot-...`; 0 miss/saved lines; 0 `Downloading https` / 0 `Installed Godot` lines; expected Godot version output present |
| CI log evidence | `gh run view 50905484037 --log` (saved to `.conductor/evidence/phase2-run-50905484037.log`) | 0 | 18/18 Godot cells `Cache restored from key: godot-...`; 0 miss/saved lines; 0 `Downloading https` / 0 `Installed Godot` lines |
| CI log evidence | Per-job `gh run view 50968579280 --job <id> --log` for the 18 Stage 2/3 jobs | 0 | 18/18 Godot cells `Cache restored from key: godot-...`; 0 miss/saved lines |
| content | PowerShell assertions on archived `phase-3.md` (run IDs/URLs/SHAs, 27 per-job rows, runner-minute total/methodology, cache facts, actual-vs-baseline section, AC/FR/NFR notes, no `pending`/post-PR watch wording) | 0 | all assertions true after narrowing the per-job-row regex to exclude the category summary row |
| static | `ruff check src/ tests/` (separate synchronous run) | 0 | All checks passed! |
| static | `black --check src/ tests/` (separate synchronous run) | 0 | 243 files would be left unchanged |
| scope | `git diff --name-only c8402f98..HEAD` after evidence commit | 0 | only `conductor/archive/20261221-ci-godot-cache-xdist/verification/phase-3.md` and `conductor/tracks/20261222-debt-docs-cleanup/verification/phase-2.md` |

## Acceptance Criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| FR-2 | Append live CI evidence for RM-30 to archived `phase-3.md`: run IDs/URLs/SHAs/dates, per-job wall times, cache hit/miss facts, runner-minute total with methodology, actual-vs-baseline comparison; update AC-2, AC-9, NFR-1, and FR-3 evidence/status cells to close pending-watch items honestly. | Archived `phase-3.md` gains "Live Post-RM-30 CI Evidence" with three runs (`50961490950`, `50905484037`, `50968579280`), 27-row per-job table, Godot cache table, methodology, actual-vs-baseline table, and honest shortfall note; AC-2/AC-9 statuses and FR-3/NFR-1 notes updated; all pending/post-PR watch wording removed (assertion passes). | pass |
| AC-2 | Archived RM-30 `verification/phase-3.md` includes run metadata, per-job timings, cache hit/miss facts, runner-minute methodology, actual-vs-baseline comparison, and updated AC-2/AC-9/NFR-1/FR-3 rows/notes with pending-watch wording removed and shortfalls reported honestly. | Same evidence as FR-2; AC-2 row now `passed (live verified)` with 54/54 cache hits across 3 runs and no download/install lines in completed logs; AC-9 row records runner-minute target met vs baseline estimate and wall-time shortfall; FR-3/NFR-1 paragraph updated; grep assertion confirms zero `pending` occurrences and zero post-PR watch wording. | pass |
| AC-6 | Final diff touches only planned archive path plus track evidence; static checks pass; no `src/` or test changes exist. | `git diff --name-only c8402f98120df727547cf99178ecab40e90eff3e..HEAD` shows `conductor/archive/20261221-ci-godot-cache-xdist/verification/phase-3.md` and `conductor/tracks/20261222-debt-docs-cleanup/verification/phase-2.md` only; `ruff` and `black` exit 0; no `src/`, tests, CI workflow, plan, spec, or metadata edits. | pass |
| NFR-1 | No `src/`, test, CI workflow, or runtime changes; diff limited to planned archive path and Conductor track state. | Diff scope command above; only the archived phase-3 evidence file and this track evidence file changed. | pass |
| NFR-2 | Every recorded CI metric traceable to a concrete run ID, commit SHA, job, and command/log; cache hits not inferred; measured shortfalls recorded honestly without editing baselines. | All facts in archived `phase-3.md` and below cite run IDs, URLs, commit SHAs, dates, job names, and `gh run view`/log output; cache facts read from `Cache restored from key:` lines (54/54 hits, 0 misses); baseline estimate left unchanged; wall-time shortfall (~3–5 min target missed; best 10.32 min) and runner-minute estimate caveat recorded explicitly. | pass |
| NFR-3 | Minimal surgical edits matching existing Markdown/project style; `ruff check src/ tests/` and `black --check src/ tests/` pass. | Only Markdown evidence edits; `ruff check src/ tests/` exit 0; `black --check src/ tests/` exit 0. | pass |
| NFR-4 | No secrets, credentials, or unrelated archive/rewrite changes are committed. | Diff contains only the two planned Markdown files; no credentials/secrets or unrelated edits; evidence logs contain public CI output only. | pass |

## Selected runs

All runs are completed green post-RM-30 pull-request runs (RM-30 merged in PR
#75, main `262c17e1dfde3102d1d2d810d1e54be1f475d1d1`, 2026-12-21). Values were
queried read-only with `gh run view`; no workflow runs, PRs, issues, comments,
or labels were created or modified.

| Role | Run ID | URL | Commit SHA | Date (UTC) | Event / branch | Conclusion | Wall time |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Representative | `50961490950` | https://github.com/mansyar/gd-tools/actions/runs/50961490950 | `fb6da3a9f123e1a612834de2900b4db3ee142787` | 2026-12-22 03:15:57 → 03:26:16 | `pull_request` / `feat/20261222-batched-native-test-workers` | success (27/27) | 619 s (10.32 min) |
| Repeat run | `50905484037` | https://github.com/mansyar/gd-tools/actions/runs/50905484037 | `89bf38434df53c7a83d26fd3add36e6c03a9e41c` | 2026-12-21 21:39:42 → 22:08:42 | `pull_request` / `refactor/20261222-lint-format-coverage-hot-paths` | success (27/27) | 1740 s (29.00 min) |
| Additional green run | `50968579280` | https://github.com/mansyar/gd-tools/actions/runs/50968579280 | `899d012d925b1298eceba5cce56cfb94f903a2c8` | 2026-12-22 04:03:37 → 04:58:25 | `pull_request` / `feat/20261222-batched-native-test-workers` | success (27/27) | 3288 s (54.80 min) |

## Methodology

- **Runner-minute total** = sum over all 27 completed jobs of
  `(completedAt − startedAt) / 60` from GitHub Actions run/job timestamps
  (`gh run view <id> --json ...`). It includes job setup/post steps and all
  matrix cells, excludes queue/scheduling gaps between jobs, and is a
  wall-duration sum rather than a GitHub billing-minutes calculation (no
  billing rounding or OS multipliers).
- **Workflow wall time** = `run.updatedAt − run.createdAt`; **active job span**
  = earliest job `startedAt` to latest job `completedAt`.
- **Per-job wall time** = `completedAt − startedAt`; **Install Godot step time**
  = duration of the `Install Godot` composite step in that job.

Category breakdown of the sum-of-job-durations metric:

| Category | Jobs | `50961490950` | `50905484037` | `50968579280` |
| --- | --- | --- | --- | --- |
| Stage 1 lint/format/unit | 1 | 73 s (1.22 min) | 72 s (1.20 min) | 46 s (0.77 min) |
| Unit matrix | 8 | 445 s (7.42 min) | 448 s (7.47 min) | 451 s (7.52 min) |
| Integration matrix | 9 | 1559 s (25.98 min) | 1369 s (22.82 min) | 1491 s (24.85 min) |
| E2E smoke matrix | 9 | 544 s (9.07 min) | 649 s (10.82 min) | 602 s (10.03 min) |
| **Total** | **27** | **2621 s (43.68 min)** | **2538 s (42.30 min)** | **2590 s (43.17 min)** |

Active job spans: `50961490950` = 607 s (10.12 min); `50905484037` = 1732 s
(28.87 min); `50968579280` = 3281 s (54.68 min).

## Actual vs baseline/estimate comparison

| Metric | Baseline | Post-change estimate | Actual (`50961490950`) | Outcome |
| --- | --- | --- | --- | --- |
| Job count | 28 (1 + 9 unit + 9 integration + 9 E2E) | 27 (1 + 8 + 9 + 9) | 27 (1 + 8 unit + 9 integration + 9 E2E) | met |
| Sum of job durations | 110–150 runner-min (assumption-based) | 65–85 runner-min (assumption-based) | **43.68 runner-min** (2621 s) | below estimate; 60.3–70.9% fewer vs baseline estimate |
| Workflow wall time | ~15–25 min typical; ~32 min observed PR #74 | target ~3–5 min | **10.32 min** (619 s; active span 10.12 min) | 67.8% lower than observed PR #74 wall time, but **misses ~3–5 min target** |
| Repeat-run sum of job durations | 110–150 runner-min (assumption-based) | 65–85 runner-min | `50905484037`: 42.30 runner-min; `50968579280`: 43.17 runner-min | consistent with representative run |
| Repeat-run workflow wall time | ~15–25 min typical; ~32 min observed PR #74 | target ~3–5 min | `50905484037`: 29.00 min; `50968579280`: 54.80 min | **wall-time target missed**; excess is macOS runner queue/scheduling gaps, not job durations |

Shortfall note: the ≥50% runner-minute reduction target is met only against the
assumption-based 110–150 baseline estimate (no measured baseline runner-minute
sum exists; PR #74's ~32 min was wall time). The ~3–5 min wall-time target was
not met on any observed run: best was 10.32 min (`50961490950`); repeat runs
were 29.00 min and 54.80 min because macOS matrix jobs sat queued (the
`50961490950` macOS unit jobs started at 03:22–03:23 UTC after a ~5 min gap,
and `50968579280` had a ~30 min scheduling gap), while individual job durations
stayed short (longest single job 230 s).

## Per-job wall times — representative run `50961490950`

All timestamps are UTC; `Install Godot` is `—` for jobs without that step.

| Job | Start (UTC) | End (UTC) | Wall (s) | Install Godot (s) |
| --- | --- | --- | --- | --- |
| Stage 1 - Lint, Format & Unit Tests | 2026-12-22 03:16:08 | 2026-12-22 03:17:21 | 73 | — |
| Unit Tests (macos-latest, Python 3.10) | 2026-12-22 03:17:24 | 2026-12-22 03:18:22 | 58 | — |
| Unit Tests (macos-latest, Python 3.11) | 2026-12-22 03:22:24 | 2026-12-22 03:22:55 | 31 | — |
| Unit Tests (macos-latest, Python 3.12) | 2026-12-22 03:23:06 | 2026-12-22 03:23:46 | 40 | — |
| Unit Tests (ubuntu-latest, Python 3.10) | 2026-12-22 03:18:10 | 2026-12-22 03:18:42 | 32 | — |
| Unit Tests (ubuntu-latest, Python 3.11) | 2026-12-22 03:17:28 | 2026-12-22 03:18:02 | 34 | — |
| Unit Tests (windows-latest, Python 3.10) | 2026-12-22 03:17:24 | 2026-12-22 03:19:19 | 115 | — |
| Unit Tests (windows-latest, Python 3.11) | 2026-12-22 03:17:24 | 2026-12-22 03:18:31 | 67 | — |
| Unit Tests (windows-latest, Python 3.12) | 2026-12-22 03:17:26 | 2026-12-22 03:18:34 | 68 | — |
| Stage 2 - Integration Tests (4.5.2, macos-latest) | 2026-12-22 03:22:25 | 2026-12-22 03:26:15 | 230 | 6 |
| Stage 2 - Integration Tests (4.5.2, ubuntu-latest) | 2026-12-22 03:17:43 | 2026-12-22 03:20:07 | 144 | 4 |
| Stage 2 - Integration Tests (4.5.2, windows-latest) | 2026-12-22 03:17:24 | 2026-12-22 03:20:15 | 171 | 3 |
| Stage 2 - Integration Tests (4.6.1, macos-latest) | 2026-12-22 03:22:25 | 2026-12-22 03:25:50 | 205 | 6 |
| Stage 2 - Integration Tests (4.6.1, ubuntu-latest) | 2026-12-22 03:17:40 | 2026-12-22 03:20:11 | 151 | 3 |
| Stage 2 - Integration Tests (4.6.1, windows-latest) | 2026-12-22 03:17:24 | 2026-12-22 03:20:11 | 167 | 3 |
| Stage 2 - Integration Tests (4.7.1, macos-latest) | 2026-12-22 03:19:46 | 2026-12-22 03:23:04 | 198 | 5 |
| Stage 2 - Integration Tests (4.7.1, ubuntu-latest) | 2026-12-22 03:17:27 | 2026-12-22 03:19:37 | 130 | 1 |
| Stage 2 - Integration Tests (4.7.1, windows-latest) | 2026-12-22 03:17:24 | 2026-12-22 03:20:07 | 163 | 4 |
| Stage 3 - E2E Smoke Tests (4.5.2, macos-latest) | 2026-12-22 03:22:24 | 2026-12-22 03:23:29 | 65 | 3 |
| Stage 3 - E2E Smoke Tests (4.5.2, ubuntu-latest) | 2026-12-22 03:17:28 | 2026-12-22 03:18:15 | 47 | 3 |
| Stage 3 - E2E Smoke Tests (4.5.2, windows-latest) | 2026-12-22 03:17:25 | 2026-12-22 03:18:54 | 89 | 4 |
| Stage 3 - E2E Smoke Tests (4.6.1, macos-latest) | 2026-12-22 03:22:57 | 2026-12-22 03:23:40 | 43 | 3 |
| Stage 3 - E2E Smoke Tests (4.6.1, ubuntu-latest) | 2026-12-22 03:17:27 | 2026-12-22 03:18:05 | 38 | 1 |
| Stage 3 - E2E Smoke Tests (4.6.1, windows-latest) | 2026-12-22 03:17:24 | 2026-12-22 03:18:32 | 68 | 3 |
| Stage 3 - E2E Smoke Tests (4.7.1, macos-latest) | 2026-12-22 03:18:26 | 2026-12-22 03:19:41 | 75 | 5 |
| Stage 3 - E2E Smoke Tests (4.7.1, ubuntu-latest) | 2026-12-22 03:18:24 | 2026-12-22 03:19:05 | 41 | 2 |
| Stage 3 - E2E Smoke Tests (4.7.1, windows-latest) | 2026-12-22 03:17:24 | 2026-12-22 03:18:42 | 78 | 3 |

All 27 jobs reported `conclusion: success`.

## Godot cache hit/miss evidence

Facts are read directly from the `Cache Godot binary` action output in each job
log (`Cache restored from key: ...` = hit; a miss would log
`Cache not found for input keys` and `Cache saved with key: ...`). Observed keys:

| OS (runner label) | Godot | Observed cache key | Integration (`50961490950`) | E2E (`50961490950`) | Install Godot step (s, integration / E2E) |
| --- | --- | --- | --- | --- | --- |
| Linux (`ubuntu-latest`) | 4.5.2 | `godot-Linux-X64-4.5.2` | hit — restored from key | hit — restored from key | 4 / 3 |
| Linux (`ubuntu-latest`) | 4.6.1 | `godot-Linux-X64-4.6.1` | hit — restored from key | hit — restored from key | 3 / 1 |
| Linux (`ubuntu-latest`) | 4.7.1 | `godot-Linux-X64-4.7.1` | hit — restored from key | hit — restored from key | 1 / 2 |
| Windows (`windows-latest`) | 4.5.2 | `godot-Windows-X64-4.5.2` | hit — restored from key | hit — restored from key | 3 / 4 |
| Windows (`windows-latest`) | 4.6.1 | `godot-Windows-X64-4.6.1` | hit — restored from key | hit — restored from key | 3 / 3 |
| Windows (`windows-latest`) | 4.7.1 | `godot-Windows-X64-4.7.1` | hit — restored from key | hit — restored from key | 4 / 3 |
| macOS (`macos-latest`) | 4.5.2 | `godot-macOS-ARM64-4.5.2` | hit — restored from key | hit — restored from key | 6 / 3 |
| macOS (`macos-latest`) | 4.6.1 | `godot-macOS-ARM64-4.6.1` | hit — restored from key | hit — restored from key | 6 / 3 |
| macOS (`macos-latest`) | 4.7.1 | `godot-macOS-ARM64-4.7.1` | hit — restored from key | hit — restored from key | 5 / 5 |

Cache facts by run:

| Run | Godot cells inspected | Hits | Misses / saves logged | Download-step evidence |
| --- | --- | --- | --- | --- |
| `50961490950` | 18 (9 integration + 9 E2E) | 18 | 0 | 0 `Downloading https` lines and 0 `Installed Godot` lines in the full run log; `Verify Godot installation` printed expected versions (for example `4.5.2.stable.official.6ce3de25a`, `4.6.1.stable.official.14d19694e`, `4.7.1.stable.official.a13da4feb`) |
| `50905484037` | 18 (9 integration + 9 E2E) | 18 | 0 | 0 `Downloading https` lines and 0 `Installed Godot` lines in the full run log; `Verify Godot installation` version output present |
| `50968579280` | 18 (9 integration + 9 E2E; per-job logs) | 18 | 0 | Cache restore lines confirmed per job; full-run log was not fetched in one request (narrowed to per-job logs) |

No cell was missing or ambiguous: all 54 integration/E2E Godot cells across the
three runs restored from their expected OS/arch/version key. The additional run
`50968579280` had a ~30-minute macOS runner queue gap (wall 54.80 min) but its
sum of job durations remained consistent (43.17 runner-min).

## Evidence Paths

- `conductor/archive/20261221-ci-godot-cache-xdist/verification/phase-3.md` (updated)
- `conductor/tracks/20261222-debt-docs-cleanup/verification/phase-2.md` (this report)
- `.conductor/evidence/phase2-run-50961490950.log` (gitignored raw log)
- `.conductor/evidence/phase2-run-50905484037.log` (gitignored raw log)
- `.github/workflows/ci.yml` (read-only reference)
- `.github/actions/install-godot/action.yml` (read-only reference)

## Deviations

- None. Only the planned Touches file
  (`conductor/archive/20261221-ci-godot-cache-xdist/verification/phase-3.md`)
  and this evidence file were modified/committed; raw logs were written under
  gitignored `.conductor/evidence/`.

## Notes

- Task-level commit: `85299e72` (archived RM-30 `phase-3.md` live CI evidence
  and closed AC/NFR statuses). This evidence file is committed separately.
- Static checks were run as separate synchronous PowerShell commands with
  recorded exit codes; both exited 0.
- The initial content-assertion regex for the per-job table matched 28 rows
  because it also matched the category-breakdown summary row; it was narrowed
  to the exact job-name prefixes and the final assertion passed with 27 rows.
- Read-only `gh` commands only were used; no workflow runs, PRs, issues,
  comments, labels, or other external resources were created or modified, and
  no general web browsing was performed.
- No `src/`, test, CI workflow, runtime, plan, spec, metadata, or product-doc
  changes were made.

## Primary verification

Verified independently by the primary session on 2026-12-22:

- **Result:** verified. Working tree clean at `8e9411350bc33fd259f42c7a77983eb96192924d`; both reported commits (`85299e72`, `8e941135`) are present.
- **Diff scope:** `git diff --name-only c8402f98..HEAD` lists only `conductor/archive/20261221-ci-godot-cache-xdist/verification/phase-3.md` and `conductor/tracks/20261222-debt-docs-cleanup/verification/phase-2.md`; no `src/`, test, workflow, plan, spec, or metadata changes.
- **Static checks (re-run):** `ruff check src/ tests/` exit 0; `black --check src/ tests/` exit 0 (243 files unchanged).
- **Live GitHub spot-checks (re-run):** `gh run view` confirms all three runs are `success` with 27/27 successful jobs: `50961490950` wall 619 s / job-sum 2621 s, `50905484037` wall 1740 s / job-sum 2538 s, `50968579280` wall 3288 s / job-sum 2590 s, with the recorded head SHAs.
- **Log spot-checks (re-run):** saved raw logs for `50961490950` and `50905484037` each contain 18 `Cache restored from key: godot-` hits, 0 miss/save lines, and 0 `Downloading https` / `Installed Godot` lines.
- **Content assertions (re-run):** archived `phase-3.md` contains all three run IDs, URLs, representative SHA, methodology, runner-minute totals, 54/54 cache hits, honest shortfall note, exactly 27 per-job table rows, and zero `pending` / `post-PR watch` / `to be confirmed` wording.
- **Guard exception:** `phase_guard.py` flags `conductor/archive/20261221-ci-godot-cache-xdist/verification/phase-3.md` as a generic `conductor/**` state violation. Accepted as a plan-authorized exception because Phase 2's Touches explicitly names that archived evidence file for FR-2; the edit is limited to appending live evidence and closing AC-2/AC-9/NFR-1/FR-3 notes.
- **Evidence quality:** report matches the template, includes commands, acceptance criteria, selected runs, methodology, representative per-job table, cache facts, evidence paths, deviations, and notes.
