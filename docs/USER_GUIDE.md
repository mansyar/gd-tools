# User Guide

**Version:** 1.0.0 (2026-12-19)

This guide covers installation, configuration, and the full command reference
for `gd-tools` -- a CLI workflow tool for GDScript development in Godot 4.5+.

For deep technical command surface details, see the [PRD](./PRD.md) section 5.


## Table of Contents

1. [Getting Started](#1-getting-started)
2. [Configuration](#2-configuration)
3. [Command Reference](#3-command-reference)
4. [Examples](#4-examples)
5. [Troubleshooting](#5-troubleshooting)
6. [Shell Completion](#6-shell-completion)
7. [Editor Plugin](#7-editor-plugin)
8. [Pre-commit Hooks](#8-pre-commit-hooks)


## 1. Getting Started

### 1.1 Prerequisites

| Requirement | Minimum Version | Notes |
|---|---|---|
| Python | 3.10 | Required for modern type hints and tomllib support. |
| Godot Engine | 4.5 | Must be accessible via PATH or a GODOT_BIN environment variable. |

The `gdtoolkit` package (providing `gdlint` and `gdformat`) is installed as
a dependency of `gd-tools` -- no separate installation is needed.

### 1.2 Installation

```bash
pip install gd-tools-cli
```

Verify the installation:

```bash
gd-tools --version
```

### 1.3 Initialization Walkthrough

Before running tests or coverage, initialize `gd-tools` in your Godot
project root (the directory containing `project.godot`):

```bash
cd /path/to/your/godot/project
gd-tools init
```

The `init` command performs the following steps:

1. Detects the project root by walking up from the current directory to
   find `project.godot`.
2. Detects the installed Godot version.
3. Scaffolds agent onboarding (on by default): a managed block in
   `AGENTS.md` between `<!-- gd-tools:start -->` and
   `<!-- gd-tools:end -->` markers, plus the bundled gd-tools skill at
   `.agents/skills/gd-tools/SKILL.md`. Pass `--no-agent-setup` to skip both,
   or `--skill-dir <dir>` to install the skill under a different
   project-relative directory.
4. Deploys the bundled `addons/gd-tools-test/` native test addon.
5. Deploys the `gd-tools-coverage` addon into `addons/gd-tools-coverage/`
   (including a `_version.txt` file for staleness detection).
6. Creates `gd-tools.toml` with native runtime defaults if absent.
7. Generates `gdlintrc` and `gdformatrc` exclude files.
8. Creates the `.gd-tools/` working directory.
9. Leaves GUT, `.gutconfig.json`, and the legacy coverage autoload uninstalled.

Existing GUT suites cannot run: the compatibility bridge was removed in
v0.6.0 and `gd-tools init` never installs GUT. Migrate legacy suites with
`gd-tools migrate`; see the [migration guide](./gut-migration.md).

The `init` command is idempotent -- running it again updates components
to the expected state without duplicating files.

After initialization, run `gd-tools doctor` to verify the environment:

```bash
gd-tools doctor
```


### 1.4 Update Notifications

When you run any `gd-tools` command, the CLI silently checks PyPI for a
newer version of `gd-tools-cli`. If an update is available, a message is
printed to **stderr** (it does not interfere with command output or
scripts):

```
A new version of gd-tools is available: 0.2.0 (you have 0.1.0).
Run `pip install --upgrade gd-tools-cli` to update.
```

The check is cached for 24 hours to avoid network delays on every run.
It fails silently on any error (network issues, PyPI downtime) and never
prevents command execution.

To disable the update check entirely, set the `GD_TOOLS_NO_UPDATE_CHECK`
environment variable to `1`:

```bash
export GD_TOOLS_NO_UPDATE_CHECK=1
```

In addition to the PyPI version check, `gd-tools` checks **both**
deployed addons -- `gd-tools-coverage` (Coverage) and `gd-tools-test`
(Native test) -- whether their deployed files are up-to-date with the
installed package version. Each addon that is outdated (or whose
version file is missing) prints its own warning to stderr:

```
WARNING: Coverage addon is outdated (v0.2.0 deployed, v0.3.0 available).
Run `gd-tools init` to update.
WARNING: Native test addon version file not found (...).
Run `gd-tools init` to deploy the addon.
```

This check is also suppressed by `GD_TOOLS_NO_UPDATE_CHECK=1`. The
`gd-tools doctor` command reports addon staleness as part of the
Coverage Addon check.

For `gd-tools test --coverage` and `gd-tools coverage run`, the
check is a hard gate rather than a warning: if either deployed addon
is outdated (or its version file is missing or unparseable), the
command aborts before running anything with exit code 2 and an error
naming both versions. Re-run `gd-tools init` to update the deployed
addons. A deployed addon newer than the installed CLI is allowed.


## 2. Configuration

All configuration lives in a single `gd-tools.toml` file in the project
root. This file is created by `gd-tools init` with sensible defaults.

### 2.1 Full Default Configuration

```toml
[godot]
binary = ""

[test]
runtime = "native"
test_dirs = ["test", "tests"]
timeout_seconds = 5.0
retries = 0
tags = []
prefix = "test_"
suffix = ".gd"
random_order = false

[lint]
exclude = ["addons", ".godot", ".gd-tools", ".git"]

[format]
exclude = ["addons", ".godot", ".gd-tools", ".git"]

[coverage]
enabled = false
min_percent = 0
format = "html"
output_dir = ".gd-tools/coverage"
exclude = ["addons", ".godot", ".gd-tools", ".git"]
test_dirs = ["test", "tests"]
```

### 2.2 Section: [godot]

| Key | Type | Default | Description |
|---|---|---|---|
| `binary` | string or empty | `""` (auto-detect) | Path to the Godot binary. Leave empty to use auto-detection. |

When `binary` is empty, `gd-tools` searches in this order:

1. The `GODOT_BIN` environment variable.
2. The `GODOT4_BIN` environment variable.
3. The `GODOT_PATH` environment variable.
4. The system `PATH` (via `shutil.which`).
5. Common installation locations for the current platform.

If none of these yield a Godot binary, a `GodotNotFoundError` is raised
(exit code 2).

Example -- pinning a specific Godot binary:

```toml
[godot]
binary = "/usr/local/bin/godot"
```

### 2.3 Section: [test]

| Key | Type | Default | Description |
|---|---|---|---|
| `runtime` | string | `"native"` | Test runtime. Only `native` is supported since v0.6.0. |
| `test_dirs` | list of strings | `["test", "tests"]` | Directories scanned for test files. |
| `timeout_seconds` | number | `5.0` | Default native per-test async timeout in seconds. |
| `retries` | integer | `0` | Default native retry count. |
| `parallel` | integer | None | Worker cap (1-32) for the native runtime's default batching. Omit to use the default worker count `min(cpu_count, ceil(suites / 12))` (floor 1); `--parallel` overrides this for one invocation. |
| `durations` | integer | None | Number of slowest tests to report after a run (`0` lists every executed test). Omit to disable durations reporting; `--durations` overrides this for one invocation. |
| `tags` | list of strings | `[]` | Native class-level tag filters; an empty list matches all tags. |
| `prefix` | string | `"test_"` | Filename prefix for test scripts (GUT convention). |
| `suffix` | string | `".gd"` | Filename suffix for test scripts. |
| `random_order` | boolean | `false` | Shuffle suite and test-method execution order by default. A configured `seed` alone also enables it; `--random-order` overrides this for one invocation. |
| `seed` | integer `>= 0` | None | Shuffle seed used when random ordering is on. Omit to generate a fresh seed per run; `--seed` overrides this for one invocation. |
| `strict_orphans` | boolean | `false` | Fail a test that leaks orphan nodes (nodes created but neither added to the scene tree nor freed/registered for teardown) instead of only warning. The leak count is recorded in the test diagnostics either way; `--strict-orphans` / `--no-strict-orphans` override this for one invocation. |
| `snapshot_check` | boolean | `false` | Fail missing snapshots instead of writing them on first sight. `CI=true` opts every run in automatically; `--snapshot-update` overrides the config key and the CI default for one invocation. |

Example -- custom test layout:

```toml
[test]
test_dirs = ["tests/unit", "tests/integration"]
prefix = "test_"
suffix = ".gd"
```

### 2.4 Section: [lint]

| Key | Type | Default | Description |
|---|---|---|---|
| `exclude` | list of strings | `["addons", ".godot", ".gd-tools", ".git"]` | Directories excluded from linting. |
| `jobs` | integer `>= 1` | None | Optional persistent worker count. Validated by the config schema; an invocation sets its worker count with `--jobs` / `-j`. |
| `cache` | boolean | `true` | Optional cache toggle. Validated by the config schema; an invocation currently disables lint caching with `--no-cache`. |

The `exclude` list is written to `gdlintrc` during `init`. Add or remove
entries here and re-run `gd-tools init` to regenerate the rc file.

Example -- excluding a vendored library:

```toml
[lint]
exclude = ["addons", ".godot", ".gd-tools", ".git", "vendor"]
jobs = 4
cache = true
```

### 2.5 Section: [format]

| Key | Type | Default | Description |
|---|---|---|---|
| `exclude` | list of strings | `["addons", ".godot", ".gd-tools", ".git"]` | Directories excluded from formatting. |
| `max_line_length` | integer | `100` | Maximum line length for the formatter. |
| `jobs` | integer `>= 1` | None | Optional persistent worker count. Validated by the config schema; an invocation sets its worker count with `--jobs` / `-j`. |
| `cache` | boolean | `true` | Optional cache toggle. Validated by the config schema; an invocation currently disables format caching with `--no-cache`. |

The `exclude` list and `max_line_length` are written to `gdformatrc` during `init`.

Example:

```toml
[format]
exclude = ["addons", ".godot", ".gd-tools", ".git", "third_party"]
jobs = 4
cache = true
```

### 2.6 Section: [coverage]

| Key | Type | Default | Valid Values | Description |
|---|---|---|---|---|
| `enabled` | boolean | `false` | `true`, `false` | Whether coverage is active by default. |
| `min_percent` | integer | `0` | 0--100 | Minimum coverage percentage threshold. |
| `format` | string | `"html"` | `html`, `lcov`, `cobertura`, `text`, `json`, `github-actions` | Report output format. |
| `output_dir` | string | `".gd-tools/coverage"` | Any path | Directory for coverage data and reports. |
| `exclude` | list of strings | `["addons", ".godot", ".gd-tools", ".git"]` | Any list | Directories excluded from coverage measurement. |
| `test_dirs` | list of strings | `["test", "tests"]` | Any list | Directories containing test files (for plan generation). |

Example -- enabling coverage with a threshold:

```toml
[coverage]
enabled = true
min_percent = 80
format = "lcov"
output_dir = ".gd-tools/coverage"
```


## 3. Command Reference

### 3.1 Exit Code Convention

All `gd-tools` commands follow a consistent exit code convention:

| Code | Meaning |
|---|---|
| 0 | Success. |
| 1 | Tool failure (test failures, lint errors, files need formatting, coverage threshold not met). |
| 2 | Configuration or environment error (missing config, invalid TOML, Godot not found). |

#### 3.1.1 Universal `--json` envelope

Pass `--json` before the subcommand (for example,
`gd-tools --json test`) to make the CLI agent-friendly:

```bash
gd-tools --json <subcommand> [OPTIONS]
```

**Stream hygiene:** stdout carries exactly one JSON object and nothing
else; all human-readable output (errors, warnings, progress, and the
compact terminal views below) is written to stderr. Exit codes follow the
convention above, so a failure still produces a parseable envelope.
Root-level option errors (such as an invalid `--project` path or an
unknown option) and caught subcommand errors also produce this envelope
with structured `{code, message, hint}` entries when `--json` is passed;
`--help` and `--version` remain plain text.

**Envelope fields:**

| Field | Type | Description |
|---|---|---|
| `schema_version` | integer | Envelope schema version, currently `1`. |
| `command` | string | Subcommand that produced the payload (e.g. `test`). |
| `ok` | boolean | `true` when `exit_code` is `0`. |
| `exit_code` | integer | Process exit code. |
| `data` | object | Command-specific payload (e.g. `failures`, `uncovered`, `summary`). |
| `warnings` | array of string | Non-fatal messages collected during the run. |
| `errors` | array of object | Structured errors; empty on success. |

Each entry in `errors` has the shape `{"code": ..., "message": ...,
"hint": ...}`: `code` is a stable machine-readable identifier, `message`
is human-readable, and `hint` offers remediation advice (or `null`).

### 3.2 gd-tools init

Initialize or update the `gd-tools` configuration in a Godot project.

**Usage:**

```bash
gd-tools init [--non-interactive] [--no-agent-setup] [--skill-dir SKILL_DIR]
```

**Flags:**

| Flag | Type | Default | Description |
|---|---|---|---|
| `--non-interactive` | flag | `false` | Run without interactive prompts. |
| `--no-agent-setup` | flag | `false` | Skip agent onboarding scaffolding (no `AGENTS.md` block, no skill install). |
| `--skill-dir` | string | `.agents/skills/gd-tools` | Project-relative directory the bundled gd-tools skill is installed into. Must stay inside the project root; validated when agent scaffolding runs; ignored with `--no-agent-setup`. |

**Examples:**

```bash
# Interactive initialization (default)
gd-tools init

# Non-interactive (for CI/CD pipelines)
gd-tools init --non-interactive

# Skip agent onboarding scaffolding
gd-tools init --non-interactive --no-agent-setup

# Install the bundled skill under a custom directory
gd-tools init --skill-dir skills/gd-tools
```

**Agent Onboarding Scaffolding:**

Unless `--no-agent-setup` is passed, `init` maintains a managed block in
the project-root `AGENTS.md`, delimited by `<!-- gd-tools:start -->` and
`<!-- gd-tools:end -->` HTML comments. Everything outside the markers is
left untouched, and re-running `init` rewrites only the block contents. A
malformed block (for example, a start marker with no end marker) is an
error (exit 2) rather than being overwritten.

The same run installs the bundled gd-tools skill (`SKILL.md`) into
`.agents/skills/gd-tools/` by default, or into `--skill-dir` when given.
The skill directory must resolve inside the project root; an empty value
or one that escapes the root (such as `../outside`) fails with exit 2 when agent scaffolding runs; ignored with `--no-agent-setup`. The failure
happens before anything is written. If you have customized an installed
`SKILL.md`, re-running `init` backs it up to
`<skill_dir>/.backups/SKILL.md.bak` before restoring the bundled version,
and warns naming `SKILL.md` and its `.bak` path (stderr in human mode,
envelope `warnings` with `--json`).

With `--json`, the `data` payload includes `agent_setup` (boolean),
`agents_md`, and `skill_path`. The two paths are project-relative POSIX
strings when scaffolding runs (for example `AGENTS.md` and
`.agents/skills/gd-tools/SKILL.md`) and `null` when `--no-agent-setup`
skips it.

**Exit Codes:**

| Code | Condition |
|---|---|
| 0 | Initialization completed successfully. |
| 2 | Configuration or environment error (e.g., Godot not found). |

**Smart Backup of Modified Addon Files:**

When re-running `gd-tools init` on a project where native or coverage addon
files have been modified by the user, the modified file is backed up under
that addon's `.backups/<filename>.bak` before being overwritten with the
bundled version. A yellow warning is printed naming the file and its backup
path. Unmodified files are overwritten silently. The `.backups/` directory
is auto-created on the first backup.

This protects user customizations from being silently destroyed during
re-init (e.g., after upgrading `gd-tools` via pip).

**Cleanup of Undeployed Files:**

`init` also removes bundled files it no longer deploys. When an upgraded
gd-tools version stops shipping a file that an older version deployed (for
example, the legacy GUT hook scripts `pre_run_hook.gd` and
`post_run_hook.gd`, removed with the GUT compatibility bridge in v0.6.0),
each stale copy found in the coverage addon is backed up to
`addons/gd-tools-coverage/.backups/<name>.gd.bak`, deleted, and a notice is
printed. Files you created yourself under `addons/` are never touched.

### 3.3 gd-tools doctor

Run diagnostic checks on the development environment.

**Usage:**

```bash
gd-tools doctor [--fix]
```

**Checks Performed:**

| # | Check | Severity | Description |
|---|---|---|---|
| 1 | Godot Binary | critical | Godot binary is found via the detection chain. |
| 2 | Godot Version | critical | Godot version is >= 4.5.0. |
| 3 | Native Test Addon | critical/warning | Bundled `gd-tools-test` files are present and the deployed version is current. |
| 4 | Legacy GUT | warning | Informational advisory: detects `addons/gut`, `.gutconfig.json`, and `extends GutTest` suites. Always passes; when artifacts are found they are reported as migration advice pointing at `gd-tools migrate`. |
| 5 | Coverage Addon | warning | All `gd-tools-coverage` addon files are present and not stale. |
| 6 | Editor Plugin | warning | The editor plugin is deployed (enable it in Godot's Project Settings → Plugins). |
| 7 | gd-tools.toml | critical | `gd-tools.toml` exists, is valid TOML, and satisfies the `GdToolsConfig` schema. |
| 8 | GD Toolkit | critical | `gdlint` and `gdformat` CLI tools are installed. |
| 9 | Autoload | warning | `_GDTCoverage` is legacy; native coverage does not use an autoload. |

**Output:**

Results are displayed in a color-coded Rich table with columns for Check,
Status, Message, and Fix Hint. Passing checks show a green checkmark,
critical failures show a red X, and warning failures show a yellow warning
symbol.

**Exit Codes:**

| Code | Condition |
|---|---|
| 0 | All critical checks passed (warning-severity checks may still warn). |
| 1 | One or more critical checks failed. |
| 2 | Configuration or environment error (only with `--fix`). |

**Fixing issues (`--fix`):**

`gd-tools doctor --fix` repairs the tool-owned items `doctor` reports and
then re-runs the checks; the exit code reflects the post-fix result (`0`
when everything was repaired, `1` when critical checks still fail, `2` on
a configuration/environment error):

```bash
gd-tools doctor --fix
```

- Fixes only gd-tools-owned state: managed addons under `addons/`
  (coverage/test/editor), `gd-tools.toml`, `gdlintrc`/`gdformatrc`, and the
  `.gd-tools/` directory.
- Existing files are never overwritten, and fixes are idempotent --
  running `--fix` twice changes nothing the second time.
- Godot itself, your `.gd` scripts, `project.godot`, and other user files
  are never modified; problems there are reported back as remaining issues.

Under root `--json` the payload gains `fix`, `fixed`, `fixed_checks`,
`remaining`, `remaining_checks`, and `errors` fields describing what was
done and what is left.

### 3.4 gd-tools test

Run GDScript tests using the bundled native runtime. Suites must extend
`GdToolsTest`; `GutTest` suites are rejected with exit 2 and migration
guidance -- the GUT compatibility bridge was removed in v0.6.0 (run
`gd-tools migrate` or see the [migration guide](./gut-migration.md)).

**Usage:**

```bash
gd-tools test [PATHS]... [OPTIONS]
```

**Arguments:**

| Argument | Required | Default | Description |
|---|---|---|---|
| `paths` | no | Config `[test].test_dirs` | One or more test files or directories to scan. File paths are selected exactly; directories are scanned recursively. |
| `--runtime` | choice | Config `[test].runtime` (`native`) | Select the test runtime (default: native). `gut` was removed in v0.6.0 and is rejected with exit 2. |

**Flags:**

| Flag | Type | Default | Description |
|---|---|---|---|
| `--coverage` | flag | `false` | Generate a coverage report during the test run. |
| `--min` | integer | None | Minimum coverage percentage threshold. Fails if coverage is below this value. Requires `--coverage`; pass both together. |
| `--min-branch` | integer | None | Minimum branch coverage threshold. Fails (exit 1) if branch coverage is below this value. Requires `--coverage`; ternary arms and boolean-operator/assert arms (`and_right`/`and_short`, `or_*`, `assert_true`/`assert_false`) are measured independently, so an uncovered arm fails this gate. Projects with zero branch points are exempt (pass with a note). |
| `--suite` | string | None | Run only the specified test suite. |
| `--test` | string | None | Run only the specified test. |
| `--tag` | string, repeatable | Config `[test].tags` | Run native suites matching a class-level tag. |
| `--test-timeout` | number | Config `[test].timeout_seconds` | Per-test timeout in seconds for native tests. |
| `--parallel` | integer | Config `[test].parallel` | Cap concurrent Godot worker processes at N (1-32). Compatible headless suites are batched by default; without this flag the worker count is `min(cpu_count, ceil(suites / 12))` (floor 1). Bare `--parallel` defaults to 4 workers — note it overrides a configured value even if that value is higher. `--parallel 1` runs one worker that may still batch suites. |
| `--isolate` | choice `suite` | None | Run every suite in its own Godot worker process (`--isolate=suite`), disabling default batching of compatible headless suites. Suites declaring `const ISOLATED = true` (or any non-`false` value) and integration suites are always isolated regardless of this flag. Other values exit 2. |
| `--durations` | integer | Config `[test].durations` | Report the N slowest tests after the run in a "Slowest Tests" table (pass, fail, and skip rows, sorted slowest-first). Bare `--durations` defaults to 10; `--durations 0` lists every executed test. Omit to disable. |
| `--junit-xml` | string | None | Path to write a JUnit XML report. |
| `--no-exit-code` | flag | `false` | Do not exit with non-zero on test failure. |
| `--timeout` | integer | None | Godot import and per-suite process timeout in seconds. |
| `--show-uncovered` | flag | `false` | Show uncovered lines and branches as Rich panels when coverage is below 100%. Requires `--coverage`; pass both together. |
| `--no-cache` | flag | `false` | Bypass test-stage caches: ignore the import and integration preflight caches, force coverage plan regeneration, and rebuild cached instrumented source instead of serving the coverage instrumentation cache. |
| `--changed` | flag | `false` | Run the suites transitively selected from git-changed files by a static GDScript/scene/resource dependency graph (working tree vs `HEAD`; the `foo.gd` → `test_foo.gd` / `foo_test.gd` stem is a fallback edge). `project.godot`/`gd-tools.toml` select all suites, non-runtime files are ignored, and a genuinely unmapped runtime file falls back to the full suite with a notice. An empty change set exits 0 without launching Godot. |
| `--base` | string | None | With `--changed`: diff committed changes from `merge-base(<ref>, HEAD)` instead of the working tree (the form for pull-request CI). Requires `--changed`; incompatible with `--watch` (exit 2). |
| `--exitfirst`, `-x` | flag | `false` | Stop dispatching new suites after the first failing suite (test failure or infrastructure error). In-flight suites finish; unstarted suites are reported as skipped and summarized in a `Stopped early: fail-fast after suite <id> (K of M suites skipped)` line. Composes with `--parallel` (pool drains), `--coverage` (partial report), and `--watch` (gate resets per re-run). |
| `--shard` | string `K/N` | None | Run only suite shard `K` of `N` for CI matrix splitting: suite *i* of the deterministic plan order belongs to shard `(i mod N) + 1`. Applied after `--changed`, before `--parallel`. `--shard 1/1` is valid; malformed values exit 2. Incompatible with `--watch` (exit 2). |
| `--random-order` / `--no-random-order` | flag | Config `[test].random_order` | Shuffle the execution order of the selected suites and of the test methods within each suite. Off unless `[test] random_order` enables it or a seed is configured; `--no-random-order` restores the discovery order for one run. |
| `--seed` | integer `>= 0` | Config `[test].seed` | Pin the shuffle seed; passing it implies `--random-order`. Omit to generate a fresh seed per run. Replay a reported seed to reproduce its order. Negative values exit 2. A bare `--seed` without a value is a usage error (exit 2). |
| `--strict-orphans` / `--no-strict-orphans` | flag | Config `[test].strict_orphans` | Fail tests that leak orphan nodes instead of only warning (leak counts always land in diagnostics; strict mode turns them into test failures, exit 1). `--no-strict-orphans` restores warn-only behavior for one invocation when the config enables strict mode. |
| `--snapshot-check` | flag | Config `[test].snapshot_check`, or `CI=true` | Fail missing snapshots instead of writing them on first sight. Mutually exclusive with `--snapshot-update` (exit 2 when both are given); `--snapshot-update` still wins over the config key and the implicit CI default. |
| `--compact` | flag | `false` | Print one concise `suite.test: message` line per failure instead of the Rich table, per-test diagnostics, and Godot stdout/stderr dump. See [Compact output for agents](#compact-output-for-agents). |

**Examples:**

```bash
# Run all tests
gd-tools test

# Run a native suite and write JUnit XML
gd-tools test --suite NativeFixtureSuite --junit-xml .gd-tools/native.xml

# Run tests with coverage
gd-tools test --coverage

# Run tests with coverage and enforce an 80% threshold
gd-tools test --coverage --min 80

# Show uncovered lines and branches when coverage is below 100%
gd-tools test --coverage --show-uncovered

# Force plan regeneration, bypassing the cache
gd-tools test --coverage --no-cache

# Run a specific test suite
gd-tools test --suite PlayerTests

# Run a specific test and write JUnit XML
gd-tools test --test test_movement --junit-xml report.xml

# Run native suites with a class tag and a one-second per-test limit
gd-tools test --tag smoke --test-timeout 1.0

# Run tests without exit code (useful in CI pre-steps)
gd-tools test --no-exit-code

# Run tests from a specific directory (overrides config test_dirs)
gd-tools test tests/unit

# Run tests from multiple directories
gd-tools test tests/unit tests/integration

# Run only suites mapped from git-changed files (working tree vs HEAD)
gd-tools test --changed

# PR/CI: run suites mapped from committed changes since branching from main
gd-tools test --changed --base main

# Changed-file selection composes with the other flags
gd-tools test --changed --parallel 4 --coverage --min 80

# Fail fast: stop dispatching new suites after the first failing suite
gd-tools test --exitfirst --parallel 4

# CI sharding: run suite shard 2 of 4 (assignment is deterministic round-robin)
gd-tools test --shard 2/4 --parallel 4 --coverage

# Shuffle suite and test order with a fresh seed (the summary reports it)
gd-tools test --random-order

# Pin the seed to replay a known order (--seed implies --random-order)
gd-tools test --seed 42

# Shuffle inside one CI shard; membership is unchanged, only order differs
gd-tools test --shard 2/4 --random-order --seed 42

# Run one invocation in discovery order despite [test] random_order = true
gd-tools test --no-random-order

# Fail tests that leak orphan nodes instead of only warning about them
gd-tools test --strict-orphans

# Warn-only orphan leaks for one invocation despite [test] strict_orphans = true
gd-tools test --no-strict-orphans

# Run exactly one native test file
gd-tools test tests/unit/test_player.gd

# Fail missing snapshots instead of creating them on first sight
gd-tools test --snapshot-check

# Accept new snapshot output after an intentional change, even in CI
gd-tools test --snapshot-update

# Compact, agent-friendly failure output
gd-tools test --compact
```

#### Compact output for agents

`gd-tools test --compact` replaces the Rich results table and the verbose
per-test diagnostic / Godot stdout / stderr dump with a one-line count and
one line per failing test:

```text
Tests: 4 total, 3 passed, 1 failed, 0 skipped, 0.42s
PlayerTests.test_move (res://player.gd:12): Expected 5 but got 3
1 failed, 3 passed, 0 skipped
```

The location is included when the runner diagnostics carry a file/line;
long messages are capped at 120 characters and a multi-line message keeps
at most three lines (200 characters) as a ` | `-joined snippet. The same
compact failures appear in `data.failures` under `--json`, with keys
`suite`, `test`, optional `location`, `message`, and optional `snippet`.
Without `--compact`, default terminal output is unchanged.

**Changed-file selection (`--changed`):**

`--changed` resolves affected suites through a static GDScript/scene/resource
dependency graph: editing a helper, `.tscn`, or `.tres` selects every
transitively dependent suite, with the `foo.gd` → `test_foo.gd` /
`foo_test.gd` naming stem kept as a fallback edge. A `project.godot` or
`gd-tools.toml` edit is a global config change that runs all suites;
non-runtime files are ignored with one concise notice (a non-runtime-only
change set is a clean no-op); a genuinely unmapped runtime file falls back to
the full suite with an explicit notice. `--base <ref>` still diffs from
`merge-base(<ref>, HEAD)` and is unaffected by the graph. The summary reports
the selected count, and `--verbose` prints each changed file's actual
graph/stem impacts.

**Watch mode (`--watch`):**

`gd-tools test --watch` runs the full suite once, then re-runs the
dependency-graph selected suites when a watched file changes. The scope covers
`.gd`, `.tscn`, `.tres`, and root `project.godot`; atomic editor saves that
rename a temp file onto a watched path (`moved`) also trigger a run. Multi-file
batches are resolved through the graph instead of falling back to all suites;
global config changes run all suites and non-runtime changes are ignored. An
unmapped runtime file still falls back to the full suite with a notice.
Coverage settings, including `--min-branch`, are preserved on every re-run.

Hotkeys are available only on an interactive TTY: `a` runs all suites, `f`
re-runs the last failed suites (a hint is printed when there were none),
`r`/Enter re-runs the last selection, and `q` quits cleanly. Under `CI=true`
or a non-TTY stdin the key loop is bypassed entirely and no keys are polled;
the CLI rejects `--watch` with `CI=true` (exit 2) because watch is a dev-loop
concern. While idle, `Ctrl+C` also exits 0.

**Native runtime notes:**

- Native suites extend `GdToolsTest` and expose no-argument `test_*` methods.
- Python batches compatible headless suites by default into deterministic
  discovery-order batches of up to 12 suites per headless Godot worker
  process, retains suite-scoped state for each suite inside the batch, and
  creates a fresh test instance for each test. Without `--parallel` the worker
  count is `min(cpu_count, ceil(suites / 12))` (floor 1); `--parallel N` caps
  it at `min(cpu_count, N, suites)`. `--isolate=suite` or a suite declaration
  `const ISOLATED = true` runs a suite in its own process (only suites with no
  declaration or `ISOLATED = false` are batch-eligible).
- `before_all`, `before_each`, `after_each`, and `after_all` failures appear
  in the native result and affect the run status; cleanup hooks are attempted
  after test timeouts.
- Native runs write structured result JSON under the run's artifact directory
  (`.gd-tools/artifacts/<run_id>/native/`, indexed by
  `.gd-tools/artifacts/<run_id>/artifacts.json`) and the requested JUnit XML;
  `--coverage` adds plan-v1 data and a merged report.
- Results include timestamps, assertion diagnostics, and Godot engine
  errors/warnings. Engine errors are infrastructure failures (exit `2`),
  except errors matched by `expect_push_error()` (see below), which are
  demoted to warnings. A script error that aborts a test body mid-run (for
  example a call to a nonexistent method) is reported as `error` for that
  test rather than a false `passed`.
- Every test is checked for orphan-node leaks after teardown: nodes created
  during the test but neither added to the tree nor freed (directly or via
  `auto_free`) are counted into the test's `orphan_nodes_leaked` diagnostic
  with a `Test <suite>/<test> leaked N orphan node(s)` warning. By default
  leaks only warn; `[test].strict_orphans = true` or `--strict-orphans`
  fails the leaking test instead (see "Orphan leak detection" below).
- Async tests may await process frames, physics frames, timers, and signals.
  The default per-test timeout is `5.0` seconds (`[test].timeout_seconds`);
  `--test-timeout` overrides it for one invocation, while `--timeout` limits
  Godot import and suite processes. Failed or timed-out tests are retried
  according to `[test].retries`.
- A test that passes only after a retry is reported as **flaky** in the
  run summary: a "Flaky tests (N)" panel lists the suite, the test name,
  "passed on attempt N", and the first failed attempt's message (collapsed
  to one line, truncated at 120 characters). The panel is omitted when no
  test was flaky and suppressed under `--quiet`; flakiness never changes
  the exit code. Flakiness is also visible to machines: each flaky JUnit
  `<testcase>` carries `<properties>` with `flaky=true` and `attempts=N`
  (non-flaky cases are untouched), and `artifacts.json` records a top-level
  `flaky` list (`[{suite, name, attempts}]` in run order) plus a per-suite
  `flaky_tests` list (`[{name, attempts}]`). Both keys are absent when
  nothing was flaky, and both are emitted even under `--quiet`.
- Class-level tags can be configured with `[test].tags` or selected with
  repeatable `--tag` options. Explicit file paths are never broadened to
  sibling suites.
- If discovery finds a suite extending `GutTest`, it fails with exit 2 and
  migration guidance (the compatibility bridge was removed in v0.6.0); if no
  suites are found, the error explains that suites must extend `GdToolsTest`.
- Batched execution by default: compatible headless suites share a Godot
  worker process in batches of up to 12, while `--parallel N` or
  `[test].parallel` caps concurrent workers at N. Integration suites are
  always isolated (one process per suite), and a failure, timeout, or crash in
  a batch retries each affected suite once in its own isolated process.
  Results, JUnit XML, and merged coverage are identical to a sequential run; a
  failed, timed-out, or crashed suite never cancels its neighbors. Ctrl+C (or
  SIGTERM) kills every in-flight process tree and marks the artifact index
  `incomplete` (exit `130`).
- The runtime provides an editor UI through the gd-tools editor plugin
  (see [Editor Plugin](#7-editor-plugin)).

**Random test order (`--random-order`, `--seed`):**

`--random-order` shuffles the execution order of the selected suites, and of
the test methods within each suite, to expose tests that depend on a
neighbour's side effects. The order is a pure function of the seed and the
selected suite/test set: the same seed over the same selection always
produces the same order, so a failure found by shuffling can be handed to
someone else to reproduce.

```bash
# Shuffle with a fresh seed; the run summary reports the seed it used
gd-tools test --random-order

# Pin the seed (this also implies --random-order) and replay it later
gd-tools test --seed 42
gd-tools test --seed 42          # identical execution order
```

A seeded run prints the seed after the summary:

```
Random order: seed 42 (replay with --seed 42)
```

Reuse that number to reproduce the order. This line is exempt from `--quiet`:
quiet mode trims commentary, but a shuffled failure cannot be reproduced
without its seed, so the one line that makes it replayable always renders.
`--verbose` additionally lists the resolved order suite-by-suite, each with
its method order, before the run starts. The seed is also recorded in
`.gd-tools/artifacts/<run_id>/artifacts.json` as a top-level `seed` key, so a
CI run can be replayed from its artifacts without scraping the log; the key
is absent when randomization is off, leaving the index shape unchanged.

Persistence and precedence: `random_order = true` and/or `seed = 42` under
`[test]` turn shuffling on for every run — a configured seed alone is enough,
you do not need both. `--seed` overrides the configured seed for one
invocation, and the paired `--random-order` / `--no-random-order` overrides the
configured `random_order` in either direction: `--no-random-order` restores the
discovery order for one run without editing `gd-tools.toml`. An explicit
disable beats a `--seed` on the same command line.

Composition contracts:

- `--shard K/N` membership is computed from the deterministic plan order
  *before* shuffling, so `--random-order` changes only the order of execution
  within each shard. Two matrix jobs using different seeds still cover the
  full suite set exactly once.
- Selection flags (`--suite`, `--test`, `--tag`, `--changed`) bound the suite
  set first; shuffling applies to the narrowed set only.
- `--parallel N` dispatches suites in the shuffled order and does not change
  results, JUnit XML, or coverage.
- `--exitfirst` still stops at the first failing suite, whichever suite the
  shuffle happens to run first.
- `--coverage` reports the same numbers as an unrandomized run; ordering does
  not affect what is measured.
- `--watch` resolves **one** seed for the whole session and reuses it for
  every re-run, so successive re-runs stay comparable; an explicit `--seed`
  pins it, and the seed line repeats on each re-run.
- Interrupting a run keeps the seed in the incomplete artifact index, so a
  partial run is still replayable from `.gd-tools/artifacts/`.

Replay is reproducible for a given Python version. The order is drawn by
`random.Random`, and CPython may change its shuffle algorithm between
releases, so a seed does not guarantee the same permutation across Python
versions — the same *set* of tests is always run, but the order may differ.
Record the interpreter version alongside the seed when a failure has to be
reproduced much later.

**Parameterized tests:**

Test methods may take parameters. Declare the value sets once in
`before_all`, and the runner expands one case per value set:

```gdscript
extends GdToolsTest

func before_all() -> void:
    parameterize(["value", "label"], [[1, "admin"], [2, "user"]])

func test_ranked(value: int, label: String) -> void:
    assert_true(value > 0)
    assert_true(label != "")
```

This runs `test_ranked[1-admin]` and `test_ranked[2-user]` as separate
first-class tests: each case gets its own hooks, timeout, retry accounting,
and result entry. Cases are named with pytest-style suffixes --- a single
value renders as its string form, multiple values are hyphen-joined, and
values without a stable string form fall back to the case index.

The GUT legacy convention also works: call `use_parameters(values)` inside
the test body (an array of values, or a dictionary whose entries each
become one case):

```gdscript
func test_item() -> void:
    var item = use_parameters(["alpha", "beta"])
    assert_eq(item, "alpha")
```

Select one case with `--test "test_ranked[2-user]"`; a bare method name
matches every case of that method.

**Suite-level skip:**

`skip_test("reason")` called in `before_all` skips the whole suite: every
test --- and every expanded case --- is reported `skipped` with the reason,
no test body or hook runs, and the suite passes with zero failures. Calling
`skip_test()` inside a test method skips only that test, as before.

**Type-aware assertions:**

Godot built-in values are formatted with their type and components in
failure messages instead of a raw `str()` dump. `assert_almost_eq` and
`assert_almost_ne` accept `Vector2/3/4`, `Color`, `Quaternion`, `Basis`,
`Transform2D/3D`, `Rect2`, `AABB`, and `Plane` with a tolerance. Additional
assertions cover type and membership checks (`assert_is_instance_of`,
`assert_typeof`, `assert_not_in` / `assert_does_not_have`,
`assert_not_has_method`, `assert_has_signal`, `PackedVector4Array`
membership), emptiness (`assert_empty` / `assert_not_empty`), object
lifetime (`assert_freed`), and strings (`assert_string_contains`,
`assert_match`). Assertions on null or freed objects fail cleanly with a
test failure instead of an exit-2 script error. `assert_is` keeps its
reference-identity semantics for backward compatibility.

**Mocking and stubbing:**

`GdToolsTest` ships a GUT-compatible test-double facility so suites can
isolate collaborators. Doubles exist only in memory: they are runtime-
generated subclasses of the target script and never appear on disk, in
coverage plans, or in coverage reports.

- `double(script)` returns a fresh double of a script (preloaded `Script`
  or a `res://` path). Unstubbed methods return `null` for untyped returns
  or the type's zero value for typed returns, and never run the real
  implementation.
- `partial_double(script)` behaves like the real script; only stubbed
  methods are overridden.
- `stub(double, "method", [args...])` returns a chainable spec:
  `.to_return(value)` replaces the response, `.to_return_seq([values])`
  answers with the values in registration order and repeats the final
  value once exhausted, `.to_call_super()` invokes the parent
  implementation, and `.to_fail(message)` records a test failure with the
  given message at call time (the call still yields the return type's
  zero value, so the code under test keeps executing). Argument matching
  supports exact values, the
  `"any"` wildcard per argument, and a no-args default fallback; a more
  specific match wins, and the last registered stub wins within a tier.
- Call assertions: `assert_called`, `assert_not_called`,
  `assert_call_count(double, "method", n)`, and
  `assert_call_arguments(double, "method", [args], call_index)` (index `0`
  is the first recorded call, `-1` the most recent; `"any"` elements are
  per-argument wildcards). `assert_call_order(double, ["a", "b"])`
  verifies relative order as a subsequence: every listed method must
  appear in the recorded order, and calls to unlisted methods are
  ignored.
- Property-value assertions: `assert_property_is(target, "prop", expected)`
  reads the current value via `get()` and works on any Object -- real
  instances and doubles alike. GDScript has no property-access
  interception for declared members, so property checks assert values
  rather than access events.
- Rich failure diagnostics: spy failures name the method or property,
  show expected versus actual values with per-argument diffs, and list
  recorded calls (bounded) so the mismatch is visible without a debugger.
- Fail-fast validation: stubbing a method the target does not have, or
  doubling a non-script value, fails the test immediately with a diagnostic
  naming the method and the target.
- Doubles and stubs are per-test: every test gets fresh instances, so no
  state leaks between tests.
- Inner (in-memory) scripts, native `ClassDB` types, and `PackedScene`
  scripts can be doubled, doubling a script with required `_init(...)`
  arguments takes an argument array, and `@...` synthetic methods never
  leak into generated subclasses. Overridden methods are deduplicated.
- `void` super calls are awaited so coroutine parents finish before the
  double returns; `TYPE_SIGNAL` defaults and typed `Array` / `Dictionary`
  parameters are handled without script errors.
- `spy(instance)` wraps an existing object and records forwarded calls.
  `double()` and `partial_double()` automatically register `Node` doubles
  for teardown, including a real `Node` instantiated to back a partial double.
  Recorded call arguments are deep-copied at call time, so later mutation
  of the originals cannot change an assertion's view of the call.
- `stub(...).to_call(callable)` delegates to a custom implementation and
  `.to_do_nothing()` explicitly suppresses it; `assert_called` can also
  check the expected arguments, not just that the call happened.

```gdscript
extends GdToolsTest

const SUBJECT := preload("res://scripts/inventory.gd")

func test_removing_items_reports_remaining() -> void:
    var inventory = double(SUBJECT)
    stub(inventory, "count").to_return(3)
    inventory.remove("sword")

    assert_call_count(inventory, "remove", 1)
    assert_call_arguments(inventory, "remove", ["sword"])
    assert_eq(inventory.count(), 3)


func test_first_two_reads_come_from_the_sequence() -> void:
    var inventory = double(SUBJECT)
    # The last value repeats once the sequence runs out.
    stub(inventory, "count").to_return_seq([3, 2])
    assert_eq(inventory.count(), 3)
    assert_eq(inventory.count(), 2)
    assert_eq(inventory.count(), 2)


func test_calls_happened_in_the_expected_order() -> void:
    var inventory = partial_double(SUBJECT)
    inventory.remove("sword")
    inventory.add("shield")

    # Subsequence check: other calls in between are ignored.
    assert_call_order(inventory, ["remove", "add"])


func test_state_matches_after_the_call() -> void:
    # Property-value assertions work on doubles and real objects alike.
    var inventory = partial_double(SUBJECT)
    inventory.add("gem")
    assert_property_is(inventory, "items", ["gem"])
```

**Signal assertions:**

`watch_signals(obj)` starts recording every emission of every declared
signal on any Object - Nodes, RefCounteds, and doubles alike. Assertions
read the recording; the watch auto-resets between tests.

- `watch_signals(obj)` must be called before the emissions you want to
  assert on; asserting against an unwatched object fails the test with
  guidance pointing at `watch_signals`.
- `assert_signal_emitted(obj, "signal")` and
  `assert_signal_not_emitted(obj, "signal")` assert on any emission count
  other than the stated one.
- `assert_signal_emit_count(obj, "signal", n)` asserts the exact count.
- `assert_signal_emitted_with_args(obj, "signal", [args])` passes when any
  recorded emission matches element-wise; `"any"` is a per-element
  wildcard. Diagnostics list every captured emission.
- `await assert_signal_emitted_after(sig, timeout_seconds := 5.0)` awaits
  the emission and fails with a timeout diagnostic if it does not arrive.

```gdscript
extends GdToolsTest

signal health_changed(new_value)

func test_health_change_is_reported() -> void:
    watch_signals(self)
    health_changed.emit(2)
    assert_signal_emitted(self, "health_changed")
    assert_signal_emitted_with_args(self, "health_changed", [2])

func test_health_change_arrives_within_budget() -> void:
    _heal_after(2)
    await assert_signal_emitted_after(health_changed, 5.0)

func _heal_after(frames: int) -> void:
    for index in frames:
        await get_tree().process_frame
    health_changed.emit(2)
```

**Expected engine errors (`expect_push_error`):**

Some code under test is *supposed* to call `push_error()`. Without a way to
declare that, the expected error escalates the whole run to exit `2`.
`expect_push_error(pattern)` queues an expectation before the error is
emitted; matched errors are demoted out of the run's engine errors (they
still appear in the engine warnings), so the test passes.

- `expect_push_error("bad")` matches the next emitted error whose message
  contains `"bad"` (substring match, scanned in registration order). Queue
  one expectation per expected error: matching is count-aware, so two
  identical errors need two expectations.
- `expect_push_error("")` matches any single error.
- `get_captured_push_errors()` returns every error captured so far in the
  test, in emission order -- matched or not -- for exact assertions.
- An expectation that never occurs fails the test at teardown
  (`Expected N push_error(s) that never occurred`) with exit `1`.
- Errors beyond the matched expectations are not swallowed: they stay
  engine errors and escalate the run to exit `2`, exactly like an
  unexpected `push_error()` with no expectation at all.
- Script errors aborting the test body are never swallowed either: the
  test reports `error` (and the run exits `2`) even if an expectation is
  still pending, alongside the unmet-expectation failure.

```gdscript
extends GdToolsTest

func test_invalid_input_is_rejected() -> void:
    expect_push_error("bad input")
    validate_input("bad input!")
    assert_eq(get_captured_push_errors(), ["bad input: rejected"])
```

**Snapshot assertions:**

`assert_snapshot(value, name := "")` compares the rendered value against a
stored snapshot file under `.gd-tools/snapshots/`. By default the first
sighting writes the snapshot and the test passes; later runs compare and fail
with a unified diff when the rendered output differs from the stored file.
In check mode a missing snapshot is a failure and no file is created.

- `name` is optional; without it snapshots are auto-named `<test>_1`,
  `<test>_2`, ... in call order, so one test can take several snapshots.
- Serialization is deterministic and type-stable: dictionary keys are sorted
  with a `typeof` tie-break, script-object properties are dumped recursively,
  Nodes render as an indented tree with paths and class names, and cycles
  render as `<ref>` markers instead of recursing. Godot built-ins are fully
  rendered — `StringName`, `NodePath`, `Vector*`, `Rect2*`, `AABB`, `Plane`,
  `Basis`, `Quaternion`, `Transform*`, `Projection`, `Color`, `RID`,
  `Callable`, `Signal`, and all ten `Packed*Array` types — and carriage
  returns are escaped.
- Snapshot files carry a `# gd-tools snapshot v1` header naming the format
  version, suite, test, and snapshot name -- commit them and review changes
  like any other test expectation.
- `gd-tools test --snapshot-update` rewrites mismatched snapshots with the
  freshly rendered output instead of failing their tests. Use it to accept
  intentional changes; it is CI-safe and never prompts. It overrides both
  `[test].snapshot_check` and the implicit `CI=true` check mode; passing it
  together with `--snapshot-check` is an error (exit 2).
- `gd-tools test --snapshot-check` (or `[test] snapshot_check = true`) makes
  missing snapshots fail instead of being written. `CI=true` enables check
  mode automatically, so a first sighting in CI fails rather than silently
  creating a snapshot; commit snapshots before running CI.
- The run summary prints snapshot counts (written / updated / matched /
  failed) and lists obsolete snapshots -- stored files whose owning test no
  longer ran. Filtered runs (`--test`, `--tag`, `--changed`) suppress this
  list because snapshots of tests the filter skipped are not stale. Prune
  obsolete files with `gd-tools clean --snapshots`.

```gdscript
extends GdToolsTest

const HUD := preload("res://scripts/hud.gd")

func test_hud_renders_expected_layout() -> void:
    var hud := HUD.new()
    assert_snapshot(hud.build_layout(), "layout")
```

**Scene and resource integration:**

Suites may declare scenes and named resources with a class-level
`INTEGRATION` constant. `gd-tools` reads the declaration through Godot
metadata before any suite is constructed, then runs one process per suite
using the merged metadata:

```gdscript
class_name PlayerSceneSuite

extends GdToolsTest

const INTEGRATION := {
    "scene": "res://scenes/player.tscn",
    "resources": {"balance": "res://data/balance.tres"},
    "mode": "headless",
    "tests": {
        "test_damage_flash": {"scene": "res://scenes/player_hit.tscn"},
        "test_stats_only": {"scene": null, "resources": {"stats": "res://data/stats.tres"}},
    },
}


func test_default_scene_loads() -> void:
    var context := get_test_context()
    var player := context.find_node("Player")
    assert_not_null(player, "Player node missing")
    assert_eq(context.get_integration()["scene"], "res://scenes/player.tscn")


func test_damage_flash() -> void:
    var context := get_test_context()
    assert_not_null(context.find_node("HitFlash"), "HitFlash node missing")


func test_stats_only() -> void:
    var context := get_test_context()
    assert_null(context.get_scene_root(), "this test declares no scene")
    assert_eq(context.get_resource("stats").level, 3)
```

Declaration rules:

- All paths are `res://` paths that must resolve at load time; a missing
  scene or resource is a configuration error and exits `2`.
- `mode` is `headless` (default) or `windowed` and is a suite-level setting
  because one process represents one suite. A `mode` inside a `tests` entry
  is rejected.
- Test entries override suite defaults field by field. Omitted fields are
  inherited, resource maps merge by logical name, and `null` removes an
  inherited scene or resource.
- Unknown fields, invalid modes, and overrides for methods that are not
  `test_*` methods are reported with the suite path and the expected shape.

**Orphan leak detection and `auto_free` helpers:**

A node created during a test but neither added to the scene tree nor freed
is an *orphan*. The runner snapshots the engine orphan counter before each
test body and compares it after teardown; any growth is a leak, recorded
in the test's `orphan_nodes_leaked` diagnostic with a
`Test <suite>/<test> leaked N orphan node(s)` warning. Leaks warn by
default; `[test].strict_orphans = true` (or `--strict-orphans`) turns a
leak into a test failure named `assert_no_new_orphans` (actual = leaked
count, expected = `0`), so CI can gate on nodes a test forgot to free.
`--no-strict-orphans` restores warn-only behavior for one invocation.

Writing leak-free tests is mostly a matter of registering what you create:

- `auto_free(obj)` (alias `autofree(obj)`) returns `obj` and frees it in
  teardown. Works for out-of-tree nodes and whole pending subtrees: a
  registered subtree does not count as orphaned while it is pending.
  Teardown frees registrations in reverse registration order (LIFO), and
  skips targets that are already freed, queued for deletion, `null`, or
  `RefCounted` (which release themselves). Passing `null` is a no-op.
- `add_child_auto_free(node, legible_unique_name := false)` (alias
  `add_child_autofree`) adds `node` as a child of the test instance,
  registers it for teardown, and returns it. With
  `legible_unique_name = true`, Godot keeps the readable name unique
  instead of mangling it.
- `assert_no_new_orphans(message := "")` fails immediately when nodes
  leaked since the test started, recording the leaked count as `actual`
  (`0` expected) with your message prefixed. Created for mid-test checks
  where the exact creation point matters.
- `get_orphan_node_count()` returns the raw engine orphan counter, for
  tests that assert on the count directly.

```gdscript
extends GdToolsTest

func test_enemy_spawner_builds_wave() -> void:
    var spawner: EnemySpawner = auto_free(EnemySpawner.new())
    var enemy := add_child_auto_free(spawner.build_enemy())
    assert_not_null(enemy, "spawner should produce an enemy")
    assert_no_new_orphans("wave setup must not leak nodes")
```

Nothing here changes teardown ownership of the scene tree itself:
integration contexts are still freed by the runner, and nodes you add to
*those* are the context's responsibility, not the orphan counter's.

**Test context API** (`get_test_context()` returns a `GdToolsTestContext`):

| Member | Behavior |
| --- | --- |
| `get_scene_root()` | Root node of the loaded primary scene, or `null` |
| `find_node("Panel/Icon")` | Relative node lookup; records a structured `integration_node` failure when missing |
| `find_nodes("Item*")` | Recursive lookup of nodes whose name contains the text; a trailing `*` is accepted so `Item*` reads as a prefix. Records `integration_node_pattern` when nothing matches |
| `get_resource("balance")` | Named resource lookup; records `integration_resource` on failure |
| `get_integration()` | Effective scene and resources for the current test. `mode` is suite-level and is not part of the per-test metadata |
| `wait_for_signal(sig, timeout)` | Bounded signal wait returning `false` on timeout and recording `integration_signal` |
| `capture_screenshot(path)` | Atomically writes a PNG of the viewport to an absolute path; returns `{"ok", "path", "message"}` |

Failure kinds recorded by the context: `integration_scene` (no primary scene
for this test), `integration_node` (missing or invalid node path),
`integration_node_pattern` (empty, invalid, or unmatched pattern),
`integration_resource` (missing or non-`Resource` value), `integration_signal`
(signal wait timed out), and `integration_context` (no active test for a
context-level operation).

Only no-argument `test_*` methods are discovered and run, so a method declared
as `func test_x(value: int = 1)` is not a runnable test; an `INTEGRATION` entry
targeting it is reported as an unknown test rather than silently accepted.

Integration behavior:

- Resources are loaded by logical name and are never assigned to nodes
  automatically; assign them explicitly in the test.
- The test context is available in `before_each`, the test, and
  `after_each`, so lifecycle hooks can inspect the live scene.
- Each attempt builds a fresh scene, context, and resource set, so retries
  never observe state from a previous attempt, including a resource that a
  previous attempt mutated and kept a reference to.
- Project autoloads behave exactly as they do in production and are never
  replaced by test-only autoloads.
- Order per attempt: metadata validation, resource loading, scene
  instantiation, `before_each`, test, `after_each`, failure evidence, teardown.

**Windowed suites and failure artifacts:**

Declare `"mode": "windowed"` to run a suite with a real display. A windowed
suite requires a display; when the renderer is headless the run fails with
exit `2` and no silent fallback occurs. Failed, timed-out, and errored tests
in a windowed suite capture a screenshot after `after_each` and before
teardown, and the path is reported in the test diagnostics and JUnit XML.
Each failing test writes its own capture, so several failures in one suite
are all retained. A capture that cannot be written turns the attempt into an
infrastructure error, and the original failure message is preserved alongside
the capture error.

Every run publishes its artifacts under `.gd-tools/artifacts/<run_id>/`:

```
.gd-tools/artifacts/<run_id>/
├── .gdtools-run            # written at run start, so a crashed run stays prunable
├── artifacts.json          # machine-readable index of the run
├── preflight/              # manifest, result, and log
└── native/                 # per-suite manifest, result, events, log, screenshots
```

The index is printed at the end of the run and recorded as an
`artifact_index` property on the JUnit `<testsuite>`. It lists only the
artifacts that were actually written, and `screenshots` lists the realized
captures for a suite. When tests were flaky, the index also carries a
top-level `flaky` list (`[{suite, name, attempts}]` in run order) and each
flaky suite's entry carries `flaky_tests` (`[{name, attempts}]`); both keys
are absent when nothing was flaky. The matching signal in JUnit XML is a
`<properties>` block with `flaky=true` and `attempts=N` on each flaky
`<testcase>`.

Only the latest run is retained. Older run directories are pruned once the new
index is published, and a directory counts as a run only when it is named the
way this tool names them: it contains `.gdtools-run`, created at the start of
every run, or `artifacts.json`, the published index. `artifacts.json` still
counts so that runs from gd-tools 0.4.x and earlier are pruned rather than
accumulating forever. Retention matches on the name, so avoid placing your own
directory there if it would contain either file.

Everything else under the artifact root is left alone: plain files, symlinks,
and any other directory, including one that happens to contain `native/` or
`preflight/` subdirectories of its own.

**Test Caching and Coverage Hot Paths:**

Repeat test runs reuse four independent, fail-open caches (hit/miss reasons
are logged when `--verbose` is active):

- **Import freshness** (`.gd-tools/native/import-cache/`): `state.json` plus a
  `stat-index.json` fast-stat index keyed by `(mtime_ns, size)` with a
  SHA-256 fallback. `.gd` files are hashed through their declaration
  projection (`class_name`, `extends`, `@icon`, `tool`/`@tool`), so body or
  comment edits do not force a `godot --headless --import`; declaration or
  resource edits do. Freshness is recorded only after a successful import.
- **Integration preflight** (`.gd-tools/native/preflight-cache/`): skipped
  when discovered suites, test-file contents, `project.godot`, Godot version,
  and bundled addon scripts are unchanged.
- **Coverage plan** (`.gd-tools/coverage/plan.json` + `plan.meta.json`):
  with `--coverage`, skips AST plan generation when source hashes are
  unchanged.
- **Coverage instrumentation** (`plan.instrumented.json` beside `plan.json`):
  caches the instrumented source and per-file metadata (plan digest, addon
  and Godot versions, tracker symbol, file hash/mtime/size); any mismatch or
  partial cache rebuilds it atomically.

Use `--no-cache` to bypass all four test-stage caches (ignore import and
preflight caches, regenerate the plan, and rebuild instrumented source):

```bash
# Bypass test-stage caches (useful after switching branches)
gd-tools test --coverage --no-cache
```

At runtime, coverage collectors store hits in flat `PackedInt64Array` tables
indexed by file and line, and build instrumented source in one linear pass
with precomputed line offsets; the emitted coverage JSON schema (version `1`)
is unchanged. The coverage plan cache lives inside the coverage output, so
`gd-tools clean --coverage` removes it; `gd-tools clean --cache` removes the
native cache/scratch directory (`.gd-tools/native/`) and the lint/format tool
caches under `.gd-tools/cache/`.

**Output Format:**

Test results are rendered as a Rich table with columns for Status, Suite,
and Test name. Passing tests show a green ✓; failing tests show a red ✗
with the failure message printed below (indented, including the suite
name and error message). A summary footer line shows pass/fail counts,
and a `[OK]` success message is displayed when all tests pass.

When `--coverage` is used, an inline coverage summary is printed after
the test results showing line and branch coverage rates with color-coded
threshold status (green if meeting threshold, red if below).

When `--show-uncovered` is passed with `--coverage` and coverage is below
100%, per-file Rich panels are printed after the summary line. Each panel
shows the file path as its title and lists uncovered lines (as ranges) and
uncovered branches (with type annotations like `if`, `else`, `loop`,
`match`). Files with full coverage are omitted.

Example panel output:

```
╭───────────────────────────────────────────╮
│ res://scripts/player.gd                  │
│                                          │
│ Uncovered lines: 15-16, 23               │
│ Uncovered branches: 12 (if), 18 (loop)   │
╰───────────────────────────────────────────╯
```

**Exit Codes:**

| Code | Condition |
|---|---|
| 0 | All tests passed. |
| 1 | One or more tests failed, or coverage threshold not met. |
| 2 | Configuration or environment error. |

### 3.5 gd-tools lint

Lint GDScript files using `gdlint` from the `gdtoolkit` package.

**Usage:**

```bash
gd-tools lint [PATHS]... [OPTIONS]
```

**Arguments:**

| Argument | Required | Default | Description |
|---|---|---|---|
| `paths` | no | project root (or `.` outside a project) | One or more files or directories to lint. Files are deduplicated across paths. |

**Flags:**

| Flag | Type | Default | Description |
|---|---|---|---|
| `--report-format` | choice | `text` | Output format: `text`, `json`, `github-actions`, or `sarif` (SARIF 2.1.0 for code-scanning upload). |
| `--fix` | flag | `false` | Attempt to fix lint issues. Note: `gdlint` is read-only, so this flag prints a warning and has no effect. It also forces a fresh lint, bypassing the cache. |
| `--lint-config` | path | project `gdlintrc` | Path to a gdlint config file. Defaults to the project's `gdlintrc`/`.gdlintrc` (same file `init` generates), so `disable:` lists and rule settings behave exactly like bare `gdlint`. |
| `--jobs`, `-j` | integer `>= 1` | up to 8 | Number of parallel lint workers. One worker is used for a single file. |
| `--no-cache` | flag | `false` | Ignore cached lint results and re-lint every file. |

Lint results are cached per file under `.gd-tools/cache/lint/` and validated
against the file contents, the lint configuration, and tool versions, so
unchanged files are not re-linted. Use `gd-tools clean --cache` to remove the
cache, or `--no-cache` to bypass it for a single run.

**Examples:**

```bash
# Lint the current directory
gd-tools lint

# Lint a specific file
gd-tools lint src/player.gd

# Lint multiple files or directories
gd-tools lint src/player.gd src/enemy.gd scripts/

# Output JSON for CI integration
gd-tools lint --report-format json

# Output SARIF for code-scanning upload (valid SARIF 2.1.0 on stdout)
gd-tools lint --report-format sarif > results.sarif

# Lint a specific directory
gd-tools lint src/scripts/

# Use a specific gdlint config instead of the project's gdlintrc
gd-tools lint --lint-config path/to/gdlintrc

# Lint with four parallel workers
gd-tools lint --jobs 4

# Force a fresh lint of every file
gd-tools lint --no-cache
```

**Output Format (text):**

Issues are rendered as flat, line-based output — one issue per line in
`file:line:col: rule: message  [SEVERITY]` format, sorted by file path
then line number. This format is recognized by editors and IDEs for
click-to-navigate (VS Code, JetBrains, Vim/Emacs, GitHub Actions).

```
src/player.gd:10:1: function-name: Function name BadFunctionName is not valid  [ERROR]
src/enemy.gd:5:3: some-rule: Warning message  [WARN]

1 errors, 1 warnings, 2 files checked
```

- Severity tags `[ERROR]` (red) and `[WARN]` (yellow) are colored when
  output goes to a terminal; piped/redirected output is plain text.
- The summary line is colored red (errors present), yellow (warnings
  only), or the `[OK] No lint issues found.` message is green when clean.
- File paths and rule names of any length appear in full — no truncation.
- Use `--report-format json` for stable, machine-readable output.
- Use `--report-format sarif` to emit a single SARIF 2.1.0 document
  (`$schema`, `version: "2.1.0"`, `runs[0].tool.driver`,
  `runs[0].results`) on stdout for GitHub code-scanning upload. Resource
  URIs are POSIX-normalized with any `res://` prefix stripped, and a
  clean run emits a valid document with `results: []`. Under root
  `--json` the SARIF body moves to stderr and stdout carries only the
  envelope.

**Exit Codes:**

| Code | Condition |
|---|---|
| 0 | No lint errors found. |
| 1 | One or more lint errors found. |
| 2 | Configuration or environment error. |

### 3.6 gd-tools format

Format GDScript files using `gdformat` from the `gdtoolkit` package.

**Usage:**

```bash
gd-tools format [PATHS]... [OPTIONS]
```

**Arguments:**

| Argument | Required | Default | Description |
|---|---|---|---|
| `paths` | no | project root (or `.` outside a project) | One or more files or directories to format. Files are deduplicated across paths. |

**Flags:**

| Flag | Type | Default | Description |
|---|---|---|---|
| `--check` | flag | `false` | Check formatting without modifying files. |
| `--diff` | flag | `false` | Show a diff of changes that would be applied. |
| `--jobs`, `-j` | integer `>= 1` | up to 8 | Number of parallel formatting workers. One worker is used for a single file. |
| `--no-cache` | flag | `false` | Ignore cached clean results and re-check every file. |

The `--check` and `--diff` flags are mutually exclusive. Using both
together results in an error with exit code 2.

Formatting verdicts are cached per file under `.gd-tools/cache/format/`,
keyed by file contents, formatter configuration, and tool versions, so
unchanged clean files are not reformatted. Use `gd-tools clean --cache` to
remove the cache, or `--no-cache` to bypass it for a single run.

**Examples:**

```bash
# Format all .gd files in the current directory
gd-tools format

# Check if files need formatting (exit 1 if any do)
gd-tools format --check

# Show diffs of formatting changes
gd-tools format --diff

# Format a specific file
gd-tools format src/player.gd

# Format multiple files or directories
gd-tools format src/player.gd src/enemy.gd scripts/

# Check with four parallel workers
gd-tools format --check --jobs 4

# Force a fresh format check of every file
gd-tools format --check --no-cache
```

**Output Format:**

In `--check` mode, files needing formatting are listed with their paths
rendered in dim text. When all files are already formatted, a green
`[OK]` success message is displayed.

In `--diff` mode, each file's diff is shown with the file path in dim
text preceding the diff output.

**Exit Codes:**

| Code | Condition |
|---|---|
| 0 | All files are correctly formatted (with `--check`), or formatting completed successfully. |
| 1 | One or more files need formatting (with `--check`), or one or more files could not be parsed, failed safety checks, or could not be read. |
| 2 | Configuration or environment error, or `--check` and `--diff` used together. |

### 3.7 gd-tools coverage

Coverage reporting commands. This group provides subcommands for
generating reports, merging coverage data, and viewing summaries.

#### 3.7.1 coverage report

Generate a coverage report from existing coverage data.

**Usage:**

```bash
gd-tools coverage report [OPTIONS]
```

**Flags:**

| Flag | Type | Default | Description |
|---|---|---|---|
| `--report-format` | choice, repeatable | Config `[coverage].format` | Output format(s) for the report: `text`, `html`, `lcov`, `cobertura`, `json`, or `github-actions`. May be repeated and/or comma-separated (e.g. `--report-format html,lcov` or two `--report-format` flags); values are case-insensitive and duplicates are removed. Invalid or empty values fail fast with a usage error (exit 2). |
| `--output-dir` | string | Config `[coverage].output_dir` | Directory to write the report to. |
| `--html-open` | flag | off | Open the generated HTML report in the default browser. Only applies when `html` is among the requested formats; suppressed when stdout is not a terminal (e.g. in CI), so it is safe to leave in scripts. Open failures never change the exit code. |

> **Note:** `--format` remains as a hidden backwards-compatible alias
> for `--report-format` on this command. It stays single-value, and
> supplying both `--format` and `--report-format` is an error.
> Prefer `--report-format`, which is the canonical flag across all
> `coverage` subcommands (`report`, `run`, `diff`).

**Output files** (in `--output-dir`): `html` → `index.html` (+ per-file
pages); `lcov` → `coverage.info` (one `BRDA` record per branch arm);
`cobertura` → `cobertura.xml` (class filenames have the `res://` prefix
stripped, per-arm `condition-coverage`); `text` → `coverage_report.txt`
(plain text with no ANSI color codes); `json` → `coverage_report.json`
(the raw `coverage.json` data file is left intact); `github-actions` →
`coverage.github-actions.txt`. Lines shared by several tracking points
count once, with the maximum hits across those points, in every format.

Request several formats in one run with a comma-separated value
(`--report-format html,lcov`) or repeated flags
(`--report-format html --report-format lcov`); every requested format is
written to `--output-dir` and its path is printed (`Report written to:`
once per artifact). With `--json`, the payload keeps the single-format
`format`/`output_path` fields (the first requested format) and adds
`formats`/`output_paths` listing every requested format and written
path.

**Examples:**

```bash
# Generate an HTML report (uses config default)
gd-tools coverage report

# Generate an LCOV report
gd-tools coverage report --report-format lcov

# Emit a machine-readable JSON report
gd-tools coverage report --report-format json

# Write report to a custom directory
gd-tools coverage report --report-format html --output-dir reports/coverage

# Generate and open the HTML report in the default browser
gd-tools coverage report --report-format html --html-open

# Generate HTML and LCOV reports in a single run
gd-tools coverage report --report-format html,lcov

# Same, with repeated flags
gd-tools coverage report --report-format html --report-format lcov
```

**Exit Codes:**

| Code | Condition |
|---|---|
| 0 | Report generated successfully. |
| 2 | Configuration or environment error, no coverage data found, an invalid or empty `--report-format` value, or `--format` combined with `--report-format`. |

**HTML report:**

The `html` format produces self-contained pages (all CSS/JS inlined, no
external requests) written to the report output directory — an `index.html`
summary plus one page per measured file:

- **Summary dashboard** — per-file table with statements, line %, branch %,
  and missed line/branch counts, sortable by any column and filterable by
  path substring, plus project totals. Files with no branch points are
  labeled; targets omitted from analysis are listed with their reason and fix.
- **Per-file pages** — the full source of each measured file, with
  lines colored by coverage state and non-tracked lines rendered as
  neutral context lines across the whole file. Every source line carries
  a `#L<n>` anchor, and the uncovered-lines panel links directly to each
  uncovered and partially covered line.
- **Source view toggles** — inline **Full source** / **Tracked only** /
  **Uncovered / partial** toggles switch between the complete file, only
  the lines tracked for coverage, and only the uncovered and partially
  covered lines. The toggles are view-only and never change the coverage
  totals.
- **Branch-arm detail** — uncovered branches are labeled to match the
  terminal report (`if`/`elif`/`else`, ternary true/false, `and`/`or`
  right-operand/short-circuit arm, `assert_true`/`assert_false`), with
  inline per-arm badges on each branch line.
- **Exclusions** — lines carrying a `# gd-tools: no cover` annotation show a
  chip with the annotation text and remain outside the coverage totals.

#### 3.7.2 coverage merge

Merge multiple coverage data files into one.

**Usage:**

```bash
gd-tools coverage merge FILES... [OPTIONS]
```

**Arguments:**

| Argument | Required | Default | Description |
|---|---|---|---|
| `files` | yes (one or more) | -- | Coverage data files to merge. |

**Flags:**

| Flag | Type | Default | Description |
|---|---|---|---|
| `--output` | string | Config `[coverage].output_dir` merged path | Path for the merged output file. |

**Examples:**

```bash
# Merge two coverage files
gd-tools coverage merge .gd-tools/coverage/run1.json .gd-tools/coverage/run2.json

# Merge with a custom output path
gd-tools coverage merge run1.json run2.json run3.json --output merged.json
```

**Exit Codes:**

| Code | Condition |
|---|---|
| 0 | Merge completed successfully. |
| 2 | Configuration or environment error. |

#### 3.7.3 coverage show

Display a coverage summary in the terminal.

**Usage:**

```bash
gd-tools coverage show [OPTIONS]
```

**Flags:**

| Flag | Type | Default | Description |
|---|---|---|---|
| `--min` | integer | Config `[coverage].min_percent` | Minimum coverage threshold. Exits with code 1 if coverage is below this value. |
| `--min-branch` | integer | None | Minimum branch coverage threshold. Exits with code 1 if branch coverage is below this value. Projects with zero branch points are exempt (pass with a note). |
| `--compact` | flag | `false` | Print one concise line per uncovered file (`res://x.gd: 12-15, 22 [branch 28]`) instead of the Rich table and per-file panels. See [Compact output for agents](#compact-output-for-agents). |

**Examples:**

```bash
# Show coverage summary
gd-tools coverage show

# Enforce a 80% minimum threshold
gd-tools coverage show --min 80

# Compact uncovered ranges for agents and CI logs
gd-tools coverage show --compact
```

**Output Format:**

Coverage is displayed as a Rich table with per-file line and branch
coverage rates. Rate cells are color-coded: green when at or above the
threshold, red when below. A summary footer shows the overall coverage
and threshold status (green if meeting threshold, red if below).

When coverage is below 100%, per-file Rich panels are also printed after
the summary table showing uncovered lines (as ranges) and uncovered
branches (with type annotations). Files with full coverage are omitted.

With `--compact`, the table, footer, and panels are replaced by a single
`Coverage: X% lines, Y% branches` header followed by one line per file
with uncovered lines or branches. Consecutive uncovered lines are
coalesced into ranges and branch sites are shown in a compact bracket
annotation:

```text
Coverage: 75.0% lines, 50.0% branches
res://player.gd: 12-15, 22 [branch 28, 30]
res://enemy.gd: 7
```

Under `--json` the same data is available in `data.uncovered` (with
`path`, `uncovered_lines`, `uncovered_line_ranges`, `uncovered_branches`,
`branch_annotation`, and `summary` keys) alongside the computed totals in
`data.summary`. Human-readable lines go to stderr so stdout stays a single
JSON object.

**Exit Codes:**

| Code | Condition |
|---|---|
| 0 | Coverage summary displayed and meets threshold. |
| 1 | Coverage is below the specified threshold. |
| 2 | Configuration or environment error, or no coverage data found. |

#### 3.7.4 coverage save-baseline

Save the latest coverage run as the diff baseline for
[coverage diff](#374-coverage-diff). The baseline is a single
self-contained JSON document (`.gd-tools/coverage/baseline.json`) that
embeds the instrumentation plan and the coverage data of the run, so it
stays valid even after the branch changes both files. Advisory
metadata (UTC timestamp, git branch and commit when available) is
stamped into the document; it is displayed for context but never
required for the diff computation.

**Usage:**

```bash
gd-tools coverage save-baseline [OPTIONS]
```

**Examples:**

```bash
# Save the latest coverage run as the baseline
gd-tools coverage save-baseline
```

**Output:**

```
Baseline saved to: .gd-tools/coverage/baseline.json
```

Saving again overwrites the previous baseline.

**Exit Codes:**

| Code | Condition |
|---|---|
| 0 | Baseline saved successfully. |
| 2 | No coverage data found, or the existing data is malformed. Run `gd-tools test --coverage` first. |

#### 3.7.5 coverage diff

Two modes:

- **Baseline mode** (default): compare current coverage against a
  saved baseline and report per-file line and branch deltas — which
  files improved, regressed, were added, or removed. This answers the
  code-review question a single coverage snapshot cannot: *did this
  change add or remove coverage?*
- **Patch mode** (`--patch`): report coverage for only the executable
  lines changed relative to a git base ref — the pull-request signal
  (codecov-style; no baseline snapshot required).

#### Baseline mode

**Usage:**

```bash
gd-tools coverage diff --base BASELINE [OPTIONS]
```

**Flags:**

| Flag | Type | Default | Description |
|---|---|---|---|
| `--base` | path/ref | required | Baseline mode: path to a baseline file written by `coverage save-baseline`. Patch mode (`--patch`): a git ref (branch, tag, or SHA); changed lines come from `merge-base(<ref>, HEAD)` — same contract as `test --changed --base`. |
| `--show-lines` | flag | off | List newly-uncovered line numbers for regressed files. Baseline mode only. |
| `--report-format` | `text` or `json` | `text` | `text` renders a Rich table; `json` emits deterministic machine-readable output. |
| `--fail-on-regression` | flag | off | Exit with code 1 when any file's line or branch coverage rate is lower than in the baseline. |
| `--patch` | flag | off | Patch-coverage mode: report coverage over only the executable lines changed vs the `--base` git ref. |
| `--patch-fail-under` | number (0-100) | None | Minimum patch coverage percentage; exit 1 below it. An empty patch never fails. Requires `--patch`. |
| `--patch-annotations` | `true`/`false` | auto | Emit `::warning` annotations for uncovered changed lines and write the markdown job summary. Defaults to `GITHUB_ACTIONS=true` auto-detection. Requires `--patch`. |

Option validation: `--patch-fail-under` or `--patch-annotations`
without `--patch`, and `--show-lines` with `--patch`, are
configuration errors (exit 2). In `json` format the patch
annotations are suppressed so piped stdout stays valid JSON.

**Example output (`text`):**

```
                      Coverage diff vs baseline (on main @ abc1234)
┌─────────────────┬───────────┬───────────┬───────────┬───────────┬───────────┐
│ File            │ Lines     │ Lines     │ Branches  │ Branches  │ Change    │
│                 │ (base)    │ (head)    │ (base)    │ (head)    │           │
├─────────────────┼───────────┼───────────┼───────────┼───────────┼───────────┤
│ res://enemy.gd  │ 3/3 (100%)│ 0/3 (0%)  │ 1/1 (100%)│ 0/1 (0%)  │ -3 lines, │
│ res://player.gd │ 5/5 (100%)│ 5/5 (100%)│ 2/2 (100%)│ 2/2 (100%)│ -         │
│ TOTAL           │ 8/8 (100%)│ 5/8 (62%) │ 3/3 (100%)│ 2/3 (67%) │ -3 lines… │
└─────────────────┴───────────┴───────────┴───────────┴───────────┴───────────┘
```

Improvements are shown in green, regressions in red, and paths in dim.
New files are labeled `new` (with their head metrics only), removed
files `removed` (with their baseline metrics only). With
`--show-lines`, each regressed file is followed by a detail line such
as `res://enemy.gd: newly uncovered lines 3, 5, 8`.

**JSON output shape (`--report-format json`):**

```json
{
  "baseline_meta": {"saved_at": "...", "git_branch": "...", "git_commit": "..."},
  "files": [
    {
      "path": "res://enemy.gd",
      "classification": "regressed",
      "base": {"covered_lines": 3, "total_lines": 3, "line_rate": 1.0,
               "covered_branches": 1, "total_branches": 1, "branch_rate": 1.0},
      "head": {"covered_lines": 0, "total_lines": 3, "line_rate": 0.0,
               "covered_branches": 0, "total_branches": 1, "branch_rate": 0.0},
      "covered_line_delta": -3,
      "line_rate_delta": -1.0,
      "covered_branch_delta": -1,
      "branch_rate_delta": -1.0,
      "newly_uncovered_lines": [3, 5, 8]
    }
  ],
  "totals": {"base": {"covered_lines": 8, "total_lines": 8, "line_rate": 1.0, "...": "..."},
             "head": {"covered_lines": 5, "total_lines": 8, "line_rate": 0.625, "...": "..."}},
  "has_regression": true
}
```

`classification` is one of `improved`, `regressed`, `unchanged`,
`new`, `removed`. `base`/`head` metric objects are `null` for new and
removed files respectively. Files are sorted by path; the output is
deterministic for identical inputs.

**CI usage:** save the baseline on pushes to the main branch, then gate
pull requests against it:

```yaml
# .github/workflows/ci.yml (excerpt)
jobs:
  coverage-baseline:
    if: github.event_name == 'push' && github.ref == 'refs/heads/main'
    steps:
      - run: gd-tools test --coverage
      - run: gd-tools coverage save-baseline
      - uses: actions/upload-artifact@v4
        with:
          name: coverage-baseline
          path: .gd-tools/coverage/baseline.json

  coverage-diff:
    if: github.event_name == 'pull_request'
    steps:
      - uses: actions/download-artifact@v4
        with:
          name: coverage-baseline
      - run: gd-tools test --coverage
      - run: gd-tools coverage diff --base baseline.json --fail-on-regression
```

**Exit Codes:**

| Code | Condition |
|---|---|
| 0 | Diff computed and rendered (no regression, or `--fail-on-regression` not set). |
| 1 | `--fail-on-regression` is set and at least one file regressed. |
| 2 | The baseline or the current coverage data is missing or malformed, or a configuration/environment error occurred. |

#### Patch mode

**Usage:**

```bash
gd-tools coverage diff --patch --base REF [OPTIONS]
```

Reports coverage over only the executable lines your change touches:
`covered changed / total changed`. Changed lines come from
`git merge-base(<base>, HEAD)` to `HEAD` with `git diff -U0` (deleted
files are ignored, non-`.gd` files are skipped, and lines in files
with no executable plan points never count against the gate). The
numbers pair the **current** plan and coverage data (from
`gd-tools test --coverage`) with the git diff — no baseline snapshot
is needed.

**Example output (`text`):**

```
                 Patch coverage vs base
┌───────────┬─────────┬─────────┬───────────┬───────────┐
│ File      │ Changed │ Covered │ Uncovered │  Coverage │
├───────────┼─────────┼─────────┼───────────┼───────────┤
│ player.gd │       2 │       1 │         1 │ 1/2 (50%) │
│ TOTAL     │       2 │       1 │         1 │ 1/2 (50%) │
└───────────┴─────────┴─────────┴───────────┴───────────┘
     Patch coverage gate: FAIL (50% vs 80% required)
```

The caption is informational when no `--patch-fail-under` is given,
`PASS`/`FAIL` otherwise. An empty patch (no changed executable lines)
prints `No changed executable lines` and never fails the gate.

**JSON output shape (`--report-format json`):**

```json
{
  "files": [
    {"path": "player.gd", "changed": 2, "covered": 1, "uncovered": 1,
     "rate": 0.5, "uncovered_lines": [5]}
  ],
  "totals": {"covered": 1, "total": 2, "rate": 0.5},
  "threshold": 80.0,
  "verdict": "fail",
  "empty": false
}
```

`verdict` is `pass`, `fail`, or `informational` (no threshold).
`empty` is `true` when no changed executable lines were found; an
empty patch always yields verdict `pass` (or `informational`).

**GitHub Actions:** with `GITHUB_ACTIONS=true` (or
`--patch-annotations true`), uncovered changed lines are emitted as
coalesced `::warning file=...,line=...,end_line=...,title=Uncovered in patch`
annotations and a markdown patch table is appended to
`$GITHUB_STEP_SUMMARY`. Suppress with `--patch-annotations false`.

**CI usage:** the simple pull-request recipe — no baseline artifact
needed (combine with baseline mode's `--fail-on-regression` for a
whole-repo regression check if you also keep a baseline):

```yaml
# .github/workflows/ci.yml (excerpt)
  patch-coverage:
    if: github.event_name == 'pull_request'
    steps:
      - run: gd-tools test --coverage
      - run: >
          gd-tools coverage diff --patch --base origin/main
          --patch-fail-under 80
```

**Exit Codes (patch mode):**

| Code | Condition |
|---|---|
| 0 | Patch coverage reported (gate passed, not set, or empty patch). |
| 1 | `--patch-fail-under` is set and patch coverage is below it (or `--fail-on-regression` fired). |
| 2 | `--base` is missing or not a valid git ref, plan/coverage data is missing or malformed, or a configuration/environment error occurred. |

#### 3.7.6 Coverage exclusions

Use `# gd-tools: no cover` annotations to exclude specific lines or
blocks from coverage measurement. Excluded lines are removed from the
coverage percentage entirely (they count in neither the covered nor
the total figure), so debug-only code, platform-specific branches, and
other intentionally untestable code no longer dilute your numbers.

**Annotation forms:**

```gdscript
# 1. Line form -- excludes this line only.
if OS.is_debug_build():  # gd-tools: no cover
    _load_debug_tools()

# 2. Block form -- excludes everything from the start line
#    through the end line, inclusive.
# gd-tools: no cover start
func _dev_only_menu():
    _build_debug_menu()
    _hook_debug_shortcuts()
# gd-tools: no cover end

# 3. Function form -- placing the annotation on a `func` line
#    excludes the entire function body.
func _test_helper():  # gd-tools: no cover
    return preload("res://test_helpers.gd")
```

The token must appear in a comment as
`# gd-tools: no cover` (whitespace around the token is flexible; the
optional `start`/`end` suffix selects the block form). Annotations
inside string literals or docstrings are
inert.

**Edge-case semantics:**

- Nesting is not tracked: a `start` inside an open block is ignored
  with a warning, and the outer block governs.
- An unterminated `start` excludes to the end of the file and warns.
- A stray `end` with no open block is ignored and warns.
- An annotation on a blank or comment-only line excludes just that
  line.

All annotation problems are **warnings, not errors**: plan generation
continues, warnings are printed to stderr, and exit codes are
unchanged.

**How exclusions appear in reports:**

- The instrumentation plan records the excluded lines in an
  `excluded_lines` field (machine-readable truth).
- The HTML report renders excluded lines in gray with strikethrough.
- The terminal report appends a compact summary, e.g.
  `Excluded: 12 lines across 3 files`, only when exclusions exist.
- The plan cache is versioned: plans generated before the annotation
  existed are regenerated automatically on the next run.
- LCOV, Cobertura, and coverage-diff outputs are unchanged; excluded
  lines simply never appear in their data.

#### 3.7.7 coverage run

Collect coverage during a **manual playtest session**. Launches the game
windowed (not headless) with the coverage tracker activated in playtest
mode, lets you play normally, and produces the same reports as a test
coverage run when the session ends.

**Usage:**

```bash
gd-tools coverage run [OPTIONS]
```

**Flags:**

| Flag | Type | Default | Description |
|---|---|---|---|
| `--scene` | string | Project's `run/main_scene` from `project.godot` | Scene to launch for the playtest session. |
| `--timeout` | int | None (wait for manual close) | Automatically close the game after N seconds. Useful for scripted/automated playtest sessions. |
| `--min` | int | None | Exit 1 when line coverage falls below this percentage. Exit 2 (before any threshold verdict) when the measurement is partial -- see below. |
| `--min-branch` | int | None | Exit 1 when branch coverage falls below this percentage. Projects with zero branch points are exempt (pass with a note). Exit 2 on a partial measurement, as with `--min`. |
| `--report-format` | string | Config `[coverage].format` | Report format (`text`, `html`, `lcov`, `cobertura`, `json`, `github-actions`). |

**Examples:**

```bash
# Play the game manually; coverage is reported when you close the window
gd-tools coverage run

# Launch a specific scene instead of the main scene
gd-tools coverage run --scene res://scenes/level1.tscn

# Automated session: auto-close after 60 seconds
gd-tools coverage run --timeout 60

# Gate the session result like any other coverage run
gd-tools coverage run --min 50

# Also require 80% branch coverage
gd-tools coverage run --min 80 --min-branch 80

# Produce an HTML report of the session
gd-tools coverage run --report-format html
```

**How it works:**

- Before anything launches, the deployed-addons gate runs: if either
  the coverage or the native test addon is missing/stale, the run
  refuses with exit code 2. The `_GDTCoverage` autoload is also
  verified in `project.godot` (exit 2 if absent), and a Godot older
  than 4.5.0 prints a warning but the session still proceeds.
- A full-project coverage plan is generated (same plan as test
  coverage, honoring `# gd-tools: no cover` annotations and the
  `[coverage]` includes/excludes in `gd-tools.toml`).
- The game is launched windowed with the coverage addon's tracker in
  playtest mode (`GD_TOOLS_COVERAGE_PLAYTEST=1`).
- Hits are flushed to disk periodically (every 5 seconds, or
  `--timeout / 2` when `--timeout` is set) and again when the game
  exits, so data survives a crash: the report is built from the last
  periodic snapshot.
- After the session, the summary table and threshold footer print and
  the report is written to `[coverage].output_dir` -- reuse
  `coverage show`, `coverage report`, `coverage save-baseline`, and
  `coverage diff` on the result as usual.
- If some plan targets could not be instrumented (for example a
  script Godot cannot reload), the run warns that coverage is
  partial, names each omitted target with its cause and fix, and
  additionally prints the percentages of the instrumented set
  (`X% lines, Y% branches (of N/M instrumented; Z% lines of the whole
  plan)`) so a partial measurement is never read as a whole-project
  figure. With `--min` or `--min-branch` set, a partial measurement
  is refused with exit code 2 -- a threshold verdict over incomplete
  data is not a verdict on the project -- after the (partial) report
  has still been written. Without a gate, a partial session exits 0
  with the warnings above.

**Exit Codes:**

| Code | Condition |
|---|---|
| 0 | Session completed and the report was generated. Targets that could not be instrumented are reported as warnings (coverage is partial) but do not fail an ungated run. |
| 1 | `--min`/`--min-branch` threshold not met on a complete measurement. |
| 2 | Configuration error, invalid scene, missing project, launch failure, missing/stale coverage or native test addon (the `coverage run` gate), missing `_GDTCoverage` autoload, no coverage data produced, or a `--min`/`--min-branch` gate set on a partial measurement (some plan targets uninstrumented) -- refused before any threshold verdict. |

**Requires:** both addons installed (`gd-tools init`) with the
`_GDTCoverage` autoload registered, at the same version as the installed CLI (see the update check above). If the game crashes, a warning
notes that partial data from the last periodic snapshot was reported.

### 3.8 gd-tools version

Display the versions of all gd-tools components.

**Usage:**

```bash
gd-tools version [OPTIONS]
```

**Flags:**

| Flag | Type | Default | Description |
|---|---|---|---|
| `--json` | flag | `false` | Output versions as a JSON object instead of a table. |

**Components Detected:**

| Component | Source |
|---|---|
| gd-tools | The installed `gd-tools-cli` package version. |
| Godot | The detected Godot engine binary version. |
| gdtoolkit | The installed `gdtoolkit` package version (provides `gdlint` and `gdformat`). |
| Python | The running Python interpreter version. |

When a component is not found, the table displays "not detected" for
Godot and "not installed" for gdtoolkit. In JSON output, missing
components are `null`.

**Examples:**

```bash
# Display versions in a table
gd-tools version

# Output as JSON (for scripting)
gd-tools version --json
```

**Exit Codes:**

| Code | Condition |
|---|---|
| 0 | Always -- version detection never fails. |


### 3.9 gd-tools config

Manage and validate your `gd-tools.toml` configuration.

#### 3.9.1 gd-tools config show

Display the resolved configuration (including defaults applied).

**Usage:**

```bash
gd-tools config show [OPTIONS]
```

**Flags:**

| Flag | Type | Default | Description |
|---|---|---|---|
| `--format` | choice (`toml`) | `none` | Output as TOML instead of a Rich table. |
| `--json` | flag | `false` | Output as a JSON object instead of a Rich table. |

`--format` and `--json` are mutually exclusive. Using both exits with code 2.

**Output Formats:**

- **Rich table** (default) — Three columns (Section, Key, Value), one row per
  setting across all 5 sections (godot, test, lint, format, coverage).
- **TOML** (`--format toml`) — Valid TOML output using `tomli_w`, with `None`
  values stripped.
- **JSON** (`--json`) — JSON object with `indent=2`, suitable for scripting.

Works with no config file — shows all defaults.

**Examples:**

```bash
# Show resolved config as a Rich table
gd-tools config show

# Output as TOML
gd-tools config show --format toml

# Output as JSON (for scripting)
gd-tools config show --json
```

**Exit Codes:**

| Code | Condition |
|---|---|
| 0 | Configuration displayed successfully. |
| 2 | Config file is invalid (parse error or Pydantic validation failure), or `--format` and `--json` were both specified. |

#### 3.9.2 gd-tools config validate

Check your `gd-tools.toml` for schema validity, deprecated settings, and
non-existent paths — without running a command that uses the config.

**Usage:**

```bash
gd-tools config validate
```

**Validation Checks:**

| Check | Symbol | Severity |
|---|---|---|
| Schema errors (unknown keys, type mismatches, constraint violations) | ✗ | Fatal (exit 1) |
| Deprecated settings | ✗ | Fatal (exit 1) |
| Path warnings (non-existent directories/files referenced in config) | ! | Advisory (non-fatal) |

When a schema error is an unknown key, a "did you mean" suggestion is shown
with the valid field names for that section.

**Summary Output:**

The summary includes:
- The config file path being validated
- Sections validated: 5 (godot, test, lint, format, coverage)
- Count of schema errors, deprecated settings, and path warnings
- "✓ Configuration is valid." on success

**Examples:**

```bash
# Validate config in current project
gd-tools config validate

# Use in CI to catch config issues early
gd-tools config validate || exit 1
```

**Exit Codes:**

| Code | Condition |
|---|---|
| 0 | Configuration is valid (path warnings may be present but are non-fatal). |
| 1 | Schema errors or deprecated settings found. |
| 2 | Config file could not be read or parsed. |

### 3.10 gd-tools completion

Generate a shell completion script for bash, zsh, fish, or PowerShell.

**Usage:**

```bash
gd-tools completion <shell>
```

**Arguments:**

| Argument | Required | Choices | Description |
|---|---|---|---|
| `shell` | yes | `bash`, `zsh`, `fish`, `powershell` | The target shell for the completion script. |

The command prints the completion script to stdout. Redirect the
output to a file or pipe it into `eval` to activate completion in your
shell. See [Section 6 -- Shell Completion](#6-shell-completion) for
detailed per-shell setup instructions.

**Examples:**

```bash
# Print bash completion script
gd-tools completion bash

# Activate bash completion immediately
eval "$(gd-tools completion bash)"

# Save zsh completion to a file
gd-tools completion zsh > ~/.zsh/completions/_gd-tools

# Save fish completion to a file
gd-tools completion fish > ~/.config/fish/completions/gd-tools.fish

# Add PowerShell completion to profile
gd-tools completion powershell | Out-String | Add-Content $PROFILE
```

**Exit Codes:**

| Code | Condition |
|---|---|
| 0 | Completion script generated successfully. |
| 2 | Invalid shell argument (not one of `bash`, `zsh`, `fish`, `powershell`). |


### 3.11 gd-tools clean

Remove generated artifacts under `.gd-tools/`. With no flags, the command
prints an inventory of what exists (with sizes) and a hint — it deletes
nothing, so it is safe to run anywhere, including CI.

**Usage:**

```bash
gd-tools clean [flags]
```

**Options:**

| Flag | Target | Description |
|---|---|---|
| `--coverage` | `.gd-tools/coverage` | Remove the coverage output directory, including the plan cache (`plan.json`) and `baseline.json`. |
| `--artifacts` | `.gd-tools/artifacts` | Remove native test artifacts (per-run diagnostics, JUnit XML, screenshots). |
| `--baselines` | `.gd-tools/coverage/baseline.json` | Remove only the saved coverage baseline. |
| `--cache` | `.gd-tools/native` and `.gd-tools/cache` | Remove the native worker scratch directory **and** the lint/format tool caches. |
| `--all` | all of the above | Remove every target directory (overrides individual flags). |
| `--dry-run` | — | Report what would be removed, with sizes, without deleting anything. |

`--dry-run` composes with any selection, including `--all`. Overlapping
selections are handled gracefully: `--baselines` is subsumed by
`--coverage`, and explicit flags are subsumed by `--all` (the summary
counts each byte exactly once).

**Never touched:** the `addons/` tree (including `.backups/` copies made
by `gd-tools init`), `gd-tools.toml`, `.gutconfig.json`, and the user-level
cache in your home directory. `clean` only removes the fixed targets above
under the project's `.gd-tools/` directory.

> **Note:** `clean` targets the default coverage location
> (`.gd-tools/coverage`). If you moved the coverage output via
> `[coverage].output_dir` in `gd-tools.toml`, `--coverage` will not match
> it; remove the custom directory manually.

**Examples:**

```bash
# See what gd-tools artifacts exist and their sizes (deletes nothing)
gd-tools clean

# Preview what --all would remove
gd-tools clean --all --dry-run

# Remove only coverage output
gd-tools clean --coverage

# Remove stored test snapshots
gd-tools clean --snapshots

# Clear native scratch plus lint/format caches
gd-tools clean --cache

# Full reset of generated artifacts
gd-tools clean --all
```

**Exit Codes:**

| Code | Condition |
|---|---|
| 0 | Targets removed, nothing to remove, dry run, or inventory. |
| 2 | One or more targets could not be removed (the failing path is printed). |


### 3.12 Global Verbosity Flags

`gd-tools` provides two global flags that control how much output a
command produces. These flags are placed **before** the subcommand and
apply to all commands.

**Usage:**

```bash
gd-tools [--verbose | --quiet] <command> [command-options]
```

**Flags:**

| Flag | Short | Description |
|---|---|---|
| `--verbose` | `-v` | Show underlying commands (Godot, gdlint, gdformat) and timing information for each operation. |
| `--quiet` | `-q` | Suppress non-essential output: update checks, info/progress messages, and detailed tables. Only essential results are shown. |

The `--verbose` and `--quiet` flags are mutually exclusive. Using both
together produces a usage error with exit code 2.

When neither flag is provided, the default verbosity level is used,
which matches the existing behavior -- no visible change to output.

#### Verbose Mode (`--verbose` / `-v`)

Verbose mode is designed for debugging and understanding what
`gd-tools` is doing under the hood. When active, the CLI displays:

- **Underlying commands:** The full external command being executed
  (e.g., the complete Godot process invocation for a test run, the
  file being linted, the file being formatted).
- **Timing information:** Elapsed time for each major operation (test
  run, lint scan, format pass).

```bash
# See the Godot command and timing for a test run
gd-tools --verbose test

# See which files are being linted and how long it takes
gd-tools --verbose lint

# See which files are being formatted and timing
gd-tools --verbose format

# Short flag works the same
gd-tools -v test
```

Example verbose output (lint):

```
Linting: src/player.gd
Linting: src/enemy.gd
Elapsed: 0.12s
src/player.gd:10:1: function-name: Function name BadFunctionName is not valid  [ERROR]
1 errors, 0 warnings, 2 files checked
```

#### Quiet Mode (`--quiet` / `-q`)

Quiet mode is designed for CI pipelines and scripting where only
essential output matters. When active, the CLI suppresses:

- **Update check notifications** (PyPI version check and addon
  staleness warning are skipped entirely).
- **Info/progress messages** (e.g., "No GDScript files found",
  "Running tests...").
- **Init/doctor details** (init shows only `[OK] Initialized`; doctor
  shows only `[OK] All checks passed` or `[FAIL] Some checks failed`).

The following outputs are **always shown** regardless of quiet mode:

- Test pass/fail summaries
- Lint violations
- Coverage reports and threshold results
- Error messages
- Exit codes (unchanged)

```bash
# CI pipeline: minimal output, only failures shown
gd-tools --quiet lint
gd-tools --quiet format --check
gd-tools --quiet test --coverage --min 80

# Quick doctor check: one-line status only
gd-tools --quiet doctor

# Init without detailed summary
gd-tools --quiet init --non-interactive

# Short flag works the same
gd-tools -q lint
```

Example quiet output (doctor, all passing):

```
[OK] All checks passed
```

Example quiet output (doctor, failures):

```
[FAIL] Some checks failed
```

#### Mutual Exclusion

`--verbose` and `--quiet` cannot be used together. If both are
provided, the CLI exits with code 2 and prints an error:

```bash
$ gd-tools --verbose --quiet test
Error: --verbose and --quiet are mutually exclusive.
```

**Exit Codes:**

| Code | Condition |
|---|---|
| 0 | Command completed successfully (same as without the flag). |
| 1 | Tool failure (test failures, lint errors, etc.) -- same as without the flag. |
| 2 | `--verbose` and `--quiet` used together, or configuration/environment error. |

### 3.13 gd-tools addons

Inspect and refresh the addons gd-tools manages (the coverage and native
test addons and the editor plugin). Both subcommands must run inside a
Godot project; outside one they exit `2`.

**Usage:**

```bash
gd-tools addons status [--check]
gd-tools addons update [--dry-run]
```

**`status`** reports one row per managed addon with a status of
`current`, `missing`, `outdated`, `unparseable`, or `newer`.

| Flag | Type | Default | Description |
|---|---|---|---|
| `--check` | flag | `false` | Exit `1` when any addon is missing, outdated, or unparseable (a checker gate for CI). `newer` addons never fail the check. |

**`update`** refreshes managed addons to the versions bundled with the
installed CLI.

| Flag | Type | Default | Description |
|---|---|---|---|
| `--dry-run` | flag | `false` | Report what would change without writing anything. |

A deployed addon that is *newer* than the CLI-bundled version is left
alone -- `update` never downgrades. Locally modified addon files are
backed up under the addon's `.backups/` directory before being replaced,
exactly as with `gd-tools init`.

**Examples:**

```bash
# Report managed-addon versions
gd-tools addons status

# CI gate: fail when an addon needs updating
gd-tools addons status --check

# Preview an update, then apply it
gd-tools addons update --dry-run
gd-tools addons update
```

**Exit Codes:**

| Code | Condition |
|---|---|
| 0 | Success (for `status --check`: every addon current or newer). |
| 1 | `status --check` found an addon that is missing, outdated, or unparseable. |
| 2 | Configuration or environment error (e.g. not inside a Godot project). |

### 3.14 gd-tools check

Run the format check, lint, and test stages sequentially in one pass,
reusing the existing `format --check`, `lint`, and native test runners.
This is the single command to wire into CI/pre-commit instead of
chaining three steps.

**Usage:**

```bash
gd-tools check [PATHS]... [OPTIONS]
```

**Arguments:**

| Argument | Required | Default | Description |
|---|---|---|---|
| `paths` | no | project root (per stage) | Files or directories handed to the format and lint stages. |

**Flags:**

| Flag | Type | Default | Description |
|---|---|---|---|
| `--skip-format` | flag | `false` | Skip the format check stage. |
| `--skip-lint` | flag | `false` | Skip the lint stage. |
| `--skip-test` | flag | `false` | Skip the test stage (static checks only; no Godot run). |
| `--coverage` | flag | `false` | Collect coverage in the test stage (gated by the coverage-addon version check, exit `2` on refusal). |
| `--changed` | flag | `false` | Test stage only: run suites affected by local changes. |
| `--fail-fast` | flag | `false` | Stop after the first failing stage; remaining stages are reported as `skipped` with reason `fail-fast`. |
| `--no-cache` | flag | `false` | Disable caching for the format and lint stages, and bypass test-stage caches (import, preflight, coverage plan, instrumentation). |
| `--jobs`, `-j` | integer `>= 1` | stage defaults | Parallel workers for the format and lint stages. |
| `--report-format` | choice | `text` | Aggregate output: `text`, `json`, `sarif`, or `github-actions`. |

**Output formats:**

- `text` (default): per-stage results plus a summary line per stage
  (`format: passed`, `lint: failed`, `test: skipped (fail-fast)`, ...).
- `json`: the aggregate payload alone on stdout --
  `{all_passed, status, exit_code, failed_stages, error_stages,
  skipped_stages, stages: {format: {...}, lint: {...}, test: {...}}}` --
  even without root `--json`.
- `sarif`: one SARIF 2.1.0 document on stdout combining format findings
  (rule `format-check`), lint issues (their lint rule ids), and test
  failures (rule `test-failure`). Human-readable stage output goes to
  stderr, so stdout stays valid SARIF; a clean run emits `results: []`.
- `github-actions`: `::error` annotations for format findings, lint
  issues, and test failures; the short summary line goes to stderr.

With root `--json` (`gd-tools --json check ...`) the aggregate report is
the envelope `data` payload (`data.stages.<stage>` per stage) and stdout
carries only the single-line envelope, whatever `--report-format` says.

**Examples:**

```bash
# Full pass: format check, lint, tests
gd-tools check

# Stop at the first failing stage
gd-tools check --fail-fast

# Static checks only
gd-tools check --skip-test

# Tests with coverage, changed files only
gd-tools check --coverage --changed

# Machine-readable aggregate report
gd-tools check --report-format json

# Code-scanning upload
gd-tools check --report-format sarif > results.sarif
```

**CI recipe (GitHub Actions):**

```yaml
- name: Check
  run: gd-tools check --report-format github-actions

- name: Upload SARIF
  if: always()
  uses: github/codeql-action/upload-sarif@v3
  with:
    sarif_file: results.sarif
```

For the SARIF step, generate the file in a prior step
(`gd-tools check --report-format sarif > results.sarif || true` so the
upload still runs when stages fail -- the exit code above is what fails
the build).

**Exit Codes:**

| Code | Condition |
|---|---|
| 0 | Every stage that ran passed. |
| 1 | Any stage failed (files need formatting, lint errors, failing tests, coverage threshold missed). |
| 2 | Configuration/environment error (bad config, Godot not found, coverage-addon gate refusal) -- including all stages skipped via flags. |


## 4. Examples

### 4.1 First Test Run

After installing `gd-tools` and navigating to your Godot project:

```bash
# 1. Initialize gd-tools
gd-tools init

# 2. Verify the environment
gd-tools doctor

# 3. Run tests
gd-tools test

# 4. Run tests with coverage
gd-tools test --coverage
```

Coverage reports are written to `.gd-tools/coverage/` in the format
specified by `[coverage].format` in `gd-tools.toml` (HTML by default).

### 4.2 CI/CD Pipeline Setup

A typical GitHub Actions workflow using `gd-tools`:

```yaml
name: CI

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: "3.12"

      - name: Download Godot
        run: |
          wget -q https://github.com/godotengine/godot/releases/download/4.5-stable/Godot_v4.5-stable_linux.x86_64 -O godot
          chmod +x godot
          sudo mv godot /usr/local/bin/

      - name: Install gd-tools
        run: pip install gd-tools-cli

      - name: Initialize
        run: gd-tools init --non-interactive

      - name: Run tests with coverage
        run: gd-tools test --coverage --min 80 --junit-xml report.xml

      - name: Lint
        run: gd-tools lint --report-format json

      - name: Format check
        run: gd-tools format --check
```

#### Sharding a test run across CI jobs

For large suites, split one run across several jobs with `--shard K/N`.
Suites are assigned round-robin over the deterministic plan order, so
shard membership is stable across runs and machines:

```yaml
jobs:
  test:
    runs-on: ubuntu-latest
    strategy:
      fail-fast: false
      matrix:
        shard: [1, 2, 3, 4]
    steps:
      # ... checkout, Godot setup, and gd-tools init as in the workflow above ...

      - name: Run tests (shard)
        run: gd-tools test --shard ${{ matrix.shard }}/4 --parallel 4 --coverage --junit-xml report-${{ matrix.shard }}.xml

      - name: Upload coverage shard
        uses: actions/upload-artifact@v4
        with:
          name: coverage-shard-${{ matrix.shard }}
          path: .gd-tools/coverage/coverage.json

  merge-coverage:
    needs: test
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/download-artifact@v4
        with:
          pattern: coverage-shard-*
          path: shards
      - name: Install gd-tools
        run: pip install gd-tools-cli
      - name: Merge coverage shards
        run: gd-tools coverage merge shards/coverage-shard-*/coverage.json --output .gd-tools/coverage/coverage.json
```

Notes:

- `--shard 2/4` runs shard 2 of 4 (1-based); invalid forms such as
  `--shard 4/3` or `--shard 3` exit 2 before any work. `--shard 1/1` is
  valid and equivalent to no sharding.
- `--shard` composes with `--changed` (sharding applies to the
  changed-filtered plan) and with `--parallel` (parallelism applies within
  the shard). `--shard` and `--watch` are rejected together.
- `--random-order` never affects membership: suites are assigned to shards
  from the deterministic plan order *before* the shuffle, so a shard keeps
  its suites and a different seed only changes the order they run in. Shards
  with different seeds still cover every suite exactly once.
- The coverage plan is built pre-shard, so merging the per-shard reports
  yields the same result as a single un-sharded run.
- Add `--exitfirst` to each shard to fail it quickly: within a shard,
  dispatch stops at the first failing suite and the remaining suites are
  skipped (`Stopped early: fail-fast after suite <id> ...`).

### 4.3 Coverage Threshold Enforcement

To enforce a minimum coverage percentage in CI:

```bash
# Fail the build if coverage is below 80%
gd-tools test --coverage --min 80
```

A coverage summary table (Lines/Branches: Found/Hit/Rate) is printed
to stdout in all cases --- on success, and before the threshold error
when below the minimum.

You can also check coverage independently after a test run:

```bash
# Run tests first
gd-tools test --coverage

# Then check the threshold
gd-tools coverage show --min 80
```

### 4.4 Lint and Format in CI

For CI pipelines, use the check modes that exit non-zero without
modifying files:

```bash
# Lint -- exits 1 if errors found
gd-tools lint

# Format check -- exits 1 if any file needs formatting
gd-tools format --check

# Or all three stages in one command (see section 3.14)
gd-tools check
```

To auto-format locally before committing:

```bash
# Format all .gd files
gd-tools format

# Verify everything passes
gd-tools format --check
```

### 4.5 GitHub Actions Annotations

The `github-actions` report format emits
[workflow log commands](https://docs.github.com/en/actions/reference/workflow-commands-for-github-actions)
so lint violations and coverage shortfalls show up as inline
annotations on pull requests instead of plain log text. No extra
action is needed --- GitHub picks annotation lines up from the step
log automatically.

**Lint annotations.** Every violation becomes an `::error`
annotation pointing at the offending file and position:

```bash
gd-tools lint --report-format github-actions
```

```text
::error file=src/player.gd,line=42,col=1,title=GD3000::unused variable 'x'
```

**Coverage annotations.** Configure a threshold with
`[coverage].min_percent` and use the `github-actions` format. One
`::warning` is emitted per file below the threshold:

```toml
[coverage]
min_percent = 80
format = "github-actions"
```

```text
::warning file=src/enemy.gd::Coverage 66.7%25 below minimum 80%25
```

When the overall coverage gate fails (via `gd-tools coverage run`),
a summary `::error` is emitted before the per-file warnings:

```text
::error title=Coverage gate::Total coverage 78.0%25 is below minimum 80%25
```

> Note: `%` characters in annotation text are escaped as `%25` per
> the workflow log-command spec; GitHub renders them as `%` in the
> annotation UI.

**Unified check annotations.** `gd-tools check --report-format
github-actions` emits annotations for every stage (format findings, lint
issues, and test failures) in one step; see section 3.14.

**Example workflow steps:**

```yaml
- name: Lint
  run: gd-tools lint --report-format github-actions

- name: Test with coverage annotations
  run: gd-tools coverage run --report-format github-actions
```

> Notes:
>
> - `lint --report-format github-actions` still exits 1 when
>   violations are found, and all coverage exit codes are unchanged.
> - `gd-tools coverage report --report-format github-actions` emits
>   per-file warnings only (informational, exit 0); the failing
>   `::error` summary comes from `coverage run`, which enforces the
>   gate.


## 5. Troubleshooting

### 5.1 Godot Not Found

**Symptom:** `Error: Godot binary not found` (exit code 2).

**Cause:** `gd-tools` cannot locate a Godot binary through the detection
chain.

**Resolution:**

1. Verify Godot is installed: run `godot --version` in a terminal.
2. Set the `GODOT_BIN` environment variable:
   ```bash
   # Linux/macOS
   export GODOT_BIN=/path/to/godot

   # Windows (PowerShell)
   $env:GODOT_BIN = "C:\path\to\godot.exe"
   ```
3. Alternatively, set the binary path in `gd-tools.toml`:
   ```toml
   [godot]
   binary = "/path/to/godot"
   ```
4. Re-run `gd-tools doctor` to confirm detection.

### 5.2 Legacy GUT Artifacts Detected

**Symptom:** Doctor check "Legacy GUT" reports a warning.

**Cause:** The project contains legacy GUT artifacts (`addons/gut/`,
`.gutconfig.json`, or suites that `extend GutTest`). Since the v0.6.0
bridge removal these artifacts are unused by gd-tools and harmless, but
`GutTest` suites will not run. GUT is never required by gd-tools.

**Resolution:**

1. Migrate `GutTest` suites with `gd-tools migrate`; see the
   [migration guide](./gut-migration.md) to move them onto `GdToolsTest`.
2. Optionally remove `addons/gut/` and `.gutconfig.json` once migrated.
3. Re-run `gd-tools doctor` to confirm the warning is gone.

### 5.3 Godot Version Mismatch

**Symptom:** Doctor check "Godot Version" fails.

**Cause:** The installed Godot version is below 4.5.0, which gd-tools
requires.

**Resolution:**

1. Verify your Godot version: `godot --version`.
2. If below 4.5.0, upgrade Godot from
   [godotengine.org](https://godotengine.org).
3. Re-run `gd-tools doctor` to confirm detection.

Leftover GUT artifacts (`addons/gut/`, `.gutconfig.json`, `extends GutTest`
suites) are reported by the doctor's informational Legacy GUT advisory
(see section 5.2); no gd-tools runtime uses the GUT addon.

### 5.4 Coverage Not Generating

**Symptom:** `gd-tools test --coverage` runs tests but no coverage
report appears in `.gd-tools/coverage/`.

**Cause:** The coverage addon is not installed, or the coverage plan is
empty.

**Resolution:**

1. Run `gd-tools doctor` and verify the Coverage Addon check passes.
2. If it fails, run `gd-tools init` to reinstall the coverage components.
3. Re-run the coverage test:
   ```bash
   gd-tools test --coverage
   ```

Native coverage does not use the `_GDTCoverage` autoload or
`.gutconfig.json` hook scripts; those belong to the legacy GUT-hook path
and only matter if you deployed them explicitly.

### 5.5 Native Runtime or Protocol Mismatch

**Symptom:** `gd-tools test` exits `2` with a message mentioning
`protocol version`, or `gd-tools doctor` reports the "Native Test Addon"
check as failing.

**Cause:** The deployed `addons/gd-tools-test/` scripts were written by a
different `gd-tools` version than the one running the command. Python and
Godot exchange a versioned protocol; the current version is `4`, which
carries scene and resource integration metadata plus the first-attempt
failure message for retried tests. An older protocol payload, malformed
integration metadata, or a partially deployed addon is rejected as a
configuration failure rather than being guessed at.

**Resolution:**

1. Check what is deployed and how it compares:
   ```bash
   cat addons/gd-tools-test/_version.txt
   gd-tools version
   ```
2. Redeploy the managed runtime from the current version:
   ```bash
   gd-tools init --non-interactive
   ```
   `gd-tools init` installs all five managed scripts
   (`gd_tools_test.gd`, `gd_tools_test_runner.gd`, `gd_tools_test_context.gd`,
   `gd_tools_test_preflight.gd`, `gd_tools_native_coverage.gd`), backs up
   locally modified copies into `addons/gd-tools-test/.backups/`, and rewrites
   `_version.txt`.
3. Confirm with `gd-tools doctor` that the "Native Test Addon" check passes.
   A deployed addon that is merely older than the CLI is reported as a
   passing warning, so an outdated `_version.txt` means step 2 is still
   needed even when the check is not failing.

If a windowed suite reports exit `2` with a display or renderer message, the
suite declared `"mode": "windowed"` but the process has no display. Run it on a
machine with a display, or switch the suite back to the headless default.


## 6. Shell Completion

`gd-tools` provides tab completion for commands, subcommands, options,
and flags. Completion scripts are generated by Click's built-in shell
completion infrastructure and cover all `gd-tools` commands statically
(no dynamic value completion such as file paths or config names).

Use `gd-tools completion <shell>` to print the completion script for
your shell, then source it in your shell configuration.

### 6.1 Bash

**Option A -- Eval at shell startup (recommended):**

Add the following line to `~/.bashrc` (or `~/.bash_profile` on macOS):

```bash
eval "$(gd-tools completion bash)"
```

This evaluates the completion script every time a new shell starts. The
script defines a `_gd_tools_completion` function and registers it with
the `complete` builtin for the `gd-tools` command.

**Option B -- Source from a file:**

Save the script to a file and source it:

```bash
gd-tools completion bash > ~/.local/share/bash-completion/completions/gd-tools
```

Bash's completion system automatically loads scripts from
`~/.local/share/bash-completion/completions/` (or
`/etc/bash_completion.d/` on some systems) if they are in the
`bash-completion` `fpath`.

### 6.2 Zsh

**Option A -- Eval at shell startup (recommended):**

Add the following line to `~/.zshrc`:

```bash
eval "$(gd-tools completion zsh)"
```

**Option B -- Save to a directory in `fpath`:**

```bash
# Create the directory if it doesn't exist
mkdir -p ~/.zsh/completions

# Save the completion script
gd-tools completion zsh > ~/.zsh/completions/_gd-tools
```

Then ensure `~/.zsh/completions` is in your `fpath` by adding to
`~/.zshrc` (before `compinit`):

```bash
fpath+=(~/.zsh/completions)
autoload -Uz compinit && compinit
```

### 6.3 Fish

Save the completion script to Fish's completions directory:

```bash
# Create the directory if it doesn't exist
mkdir -p ~/.config/fish/completions

# Save the completion script
gd-tools completion fish > ~/.config/fish/completions/gd-tools.fish
```

Fish automatically loads completion scripts from
`~/.config/fish/completions/`. No additional configuration is needed ---
restart your shell or open a new terminal to activate completion.

### 6.4 PowerShell

Add the completion script to your PowerShell profile:

```powershell
# Generate the script and append it to your profile
gd-tools completion powershell | Out-String | Add-Content $PROFILE
```

If `$PROFILE` does not exist yet, create it first:

```powershell
if (!(Test-Path $PROFILE)) { New-Item -ItemType File -Path $PROFILE -Force }
```

The script registers a `Register-ArgumentCompleter` for the `gd-tools`
command. Restart your PowerShell session or run `. $PROFILE` to activate
completion.

### 6.5 Alternative -- Click's Environment Variable

Click supports an alternative completion mechanism via the
`_GD_TOOLS_COMPLETE` environment variable. This approach does not
require modifying your shell profile -- instead, the variable tells
Click to emit the completion script when `gd-tools` is invoked.

```bash
# Bash / Zsh
export _GD_TOOLS_COMPLETE=bash_source
eval "$(gd-tools)"

# Fish
set -x _GD_TOOLS_COMPLETE fish_source
gd-tools | source

# PowerShell
$env:_GD_TOOLS_COMPLETE = "powershell_source"
gd-tools | Out-String | Invoke-Expression
```

> **Note:** The env-var approach is intended for advanced users. The
> `gd-tools completion <shell>` command is the recommended method for
> most users as it is simpler and more portable.


## 7. Editor Plugin

The gd-tools editor plugin brings test running and coverage inspection
directly into the Godot editor — no terminal or context switch needed.

### 7.1 Deployment and Enabling

Run `gd-tools init` in your project root. The plugin addon (`plugin.cfg`
at version `1.0.0`, plus `plugin.gd`, `dock.gd`, and
`coverage_overlay.gd`) is deployed to `addons/gd-tools-editor/`
alongside the test and coverage addons. No `[editor]` keys are added to
your `gd-tools.toml`.

Then enable it once in Godot:

1. Open your project in Godot (4.5 or newer).
2. Project → Project Settings → Plugins.
3. Enable the **gd-tools** plugin.

The **gd-tools** dock appears in the editor's right-hand panel.

### 7.2 The Dock Panel

The dock has seven actions arranged in a two-column grid — **Run
Tests**, **Run Coverage**, **Run File**, **Run Selected**, **Lint**,
**Format**, and **Stop** — each with a tooltip explaining what it does,
plus an interactive test tree, a live output section, and a results
area. The grid keeps all actions reachable in the narrow right-hand
dock; hovering a button shows its exact CLI behaviour.

Commands are launched as a background process with
`OS.execute_with_pipe()` using an **argument array** (never a shell
string). Both stdout and stderr are captured and drained into the
Output section a bounded chunk at a time each frame (up to 256 lines
per frame), so the editor stays responsive and a fast-failing CLI
does not lose its output. The Output text is selectable and
BBCode-escaped, so literal brackets in test names, types, and paths
display as written.

- **Run Tests** — launches `gd-tools test`. While a run is in flight
  all six launch buttons are disabled and **Stop** is enabled; clicking
  again has no effect until the run finishes. When it completes, the
  results area shows pass/fail/skip counts, total duration, every
  failed test with its assertion message, and the artifact directory
  (`.gd-tools/artifacts/<run_id>/`) for full details. Diagnostics from
  the artifacts index (CLI exit code, run status, preflight result,
  omitted coverage targets, skipped suites) are appended to the
  results.
- **Run Coverage** — launches `gd-tools test --coverage`. Results
  include the same test summary plus a coverage line
  (`lines X%, branches Y%`), and the script-editor heatmap refreshes
  automatically when the run finishes.
- **Run File** — runs only the script currently open in the Script
  Editor (by its path). With no test script open it reports the
  situation gracefully instead of starting a run.
- **Run Selected** — runs the suite or single test selected in the test
  tree, using `--suite`/`--test` selectors so the choice does not depend
  on the current working directory. With no selection it shows a short
  guidance message asking you to pick a suite or test first; no run is
  started.

The test tree groups results by suite and shows each suite's aggregate
pass/fail/skip counts inline. Double-click a suite or test (or select it
and press Enter) to jump the Script Editor to its source location: an
explicit `path:line` in the failure message or diagnostics is preferred,
otherwise the dock falls back to the `func <method>` line of the suite
script. A **Lint** or **Format** run leaves this tree intact so your
current navigation is preserved.
- **Lint** — runs `gd-tools lint` on the current script, or on the whole
  project when no script is open.
- **Format** — runs `gd-tools format --check`: it reports what would
  change without rewriting any files. This is deliberately
  non-destructive; use the terminal command to apply formatting.
- **Stop** — cancels the in-flight run: it flags the CLI as cancelled
  and terminates the child process. The same cleanup runs when the
  plugin unloads, so no orphaned process survives closing the editor
  or disabling the plugin.

**CLI resolution.** Before showing the missing-CLI hint, the dock
looks for the executable in this order:

1. The `gd_tools/cli_path` override in Editor Settings (must point to
   an existing executable file).
2. The project's virtual environment — `.venv/bin/gd-tools`,
   `.venv/Scripts/gd-tools.exe`, `venv/bin/gd-tools`, and the other
   standard venv layouts.
3. The executable on `PATH` (on Windows, `.exe`, `.cmd`, `.bat`, and
   extensionless names are checked).

If none is found, the dock shows the exact install hint
(`pip install gd-tools-cli`) and re-enables the buttons. When an
artifacts index exists but its files are older than the launch, the
dock ignores that stale run rather than displaying results from a
previous invocation.

### 7.3 Coverage Heatmap

After a coverage run, gd-tools colors the lines of the script you are
editing in the script editor. The overlay uses the **same v10
status semantics as the HTML coverage report**, so the dock, the
heatmap, and `gd-tools report` never disagree:

| Color | Meaning |
|-------|---------|
| Green | Covered — the line's points were executed |
| Red | Uncovered — every point on the line has 0 hits |
| Yellow | Partial — a branch point on the line was not taken |
| Gray | Excluded line (marked with `# gd-tools: no cover`) |

For each line the overlay aggregates all plan points (statements,
branches, and sites) by taking the **maximum** hit count. A line is
`partial` only when at least one point was hit **and** an uncovered
`branch` point exists on that line; otherwise a nonzero line is fully
`covered`. Excluded lines win over every other status. This mirrors
`html_reporter.py` exactly, so a line shown green in the editor is
green in the HTML report too.

The overlay reads coverage from `[coverage].output_dir` in
`gd-tools.toml` (default `.gd-tools/coverage`). It loads automatically
when the editor opens (if coverage data exists), refreshes after each
dock coverage run, and repaints when a watched script is saved.

**Stale data is always visible.** The overlay records the coverage
data's modification time and compares it with each source file's
modification time. If a file was saved after the coverage data was
written, its colors are **dimmed** (alpha reduced to 40%) and the dock
shows a "coverage data is stale" banner. Stale markers are never
silently cleared; run coverage again to refresh and restore full
brightness.

Files with more than 5000 planned coverage lines are skipped by the
overlay to keep the editor responsive.

### 7.4 Troubleshooting

- **Dock does not appear** — make sure the addon was deployed
  (re-run `gd-tools init`) and the plugin is enabled in Project
  Settings → Plugins.
- **"gd-tools not found"** — install the CLI
  (`pip install gd-tools-cli`), make sure the `gd-tools` script is on
  your `PATH` (or set the `gd_tools/cli_path` Editor Setting), and
  restart the Godot editor.
- **Overlay does not appear** — run coverage once from the dock (or
  `gd-tools test --coverage` in a terminal); data lives in
  `[coverage].output_dir` (default `.gd-tools/coverage/`).
- **Colors look dimmed / "coverage data is stale" banner** — the
  source file changed after the coverage run; re-run coverage to
  refresh. Saving a watched script also refreshes the overlay.
- **A run appears stuck** — press **Stop** to cancel it. The CLI
  process is terminated, and any active run is also terminated when
  the plugin unloads. Stale artifacts from a cancelled run are not
  shown as fresh results.
- **Output looks empty for a failed run** — stdout and stderr are
  drained up to 256 lines per frame; check the Output section and the
  diagnostics lines in the results area for the CLI exit code and
  status.
- **Godot version caveats** — the plugin targets the Godot editor API
  for 4.5+ and is verified against 4.5, 4.6, and 4.7 per the CI
  compatibility matrix. Editor UI behaviors that depend on the
  `CodeEdit`/`ScriptEditor` API may differ slightly between editor
  versions; see the track's manual testing checklist for the
  per-version caveats.

---

## 8. Pre-commit Hooks

The `gd-tools install-hooks` command wires gd-tools into the
[pre-commit](https://pre-commit.com) framework so your format check, lint,
and test suite run automatically on every commit.

### 8.1 Running the Installer

```bash
gd-tools install-hooks
```

Interactive by default: the installer asks you to confirm each hook.

| Prompt | Default | Hook entry |
|---|---|---|
| Install the format hook? | yes | `gd-tools format --check` |
| Install the lint hook? | yes | `gd-tools lint` |
| Install the test hook? | no | `gd-tools test` |

### 8.2 Generated Files

Two files are produced in the project root:

1. **`.pre-commit-hooks.yaml`** - hook metadata for the gd-tools local
   repository (ids, names, entries, `language: system`, and
   `files: \.gd$` filters so only GDScript files trigger the fast hooks).
2. **`.pre-commit-config.yaml`** - a `repos: local:` block referencing the
   three hooks:

```yaml
repos:
- repo: local
  hooks:
  - id: gd-tools-format
    name: gd-tools format --check
    entry: gd-tools format --check
    language: system
    files: \.gd$
  - id: gd-tools-lint
    name: gd-tools lint
    entry: gd-tools lint
    language: system
    files: \.gd$
  - id: gd-tools-test
    name: gd-tools test
    entry: gd-tools test
    language: system
    pass_filenames: false
```

The test hook runs the whole suite via plain `gd-tools test` - any
`[test]` configuration (including `min_coverage`) in `gd-tools.toml`
applies as usual.

### 8.3 Merge Behavior on Re-runs

Re-running `install-hooks` is safe and idempotent:

- gd-tools entries are matched **by id** (`gd-tools-format`,
  `gd-tools-lint`, `gd-tools-test`); drifted entries are corrected in
  place and missing ones are added.
- Foreign hooks (your own or from other repositories) are never touched.
- Previously installed hooks that you deselect are **kept** and reported
  as `Present but not selected`; remove them manually if unwanted.

### 8.4 Non-Interactive and CI Usage

| Invocation | Result |
|---|---|
| `gd-tools install-hooks --non-interactive` | Installs the default pair (format + lint) without prompting. |
| `gd-tools install-hooks --all` | Installs all three hooks. |
| `gd-tools install-hooks --hooks format,lint` | Installs exactly the listed hooks. |
| `gd-tools install-hooks --hooks` (empty) | Nothing to do; exits 1. |

Without a TTY (e.g. in a CI step or piped shell), the installer never
prompts and falls back to the default pair unless `--all` or `--hooks`
is given.

Exit codes: `0` hooks installed or updated; `1` nothing to do (e.g. an
empty selection); `2` config or environment error (bad project root,
malformed `.pre-commit-config.yaml`).
