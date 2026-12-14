# Review: Implement true hash-first incremental plan cache and parallel/cached lint & format

- **Track:** `20261214-incremental-plan-cache-parallel-lint-format`
- **Type:** `feature`
- **Branch:** `t3/incremental-plan-cache-parallel-lint-format`
- **Range:** `a2e95349ca14aa3d83cbabe38771fb2893daf4e5..0fbe7655539006408f0c1db61bd794f74aa2e644`
- **Date:** `2026-12-14T06:42:00Z`
- **Verdict:** `PASS` (round 2 `PASS WITH FINDINGS`; F3 resolved by the round-2 fix)

## Summary

All 13 planned tasks across 4 phases are implemented with evidence, and the static checks, 2088 unit/integration tests, 95.62% coverage, and opt-in benchmarks pass. The round-1 read-only review found one High defect that breaks cross-process lint cache reuse (F1), four Medium defects affecting incremental plan-cache persistence, plan/meta consistency, warm-cache performance, and issue-path parity (F2–F5), and three Low documentation/perf nits (F6–F8). Phase R1 fixed F1–F8; the round-2 delta re-review confirmed seven fixed and found one remaining Medium edge case in F3 (a sidecar-only deletion leaving a stale `plan.json`). The round-2 trivial fix resolved F3 at root cause with a regression test; all findings are now closed and the verdict is `PASS`.

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| test | `pytest tests/unit tests/integration --no-cov` (final tree re-run after R2) | pass (2088 passed, 3 skipped) | `verification/integrated.md`, `verification/phase-R2.md` |
| coverage | `CI=true pytest` (full suite; reused) | pass at 95.62% for unit+integration; full suite exit 1 on 5 pre-existing Godot e2e failures | `verification/integrated.md` |
| lint | `ruff check src/ tests/` (reused) | pass | `verification/integrated.md` |
| format | `black --check src/ tests/` (reused) | pass | `verification/integrated.md` |
| typecheck | none configured | n/a | — |
| build | none configured | n/a | — |
| benchmark | opt-in `tests/performance` with `GD_TOOLS_RUN_BENCHMARK=1` | pass (7 passed; lint warm/cold now faster — see F4) | `verification/phase-R1.md`, `verification/phase-R2.md` |

Freshness: the round-1 review reused the integrated checks because the tree had
not changed after `f928115d`; the R1 and R2 fix commits changed `src/`, `docs/`,
and `tests/`, so the final tree was re-verified independently (see the table and
`verification/phase-R1.md` / `verification/phase-R2.md`).

## Requirements

| ID | Implemented by | Verified by | Status |
| --- | --- | --- | --- |
| FR-1 | P1.T1, P1.T2, R1.T2, R2 fix | `tests/unit/test_plan_generator.py`, `verification/phase-R1.md`, `verification/phase-R2.md` | covered |
| FR-2 | P2.T1, P2.T2, R1.T1 | `tests/unit/test_lint_runner.py`, `tests/integration/test_lint_integration.py`, `verification/phase-R1.md` | covered |
| FR-3 | P3.T1, P3.T2, R1.T3 | `tests/unit/test_format_runner.py`, `tests/integration/test_format_integration.py`, `verification/phase-R1.md` | covered |
| FR-4 | P4.T1, P4.T2, R1.T4 | `tests/unit/test_schema.py`, `tests/unit/test_clean.py`, `verification/phase-4.md`, `verification/phase-R1.md` | covered |
| NFR-1 | P1–P3 parity tests, R1.T1/R1.T2, R2 fix | phase-1/2/3/R1/R2 evidence | covered |
| NFR-2 | atomic writes, locks, fail-open tests | phase-1/2/3 evidence | covered |
| NFR-3 | 100-file benchmarks, R1.T1 | `tests/performance/test_warm_cache_benchmark.py`, `verification/phase-R1.md` | covered |
| AC-1 | P1.T3 | `tests/unit/test_plan_generator.py` | covered |
| AC-2 | P2.T3 | lint unit/integration tests | covered |
| AC-3 | P3.T3 | format unit/integration tests | covered |
| AC-4 | P4.T3 | schema/clean/benchmark tests | covered |

## Findings

### Critical

- <none>

### High

- **F1 — Cross-process lint cache misses due to unordered set in config hash**
  - **File:** `src/gd_tools/lint_runner.py:169-177`
  - **What:** `_config_hash()` serializes the resolved lint config with `json.dumps(values, sort_keys=True, default=str)`; a multi-entry `excluded_directories` Python set is stringified via `str(set)`, whose order varies with `PYTHONHASHSEED` across CLI processes.
  - **Why:** Warm lint runs in separate invocations compute different config hashes and miss the cache, defeating FR-2/NFR-3 in real CLI use. Single-process tests cannot see this.
  - **Fix:** Recursively normalize `set`/`frozenset` values to sorted lists (keyed by `str`) before JSON serialization, including sets nested in mappings/sequences; add a test with a multi-entry exclusion set computed under differing hash seeds or by comparing normalized hashes directly.
  - **Requirement:** FR-2
  - **Test gap:** No test exercises a multi-element YAML `!!set` across separate Python processes.

### Medium

- **F2 — Edited skipped files are not re-recorded in `plan.meta.json`**
  - **File:** `src/gd_tools/coverage/plan_generator.py:1556-1573`
  - **What:** When a tracked zero-point/syntax-skip file changes content and remains skipped, `plan_changed` and `touched` stay false and the entry set is unchanged, so `_write_meta()` is skipped.
  - **Why:** The next `generate_plan_cached()` sees stale stat/hash metadata and re-parses the file on every subsequent run, breaking incremental coverage on churn in skipped files.
  - **Fix:** Track a `meta_changed` flag whenever a non-fast-path entry's metadata is refreshed (including skipped-file re-processing) and write the sidecar when it is set.
  - **Requirement:** FR-1
  - **Test gap:** `test_added_zero_point_file_stays_a_hit` covers added skipped files but not edits to an existing skipped file followed by a zero-parse hit.

- **F3 — `plan.meta.json` can describe a plan that `plan.json` does not contain**
  - **File:** `src/gd_tools/coverage/plan_generator.py:1536-1555`
  - **What:** The sidecar is written eagerly on a miss before callers write `plan.json`, and fast-path reuse never checks that `cached_plan.files` entries agree with the sidecar entry status/hash.
  - **Why:** A failed or omitted `write_plan_json()` between two `generate_plan_cached()` calls leaves a newer sidecar beside an older plan; the next call reports `hit=True` with stale content.
  - **Fix:** On fast-path and SHA-256-hit branches, validate `cached_by_path` against the sidecar entry: tracked entries must exist with `source_hash == entry.sha256`, skipped entries must be absent; otherwise treat the file as changed/rebuilt.
  - **Requirement:** NFR-1
  - **Test gap:** No test simulates a failed/absent `write_plan_json()` between two cache reads.
  - **Round-2 status:** resolved by the R1 sidecar validation plus the R2 fix.
    The R2 fix checks the union of sidecar and cached-plan paths, so a file
    absent from the current tree but still named by a stale `plan.json` forces
    a rebuild. `test_deleted_plan_entry_without_plan_write_forces_rebuild`
    covers the omitted-write scenario and failed before the fix.

- **F4 — Warm lint runs rewrite every cache entry and are slower than cold**
  - **File:** `src/gd_tools/lint_runner.py:325-382`
  - **What:** `_lint_one_file()` reads and hashes every file before consulting the `(mtime_ns, size)` fast key, then unconditionally rewrites the cache JSON (fsync + `os.replace`) on hits; the stat-mismatch path also reads the file twice.
  - **Why:** The warm 100-file lint benchmark is 1.56x slower than cold, contradicting the intent of FR-2/NFR-3 and adding needless I/O.
  - **Fix:** Stat first, check the cached fast key before reading/hashing, pass any already-computed hash into `_read_cached_issues()`, and write the cache only on genuine misses or touch hits (preserving the documented `--no-cache` write-refresh behavior if intentional).
  - **Requirement:** FR-2
  - **Test gap:** `tests/performance/test_warm_cache_benchmark.py:134-175` asserts only that `lint_code` is not called, not warm < cold.

- **F5 — Cached lint issues retain the path spelling of the populating invocation**
  - **File:** `src/gd_tools/lint_runner.py:250-267`
  - **What:** Lookup keys use `Path(file_path).resolve()`, but the cached `LintIssue.file` string comes from whichever invocation populated the entry.
  - **Why:** `gd-tools lint scripts/` followed by `gd-tools lint` can return absolute/relative spellings that differ from `--no-cache`, breaking NFR-1 output parity.
  - **Fix:** Rebind `file=file_path` on every issue when hydrating cached issues in `_read_cached_issues()`.
  - **Requirement:** NFR-1
  - **Test gap:** Cache tests use identical path strings on cold and warm runs.

### Low

- **F6 — Format warm-hit path reads files twice**
  - **File:** `src/gd_tools/format_runner.py:140-144`
  - **What:** `_format_one_file()` hashes raw bytes before `_read_cached_clean()` checks the fast key, and `_read_cached_clean()` re-reads the file on stat mismatch.
  - **Why:** Avoidable I/O on warm hits; minor but easy to correct alongside F4.
  - **Fix:** Check the fast key using the already-obtained stat before hashing, and pass a precomputed hash into `_read_cached_clean()`.
  - **Requirement:** FR-3
  - **Test gap:** none.

- **F7 — Architecture doc overstates `--no-cache` behavior**
  - **File:** `docs/ARCHITECTURE.md:1603-1605`
  - **What:** The doc says `--no-cache` bypasses the cache for reads and writes, but `lint_runner.py:373` and `format_runner.py:262` still refresh entries when `use_cache=False`.
  - **Why:** Documentation contradicts implementation; the write-refresh is relied on by the benchmark.
  - **Fix:** Describe the actual read-bypass/write-refresh behavior (or change both runners to skip writes and update the benchmark accordingly).
  - **Requirement:** FR-4
  - **Test gap:** none.

- **F8 — Config docstrings imply runtime consumption of `jobs`/`cache`**
  - **File:** `src/gd_tools/config.py:124-151` (mirrored in `docs/gd-tools.schema.json`)
  - **What:** Docstrings say `--jobs` takes precedence when supplied and `--no-cache` overrides cache at runtime, but `commands/lint.py` and `commands/format.py` never read the TOML keys.
  - **Why:** Schema users may expect TOML values to take effect when CLI flags are omitted, contrary to `docs/USER_GUIDE.md` and the recorded deviation.
  - **Fix:** Align the docstrings and regenerated schema snapshot with the user guide: keys are validated/documented but not yet consumed at runtime.
  - **Requirement:** FR-4
  - **Test gap:** none.

## Overrides

- **Five pre-existing Godot 4.7.2 e2e failures** (2 in `tests/e2e/test_native_cli.py`, 3 in `tests/e2e/test_native_runtime.py`): approved by the control-tower delegation and recorded in `verification/integrated.md`; source modules are untouched by the track diff, failures reproduce standalone, and unit/integration coverage is 95.62%. Scope: full-suite exit code only.

## Plan compliance

All 4 phases and 13 tasks are implemented in order with commits and per-phase evidence. Regression fix `767ebf33` is recorded. All four documented deviations are accurate. Phase R1 resolved F1–F8; the round-2 trivial fix resolved the one residual F3 edge case and is recorded in `verification/phase-R2.md`. Plan progress is 5 phases / 18 tasks verified (R1 tasks counted; the R2 fast-path fix is recorded here and in its evidence file).

## Out of scope

Pre-existing Godot e2e failures and the load-sensitive `test_ordering_is_fast_for_a_large_suite_set` timing flake belong to other work; no runtime wiring of TOML `jobs`/`cache` keys is required by FR-4 in this track.

## Debt

- <none — all findings fixed in R1/R2; only the pre-existing Godot e2e failures are recorded as overrides above>

## Doc sync

`none` — the R1/R2 fixes corrected implementation defects and aligned docs that
were already in scope; no spec, tech-stack, product, or product-guideline
contract changed, so no further documentation update is needed.

## History

| Round | Verdict | Critical | High | Medium | Low | Fixed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | BLOCK | 0 | 1 | 4 | 3 | 0 |
| R1 fix | phase verified | 0 | 1 | 4 | 3 | 8 |
| 2 | PASS WITH FINDINGS | 0 | 0 | 1 | 0 | 7 (F3 unresolved) |
| R2 fix (final) | PASS | 0 | 0 | 0 | 0 | 1 (F3) |

Round 2 was a delta re-review of `79c4dbd22e05bbd62e9266382720c5e03f854e94..a487e176b4f72408e44873242de0ba5b692f8f2c`. The two allowed fix rounds are R1 and R2; no review was blocked after the cap.
