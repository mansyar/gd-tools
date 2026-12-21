# Phase 3 Verification — Godot Version Cache and Parallel In-Process Doctor

- **Track:** 20261221-fast-cli-startup-lazy-loading
- **Phase:** 3 — Godot Version Cache and Parallel In-Process Doctor
- **Date:** 2026-12-21
- **Branch:** t3/fast-cli-startup-lazy-loading
- **Base commit:** 6439135f
- **Head commit:** abb17708 (evidence file committed on top)
- **Result:** verified

## Commands

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | 0 | All checks passed |
| static | `black --check src/ tests/` | 0 | 234 files unchanged |
| unit | `CI=true pytest tests/unit/test_godot.py tests/unit/test_doctor.py tests/unit/test_cli.py -q --no-cov` | 0 | 302 passed in 4.24s |
| evidence | in-process warm `run_doctor()` timing (5 runs) | 0 | median 23.50 ms, min 21.08 ms, max 87.77 ms (see `.conductor/evidence/phase-3-doctor-timing.json`) |

### Verification command note

The brief/plan literal command is:

```text
ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest tests/unit/test_godot.py tests/unit/test_doctor.py tests/unit/test_cli.py -q
```

As documented in the phase brief, `pyproject.toml` applies `--cov=gd_tools --cov-branch` with a global `fail_under = 80`, so a three-file subset fails the coverage gate even when all tests pass. Phase-local verification was run with `--no-cov`. The full `CI=true pytest` coverage gate is run by the primary at Phase 4 / integrated verification.

Also, the environment shell is PowerShell, where `CI=true <cmd>` is not valid inline syntax; the final run used `$env:CI='true'` followed by the exact commands `ruff check src/ tests/ && black --check src/ tests/ && pytest tests/unit/test_godot.py tests/unit/test_doctor.py tests/unit/test_cli.py -q --no-cov`.

## Acceptance Criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| AC-7 | Two `get_godot_version` calls against unchanged binary spawn version subprocess once; changed path/mtime/size triggers another probe; failures raise existing `GodotNotFoundError` messages. | `tests/unit/test_godot.py`: `test_get_godot_version_caches_unchanged_binary`, `test_get_godot_version_reprobes_on_mtime_change`, `test_get_godot_version_reprobes_on_size_change`, `test_get_godot_version_probes_distinct_paths_separately`, `test_get_godot_version_failure_not_cached`, `test_get_godot_version_reprobes_when_binary_disappears`, `test_get_godot_version_cache_is_thread_safe`, `test_find_godot_reuses_cached_version`, plus existing failure-message tests. | passed |
| AC-8 | `run_doctor` calls `find_godot` at most once; `check_gdtoolkit` never spawns gdlint/gdformat and reports installed/missing combinations from `shutil.which` + `find_spec`; checks run concurrently while results retain canonical order; unexpected exception yields critical `Unexpected error` without stopping others. | `tests/unit/test_doctor.py`: `test_run_doctor_resolves_godot_once`, `test_run_doctor_shares_resolved_godot_with_both_checks`, `test_run_doctor_runs_checks_concurrently_in_canonical_order`, `test_run_doctor_never_raises_on_check_exception`, `test_check_gdtoolkit_passes_when_installed` (asserts `subprocess.run` not called), missing gdlint/gdformat/package tests, critical severity test. | passed |
| AC-9 | Doctor human/JSON output, exit codes, and `doctor --fix` behavior match existing tests, including concurrent-run determinism. | `tests/unit/test_doctor.py` existing output/fix tests and `tests/unit/test_cli.py` doctor tests all pass (302 passed combined run). `test_run_doctor_runs_checks_concurrently_in_canonical_order` asserts deterministic canonical order. | passed |

## Evidence Paths

- `conductor/tracks/20261221-fast-cli-startup-lazy-loading/verification/phase-3.md` (this file)
- `.conductor/evidence/phase-3-doctor-timing.json` (warm doctor timing and check output snapshot; gitignored)

## Deviations

None. All edits are within the phase Touches: `src/gd_tools/godot.py`, `src/gd_tools/doctor.py`, `tests/unit/test_godot.py`, `tests/unit/test_doctor.py`.

## Notes

- Godot version cache lives in-process in `godot.py`, keyed by `(realpath, mtime_ns, size)`, guarded by a `threading.Lock` held across the probe so concurrent callers share one subprocess; unsuccessful probes are never stored and unstattable/missing paths bypass the cache. `find_godot` continues to delegate to `get_godot_version`, so both public functions benefit.
- `check_godot_binary` and `check_godot_version` remain callable standalone with their existing signatures; `run_doctor` passes a single pre-resolved `GodotInfo` (or resolution error) via optional keyword-only arguments.
- `check_gdtoolkit` now imports only `shutil` and `importlib.util`, reporting missing executables and/or missing `gdtoolkit` package without subprocesses; `subprocess` import was removed from `doctor.py`.
- `run_doctor` runs all nine checks in a `ThreadPoolExecutor` and collects futures in submission order, preserving canonical result order and per-check exception isolation.
- Warm in-process doctor timing measured median 23.50 ms (well under the 400 ms NFR-2 target) on the reference machine; recorded as evidence, not an assertion.
- Task commits: `62b54a31` (P3.T1 godot cache), `abb17708` (P3.T2 doctor), plus this evidence file commit.

## Primary verification

- Independently ran `ruff check src/ tests/`, `black --check src/ tests/`, and `CI=true pytest tests/unit/test_godot.py tests/unit/test_doctor.py tests/unit/test_cli.py -q --no-cov`: all passed (302 tests passed).
- `phase_guard.py --phase 3 --reported-commits 62b54a31,abb17708,240c8e9b --phase-base 6439135f`: `ok: true`, clean tree, no touches/state/secret violations.
- Confirmed Godot version probing is cached by path/mtime/size and `doctor` resolves Godot once, checks gdtoolkit in-process, and preserves deterministic canonical order and exception isolation; warm in-process doctor median 23.50 ms.
- Verdict: verified. Full `CI=true pytest` coverage gate remains scheduled for Phase 4 / integrated verification.