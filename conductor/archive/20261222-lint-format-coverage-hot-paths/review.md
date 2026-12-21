# Review: Fix lint/format/coverage cache hot paths and add ProcessPoolExecutor + parallel check stages

- **Track:** `20261222-lint-format-coverage-hot-paths`
- **Type:** `refactor`
- **Branch:** `refactor/20261222-lint-format-coverage-hot-paths`
- **Range:** `262c17e1..35164e02`
- **Date:** `2026-12-22`
- **Verdict:** `PASS WITH FINDINGS`

## Summary

Round 1 blocked on one High (F1: non-fail-fast `check` ran native tests on a non-main thread, breaking SIGTERM/interrupt cleanup), one Medium (F2: shared discovery errors escaped stage error capture), and one Low (F3: stale `docs/ARCHITECTURE.md` per-file JSON cache docs). Review Fixes Phase R1 (`360dec08`) resolved F1/F2/F3 with regression tests and updated docs; `conductor/tech-stack.md` was corrected in `a223afb5`; integrated verification was re-run at the R1 tree and passed (`35164e02`). Round 2 delta re-review confirmed all three original findings fixed with no new code defects, and raised two Low evidence-prose inconsistencies (F4/F5) in `verification/phase-R1.md`, which were corrected during post-review doc sync. No Critical/High/Medium findings remain. Review volume strategy: Large (28 non-conductor files in round 1) — per-phase checkpoint diffs plus cross-phase integration diff, then delta re-review of `363bc978..35164e02`.

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | pass | `verification/integrated.md` at `35164e02` (reused; code tree `360dec08`) |
| static | `black --check src/ tests/` | pass | `verification/integrated.md` (236 files unchanged) |
| test (unit+integration) | `CI=true pytest tests/unit tests/integration -q` | pass | `verification/integrated.md` (2719 passed, 11 skipped, 94.37% coverage gate passed) |
| e2e | `CI=true pytest -m e2e_smoke --no-cov -q` | pass | `verification/integrated.md` (5 passed) |
| performance | `GD_TOOLS_RUN_BENCHMARK=1 pytest tests/performance/test_warm_cache_benchmark.py -m slow --no-cov -q` | pass | `verification/integrated.md` (4 passed) |
| targeted R1 | `CI=true pytest tests/unit/test_check_command.py tests/integration/test_check_cli.py tests/unit/test_sarif.py tests/unit/test_native_command.py --no-cov -q` | pass | `verification/phase-R1.md` / `integrated.md` (148 passed) |

## Requirements

| ID | Implemented by | Verified by | Status |
| --- | --- | --- | --- |
| FR-1 | P1.T2.1, P1.T2.2, P2.T2.1 | tool-version cache tests in lint/format/plan_generator | covered |
| FR-2 | P1.T3.1, P1.T3.2, P1.T3.3 | SQLite/legacy/corrupt/locked/concurrent tests, clean tests, perf sqlite assertion | covered |
| FR-3 | P1.T4.1, P1.T4.2 | `--check` safety skip and lock tests | covered |
| FR-4 | P2.T1.1–P2.T2.3 | process threshold/chunk/error/parity tests (unit + integration) | covered |
| FR-5 | P4.T1.1–P4.T2.3, R1.T1, R1.T2 | overlap/order/error/interrupt/shared-discovery tests | covered |
| FR-6 | P3.T1.1–P3.T4.2 | single-read/parse/summary and parity tests across coverage modules | covered |
| FR-7 | P1.T1.1, P1.T1.2, P4.T4.1, P4.T4.2 | `verification/benchmarks.md`, perf test | covered |
| FR-8 | P4.T3.1, P4.T3.2, R1.T3 | `docs/ARCHITECTURE.md`, `conductor/tech-stack.md` (`a223afb5`), `docs/TESTING_STRATEGY.md` | covered |
| NFR-1 | P1–P4 | benchmark shortfalls documented | partial (honest documented shortfalls; no policy violation) |
| NFR-2 | P1–P4, R1.T1, R1.T2 | parity suites; interrupt regression `tests/unit/test_check_command.py:586`; discovery-error tests | covered |
| NFR-3 | P1.T3.1, P2.T1.1, P2.T2.2 | concurrent cache and Windows spawn parity tests | covered |
| NFR-4 | P1.T3.1, P1.T3.2 | fail-open tests (corrupt, locked, unwritable) | covered |
| NFR-5 | P1.T2.1, P1.T3.1, P2.T1.1, P4.T1.1 | pyproject unchanged, stdlib sqlite3 only, additive optional keywords | covered |
| AC-1 | P1.T2.1, P1.T2.2 | tool-version cache tests | covered |
| AC-2 | P1.T3.1–P1.T3.3 | SQLite/legacy/corrupt/locked/concurrent/clean tests | covered |
| AC-3 | P1.T4.1, P1.T4.2 | format `--check` safety skip/lock tests | covered |
| AC-4 | P2.T1.3, P2.T2.3 | process parity tests | covered |
| AC-5 | P4.T1.2, P4.T2.3, R1.T1, R1.T2 | check overlap/ordering/error/fail-fast/interrupt/shared-discovery tests | covered |
| AC-6 | P3.T1.2–P3.T4.2 | coverage dedup tests | covered |
| AC-7 | P1.T1.2, P4.T4.1 | benchmarks.md | covered |
| AC-8 | P4.T3.1, P4.T3.2, R1.T3 | docs sync | covered |

## Findings

### Critical

- <none>

### High

- **F1 — Concurrent check breaks native test interrupt/SIGTERM cleanup** — **fixed in `360dec08`**
  - **File:** `src/gd_tools/commands/check.py:871-949`
  - **What:** Round 1: non-fail-fast mode ran native test stage on a non-main thread, bypassing main-thread SIGTERM/KeyboardInterrupt handlers and blocking on join. Fix: native tests run on the main thread; sequential format+lint run on a daemon worker (`gd-tools-check-format-lint`); buffered output still emits in format, lint, test order; no blocking join on interrupt.
  - **Requirement:** FR-5 / NFR-2
  - **Test gap:** Closed — `tests/unit/test_check_command.py::test_check_non_fail_fast_interrupt_propagates_and_cleans_up` covers prompt KeyboardInterrupt propagation, main-thread execution, cleanup, and stream restoration in both modes.

### Medium

- **F2 — Shared discovery runs outside stage error capture** — **fixed in `360dec08`**
  - **File:** `src/gd_tools/commands/check.py:819-843, 958-972`
  - **What:** Round 1: `_discover_shared_files` could escape as an uncaught exception. Fix: wrapped in `try/except Exception`; failure synthesized as format/lint stage error outcomes (code 2) via `discovery_failure`, integrated with JSON/SARIF/github-actions error rendering and fail-fast attribution.
  - **Requirement:** FR-5 / NFR-2
  - **Test gap:** Closed — `test_check_shared_discovery_error_is_recorded_as_stage_error` and `test_check_fail_fast_shared_discovery_error_stops_sequence`.

### Low

- **F3 — `docs/ARCHITECTURE.md` still documents per-file JSON caches** — **fixed in `360dec08`**
  - **File:** `docs/ARCHITECTURE.md`
  - **What:** Round 1: Caching Architecture still described per-file `<key>.json` caches. Fix: updated to SQLite WAL `ToolCacheStore`, path-keyed validation, legacy JSON cleanup, fail-open behavior, transactional writes, and process-pool threshold, matching implementation.
  - **Requirement:** FR-8 / AC-8
  - **Test gap:** none (documentation).

- **F4 — Evidence cited squashed commit hash** — **fixed in post-review sync**
  - **File:** `conductor/tracks/20261222-lint-format-coverage-hot-paths/verification/phase-R1.md:8, 60`
  - **What:** Round 2: evidence cited `b043a4a1`, squashed into branch commit `360dec08`. Fix: replaced with `360dec08` and state commit `bd2ae9ee` reference.
  - **Requirement:** FR-7 / track evidence integrity
  - **Test gap:** none.

- **F5 — Stale tech-stack follow-up note in R1 evidence** — **fixed in post-review sync**
  - **File:** `conductor/tracks/20261222-lint-format-coverage-hot-paths/verification/phase-R1.md:54, 59`
  - **What:** Round 2: evidence still said `conductor/tech-stack.md` needed correction, though `a223afb5` already fixed it. Fix: evidence now states the correction landed in `a223afb5`.
  - **Requirement:** FR-8 / AC-8
  - **Test gap:** none.

## Overrides

- <none>

## Plan compliance

All four original phases plus Review Fixes Phase R1 are verified with checkpoints recorded in `plan.md` (`P1 98eeea7b`, `P2 15da31b1`, `P3 017335e3`, `P4 9bf952db`, `R1 360dec08`) and integrated rework `a4ce2a79` fixed the stale default-path test monkeypatch. Documented deviations accepted: Phase 3 `coverage/reporter.py` helper additions (outside Touches, minimal necessary for P3.T4); `.conductor/evidence/bench/plan_bench.py` `__main__` guard for Windows spawn (gitignored). R1 fixed F1/F2/F3; `conductor/tech-stack.md` corrected in `a223afb5`; integrated verification re-recorded in `35164e02`. Full unfiltered pytest (all Godot E2E) was not run; configured static, unit, integration, e2e_smoke, and performance layers passed on the R1 tree.

## Out of scope

- `docs/PERFORMANCE_ROADMAP.md` RM-28 historical problem-statement wording (per-file JSON caches / ThreadPoolExecutor) is a historical description, acceptable to leave.
- NFR-1 shortfalls (warm 2.3-2.6x vs 3x; bundled cold 2.0-2.6x vs 6x-12x; synthetic-100 cold 0.48x-0.66x due to Windows process pool spawn overhead) are honestly recorded in `verification/benchmarks.md`; no threshold change permitted beyond `jobs > 1` and >=4 pending files.
- Metadata pre-review bookkeeping fields excluded from code review.

## Debt

- Windows spawn overhead dominates very small per-file work at >=4 files (synthetic-100 cold regressions); revisit only under a future roadmap item, not in this track. (Carried from round 1.)

## Doc sync

`updated` — pre-review sync committed `conductor/tech-stack.md` and `docs/TESTING_STRATEGY.md` in Phase 4; R1 commit `360dec08` updated `docs/ARCHITECTURE.md`; `a223afb5` corrected `conductor/tech-stack.md`; post-review sync corrected F4/F5 in `verification/phase-R1.md` and set `metadata.doc_sync = "updated"`.

## History

| Round | Verdict | Critical | High | Medium | Low | Fixed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | BLOCK | 0 | 1 | 1 | 1 | 0 |
| 2 | PASS WITH FINDINGS | 0 | 0 | 0 | 2 | 5 (F1–F5) |
