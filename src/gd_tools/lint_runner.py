"""Lint runner module for gd-tools.

Wraps ``gdlint`` (via the gdtoolkit Python API) with config-driven
excludes and clean, formatted output. Discovers ``.gd`` files,
invokes gdlint programmatically, collects issues into structured
dataclasses, and renders results as a flat line-based text format,
JSON, GitHub Actions annotations, or SARIF.
"""

import hashlib
import importlib.metadata
import json
import os
import threading
import time
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType

import yaml
from rich.console import Console
from rich.text import Text

from gdtoolkit.linter import DEFAULT_CONFIG, lint_code
from lark.exceptions import LarkError

from gd_tools import __version__, output
from gd_tools.atomic_io import atomic_write_text
from gd_tools.config import ConfigError, GdToolsConfig, find_project_root
from gd_tools.file_discovery import discover_gd_files
from gd_tools.gh_annotations import (
    escape_gh_message_data,
    escape_gh_property,
)
from gd_tools.sarif import SarifResult, format_sarif_report

_GDLINT_RC_NAMES = ("gdlintrc", ".gdlintrc")


def load_gdlint_config(
    config_path: str | None = None,
    project_root: Path | None = None,
) -> MappingProxyType:
    """Load the gdlint config that bare ``gdlint`` would honor.

    Resolution order:

    1. ``config_path`` — an explicit path, loaded directly.
    2. ``project_root`` — when known (a Godot project), the project's
       own ``gdlintrc`` / ``.gdlintrc`` is used; the search does not
       escape the project, so a stray config outside it cannot
       silently govern the project's lint run.
    3. Outside a Godot project, discovery walks up from the current
       working directory — mirroring bare gdlint's own search.
    4. gdtoolkit's ``DEFAULT_CONFIG`` when no file is found.

    Entries absent from the loaded file are filled in from
    ``DEFAULT_CONFIG``, matching gdlint's merge behavior.

    Args:
        config_path: Explicit path to a gdlint config file.
        project_root: Project directory whose gdlintrc governs the
            run, without searching above it.

    Returns:
        An immutable config mapping suitable for
        ``gdtoolkit.linter.lint_code``.
    """
    file_path: Path | None = None
    if config_path is not None:
        file_path = Path(config_path)
    elif project_root is not None:
        for name in _GDLINT_RC_NAMES:
            candidate = project_root / name
            if candidate.is_file():
                file_path = candidate
                break
    else:
        current = Path.cwd().resolve()
        while True:
            for name in _GDLINT_RC_NAMES:
                candidate = current / name
                if candidate.is_file():
                    file_path = candidate
                    break
            if file_path is not None or current == current.parent:
                break
            current = current.parent

    if file_path is None:
        return DEFAULT_CONFIG

    with open(file_path, "r", encoding="utf-8") as handle:
        # safe_load differs from bare gdlint (yaml.Loader) on YAML tags;
        # the stricter loader is intentional — configs are plain data and
        # untrusted tags should never execute.
        loaded = yaml.safe_load(handle.read())
    if not isinstance(loaded, dict):
        loaded = {}
    for key, value in DEFAULT_CONFIG.items():
        if key not in loaded:
            loaded[key] = value
    return MappingProxyType(loaded)


@dataclass
class LintIssue:
    """A single lint issue found in a GDScript file.

    Attributes:
        file: Path to the file containing the issue.
        line: Line number (1-based) where the issue occurs.
        column: Column number (1-based) where the issue occurs.
        rule: The lint rule name (e.g. ``"function-name"``).
        message: Human-readable description of the issue.
        severity: Either ``"error"`` or ``"warning"``.
    """

    file: str
    line: int
    column: int
    rule: str
    message: str
    severity: str


@dataclass
class LintResult:
    """Aggregated lint results for a project.

    Attributes:
        files_checked: Number of ``.gd`` files that were linted.
        errors: List of lint issues with severity ``"error"``.
        warnings: List of lint issues with severity ``"warning"``.
    """

    files_checked: int
    errors: list[LintIssue] = field(default_factory=list)
    warnings: list[LintIssue] = field(default_factory=list)


# --- Parallel execution and content-hash cache (FR-2 / NFR-1 / NFR-2) ---

LINT_CACHE_VERSION = 1
"""Schema version of each ``.gd-tools/cache/lint/*.json`` entry."""

_DEFAULT_JOBS = min(8, os.cpu_count() or 1)
"""Default worker count, capped to keep memory use predictable."""

_LINT_LOCK = threading.Lock()
"""gdtoolkit's Lark parser keeps shared state; serialize its calls so
parallel workers cannot corrupt each other's results."""


def _tool_versions() -> tuple[str, str]:
    """Return gd-tools and gdtoolkit versions for cache invalidation.

    The gdtoolkit version is ``"unknown"`` when distribution metadata is
    unavailable, so it remains a stable cache key.
    """
    try:
        gdtoolkit_version = importlib.metadata.version("gdtoolkit")
    except importlib.metadata.PackageNotFoundError:
        gdtoolkit_version = "unknown"
    return __version__, gdtoolkit_version


def _normalize_config_value(value: object) -> object:
    """Recursively normalize config values for stable JSON serialization.

    Sets and frozensets have no meaningful iteration order: ``str(set)``
    depends on the interpreter's hash seed, which would produce a different
    cache key on every process. Sorting their elements by ``str`` gives one
    canonical representation. Mappings and sequences are normalized too, so
    a set nested anywhere in the config is handled the same way.
    """
    if isinstance(value, (set, frozenset)):
        return sorted(
            (_normalize_config_value(item) for item in value), key=str
        )
    if isinstance(value, Mapping):
        return {
            str(key): _normalize_config_value(item)
            for key, item in sorted(
                value.items(), key=lambda pair: str(pair[0])
            )
        }
    if isinstance(value, (list, tuple)):
        return [_normalize_config_value(item) for item in value]
    return value


def _config_hash(lint_config: Mapping) -> str:
    """Return a stable sha256 of the resolved gdlint config.

    The whole config is hashed, so any gdlintrc change that affects which
    rules fire invalidates every cached entry. Set-valued entries (including
    YAML ``!!set`` values) are normalized so the hash is independent of the
    process hash seed and of insertion order.
    """
    payload = json.dumps(
        _normalize_config_value(lint_config), sort_keys=True, default=str
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _cache_path_for(cache_root: Path, file_path: str) -> Path:
    """Return the cache entry path for a discovered file."""
    key = hashlib.sha256(
        str(Path(file_path).resolve()).encode("utf-8")
    ).hexdigest()
    return cache_root / f"{key}.json"


def _issue_to_json(issue: LintIssue) -> dict[str, object]:
    """Serialize a :class:`LintIssue` for cache storage."""
    return {
        "file": issue.file,
        "line": issue.line,
        "column": issue.column,
        "rule": issue.rule,
        "message": issue.message,
        "severity": issue.severity,
    }


def _issue_from_json(data: object) -> LintIssue | None:
    """Parse a cached issue, returning ``None`` when malformed."""
    if not isinstance(data, dict):
        return None
    file_path = data.get("file")
    line = data.get("line")
    column = data.get("column")
    rule = data.get("rule")
    message = data.get("message")
    severity = data.get("severity")
    if (
        not isinstance(file_path, str)
        or not isinstance(line, int)
        or not isinstance(column, int)
        or not isinstance(rule, str)
        or not isinstance(message, str)
        or not isinstance(severity, str)
    ):
        return None
    return LintIssue(file_path, line, column, rule, message, severity)


def _read_cached_issues(
    cache_path: Path,
    file_path: str,
    stat: os.stat_result,
    config_hash: str,
    source_reader: Callable[[], tuple[str, str] | None] | None = None,
) -> tuple[list[LintIssue] | None, bool]:
    """Read a valid cache entry for ``file_path``.

    ``(mtime_ns, size)`` is the fast check: a match is trusted without
    touching the source at all. When it differs, the content hash is
    compared so a mere ``touch`` still hits the cache. ``source_reader``
    supplies the precomputed ``(sha256, decoded_source)`` pair, avoiding a
    second read of a file that the caller also needs to lint.

    Returns ``(issues, fast_hit)``: ``fast_hit`` marks a stat-only hit whose
    cache entry is already current and must not be rewritten. Every hydrated
    issue is rebound to the path of the current invocation, because the same
    file can be discovered under different path spellings.
    """
    try:
        data = json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None, False
    if not isinstance(data, dict):
        return None, False

    gd_version, gdtoolkit_version = _tool_versions()
    if (
        data.get("schema") != LINT_CACHE_VERSION
        or data.get("gd_tools_version") != gd_version
        or data.get("gdtoolkit_version") != gdtoolkit_version
        or data.get("config_hash") != config_hash
        or data.get("path") != str(Path(file_path).resolve())
    ):
        return None, False

    raw_issues = data.get("issues")
    if not isinstance(raw_issues, list):
        return None, False
    issues: list[LintIssue] = []
    for raw in raw_issues:
        issue = _issue_from_json(raw)
        if issue is None:
            return None, False
        issue.file = file_path
        issues.append(issue)

    fast_hit = (
        isinstance(data.get("mtime_ns"), int)
        and isinstance(data.get("size"), int)
        and data["mtime_ns"] == stat.st_mtime_ns
        and data["size"] == stat.st_size
    )
    if fast_hit:
        return issues, True

    if not isinstance(data.get("sha256"), str):
        return None, False
    if source_reader is not None:
        source = source_reader()
        if source is None:
            return None, False
        content_hash = source[0]
    else:
        try:
            content_hash = hashlib.sha256(
                Path(file_path).read_bytes()
            ).hexdigest()
        except OSError:
            return None, False
    if content_hash != data["sha256"]:
        return None, False
    return issues, False


def _write_cached_issues(
    cache_path: Path,
    file_path: str,
    stat: os.stat_result,
    config_hash: str,
    content_hash: str,
    issues: list[LintIssue],
) -> None:
    """Atomically cache issues for one file, failing open on write errors."""
    gd_version, gdtoolkit_version = _tool_versions()
    entry = {
        "schema": LINT_CACHE_VERSION,
        "gd_tools_version": gd_version,
        "gdtoolkit_version": gdtoolkit_version,
        "config_hash": config_hash,
        "path": str(Path(file_path).resolve()),
        "mtime_ns": stat.st_mtime_ns,
        "size": stat.st_size,
        "sha256": content_hash,
        "issues": [_issue_to_json(i) for i in issues],
    }
    try:
        atomic_write_text(
            cache_path, json.dumps(entry, indent=2, sort_keys=True)
        )
    except OSError:
        pass


@dataclass
class _FileOutcome:
    """Per-file lint result, gathered before output in discovery order."""

    issues: list[LintIssue]
    warning: str | None = None


def _lint_one_file(
    file_path: str,
    lint_config: Mapping,
    cache_root: Path | None,
    config_hash: str,
    use_cache: bool,
) -> _FileOutcome:
    """Lint one file, using and refreshing its cache entry when allowed."""
    path = Path(file_path)
    try:
        stat = path.stat()
    except OSError as e:
        return _FileOutcome([], f"Warning: Skipping {file_path}: {e}")

    # The source is read at most once and only when needed: a true fast
    # cache hit must not pay for a read, a hash or a cache rewrite.
    source: tuple[str, str] | None = None
    source_error: OSError | UnicodeDecodeError | None = None

    def load_source() -> tuple[str, str] | None:
        nonlocal source, source_error
        if source is None and source_error is None:
            try:
                raw = path.read_bytes()
                # Hash the raw bytes: text-mode reads normalize newlines on
                # Windows, which would make a ``touch`` look like a content
                # change.
                source = (hashlib.sha256(raw).hexdigest(), raw.decode("utf-8"))
            except (OSError, UnicodeDecodeError) as e:
                source_error = e
        return source

    issues: list[LintIssue] | None = None
    fast_hit = False
    if use_cache and cache_root is not None:
        issues, fast_hit = _read_cached_issues(
            _cache_path_for(cache_root, file_path),
            file_path,
            stat,
            config_hash,
            load_source,
        )

    if issues is None:
        loaded = load_source()
        if loaded is None:
            return _FileOutcome(
                [], f"Warning: Skipping {file_path}: {source_error}"
            )
        code = loaded[1]
        try:
            with _LINT_LOCK:
                problems = lint_code(code, lint_config)
        except LarkError as e:
            issues = [
                LintIssue(
                    file=file_path,
                    line=getattr(e, "line", 0),
                    column=getattr(e, "column", 0),
                    rule="SYNTAX_ERROR",
                    message=str(e),
                    severity="error",
                )
            ]
        else:
            issues = [
                LintIssue(
                    file=file_path,
                    line=problem.line,
                    column=problem.column,
                    rule=problem.name,
                    message=problem.description,
                    severity="error",
                )
                for problem in problems
            ]

    if cache_root is not None and not fast_hit:
        # A true fast hit already wrote the current stat data; rewriting it
        # would only add I/O and race windows to the warm path. Touch hits
        # still refresh their entry because the stat data has changed.
        loaded = load_source()
        _write_cached_issues(
            _cache_path_for(cache_root, file_path),
            file_path,
            stat,
            config_hash,
            loaded[0] if loaded is not None else "",
            issues,
        )
    return _FileOutcome(issues)


def _fallback_cache_root(paths: list[str]) -> Path:
    """Derive a cache root when no Godot project root can be found."""
    candidates = []
    for entry in paths:
        path = Path(entry)
        candidates.append(str(path if path.is_dir() else path.parent))
    if candidates:
        try:
            return Path(os.path.commonpath(candidates))
        except ValueError:
            pass
    return Path.cwd()


def run_lint(
    config: GdToolsConfig,
    paths: list[str] | None = None,
    report_format: str = "text",
    lint_config: Mapping | None = None,
    lint_config_path: str | None = None,
    *,
    jobs: int | None = None,
    use_cache: bool = True,
    cache_dir: str | Path | None = None,
) -> LintResult:
    """Run gdlint on ``paths``, respecting config excludes.

    Discovers ``.gd`` files via :func:`discover_gd_files`, reads each
    file, and invokes ``gdtoolkit.linter.lint_code`` to check for
    issues.  All gdlint problems are treated as errors (gdlint does
    not distinguish severities).

    The gdlint rule config is resolved from ``lint_config_path`` when
    given, else from ``lint_config`` when given, else from the
    project's ``gdlintrc`` (discovered like bare gdlint does), so
    ``disable:`` lists and rule settings behave the same as running
    ``gdlint`` directly.

    Args:
        config: Project configuration with lint excludes.
        paths: Root directories to lint. Defaults to the resolved
            project root (``find_project_root()``), falling back to
            ``["."]`` outside a Godot project.
        report_format: Output format hint (unused here; formatting
            is handled by :func:`format_lint_text` /
            :func:`format_lint_json`).
        lint_config: Pre-loaded gdlint config mapping for
            ``lint_code``. Takes precedence over discovery but not
            over ``lint_config_path``.
        lint_config_path: Explicit path to a gdlint config file.
            Takes precedence over every other source.
        jobs: Number of parallel workers. ``1`` (or a single file)
            runs serially. Defaults to ``min(8, os.cpu_count())``.
            Must be at least 1.
        use_cache: When true (the default), reuse valid per-file cache
            entries. Writes still refresh entries so later runs can hit.
        cache_dir: Explicit lint cache root. Defaults to
            ``.gd-tools/cache/lint`` under the project root, falling back
            to a common ancestor of the lint paths, then the cwd.

    Returns:
        :class:`LintResult` with file count and issue lists.

    Raises:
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

    if lint_config_path is not None:
        lint_config = load_gdlint_config(config_path=lint_config_path)
    elif lint_config is None:
        project_root: Path | None
        try:
            project_root = find_project_root()
        except ConfigError:
            project_root = None
        lint_config = load_gdlint_config(project_root=project_root)

    excludes = config.lint.exclude
    gd_files: list[str] = []
    for p in paths:
        gd_files.extend(discover_gd_files(p, excludes))
    gd_files = list(dict.fromkeys(gd_files))

    if cache_dir is not None:
        cache_root: Path | None = Path(cache_dir)
    else:
        try:
            cache_root = find_project_root() / ".gd-tools" / "cache" / "lint"
        except ConfigError:
            cache_root = (
                _fallback_cache_root(paths) / ".gd-tools" / "cache" / "lint"
            )

    config_hash = _config_hash(lint_config)
    console = Console(stderr=True, soft_wrap=True)
    start_time = time.perf_counter()

    def lint_file(file_path: str) -> _FileOutcome:
        return _lint_one_file(
            file_path, lint_config, cache_root, config_hash, use_cache
        )

    if jobs == 1 or len(gd_files) <= 1:
        outcomes = [lint_file(file_path) for file_path in gd_files]
    else:
        with ThreadPoolExecutor(max_workers=jobs) as executor:
            # executor.map preserves discovery order regardless of which
            # worker finishes first.
            outcomes = list(executor.map(lint_file, gd_files))

    errors: list[LintIssue] = []
    files_skipped = 0
    for file_path, outcome in zip(gd_files, outcomes):
        if outcome.warning is not None:
            console.print(Text(outcome.warning, style="yellow"))
            files_skipped += 1
            continue
        output.print_verbose(f"Linting: {file_path}")
        errors.extend(outcome.issues)

    elapsed = time.perf_counter() - start_time
    output.print_verbose(f"Elapsed: {elapsed:.2f}s")

    return LintResult(
        files_checked=len(gd_files) - files_skipped,
        errors=errors,
        warnings=[],
    )


def format_lint_text(result: LintResult) -> None:
    """Format and print lint results as flat line-based text.

    Each issue is rendered as ``file:line:col: rule: message  [SEVERITY]``,
    matching the convention used by ESLint, ruff, flake8, and other
    linters.  Issues are sorted by file path, then line, then column.
    Error severity tags are styled red, warning tags yellow.  The
    summary line is rendered via the shared :func:`print_summary`
    helper (red for errors, yellow for warnings only).  The clean
    state uses :func:`print_success` (green ``[OK]`` marker).

    Output is printed directly to the shared console — this function
    does not return a string.

    Args:
        result: Lint results to format and print.
    """
    if result.files_checked == 0:
        output.print_info("No GDScript files found.")
        return

    if not result.errors and not result.warnings:
        output.print_success("No lint issues found.")
        return

    all_issues = result.errors + result.warnings
    all_issues.sort(key=lambda i: (i.file, i.line, i.column))

    for issue in all_issues:
        if issue.severity == "error":
            color = "red"
            severity_tag = "ERROR"
        else:
            color = "yellow"
            severity_tag = "WARN"
        output.console.print(
            Text.assemble(
                f"{issue.file}:{issue.line}:{issue.column}: "
                f"{issue.rule}: {issue.message}  ",
                (f"[{severity_tag}]", color),
            )
        )

    output.console.print()  # blank line before summary

    counts = f"{len(result.errors)} errors, {len(result.warnings)} warnings"
    if result.errors:
        status = "fail"
    else:
        status = "warning"
    output.print_summary(status, counts, result.files_checked)


def format_lint_json(result: LintResult) -> str:
    """Format lint results as a JSON string.

    Serializes the :class:`LintResult` to a JSON object with
    ``files_checked``, ``errors``, and ``warnings`` keys.  Each
    issue is a dict with ``file``, ``line``, ``column``, ``rule``,
    ``message``, and ``severity`` fields.  Empty lists are ``[]``,
    not ``null``.

    Args:
        result: Lint results to format.

    Returns:
        Valid JSON string.
    """
    data = {
        "files_checked": result.files_checked,
        "errors": [
            {
                "file": issue.file,
                "line": issue.line,
                "column": issue.column,
                "rule": issue.rule,
                "message": issue.message,
                "severity": issue.severity,
            }
            for issue in result.errors
        ],
        "warnings": [
            {
                "file": issue.file,
                "line": issue.line,
                "column": issue.column,
                "rule": issue.rule,
                "message": issue.message,
                "severity": issue.severity,
            }
            for issue in result.warnings
        ],
    }
    return json.dumps(data, indent=2)


def format_lint_sarif(result: LintResult) -> str:
    """Format lint results as a SARIF 2.1.0 JSON string.

    Delegates to :func:`gd_tools.sarif.format_sarif_report` so the
    document shape (``$schema``, ``version``, ``runs[0].tool.driver``,
    ``runs[0].results``) matches every other gd-tools SARIF producer.
    Each lint issue becomes one result: ``rule`` -> ``ruleId``,
    ``severity`` -> SARIF ``level``, and ``file``/``line``/``column``
    -> the result location (with ``res://`` stripped and POSIX
    separators). Issues are sorted by file, line, then column, like
    the GitHub Actions format. A clean result yields ``results: []``.

    Args:
        result: Lint results to format.

    Returns:
        Valid SARIF 2.1.0 JSON string.
    """
    issues = sorted(
        result.errors + result.warnings,
        key=lambda i: (i.file, i.line, i.column),
    )
    sarif_results = [
        SarifResult(
            rule_id=issue.rule,
            message=issue.message,
            level=issue.severity,
            uri=issue.file,
            line=issue.line,
            column=issue.column,
        )
        for issue in issues
    ]
    return json.dumps(format_sarif_report(sarif_results), indent=2)


def format_lint_github_actions(result: LintResult) -> str:
    """Format lint results as GitHub Actions workflow log commands.

    Each issue renders as an annotation command per the official
    "Workflow commands for GitHub Actions" spec::

        ::error file=<path>,line=<line>,col=<col>,title=<rule>::<message>

    Errors use ``::error`` and warnings use ``::warning``.  Property
    values (``file``, ``title``) escape ``%``, CR, LF, ``,` and ``:``;
    message data escapes ``%``, CR, LF.  File paths use POSIX
    separators so annotations work across platforms.  Issues are
    sorted by file path, then line, then column.  No issues produce
    an empty string (no annotations, no noise).

    Args:
        result: Lint results to format.

    Returns:
        Workflow log commands, one per line, or an empty string.
    """
    issues = result.errors + result.warnings
    if not issues:
        return ""
    issues.sort(key=lambda i: (i.file, i.line, i.column))
    lines = []
    for issue in issues:
        command = "error" if issue.severity == "error" else "warning"
        path = issue.file.replace("\\", "/")
        lines.append(
            f"::{command} "
            f"file={escape_gh_property(path)},"
            f"line={issue.line},"
            f"col={issue.column},"
            f"title={escape_gh_property(issue.rule)}"
            f"::{escape_gh_message_data(issue.message)}"
        )
    return "\n".join(lines) + "\n"
