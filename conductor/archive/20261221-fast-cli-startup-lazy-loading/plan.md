# Fast CLI startup, lazy Click loading, non-blocking update check, and parallel doctor/init — Implementation Plan

> **Branch:** `t3/fast-cli-startup-lazy-loading`
> **Base:** `main` @ `5973e0c44522eca3e6eccbbc827d16081396e665`
>
> Phase states are `pending`, `in_progress`, `verified`, `failed`, or `blocked`.
> Only the primary agent writes this file. Phase subagents report results and the
> primary records them.

## Phase 1: Lazy CLI Loading, Static Version, Lightweight Config Imports

- **Goal:** `--version`/`--help` and command dispatch complete without importing uninvoked command modules or heavy config/version machinery, while preserving CLI behavior and import compatibility.
- **Depends on:** none
- **Covers:** FR-1, FR-2, FR-3, NFR-1, NFR-3, NFR-6, AC-1, AC-2, AC-3, AC-4
- **Touches:** `src/gd_tools/cli.py`, `src/gd_tools/__init__.py`, `src/gd_tools/_version.py`, `src/gd_tools/project_root.py`, `src/gd_tools/config.py`, `src/gd_tools/addon_check.py`, `pyproject.toml`, `tests/unit/test_cli.py`, `tests/unit/test_cli_json.py`, `tests/unit/test_cli_json_payloads.py`, `tests/unit/test_config.py`, `tests/unit/test_addon_check.py`, `tests/unit/test_project_root.py`, `tests/unit/test_version.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_cli.py tests/unit/test_cli_json.py tests/unit/test_cli_json_payloads.py tests/unit/test_config.py tests/unit/test_addon_check.py tests/unit/test_project_root.py tests/unit/test_version.py -q`
- **Status:** verified
**Result:** verified
**Checkpoint:** aefd3a5f
**Evidence:** conductor/tracks/20261221-fast-cli-startup-lazy-loading/verification/phase-1.md

- [x] **P1.T1: Convert root Click group to lazy dispatch** - covers: FR-1
  - [x] **P1.T1.1: Add import-isolation and CLI regression tests** - covers: AC-1, AC-2
  - [x] **P1.T1.2: Implement lazy `list_commands`/`get_command` map preserving `GdToolsGroup.main`/`invoke`** - covers: FR-1, AC-2
- [x] **P1.T2: Replace metadata version lookup with static `_version.py`** - covers: FR-2
  - [x] **P1.T2.1: Create `_version.py`, simplify `__init__.py`, wire Commitizen `version_files`** - covers: FR-2, AC-3
  - [x] **P1.T2.2: Add version consistency/import-isolation tests and keep existing `__version__` patch targets working** - covers: AC-3
- [x] **P1.T3: Extract zero-dependency project root and lazy config imports** - covers: FR-3
  - [x] **P1.T3.1: Move `find_project_root`/`set_explicit_project_root` into `project_root.py` with `config.py` re-exports; update `cli.py` and `addon_check.py` imports** - covers: FR-3, AC-4
  - [x] **P1.T3.2: Lazy-import `rich.table`, `yaml`, and `tomli_w` inside config functions and test import isolation** - covers: FR-3, AC-4

## Phase 2: Non-blocking Stdlib Update Check

- **Goal:** The update check never blocks a command on network I/O, uses stdlib only, refreshes cache asynchronously, and preserves all suppression, output, and exit-code contracts.
- **Depends on:** Phase 1
- **Covers:** FR-4, FR-8, NFR-4, NFR-6, AC-5, AC-6, AC-11
- **Touches:** `src/gd_tools/update_check.py`, `pyproject.toml`, `docs/CONTRIBUTING.md`, `docs/TESTING_STRATEGY.md`, `docs/TDD.md`, `tests/unit/test_update_check.py`, `tests/unit/conftest.py`, `tests/unit/test_cli_json.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_update_check.py tests/unit/test_cli_json.py tests/unit/test_cli.py -q`
- **Status:** verified
**Result:** verified
**Checkpoint:** 3d06457d
**Evidence:** conductor/tracks/20261221-fast-cli-startup-lazy-loading/verification/phase-2.md

- [x] **P2.T1: Implement stdlib fetch and atomic cache refresh worker** — covers: FR-4
  - [x] **P2.T1.1: Replace `requests` with `urllib.request` in `_fetch_latest_version` and make `_write_cache` atomic (temp file + replace)** — covers: FR-4, AC-5, AC-6
  - [x] **P2.T1.2: Add refresh worker entrypoint and detached spawn helper with platform-safe flags** — covers: FR-4, NFR-4, NFR-6
- [x] **P2.T2: Make `check_for_update` non-blocking and preserve suppression rules** — covers: FR-4
  - [x] **P2.T2.1: Read fresh cache for current notice; schedule refresh only when cache is missing/stale/corrupt** — covers: FR-4, AC-5
  - [x] **P2.T2.2: Preserve JSON/quiet/env/dev-version suppression and silent failure behavior** — covers: FR-4, AC-5
- [x] **P2.T3: Rewrite update-check and CLI tests** — covers: FR-4
  - [x] **P2.T3.1: Replace `requests` mocks with urllib/refresh-spawn mocks and cover fresh/stale/corrupt/offline/atomic cases** — covers: AC-5, AC-6
  - [x] **P2.T3.2: Assert no network, output, envelope, or exit-code change from update check** — covers: AC-5, AC-6
- [x] **P2.T4: Remove unused `requests` dependency and refresh developer docs** — covers: FR-8
  - [x] **P2.T4.1: Delete `requests` from `pyproject.toml` runtime dependencies after confirming no `src/` import remains** — covers: FR-8, AC-11
  - [x] **P2.T4.2: Update mocking/dependency references in `docs/CONTRIBUTING.md`, `docs/TESTING_STRATEGY.md`, and `docs/TDD.md`** — covers: FR-8, AC-11

## Phase 3: Godot Version Cache and Parallel In-Process Doctor

- **Goal:** Godot version probes are cached and `doctor` resolves Godot once, checks gdtoolkit without subprocesses, and runs checks concurrently with deterministic output.
- **Depends on:** Phase 1
- **Covers:** FR-5, FR-6, NFR-2, NFR-5, NFR-6, AC-7, AC-8, AC-9
- **Touches:** `src/gd_tools/godot.py`, `src/gd_tools/doctor.py`, `tests/unit/test_godot.py`, `tests/unit/test_doctor.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_godot.py tests/unit/test_doctor.py tests/unit/test_cli.py -q`
- **Status:** verified
**Result:** verified
**Checkpoint:** 240c8e9b
**Evidence:** conductor/tracks/20261221-fast-cli-startup-lazy-loading/verification/phase-3.md

- [x] **P3.T1: Cache `godot --version` by `(path, mtime_ns, size)`** — covers: FR-5
  - [x] **P3.T1.1: Add thread-safe in-process cache with invalidation when path or file stats change** — covers: FR-5, AC-7, NFR-5
  - [x] **P3.T1.2: Wire cache into `get_godot_version`/`find_godot` while preserving `GodotNotFoundError` messages** — covers: FR-5, AC-7
- [x] **P3.T2: Resolve Godot once, check gdtoolkit in-process, run doctor checks concurrently** — covers: FR-6
  - [x] **P3.T2.1: Resolve `GodotInfo` once in `run_doctor` and share it with binary/version checks while keeping standalone helpers working** — covers: FR-6, AC-8
  - [x] **P3.T2.2: Replace `gdlint --version`/`gdformat --version` subprocess checks with `shutil.which` + `importlib.util.find_spec("gdtoolkit")` and update tests** — covers: FR-6, AC-8, AC-9
  - [x] **P3.T2.3: Run independent checks concurrently, preserve canonical result order and per-check exception isolation** — covers: FR-6, AC-8, AC-9, NFR-5

## Phase 4: Idempotent Init Copies and Full Regression Gate

- **Goal:** `init` avoids rewriting byte-identical addon files, and the full static/unit/integration/e2e suite passes with before/after performance evidence recorded.
- **Depends on:** Phase 2, Phase 3
- **Covers:** FR-7, NFR-7, AC-10, AC-12
- **Touches:** `src/gd_tools/init.py`, `tests/unit/test_init.py`, `tests/integration/test_init_integration.py`
- **Verification:** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest`
- **Status:** verified
**Result:** verified
**Checkpoint:** a3d42f9e
**Evidence:** conductor/tracks/20261221-fast-cli-startup-lazy-loading/verification/phase-4.md

- [x] **P4.T1: Skip `shutil.copy2` for byte-identical addon files** — covers: FR-7
  - [x] **P4.T1.1: Update coverage, native-test, and editor installers to skip copy when destination bytes equal bundled bytes** — covers: FR-7, AC-10
  - [x] **P4.T1.2: Preserve backup-on-diff, overwrite-on-diff, missing-file copy, stale removal, and version stamping** — covers: FR-7, AC-10
  - [x] **P4.T1.3: Add tests for preserved mtime, no backup on identical re-init, and backup/overwrite on changed file** — covers: AC-10
