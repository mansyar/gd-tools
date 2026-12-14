# Implement true hash-first incremental plan cache and parallel/cached lint & format — Specification

> Requirements are stable. Once an `FR`, `NFR`, or `AC` ID is approved, do not
> renumber it. If a requirement is removed, mark it `Withdrawn` instead of
> deleting it.

## Overview

Eliminate wasted re-parsing and sequential bottlenecks across `gd-tools` coverage planning, linting, and formatting. This track turns `generate_plan_cached()` into a genuine `mtime_ns + size` -> SHA-256 hash-first incremental plan cache (zero AST parses on hits, per-file incremental reuse on partial misses), adds thread-safe content-hash caching and parallel execution (`--jobs` / `-j`, `--no-cache`) to `lint` and `format`, adds optional config keys in `config.py`, and integrates `.gd-tools/cache/` with `gd-tools clean`.

## Problem / Motivation

Large Godot projects suffer avoidable slowdowns on repeated CLI runs:
- `coverage/plan_generator.py:generate_plan_cached` comments "no AST parsing" while unconditionally calling `parse_gdscript()` on every `.gd` file during every cache check, and on a single modified file it discards the whole plan and calls `generate_plan()` sequentially from scratch. It also fails to invalidate on `exclude_dirs`, `test_dirs`, `gd-tools` version, or `gdtoolkit` version changes when the resulting included file set looks similar.
- `lint_runner.py` and `format_runner.py` read, parse, lint, and format files strictly one file at a time with no cache or worker pool (`--jobs`/`-j`, `--no-cache`), repeating identical `gdtoolkit` Lark parses on unchanged scripts.
- `clean.py` does not currently manage a shared `.gd-tools/cache/` root for lint/format caches.

## Goals & Success Metrics

- **Goal:** Make warm coverage planning, `gd-tools lint`, and `gd-tools format` fast on unchanged or partially changed Godot projects without changing lint, format, or coverage semantics.
- **Metric:** Unit tests prove zero `parse_gdscript()` invocations on warm coverage plan hits (even after `touch`), single-file incremental cache misses parse only the changed file, warm/parallel `lint` and `format` match serial uncached results byte-for-byte in discovery order, and benchmarks show measurable speedup on warm runs.

## Scope

### In Scope

- Hash-first (`mtime_ns` + `size` fast check -> SHA-256) incremental plan cache in `src/gd_tools/coverage/plan_generator.py` using an atomic sidecar (`plan.meta.json` alongside `plan.json` so `plan.json` stays backward-compatible with GDScript collectors and the editor plugin).
- Recording `PLAN_VERSION`, `gd_tools` version, `gdtoolkit` version, `exclude_dirs`, `test_dirs`, and all discovered file entries (including zero-point & `LarkError`-skipped files) in the plan cache metadata so hits do zero AST parsing and partial changes re-parse only changed/added files with deterministic sequential `file_id` assignment.
- Content-hash cache (`.gd-tools/cache/lint/`) and `ThreadPoolExecutor` concurrency (`--jobs`/`-j`, `--no-cache`) in `lint_runner.py` and `commands/lint.py`, preserving discovery-order diagnostics and safe `--fix` behavior.
- Content-hash cache (`.gd-tools/cache/format/`) and `ThreadPoolExecutor` concurrency (`--jobs`/`-j`, `--no-cache`) in `format_runner.py` and `commands/format.py`, preserving `check_formatting_safety()` and deterministic ordering.
- Optional `[lint]`/`[format]` `jobs` & `cache` settings in `config.py` (with `docs/gd-tools.schema.json` regenerated) and `.gd-tools/cache` inventory/removal under `clean.py` (`--cache` and `--all`).

### Out of Scope

- GDScript/scene dependency graph for `--changed` or watch mode v2 (`RM-12`).
- Changing the coverage `plan.json` schema (`PLAN_VERSION = 10`) or GDScript instrumentation logic.

## Functional Requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-1 | Refactor `generate_plan_cached` (`coverage/plan_generator.py`) to check `PLAN_VERSION`, `gd_tools` version, `gdtoolkit` version, `exclude_dirs`, and `test_dirs` from atomic sidecar metadata (`plan.meta.json`), verify files via `(mtime_ns, size)` -> SHA-256 without invoking `parse_gdscript()` on hits, and incrementally re-parse only modified or newly added files on partial misses while re-indexing `file_id` cleanly. | must |
| FR-2 | Add thread-safe caching under `.gd-tools/cache/lint/` (keyed by cache schema version, `gdtoolkit` version, `gdlintrc` content hash, and file SHA-256 with `mtime_ns + size` fast lookup) and `ThreadPoolExecutor` execution (`--jobs`/`-j`, `--no-cache`) to `lint_runner.py` and `commands/lint.py`, handling `--fix` safely and keeping discovery-order issue output. | must |
| FR-3 | Add thread-safe caching under `.gd-tools/cache/format/` (keyed by cache schema version, `gdtoolkit` version, `max_line_length`, and file SHA-256 for clean files) and `ThreadPoolExecutor` execution (`--jobs`/`-j`, `--no-cache`) to `format_runner.py` and `commands/format.py`, keeping `check_formatting_safety()` and deterministic output order. | must |
| FR-4 | Add optional `jobs` and `cache` settings to `LintConfig` / `FormatConfig` in `config.py` (regenerating `docs/gd-tools.schema.json`), and include `.gd-tools/cache` in `clean.py` / `commands/clean.py` (`--cache` and `--all`). | should |

## Non-Functional Requirements

| ID | Requirement |
| --- | --- |
| NFR-1 | Cached and parallel `lint`, `format`, and `generate_plan_cached` runs must produce identical issues, formatting, coverage plans, and exit codes as uncached serial runs (`--jobs 1 --no-cache`). |
| NFR-2 | All cache reads/writes must use atomic writes, tolerate thread concurrency safely, and fail open on corrupt JSON or unwritable cache directories without crashing commands. |
| NFR-3 | Warm 100-file `generate_plan_cached()` hits must execute zero `parse_gdscript()` calls and complete substantially faster than cold generation; parallel lint/format must preserve safe file writes. |

## Acceptance Criteria

| ID | Criterion | Verifies |
| --- | --- | --- |
| AC-1 | Unit tests prove `generate_plan_cached()` invokes `parse_gdscript()` 0 times on cache hits (including post-`touch` matching SHA-256), parses only the single changed file on incremental updates, and invalidates on `exclude_dirs`/`test_dirs`/version changes or corrupt caches. | FR-1 |
| AC-2 | Unit and integration tests prove `gd-tools lint` supports `--jobs`/`-j` and `--no-cache`, skips re-linting unchanged cached files, applies `--fix` cleanly without returning stale errors, and emits identical discovery-ordered results. | FR-2 |
| AC-3 | Unit and integration tests prove `gd-tools format` supports `--jobs`/`-j` and `--no-cache`, skips re-formatting clean cached files, runs `check_formatting_safety()` on edits, and emits identical `--check`/`--diff` output. | FR-3 |
| AC-4 | Unit tests verify `LintConfig`/`FormatConfig` options, `test_checked_in_schema_snapshot_is_current()`, `.gd-tools/cache` cleanup via `gd-tools clean --cache` / `--all`, and warm-vs-cold performance checks. | FR-4 |

## Edge Cases

- File `mtime_ns` changes without content modification (`touch` / `git checkout`): SHA-256 matches, sidecar `mtime_ns` updates, zero re-parse occurs.
- Previously zero-point or `LarkError`-skipped files stay tracked in `plan.meta.json` so repeated cache hits do not re-parse them, while modifications to those files trigger re-evaluation.
- Cache directory absent or read-only, corrupt JSON cache index, or symlinked files inside project discovery: fail open cleanly.
- `--jobs 0` or negative `--jobs` validation exits cleanly with config/argument error (exit 2).
- `lint --fix` updates modified files on disk and either bypasses stale cache hits or records post-fix SHA-256 cleanly.

## Dependencies

- **Tracks:** `20261214-coverage-accuracy-report-fixes` (complete and merged into `main`).
- **External:** None (`gdtoolkit` and `concurrent.futures` are already present).

## Open Questions & Assumptions

- **Assumption:** Storing cache metadata in `plan.meta.json` alongside `plan.json` (instead of adding unexpected keys inside `plan.json` or breaking legacy readers) preserves strict compatibility with `gd-tools-coverage` and `gd-tools-editor`, while missing `plan.meta.json` gracefully triggers one rebuild and populates the sidecar.
- **Assumption:** Using `ThreadPoolExecutor` (rather than `ProcessPoolExecutor`) avoids Windows subprocess/pickle overhead while keeping per-file caching instant across runs; default worker cap `min(8, os.cpu_count() or 1)` is bounded and safe.

## References

- [Product Definition](../../product.md)
- [Product Critique](C:/Users/Ansyar/.t3/userdata/providers/antigravity/ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32/antigravity-acp/brain/9a521cf8-b855-440e-b465-bea25a693309/product_critique.md)
