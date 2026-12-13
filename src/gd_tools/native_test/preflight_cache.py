"""Content-hash cache for the native integration preflight.

Repeat ``gd-tools test`` runs on an unchanged project always resolve the
same integration preflight, so the enriched preflight result can be cached
under ``.gd-tools/native/preflight-cache/`` keyed by a SHA-256 digest of
everything the preflight depends on: the discovered suite set, the test
source files, ``project.godot``, the bundled addon scripts, and the Godot
binary version.

The cache is a pure optimization. Every read or write error fails open and
behaves exactly like a cache miss so a broken cache can never fail a run.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from gd_tools import output
from gd_tools.native_test.preflight import run_native_preflight
from gd_tools.native_test.protocol import (
    NativeManifest,
    NativePreflightResult,
    NativeSuite,
    write_json_atomic,
)

# v2 adds resolved ``INTEGRATION`` dependency hashes to the payload; v1
# entries carry none and are rejected as incompatible (fail open).
PREFLIGHT_CACHE_SCHEMA_VERSION = 2

_ADDON_SCRIPT_GLOB = "addons/gd-tools-test/*.gd"


class _CachedPreflightPayload(BaseModel):
    """Envelope persisted for one cached preflight entry."""

    model_config = ConfigDict(extra="forbid")

    schema_version: int = PREFLIGHT_CACHE_SCHEMA_VERSION
    cache_key: str
    result: NativePreflightResult
    # Resolved ``INTEGRATION`` asset paths -> content hashes captured when
    # the entry was stored. ``INTEGRATION`` is declared inside suite
    # scripts, so it cannot enter the cache key (computed before the
    # Godot preflight runs); it is validated here on lookup instead.
    integration_dependencies: dict[str, str] = Field(default_factory=dict)


def _hash_file(path: Path) -> str:
    """Return the SHA-256 hex digest of a file's bytes.

    A file that cannot be read hashes as ``absent`` so the key stays
    deterministic for the same project state.
    """
    digest = hashlib.sha256()
    try:
        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(65536), b""):
                digest.update(chunk)
    except OSError:
        return "absent"
    return digest.hexdigest()


def _resolve_res_path(value: str, project_root: Path) -> Path:
    """Resolve a ``res://`` path against the project root."""
    return project_root / value.removeprefix("res://")


def _integration_paths(suites: list[NativeSuite]) -> list[str]:
    """Collect resolved ``INTEGRATION`` paths from a preflight result.

    The Godot preflight merges suite defaults with per-test overrides
    into each test's effective integration (a ``null`` scene removes the
    suite scene, a ``null`` resource erases that logical name), so the
    union over the suite defaults and every test's effective integration
    is exactly the asset set the cached result depends on. Only non-null
    ``res://`` paths are recorded.
    """
    paths: set[str] = set()
    for suite in suites:
        candidates: list[str | None] = []
        if suite.integration is not None:
            candidates.append(suite.integration.scene)
            candidates.extend(suite.integration.resources.values())
        for test in suite.tests:
            if test.integration is None:
                continue
            candidates.append(test.integration.scene)
            candidates.extend(test.integration.resources.values())
        for path in candidates:
            if path is not None and path.startswith("res://"):
                paths.add(path)
    return sorted(paths)


def _collect_integration_dependencies(
    suites: list[NativeSuite], project_root: Path
) -> dict[str, str]:
    """Hash every resolved ``INTEGRATION`` asset in ``suites``."""
    return {
        path: _hash_file(_resolve_res_path(path, project_root))
        for path in _integration_paths(suites)
    }


def _infer_project_root(cache_dir: Path) -> Path | None:
    """Find the project root above a cache directory, when recognizable.

    Cache directories live under ``<root>/.gd-tools/...`` in real runs and
    directly under the root in tests; walking up to ``project.godot``
    covers both for callers that pass no explicit root.
    """
    for parent in (cache_dir, *cache_dir.parents):
        if (parent / "project.godot").is_file():
            return parent
    return None


def _dependencies_current(
    dependencies: dict[str, str], project_root: Path
) -> bool:
    """Re-hash stored ``INTEGRATION`` dependencies against the project."""
    for path, expected in sorted(dependencies.items()):
        if not path.startswith("res://"):
            return False
        actual = _hash_file(_resolve_res_path(path, project_root))
        if actual != expected:
            return False
    return True


def compute_cache_key(
    suites: list[NativeSuite],
    *,
    project_root: Path,
    godot_version: str,
) -> str:
    """Build the cache key for a native run's preflight inputs.

    Args:
        suites: Discovered suites in discovery order.
        project_root: Resolved Godot project root.
        godot_version: Version string of the resolved Godot binary.

    Returns:
        The SHA-256 hex digest of the canonical key components.
    """
    components = [
        f"schema:{PREFLIGHT_CACHE_SCHEMA_VERSION}",
        f"godot:{godot_version}",
    ]
    for suite in suites:
        components.append(suite.model_dump_json())
        source_hash = _hash_file(_resolve_res_path(suite.path, project_root))
        components.append(f"{suite.path}:{source_hash}")
        # ``INTEGRATION`` is deliberately absent: discovery suites carry
        # no integration yet because it is resolved by the Godot
        # preflight from constants inside the suite scripts. Resolved
        # dependency hashes are stored with the cached result and
        # re-validated on lookup (see ``_collect_integration_dependencies``).
    components.append(
        f"project.godot:{_hash_file(project_root / 'project.godot')}"
    )
    addon_scripts = sorted(project_root.glob(_ADDON_SCRIPT_GLOB))
    for script in addon_scripts:
        relative = script.relative_to(project_root).as_posix()
        components.append(f"{relative}:{_hash_file(script)}")
    digest = hashlib.sha256("\n".join(components).encode("utf-8"))
    return digest.hexdigest()


def load_cached_preflight(
    cache_dir: Path,
    cache_key: str,
    project_root: Path | None = None,
) -> NativePreflightResult | None:
    """Load a cached preflight result, failing open as a miss.

    Args:
        cache_dir: Directory holding the preflight cache entries.
        cache_key: Key returned by ``compute_cache_key``.
        project_root: Optional project root used to re-validate the
            resolved ``INTEGRATION`` dependencies stored with the entry.
            When omitted, the root is inferred from ``cache_dir``; when
            neither yields a root, stored dependencies cannot be checked
            and the entry is served as-is for backward compatibility.

    Returns:
        The cached result on a hit, or ``None`` on a miss, unreadable
        entry, incompatible schema, or a changed ``INTEGRATION`` asset.
    """
    entry_path = cache_dir / f"{cache_key}.json"
    try:
        payload = _CachedPreflightPayload.model_validate_json(
            entry_path.read_text(encoding="utf-8")
        )
    except FileNotFoundError:
        output.print_verbose("Preflight cache miss (no cached entry)")
        return None
    except (OSError, ValueError):
        output.print_verbose("Preflight cache miss (cache entry unreadable)")
        return None
    if (
        payload.schema_version != PREFLIGHT_CACHE_SCHEMA_VERSION
        or payload.cache_key != cache_key
    ):
        output.print_verbose("Preflight cache miss (incompatible cache entry)")
        return None
    if payload.integration_dependencies:
        root = project_root or _infer_project_root(cache_dir)
        if root is not None and not _dependencies_current(
            payload.integration_dependencies, root
        ):
            output.print_verbose(
                "Preflight cache miss (INTEGRATION dependency changed)"
            )
            return None
    output.print_verbose("Preflight cache hit")
    return payload.result


def store_cached_preflight(
    cache_dir: Path,
    cache_key: str,
    result: NativePreflightResult,
    project_root: Path | None = None,
) -> bool:
    """Persist a preflight result atomically, failing open on errors.

    Args:
        cache_dir: Directory holding the preflight cache entries.
        cache_key: Key returned by ``compute_cache_key``.
        result: Successful preflight result to cache.
        project_root: Optional project root used to hash the result's
            resolved ``INTEGRATION`` assets. When omitted, the root is
            inferred from ``cache_dir``; when neither yields a root, no
            dependencies are recorded.

    Returns:
        ``True`` when the entry was stored, ``False`` when storing failed.
    """
    root = project_root or _infer_project_root(cache_dir)
    dependencies = (
        _collect_integration_dependencies(result.suites, root)
        if root is not None
        else {}
    )
    payload = _CachedPreflightPayload(
        cache_key=cache_key,
        result=result,
        integration_dependencies=dependencies,
    )
    entry_path = cache_dir / f"{cache_key}.json"
    try:
        write_json_atomic(entry_path, payload)
    except OSError as error:
        output.print_verbose(f"Preflight cache store failed: {error}")
        return False
    output.print_verbose("Preflight result stored in cache")
    return True


def run_preflight_cached(
    project_root: Path,
    manifest: NativeManifest,
    *,
    godot_binary: str,
    godot_version: str,
    run_dir: Path,
    cache_dir: Path,
    timeout_seconds: float,
    use_cache: bool = True,
) -> NativePreflightResult:
    """Resolve the integration preflight through the content-hash cache.

    On a cache hit the cached result is served and the preflight manifest
    and result artifacts are materialized in ``run_dir`` so the artifact
    index contract is unchanged. On a miss the real preflight runs and a
    successful result is stored. With ``use_cache=False`` both the lookup
    and the store are skipped and the real preflight always runs.

    Args:
        project_root: Resolved Godot project root.
        manifest: Preflight manifest built from suite discovery.
        godot_binary: Resolved Godot binary path.
        godot_version: Version string of the resolved Godot binary.
        run_dir: Preflight artifact directory for this run.
        cache_dir: Directory holding the preflight cache entries.
        timeout_seconds: Godot process timeout for a real preflight.
        use_cache: When ``False``, skip both the cache lookup and the
            store, so the real preflight always runs.

    Returns:
        The effective preflight result for this run.

    Raises:
        NativePreflightError: When the real preflight fails. Errors are
            never cached.
    """
    if not use_cache:
        output.print_verbose("Preflight cache disabled (--no-cache)")
        return run_native_preflight(
            project_root,
            manifest,
            godot_binary=godot_binary,
            run_dir=run_dir,
            timeout_seconds=timeout_seconds,
        )
    cache_key = compute_cache_key(
        manifest.suites, project_root=project_root, godot_version=godot_version
    )
    cached = load_cached_preflight(cache_dir, cache_key, project_root)
    if cached is not None:
        try:
            write_json_atomic(run_dir / "preflight.manifest.json", manifest)
            write_json_atomic(run_dir / "preflight.result.json", cached)
        except OSError as error:
            output.print_verbose(
                f"Preflight cache artifact copy failed: {error}"
            )
        else:
            return cached
    result = run_native_preflight(
        project_root,
        manifest,
        godot_binary=godot_binary,
        run_dir=run_dir,
        timeout_seconds=timeout_seconds,
    )
    if result.status == "ok":
        store_cached_preflight(cache_dir, cache_key, result, project_root)
    return result
