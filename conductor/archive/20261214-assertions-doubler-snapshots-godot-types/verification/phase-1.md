# Phase 1 Verification — Godot-Type Assertions, Formatting & Validity Guards

- **Track:** `20261214-assertions-doubler-snapshots-godot-types`
- **Phase:** 1 — Godot-Type Assertions, Formatting & Validity Guards
- **Date:** 2026-12-14
- **Branch:** `t3/assertions-doubler-snapshots-godot-types`
- **Implementation base:** `0d89f30e`
- **Pre-implementation HEAD:** `c4477f27` (conductor in-progress state commit)
- **Task commit (code + tests):** `f0784d25`
- **Result:** **partial** — all 123 mandated tests pass and static checks are clean; the exact
  verification command exits 1 solely because the repository-wide coverage gate
  (`pyproject.toml`, `fail_under = 80`) is applied to a two-file scoped run
  (42.32% total). No Phase 1 test or check failed.

## Commands

| Layer | Command | Exit | Summary |
|---|---|---:|---|
| static | `ruff check src/ tests/` | 0 | All checks passed. |
| static | `black --check src/ tests/` | 0 | 203 files unchanged. |
| unit + e2e (mandated) | `CI=true pytest tests/unit/test_native_protocol.py tests/e2e/test_native_runtime.py` | 1 | 123 passed; coverage 42.32% < `fail_under=80`. Executed on Windows as `$env:CI="true"; python -m pytest ...`. |
| regression (extra) | `CI=true python -m pytest tests/e2e/test_native_integration.py::test_native_integration_context_supports_scenes_resources_and_diagnostics tests/e2e/test_native_runtime.py -o addopts=""` | 0 | 73 passed; confirms context-helper failure formatting is backward compatible. |
| regression (extra) | `CI=true python -m pytest tests/e2e -o addopts="" --ignore=tests/e2e/test_native_runtime.py -q` | 1 | 96 passed; 3 pre-existing CLI failures unrelated to Phase 1 (see Deviations). |

The mandated command's three parts were run sequentially in the foreground with the
same ordering and conditions; `pytest` is invoked via `python -m pytest` because
`CI=true <cmd>` is not valid in Windows PowerShell.

## Acceptance criteria

| ID | Criterion | Evidence | Status |
|---|---|---|---|
| AC-1 | Godot E2E runtime tests validate all new assertion behavior and null/freed safety without exit 2 | `test_native_godot_type_assertions_pass_on_satisfying_input`, `test_native_godot_type_assertions_report_formatted_failures`, `test_native_freed_and_null_assertions_fail_cleanly`, `test_native_assert_is_still_reference_identity`, `test_native_packed_vector4_element_mismatch_fails_cleanly` — all pass; 5/5 targeted run passed, 72/72 native runtime tests pass | verified |
| FR-1 | Type-aware failure formatting for strings, floats, nodes, objects | `_gd_tools_format_value` + `_gd_tools_record_failure`; E2E `test_eq_formats_string_failure`, `test_eq_formats_float_failure`, `test_eq_formats_node_failure`, `test_eq_formats_object_failure` | verified |
| FR-1 | `assert_almost_eq`/`assert_almost_ne` for `Vector2/3/4`, `Color`, `Quaternion`, `Basis`, `Transform2D/3D`, `Rect2`, `AABB`, `Plane` | `_GD_TOOLS_ALMOST_TYPES`, `_gd_tools_almost_delta`; 11 passing + 11 failing fixture methods across the two Godot-type suites | verified |
| FR-1 | `TYPE_PACKED_VECTOR4_ARRAY` membership, `assert_is_instance_of`, `assert_typeof`, `assert_not_in`, `assert_does_not_have`, `assert_not_has_method`, `assert_has_signal`, `assert_empty`/`assert_not_empty`, `assert_freed`, `assert_string_contains`/`assert_match` | Implemented in `gd_tools_test.gd`; exercised by `GODOT_TYPE_PASSING_METHODS` (26) and `GODOT_TYPE_FAILING_METHODS` (29) | verified |
| NFR-1 | Preserve `assert_is` reference-identity semantics | `test_native_assert_is_still_reference_identity` passes; `assert_is` still uses `is_same` with identity-bearing argument checks | verified |
| NFR-2 | Null/freed targets record clean failures (exit 1), never script errors (exit 2) | `FREED_SAFETY_METHODS` (7) in `test_native_freed_and_null_assertions_fail_cleanly`; `engine_errors` empty | verified |
| backward compat | Existing structured failure payloads and context diagnostics unchanged | `test_native_assertions_report_values_and_source` passes; extra integration regression 73/73 passed | verified |

## Evidence paths

- Source: `src/gd_tools/addons/gd-tools-test/gd_tools_test.gd`
- E2E tests: `tests/e2e/test_native_runtime.py`
- Fixtures:
  - `tests/fixtures/projects/native_test_project/test/type_assertion_subject.gd`
  - `tests/fixtures/projects/native_test_project/test/godot_type_assertions_suite.gd`
  - `tests/fixtures/projects/native_test_project/test/godot_type_assertion_failures_suite.gd`
  - `tests/fixtures/projects/native_test_project/test/freed_object_safety_suite.gd`
  - `tests/fixtures/projects/native_test_project/test/type_safety_extended_suite.gd`
- Task commit: `f0784d25`

## Deviations

1. Three stale `"protocol_version": 3` literals in `tests/e2e/test_native_runtime.py`
   were changed to `4`. The native runner rejects v3 manifests with exit 2; those
   three tests (`test_native_coverage_annotates_inferred_declarations`,
   `test_coverage_repro_omission_classes_from_bug_report`,
   `test_native_omission_reports_reload_error_code`) otherwise blocked the mandated
   command before any Phase 1 assertion could be exercised. The file is within the
   phase Touches.
2. `assert_property_is`'s `target` parameter was changed from typed `Object` to
   untyped. A freed Node passed to a typed `Object` parameter raises at the call
   boundary, before the in-body `is_instance_valid` guard can convert it into a
   clean failure (NFR-2).
3. `_gd_tools_record_failure` applies the type-aware formatter only to failures
   whose label begins with `assert_`. Context helpers (`gd_tools_test_context.gd`)
   delegate to it with labels such as `integration_resource`; keeping plain
   `str()` for those preserves existing payload expectations (verified by the
   extra integration regression run). No file outside Touches was modified.
4. The exact mandated CLI spelling `CI=true pytest ...` is not valid in Windows
   PowerShell; the equivalent `$env:CI="true"; python -m pytest ...` was used.
5. `pyproject.toml`'s global `fail_under = 80` coverage gate is outside Touches and
   was not modified. Running only the two mandated files yields 42.32%, so the
   command exits 1 despite all tests passing. This gate was already failing at
   baseline with the same scoped selection.
6. The extra full-e2e regression (outside the mandated set) found two pre-existing
   CLI failures unrelated to assertions or this phase:
   `test_native_cli_selects_use_parameters_case_by_original_index` (runner reports
   `test_item` is not parameterized) and
   `test_native_cli_error_status_dominates_failed_in_both_orders` (CLI exit 1
   instead of 2). They were not changed.

## Notes

- Test-first order was followed: new fixtures and five E2E tests were written and
  observed failing before the base-class implementation.
- Freed-instance guards must use `typeof(x) == TYPE_OBJECT and not
  is_instance_valid(x)`; `x is Object` on a freed instance raises
  `Left operand of 'is' is a previously freed instance`.
- GDScript type inference required explicit `: String` / `: bool` annotations on
  values returned from Variant-typed engine calls, and `class_name` is a reserved
  keyword (renamed to `class_label`).
- Fixture Nodes use `auto_free(...)` to avoid orphan-node leak diagnostics.
- No product/design decision was required; no blockers remain.

## Primary verification

Primary re-run by the conductor on 2026-12-14 against `ab7e3b17` (Windows-equivalent
shell spelling; `CI=true <cmd>` is not valid in PowerShell):

| Layer | Command | Exit | Result |
|---|---|---:|---|
| static | `ruff check src/ tests/` | 0 | All checks passed. |
| static | `black --check src/ tests/` | 0 | 203 files unchanged. |
| unit + e2e (functional) | `$env:CI="true"; python -m pytest tests/unit/test_native_protocol.py tests/e2e/test_native_runtime.py -o addopts="" -q` | 0 | 123 passed in 331.69s. |
| mandated scope (with repo coverage gate) | `$env:CI="true"; python -m pytest tests/unit/test_native_protocol.py tests/e2e/test_native_runtime.py -q` | 1 | 123 passed in 306.60s; exit 1 solely from `ERROR: Coverage failure: total of 42 is less than fail-under=80` / `FAIL Required test coverage of 80.0% not reached. Total coverage: 42.32%`. |

**Result:** verified with a recorded deviation. Every Phase 1 acceptance criterion is
backed by a passing test; static checks are clean. The exact mandated command's
non-zero exit is attributable entirely to the repository-wide `fail_under = 80`
gate applied to a two-file selection (`pyproject.toml` is outside Touches and was
not changed). Full-suite coverage is re-checked at integrated verification.

Task commits were retained (not squashed): `f0784d25` (code + tests),
`ab7e3b17` (evidence), with checkpoint `ab7e3b1` and fallback range
`f0784d2..ab7e3b1`.
