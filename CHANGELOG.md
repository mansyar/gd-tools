## Unreleased

### Added

- **test**: Native `gd-tools test` now batches compatible headless unit
  suites by default into deterministic discovery-order batches of up to 12
  suites per Godot worker process. With `--parallel` omitted the worker count
  is `min(cpu_count, ceil(suites / 12))` (floor 1); `--parallel N` /
  `[test].parallel` (1–32; bare `--parallel` means 4) caps concurrent workers
  at `min(cpu_count, N, suites)`, and `--parallel 1` runs one worker that may
  still batch compatible suites. Results, JUnit XML, and merged coverage
  match an isolated sequential run.
- **test**: Isolation escape hatches for batching: `--isolate=suite` runs
  every suite in its own Godot process, and a suite declaring
  `const ISOLATED = true` (or any non-`false` `ISOLATED` value) is always
  isolated; only suites with no declaration or `ISOLATED = false` are
  batch-eligible. Integration suites are always isolated. A failure, timeout,
  or crash in a batch retries each suite in that batch once in its own
  process; `--exitfirst` stops new batches while draining in-flight work.
- **test**: Coverage instrumentation cache sidecar
  (`plan.instrumented.json` beside `plan.json`) caches precomputed
  instrumented source keyed by cache/plan versions, addon and Godot versions,
  tracker symbol, plan digest, and per-file source hash/raw SHA-256/
  `mtime_ns`/size. Entries rebuild atomically on any mismatch and fail open
  to live instrumentation.

### Changed

- **test/cache**: The import cache (`IMPORT_CACHE_SCHEMA_VERSION` 2) adds a
  `stat-index.json` fast-stat `(mtime_ns, size)` index with SHA-256 fallback
  and digests `.gd` scripts through their declaration projection
  (`class_name`, `extends`, `@icon`, `tool`/`@tool`), so script body/comment
  edits hit while declaration edits miss. Native protocol version is `4`,
  adding optional `first_failure_message` to result payloads.
- **test**: `--no-cache` now bypasses all test-stage caches: it ignores the
  import and integration preflight caches, regenerates the coverage plan, and
  rebuilds cached instrumented source instead of serving it.
- **test**: The native runner writes progress NDJSON through one open
  event-file handle flushed per line and yields `await process_frame` only
  when an integration test, scene/windowed mode, queued deletion, or
  frames/timers actually require it, reducing per-test stall overhead.

### Performance

- **coverage**: Flat `Array[PackedInt64Array]` hit tables indexed by file and
  line replace nested hit dictionaries, and the shared coverage core builds
  instrumented source in one linear pass using precomputed line offsets;
  coverage JSON schema version `1` is unchanged.
- **benchmarks**: Registered opt-in, deterministic benchmarks (no wall-clock
  CI failure gates) for multi-suite batching, import-cache/fast-stat/edit-test
  stages, coverage hot paths, and runner stall; measured before/after numbers
  are recorded in
  `conductor/tracks/20261222-batched-native-test-workers/verification/benchmarks.md`.
  In the recorded lane, 100-suite cold/warm runs took 10.58s / 2.74s with 9
  Godot PIDs (vs 115.41s / 100 PIDs sequential baseline), the fast-stat index
  sped up key computation by 48.4x, instrumentation injection sped up 5.94x,
  and the runner handled 200 tests in ~1.13s (~177 tests/s). The coverage
  hit-loop speedup was 1.37x, below the ≥5x stretch target, and is reported
  as a known gap.

## v1.0.0 (2026-12-19)

First Production/Stable release. Summarizes the 16 tracks merged since
v0.10.0 (PRs #57–#72), plus this release's CI hardening and the two
deferred PR #69 review findings resolved below.

### Added

- **json**: Universal root `--json` envelope (`gd-tools --json <command>`
  emits one versioned `schema_version: 1` object on stdout for every
  subcommand, success or failure), strict stdout/stderr hygiene in JSON
  mode, structured `data` payloads across the CLI, and compact
  agent-oriented failure and uncovered-line/branch summaries (#69).
- **check**: New unified `gd-tools check` quality gate (format check,
  lint, then test), safe idempotent `gd-tools doctor --fix`, managed
  addon lifecycle via `gd-tools addons status|update`, and SARIF 2.1.0
  output parity (`--report-format sarif` for `lint` and `check`) (#72).
- **init**: Agent onboarding scaffolding — `gd-tools init` now deploys a
  bundled gd-tools skill and maintains a marker-delimited managed block
  in `AGENTS.md` (`.agents/skills/gd-tools/SKILL.md` by default;
  `--skill-dir` overrides, `--no-agent-setup` skips) (#70).
- **watch**: Static GDScript/scene/resource dependency graph drives
  `gd-tools test --changed` and `--watch` v2: transitive affected-suite
  selection, watching `.tscn`/`.tres`/`project.godot` and atomic-save
  `moved` events, multi-file narrowing through the graph, preserved
  `--min-branch`, and interactive TTY hotkeys (#68).
- **coverage**: HTML reports render full source context (all lines with
  neutral context styling, `#L<n>` anchors, and Full source / Tracked
  only / Uncovered-partial toggles), and `coverage report` accepts
  repeatable and/or comma-separated multi-format `--report-format`
  output in a single pass (#71).
- **editor**: Interactive Suite → Test tree in the editor plugin dock
  with per-test status/duration, click-to-jump from failures to the
  failing script and line, Run File / Run Selected actions, and Lint /
  Format actions through the existing pipe runner (#67).
- **test**: Orphan-node leak detection (`assert_no_new_orphans()`,
  per-test orphan diagnostics, opt-in `--strict-orphans` /
  `[test].strict_orphans`), `auto_free()`/`autofree()` cleanup helpers,
  and `expect_push_error()` with runner logger interception (#61).
- **test**: Expanded `GdToolsTest` assertion surface for Godot types
  (math-type `assert_almost_eq`/`assert_almost_ne`, instance/type/
  emptiness/freed/string/match assertions), deep-recording doubles and
  spies, complete Godot built-in snapshot serialization, and
  `--snapshot-check` / `[test].snapshot_check` CI enforcement (#65).
- **lint/format/coverage**: Hash-first incremental coverage plan cache
  (zero AST parses on hits, per-file reuse on partial misses) and
  thread-safe content-hash caching with parallel execution
  (`--jobs`/`-j`, `--no-cache`) for `lint` and `format` (#63).

### Changed

- **coverage**: Plan schema `PLAN_VERSION` is now 10: boolean-operator
  entry sites are emitted as `<op>_site` points excluded from branch
  denominators, and cached plans regenerate automatically. JSON reports
  are written to `coverage_report.json` so they no longer overwrite the
  raw runtime `coverage.json` (#60).
- **coverage**: Native and playtest collectors unified behind one shared
  `coverage_core.gd` module; playtest `coverage run` now enforces the
  same addon/autoload/Godot-version gates and omission reconciliation as
  native runs, and CLI startup checks both managed addons (#62).
- **editor**: The dock captures live CLI stdout/stderr through
  `OS.execute_with_pipe()` with Stop/cancel, resolves the CLI via
  EditorSettings → project venv → `PATH`, guards against stale
  artifacts, and aligns heatmap/dock summaries with coverage schema v10
  reporting (#64).
- **release**: Package and editor plugin versions bumped to `1.0.0`
  with the `Development Status :: 5 - Production/Stable` classifier;
  nightly E2E timeout raised to 30 minutes.

### Removed

- No public CLI commands or flags were removed in this release.
  Internally, dead GUT-era spike fixtures and brittle meta-tests were
  pruned from the unit suite, and config-schema generation was decoupled
  from the package version string, with the checked-in schema snapshot
  retained (#58).

### Fixed

- **cli/discovery/config**: Eight correctness bugs — single-file and
  `--project` handling in `lint`/`format` (including generated
  pre-commit hooks), valid YAML `gdformatrc` generation, `clean
  --snapshots` reporting, `format` safety-check enforcement, `doctor`
  critical-only exit codes and config validation, `migrate` crash
  outside a project, and `version` honoring `[godot].binary` (#57).
- **native/cache**: Ten native-runtime, orchestrator, and cache bugs —
  parameterized-signal waits, zero-argument assertion matching, snapshot
  diff direction, error-path formatting, `method[case]` selection,
  error-over-failed precedence, `--exitfirst --parallel` draining,
  report-before-threshold rendering, and preflight/import cache
  invalidation (#59).
- **coverage**: Line/branch accounting now aligns across terminal, JSON,
  HTML, LCOV, and Cobertura reports — post-header tracker placement,
  per-arm LCOV/Cobertura records, deduplicated per-line summaries, and
  ANSI-free `coverage_report.txt` (#60).
- **test**: `use_parameters` single-case preflight selection and
  `after_each` failure classification as `error` (exit 2), restoring the
  native-runtime contract the E2E suite asserts (#66).
- **json (deferred PR #69 findings, resolved in this release)**:
  `R2-M1` — subcommand-local `--json` (e.g. `config show --json`) is no
  longer misclassified as root `--json` by `GdToolsGroup.main()`;
  `R2-M2` — downstream `MigrationScanError` blocks in `migrate` now call
  `capture_error(e)`, preserving the structured error in root `--json`
  envelopes.
- **ci**: Removed the load-sensitive sub-50ms wall-clock assertion from
  the native-ordering test (large-suite correctness checks retained).

## v0.10.0 (2026-10-27)

### Feat

- **coverage**: refuse test --coverage on stale or missing addons (#56)

## v0.9.0 (2026-10-27)

### Feat

- **test**: record flaky tests in the artifact index
- **test**: emit flaky properties in JUnit XML testcases
- **watch**: Reuse one shuffle seed for the whole watch session
- **native**: Record the shuffle seed in the run artifact index
- **native**: Apply seeded ordering after preflight
- **native**: Add the seeded ordering module
- **cli**: Add --random-order and --seed to gd-tools test
- **config**: Add [test] random_order and [test] seed

### Fix

- **coverage**: instrument multi-line branch headers without breaking the parse (#55)
- **conductor**: Apply review suggestions for track 'Flaky Tests in Machine-Readable Outputs'
- **conductor**: Apply review suggestions for track 'Random Test Order & Seed Reproducibility'
- **conductor**: Apply review suggestions for track 'CLI Core Refactor'

### Refactor

- **cli**: extract test command module and slim dispatcher
- **cli**: extract low-risk commands into commands package
- **test**: declarative flag-conflict validation table
- **atomic**: consolidate duplicate atomic JSON writers

## v0.8.0 (2026-10-08)

### Added

- **coverage**: Patch coverage for pull requests via
  `gd-tools coverage diff --patch --base <git-ref>`. Reports coverage
  over only the executable lines changed relative to the base ref
  (`git merge-base` contract, same as `test --changed --base`):
  terminal table with per-file and TOTAL metrics, deterministic JSON
  (`--report-format json`), and an optional gate (`--patch-fail-under`,
  exit 1 below the threshold; an empty patch never fails). On GitHub
  Actions, uncovered changed lines are emitted as coalesced
  `::warning` annotations and a markdown patch table is appended to
  the job summary (override auto-detection with
  `--patch-annotations true|false`). Strict edge semantics: files
  missing from coverage data count as fully uncovered, new files are
  included, deleted files and non-`.gd` files are ignored, and files
  with no executable plan lines are skipped without failing the gate.

### Fixed

- **coverage**: Pure-declaration/data GDScript files (e.g. `class_name`
  modules holding only constants or definitions) no longer become
  silent coverage omissions. Files with no trackable statements are
  excluded from the plan with a visible warning instead of being
  planned with zero points, skipped by the collector without an
  omission record, and reported as "the runtime did not report why
  this target could not be instrumented" (`PLAN_VERSION` 8; old plans
  regenerate automatically).

- **coverage**: Instrumented `var x := ...` declarations whose
  initializer contains a wrapped ternary or boolean-operator operand
  no longer fail to reload under Godot's error-by-default
  `inference_on_variant` warning. The plan records the inference site
  and the collector injects `@warning_ignore("inference_on_variant")`
  alongside the covered line, so strict warning configurations cannot
  reject instrumentation.

- **coverage**: Reload-failure omission records now embed the engine's
  error code and point at the actual mechanism (the `SCRIPT ERROR`
  lines logged around the warning) instead of the misleading "Fix the
  script's own syntax" hint.

- **lint**: `gd-tools lint` now honors the project's `gdlintrc` /
  `.gdlintrc` ΓÇö the same file bare `gdlint` reads ΓÇö including
  `disable:` lists and per-rule settings. Previously the config was
  ignored because `lint_code` was called without one, so rules
  disabled in `gdlintrc` were still reported. A `--lint-config` option
  overrides discovery with an explicit path; discovery is bounded at
  the project root so a stray config outside the project cannot
  silently govern the project's lint run.

### Added

- **test**: Flaky test reporting. Native runs capture the first failed
  attempt's message for every retried test (protocol v4 adds the
  optional `first_failure_message` field) and the run summary prints a
  "Flaky tests (N)" panel listing each test that passed only after a
  retry, with its suite, "passed on attempt N", and the collapsed
  first-attempt message (one line, truncated at 120 characters). The
  panel is omitted when no test was flaky and suppressed under
  `--quiet`; flakiness never changes the exit code.

- **coverage**: Boolean short-circuit operators (`and`/`or`) and
  `assert` conditions are now measured as branch points
  (`PLAN_VERSION` 7). Each operator chain records a site point, a
  right-operand point (wrapped with a value-preserving tracker, so
  short-circuit skipping is measured directly) and a derived
  short-circuit arm per right operand; each `assert` records
  `assert_true`/`assert_false`. All arms join the `--min-branch`
  denominator and honour the line-level `# gd-tools: no cover`
  annotation. Plans produced by a newer gd-tools than the installed
  coverage addon are rejected loudly (unknown branch types) instead of
  silently under-measuring. Uncovered-branch panels now label each
  uncovered entry with its actual arm type.

- **coverage**: The HTML coverage report is overhauled into a
  self-contained, navigable report with full branch-arm visibility. The
  `index.html` dashboard is now a sortable, filterable per-file table with
  missed line/branch columns, project totals, "no branch points" labels for
  zero-branch files, and a section listing targets omitted from analysis
  (with reason and fix). Per-file pages anchor every line, link from the
  dashboard, and carry an uncovered-branches panel whose labels match the
  terminal report (`if`/`elif`/`else`, ternary true/false, `and`/`or`
  site/right-operand/short-circuit arm, `assert_true`/`assert_false`), with
  inline per-arm badges on each branch line. Lines carrying a
  `# gd-tools: no cover` annotation render a chip with the annotation text
  and stay outside the coverage totals. All CSS/JS is inlined ΓÇö pages make
  no external requests and work fully offline.

- **coverage**: New `--html-open` flag on `coverage report` opens the
  generated HTML report in the default browser. It only applies to the
  `html` format and is suppressed when stdout is not a terminal (CI-safe);
  browser-open failures warn on stderr without changing the exit code.

## v0.7.0 (2026-10-05)

### Added

- **lint**: New `--report-format github-actions` option emits GitHub
  Actions workflow annotations (`::error`/`::warning`) so violations
  appear inline on pull requests. Annotations follow the official
  workflow-command spec (`file,line,col,title` property order,
  `%`/CR/LF escaping in messages, `,`/`:` escaping in properties).
  Exit codes and the existing `text`/`json` formats are unchanged.

- **coverage**: New `github-actions` report format. Files below
  `[coverage].min_percent` each emit a `::warning` annotation; when
  the coverage gate fails (`coverage run`), a summary
  `::error title=Coverage gate` is emitted first. `coverage report`
  emits informational per-file warnings and exits 0; `coverage run`
  prints its annotations before the threshold error (exit 1).

- **coverage**: `--min-branch` is now accepted on `gd-tools coverage
  run` (playtest sessions), matching `gd-tools test --coverage` and
  `gd-tools coverage show`. The branch gate is exempt (passes with a
  "no branch points" note) when the project plan records zero branch
  points; otherwise an uncovered arm fails the gate with exit 1.

- **config**: `[coverage].format` now accepts `"github-actions"` and
  the validation error message lists it among the valid values. The
  JSON Schema snapshot (`docs/gd-tools.schema.json`) was regenerated
  to match.

- **test**: Spy assertions accept the `"any"` wildcard in
  `assert_call_arguments`, matching any recorded value per argument
  position ΓÇö the same wildcard `stub()` already uses. Assertion
  failures now carry rich diagnostics: recorded-call listings (bounded),
  and per-argument expected/actual diffs for argument mismatches.

- **test**: `stub()` gains `.to_return_seq([values])` ΓÇö calls are
  answered with the values in registration order and the final value
  repeats once the sequence is exhausted ΓÇö and `.to_fail(message)`,
  which records a test failure with the given message at call time while
  still returning the method's type zero value so the code under test
  keeps executing.

- **test**: New `assert_call_order(double, ["method_a", "method_b"])`
  verifies that a double's recorded calls happened in the expected
  relative order. The check is subsequence-based: every listed method
  must appear in the recorded order, calls to unlisted methods are
  ignored, and failures show the actual recorded order (bounded).

- **test**: New `assert_property_is(target, "property", expected)`
  asserts the current value of a property via `get()`. Works on any
  Object ΓÇö doubles and real instances alike ΓÇö with diagnostics that
  distinguish a missing property from a value mismatch. (GDScript has
  no property-access interception for declared members, so property
  checks assert values rather than access events.)

### Fix

- **test**: Script errors that abort a test body mid-run (for example a
  call to a nonexistent method) are now reported as `error` for that
  test instead of a false `passed`. The runner arms a Godot 4.5+
  `Logger` around each test invocation and records the first script
  error with its message and source location; per-test `error` maps to
  exit code 2 like other infrastructure failures.

- **coverage**: Fix unparseable GDScript when a ternary expression sits
  inside a multi-line parenthesised expression, or in a position with no
  legal insertion point. A recorded line is where a tracker call is
  *inserted*, so it must be a line where a statement may begin. Every
  tracked node either begins with a keyword, or (for `match_case`) is a case
  label whose tracker is injected *after* the line; `test_expr` begins with an
  arbitrary operand, so its line was the ternary's first operand ΓÇö a
  continuation line when the ternary is nested. The injected tracker broke the
  parse (`Expected closing ")" after grouping expression`,
  `Unexpected identifier in class body`), the reload failed, and the file
  was recorded as an omission: it vanished from the report and `--min`
  escalated to exit 2. Ternary branch points are now anchored to the nearest
  enclosing **anchor node** ΓÇö a tracked statement, or a control-flow statement
  header, both of which begin with a keyword. A ternary in a control-flow
  header (`if`, `while`, `for`, `match`) is therefore anchored to that
  header's own line, including when the header spans several lines. A ternary
  with no enclosing anchor node ΓÇö a class-level `const`/`var`/`static var`
  initialiser, an `@export` initialiser, or a default parameter value ΓÇö is not
  tracked, because there is no legal insertion point. `PLAN_VERSION` is
  bumped 2 ΓåÆ 3 so cached plans from earlier versions are regenerated
  rather than reused. Existing coverage totals may shift for projects
  whose ternaries previously produced untrackable files, and branch totals
  shift for projects with ternaries in control-flow headers, which were
  tracked before and are now anchored explicitly rather than incidentally.

- **coverage**: Ternary branch coverage is now measured per arm. The
  previous fix left `ternary_true` and `ternary_false` sharing one recorded
  line, so both arms were always reported together and ternary branch
  coverage could never fail. The plan now records an `operand_span` for
  each arm (`PLAN_VERSION` 3 ΓåÆ 4, stale cached plans are regenerated), and
  the collector wraps each operand in a value-preserving tracker call ΓÇö
  `hit_ret(file_id, point_id, operand)` records the hit and returns the
  operand unchanged ΓÇö instead of inserting a tracker before the anchor
  line. The taken arm records its point exactly when it evaluates; the
  other arm stays uncovered. Reports still display ternary branches
  combined under the anchor line and the coverage JSON schema is
  unchanged. New `--min-branch` option on `gd-tools test` and
  `gd-tools coverage show` gates branch coverage independently of `--min`.

- **coverage**: Fix unparseable GDScript when a lambda body is assigned to a
  class-level `var`, `static var`, or `@export`, when a lambda appears in a
  default parameter value, or when the body statement lands on a
  continuation line of a multi-line initializer expression (for example a
  signal-handler dict of lambdas). In each case the recorded point sits on
  a line where no statement may begin - a class-member declaration line, a
  function signature span, or a line inside an open bracket - so the
  injected tracker broke the parse and the whole file silently vanished
  from coverage. Such points are now dropped in the plan generator;
  lambda bodies on their own lines remain tracked. `PLAN_VERSION` is
  bumped to 5 (v4 dropped class-member and signature lines, v5 also drops
  bracket-continuation and backslash-continuation lines) so cached plans
  holding the dropped points are regenerated.

- **coverage**: Fix `coverage merge` silently losing omission reasons. The
  merge path writes through `write_coverage_json`, which did not serialize
  the `omitted` key, so a merged `coverage.json` degraded real omission
  reasons to a generic unknown reason. The key is now carried (additive;
  readers already tolerate its absence). The same writer, the native
  runtime's JUnit XML writer, the run marker, the coverage plan cache, and
  `coverage diff` baselines now write through a shared crash-safe helper
  (temp file beside the destination, flush, fsync, atomic rename), so an
  interrupted run can no longer leave a truncated artifact behind.

- **coverage**: Fix `coverage run --report-format json` always failing
  after the playtest session completed. The `json` format was advertised
  by the CLI but rejected by the reporter, so a finished session (minutes
  of play) died at report generation with exit 2. `json` is now a
  first-class report format: `coverage report` and `coverage run` emit a
  deterministic machine-readable report (`coverage.json`) whose shape
  mirrors the `coverage diff --report-format json` payload ΓÇö a `totals`
  block with the six shared metrics (covered/total lines, line rate,
  covered/total branches, branch rate) and a `files` list sorted by path
  with the same metrics per file plus uncovered line/branch lists. The
  threshold error (if `--min` is not met) is still raised after the
  report is written so CI can still read the report.

- **config**: `[coverage].format` now accepts `"json"` (matching the
  reporter) and the validation error message lists all valid values
  (`html, lcov, cobertura, text, json`) instead of only echoing the
  invalid one. The JSON Schema snapshot (`docs/gd-tools.schema.json`)
  was regenerated to match.

### Changed

- **init**: `gd-tools init` now cleans up files it no longer deploys. The
  legacy GUT hook scripts `pre_run_hook.gd` and `post_run_hook.gd` (which
  extended the removed `GutHookScript` base class and could never load)
  no longer ship; on upgraded projects `init` backs each stale copy up to
  `addons/gd-tools-coverage/.backups/<name>.gd.bak`, deletes it, and
  prints a notice.

- **internals**: `gd_tools.test_runner` is renamed to
  `gd_tools.test_results`. The module has not run anything since the GUT
  bridge removal - it holds the `TestDetail`/`TestResult` result models and
  their formatter, shared by the native runtime and watch mode.

- **coverage**: `gd-tools coverage report` now takes the canonical
  `--report-format` flag (with `click.Choice` validation over
  `text|html|lcov|cobertura|json`, case-insensitive), matching
  `coverage run` and `coverage diff`. The previous `--format` flag
  remains as a hidden backwards-compatible alias with the same
  validation; supplying both flags is a usage error (exit 2). Invalid
  formats now fail fast at parse time instead of failing after
  config/project loading.

## v0.6.0 (2026-10-02)

### Breaking

- **native-test**: Remove the GUT compatibility bridge. The bundled `class_name GutTest` shim is deleted and `extends GutTest` no longer resolves: test discovery rejects legacy suites with exit 2 ΓÇö "GUT runtime support was removed in v0.6.0. The native runtime is the default. Run `gd-tools migrate` or see docs/gut-migration.md." `--runtime gut` and `test.runtime = "gut"` in `gd-tools.toml` are rejected with exit 2 and the same guidance (`[test].runtime` now only accepts `"native"`), and `gd-tools init --with-gut` is removed ΓÇö `gd-tools init` bootstraps the native runtime only. `gd-tools doctor` runs 9 checks (down from 12): the GUT Installed / GUT Version / GUT Suites / GUT Config checks are replaced by a single informational **Legacy GUT** advisory that detects leftover `addons/gut`, `.gutconfig.json`, and `extends GutTest` suites and points at the migration path. `gd-tools migrate` is unchanged and fully supported (report / `--config-only` / `--apply`; its construct catalog is retained in the migrate scanner) ΓÇö it is the supported path from GUT to the native runtime. See docs/gut-migration.md for the full migration guide.

### Feat

- **native-test**: Add import-step caching for faster repeat runs. The
  `godot --headless --import` step that precedes every native test run is
  cached under `.gd-tools/native/import-cache/`, keyed by a SHA-256 digest of
  `project.godot`, all import-relevant project files (scripts, shaders,
  scenes, resources, `.import` sidecars, project metadata, assets, and
  bundled addons), and the Godot binary version. A repeat run on unchanged
  inputs skips the import process entirely; a failed or timed-out import
  never records freshness; and results, exit codes, and report output are
  unchanged. The cache is transparent: hit/miss reasons are reported under
  `--verbose` only, corrupt or unreadable entries fail open into a real
  import, and `gd-tools clean --cache` removes it. The existing `--no-cache`
  flag now bypasses the import cache in addition to the coverage plan and
  preflight caches (read and write). Measured on the benchmark fixture with
  a real Godot binary, warm repeat runs are ~56% faster end-to-end (7.12s
  cold vs 3.14s warm median; the import process is eliminated).

- **config**: Add `gd-tools config schema` - print or write the JSON Schema for `gd-tools.toml`. The schema is generated live from the installed version's Pydantic config model (never hardcoded), declared as draft 2020-12 with a stable `$id`, and mirrors `extra='forbid'` so editors flag unknown keys. `gd-tools config schema` prints pretty-printed JSON to stdout; `--output <path>` writes it to a file, creating parent directories (unwritable targets exit 2). `gd-tools.toml` now accepts a top-level `"$schema"` key (accepted and ignored ΓÇö it carries no runtime meaning) so editors can reference the schema for autocomplete and inline validation. A checked-in snapshot (`docs/gd-tools.schema.json`) with a byte-identical sync test keeps the published schema from drifting; see the README's "Editor Autocomplete & Validation" section for VS Code (Even Better TOML) and taplo setup.

- **native-test**: Add `gd-tools test --changed` ΓÇö run only the suites mapped from git-changed files. Working-tree mode (`--changed`) collects staged, unstaged, untracked, deleted, and renamed files via `git status --porcelain` and maps them to suites with the same fileΓåÆsuite convention as `--watch` (`src/enemy.gd` ΓåÆ `test_enemy.gd`/`enemy_test.gd`, same-directory preferred); `--base <ref>` diffs committed changes from `merge-base(<ref>, HEAD)` instead (the pull-request/CI form). A change that maps to no selected suite (e.g. `project.godot`, scenes, addons) falls back to the full suite with an explicit per-file notice ΓÇö the same contract as watch mode ΓÇö so CI never silently narrows to nothing; an empty change set exits 0 without launching Godot; running outside a git repository or passing an unknown `--base` ref exits 2 with actionable diagnostics. The selection respects the active `--suite`/`--test`/`--tag` filters (the filtered suites are the mapping domain) and composes with `--parallel` and `--coverage`. An always-on summary line reports how many of the discovered suites were selected; per-file mapping detail prints under `--verbose`.
- **native-test**: Add signal assertions to the native runtime. `watch_signals(obj)` records every emission of every declared signal on any Object (Node, RefCounted, or double) for the current test. `assert_signal_emitted`, `assert_signal_not_emitted`, and `assert_signal_emit_count` assert on the recording with rich diagnostics (emission count, expected vs actual, and a compact captured-emission list); `assert_signal_emitted_with_args` passes when any recorded emission matches element-wise, using the same `"any"` per-element wildcard as stub argument matching; and `await assert_signal_emitted_after(signal, timeout_seconds := 5.0)` awaits an emission and fails with a timeout diagnostic naming the signal. Watches auto-reset between tests (hooks, parameterized cases, and retries included); asserting against an unwatched object fails with guidance pointing at `watch_signals`; and freeing a watched object mid-test tears down safely. No protocol changes: failures are plain failure entries.


- **native-test**: Add preflight caching for faster repeat runs. The integration preflight (a headless Godot process that validates scenes/resources and enriches suite discovery) is cached under `.gd-tools/native/preflight-cache/`, keyed by a SHA-256 digest of the discovered suites, test-file contents, `project.godot`, the Godot binary version, and the bundled addon scripts. A repeat run on unchanged inputs skips the preflight process entirely and materializes identical preflight artifacts from the cache, so results, exit codes, and the artifact index are unchanged. The cache is transparent: hit/miss reasons are reported under `--verbose` only, corrupt or unreadable entries fail open into a real preflight, and `gd-tools clean --cache` removes it. The existing `--no-cache` flag bypasses both the coverage plan cache and the preflight cache (read and write). Measured on the benchmark fixture, repeat runs are strictly faster (the preflight process is eliminated; end-to-end gain scales with project size).
- **coverage**: Add `coverage run` -- collect coverage during a manual playtest session. Launches the game windowed (not headless) with the coverage tracker in playtest mode (`GD_TOOLS_COVERAGE_PLAYTEST=1`), letting the player exercise the game while hits are flushed to disk periodically (every 5 seconds, or `--timeout / 2` when `--timeout` is set) and again on game exit. On session end the full-project plan and collected hits flow through the existing reporter suite (`--report-format text|html|lcov|cobertura|json`), so `coverage show`, `save-baseline`, and `diff` work on playtest results unchanged. `--scene` launches a specific scene (default: the project's `run/main_scene`), `--timeout N` auto-closes the game after N seconds, and `--min N` gates the session result (exit 1) like every other coverage path. A crash or kill mid-session reports partial data from the last periodic snapshot with a warning; launch failures, invalid scenes, and missing projects exit 2 with structured diagnostics.

## v0.5.0 (2026-09-30)

### Feat

- **native-test**: Add optional parallel suite execution. `gd-tools test --parallel N` (or persistent `parallel = N` under `[test]` in `gd-tools.toml`, 1-32; bare `--parallel` defaults to 4) dispatches discovered suites to a bounded worker pool of concurrent, isolated Godot processes. Dispatch and result aggregation follow discovery order regardless of completion order; a failed, timed-out, or crashed suite never cancels in-flight neighbors; per-suite timeouts are enforced independently per worker; per-suite coverage shards merge into a report structurally identical to the sequential run; JUnit XML preserves discovery order; and `--watch` re-runs inherit the parallel setting. Interrupting a run (sequential or parallel) cancels queued suites, kills every in-flight Godot process tree (POSIX `killpg` / Windows `taskkill /T`), publishes an `incomplete` artifact index, and exits 130. NDJSON progress events now carry `suite` and `worker_slot` fields (protocol version 3). Opt-in performance benchmarks in `tests/performance/` prove an M-suite parallel run completes faster than sequential.
- **native-test**: Add GUT-compatible parameterized tests to the native runtime. Suites declare value sets once in `before_all` with `parameterize(names, values)`, and every method whose arity matches expands into one first-class case per value set (own hooks, timeout, retry accounting, result entry, and artifacts) with pytest-style case names (`test_foo[3]`, `test_foo[3-admin]`, index fallback for unstable types). The GUT legacy `use_parameters(values)` inside a test body is also supported (array or dictionary form). Preflight statically resolves declarations and rejects malformed ones with exit 2; `--test "method[case]"` selects a single case. Bridge (`GutTest`) suites use the same machinery ΓÇö parameterization is removed from the bridge scan's unsupported list. This closes the "no parameterized tests" known limitation in ARCHITECTURE.md.
- **native-test**: `skip_test()` in `before_all` now skips the whole suite: every test (and every expanded parameterized case) is reported `skipped` with the recorded reason, no test body or per-test hook runs, and the skip is terminal (never consumes a retry). Per-test `skip_test()` behavior is unchanged. This closes the "no suite-level skip" known limitation in ARCHITECTURE.md.
- **watch**: Add `gd-tools test --watch` ΓÇö interactive watch mode for the native runtime. An initial full suite is followed by debounced re-runs mapped from changed `.gd` files by convention (`src/enemy.gd` ΓåÆ `test_enemy.gd`/`enemy_test.gd`, same-directory preferred), with an explicit full-suite fallback when nothing maps. Existing filters (`--suite`, `--test`, `--tag`) and `--coverage` apply to every run; rapid saves coalesce into one re-run and a save during a run queues exactly one follow-up. The screen is cleared between runs under a watching banner, `Ctrl+C` exits 0, and `--watch` rejects `--runtime gut` and `CI=true` with exit 2.
- **coverage**: Add `coverage save-baseline` and `coverage diff` subcommands (codecov-style). `save-baseline` persists the latest coverage run as a self-contained baseline document with advisory metadata; `diff --base` reports per-file line and branch deltas (improved/regressed/unchanged/new/removed) with newly-uncovered line detail (`--show-lines`), deterministic JSON output (`--report-format json`), and CI gating (`--fail-on-regression` exits 1 on any per-file regression).
- **coverage**: Support `# gd-tools: no cover` exclusion annotations. Single-line, block `start`/`end`, and func-line exclusions remove lines from instrumentation and from the coverage percentage denominator and `--min` gate; excluded lines are recorded in the plan JSON (plan version bumped to 2, which regenerates cached plans) and styled distinctly in the HTML report. Malformed annotations warn on stderr and never abort plan generation.
- **native-test**: Deprecate the GUT compatibility bridge. Runs using `GutTest` suites print a one-time deprecation notice stating removal is planned for v0.6.0; the one-release migration window gives projects the full v0.5.0 cycle to move to `GdToolsTest`. Doctor and `init --with-gut` messaging now state the deprecation and the addon-vs-bridge conflict.
- **native-test**: Mark interrupted test runs. `Ctrl+C` (or `SIGTERM`) during a test run kills the in-flight Godot process, publishes an `incomplete` artifact index listing exactly the suites already attempted, prints a notice pointing at the run directory, and exits 130. Complete runs are never marked incomplete.

### Fix

- **native-test**: `GdToolsTest.wait_for_signal` is bounded and returns whether the signal was emitted. It was declared `-> bool` but could only ever return `true`, so a guard such as `if not wait_for_signal(sig): fail(...)` never reached the `fail` ΓÇö the await blocked to the per-test timeout and the test was reported as `timeout` rather than `failed`, discarding the reason. A test waiting on a signal that never arrives now receives `false` at the wait budget (default `5.0`, matching the per-test default) instead of running to the per-test timeout, and the wait resolves as soon as the signal fires rather than when the budget runs out. The wait records no failure of its own.
- **native-test**: Infrastructure failures (exit 2) now carry structured diagnostics. Timeout, engine-crash, unparseable-result, and protocol-mismatch failures report `expected` / `found` / `kind` / `remedy` ΓÇö e.g. a timeout names its budget and points at `--timeout` / `[test].timeout_seconds`; an engine crash points at the engine log directory; the aggregate error surfaces the first remedy.
- **docs**: Correct stale capability claims left over from earlier milestones. README, ROADMAP, and PRD no longer describe parallel suite execution as "planned but not yet available" / "deferred", and README's bridge capability table no longer claims `parameterize()` is bridge-unsupported ΓÇö parameterized tests and parallel execution both shipped in this release (`cli.py --parallel`, bridge parameterization included).

### Known Limitations

- The GUT compatibility bridge is deprecated in this release and planned for removal in v0.6.0. `GutTest` suites still run through it during the migration window; new suites should extend `GdToolsTest`.

## v0.4.0 (2026-07-16)

### Feat

- **coverage**: Show uncovered lines and branches in coverage output (`--show-uncovered` flag for `test`, automatic for `coverage show`)
- **coverage**: Standardize coverage output via shared output module
- **test**: Standardize test output via shared output module
- **format**: Standardize format output via shared output module
- **lint**: Standardize lint output via shared output module
- **output**: Add shared output module with rendering helpers
- **cli**: add config validate subcommand
- **cli**: add config command group with show subcommand
- **config**: add format_config_table, format_config_toml, format_config_json
- **config**: add validate_paths for filesystem path validation
- **config**: add deprecation infrastructure for config fields
- **version**: add version CLI command with Rich table and --json output
- **version**: add collect_versions() version detection module
- **doctor**: report addon version status in check_coverage_addon
- **addon-check**: add stale addon detection module and CLI integration
- **init**: write _version.txt during coverage addon deployment

### Fix

- **tests**: Fix CI failures ΓÇö tomllib import for Python 3.10 and format summary assertion
- **conductor**: Apply review suggestions for track 'stdout_20260715'
- **conductor**: Apply review suggestions for track 'Config Show/Validate'
- **conductor**: Apply review suggestions for track 'lint_output_clipping_fix_20260715'
- **lint**: Replace Rich Table with flat line-based output format
- **coverage**: Use reload(true) for autoload instrumentation
- **coverage**: Remove GD_TOOLS_COVERAGE_ACTIVE env var from test_runner
- **coverage**: Prepend _GDTCoverage autoload and auto-fix ordering
- **coverage**: Remove autoload exclusion from plan generator
- **conductor**: Apply review suggestions for track 'Stale Addon Detection'

### Refactor

- **coverage**: Move instrumentation to _ready(), simplify pre_run_hook

## v0.3.0 (2026-07-14)

### Feat

- **coverage**: Display coverage summary table on test --coverage success

### Fix

- **conductor**: Apply review suggestions for track 'Show Coverage Summary on Success'
- **coverage**: Inject if_false and elif_true trackers after keyword line
- **conductor**: Apply review suggestions for track 'Fix Match Statement Instrumentation (Option A+)'
- **coverage**: Inject match_case trackers after pattern line, not before

## v0.2.0 (2026-07-14)

### Feat

- **cli**: Multi-path support for lint/format/test commands (FR-4, FR-5, FR-6)
- **coverage**: auto-exclude autoload scripts from coverage plan (FR-2)
- **update-check**: Integrate update notification into CLI invoke
- **update-check**: Implement PyPI update notification module
- **deps**: Add packaging dependency for version comparison

### Fix

- **conductor**: Apply review suggestions for track 'coverage_autoload_fix_20260714'
- **coverage**: Harden _instrument_file against autoload corruption (FR-3)
- **file_discovery**: Implement hybrid path-aware exclude matching
- **conductor**: Apply review suggestions for track 'PyPI update notification when running gd-tools commands'

## v0.1.4 (2026-07-14)

### Fix

- update version tests to assert against dynamic __version__

## v0.1.3 (2026-07-14)

### Fix

- read __version__ dynamically from package metadata

## v0.1.2 (2026-07-14)

### Fix

- reconfigure stdout/stderr to UTF-8 on Windows to prevent Rich crash
- revert L2 _log_summary return type and update format integration test
- remove source_dirs argument from generate_plan call in orchestrator
- remove unused is_gut_installed import in test_test_runner.py

## v0.1.1 (2026-07-13)

### Fix

- resolve 23 audit findings across all severity tiers

## v0.1.0 (2026-07-12)

### Feat

- **ci**: Add CI/CD pipeline with staged gating and release skeleton
- **ci**: Add release.yml skeleton with TestPyPI publish on tag push
- **ci**: Add Stage 2 integration and Stage 3 e2e jobs with Godot installation
- **ci**: Add ci.yml with Stage 1 lint-format-unit and cross-platform matrix
- **coverage**: add integration and E2E tests for coverage CLI
- **coverage**: wire coverage report/merge/show commands to orchestrator
- **coverage**: wire test --coverage to orchestrator
- **coverage**: add orchestrator re-exports to coverage __init__.py
- **coverage**: implement show_coverage_summary orchestrator function
- **coverage**: implement merge_coverage_files orchestrator function
- **coverage**: implement generate_coverage_report orchestrator function
- **coverage**: implement run_coverage_test orchestrator function
- **coverage**: complete coverage env vars in test_runner
- **coverage**: Implement terminal reporter with Rich table and color coding
- **coverage**: Implement HTML reporter with Jinja2 templates and coverage highlighting
- **coverage**: Implement Cobertura XML reporter with valid structure and metrics
- **coverage**: Implement LCOV reporter with valid .info format generation
- **coverage**: Implement report dispatch and threshold check
- **coverage**: Implement coverage metrics computation
- **coverage**: Implement reporter data models and JSON I/O
- **coverage-hooks**: Phase 6 - Performance and edge case tests
- **coverage-hooks**: Phase 5 - Python integration tests (end-to-end, error scenarios, headless)
- **coverage-hooks**: Phase 4 - post_run_hook.gd data collection and output (TDD)
- **coverage-hooks**: Phase 3 - Source instrumentation in pre_run_hook.gd (TDD)
- **coverage-hooks**: Phase 2 - Plan loading in pre_run_hook.gd (TDD)
- **coverage-hooks**: Phase 1 - Project setup (stubs, GUT test fixtures, integration skeleton)
- **coverage**: Add register_coverage_autoload to init.py (Phase 2)
- **coverage**: Implement coverage.gd tracker with GUT tests (Phase 1)
- **coverage**: add fixture generation script
- **coverage**: implement plan generator module
- **doctor**: Add integration tests for doctor command
- **doctor**: Wire CLI doctor command to run_doctor and format_doctor_table
- **doctor**: Add format_doctor_table function with rich table output
- **doctor**: Implement run_doctor() orchestration function
- **doctor**: Add check_autoload for _GDTCoverage autoload verification
- **doctor**: Add check_gd_tools_toml for gd-tools.toml validation
- **doctor**: Add check_gutconfig to validate .gutconfig.json structure
- **doctor**: Add check_coverage_addon diagnostic check
- **doctor**: Add check_gut_version to verify installed GUT version matches expected
- **doctor**: Add check_gut_installed diagnostic check
- **doctor**: Implement check_gdtoolkit check
- **doctor**: Implement check_godot_version check
- **doctor**: Implement check_godot_binary check
- **doctor**: Add doctor module skeleton with CheckResult and DoctorResult dataclasses
- **init**: Wire CLI init command to run_init with TDD
- **init**: Implement run_init with TDD
- **init**: Implement print_summary with TDD
- **init**: Implement create_data_dir with TDD
- **init**: Implement generate_lint_format_rcs with TDD
- **init**: Implement create_config_file with TDD
- **init**: Implement update_gutconfig with TDD
- **init**: Implement install_coverage_addon with TDD
- **init**: Create placeholder coverage addon GDScript files
- **init**: Implement enable_gut_plugin with TDD
- **init**: Implement install_gut with TDD
- **init**: Implement extract_gut with TDD
- **init**: Implement download_gut with TDD
- **init**: Implement get_installed_gut_version with TDD
- **init**: Implement check_gut_installed with TDD
- **init**: Implement detect_godot_version with TDD
- **init**: Create init.py module skeleton with imports and constants
- **cli**: Wire test command to run_tests with all flags
- **test_runner**: Implement Rich terminal output for test results
- **test_runner**: Implement coverage flag infrastructure with GUT hook scripts
- **test_runner**: Implement run_tests orchestration with exit code logic
- **test_runner**: Implement JUnit XML parsing with junitparser
- **test_runner**: Implement GUT installation check with GUTNotInstalledError
- **test_runner**: Implement build_gut_args for GUT CLI construction
- **test_runner**: Define TestResult and TestDetail dataclasses
- **format**: Implement CLI format command with --check and --diff modes
- **format**: Implement FormatResult and run_format function
- **cli**: Wire lint command to run_lint with formatters and exit codes
- **lint**: Implement format_lint_json JSON output
- **lint**: Implement format_lint_text rich table output
- **lint**: Add syntax error handling to run_lint()
- **lint**: Implement run_lint() core logic using gdtoolkit Python API
- **lint**: Implement discover_gd_files() for recursive .gd file discovery
- **lint**: Define LintIssue and LintResult dataclasses
- **godot**: Add run_godot subprocess wrapper
- **godot**: Add GUT version mapping and get_gut_version_for_godot
- **godot**: Add binary detection chain and version helpers
- **godot**: Add GodotInfo dataclass and module skeleton
- **config**: add save_config, generate_gdlintrc, and generate_gdformatrc
- **config**: add find_project_root and load_config
- **config**: Implement Pydantic v2 config models with validation
- **config**: Add pydantic and tomli_w dependencies for config system
- **main**: implement module entry point with GdToolsError handling
- **cli**: implement CLI skeleton with Click group and command stubs
- **errors**: implement exception hierarchy for gd-tools
- **scaffold**: Add package version string with TDD test
- **scaffold**: Create pyproject.toml build configuration
- **spike**: Implement post_run_hook.gd for coverage data serialization
- **spike**: Implement pre_run_hook.gd with _inject_trackers (Green Phase)
- **spike**: Implement tracker.gd with hit/get_hits/reset/is_active (Green Phase)
- **spike**: Implement calculator.gd divide function (Green Phase)

### Fix

- **e2e**: Use production coverage addon, add missing config files for doctor checks
- **test**: Remove untested line from end-to-end coverage plan
- **test**: Use production coverage addon, fix line numbers and env var tests
- **ci**: Correct autoload path from tracker.gd to coverage.gd
- **ci**: Remove -d debug flag, add JUnit XML diagnostics, default timeout
- **ci**: Rich markup error, coverage env var override, Python 3.10 tomllib
- **test**: Set executable bit in test_is_executable_existing_file for Linux CI
- **conductor**: Apply review suggestions for track 'CI/CD Pipeline'
- **conductor**: Apply review suggestions for track 'Test Suite Implementation'
- **conductor**: Apply review suggestions for track 'coverage_cli_20260711'
- **conductor**: Apply review suggestions for track 'coverage_reporter_20260711'
- **conductor**: Apply review suggestions for track 'coverage_hooks_20260711'
- **docs**: Restore deleted Track 11 heading in ROADMAP.md
- **test-runner**: Add --import step, --headless flag, fix GUT exit code handling
- **test**: Integration tests skip condition ignores GODOT_BIN env var
- **conductor**: Apply review suggestions for track 'Coverage Tracker Addon (GDScript)'
- **coverage**: Fix GUT integration test - use filename for -gselect filter
- **conductor**: Apply review suggestions for track 'coverage-plan-generator_20260711'
- **conductor**: Apply review suggestions for track 'doctor_20260711'
- **conductor**: Apply review suggestions for track 'init_20260710'
- **conductor**: Apply review suggestions for track 'test_runner_20260710'
- **conductor**: Apply review suggestions for track 'Format Wrapper'
- **conductor**: Apply review suggestions for track 'lint_wrapper_20260710'
- **config**: Generate gdlintrc in YAML !!set format
- **conductor**: Apply review suggestions for track 'Godot Binary Detection'
- **conductor**: Apply review suggestions for track 'Configuration System'
- **conductor**: Apply review suggestions for track 'Project Scaffolding'
- **conductor**: Apply review suggestions for track 'spike_coverage_20260709'
- **spike**: Hook scripts must extend GutHookScript and use run() method

### Refactor

- **format**: Extract shared file_discovery.py from lint_runner
- **spike**: Add docstrings to pre_run_hook.gd methods
- **spike**: Add docstrings to tracker.gd public methods
