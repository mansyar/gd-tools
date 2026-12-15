"""Static dependency graph for Godot scripts, scenes, and resources.

The graph is built purely from file contents — no Godot binary is launched —
so it can be refreshed quickly while a user edits a project. Every node is a
canonical ``res://`` path (see :func:`normalize_res_path`), which lets the
same queries serve ``--changed`` file lists, watch events, and paths that no
longer exist on disk.
"""

from __future__ import annotations

import os
import posixpath
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from gd_tools.native_test.protocol import NativeSuite
from gd_tools.watch.scope import WATCH_EXCLUDES

_PROJECT_CONFIG = "project.godot"

_PRELOAD_RE = re.compile(r"\bpreload\s*\(\s*([\"'])(.*?)\1\s*\)")
_LOAD_RE = re.compile(r"\bload\s*\(\s*([\"'])(.*?)\1\s*\)")
_EXTENDS_PATH_RE = re.compile(r"\bextends\s+([\"'])(.*?)\1")
_EXT_RESOURCE_RE = re.compile(r"\[ext_resource\b(.*?)\]", re.DOTALL)
_EXT_PATH_RE = re.compile(r"\bpath\s*=\s*([\"'])((?:\\.|[^\\\"'])*)\1")
_CLASS_NAME_RE = re.compile(r"\bclass_name\s+([A-Za-z_]\w*)")
_IDENT_RE = re.compile(r"\b[A-Za-z_]\w*\b")
_AUTOLOAD_ENTRY_RE = re.compile(
    r"^\s*([A-Za-z_]\w*)\s*=\s*\"\*?\s*(res://[^\"]+)\""
)


def _clean(tail: str) -> str:
    """Collapse ``.``/``..`` and separators into a canonical relative path.

    Args:
        tail: A path fragment using either separator style.

    Returns:
        A forward-slash path with no empty, ``.``, or ``..`` segments.
    """
    parts: list[str] = []
    for part in tail.replace("\\", "/").split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            if parts:
                parts.pop()
            continue
        parts.append(part)
    return "/".join(parts)


def _is_absolute(posix_path: str) -> bool:
    """Return True for POSIX or Windows-drive absolute paths in text form.

    Args:
        posix_path: A path already normalized to ``/`` separators.

    Returns:
        True when the path is rooted or begins with a drive letter.
    """
    if posix_path.startswith("/"):
        return True
    return (
        len(posix_path) >= 3
        and posix_path[0].isalpha()
        and posix_path[1] == ":"
        and posix_path[2] == "/"
    )


def _relative_to(path: str, root: str) -> str | None:
    """Return ``path`` relative to ``root`` as text, or None if outside.

    Args:
        path: Normalized absolute path.
        root: Normalized absolute root directory.

    Returns:
        The relative path, or None when ``path`` is not under ``root``.
    """
    root = root.rstrip("/") or "/"
    if path == root:
        return ""
    if path.startswith(root + "/"):
        return path[len(root) + 1 :]
    return None


def _strip_drive(posix_path: str) -> str:
    """Remove a leading Windows drive letter or POSIX root separator.

    Args:
        posix_path: Normalized absolute path.

    Returns:
        The path without its drive/root prefix.
    """
    if len(posix_path) >= 2 and posix_path[1] == ":":
        return posix_path[2:].lstrip("/")
    return posix_path.lstrip("/")


def normalize_res_path(
    path: str | Path, project_root: Path | None = None
) -> str:
    """Normalize a path into a canonical ``res://`` node id.

    Accepts ``res://`` ids, project-relative paths (POSIX or Windows
    separators), and absolute paths (POSIX or Windows drive letters).
    Absolute paths are mapped relative to ``project_root`` when supplied.
    Real paths are used when a file exists so symlinks canonicalize, but
    missing/deleted files still normalize from their path text alone.

    Args:
        path: Path or ``res://`` id to normalize.
        project_root: Optional project root used to map absolute paths.

    Returns:
        Canonical ``res://`` node id.
    """
    raw = str(path).replace("\\", "/")
    if raw.startswith("res://"):
        return "res://" + _clean(raw[len("res://") :])
    if not _is_absolute(raw):
        return "res://" + _clean(raw)

    candidates = [raw]
    try:
        source = Path(str(path))
        if source.exists():
            candidates.insert(0, source.resolve().as_posix())
    except (OSError, ValueError):
        pass

    if project_root is not None:
        root_raw = str(project_root).replace("\\", "/")
        roots = [root_raw.rstrip("/") or "/"]
        try:
            root_path = Path(str(project_root))
            if root_path.exists():
                roots.insert(
                    0, root_path.resolve().as_posix().rstrip("/") or "/"
                )
        except (OSError, ValueError):
            pass
        for candidate in candidates:
            for root in roots:
                relative = _relative_to(candidate, root)
                if relative is not None:
                    return "res://" + _clean(relative)

    return "res://" + _clean(_strip_drive(candidates[0]))


def _unescape(value: str) -> str:
    """Decode the small escape set Godot uses inside quoted paths.

    Args:
        value: Raw quoted value.

    Returns:
        Value with backslash escapes collapsed to their literal chars.
    """
    return re.sub(r"\\(.)", r"\1", value)


def _strip_comments(text: str) -> str:
    """Remove ``#`` comments while respecting quoted strings.

    Args:
        text: Raw source text.

    Returns:
        Text with line comments removed; string contents preserved.
    """
    lines: list[str] = []
    for line in text.splitlines():
        quote: str | None = None
        index = 0
        kept: list[str] = []
        while index < len(line):
            char = line[index]
            if quote is not None:
                kept.append(char)
                if char == "\\" and index + 1 < len(line):
                    kept.append(line[index + 1])
                    index += 2
                    continue
                if char == quote:
                    quote = None
            elif char in ('"', "'"):
                quote = char
                kept.append(char)
            elif char == "#":
                break
            else:
                kept.append(char)
            index += 1
        lines.append("".join(kept))
    return "\n".join(lines)


def _blank_strings(text: str) -> str:
    """Blank quoted string contents so only real identifiers remain.

    Args:
        text: Comment-free source text.

    Returns:
        Text where string contents become spaces and quotes are kept.
    """
    out: list[str] = []
    quote: str | None = None
    escaped = False
    for char in text:
        if escaped:
            out.append(" ")
            escaped = False
        elif quote is not None:
            if char == "\\":
                out.append(" ")
                escaped = True
            elif char == quote:
                out.append(char)
                quote = None
            else:
                out.append(" ")
        elif char in ('"', "'"):
            quote = char
            out.append(char)
        else:
            out.append(char)
    return "".join(out)


def _res_id(value: str) -> str:
    """Return the canonical res id for a captured path value.

    Args:
        value: A ``res://`` id or a project-relative path.

    Returns:
        Canonical ``res://`` id.
    """
    if value.startswith("res://"):
        return "res://" + _clean(value[len("res://") :])
    normalized = value.replace("\\", "/")
    if _is_absolute(normalized):
        return normalize_res_path(value)
    return "res://" + _clean(value)


@dataclass
class _ParsedFile:
    """Cached static facts about one scanned project file."""

    node: str
    kind: str
    res_deps: set[str] = field(default_factory=set)
    defined_class: str | None = None
    identifiers: set[str] = field(default_factory=set)
    autoloads: dict[str, str] = field(default_factory=dict)


def _parse_gd(node: str, text: str) -> _ParsedFile:
    """Extract static dependencies from one GDScript file.

    Args:
        node: Canonical ``res://`` id of the script.
        text: Raw file contents.

    Returns:
        Cached facts for the script; malformed content is tolerated.
    """
    code = _strip_comments(text)
    base = posixpath.dirname(node[len("res://") :])
    deps: set[str] = set()
    for pattern in (_PRELOAD_RE, _LOAD_RE, _EXTENDS_PATH_RE):
        for match in pattern.finditer(code):
            value = _unescape(match.group(2))
            if not value:
                continue
            if value.startswith("res://"):
                deps.add(_res_id(value))
            elif not _is_absolute(value.replace("\\", "/")):
                deps.add(_res_id(posixpath.join(base, value)))

    identifiers_code = _blank_strings(code)
    class_match = _CLASS_NAME_RE.search(identifiers_code)
    defined = class_match.group(1) if class_match else None
    return _ParsedFile(
        node=node,
        kind="gd",
        res_deps=deps,
        defined_class=defined,
        identifiers=set(_IDENT_RE.findall(identifiers_code)),
    )


def _parse_ext_resources(text: str) -> set[str]:
    """Extract external resource paths from a scene/resource file.

    Args:
        text: Raw ``.tscn``/``.tres`` contents.

    Returns:
        Canonical res ids of referenced external resources.
    """
    deps: set[str] = set()
    for block in _EXT_RESOURCE_RE.finditer(text):
        match = _EXT_PATH_RE.search(block.group(1))
        if match is None:
            continue
        value = _unescape(match.group(2))
        if value.startswith("res://"):
            deps.add(_res_id(value))
    return deps


def _parse_autoloads(text: str) -> dict[str, str]:
    """Map autoload singleton names to their target scripts.

    Args:
        text: Raw ``project.godot`` contents.

    Returns:
        Mapping of autoload name to canonical script res id.
    """
    result: dict[str, str] = {}
    in_autoload = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("["):
            in_autoload = stripped.lower().startswith("[autoload]")
            continue
        if not in_autoload:
            continue
        match = _AUTOLOAD_ENTRY_RE.match(line)
        if match is not None:
            result[match.group(1)] = _res_id(match.group(2).strip())
    return result


def _parse_file(path: Path, node: str) -> _ParsedFile | None:
    """Parse one scanned file into cached static facts.

    Args:
        path: Absolute path of the file.
        node: Canonical ``res://`` id of the file.

    Returns:
        Parsed facts, or None for an unreadable/unsupported file.
    """
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    name = node.rsplit("/", 1)[-1].lower()
    if name == _PROJECT_CONFIG:
        return _ParsedFile(
            node=node, kind="project", autoloads=_parse_autoloads(text)
        )
    if name.endswith(".gd"):
        return _parse_gd(node, text)
    if name.endswith((".tscn", ".tres")):
        return _ParsedFile(
            node=node, kind="scene", res_deps=_parse_ext_resources(text)
        )
    return None


class DependencyGraph:
    """Directed graph of static dependencies between project files.

    Forward edges point from a file to files it depends on; reverse edges
    are maintained for transitive impact queries. Both traversals track
    visited nodes, so cycles terminate cleanly.
    """

    def __init__(self, project_root: Path) -> None:
        """Create an empty graph rooted at ``project_root``.

        Args:
            project_root: Root directory of the Godot project.
        """
        self.project_root = Path(project_root)
        self._parsed: dict[str, _ParsedFile] = {}
        self._autoload_defs: dict[str, str] = {}
        self.class_names: dict[str, str] = {}
        self.autoloads: dict[str, str] = {}
        self.edges: dict[str, set[str]] = {}
        self.reverse: dict[str, set[str]] = {}

    @property
    def nodes(self) -> set[str]:
        """Return canonical res ids of all scanned project files."""
        return set(self._parsed)

    def _recompute(self) -> None:
        """Rebuild class/autoload maps, forward edges, and reverse index."""
        ordered = sorted(self._parsed)
        self.class_names = {
            parsed.defined_class: node
            for node in ordered
            if (parsed := self._parsed[node]).defined_class
        }
        self._autoload_defs = {}
        for node in ordered:
            parsed = self._parsed[node]
            if parsed.kind == "project":
                self._autoload_defs.update(parsed.autoloads)
        self.autoloads = dict(self._autoload_defs)

        edges: dict[str, set[str]] = {node: set() for node in ordered}
        for node in ordered:
            parsed = self._parsed[node]
            deps = set(parsed.res_deps)
            if parsed.kind == "gd":
                for name, target in self.class_names.items():
                    if name in parsed.identifiers and target != node:
                        deps.add(target)
                for name, target in self.autoloads.items():
                    if name in parsed.identifiers and target != node:
                        deps.add(target)
            edges[node] = deps

        reverse: dict[str, set[str]] = {node: set() for node in ordered}
        for source, targets in edges.items():
            for target in targets:
                reverse.setdefault(target, set()).add(source)
        self.edges = edges
        self.reverse = reverse

    @staticmethod
    def _traverse(node: str, adjacency: dict[str, set[str]]) -> set[str]:
        """Walk an adjacency map from ``node`` without revisiting nodes.

        Args:
            node: Starting node id.
            adjacency: Forward or reverse adjacency map.

        Returns:
            Reachable nodes, excluding ``node`` itself.
        """
        seen: set[str] = set()
        stack = list(adjacency.get(node, set()))
        while stack:
            current = stack.pop()
            if current == node or current in seen:
                continue
            seen.add(current)
            stack.extend(adjacency.get(current, set()))
        return seen

    def forward_dependencies(self, node: str) -> set[str]:
        """Return all transitive dependencies of ``node`` (cycle-safe).

        Args:
            node: Canonical ``res://`` id of the starting file.

        Returns:
            Dependency node ids, excluding ``node`` itself.
        """
        return self._traverse(node, self.edges)

    def reverse_dependents(self, node: str) -> set[str]:
        """Return all transitive dependents of ``node`` (cycle-safe).

        Args:
            node: Canonical ``res://`` id of the starting file.

        Returns:
            Dependent node ids, excluding ``node`` itself.
        """
        return self._traverse(node, self.reverse)

    def impacted_nodes(self, changed_paths: Iterable[str | Path]) -> set[str]:
        """Return nodes affected by a batch of changed paths.

        Each path is normalized to a res id; the id itself is always
        included (so deleted files and naming-stem fallbacks still work)
        along with every transitive dependent.

        Args:
            changed_paths: Changed file paths or ``res://`` ids.

        Returns:
            Set of impacted node ids.
        """
        impacted: set[str] = set()
        for raw in changed_paths:
            node = normalize_res_path(raw, self.project_root)
            impacted.add(node)
            impacted.update(self.reverse_dependents(node))
        return impacted

    def affected_suites(
        self,
        changed_paths: Iterable[str | Path],
        suites: Sequence[NativeSuite],
    ) -> list[NativeSuite]:
        """Return selected suites whose own file is impacted.

        Args:
            changed_paths: Changed file paths or ``res://`` ids.
            suites: Currently selected native suites, in discovery order.

        Returns:
            Impacted suites in discovery order.
        """
        impacted = self.impacted_nodes(changed_paths)
        return [suite for suite in suites if suite.path in impacted]

    def refresh(self, changed_paths: Iterable[str | Path]) -> None:
        """Re-parse changed files and rebuild indexes in place.

        Args:
            changed_paths: Paths of files added, edited, or removed.
        """
        for raw in changed_paths:
            node = normalize_res_path(raw, self.project_root)
            path = self._node_to_path(node)
            if path is not None and path.is_file():
                parsed = _parse_file(path, node)
                if parsed is not None:
                    self._parsed[node] = parsed
                    continue
            self._parsed.pop(node, None)
        self._recompute()

    def _node_to_path(self, node: str) -> Path | None:
        """Map a canonical res id back to an absolute path.

        Args:
            node: Canonical ``res://`` id.

        Returns:
            Absolute path, or None for a non-res id.
        """
        if not node.startswith("res://"):
            return None
        return self.project_root / node[len("res://") :]


def _excluded_prefix(relative_dir: str, prefixes: list[str]) -> bool:
    """Return whether a relative directory matches an exclude prefix.

    Args:
        relative_dir: Directory relative to the project root.
        prefixes: Normalized path-prefix excludes.

    Returns:
        True when the directory is inside an excluded prefix.
    """
    for prefix in prefixes:
        if relative_dir == prefix or relative_dir.startswith(prefix + "/"):
            return True
    return False


def build_dependency_graph(project_root: Path) -> DependencyGraph:
    """Build a dependency graph by statically scanning ``project_root``.

    Scanning uses the watch-mode excludes (aligned with
    :data:`gd_tools.watch.scope.WATCH_EXCLUDES`) and never launches Godot.
    Malformed or unreadable files are skipped without raising.

    Args:
        project_root: Root directory of the Godot project.

    Returns:
        A populated :class:`DependencyGraph`.
    """
    graph = DependencyGraph(project_root)
    root = Path(project_root)
    if not root.is_dir():
        return graph

    bare_excludes = {
        entry
        for entry in WATCH_EXCLUDES
        if "/" not in entry and "\\" not in entry
    }
    path_excludes = [
        entry.replace("\\", "/").strip("/")
        for entry in WATCH_EXCLUDES
        if "/" in entry or "\\" in entry
    ]

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [name for name in dirnames if name not in bare_excludes]
        relative_dir = os.path.relpath(dirpath, root).replace(os.sep, "/")
        if relative_dir == ".":
            relative_dir = ""
        if _excluded_prefix(relative_dir, path_excludes):
            dirnames[:] = []
            continue
        for filename in filenames:
            lower = filename.lower()
            is_source = lower.endswith(".gd")
            is_scene = lower.endswith((".tscn", ".tres"))
            is_config = lower == _PROJECT_CONFIG and relative_dir == ""
            if not (is_source or is_scene or is_config):
                continue
            relative = (
                f"{relative_dir}/{filename}" if relative_dir else filename
            )
            node = "res://" + _clean(relative)
            parsed = _parse_file(Path(dirpath) / filename, node)
            if parsed is not None:
                graph._parsed[node] = parsed

    graph._recompute()
    return graph
