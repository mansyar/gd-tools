# Phase 3 Verification — `doctor`, `migrate`, and `version` Reliability

- **Track:** 20261214-cli-discovery-config-bugs — Fix critical CLI, file discovery, and config-generation bugs
- **Phase:** 3 — `doctor`, `migrate`, and `version` Reliability
- **Date:** 2026-12-14
- **Branch:** `fix/20261214-cli-discovery-config-bugs`
- **Base commit:** `03d4db92d64c171b312507d40f42135e5066eb78`
- **Head commit:** `41e2d503f020a603365c58ec3c5922c8356f6f08`
- **Result:** `verified`

## Summary of changes

- **P3.T1 (`eabdf3f`):** `run_doctor()` now aggregates `all_passed` over critical checks only
  (`all(c.passed or c.severity != "critical" ...)`), so warning-only failures exit `0` while any
  critical failure exits `1`. `check_gd_tools_toml()` now validates parsed TOML with
  `GdToolsConfig.model_validate(data)`, returning a critical failure (with fix hint) on
  `ValidationError`. `check_autoload()` reads `project.godot` with `read_text(encoding="utf-8")`.
- **P3.T2 (`a158483`):** `commands/migrate.py` moves `find_project_root()` inside the existing
  `try ... except (ConfigError, MigrationScanError)` block, so running `migrate` outside a project
  prints `Error: ...` to stderr and exits `2` with no traceback. `migration/reporter.py` dedents
  the `if suite.aliases:` block out of the per-unsupported-hit loop in `_render_suite()`, so the
  "Legacy aliases" section renders once per suite.
- **P3.T3 (`41e2d50`):** `version.collect_versions()` loads configuration via `load_config()` and
  passes `config.godot` to `find_godot()`, honoring `[godot].binary`; on `ConfigError` it falls
  back to `GodotConfig()` defaults.

## Commands

| Layer | Command | Exit | Summary |
|---|---|---|---|
| unit (red, P3.T1) | `pytest tests/unit/test_doctor.py -k "schema_invalid or only_warnings or non_ascii or toml_passes" --no-cov -q` | 1 | 5 failures as expected before fix (schema-invalid returned `passed=True`; warning-only returned `all_passed=False`); non-ASCII test raised `UnicodeDecodeError: 'charmap' codec can't decode byte 0x81` |
| unit (green, P3.T1) | `pytest tests/unit/test_doctor.py --no-cov -q` | 0 | 63 passed |
| integration (P3.T1) | `pytest tests/integration/test_doctor_integration.py tests/integration/test_verbosity_integration.py -k doctor --no-cov -q` | 0 | 5 passed |
| unit (red, P3.T2) | `pytest tests/unit/test_migration_reporter.py tests/unit/test_cli_migrate.py --no-cov -q` (new tests) | 1 | Alias heading count `2 == 1`; migrate exit code `1 == 2` with `ConfigError` propagated |
| unit (green, P3.T2) | `pytest tests/unit/test_migration_reporter.py tests/unit/test_cli_migrate.py --no-cov -q` | 0 | 14 passed |
| integration (P3.T2) | `pytest tests/integration/test_migrate_integration.py --no-cov -q` | 0 | 5 passed |
| unit (red, P3.T3) | `pytest tests/unit/test_version.py -k "honors_configured or falls_back" --no-cov -q` | 1 | `binary` was `None` (default config used); `load_config` attribute missing on `gd_tools.version` |
| unit (green, P3.T3) | `pytest tests/unit/test_version.py -k "not test_package_version_is_0_8_0" --no-cov -q` | 0 | 6 passed, 1 deselected |
| lint/format (exact segment) | `ruff check src/ tests/ && black --check src/ tests/` | 0 | All checks passed; 205 files unchanged |
| verification (exact, no `--no-cov`) | `ruff check src/ tests/ && black --check src/ tests/ && pytest tests/unit/test_doctor.py tests/unit/test_migration_reporter.py tests/unit/test_cli_migrate.py tests/unit/test_version.py -k "not test_package_version_is_0_8_0" tests/integration -q` (with `CI=true`) | 1 | 187 passed, 1 deselected; exit 1 solely from the project-wide coverage gate (`TOTAL 44.25% < fail_under=80`) on this subset run, as anticipated in the brief |
| verification (with `--no-cov`) | Same command with `--no-cov` appended | 0 | 187 passed, 1 deselected in 40.59s |

## Acceptance criteria

| ID | Criterion | Evidence | Status |
|---|---|---|---|
| AC-7 | `doctor` exits `0` when only warnings fail and `1` when a critical check fails | `test_run_doctor_all_passed_true_when_only_warnings_fail` and existing `test_run_doctor_all_passed_false_when_any_fails` (critical) in `tests/unit/test_doctor.py`; doctor/verbosity integration tests pass | Pass |
| AC-8 | Invalid `gd-tools.toml` schema fails doctor critically; non-ASCII UTF-8 `project.godot` is read correctly | Parametrized schema-invalid tests (unknown key, `runtime="gut"`, wrong type, unknown `[godot]` option) and `test_check_autoload_reads_non_ascii_utf8` in `tests/unit/test_doctor.py`; red run showed `UnicodeDecodeError` on cp1252 before the fix | Pass |
| AC-9 | `migrate` outside a project exits `2` with an error message and no traceback; "Legacy aliases" section renders once per suite | `tests/unit/test_cli_migrate.py::test_migrate_outside_project_exits_2_without_traceback` and `tests/unit/test_migration_reporter.py::test_alias_section_rendered_once_for_multi_unsupported_suite` | Pass |
| AC-10 | `version` honors `[godot].binary` from `gd-tools.toml` and falls back to defaults on `ConfigError` | `tests/unit/test_version.py::test_collect_versions_honors_configured_godot_binary` (real tmp project + `gd-tools.toml`) and `::test_collect_versions_falls_back_to_default_config_on_config_error` | Pass |

## Evidence paths

- `conductor/tracks/20261214-cli-discovery-config-bugs/verification/phase-3.md` (this file)
- `tests/unit/test_doctor.py`
- `tests/unit/test_migration_reporter.py`
- `tests/unit/test_cli_migrate.py`
- `tests/unit/test_version.py`

## Deviations

- Appended `--no-cov` to the passing verification run: the brief's exact command exits `1` on this
  subset because `pyproject.toml` sets `fail_under = 80` (actual subset coverage 44.25%) even
  though all 187 tests pass. The exact command without `--no-cov` was also run and recorded above;
  the `--no-cov` run exits `0` with the same 187 passed / 1 deselected. No source files outside the
  phase `Touches` list were changed. `tests/unit/test_cli_migrate.py` did not previously exist and
  was created (it is listed in `Touches`). `tests/unit/test_version.py::test_package_version_is_0_8_0`
  was not touched (pre-existing `RM-6` failure, excluded via `-k`).

## Notes

- Test-first was followed per task: each task's new/updated tests were run and failed before the
  implementation, then passed after. One conventional commit per task: `eabdf3f` (P3.T1),
  `a158483` (P3.T2), `41e2d50` (P3.T3).
- Existing integration tests remain compatible with critical-only `all_passed` semantics: fresh
  projects still fail critically (missing native addon / `gd-tools.toml`), and quiet-doctor failure
  cases still contain critical failures.
- `commands/doctor.py` already exited `0 if result.all_passed else 1`, so the critical-only
  aggregation in `run_doctor()` was the only exit-code change needed for P3.T1.
- `version.py` existing unit tests mock `find_godot` and `__version__` but not `load_config`;
  outside a project the real `load_config()` raises `ConfigError` from `find_project_root()`, so
  the fallback path keeps them passing unchanged.
- Coverage artifacts (`htmlcov/`, `.coverage`) from the exact-command run are gitignored; the
  working tree was clean before this evidence file was written.


## Primary verification

- **Verified by:** primary orchestrator (2026-12-14)
- **Commands:**
  - `ruff check src/ tests/` -> exit `0` (`All checks passed!`)
  - `black --check src/ tests/` -> exit `0` (`205 files would be left unchanged.`)
  - `$env:CI='true'; pytest tests/unit/test_doctor.py tests/unit/test_migration_reporter.py tests/unit/test_cli_migrate.py tests/unit/test_version.py -k "not test_package_version_is_0_8_0" -q --no-cov` -> exit `0` (`83 passed, 1 deselected in 1.39s`)
- **Deviations accepted:** none in `src/` (only `--no-cov` for subset pytest run, and `test_package_version_is_0_8_0` excluded per `plan.md`).
- **Result:** verified
