# Cache Godot binaries in CI, session-import E2E fixtures, and enable xdist on integration/E2E - Specification

> Requirements are stable. Once an `FR`, `NFR`, or `AC` ID is approved, do not
> renumber it. If a requirement is removed, mark it `Withdrawn` instead of
> deleting it.

## Overview

Reduce PR and nightly CI wall time and runner-minute cost by caching Godot
binaries in the shared install action, eliminating redundant per-test Godot
imports in the native E2E fixture, parallelizing integration/E2E pytest runs
with xdist, running E2E concurrently with integration, trimming the duplicate
unit matrix cell, switching CI installs to `uv`, and removing the HTML coverage
report from default local pytest addopts.

## Problem / Motivation

The current CI workflow is the largest remaining developer-feedback
bottleneck: the RM-27 PR took ~32 minutes, with 9 integration cells and 9 E2E
cells downloading Godot fresh, integration/E2E serialized by
`needs: integration`, and the native E2E suite performing one
`godot --headless --import` per test instead of sharing a session-imported
fixture. Local single-test runs also pay for an HTML coverage report in default
pytest addopts.

## Goals & Success Metrics

- **Goal:** Cut PR CI wall time from ~15–25 min baseline (32 min observed on PR
  #74) toward ~3–5 min and reduce runner minutes by ≥50%.
- **Metric:** GitHub Actions run wall time and runner minutes recorded in
  verification evidence; Godot cache hits on repeat runs; E2E native fixture
  imports reduced from per-test to once per worker session; local default pytest
  no longer emits `htmlcov/` unless requested.
- **Goal:** Preserve the existing test matrix, coverage gates, and artifact
  outputs.
- **Metric:** all 3 OSes × 3 Godot versions integration and E2E smoke cells pass;
  3 OSes × 3 Python versions unit matrix (minus the deliberate duplicate)
  passes; line ≥80% / branch ≥70% coverage gates hold.

## Scope

### In Scope

- Cache Godot binaries in `.github/actions/install-godot/action.yml` with
  `actions/cache@v4`.
- Session-scope the imported native E2E fixture in
  `tests/e2e/test_native_runtime.py` and copy it per test.
- Enable `pytest-xdist` on integration (`-n auto`) and E2E (`-n 2`) CI jobs and
  daily E2E.
- Run E2E in parallel with integration; drop duplicate `ubuntu-latest` +
  Python 3.12 unit cell.
- Use `uv` (`astral-sh/setup-uv` +
  `uv pip install --system -e ".[dev]"`) in CI jobs.
- Move `--cov-report=html` out of default `pyproject.toml` addopts into
  CI/explicit invocations.
- Update directly affected testing/CI docs.

### Out of Scope

- Changing Godot version matrix, Python versions, or job/stage names and
  artifact names.
- Session-importing every other E2E module beyond the native runtime fixture.
- Native test batching/import cache work (RM-26), lint/format hot paths (RM-28),
  watch graph (RM-29), or any runtime code changes in `src/`.

## Functional Requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-1 | `install-godot` caches the installed Godot binary per OS, architecture, and requested version via `actions/cache@v4`; cache hits skip download/extraction and still export PATH, `GODOT_BIN`, `godot-bin`, and verify `godot --version`; cache misses download/extract/sign as today. | must |
| FR-2 | The native E2E suite creates one pristine, pre-imported fixture template per pytest session (including `.godot/` plus bundled addons) and copies it into each test's `tmp_path`, avoiding per-test `import_godot_project` calls; each test copy remains isolated/pristine. | must |
| FR-3 | Integration CI jobs use `pytest ... -n auto`; PR E2E smoke jobs and nightly full E2E jobs use `pytest ... -n 2`; tests remain deterministic under xdist. | must |
| FR-4 | The `e2e` CI job no longer waits on `integration` (both depend only on Stage 1 and run concurrently); `matrix-unit` excludes the duplicate `ubuntu-latest` + Python `3.12` cell; all other matrix cells remain. | must |
| FR-5 | All CI workflow jobs install the project using `uv` via `astral-sh/setup-uv` and `uv pip install --system -e ".[dev]"` (or equivalent system-python editable install), on Linux, Windows, and macOS. | must |
| FR-6 | Default pytest addopts include term-missing coverage but not `--cov-report=html`; Stage 1 CI explicitly requests XML and HTML reports and continues uploading `htmlcov/`; local docs commands that want HTML pass it explicitly. | must |
| FR-7 | Documentation quoting CI workflow layout, install commands, xdist flags, or default pytest addopts is updated to match the new configuration. | should |

## Non-Functional Requirements

| ID | Requirement |
| --- | --- |
| NFR-1 | PR CI wall time target is ~3–5 minutes on a representative run (from ~15–25 min baseline / 32 min observed), with ≥50% fewer runner minutes; default local single-test runs save the ~2–4 s HTML report cost. |
| NFR-2 | Existing test, coverage, and artifact coverage is preserved: coverage gates line ≥80% / branch ≥70%, XML/HTML/JUnit uploads, 9 integration cells, 9 PR E2E smoke cells, nightly E2E matrix, and all non-duplicate unit matrix cells remain effective. |
| NFR-3 | Workflows retain least-privilege permissions (`contents: read`), require no new secrets, and use no new runtime package dependencies for `gd-tools`. |
| NFR-4 | The action and workflows remain valid on `ubuntu-latest`, `windows-latest`, and `macos-latest`; cache paths, `uv` installs, PATH/GODOT_BIN exports, and xdist flags work across all three shells/OSes. |
| NFR-5 | E2E fixture helper and workflow changes remain maintainable, documented, and deterministic under parallel workers; no brittle wall-clock assertions are added to tests. |
| NFR-6 | Local verification (`ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest`) passes with coverage gates intact. |

## Acceptance Criteria

| ID | Criterion | Verifies |
| --- | --- | --- |
| AC-1 | `install-godot` uses `actions/cache@v4` with a key containing `runner.os`, `runner.arch`, and `inputs.version`; on cache hit it skips download/extraction yet still sets PATH, `GODOT_BIN`, `godot-bin`, and verifies `godot --version`; on miss it installs and saves the cache. | FR-1 |
| AC-2 | CI integration and E2E jobs across all three OSes install Godot successfully through the cached action, with repeat-run logs showing cache hits and no 60–115 MB download. | FR-1, FR-4 |
| AC-3 | The native E2E suite invokes the shared template import at most once per pytest worker session; `_prepare_project` copies the imported template per test without calling `import_godot_project` per test; PR E2E smoke passes. | FR-2 |
| AC-4 | Integration job commands include `-n auto`; PR and nightly E2E commands include `-n 2`; the xdist-enabled jobs complete without fixture/artifact collisions or new flakes. | FR-3 |
| AC-5 | `e2e.needs` no longer includes `integration`; `matrix-unit` excludes the `ubuntu-latest` + Python `3.12` combination while retaining 8 unit cells. | FR-4 |
| AC-6 | Every CI job uses `astral-sh/setup-uv` and a system-python `uv pip install` command and succeeds on Linux, Windows, and macOS. | FR-5 |
| AC-7 | Default pytest addopts omit `--cov-report=html`; Stage 1 CI explicitly includes `--cov-report=html` and uploads `htmlcov/`; `pytest --cov-report=html` works when explicitly requested. | FR-6 |
| AC-8 | `docs/TESTING_STRATEGY.md` and any other updated docs match the new CI layout, `uv` usage, xdist flags, and default addopts. | FR-7 |
| AC-9 | A representative PR CI run demonstrates reduced wall time toward ~3–5 min and ≥50% fewer runner minutes versus baseline, with measurements recorded in verification evidence. | FR-1, FR-3, FR-4, FR-5 |
| AC-10 | Full local verification passes (`ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest`); coverage gates and existing CI artifacts/matrix cells (except the deliberate duplicate) remain intact. | FR-4, FR-5, FR-6 |

## Edge Cases

- Cache miss, corrupt/incomplete cache dir, or failed cache restore: action must
  fall back to clean download/extract and verify the binary.
- Cache hit on macOS/Windows: executable permissions, ad-hoc signing/quarantine
  handling, and `cygpath` conversion for `GODOT_BIN` must remain correct.
- Fork PRs may get read-only cache access; cache absence must behave exactly
  like a miss.
- Godot matrix versions/architectures must not share cache entries; key must
  include OS, arch, and version.
- Session template copy must not share mutable state between tests (no
  hardlinks); each worker has its own session template under xdist.
- Copied `.godot/` contents must not break `res://` imports after being
  relocated; if any absolute paths are present, the helper must refresh them
  without reintroducing per-test imports.
- xdist on E2E must not hit shared artifact/cache path races; `-n 2` limits
  Godot process contention on small hosted runners.
- Excluding the `ubuntu-latest` + `3.12` unit cell must not remove coverage
  collection or any required Python-version validation.
- Local users requesting HTML coverage still get it explicitly; default runs no
  longer leave `htmlcov/`.
- Workflows must remain valid YAML and keep `fail-fast: false` on matrices.

## Dependencies

- **Tracks:** none
- **External:** GitHub Actions (`actions/checkout@v4`,
  `actions/setup-python@v5`, `actions/cache@v4`, `astral-sh/setup-uv`,
  upload/codecov actions); GitHub-hosted Linux/Windows/macOS runners and their
  cache service; Godot release downloads; PyPI for dev dependencies.

## Open Questions & Assumptions

- **Assumption:** Use `astral-sh/setup-uv` (current stable major) rather than
  assuming `uv` is preinstalled; run `uv pip install --system -e ".[dev]"`
  against the `actions/setup-python` interpreter; no lockfile is introduced.
- **Assumption:** Cache `.godot-bin` (the final installed binary directory) with
  a key containing `runner.os`, `runner.arch`, and `inputs.version`; cache save
  happens on miss, cache hit skips download/extract/sign while retaining
  path/export/version verification.
- **Assumption:** The pre-imported template includes the pristine fixture
  project, `gd-tools-test` addon, `gd-tools-coverage/coverage_core.gd`, and
  imported `.godot/`; it is created with `tmp_path_factory` in a session-scoped
  fixture and copied to each test's `tmp_path`.
- **Assumption:** Integration uses `-n auto`; PR E2E smoke and nightly full E2E
  use `-n 2`; nightly OS matrix remains unchanged.
- **Assumption:** Docs updated are those stating pytest addopts or CI workflow
  layout (notably `docs/TESTING_STRATEGY.md`); historical roadmap/design docs
  remain untouched unless directly inconsistent.
- **Question:** none blocking.

## References

- [docs/PERFORMANCE_ROADMAP.md#rm-30](C:/Users/Ansyar/Documents/Upskilling/cli/gd-tools/docs/PERFORMANCE_ROADMAP.md)
- [conductor/roadmap.md](C:/Users/Ansyar/Documents/Upskilling/cli/gd-tools/conductor/roadmap.md)
  (`RM-30`)
- `.github/actions/install-godot/action.yml`, `.github/workflows/ci.yml`,
  `.github/workflows/e2e-nightly.yml`, `tests/e2e/test_native_runtime.py`,
  `pyproject.toml`, `docs/TESTING_STRATEGY.md`
