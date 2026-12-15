"""Watched-scope resolution and file-event classification for watch mode."""

from __future__ import annotations

import os
from enum import Enum, auto
from pathlib import Path

# Standard watch excludes. Unlike the project-wide DEFAULT_EXCLUDES (which
# prunes the whole ``addons`` tree), watch mode only skips the gd-tools
# deployed addons so user addon code stays watchable. The tool-state
# directory also covers the artifact index (``.gd-tools/artifacts/``).
WATCH_EXCLUDES: list[str] = [
    ".godot",
    ".gd-tools",
    ".git",
    "addons/gd-tools-coverage",
    "addons/gd-tools-test",
]

_WATCHED_SUFFIXES = (".gd", ".tscn", ".tres")
_PROJECT_CONFIG = "project.godot"


class WatchAction(Enum):
    """Action the watch loop takes for a file-system event."""

    RUN = auto()
    IGNORE = auto()


def _path_excludes() -> list[str]:
    """Return ``WATCH_EXCLUDES`` entries that are normalized path prefixes."""
    return [
        entry.replace("\\", "/").strip("/")
        for entry in WATCH_EXCLUDES
        if "/" in entry or "\\" in entry
    ]


def _in_excluded_dir(relative_dir: str, parts: list[str]) -> bool:
    """Return whether a relative path lies inside a standard watch exclude."""
    for prefix in _path_excludes():
        if relative_dir == prefix or relative_dir.startswith(prefix + "/"):
            return True
    for entry in WATCH_EXCLUDES:
        if "/" not in entry and "\\" not in entry and entry in parts:
            return True
    return False


def is_watched_path(relative_posix_path: str) -> bool:
    """Return whether a project-relative path is inside the watch scope.

    Scripts (``.gd``), scenes (``.tscn``), resources (``.tres``), and the
    root ``project.godot`` config are watched; everything else is out of
    scope. Standard watch excludes are honored for both bare directory names
    and path prefixes.

    Args:
        relative_posix_path: Path relative to the project root, using ``/``
            separators.

    Returns:
        True when the path is a watched project file outside all excludes.
    """
    normalized = relative_posix_path.replace("\\", "/")
    lower = normalized.lower()
    is_source = lower.endswith(_WATCHED_SUFFIXES)
    is_config = lower == _PROJECT_CONFIG or lower.endswith(
        "/" + _PROJECT_CONFIG
    )
    if not (is_source or is_config):
        return False
    parts = normalized.split("/")
    joined = "/".join(parts[:-1]) if len(parts) > 1 else ""
    return not _in_excluded_dir(joined, parts)


def resolve_watched_files(project_root: Path) -> list[str]:
    """Return the project-relative files that make up the watch scope.

    Includes ``.gd``, ``.tscn``, and ``.tres`` files plus the root
    ``project.godot`` config, scanned with the standard watch excludes.
    Called (re-)each time the watch loop needs a current snapshot, so files
    created after the initial scan are picked up automatically.

    Args:
        project_root: Root directory of the Godot project.

    Returns:
        Sorted POSIX paths relative to ``project_root`` (as strings).
    """
    root = Path(project_root)
    if not root.is_dir():
        return []
    bare_excludes = {
        entry
        for entry in WATCH_EXCLUDES
        if "/" not in entry and "\\" not in entry
    }
    path_excludes = _path_excludes()
    files: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [name for name in dirnames if name not in bare_excludes]
        relative_dir = os.path.relpath(dirpath, root).replace(os.sep, "/")
        if relative_dir == ".":
            relative_dir = ""
        excluded = False
        for prefix in path_excludes:
            if relative_dir == prefix or relative_dir.startswith(prefix + "/"):
                excluded = True
                break
        if excluded:
            dirnames[:] = []
            continue
        for filename in filenames:
            lower = filename.lower()
            if lower == _PROJECT_CONFIG and not relative_dir:
                files.append(filename)
                continue
            if not lower.endswith(_WATCHED_SUFFIXES):
                continue
            files.append(
                f"{relative_dir}/{filename}" if relative_dir else filename
            )
    return sorted(files)


def classify_event(event_type: str) -> WatchAction:
    """Classify a file-system event into the action the watch loop takes.

    ``modified``, ``created``, and ``moved`` (atomic editor saves) trigger a
    run; ``deleted`` and unknown events are ignored.

    Args:
        event_type: Raw event kind reported by the observer layer.

    Returns:
        :attr:`WatchAction.RUN` for run-triggering events, otherwise
        :attr:`WatchAction.IGNORE`.
    """
    if event_type in ("modified", "created", "moved"):
        return WatchAction.RUN
    return WatchAction.IGNORE
