# Review: Cache Godot binaries in CI, session-import E2E fixtures, and enable xdist on integration/E2E

- **Track:** `20261221-ci-godot-cache-xdist`
- **Type:** `chore`
- **Branch:** `t3/ci-godot-cache-xdist`
- **Range:** `f147451f..25d1dddf` (final code tree `25d1dddf`)
- **Date:** `2026-12-21`
- **Verdict:** `PASS WITH FINDINGS`

## Summary

The implementation delivers all local/config changes for the track and passes
all configured checks on the final code tree `25d1dddf`. Review found no
Critical or High findings. Round 1 found two Medium findings (corrupt-cache
probe hardening in `install-godot`; live PR CI evidence for AC-2/AC-9 deferred
to post-PR watch) and three Low findings (stale `cache: pip`, "both OSes"
comment typo, incomplete contract-test assertions). Phase R1 (`7873e269`)
resolved F1, F3, F4, F5. Delta re-review round 2 verified those fixes and
raised two Low hardening findings (F6 fallback `cp` mode preservation, F7
contract-test ordering assertion matching a comment). Fast-path Phase R2
(`25d1dddf`) resolved F6 and F7. Only F2 remains as accepted, non-blocking
Medium debt to capture live PR CI cache-hit/timing evidence during post-PR CI
watch (`review.strict: false`).

## Verification

Configured checks were independently verified on the final code tree
`25d1dddf` (only `conductor/` state/docs changed since):

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| test | `CI=true pytest -n auto -q` (final tree, default addopts incl. coverage) | pass — 2855 passed, 18 skipped in 244.51s; 94.72% coverage; no `htmlcov/` | `verification/phase-R2.md` |
| test | `CI=true pytest` (R1 tree, default addopts serial) | pass — 2855 passed, 18 skipped in 626.18s; 94.72% coverage; no `htmlcov/` | `verification/phase-R1.md` |
| coverage | channel coverage 94.72% ≥ 80%; branch coverage maintained | pass | `verification/phase-R2.md` |
| lint | `ruff check src/ tests/` | pass | `verification/phase-R2.md` |
| format | `black --check src/ tests/` | pass — 235 files unchanged | `verification/phase-R2.md` |
| typecheck | `echo 'no typecheck configured'` | n/a — no typechecker configured | `verification/integrated.md` |
| build | `python -m build` | not configured for local verification layers; no packaging changes | `verification/integrated.md` |
| CI contract | `pytest tests/unit/test_ci_config.py --no-cov -q` | pass — 12 passed in 0.23s | `verification/phase-R2.md` |
| E2E smoke | `pytest tests/e2e/test_native_runtime.py -m "e2e and e2e_smoke" --no-cov -n 2 -q` | pass — 2 passed in 10.23s | `verification/phase-3.md` |

## Requirements

| ID | Implemented by | Verified by | Status |
| --- | --- | --- | --- |
| FR-1 | P1.T1 (`.github/actions/install-godot/action.yml`) | `test_ci_config.py`, `phase-3.md`; corrupt-cache healing hardened in F1/R1 and F6/R2 | covered |
| FR-2 | P2.T1/P2.T2 (`tests/e2e/test_native_runtime.py`) | `phase-2.md`, E2E smoke `-n 2` | covered |
| FR-3 | P1.T2/P1.T3 (`ci.yml`, `e2e-nightly.yml`) | `test_ci_config.py`, `phase-2.md`, live CI pending | covered (live pending) |
| FR-4 | P1.T2 (`ci.yml`) | `test_ci_config.py` | covered |
| FR-5 | P1.T3 (`ci.yml`, `e2e-nightly.yml`) | `test_ci_config.py`; stale `cache: pip` removed in R1 | covered |
| FR-6 | P1.T3 (`pyproject.toml`, `ci.yml`) | `test_ci_config.py`, `phase-3.md` local measurement | covered |
| FR-7 | P3.T1 (`docs/TESTING_STRATEGY.md`, `docs/CONTRIBUTING.md`) | Diff review; comment typo fixed in R1 | covered |
| NFR-1 | P1/P3 | Local measurements in `phase-3.md`; live PR CI timing pending (F2) | partial (pending live CI) |
| NFR-2 | P1–P3 | `phase-3.md`, `test_ci_config.py`; assertions strengthened in R1 | covered |
| NFR-3 | P1.T2/P1.T3 | Workflow review: `contents: read`, no new secrets/runtime deps | covered |
| NFR-4 | P1.T2/P1.T3 | Workflow/action review (OS guards, `cygpath`, xattr/codesign) | covered (local; live pending) |
| NFR-5 | P2.T1/P2.T2 | `phase-2.md`, fixture audit | covered |
| NFR-6 | P3.T2 | `phase-3.md` full regression | covered |
| AC-1 | P1.T1 | `test_ci_config.py` | covered |
| AC-2 | P1.T1/P1.T2 | Cache action/config verified; repeat-run cache-hit logs pending post-PR watch (F2) | partial (live pending) |
| AC-3 | P2.T1/P2.T2 | `phase-2.md` import counts, fixture audit | covered |
| AC-4 | P1.T2/P1.T3 | `test_ci_config.py`, local `-n 2` smoke; live matrix pending | partial (live pending) |
| AC-5 | P1.T2 | `test_ci_config.py` | covered |
| AC-6 | P1.T3 | `test_ci_config.py`; live Linux/Windows/macOS pending | covered (local; live pending) |
| AC-7 | P1.T3 | `test_ci_config.py`, `phase-3.md` | covered |
| AC-8 | P3.T1 | Docs diff review; typo fixed in R1 | covered |
| AC-9 | P3.T3 | Baseline/estimate in `phase-3.md`; live PR CI measurement pending (F2) | partial (pending live CI) |
| AC-10 | P1–P3 | `phase-3.md`, `integrated.md` | covered |

## Findings

### Critical

- none

### High

- none

### Medium

- **F1 — `check-godot` only checks non-emptiness, not executability or corruption** — **Resolved in Phase R1 (`7873e269`)**
  - **File:** `.github/actions/install-godot/action.yml:33-49`
  - **What:** `check-godot` checked non-emptiness only and set `ready=true` without checking executability or running `godot --version`.
  - **Why:** A truncated, corrupted, non-executable, or invalidly signed cached binary could skip fallback download and fail `Verify Godot installation` instead of healing as required by the corrupt-cache edge case.
  - **Fix:** `check-godot` now checks POSIX executability and runs the cached binary's `--version` probe before `ready=true`; failure sets `ready=false`, triggering clean download/extract. Contract assertions added in `tests/unit/test_ci_config.py`.
  - **Requirement:** FR-1 / corrupt-cache edge case
  - **Test gap:** closed by R1 assertions; F6/R2 additionally clears stale destination before overwrite and F7/R2 fixes probe-ordering assertion.
- **F2 — `P3.T3.1` marked complete before live PR CI evidence for AC-2/AC-9**
  - **File:** `conductor/tracks/20261221-ci-godot-cache-xdist/plan.md:73`
  - **What:** `P3.T3` / `P3.T3.1` are `[x]` while `phase-3.md` defers live PR cache-hit logs and wall-time/runner-minute measurements to post-PR watch.
  - **Why:** Local config evidence cannot prove cache hits across three OSes or the NFR-1 timing target.
  - **Fix:** During post-PR CI watch, append actual cache hit/miss status, per-job durations, and runner-minute totals to `phase-3.md` and confirm all 3×3 integration/E2E smoke and 8 unit cells pass.
  - **Requirement:** AC-2, AC-9, NFR-1
  - **Test gap:** none local; live CI watch evidence.

### Low

- **F3 — Stale `cache: pip` left on `actions/setup-python@v5` after switching to `uv`** — **Resolved in Phase R1 (`7873e269`)**
  - **File:** `.github/workflows/ci.yml`, `.github/workflows/e2e-nightly.yml`, `docs/TESTING_STRATEGY.md`
  - **What:** All five uv-based jobs configured `cache: pip` although none invoke `pip`; docs snippet mirrored it.
  - **Fix:** Removed `cache: pip` from all five jobs and four docs snippet occurrences; contract test forbids it on CI/nightly setup-python steps.
  - **Requirement:** NFR-1, FR-5
  - **Test gap:** closed by R1 contract assertion.
- **F4 — Inaccurate "both OSes" comment in `docs/TESTING_STRATEGY.md`** — **Resolved in Phase R1 (`7873e269`)**
  - **File:** `docs/TESTING_STRATEGY.md:1377`
  - **What:** Comment said "both OSes run pytest with -n auto" under a 3-OS matrix.
  - **Why:** Documentation inaccuracy introduced in Phase 3.
  - **Fix:** Changed comment to "all three OSes run pytest with -n auto".
  - **Requirement:** FR-7 / AC-8
  - **Test gap:** none.
- **F5 — `test_godot_matrix_and_artifact_names_are_preserved` omits promised assertions** — **Resolved in Phase R1 (`7873e269`)**
  - **File:** `tests/unit/test_ci_config.py:292-326`
  - **What:** Test name/docstring promised artifact names and coverage-gate checks, but body only asserted `godot-version`, `os`, and `fail-fast`.
  - **Fix:** Now asserts JUnit artifact names for all five jobs, `matrix-unit` `-n auto`, and `[tool.coverage.report].fail_under >= 80`.
  - **Requirement:** NFR-2
  - **Test gap:** closed by R1 assertions.
- **F6 — Fallback `cp` preserves non-executable mode on existing cached binary** — **Resolved in Phase R2 (`25d1dddf`)**
  - **File:** `.github/actions/install-godot/action.yml:121-125`
  - **What:** Fallback `cp` over an existing non-executable cached destination preserved the destination inode's mode instead of adopting extracted `+x`.
  - **Fix:** Remove stale destination with `rm -f "${install_dir}/${target_name}"` before `cp`; contract test asserts ordering.
  - **Requirement:** FR-1 / AC-1
  - **Test gap:** closed by R2 contract assertion.
- **F7 — `check_run.index("--version")` matches the comment, not the probe command** — **Resolved in Phase R2 (`25d1dddf`)**
  - **File:** `tests/unit/test_ci_config.py:85-87`
  - **What:** Ordering assertion matched `--version` in the preceding comment rather than the executable probe line.
  - **Fix:** Assert `check_run.index('"$cached_bin" --version') < check_run.index('echo "ready=true" >> "$GITHUB_OUTPUT"')`.
  - **Requirement:** NFR-2
  - **Test gap:** closed by R2 assertion.

### Resolution log

- Round 1 → Phase R1 (`7873e269`): F1, F3, F4, F5 resolved.
- Round 2 delta re-review: F1/F3/F4/F5 confirmed resolved; F6, F7 Low identified.
- Fast-path Phase R2 (`25d1dddf`): F6, F7 resolved; only deferred Medium F2 remains.

## Overrides

- none

## Plan compliance

- Phase 1 (`01e57c63`), Phase 2 (`d0776865`), and Phase 3 (`b4d087d3`) each stayed within declared `Touches`; all tasks accounted for and backed by evidence.
- Phase R1 (`7873e269`) stayed within its five declared `Touches`; fast-path Phase R2 (`25d1dddf`) edited only `.github/actions/install-godot/action.yml` and `tests/unit/test_ci_config.py` within review-fix Touches plus evidence.
- `P3.T3.1` live-CI evidence is deferred to post-PR CI watch (F2); local baseline/estimate and config evidence are recorded in `phase-3.md`.
- `tests/e2e/test_native_runtime.py` contains only fixture/helper refactor and call-site updates; no unrelated test logic changed.

## Out of scope

- `.github/workflows/commit-check.yml` and `.github/workflows/release.yml` still use `pip install` for standalone tools (`commitizen`, `build`, `twine`) outside FR-5 project installs.
- Pre-existing `install-godot` item: no top-level `outputs:` declaration despite writing `godot-bin` to `$GITHUB_OUTPUT`, leftover `godot.zip`/`godot-dist` in cwd, and pre-existing comment "both platforms" at line 143.
- `docs/CONTRIBUTING.md` local setup lines still show `pip install -e ".[dev]"`, consistent with `conductor/workflow.md`.

## Debt

- **F2** — live PR CI cache-hit/timing evidence (AC-2, AC-9, NFR-1) is captured during post-PR CI watch and appended to `verification/phase-3.md`; accepted as non-blocking Medium because the phase subagent cannot open the PR.

## Doc sync

`none` - post-review sync found no additional product/tech/strategy doc
changes needed after R2 (the R1 `docs/TESTING_STRATEGY.md` fixes are already
in `7873e269`); `review.md` and `metadata.json` updated and integrated
verification refreshed for final tree `25d1dddf`.

## History

| Round | Verdict | Critical | High | Medium | Low | Fixed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | PASS WITH FINDINGS | 0 | 0 | 2 | 3 | 0 |
| 2 | PASS WITH FINDINGS | 0 | 0 | 1 | 0 | 6 |
