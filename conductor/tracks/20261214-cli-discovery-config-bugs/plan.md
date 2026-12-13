# Fix critical CLI, file discovery, and config-generation bugs — Implementation Plan

> **Branch:** `fix/20261214-cli-discovery-config-bugs`
> **Base:** `main` @ `9b5b1266e5c8f599acf0494c53d9bba95eba63e8`
>
> Phase states are `pending`, `in_progress`, `verified`, `failed`, or `blocked`.
> Only the primary agent writes this file. Phase subagents report results and the
> primary records them.
>
> *Pre-existing baseline note:* Two unrelated unit tests on `main`
> (`tests/unit/test_version.py::test_package_version_is_0_8_0` and
> `tests/unit/test_schema.py::test_checked_in_schema_snapshot_is_current`) are
> pre-existing failures tracked in `RM-6`; do not modify `pyproject.toml`,
> `schema.py`, or those unrelated tests in this track.

## Phase 1: File Discovery & Standalone `gdformatrc` Generation

- **Goal:** Support single `.gd` file discovery with exclude filtering and generate bare-`gdformat`-compatible YAML `gdformatrc` files.
- **Depends on:** none
- **Covers:** FR-1, FR-2, NFR-1, NFR-2, NFR-3, AC-1, AC-2
- **Touches:** `src/gd_tools/file_discovery.py`, `src/gd_tools/config.py`, `src/gd_tools/init.py`, `tests/unit/test_file_discovery.py`, `tests/unit/test_config.py`, `tests/unit/test_init.py`, `tests/unit/test_pre_commit.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_file_discovery.py tests/unit/test_config.py tests/unit/test_init.py tests/unit/test_pre_commit.py tests/integration -q`
- **Status:** pending

- [ ] **P1.T1: Support single-file paths with exclude filtering in `discover_gd_files()`** — covers: FR-1, AC-1
  - [ ] **P1.T1.1: Write failing unit tests for single `.gd` file discovery (non-excluded, bare-dir excluded, path-prefix excluded, `.GD` uppercase, non-`.gd`, nonexistent, Windows/POSIX paths)**
  - [ ] **P1.T1.2: Implement single-file path handling and exclude checks in `src/gd_tools/file_discovery.py`**
- [ ] **P1.T2: Generate bare-`gdformat`-compatible YAML in `gdformatrc_content()`** — covers: FR-2, AC-2
  - [ ] **P1.T2.1: Update/add unit tests in `tests/unit/test_config.py` and `tests/unit/test_init.py` verifying YAML `excluded_directories` + `line_length` and compatibility with `gdtoolkit.formatter`'s config loader**
  - [ ] **P1.T2.2: Update `gdformatrc_content()` / docstring in `src/gd_tools/config.py` and stale comment in `src/gd_tools/init.py`**

<!--
The primary appends after acceptance:
**Result:** verified
**Checkpoint:** <short-sha>
**Evidence:** conductor/tracks/20261214-cli-discovery-config-bugs/verification/phase-1.md
-->

## Phase 2: `clean`, `lint`, and `format` CLI Correctness

- **Goal:** Fix `clean --snapshots` rendering, `--project` default root resolution in `lint`/`format`, stderr warning routing in `lint_runner`, and formatting safety checks + exit-code `1` error handling in `format`.
- **Depends on:** Phase 1
- **Covers:** FR-3, FR-4, FR-5, FR-6, NFR-1, NFR-2, NFR-3, AC-3, AC-4, AC-5, AC-6
- **Touches:** `src/gd_tools/commands/clean.py`, `src/gd_tools/commands/lint.py`, `src/gd_tools/lint_runner.py`, `src/gd_tools/commands/format.py`, `src/gd_tools/format_runner.py`, `tests/unit/test_cli_clean.py`, `tests/unit/test_lint_runner.py`, `tests/unit/test_format_runner.py`, `tests/unit/test_cli.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_cli_clean.py tests/unit/test_lint_runner.py tests/unit/test_format_runner.py tests/unit/test_cli.py tests/integration -q`
- **Status:** pending

- [ ] **P2.T1: Fix `clean --snapshots` inventory flag** — covers: FR-3, AC-3
  - [ ] **P2.T1.1: Write failing CLI regression tests in `tests/unit/test_cli_clean.py` for `clean --snapshots` and `clean --snapshots --dry-run`**
  - [ ] **P2.T1.2: Include `snapshots` in the `inventory` check in `src/gd_tools/commands/clean.py`**
- [ ] **P2.T2: Resolve `--project` root in `lint`/`format` defaults and route `lint_runner` warnings to `stderr`** — covers: FR-4, FR-5, AC-4, AC-5
  - [ ] **P2.T2.1: Write failing unit/CLI tests for `--project <dir> lint`, `--project <dir> format --check`, single-file CLI invocations, and `lint --report-format json` stdout cleanliness on unreadable files**
  - [ ] **P2.T2.2: Default empty `paths` to `find_project_root()` (fallback `["."]`) in `lint`/`format` and send `lint_runner.py` skip warnings to `stderr`**
- [ ] **P2.T3: Enforce `check_formatting_safety()` and exit `1` on parse/safety/I/O errors in `format`** — covers: FR-6, AC-6
  - [ ] **P2.T3.1: Write failing unit/CLI tests for parse errors, `gdtoolkit` safety violations, and I/O errors across default, `--check`, and `--diff` modes (including all-files-skipped case)**
  - [ ] **P2.T3.2: Invoke `gdtoolkit.formatter.check_formatting_safety()` in `src/gd_tools/format_runner.py` and update `src/gd_tools/commands/format.py` to exit `1` whenever `files_skipped > 0` without printing `"No .gd files found."`**

<!--
The primary appends after acceptance:
**Result:** verified
**Checkpoint:** <short-sha>
**Evidence:** conductor/tracks/20261214-cli-discovery-config-bugs/verification/phase-2.md
-->

## Phase 3: `doctor`, `migrate`, and `version` Reliability

- **Goal:** Fix `doctor` critical-only exit codes, Pydantic config validation, and UTF-8 `project.godot` reading; fix `migrate` outside-project error handling and alias rendering; and honor `[godot].binary` in `version`.
- **Depends on:** none
- **Covers:** FR-7, FR-8, FR-9, FR-10, NFR-1, NFR-2, NFR-3, AC-7, AC-8, AC-9, AC-10
- **Touches:** `src/gd_tools/doctor.py`, `src/gd_tools/commands/migrate.py`, `src/gd_tools/migration/reporter.py`, `src/gd_tools/version.py`, `tests/unit/test_doctor.py`, `tests/unit/test_migration_reporter.py`, `tests/unit/test_cli_migrate.py`, `tests/unit/test_version.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_doctor.py tests/unit/test_migration_reporter.py tests/unit/test_cli_migrate.py tests/unit/test_version.py -k "not test_package_version_is_0_8_0" tests/integration -q`
- **Status:** pending

- [ ] **P3.T1: Fix `doctor` critical-only exit code, Pydantic schema validation, and UTF-8 `project.godot` read** — covers: FR-7, FR-8, AC-7, AC-8
  - [ ] **P3.T1.1: Update/add unit tests in `tests/unit/test_doctor.py` for warning-only exit `0`, critical failure exit `1`, invalid `gd-tools.toml` schema/keys, and non-ASCII UTF-8 `project.godot`**
  - [ ] **P3.T1.2: Update `run_doctor()`, `check_gd_tools_toml()`, and `check_autoload()` in `src/gd_tools/doctor.py`**
- [ ] **P3.T2: Catch `ConfigError` in `commands/migrate.py` and deduplicate alias rendering in `migration/reporter.py`** — covers: FR-9, AC-9
  - [ ] **P3.T2.1: Add failing tests in `tests/unit/test_cli_migrate.py` (outside-project exit `2`, no traceback) and `tests/unit/test_migration_reporter.py` (multi-unsupported + alias suite)**
  - [ ] **P3.T2.2: Move `find_project_root()` inside `try ... except` in `src/gd_tools/commands/migrate.py` and dedent `if suite.aliases:` in `src/gd_tools/migration/reporter.py`**
- [ ] **P3.T3: Honor `[godot].binary` from `load_config()` in `version.collect_versions()`** — covers: FR-10, AC-10
  - [ ] **P3.T3.1: Add failing unit tests in `tests/unit/test_version.py` verifying `[godot].binary` resolution and `ConfigError` fallback to `GodotConfig()`**
  - [ ] **P3.T3.2: Update `collect_versions()` in `src/gd_tools/version.py` to load config via `load_config()` with fallback to `GodotConfig()`**

<!--
The primary appends after acceptance:
**Result:** verified
**Checkpoint:** <short-sha>
**Evidence:** conductor/tracks/20261214-cli-discovery-config-bugs/verification/phase-3.md
-->
