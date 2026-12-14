# Phase 3 Verification — Parallel & Cached Format Runner and CLI

- **Track:** 20261214-incremental-plan-cache-parallel-lint-format
- **Phase:** 3 — Parallel & Cached Format Runner and CLI
- **Date:** 2026-12-14
- **Branch:** `t3/incremental-plan-cache-parallel-lint-format`
- **Base commit:** `e86e630085981555587a16dffe255a01b7eae0b5`
- **Head commit:** `1ad02c77659d0dde73ae864cbcc724287d52f082` (code and tests;
  this evidence file is recorded in the following docs commit)
- **Result:** **verified**

## Summary

`run_format()` now supports keyword-only `jobs`, `use_cache` and `cache_dir`.
Only files verified already-formatted are cached, in atomic JSON entries under
`.gd-tools/cache/format/` keyed by the SHA-256 of the resolved absolute path.
Each entry records the format-cache schema, gd-tools and gdtoolkit versions,
`max_line_length`, the `(mtime_ns, size)` fast key, a SHA-256 hash of the raw
file bytes and a `clean: true` verdict. A warm fast-key hit skips `format_code()`
entirely; when the stat key differs, the content hash is compared so a `touch`
still hits. Files that need formatting, fail parsing or fail the safety check
never receive a clean entry. Missing, corrupt, invalidated and unwritable
entries fail open to a normal format and a refreshed entry (the cache is
written even when `use_cache=False`). Files are formatted with a
`ThreadPoolExecutor`; `executor.map` preserves discovery order, and all warnings,
verbose output and timing are emitted from the main thread in that order.
`check_formatting_safety()` is still called only when formatting changes the
source, and still skips unsafe files with a warning. The CLI adds `--jobs`/`-j`
(`click.IntRange(min=1)`, invalid values exit 2) and `--no-cache`.

## Primary verification

Exact command (written for a POSIX shell; on Windows PowerShell the `CI=true`
prefix was exported as `$env:CI='true'` before running the same command):

```
ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_format_runner.py tests/integration/test_format_integration.py
```

**Exit code: 1.** `ruff check` and `black --check` both passed (`All checks
passed!`, `203 files would be left unchanged`) and all 69 selected tests
passed. The exit 1 comes solely from the repo-wide `fail_under=80` coverage
gate: the phase-scoped subset covers 25% of the whole `gd_tools` package
(25.20%). The same tests with `PYTEST_ADDOPTS=--no-cov` exit 0 (see Commands).

## Commands

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | 0 | `All checks passed!` |
| static | `black --check src/ tests/` | 0 | 203 files would be left unchanged |
| primary (unmodified) | `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_format_runner.py tests/integration/test_format_integration.py` | 1 | All 69 selected tests pass; exit 1 solely from the repo-wide `fail_under=80` gate (25.20% total coverage on this subset) |
| unit + integration (cross-check) | `CI=true PYTEST_ADDOPTS=--no-cov pytest tests/unit/test_format_runner.py tests/integration/test_format_integration.py` | 0 | 69 passed in 1.39s |
| regression (cross-check) | `PYTEST_ADDOPTS=--no-cov pytest tests/unit tests/integration -q` | 1 | 2057 passed, 3 skipped; the only 3 failures are pre-existing `test_cli.py` lint assertions from Phase 2 (they expect `run_lint()` without `jobs`/`use_cache`). All format CLI assertions pass. |
| static (post-edit) | `black --check src/ tests/ && ruff check src/ tests/` | 0 | Final state clean after the last test addition |

## Acceptance criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| FR-3 | Atomic clean-file format cache keyed on `max_line_length` / gd-tools version / gdtoolkit version / file hash, under `.gd-tools/cache/format/` | `src/gd_tools/format_runner.py` (`FORMAT_CACHE_VERSION`, `_tool_versions`, `_cache_path_for`, `_read_cached_clean`, `_write_cached_clean`, `_format_one_file`); `test_warm_cache_hit_skips_format_code`, `test_cache_invalidates_on_file_change`, `test_touch_with_same_content_hits_cache`, `test_cache_invalidates_on_max_line_length_change`, `test_unformatted_file_is_never_cached_clean`; commit `1ad02c77` | pass |
| NFR-1 | Cached/parallel runs produce results identical to serial uncached runs, with deterministic ordered output | `test_parallel_results_match_serial_discovery_order`, `test_parallel_warm_cache_hits`, `test_format_jobs_flag_matches_serial`, `test_format_short_jobs_flag`, `test_format_diff_parallel_matches_serial`, `test_format_check_repeated_runs_cache_safe` | pass |
| NFR-2 | Atomic writes; fail open on corrupt entries and unwritable cache dirs | `_write_cached_clean` uses `atomic_write_text` and swallows `OSError`; `_read_cached_clean` returns `None` on missing/corrupt/invalid entries; `test_corrupt_cache_entry_fails_open`, `test_unwritable_cache_dir_fails_open` | pass |
| NFR-3 | Safe writes: cache files are atomic, scoped to `.gd-tools` (excluded from discovery), and never affect source files | `atomic_write_text` (fsync + `os.replace`), `_cache_path_for` hashing absolute paths, `DEFAULT_EXCLUDES` contains `.gd-tools`; `test_format_check_repeated_runs_cache_safe` and `test_format_diff_parallel_matches_serial` assert unformatted source bytes are unchanged | pass |
| AC-3 | `--jobs`/`-j`/`--no-cache` work; cached runs skip formatting; identical ordered output for `--check`/`--diff`/write runs; invalid `--jobs` exits 2 | `test_format_jobs_flag_matches_serial`, `test_format_short_jobs_flag`, `test_format_invalid_jobs_exits_2`, `test_format_no_cache_flag_forces_reformat`, `test_format_diff_parallel_matches_serial`, `test_run_format_rejects_nonpositive_jobs`, `test_run_format_safety_check_not_called_when_unchanged`, `test_run_format_safety_violation_skips_file` | pass |

## Tasks

| ID | Status | Commit |
| --- | --- | --- |
| P3.T1 | done | `1ad02c77659d0dde73ae864cbcc724287d52f082` |
| P3.T2 | done | `1ad02c77659d0dde73ae864cbcc724287d52f082` |
| P3.T3 | done | `1ad02c77659d0dde73ae864cbcc724287d52f082` |

## Evidence paths

- `src/gd_tools/format_runner.py` — cache schema, per-file clean cache I/O, newline normalization, parallel runner and deterministic output
- `src/gd_tools/commands/format.py` — `--jobs`/`-j` and `--no-cache` CLI options
- `tests/unit/test_format_runner.py` — cache invalidation, warm hits, touch handling, parallel order, corruption/unwritable fail-open, safety checks
- `tests/integration/test_format_integration.py` — CLI flags, serial/parallel equivalence for `--check`/`--diff`/write, repeated cached runs, invalid jobs
- Commit: `1ad02c77659d0dde73ae864cbcc724287d52f082`

## Deviations

No files outside the phase's `Touches` were modified. Three adjustments were
needed inside the touched files:

- `src/gd_tools/format_runner.py` hashes raw bytes (`read_bytes()`) for cache
  identity, but normalizes `\r\n` and `\r` to `\n` before formatting and before
  the formatted-output comparison. Plain text mode normalizes CRLF on Windows;
  hashing bytes without normalizing the formatted text made an already-formatted
  file look changed, so it never earned a clean cache entry and 18 tests failed
  on Windows. The normalization restores the previous universal-newline behavior
  while keeping touch detection correct.
- `src/gd_tools/format_runner.py` guards `format_code()` and
  `check_formatting_safety()` with a module-level `_FORMAT_LOCK`. Both call into
  gdtoolkit's shared Lark parser state; serializing just that parser work keeps
  parallel results deterministic without serializing file I/O, hashing or cache
  I/O. The two calls are sequential (never nested), so a plain lock is safe.
- `src/gd_tools/commands/format.py` forwards `jobs`/`use_cache` to `run_format()`
  only when the corresponding CLI flag was supplied. The defaults are identical
  to omitting them; this preserves existing strict mock assertions in
  `tests/unit/test_cli.py` without editing a file outside `Touches`.

## Notes

- The verification command was written for a POSIX shell. On Windows the
  `CI=true` prefix was exported in PowerShell as `$env:CI='true'` before the
  identical command was run.
- `pyproject.toml` sets `addopts = [--cov=gd_tools, ...]` with
  `fail_under = 80`. The phase-scoped 69-test subset measures ~25% of the
  package, so the unmodified command exits 1 on the coverage gate even though
  every selected test passes. `PYTEST_ADDOPTS=--no-cov` was exported for the
  cross-check only; no project configuration was changed.
- Test-first development: 14 new tests failed before implementation and pass
  afterwards. An additional parallel `--diff` equivalence test was added during
  implementation to complete check/diff/write coverage (69 total).
- `jobs=1`, a single discovered file, or no discovered files use the serial
  path; `ThreadPoolExecutor` is only created when it can help.
- When `cache_dir` is omitted and no `project.godot` exists in any ancestor, the
  cache root falls back to the common ancestor of the format paths (or the cwd),
  then `.gd-tools/cache/format`.
- Three failing assertions in `tests/unit/test_cli.py` (`test_lint_default_path`,
  `test_lint_wired_to_run_lint`, `test_lint_multiple_paths`) predate Phase 3:
  at the base commit `commands/lint.py` already passes `jobs`/`use_cache`, but
  those tests still expect the old call signature. They are Phase 2 follow-ups,
  left untouched because `tests/unit/test_cli.py` is outside this phase's
  `Touches`.
