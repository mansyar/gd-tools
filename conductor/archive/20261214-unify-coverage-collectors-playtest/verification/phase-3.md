# Phase 3 Verification — Live Playtest Regression Tests & Documentation Sync

- Track: 20261214-unify-coverage-collectors-playtest — Unify GDScript coverage collectors and fix playtest/addon parity
- Phase: 3
- Date: 2026-12-14
- Branch: t3/unify-coverage-collectors-playtest
- Base: dbffea8916b97ae608e9865b9c1e40a970f8e423
- Head (at writing): ef156973 (evidence commit follows)
- Result: **verified**

## Summary of changes

- `tests/integration/test_coverage_playtest.py` (P3.T1): appended
  Godot-live playtest regression coverage to `SUBJECT_SOURCE` without
  shifting any existing line (later methods appended at the end,
  line numbers computed dynamically):
  - `static_work` — instrumented `static func` records hits via the
    static `GdToolsCoverage.hit` entrypoints.
  - `inferred_ternary(flag)` — `var value := 10 if flag else 20` with
    plan `warning_ignores` entries and operand spans; asserts the
    same-line `@warning_ignore("inference_on_variant")` injection
    keeps the session free of `SCRIPT ERROR`s.
  - `blank_line_body` — blank lines after the func and `if` headers
    exercise the core's blank-line-skipping `_detect_body_indent`.
  All three assert every tracked line hit and no `omitted` entries.
- `tests/integration/test_coverage_playtest_cli.py` (P3.T2): added
  end-to-end CLI tests driven through the real `coverage run`
  command. A genuine omission is forced with
  `scripts/uninstrumentable.gd` (references an undefined type, so
  the Lark plan parses it but Godot's reload/instrumentation fails
  and the collector records an omission):
  - ungated run exits 0, warns `Coverage is partial` naming the
    target with `Cause:`, prints the instrumented-set figure
    (`N-1/N instrumented`) plus `whole plan`, writes
    `coverage.json` with the `omitted` entry, and still writes the
    report;
  - the same run with `--min 1` exits 2 with
    `Coverage measurement is incomplete`, and the report is still
    written first.
- `docs/ARCHITECTURE.md` (P3.T3): §2 pipeline table and native-runtime
  note, Part 5 intro, §5.2, and §11.11 now document the shared
  `coverage_core.gd` (stateless core both collectors preload and
  delegate to: branch validation, operand wrapping, header scanning
  with blank-line-tolerant indent detection, tracker injection with
  plan `warning_ignores`, short-arm derivation, payload assembly,
  atomic `.tmp`-rename writes), the static `GdToolsCoverage`
  hit entrypoints that make instrumented `static func` bodies work,
  and the stricter playtest-side partial-measurement gate.
- `docs/USER_GUIDE.md` (P3.T3): §1.4 now describes the startup check
  over **both** addons (`gd-tools-coverage` and `gd-tools-test`,
  one warning per addon) and the hard gate for `test --coverage`
  **and** `coverage run`; §3.7.7 documents the coverage-run addon
  gate, `_GDTCoverage` autoload verification, the Godot-version
  warning, omission warnings with instrumented-vs-whole-plan
  figures, and the exit-2 partial `--min`/`--min-branch` refusal
  (distinct from the exit-1 percentage threshold) in the flag table,
  How-it-works list, exit-code table, and Requires paragraph.

## Commands

| Layer | Command | Exit | Summary |
|-------|---------|------|---------|
| lint | `ruff check src/ tests/` | 0 | All checks passed |
| format | `black --check src/ tests/` | 0 | 202 files would be left unchanged |
| test | `$env:CI='true'; pytest tests/unit -q` | 0 | 1881 passed, 3 skipped (94.97% coverage, ≥80 gate reached) |
| test | `$env:CI='true'; pytest tests/integration -q` | 1 | 122 passed, but pytest-cov `--cov-fail-under=80` fails the subset run (43.78%) — anticipated in the brief |
| test | `$env:CI='true'; pytest tests/integration -q --no-cov` | 0 | 122 passed in 42.55s (confirmation run) |
| test | `$env:CI='true'; pytest -m e2e_smoke -q` | 1 | 5 passed, 2163 deselected, but the same subset coverage gate fails (43.57%) — anticipated in the brief |
| test | `$env:CI='true'; pytest -m e2e_smoke -q --no-cov` | 0 | 5 passed in 68.46s (confirmation run) |

Targeted runs during development: the 3 new playtest tests
(`-q --no-cov`) passed, and the 2 new CLI omission/gate tests
(`-q --no-cov`) passed; `black` was run on the touched test files
before the final `--check`.

## Acceptance criteria

| ID | Criterion | Evidence | Status |
|----|-----------|----------|--------|
| AC-2 | Playtest (`coverage.gd`/core) instrumentation handles `static func` bodies, `warning_ignores` on `:=` expressions, and blank-line body indentation against real Godot | `test_playtest_static_func_is_instrumented`, `test_playtest_warning_ignores_on_inferred_ternary`, `test_playtest_blank_line_body_indent` in `tests/integration/test_coverage_playtest.py` (live Godot sessions; assert hits recorded, no `SCRIPT ERROR`, no `omitted`); included in the 122-test integration suite run; fixtures deploy the whole addon directory (`coverage_core.gd` included via copytree) | Pass |
| AC-4 | `coverage run` playtest parity: omission warnings, instrumented-set summary, and exit-2 refusal of a partial measurement under `--min` (Phase 2 behavior) verified end-to-end through the CLI | `test_coverage_run_warns_on_uninstrumentable_target` (exit 0 ungated; `Coverage is partial` + path + `Cause:`; `N-1/N instrumented` + `whole plan` figures; `coverage.json` `omitted` entry; report written) and `test_coverage_run_min_gate_refuses_partial_measurement` (exit 2 with `--min 1`; `Coverage measurement is incomplete`; report still written) in `tests/integration/test_coverage_playtest_cli.py`; full integration suite green | Pass |
| AC-5 | Startup checks cover both addons; docs reflect the gate (Phase 2 behavior, Phase 3 docs scope) | `docs/USER_GUIDE.md` §1.4 documents the dual-addon startup warnings (one per addon) and the hard gate for both `test --coverage` and `coverage run`; behavior itself verified in Phase 2 (`addon_check.py` loop + unit tests) and not changed here | Pass |

## Evidence paths

- This file: `conductor/tracks/20261214-unify-coverage-collectors-playtest/verification/phase-3.md`
- Commits: `96bde378` (test: playtest static-func / warning-ignore / blank-line regressions), `348d4ed5` (test: CLI omission warnings + `--min` exit-2 gate), `ef156973` (docs: shared core + playtest gate parity)
- Changed files vs base: `tests/integration/test_coverage_playtest.py`, `tests/integration/test_coverage_playtest_cli.py`, `docs/ARCHITECTURE.md`, `docs/USER_GUIDE.md` (4 files, +395/-31)

## Deviations

- The brief's verification command chains subset runs
  (`pytest tests/integration -q`, `pytest -m e2e_smoke -q`) that hit
  pytest-cov's `--cov-fail-under=80` gate and exit 1 despite all
  tests passing (122 passed / 5 passed). Per the brief's own note,
  both were confirmed with `--no-cov` (exit 0) and the fact is
  recorded here; no test failures were involved.
- No files outside the phase Touches list were modified. The brief's
  deployment warning was checked: both playtest integration fixtures
  deploy the addon with `shutil.copytree` of the whole
  `gd-tools-coverage` directory, so `coverage_core.gd` already ships
  alongside `coverage.gd` — no fixture change was needed.

## Notes

- Phase 3 is tests/docs only; no product code changed. AC-1 and
  AC-3 belong to Phases 1–2 and are not re-verified here.
- The new CLI omission tests force a real collector omission (a
  script Godot cannot reload) rather than mocking the Python
  reconciliation, so the full chain — plan → live Godot
  instrumentation failure → `omitted` in `coverage.json` →
  reconciliation warning/figures → exit-2 gate — is exercised.

## Primary verification

- `ruff check src/ tests/` -> exit 0 (`All checks passed!`)
- `black --check src/ tests/` -> exit 0 (`202 files would be left unchanged.`)
- `$env:CI="true"; pytest tests/unit -q` -> exit 0 (`1881 passed, 3 skipped in 25.34s`, total coverage `94.97%`)
- `$env:CI="true"; pytest tests/integration -q --no-cov` -> exit 0 (`122 passed in 44.62s`)
- `$env:CI="true"; pytest -m e2e_smoke -q --no-cov` -> exit 0 (`5 passed, 2163 deselected in 69.34s`)
- Reviewed `docs/ARCHITECTURE.md` and `docs/USER_GUIDE.md` diffs for accuracy against Phases 1–2 behavior.
- Result: verified (checkpoint `9b400b49`).
