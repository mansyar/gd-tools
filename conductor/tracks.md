# Project Tracks

This file tracks all major tracks for the project. Each track has its own detailed plan in its respective folder.

---

_Archived tracks live in `./archive/`._

- [x] **Track: GDScript AST Edge Cases** (archived → `./archive/ast_edge_cases_20260718/`)

---

- [x] **Track: Native Test Runtime Foundation**
  *Link: [native_test_foundation_20260925](./archive/native_test_foundation_20260925/index.md)*

---

- [x] **Track: Native Scene and Resource Integration**
  *Link: [native_scene_integration_20260925](./archive/native_scene_integration_20260925/index.md)*

---

- [x] **Track: Coverage Target Contract** (archived →
  `./archive/coverage_target_contract_20260926/`) - a coverage target that cannot be
  instrumented now warns and continues instead of escalating a process-fatal
  error that contradicted the code's own `return false`. The omission is recorded
  in the run diagnostics, the terminal report, and the artifact index; `--min`
  evaluates against the instrumented set with a separate gate so an omission
  cannot be silently ignored. Covers both runtimes, and stops the native
  collector from aborting all instrumentation on the first failure.

---

- [x] **Track: Godot 4.5+ Compatibility Matrix in CI** (archived → `./archive/godot_compat_ci_matrix_20260926/`)

---

- [x] **Track: Native Documentation Truth Pass** (archived → `./archive/native_docs_truth_pass_20260926/`)

---

- [x] **Track: Native Assertion Parity and `skip_test()`** (archived → `./archive/native_assertion_parity_skip_test_20260927/`) - add runtime skipping (the protocol already reserves the statuses; no GDScript emits them) and ten GUT-core assertions. Closes two of the six Known Limitations in `ARCHITECTURE.md` and unblocks migration roadmap Phase 3.

---

- [x] **Track: Native Runtime Correctness** (archived → `./archive/native_runtime_correctness_20260927/`) - make `wait_for_signal` bounded and honest, fix `_suite_timeout` to consider every test rather than the first, and make per-test timeout cancellation a named operation instead of a hand-maintained token.

---

- [x] **Track: Coverage Diff** (archived → `./archive/coverage_diff_20260928/`) - codecov-style
  coverage comparison: `coverage save-baseline` persists a self-contained plan+data
  snapshot with advisory metadata, and `coverage diff --base` reports per-file line and
  branch deltas (new/removed/improved/regressed files, newly-uncovered lines) with
  `--report-format json` and `--fail-on-regression` exit-1 gating for CI.

---

- [x] **Track: Watch Mode** (archived → `./archive/watch_mode_20260928/`)
- [x] **Track: GUT Compatibility Bridge** (Migration Phase 3)
  *Link: [gut_compat_bridge_20260928](./archive/gut_compat_bridge_20260928/index.md)* (archived → `./archive/gut_compat_bridge_20260928/`) - a
  GutTest-compatible shim base class in the gd-tools-test addon so legacy GUT
  suites run through the native protocol with the same result contract, without
  the GUT addon installed. Auto-routes per suite, preflight-fails unsupported
  constructs with migration guidance, removes the legacy GUT subprocess path,
  and adds coverage support plus `docs/gut-migration.md`.

---

- [x] **Track: Migration Tooling** (Migration Phase 4)
  *Link: [migration_tooling_20260929](./archive/migration_tooling_20260929/index.md)* (archived → `./archive/migration_tooling_20260929/`) - a guided `gd-tools migrate`
  command: read-only per-file migration report reusing the bridge preflight
  scanner (base class, supported/unsupported constructs with file:line
  guidance, bridge-only aliases listed as "works now, rename later"),
  `.gutconfig.json` → `gd-tools.toml` translation (merge, never clobber;
  unmapped options reported), and conservative diff-previewed `--apply`
  rewrites (`extends GutTest` → `extends GdToolsTest` plus config
  translation; files with unsupported constructs are never rewritten). Exit
  codes 0/1/2. Fulfills the promise in `docs/gut-migration.md` §6.

---

- [x] **Track: E2E Test Speed** (CI performance chore) (archived → ./archive/e2e_speed_20260929/)
  *Link: [e2e_speed_20260929](./archive/e2e_speed_20260929/index.md)* - speeds
  up the E2E stage, the CI wall-time bottleneck (5-10.5 min per job, PR CI
  ~13 min vs the 10-min target): `--durations=20` in CI pytest steps, fast
  timing values injected through existing config/fixture seams for
  watch/migration e2e (no production default changes), and an `e2e_smoke`
  marker selecting 3-5 critical-path tests for the unchanged 6-job PR matrix
  while the full E2E suite moves to nightly + `workflow_dispatch`. Acceptance:
  PR CI wall time <= 10 minutes.

---

- [x] **Track: Coverage Exclusion Annotations** (archived → `./archive/coverage_exclusions_20260930/`)
  *Link: [coverage_exclusions_20260930](./archive/coverage_exclusions_20260930/index.md)* -
  support `# gd-tools: no cover` annotations (single-line, block
  `start`/`end`, and func-line exclusion) so users can exclude lines from
  coverage instrumentation. Excluded lines are recorded in the plan JSON
  (plan version bumped to 2 for cache regeneration), removed from the
  coverage percentage denominator and `--min` gate, styled distinctly in the
  HTML report, and summarized compactly in the terminal report only when
  exclusions exist. Malformed annotations warn on stderr and never abort
  generation (warn-and-continue).

- [x] **Track: Native Release Readiness (v0.5.0)** (chore/release: docs truth
  pass, bounded crash-recovery + exit-2 diagnostics hardening, GUT bridge
  deprecation notice for v0.6.0 removal, v0.5.0 release preparation) (archived →
  ./archive/native_release_readiness_20260930/)
  *Link: [native_release_readiness_20260930](./archive/native_release_readiness_20260930/index.md)*

- [x] **Track: macOS CI Matrix** (chore: add `macos-latest` to the CI test
  matrix at full parity — unit, integration, e2e — extend the shared
  `install-godot` action with macOS support, fix macOS-specific issues that
  surface, and update the docs that currently record macOS as uncovered;
  Roadmap Track 36) (archived
  ./archive/macos_ci_matrix_20260930/)
  *Link: [macos_ci_matrix_20260930](./archive/macos_ci_matrix_20260930/index.md)*

---

- [x] **Track: Parallel Suite Execution** (Targets v0.6.0)
  *Link: [native_parallel_suites_20260930](./archive/native_parallel_suites_20260930/index.md)* -
  opt-in bounded worker pool for `gd-tools test`: `--parallel N` flag plus
  `[test] parallel` config (1–32, default 4, N=1 = sequential path),
  discovery-order queue scheduling over native and GUT-bridge suites alike,
  deterministic ordered summary and JUnit XML, suite-tagged NDJSON progress
  events, full `--coverage` support, watch-mode inheritance, continue-on-failure
  with process-tree kill on interrupt (exit 130), unchanged artifact contract,
  and in-track documentation updates.

---

- [x] **Track: Native Runtime Caching (Preflight Cache)** (Migration Phase 5)
  *Link: [native_runtime_caching_20261001](./archive/native_runtime_caching_20261001/index.md)* -
  content-hash cache for the native integration preflight under
  `.gd-tools/native/preflight-cache/`: repeat `gd-tools test` runs on unchanged
  projects skip the headless preflight Godot process; keyed on test-file
  hashes, `project.godot`, Godot binary version, bundled addon hashes, and
  integration scenes/resources; `--no-cache` escape hatch, verbose-only
  hit/miss reporting, fail-open on cache errors, cached preflight artifacts
  copied into run artifacts (unchanged artifact index contract). Benchmark
  evidence: warm repeat runs are strictly faster (preflight process
  eliminated; ~7% end-to-end on the benchmark fixture, gain scales with
  project size; spec NFR-3 revised from the original >=30% gate on
  2026-10-01).

---

- [x] **Track: `test --changed` — Affected-Suite Selection** (feature: add
  `gd-tools test --changed [--base <ref>]` to run only suites affected by
  changed files — working tree or git ref via merge-base — reusing the
  watch-mode file→suite mapping as shared selection logic, with full-suite
  fallback on unmapped files, exit-0 empty-set, exit-2 repo/ref errors,
  composition with `--parallel`/`--coverage`/filters, summary + verbose
  reporting, and E2E validation on a git-backed fixture project)
  *Link: [test_changed_20261001](./archive/test_changed_20261001/index.md)*

---

- [x] **Track: Godot Editor Plugin** (archived → ./archive/editor_plugin_20260930) (Roadmap Track 35 — editor plugin deployed
  by `gd-tools init` with a test/coverage dock panel (async runs, summary +
  failures, friendly missing-CLI fallback) and a `CodeEdit` coverage heatmap
  overlay reading `.gd-tools/` artifacts; lint margin descoped)
  *Link: [editor_plugin_20260930](./archive/editor_plugin_20260930/index.md)*
- [x] **Track: Native Signal Assertions** (archived  `./archive/native_signal_assertions_20261001`) (`watch_signals` capture model with
  `assert_signal_emitted`, `assert_signal_not_emitted`, `assert_signal_emit_count`,
  `assert_signal_emitted_with_args`, and the awaitable `assert_signal_emitted_after`
  helper; per-test lifecycle isolation, unwatched-target guidance, rich diagnostics,
  no protocol change)
  *Link: [native_signal_assertions_20261001](./archive/native_signal_assertions_20261001/index.md)*

---

- [x] **Track: Roadmap & Docs Truth Pass** (archived →
  `./archive/roadmap_docs_truth_pass_20261001/`) - fold the temporary
  native-runtime migration roadmap (`docs/ROADMAP.md` §8) into the main
  roadmap with anchor links rewritten, refresh `ARCHITECTURE.md` known
  limitations against shipped tracks, and reconcile README / USER_GUIDE /
  PRD factual claims with the shipped v0.5.0 feature set; explicit Phase 5
  leftover, no `src/` changes, clears the path for the v0.6.0
  bridge-removal track
- [x] **Track: Config JSON Schema + Docs Pass** (feature+chore: a JSON Schema for
  `gd-tools.toml` generated from the Pydantic model — new `gd-tools config schema`
  command, checked-in `docs/gd-tools.schema.json` snapshot with a sync test, and
  `$schema` key support in the config model — plus a targeted docs truth pass fixing
  the stale CHANGELOG "Known Limitations" editor-plugin claim, ROADMAP Phase 5
  checkboxes, and other demonstrably false docs claims)
  *Link: [config_schema_docs_20261001](./archive/config_schema_docs_20261001/index.md)*

---

- [x] **Track: Import-Step Caching** (feature: skip the unconditional
  `godot --headless --import` on unchanged projects via a content-hash
  import-freshness cache under `.gd-tools/native/import-cache/`, mirroring the
  preflight-cache conventions — fail-open, `--no-cache` bypass, verbose
  hit/miss — with benchmark evidence that warm runs are strictly faster)
  *Link: [import_step_caching_20261001](./archive/import_step_caching_20261001/index.md)*

---

- [x] **Track: GUT Bridge Removal (v0.6.0)** (refactor: remove the deprecated
  GUT Compatibility Bridge runtime — `GutTest` shim, `extends GutTest`
  auto-routing, bridge normalization — make the native runtime the sole test
  runtime with explicit v0.6.0 removal errors for `--runtime gut` and GUT
  config values, keep `gd-tools migrate` and its scanner as the permanent
  migration path, reframe `doctor` as a migration advisor, and prepare the
  v0.6.0 release: version bump, CHANGELOG, full docs truth pass)
  *Link: [gut_bridge_removal_20261001](./archive/gut_bridge_removal_20261001/index.md)*

---

- [x] **Track: v0.6.0 Legacy Sweep** (chore: remove code and configuration
  orphaned by the GUT bridge removal — dead `GUT_VERSION_MAP` version mapping,
  audited GUT remnants, legacy `[test].gutconfig` config key — keep the
  single-valued `runtime` field for GdUnit4 forward-compat, truth-pass the
  living docs, and retire Roadmap Track 32 as obsolete)
  *Link: [legacy_sweep_20261002](./archive/legacy_sweep_20261002/index.md)*

---

- [x] **Track: Pre-commit Hook Integration** (feature: add a
  `gd-tools install-hooks` command that wires gd-tools into the pre-commit
  framework - generate `.pre-commit-hooks.yaml`, write/merge a `repos: local:`
  entry into `.pre-commit-config.yaml` with idempotent merge-by-id re-runs
  that never clobber foreign hooks, offer format/lint/test hooks via an
  interactive prompt plus `--all`/`--hooks`/`--non-interactive` flags, and
  document the integration in README and USER_GUIDE)
  *Link: [pre_commit_hooks_20261002](./archive/pre_commit_hooks_20261002/index.md)*


- [x] **Track: Coverage Format Bugfix + CLI Unification** (bugfix + chore:
  make json a first-class coverage report format mirroring the diff JSON
  shape, unify the --report-format flag across coverage subcommands with
  validation, keep --format as a hidden alias, and align the
  [coverage].format config validator)
  *Link: [coverage_format_unification_20261002](./archive/coverage_format_unification_20261002/index.md)*


- [x] **Track: Ternary Branch Instrumentation Correctness** (bugfix: anchor
  ternary coverage branch points to the nearest node whose line is a legal
  tracker insertion point instead of the first operand's line, drop ternaries
  with no anchor at all (class-level const/var/static var, @export, default
  parameter), fix GDScript that fails to parse for multi-line parenthesized
  expressions, widen the anchor set to cover if/while/for/match headers after
  review found them silently dropped, and bump PLAN_VERSION to 3 so stale
  cached plans are invalidated)
  *Link: [ternary_instrumentation_20261003](./archive/ternary_instrumentation_20261003/index.md)*
- [x] **Track: Instrumentation Hygiene Sweep** *Link: [./archive/instrumentation_hygiene_20261003/index.md](./archive/instrumentation_hygiene_20261003/index.md)*

- [x] **Track: GitHub Actions Annotations** (feature: add a
  `github-actions` report format to lint, coverage report, and coverage
  run, emitting official GitHub Actions workflow log commands
  (`::error`/`::warning`) so lint violations and coverage threshold
  failures surface as native PR annotations; includes config alignment
  and CI docs — Roadmap Track 31)
  *Link: [gh_actions_annotations_20261002](./archive/gh_actions_annotations_20261002/index.md)*

- [x] **Track: Ternary Branch Separation** (bugfix: make ternary branch
  coverage measurable by instrumenting each ternary arm at its operand
  expression with a value-preserving wrapper call
  (`_gdtools_coverage_hit_ret`) instead of the shared anchor-line insertion,
  so `ternary_true`/`ternary_false` are measured and gated independently and
  an uncovered arm can fail `--min-branch`; bumps PLAN_VERSION to 4)
  *Link: [ternary_branch_separation_20261003](./archive/ternary_branch_separation_20261003/index.md)*

- [x] **Track: Min-Branch Gate on coverage run + Zero-Branch Exemption** (bugfix: wire --min-branch into gd-tools coverage run, and make the branch gate exempt-with-note when a project has zero branch points, consistently across `test`, coverage run, coverage show) *Link: [min_branch_coverage_run_20261004](./archive/min_branch_coverage_run_20261004/index.md)*

---

- [x] **Track: Doubles & Spy Framework Upgrade** (feature: complete the native
  runtime doubles & spy framework — `"any"` wildcard arg matchers in spy
  assertions sharing stub matching semantics, rich failure diagnostics with
  recorded call lists and per-argument diffs, `to_return_seq` sequenced
  returns and `to_fail` fail stubs, `assert_call_order` subsequence
  verification, and property get/set spying via the Doubler generator)
  *Link: [spy_framework_upgrade_20261004](./archive/spy_framework_upgrade_20261004/index.md)*

---

- [x] **Track: Snapshot Testing in the Native Runtime** (feature: Jest-style
  `assert_snapshot(value, name)` in the native GdToolsTest runtime —
  deterministic 3-tier serialization (values / object property dumps /
  node-tree dumps), versioned human-readable `.snap` files under
  `.gd-tools/snapshots/`, first-run auto-write with summary counts,
  fail-with-unified-diff mismatches, `gd-tools test --snapshot-update`,
  obsolete-snapshot reporting, and snapshot-aware `gd-tools clean`)
  *Link: [snapshot_testing_20261005](./archive/snapshot_testing_20261005/index.md)*

---

- [x] **Track: Codecov upload resilience** (chore: continue-on-error on the Codecov upload step in ci.yml so codecov outages cannot fail CI or block PR merges; coverage remains preserved as a workflow artifact) *Link: [codecov_upload_resilience_20261005](./archive/codecov_upload_resilience_20261005/index.md)*

- [x] **Track: Expression-Level Branch Coverage** (feature: `and`/`or`
  short-circuit operators (per-operator branch points with
  `and_right`/`and_short`, `or_right`/`or_short` arms) and `assert`
  conditions (`assert_true`/`assert_false` arms) become first-class, fully
  gated branch points measured by value-preserving span wrapping;
  PLAN_VERSION 6→7 with cache invalidation and a loud old-addon handshake)
  *Link: [expression_branch_coverage_20261005](./archive/expression_branch_coverage_20261005/index.md)*

---

- [x] **Track: Test Durations Reporting** (feature: pytest-parity `--durations N`
  slowest-test table for `gd-tools test` — opt-in via CLI flag with bare-flag
  default N=10 and `[test] durations` config key (CLI overrides config), `N=0`
  lists all tests slowest-first, all outcomes shown with markers, retries-sum
  timing preserved, renders before the summary footer, composes with
  `--watch`/`--parallel`/filters; built on existing per-test `duration_seconds`
  from protocol v3, no GDScript/protocol changes)
  *Link: [test_durations_20261005](./archive/test_durations_20261005/index.md)*

---

- [x] **Track: Ship v0.7.0** (archived → `./archive/release_v070_20261005/`)
  *Link: [release_v070_20261005](./archive/release_v070_20261005/index.md)*


- [x] **Track: HTML Coverage Report Overhaul** (feature: self-contained HTML
  coverage report with sortable dashboard, branch-arm detail panels, per-file
  anchors, and `--html-open` convenience flag)
  *Link: [html_coverage_report_20261007](./archive/html_coverage_report_20261007/index.md)*

- [x] **Track: Fail-Fast and CI Sharding** (feature: pytest-parity orchestration
  flags for `gd-tools test` — `--exitfirst`/`-x` stops dispatching new suites on
  the first failing suite result (any failure class; retries respected; in-flight
  suites drain; exit 1 with summary line; partial coverage report labeled as
  such) and `--shard k/N` selects a suite-level round-robin subset of the
  deterministic plan order for CI parallelism (changed → shard → parallel
  pipeline; composes with `--parallel` and `--exitfirst`; rejected with
  `--watch`; CLI-only flags with README + GitHub Actions sharding recipe docs)
  *Link: [fail_fast_ci_sharding_20261005](./archive/fail_fast_ci_sharding_20261005/index.md)*

- [x] **Track: Test Suite Audit & Speed-Up** (chore: measured audit-driven
  pytest speed-up - fix exitfirst event-wait bug + de-subprocess unit tests,
  pytest-xdist `-n auto` for CI Stage 1/matrix, batch integration parse-checks
  into one Godot session, shorten timeout/playtest waits, fix E2E smoke waits;
  targets: unit 40.7s→≤15s, integration 5:10→≤2:30, e2e smoke 1:59→≤1:15,
  coverage never reduced)
  *Link: [test_suite_audit_speed_20261008](./archive/test_suite_audit_speed_20261008/index.md)*

- [x] **Track: Patch Coverage for PRs** (feature: `coverage diff --patch --base <ref>`
  computes coverage over only the changed executable lines since merge-base
  (same contract as `test --changed --base`), from the current run's coverage
  JSON — no baseline snapshot; rich terminal table, JSON `patch` section,
  `--patch-fail-under <N>` gate (exit 1), `::warning` GH Actions annotations
  on uncovered changed lines (auto when GITHUB_ACTIONS=true,
  `--patch-annotations` override), GH job markdown summary; strict edge
  semantics: missing data = uncovered, new files counted, deleted ignored,
  .gd-only, zero-plan files skipped)
  *Link: [patch_coverage_prs_20261008](./archive/patch_coverage_prs_20261008/index.md)*

- [x] **Track: Release v0.8.0** (chore: cz bump to 0.8.0, date the changelog,
  full release checklist after the bump, push the v0.8.0 tag, watch
  release.yml publish to TestPyPI + PyPI)
  *Link: [release_v0_8_0_20261008](./archive/release_v0_8_0_20261008/index.md)*

- [x] **Track: CLI Core Refactor** (chore: decompose cli.py into commands/
  package, consolidate 4x-duplicated atomic JSON writes, declarative
  flag-conflict table for the test command, repo hygiene sweep;
  behavior-frozen refactor verified by full suite)
  *Link: [cli_core_refactor_20261009](./archive/cli_core_refactor_20261009/index.md)*

- [x] **Track: Random Test Order & Seed Reproducibility** (feature: opt-in
  seeded shuffle of `gd-tools test` execution order — `--random-order`
  shuffles suites and the test methods within each suite, `--seed <int>` and
  `[test] seed` make any order replayable, the seed used is printed and
  recorded in the run artifact index, and the shuffle runs after `--changed`
  narrowing and after the integration preflight; `--shard` membership stays a
  round-robin over the deterministic discovery order so sharded jobs under
  different seeds still cover every suite exactly once; composes with
  `--parallel`, `--exitfirst`, `--watch`, `--coverage`, and the
  suite/test/tag filters; off by default. Reviewed before closure; the five
  Low review findings were applied in `c775175`)
  *Link: [random_test_order_20261015](./archive/random_test_order_20261015/index.md)*

- [x] **Track: Coverage Multiline Elif** (`bug`, `high`)
  *Link: [20261027-coverage-multiline-elif](./archive/20261027-coverage-multiline-elif/index.md)*

- [x] **Track: Coverage Addon Version Gate** (`feature`, `medium`)
  *Link: [20261027-addon-version-mismatch](./tracks/20261027-addon-version-mismatch/index.md)*

- [x] **Track: Fix critical CLI, file discovery, and config-generation bugs** — [20261214-cli-discovery-config-bugs](./archive/20261214-cli-discovery-config-bugs/index.md) — bug — high

- [x] **Track: Prune unnecessary, dead-legacy, and brittle unit tests** — [20261214-prune-unnecessary-unit-tests](./archive/20261214-prune-unnecessary-unit-tests/index.md) — chore — high

- [x] **Track: Fix critical native test runtime, orchestrator, and cache bugs** — [20261214-native-runtime-orchestrator-cache-bugs](./archive/20261214-native-runtime-orchestrator-cache-bugs/index.md) — bug — high

- [x] **Track: Fix coverage line/branch accuracy, JSON clobbering, and LCOV/Cobertura compliance** — [20261214-coverage-accuracy-report-fixes](./archive/20261214-coverage-accuracy-report-fixes/index.md) — bug — high

- [x] **Track: Unify GDScript coverage collectors and fix playtest/addon parity** — [20261214-unify-coverage-collectors-playtest](./archive/20261214-unify-coverage-collectors-playtest/index.md) — refactor — high

- [x] **Track: Add orphan node/leak detection, autofree helpers, and expect_push_error** — [20261214-orphan-leak-detection-expect-push-error](./archive/20261214-orphan-leak-detection-expect-push-error/index.md) — feature — high

- [x] **Track: Fix editor plugin coverage heatmap, output capture, and dock polish** — [20261214-editor-plugin-heatmap-capture-polish](./archive/20261214-editor-plugin-heatmap-capture-polish/index.md) — bug — high

- [x] **Track: Implement true hash-first incremental plan cache and parallel/cached lint & format** — [20261214-incremental-plan-cache-parallel-lint-format](./archive/20261214-incremental-plan-cache-parallel-lint-format/index.md) — feature — high

- [x] **Track: Upgrade assertions, Doubler, and snapshot serializer for Godot types & CI check mode** — [20261214-assertions-doubler-snapshots-godot-types](./archive/20261214-assertions-doubler-snapshots-godot-types/index.md) — feature — high

- [x] **Track: Fix pre-existing E2E failures: use_parameters case preflight and after_each error-status classification** — [20261214-use-parameters-after-each-e2e](./archive/20261214-use-parameters-after-each-e2e/index.md) — bug — high

- [x] **Track: Upgrade Godot Editor Plugin with test tree, click-to-jump, and lint/format actions** — [20261214-editor-plugin-test-tree-actions](./archive/20261214-editor-plugin-test-tree-actions/index.md) — feature — medium

- [x] **Track: Build GDScript/scene dependency graph for --changed and interactive --watch v2** — [20261215-dep-graph-changed-watch-v2](./archive/20261215-dep-graph-changed-watch-v2/index.md) — feature — medium

- [x] **Track: Add universal --json CLI envelope, strict stdout/stderr hygiene, and compact agent failure & uncovered-coverage output** — [20261215-universal-json-envelope-agent-output](./archive/20261215-universal-json-envelope-agent-output/index.md) — feature — high

- [x] **Track: Add agent onboarding scaffolding (AGENTS.md snippet and bundled gd-tools skill) in gd-tools init** - [20261219-init-agent-onboarding-scaffolding](./archive/20261219-init-agent-onboarding-scaffolding/index.md) - feature - medium

- [x] **Track: Add unified check command, doctor --fix, addons update, and JSON/SARIF parity** — [20261219-unified-check-doctor-fix-addons-sarif](./archive/20261219-unified-check-doctor-fix-addons-sarif/index.md) — feature — high

- [x] **Track: Upgrade HTML coverage report with full source context and multi-format output** — [20261219-html-coverage-full-source-multi-format](./archive/20261219-html-coverage-full-source-multi-format/index.md) — feature — medium

- [x] **Track: Prepare v1.0.0 release readiness, CI hardening, and docs truth pass** — [20261219-v1-0-0-release-readiness](./archive/20261219-v1-0-0-release-readiness/index.md) — chore — high
- [x] **Track: Fast CLI startup, lazy Click loading, non-blocking update check, and parallel doctor/init** - [20261221-fast-cli-startup-lazy-loading](./archive/20261221-fast-cli-startup-lazy-loading/index.md) - refactor - high
- [x] **Track: Cache Godot binaries in CI, session-import E2E fixtures, and enable xdist on integration/E2E** - [20261221-ci-godot-cache-xdist](./archive/20261221-ci-godot-cache-xdist/index.md) - chore - high

- [x] **Track: Fix lint/format/coverage cache hot paths and add ProcessPoolExecutor + parallel check stages** - [20261222-lint-format-coverage-hot-paths](./archive/20261222-lint-format-coverage-hot-paths/index.md) - refactor - high
- [x] **Track: Batched multi-suite native test workers, smart import cache, and flat-array coverage collector** - [20261222-batched-native-test-workers](./archive/20261222-batched-native-test-workers/index.md) - feature - high
- [x] **Track: Resolve debt and docs drift: RM-26 roadmap, RM-30 CI evidence, and stale docs** - [20261222-debt-docs-cleanup](./archive/20261222-debt-docs-cleanup/index.md) - chore - medium
