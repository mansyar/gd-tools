# Phase R1 Verification — Assertions, Doubler, Snapshots & Godot Types

- Track: `20261214-assertions-doubler-snapshots-godot-types`
- Phase: `R1` (review findings F1–F9)
- Date: 2026-12-14
- Branch: `t3/assertions-doubler-snapshots-godot-types`
- Worktree: `C:\Users\Ansyar\.t3\worktrees\gd-tools\t3-135f6bb6-d599d8fd031297ba`
- Base commit: `e117fce4de0ca3e55067610dd590e3c6490170c0`
- Head commit at verification: `24947d49` (`fix(native-test): Harden assertions and doubler against freed Godot values`)
- Engine: Godot `4.7.2.stable.mono.official.ed1daf0bf`

## Findings, changes and regression coverage

| ID | Change | Regression test(s) |
|----|--------|---------------------|
| F1 | Removed `: Object` from 14 target parameters (`stub`, `spy`, `assert_called`, `assert_not_called`, `assert_call_count`, `assert_call_arguments`, `assert_call_order`, `watch_signals`, signal assertions, `_gd_tools_assert_target_is_double`, `_gd_tools_assert_target_is_watched`); added explicit null/type/validity guards that record clean type failures and keep the `double()` remedy text. | `test_stub_on_freed_node`, `test_spy_on_freed_node`, `test_assert_called_on_freed_node`, `test_watch_signals_on_freed_node` in `tests/fixtures/projects/native_test_project/test/freed_object_safety_suite.gd`, executed by `test_native_freed_argument_guards_fail_cleanly`; existing `call_assertion_suite.gd::test_assertion_on_a_null_target_fails_cleanly` still passes. |
| F2 | Classify by `typeof` before `is` in `_gd_tools_is_numeric`, `_gd_tools_can_check_membership`, `_gd_tools_element_fits`, `assert_string_contains`, `assert_match`; reject freed containers/elements before the `is` chain. | `test_assert_has_on_freed_node`, `test_assert_not_in_on_freed_node`, `test_assert_string_contains_on_freed_node`, `test_assert_match_on_freed_node`, `test_assert_gt_on_freed_node` in `freed_object_safety_suite.gd`, executed by `test_native_freed_argument_guards_fail_cleanly`. |
| F3 | Added cached generated factory `_gd_tools_typed_dictionary_zero()` and wired `PROPERTY_HINT_DICTIONARY_TYPE` returns through it; Godot's `Key;Value` hint is translated to GDScript `Dictionary[Key, Value]`. | `doubler_edge_subject.gd::typed_mapping()` plus `test_typed_dictionary_return_default_is_typed` in `doubler_edge_suite.gd`, executed by `test_native_doubler_edge_cases`. |
| F4 | `assert_called` now tracks whether the third argument was an explicit `Array` instead of testing `expected.is_empty()`. | `mock_subject.gd::tick()` plus `test_assert_called_empty_args_rejects_calls_with_arguments` and `test_assert_called_empty_args_matches_zero_argument_call` in `spy_stub_suite.gd`, executed by `test_native_spy_and_callable_stubs`. |
| F5 | Added `_gd_tools_almost_types_match()` so `assert_almost_eq`/`assert_almost_ne` allow mixed `int`/`float` while other types must match exactly. | `test_almost_eq_mixed_numeric_passes`, `test_almost_ne_mixed_numeric_passes` in `godot_type_assertions_suite.gd`, executed by `test_native_godot_type_assertions_pass_on_satisfying_input`. |
| F6 | `auto_free(real)` immediately after a partial double instantiates a `Node` backing instance. | `test_partial_double_node_proxy_leaves_no_orphan` in `doubler_edge_suite.gd` using `assert_no_new_orphans()`, executed by `test_native_doubler_edge_cases`. |
| F7 | `assert_is_instance_of` uses built-in `is_instance_of(value, expected)` for `Script` expectations and walks `get_base_script()` for string class names. | `type_assertion_subclass.gd` plus `test_is_instance_of_accepts_subclass_script` and `test_is_instance_of_accepts_base_class_name` in `godot_type_assertions_suite.gd`, executed by `test_native_godot_type_assertions_pass_on_satisfying_input`. |
| F8 | Replaced the nonexistent `double(script).auto_free()` wording with the actual automatic Node-double teardown behaviour. | `docs/USER_GUIDE.md` (documentation only). |
| F9 | `_gd_tools_format_value()` detects freed instances by type + validity before the `null` comparison, so freed values render as `<freed instance>`. | `test_typeof_formats_freed_failure` in `godot_type_assertion_failures_suite.gd`; `test_native_godot_type_assertions_report_formatted_failures` asserts `actual == "<freed instance>"`. |

Test-first evidence: before the source fixes the focused E2E batch failed 5/5 with engine errors for the typed target boundary, typed dictionary return, orphan leak, explicit `[]` matching and Godot-type assertions; the F9-focused test failed with `assert 'null (Nil)' == '<freed instance>'`.

## Commands

| Command | Exit code | Result |
|---------|-----------|--------|
| `ruff check src/ tests/` | 0 | `All checks passed!` |
| `black --check src/ tests/` | 0 | `205 files would be left unchanged.` (first run flagged the new Python test code; formatted with `black tests/e2e/test_native_runtime.py`, then re-checked clean) |
| `$env:CI="true"; python -m pytest -q --deselect tests/e2e/test_native_cli.py::test_native_cli_selects_use_parameters_case_by_original_index --deselect tests/e2e/test_native_cli.py::test_native_cli_error_status_dominates_failed_in_both_orders` | 0 | `2230 passed, 7 skipped, 2 deselected in 879.51s (0:14:39)`; total coverage `96.19%` (required `80.0%`) |

All commands ran in the foreground in the worktree, synchronously, to completion.

## Primary verification

```powershell
ruff check src/ tests/
black --check src/ tests/
$env:CI="true"; python -m pytest -q --deselect tests/e2e/test_native_cli.py::test_native_cli_selects_use_parameters_case_by_original_index --deselect tests/e2e/test_native_cli.py::test_native_cli_error_status_dominates_failed_in_both_orders
```

Primary result: exit code `0` — `2230 passed, 7 skipped, 2 deselected in 879.51s (0:14:39)`, `96.19%` coverage. The earlier full-suite attempt failed only on `test_native_call_assertions` because the revised F1 failure hint dropped the `double()` remedy text; restoring that text made the focused test and the full suite pass. The two RM-25 deselected tests remain out of scope per the brief.

## Deviations

- `tests/fixtures/projects/native_test_project/test/godot_type_assertion_failures_suite.gd` uses `assert_typeof(actual, TYPE_INT, ...)` for the F9 regression rather than `assert_eq(actual, 1, ...)`: on Godot 4.7 a freed `Object` compared with `!=` against an `int` raises a separate engine error outside F1–F9 scope. `assert_typeof` reaches `_gd_tools_format_value` safely and isolates the F9 formatting defect.
- The new freed-argument E2E cases live in a separate `test_native_freed_argument_guards_fail_cleanly` test instead of extending `test_native_freed_and_null_assertions_fail_cleanly`, whose message-shape assertion is specific to the original null/freed identity cases.
- Two internal helpers (`_gd_tools_signal_emissions`, `_gd_tools_double_calls`) keep typed `target: Object` parameters: both are only called after an explicit validity guard, so a freed instance never reaches them.

## Notes

- No product/design decisions, no subagents, no web access, and no git push/merge/rebase/reset/clean/switch/checkout/tag/stash were used.
- Two commits: implementation `24947d49`; this evidence file is added in a follow-up documentation commit.
- Files changed: `docs/USER_GUIDE.md`, `src/gd_tools/addons/gd-tools-test/gd_tools_test.gd`, `src/gd_tools/addons/gd-tools-test/gd_tools_mock.gd`, `tests/e2e/test_native_runtime.py`, and the fixture files under `tests/fixtures/projects/native_test_project/{scripts,test}/` listed in the findings table.
