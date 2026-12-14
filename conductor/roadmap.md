# Conductor Roadmap

<!-- next-rm-id: 25 -->

> Planned and future work. The roadmap stores **intent** — ordering, priority,
> and dependencies — not live state. `conductor-status` joins every entry whose
> `track` column is filled to that track's real metadata and registry state, so
> this file never has to be kept in sync by hand. Reorder rows within a bucket
> to set sequence. The roadmap is forward-looking: when a track completes, the
> completion commit removes its row — there is no Done bucket. Abandoned tracks
> move to `Dropped` with an `abandoned after <track-id>` reason. Use
> `conductor-roadmap` to add, refine, promote, or drop items; do not hand-edit
> the `id` or `track` columns.

## Now

| id | title | type | priority | depends_on | track | origin |
| --- | --- | --- | --- | --- | --- | --- |
| RM-4 | Unify GDScript coverage collectors and fix playtest/addon parity | refactor | high | RM-3 | 20261214-unify-coverage-collectors-playtest | user |
| RM-5 | Fix editor plugin coverage heatmap, output capture, and dock polish | bug | high | RM-3 | — | user |
| RM-7 | Prepare v1.0.0 release readiness, CI hardening, and docs truth pass | chore | high | RM-1, RM-2, RM-3, RM-6 | — | user |

## Next

| id | title | type | priority | depends_on | track | origin |
| --- | --- | --- | --- | --- | --- | --- |
| RM-8 | Add orphan node/leak detection, autofree helpers, and expect_push_error | feature | high | RM-2 | — | user |
| RM-9 | Add unified check command, doctor --fix, addons update, and JSON/SARIF parity | feature | high | RM-1 | — | user |
| RM-10 | Implement true hash-first incremental plan cache and parallel/cached lint & format | feature | high | RM-3 | — | user |
| RM-11 | Upgrade assertions, Doubler, and snapshot serializer for Godot types & CI check mode | feature | high | RM-2 | — | user |
| RM-21 | Add universal --json CLI envelope, strict stdout/stderr hygiene, and compact agent failure & uncovered-coverage output | feature | high | RM-3 | — | user |
| RM-12 | Build GDScript/scene dependency graph for --changed and interactive --watch v2 | feature | medium | RM-2 | — | user |
| RM-13 | Upgrade HTML coverage report with full source context and multi-format output | feature | medium | RM-3 | — | user |
| RM-14 | Upgrade Godot Editor Plugin with test tree, click-to-jump, and lint/format actions | feature | medium | RM-5 | — | user |
| RM-15 | Publish reusable cached GitHub Action (setup-gd-tools) | feature | medium | RM-7 | — | user |
| RM-20 | Isolate tests/integration/test_coverage_playtest_cli.py from TERM=dumb Rich width clamping | bug | medium | 20261214-prune-unnecessary-unit-tests | — | implement:20261214-prune-unnecessary-unit-tests |
| RM-22 | Add agent onboarding scaffolding (AGENTS.md snippet and bundled gd-tools skill) in gd-tools init | feature | medium | RM-21 | — | user |
| RM-24 | Update stale protocol_version 3 manifests in tests/e2e/test_native_runtime.py to protocol_version 4 | bug | medium | — | — | implement:20261214-unify-coverage-collectors-playtest |

## Later

| id | title | type | priority | depends_on | track | origin |
| --- | --- | --- | --- | --- | --- | --- |
| RM-16 | Support inline-block and multi-line lambda coverage plus function coverage & globs | feature | medium | RM-4 | — | user |
| RM-17 | Add scene/input simulation helpers, custom test base classes, and flexible parameterization | feature | medium | RM-8 | — | user |
| RM-18 | Add working-tree patch coverage, shift-aware diffs, playtest merge, and hotspots/badges | feature | low | RM-3 | — | user |
| RM-19 | Add managed Godot binary installer (gd-tools godot install) | feature | low | — | — | user |
| RM-23 | Add optional gd-tools mcp server exposing typed test, check, lint, format, coverage, and doctor tools | feature | low | RM-21 | — | user |

## Dropped

| id | title | reason |
| --- | --- | --- |
