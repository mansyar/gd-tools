"""Shared file discovery module for gd-tools.

Discovers ``.gd`` files under a given path, applying exclude
patterns from the configuration. Used by both the lint runner
and the format runner, and by callers that need one discovery
pass shared across stages.
"""

import os
import posixpath

from gd_tools.config import DEFAULT_EXCLUDES


def discover_gd_files(
    path: str, excludes: list[str] | None = None
) -> list[str]:
    """Discover ``.gd`` files in ``path``, skipping excluded directories.

    Exclude entries are interpreted with hybrid matching:

    - **Bare names** (no path separator, e.g. ``addons``, ``.godot``)
      match any directory *basename* at any depth (backward compatible
      with :data:`DEFAULT_EXCLUDES`).
    - **Path prefixes** (containing ``/`` or ``\\``, e.g.
      ``scripts/autoload``) match as a path prefix relative to the
      search root — any file whose relative path starts with the
      prefix is excluded.

    Args:
        path: Root directory to search, or a single ``.gd`` file.
        excludes: Exclude entries (bare names or path prefixes).
            Defaults to :data:`DEFAULT_EXCLUDES` from ``config.py``.

    Returns:
        List of file paths (as strings) to ``.gd`` files. A single
        existing ``.gd`` file (case-insensitive extension) that does
        not match any exclude yields ``[path]``; non-``.gd`` or
        missing paths yield ``[]``.
    """
    if excludes is None:
        excludes = DEFAULT_EXCLUDES

    bare_excludes: set[str] = set()
    path_excludes: list[str] = []
    for entry in excludes:
        if "/" in entry or "\\" in entry:
            # Normalize separators to the OS-native form
            path_excludes.append(
                entry.replace("\\", os.sep).replace("/", os.sep)
            )
        else:
            bare_excludes.add(entry)

    if os.path.isfile(path):
        if not path.lower().endswith(".gd"):
            return []
        if _is_excluded_single_file(
            path, bare_excludes=bare_excludes, path_excludes=path_excludes
        ):
            return []
        return [path]

    gd_files: list[str] = []
    for root, dirs, files in os.walk(path):
        # Prune basename-excluded dirs in-place so os.walk doesn't descend
        dirs[:] = [d for d in dirs if d not in bare_excludes]
        for file in files:
            if file.lower().endswith(".gd"):
                file_path = os.path.join(root, file)
                if path_excludes:
                    rel_path = os.path.relpath(file_path, path)
                    normalized = rel_path.replace("\\", os.sep).replace(
                        "/", os.sep
                    )
                    if any(
                        normalized == prefix
                        or normalized.startswith(prefix + os.sep)
                        for prefix in path_excludes
                    ):
                        continue
                gd_files.append(file_path)
    return gd_files


def discover_gd_files_many(
    paths: list[str] | tuple[str, ...],
    excludes: list[str] | None = None,
) -> list[str]:
    """Discover ``.gd`` files across several roots, deduplicated in order.

    Args:
        paths: Root directories (or single ``.gd`` files) to search.
        excludes: Exclude entries (bare names or path prefixes).
            Defaults to :data:`DEFAULT_EXCLUDES` from ``config.py``.

    Returns:
        Deduplicated file paths in first-seen discovery order.
    """
    discovered: list[str] = []
    for path in paths:
        discovered.extend(discover_gd_files(path, excludes))
    return list(dict.fromkeys(discovered))


def _path_segments(path: str) -> list[str]:
    """Return normalized path segments (``/`` separators, no ``.``/``..``)."""
    normalized = posixpath.normpath(path.replace("\\", "/"))
    return [seg for seg in normalized.split("/") if seg not in ("", ".")]


def _is_absolute_path(path: str) -> bool:
    """Return True for POSIX- or Windows-style absolute paths."""
    normalized = path.replace("\\", "/")
    if normalized.startswith("/"):
        return True
    # Windows drive-letter path, e.g. ``C:/...``
    return (
        len(normalized) >= 3
        and normalized[0].isalpha()
        and normalized[1] == ":"
        and normalized[2] == "/"
    )


def _is_excluded_single_file(
    path: str,
    *,
    bare_excludes: set[str],
    path_excludes: list[str],
) -> bool:
    """Return True when a single file matches an exclude entry.

    Bare names match any parent directory component. Path prefixes
    match relative to the current working directory (anchored), so a
    relative ``other/scripts/generated/x.gd`` is not excluded by
    ``scripts/generated``; for absolute paths outside the cwd the
    prefix is matched as a contiguous segment sequence, since no
    search root is available to anchor against.
    """
    segments = _path_segments(path)
    dir_segments = segments[:-1] if segments else []
    if any(seg in bare_excludes for seg in dir_segments):
        return True
    if not path_excludes:
        return False

    prefix_segment_lists = [_path_segments(p) for p in path_excludes]
    try:
        cwd_relative = _path_segments(
            os.path.relpath(os.path.abspath(path), os.getcwd())
        )
    except ValueError:
        # Windows raises ValueError when path and cwd are on different drives.
        cwd_relative = []
    outside_cwd = not cwd_relative or cwd_relative[0] == ".."
    for prefix_segments in prefix_segment_lists:
        if not prefix_segments:
            continue
        if cwd_relative[: len(prefix_segments)] == prefix_segments:
            return True
        if (
            _is_absolute_path(path)
            and outside_cwd
            and _contains_segment_sequence(
                dir_segments,
                prefix_segments,
            )
        ):
            return True
    return False


def _contains_segment_sequence(
    segments: list[str], sequence: list[str]
) -> bool:
    """Return True when ``sequence`` occurs contiguously in ``segments``."""
    width = len(sequence)
    return any(
        segments[i : i + width] == sequence
        for i in range(len(segments) - width + 1)
    )
