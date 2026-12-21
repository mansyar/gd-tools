# Fast CLI startup, lazy Click loading, non-blocking update check, and parallel doctor/init — Specification

> Requirements are stable. Once an `FR`, `NFR`, or `AC` ID is approved, do not
> renumber it. If a requirement is removed, mark it `Withdrawn` instead of
> deleting it.

## Overview

Refactor the `gd-tools` CLI hot paths so common commands start and diagnose quickly without changing any user-facing behavior. The track removes eager imports of heavy command and configuration dependencies behind a lazy Click group, switches version metadata to a static module, replaces the synchronous `requests`-based PyPI update check with a non-blocking stdlib refresh, caches Godot version probes, runs `doctor` checks concurrently with an in-process gdtoolkit check, and stops `init` from rewriting byte-identical addon files.

## Problem / Motivation

Every CLI invocation currently pays for imports it does not need. Measured warm `python -m gd_tools.cli --version` is **1,038.4 ms** (1,429.7 ms cold): `addon_check` pulls in `config` (pydantic, rich.table, yaml, tomli_w), eager `commands.*` imports pull in `gdtoolkit`/Lark, `update_check` imports `requests` and performs a synchronous `requests.get(..., timeout=3)` when the cache is stale, and `gd_tools.__init__` calls `importlib.metadata.version`. `gd-tools doctor` takes roughly **3 seconds**, resolving Godot twice and spawning `gdlint --version` / `gdformat --version` subprocesses. `gd-tools init` rewrites identical addon files, churning mtimes and invalidating caches. Users, CI, and agents feel this latency on every command.

## Goals & Success Metrics

- **Goal:** Warm `gd-tools --version` and `--help` reach the Python CLI floor with no network wait.
  - **Metric:** warm startup target **≤ 250 ms** (5x–8x improvement from 1,038 ms) and elimination of the up-to-3,000 ms PyPI stall.
- **Goal:** `gd-tools doctor` resolves environment checks in one fast pass.
  - **Metric:** warm doctor target **≤ 400 ms** (10x–20x improvement from ~3 s), with one Godot resolve and no gdlint/gdformat subprocesses.
- **Goal:** Re-running `init` over an up-to-date project produces no unnecessary file writes.
  - **Metric:** unchanged addon files keep their previous `mtime`; no backup files are created.

## Scope

### In Scope

- Convert `GdToolsGroup` in `src/gd_tools/cli.py` to a lazy Click group importing only the invoked subcommand.
- Replace `importlib.metadata.version` in `src/gd_tools/__init__.py` with a static `_version.py` maintained by Commitizen.
- Extract zero-dependency `find_project_root` / `set_explicit_project_root` into `src/gd_tools/project_root.py`; lazy-import `rich.table`, `yaml`, and `tomli_w` in `config.py`; stop `addon_check` from importing `config`.
- Replace `requests` in `src/gd_tools/update_check.py` with stdlib `urllib.request`; use a fresh-cache read on the command path and a detached non-blocking background refresh for missing/stale cache.
- Cache `godot --version` results in `src/gd_tools/godot.py` keyed by `(path, mtime_ns, size)`.
- In `src/gd_tools/doctor.py`: resolve `GodotInfo` once, check gdtoolkit in-process via `shutil.which` + `importlib.util.find_spec("gdtoolkit")`, and run checks concurrently while preserving output order.
- In `src/gd_tools/init.py`: skip `shutil.copy2` when destination bytes equal bundled bytes for managed addon files.
- Update affected unit tests and developer documentation; remove `requests` from runtime dependencies if it has no remaining source imports.

### Out of Scope

- `RM-28` lint/format/coverage cache hot paths, `ProcessPoolExecutor`, and parallel `gd-tools check`.
- `RM-29` incremental dependency graph / watch mode.
- `RM-30` CI workflow caching, xdist, E2E fixture import cache, and pytest `addopts` changes.
- `RM-26` batched native test workers.
- `RM-31`–`RM-33` static preflight, warm Godot daemon, or Rust core.
- New commands, flags, output formats, JSON envelope schemas, or exit-code changes.

## Functional Requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-1 | `GdToolsGroup` resolves commands lazily via `list_commands` / `get_command`, importing only the invoked subcommand module. `--version`, `--help`, shell completion, unknown commands, bad root options, and root `--json` parse errors keep existing output, stderr/stdout hygiene, and exit codes. | must |
| FR-2 | `gd_tools.__version__` comes from a static `src/gd_tools/_version.py` and never calls `importlib.metadata.version` at import time. The value matches `pyproject.toml` and Commitizen updates it on version bumps. | must |
| FR-3 | `find_project_root` and `set_explicit_project_root` live in zero-dependency `gd_tools.project_root` (stdlib + `gd_tools.errors` only) and remain importable from `gd_tools.config`. `config.py` lazily imports `rich.table`, `yaml`, and `tomli_w`; `addon_check` imports the project-root helper without importing `config`. | must |
| FR-4 | `update_check.py` uses stdlib `urllib.request` only. `check_for_update()` performs no synchronous network I/O: it uses a fresh (< 24 h) cache value for the current notice and, when cache is missing/stale, schedules a detached non-blocking refresh that writes the cache atomically. JSON mode, `GD_TOOLS_NO_UPDATE_CHECK=1`, quiet mode, and version `0.0.0` still suppress the check; all failures remain silent. | must |
| FR-5 | `get_godot_version` caches successful `godot --version` results in-process keyed by `(resolved binary path, mtime_ns, size)`. Repeated resolution of an unchanged binary spawns no second subprocess; a changed path/mtime/size re-probes. Failure modes still raise `GodotNotFoundError` with existing messages. | must |
| FR-6 | `run_doctor` resolves `GodotInfo` at most once per run and shares it between the binary and version checks. `check_gdtoolkit` detects `gdlint`/`gdformat` via `shutil.which` and `importlib.util.find_spec("gdtoolkit")` without spawning `gdlint --version` or `gdformat --version`. Independent doctor checks execute concurrently; result order, names, messages, severities, fix hints, per-check exception handling, and `doctor --fix` behavior stay unchanged. | must |
| FR-7 | Addon installers skip `shutil.copy2` when a destination file already exists with bytes identical to the bundled source: no backup, no mtime change. Modified files still receive a backup and overwrite; missing files are copied; stale-file removal and version stamps behave as before. | must |
| FR-8 | When no `src/` module imports `requests`, remove it from `pyproject.toml` runtime dependencies and refresh developer docs that instruct mocking `requests.get` for update checks (`docs/CONTRIBUTING.md`, `docs/TESTING_STRATEGY.md`, and `docs/TDD.md` dependency references). | should |

## Non-Functional Requirements

| ID | Requirement |
| --- | --- |
| NFR-1 | Warm CLI startup (`gd-tools --version`) target ≤ 250 ms on the reference dev machine (5x–8x from 1,038 ms); no command blocks on PyPI network I/O (eliminates up to 3,000 ms stall). Timings recorded as evidence, not asserted by brittle wall-clock tests. |
| NFR-2 | Warm `gd-tools doctor` target ≤ 400 ms on the reference dev machine (10x–20x from ~3 s); no gdlint/gdformat subprocess spawns and one Godot resolve per run. |
| NFR-3 | Python 3.10+ compatibility; existing flags, exit codes, output formats, JSON envelope/schema, and public import paths remain unchanged; no new runtime dependencies. |
| NFR-4 | Background update refresh never blocks command completion, never writes to stdout/stderr, tolerates offline/timeouts/corrupt cache, and writes cache atomically. |
| NFR-5 | Concurrent doctor execution is deterministic: result list order and contents match the serial implementation; Godot cache access is safe under concurrency. |
| NFR-6 | Cross-platform behavior on Windows, macOS, and Linux, including platform-safe detached process creation and pathlib path handling. |
| NFR-7 | Quality gates stay green: `ruff check src/ tests/`, `black --check src/ tests/`, `CI=true pytest`, line coverage ≥ 80%, branch coverage ≥ 70%. |

## Acceptance Criteria

| ID | Criterion | Verifies |
| --- | --- | --- |
| AC-1 | A test proves `--version` / `--help` import no `gd_tools.commands.*` or `gdtoolkit` module, and invoking one subcommand does not import other command modules. | FR-1, NFR-1 |
| AC-2 | Help lists all commands; `--version` prints `gd-tools <version>`; shell completion still returns commands; unknown command and invalid root option with `--json` emit one JSON envelope with the existing exit code. | FR-1, NFR-3 |
| AC-3 | `gd_tools.__version__` equals `pyproject.toml`'s version; importing `gd_tools` succeeds even when `importlib.metadata.version` is patched to raise. | FR-2 |
| AC-4 | `from gd_tools.config import find_project_root, set_explicit_project_root` still works unchanged; importing `gd_tools.project_root` loads no pydantic/rich/yaml/tomli_w; config rc-generation paths still work with lazy imports. | FR-3, NFR-3 |
| AC-5 | Importing `gd_tools.update_check` does not import `requests`; fresh cache returns the notice without network; stale/missing/corrupt cache triggers exactly one mocked non-blocking refresh and returns `None` immediately; JSON/env/dev suppression triggers no refresh; JSON parse/network errors are silent. | FR-4, NFR-4 |
| AC-6 | Refresh writes a valid cache atomically (temp file + replace) and never raises; CLI output and exit code are unaffected by background refresh activity. | FR-4, NFR-4 |
| AC-7 | Two `get_godot_version` calls against an unchanged binary spawn the version subprocess once; changing path/mtime/size triggers another probe; invalid binary/timeout/parse failures still raise the existing `GodotNotFoundError` messages. | FR-5 |
| AC-8 | `run_doctor` calls `find_godot` at most once; `check_gdtoolkit` never calls `subprocess.run` for gdlint/gdformat and reports installed/missing combinations from `shutil.which` + `find_spec`; checks run concurrently while results retain canonical order; an unexpected exception in one check yields the existing critical `Unexpected error` result without stopping others. | FR-6, NFR-5 |
| AC-9 | Doctor human/JSON output, exit codes, and `doctor --fix` behavior match existing tests, including concurrent-run determinism. | FR-6, NFR-3 |
| AC-10 | Re-running `init` over identical addon files preserves file mtimes and creates no new `.backups/` entries; modified files are still backed up and overwritten; missing files are copied; `_version.txt` is stamped. | FR-7 |
| AC-11 | `requests` is absent from `src/` imports and `[project].dependencies`; developer docs no longer instruct mocking `requests.get` for update-check tests. | FR-8 |
| AC-12 | `ruff check src/ tests/`, `black --check src/ tests/`, and `CI=true pytest` pass; verification evidence records before/after warm `--version` and `doctor` timings meeting NFR-1/NFR-2 targets on the dev machine. | NFR-1, NFR-2, NFR-7 |

## Edge Cases

- `--help`, `--version`, shell completion, and invalid commands when optional command dependencies are not importable.
- Root `--json` with invalid option/unknown command must still emit one envelope and exit with the correct code.
- `GD_TOOLS_NO_UPDATE_CHECK=1`, JSON mode, quiet mode, dev version `0.0.0`, corrupt cache, stale/missing cache, offline network, invalid JSON response.
- Concurrent CLI processes racing to refresh/write cache; partial cache file; detached worker failing to start or being terminated.
- Godot binary replaced in place, removed, symlink target changed, timeout, unparseable version output.
- Doctor check raising an unexpected exception; checks completing out of order; missing gdlint/gdformat executable versus missing `gdtoolkit` module.
- `init` target file identical, modified by user, missing, unreadable; stale bundled addon file removal; backup directory contains prior backups.
- Source checkout where package metadata is not installed; tests patching module-level `__version__`.

## Dependencies

- **Tracks:** none
- **External:** PyPI JSON endpoint (`https://pypi.org/pypi/gd-tools-cli/json`) is already used and remains mocked in tests; no new credentials or services.

## Open Questions & Assumptions

- **Assumption:** The background refresh uses a detached subprocess (`sys.executable -m gd_tools.update_check --refresh`) so it survives short-lived CLI exit; tests mock the spawn helper and never hit the network.
- **Assumption:** Only fresh cache entries (< 24 h) produce an update notice on the current invocation; a stale cache schedules refresh and returns no notice for that command.
- **Assumption:** `src/gd_tools/_version.py` exposes `__version__ = "<version>"`, and Commitizen's `version_files` includes it so version bumps stay in sync with `pyproject.toml`.
- **Assumption:** The Godot version cache is in-process only (no disk cache); invalidation is driven by `(path, mtime_ns, size)`.
- **Assumption:** `requests` has no remaining source consumers after FR-4, so removing it from runtime dependencies is safe.
- **Question:** None blocking.

## References

- [PERFORMANCE_ROADMAP.md](C:/Users/Ansyar/Documents/Upskilling/cli/gd-tools/docs/PERFORMANCE_ROADMAP.md) — RM-27 design, measured baselines, and planned changes
- [conductor/roadmap.md](C:/Users/Ansyar/Documents/Upskilling/cli/gd-tools/conductor/roadmap.md) — RM-27 entry
- [conductor/workflow.md](C:/Users/Ansyar/Documents/Upskilling/cli/gd-tools/conductor/workflow.md) — verification strategy and quality gates
