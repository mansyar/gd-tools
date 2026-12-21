# Review: Cache Godot binaries in CI, session-import E2E fixtures, and enable xdist on integration/E2E

- **Track:** `20261221-ci-godot-cache-xdist`
- **Type:** `chore`
- **Branch:** `t3/ci-godot-cache-xdist`
- **Range:** `f147451f..ade6e78d` (final code tree `b4d087d3`)
- **Date:** `2026-12-21`
- **Verdict:** `PASS WITH FINDINGS`

## Summary

The implementation delivers all local/config changes for the track and passes
all configured checks on code tree `b4d087d3` (only `conductor/` changed since).
Review found no Critical or High findings. Two Medium findings (corrupt-cache
probe hardening in `install-godot`; live PR CI evidence for AC-2/AC-9 deferred
to post-PR watch) and three Low findings (stale `cache: pip`, "both OSes"
comment typo, incomplete contract-test assertions) remain. Review is
non-blocking (`review.strict: false`); the fixable findings will be addressed in
Phase R1 and the live PR CI evidence will be captured during post-PR CI watch.

## Verification

Configured checks were independently verified on the final code tree `b4d087d3`
and reused per `verification/integrated.md` (no non-`conductor/` edits since):

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| test | `CI=true pytest` (full suite, default addopts) | pass — 2855 passed, 18 skipped; 94.72% coverage; no `htmlcov/` | `verification/phase-3.md` |
| test (parallel) | `pytest -n auto -q --no-cov` | pass — 2855 passed, 18 skipped in 242.77s | `verification/phase-3.md` |
| coverage | `CI=true pytest` default addopts; channel coverage 94.72% ≥ 80% | pass | `verification/phase-3.md` |
| lint | `ruff check src/ tests/` | pass | `verification/phase-3.md` |
| format | `black --check src/ tests/` | pass — 235 files unchanged | `verification/phase-3.md` |
| typecheck | `echo 'no typecheck configured'` | n/a — no typechecker configured | `verification/integrated.md` |
| build | `python -m build` | not configured for local verification layers; no packaging changes | `verification/integrated.md` |
| CI contract | `pytest tests/unit/test_ci_config.py --no-cov -q` | pass — 12 passed | `verification/phase-3.md` |
| E2E smoke | `pytest tests/e2e/test_native_runtime.py -m "e2e and e2e_smoke" --no-cov -n 2 -q` | pass — 2 passed in 10.23s | `verification/phase-3.md` |

## Requirements

| ID | Implemented by | Verified by | Status |
| --- | --- | --- | --- |
| FR-1 | P1.T1 (`.github/actions/install-godot/action.yml`) | `tests/unit/test_ci_config.py`, `phase-3.md`; corrupt-cache probe noted in F1 | covered (F1) |
| FR-2 | P2.T1/P2.T2 (`tests/e2e/test_native_runtime.py`) | `phase-2.md`, E2E smoke `-n 2` | covered |
| FR-3 | P1.T2/P1.T3 (`ci.yml`, `e2e-nightly.yml`) | `test_ci_config.py`, `phase-2.md`, live CI pending | covered (live pending) |
| FR-4 | P1.T2 (`ci.yml`) | `test_ci_config.py` | covered |
| FR-5 | P1.T3 (`ci.yml`, `e2e-nightly.yml`) | `test_ci_config.py`; stale `cache: pip` in F3 | covered (F3) |
| FR-6 | P1.T3 (`pyproject.toml`, `ci.yml`) | `test_ci_config.py`, `phase-3.md` local measurement | covered |
| FR-7 | P3.T1 (`docs/TESTING_STRATEGY.md`, `docs/CONTRIBUTING.md`) | Diff review; comment typo in F4 | covered (F4) |
| NFR-1 | P1/P3 | Local measurements in `phase-3.md`; live PR CI timing pending (F2) | partial (pending live CI) |
| NFR-2 | P1–P3 | `phase-3.md`, `test_ci_config.py`; incomplete assertions in F5 | covered (F5) |
| NFR-3 | P1.T2/P1.T3 | Workflow review: `contents: read`, no new secrets/runtime deps | covered |
| NFR-4 | P1.T2/P1.T3 | Workflow/action review (OS guards, `cygpath`, xattr/codesign) | covered (local; live pending) |
| NFR-5 | P2.T1/P2.T2 | `phase-2.md`, fixture audit | covered |
| NFR-6 | P3.T2 | `phase-3.md` full regression | covered |
| AC-1 | P1.T1 | `test_ci_config.py` | covered |
| AC-2 | P1.T1/P1.T2 | Cache action/config verified; repeat-run cache-hit logs pending post-PR watch | partial (live pending) |
| AC-3 | P2.T1/P2.T2 | `phase-2.md` import counts, fixture audit | covered |
| AC-4 | P1.T2/P1.T3 | `test_ci_config.py`, local `-n 2` smoke; live matrix pending | partial (live pending) |
| AC-5 | P1.T2 | `test_ci_config.py` | covered |
| AC-6 | P1.T3 | `test_ci_config.py`; live Linux/Windows/macOS pending | covered (local; live pending) |
| AC-7 | P1.T3 | `test_ci_config.py`, `phase-3.md` | covered |
| AC-8 | P3.T1 | Docs diff review; F4 | covered (F4) |
| AC-9 | P3.T3 | Baseline/estimate in `phase-3.md`; live PR CI measurement pending (F2) | partial (pending live CI) |
| AC-10 | P1–P3 | `phase-3.md`, `integrated.md` | covered |

## Findings

### Critical

- none

### High

- none

### Medium

- **F1 — `check-godot` only checks non-emptiness, not executability or corruption**
  - **File:** `.github/actions/install-godot/action.yml:33`
  - **What:** `check-godot` checks `[ -s "$GITHUB_WORKSPACE/.godot-bin/${target_name}" ]` and sets `ready=true` without checking executability or running `godot --version`.
  - **Why:** A truncated, corrupted, non-executable, or invalidly signed cached binary skips fallback download and fails `Verify Godot installation` instead of healing as required by the corrupt-cache edge case.
  - **Fix:** In `check-godot`, verify executability on POSIX and probe the binary with `--version` before setting `ready=true`, so corrupt cache entries fall back to clean download. Note exact-key cache immutability if useful.
  - **Requirement:** FR-1 / corrupt-cache edge case
  - **Test gap:** `tests/unit/test_ci_config.py` only checks the `-s` substring; add a contract assertion for executable/version probe.
- **F2 — `P3.T3.1` marked complete before live PR CI evidence for AC-2/AC-9**
  - **File:** `conductor/tracks/20261221-ci-godot-cache-xdist/plan.md:73`
  - **What:** `P3.T3` / `P3.T3.1` are `[x]` while `phase-3.md` defers live PR cache-hit logs and wall-time/runner-minute measurements to post-PR watch.
  - **Why:** Local config evidence cannot prove cache hits across three OSes or the NFR-1 timing target.
  - **Fix:** During post-PR CI watch, append actual cache hit/miss status, per-job durations, and runner-minute totals to `phase-3.md` and confirm all 3×3 integration/E2E smoke and 8 unit cells pass.
  - **Requirement:** AC-2, AC-9, NFR-1
  - **Test gap:** none local; live CI watch evidence.

### Low

- **F3 — Stale `cache: pip` left on `actions/setup-python@v5` after switching to `uv`**
  - **File:** `.github/workflows/ci.yml:33` (also `ci.yml:101,140,196`, `.github/workflows/e2e-nightly.yml:39`)
  - **What:** All five uv-based jobs still configure `cache: pip` although none invoke `pip`; the `docs/TESTING_STRATEGY.md` snippet mirrors it.
  - **Why:** `uv pip` does not use pip's cache directory, so every matrix cell pays unused cache restore/save overhead.
  - **Fix:** Remove `cache: pip` from the five jobs and mirror in `docs/TESTING_STRATEGY.md`; optionally configure `setup-uv` caching.
  - **Requirement:** NFR-1, FR-5
  - **Test gap:** `test_every_ci_and_nightly_job_installs_with_uv` does not forbid `cache: pip`.
- **F4 — Inaccurate "both OSes" comment in `docs/TESTING_STRATEGY.md`**
  - **File:** `docs/TESTING_STRATEGY.md:1380`
  - **What:** Comment says "both OSes run pytest with -n auto" under a 3-OS matrix.
  - **Why:** Documentation inaccuracy introduced in Phase 3.
  - **Fix:** Change "both OSes" to "all three OSes".
  - **Requirement:** FR-7 / AC-8
  - **Test gap:** none.
- **F5 — `test_godot_matrix_and_artifact_names_are_preserved` omits promised assertions**
  - **File:** `tests/unit/test_ci_config.py:264`
  - **What:** Test name/docstring promise artifact names and coverage-gate checks, but body only asserts `godot-version`, `os`, and `fail-fast`.
  - **Why:** Weakens regression protection for NFR-2 and misleads readers.
  - **Fix:** Assert JUnit artifact names, `matrix-unit` `-n auto`, and `[tool.coverage.report].fail_under >= 80` (or narrow the name/docstring).
  - **Requirement:** NFR-2
  - **Test gap:** add the listed assertions.

## Overrides

- none

## Plan compliance

- Phase 1 (`01e57c63`), Phase 2 (`d0776865`), and Phase 3 (`b4d087d3`) each stayed within declared `Touches`; all tasks accounted for and backed by evidence.
- `P3.T3.1` live-CI evidence is deferred to post-PR CI watch (F2); local baseline/estimate and config evidence are recorded in `phase-3.md`.
- `tests/e2e/test_native_runtime.py` contains only fixture/helper refactor and call-site updates; no unrelated test logic changed.

## Out of scope

- `.github/workflows/commit-check.yml` and `.github/workflows/release.yml` still use `pip install` for standalone tools (`commitizen`, `build`, `twine`) outside FR-5 project installs.
- Pre-existing `install-godot` item: no top-level `outputs:` declaration despite writing `godot-bin` to `$GITHUB_OUTPUT`, and leftover `godot.zip`/`godot-dist` in cwd.
- `docs/CONTRIBUTING.md` local setup lines still show `pip install -e ".[dev]"`, consistent with `conductor/workflow.md`.

## Debt

- **F2** — live PR CI cache-hit/timing evidence (AC-2, AC-9, NFR-1) is captured during post-PR CI watch; accepted as non-blocking Medium because the phase subagent cannot open the PR.
- **F3, F4, F5** — Low findings queued for Phase R1 in this track.

## Doc sync

`pending` - post-review sync runs after review fixes and delta re-review.

## History

| Round | Verdict | Critical | High | Medium | Low | Fixed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | PASS WITH FINDINGS | 0 | 0 | 2 | 3 | 0 |
