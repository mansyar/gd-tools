# Review: Fast CLI startup, lazy Click loading, non-blocking update check, and parallel doctor/init

- **Track:** `20261221-fast-cli-startup-lazy-loading`
- **Type:** `refactor`
- **Branch:** `t3/fast-cli-startup-lazy-loading`
- **Range:** `5973e0c44522eca3e6eccbbc827d16081396e665..64a6100b`
- **Date:** `2026-12-21T09:21:01Z`
- **Verdict:** `PASS WITH FINDINGS`

## Summary

Track 20261221-fast-cli-startup-lazy-loading meets its startup, update-check, doctor, and init goals with green quality gates and no Critical/High defects. One Medium finding (Windows process-creation flag misuse in `update_check._spawn_refresh`) was fixed in review-fix round 1; four Low maintainability/doc findings (F2-F5) remain open and non-blocking.

## Verification

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| test | `CI=true pytest` | pass (2843 passed, 18 skipped) | `verification/phase-4.md`, `verification/integrated.md` |
| test | `CI=true pytest -m e2e_smoke -q --no-cov` | pass (5 passed) | `verification/integrated.md` |
| coverage | `CI=true pytest` | pass (94.72% line; gate 80/70) | `verification/phase-4.md`, `verification/integrated.md` |
| lint | `ruff check src/ tests/` | pass | `verification/phase-4.md` |
| format | `black --check src/ tests/` | pass | `verification/phase-4.md` |
| typecheck | none configured | n/a | `conductor/workflow.md` |
| build | `python -m build` | pass (sdist + wheel) | `verification/integrated.md` |

Review checks reused the integrated verification because the code tree was unchanged between `fe86dc47` (integrated verification) and `64a6100b` (`git diff --name-only 64a6100b..HEAD -- . ':!conductor'` empty).

## Requirements

| ID | Implemented by | Verified by | Status |
| --- | --- | --- | --- |
| FR-1 | P1.T1 | `tests/unit/test_cli.py`, `tests/unit/test_cli_json.py` | covered |
| FR-2 | P1.T2 | `tests/unit/test_version.py` | covered |
| FR-3 | P1.T3 | `tests/unit/test_project_root.py`, `tests/unit/test_config.py`, `tests/unit/test_addon_check.py` | covered |
| FR-4 | P2.T1, P2.T2, P2.T3 | `tests/unit/test_update_check.py`, `tests/unit/test_cli_json.py`, `tests/unit/test_cli.py` | covered |
| FR-5 | P3.T1 | `tests/unit/test_godot.py` | covered |
| FR-6 | P3.T2 | `tests/unit/test_doctor.py`, `tests/unit/test_cli.py` | covered |
| FR-7 | P4.T1 | `tests/unit/test_init.py`, `tests/integration/test_init_integration.py` | covered |
| FR-8 | P2.T4 | `pyproject.toml`, `docs/CONTRIBUTING.md`, `docs/TESTING_STRATEGY.md`, `docs/TDD.md`, requests grep | covered |
| NFR-1 | P1.T1, P1.T2, P1.T3, P2.T2 | `.conductor/evidence/phase-4-perf-evidence.txt` | covered |
| NFR-2 | P3.T1, P3.T2 | `.conductor/evidence/phase-4-perf-evidence.txt` | covered |
| NFR-3 | P1.T1, P1.T3, P3.T2 | `tests/unit/test_cli.py`, `tests/unit/test_cli_json.py`, `tests/unit/test_project_root.py`, `tests/unit/test_doctor.py`, `verification/phase-4.md` | covered |
| NFR-4 | P2.T1, P2.T2, P2.T3 | `tests/unit/test_update_check.py`, `tests/unit/test_cli_json.py` | covered |
| NFR-5 | P3.T1, P3.T2 | `tests/unit/test_godot.py::test_get_godot_version_cache_is_thread_safe`, `tests/unit/test_doctor.py::test_run_doctor_runs_checks_concurrently_in_canonical_order` | covered |
| NFR-6 | P2.T1.2 | `tests/unit/test_update_check.py::test_spawn_refresh_posix_uses_start_new_session`, `tests/unit/test_update_check.py::test_spawn_refresh_windows_uses_no_console_flags` | covered after Phase R1 (was partial) |
| NFR-7 | P1.T1, P2.T1, P3.T1, P4.T1 | `verification/phase-4.md`, `verification/integrated.md` | covered |
| AC-1 | P1.T1.1, P1.T1.2 | `tests/unit/test_cli.py::test_version_and_help_import_no_command_modules_or_gdtoolkit`, `tests/unit/test_cli.py::test_invoking_one_subcommand_imports_only_that_command` | covered |
| AC-2 | P1.T1.1, P1.T1.2 | `tests/unit/test_cli.py::test_help_shows_all_commands`, `tests/unit/test_cli.py::test_help_command_order_matches_click_default`, `tests/unit/test_cli.py::test_shell_completion_lists_commands`, `tests/unit/test_cli_json.py::TestRootParseErrorsJson::test_unknown_command_emits_envelope` | covered |
| AC-3 | P1.T2.1, P1.T2.2 | `tests/unit/test_version.py::test_package_version_matches_pyproject`, `tests/unit/test_version.py::test_commitizen_tracks_static_version_file`, `tests/unit/test_version.py::test_import_succeeds_when_metadata_version_raises` | covered |
| AC-4 | P1.T3.1, P1.T3.2 | `tests/unit/test_project_root.py::test_config_reexports_project_root_helpers`, `tests/unit/test_project_root.py::test_importing_project_root_loads_no_heavy_dependencies`, `tests/unit/test_config.py::test_importing_config_does_not_load_rich_table_yaml_or_tomli_w`, `tests/unit/test_addon_check.py::test_importing_addon_check_does_not_import_config` | covered |
| AC-5 | P2.T1, P2.T2, P2.T3 | `tests/unit/test_update_check.py`, `tests/unit/test_cli.py::test_env_var_disables_notification_in_cli` | covered |
| AC-6 | P2.T1.1, P2.T3 | `tests/unit/test_update_check.py::test_write_cache_is_atomic_and_leaves_no_temp_files`, `tests/unit/test_update_check.py::test_write_cache_failure_is_silent_and_cleans_up_temp`, `tests/unit/test_cli_json.py::TestDefaultOutputUnchanged::test_stale_cache_background_refresh_leaves_output_unchanged` | covered |
| AC-7 | P3.T1.1, P3.T1.2 | `tests/unit/test_godot.py::test_get_godot_version_caches_unchanged_binary`, `tests/unit/test_godot.py::test_get_godot_version_reprobes_on_mtime_change`, `tests/unit/test_godot.py::test_get_godot_version_reprobes_on_size_change`, `tests/unit/test_godot.py::test_get_godot_version_probes_distinct_paths_separately`, `tests/unit/test_godot.py::test_get_godot_version_failure_not_cached`, `tests/unit/test_godot.py::test_get_godot_version_reprobes_when_binary_disappears`, `tests/unit/test_godot.py::test_find_godot_reuses_cached_version` | covered |
| AC-8 | P3.T2.1, P3.T2.2, P3.T2.3 | `tests/unit/test_doctor.py::test_run_doctor_resolves_godot_once`, `tests/unit/test_doctor.py::test_run_doctor_shares_resolved_godot_with_both_checks`, `tests/unit/test_doctor.py::test_check_gdtoolkit_passes_when_installed`, `tests/unit/test_doctor.py::test_run_doctor_runs_checks_concurrently_in_canonical_order`, `tests/unit/test_doctor.py::test_run_doctor_never_raises_on_check_exception` | covered |
| AC-9 | P3.T2.2, P3.T2.3 | `tests/unit/test_doctor.py`, `tests/unit/test_cli.py` | covered |
| AC-10 | P4.T1.1, P4.T1.2, P4.T1.3 | `tests/unit/test_init.py::test_install_coverage_addon_preserves_mtime_when_identical`, `tests/unit/test_init.py::test_install_coverage_addon_updates_mtime_when_modified`, `tests/unit/test_init.py::test_install_native_test_addon_preserves_mtime_when_identical`, `tests/unit/test_init.py::test_install_editor_plugin_preserves_mtime_when_identical`, `tests/unit/test_init.py::test_install_editor_plugin_backs_up_and_overwrites_modified_file`, `tests/integration/test_init_integration.py::test_init_identical_rerun_preserves_addon_mtimes` | covered |
| AC-11 | P2.T4.1, P2.T4.2 | requests grep across `src/`, `pyproject.toml`, `docs/CONTRIBUTING.md`, `docs/TESTING_STRATEGY.md`, `docs/TDD.md` | covered |
| AC-12 | P4.T1 | `verification/phase-4.md`, `verification/integrated.md`, `.conductor/evidence/phase-4-perf-evidence.txt` | covered |

## Findings

### Critical

- none

### High

- none

### Medium

- **F1 — Windows spawn combines mutually exclusive creation flags**
  - **File:** `src/gd_tools/update_check.py:123-126`
  - **What:** `_spawn_refresh` combines `CREATE_NO_WINDOW` and `DETACHED_PROCESS` in `creationflags` on Windows; Win32 ignores `CREATE_NO_WINDOW` when combined with `DETACHED_PROCESS`, contradicting the docstring/intent. Test asserted the contradictory mask.
  - **Why:** Worker runs without a console session rather than hidden console; could risk a console window flash for console children.
  - **Fix:** Pass `CREATE_NO_WINDOW` alone on Windows; update `tests/unit/test_update_check.py::test_spawn_refresh_windows_uses_no_console_flags` to assert the single non-conflicting flag policy.
  - **Requirement:** NFR-6
  - **Test gap:** assert flags do not combine `CREATE_NO_WINDOW` and `DETACHED_PROCESS`.
  - **Status:** resolved in Phase R1.

### Low

- **F2 — `_LAZY_COMMANDS` help strings can drift from real Click commands**
  - **File:** `src/gd_tools/cli.py:34-106`
  - **What:** Lazy map duplicates every subcommand's short help without a parity test.
  - **Why:** Future help text edits leave root `--help` stale.
  - **Fix:** Add a unit test loading every command via `cli.get_command(ctx, name)` and comparing `get_short_help_str()` to the placeholder.
  - **Requirement:** AC-2
  - **Test gap:** lazy-placeholder vs loaded-command short-help parity test.
  - **Status:** open (Low, non-blocking).

- **F3 — `GdToolsGroup.list_commands`/`get_command` ignore dynamically added commands**
  - **File:** `src/gd_tools/cli.py:292-322`
  - **What:** Methods consult only `_LAZY_COMMANDS` while `__init__` populates `self.commands` with placeholders.
  - **Why:** Commands added through `cli.add_command(...)` would be hidden from list/help/dispatch.
  - **Fix:** Include non-placeholder entries from `self.commands`, or document the `_LAZY_COMMANDS`-only registration contract.
  - **Requirement:** FR-1
  - **Test gap:** none
  - **Status:** open (Low, non-blocking).

- **F4 — Redundant sentinel type annotation with type-ignore**
  - **File:** `src/gd_tools/doctor.py:100-110` (also 124, 160, 613)
  - **What:** `GodotInfo | None | object` is redundant because `object` subsumes the union and requires `# type: ignore[return-value]`.
  - **Why:** Weakens static readability.
  - **Fix:** Use a dedicated sentinel class/type so narrowing separates unresolved from `GodotInfo | None` without type-ignore.
  - **Requirement:** FR-6
  - **Test gap:** none
  - **Status:** open (Low, non-blocking).

- **F5 — TDD dependency graph stale for `addon_check.py` and missing `project_root.py`**
  - **File:** `docs/TDD.md:87` (and architecture diagram)
  - **What:** Lists `addon_check.py (-> packaging, config)` although Phase 1 changed it to import `project_root`; architecture diagram omits `project_root.py`.
  - **Why:** Misstates startup dependency chain.
  - **Fix:** Update dependency graph to `addon_check.py (-> packaging, project_root)` and add `project_root.py` to the module architecture diagram.
  - **Requirement:** FR-3
  - **Test gap:** none
  - **Status:** resolved in post-review doc sync.

## Overrides

- none

## Plan compliance

All four planned phases (P1-P4, 10 tasks) are verified with evidence in `verification/phase-1.md` through `phase-4.md`; integrated verification is recorded in `verification/integrated.md`; no task is marked complete without verification.

## Out of scope

- Stale `requests` mentions in historical/product docs outside the track's Touches (`docs/PRD.md`, `docs/PERFORMANCE_ROADMAP.md`, `docs/ROADMAP_v1.md` tests) — pre-existing or informational, not runtime dependencies or update-check docs.
- Future command-help parity test (F2), dynamic command registration support/documentation (F3), sentinel type cleanup (F4).

## Debt

- F2, F3, F4 accepted as Low non-blocking maintainability findings in this track; they do not affect current behavior or acceptance criteria.

## Doc sync

`updated` — after review-fix round 1: corrected `docs/TDD.md` dependency graph (`addon_check.py` -> `project_root`) and added `project_root.py` to the module architecture diagram (F5); no product/spec/tech-stack contract changes.

## History

| Round | Verdict | Critical | High | Medium | Low | Fixed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | PASS WITH FINDINGS | 0 | 0 | 1 | 4 | 1 (F1) |
