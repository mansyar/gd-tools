# Phase 3 Verification — Godot-Type Snapshot Serializer & GDScript Check Mode

- **Track:** `20261214-assertions-doubler-snapshots-godot-types`
- **Phase:** 3 — Godot-Type Snapshot Serializer & GDScript Check Mode
- **Date:** 2026-12-14
- **Branch:** `t3/assertions-doubler-snapshots-godot-types`
- **Track base commit:** `a2e95349ca14aa3d83cbabe38771fb2893daf4e5` (`main`)
- **Pre-implementation HEAD:** `f2ba6195` (Phase 2 plan checkpoint)
- **Verification HEAD:** `4fee4a48` (all code and tests committed)
- **Task commit:** `4fee4a48` (`feat(native-test): serialize Godot built-ins and add snapshot check mode`)
- **Result:** **partial** — all 11 E2E tests pass and both static checks are clean; the
  exact mandated verification command exits 1 solely because the repository-wide
  coverage gate (`pyproject.toml`, `fail_under = 80`) is applied to the single-file
  scoped run (0% coverage, "No data was collected"). No Phase 3 test or check failed.

## Commands

| Layer | Command | Exit | Summary |
|---|---|---:|---|
| static | `ruff check src/ tests/` | 0 | All checks passed. |
| static | `black --check src/ tests/` | 0 | 203 files would be left unchanged. |
| static (format fix) | `black tests/e2e/test_native_snapshot.py` | 0 | 1 file reformatted, then clean on re-check. |
| e2e (mandated, chained) | `$env:CI="true"; ruff check src/ tests/ && black --check src/ tests/ && python -m pytest tests/e2e/test_native_snapshot.py` | 1 | 11 passed in 53.61s; `ERROR: Coverage failure: total of 0 is less than fail-under=80`. |
| e2e (functional) | `python -m pytest tests/e2e/test_native_snapshot.py -o addopts="" -q` | 0 | 11 passed in 55.27s. |
| e2e (targeted, test-first) | `python -m pytest tests/e2e/test_native_snapshot.py -o addopts="" -q -k "godot_types or check_mode"` | 1 → 0 | 2 failed / 8 deselected **before** implementation (`<unsupported ...>` renderings; check mode silently created the missing `.snap`); the same command passed 2/2 after implementation, then 3/3 after adding the round-trip test. |

The mandated command's three parts were run sequentially in the foreground in the
specified order. `pytest` was invoked through `python -m pytest` because the literal
`CI=true <cmd>` spelling is not valid in Windows PowerShell.

## Acceptance criteria

| ID | Criterion | Evidence | Status |
|---|---|---|---|
| FR-4 | `StringName`, `NodePath`, all `Vector*`, `Rect2/2i`, `AABB`, `Plane`, `Basis`, `Quaternion`, `Transform2D/3D`, `Projection`, `Color` render deterministically | `gd_tools_snapshot_serializer.gd` per-type renderers; fixture `test_renders_string_name_and_node_path`, `test_renders_vector_types`, `test_renders_rect_aabb_plane_basis_quaternion`, `test_renders_transform_projection_and_color`; E2E `test_native_snapshot_serializer_godot_types` | verified |
| FR-4 | `RID`/`Callable`/`Signal` use opaque representations; no runtime addresses | `<RID>`/`<Callable>`/`<Signal>` literals in `_render_value`; fixture `test_renders_opaque_engine_refs` | verified |
| FR-4 | All 10 `Packed*Array` types render deterministically | `_PACKED_NAMES` + `_render_packed`; fixture `test_renders_all_packed_arrays`; 10 baselines in the round-trip test | verified |
| FR-4 | `\r` escaped; dict keys tie-broken by `(typeof(k), str(k))` | `_quote` adds `\r`; `_key_order` compares type first, then text; fixtures `test_escapes_carriage_return`, `test_sorts_dictionary_keys_by_type_then_text`; round-trip test asserts no raw `\r` in any `.snap` | verified |
| FR-4 | Bounded scriptless `Resource`/`Node` spatial properties | `_render_builtin_properties` limits output to `resource_name`/`resource_path` for `Resource`, `position`/`rotation`/`scale` for `Node2D`/`Node3D`, `position`/`size` for `Control`; scripted objects and plain `Node` unchanged | verified |
| FR-5 (GDScript) | Missing `.snap` fails when `GD_TOOLS_SNAPSHOT_CHECK=1`, never silently created; update mode wins | `_gd_tools_snapshot_check_mode()` + not-found branch in `assert_snapshot`; fixture `test_check_mode_fails_missing_snapshot` / `test_check_mode_accepts_existing_snapshot`; E2E `test_native_snapshot_check_mode` asserts no file created | verified |
| NFR-1 | `v1` `.snap` header and existing APIs preserved | Store format untouched; serializer helpers remain `static`; all 8 pre-existing tests pass in the 11/11 run; round-trip test asserts every `.snap` starts with `# gd-tools snapshot v1\n` | verified |
| NFR-3 | Deterministic across platforms / Godot 4.5–4.7 | Explicit type ordering, opaque engine refs, `-0.0` normalization, no `node.get_path()` on detached nodes, path-based cycle detection; verified on Godot 4.7.2.stable.mono | verified |
| AC-4 | E2E verifies serialized output **and round-trip matching** for every Godot type plus `\r`, mixed keys, and check-mode failure | `test_native_snapshot_serializer_godot_types` (10 fixture methods), `test_native_snapshot_godot_types_round_trip` (35 baselines written then matched, `snapshots_written == []` on run 2, `snapshots_matched == 35`), `test_native_snapshot_check_mode` | verified |

## Evidence paths

- Source:
  - `src/gd_tools/addons/gd-tools-test/gd_tools_snapshot_serializer.gd`
  - `src/gd_tools/addons/gd-tools-test/gd_tools_test.gd`
- E2E tests: `tests/e2e/test_native_snapshot.py`
- Fixtures:
  - `tests/fixtures/projects/native_test_project/test/snapshot_godot_types_suite.gd`
  - `tests/fixtures/projects/native_test_project/test/snapshot_check_mode_suite.gd`

## Primary verification

Primary re-run on 2026-12-14 against verification HEAD `4fee4a48` (Windows-equivalent
shell spelling; `CI=true <cmd>` is not valid in PowerShell):

| Layer | Command | Exit | Result |
|---|---|---:|---|
| static | `ruff check src/ tests/` | 0 | All checks passed. |
| static | `black --check src/ tests/` | 0 | 203 files unchanged. |
| e2e (mandated) | `$env:CI="true"; ruff check src/ tests/ && black --check src/ tests/ && python -m pytest tests/e2e/test_native_snapshot.py` | 1 | 11 passed in 53.61s; `ERROR: Coverage failure: total of 0 is less than fail-under=80` / `FAIL Required test coverage of 80.0% not reached. Total coverage: 0.00%`. |
| e2e (functional) | `python -m pytest tests/e2e/test_native_snapshot.py -o addopts="" -q` | 0 | 11 passed in 55.27s. |

**Primary result:** verified with a recorded deviation. Every Phase 3 acceptance
criterion is backed by a passing E2E test, the mandated scope has zero test failures,
and both static checks pass. The mandated command's non-zero exit comes entirely from
the repository-wide `fail_under = 80` gate applied to a one-file selection;
`pyproject.toml` is outside Touches and was not changed.

Task commit `4fee4a48` retains all code and test changes; no squash, amend, push,
merge, rebase, reset, switch, checkout, tag or stash was performed. Fallback range
for any revert is `f2ba6195..4fee4a48`.

### Conductor primary re-run

Independently re-run by the conductor on 2026-12-14 against HEAD `fdbdea42`:

| Layer | Command | Exit | Result |
|---|---|---:|---|
| e2e (mandated, with coverage) | `$env:CI="true"; python -m pytest tests/e2e/test_native_snapshot.py -q` | 1 | 11 passed in 51.20s; `ERROR: Coverage failure: total of 0 is less than fail-under=80` / `FAIL Required test coverage of 80.0% not reached. Total coverage: 0.00%` (no Python module imported by this Godot-only E2E scope). |

**Primary result:** verified with a recorded deviation. Zero test failures; the only
non-zero exit is the pre-existing repo-wide coverage gate applied to a scope that
collects no Python coverage data. Final checkpoint `fdbdea4` (evidence commit),
code verification HEAD `4fee4a48`, fallback range `f2ba6195..fdbdea4`.

## Deviations

1. The exact mandated CLI spelling `CI=true pytest ...` is not valid in Windows
   PowerShell; the equivalent `$env:CI="true"; python -m pytest ...` was used.
2. `pyproject.toml`'s global `fail_under = 80` coverage gate is outside Touches and
   was not modified. The mandated single-file run reports 0% ("No data was collected")
   and exits 1 with all 11 tests passing. This is the same scoped-run deviation
   recorded in Phases 1 and 2.
3. FR-5 was implemented on the GDScript side only, as the brief requires. No Python
   CLI/config/env propagation was touched; that belongs to Phase 4.
4. Check mode is keyed strictly on `GD_TOOLS_SNAPSHOT_CHECK == "1"`; `CI=true` alone
   does not enable it, so first-run write tests still pass in the CI-mandated run.
   Update mode (`GD_TOOLS_SNAPSHOT_UPDATE=1`) takes precedence over check mode.

## Notes

- Test-first order was followed: the new fixture suites and two E2E tests were added
  and observed failing (exit 1) before any implementation change; the round-trip test
  was likewise added before its implementation was complete.
- An interim serializer draft regressed the existing object/cycle tests because it
  dropped the original identity-path cycle guard, script-path object headers, and
  `PROPERTY_USAGE_SCRIPT_VARIABLE` filtering. The final implementation restores all
  three and adds the new types on top, so pre-existing snapshots remain byte-identical.
- All verification, test and lint commands ran synchronously in the foreground;
  no subagents, questions or web access were used.
- No changes were made outside the brief's Touches except the evidence file itself.
- No product or design decision was required; no blockers remain.
