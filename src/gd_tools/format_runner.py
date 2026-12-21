"""Format runner module for gd-tools.

Wraps ``gdformat`` (via the gdtoolkit Python API) with config-driven
excludes and clean, formatted output. Discovers ``.gd`` files,
invokes the formatter programmatically, and returns structured results.

Clean files are memoized in a per-project cache, and independent files
can be formatted concurrently across worker processes.
"""

import difflib
import hashlib
import importlib.metadata
import os
import threading
import time
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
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
from gd_tools.file_discovery import discover_gd_files_many
from gd_tools.tool_cache_store import ToolCacheStore

FORMAT_CACHE_VERSION = 1
_DEFAULT_JOBS = min(8, os.cpu_count() or 1)
_PROCESS_POOL_MIN_FILES = 4
_PROCESS_POOL_MIN_TOTAL_BYTES = 32 * 1024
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
    """Per-file result produced by formatting work.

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
    mtime_ns: int,
    size: int,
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
        "mtime_ns": mtime_ns,
        "size": size,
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


@dataclass
class _FormatWorkItem:
    """Picklable input for one uncached file in a format worker."""

    file_path: str
    code: str
    size: int = 0


@dataclass
class _FormatPrepared:
    """Per-file paired cache state and optional work for a worker."""

    file_path: str
    outcome: _FormatOutcome | None
    write_clean_cache: bool
    mtime_ns: int = 0
    size: int = 0
    content_hash: str = ""
    item: _FormatWorkItem | None = None


def _worker_init() -> None:
    """Import gdtoolkit once per worker process before tasks run."""
    import gdtoolkit.formatter  # noqa: F401


def _create_process_executor(max_workers: int) -> ProcessPoolExecutor:
    """Create the format process pool (patched by tests to avoid spawning)."""
    return ProcessPoolExecutor(
        max_workers=max_workers,
        initializer=_worker_init,
    )


def _chunk_work(
    items: list[_FormatWorkItem], chunks: int
) -> list[list[_FormatWorkItem]]:
    """Split work items into ``chunks`` contiguous, near-even groups."""
    if not items:
        return []
    chunks = max(1, min(chunks, len(items)))
    size, remainder = divmod(len(items), chunks)
    grouped: list[list[_FormatWorkItem]] = []
    start = 0
    for index in range(chunks):
        end = start + size + (1 if index < remainder else 0)
        grouped.append(items[start:end])
        start = end
    return grouped


def _format_code_for_item(
    item: _FormatWorkItem,
    max_line_length: int,
    check: bool,
    diff: bool,
) -> _FormatOutcome:
    """Format already-loaded source and report the per-file outcome."""
    file_path = item.file_path
    original_code = item.code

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
        return _FormatOutcome(verbose=True)

    if check:
        # --check never writes, so the safety round-trip parse is not
        # needed to protect the file on disk.
        return _FormatOutcome(changed=True, verbose=True)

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


def _format_worker_chunk(
    args: tuple[int, bool, bool, list[_FormatWorkItem]],
) -> list[_FormatOutcome]:
    """Format one chunk of files inside a worker process."""
    max_line_length, check, diff, items = args
    return [
        _format_code_for_item(item, max_line_length, check, diff)
        for item in items
    ]


def _prepare_format_file(
    file_path: str,
    store: ToolCacheStore | None,
    use_cache: bool,
    max_line_length: int,
) -> _FormatPrepared:
    """Resolve a clean cache hit or read the file into a picklable item."""
    path = Path(file_path)
    try:
        stat = path.stat()
    except OSError as e:
        return _FormatPrepared(
            file_path,
            _FormatOutcome(warning=f"Warning: Skipping {file_path}: {e}"),
            False,
        )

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
    if use_cache and store is not None:
        clean_hit, _fast_hit = _read_cached_clean(
            store, file_path, stat, max_line_length, load_source
        )
    if clean_hit:
        return _FormatPrepared(
            file_path,
            _FormatOutcome(verbose=True),
            False,
        )

    loaded = load_source()
    if loaded is None:
        return _FormatPrepared(
            file_path,
            _FormatOutcome(
                warning=f"Warning: Skipping {file_path}: {source_error}"
            ),
            False,
        )
    content_hash, original_code = loaded
    return _FormatPrepared(
        file_path,
        None,
        store is not None,
        mtime_ns=stat.st_mtime_ns,
        size=stat.st_size,
        content_hash=content_hash,
        item=_FormatWorkItem(
            file_path=file_path, code=original_code, size=stat.st_size
        ),
    )


def _should_use_process_pool(
    file_count: int, total_bytes: int, jobs: int
) -> bool:
    """Return True when a batch is large enough for process workers."""
    return (
        jobs > 1
        and file_count >= _PROCESS_POOL_MIN_FILES
        and total_bytes >= _PROCESS_POOL_MIN_TOTAL_BYTES
    )


def _format_uncached(
    items: list[_FormatWorkItem],
    max_line_length: int,
    check: bool,
    diff: bool,
    jobs: int,
) -> list[_FormatOutcome]:
    """Format uncached items serially or across process chunks."""
    total_bytes = sum(item.size for item in items)
    if _should_use_process_pool(len(items), total_bytes, jobs):
        worker_count = min(jobs, len(items))
        chunks = _chunk_work(items, worker_count)
        tasks = [(max_line_length, check, diff, chunk) for chunk in chunks]
        with _create_process_executor(worker_count) as executor:
            chunk_outcomes = list(executor.map(_format_worker_chunk, tasks))
        outcomes: list[_FormatOutcome] = []
        for chunk_outcome in chunk_outcomes:
            outcomes.extend(chunk_outcome)
        return outcomes
    return [
        _format_code_for_item(item, max_line_length, check, diff)
        for item in items
    ]


def run_format(
    config: GdToolsConfig,
    paths: list[str] | None = None,
    check: bool = False,
    diff: bool = False,
    *,
    jobs: int | None = None,
    use_cache: bool = True,
    cache_dir: str | Path | None = None,
    _precomputed_files: list[str] | None = None,
) -> FormatResult:
    """Format ``.gd`` files in ``paths`` using the gdtoolkit formatter.

    Args:
        config: Project configuration with format excludes.
        paths: Root directories to search for .gd files. Defaults to
            the resolved project root (``find_project_root()``),
            falling back to ``["."]`` outside a Godot project.
        check: If True, report files needing format without modifying.
        diff: If True, show unified diffs without modifying.
        jobs: Number of parallel workers. ``1``, or a batch below the
            process-pool threshold, runs serially. Defaults to up to 8.
        use_cache: Whether clean cache hits may skip formatting.
        cache_dir: Override the clean-file cache directory.
        _precomputed_files: Internal file list shared across stages;
            skips discovery when supplied. Public callers should omit it.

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

    if _precomputed_files is not None:
        gd_files = list(dict.fromkeys(_precomputed_files))
    else:
        excludes = config.format.exclude
        gd_files = discover_gd_files_many(paths, excludes)

    if not gd_files:
        return FormatResult()

    max_line_length = config.format.max_line_length
    files_formatted = 0
    files_needing_format = 0
    files_needing_format_paths: list[str] = []
    files_skipped = 0
    diffs_list: list[str] = []
    store = ToolCacheStore(cache_root)

    start_time = time.perf_counter()
    try:
        prepared = [
            _prepare_format_file(file_path, store, use_cache, max_line_length)
            for file_path in gd_files
        ]
        work = [
            (index, entry.item)
            for index, entry in enumerate(prepared)
            if entry.item is not None
        ]
        if work:
            outcomes_by_index = _format_uncached(
                [item for _index, item in work],
                max_line_length,
                check,
                diff,
                jobs,
            )
            for (index, _item), outcome in zip(work, outcomes_by_index):
                prepared[index].outcome = outcome

        outcomes: list[_FormatOutcome] = []
        for entry in prepared:
            outcome = entry.outcome
            if outcome is None:
                raise RuntimeError(f"No format outcome for {entry.file_path}")
            if (
                entry.write_clean_cache
                and store is not None
                and not outcome.changed
                and outcome.warning is None
            ):
                _write_cached_clean(
                    store,
                    entry.file_path,
                    entry.mtime_ns,
                    entry.size,
                    max_line_length,
                    entry.content_hash,
                )
            outcomes.append(outcome)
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
