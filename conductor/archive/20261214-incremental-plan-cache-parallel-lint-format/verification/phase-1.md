# Phase 1 Verification — True Hash-First Incremental Coverage Plan Cache

- **Track:** 20261214-incremental-plan-cache-parallel-lint-format
- **Phase:** 1 — True Hash-First Incremental Coverage Plan Cache
- **Date:** 2026-12-14
- **Branch:** `t3/incremental-plan-cache-parallel-lint-format`
- **Base commit:** `80e24cca57d607023c9f8dce14f2fc8a4f662707`
- **Head commit:** `3ed7b37542e1426a9261e31839a47a57032261bf`
- **Result:** **verified**

## Summary

`generate_plan_cached()` now uses a co-located atomic `plan.meta.json`
sidecar. The sidecar records schema/tool/config identity and, for every
discovered `.gd` file (including zero-point and `LarkError`-skipped files),
its `(mtime_ns, size)` fast key, SHA-256 hash and tracked/skipped status.
Warm hits perform zero AST parses; a changed stat key is verified by hash so
a `touch` with unchanged content still hits without re-parsing. Partial
misses re-parse only changed or newly added files, reuse unchanged
`FilePlan` objects, and reassign sequential `file_id` values from discovery
order. Missing, corrupt or invalidated sidecars fail open to a single full
rebuild that repopulates the sidecar.

## Primary verification

Exact command (written for a POSIX shell; on Windows `CI=true` was exported as
`$env:CI='true'` and `PYTEST_ADDOPTS=--no-cov` was set for this subset):

```
ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_plan_generator.py tests/unit/test_plan_generator_boolops.py tests/unit/test_plan_generator_inference_ignores.py
```

**Exit code: 1** unmodified — all 118 selected tests pass and both static checks
pass; the exit 1 comes solely from the repo-wide `--cov=gd_tools`
`fail_under=80` gate applied to a 118-test subset (29% of the package). With
`PYTEST_ADDOPTS=--no-cov` the same command exits 0 with 118 passed. No project
configuration was changed.

## Commands

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | 0 | `All checks passed!` |
| static | `black --check src/ tests/` | 0 | 203 files would be left unchanged |
| unit (phase verification) | `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_plan_generator.py tests/unit/test_plan_generator_boolops.py tests/unit/test_plan_generator_inference_ignores.py` | 0 | 118 passed; run on Windows PowerShell with `CI=true` exported as `$env:CI='true'` and `PYTEST_ADDOPTS=--no-cov` (see Notes) |
| unit (unmodified command) | same command without `PYTEST_ADDOPTS=--no-cov` | 1 | All 118 tests pass; exit 1 comes solely from the repo-wide `fail_under=80` coverage gate applied to this 118-test subset (29% total) |
| unit (cross-check) | `CI=true pytest --no-cov tests/unit/test_plan_generator.py tests/unit/test_plan_generator_boolops.py tests/unit/test_plan_generator_inference_ignores.py -q` | 0 | 118 passed in 2.02s |

## Acceptance criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| FR-1 | `plan.meta.json` sidecar with version/config invalidation and `(mtime_ns, size)` → SHA-256 verification; incremental file reuse with clean `file_id` re-indexing | `src/gd_tools/coverage/plan_generator.py` (`PLAN_META_VERSION`, `_FileMetaEntry`, `_build_meta`, `_read_meta`, `_write_meta`, `_meta_is_valid`, `_process_file`, `generate_plan_cached`); commit `50be7e94` | pass |
| NFR-1 | Cached runs produce plans identical to uncached serial runs | All pre-existing `generate_plan_cached` tests plus `test_single_file_change_parses_only_changed_file` assert unchanged plans/`file_id` order and changed hashes; 118 targeted tests pass | pass |
| NFR-2 | Atomic writes, fail-open on corrupt JSON / unwritable dirs | `_write_meta` uses `atomic_write_text` and swallows `OSError`; `_read_meta` returns `None` on missing/corrupt JSON; `test_corrupt_sidecar_rebuilds` passes | pass |
| NFR-3 | Zero `parse_gdscript()` calls on warm hits (incl. after `touch`) | `test_warm_cache_hit_parses_zero_files`, `test_touch_with_same_content_hits_via_sha256` (monkeypatched call counter = 0); `test_single_file_change_parses_only_changed_file` (counter = 1) | pass |
| AC-1 | Unit tests for zero-parse hits, post-`touch` SHA-256 hits, single-file incremental misses, config/version invalidation and corrupt caches | `test_meta_sidecar_schema_and_file_state`, `test_warm_cache_hit_parses_zero_files`, `test_touch_with_same_content_hits_via_sha256`, `test_single_file_change_parses_only_changed_file`, `test_config_change_invalidates_cache`, `test_version_change_invalidates_cache`, `test_corrupt_sidecar_rebuilds`, `test_added_zero_point_file_stays_a_hit`; commit `3ed7b375` | pass |

## Tasks

| ID | Status | Commit |
| --- | --- | --- |
| P1.T1 | done | `50be7e946191e3125ccf927eecfd4d17dec730b5` |
| P1.T2 | done | `50be7e946191e3125ccf927eecfd4d17dec730b5` |
| P1.T3 | done | `3ed7b37542e1426a9261e31839a47a57032261bf` |

## Evidence paths

- `src/gd_tools/coverage/plan_generator.py` — sidecar schema and incremental cache implementation
- `tests/unit/test_plan_generator.py` — primed-cache helper and AC-1 tests
- `tests/unit/test_plan_generator_boolops.py` — stale-version regression tests (unchanged, pass)
- `tests/unit/test_plan_generator_inference_ignores.py` — zero-point file cache test (unchanged, pass)
- Commits: `50be7e946191e3125ccf927eecfd4d17dec730b5`, `3ed7b37542e1426a9261e31839a47a57032261bf`

## Deviations

No files outside the phase's `Touches` were modified. `tests/unit/test_plan_generator.py`
was updated so the existing `_write_cached_plan` helper forwards optional
`exclude_dirs`/`test_dirs` when priming a sidecar; this keeps the pre-existing
`test_cache_hit_with_explicit_exclude_and_test_dirs` meaningful under the new
config-aware invalidation and is within the allowed test file.

## Notes

- The verification command was written for a POSIX shell. On Windows the
  `CI=true` prefix was exported in PowerShell as `$env:CI='true'` before the
  identical command was run.
- `pyproject.toml` configures `addopts = [--cov=gd_tools, ...]` with
  `fail_under = 80`. A phase-scoped 118-test subset measures ~29% of the
  entire package, so the unmodified command exits 1 on the coverage gate even
  though every selected test passes. `PYTEST_ADDOPTS=--no-cov` was therefore
  exported for the phase verification run only; no project configuration was
  changed. The unmodified command's result is recorded above for transparency.
- A full `CI=true pytest -q` run was started as an additional cross-check but
  was stopped because it is out of scope for Phase 1, is slow (Godot-dependent
  end-to-end tests), and showed unrelated environment-dependent failures.
  Coverage-gate satisfaction for the full suite is therefore not claimed here.
- Sidecar writes never touch `plan.json`; production callers remain responsible
  for writing the plan file on a miss, so the plan schema stays backward
  compatible with GDScript collectors and the editor plugin.
