# Review: Fix lint/format/coverage cache hot paths and add ProcessPoolExecutor + parallel check stages

- **Track:** `20261222-lint-format-coverage-hot-paths`
- **Type:** `refactor`
- **Branch:** `refactor/20261222-lint-format-coverage-hot-paths`
- **Range:** `262c17e1..1f7c3b04`
- **Date:** `2026-12-22T03:30:32+11:00`
- **Verdict:** `BLOCK`

## Summary

Implementation and tests are largely solid: all evidenced checks pass at `1f7c3b04`, cache store, tool-version caching, format `--check` safety skip, process workers, coverage deduplication, and buffered concurrent output are in place. One High finding blocks: the default non-fail-fast `check` path runs the native test stage on a non-main thread, breaking the documented main-thread interrupt/SIGTERM cleanup contract and blocking on join after Ctrl+C. One Medium (shared discovery errors escape stage error capture) and one Low (stale cache docs in `docs/ARCHITECTURE.md`) are also recorded. Review volume strategy: Large (28 non-conductor files, 4124 insertions, 680 deletions) — per-phase checkpoint diffs reviewed plus cross-phase integration diff.

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | pass | `verification/integrated.md` (`1f7c3b04`, reused under freshness rule) |
| static | `black --check src/ tests/` | pass | `verification/integrated.md` |
| test (unit+integration) | `CI=true pytest tests/unit tests/integration -q` | pass | `verification/integrated.md` (2716 passed, 11 skipped, 94.34% coverage gate passed) |
| e2e | `CI=true pytest -m e2e_smoke --no-cov -q` | pass | `verification/integrated.md` (5 passed) |
| performance | `GD_TOOLS_RUN_BENCHMARK=1 pytest tests/performance/test_warm_cache_benchmark.py -m slow --no-cov -q` | pass | `verification/integrated.md` (4 passed) |
| targeted check | `CI=true pytest tests/unit/test_check_command.py tests/integration/test_check_cli.py tests/unit/test_sarif.py --no-cov -q` | pass | phase-4 / rework evidence (150 passed at `a4ce2a79`) |

## Requirements

| ID | Implemented by | Verified by | Status |
| --- | --- | --- | --- |
| FR-1 | P1.T2.1, P1.T2.2, P2.T2.1 | tool-version cache tests in lint/format/plan_generator | covered |
| FR-2 | P1.T3.1, P1.T3.2, P1.T3.3 | SQLite/legacy/corrupt/locked/concurrent tests, clean tests, perf sqlite assertion | covered |
| FR-3 | P1.T4.1, P1.T4.2 | `--check` safety skip and lock tests | covered |
| FR-4 | P2.T1.1–P2.T2.3 | process threshold/chunk/error/parity tests (unit + integration) | covered |
| FR-5 | P4.T1.1–P4.T2.3 | overlap/order/error/shared-discovery tests | partial (F1, F2) |
| FR-6 | P3.T1.1–P3.T4.2 | single-read/parse/summary and parity tests across coverage modules | covered |
| FR-7 | P1.T1.1, P1.T1.2, P4.T4.1, P4.T4.2 | `verification/benchmarks.md`, perf test | covered |
| FR-8 | P4.T3.1, P4.T3.2 | tech-stack, TESTING_STRATEGY, stale-claim grep | partial (F3: ARCHITECTURE.md) |
| NFR-1 | P1–P4 | benchmark shortfalls documented | partial (honest documented shortfalls; no policy violation) |
| NFR-2 | P1–P4 | parity suites; interrupt edge untested | partial (F1) |
| NFR-3 | P1.T3.1, P2.T1.1, P2.T2.2 | concurrent cache and Windows spawn parity tests | covered |
| NFR-4 | P1.T3.1, P1.T3.2 | fail-open tests (corrupt, locked, unwritable) | covered |
| NFR-5 | P1.T2.1, P1.T3.1, P2.T1.1, P4.T1.1 | pyproject unchanged, stdlib sqlite3 only, additive optional keywords | covered |
| AC-1 | P1.T2.1, P1.T2.2 | tool-version cache tests | covered |
| AC-2 | P1.T3.1–P1.T3.3 | SQLite/legacy/corrupt/locked/concurrent/clean tests | covered |
| AC-3 | P1.T4.1, P1.T4.2 | format `--check` safety skip/lock tests | covered |
| AC-4 | P2.T1.3, P2.T2.3 | process parity tests | covered |
| AC-5 | P4.T1.2, P4.T2.3 | check overlap/ordering/error/fail-fast/shared-discovery tests | partial (F1, F2) |
| AC-6 | P3.T1.2–P3.T4.2 | coverage dedup tests | covered |
| AC-7 | P1.T1.2, P4.T4.1 | benchmarks.md | covered |
| AC-8 | P4.T3.1, P4.T3.2 | docs sync | partial (F3) |

## Findings

### Critical

- <none>

### High

- **F1 — Concurrent check breaks native test interrupt/SIGTERM cleanup**
  - **File:** `src/gd_tools/commands/check.py:866-915`
  - **What:** In non-fail-fast mode the native test stage runs on a non-main thread. `run_native_test_command` (`native_test/command.py:110`) and `_sigterm_as_interrupt` (`native_test/orchestrator.py:80`) install SIGTERM->KeyboardInterrupt handlers only on the main thread, and the main thread's interrupt `finally` re-joins the still-running non-daemon test thread (lines 912-913). Ctrl+C does not interrupt the test thread and the join blocks until Godot suites finish or time out; SIGTERM terminates without native cleanup.
  - **Why:** Regresses the documented interrupt contract (kill in-flight Godot trees, publish incomplete index, exit 130) in the new default `gd-tools check` mode; spec Edge Cases explicitly require check signal/KeyboardInterrupt behavior preserved.
  - **Fix:** Preserve main-thread signal handling: either run the native test stage on the main thread with sequential format+lint on a background thread (buffering preserves format/lint/test order), or add a main-thread SIGTERM handler plus thread-safe abort event checked by the native orchestrator/process registry so Godot trees are killed; never block indefinitely on `test_thread.join()` in the interrupt path.
  - **Requirement:** FR-5 / NFR-2
  - **Test gap:** Add a unit test for non-fail-fast `check` where the test stage blocks and the main thread receives KeyboardInterrupt (or SIGTERM), asserting prompt propagation, cancellation/cleanup, restored output streams, and interrupt exit behavior matching serial/fail-fast semantics.

### Medium

- **F2 — Shared discovery runs outside stage error capture**
  - **File:** `src/gd_tools/commands/check.py:818-824`
  - **What:** `_discover_shared_files(config, search_paths, ...)` is invoked before the stage runners and outside `try/except`. Previously discovery ran inside `run_format`/`run_lint`, whose stage wrappers converted failures into stage errors (exit code 2, JSON/SARIF envelope, stage error entry).
  - **Why:** A discovery failure now escapes as an uncaught exception, emitting no JSON/SARIF/github-actions report envelope and bypassing documented stage-error aggregation.
  - **Fix:** Wrap shared discovery in `try/except Exception` (or move it into the stage flow); on failure record an error stage for affected format/lint stage(s) with code 2 via `capture_error`/`_error_stage` and `finish(code)`.
  - **Requirement:** FR-5 / NFR-2
  - **Test gap:** Add a unit test patching `gd_tools.commands.check.discover_gd_files_many` to raise `OSError` and asserting `check --json` exits 2 with an error stage and valid JSON envelope.

### Low

- **F3 — `docs/ARCHITECTURE.md` still documents per-file JSON caches**
  - **File:** `docs/ARCHITECTURE.md:1620-1650`
  - **What:** Caching Architecture still describes per-file cache entries and `.gd-tools/cache/{lint,format}/<key>.json` atomic JSON writes, omitting SQLite WAL, legacy JSON cleanup, process workers, and check concurrency.
  - **Why:** FR-8/AC-8 require directly affected current docs to match implementation without stale per-file JSON cache claims.
  - **Fix:** Update Caching Architecture rows/prose to `.gd-tools/cache/{lint,format}/cache.sqlite3` (SQLite WAL via `ToolCacheStore`, path-keyed entries with hash/tool-version/config/max-line validation, fast hit on mtime_ns+size, legacy `*.json` cleanup on open, fail-open, atomic transactions, ProcessPoolExecutor only for `jobs > 1` and >=4 pending files).
  - **Requirement:** FR-8 / AC-8
  - **Test gap:** none (documentation).

## Overrides

- <none>

## Plan compliance

All four phases verified with checkpoints recorded in `plan.md` (`P1 98eeea7b`, `P2 15da31b1`, `P3 017335e3`, `P4 9bf952db`) and integrated rework `a4ce2a79` fixed the stale default-path test monkeypatch. Documented deviations accepted: Phase 3 `coverage/reporter.py` helper additions (outside Touches, minimal necessary for P3.T4); `.conductor/evidence/bench/plan_bench.py` `__main__` guard for Windows spawn (gitignored). P4.T3.2 doc grep was limited to two docs, leaving F3. Full unfiltered pytest (all Godot E2E) was not run; configured static, unit, integration, e2e_smoke, and performance layers passed at `1f7c3b04`.

## Out of scope

- `docs/PERFORMANCE_ROADMAP.md` RM-28 historical problem-statement wording (per-file JSON caches / ThreadPoolExecutor) is a historical description, acceptable to leave.
- NFR-1 shortfalls (warm 2.3-2.6x vs 3x; bundled cold 2.0-2.6x vs 6x-12x; synthetic-100 cold 0.48x-0.66x due to Windows process pool spawn overhead) are honestly recorded in `verification/benchmarks.md`; no threshold change permitted beyond `jobs > 1` and >=4 pending files.
- Metadata pre-review bookkeeping fields excluded from code review.

## Debt

- Windows spawn overhead dominates very small per-file work at >=4 files (synthetic-100 cold regressions); revisit only under a future roadmap item, not in this track.
- Native test interrupt wiring assumes test stage runs on the main thread; concurrent check (F1) needs an explicit abort path or main-thread test execution (fixed in R1).

## Doc sync

`pending` — post-review sync will confirm after R1.

## History

| Round | Verdict | Critical | High | Medium | Low | Fixed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | BLOCK | 0 | 1 | 1 | 1 | 0 |
