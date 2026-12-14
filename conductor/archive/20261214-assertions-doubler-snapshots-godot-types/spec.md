# Upgrade assertions, Doubler, and snapshot serializer for Godot types & CI check mode — Specification

> Requirements are stable. Once an `FR`, `NFR`, or `AC` ID is approved, do not
> renumber it. If a requirement is removed, mark it `Withdrawn` instead of
> deleting it.

## Overview

Upgrade the `GdToolsTest` native assertion library, `Doubler` / mock & spy engine, and snapshot serialization + CLI/CI workflow (`--snapshot-check`) so GDScript developers get first-class Godot type ergonomics, safe `Object` validity guards, deep spy call recording, complete Godot built-in snapshot rendering, and strict non-mutating snapshot enforcement in CI.

## Problem / Motivation

While `GdToolsTest` supports basic assertions, mocks, and snapshots, critical ergonomics and CI-safety gaps remain compared to mature testing frameworks:
- `assert_almost_eq` rejects `Vector2/3/4`, `Color`, `Quaternion`, `Basis`, `Transform2D/3D`, `Rect2`, `AABB`, and `Plane`, and there is no `assert_almost_ne`, `assert_is_instance_of`, `assert_typeof`, `assert_not_in`/`assert_does_not_have`, `assert_empty`/`assert_not_empty`, `assert_freed`, `assert_string_contains`/`assert_match`, or `PackedVector4Array` membership support. Failure output formats values with raw `str()` and leaves default `assert_eq`/`assert_ne` messages blank, while freed-object assertions (`assert_property_is`, `_gd_tools_assert_target_is_double`, `assert_has_method`) risk exit-2 runtime crashes.
- `Doubler` (`gd_tools_mock.gd`) cannot double inner/in-memory scripts without `resource_path`, native `ClassDB` classes, `PackedScene`, or classes with required `_init(...)` arguments; misses `await` on void `super()` calls; lets `@...` synthetic methods leak into generated subclasses; lacks `Node` auto-free registration, deep call-arg capture, `spy()` on existing objects, and callable/no-op stubs.
- `gd_tools_snapshot_serializer.gd` falls back to `"<unsupported ...>"` for every Godot built-in math/packed-array/engine type, omits scriptless `Resource`/node spatial properties, and lacks `\r` escaping and type-stable dict key sorting.
- `assert_snapshot` silently creates missing `.snap` files even in CI because there is no `--snapshot-check` mode (`GD_TOOLS_SNAPSHOT_CHECK`), and filtered `--test` runs trigger false-positive obsolete snapshot warnings.

## Goals & Success Metrics

- **Goal:** Provide first-class Godot type parity across assertions, doubles/spies, and snapshots, and prevent silent snapshot creation in CI check mode.
- **Metric:** Unit, integration, and Godot 4.5+ E2E suites verify every new assertion, Doubler capability, snapshot type serializer, and `--snapshot-check` / `CI=true` gate with zero exit-2 errors.

## Scope

### In Scope

- Godot-type failure formatting, math `assert_almost_eq` / `assert_almost_ne`, `TYPE_PACKED_VECTOR4_ARRAY` membership, `assert_is_instance_of`, `assert_typeof`, `assert_not_in`/`assert_does_not_have`, `assert_not_has_method`, `assert_has_signal`, `assert_empty`/`assert_not_empty`, `assert_freed`, `assert_string_contains`/`assert_match`, and `is_instance_valid` guards in `gd_tools_test.gd` (preserving `assert_is` identity semantics for backward compatibility).
- `Doubler` & Spy upgrades in `gd_tools_mock.gd` and `gd_tools_test.gd`: `@...` synthetic filtering & override deduplication, `await super()` for void methods, `TYPE_SIGNAL` default, typed `Array`/`Dictionary` safety, inner/in-memory script + native `ClassDB` + `PackedScene` doubling, optional `_init` args, `Node` `auto_free()` registration, deep-snapshot arg capture, `spy(instance)` wrapper/recorder, `to_call(callable)` / `to_do_nothing()`, and `assert_called` optional expected-args matching.
- `gd_tools_snapshot_serializer.gd` support for `StringName`, `NodePath`, `Vector2/2i/3/3i/4/4i`, `Rect2/2i`, `AABB`, `Plane`, `Basis`, `Quaternion`, `Transform2D/3D`, `Projection`, `Color`, `RID`, `Callable`, `Signal`, all 10 `Packed*Array` types, `\r` escaping, `(typeof(k), str(k))` dict sort tie-breaking, and bounded scriptless `Resource`/`Node` spatial properties.
- `--snapshot-check` CLI flag, `[test].snapshot_check` config key (with regenerated `docs/gd-tools.schema.json`), mutual exclusion with `--snapshot-update`, automatic check mode when `CI=true` (unless `--snapshot-update`), `GD_TOOLS_SNAPSHOT_CHECK` env propagation + `env.pop` hygiene in `orchestrator.py` / `watch/session.py`, missing-snapshot failure in `assert_snapshot`, and filtered-run obsolete snapshot suppression in `test_results.py`.

### Out of Scope

- Scene/input simulation helpers, custom user test base classes, and flexible parameterization enhancements (`RM-17`).
- Breaking `assert_is` reference-identity semantics on existing user suites.

## Functional Requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-1 | Enhance `gd_tools_test.gd` assertions with type-aware formatting, `Vector*`/`Color`/`Quaternion`/`Basis`/`Transform*`/`Rect2`/`AABB`/`Plane` support in `assert_almost_eq`/`assert_almost_ne`, `TYPE_PACKED_VECTOR4_ARRAY` membership, `assert_is_instance_of`, `assert_typeof`, `assert_not_in`/`assert_does_not_have`, `assert_not_has_method`, `assert_has_signal`, `assert_empty`/`assert_not_empty`, `assert_freed`, `assert_string_contains`/`assert_match`, and `is_instance_valid` null/freed guards. | must |
| FR-2 | Fix and extend `Doubler` (`gd_tools_mock.gd`, `gd_tools_test.gd`): filter `@...` synthetic methods and deduplicate overridden methods, `await super()` for void methods, handle `TYPE_SIGNAL` and typed collections safely, support inner/in-memory scripts, native `ClassDB` types, `PackedScene`, optional `_init` argument arrays, auto-free for `Node` doubles, and deep-copied call arguments in `record()`. | must |
| FR-3 | Extend Spy/Stub ergonomics: provide `spy(instance)` wrapper recording forwarded calls on existing instances, `stub(...).to_call(callable)` and `.to_do_nothing()`, and optional expected-args matching in `assert_called`. | must |
| FR-4 | Extend `gd_tools_snapshot_serializer.gd` to serialize all Godot built-in types (`StringName`, `NodePath`, `Vector*`, `Rect2*`, `AABB`, `Plane`, `Basis`, `Quaternion`, `Transform*`, `Projection`, `Color`, `RID`, `Callable`, `Signal`, all `Packed*Array` types), escape `\r`, tie-break dict keys by `typeof(k)`, and render bounded scriptless `Resource`/`Node` spatial properties deterministically. | must |
| FR-5 | Implement snapshot CI check mode (`--snapshot-check`, `[test].snapshot_check`, updated `docs/gd-tools.schema.json`, mutual exclusion with `--snapshot-update`, automatic activation under `CI=true` unless `--snapshot-update`, clean `env.pop` + `GD_TOOLS_SNAPSHOT_CHECK` propagation, fail on missing snapshot in `assert_snapshot`, and suppress false-positive obsolete snapshot warnings on filtered runs). | must |

## Non-Functional Requirements

| ID | Requirement |
| --- | --- |
| NFR-1 | Maintain backward compatibility with existing `assert_is` identity checks, `assert_snapshot` `v1` `.snap` header format, and existing mock/stub APIs. |
| NFR-2 | Guard against null/freed-object runtime crashes in assertions and doubles so invalid targets record clean test failures (exit 1) rather than script errors (exit 2). |
| NFR-3 | Snapshot serialization and CI check mode must be deterministic across platforms (Windows/macOS/Linux) and Godot 4.5–4.7. |

## Acceptance Criteria

| ID | Criterion | Verifies |
| --- | --- | --- |
| AC-1 | Godot E2E runtime tests validate vector/color/transform `assert_almost_eq`/`assert_almost_ne`, formatted failure output, `PackedVector4Array`, new type/collection/string/freed assertions, and null/freed safety without exit 2. | FR-1 |
| AC-2 | Godot E2E runtime tests verify doubling inner classes/in-memory scripts/`ClassDB`/`PackedScene`, `_init` args, void coroutine `super()`, auto-freed `Node` doubles, and post-call mutated arg isolation. | FR-2 |
| AC-3 | Godot E2E runtime tests verify `spy(instance)`, `to_call(callable)`, `to_do_nothing()`, and `assert_called` expected-args matching. | FR-3 |
| AC-4 | Godot E2E snapshot tests verify serialized output and round-trip matching for every Godot value/math/`Packed*Array`/`Resource`/`Node` type plus `\r` and mixed-key dicts. | FR-4 |
| AC-5 | Unit, integration, and E2E tests confirm `--snapshot-check`, `[test].snapshot_check`, `CI=true` missing-snapshot failure, `--snapshot-update` override/mutual-exclusion, schema snapshot sync, and filtered-run obsolete warning suppression. | FR-5 |

## Edge Cases

- Freed `Node` or `RefCounted` passed to `assert_property_is`, `assert_has_method`, `stub`, or recorded inside `GdToolsMock`.
- Inner classes or dynamically created `GDScript` objects with empty `resource_path` vs script paths; classes with mandatory typed `_init` parameters.
- `RID` / `Callable` / `Signal` snapshot rendering avoids non-deterministic runtime memory addresses or documents opaque representations cleanly; NaN/Inf floats and negative zero (`-0.0`) serialize predictably.
- Filtered runs (`--test`, `--tag`, `--changed`) do not emit false-positive obsolete-snapshot warnings for snapshots belonging to unexecuted tests.
- Running `CI=true` with `--snapshot-update` explicitly overrides implicit check mode, while `--snapshot-check` + `--snapshot-update` together exits `2` via `test_validation.py`.

## Dependencies

- **Tracks:** `20261214-native-runtime-orchestrator-cache-bugs` (complete and merged into `main`).
- **External:** Godot 4.5+ binary for headless E2E tests (`tests/e2e/`).

## Open Questions & Assumptions

- **Assumption:** Existing `docs/gd-tools.schema.json` snapshot check (`tests/unit/test_schema.py`) will be regenerated whenever `src/gd_tools/config.py` is updated.
- **Assumption:** In `spy(instance)`, wrapping an existing object returns a proxy double forwarding calls to the underlying real instance (since GDScript does not allow mutating compiled methods on an existing instance in place).

## References

- [Product Definition](../../product.md)
- [Product Critique](C:/Users/Ansyar/.t3/userdata/providers/antigravity/ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32/antigravity-acp/brain/9a521cf8-b855-440e-b465-bea25a693309/product_critique.md)
