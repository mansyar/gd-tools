# Phase 2 Verification — Parallel & Cached Lint Runner and CLI

- **Track:** 20261214-incremental-plan-cache-parallel-lint-format
- **Phase:** 2 — Parallel & Cached Lint Runner and CLI
- **Date:** 2026-12-14
- **Branch:** `t3/incremental-plan-cache-parallel-lint-format`
- **Base commit:** `64acd542b6b9c9ea6fc2827e0f37f90a8c49b31a`
- **Head commit:** `fc02464bcfa057f1a8e7c3f1118851d718d90a9a` (code and tests;
  this evidence file is recorded in the following docs commit)
- **Result:** **verified**

## Summary

`run_lint()` now supports keyword-only `jobs`, `use_cache` and `cache_dir`.
Each discovered `.gd` file has an atomic JSON cache entry under
`.gd-tools/cache/lint/` keyed by the SHA-256 of its absolute path. The entry
records the lint-cache schema, gd-tools and gdtoolkit versions, the hash of
the resolved gdlint config (so any gdlintrc change invalidates it), the
`(mtime_ns, size)` fast key, a SHA-256 content hash and the serialized issues.
A warm fast-key hit returns cached issues with zero `lint_code()` calls; when
the stat key differs, the content hash is compared so a `touch` still hits.
Missing, corrupt, version/config-invalidated or unwritable entries fail open
to a normal lint and a refreshed entry. Files are linted with a
`ThreadPoolExecutor`; `executor.map` preserves discovery order, and all
warnings and verbose lines are emitted from the main thread in that same
order. `--fix` forces `use_cache=False`, so it never acts on a stale verdict.
The CLI adds `--jobs`/`-j` (`click.IntRange(min=1)`, invalid values exit 2)
and `--no-cache`.

## Primary verification

Exact command (written for a POSIX shell; on Windows PowerShell the `CI=true`
prefix was exported as `$env:CI='true'` before running the same command):

```
ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_lint_runner.py tests/integration/test_lint_integration.py
```

**Exit code: 1.** `ruff check` and `black --check` both passed (`All checks
passed!`, `203 files would be left unchanged`) and all 82 selected tests
passed. The exit 1 comes solely from the repo-wide `fail_under=80` coverage
gate: the phase-scoped subset covers 26% of the whole `gd_tools` package.
The same tests with `PYTEST_ADDOPTS=--no-cov` exit 0 (see Commands).

## Commands

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | 0 | `All checks passed!` |
| static | `black --check src/ tests/` | 0 | 203 files would be left unchanged |
| primary (unmodified) | `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_lint_runner.py tests/integration/test_lint_integration.py` | 1 | All 82 selected tests pass; exit 1 solely from the repo-wide `fail_under=80` gate (26.08% total coverage on this subset) |
| unit + integration (cross-check) | `CI=true PYTEST_ADDOPTS=--no-cov pytest tests/unit/test_lint_runner.py tests/integration/test_lint_integration.py` | 0 | 82 passed in 2.15s |
| static (post-fix) | `black src/gd_tools/lint_runner.py && ruff check src/ tests/` | 0 | Formatted cache helper; lint clean |

## Acceptance criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| FR-2 | Atomic content-hash lint cache under `.gd-tools/cache/lint/` with gdlintrc/gdtoolkit invalidation; `ThreadPoolExecutor` parallelism (`--jobs`/`-j`, `--no-cache`), deterministic ordering and safe `--fix` | `src/gd_tools/lint_runner.py` (`LINT_CACHE_VERSION`, `_tool_versions`, `_config_hash`, `_cache_path_for`, `_read_cached_issues`, `_write_cached_issues`, `_lint_one_file`, `run_lint`); `src/gd_tools/commands/lint.py` (CLI options); commit `fc02464b` | pass |
| NFR-1 | Cached/parallel runs produce results identical to serial uncached runs | `test_parallel_results_match_serial_discovery_order`, `test_parallel_warm_cache_hits`, `test_lint_jobs_flag_matches_serial`, `test_lint_no_cache_flag_forces_relint`, `test_lint_fix_flag_bypasses_cache` | pass |
| NFR-2 | Atomic writes; fail open on corrupt entries, invalid identity and unwritable cache dirs | `_write_cached_issues` uses `atomic_write_text` and swallows `OSError`; `_read_cached_issues` returns `None` on missing/corrupt/invalid entries; `test_corrupt_cache_entry_fails_open`, `test_unwritable_cache_dir_fails_open`, `test_cache_invalidates_on_config_change` | pass |
| NFR-3 | Safe writes: cache files are atomic, scoped to `.gd-tools` (excluded from discovery), and never affect source files | `atomic_write_text` (fsync + `os.replace`), `_cache_path_for` hashing absolute paths, `DEFAULT_EXCLUDES` contains `.gd-tools`; `test_lint_fix_flag_bypasses_cache` asserts source bytes unchanged | pass |
| AC-2 | `--jobs`/`-j`/`--no-cache` work; cached runs skip linting; clean `--fix`; identical ordered output; invalid `--jobs` exits 2 | `test_lint_jobs_flag_matches_serial`, `test_lint_short_jobs_flag`, `test_lint_invalid_jobs_exits_2`, `test_lint_no_cache_flag_forces_relint`, `test_lint_fix_flag_bypasses_cache`, `test_run_lint_rejects_nonpositive_jobs` | pass |

## Tasks

| ID | Status | Commit |
| --- | --- | --- |
| P2.T1 | done | `fc02464bcfa057f1a8e7c3f1118851d718d90a9a` |
| P2.T2 | done | `fc02464bcfa057f1a8e7c3f1118851d718d90a9a` |
| P2.T3 | done | `fc02464bcfa057f1a8e7c3f1118851d718d90a9a` |

## Evidence paths

- `src/gd_tools/lint_runner.py` — cache schema, per-file cache I/O, parallel runner and deterministic output
- `src/gd_tools/commands/lint.py` — `--jobs`/`-j` and `--no-cache` CLI options, `--fix` cache bypass
- `tests/unit/test_lint_runner.py` — cache invalidation, warm hits, touch handling, parallel order, failure-open tests
- `tests/integration/test_lint_integration.py` — CLI flag, JSON equivalence, invalid jobs and `--fix` tests
- Commit: `fc02464bcfa057f1a8e7c3f1118851d718d90a9a`

## Deviations

No files outside the phase's `Touches` were modified. Two robustness
adjustments were needed inside `src/gd_tools/lint_runner.py`:

- The cache content hash is computed from raw bytes rather than text-mode
  reads. On Windows, `read_text()` normalizes CRLF to LF while `read_bytes()`
  does not; hashing text would make an unchanged, merely touched file look
  like a content change and miss the cache.
- `lint_code()` calls are guarded by a module-level lock. gdtoolkit's Lark
  parser keeps shared state and produced intermittent spurious
  `SYNTAX_ERROR` issues under concurrent calls. Worker threads still handle
  file I/O, hashing and cache I/O in parallel; only the parser call is
  serialized, which is required for NFR-1's identical results.

## Notes

- The verification command was written for a POSIX shell. On Windows the
  `CI=true` prefix was exported in PowerShell as `$env:CI='true'` before the
  identical command was run.
- `pyproject.toml` sets `addopts = [--cov=gd_tools, ...]` with
  `fail_under = 80`. The phase-scoped 82-test subset measures ~26% of the
  package, so the unmodified command exits 1 on the coverage gate even though
  every selected test passes. `PYTEST_ADDOPTS=--no-cov` was exported for the
  cross-check only; no project configuration was changed.
- Test-first development: the 14 new tests failed before implementation
  (missing keyword arguments, missing CLI options) and pass afterwards.
- `jobs=1`, a single discovered file, or `len(paths) == 0` use the serial
  path; `ThreadPoolExecutor` is only created when it can help.
- When `cache_dir` is omitted and no `project.godot` exists in any ancestor,
  the cache root falls back to the common ancestor of the lint paths (or the
  cwd), then `.gd-tools/cache/lint`.
