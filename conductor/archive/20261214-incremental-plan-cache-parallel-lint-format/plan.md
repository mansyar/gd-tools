# Implement true hash-first incremental plan cache and parallel/cached lint & format — Implementation Plan

> **Branch:** `feat/20261214-incremental-plan-cache-parallel-lint-format`
> **Base:** `main` @ `a2e95349ca14aa3d83cbabe38771fb2893daf4e5`
>
> Phase states are `pending`, `in_progress`, `verified`, `failed`, or `blocked`.
> Only the primary agent writes this file. Phase subagents report results and the
> primary records them.

## Phase 1: True Hash-First Incremental Coverage Plan Cache

- **Goal:** Eliminate unnecessary AST parses in `coverage/plan_generator.py` by adding an atomic `plan.meta.json` sidecar with `(mtime_ns, size)` -> SHA-256 fast path, version/config invalidation, and per-file incremental `FilePlan` reuse.
- **Depends on:** none
- **Covers:** FR-1, NFR-1, NFR-2, NFR-3, AC-1
- **Touches:** `src/gd_tools/coverage/plan_generator.py`, `tests/unit/test_plan_generator*.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_plan_generator.py tests/unit/test_plan_generator_boolops.py tests/unit/test_plan_generator_inference_ignores.py`
- **Status:** verified

- [x] **P1.T1: Implement `plan.meta.json` sidecar schema with tool/config invalidation and `(mtime_ns, size)` -> SHA-256 verification** — covers: FR-1
- [x] **P1.T2: Implement zero-parse cache hits and per-file incremental `FilePlan` reuse + sequential `file_id` re-indexing in `generate_plan_cached`** — covers: FR-1
- [x] **P1.T3: Add unit tests verifying zero-parse hits, post-`touch` SHA-256 hits, single-file incremental misses, and config/version invalidation** — covers: AC-1

## Phase 2: Parallel & Cached Lint Runner and CLI

- **Goal:** Add thread-safe `.gd-tools/cache/lint/` caching and `ThreadPoolExecutor` parallel linting (`--jobs`/`-j`, `--no-cache`) to `lint_runner.py` and `commands/lint.py` with deterministic ordering and safe `--fix` handling.
- **Depends on:** Phase 1
- **Covers:** FR-2, NFR-1, NFR-2, NFR-3, AC-2
- **Touches:** `src/gd_tools/lint_runner.py`, `src/gd_tools/commands/lint.py`, `tests/unit/test_lint_runner.py`, `tests/integration/test_lint_integration.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_lint_runner.py tests/integration/test_lint_integration.py`
- **Status:** verified

- [x] **P2.T1: Implement atomic content-hash lint result cache under `.gd-tools/cache/lint/` with `gdlintrc` and `gdtoolkit` invalidation** — covers: FR-2
- [x] **P2.T2: Add `ThreadPoolExecutor` parallel execution (`--jobs`/`-j`, `--no-cache`) and deterministic issue ordering to `lint_runner.py` & `commands/lint.py`** — covers: FR-2
- [x] **P2.T3: Add unit and integration tests for cached/parallel lint, `--fix` cache safety, `--no-cache`, and invalid `--jobs` handling** — covers: AC-2

## Phase 3: Parallel & Cached Format Runner and CLI

- **Goal:** Add thread-safe `.gd-tools/cache/format/` caching and `ThreadPoolExecutor` parallel formatting (`--jobs`/`-j`, `--no-cache`) to `format_runner.py` and `commands/format.py` while preserving `check_formatting_safety()` and deterministic output.
- **Depends on:** Phase 1
- **Covers:** FR-3, NFR-1, NFR-2, NFR-3, AC-3
- **Touches:** `src/gd_tools/format_runner.py`, `src/gd_tools/commands/format.py`, `tests/unit/test_format_runner.py`, `tests/integration/test_format_integration.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_format_runner.py tests/integration/test_format_integration.py`
- **Status:** verified

- [x] **P3.T1: Implement atomic clean-file format cache under `.gd-tools/cache/format/` keyed on `max_line_length`, `gdtoolkit` version, and file hash** — covers: FR-3
- [x] **P3.T2: Add `ThreadPoolExecutor` parallel execution (`--jobs`/`-j`, `--no-cache`) to `format_runner.py` & `commands/format.py` preserving safety checks** — covers: FR-3
- [x] **P3.T3: Add unit and integration tests for cached/parallel `--check`/`--diff`/write format runs and corruption fail-open behavior** — covers: AC-3

## Phase 4: Config Schema, Clean Target Integration, Benchmarks & Docs Sync

- **Goal:** Wire optional `[lint]`/`[format]` config settings, integrate `.gd-tools/cache/` with `gd-tools clean`, add warm-cache benchmarks, and sync docs/schema.
- **Depends on:** Phase 2, Phase 3
- **Covers:** FR-4, NFR-3, AC-4
- **Touches:** `src/gd_tools/config.py`, `docs/gd-tools.schema.json`, `src/gd_tools/clean.py`, `src/gd_tools/commands/clean.py`, `tests/unit/test_clean.py`, `tests/unit/test_cli_clean.py`, `tests/unit/test_schema.py`, `tests/performance/**`, `docs/**`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest`
- **Status:** verified (with documented e2e override — 5 pre-existing Godot 4.7.2 failures in untouched modules)
- **Note:** Full suite exits 1 solely on 5 pre-existing Godot e2e failures; unit+integration 2076 passed / 3 skipped; coverage 95.62% ≥ 80%.

- [x] **P4.T1: Add optional `jobs` and `cache` fields to `LintConfig` & `FormatConfig` in `config.py` and regenerate `docs/gd-tools.schema.json`** — covers: FR-4
- [x] **P4.T2: Include `.gd-tools/cache` in `clean.py` / `commands/clean.py` `--cache` and `--all` cleanup targets** — covers: FR-4
- [x] **P4.T3: Add warm-cache benchmark/performance tests and update unit tests for `clean` and `config` schema** — covers: AC-4
- [x] **P4.T4: Synchronize CLI/user docs covering `--jobs`, `--no-cache`, incremental plan cache, and `clean --cache`** — covers: FR-1, FR-2, FR-3, FR-4

## Phase R1: Review Fixes

- **Goal:** Resolve review findings F1–F8: deterministic lint config hashing, skipped-file metadata persistence, plan/meta consistency, fast-key lint/format cache reads and writes, cached issue path parity, and doc/schema alignment.
- **Depends on:** Phase 4 (verified at `e87be674`)
- **Covers:** F1, F2, F3, F4, F5, F6, F7, F8
- **Touches:** `src/gd_tools/lint_runner.py`, `src/gd_tools/coverage/plan_generator.py`, `src/gd_tools/format_runner.py`, `src/gd_tools/config.py`, `docs/gd-tools.schema.json`, `docs/ARCHITECTURE.md`, `tests/unit/test_lint_runner.py`, `tests/unit/test_plan_generator.py`, `tests/unit/test_format_runner.py`, `tests/performance/test_warm_cache_benchmark.py`, `conductor/tracks/20261214-incremental-plan-cache-parallel-lint-format/verification/phase-R1.md`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit tests/integration --no-cov` plus `GD_TOOLS_RUN_BENCHMARK=1 pytest tests/performance -q`. (The repo-wide `--cov=gd_tools` `fail_under=80` gate cannot pass on phase-scoped subsets; full unit+integration coverage is reported separately from `verification/integrated.md`.)
- **Status:** verified
- **Result:** All findings F1–F8 resolved; independent checks: ruff 0, black 0, unit+integration 2087 passed / 3 skipped, opt-in benchmarks 7 passed.

- [x] **R1.T1: Fix F1/F4/F5 — normalize sets in `_config_hash`, consult the `(mtime_ns, size)` fast key before reading/hashing, avoid redundant cache writes and double reads, and rebind cached issue paths** — covers: F1, F4, F5
- [x] **R1.T2: Fix F2/F3 — persist metadata for changed skipped files and validate reused `FilePlan` entries against `plan.meta.json` status/hash** — covers: F2, F3
- [x] **R1.T3: Fix F6 — apply the format fast-key/hash reuse without redundant file reads** — covers: F6
- [x] **R1.T4: Fix F7/F8 — align `docs/ARCHITECTURE.md`, `config.py` docstrings, and the regenerated schema snapshot with actual `--no-cache` and config-key behavior** — covers: F7, F8
- [x] **R1.T5: Add regression tests for F1–F5 and a warm-vs-cold lint benchmark assertion; write `verification/phase-R1.md`** — covers: F1, F2, F3, F4, F5
