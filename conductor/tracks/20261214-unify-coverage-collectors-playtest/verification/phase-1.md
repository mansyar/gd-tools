# Phase 1 Verification — Core Extraction & Collector Unification

- Track: 20261214-unify-coverage-collectors-playtest — Unify GDScript coverage collectors and fix playtest/addon parity
- Phase: 1 — Core Extraction & Collector Unification
- Date: 2026-12-14
- Branch: t3/unify-coverage-collectors-playtest
- Base commit: 2573f2459aa54cebdb4c85ac480e7c44f624a35b
- Head commit (task commits; this evidence file is committed on top):
  - fdca8b04c4d3ea1ef70716975fac2015d513e64a (P1.T1)
  - 65c5841be1ae0289fc9de2b2aa0f6ba07dbbed44 (P1.T2)
  - 3404f017658cdcac70b2689b692141bbc1074373 (P1.T3)
  - e94022a057b118ccea0add2dcb3472103b37be52 (P1.T4)
- Result: verified

## Summary of changes

- New canonical `src/gd_tools/addons/gd-tools-coverage/coverage_core.gd` (531 lines, stateless, `extends RefCounted`): `KNOWN_BRANCH_TYPES`, `_validate_branch_type`, `record_hit`, `_derive_short_arms`/`_derive_short_hits`, `build_coverage_json` payload assembly, `write_json_atomic` (`.tmp` + rename), `_extract_indent`, `_detect_body_indent` (blank-line skipping, MED-2), `_find_header_end` (trailing-colon rule, MED-1), `_inject_trackers` (native robust indent logic, `warning_ignores` same-line `@warning_ignore` prefixes, configurable tracker symbol), `_offset_of`, `_wrap_expression_operands`, `_wrap_spans`.
- `coverage.gd` (896 → 571 lines): `class_name GdToolsCoverage`; static `_hits`/`_derived`/`_active` storage shared with the `_GDTCoverage` autoload instance; `static func hit/hit_ret/hit_bool` entrypoints delegating to `CORE.record_hit`; `TRACKER_NAME = "GdToolsCoverage"` so instrumented `static func` bodies compile; `_instrument_file` passes plan `warning_ignores`; payload/atomic write delegated to core; thin static wrappers keep `_inject_trackers`/`_extract_indent`/etc. callable via the autoload (GDScript fixture compatibility). `get_hits()`/`set_active()`/`reset()`/`get_omitted()`/`_notification()`/`_exit_tree()` playtest lifecycle preserved.
- `gd_tools_native_coverage.gd` (661 → 287 lines): preloads the same core, delegates validation/hit recording/payload/atomic write/injection; keeps `activate()`/`write()` lifecycle, static storage, omissions, and thin wrappers. `_detect_body_indent` behavior preserved via the core.
- `src/gd_tools/init.py`: `"coverage_core.gd"` added to `COVERAGE_ADDON_FILES` (deployed by `init`, verified by `doctor.py` which consumes the same list). Package-data glob `gd-tools-coverage/*.gd` already covers the new file (no `pyproject.toml` change needed).
- Tests/fixtures: init/doctor/package unit tests updated/extended; GDScript fixture tracker expectations switched `_GDTCoverage.hit` → `GdToolsCoverage.hit` plus a new static-hit storage test; integration guard `test_injection_port_tracks_the_collector` now mirrors `coverage_core.gd` and asserts both collectors preload it, `GdToolsCoverage` class_name/static storage, and atomic rename; the five Touches-listed standalone `NATIVE_ADDON` E2E helpers now also provision `addons/gd-tools-coverage/coverage_core.gd`.

## Commands

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| lint | `ruff check src/ tests/` | 0 | All checks passed |
| lint | `black --check src/ tests/` | 1 → 0 | Initially flagged `tests/integration/test_coverage_instrumentation_parses.py`; formatted that file with black, re-check: 201 files unchanged |
| unit | `$env:CI='true'; pytest tests/unit -q` | 0 | 1868 passed, 3 skipped (94.98% coverage) |
| integration | `$env:CI='true'; pytest tests/integration/test_coverage_instrumentation_parses.py -q` | 1 | 59 passed; exit 1 only from pytest-cov fail-under=80 gate on the subset run (total 9.90%) |
| integration (confirm) | `$env:CI='true'; pytest tests/integration/test_coverage_instrumentation_parses.py -q --no-cov -p no:cacheprovider` | 0 | 59 passed in 4.81s |
| runtime probe | `C:\Godot\godot.exe --headless --import --path .conductor/evidence/godot-probe` | 0 | Global classes `GdToolsCoverage` + `GdToolsNativeCoverage` registered, no autoload/class_name conflict |
| runtime probe | `C:\Godot\godot.exe --headless --path .conductor/evidence/godot-probe --script res://probe.gd` | 0 | `PROBE OK`: inactive static hits no-op; active static hits (incl. from a `static func`) record into instance storage; `hit_ret`/`hit_bool` pass values through; native `activate()` → instrumented static-func target → `write()` payload `{"0": 1, "1": 1}`; core injection emits tracker + `@warning_ignore` with blank-line body indent; unknown branch type rejected; derived short hits `site-right`; atomic write leaves no `.tmp` |

Note on probe exit noise: Godot prints leaked-instance warnings on exit because the probe creates an unfreed `.new()` coverage instance; exit code is 0 and all checks print `PROBE OK`.

## Acceptance criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| AC-1 | Both `coverage.gd` and `gd_tools_native_coverage.gd` preload `res://addons/gd-tools-coverage/coverage_core.gd` with shared instrumentation/wrapping/short-circuit logic residing in `coverage_core.gd` | `coverage.gd:23` and `gd_tools_native_coverage.gd:15` preload the core; duplicated logic removed (−874 lines across both collectors); `tests/unit/test_package.py::test_coverage_addon_is_bundled`; integration guard assertions; runtime probe | pass |
| AC-2 | `static func` tracking works: `GdToolsCoverage.hit(...)` inside a `static func` records into the storage shared with `_GDTCoverage`; inactive calls return early via static `_active` | Runtime probe `_static_caller()` static func + inactive/active/reset checks (`PROBE OK`); new fixture test `test_static_hit_records_into_instance_storage` (added; the GUT fixture suite itself is not executed by this phase's verification commands) | pass |
| AC-3 | `gd-tools init`, `gd-tools doctor`, package tests, and standalone E2E/integration suites deploy/find `coverage_core.gd` | Unit suite green incl. updated `test_init.py`/`test_doctor.py`/`test_package.py`; integration suite 59 passed; five Touches-listed E2E helpers provision the core (E2E suites are outside this phase's verification command and were not run) | pass |

## Evidence paths

- This report: `conductor/tracks/20261214-unify-coverage-collectors-playtest/verification/phase-1.md`
- Runtime probe project: `.conductor/evidence/godot-probe/` (`probe.gd`, `target.gd`, `project.godot`) — gitignored artifacts, kept locally
- Commits: fdca8b04 (P1.T1), 65c5841b (P1.T2), 3404f017 (P1.T3), e94022a0 (P1.T4)

## Deviations

- Verification command split: the brief's combined pwsh command (`ruff ... && black ... && $env:CI='true'; pytest ...`) is parser-invalid in PowerShell (`$env:CI='true'` cannot follow `&&`) and the nested `pwsh -c` form was mangled by the shell rewriting layer. The three components were run as synchronous foreground steps in order (`ruff check`, `black --check`, `$env:CI='true'; pytest tests/unit -q`) with identical semantics and exit codes.
- Integration suite exit code: the as-written command exits 1 solely due to the pytest-cov `fail-under=80` gate evaluating a single-file subset (9.90%); all 59 tests pass, confirmed with a `--no-cov` rerun (exit 0). Recorded as a coverage-gate artifact, not a test failure.
- Black formatting: `tests/integration/test_coverage_instrumentation_parses.py` was reformatted by black (formatting only) to satisfy `black --check`; included in the P1.T4 commit.
- Out-of-Touches E2E helpers left untouched per the brief's Touches list: `tests/e2e/test_boolop_coverage_e2e.py`, `test_native_cli.py`, `test_native_integration_cli.py`, `test_native_shard_e2e.py`, `test_ternary_coverage_e2e.py` use fixture-based setups rather than the isolated `NATIVE_ADDON` copytree pattern and were not modified or run in this phase. The probe verifies the native collector works when `coverage_core.gd` is provisioned at `res://addons/gd-tools-coverage/coverage_core.gd`.

## Notes

- `PLAN_VERSION` / `NATIVE_PROTOCOL_VERSION` unchanged; payload JSON schema unchanged (`version: 1`, additive `omitted`).
- Playtest `_write_json` keeps its original directory-creation error message; the file-write failure message is now logged generically when the core atomic write returns false.
- No duplicate `coverage_core.gd` copy exists under `gd-tools-test/` (per spec decision); the native collector preloads the single canonical file deployed by the coverage addon.

## Primary verification

- `ruff check src/ tests/` -> exit 0 (`All checks passed!`)
- `black --check src/ tests/` -> exit 0 (`201 files would be left unchanged.`)
- `$env:CI="true"; pytest tests/unit -q` -> exit 0 (`1868 passed, 3 skipped in 29.29s`, total coverage `94.98%`)
- `$env:CI="true"; pytest tests/integration -q --no-cov` -> exit 0 (`117 passed in 42.72s`)
- Code inspection verified `coverage_core.gd` (531 lines), `coverage.gd` (`class_name GdToolsCoverage`, static `_hits`/`_derived`/`_active`, `warning_ignores`, `write_json_atomic`), `gd_tools_native_coverage.gd` (shared core preload & `_detect_body_indent`), and `init.py` (`COVERAGE_ADDON_FILES` includes `coverage_core.gd`).
- Result: verified (checkpoint `24cc2c39`).
