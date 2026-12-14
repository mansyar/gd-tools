## Summary

This track makes coverage planning hash-first and incremental via a
`plan.meta.json` sidecar, then adds thread-pool parallelism and content-addressed
caching to the lint and format runners (`--jobs/-j`, `--no-cache`). It also adds
`jobs`/`cache` config keys with schema regeneration, `clean --cache`/`--all`
support for the tool cache, benchmarks, and documentation. Warm 100-file plan
hits perform zero GDScript parses and are measurably faster; lint/format results
stay byte-identical to serial uncached runs.

## Track

- **ID:** `20261214-incremental-plan-cache-parallel-lint-format`
- **Type:** `feature`
- **Spec:** [`spec.md`](./spec.md)
- **Plan:** [`plan.md`](./plan.md)
- **Review:** [`review.md`](./review.md)
- **PR:** https://github.com/mansyar/gd-tools/pull/63

## What happened

| Phase | Goal | Result | Checkpoint | Notes |
| --- | --- | --- | --- | --- |
| 1: True hash-first incremental coverage plan cache | Sidecar metadata, zero-parse warm hits, re-index on change | verified | `1d9b2f57` | 118 targeted tests; corpus-wide subset checks pass with `--no-cov` |
| 2: Parallel & cached lint runner and CLI | Per-file lint cache, `ThreadPoolExecutor`, `--jobs/-j`, `--no-cache` | verified | `404cf796` | Raw-byte hashing avoids CRLF misses; parser calls serialized with a module lock |
| 3: Parallel & cached format runner and CLI | Per-file clean cache, parallel format, CLI flags | verified | `767ebf33` | Fixed a CLI mock-assertion regression from Phase 2 by conditional kwarg forwarding |
| 4: Config schema, clean target, benchmarks & docs | `jobs`/`cache` keys + schema, `clean --cache`/`--all`, benchmarks, docs | verified (override) | `e87be674` | Full-suite exit 1 only on 5 pre-existing Godot 4.7.2 e2e failures |
| R1: Review fixes | Resolve F1–F8 | verified | `8fd70217` | Deterministic set hashing, stat-first cache reads, path rebinding, plan/meta validation, doc alignment |
| R2: Residual F3 fix | Stale-plan deletion edge case | verified | `8a46169b` | Union of sidecar/cached paths prevents a stale warm hit after a skipped plan write |

Final non-Conductor diff: 21 files, +3015/−237.

## Requirements

- [x] `FR-1` — hash-first `plan.meta.json` sidecar for `generate_plan_cached` (test: `tests/unit/test_plan_generator.py`)
- [x] `FR-2` — `.gd-tools/cache/lint/` with `--jobs/-j` and `--no-cache` (tests: `tests/unit/test_lint_runner.py`, `tests/integration/test_lint_integration.py`)
- [x] `FR-3` — analogous cached/parallel format runner (tests: `tests/unit/test_format_runner.py`, `tests/integration/test_format_integration.py`)
- [x] `FR-4` — `[lint]`/`[format]` config keys, regenerated schema, `clean --cache`/`--all` (tests: `tests/unit/test_schema.py`, `tests/unit/test_clean.py`, `tests/unit/test_cli_clean.py`)
- [x] `NFR-1` — results identical to serial uncached runs (parity tests in all three phase suites)
- [x] `NFR-2` — atomic, thread-safe, fail-open caches (atomic write and corruption tests)
- [x] `NFR-3` — zero parses on warm 100-file hits with measurable speedup (`tests/performance/test_warm_cache_benchmark.py`)
- [x] `AC-1`–`AC-4` — mapped to FR-1 through FR-4 in `verification/integrated.md`

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | pass | `./verification/integrated.md` |
| static | `black --check src/ tests/` | pass | same |
| unit + integration | `CI=true pytest tests/unit tests/integration --no-cov -q` | pass — 2088 passed, 3 skipped | `verification/phase-R2.md`, `verification/integrated.md` |
| coverage | full `CI=true pytest` | 95.62% ≥ 80% gate; exit 1 only on 5 overridden e2e tests | `verification/integrated.md` |
| performance | `GD_TOOLS_RUN_BENCHMARK=1 pytest tests/performance -q --no-cov` | pass — 7 passed | `verification/phase-R2.md` |

`--no-cov` is used only on phase/subset runs because `pyproject.toml` applies a
repo-wide `fail_under=80` gate; the full unit+integration suite satisfies it.

## Review

- **Verdict:** `PASS`
- **Rounds:** 2 (round 1 `BLOCK`; round 2 `PASS WITH FINDINGS`; residual F3 fixed)
- **Fixed:** 8 original findings + 1 residual F3 edge case
- **Accepted/deferred:** 0 findings; 1 override for 5 pre-existing Godot e2e failures (see `review.md`)

## Deviations and risks

- The 5 failing `tests/e2e/test_native_cli.py` / `test_native_runtime.py` tests
  are pre-existing Godot 4.7.2 host issues in untouched native-runtime modules;
  they fail standalone and are recorded in `verification/integrated.md`.
- Cache identity hashes raw bytes because Windows `read_text()` normalizes CRLF,
  which would make a touched-but-unchanged file miss the cache.
- `gdtoolkit`'s Lark parser keeps shared state, so `lint_code()` and
  `format_code()` are serialized by module locks; file I/O, hashing, cache I/O,
  and cross-file scheduling remain parallel.
- TOML `jobs`/`cache` keys are validated and documented but not consumed at
  runtime in this track; `--jobs/-j` and `--no-cache` are the runtime controls.
  CLI kwargs are forwarded only when flags are supplied, preserving existing
  mock assertions.

## Follow-ups

- none

## Rollback

```bash
git revert --no-edit -m 1 <merge-commit>
```

No migrations or feature flags; removing `.gd-tools/cache/{lint,format}` and
`plan.meta.json` restores uncached behavior on the next run.
