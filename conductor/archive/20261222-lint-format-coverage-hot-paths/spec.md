# Fix lint/format/coverage cache hot paths and add ProcessPoolExecutor + parallel check stages - Specification

> Requirements are stable. Once an `FR`, `NFR`, or `AC` ID is approved, do not
> renumber it. If a requirement is removed, mark it `Withdrawn` instead of
> deleting it.

## Overview

This track removes the remaining Python-side performance bottlenecks in
`gd-tools lint`, `format`, `check`, and coverage plan/reporting commands as
specified by RM-28 in `docs/PERFORMANCE_ROADMAP.md`. It replaces per-file JSON
cache thrash with SQLite WAL stores, caches tool-version metadata, avoids
redundant format-safety parses in `--check` mode, moves parse-heavy lint/format/
plan work to process workers for multi-file runs, parallelizes the independent
`check` stages, and removes redundant coverage reads, parses, and summary
recomputations. CLI behavior, report formats, output ordering, and exit codes
remain unchanged.

## Problem / Motivation

The local CLI startup path was improved in RM-27 and CI was improved in RM-30,
but core analysis commands still spend most of their time in avoidable Python
overhead and repeated work:

- On the 14 bundled GDScript addon files (~9.6K LOC), `lint_code` takes
  ~2,693 ms (~192 ms/file), `format_code` ~2,460 ms, and
  `check_formatting_safety` ~3,465 ms.
- Uncached `importlib.metadata.version("gdtoolkit")` is called once per file
  (~600 ms per 500 warm files).
- Per-file atomic JSON cache writes under `.gd-tools/cache/{lint,format}/`
  thrash on large projects, and lock-serialized `ThreadPoolExecutor` workers
  cannot use multiple cores because `gdtoolkit`/Lark parser state is shared.
- `gdtoolkit` plan parsing (`gd_parser.parse(gather_metadata=True)`) accounts for
  ~91.7% of cold coverage plan generation (~2,384 ms).
- `gd-tools check` runs format, lint, and test serially even without
  `--fail-fast`.
- Coverage plan generation, reporters, baseline diffing, and the native test
  command re-read/re-parse `plan.json`/`coverage.json`, re-hash source files, and
  recompute per-file/overall summaries multiple times.

If not solved, local edit-check loops and CI Stage 1/coverage reporting remain
dominated by Python overhead instead of useful analysis, and later roadmap items
(RM-33 native core, RM-31/RM-32 test-loop work) lose their low-risk Python
baseline.

## Goals & Success Metrics

- **Goal:** Make warm/cold lint, format, coverage plan generation, and report
  computation significantly faster without changing observable results.
- **Metrics (measured against the base commit on the bundled fixture and the
  synthetic 100-file performance fixture):**
  - 3x-10x faster warm lint/format runs.
  - ~2.4x faster dirty `format --check`.
  - 6x-12x faster cold lint/format/coverage plan generation on multi-file inputs.
  - 2x-3x faster `gd-tools check` and coverage reporting where stage overlap or
    redundant work dominates.
  - No correctness/ordering/report-format regressions; small inputs do not
    regress materially from process-spawn overhead.

## Scope

### In Scope

- Cache process-local tool-version lookups for lint, format, and coverage plan
  generation.
- Replace per-file JSON lint/format cache entries with one SQLite WAL database
  per tool under the existing `.gd-tools/cache/{lint,format}/` directories, with
  lazy cleanup of legacy `*.json` entries, fail-open behavior, and unchanged
  `clean --cache`/`--all` directory handling.
- Skip `check_formatting_safety` during format `--check` mode (which never
  writes to disk), while keeping it for write mode.
- Use `ProcessPoolExecutor` for lint, format, and coverage plan parsing when
  there are at least 4 uncached files, `jobs > 1`, and aggregate pending source
  size reaches 32 KiB; keep serial behavior for `jobs == 1`, fewer than 4
  uncached files, or many-tiny-file batches below that work threshold;
  initialize workers so `gdtoolkit` is imported once per worker; preserve
  discovery order.
- Run `gd-tools check`'s test stage concurrently with format+lint when
  `--fail-fast` is off; keep `--fail-fast` sequential/early-exit; buffer stage
  output and preserve deterministic text/JSON/SARIF/github-actions output and
  exit codes; share file discovery between format and lint stages.
- Eliminate redundant coverage work listed in RM-28:
  - `plan_generator.py`: single cold read/hash per file, single warm `plan.json`
    parse, prune `test_dirs` during `os.walk`, skip `_scan_annotations` when
    `"gd-tools:"` is absent, fix O(P x V) `func_var_inf` scan, compact plan JSON
    separators.
  - `native_test/command.py`: reuse in-memory plan instead of re-reading it.
  - `diff_reporter.py`: validate baseline JSON in memory instead of temp-file
    round-trip, parse once in `save_baseline`, combine `git rev-parse` calls.
  - `commands/coverage.py` / `coverage/orchestrator.py`: read
    `plan.json`/`coverage.json` once across multi-format runs.
  - `html_reporter.py`, `terminal_reporter.py`, `orchestrator.py`,
    `diff_reporter.py`: compute per-file summaries once and derive overall
    summaries without recomputation.
- Capture before/after benchmarks and record the evidence in the track's
  `verification/benchmarks.md`.
- Update directly affected documentation (tech stack and testing/architecture
  notes describing caches, concurrency, and `check` stage behavior).

### Out of Scope

- RM-26 batched native test workers / GDScript runner instrumentation.
- RM-29 incremental watch dependency graph, RM-32 warm Godot daemon.
- RM-31 Python static preflight bypass.
- RM-33 Rust/PyO3 native parser.
- CI workflow tuning (integration xdist regression from RM-30) and other
  tracked debt cleanup.
- New CLI commands, new public flags, new config keys, or new runtime
  dependencies.
- Changing default `--jobs` semantics, cache identity rules, report schemas, or
  human-readable output formats.

## Functional Requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-1 | Tool-version lookups for lint, format, and coverage plan generation are cached per process (`lru_cache(maxsize=1)` or equivalent) so repeated file processing does not call `importlib.metadata.version` per file; fallback `"unknown"` behavior is preserved. | must |
| FR-2 | Lint and format caches are stored in a versioned SQLite database per tool under the existing `.gd-tools/cache/{lint,format}/` directory using WAL mode and a busy timeout. Cache keys/identity (content hash, config hash, max line length, tool versions) and fast-hit no-read/no-rewrite behavior are preserved. Corrupt or unwritable cache storage fails open; concurrent processes are safe; legacy per-file JSON entries are ignored and best-effort removed on first open/write; `clean --cache` and `clean --all` remove the cache directories as before. | must |
| FR-3 | Format `--check` mode does not call `check_formatting_safety` when formatted output differs; write mode still runs the safety check before writing. | must |
| FR-4 | Lint, format, and coverage plan generation use `ProcessPoolExecutor` when `jobs > 1`, there are at least 4 uncached files, and aggregate pending source size is at least 32 KiB, with one-time `gdtoolkit` import in worker initializers, chunked work, deterministic discovery-order results, and serial path for `jobs == 1`, fewer than 4 uncached files, or smaller many-tiny-file batches. Behavior matches the serial path on Windows/macOS/Linux. | must |
| FR-5 | `gd-tools check` runs the test stage concurrently with the format+lint stages when `--fail-fast` is off; stage output is buffered and emitted in format, lint, test order with unchanged report/sariff/github-actions structures and exit code aggregation. `--fail-fast` retains sequential early exit. Skip flags and coverage-addon gate checks behave as before. Format and lint share one file-discovery pass. | must |
| FR-6 | Coverage plan generation, native command reuse, baseline diffing, multi-format orchestration, and HTML/terminal/diff reporters avoid the redundant reads, parses, git subprocess calls, and summary recomputations enumerated in the scope; observable plan/coverage/diff/report data remains structurally equivalent (plan JSON whitespace may be compact). | must |
| FR-7 | Before/after timings for representative workloads (warm lint, dirty/cold format check, cold lint/plan generation, check, coverage report) are captured on the base commit and after implementation, with commands, environment, and results recorded in `verification/benchmarks.md`. | must |
| FR-8 | Documentation describing caches, parser concurrency, process workers, and `check` stage behavior is updated to match implementation and contains no stale per-file JSON cache claims. | should |

## Non-Functional Requirements

| ID | Requirement |
| --- | --- |
| NFR-1 | Performance: measured results meet the Goals & Success Metrics speedups on representative fixtures; small inputs (`<4` uncached files, `jobs == 1`, or many-tiny-file batches below the 32 KiB work threshold) do not regress materially from process-spawn overhead. |
| NFR-2 | Determinism and parity: results, discovery order, report payloads, stdout/stderr behavior, JSON envelope, SARIF, github-actions output, and exit codes are identical to the pre-change serial behavior (except compact JSON whitespace in `plan.json`). |
| NFR-3 | Cross-platform: works on Windows (spawn process start method), macOS, and Linux; SQLite WAL/busy handling is portable; no platform-specific locking primitives are introduced. |
| NFR-4 | Cache safety: reads/writes fail open on corrupt, locked, or unwritable cache storage; no stale entries are served; concurrent invocations cannot corrupt the store; cache files remain disposable under `.gd-tools/`. |
| NFR-5 | Dependencies/API: use Python stdlib only (`sqlite3`, `concurrent.futures`, `functools`); no new runtime dependency, no public Python API break, and no new CLI flag/config key. |

## Acceptance Criteria

| ID | Criterion | Verifies |
| --- | --- | --- |
| AC-1 | A warm lint/format run over many unchanged files performs at most one tool-version metadata lookup per process and serves cached results without invoking `lint_code`/`format_code` or rewriting entries. | FR-1 |
| AC-2 | Lint/format cache entries persist in SQLite WAL databases under the existing cache directories; repeated and concurrent runs return identical results; warm hits do not rewrite rows; corrupt/unwritable cache fails open; legacy JSON entries are cleaned lazily; `clean --cache`/`--all` still removes the cache directories and includes them in inventory. | FR-2 |
| AC-3 | A unit test proves `format --check` on a changed file skips `check_formatting_safety`, while write mode calls it. | FR-3 |
| AC-4 | Lint/format/plan tests and parity tests prove `ProcessPoolExecutor` is used only for `jobs > 1` with >=4 uncached files and at least 32 KiB aggregate pending source work, worker results preserve discovery order and match serial results, and `jobs == 1`, <4 uncached files, or many-tiny-file batches below that work threshold stay serial. | FR-4 |
| AC-5 | `check` tests prove default non-fail-fast mode runs test concurrently with format+lint (e.g. barrier/timing synchronization), emits deterministic text/JSON/SARIF/github-actions output, aggregates exit codes identically, and `--fail-fast` remains sequential; format/lint share one discovery pass. | FR-5 |
| AC-6 | Coverage tests prove single read/parse/summary computation behavior across plan generation, native command, baseline diff/save, multi-format orchestration, and reporters, with structurally equivalent outputs and no regressions. | FR-6 |
| AC-7 | `verification/benchmarks.md` records base and post-change timings, commands, environment, and measured speedups/shortfalls against the metrics in Goals & Success Metrics. | FR-7 |
| AC-8 | Directly affected documentation is updated and checked for stale per-file JSON cache or serial-check claims. | FR-8 |

## Edge Cases

- Empty file list, 1 file, 3 uncached files, `jobs == 1`, `jobs > cpu_count`,
  many tiny files whose aggregate work is below the process-pool threshold,
  files with parse errors/skips.
- Cache directory unwritable, corrupt/non-SQLite DB, locked DB from another process, zero-byte DB, legacy JSON + new DB coexisting, WAL sidecar files during cleanup.
- Windows spawn re-importing modules; worker exceptions propagation; worker initializer import failure; non-picklable inputs avoided.
- `check`: stage exception in one concurrent stage, format/lint failure with passing/failing test, all skip flags, `--fail-fast`, `--json` envelope, SARIF, github-actions, coverage addon gate refusal, `--changed`, signal/KeyboardInterrupt behavior.
- Coverage: corrupt baseline JSON, missing git, empty plan/coverage data, files skipped due to parse errors, compact plan JSON read by all consumers, multi-format output reuse.

## Dependencies

- **Tracks:** none.
- **External:** none (Python stdlib only; existing `gdtoolkit`/Lark dependency; Godot is not required for these pure-Python optimization paths).

## Open Questions & Assumptions

- **Assumption:** Existing cache directory paths are retained and the SQLite file lives inside each tool's cache directory so `clean` behavior and existing inventory tests remain valid.
- **Assumption:** Legacy per-file JSON cache entries are cache-only data and may be best-effort removed on first open/write; failures are ignored.
- **Assumption:** `--jobs` continues to control worker counts with the current default (`min(8, os.cpu_count() or 1)`); no new flag is added for process workers.
- **Assumption:** Parallel `check` stages apply only when `--fail-fast` is off; format and lint remain sequential with the test stage running alongside them, matching the RM-28 wording.
- **Assumption:** Compact `plan.json` JSON whitespace is acceptable because all consumers parse JSON; no payload semantics change.
- **Assumption:** Benchmarks run on the current Windows workspace using the bundled 14 `.gd` files under `src/` and the synthetic `tests/performance` fixture; speedup targets are evaluated against recorded base timings rather than assumed constants.

## References

- `docs/PERFORMANCE_ROADMAP.md#rm-28` - RM-28 bottlenecks, file:line references, and expected speedups.
- `conductor/roadmap.md` - RM-28 row.
- `conductor/archive/20261214-incremental-plan-cache-parallel-lint-format/` - existing per-file caches and thread pools.
- `conductor/archive/20261219-unified-check-doctor-fix-addons-sarif/` - unified `check` command and report formats.
- `tests/performance/test_warm_cache_benchmark.py` - existing warm-cache benchmark harness.
