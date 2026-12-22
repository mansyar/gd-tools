# Batched multi-suite native test workers, smart import cache, and flat-array coverage collector - Specification

> Requirements are stable. Once an `FR`, `NFR`, or `AC` ID is approved, do not
> renumber it. If a requirement is removed, mark it `Withdrawn` instead of
> deleting it.

## Overview

This track removes the dominant performance ceilings in the native test and
coverage pipeline: one Godot process per suite, per-suite whole-project
instrumentation, full-file hashing on every import check, quadratic coverage
source building, nested-dictionary hit tracking, and per-event runner I/O.
Compatible headless unit suites are batched into worker processes by default,
with per-suite isolation available via `--isolate=suite` and `ISOLATED = true`.
All existing test results, ordering, reporting, coverage, and exit-code
contracts are preserved.

## Problem / Motivation

`gd-tools test` boots a fresh headless Godot process per suite (~800 ms on
Windows), so multi-suite projects spend 40-160 s on repeated engine boots and
whole-project re-instrumentation. Repeat runs pay SHA-256 hashing across every
project asset and `.gd` file, so comment/body edits trigger a full
`godot --headless --import`. Coverage hot paths add O(S x L) inserts, O(L^2)
concatenation, and 3-4 nested dictionary lookups per executed line. The runner
also reopens the NDJSON file per event and awaits process frames even without
integration scenes. Without fixing these, `gd-tools test` remains orders of
magnitude slower than the per-test work it actually performs, and watch/CI
feedback loops stay sluggish.

## Goals & Success Metrics

- **Goal:** Batch compatible headless unit suites into K worker processes by
  default while preserving exact test/reporting/coverage semantics.
  **Metric:** synthetic multi-suite fixture shows **>=20x** speedup versus the
  one-process-per-suite baseline (100-suite class: ~80 s -> ~1.5-3 s target),
  measured before/after and recorded in verification evidence.
- **Goal:** Avoid redundant import hashing and per-suite instrumentation.
  **Metric:** **>=10x-50x** coverage startup / edit-test import-stage
  improvement, and **>=5x-15x** instrumented tight-loop improvement on the
  deterministic benchmark fixture.
- **Goal:** Keep single-suite runs at least as fast and behavior-identical.
- **Goal:** Make batching opt-outable and observable without breaking existing
  CLI/config/exit-code contracts.
- **Metric:** all static, unit, integration, and e2e verification layers pass
  with coverage gate unchanged (line >= 80%, branch >= 70%).

## Scope

### In Scope

- Batch compatible headless unit suites across
  `K = min(cpu_count, ceil(N / batch_size))` worker Godot processes, using the
  existing runner `suites` manifest capability.
- Per-suite isolation escape hatches: `--isolate=suite` CLI flag, per-suite
  `ISOLATED = true` marker, and automatic isolation for integration suites
  (scene/resource/`INTEGRATION` metadata).
- Automatic single-suite retry once in an isolated process when a worker
  crashes or hangs, to distinguish batch contamination from real failures.
- Smart import cache: `(mtime_ns, size)` fast-stat index with SHA-256 fallback,
  and `.gd` freshness hashing limited to declarations that affect
  `.godot/global_script_class_cache.cfg` (`class_name`, `extends`, `@icon`,
  `tool`/`@tool`).
- Precomputed/cached instrumented coverage source in Python alongside
  `plan.json` (and/or reachable-file scoping) reused across suites/workers.
- Flat-array coverage hit tracking (`Array[PackedInt64Array]` indexed by
  file/line).
- Linear coverage source builder and precomputed `line_offsets` in
  `coverage_core.gd` for both native and playtest/fallback modes.
- Runner NDJSON single open `FileAccess` handle and skipping unnecessary
  `await process_frame` stalls when no scene/deferred queue is active.
- Deterministic multi-suite performance fixture/benchmark under
  `tests/performance`, plus evidence in track verification.
- Living docs sync: `conductor/product.md` native runtime direction, `README`,
  `USER_GUIDE`, `ARCHITECTURE`, `TESTING_STRATEGY`, and a `CHANGELOG` entry.

### Out of Scope

- Persistent warm Godot test daemon / IPC / hot reload (`RM-32`).
- Python static preflight fast-path (`RM-31`).
- Incremental watch DependencyGraph wiring / regex parser / disk cache (`RM-29`).
- Rust/PyO3 native GDScript core (`RM-33`).
- `gdlint`/`gdformat`/coverage plan-cache changes delivered in `RM-28`.
- New report formats, editor plugin changes, or changed GDScript coverage
  semantics (only performance and caching).
- New runtime dependencies; no change to exit-code meanings (`0` pass, `1`
  test/coverage failure, `2` environment/config/engine/process failure).

## Functional Requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-1 | By default, compatible headless unit suites run batched into worker Godot processes instead of one process per suite; integration/special suites remain isolated. Batch assignment is deterministic for a given discovery order. | must |
| FR-2 | Default worker count follows `K = min(cpu_count, ceil(N / batch_size))` with a minimum of 1; `--parallel N` (1-32) caps worker processes, and `--parallel 1` runs one worker process that may batch multiple suites. | must |
| FR-3 | `--isolate=suite` forces one Godot process per suite; a suite declaring `ISOLATED = true` is always isolated in its own process; integration suites (scene/resource/`INTEGRATION` metadata) are always isolated. | must |
| FR-4 | When a batch worker crashes or times out/hangs, the affected suites are retried individually once in isolated processes; if a retry passes, its result is used, and if it fails or the retry also crashes, the existing failure/exit-code classification is reported. Interrupt behavior (exit 130, process-tree kill) is preserved. | must |
| FR-5 | Batching preserves existing output/result contracts: discovery-order summaries, per-suite/per-test identity in events and JUnit XML, artifact index, NDJSON progress schema/order, `--shard`, `--exitfirst`, `--watch`, `--changed`, filters (`--suite`, `--test`, `--tag`), `--random-order`/`--seed`, `--durations`, and `--coverage`. `--exitfirst` stops dispatching new batches after the first failing suite is observed, with in-flight batches draining. | must |
| FR-6 | The import freshness cache uses an `(mtime_ns, size)` fast-stat index with SHA-256 fallback; `.gd` changes only invalidate when declaration-affecting constructs (`class_name`, `extends`, `@icon`, `tool`/`@tool`) change, so body/comment-only edits do not force `godot --headless --import`. `--no-cache` bypasses the cache and forces import; cache errors fail open. | must |
| FR-7 | Coverage instrumentation is precomputed/cached and reused across suites and workers instead of reloading and transforming every project file inside every suite process; cached artifacts invalidate on plan/addon/Godot/source changes and bypass with `--no-cache`; coverage output is identical with cache enabled or bypassed. | must |
| FR-8 | Native coverage hit tracking uses flat packed arrays indexed by file and line, removing nested dictionary lookups per executed line while preserving the coverage JSON contract and native/playtest parity. | must |
| FR-9 | `coverage_core.gd` precomputes line offsets and uses a linear source builder, eliminating repeated `PackedStringArray.insert()`, full-source `_offset_of` splits, and quadratic concatenation, with identical instrumented GDScript behavior for all existing constructs. | must |
| FR-10 | The test runner keeps one open `FileAccess` handle for NDJSON event output and avoids unconditional `await process_frame` stalls when no integration scene/deferred queue is active; event schema, ordering, and flush-on-shutdown behavior are preserved. | must |
| FR-11 | The test CLI exposes `--isolate=suite`, updates `--parallel` help text to describe the worker cap and batch-by-default behavior, and verbose output reports batch layout and isolation retries without changing normal output or `--json` envelope shapes. | should |
| FR-12 | Behavior-facing documentation is updated for batch-by-default, worker/isolation semantics, cache behavior, and performance results. | must |

## Non-Functional Requirements

| ID | Requirement |
| --- | --- |
| NFR-1 | Performance targets measured on the deterministic benchmark fixture: >=20x multi-suite native test startup, >=10x coverage import/instrumentation startup, >=5x instrumented tight loops; no wall-clock pass/fail gate is added to CI, but evidence is recorded. |
| NFR-2 | Works on Windows, macOS, and Linux with Godot 4.5+ (repo 4.7.x); no new third-party runtime dependency (standard library process pool only). |
| NFR-3 | Result, reporting, artifact, exit-code, and coverage parity with the existing sequential path; cache failures fail open and never corrupt results. |
| NFR-4 | No leaked Godot processes or temp files after crash, hang, retry, or interrupt; cache writes are atomic/safe for concurrent runs. |
| NFR-5 | Project coverage gate remains line >= 80%, branch >= 70%; single-suite cold/warm performance does not regress beyond noise. |
| NFR-6 | Random-order/seed determinism and deterministic batch assignment keep runs reproducible. |

## Acceptance Criteria

| ID | Criterion | Verifies |
| --- | --- | --- |
| AC-1 | A multi-suite unit fixture executes with suite batches in K worker processes by default, assigning suites deterministically. | FR-1 |
| AC-2 | `--parallel N` caps workers at N; `--parallel 1` runs one worker that may batch suites; the K formula is unit-tested for 0/1/many suites and low cpu_count. | FR-2 |
| AC-3 | `--isolate=suite`, `ISOLATED = true`, and integration suites each run in one process per suite, verified by unit/integration tests. | FR-3 |
| AC-4 | Simulated worker crash/hang triggers exactly one isolated retry per affected suite; passing retry uses retry result, persistently failing retry reports the proper exit code, and interrupt still kills child processes (exit 130). | FR-4 |
| AC-5 | Composition tests pass with parity for `--parallel`, `--shard`, `--exitfirst`, `--watch`, `--changed`, filters, `--random-order`/`--seed`, `--durations`, and coverage outputs. | FR-5 |
| AC-6 | Import-cache tests prove fast-stat hits skip SHA-256, comment/body-only `.gd` edits skip import, declaration edits and asset changes invalidate, `--no-cache` forces import, and corrupt caches fail open. | FR-6 |
| AC-7 | Instrumentation reuse tests prove per-suite/worker cache reuse, invalidation on plan/addon/Godot/source changes, `--no-cache` bypass, and coverage output identical to the uncached path. | FR-7 |
| AC-8 | Coverage parity tests for native and playtest modes pass with flat-array hits; tight-loop benchmark records >=5x improvement. | FR-8, NFR-1 |
| AC-9 | Instrumentation parity tests pass for nested, multiline, ternary, `and`/`or`, `assert`, exclusions, and fallback cases; benchmark records >=5x improvement. | FR-9, NFR-1 |
| AC-10 | Runner tests verify identical NDJSON event schema/order with a single open handle and no unnecessary frame awaits when no scene is active. | FR-10 |
| AC-11 | CLI help/tests cover `--isolate=suite` and updated `--parallel` behavior; verbose output reports batch layout/retries; `--json` output shape unchanged. | FR-11 |
| AC-12 | Living docs and CHANGELOG are updated and doc checks pass. | FR-12 |
| AC-13 | Deterministic benchmark fixture/evidence records before/after measurements against the targets (or explains measured variance). | NFR-1 |
| AC-14 | Full static, unit, integration, and e2e verification passes with coverage gate met; no leaked processes/temp files in failure tests. | NFR-2, NFR-3, NFR-4, NFR-5, NFR-6 |

## Edge Cases

- Zero or one suite, fewer suites than workers, exact `batch_size` boundaries,
  and heterogeneous unit/integration suite mixes.
- `--shard` selecting a single or empty suite set before batching.
- `--exitfirst` failure mid-batch: in-flight batch drains, no new batches are
  dispatched, unexecuted suites are not reported as results.
- Worker crash before emitting any result, crash mid-batch, hang/timeout,
  multiple affected suites, and retry also crashing/hanging.
- `ISOLATED` marker absent vs `true`; invalid values are treated conservatively.
- Relative paths in artifacts/JUnit/events remain stable regardless of worker
  cwd.
- Import cache: mtime-only change, size-change with same mtime, content change
  with same metadata, malformed `.gd` declaration parsing, corrupt/missing
  cache, concurrent runs, and `--no-cache`.
- Instrumentation cache: plan/version/addon/Godot change, corrupt cache,
  sharded coverage, `--no-cache`, and playtest fallback.
- Coverage edge constructs already covered by parity tests: multiline/ternary
  branches, `and`/`or`/assert, exclusion annotations, integration scenes.
- NDJSON crash/truncation, Windows file locking/newlines, Unicode paths.
- Random order with fixed seed and batch assignment determinism.

## Dependencies

- **Tracks:** none. (This track precedes and unblocks RM-31 and RM-32; RM-29 is
  independent.)
- **External:** Godot 4.5+ binary required for integration/e2e parse and native
  checks (existing local manual exception); existing dev/test dependencies
  only; no new runtime dependency.

## Open Questions & Assumptions

- **Assumption:** "compatible headless unit suites" means suites without
  integration scene/resource metadata and without `ISOLATED = true`; all
  integration/special suites stay one-per-process.
- **Assumption:** Default `batch_size` heuristic and worker cap are chosen
  during implementation and documented; `--parallel N` caps workers and
  preserves the 1-32 range; `--isolate=suite` is CLI-only (no new `[test]`
  config key unless needed for parity).
- **Assumption:** Performance targets are benchmark targets measured on a
  deterministic fixture, not hard CI timing gates; real-project results are
  recorded with caveats.
- **Assumption:** No protocol schema change is required; any internal payload
  additions remain backward-compatible with existing protocol consumers.
- **Assumption:** Updating `conductor/product.md` as part of docs sync is
  authorized because batch-by-default changes the documented runtime default.

## References

- `docs/PERFORMANCE_ROADMAP.md#rm-26` (RM-26 bottleneck map, planned changes,
  expected speedups) and Section 1 physical floors.
- `conductor/roadmap.md` (RM-26 row) and `conductor/product.md` (native runtime
  direction).
- `docs/PERFORMANCE_ROADMAP.md` metrics table (`#rm-31`, `#rm-32` downstream
  dependencies).
- Code touchpoints: `src/gd_tools/native_test/{orchestrator,command,discovery,import_cache}.py`,
  `src/gd_tools/coverage/plan_generator.py`,
  `src/gd_tools/addons/gd-tools-test/{gd_tools_test_runner.gd,gd_tools_native_coverage.gd}`,
  `src/gd_tools/addons/gd-tools-coverage/{coverage_core.gd,coverage.gd}`.
