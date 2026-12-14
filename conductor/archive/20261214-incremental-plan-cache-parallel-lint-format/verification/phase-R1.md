# Phase R1 Verification — Review Fixes (F1–F8)

- **Track:** 20261214-incremental-plan-cache-parallel-lint-format
- **Phase:** R1 (Review Fixes)
- **Date:** 2026-12-14
- **Branch:** `t3/incremental-plan-cache-parallel-lint-format`
- **Phase base:** `79c4dbd22e05bbd62e9266382720c5e03f854e94`
- **Code/tests commit:** `9255658c309ab6d93630c168b20467f9199d005c`
- **Result:** **verified** — all phase-scoped checks pass; unit/integration and opt-in benchmarks are green.

## Primary verification

Run on Windows PowerShell from the worktree root. Commands were run
synchronously in the foreground after the final code/test edit.

| Layer | Exact command | Exit | Summary |
|---|---|---|---|
| Lint + format | `ruff check src/ tests/; if ($LASTEXITCODE -eq 0) { black --check src/ tests/ }; exit $LASTEXITCODE` | 0 | `ruff`: `All checks passed!`; `black`: `204 files would be left unchanged.` |
| Unit + integration | `$env:CI='true'; python -m pytest tests/unit tests/integration --no-cov -q` | 0 | `2087 passed, 3 skipped in 64.15s` (repeated earlier at `2086 passed, 3 skipped` while iterating on the timing test). |
| Performance (opt-in) | `$env:GD_TOOLS_RUN_BENCHMARK='1'; python -m pytest tests/performance -q --no-cov` | 0 | `7 passed in 92.42s` (3 plan/lint/format warm-cache benchmarks plus 4 other opt-in performance tests). |

The literal benchmark command from the phase brief
`$env:GD_TOOLS_RUN_BENCHMARK='1'; python -m pytest tests/performance -q`
exits 1 because `pyproject.toml` always adds `--cov=gd_tools` and
`[tool.coverage.report] fail_under = 80`: a subset run reports
`7 passed in 95.05s` but `Required test coverage of 80.0% not reached. Total
coverage: 20.25%`. `--no-cov` was added only for that subset run, exactly
as the brief already prescribes for unit/integration subsets. The repo-wide
coverage config was **not** changed.

A clean base-suite control run at the phase base (tree exported with
`git archive 79c4dbd… | tar -x -C`) gave `2076 passed, 3 skipped`, confirming
the +11 new unit tests are the only count change.

## Findings resolved

| Finding | Root cause / fix | Code | Regression test |
|---|---|---|---|
| **F1** — non-deterministic config hash | YAML `!!set` values stringified in hash-seed order. `_normalize_config_value()` recursively converts `set`/`frozenset` to `sorted(..., key=str)` lists and normalizes nested mappings/sequences before `json.dumps`. | [`lint_runner.py` `_normalize_config_value` / `_config_hash`](../../../../src/gd_tools/lint_runner.py) | [`test_lint_runner.py` nested-set and `PYTHONHASHSEED` 1/2/12345 tests](../../../../tests/unit/test_lint_runner.py) |
| **F2** — edited skipped file never persists sidecar | `process()` now sets `meta_changed`; the no-plan-change branch writes the refreshed stat/hash even when a file stays `empty_skip`. | [`plan_generator.py` `process()` / final write](../../../../src/gd_tools/coverage/plan_generator.py) | `test_edited_skipped_file_refreshes_sidecar_and_stays_a_hit` (sidecar mtime/hash updated; next run parses zero times) |
| **F3** — stale `plan.json` reused on fast/SHA hits | `reusable_for()` requires `entry.status == tracked` and `entry.sha256 == file_plan.source_hash` (skipped files must have no plan entry). A mismatched/missing entry invalidates the hit and rebuilds, setting `plan_changed` when the plan itself is stale. | [`plan_generator.py` `reusable_for()` and both hit paths](../../../../src/gd_tools/coverage/plan_generator.py) | `test_stale_plan_missing_file_entry_forces_rebuild`, `test_stale_plan_source_hash_forces_rebuild`, `test_stale_plan_entry_for_skipped_file_forces_rebuild`, `test_stale_plan_bogus_skipped_entry_alone_forces_rebuild` |
| **F4** — warm lint cache still reads/hashes and rewrites | `_lint_one_file()` stats first, memoizes `load_source()`, skips the read on a true `(mtime_ns,size)` hit, and skips `_write_cached_issues()` when `fast_hit`; touch hits still refresh via the precomputed hash. | [`lint_runner.py` `_read_cached_issues` / `_lint_one_file`](../../../../src/gd_tools/lint_runner.py) | `test_warm_cache_hit_does_not_write_cache`, `test_warm_cache_hit_is_faster_than_cold` (100 files, best of 3 warm runs), [`test_warm_cache_benchmark.py`](../../../../tests/performance/test_warm_cache_benchmark.py) now asserts `warm_median < cold` |
| **F5** — cached issues carry the priming path | Every hydrated `LintIssue` is rebound to the current invocation's `file_path`, so relative and absolute discovery spellings agree. | [`lint_runner.py` `_read_cached_issues`](../../../../src/gd_tools/lint_runner.py) | `test_cache_issue_paths_use_current_invocation_spelling` |
| **F6** — format cache read the file twice | `_read_cached_clean()` takes an optional precomputed `(sha256, code)` reader, returns `(clean_hit, fast_hit)`, and `_format_one_file()` stats first and avoids the write on a true fast hit. Behavior, lock scope, and CRLF normalization are unchanged. | [`format_runner.py` `_read_cached_clean` / `_format_one_file`](../../../../src/gd_tools/format_runner.py) | `test_warm_format_cache_hit_does_not_read_file` (patched `Path.read_bytes`) |
| **F7** — ARCHITECTURE said `--no-cache` bypasses reads **and** writes | Reworded to read-bypass/write-refresh: lint/format still refresh entries; `test --coverage --no-cache` regenerates plan + sidecar. | [`ARCHITECTURE.md` § Caching Architecture](../../../../docs/ARCHITECTURE.md) | Confirmed by existing `test_no_cache_*` tests and the benchmark's cold runs (which rely on write-refresh). |
| **F8** — config docstrings/schema promised runtime key consumption | Docstrings now say `jobs`/`cache` are schema-validated and that `--jobs`/`--no-cache` are the invocation controls; `docs/gd-tools.schema.json` regenerated byte-for-byte from `generate_schema_text()` using the worktree source. | [`config.py` `LintConfig` / `FormatConfig`](../../../../src/gd_tools/config.py), [`gd-tools.schema.json`](../../../../docs/gd-tools.schema.json) | `tests/unit/test_schema.py` snapshot + `jobs`/`cache` key tests (passing in the full suite, unchanged). |

## Tests added (11 unit + 1 benchmark assertion)

- `tests/unit/test_lint_runner.py`: nested set/frozenset normalization; YAML `!!set` stability across hash seeds; warm hit performs no `atomic_write_text`; warm faster than cold; issue paths follow invocation spelling.
- `tests/unit/test_plan_generator.py`: edited skipped file refreshes sidecar; missing plan entry, stale hash, bogus skipped entry, and skipped-only bogus entry force rebuilds.
- `tests/unit/test_format_runner.py`: warm clean hit does not read source bytes.
- `tests/performance/test_warm_cache_benchmark.py`: lint warm/cold timing assertion.

The timing unit test uses 100 files, best-of-3 warm timing, and `gc.collect()`
around the timed region; a GC pause from this test had been destabilizing an
unrelated 50 ms ordering test later in the full suite. The unrelated test was
not modified (it is outside this phase's Touches).

## Deviations

- Added `--no-cov` to the opt-in benchmark command to sidestep the unrelated
  repo-wide `fail_under = 80` subset gate; repo coverage configuration untouched.
- Regenerated the schema via `PYTHONPATH=src python -c "…generate_schema_text()…"`
  because the installed `gd-tools` CLI is an older version and omits keys.

## Notes

- Only files in `plan.md` Phase R1 Touches were modified. No Conductor state
  (`plan.md`, `review.md`, `metadata.json`, `tracks.md`) was edited; no push,
  merge, reset, or branch checkout was performed.
- Invariants preserved: atomic writes, fail-open cache behavior, parser locks,
  deterministic issue order, and `--fix` safety.
- Code/tests commit: `9255658c309ab6d93630c168b20467f9199d005c`.
