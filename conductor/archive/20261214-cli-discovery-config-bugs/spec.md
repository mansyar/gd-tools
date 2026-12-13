# Fix critical CLI, file discovery, and config-generation bugs — Specification

> Requirements are stable. Once an `FR`, `NFR`, or `AC` ID is approved, do not
> renumber it. If a requirement is removed, mark it `Withdrawn` instead of
> deleting it.

## Overview

This track fixes eight correctness bugs across `gd-tools`'s CLI commands, shared `.gd` file discovery, standalone config generation, diagnostics, migration, and version detection. All eight defects were verified on `main` (v0.10.0) and directly break core promises — including pre-commit hooks, standalone `gdformat` compatibility, CI exit codes, and `--project` support.

## Problem / Motivation

Today on `main`:
- Passing a single `.gd` file to `gd-tools lint`, `gd-tools format`, or any generated `pre-commit` hook checks **0 files** and exits `0`.
- `gd-tools init` generates a plain-text `gdformatrc` that crashes bare `gdformat` with `TypeError`.
- `gd-tools clean --snapshots` deletes snapshots and then prints `"Nothing was deleted"`.
- `gd-tools lint` and `gd-tools format` ignore `--project` when invoked without explicit paths, and `lint_runner` writes skip warnings to `stdout` (corrupting `--report-format json`).
- `gd-tools format` skips `gdtoolkit`'s formatting safety checks and exits `0` even when files fail to parse.
- `gd-tools doctor` exits `1` on optional warning-severity checks (e.g., missing Editor Plugin), skips Pydantic schema validation on `gd-tools.toml`, and reads `project.godot` without explicit UTF-8 encoding.
- `gd-tools migrate` crashes with an unhandled traceback outside a project and prints legacy aliases once per unsupported construct instead of once per suite.
- `gd-tools version` ignores `[godot].binary` in `gd-tools.toml`.

## Goals & Success Metrics

- **Goal:** Restore trustworthy, CI-safe behavior across `lint`, `format`, `init`, `clean`, `doctor`, `migrate`, `version`, and `pre-commit` hooks.
- **Metric:** Every bug has a failing-before / passing-after regression test; `ruff check src/ tests/`, `black --check src/ tests/`, and `CI=true pytest` pass with project coverage gates met (line >= 80%, branch >= 70%).

## Scope

### In Scope

1. Single-file support with exclude filtering in `file_discovery.discover_gd_files()`.
2. Valid YAML `gdformatrc` generation in `config.gdformatrc_content()` / `generate_gdformatrc()`.
3. `snapshots` flag handling in `commands/clean.py` inventory detection.
4. Project-root default path resolution (`--project`) in `lint` / `format`, and routing `lint_runner` skip warnings to `stderr`.
5. `gdtoolkit.formatter.check_formatting_safety()` enforcement and exit-code `1` on parse/safety/I/O errors in `format_runner` / `commands/format.py`.
6. Critical-only exit-code evaluation, Pydantic `GdToolsConfig` validation in `check_gd_tools_toml()`, and UTF-8 `project.godot` reading in `doctor.py`.
7. Wrapping `find_project_root()` in `commands/migrate.py` and fixing the alias loop indentation in `migration/reporter.py`.
8. Loading `[godot].binary` from `load_config()` in `version.collect_versions()`.

### Out of Scope

- New CLI commands or flags (`check`, `doctor --fix`, `addons update`, JSON/SARIF parity — tracked in `RM-9`).
- Native test runtime, coverage instrumentation, editor plugin, or test-suite pruning (`RM-2`, `RM-3`, `RM-5`, `RM-6`).
- Parallel/cached lint & format (`RM-10`).

## Bug Details

- **Reproduction steps:**
  1. `gd-tools lint scripts/player.gd` or `gd-tools format --check scripts/player.gd` (or any `pre-commit` hook run).
  2. `gd-tools init` followed by bare `gdformat --check scripts/`.
  3. `gd-tools clean --snapshots` with existing `.gd-tools/snapshots/`.
  4. `gd-tools --project /other/project lint` (or `format --check`) from an unrelated CWD; `gd-tools lint --report-format json` with an unreadable `.gd` file.
  5. `gd-tools format --check broken.gd` (syntax error) or formatting an edge-case file triggering a safety violation.
  6. `gd-tools doctor` in a project without `addons/gd-tools-editor/`, with an unknown key in `gd-tools.toml`, or with non-ASCII UTF-8 in `project.godot` under cp1252.
  7. `gd-tools migrate` outside a Godot project; rendering a `SuiteReport` with >= 2 unsupported hits and >= 1 alias hit.
  8. `gd-tools version` in a project whose Godot binary is only specified in `gd-tools.toml` `[godot].binary`.
- **Expected behavior:** Single files are discovered (respecting excludes); `gdformatrc` is valid YAML accepted by bare `gdformat`; `clean --snapshots` reports deletion; `lint`/`format` honor `--project` and emit warnings to `stderr`; `format` runs safety checks and exits `1` on errors; `doctor` exits `0` when only warnings fail, validates `gd-tools.toml` via Pydantic, and reads `project.godot` as UTF-8; `migrate` exits `2` cleanly outside a project and prints aliases once per suite; `version` honors `[godot].binary`.
- **Actual behavior:** `os.walk` returns `[]` on files; `gdformatrc` is newline-separated text crashing `gdformat`; `inventory` omits `snapshots`; `lint`/`format` hardcode `["."]` and `lint_runner` prints warnings to `stdout`; `format` omits safety checks and exits `0` on parse errors; `doctor` fails exit code on warnings, only runs `tomllib.load()`, and uses platform default encoding; `migrate` raises unhandled `ConfigError` and nests alias printing inside `for hit in suite.unsupported:`; `version` constructs bare `GodotConfig()`.
- **Root-cause hypothesis:** Verified directly in `src/gd_tools/file_discovery.py:51`, `src/gd_tools/config.py:407-416`, `src/gd_tools/commands/clean.py:168`, `src/gd_tools/lint_runner.py:172-205`, `src/gd_tools/format_runner.py:70-133`, `src/gd_tools/commands/format.py:31-73`, `src/gd_tools/doctor.py:395-590`, `src/gd_tools/commands/migrate.py:44`, `src/gd_tools/migration/reporter.py:61-67`, and `src/gd_tools/version.py:32`.
- **Regression test:** Dedicated unit/CLI regression tests for each of `AC-1`–`AC-10` that fail before the fix and pass after.

## Functional Requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-1 | `discover_gd_files(path, excludes=None)` accepts a single file path as well as a directory. If `path` is an existing `.gd` file (case-insensitive) and does not match `excludes` (bare directory component in its path segments or normalized path prefix), return `[path]`; otherwise return `[]`. Non-`.gd` or missing paths return `[]`. | must |
| FR-2 | `gdformatrc_content(config)` and `generate_gdformatrc(config, project_root)` emit valid YAML matching bare `gdformat`'s config schema: `excluded_directories` as a YAML set (`!!set`) and `line_length` set to `config.format.max_line_length`. | must |
| FR-3 | `commands/clean.py` includes `snapshots` when computing `inventory` so `gd-tools clean --snapshots` (and `--snapshots --dry-run`) renders removal output instead of the inventory view. | must |
| FR-4 | When `gd-tools lint` or `gd-tools format` is called without explicit `paths`, default discovery uses the resolved project root (`find_project_root()`, honoring `--project`/`-p`), falling back to `["."]` when outside a Godot project. | must |
| FR-5 | `lint_runner.run_lint()` writes file-skip warnings (`OSError`, `UnicodeDecodeError`) to `stderr` rather than `stdout`, keeping `--report-format json` and `--report-format github-actions` stdout clean. | must |
| FR-6 | `format_runner.run_format()` runs `gdtoolkit.formatter.check_formatting_safety()` whenever `formatted_code != original_code`, catches safety violations (`TreeInvariantViolation`, `FormattingStabilityViolation`, `CommentPersistenceViolation`) alongside `LarkError`/`OSError`/`UnicodeDecodeError` with stderr diagnostics, leaves the original file untouched on error, and `commands/format.py` exits `1` whenever `result.files_skipped > 0` across default, `--check`, and `--diff` modes (never misreporting `"No .gd files found."` when files were discovered and skipped). | must |
| FR-7 | `doctor.run_doctor()` computes `all_passed` from critical checks only (`all(c.passed or c.severity != "critical" for c in checks)`), so warning-severity checks (e.g., missing optional Editor Plugin or Coverage Addon) display a warning indicator with their fix hint without causing exit `1`. | must |
| FR-8 | `doctor.check_gd_tools_toml()` validates parsed TOML against `GdToolsConfig.model_validate()`, reporting schema/key/type errors as critical failures with actionable fix hints; `doctor.check_autoload()` reads `project.godot` with `encoding="utf-8"`. | must |
| FR-9 | `commands/migrate.py` wraps `find_project_root()` inside its `try ... except (ConfigError, MigrationScanError)` handler (clean stderr error, exit `2`), and `migration/reporter.py` dedents `if suite.aliases:` out of the `for hit in suite.unsupported:` loop so aliases print once per suite. | must |
| FR-10 | `version.collect_versions()` loads `GdToolsConfig` via `load_config()` (falling back to `GodotConfig()` on `ConfigError`) and passes `config.godot` to `find_godot()`, honoring `[godot].binary` and `--project`. | must |

## Non-Functional Requirements

| ID | Requirement |
| --- | --- |
| NFR-1 | All existing passing unit and integration tests remain green (updating only tests whose expectations codified the old broken behavior, e.g., plain-text `gdformatrc` or warning-failing `doctor`). |
| NFR-2 | Cross-platform path handling (Windows `\` and POSIX `/`) is preserved in single-file exclude matching and UTF-8 file I/O. |
| NFR-3 | Code adheres to `ruff`, `black`, and project type-hint/docstring standards in `conductor/product-guidelines.md`. |

## Acceptance Criteria

| ID | Criterion | Verifies |
| --- | --- | --- |
| AC-1 | Passing a single non-excluded `.gd` file to `discover_gd_files()`, `gd-tools lint <file>`, and `gd-tools format --check <file>` discovers and checks that file; passing a `.gd` file under an excluded directory (e.g., `addons/foo/bar.gd` or a path-prefix exclude) returns `[]` and skips it; passing a `.txt` or nonexistent path returns `[]`. | FR-1 |
| AC-2 | `gdformatrc_content()` produces valid YAML mapping containing `excluded_directories` and `line_length`; invoking bare `gdformat` (or its config loader `_load_config_file_or_default`) on the generated file succeeds without error and applies the configured excludes and line length. | FR-2 |
| AC-3 | `gd-tools clean --snapshots` deletes `.gd-tools/snapshots/` and outputs removal summary (not `"Nothing was deleted"`); `--snapshots --dry-run` previews removal without deleting. | FR-3 |
| AC-4 | Running `gd-tools --project <dir> lint` and `gd-tools --project <dir> format --check` from a different working directory discovers and checks `.gd` files inside `<dir>`. | FR-4 |
| AC-5 | When a `.gd` file raises `OSError`/`UnicodeDecodeError` during `gd-tools lint --report-format json`, `stdout` is valid JSON and the skip warning is written to `stderr`. | FR-5 |
| AC-6 | When a `.gd` file triggers `LarkError`, a `gdtoolkit` safety violation, or `OSError`/`UnicodeDecodeError`, `gd-tools format`, `format --check`, and `format --diff` print an error/warning to `stderr`, leave the file unmodified, do not print `"No .gd files found."`, and exit `1`. | FR-6 |
| AC-7 | `gd-tools doctor` exits `0` when all `critical` checks pass even if warning-severity checks (`Editor Plugin`, `Coverage Addon`) fail (still rendering warning status and fix hints); any `critical` failure still exits `1`. | FR-7 |
| AC-8 | `check_gd_tools_toml()` returns a critical failure on valid TOML with unknown keys or invalid values (e.g., `runtime = "gut"` or invalid types); `check_autoload()` succeeds on a `project.godot` containing non-ASCII UTF-8 characters. | FR-8 |
| AC-9 | `gd-tools migrate` run outside a Godot project exits `2` with `Error: ...` on `stderr` and no traceback; `render_migration_report()` for a suite with 2 unsupported hits and 1 alias prints the `"Legacy aliases"` heading exactly once. | FR-9 |
| AC-10 | `collect_versions()` / `gd-tools version` resolves Godot using `[godot].binary` from `gd-tools.toml` (including via `--project`), and falls back to `GodotConfig()` outside a project. | FR-10 |

## Edge Cases

- **Single file with relative vs absolute paths:** Bare exclude entries (e.g., `addons`) match any parent directory component of the file path; path-prefix excludes (e.g., `scripts/generated`) match relative to CWD or normalized path components cleanly on Windows and POSIX.
- **Duplicate file paths passed on CLI:** `gd-tools lint a.gd a.gd` deduplicates files cleanly via `dict.fromkeys`.
- **Format safety check in `--check` and `--diff` modes:** Safety check runs whenever `formatted_code != original_code` across all modes, so `--check` catches files that `gdformat` cannot safely format.
- **`gd-tools doctor` quiet mode:** In `--quiet` mode, `result.all_passed` (critical-only) drives `"All checks passed"` vs `"Some checks failed"` and exit code `0` vs `1`.
- **`gd-tools version` with malformed `gd-tools.toml`:** `ConfigError` during `load_config()` falls back cleanly to `GodotConfig()` so `gd-tools version` still prints version info rather than crashing.
- **Pre-existing unrelated test failures on `main`:** Known `RM-6` failures (`tests/unit/test_version.py::test_package_version_is_0_8_0`, `tests/unit/test_schema.py::test_checked_in_schema_snapshot_is_current`, `NO_COLOR=1` ANSI tests) are out of scope; verification checks all touched test suites and notes pre-existing unrelated `RM-6` failures if encountered.

## Dependencies

- **Tracks:** none
- **External:** none (uses already-installed `gdtoolkit`, `pyyaml`, `pydantic`, `click`, `rich`)

## Open Questions & Assumptions

- **Assumption:** `gdformatrc` serializes `excluded_directories` (as a YAML set, matching `gdlintrc` and `gdtoolkit.formatter.DEFAULT_CONFIG`) and `line_length` (from `config.format.max_line_length`); `use_spaces` and `safety_checks` are omitted so bare `gdformat` uses its defaults unless `gd-tools.toml` adds those keys in a future track.
- **Assumption:** In `format_runner.py`, `files_checked` continues to reflect successfully checked files while `files_skipped` counts parse/safety/I/O failures; `commands/format.py` checks `result.files_skipped > 0` before printing `"No .gd files found."` and exits `1` when any file was skipped.

## References

- Roadmap item `RM-1` in `conductor/roadmap.md`
