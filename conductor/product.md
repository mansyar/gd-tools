# Initial Concept

A Python CLI tool (`gd-tools`) that brings a modern development workflow to GDScript projects in Godot 4.5+. It provides a Godot-native GDScript test runtime (`GdToolsTest`) for unit and scene/resource integration tests, wraps mature, community-trusted tools for linting (gdlint) and formatting (gdformat), and fills the remaining gap — code coverage — with a custom hybrid instrumentation system (Python plan generation + GDScript runtime instrumentation + Python reporting).

---

# Product Definition

## 1. Vision Statement

`gd-tools` gives GDScript developers the same professional tooling parity that developers in JavaScript, Python, and Go ecosystems take for granted. One install, one config, one mental model — test, lint, format, and coverage for Godot 4.5+ projects.

The native test runtime provides a familiar CLI and Godot-native lifecycle for unit and scene/resource integration tests. The unique value proposition remains **production-quality code coverage for GDScript** — a capability that no existing tool provides for Godot 4. This is delivered through a custom hybrid architecture, while lint and format continue to provide immediate, low-risk value and onboard users into the ecosystem.

## 2. Target Users (v1 Priority)

The v1 release targets two primary user groups:

### 2.1 GDScript Developers
Individual developers on Godot 4.5+ who want professional tooling parity with other languages. They value:
- Fast, frictionless setup (`gd-tools init` in under a minute)
- Familiar CLI conventions (Jest, pytest, `go test -cover` mental models)
- Readable terminal output with colors and tables

### 2.2 Teams with CI/CD Pipelines
Development teams requiring automated quality gates. They value:
- Exit codes for CI integration (0 = pass, 1 = failure, 2 = config error)
- `--check` flags for non-mutating CI mode
- Machine-readable output (JSON, JUnit XML, LCOV, Cobertura)
- Coverage threshold enforcement (`--min N`)
- Test-run orchestration for CI: `--exitfirst` stops dispatching new suites after the first failing suite (pytest `-x` semantics), and `--shard K/N` splits one run across CI matrix jobs with round-robin suite assignment and per-shard coverage merge
- Cross-platform support (Windows, macOS, Linux)

> *Open-source Godot project maintainers are a secondary audience served by the same tooling, but not the primary design driver for v1.*

## 3. Release Strategy

**Full v1 release.** All five phases of the roadmap are completed before any public release. No incremental/alpha releases ship to PyPI; the first publishable artifact is the complete v1.0.

**Native runtime migration (post-v1).** The `GdToolsTest` initiative is a
product evolution track. It does not retroactively change the historical v1
release gates; the native runtime is the supported default, and the
temporary GUT bridge was removed in v0.6.0.

The roadmap phases:
1. **Phase 0 — Spike:** Validate the riskiest assumption (runtime GDScript instrumentation) before building coverage.
2. **Phase 1 — Foundation:** Project scaffolding, configuration system, Godot binary detection.
3. **Phase 2 — MVP1 (Tool Wrappers):** Lint, format, test runner, init, doctor.
4. **Phase 3 — MVP2 (Coverage System):** Plan generator, tracker addon, hooks, reporter, CLI integration.
5. **Phase 4 — Polish & Release:** Test suite, CI/CD pipeline, documentation, PyPI release.

## 4. Product Positioning

**Phased reveal.** The product is positioned with a gradual introduction of value:

1. **Lead with the familiar.** Lint, format, and the test command are the on-ramp. Lint and format wrap mature tools developers already know, while the native `GdToolsTest` runtime provides a familiar Godot-native testing model without making GUT a permanent dependency.

2. **Introduce the differentiator.** Code coverage is revealed as the unique capability that no other GDScript tooling provides. Once users are comfortable with the unified workflow, coverage extends it with line and branch reporting, CI-friendly formats (LCOV, Cobertura), and HTML reports.

This positioning avoids leading with the riskiest, most complex feature while making the native test runtime the long-term foundation for the unified CLI.

## 5. Core Value Propositions

| Value | Description |
|-------|-------------|
| **Unified workflow** | One install, one config (`gd-tools.toml`), one mental model for test, lint, format, and coverage. |
| **Native test runtime** | `GdToolsTest` provides Godot-native unit and scene/resource integration tests with async execution, structured diagnostics, and line/branch coverage. |
| **Zero-friction bootstrap** | `gd-tools init` gets a project fully set up in under a minute — native test runtime and coverage addon deployed, configs generated. Legacy GUT projects migrate via `gd-tools migrate`. |
| **Coverage gap-filling** | Production-quality line and branch coverage for GDScript — HTML, LCOV, and Cobertura reports that integrate with CI and code review tools. |
| **CI/CD friendly** | Exit codes, `--check` flags, `--quiet` for minimal CI output, machine-readable output, no interactive prompts when run non-interactively. |
| **Migration-friendly testing** | `gd-tools migrate` converts legacy GUT suites and configuration to the native runtime with reviewable changes, without making GUT a permanent architectural dependency. |
| **Standalone compatibility** | gdlint and gdformat continue to work if invoked directly. GUT is not supported since v0.6.0; `gd-tools migrate` is the supported path off it. `gd-tools` is a layer on top, not a lock-in. |
| **Convention over configuration** | Sensible defaults out of the box; config for when conventions don't fit. |
| **Workspace hygiene** | `gd-tools clean` removes generated artifacts under `.gd-tools/` (coverage output, native artifacts, baselines, worker cache, and lint/format tool caches via `--cache`/`--all`) with a safe no-flag inventory, `--dry-run`, and hard protection for project files and addons. |
| **Pre-commit integration** | `gd-tools install-hooks` wires the format check, lint, and test suite into the pre-commit framework, with merge-by-id updates that never clobber foreign hooks. |

## 6. Design Philosophy

- **Wrap mature tools where they fit.** gdlint and gdformat remain battle-tested integrations. Where the Godot testing gap requires project-owned behavior, `gd-tools` owns the focused `GdToolsTest` runtime instead of inheriting a permanent external test-engine dependency.
- **Build only what's missing.** No production-quality GDScript line/branch coverage tool exists for Godot 4. This is the unique value of `gd-tools`.
- **Single source of truth.** One `gd-tools.toml` config drives all tools. `gd-tools init` generates per-tool config files where standalone compatibility is required.

## 7. Non-Goals (v1)

1. The native test runtime is intentionally focused on GDScript unit and scene/resource integration tests; it is not a general-purpose testing ecosystem.
2. Not a linter/formatter engine — we use gdtoolkit.
3. Not a Godot plugin manager — we bootstrap the native test addon, coverage addon, and migration tooling only.
4. No C# support — GDScript only.
5. No Godot < 4.5 support.
6. No IDE/editor integration in v1 — CLI only. (Post-v1 evolution: the
   `gd-tools` editor plugin — a test/coverage dock and inline coverage
   heatmap overlay — is now deployed by `gd-tools init`; see Roadmap
   Track 35.)

## 8. Success Criteria

A successful v1.0 release is defined by:

- **PyPI publish.** The package is published to PyPI and installable via `pip install gd-tools-cli`. This is the primary release gate — the product is not "released" until it is on PyPI and a clean-environment install produces a working `gd-tools --version`.

Native test runtime migration gates (all completed; the GUT bridge was removed in v0.6.0):

- A clean Godot project runs native tests without GUT installed.
- `gd-tools test` uses the native runtime by default.
- Native unit and scene/resource integration tests run on Godot 4.5+.
- Async execution, lifecycle hooks, selectors, tags, and structured diagnostics are reliable.
- Line and branch coverage work without a permanent native test autoload.
- The bounded GUT bridge supported migration without silent configuration loss (now superseded by `gd-tools migrate`, retained permanently).

Supporting success metrics (measured but not gating):
- All CLI commands (test, lint, format, coverage, init, doctor, config, install-hooks) functional end-to-end.
- gd-tools itself achieves ≥80% line coverage, ≥70% branch coverage.
- GitHub Actions CI pipeline completes in under 10 minutes.
- Install-to-first-run time under 2 minutes.

## 9. Native Test Runtime Direction

**Status:** Complete — the native runtime is the sole supported path (v0.6.0)
**Scope:** Post-v0.4 native testing initiative

### Decision

`gd-tools` will develop its own Godot-native test runtime and addon. The
public native API is `GdToolsTest` / `GdToolsTestRunner`.

The native runtime is the default execution path for `gd-tools test`.
GUT-style suites are no longer runnable: the built-in compatibility bridge
(shipped in v0.5.0) was removed in v0.6.0, and `gd-tools migrate` is the
permanent migration path.

### Runtime model

- Python owns configuration, discovery, filtering, process orchestration,
  reporting, and exit codes.
- Godot owns test loading, lifecycle execution, assertions, async waits,
  scene-tree interaction, and native coverage activation.
- Native suites are class-based and extend `GdToolsTest`, which extends
  `Node`.
- Tests are discovered by configured directories or exact file selectors, with
  class-level tag filters and `test_*` method discovery.
- Signal assertions are first-class: `watch_signals(obj)` records every
  emission of every declared signal on any Object (Node, RefCounted, or
  double) for the current test; `assert_signal_emitted`,
  `assert_signal_not_emitted`, `assert_signal_emit_count`,
  `assert_signal_emitted_with_args` (element-wise matching with the `"any"`
  wildcard), and the awaitable `assert_signal_emitted_after` read the
  capture with rich failure diagnostics and per-test auto-reset.
- Assertions cover Godot types directly. `assert_almost_eq` / `assert_almost_ne`
  accept `Vector2/3/4`, `Color`, `Quaternion`, `Basis`, `Transform2D/3D`,
  `Rect2`, `AABB`, and `Plane` with per-component tolerances; `assert_is_instance_of`,
  `assert_typeof`, `assert_not_in`, `assert_does_not_have`, `assert_not_has_method`,
  `assert_has_signal`, `assert_empty` / `assert_not_empty`, `assert_freed`,
  `assert_string_contains`, and `assert_match` fill the ergonomic gaps, and
  `PackedVector4Array` participates in membership checks. Failure output is
  type-aware (quoted strings, float precision, node/tree paths, object
  descriptions) instead of raw `str()`. A null or freed target always records a
  clean test failure (exit `1`); it never becomes a script error (exit `2`).
  `assert_is` keeps reference-identity semantics unchanged.
- Test doubles and spies are built in: `double(script)` /
  `partial_double(script)` generate runtime subclasses that record every
  call; `stub(...)` chains `.to_return(value)`,
  `.to_return_seq([values])` (final value repeats on exhaustion),
  `.to_call_super()`, `.to_fail(message)` (records a failure at call
  time; the call still yields the return type's zero value),
  `.to_call(callable)`, and `.to_do_nothing()`, with exact /
  `"any"`-wildcard / default argument tiers. Doubling accepts inner and
  in-memory scripts (no `resource_path` required), native `ClassDB` classes,
  and `PackedScene`s, forwards optional constructor arguments
  (`double(script, init_args)`), and auto-registers `Node` doubles for freeing.
  Recorded arguments are deep copies, so post-call mutation cannot rewrite
  history, and `@...` synthetic methods never leak into generated subclasses.
  `spy(instance)` wraps an existing object and records forwarded calls. Spy
  assertions read the recorder with rich diagnostics: `assert_called` (with
  optional expected arguments), `assert_not_called`, `assert_call_count`,
  `assert_call_arguments` (with `"any"` wildcards), `assert_call_order`
  (subsequence semantics), and `assert_property_is` (value assertions on any
  Object; GDScript has no property-access interception for declared members).
- Script errors that abort a test body are reported as `error` (exit code
  2) rather than a false `passed`: the runner arms a Godot 4.5+ `Logger`
  around each test-body invocation and captures the first script error.
- The default per-test timeout is configurable independently from the Godot
  process/import timeout.
- Headless native suites are batched by default into a bounded worker pool:
  compatible suites are assigned deterministically, in discovery order, to
  batches of up to 12 per headless Godot worker process. With `--parallel`
  omitted the worker count is `min(cpu_count, ceil(suites / 12))` (floor 1);
  `--parallel N` / `[test].parallel` (1–32; bare `--parallel` means 4) caps
  concurrent workers at `min(cpu_count, N, suites)`. `--parallel 1` still
  lets one worker batch compatible suites.
- Isolation escape hatches: `--isolate=suite` runs every suite in its own
  Godot process, and a suite declaring `const ISOLATED = true` (or any
  non-`false` declaration) is always isolated. Integration suites
  (`INTEGRATION`) are always isolated; suites with no declaration (or only
  `ISOLATED = false`) are batch-eligible. A failure, timeout, or crash in a
  batch retries each affected suite once in its own process. Results, JUnit
  XML, and merged coverage remain identical to sequential execution;
  deterministic discovery order controls both assignment and output, and
  interrupt/`--exitfirst` semantics drain in-flight batches.
- Affected-suite selection (`--changed` / `--base <ref>`) runs only the suites
  mapped from git-changed files, reusing the watch-mode file→suite mapping:
  unmapped changes fall back to the full suite with a notice, an empty change
  set exits 0, and repository/ref errors exit 2.
- Tests run through that worker pool by default while preserving
  discovery-order output, coverage parity, and interrupt safety; per-suite
  isolation remains available through `--isolate=suite` and `ISOLATED = true`.
- Opt-in durations reporting (`--durations N` / `[test].durations`) prints a
  "Slowest Tests" table after the run, sorted slowest-first; bare `--durations`
  defaults to 10 and `N=0` lists every executed test (pytest parity). Built on
  the per-test timing the native runtime already reports — no protocol changes.
- Headless execution is the default; windowed execution is explicit and
  requires a real display; there is no automatic fallback to headless.
- The runtime has no new third-party runtime dependency.

### Scene and resource integration

- Suites declare at most one primary scene, any number of named resources, a
  suite-level execution mode, and per-test overrides through a class-level
  `INTEGRATION` constant.
- Declaration metadata is read through Godot, never by parsing GDScript in
  Python, and is validated once per command in a headless preflight before any
  suite is constructed.
- Overrides merge field by field: omitted fields are inherited, resource maps
  merge by logical name, and `null` removes an inherited scene or resource.
- Invalid paths, modes, fields, or override targets are configuration failures
  that exit `2` with the suite path and the expected shape.
- Tests reach the scene through an explicit context object rather than
  proxied scene methods; resources are never assigned to nodes automatically.
- Project autoloads run exactly as in production; the runtime installs no
  test-only autoloads and mutates no project autoload.
- Every attempt rebuilds the scene, context, and resources so retries are
  isolated, and each run publishes a machine-readable artifact index retaining
  only the latest run.

### Results and coverage

- Native results use a versioned JSON protocol and JUnit XML output.
- Results include timestamps, lifecycle assertion diagnostics, and captured
  Godot engine errors/warnings; engine errors map to infrastructure exit `2`.
- Godot progress events use structured NDJSON written through one open
  event-file handle (flushed per line); event-loop frame waits are yielded
  only when an integration test or the runner actually needs frames/timers.
- The import step is cached under `.gd-tools/native/import-cache/` with a
  fast-stat `(mtime_ns, size)` index, SHA-256 fallback, and declaration-only
  `.gd` projection so script-body edits do not force an import. Coverage plan
  generation caches instrumented source in a `plan.instrumented.json` sidecar.
- `--no-cache` bypasses the import, integration preflight, coverage plan, and
  coverage instrumentation caches; cached runs report hit/miss reasons under
  `--verbose` and fail open on corrupt or stale entries.
- Native coverage preserves line and branch metrics, storing hits in flat
  `PackedInt64Array` tables indexed by file and line and building instrumented
  source in a single linear pass with precomputed line offsets; coverage JSON
  schema version `1` is unchanged.
- Existing coverage plan schema (v4) is reused where possible.
- Existing exit-code semantics remain:
  - `0`: pass
  - `1`: test or coverage failure
  - `2`: environment, configuration, protocol, engine, or process failure
- Native coverage preserves line and branch metrics.
- Existing coverage plan schema (v4) is reused where possible.
- The native test addon and generated harness files are excluded from
  application coverage automatically.

### Snapshot testing

- `assert_snapshot(value, name := "")` pins a value's rendered form —
  primitives, containers with sorted keys, script-object property dumps, and
  node trees — against versioned `.snap` files under `.gd-tools/snapshots/`.
  Every Godot built-in renders deterministically: `StringName`, `NodePath`, all
  `Vector*`/`Rect2*`/`Transform*`, `AABB`, `Plane`, `Basis`, `Quaternion`,
  `Projection`, `Color`, all `Packed*Array` types, and opaque `<RID>`,
  `<Callable>`, `<Signal>` placeholders (no runtime addresses). Engine refs are
  rendered opaquely so snapshots are stable across platforms and Godot 4.5–4.7.
- The first sighting writes the snapshot and passes; mismatches fail with a
  unified diff and `--snapshot-update` rewrites them for intentional changes
  (CI-safe, never prompts).
- Snapshot check mode fails a missing snapshot instead of writing it, so CI
  never silently accepts a new baseline. It is enabled by `--snapshot-check`,
  by `[test].snapshot_check` in `gd-tools.toml`, or automatically when `CI=true`
  is set; `--snapshot-update` always wins over the implicit CI behaviour.
  Combining `--snapshot-check` with `--snapshot-update` is a configuration
  error (exit `2`).
- Snapshot files are plain, reviewable text committed with the suite; obsolete
  snapshots are reported in the run summary and removed with
  `gd-tools clean --snapshots`. Obsolete warnings are suppressed on filtered
  runs (`--test`, `--tag`, `--changed`), which execute only a subset of the
  suite and so cannot judge unexecuted snapshots as stale.

### Migration boundary

- `gd-tools test` defaults to native execution.
- The legacy GUT subprocess path and the v0.5.0 compatibility bridge have
  both been removed; suites extending `GutTest` are rejected with exit `2`
  and migration guidance.
- `gd-tools migrate` is retained permanently: it detects legacy suites,
  translates `.gutconfig.json` into `gd-tools.toml`, and previews rewrites
  before applying them.
- Unsupported legacy GUT features are surfaced by the migrate report with
  actionable guidance rather than failing a test run.
- `gd-tools.toml` is the canonical configuration source (`test.runtime`
  accepts only `"native"`).
- New projects install the native runtime by default; GUT is never installed.

### Product success criteria

The migration is complete when:

1. A clean Godot project can run native tests without GUT installed.
2. `gd-tools test` uses the native runtime by default.
3. Native unit and scene/resource integration tests run in Godot 4.5+.
4. Async tests, lifecycle hooks, selectors, tags, and structured diagnostics
   work reliably.
5. Line and branch coverage work without a permanent native test autoload.
6. GUT bridge users could migrate with reviewable changes (`gd-tools migrate`).
7. The bridge was removed in v0.6.0 (deprecated in v0.5.0 with a one-time
   notice).
8. Documentation, CI, packaging, and release checks reflect the native
   runtime as the supported path.

See the [native runtime transition section](../docs/ROADMAP.md#native-runtime-transition-completed-foundation)
in the roadmap for the transition status and remaining work.
