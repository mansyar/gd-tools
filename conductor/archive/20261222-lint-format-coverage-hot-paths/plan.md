# Fix lint/format/coverage cache hot paths and add ProcessPoolExecutor + parallel check stages - Implementation Plan

> **Branch:** `refactor/20261222-lint-format-coverage-hot-paths`
> **Base:** `main` @ `262c17e1dfde3102d1d2d810d1e54be1f475d1d1`
>
> Phase states are `pending`, `in_progress`, `verified`, `failed`, or `blocked`.
> Only the primary agent writes this file. Phase subagents report results and the
> primary records them.

## Phase 1: Capture baseline, cache tool versions, SQLite WAL cache stores, and check-mode safety skip

- **Goal:** Warm lint/format runs hit persistent SQLite WAL caches with cached tool versions and no safety parse in `--check` mode; baseline timings are recorded before code changes.
- **Depends on:** none
- **Covers:** FR-1, FR-2, FR-3, FR-7, AC-1, AC-2, AC-3
- **Touches:** `src/gd_tools/lint_runner.py`, `src/gd_tools/format_runner.py`, `src/gd_tools/tool_cache_store.py` (new), `tests/unit/test_lint_runner.py`, `tests/unit/test_format_runner.py`, `tests/integration/test_lint_integration.py`, `tests/integration/test_format_integration.py`, `tests/unit/test_clean.py`, `conductor/tracks/20261222-lint-format-coverage-hot-paths/verification/`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_lint_runner.py tests/unit/test_format_runner.py tests/integration/test_lint_integration.py tests/integration/test_format_integration.py tests/unit/test_clean.py --no-cov -q`
- **Status:** verified

**Result:** verified
**Checkpoint:** 98eeea7b
**Evidence:** conductor/tracks/20261222-lint-format-coverage-hot-paths/verification/phase-1.md

- [x] **P1.T1: Capture pre-change baseline benchmarks before edits** - covers: FR-7
  - [x] **P1.T1.1:** Run and record base timings for warm lint, dirty/cold format check, cold lint, coverage plan generation, check, and coverage reporting on the bundled `src/**/*.gd` fixture and synthetic 100-file fixture using the commands/environment documented in `verification/benchmarks.md`.
  - [x] **P1.T1.2:** Record baseline commands, Python/Godot/gdtoolkit versions, file counts, and raw timings in `conductor/tracks/20261222-lint-format-coverage-hot-paths/verification/benchmarks.md`.
- [x] **P1.T2: Cache tool-version lookups for lint and format** - covers: FR-1
  - [x] **P1.T2.1:** Add a process-local `lru_cache(maxsize=1)` (or equivalent) for `(gd_tools version, gdtoolkit version)` with preserved `"unknown"` fallback and a test hook/cache_clear path.
  - [x] **P1.T2.2:** Add unit tests proving repeated file processing calls `importlib.metadata.version` at most once per process and that missing metadata still yields stable `"unknown"` keys.
- [x] **P1.T3: Replace per-file lint/format JSON caches with SQLite WAL stores** - covers: FR-2
  - [x] **P1.T3.1:** Add `src/gd_tools/tool_cache_store.py` using stdlib `sqlite3` with schema versioning, WAL mode, busy timeout, atomic transactions, fail-open error handling, legacy `*.json` best-effort cleanup, and testable connection/error seams.
  - [x] **P1.T3.2:** Integrate the store into `lint_runner.py` and `format_runner.py`, preserving cache identity fields, fast-hit no-read/no-rewrite behavior, corrupt entry handling, and `.gd-tools/cache/{lint,format}/` directory layout.
  - [x] **P1.T3.3:** Add unit/integration tests for warm hits, invalidation on file/config/max-line/tool-version changes, corrupt/locked/unwritable cache fail-open, concurrent processes, legacy JSON cleanup, and `clean --cache`/`--all` inventory/removal parity.
- [x] **P1.T4: Skip format safety validation in check mode** - covers: FR-3
  - [x] **P1.T4.1:** Gate `check_formatting_safety` so `--check` returns changed without calling it while write mode still calls it before writing.
  - [x] **P1.T4.2:** Add unit tests proving `check=True` skips safety validation and write mode still invokes it.

## Phase 2: ProcessPoolExecutor for lint, format, and coverage plan generation

- **Goal:** Multi-file cold lint, format, and coverage plan generation run across process workers with serial-order parity and small-batch/jobs=1 fallback; plan tool versions are cached too.
- **Depends on:** Phase 1
- **Covers:** FR-1, FR-4, AC-1, AC-4
- **Touches:** `src/gd_tools/lint_runner.py`, `src/gd_tools/format_runner.py`, `src/gd_tools/coverage/plan_generator.py`, `tests/unit/test_lint_runner.py`, `tests/unit/test_format_runner.py`, `tests/unit/test_plan_generator.py`, `tests/integration/test_lint_integration.py`, `tests/integration/test_format_integration.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_lint_runner.py tests/unit/test_format_runner.py tests/unit/test_plan_generator.py tests/integration/test_lint_integration.py tests/integration/test_format_integration.py --no-cov -q`
- **Status:** verified

**Result:** verified
**Checkpoint:** 15da31b1
**Evidence:** conductor/tracks/20261222-lint-format-coverage-hot-paths/verification/phase-2.md

- [x] **P2.T1: Add process workers for lint and format execution** - covers: FR-4
  - [x] **P2.T1.1:** Add module-level, picklable worker functions + `ProcessPoolExecutor` initializer that imports `gdtoolkit` once per worker, chunks uncached files, and returns results in discovery order; use it only when `jobs > 1`, >=4 uncached files, and aggregate pending source size is >=32 KiB (many-tiny-file batches stay serial), otherwise keep the serial path.
  - [x] **P2.T1.2:** Ensure cache writes and worker exceptions behave identically to serial runs (no deadlocks, no partial corrupt entries, deterministic ordering) across Windows spawn semantics.
  - [x] **P2.T1.3:** Add unit/integration tests for executor selection thresholds (file count and aggregate work), serial parity, discovery-order preservation, worker error propagation, and `jobs == 1`/`<4`/many-tiny-file serial behavior.
- [x] **P2.T2: Parallelize coverage plan parsing and cache plan tool versions** - covers: FR-1, FR-4
  - [x] **P2.T2.1:** Cache `plan_generator._tool_versions()` per process with the same fallback semantics and test coverage.
  - [x] **P2.T2.2:** Use process workers to parse changed/added files during `generate_plan_cached` when `jobs > 1`, >=4 files need parsing, and aggregate pending source size is >=32 KiB, preserving plan/meta cache semantics, skipped-file handling, and deterministic file order; keep serial path for small or many-tiny-file batches or `jobs == 1`.
  - [x] **P2.T2.3:** Add tests for cold multi-file plan parity serial vs process workers, threshold behavior, skipped/parse-error files, and cache sidecar equivalence.

## Phase 3: Coverage read/parse/summary deduplication

- **Goal:** Coverage plan generation, native command, baseline diffing, multi-format orchestration, and reporters avoid redundant reads/parses/git calls/summary recomputations while producing structurally equivalent outputs.
- **Depends on:** Phase 2
- **Covers:** FR-6, AC-6
- **Touches:** `src/gd_tools/coverage/plan_generator.py`, `src/gd_tools/coverage/orchestrator.py`, `src/gd_tools/coverage/diff_reporter.py`, `src/gd_tools/coverage/html_reporter.py`, `src/gd_tools/coverage/terminal_reporter.py`, `src/gd_tools/commands/coverage.py`, `src/gd_tools/native_test/command.py`, `tests/unit/test_plan_generator.py`, `tests/unit/test_diff_reporter.py`, `tests/unit/test_html_reporter.py`, `tests/unit/test_terminal_reporter.py`, `tests/unit/test_coverage_cli_multi_format.py`, `tests/unit/test_native_command.py`, `tests/unit/test_coverage_patch_cli.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_plan_generator.py tests/unit/test_diff_reporter.py tests/unit/test_html_reporter.py tests/unit/test_terminal_reporter.py tests/unit/test_coverage_cli_multi_format.py tests/unit/test_native_command.py tests/unit/test_coverage_patch_cli.py --no-cov -q`
- **Status:** verified

**Result:** verified
**Checkpoint:** 017335e3
**Evidence:** conductor/tracks/20261222-lint-format-coverage-hot-paths/verification/phase-3.md

- [x] **P3.T1: Eliminate redundant plan generation reads, parses, walks, and scans** - covers: FR-6
  - [x] **P3.T1.1:** Make cold rebuild read/hash each source once, parse cached `plan.json` once on warm hits, prune `test_dirs` inside `os.walk`, skip `_scan_annotations` when `"gd-tools:"` is absent, compact JSON separators, and optimize the O(P x V) `func_var_inf` scan.
  - [x] **P3.T1.2:** Add tests verifying single-read/single-parse behavior, annotation fast-path equivalence, unchanged plan semantics, compact JSON readability by all consumers, and parse-error/skipped-file parity.
- [x] **P3.T2: Reuse in-memory plans and single reads across coverage outputs** - covers: FR-6
  - [x] **P3.T2.1:** Make `native_test/command.py` reuse its in-memory plan instead of re-reading `plan.json`, and make `commands/coverage.py`/`coverage/orchestrator.py` read `plan.json` and `coverage.json` once across multi-format outputs.
  - [x] **P3.T2.2:** Add tests verifying read/parse counts and identical multi-format/JSON/SARIF/HTML/LCOV/Cobertura/diff outputs.
- [x] **P3.T3: Remove baseline temp-file round-trip and combine git metadata lookup** - covers: FR-6
  - [x] **P3.T3.1:** Validate baseline JSON in memory in `load_baseline`, parse once in `save_baseline`, and combine branch/commit `git rev-parse` calls; preserve missing-git and corrupt-baseline behavior.
  - [x] **P3.T3.2:** Add unit tests for corrupt baseline handling, save/load round-trip, and single git metadata call.
- [x] **P3.T4: Compute file summaries once and reuse overall summaries** - covers: FR-6
  - [x] **P3.T4.1:** Refactor HTML/terminal/diff reporters and orchestrator so per-file `FileSummary` objects are computed once and overall summaries derive from them instead of recomputing.
  - [x] **P3.T4.2:** Add tests proving report output parity and reduced `compute_summary`/`FileSummary` recomputation.

## Phase 4: Parallel check stages, shared discovery, documentation sync, and final benchmark evidence

- **Goal:** `gd-tools check` overlaps test with format+lint when fail-fast is off with deterministic output/exit codes, shares file discovery, docs match implementation, and final before/after benchmark evidence is recorded.
- **Depends on:** Phase 3
- **Covers:** FR-5, FR-7, FR-8, AC-5, AC-7, AC-8
- **Touches:** `src/gd_tools/commands/check.py`, `src/gd_tools/lint_runner.py`, `src/gd_tools/format_runner.py`, `src/gd_tools/file_discovery.py`, `tests/unit/test_check_command.py`, `tests/integration/test_check_cli.py`, `tests/unit/test_sarif.py`, `tests/performance/test_warm_cache_benchmark.py`, `conductor/tech-stack.md`, `docs/TESTING_STRATEGY.md`, `conductor/tracks/20261222-lint-format-coverage-hot-paths/verification/benchmarks.md`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_check_command.py tests/integration/test_check_cli.py tests/unit/test_sarif.py --no-cov -q && GD_TOOLS_RUN_BENCHMARK=1 pytest tests/performance/test_warm_cache_benchmark.py -m slow --no-cov -q`
- **Status:** verified

**Result:** verified
**Checkpoint:** 9bf952db
**Evidence:** conductor/tracks/20261222-lint-format-coverage-hot-paths/verification/phase-4.md

- [x] **P4.T1: Share one file-discovery pass between format and lint stages** - covers: FR-5
  - [x] **P4.T1.1:** Add an internal/shared file-list parameter or helper so `check` discovers matching `.gd` files once and passes them to both `run_format` and `run_lint` without changing their public defaults.
  - [x] **P4.T1.2:** Add tests proving discovery runs once and format/lint results on filtered/excluded paths are identical.
- [x] **P4.T2: Run the check test stage concurrently when fail-fast is off** - covers: FR-5
  - [x] **P4.T2.1:** Run format+lint and test concurrently when `--fail-fast` is off, buffering each stage's captured stdout/stderr and emitting sections in format, lint, test order; preserve JSON envelope, SARIF, github-actions, text output, skip flags, coverage-addon gate, and exit-code aggregation.
  - [x] **P4.T2.2:** Keep `--fail-fast` sequential with early exit and preserve stage exception handling in all modes.
  - [x] **P4.T2.3:** Add unit/integration tests with threads/barriers proving overlap, deterministic output/report ordering, error aggregation, skip flags, and fail-fast early exit.
- [x] **P4.T3: Update documentation for caches, process workers, and check concurrency** - covers: FR-8
  - [x] **P4.T3.1:** Update `conductor/tech-stack.md` notes and any stale `docs/TESTING_STRATEGY.md` references to describe SQLite WAL tool caches, cached tool versions, process-worker threshold/fallback, check concurrency, and legacy JSON cleanup.
  - [x] **P4.T3.2:** Grep docs for stale per-file JSON cache or serial-check claims and fix only directly affected statements.
- [x] **P4.T4: Capture post-change benchmarks and finalize before/after evidence** - covers: FR-7
  - [x] **P4.T4.1:** Re-run the baseline benchmark matrix on the final branch with identical commands/environment and append post-change timings, deltas, and speedup calculations to `verification/benchmarks.md`.
  - [x] **P4.T4.2:** Extend/adjust performance benchmark tests if needed to cover the new cache layout and process paths, and record any target shortfall with an explanation.


## Phase R1: Review Fixes

- **Goal:** Resolve review findings F1, F2, F3.
- **Depends on:** Phase 4
- **Covers:** F1, F2, F3
- **Touches:** `src/gd_tools/commands/check.py`, `src/gd_tools/native_test/command.py`, `src/gd_tools/native_test/orchestrator.py`, `tests/unit/test_check_command.py`, `tests/integration/test_check_cli.py`, `tests/unit/test_native_command.py`, `docs/ARCHITECTURE.md`, `conductor/tracks/20261222-lint-format-coverage-hot-paths/verification/phase-R1.md`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_check_command.py tests/integration/test_check_cli.py tests/unit/test_sarif.py tests/unit/test_native_command.py --no-cov -q`
- **Status:** verified

**Result:** verified
**Checkpoint:** 360dec08
**Evidence:** conductor/tracks/20261222-lint-format-coverage-hot-paths/verification/phase-R1.md

- [x] **R1.T1: Preserve main-thread interrupt/SIGTERM cleanup in concurrent check (F1)** — covers: F1
- [x] **R1.T2: Capture shared discovery failures as stage errors (F2)** — covers: F2
- [x] **R1.T3: Update ARCHITECTURE cache docs to SQLite WAL/process/concurrency (F3)** — covers: F3
