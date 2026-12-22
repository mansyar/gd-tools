# Technology Stack

## 1. Primary Languages

| Language | Role | Version |
|----------|------|---------|
| **Python** | CLI tool implementation, discovery, reporting (gd-tools itself) | 3.10+ (3.11+ preferred for native `tomllib`) |
| **GDScript** | Native test runtime and coverage addon (runtime execution + tracking) | Godot 4.5+ dialect |

---

## 2. Runtime Dependencies (Python)

| Package | Purpose | Notes |
|---------|---------|-------|
| `gdtoolkit` | Lark-based GDScript parser — used by lint, format, and coverage plan generation | Core dependency; provides `gdlint`, `gdformat`, and `parser.parse()`. Lint/format call the gdtoolkit Python APIs with optional `ProcessPoolExecutor` parallelism (only when `jobs > 1`, at least 4 pending files, and aggregate pending source size is at least 32 KiB; many-tiny-file batches stay serial) and per-tool SQLite WAL caches under `.gd-tools/cache/{lint,format}/` (see note below). Plan generation uses a hash-first `plan.meta.json` sidecar and optional process workers under the same threshold. `gd-tools check` shares one `.gd` discovery pass across format and lint and, when `--fail-fast` is off, runs native tests on the main thread concurrently with sequential format+lint on a daemon worker, buffering output in format, lint, test order. |
| `click` | CLI framework | Chosen over `typer` for broader ecosystem and simpler group/subcommand structure. PRD §16 Open Question resolved. |
| `jinja2` | HTML coverage report generation | Templates for source-highlighted coverage views |
| `rich` | Terminal output — tables, colors, progress bars | All user-facing CLI output |
| `tomli` | TOML config parsing | Backport for Python < 3.11; `tomllib` used natively on 3.11+ |
| `tomli_w` | TOML config writing | Write companion to `tomli`/`tomllib`; used by `save_config()` |
| `pydantic` | Config model validation (Pydantic v2) | Validates `gd-tools.toml` structure; `extra='forbid'` catches typo'd keys |
| `pyyaml` | YAML config file generation | Used by `gd-tools init` and config to generate `gdlintrc` and `gdformatrc` (YAML set format; `gdformatrc` fixed to emit YAML `excluded_directories` + `line_length`, 2026-12-14) |
| `packaging` | Version comparison for PyPI update check | Used by `gd-tools` update notification feature |
| `watchdog` | Cross-platform file-system event watching | Used by `gd-tools test --watch` (Watch Mode track, 2026-09-28); observes `.gd` files and feeds the debounce/run loop. 2026-12-15: scope expanded to `.gd`/`.tscn`/`.tres` and root `project.godot`, with atomic-save `moved` events resolved to their destination path; affected-suite selection now uses the static dependency graph in `watch/dep_graph.py` shared with `--changed`. |

> **Note (2026-12-21):** The update-check feature now uses stdlib `urllib.request` for PyPI queries and refreshes its cache in a detached background worker instead of blocking CLI startup; `requests` was removed from runtime dependencies. `packaging` remains for version comparison. The CLI also lazily loads command modules and config/version helpers, caches Godot version probes, runs `doctor` checks concurrently in-process, and skips rewriting byte-identical addon files during `init`.

> **Note (2026-12-22):** Lint and format caches are one SQLite WAL database per tool (`.gd-tools/cache/{lint,format}/cache.sqlite3`, via `ToolCacheStore`), keyed by resolved source-file path and validated with content hash plus cached tool version (`"unknown"` fallback when the version cannot be probed). Legacy per-file `*.json` cache entries are cleaned up when the store opens, and cache operations fail open (corrupt, locked, or unwritable stores behave as an empty cache). Lint, format, and coverage plan generation spawn `ProcessPoolExecutor` workers with module-level picklable workers only when `jobs > 1`, at least 4 files need work, and aggregate pending source size reaches 32 KiB; smaller batches, many-tiny-file batches below that work threshold, and `jobs=1` run in-process, and cache writes occur in the parent. `gd-tools check` discovers matching `.gd` files once and passes them to both format and lint; when `--fail-fast` is off, native tests run on the main thread concurrently with sequential format+lint on a daemon worker (preserving main-thread SIGTERM/KeyboardInterrupt cleanup) with each stage's output buffered and emitted in format, lint, test order, while `--fail-fast` stays sequential with early exit.

---

## 3. Development Dependencies (Python)

| Package | Purpose |
|---------|---------|
| `pytest` | Test framework for gd-tools itself |
| `pytest-cov` | Coverage measurement for gd-tools's own code |
| `pytest-xdist` | Parallel pytest execution for CI unit/integration (`-n auto`) and E2E (`-n 2`) jobs; local runs stay serial |
| `ruff` | Linter for gd-tools Python code |
| `black` | Formatter for gd-tools Python code |
| `commitizen` | Conventional commit enforcement, automated semantic versioning, and changelog generation |

> **Note (2026-07-13):** `commitizen` was added to enforce [Conventional Commits](https://www.conventionalcommits.org/) across the project. It provides automated version bumping via `cz bump` (driven by `v$version` tags) and changelog generation via `cz changelog`. Configuration lives in `pyproject.toml` under `[tool.commitizen]`. The CI pipeline validates commit messages on pull requests (see §8).

> **Note (2026-12-21):** CI jobs install dependencies with `uv` (`astral-sh/setup-uv@v6` + `uv pip install --system -e ".[dev]"`), and Godot jobs use the cached composite action `.github/actions/install-godot` (`actions/cache@v4`). Integration jobs run pytest with `-n auto`; PR/nightly E2E jobs use `-n 2`; unit jobs keep `-n auto`. Default pytest addopts omit `--cov-report=html` (CI Stage 1 requests HTML/XML explicitly). No new dependency or configuration key was introduced.

---

## 4. Bundled Components (GDScript, not pip-installable)

| Component | Purpose |
|-----------|---------|
| **Coverage Addon** (`addons/gd-tools-coverage/`) | Runtime instrumentation + hit tracking. Ships as package data inside the Python distribution. Files: `coverage.gd`, `coverage_core.gd` (shared stateless instrumentation core preloaded by both `coverage.gd` and `gd_tools_native_coverage.gd`, extracted 2026-12-14; legacy GUT hook scripts were removed and `gd-tools init` self-heals stale copies) |
| **Native Test Addon** (`addons/gd-tools-test/`) | `GdToolsTest` base class, transient native runner, assertions, lifecycle management, and native coverage integration. Ships as package data; no new runtime dependency. Files: `gd_tools_test.gd`, `gd_tools_mock.gd`, `gd_tools_parameter_naming.gd`, `gd_tools_test_context.gd`, `gd_tools_test_runner.gd`, `gd_tools_test_preflight.gd`, `gd_tools_native_coverage.gd`, `gd_tools_snapshot_serializer.gd`, `gd_tools_snapshot_store.gd` — all are managed by `gd-tools init` and verified by `gd-tools doctor`. |
| **GUT** (legacy, not supported) | GDScript test framework. Since v0.6.0, gd-tools does not install, download, or run GUT, and no Godot-to-GUT version mapping exists. Projects that still carry `addons/gut/`, `.gutconfig.json`, or `extends GutTest` suites get an informational `doctor` advisory pointing at `gd-tools migrate`. Not a runtime dependency. |
| **Editor Plugin** (`addons/gd-tools-editor/`) | Godot editor plugin: test/coverage dock panel (non-blocking CLI output capture via `OS.execute_with_pipe()`, Stop/cancel, stale-artifact guard, rich diagnostics, multi-source CLI resolution, missing-CLI fallback) and a `CodeEdit` coverage heatmap overlay (v10-parity statuses, stale dimming). Ships as package data. Files: `plugin.gd`, `dock.gd`, `coverage_overlay.gd`, `plugin.cfg` — deployed by `gd-tools init` and verified by `gd-tools doctor`. |

> **Note (2026-12-14):** The editor plugin now reads live stdout/stderr through Godot's `OS.execute_with_pipe()` in `_process()` instead of detached `OS.create_process()` calls, and resolves the `gd-tools` CLI through `EditorSettings` → project venv → `PATH`. No new Python runtime dependency or `[editor]` config key was introduced; `plugin.cfg` declares `1.0.0`.
>
> **Note (2026-12-15):** The editor plugin dock now renders an interactive Suite → Test tree from run artifacts with per-test status/duration, clears on stale/failed/empty runs, and supports click-to-jump from failures to the GDScript source path and line through `EditorInterface.edit_script()` (including `func <method>` and parameterized-name fallbacks). It adds Run File / Run Selected (`--suite` / `--test`) and Lint / Format actions through the existing pipe runner, with mode-aware completion so non-test actions never report missing test artifacts. Actions share a seven-button grid layout with tooltips and disabled-while-running states (Stop stays enabled), and `plugin.gd` disconnects coverage signals null-safely on exit. No new Python runtime dependency or `[editor]` config key was introduced; `plugin.cfg` remains `1.0.0`.
>
> **Note (2026-12-15, post-review R1):** Run File, Run Selected fallback, Lint, and Format pass OS-globalized paths (`ProjectSettings.globalize_path()`) to `gd-tools`; suite click-to-jump derives suite script paths from per-suite manifests (`NativeManifest.suites[0].path`) with preflight fallback; suite rows display pass/fail/skip counts with the Tree root hidden; Lint/Format preserve the existing Suite → Test tree (and cancelled quality runs show stopped status instead of an exit code) and reset run mode cleanly on early launch errors. No new dependencies or `plugin.cfg` change.

---

## 5. External Dependencies (not pip-installable)

| Component | Version | Purpose |
|-----------|---------|---------|
| **Godot Engine** | 4.5+ | Runs the native test runtime and instrumented tests. Required by `gd-tools test` and `gd-tools init` (version detection). Not required by lint/format/coverage-plan-gen (those are pure Python via gdtoolkit) |

---

## 6. Architecture Summary

```
┌─────────────────────────────────────────────────────────┐
│                    gd-tools CLI (Python)                 │
│                                                         │
│  ┌─────────┐  ┌─────────┐  ┌─────────┐  ┌────────────┐  │
│  │  test   │  │  lint   │  │ format  │  │  coverage  │  │
│  │ (native │  │(gdlint  │  │(gdformat│  │ (custom    │  │
│  │ runtime)│  │ wrapper)│  │ wrapper)│  │ Arch. C)   │  │
│  └────┬────┘  └─────────┘  └─────────┘  └─────┬──────┘  │
│       │                                      │         │
│       │     ┌──────────────────────┐          │         │
│       └────►│  Godot binary (CLI)  │◄─────────┘         │
│             └──────────┬──────────┘                    │
│                        │                                │
│             ┌──────────▼──────────┐                      │
│             │ Native test runtime │                      │
│             │ + coverage addon    │                      │
│             │ (GDScript)          │                      │
│             └─────────────────────┘                      │
│                                                        │
│  ┌──────────────────────────────────────────────────┐   │
│  │  gdtoolkit (Python — Lark parser)               │   │
│  │  Used by: lint, format, coverage (plan gen)     │   │
│  └──────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────┘
```

**Hybrid Coverage Architecture (Architecture C):**
- **Python side** (gdtoolkit/Lark): Parses GDScript, identifies executable lines and branch points, generates an instrumentation plan (JSON).
- **Native GDScript side** (native test runtime + coverage addon): Activates coverage for native tests, instruments scripts via Godot's Script API, tracks execution, and writes coverage data (JSON).
- **Python side** (reporter): Reads coverage data, generates reports (HTML, LCOV, Cobertura, terminal).

> **Note (2026-12-15):** The CLI now supports a universal root `--json` flag emitting a single versioned envelope (`schema_version: 1`, `command`, `ok`, `exit_code`, `data`, `warnings`, `errors`) on stdout, with output routed to stderr and network update/addon checks suppressed in JSON mode. JSON concerns live in the new `src/gd_tools/json_envelope.py` module and are wired through `cli.py` and each subcommand; `output.py` routes human text to stderr and provides opt-in compact rendering. Test failures and coverage uncovered ranges surface as compact JSON fields and `--compact` terminal flags (`test`, `coverage show`), keeping default human output and `--report-format` artifacts unchanged. No new Python runtime dependency or configuration key was introduced.
>
> **Note (2026-12-15, post-review R1):** Root-level option parse errors under `--json` (for example, an invalid `--project` path or unknown option) now emit the same single structured envelope on stdout, while `--help` and `--version` remain plain text. Caught subcommand errors preserve their structured `{code, message, hint}` entries in the envelope instead of collapsing to a generic error, and `-h` is handled as an unsupported option rather than help. No new dependency or configuration key was introduced.

---

## 7. Configuration

- **Build system:** `pyproject.toml` (PEP 621), `src/gd_tools/` layout
- **Config format:** TOML (`gd-tools.toml` as single source of truth)
- **Native test protocol:** Versioned JSON manifest from Python to Godot plus atomic native JSON/NDJSON result data
- **Package data:** GDScript native-test and coverage addon files bundled via `setuptools` package_data
- **Entry points:** Console script `gd-tools` + `python -m gd_tools`

---

## 8. CI/CD Stack

| Tool | Purpose |
|------|---------|
| **GitHub Actions** | CI/CD pipeline (lint, format, test, coverage) |
| **pytest + pytest-cov** | Test runner + coverage for gd-tools |
| **commitizen** | Conventional commit message validation on pull requests |
| **codecov.io** | Coverage upload (via `coverage.xml`, `codecov-action@v4`) |
| **build** | Package building (`python -m build` → sdist + wheel) |
| **twine** | Package upload to TestPyPI/PyPI |
| **PyPI** | Package distribution (`pip install gd-tools-cli`) |
| **TestPyPI** | Pre-release testing |

## 9. Native Test Runtime Migration

- **Public API:** `GdToolsTest` / `GdToolsTestRunner`, plus `GdToolsTestContext` returned by `get_test_context()`
- **Runtime mode:** Native execution is the only supported runtime; `GutTest` suites are rejected with exit `2` and migration guidance (`gd-tools migrate`).
- **Packaging:** One bundled native test addon with the Python distribution.
- **Execution:** Headless-compatible unit suites are batched by default into `K = min(cpu_count, ceil(suites / 12))` headless Godot worker processes (floor 1), with `--parallel N` / `[test].parallel` (1-32; bare `--parallel` means 4) capping workers at `min(cpu_count, N, suites)`. Per-suite isolation remains available through `--isolate=suite`, `ISOLATED = true`, and automatic isolation for integration suites; crashed/timed-out batches retry each affected suite once in its own process, and results/reporting/coverage parity with sequential execution is preserved.
- **Caching and hot paths (2026-12-22):** Import freshness uses a persisted `(mtime_ns, size)` fast-stat index with SHA-256 fallback and declaration-only projection for `.gd` files; coverage plan generation caches instrumented source in `plan.instrumented.json` alongside `plan.json`; `--no-cache` bypasses all caches and cache errors fail open. Native coverage stores hits in flat `Array[PackedInt64Array]` tables and builds instrumented source linearly with precomputed offsets; the runner keeps one open NDJSON event handle and yields frame waits only when scenes/timers need them. No new runtime dependency or protocol schema change.
- **Integration protocol:** Native protocol v4 (v4 adds an optional `first_failure_message` to each test result, carrying the first failed attempt's error message for retried tests). One headless preflight per command reads suite `INTEGRATION` constants through Godot metadata, validates and merges them into the per-suite manifest. Python never parses GDScript.
- **Execution modes:** Headless by default; `windowed` suites run without `--headless`, require a real display, and fail with exit `2` when the renderer is headless.
- **Artifacts:** `.gd-tools/artifacts/<run_id>/` holds a machine-readable index plus preflight and per-suite artifacts; only the latest run is retained.
- **Coverage:** Native runtime owns activation; the versioned coverage plan schema (currently v10 — v3 anchors ternary branch points to their enclosing statement, v4 drops points recorded on class-member declaration and signature lines, v5 additionally drops bracket/backslash continuation lines, v6 adds ternary `operand_span` value-preserving arm wrapping, v7 adds `and`/`or` short-circuit and `assert` condition branch points, v8 adds per-file `warning_ignores` annotations and drops zero-point files, v9 re-anchors `and`/`or` (and ternary) expression points inside `elif` guards and `match` pattern guards from the enclosing line to the branch header line, and v10 on 2026-12-14 emits `<op>_site` points with `type="site"` so branch denominators measure conditional outcomes only) is reused where possible for line and branch metrics. Collectors reject plans carrying branch types they do not implement, so a stale addon fails loudly against a newer plan.
- **Dependencies:** No third-party GDScript runtime dependency. GUT is not required.
- **Compatibility:** `.gutconfig.json` is not read by any runtime; `gd-tools migrate` translates its mapped options into `gd-tools.toml` (merge, never clobber) and preserves the file. `gd-tools.toml` is canonical.
- **Self-test harness (2026-12-15):** `tests/e2e/test_native_cli.py` resolves the CLI under test from this checkout — `python -m gd_tools` with `<repo>/src` first on the child `PYTHONPATH` — whenever `<repo>/src/gd_tools` exists, falling back to the installed console script otherwise. E2E must never silently exercise a globally installed release; `tests/unit/test_native_cli_harness.py` pins the resolution.
- **Hook failure classification (2026-12-15):** a test whose `after_each()` records an assertion failure, times out, or raises a script error is classified `"error"` at the test level, with any preceding body-failure diagnostics retained in the message; suite and run aggregation keep `"error"` dominant over `"failed"` (exit `2`) regardless of test order.
- **Exit condition:** Met — the temporary bridge was removed in v0.6.0 and the durable decisions were folded into the main roadmap.
