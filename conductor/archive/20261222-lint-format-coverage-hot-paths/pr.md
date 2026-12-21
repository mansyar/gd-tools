## Summary

Fixes `gd-tools` lint, format, coverage, and check hot paths without new runtime dependencies, CLI flags, or config keys: tool-version calls are cached, lint/format caches move to a SQLite WAL store with legacy JSON cleanup, multi-file lint/format/plan work uses a process pool, coverage reads/parses/summaries are deduplicated, and `gd-tools check` shares discovery and overlaps native tests (main thread) with sequential format+lint (daemon worker) while preserving deterministic buffered output and exit codes. Includes before/after benchmark evidence and honest documentation of remaining target shortfalls.

## Track

- **ID:** `20261222-lint-format-coverage-hot-paths`
- **Type:** `refactor`
- **Spec:** [`conductor/archive/20261222-lint-format-coverage-hot-paths/spec.md`](conductor/archive/20261222-lint-format-coverage-hot-paths/spec.md)
- **Plan:** [`conductor/archive/20261222-lint-format-coverage-hot-paths/plan.md`](conductor/archive/20261222-lint-format-coverage-hot-paths/plan.md)
- **Review:** [`conductor/archive/20261222-lint-format-coverage-hot-paths/review.md`](conductor/archive/20261222-lint-format-coverage-hot-paths/review.md)

## What happened

| Phase | Goal | Result | Checkpoint | Notes |
| --- | --- | --- | --- | --- |
| 1: Tool version caching, SQLite cache store, format --check safety skip | Cache tool versions, replace per-file JSON caches with fail-open SQLite WAL store, skip safety validation in format `--check` | verified | `98eeea7b` | Captured baseline benchmarks before source edits; later fixed format safety lock race under primary verification (`f5962401` rework) |
| 2: ProcessPoolExecutor for lint, format, and coverage plan generation | Parallelize uncached multi-file work with module-level workers on Windows spawn | verified | `15da31b1` | Process pool only for `jobs > 1` and >=4 pending files; cache reads/writes stay in parent in discovery order |
| 3: Coverage read/parse/summary deduplication | Read coverage/plan files once and reuse summaries across reporters and commands | verified | `017335e3` | Deviation accepted: minimal `coverage/reporter.py` helper additions outside Touches to satisfy P3.T4 |
| 4: Parallel check stages, shared discovery, documentation sync, and final benchmark evidence | Share discovery, overlap check stages with deterministic output, sync docs, record final benchmarks | verified | `9bf952db` | Integrated verification rework `a4ce2a79` fixed a stale default-path test monkeypatch; post-change benchmarks include honest shortfalls |
| R1: Review Fixes | Resolve review findings F1 (interrupt cleanup), F2 (shared discovery error capture), F3 (stale cache docs) | verified | `360dec08` | Docs updated in `docs/ARCHITECTURE.md` and `conductor/tech-stack.md` (`a223afb5`); recorded in `verification/phase-R1.md` |

## Requirements

- [x] `FR-1` — Cache `gdtoolkit` tool-version lookups per process with lru_cache and `"unknown"` fallback (tests: `tests/unit/test_lint_runner.py`, `tests/unit/test_format_runner.py`, `tests/unit/test_plan_generator.py`)
- [x] `FR-2` — Store lint/format caches in SQLite WAL with validation, busy timeout, fail-open behavior, and legacy JSON cleanup (tests: `tests/unit/test_cache_store.py`, `tests/unit/test_clean.py`; evidence: `verification/phase-1.md`)
- [x] `FR-3` — Skip `check_formatting_safety` in format `--check` mode while keeping lock-safe safety checks in write/diff modes (tests: `tests/unit/test_format_runner.py`)
- [x] `FR-4` — Use `ProcessPoolExecutor` with picklable module workers, per-worker gdtoolkit import, threshold, chunking, and discovery-order parity (tests: `tests/unit/test_lint_runner.py`, `tests/unit/test_format_runner.py`, `tests/unit/test_plan_generator.py`, integration lint/format tests)
- [x] `FR-5` — Share file discovery and overlap native tests with format+lint in `check` without `--fail-fast`, preserving buffered output, JSON/SARIF/github-actions/text formats, skip semantics, coverage addon, exit codes, and interrupt cleanup (tests: `tests/unit/test_check_command.py`, `tests/integration/test_check_cli.py`, `tests/unit/test_sarif.py`)
- [x] `FR-6` — Deduplicate coverage file reads, plan parses, baseline validation/save, and per-file/overall summary computation across commands and reporters (tests: `tests/unit/test_plan_generator.py`, `test_diff_reporter.py`, `test_html_reporter.py`, `test_terminal_reporter.py`, `test_coverage_cli_multi_format.py`, `test_native_command.py`, `test_coverage_patch_cli.py`)
- [x] `FR-7` — Record baseline and post-change benchmark evidence with honest shortfalls (evidence: `verification/benchmarks.md`; tests: `tests/performance/test_warm_cache_benchmark.py`)
- [x] `FR-8` — Synchronize affected documentation with implementation (files: `conductor/tech-stack.md`, `docs/TESTING_STRATEGY.md`, `docs/ARCHITECTURE.md`)
- [x] `NFR-1` — Performance outcomes measured and reported honestly (warm 2.3–2.6x vs 3x target; bundled cold 2.0–2.6x vs 6x–12x; synthetic-100 cold 0.48x–0.66x due to Windows spawn overhead; check bundled 3.93x cold / 6.94x warm; coverage 1.94x/1.27x)
- [x] `NFR-2` — Behavior parity and interrupt/determinism preservation (evidence: parity tests, interrupt regression, `verification/integrated.md`)
- [x] `NFR-3` — Cross-platform Windows spawn-safe workers and concurrent cache store (evidence: integration/parity tests)
- [x] `NFR-4` — Cache failures fail open without breaking lint/format (tests: corrupt/locked/unwritable store tests; `verification/phase-1.md`)
- [x] `NFR-5` — No new runtime dependencies, CLI flags, or config keys; stdlib only (`sqlite3`, `concurrent.futures`)
- [x] `AC-1` — Tool-version cache avoids repeated `importlib.metadata` calls
- [x] `AC-2` — SQLite cache store meets schema/cleanup/fail-open contract
- [x] `AC-3` — Format `--check` skips safety validation without unsafe write/diff behavior
- [x] `AC-4` — Process-pool results match serial results in discovery order
- [x] `AC-5` — Concurrent check output/order/exit codes/interrupt behavior match contract
- [x] `AC-6` — Coverage dedup preserves report/command output across formats
- [x] `AC-7` — Benchmarks documented with methodology and shortfalls
- [x] `AC-8` — Docs match SQLite/WAL/process-worker/check-concurrency implementation

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/ && black --check src/ tests/` | pass (all checks passed; 236 files unchanged) | `conductor/archive/20261222-lint-format-coverage-hot-paths/verification/integrated.md` |
| unit + integration | `CI=true pytest tests/unit tests/integration -q` | pass (2719 passed, 11 skipped; 94.37% coverage gate passed) | `conductor/archive/20261222-lint-format-coverage-hot-paths/verification/integrated.md` |
| e2e | `CI=true pytest -m e2e_smoke --no-cov -q` | pass (5 passed) | `conductor/archive/20261222-lint-format-coverage-hot-paths/verification/integrated.md` |
| performance | `GD_TOOLS_RUN_BENCHMARK=1 pytest tests/performance/test_warm_cache_benchmark.py -m slow --no-cov -q` | pass (4 passed) | `conductor/archive/20261222-lint-format-coverage-hot-paths/verification/integrated.md` |
| R1 targeted | `CI=true pytest tests/unit/test_check_command.py tests/integration/test_check_cli.py tests/unit/test_sarif.py tests/unit/test_native_command.py --no-cov -q` | pass (148 passed) | `conductor/archive/20261222-lint-format-coverage-hot-paths/verification/phase-R1.md` |

## Review

- **Verdict:** `PASS WITH FINDINGS`
- **Rounds:** 2
- **Fixed:** 5 findings (F1–F5)
- **Accepted/deferred:** 1 (Windows spawn overhead on tiny synthetic files documented as future roadmap candidate; NFR-1 partial by design)

## Deviations and risks

- Phase 3 added minimal helper changes in `src/gd_tools/coverage/reporter.py` outside `Touches` to satisfy per-file/overall summary reuse (accepted in review).
- Benchmark target shortfalls are documented honestly rather than masked: synthetic-100 cold runs regress due to Windows `ProcessPoolExecutor` spawn overhead; worker threshold remains `jobs > 1` and >=4 pending files per spec.
- Full unfiltered `pytest` (all non-smoke Godot E2E suites) was not run; configured static, unit, integration, e2e_smoke, and opt-in performance layers passed. ResourceWarnings about unclosed sqlite handles appeared as warnings only, no test failures.
- Completion commit is the last commit on the branch and touches only `conductor/**`; no post-merge commits.

## Follow-ups

- none (Windows spawn overhead for tiny file sets is noted in `review.md` debt for a future roadmap item).

## Rollback

```bash
# Merge commit
git revert --no-edit -m 1 <merge-commit>

# Squash commit
git revert --no-edit <squash-commit>
```

No data migration or feature flag is required. Existing legacy `<key>.json` cache files are cleaned up automatically on first cache open; reverting restores old JSON cache behavior on subsequent runs.
