# Phase 2 verification evidence

- Track: `20261222-batched-native-test-workers`
- Phase: 2 — Fast-stat import cache index and declaration-aware `.gd` hashing
- Date: 2026-12-22
- Branch: `feat/20261222-batched-native-test-workers`
- Base commit: `0423d33f`
- Implementation commit: `3624909d`
- Result: verified

## Task status

| Task | Status | Summary |
| --- | --- | --- |
| P2.T1 | Done | Added persisted `(mtime_ns, size)` fast-stat index (`stat-index.json`) beside import freshness state, atomic writes via `write_json_atomic`, SHA-256 fallback on signature mismatch or missing/corrupt/unwritable index, and unit coverage for stat hits, mtime/size changes, corrupt/wrong-schema/missing index, unwritable writes, atomic temp cleanup, concurrent writes, and `--no-cache`. |
| P2.T2 | Done | Added declaration-projection digest for `.gd` files covering top-level `class_name`, `extends`, `@icon`, `tool`/`@tool` with tolerant lexing and full-hash fallback for malformed sources; tests prove body/comment edits skip reimport while declaration edits and `.tscn`/`.tres`/binary asset changes invalidate. |
| P2.T3 | Done | Reworked import-cache benchmarks to cover cold/warm CLI runs, synthetic hash vs fast-stat hit speedup, and edit-test import stages (body edit hit, declaration edit miss, settled hit, `--no-cache` bypass with passing suites); fixed the benchmark fixture to construct the native project directly from fixture + addons. |

## Commands

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| Lint | `ruff check src/ tests/` | 0 | `All checks passed!` |
| Format | `black --check src/ tests/` | 0 | `239 files would be left unchanged.` |
| Targeted tests | `pytest tests/unit/test_native_import_cache.py tests/unit/test_native_import_cache_pipeline.py tests/performance/test_native_import_cache_benchmark.py --no-cov -q` | 0 | `62 passed, 3 skipped in 2.80s` (benchmarks skipped without opt-in env) |
| Broader unit regression | `pytest tests/unit --no-cov -q` | 0 | `2626 passed, 11 skipped in 76.43s` |
| Benchmark | `$env:GD_TOOLS_RUN_BENCHMARK='1'; pytest tests/performance/test_native_import_cache_benchmark.py --no-cov -q -s` | 0 | `3 passed in 43.90s` |

Requested verification command (POSIX form):

```text
CI=true ruff check src/ tests/ && black --check src/ tests/ && pytest tests/unit/test_native_import_cache.py tests/unit/test_native_import_cache_pipeline.py tests/performance/test_native_import_cache_benchmark.py --no-cov -q
```

Executed in PowerShell as:

```powershell
$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest tests/unit/test_native_import_cache.py tests/unit/test_native_import_cache_pipeline.py tests/performance/test_native_import_cache_benchmark.py --no-cov -q
```

## Acceptance criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| FR-6 | Repeat imports use an `(mtime_ns, size)` fast-stat index with SHA-256 fallback; `--no-cache` forces import; failures fail open. | `src/gd_tools/native_test/import_cache.py` (`compute_import_cache_key`, `_load_stat_index`, `_store_stat_index`); `tests/unit/test_native_import_cache.py`; `tests/unit/test_native_import_cache_pipeline.py` (stat-hit skip, corrupt index hit fallback, `--no-cache` bypass/state assertions). | Pass |
| NFR-1 | Import cache performance target (>=10x–50x warm stat-hit reduction). | Synthetic fast-stat benchmark: 66 files / 134,217,728 asset bytes, cold full-hash median `0.120105s` vs warm stat-hit median `0.005341s` = **22.49x** speedup; warm digest calls `0`, cold digest calls `66`, keys equal. Real CLI cold `7.337s` vs warm median `1.911s` (warm/cold `0.260`, ~3.84x faster CLI wall time). Edit-test stage: cold `7.526s`, warm `2.017s`, body edit `2.844s` (cache hit), declaration edit `7.101s` (miss), settled `2.096s` (hit), `--no-cache` `7.344s` (bypass). | Pass |
| NFR-3 | Only declaration-affecting `.gd` edits trigger reimport; comment/body-only edits skip import. | `test_body_and_comment_edits_do_not_invalidate_gd_scripts`, `test_comment_only_gd_edit_skips_import`; benchmark `body_edit_import_hit: true`; malformed fallback tests. | Pass |
| NFR-4 | Corrupt/missing/unwritable cache state fails open; atomic/concurrent writes stay safe. | `test_invalid_stat_index_falls_back_to_full_hash`, `test_missing_stat_index_hashes_all_files_and_creates_index`, `test_unwritable_stat_index_fails_open`, `test_failed_index_refresh_preserves_previous_index_atomically`, `test_stat_index_writes_leave_no_temporary_files`, `test_concurrent_stat_index_updates_stay_consistent`, `test_corrupt_stat_index_fails_open_to_cache_hit`. | Pass |
| AC-6 | Tests prove stat hits skip SHA-256, comment/body edits skip import, declaration/asset changes invalidate, `--no-cache` forces import, corrupt caches fail open. | All targeted tests pass (`62 passed, 3 skipped`); full benchmark test run `3 passed`. | Pass |

## Evidence paths

- `src/gd_tools/native_test/import_cache.py`
- `tests/unit/test_native_import_cache.py`
- `tests/unit/test_native_import_cache_pipeline.py`
- `tests/performance/test_native_import_cache_benchmark.py`

## Deviations

- None. All implementation and test changes stayed within the Phase 2 `Touches` paths; `command.py` was left untouched by defaulting the fast-stat index directory to the existing project-local import-cache path inside `compute_import_cache_key`.

## Primary verification

- Independent verification run on `0423d33f..HEAD` with reported commits `3624909d,4e33a89b`: `phase_guard.py` returned `ok: true`, clean working tree, no state/secret violations, no outside Touches.
- Phase verification (PowerShell env form): `$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest tests/unit/test_native_import_cache.py tests/unit/test_native_import_cache_pipeline.py tests/performance/test_native_import_cache_benchmark.py --no-cov -q` -> exit 0, `62 passed, 3 skipped in 2.61s`; ruff/black clean.
- Workflow `verify_phase`: `$env:CI='true'; ruff check src/ tests/ && black --check src/ tests/ && pytest -q` -> exit 0, `3002 passed, 22 skipped, 11 warnings in 1205.42s`; coverage gate reached at 94.16% (required 80%).
- Reviewed AC-6 evidence in tests/benchmarks: stat-hit skip, declaration-only projection invalidation, `.tscn`/`.tres`/binary invalidation, `--no-cache` bypass, and fail-open behavior all verified.

## Notes

- `IMPORT_CACHE_SCHEMA_VERSION` bumped from 1 to 2 because `.gd` key semantics changed to declaration-projection digests; persisted freshness entries from schema 1 therefore miss and refresh cleanly.
- The fast-stat index is stored as `stat-index.json` in the same import-cache directory as `state.json`, written atomically via `write_json_atomic`; index read/write errors fail open and fall back to full-file hashing.
- Existing comment-only mutation tests were updated to declaration-only mutations because body/comment edits intentionally no longer change the import cache key.
- The synthetic benchmark uses 64 binary `.png` assets at 2 MiB each to exercise the hashing-vs-stat gap without making GDScript lexing dominate; wall-clock speedups are recorded as measurements, while the only hard assertions are digest-call counts (`cold == file_count`, `warm == 0`) and key equality.
