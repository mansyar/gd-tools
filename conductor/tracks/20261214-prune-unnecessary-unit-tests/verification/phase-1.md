# Phase 1 Verification — Version/Schema Decoupling, Dead Legacy-GUT Cleanup, and CI Matrix Removal

- **Track:** 20261214-prune-unnecessary-unit-tests — Prune unnecessary, dead-legacy, and brittle unit tests
- **Phase:** 1
- **Date:** 2026-12-14
- **Branch:** chore/20261214-prune-unnecessary-unit-tests
- **Base commit:** e15918e99260ab8ecd2b12006822a65c9688db6a
- **Head commit (code):** e54a0ee (this evidence file is committed separately on top)
- **Result:** partial — all phase tests pass, but the exact verification chain exits 1 on the two pytest steps solely because the project coverage gate (`fail_under = 80` in `pyproject.toml`) is applied to subset runs. See Deviations/Notes.

## Commits

| Task | Commit | Subject |
| --- | --- | --- |
| P1.T1 | 5e7d04f | refactor(schema): Decouple generated schema from package version |
| P1.T2 | b900299 | test(protocol): Check live GDScript protocol version parity |
| P1.T3 | 876c69a | test(legacy): Remove dead vendored-GUT fixtures and historical guard suites |
| P1.T4 | e54a0ee | test(ci): Remove CI matrix meta-tests |

## Commands

Exact phase verification (PowerShell: `$env:CI='true'` set before each `pytest` invocation, components run in order on the foreground):

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| static | `ruff check src/ tests/` | 0 | All checks passed |
| static | `black --check src/ tests/` | 0 | 201 files would be left unchanged |
| unit | `pytest tests/unit -k "version or schema or plan_generator or native_protocol or godot_requirement or native_discovery or config or doctor or migration" -q` (with `CI=true`) | 1 | 653 passed, 1206 deselected; exit 1 solely from `ERROR: Coverage failure: total of 52 is less than fail-under=80` (51.85% on this subset). One pre-existing `SyntaxWarning` in `tests/unit/test_watch_observer.py:205` (Phase 2 scope, P2.T1.2). |
| integration | `pytest tests/integration -q` (with `CI=true`) | 1 | 104 passed; exit 1 solely from coverage fail-under (42.87% on this subset). |

Supplementary runs (same selections, coverage collection disabled) proving the test layers themselves pass:

| Layer | Command | Exit | Summary |
| --- | --- | --- | --- |
| unit | `pytest tests/unit -k "version or schema or plan_generator or native_protocol or godot_requirement or native_discovery or config or doctor or migration" -q --no-cov` (with `CI=true`) | 0 | 653 passed, 1206 deselected |
| integration | `pytest tests/integration -q --no-cov` (with `CI=true`) | 0 | 104 passed |

Targeted per-task runs during implementation (all with `--no-cov`, `CI=true`): test_schema+test_version 14 passed; plan_generator trio + test_native_protocol 139 passed; godot_requirement+native_discovery+config+doctor+migration_reporter+native_cli 246 passed; relocation checks 29 passed.

## Acceptance Criteria

| ID | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| AC-1 | `docs/gd-tools.schema.json` matches `generate_schema_text()` with no version string in `description`; `test_package_version_is_0_8_0`, `test_generate_schema_description_names_version`, and all 3 `PLAN_VERSION == 9` tests removed; `test_native_protocol.py` verifies live Python ↔ GDScript `PROTOCOL_VERSION` parity | `src/gd_tools/schema.py` no longer imports `__version__`; description is the static `"Configuration schema for gd-tools.toml."` (docs line 197). `test_checked_in_schema_snapshot_is_current` kept and passing. Grep of `tests/unit` finds no `test_package_version_is_0_8_0`, `test_generate_schema_description_names_version`, `PLAN_VERSION == 9`, or `test_protocol_v4_is_current`. New `test_protocol_version_matches_gdscript_runners` parses `const PROTOCOL_VERSION := <N>` from both `gd_tools_test_runner.gd` and `gd_tools_test_preflight.gd` and compares to `NATIVE_PROTOCOL_VERSION`; passing. | pass |
| AC-2 | `spike/` has 0 tracked files; `conftest.py` contains no `VENDORED_GUT_DIR` / `compatible_gut` helpers; `test_gut_removal_guards.py`, `test_bridge_removal.py`, `test_removal_phase2.py` deleted; non-duplicate behavioral checks remain passing in owning files | `git ls-files spike` = 0 (268 deleted in 876c69a, directory gone). `conftest.py` helpers `VENDORED_GUT_DIR`, `gut_required_godot_minor`, `require_gut_compatible`, `compatible_gut` and `import re` removed; the 7 vendored-GUT tests removed from `test_godot_requirement.py` (7 `require_godot_binary` tests retained and passing). All three named files deleted. Relocations below all pass in the verification selection. | pass |
| AC-3 | `tests/unit/test_ci_matrix.py` deleted; CI matrix YAML not pinned by unit tests | File deleted in e54a0ee; `.github/workflows/ci.yml` untouched. | pass |
| NFR-1 | `ruff`, `black`, unit and integration suites exit 0 after the track | ruff/black exit 0. Unit/integration test selections pass (653 + 104) but the exact commands exit 1 due to the 80% coverage fail-under applying to subset runs (see Result). Full-suite coverage is a whole-track gate (Phase 2 verification runs all of `tests/unit`). | partial |
| NFR-2 | No unique coverage loss for `runtime = "gut"` rejection, `extends GutTest` discovery rejection, doctor legacy-GUT advisory, `check_autoload` hint text, `render_migration_report` guidance | Relocated/strengthened in owning suites (details below); all passing. CLI `--runtime gut` and mock-config rejection were already covered in `tests/unit/test_native_cli.py` (passing, untouched). | pass |

### Consolidation accounting (P1.T3.3)

From `test_bridge_removal.py`:

| Removed test | Disposition |
| --- | --- |
| `test_discovery_rejects_guttest_suites` | Strengthened existing `test_discovery_rejects_guttest_suite_with_removal_guidance` in `test_native_discovery.py` to also assert `removed in v0.6.0` and `gd-tools migrate` in the message. |
| `test_cli_rejects_runtime_gut_with_removal_message` | Already duplicated in `test_native_cli.py::test_test_runtime_gut_is_rejected_with_removal_message`. |
| `test_cli_rejects_config_runtime_gut_with_removal_message` | Already duplicated in `test_native_cli.py::test_test_config_runtime_gut_is_rejected_with_removal_message`. |
| `test_init_with_gut_option_removed`, `test_init_help_omits_with_gut` | Dropped as historical guards (not in the NFR-2 preservation list); the removed option is a Click unknown-option contract. |
| `test_gut_shim_gdscript_is_deleted` | Dropped as a historical file-absence guard (same class as `test_gut_removal_guards.py`). |

From `test_removal_phase2.py`:

| Removed test | Disposition |
| --- | --- |
| `test_doctor_reports_legacy_gut_artifacts_informationally` | Relocated as `test_check_legacy_gut_reports_artifacts_informationally` in `test_doctor.py` (real `check_legacy_gut`, asserts passed + `addons/gut` + `.gutconfig.json` + suite name + migrate guidance). |
| `test_doctor_legacy_check_clean_when_no_artifacts` | Relocated as `test_check_legacy_gut_clean_when_no_artifacts` in `test_doctor.py`. |
| `test_doctor_has_no_bridge_health_checks` | Dropped: the 9-check count half is already asserted by `test_run_doctor_runs_all_9_checks` in `test_doctor.py`; the absent-names half is a historical guard. |
| `test_doctor_autoload_hint_does_not_mention_with_gut` | Folded into `test_check_autoload_fails_when_not_registered` in `test_doctor.py` (asserts `` `gd-tools init` `` present and `--with-gut` absent). |
| `test_config_runtime_gut_rejected_with_guidance` | Relocated as `test_test_config_rejects_gut_runtime_with_guidance` in `test_config.py`. |
| `test_config_validate_runtime_gut_exits_2` | Covered by new `test_load_config_rejects_gut_runtime_with_guidance` in `test_config.py` (same TOML rejection + guidance at the loader layer) and the existing schema-invalid doctor parameter case. |
| `test_migration_report_is_v060_aware` | Relocated as `test_report_is_v060_aware` in `test_migration_reporter.py`. |

## Evidence Paths

- This report: `conductor/tracks/20261214-prune-unnecessary-unit-tests/verification/phase-1.md`
- Code commits: 5e7d04f, b900299, 876c69a, e54a0ee on `chore/20261214-prune-unnecessary-unit-tests`
- No binary/screenshot evidence required for this phase.

## Deviations

- **Coverage gate on subset verification (result: partial, not verified):** The exact verification commands exit 1 because `pyproject.toml` sets coverage `fail_under = 80`, which pytest-cov enforces even for `-k` subset and integration-only runs (51.85% and 42.87% respectively, with zero test failures). `pyproject.toml` is outside Phase 1 Touches and altering coverage configuration is out of scope in the spec, so no in-scope fix exists. Supplementary `--no-cov` runs of the identical selections exit 0 (653 + 104 passed). The primary may accept this as verified on the strength of the supplementary runs, or re-scope the verification command.
- **`test_version.py`:** also removed the now-unused `Path` import (only used by the deleted `PYPROJECT` constant); required for ruff cleanliness, within Touches.
- **`test_plan_generator_inference_ignores.py` / `test_plan_generator_ternary_spans.py`:** also removed the now-unused `PLAN_VERSION` imports and the stale "PLAN_VERSION is bumped" bullets from the module docstrings; required for ruff cleanliness/accuracy, within Touches.
- **Black reformatting:** `black` was run on `conftest.py` (blank-line cleanup after helper removal) and `tests/unit/test_version.py` (trailing blank lines after test deletion); diffs limited to the touched regions.
- **Schema regeneration:** regenerated `docs/gd-tools.schema.json` from `generate_schema_text()` with LF line endings (via `src` on the import path, matching pytest's `pythonpath = ["src"]`); only the top-level `description` line changed.
- **Dropped historical guards:** `init --with-gut` (2 tests), gut-shim absence, and doctor bridge-health-name absence were not relocated because they are absence guards of the same class as `test_gut_removal_guards.py` and are not in the NFR-2 preservation list; their behavioral substance (unknown option exit 2, 9 doctor checks, CLI runtime rejection) remains covered elsewhere as itemized above.

## Notes

- The `SyntaxWarning` from `tests/unit/test_watch_observer.py:205` still appears in the unit run output; it is Phase 2 scope (P2.T1.2) and untouched here.
- `NO_COLOR`/`TERM=dumb` isolation is Phase 2 scope; this phase's verification selection passed under the default environment with `CI=true`.
- Historical `docs/` mentions of the spike were left untouched per the spec assumption (RM-7 owns the docs pass).
- Working tree clean after commits (`git status --short` empty); `htmlcov/` and coverage artifacts from verification runs are gitignored.

## Primary verification

- **Squashed checkpoint:** `ad8b7e6` (`chore(tests): Decouple schema/version tests, remove dead GUT fixtures, and drop CI matrix meta-tests`)
- **Commands run by primary:**
  - `ruff check src/ tests/` → exit `0` (`All checks passed!`)
  - `black --check src/ tests/` → exit `0` (`201 files would be left unchanged`)
  - `$env:CI="true"; pytest tests/unit -k "version or schema or plan_generator or native_protocol or godot_requirement or native_discovery or config or doctor or migration" -q --no-cov` → exit `0` (`653 passed, 1206 deselected in 4.28s`; `--no-cov` used because `pyproject.toml` sets global `fail_under = 80` in `addopts`, which rejects partial-suite subsets)
  - `$env:CI="true"; pytest tests/integration -q --no-cov` (with `TERM`/`NO_COLOR` cleared) → exit `0` (`104 passed in 35.85s`). Note: under the default T3 shell `TERM=dumb`, `tests/integration/test_coverage_playtest_cli.py::test_coverage_run_reports_after_clean_exit` failed due to Rich 80-column clamping truncating `playtest_subject.gd`; that integration test is outside Phase 1/2 scope and captured as follow-up `RM-20`.
- **Result:** verified
