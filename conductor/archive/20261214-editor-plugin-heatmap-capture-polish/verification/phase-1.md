# Phase 1 Verification — Coverage Heatmap & Dock Summary Parity

- **Track:** 20261214-editor-plugin-heatmap-capture-polish
- **Phase:** 1 — Coverage Heatmap & Dock Summary Parity
- **Date:** 2026-12-14
- **Branch:** `fix/20261214-editor-plugin-heatmap-capture-polish`
- **Base commit:** `d7a835d4`
- **Head commit (verified tree):** `15d22e66` (task commits below; this evidence file is committed afterward)
- **Result:** verified

## Summary

`coverage_overlay.gd` and `dock.gd` now follow the schema v10 semantics of
`html_reporter.build_line_views` and `reporter.compute_file_summary`, and both
resolve the coverage artifact directory from `[coverage] output_dir` in
`res://gd-tools.toml` with a safe default fallback. Regression tests port the
two GDScript dictionary helpers to Python, assert them against the real
reporters on a v10 fixture, and guard the GDScript sources against drift.

## Commands

| Layer | Command | Exit | Summary |
|---|---|---:|---|
| lint | `ruff check src/ tests/` | 0 | `All checks passed!` |
| format | `black --check src/ tests/` | 0 | `204 files would be left unchanged.` |
| tests (attempt 1) | `CI=true pytest -m "unit or integration"` | 1 | One unrelated timing-sensitive test failed: `test_ordering_is_fast_for_a_large_suite_set` measured 0.0706s against a 0.05s budget; 1974 passed, 3 skipped. All 9 new parity tests passed; coverage 95.37% exceeded the 80% gate. |
| tests (attempt 2, authoritative) | `CI=true pytest -m "unit or integration"` | 0 | `1975 passed, 3 skipped, 226 deselected`; coverage `95.37%`, 80% gate reached. The flaky timing test passed on retry. |
| unit (targeted) | `pytest tests/unit/test_editor_plugin_coverage_parity.py -q` (`CI=true`, `--no-cov`) | 0 | 9 passed. |
| parse (auxiliary) | `godot --headless --path <project> --check-only --script <each edited .gd>` | 0 | No parse errors in `coverage_overlay.gd` or `dock.gd`. |

The three verification layers were executed together, in the foreground, as
the exact command `ruff check src/ tests/ && black --check src/ tests/ &&
CI=true pytest -m "unit or integration"` (via Git Bash, which understands the
POSIX `CI=true` prefix). Attempt 1 exited 1 on the flaky timing test; the
command was re-run verbatim once and exited 0. No test was modified to make it
pass.

## Acceptance criteria

| ID | Criterion | Evidence | Status |
|---|---|---|---|
| AC-1 | `_statuses_for_file` renders covered, partial, uncovered, and excluded lines matching `html_reporter.py`; large-file skip formatting, `clear()` bounds and signature caching succeed without error | `test_statuses_match_html_reporter_across_point_types`, `test_partial_requires_an_uncovered_branch_point`, `test_max_hits_rescues_multi_point_line`, `test_overlay_source_has_v10_aggregation_and_guards`; overlay `clear()` line-count guard, parenthesized `%` format string, signature early-return in `_apply_to_script`; Godot `--check-only` parse clean | pass |
| AC-2 | `_read_coverage_summary` matches `reporter.py` line/branch totals on multi-point v10 plans with exclusions, and respects `coverage.output_dir` in `gd-tools.toml` | `test_summary_matches_reporter_on_multi_point_v10_plan`, `test_summary_without_branches_reports_na`, `test_dock_source_has_v10_summary_without_branch_type_check`, `test_both_scripts_read_coverage_output_dir_with_fallback`; full suite exit 0 | pass |

## Task commits

| Task | Commit | Subject |
|---|---|---|
| P1.T1 | `f8fc81b1` | `fix(editor-plugin): align heatmap aggregation with schema v10` |
| P1.T2 | `3ad5fc05` | `fix(editor-plugin): align dock coverage summary with reporter` |
| P1.T3 | `15d22e66` | `test(editor-plugin): add coverage parity regression tests` |

## Evidence paths

- `src/gd_tools/addons/gd-tools-editor/coverage_overlay.gd`
- `src/gd_tools/addons/gd-tools-editor/dock.gd`
- `tests/unit/test_editor_plugin_coverage_parity.py`
- `conductor/tracks/20261214-editor-plugin-heatmap-capture-polish/verification/phase-1.md`

## Deviations

No files outside Phase 1 Touches were changed. The `[coverage] output_dir`
lookup is duplicated in both scripts (as are the existing `_json_id_key` and
`_load_json` helpers) because the two addon scripts are independent Godot
nodes; introducing a shared autoload would be a larger architectural change
outside this phase.

## Notes

- Phase 1 tests are Python `unit` tests: faithful ports of the two GDScript
  dictionary helpers, parity checks against the real Python reporters, and
  source drift guards. Headless Godot E2E execution of the real scripts is
  Phase 3 (`P3.T1`) scope; here the edited scripts were only parse-checked.
- `excluded_lines` values and plan IDs are JSON floats, so both scripts
  normalize them with `int()` before dictionary keying.
- The plan generator never emits points on excluded lines; the exclusion
  guards in both scripts are defensive for hand-built or stale plans, and the
  parity fixture reflects that.
- Coverage directories: absolute `res://`/`user://` values are preserved;
  relative values are resolved under `res://`, with `./` and a trailing `/`
  trimmed. Missing config, load errors, non-string values and empty strings
  all fall back to the zero-config default.
- `dock.gd` keeps `-1.0` as its branch-rate "not applicable" sentinel when a
  plan has no branches, matching the existing dock display contract.

## Primary verification

- **Command (re-run by primary agent):** `ruff check src/ tests/ && black --check src/ tests/ && CI=true pytest -m "unit or integration"`
- **Date:** 2026-12-14
- **Exit code:** 0
- **Result:** passed. ruff: `All checks passed!`; black: `204 files would be left unchanged.`; pytest: `1975 passed, 3 skipped, 226 deselected in 63.78s`; coverage `95.37%`, 80% gate reached.
- Re-run synchronously in the foreground from the repository root via Git Bash
  (POSIX `CI=true` prefix). No source or test files changed; this section is the
  only artifact appended by the primary agent.
