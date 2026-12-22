# gd-tools

A modern development workflow CLI for GDScript projects in Godot 4.5+.

[![CI](https://github.com/mansyar/gd-tools/actions/workflows/ci.yml/badge.svg)](https://github.com/mansyar/gd-tools/actions/workflows/ci.yml)
[![Coverage](https://codecov.io/gh/mansyar/gd-tools/branch/main/graph/badge.svg)](https://codecov.io/gh/mansyar/gd-tools)
[![PyPI version](https://img.shields.io/pypi/v/gd-tools-cli.svg)](https://pypi.org/project/gd-tools-cli/)
[![Python versions](https://img.shields.io/pypi/pyversions/gd-tools-cli.svg)](https://pypi.org/project/gd-tools-cli/)
[![Godot version](https://img.shields.io/badge/Godot-4.5%2B-blue.svg)](https://godotengine.org)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

---

## 1. Overview

`gd-tools` brings professional development tooling to GDScript -- test, lint,
format, and code coverage in a single CLI. It wraps gdtoolkit for linting and
formatting, runs its own Godot-native test runtime, and fills the remaining
gap with a custom hybrid coverage system -- production-quality line and branch
coverage for GDScript that no existing tool provides.

Tests are written against `GdToolsTest`, a native GDScript base class that runs
inside your Godot project, so a test can touch the real scene tree, await real
signals, and assert on real engine objects without leaving the engine. Existing
suites that `extend GutTest` are no longer runnable -- the GUT compatibility
bridge was removed in v0.6.0; run `gd-tools migrate` to move them onto
`GdToolsTest`.

One install, one config, one mental model.

**Version:** 1.0.0 (2026-12-19) — see [CHANGELOG.md](./CHANGELOG.md) for
the changes since v0.10.0. The PyPI badge above reflects the published
release once the post-merge publish step completes.

## 2. Features

| Feature | Description |
|---------|-------------|
| **Unified workflow** | One install, one config (`gd-tools.toml`), one mental model for test, lint, format, and coverage. Consistent terminal output with colored markers and summary footers across all commands. |
| **Native test runtime** | Tests extend `GdToolsTest` and run inside Godot itself. Scene and resource integration tests reach the real scene tree through an explicit context object rather than a proxy. Doubles, partial doubles, and stubbing isolate collaborators; spy assertions cover calls, argument wildcards, call order, and property values. |
| **Snapshot testing** | `assert_snapshot(value)` pins rendered values -- including object property dumps and node trees -- against versioned, diffable `.snap` files. First run writes and passes; mismatches fail with a unified diff, and `--snapshot-update` accepts the new output. |
| **Zero-friction bootstrap** | `gd-tools init` gets a project fully set up in under a minute -- native test and coverage addons deployed, configs generated. |
| **Coverage gap-filling** | Production-quality line and branch coverage for GDScript -- HTML, LCOV, Cobertura, and JSON reports, plus GitHub Actions annotations that surface failures inline on pull requests. Independent line (`--min`) and branch (`--min-branch`) gates. `# gd-tools: no cover` annotations exclude debug-only code from the numbers. `coverage run` collects coverage during manual playtest sessions, not just automated tests. Patch coverage (`coverage diff --patch`) reports coverage over only the lines a pull request changes, with its own gate and inline annotations. |
| **CI/CD friendly** | Exit codes, `--check` flags, machine-readable output (JSON, JUnit XML, LCOV, Cobertura), and GitHub Actions annotations for lint violations and coverage gates. No interactive prompts in CI mode. |
| **Standalone compatibility** | gdlint and gdformat continue to work if invoked directly. `gd-tools` is a layer on top, not a lock-in. |

## 3. Installation

```bash
pip install gd-tools-cli
```

`gd-tools` requires Python 3.10+ and a Godot 4.5+ binary on your system.
The Godot binary is auto-detected from configuration, environment variables
(`GODOT_BIN`, `GODOT4_BIN`, `GODOT_PATH`), `PATH`, or common install locations.

## 4. Quick Start

```bash
# 1. Install
pip install gd-tools-cli

# 2. Bootstrap your Godot project
cd your-godot-project
gd-tools init

# 3. Run your tests
gd-tools test

# 4. Run tests with coverage
gd-tools test --coverage --min 80

# 5. Show uncovered lines and branches when coverage is below 100%
gd-tools test --coverage --show-uncovered

# 6. Force plan regeneration, bypassing the coverage plan cache
gd-tools test --coverage --no-cache

# 7. Run format check, lint, and tests in one pass
gd-tools check
```

`gd-tools init` deploys the native test addon and the coverage addon, generates
`gd-tools.toml`, `gdlintrc`, and `gdformatrc`, creates the `.gd-tools/`
directory, and scaffolds agent onboarding: a managed block in `AGENTS.md`
(between `<!-- gd-tools:start -->` and `<!-- gd-tools:end -->` markers) plus
the bundled gd-tools skill at `.agents/skills/gd-tools/SKILL.md` (override its
destination with `--skill-dir`; skip all agent scaffolding with
`--no-agent-setup`). An invalid `--skill-dir` fails (exit 2) when agent scaffolding runs; ignored with `--no-agent-setup`. With `--json`, the `data` payload reports `agent_setup`
and the project-relative `agents_md` and `skill_path` (`null` when skipped).
The command is idempotent -- safe to re-run. If you've modified
coverage addon files, they are automatically backed up to
`addons/gd-tools-coverage/.backups/` before being overwritten. A
customized `SKILL.md` is likewise backed up to
`<skill_dir>/.backups/SKILL.md.bak` with a warning naming `SKILL.md`
and its `.bak` path.

The GUT compatibility bridge was removed in v0.6.0: suites extending `GutTest`
are no longer runnable -- `gd-tools test` rejects them with exit 2 and
migration guidance. Run `gd-tools migrate` and see the
[migration guide](./docs/gut-migration.md) for the steps to move fully onto
`GdToolsTest`.

A test suite is any class extending `GdToolsTest`:

```gdscript
extends GdToolsTest

func test_health_starts_at_full() -> void:
    assert_eq(health.current(), 100)
```

## 5. CLI Command Summary

| Command | Description |
|---------|-------------|
| `gd-tools init` | Bootstrap a Godot project -- deploy the native test and coverage addons, generate configs, and scaffold agent onboarding (`AGENTS.md` managed block + bundled skill; `--no-agent-setup` skips it, `--skill-dir` overrides the skill destination). |
| `gd-tools doctor` | Diagnose the development environment -- Godot, native test addon, coverage addon, tooling; reports legacy GUT artifacts as migration advice. `--fix` repairs tool-owned items in place (managed addons, `gd-tools.toml`, `gdlintrc`/`gdformatrc`, `.gd-tools/`), never overwriting existing files and never touching Godot or your scripts, then re-checks and exits by the post-fix result. |
| `gd-tools addons` | Managed addon lifecycle -- `status` reports each managed addon (coverage/test/editor plugin) as current, missing, outdated, unparseable, or newer (`--check` exits 1 when an update is needed); `update` refreshes managed addons to the CLI-bundled versions (`--dry-run` previews without writing, newer deployed addons are never downgraded). Must run inside a Godot project (exit 2 otherwise). |
| `gd-tools test` | Run tests with optional coverage, thresholds, and JUnit XML output. Suites must extend `GdToolsTest`; `GutTest` suites are rejected with exit 2 and migration guidance. Accepts optional path arguments to override configured test directories. Compatible headless suites are batched by default through a bounded worker pool: `--parallel N` caps workers, and `--isolate=suite` forces one process per suite. `--changed` runs the suites transitively selected by a static GDScript/scene/resource dependency graph from git-changed files (global config runs all, non-runtime changes ignored). `--watch` watches `.gd`, `.tscn`, `.tres`, and `project.godot` (including atomic-save moves) with interactive TTY hotkeys. `--durations N` reports the N slowest tests after the run. `--exitfirst` (`-x`) stops dispatching new suites after the first failing suite; `--shard K/N` runs one round-robin shard for CI matrix splitting; `--random-order` (with `--no-random-order` to turn a configured shuffle off) shuffles suite and test-method execution order, and `--seed N` pins the shuffle so a run can be replayed. Every run publishes a machine-readable artifact index under `.gd-tools/artifacts/<run_id>/`. |
| `gd-tools migrate` | Guided GUT-to-native migration. Default: read-only report with unsupported-construct inventory and proposed base-class rewrites. `--apply` renames clean suites to `GdToolsTest` and translates `.gutconfig.json` into `gd-tools.toml` (merge, never clobber). `--config-only` translates config only. |
| `gd-tools lint` | Lint GDScript files using gdlint with text, JSON, GitHub Actions annotation, or SARIF output (`--report-format sarif`). Accepts one or more file or directory paths. |
| `gd-tools format` | Format GDScript files using gdformat with check and diff modes. Accepts one or more file or directory paths. |
| `gd-tools check` | Run format check, lint, and tests sequentially in one pass, reusing the `format`/`lint`/`test` runners. Exit 0 when every stage that ran passed, 1 when any stage fails, 2 on configuration/environment errors (including every stage skipped). Flags: `--skip-format`/`--skip-lint`/`--skip-test`, `--coverage`, `--changed`, `--fail-fast` (stops at the first failing stage; later stages are reported skipped), `--no-cache`, `--jobs`/`-j N`, and `--report-format text\|json\|sarif\|github-actions`. Root `--json` puts the aggregate report in the envelope `data.stages`; `--report-format sarif` emits one SARIF 2.1.0 document on stdout combining format findings, lint issues, and test failures for code-scanning upload. |
| `gd-tools coverage` | Coverage subcommands -- `report`, `merge`, `show`, `save-baseline`, `diff` (baseline comparison for CI regression gates; with `--patch`, PR-scoped coverage over changed lines), and `run` (collect coverage during a manual playtest session). |
| `gd-tools config` | Configuration management -- `show` (display resolved config), `validate` (check config validity), `schema` (print or write the JSON Schema for `gd-tools.toml`). |
| `gd-tools version` | Display versions of all gd-tools components (gd-tools, Godot, gdtoolkit, Python) in a table or JSON. |
| `gd-tools completion` | Generate shell completion scripts for bash, zsh, fish, or PowerShell. |

### One-Command Check (format + lint + test)

```bash
gd-tools check                              # format check, lint, then tests
gd-tools check --skip-test                  # static checks only (no Godot run)
gd-tools check --fail-fast                  # stop at the first failing stage
gd-tools check --coverage --changed         # test stage: coverage, changed files only
gd-tools --json check                       # aggregate report in envelope data.stages
gd-tools check --report-format sarif > results.sarif   # code-scanning upload (stdout stays pure SARIF)
gd-tools check --report-format github-actions          # PR annotations for every stage
```

Exit codes: `0` all stages that ran passed, `1` any stage failed, `2`
configuration/environment error (bad config, missing Godot, or all stages
skipped). With `--fail-fast`, stages after the first failure are reported
as skipped with reason `fail-fast` in both the text summary and the JSON
payload. See the [user guide](./docs/USER_GUIDE.md) for the full `check`,
`doctor --fix`, `addons`, and SARIF recipes.

### Selecting and Filtering Tests

```bash
gd-tools test                              # every discovered suite
gd-tools test --suite PlayerTests          # one suite, by class name
gd-tools test --test test_takes_damage     # one test method
gd-tools test --tag smoke                  # suites with that class-level tag
gd-tools test --test-timeout 30            # per-test timeout, in seconds
gd-tools test --parallel 4                 # cap concurrent workers at 4 (batched by default)
gd-tools test --isolate=suite              # force one Godot process per suite
gd-tools test --durations 10               # report the 10 slowest tests
gd-tools test --changed                    # only suites mapped from git-changed files
gd-tools test --changed --base main        # PR/CI mode: diff from merge-base with main
gd-tools test --exitfirst                  # stop dispatching after the first failing suite
gd-tools test --shard 2/4                  # CI sharding: run suite shard 2 of 4
gd-tools test --random-order               # shuffle suite and test method order
gd-tools test --seed 42                    # --seed implies --random-order; replayable
gd-tools test --no-random-order            # discovery order for one run, config regardless
```

`--tag` is repeatable, and `--test-timeout` (per test) is separate from
`--timeout` (per suite process). Compatible headless suites are batched by
default into deterministic discovery-order batches of up to 12 suites per
Godot worker process; with no `--parallel` the worker count is
`min(cpu_count, ceil(suites / 12))` (at least 1). `--parallel N` (1-32; bare
`--parallel` means 4) caps concurrent Godot workers at
`min(cpu_count, N, suites)`, while `--parallel 1` still lets one worker batch
compatible suites. `--isolate=suite` runs every suite in its own process, and
a suite declaring `const ISOLATED = true` is always isolated; integration
suites are always isolated, and a failure, timeout, or crash in a batch
retries each affected suite once in its own process. Results, JUnit XML, and
merged coverage are identical to a sequential run. Persist the worker cap
with `parallel = 4` under `[test]` in `gd-tools.toml`.

`--durations N` prints a "Slowest Tests" table after the run, sorted
slowest-first, covering pass, fail, and skip outcomes. Bare `--durations`
means 10; `--durations 0` lists every executed test (pytest parity). Persist
the choice with `durations = 10` under `[test]` in `gd-tools.toml`; the flag
overrides the config for one invocation. The table renders identically under
`--watch` re-runs and `--parallel` runs.

`--changed` selects suites from git instead of running everything: uncommitted
changes (staged, unstaged, and untracked) are resolved through a static
GDScript/scene/resource dependency graph, so editing a helper, scene, or
`.tres` resource selects every transitively dependent suite. The naming
convention — `src/enemy.gd` selects `tests/test_enemy.gd` or
`tests/enemy_test.gd` — remains as a fallback edge. A `project.godot` or
`gd-tools.toml` edit is a global config change that runs all suites, while
non-runtime files are ignored with one concise notice instead of forcing a
full run; a genuinely unmapped runtime file still falls back to the full
suite with an explicit notice, so the selection is safe for CI. The summary
line reports how many suites were selected, and `--verbose` prints each
changed file's actual graph/stem impacts. Add `--base <ref>` to diff
committed changes from `merge-base(<ref>, HEAD)` instead of the working tree
— unchanged by the graph — the form to use on pull-request CI. `--changed`
composes with `--parallel`, `--coverage`, and the `--suite`/`--test`/`--tag`
filters (the active filters bound the mapping domain); an empty change set
exits 0 without launching Godot.

`--exitfirst` (short form `-x`) stops dispatching **new** suites after the
first suite whose final result is a failure — a test failure or an
infrastructure error. In-flight suites finish and are collected; suites that
were never started are reported as skipped (`not_run`) and summarized in a
`Stopped early: fail-fast after suite <id> (K of M suites skipped)` line.
Passes and skips never trigger the gate, and a suite that passes after a
retry does not either — only final suite results decide. The exit code stays
1 for test failures. `--exitfirst` composes with `--parallel` (the pool
drains instead of killing workers), with `--coverage` (the report covers the
suites that ran, labeled partial when plan targets went unmeasured), and with
`--watch` (the gate resets for every re-run).

`--shard K/N` runs only the suites assigned to shard `K` of `N` — suite *i*
of the deterministic plan order belongs to shard `(i mod N) + 1` — for
splitting one test run across CI jobs. Selection happens after `--changed`
filtering and before `--parallel`, so each flag keeps exactly one job.
`--shard 1/1` is valid and equivalent to no sharding; malformed values
(`--shard 4/3`, `--shard 3`) exit 2 before any work. Each shard produces its
own coverage report; merge the shards with `gd-tools coverage merge`.
`--shard` and `--watch` are rejected together (exit 2). See the
[sharding recipe](./docs/USER_GUIDE.md#sharding-a-test-run-across-ci-jobs)
for a GitHub Actions matrix example.

`--random-order` shuffles the execution order of the selected suites, and of
the test methods within each suite, to surface tests that depend on a
neighbour's side effects. The order is a pure function of the seed and the
selected suite/test set: the run summary reports
`Random order: seed <N> (replay with --seed <N>)` — exempt from `--quiet`,
since a shuffled failure cannot be reproduced without its seed — and
re-running with that
seed reproduces the order exactly. `--seed N` pins the shuffle and implies
`--random-order`; without it a fresh 31-bit seed is generated per run. Persist
the choice with `random_order = true` and `seed = 42` under `[test]`, and undo
it for one run with the paired `--no-random-order`. Shuffling
never changes shard membership — `--shard` assigns suites from the
deterministic plan order, so CI matrix jobs still cover every suite exactly
once — and `--watch` resolves one seed for the whole session so successive
re-runs stay comparable. `--verbose` lists the resolved order suite-by-suite,
and the seed is recorded in `artifacts.json`. A seed reproduces an order for
the same Python version, not across versions: `random.Random` is what draws
the order and CPython may change its shuffle algorithm between releases.

Repeat runs are faster. The `godot --headless --import` step is cached under
`.gd-tools/native/import-cache/` (`state.json` plus a `stat-index.json`
fast-stat index of `(mtime_ns, size)` with SHA-256 fallback); a hit skips the
import when file stats are unchanged, and `.gd` files are hashed through their
declaration projection (`class_name`, `extends`, `@icon`, `tool`/`@tool`) so
body or comment edits do not invalidate the import. The integration preflight
is likewise cached under `.gd-tools/native/preflight-cache/` and skipped when
the suites, test files, `project.godot`, Godot version, and bundled addons are
unchanged. With `--coverage`, the plan cache (`plan.json` + `plan.meta.json`)
and the instrumented-source cache (`plan.instrumented.json`) skip AST planning
and re-instrumentation while the plan inputs, addon, and Godot version are
unchanged. Cache entries fail open, and hit/miss reasons are reported under
`--verbose`; `--no-cache` bypasses the import, preflight, coverage plan, and
coverage instrumentation caches. `gd-tools clean --cache` removes the native cache/scratch directory
(`.gd-tools/native/`) and the tool cache directory (`.gd-tools/cache/`), and
`gd-tools clean --coverage` removes the coverage output and plan cache.

Each run writes a machine-readable artifact index under
`.gd-tools/artifacts/<run_id>/`, listing the manifest, result, event stream,
engine log, coverage data, and any failure screenshots the run actually
produced. Only the latest run is retained. See the
[User Guide](./docs/USER_GUIDE.md#34-test) for the full artifact tree.

### Watch Mode

```bash
gd-tools test --watch                      # watch Godot sources/scenes/config, re-run on change
gd-tools test --watch --coverage           # every re-run includes coverage
gd-tools test --watch --tag smoke          # filters apply to every run
```

`--watch` runs the full suite once, then keeps watching `.gd`, `.tscn`, `.tres`,
and root `project.godot` files. Editors that save atomically rename a temp file
onto a watched path (`moved`), which triggers a run too. A save re-runs the
suites selected by the same dependency graph as `--changed` — including suites
that depend on the saved helper/scene/resource transitively — with the naming
stem kept as a fallback edge. A multi-file batch is resolved through the graph
instead of falling back to all suites; a global config edit runs all suites,
and a genuinely unmapped runtime file still triggers the announced full-suite
fallback. Rapid successive saves are coalesced into a single re-run, and a save
during a running suite queues exactly one follow-up run. Coverage flags,
including `--min-branch`, are preserved on every re-run.

- Native runtime only: the removed legacy GUT runtime (`--runtime gut`) is
  rejected with exit 2; `GutTest` suites must be migrated (`gd-tools migrate`).
- Interactive only: `--watch` combined with `CI=true` exits 2; with a non-TTY
  stdin the hotkey loop is bypassed and never polls keys. On an interactive
  TTY, `a` runs all suites, `f` re-runs the last failed suites (with a hint
  when none failed), `r`/Enter re-runs the last selection, and `q` quits
  cleanly.
- The terminal is cleared between runs; the banner shows how many files are
  watched and which kinds. While idle, `Ctrl+C` or `q` exits 0; interrupting
  an in-flight run kills its Godot processes and exits 130.
- Positional path arguments are not supported with `--watch`; the watched
  scope is the project root minus standard excludes (`.godot/`, `.gd-tools/`,
  `.git/`, and the gd-tools addons).

### Migrating Legacy GUT Suites

The GUT compatibility bridge was removed in v0.6.0; the native runtime
(`GdToolsTest`) is the only supported runtime. Suites extending `GutTest` are
rejected by `gd-tools test` with exit 2 and migration guidance, and
`--runtime gut` is rejected the same way. Run `gd-tools migrate` and see the
[migration guide](./docs/gut-migration.md) to move legacy suites onto the
native runtime.

**Known limitations.** Batching, import/preflight/coverage caches, and native
coverage hot paths are tuned for headless unit suites; scene/windowed
integration suites stay isolated, `--isolate=suite` restores one process per
suite when isolation matters more than speed, and cache benefits depend on a
warm `.godot/` project cache. See the
[User Guide](./docs/USER_GUIDE.md#34-test) for the full flag reference and
[Roadmap](./docs/ROADMAP.md#native-runtime-transition-completed-foundation)
for what is planned.

### Coverage Reports

```bash
gd-tools coverage report                              # configured [coverage].format
gd-tools coverage report --report-format html,lcov    # HTML + LCOV in one run
gd-tools coverage report --report-format html --report-format cobertura
```

`--report-format` accepts repeatable and comma-separated values
(case-insensitive, duplicates removed); every requested format is
written to `--output-dir` and its path is printed. `--html-open` opens
the HTML report when `html` is among the requested formats. The hidden
`--format` alias remains single-value for backwards compatibility and
cannot be combined with `--report-format`.

The HTML report is self-contained (all CSS/JS inlined): per-file pages
show the full source with neutral context lines for non-tracked code,
`#L<n>` line anchors, and **Full source**, **Tracked only**, and
**Uncovered / partial** view toggles. See the
[User Guide](./docs/USER_GUIDE.md#371-coverage-report) for all formats
and flags.

### Verbosity Control

`gd-tools` supports two global flags that control output verbosity. Place
them before the subcommand:

| Flag | Short | Description |
|------|-------|-------------|
| `--verbose` | `-v` | Show underlying commands and timing information. |
| `--quiet` | `-q` | Suppress non-essential output (update checks, info messages, detailed tables). |

The flags are mutually exclusive -- using both exits with code 2.

```bash
# Verbose: see the Godot command and elapsed time
gd-tools --verbose test

# Quiet: minimal output for CI pipelines
gd-tools --quiet lint
gd-tools --quiet doctor

# Default: current behavior (no change)
gd-tools test
```

**Always shown** (regardless of flag): test pass/fail summaries, lint
violations, coverage reports, error messages, and exit codes.

See the [User Guide](./docs/USER_GUIDE.md) for full command reference,
flags, examples, and exit codes.

## 6. Shell Completion

`gd-tools` supports tab completion for bash, zsh, fish, and PowerShell.
Generate a completion script with `gd-tools completion <shell>` and
source it in your shell configuration.

**Bash:**

```bash
# Add to ~/.bashrc or ~/.bash_profile
eval "$(gd-tools completion bash)"
```

**Zsh:**

```bash
# Add to ~/.zshrc
eval "$(gd-tools completion zsh)"
# Or save to a file in your fpath:
gd-tools completion zsh > ~/.zsh/completions/_gd-tools
```

**Fish:**

```bash
gd-tools completion fish > ~/.config/fish/completions/gd-tools.fish
```

**PowerShell:**

```powershell
gd-tools completion powershell | Out-String | Add-Content $PROFILE
```

**Alternative -- Click's environment variable:**

Click also supports completion via the `_GD_TOOLS_COMPLETE` environment
variable. This is useful for advanced users who prefer not to modify
their shell profile:

```bash
# Bash example
export _GD_TOOLS_COMPLETE=bash_source
eval "$(gd-tools)"
```

See the [User Guide](./docs/USER_GUIDE.md) for detailed per-shell
instructions.

## 7. Pre-commit Hooks

Wire gd-tools into the [pre-commit](https://pre-commit.com) framework so
every commit runs your format check, lint, and (optionally) your test suite:

```bash
gd-tools install-hooks
```

The command generates `.pre-commit-hooks.yaml` and merges a `repos: local:`
entry into `.pre-commit-config.yaml`. Existing hooks — including your own —
are preserved; re-runs update only the gd-tools entries in place.

Interactive by default: confirm each hook (`format`, `lint`, `test`). For
scripted or CI use, pass flags instead:

```bash
gd-tools install-hooks --non-interactive      # format + lint (defaults)
gd-tools install-hooks --all                  # format + lint + test
gd-tools install-hooks --hooks format,lint    # explicit selection
```

| Flag | Behavior |
|---|---|
| `--all` | Enable every hook (format, lint, test). |
| `--hooks HOOKS` | Comma-separated selection, e.g. `--hooks format,lint`. |
| `--non-interactive` | Never prompt; use defaults or explicit flags. |

Exit codes follow the gd-tools convention: `0` installed, `1` nothing to do,
`2` config/environment error.

See the [User Guide](./docs/USER_GUIDE.md#8-pre-commit-hooks) for the
generated file contents and per-hook details.

## 8. Configuration

`gd-tools` uses a single `gd-tools.toml` file as the source of truth for
all tool configuration. `gd-tools init` generates this file with sensible
defaults.

```toml
[godot]
binary = ""  # Optional -- auto-detected if unset

[test]
test_dirs = ["test", "tests"]
prefix = "test_"
suffix = ".gd"
runtime = "native"        # native (default); "gut" is no longer a runnable runtime
timeout_seconds = 5.0     # default per-test timeout for async native tests
retries = 0               # opt-in retries per native test; retried passes are flagged as flaky
# parallel = 4            # cap concurrent workers (1-32); batched by default when unset
# random_order = true     # opt-in shuffled suite and test-method order
# seed = 42               # pin the shuffle seed so a shuffled run is replayable
tags = []                 # native suite tag filters

[lint]
exclude = ["addons", ".godot", ".gd-tools", ".git"]

[format]
exclude = ["addons", ".godot", ".gd-tools", ".git"]

[coverage]
enabled = false
min_percent = 0
format = "html"  # html, lcov, cobertura, text
output_dir = ".gd-tools/coverage"
exclude = ["addons", ".godot", ".gd-tools", ".git"]
test_dirs = ["test", "tests"]
```

### Editor Autocomplete & Validation

`gd-tools` publishes a JSON Schema for `gd-tools.toml` at
[`docs/gd-tools.schema.json`](./docs/gd-tools.schema.json). Add a
`"$schema"` key to your config to enable autocomplete and inline
validation in editors that support TOML schemas:

```toml
"$schema" = "https://raw.githubusercontent.com/mansyar/gd-tools/main/docs/gd-tools.schema.json"
```

The key is accepted and ignored by the CLI — it carries no runtime
meaning.

- **VS Code** (with [Even Better TOML](https://marketplace.visualstudio.com/items?itemName=tamasfe.even-better-toml)):
  the `"$schema"` key above is picked up automatically. Alternatively,
  associate the schema by filename in your settings:
  `"even-better-toml.schema.associations": {"gd-tools.toml": "https://raw.githubusercontent.com/mansyar/gd-tools/main/docs/gd-tools.schema.json"}`
- **taplo** (CLI / LSP): the `"$schema"` key works out of the box, or
  add a `schema` entry to your `taplo.toml` pointing at the URL above.

The schema is regenerated with
`gd-tools config schema --output docs/gd-tools.schema.json`;
a unit test keeps the checked-in snapshot in sync with the installed
version's config model.

See the [User Guide](./docs/USER_GUIDE.md) for a full configuration reference
with all keys, defaults, and examples.

## 9. Documentation

| Document | Description |
|----------|-------------|
| [User Guide](./docs/USER_GUIDE.md) | Complete CLI reference -- all commands, flags, examples, and troubleshooting. |
| [Contributing Guide](./docs/CONTRIBUTING.md) | Development setup, code style, testing requirements, and PR process. |
| [Architecture](./docs/ARCHITECTURE.md) | System architecture -- hybrid coverage instrumentation and the native test runtime. |
| [Product Requirements](./docs/PRD.md) | Full product specification -- features, design decisions, technical detail. |
| [Roadmap](./docs/ROADMAP.md) | Release phases and milestones. |
| [Testing Strategy](./docs/TESTING_STRATEGY.md) | Test pyramid, coverage targets, and CI integration. |

## 10. Development

```bash
# Clone and install in editable mode with dev dependencies
git clone https://github.com/mansyar/gd-tools.git
cd gd-tools
pip install -e ".[dev]"
```

### Running Tests

Unit tests run without Godot. Integration tests require a Godot 4.5+
binary -- configure via `.env` (see `.env.example`):

```bash
cp .env.example .env
# Edit .env: set GODOT_BIN to your Godot binary path

# Run all tests with coverage
CI=true pytest
```

`CI=true` is what makes a missing Godot binary a failure rather than a skip.
Without it, integration and end-to-end tests skip quietly when Godot is
absent, so a run can report success having executed nothing.

See [Testing Strategy](./docs/TESTING_STRATEGY.md) for the full testing
guide and [Contributing Guide](./docs/CONTRIBUTING.md) for development
setup details.

## 11. License

MIT

## 12. Acknowledgements

`gd-tools` stands on the shoulders of excellent community tools, past and
present. Full credit to their authors for the hard parts.

- **[GUT (Godot Unit Test)](https://github.com/bitwes/Gut)** by
  [bitwes](https://github.com/bitwes): the GDScript test framework whose
  core API informed the native runtime's assertion surface.
- **[gdtoolkit](https://github.com/Scony/godot-gdscript-toolkit)** by
  [Scony](https://github.com/Scony): provides `gdlint` and `gdformat`, which
  `gd-tools lint` and `gd-tools format` wrap.

The native test runtime (`GdToolsTest`) and the custom hybrid coverage system
(plan generation, runtime instrumentation, and reporting) are the original work
of `gd-tools` and fill the gaps these tools do not cover.
