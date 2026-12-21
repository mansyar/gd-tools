# Conductor Roadmap

<!-- next-rm-id: 34 -->

> Planned and future work. The roadmap stores **intent** — ordering, priority,
> and dependencies — not live state. `conductor-status` joins every entry whose
> `track` column is filled to that track's real metadata and registry state, so
> this file never has to be kept in sync by hand. Reorder rows within a bucket
> to set sequence. The roadmap is forward-looking: when a track completes, the
> completion commit removes its row — there is no Done bucket. Abandoned tracks
> move to `Dropped` with an `abandoned after <track-id>` reason. Use
> `conductor-roadmap` to add, refine, promote, or drop items; do not hand-edit
> the `id` or `track` columns. Performance track baselines and exact `file:line`
> specifications live in [docs/PERFORMANCE_ROADMAP.md](../docs/PERFORMANCE_ROADMAP.md).

## Now

| id | title | type | priority | depends_on | track | origin |
| --- | --- | --- | --- | --- | --- | --- |

## Next

| id | title | type | priority | depends_on | track | origin |
| --- | --- | --- | --- | --- | --- | --- |
| RM-26 | Batched multi-suite native test workers, smart import cache, and flat-array coverage collector (docs/PERFORMANCE_ROADMAP.md#rm-26) | feature | high | — | — | user |
| RM-27 | Fast CLI startup, lazy Click loading, non-blocking update check, and parallel doctor/init (docs/PERFORMANCE_ROADMAP.md#rm-27) | refactor | high | - | 20261221-fast-cli-startup-lazy-loading | user |
| RM-28 | Fix lint/format/coverage cache hot paths and add ProcessPoolExecutor + parallel check stages (docs/PERFORMANCE_ROADMAP.md#rm-28) | refactor | high | — | — | user |
| RM-29 | Wire incremental DependencyGraph into watch mode with regex parser and disk cache (docs/PERFORMANCE_ROADMAP.md#rm-29) | refactor | high | — | — | user |
| RM-30 | Cache Godot binaries in CI, session-import E2E fixtures, and enable xdist on integration/E2E (docs/PERFORMANCE_ROADMAP.md#rm-30) | chore | high | — | — | user |
| RM-15 | Publish reusable cached GitHub Action (setup-gd-tools) | feature | medium | RM-7 | — | user |
| RM-31 | Add Python static preflight fast-path for standard unit suites (docs/PERFORMANCE_ROADMAP.md#rm-31) | refactor | medium | RM-26 | — | user |

## Later

| id | title | type | priority | depends_on | track | origin |
| --- | --- | --- | --- | --- | --- | --- |
| RM-32 | Add persistent warm Godot test daemon (TCP/stdio IPC + hot reload) for sub-50ms watch loops (docs/PERFORMANCE_ROADMAP.md#rm-32) | feature | high | RM-26, RM-29 | — | user |
| RM-16 | Support inline-block and multi-line lambda coverage plus function coverage & globs | feature | medium | RM-4 | — | user |
| RM-17 | Add scene/input simulation helpers, custom test base classes, and flexible parameterization | feature | medium | RM-8 | — | user |
| RM-33 | Evaluate and build Rust/PyO3 native GDScript core (gd-tools-core) replacing gdtoolkit Lark (docs/PERFORMANCE_ROADMAP.md#rm-33) | feature | medium | RM-28 | — | user |
| RM-18 | Add working-tree patch coverage, shift-aware diffs, playtest merge, and hotspots/badges | feature | low | RM-3 | — | user |
| RM-19 | Add managed Godot binary installer (gd-tools godot install) | feature | low | — | — | user |
| RM-23 | Add optional gd-tools mcp server exposing typed test, check, lint, format, coverage, and doctor tools | feature | low | RM-21 | — | user |

## Dropped

| id | title | reason |
| --- | --- | --- |
| RM-20 | Isolate tests/integration/test_coverage_playtest_cli.py from TERM=dumb Rich width clamping | already fixed on main in PR #60 (179ed153); 5/5 tests pass under TERM=dumb and NO_COLOR=1 |
| RM-24 | Update stale protocol_version 3 manifests in tests/e2e/test_native_runtime.py to protocol_version 4 | already fixed on main; zero protocol_version 3 manifests remain and cited tests pass on protocol_version 4 |
