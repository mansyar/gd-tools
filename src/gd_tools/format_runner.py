"""Format runner module for gd-tools.

Wraps ``gdformat`` (via the gdtoolkit Python API) with config-driven
excludes and clean, formatted output. Discovers ``.gd`` files,
invokes the formatter programmatically, and returns structured results.

Clean files are memoized in a per-project cache, and independent files
can be formatted concurrently with a ``ThreadPoolExecutor``.
"""

import difflib
import hashlib
import importlib.metadata
import os
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import click
from gdtoolkit.formatter import check_formatting_safety, format_code
from gdtoolkit.formatter.exceptions import (
    CommentPersistenceViolation,
    FormattingStabilityViolation,
    TreeInvariantViolation,
)
from lark.exceptions import LarkError

from gd_tools import __version__, output
from gd_tools.config import ConfigError, GdToolsConfig, find_project_root
from gd_tools.errors import FormatError
from gd_tools.file_discovery import discover_gd_files
from gd_tools.tool_cache_store import ToolCacheStore

FORMAT_CACHE_VERSION = 1
_DEFAULT_JOBS = min(8, os.cpu_count() or 1)
# gdtoolkit's parser keeps shared state: parse/format work and the safety
# validation parse are serialized, while file I/O and result aggregation
# stay concurrent.
_FORMAT_LOCK = threading.Lock()


@dataclass
class FormatResult:
    """Result of a format run.

    Attributes:
        files_checked: Total number of .gd files examined.
        files_formatted: Number of files that were reformatted
            (written with changes). Only non-zero in default mode.
        files_needing_format: Number of files whose formatted
            version differs from the original. Non-zero in --check
            and --diff modes.
        files_needing_format_paths: List of file paths that need
            formatting. Only populated in --check mode.
        files_skipped: Number of files skipped due to I/O, syntax, or
            formatting safety errors.
        diffs: List of unified diff strings for files that differ.
            Only populated in --diff mode.
    """

    files_checked: int = 0
    files_formatted: int = 0
    files_needing_format: int = 0
    files_needing_format_paths: list[str] = field(default_factory=list)
    files_skipped: int = 0
    diffs: list[str] = field(default_factory=list)


@dataclass
class _FormatOutcome:
    """Per-file result produced by a worker thread.

    Attributes:
        changed: Formatted output differs from the original source.
        diff_str: Unified diff text, populated only in --diff mode.
        verbose: Whether to echo the per-file verbose line.
        warning: Skip warning to emit, or None on success.
    """

    changed: bool = False
    diff_str: str | None = None
    verbose: bool = False
    warning: str | None = None


@lru_cache(maxsize=1)
def _tool_versions() -> tuple[str, str]:
    """Return the gd-tools and gdtoolkit versions for cache identity.

    Cached for the process so repeated file processing does not query
    distribution metadata per file. Missing gdtoolkit metadata yields a
    stable ``"unknown"`` key. Call ``_tool_versions.cache_clear()`` to
    reset the process-local cache (used by tests).
    """
    try:
        gdtoolkit_version = importlib.metadata.version("gdtoolkit")
    except importlib.metadata.PackageNotFoundError:
        gdtoolkit_version = "unknown"
    return __version__, gdtoolkit_version


def _cache_key_for(file_path: str | Path) -> str:
    """Return the cache key for an absolute file path."""
    return str(Path(file_path).resolve())


def _read_cached_clean(
    store: ToolCacheStore,
    file_path: str | Path,
    stat: os.stat_result,
    max_line_length: int,
    source_reader: Callable[[], tuple[str, str] | None] | None = None,
) -> tuple[bool, bool]:
    """Check for a trustworthy clean verdict for ``file_path``.

    ``(mtime_ns, size)`` is the fast check and needs no source read. On a
    stat mismatch the content hash is compared so a ``touch`` still hits;
    ``source_reader`` provides the precomputed ``(sha256, source)`` pair and
    avoids reading the file a second time.

    Returns ``(clean_hit, fast_hit)``. ``fast_hit`` marks a stat-only hit
    whose cache entry is already current and must not be rewritten.
    """
    data = store.get(_cache_key_for(file_path))
    if data is None:
        return False, False

    gd_version, gdtoolkit_version = _tool_versions()
    if (
        data.get("schema") != FORMAT_CACHE_VERSION
        or data.get("gd_tools_version") != gd_version
        or data.get("gdtoolkit_version") != gdtoolkit_version
        or data.get("max_line_length") != max_line_length
        or data.get("path") != str(Path(file_path).resolve())
        or data.get("clean") is not True
    ):
        return False, False

    if (
        isinstance(data.get("mtime_ns"), int)
        and isinstance(data.get("size"), int)
        and data["mtime_ns"] == stat.st_mtime_ns
        and data["size"] == stat.st_size
    ):
        return True, True

    if not isinstance(data.get("sha256"), str):
        return False, False
    if source_reader is not None:
        source = source_reader()
        if source is None:
            return False, False
        digest = source[0]
    else:
        try:
            digest = hashlib.sha256(Path(file_path).read_bytes()).hexdigest()
        except OSError:
            return False, False
    return digest == data["sha256"], False


def _write_cached_clean(
    store: ToolCacheStore,
    file_path: str | Path,
    stat: os.stat_result,
    max_line_length: int,
    content_hash: str,
) -> None:
    """Atomically record a clean verdict. Cache failures are non-fatal."""
    gd_version, gdtoolkit_version = _tool_versions()
    entry = {
        "schema": FORMAT_CACHE_VERSION,
        "gd_tools_version": gd_version,
        "gdtoolkit_version": gdtoolkit_version,
        "max_line_length": max_line_length,
        "path": _cache_key_for(file_path),
        "mtime_ns": stat.st_mtime_ns,
        "size": stat.st_size,
        "sha256": content_hash,
        "clean": True,
    }
    # Caching is an optimization; never fail formatting over it.
    store.set(_cache_key_for(file_path), entry)


def _fallback_cache_root(paths: list[str]) -> Path:
    """Choose a stable cache parent when no project root is discoverable."""
    parents = []
    for entry in paths:
        path = Path(entry).resolve()
        parents.append(str(path if path.is_dir() else path.parent))
    try:
        return Path(os.path.commonpath(parents))
    except ValueError:
        # Different drives on Windows have no common path.
        return Path.cwd()


def _format_one_file(
    file_path: str,
    max_line_length: int,
    store: ToolCacheStore | None,
    use_cache: bool,
    check: bool,
    diff: bool,
) -> _FormatOutcome:
    """Read, format, and optionally write a single file.

    Args:
        file_path: File to process.
        max_line_length: Formatter line-length setting.
        store: Cache store, or None to disable caching.
        use_cache: Whether a clean cache hit may short-circuit formatting.
        check: Report files needing formatting without writing.
        diff: Produce a unified diff without writing.

    Returns:
        _FormatOutcome describing the result for the main thread.
    """
    path = Path(file_path)
    try:
        stat = path.stat()
    except OSError as e:
        return _FormatOutcome(warning=f"Warning: Skipping {file_path}: {e}")

    # Read the source at most once and only when the stat key does not
    # settle the cache verdict: a fast hit must avoid the read entirely.
    source: tuple[str, str] | None = None
    source_error: OSError | UnicodeDecodeError | None = None

    def load_source() -> tuple[str, str] | None:
        nonlocal source, source_error
        if source is None and source_error is None:
            try:
                raw = path.read_bytes()
                # Hash raw bytes for the cache, but normalize newlines for
                # the formatter: the previous text-mode read used universal
                # newlines on Windows, where write_text stores CRLF.
                code = (
                    raw.decode("utf-8")
                    .replace("\r\n", "\n")
                    .replace("\r", "\n")
                )
                source = (hashlib.sha256(raw).hexdigest(), code)
            except (OSError, UnicodeDecodeError) as e:
                source_error = e
        return source

    clean_hit = False
    fast_hit = False
    if use_cache and store is not None:
        clean_hit, fast_hit = _read_cached_clean(
            store, file_path, stat, max_line_length, load_source
        )
    if clean_hit:
        return _FormatOutcome(verbose=True)

    loaded = load_source()
    if loaded is None:
        return _FormatOutcome(
            warning=f"Warning: Skipping {file_path}: {source_error}"
        )
    content_hash, original_code = loaded

    try:
        with _FORMAT_LOCK:
            formatted_code = format_code(
                original_code, max_line_length=max_line_length
            )
    except LarkError as e:
        return _FormatOutcome(
            verbose=True,
            warning=f"Warning: Skipping {file_path}: {e}",
        )

    if formatted_code == original_code:
        if store is not None and not fast_hit:
            # A fast hit has already current stat data; avoid rewriting.
            _write_cached_clean(
                store,
                file_path,
                stat,
                max_line_length,
                content_hash,
            )
        return _FormatOutcome(verbose=True)

    if check:
        # --check never writes, so the safety round-trip parse is not
        # needed to protect the file on disk.
        return _FormatOutcome(changed=True, verbose=True)

    def safety_warning() -> _FormatOutcome | None:
        try:
            with _FORMAT_LOCK:
                check_formatting_safety(
                    original_code,
                    formatted_code,
                    max_line_length=max_line_length,
                )
        except (
            TreeInvariantViolation,
            FormattingStabilityViolation,
            CommentPersistenceViolation,
        ) as e:
            # Never write a format gdtoolkit cannot prove safe.
            return _FormatOutcome(
                verbose=True,
                warning=f"Warning: Skipping {file_path}: {e}",
            )
        return None

    safety_failure = safety_warning()
    if safety_failure is not None:
        return safety_failure

    if diff:
        diff_str = "".join(
            difflib.unified_diff(
                original_code.splitlines(keepends=True),
                formatted_code.splitlines(keepends=True),
                fromfile=file_path,
                tofile=file_path,
            )
        )
        return _FormatOutcome(changed=True, diff_str=diff_str, verbose=True)

    try:
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(formatted_code)
    except OSError as e:
        return _FormatOutcome(
            verbose=True,
            warning=f"Warning: Skipping {file_path}: {e}",
        )
    return _FormatOutcome(changed=True, verbose=True)


def run_format(
    config: GdToolsConfig,
    paths: list[str] | None = None,
    check: bool = False,
    diff: bool = False,
    *,
    jobs: int | None = None,
    use_cache: bool = True,
    cache_dir: str | Path | None = None,
) -> FormatResult:
    """Format ``.gd`` files in ``paths`` using the gdtoolkit formatter.

    Args:
        config: Project configuration with format excludes.
        paths: Root directories to search for .gd files. Defaults to
            the resolved project root (``find_project_root()``),
            falling back to ``["."]`` outside a Godot project.
        check: If True, report files needing format without modifying.
        diff: If True, show unified diffs without modifying.
        jobs: Number of parallel workers. Defaults to up to 8.
        use_cache: Whether clean cache hits may skip formatting.
        cache_dir: Override the clean-file cache directory.

    Returns:
        FormatResult with counts and diffs.

    Raises:
        FormatError: If both check and diff are True (mutually exclusive).
        ValueError: If ``jobs`` is less than 1.
    """
    if jobs is None:
        jobs = _DEFAULT_JOBS
    if jobs < 1:
        raise ValueError("jobs must be at least 1")

    if not paths:
        try:
            paths = [str(find_project_root())]
        except ConfigError:
            paths = ["."]

    if check and diff:
        raise FormatError(
            "--check and --diff are mutually exclusive",
            exit_code=2,
        )

    if cache_dir is not None:
        cache_root = Path(cache_dir)
    else:
        try:
            root = find_project_root()
        except ConfigError:
            root = _fallback_cache_root(paths)
        cache_root = root / ".gd-tools" / "cache" / "format"

    excludes = config.format.exclude
    gd_files: list[str] = []
    for p in paths:
        gd_files.extend(discover_gd_files(p, excludes))
    gd_files = list(dict.fromkeys(gd_files))

    if not gd_files:
        return FormatResult()

    max_line_length = config.format.max_line_length
    files_formatted = 0
    files_needing_format = 0
    files_needing_format_paths: list[str] = []
    files_skipped = 0
    diffs_list: list[str] = []
    store = ToolCacheStore(cache_root)

    def format_file(file_path: str) -> _FormatOutcome:
        return _format_one_file(
            file_path,
            max_line_length,
            store,
            use_cache,
            check,
            diff,
        )

    start_time = time.perf_counter()
    try:
        if jobs == 1 or len(gd_files) <= 1:
            outcomes = [format_file(file_path) for file_path in gd_files]
        else:
            with ThreadPoolExecutor(max_workers=jobs) as executor:
                # executor.map preserves discovery order for deterministic
                # warnings, verbose output, and diffs.
                outcomes = list(executor.map(format_file, gd_files))
    finally:
        store.close()

    for file_path, outcome in zip(gd_files, outcomes):
        if outcome.verbose:
            output.print_verbose(f"Formatting: {file_path}")
        if outcome.warning:
            click.echo(outcome.warning, err=True)
            files_skipped += 1
            continue
        if not outcome.changed:
            continue
        if check:
            files_needing_format += 1
            files_needing_format_paths.append(file_path)
        elif diff:
            if outcome.diff_str is not None:
                diffs_list.append(outcome.diff_str)
        else:
            files_formatted += 1

    elapsed = time.perf_counter() - start_time
    output.print_verbose(f"Elapsed: {elapsed:.2f}s")

    return FormatResult(
        files_checked=len(gd_files) - files_skipped,
        files_formatted=files_formatted,
        files_needing_format=files_needing_format,
        files_needing_format_paths=files_needing_format_paths,
        files_skipped=files_skipped,
        diffs=diffs_list,
    )
