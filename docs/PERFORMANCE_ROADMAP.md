# Performance Roadmap (v1.x+ — Path to 100x Faster Everything)

**Date:** 2026-12-21
**Baseline:** `main` @ `ad029ed3` (`v1.0.0`), measured read-only on Windows (Python 3.13 `.venv`, Godot `4.8.stable.official.6b1d9928d`) against the 14 bundled `.gd` files (9,635 LOC, 312.5 KB).
**Related:** [`conductor/roadmap.md`](../conductor/roadmap.md) (`RM-26`–`RM-33`)

> This document stores the measured baselines, exact `file:line` bottlenecks, and implementation scope backing the performance entries in `conductor/roadmap.md`. It tracks intent and design details, not live task state.

---

## 1. Executive Summary & Hard Physical Floors

| Workflow / Metric | Current Baseline | Realistic Ceiling | Primary Lever | Hard Physical Floor |
| --- | --- | --- | --- | --- |
| Multi-suite `gd-tools test` (50–200 suites) | 40–160 s (801.6 ms boot × N) | **20x–100x** (1–3 s) | `RM-26`: batched multi-suite workers + smart import cache + flat-array coverage | 1× Godot headless boot (~800 ms Win, ~200–400 ms Linux) |
| Watch / edit-test inner loop (`--watch` / `--changed`) | 2–5 s/save | **50x–150x** (15–60 ms/save) | `RM-29` + `RM-32`: incremental `DependencyGraph` + persistent warm Godot daemon | GDScript `reload()` + test execution (~10–30 ms) |
| Cold `lint` / `format` / coverage plan gen | 4,042 LOC/s (single-core Lark) | **6x–12x** (Python) / **100x–500x** (Rust) | `RM-28` (`ProcessPoolExecutor`) / `RM-33` (Rust/PyO3 core) | Disk I/O + native parse (~1–5M LOC/s) |
| Warm-cache `lint` / `format` (500 files) | ~1.7–2.5 s | **15x–40x** (50–100 ms) | `RM-27` + `RM-28`: lazy imports + cached `_tool_versions()` + single-manifest cache | Python startup + `os.stat` × N (~40–80 ms) |
| CLI startup (`--version`, `--help`, fast cmds) | 1,038 ms warm / 1,430–2,386 ms cold | **5x–8x** Python (~130–200 ms) / **50x–100x** native | `RM-27` (Python lazy load) / `RM-33` (native launcher) | CPython + `click` (~150–195 ms on Windows) |
| `gd-tools doctor` | ~2.5–3.5 s | **10x–20x** (~180–250 ms) | `RM-27`: dedupe `find_godot()`, in-process `gdtoolkit` check, parallel checks | 1× `godot --version` cold (~67 ms) |
| CI (`ci.yml` + `e2e-nightly.yml`) | ~15–25 min wall / ~150+ runner-min | **4x–8x wall** (~3–5 min) | `RM-30`: Godot `actions/cache`, session-imported E2E fixture, `xdist`, `uv` | Slowest sharded E2E test + runner boot |

**Key Amdahl Limits:**
- Pure-Python CLI startup cannot beat **~120–195 ms** on Windows (measured `python -c "import click"` = **195.5 ms**). Sub-20 ms requires a compiled native entrypoint (`RM-33`).
- Single-suite cold `gd-tools test` cannot beat a bare Godot boot (**801.6 ms** median on Windows). Beating it requires either batching N suites into K workers (`RM-26`) or keeping a warm Godot daemon alive (`RM-32`).

---

## 2. Roadmap Track Specifications

<a id="rm-26"></a>
### RM-26 — Batched multi-suite native test workers, smart import cache, and flat-array coverage collector

- **Type / Priority / Effort:** `feature` / `high` / `M` (1–2 weeks)
- **Expected speedup:** **20x–100x** multi-suite `gd-tools test` (100 suites: 80 s → ~1.5–3 s); **10x–50x** coverage startup & edit-test import stage; **5x–15x** instrumented tight loops
- **Bottlenecks & exact locations:**
  1. **One Godot process per suite (sequential default):** `src/gd_tools/addons/gd-tools-test/gd_tools_test_runner.gd:70-85` already loops `for suite_data in suites: await _run_suite(suite_data)`, yet `src/gd_tools/native_test/orchestrator.py:354,662-667,713` wraps one suite per manifest (`suites=[suite]`) and defaults to `parallel=None`.
  2. **`import_cache.py` hashes every binary asset and invalidates on any `.gd` body edit:** `src/gd_tools/native_test/import_cache.py:40-73,128-130` SHA-256 hashes `.png`/`.wav`/`.mp3`/`.ogg`/`.glb`/`.fbx`/`.gd`/`.tscn`/`.tres` with no `(mtime_ns, size)` fast-path, and hashing full `.gd` files triggers `godot --headless --import` on comment/body edits.
  3. **Whole-project re-instrumentation per suite:** `src/gd_tools/addons/gd-tools-test/gd_tools_native_coverage.gd:77-78,146-164` reloads and transforms every file in the plan inside every suite subprocess.
  4. **O(S × L) & O(L²) instrumentation bugs:** `src/gd_tools/addons/gd-tools-coverage/coverage_core.gd:391` (`PackedStringArray.insert()`), `:395-406` (`_offset_of` splits full source per operand), `:444-460`, `:509-530` (loop `result += ...`).
  5. **Hot-loop `hit()` overhead:** `gd_tools_native_coverage.gd:84-88` → `coverage_core.gd:61-67` performs 2 static GDScript calls + 3–4 nested Dictionary lookups per executed line.
  6. **Runner stalls & per-event file I/O:** `gd_tools_test_runner.gd:542,675,783` (unconditional `await process_frame` even without integration scenes) and `:1063-1079` (re-opens/seeks/closes NDJSON file per event).
- **Planned changes:**
  - Batch compatible headless unit suites across `K = min(cpu_count, ceil(N / batch_size))` worker processes; keep `--isolate=suite` opt-out, per-suite `ISOLATED = true` marker, and automatic single-suite retry on crash/hang.
  - Add `(mtime_ns, size)` fast-stat index with SHA-256 fallback in `import_cache.py`; hash only `.gd` declarations affecting `.godot/global_script_class_cache.cfg` (`class_name`, `extends`, `@icon`, `tool`/`@tool`).
  - Pre-compute & cache instrumented source in Python alongside `plan.json` (and/or instrument only files reachable from the worker's suites via `DependencyGraph`).
  - Replace nested Dictionary hit tracking with flat `Array[PackedInt64Array]` (`_hits[file_id][line_id] += 1`).
  - Precompute `line_offsets` and use linear builder in `coverage_core.gd` for playtest/fallback mode.
  - Keep a single open `FileAccess` handle for NDJSON events and skip unnecessary `await process_frame` stalls when no scene/deferred queue is active.
- **Touches:** `src/gd_tools/native_test/orchestrator.py`, `command.py`, `discovery.py`, `import_cache.py`, `src/gd_tools/coverage/plan_generator.py`, `src/gd_tools/addons/gd-tools-test/gd_tools_test_runner.gd`, `gd_tools_native_coverage.gd`, `src/gd_tools/addons/gd-tools-coverage/coverage_core.gd`, `coverage.gd`
- **Accepted debt & follow-up mapping (2026-12-22):** RM-26 shipped with accepted follow-up debt recorded in its archive:
  - **F9 per-worker integrity-hash cost** (`gd_tools_native_coverage.gd:194`, `coverage.gd:362`): each worker re-hashes every source file with `FileAccess.get_sha256` to validate `raw_sha256`; retained fail-closed for unvalidated callers and deferred to downstream performance work in `RM-31`/`RM-32` (a Python-validated metadata trust contract belongs with the preflight fast-path and warm-daemon work) as noted in `conductor/archive/20261222-batched-native-test-workers/review.md` (Low F9).
  - **Remaining NFR-1 performance gaps** (`conductor/archive/20261222-batched-native-test-workers/verification/benchmarks.md`): cold batching 10.91x vs >=20x, end-to-end import-stage 3.0–5.3x vs 10x–50x, coverage startup/edit 3.42x (native activation 1.02x), and coverage hit loop 1.37x vs >=5x. These gaps map to `RM-31` (cold preflight/discovery overhead for standard unit suites), `RM-32` (persistent warm daemon and startup/import latency), and `RM-33` (native GDScript core for instrumentation and startup hot paths). No new GitHub issue is opened; this cross-reference is the tracking record.

---

<a id="rm-27"></a>
### RM-27 — Fast CLI startup, lazy Click loading, non-blocking update check, and parallel doctor/init

- **Type / Priority / Effort:** `refactor` / `high` / `S` (1–3 days)
- **Expected speedup:** **5x–8x** CLI startup (1,038 ms → ~150–200 ms warm; eliminates up to 3,000 ms PyPI stall); **10x–20x** `gd-tools doctor` (~3 s → ~200 ms)
- **Measured `-X importtime` breakdown (warm):**
  - `python -m gd_tools.cli --version`: **1,038.4 ms** warm / **1,429.7 ms** cold
  - `gd_tools.addon_check` → `gd_tools.config`: **260.9 ms** (`pydantic` 44.4 ms, `rich.table` 55.5 ms, `yaml`, `tomli_w`)
  - `gd_tools.commands.*` eager imports: **367+ ms** (`commands/check.py` alone is **222.4 ms** via `gdtoolkit`/`lark` 92.7 ms + `native_test.command` 79.1 ms)
  - `gd_tools.update_check` → `requests`: **152.7 ms** warm / **333.7 ms** cold (+ synchronous `requests.get(..., timeout=3)` at `update_check.py:53-56,98-103`)
  - `gd_tools.__init__` → `importlib.metadata`: **151.9 ms** (`__init__.py:3-8`)
- **Planned changes:**
  - Convert `GdToolsGroup` in `src/gd_tools/cli.py:194-474` to a lazy Click group (`list_commands` / `get_command`) importing only the invoked subcommand.
  - Replace `importlib.metadata.version("gd-tools-cli")` in `src/gd_tools/__init__.py` with a static `_version.py` managed by Commitizen (`pyproject.toml`).
  - Extract zero-dependency `find_project_root` into `src/gd_tools/project_root.py`; lazy-import `rich.table`, `yaml`, and `tomli_w` in `config.py`.
  - Replace `requests` in `update_check.py` with stdlib `urllib.request` and refresh the 24h cache in a detached background thread/subprocess (never block the current command).
  - Cache `godot --version` in `src/gd_tools/godot.py:38-86` keyed by `(path, mtime_ns, size)`.
  - In `src/gd_tools/doctor.py:98-200,575-611`: resolve `GodotInfo` once (instead of twice at `:108` and `:138`), check `gdtoolkit` in-process via `shutil.which` + `importlib.util.find_spec("gdtoolkit")` instead of spawning `gdlint --version` and `gdformat --version`, and run checks concurrently.
  - In `src/gd_tools/init.py:134-146,192-203,230-241`: skip `shutil.copy2` when destination bytes match bundled bytes (prevents mtime churn and spurious cache invalidation).
- **Touches:** `src/gd_tools/cli.py`, `__init__.py`, `_version.py` (new), `project_root.py` (new), `config.py`, `addon_check.py`, `update_check.py`, `godot.py`, `doctor.py`, `init.py`, `pyproject.toml`, related unit tests

---

<a id="rm-28"></a>
### RM-28 — Fix lint/format/coverage cache hot paths and add `ProcessPoolExecutor` + parallel `check` stages

- **Type / Priority / Effort:** `refactor` / `high` / `M` (1 week)
- **Expected speedup:** **3x–10x** warm lint/format; **2.4x** dirty `format --check`; **6x–12x** cold lint/format/plan gen; **2x–3x** `gd-tools check` and coverage reporting
- **Measured baseline (14 bundled `.gd` files, 9,635 LOC):**
  - `lint_code`: **2,693.5 ms** (192.4 ms/file, 3,577 LOC/s)
  - `format_code`: **2,460.0 ms** (175.7 ms/file)
  - `check_formatting_safety`: **3,465.0 ms** (247.5 ms/file — slower than formatting!)
  - `importlib.metadata.version("gdtoolkit") × 500`: **600.2 ms** (1.20 ms/call)
  - `gd_parser.parse(gather_metadata=True)`: **2,383.5 ms** (91.7% of plan gen)
- **Bottlenecks & planned changes:**
  1. **Uncached `_tool_versions()`:** Add `@functools.lru_cache(maxsize=1)` in `lint_runner.py:157-167,278,336` and `format_runner.py:89-95,130,172` (eliminates 600 ms per 500 warm files).
  2. **Per-file JSON cache thrash:** Consolidate `.gd-tools/cache/{lint,format}/` per-file atomic JSON writes (`lint_runner.py:349-351`, `format_runner.py:185`) into a single SQLite WAL DB (or single manifest index file).
  3. **Skip `check_formatting_safety` in `--check` mode:** `format_runner.py:277-285` runs 3–4× redundant Lark parses even when never writing to disk.
  4. **Replace lock-serialized `ThreadPoolExecutor` with `ProcessPoolExecutor`:** `lint_runner.py:152-155,415-416,572-575`, `format_runner.py:42,276-285,424-427`, and `coverage/plan_generator.py:1100-1145,1544-1597` currently serialize on `_LINT_LOCK` / `_FORMAT_LOCK` / GIL. Chunk uncached files across worker processes (threshold `>= 4` files) with one-time `gdtoolkit` import in initializer.
  5. **Parallelize `gd-tools check`:** `commands/check.py:476-628` runs `format`, `lint`, and `test` serially; when `--fail-fast` is off, run `test` concurrently with `format + lint` and share file discovery.
  6. **Eliminate redundant coverage reads/parses/computations:**
     - `plan_generator.py:1446-1466` (cold rebuild reads/hashes files twice), `:1475-1484` (parses `plan.json` twice on warm hit), `:861-866` (O(P × V) `func_var_inf` scan), `:319-382` (skip `_scan_annotations` when `"gd-tools:" not in source`), `:1243-1255` (prune `test_dirs` in `os.walk`), `:209` (compact JSON `separators=(",", ":")`).
     - `native_test/command.py:701,755` (reuse in-memory `plan` instead of re-reading `plan.json`).
     - `diff_reporter.py:115-116,144-149,223-230` (stop writing temp files to validate JSON in `load_baseline()`, parse once in `save_baseline()`, combine `git rev-parse`).
     - `commands/coverage.py:190-200` → `coverage/orchestrator.py:106-116` (read `plan.json` + `coverage.json` once across multi-format runs).
     - `html_reporter.py:98-107`, `terminal_reporter.py:82-90`, `coverage/orchestrator.py:434-446`, `diff_reporter.py:375-376,489-490` (stop calling `compute_summary()` then recomputing `FileSummary` per file).
- **Touches:** `src/gd_tools/lint_runner.py`, `format_runner.py`, `commands/check.py`, `commands/coverage.py`, `coverage/plan_generator.py`, `coverage/diff_reporter.py`, `coverage/html_reporter.py`, `coverage/terminal_reporter.py`, `coverage/orchestrator.py`, `native_test/command.py`

---

<a id="rm-29"></a>
### RM-29 — Wire incremental `DependencyGraph` into watch mode with regex parser and disk cache

- **Type / Priority / Effort:** `refactor` / `high` / `S` (1–2 days)
- **Expected speedup:** **12x** cold graph build; **100x+** watch-mode graph refresh; **10x–50x** repeat `test --changed`
- **Measured bottlenecks:**
  - `watch/loop.py:275-277` calls `select_for_changes(changed, project_root, suites)` without passing `graph=`, forcing `watch/mapping.py:201-202` to rebuild the whole graph from scratch on every save instead of calling `DependencyGraph.refresh()` (`watch/dep_graph.py:518-534`).
  - `_strip_comments` + `_blank_strings` (`dep_graph.py:171-237`) iterate char-by-char in Python: **652.7 ms** vs **55.6 ms** with a compiled C-engine regex (**11.7x** faster on ~96K LOC).
  - `DependencyGraph._recompute()` (`dep_graph.py:419-429`) is O(N × C): **60.8 ms** → **6.2 ms** (**9.9x** faster at N=1,000, C=500) using set intersection `parsed.identifiers & self.class_names.keys()`, and **< 0.1 ms** on single-file refresh when `defined_class` is unchanged.
  - Persist parsed graph facts keyed by `(mtime_ns, size)` under `.gd-tools/cache/dep-graph.json` for `gd-tools test --changed`.
  - Prune `path_excludes` (entries with `/` or `\`) inside `os.walk` in `file_discovery.py:64-81`.
  - Collapse 2 sequential `git` calls (`merge-base` + `diff`) in `changes.py:52-56,85-89` into `git diff <base>...HEAD`.
- **Touches:** `src/gd_tools/watch/dep_graph.py`, `loop.py`, `mapping.py`, `src/gd_tools/file_discovery.py`, `src/gd_tools/changes.py`, `src/gd_tools/native_test/command.py`

---

<a id="rm-30"></a>
### RM-30 — Cache Godot binaries in CI, session-import E2E fixtures, and enable xdist on integration/E2E

- **Type / Priority / Effort:** `chore` / `high` / `S` (1–2 days)
- **Expected speedup:** **4x–8x** CI wall time (~15–25 min → ~3–5 min) and **50%+** fewer runner minutes
- **Bottlenecks & planned changes:**
  1. `.github/actions/install-godot/action.yml:18-98`: add `actions/cache@v4` keyed on `godot-${{ runner.os }}-${{ runner.arch }}-${{ inputs.version }}` (eliminates 18 cold 60–115 MB downloads per PR).
  2. `tests/e2e/test_native_runtime.py:46-60`: pre-import pristine E2E fixture once per pytest session (including `.godot/`) and copy into each test's `tmp_path` (eliminates most of the 139 redundant `godot --headless --import` calls).
  3. `.github/workflows/ci.yml:149,153,194` & `e2e-nightly.yml:50`: enable `pytest-xdist` (`-n auto` / `-n 2`) on integration and E2E jobs.
  4. `.github/workflows/ci.yml:168`: run `e2e` in parallel with `integration` (or combine into one 9-cell matrix job) instead of serializing `e2e.needs: integration`; drop duplicate `ubuntu-latest` + Python `3.12` cell in `matrix-unit` (`ci.yml:77-108`).
  5. Switch `pip install -e ".[dev]"` (`ci.yml:36,97,133,186`) to `uv pip install`.
  6. `pyproject.toml:87-94`: move `--cov-report=html` out of default local `addopts` into CI / explicit flag (saves ~2–4 s on every local single-test run).
- **Touches:** `.github/actions/install-godot/action.yml`, `.github/workflows/ci.yml`, `.github/workflows/e2e-nightly.yml`, `tests/e2e/test_native_runtime.py`, `pyproject.toml`

---

<a id="rm-31"></a>
### RM-31 — Add Python static preflight fast-path for standard unit suites

- **Type / Priority / Effort:** `refactor` / `medium` / `S–M` (3–5 days)
- **Depends on:** `RM-26`
- **Expected speedup:** Eliminates 1× cold Godot preflight boot (**~800 ms** on Windows) on cold/changed runs for standard unit suites
- **Bottlenecks & planned changes:**
  - `preflight_cache.py:136-174` hashes every suite and addon file without `(mtime_ns, size)` fast-path and re-writes manifest/result JSON on cache hits (`:319-320`).
  - During `discover_native_suites`, detect suites with no `INTEGRATION`, `parameterize`, or `use_parameters` declarations and bypass the headless Godot preflight subprocess safely (falling back to full Godot preflight whenever any suite uses dynamic integration/parameterization metadata).
- **Touches:** `src/gd_tools/native_test/discovery.py`, `preflight.py`, `preflight_cache.py`

---

<a id="rm-32"></a>
### RM-32 — Add persistent warm Godot test daemon (TCP/stdio IPC + hot reload) for sub-50ms watch loops

- **Type / Priority / Effort:** `feature` / `high` / `L` (3–6 weeks)
- **Depends on:** `RM-26`, `RM-29`
- **Expected speedup:** **50x–150x** edit-to-test inner loop (`gd-tools test --watch`: ~2.5 s → ~15–50 ms)
- **Architecture:**
  - Keep 1–K headless Godot worker process(es) alive in a `SceneTree` event loop reading JSON-RPC commands over localhost TCP (`TCPServer` / `StreamPeerTCP`) or stdio.
  - On file save, Python sends `{"cmd": "run", "suites": [...], "changed": [...]}`. Godot reloads modified scripts via `ResourceLoader.load(path, "", ResourceLoader.CACHE_MODE_REPLACE)` + `script.reload(true)` and executes only affected suites.
  - Opt-in `--daemon` / automatic inside `--watch`, with health checks, idle timeout, state-reset hooks, and clean fallback to batched cold workers on crash/hang.
- **Touches:** `src/gd_tools/native_test/daemon.py` (new), `src/gd_tools/addons/gd-tools-test/gd_tools_test_daemon.gd` (new), `src/gd_tools/watch/session.py`, `src/gd_tools/native_test/command.py`, `src/gd_tools/commands/test.py`

---

<a id="rm-33"></a>
### RM-33 — Evaluate and build Rust/PyO3 native GDScript core (`gd-tools-core`) replacing `gdtoolkit` Lark

- **Type / Priority / Effort:** `feature` / `medium` / `L` (4–8 weeks)
- **Depends on:** `RM-28`
- **Expected speedup:** **100x–500x** cold lint / format / coverage plan gen (4K LOC/s → 500K–2M+ LOC/s) and **50x–100x** CLI startup if paired with a native launcher
- **Architecture:**
  - Pure-Python Lark (`gdtoolkit`) caps at ~4,000 LOC/s due to Python `Tree`/`Token` allocation per grammar production.
  - Spike `tree-sitter-gdscript` vs a custom Rust recursive-descent GDScript parser exposed via PyO3 (`maturin`), starting with the highest-leverage read-only passes (coverage AST planning + dep graph), then lint rules and Wadler-Lindig formatting (preserving `gdtoolkit` fallback behind config during migration).
- **Touches:** `crates/gd-tools-core/` (new), `pyproject.toml` (maturin optional/build), `src/gd_tools/lint_runner.py`, `format_runner.py`, `coverage/plan_generator.py`, `watch/dep_graph.py`
