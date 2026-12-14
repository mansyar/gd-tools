# Review: Upgrade assertions, Doubler, and snapshot serializer for Godot types & CI check mode

- **Track:** `20261214-assertions-doubler-snapshots-godot-types`
- **Type:** `feature`
- **Branch:** `t3/assertions-doubler-snapshots-godot-types`
- **Range:** `a2e95349..a338b067`
- **Date:** `2026-12-14`
- **Verdict: **PASS** (round 2)

## Summary

All four phases implement the planned assertion surface, Doubler/spy ergonomics, the
Godot-type snapshot serializer, and the GDScript + Python snapshot check mode; integrated
verification is clean at 96.19% coverage. The review blocks on the track's own core safety
promise: **NFR-2 is only partially delivered.** Typed `target: Object` parameters on
`stub()`, `spy()`, the `assert_called`/`assert_not_called` family, and the `watch_signals`
family reject a freed instance at the call boundary, so the in-body `is_instance_valid()`
guards are unreachable and a freed target becomes an exit-2 script error instead of an
exit-1 failure. Unguarded `is` checks in the membership/numeric/string helpers have the
same effect. Both were confirmed empirically on Godot 4.7.2. Five Medium correctness bugs
and two Low items accompany them.

## Verification

Integrated verification passed every configured layer on this exact code tree; the review
reused it rather than re-running ~15 minutes of Godot E2E.

| Layer | Command | Result | Evidence |
| --- | --- | --- | --- |
| lint | `ruff check src/ tests/` | pass | `verification/integrated.md` |
| format | `black --check src/ tests/` | pass | `verification/integrated.md` |
| unit | `CI=true pytest` | pass (2229 passed) | `verification/integrated.md` |
| integration | `CI=true pytest` | pass (2229 passed) | `verification/integrated.md` |
| e2e | `CI=true pytest` | pass (2229 passed) | `verification/integrated.md` |
| coverage | coverage gate | pass (96.19% ≥ 80%) | `verification/integrated.md` |
| full suite | `$env:CI="true"; python -m pytest -q` | exit 1 — 2 pre-existing failures only | `verification/integrated.md` (RM-25) |

## Requirements

| ID | Implemented by | Verified by | Status |
| --- | --- | --- | --- |
| FR-1 | P1.T1, P1.T2 | `tests/e2e/test_native_runtime.py` (Godot-type suites) | partial |
| FR-2 | P2.T1, P2.T2 | `tests/e2e/test_native_runtime.py::test_native_doubler_edge_cases` | partial |
| FR-3 | P2.T3 | `tests/e2e/test_native_runtime.py::test_native_spy_and_callable_stubs` | partial |
| FR-4 | P3.T1 | `tests/e2e/test_native_snapshot.py` (serializer + round trip) | covered |
| FR-5 | P3.T2, P4.T1–P4.T3 | `test_native_snapshot.py`, `test_cli_snapshot_check.py`, `test_snapshot_check_config.py` | covered |
| NFR-1 | P1.T2, P2.*, P3.* | `test_native_assert_is_still_reference_identity`, snapshot round trip | covered |
| NFR-2 | P1.T2, P2.* | `test_native_freed_and_null_assertions_fail_cleanly` | partial |
| NFR-3 | P3.*, P4.* | snapshot + CLI/config/orchestrator/watch tests | covered |
| AC-1 | P1.T1–P1.T3 | 5 Phase 1 E2E tests | partial |
| AC-2 | P2.T1, P2.T2, P2.T4 | `test_native_doubler_edge_cases` | covered |
| AC-3 | P2.T3, P2.T4 | `test_native_spy_and_callable_stubs` | covered |
| AC-4 | P3.T1, P3.T3 | serializer + 35-baseline round trip | covered |
| AC-5 | P3.T2, P4.* | E2E check mode, unit/integration suites | covered |

## Findings

### Critical

- none

### High

- **F1 — Freed instance reaches typed `target: Object` doubles API and crashes at the call boundary**
  - **File:** `src/gd_tools/addons/gd-tools-test/gd_tools_test.gd:1469`
  - **What:** `stub()`, `spy()`, `_gd_tools_assert_target_is_double()`, `assert_called`/`assert_not_called`/`assert_call_count`/`assert_call_arguments`/`assert_call_order`, and `watch_signals`/`assert_signal_*` declare typed `target: Object`; `stub()` also lacks any validity guard before `target.get("__gd_tools")`.
  - **Why:** Confirmed on Godot 4.7.2 — a freed instance passed to a `target: Object` parameter raises a SCRIPT ERROR before the body runs, making the in-body guards unreachable and producing exit 2 instead of exit 1. Violates NFR-2 and the spec's freed-target edge case.
  - **Fix:** Drop `: Object` from those parameters and guard `target == null or typeof(target) != TYPE_OBJECT or not is_instance_valid(target)` at the start of `stub()` (returning `_gd_tools_disabled_stub_builder()` after recording the failure) and of `_gd_tools_assert_target_is_double()`.
  - **Requirement:** NFR-2
  - **Test gap:** `freed_object_safety_suite.gd` does not pass freed instances to `stub()`, `spy()`, `assert_called()`, or `watch_signals()`.

- **F2 — Unguarded `is` checks crash on freed instances in membership/numeric/string helpers**
  - **File:** `src/gd_tools/addons/gd-tools-test/gd_tools_test.gd:423`
  - **What:** `_gd_tools_can_check_membership()`, `_gd_tools_is_numeric()`, `_gd_tools_element_fits()`, `assert_string_contains()`, and `assert_match()` evaluate `is` on untyped Variant arguments without a validity guard.
  - **Why:** Confirmed on Godot 4.7.2 — `freed_node is Object` raises `Left operand of 'is' is a previously freed instance` (exit 2), so `assert_has(freed, …)`, `assert_not_in(…, freed)`, `assert_string_contains(freed, …)`, and `assert_gt(freed, 1)` crash instead of failing cleanly.
  - **Fix:** Guard `typeof(x) == TYPE_OBJECT and not is_instance_valid(x)` before `is` checks; use `typeof()` checks for numeric and string classification.
  - **Requirement:** NFR-2
  - **Test gap:** freed objects are not covered in `assert_has`/`assert_not_in`/`assert_string_contains`/`assert_match`/`assert_gt`.

### Medium

- **F3 — Typed `Dictionary[K, V]` return defaults are untyped** — `src/gd_tools/addons/gd-tools-test/gd_tools_mock.gd:161`. `TYPE_DICTIONARY` in `_default_for_return()` returns `{}` without honoring `PROPERTY_HINT_DICTIONARY_TYPE`, so assigning the default to a `Dictionary[String, int]` variable raises a SCRIPT ERROR. **Fix:** add a cached `_gd_tools_typed_dictionary_zero(hint_string)` path mirroring the typed-array factory. **Requirement:** FR-2.
- **F4 — `assert_called(…, [])` skips argument matching** — `gd_tools_test.gd:1649`. `if expected.is_empty():` conflates an omitted argument with an explicit empty array, so asserting a zero-argument call passes even when the method was called with arguments. **Fix:** branch on `expected_args_or_message is Array`. **Requirement:** FR-3.
- **F5 — `assert_almost_eq`/`assert_almost_ne` reject mixed `int`/`float`** — `gd_tools_test.gd:733`. The strict `typeof(actual) != typeof(expected)` check breaks the pre-Phase-1 numeric behavior (`assert_almost_eq(1, 1.01, 0.1)`), violating NFR-1. **Fix:** permit the pair when both are numeric. **Requirement:** FR-1, NFR-1.
- **F6 — `partial_double()` proxy leaks its wrapped real `Node`** — `gd_tools_test.gd:1329`. `_gd_tools_make_proxy()` never registers the wrapped `real` instance with `auto_free()`, so it survives teardown as an orphan node. **Fix:** `if real is Node: auto_free(real)` right after instantiation. **Requirement:** FR-2.
- **F7 — `assert_is_instance_of` ignores GDScript base-script inheritance** — `gd_tools_test.gd:978`. It never walks `actual_script.get_base_script()`, so a subclass instance is not recognized as an instance of its GDScript base class. **Fix:** use built-in `is_instance_of()` for Script expectations and walk base scripts for string class names. **Requirement:** FR-1.

### Low

- **F8 — `docs/USER_GUIDE.md:737` documents a nonexistent `double(script).auto_free()`** — Node doubles are auto-registered by `_gd_tools_finish_double()`. **Fix:** document automatic registration.
- **F9 — Freed objects render as `null (Nil)` in failure output** — `gd_tools_test.gd:493` checks `value == null` before the freed-instance branch, which is therefore unreachable (in Godot 4.7 a freed object compares equal to `null`). **Fix:** test `typeof(value) == TYPE_OBJECT and not is_instance_valid(value)` first. **Requirement:** FR-1.

## Overrides

- none

## Plan compliance

Every phase records `Result`, `Checkpoint` (`ab7e3b1`, `df714d4`, `fdbdea4`, `f6dd4ad9`) and
`Evidence`, and every `[x]` task is implemented and backed by tests. Phase 2's three support
fixtures under `scripts/` and `scenes/` were a reported, accepted deviation. One unreported
deviation: Phase 4 added `test_cli_ci_check_mode_fails_missing_snapshot` to
`tests/e2e/test_native_snapshot.py` although Phase 4 `Touches` listed only `tests/unit/**`,
`tests/integration/**`, and `docs/**` — the test is required by AC-5, so it is accepted and
recorded here.

## Out of scope

- Pre-existing full-suite failures in `tests/e2e/test_native_cli.py`, reproduced at track base
  `a2e95349` and tracked as **RM-25**.

## Debt

- `gd_tools_mock.gd:466-477`: `_proxy_method_text()` does not `await` non-void forwarded calls
  on proxy doubles/spies, unlike `_method_text()`'s `super()` path.
- `native_test/orchestrator.py:682`: `GD_TOOLS_SNAPSHOT_UPDATE` is not popped from the child env
  when `context.snapshot_update` is false (pre-existing pattern, now asymmetric with
  `GD_TOOLS_SNAPSHOT_CHECK`).

## Doc sync

`updated` — `conductor/product.md` synchronized to FR-5 check mode and the new
assertion/Doubler/spy/snapshot surface in commit `a338b067`.

## History

| Round | Verdict | Critical | High | Medium | Low | Fixed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | BLOCK | 0 | 2 | 5 | 2 | 0 |
| 2 | PASS | 0 | 0 | 0 | 0 | 9 |
