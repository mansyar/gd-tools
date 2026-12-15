"""Map changed project files to the native suites that should re-run."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from gd_tools.native_test.protocol import NativeSuite
from gd_tools.watch.dep_graph import (
    DependencyGraph,
    build_dependency_graph,
    normalize_res_path,
)

_RUNTIME_SUFFIXES = (".gd", ".tscn", ".tres")
_GLOBAL_CONFIG_NAMES = ("project.godot", "gd-tools.toml")


def _res_path(relative: Path) -> str:
    """Return Godot's ``res://`` notation for a project-relative path."""
    return f"res://{relative.as_posix()}"


def map_changed_file(
    changed: Path,
    project_root: Path,
    suites: Sequence[NativeSuite],
) -> str | None:
    """Return the ``res://`` path of the suite to re-run for a changed file.

    The mapping uses the project's naming conventions: ``foo.gd`` maps to a
    ``test_foo.gd`` or ``foo_test.gd`` suite, with the ``test_`` prefix taking
    precedence. A sibling in the same directory is preferred; otherwise any
    selected suite with a matching stem is used, which supports the common
    layout where sources live in ``src/`` and suites in ``tests/``. A changed
    file that is itself a selected suite maps to itself.

    Only suites present in ``suites`` — already narrowed by the active
    ``--suite``/``--test``/``--tag`` filters — can be matched, so mapping
    always respects the current selection.

    Args:
        changed: Path of the file that changed on disk.
        project_root: Root of the Godot project containing ``project.godot``.
        suites: Currently selected native suites from discovery.

    Returns:
        The matching suite's ``res://`` path, or ``None`` when no selected
        suite maps to the changed file.
    """
    project_root = project_root.resolve()
    try:
        relative = changed.resolve().relative_to(project_root)
    except ValueError:
        return None

    suite_paths = {suite.path for suite in suites}
    changed_res = _res_path(relative)
    if changed_res in suite_paths:
        return changed_res

    stem = relative.stem
    candidate_stems = (f"test_{stem}", f"{stem}_test")
    for candidate_stem in candidate_stems:
        candidate = _res_path(relative.with_name(f"{candidate_stem}.gd"))
        if candidate in suite_paths:
            return candidate
    for candidate_stem in candidate_stems:
        for suite in suites:
            if Path(suite.path).stem == candidate_stem:
                return suite.path

    return None


@dataclass
class ChangeSelection:
    """Full change-selection policy outcome for a batch of changed paths.

    ``selected`` holds the graph/stem selected suites in discovery order.
    ``unmapped`` holds runtime paths that map to no suite (callers fall back
    to the full suite for those). ``ignored`` holds non-runtime paths that
    are intentionally dropped without forcing a run. ``global_change`` marks
    a ``project.godot``/``gd-tools.toml`` edit, which always runs everything.
    """

    selected: list[NativeSuite] = field(default_factory=list)
    unmapped: list[str] = field(default_factory=list)
    ignored: list[str] = field(default_factory=list)
    global_change: bool = False

    @property
    def run_all(self) -> bool:
        """Whether the caller must run the full suite list."""
        return self.global_change or bool(self.unmapped)

    @property
    def should_run(self) -> bool:
        """Whether anything at all should be executed for this batch."""
        return self.run_all or bool(self.selected)


def _normalize_relative(path: str) -> str:
    """Normalize a changed path to a project-relative POSIX string."""
    normalized = str(path).replace("\\", "/")
    if normalized.startswith("res://"):
        normalized = normalized[len("res://") :]
    while normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized.lstrip("/")


def classify_changed_paths(
    changed: Iterable[str],
) -> tuple[list[str], list[str], list[str]]:
    """Partition changed paths into runtime, global-config, and ignored.

    Runtime files are ``.gd``/``.tscn``/``.tres``; only the root
    ``project.godot`` and ``gd-tools.toml`` are global config (nested copies
    are ignored); everything else is ignored.

    Args:
        changed: Changed paths as project-relative POSIX strings (also
            accepting ``res://``, ``./`` and Windows-separator variants).
            Absolute paths are not supported because they cannot be mapped
            back to a project root by this helper.

    Returns:
        A ``(runtime, global_config, ignored)`` tuple of sorted, normalized
        project-relative POSIX paths.
    """
    runtime: list[str] = []
    global_config: list[str] = []
    ignored: list[str] = []
    for raw in sorted(changed):
        relative = _normalize_relative(raw)
        name = relative.rsplit("/", 1)[-1].lower()
        if name in _GLOBAL_CONFIG_NAMES and "/" not in relative:
            global_config.append(relative)
        elif name.endswith(_RUNTIME_SUFFIXES):
            runtime.append(relative)
        else:
            ignored.append(relative)
    return runtime, global_config, ignored


def _suite_paths_for_change(
    graph,
    relative: str,
    project_root: Path,
    suites: Sequence[NativeSuite],
) -> set[str]:
    """Return suite paths impacted by one runtime change.

    Combines transitive reverse dependencies from the static graph with the
    naming-stem convention (kept as fallback edges so suites reached only by
    convention still run).
    """
    node = normalize_res_path(relative, project_root)
    impacted = graph.impacted_nodes([node])
    matches = {suite.path for suite in suites if suite.path in impacted}
    stem = map_changed_file(project_root / relative, project_root, suites)
    if stem is not None:
        matches.add(stem)
    return matches


def select_for_changes(
    changed: Iterable[str],
    project_root: Path,
    suites: Sequence[NativeSuite],
    *,
    graph: DependencyGraph | None = None,
) -> ChangeSelection:
    """Resolve the full selection policy for a batch of changed paths.

    Global config edits select every suite; runtime edits select the graph
    and stem impacted suites; non-runtime edits are ignored cleanly. Runtime
    paths that map to no suite are reported as ``unmapped`` so callers can
    fall back to a full run without silently narrowing.

    Args:
        changed: Changed project-relative paths (``res://``, ``./`` and
            Windows-separator variants are also accepted).
        project_root: Root of the Godot project containing ``project.godot``.
        suites: Currently selected native suites from discovery.
        graph: Optional prebuilt dependency graph. Callers that also render
            per-file impact details pass it in so the project is scanned
            once instead of once per consumer.

    Returns:
        A :class:`ChangeSelection` describing exactly what should run.
    """
    runtime, global_config, ignored = classify_changed_paths(changed)
    if global_config:
        return ChangeSelection(
            selected=list(suites), ignored=ignored, global_change=True
        )

    if graph is None:
        graph = build_dependency_graph(project_root)
    matched_paths: set[str] = set()
    unmapped: list[str] = []
    for relative in runtime:
        matches = _suite_paths_for_change(graph, relative, project_root, suites)
        if matches:
            matched_paths.update(matches)
        else:
            unmapped.append(relative)
    selected = [suite for suite in suites if suite.path in matched_paths]
    return ChangeSelection(
        selected=selected, unmapped=unmapped, ignored=ignored
    )


def select_suites_for_changes(
    changed: Iterable[str],
    project_root: Path,
    suites: Sequence[NativeSuite],
) -> tuple[list[NativeSuite], list[str]]:
    """Partition changed files into selected suites and unmapped paths.

    Backward-compatible view of :func:`select_for_changes` for callers that
    only need the ``(selected, unmapped)`` pair. The graph now contributes
    transitive suite matches and non-runtime files are ignored (never
    reported as unmapped).

    Args:
        changed: Project-relative paths of changed files, in any order.
        project_root: Root of the Godot project containing ``project.godot``.
        suites: Currently selected native suites from discovery.

    Returns:
        A ``(selected, unmapped)`` tuple: the suites to re-run in
        discovery order, and the sorted runtime paths that mapped to
        nothing.
    """
    selection = select_for_changes(changed, project_root, suites)
    return selection.selected, selection.unmapped
