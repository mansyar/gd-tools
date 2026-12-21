"""Unit tests for the format runner module.

Covers FormatResult dataclass, run_format function with all modes
(default, --check, --diff), mutual exclusion, syntax error handling,
and no-files-found edge case.
"""

import hashlib
import importlib.metadata
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from gdtoolkit.formatter.exceptions import (
    CommentPersistenceViolation,
    FormattingStabilityViolation,
    TreeInvariantViolation,
)

from gd_tools.config import GdToolsConfig
from gd_tools.errors import FormatError
from gd_tools.format_runner import FormatResult, run_format
from gd_tools.tool_cache_store import DB_FILENAME, SCHEMA_VERSION

pytestmark = pytest.mark.unit

# --- FormatResult dataclass ---


def test_format_result_defaults():
    """Test FormatResult instantiation with default values."""
    result = FormatResult()
    assert result.files_checked == 0
    assert result.files_formatted == 0
    assert result.files_needing_format == 0
    assert result.files_needing_format_paths == []
    assert result.diffs == []


def test_format_result_all_fields():
    """Test FormatResult with all fields populated."""
    result = FormatResult(
        files_checked=10,
        files_formatted=7,
        files_needing_format=3,
        files_needing_format_paths=["a.gd", "b.gd", "c.gd"],
        diffs=["diff1", "diff2"],
    )
    assert result.files_checked == 10
    assert result.files_formatted == 7
    assert result.files_needing_format == 3
    assert result.files_needing_format_paths == ["a.gd", "b.gd", "c.gd"]
    assert result.diffs == ["diff1", "diff2"]


# --- run_format default mode (format in place) ---


def test_run_format_formats_unformatted_file(tmp_path):
    """Test run_format formats an unformatted .gd file in place."""
    # Unformatted: missing blank lines, wrong indentation
    (tmp_path / "player.gd").write_text(
        "extends Node\nfunc _ready():\n    pass\n"
    )
    config = GdToolsConfig()

    result = run_format(config, [str(tmp_path)])

    assert result.files_checked == 1
    assert result.files_formatted == 1
    assert result.files_needing_format == 0
    assert result.diffs == []
    # File should have been changed
    content = (tmp_path / "player.gd").read_text()
    assert content != "extends Node\nfunc _ready():\n    pass\n"


def test_run_format_already_formatted_file(tmp_path):
    """Test run_format on already-formatted files makes no changes."""
    from gdtoolkit.formatter import format_code

    # Format the content first, then write it
    formatted = format_code(
        "extends Node\nfunc _ready():\n    pass\n", max_line_length=100
    )
    (tmp_path / "player.gd").write_text(formatted)
    config = GdToolsConfig()

    result = run_format(config, [str(tmp_path)])

    assert result.files_checked == 1
    assert result.files_formatted == 0
    assert result.files_needing_format == 0
    # File should be unchanged
    assert (tmp_path / "player.gd").read_text() == formatted


def test_run_format_multiple_files(tmp_path):
    """Test run_format with multiple .gd files."""
    (tmp_path / "a.gd").write_text("extends Node\nfunc _ready():\n    pass\n")
    (tmp_path / "b.gd").write_text("extends Node2D\nfunc _init():\n    pass\n")
    config = GdToolsConfig()

    result = run_format(config, [str(tmp_path)])

    assert result.files_checked == 2
    assert result.files_formatted == 2


def test_run_format_uses_discover_gd_files(tmp_path):
    """Test run_format uses discover_gd_files for file enumeration."""
    (tmp_path / "player.gd").write_text(
        "extends Node\nfunc _ready():\n    pass\n"
    )
    # Non-.gd file should be ignored
    (tmp_path / "readme.txt").write_text("hello\n")
    config = GdToolsConfig()

    result = run_format(config, [str(tmp_path)])

    assert result.files_checked == 1


# --- run_format --check mode ---


def test_run_format_check_reports_unformatted(tmp_path):
    """Test --check reports files_needing_format count for unformatted files."""
    (tmp_path / "player.gd").write_text(
        "extends Node\nfunc _ready():\n    pass\n"
    )
    config = GdToolsConfig()

    result = run_format(config, [str(tmp_path)], check=True)

    assert result.files_checked == 1
    assert result.files_needing_format == 1
    assert result.files_formatted == 0
    assert len(result.files_needing_format_paths) == 1
    assert "player.gd" in result.files_needing_format_paths[0]


def test_run_format_check_already_formatted(tmp_path):
    """Test --check returns 0 files_needing_format for already-formatted files."""
    from gdtoolkit.formatter import format_code

    formatted = format_code(
        "extends Node\nfunc _ready():\n    pass\n", max_line_length=100
    )
    (tmp_path / "player.gd").write_text(formatted)
    config = GdToolsConfig()

    result = run_format(config, [str(tmp_path)], check=True)

    assert result.files_checked == 1
    assert result.files_needing_format == 0
    assert result.files_needing_format_paths == []


def test_run_format_check_does_not_modify(tmp_path):
    """Test --check does not modify files on disk."""
    original = "extends Node\nfunc _ready():\n    pass\n"
    (tmp_path / "player.gd").write_text(original)
    config = GdToolsConfig()

    run_format(config, [str(tmp_path)], check=True)

    assert (tmp_path / "player.gd").read_text() == original


# --- run_format --diff mode ---


def test_run_format_diff_returns_diffs(tmp_path):
    """Test --diff returns list of unified diff strings."""
    (tmp_path / "player.gd").write_text(
        "extends Node\nfunc _ready():\n    pass\n"
    )
    config = GdToolsConfig()

    result = run_format(config, [str(tmp_path)], diff=True)

    assert result.files_checked == 1
    assert len(result.diffs) == 1
    assert isinstance(result.diffs[0], str)
    assert "player.gd" in result.diffs[0]


def test_run_format_diff_does_not_modify(tmp_path):
    """Test --diff does not modify files on disk."""
    original = "extends Node\nfunc _ready():\n    pass\n"
    (tmp_path / "player.gd").write_text(original)
    config = GdToolsConfig()

    run_format(config, [str(tmp_path)], diff=True)

    assert (tmp_path / "player.gd").read_text() == original


def test_run_format_diff_already_formatted(tmp_path):
    """Test --diff returns empty diffs list for already-formatted files."""
    from gdtoolkit.formatter import format_code

    formatted = format_code(
        "extends Node\nfunc _ready():\n    pass\n", max_line_length=100
    )
    (tmp_path / "player.gd").write_text(formatted)
    config = GdToolsConfig()

    result = run_format(config, [str(tmp_path)], diff=True)

    assert result.files_checked == 1
    assert result.diffs == []


# --- run_format mutual exclusion ---


def test_run_format_mutual_exclusion_raises(tmp_path):
    """Test check=True and diff=True raises FormatError with exit_code=2."""
    config = GdToolsConfig()

    try:
        run_format(config, [str(tmp_path)], check=True, diff=True)
        assert False, "Should have raised FormatError"
    except FormatError as e:
        assert e.exit_code == 2
        assert "mutually exclusive" in str(e)


# --- run_format syntax error handling ---


def test_run_format_syntax_error_continues(tmp_path, capsys):
    """Test syntax-error .gd file does not crash, continues processing."""
    # Valid file
    (tmp_path / "valid.gd").write_text(
        "extends Node\nfunc _ready():\n    pass\n"
    )
    # Syntax error file (missing function name)
    (tmp_path / "broken.gd").write_text("extends Node\nfunc ():\n    pass\n")
    config = GdToolsConfig()

    result = run_format(config, [str(tmp_path)])

    # Valid file should still be formatted
    assert result.files_checked == 1
    assert result.files_formatted == 1
    assert result.files_skipped == 1
    # Syntax error should be reported to stderr with file path
    captured = capsys.readouterr()
    assert "broken.gd" in captured.err
    assert "Warning" in captured.err


def test_run_format_syntax_error_in_check_mode(tmp_path):
    """Test syntax error handling in --check mode."""
    (tmp_path / "valid.gd").write_text(
        "extends Node\nfunc _ready():\n    pass\n"
    )
    (tmp_path / "broken.gd").write_text("extends Node\nfunc ():\n    pass\n")
    config = GdToolsConfig()

    result = run_format(config, [str(tmp_path)], check=True)

    assert result.files_checked == 1
    assert result.files_skipped == 1
    assert result.files_needing_format == 1
    assert len(result.files_needing_format_paths) == 1
    assert "valid.gd" in result.files_needing_format_paths[0]


# --- run_format no files found ---


def test_run_format_no_files(tmp_path):
    """Test run_format on empty directory returns FormatResult with all zeros."""
    (tmp_path / "readme.txt").write_text("hello\n")
    config = GdToolsConfig()

    result = run_format(config, [str(tmp_path)])

    assert result.files_checked == 0
    assert result.files_formatted == 0
    assert result.files_needing_format == 0
    assert result.diffs == []


def test_run_format_no_files_check_mode(tmp_path):
    """Test run_format --check on empty directory returns zeros."""
    config = GdToolsConfig()

    result = run_format(config, [str(tmp_path)], check=True)

    assert result.files_checked == 0
    assert result.files_needing_format == 0


# --- Multi-path support (FR-5) ---


def test_run_format_multiple_paths_discovers_all(tmp_path):
    """Test run_format discovers files across multiple paths."""
    dir_a = tmp_path / "a"
    dir_b = tmp_path / "b"
    dir_a.mkdir()
    dir_b.mkdir()
    (dir_a / "foo.gd").write_text("extends Node\n")
    (dir_b / "bar.gd").write_text("extends Node\n")

    config = GdToolsConfig()
    result = run_format(config, [str(dir_a), str(dir_b)])
    assert result.files_checked == 2


def test_run_format_multiple_paths_deduplicates(tmp_path):
    """Test run_format deduplicates files discovered via overlapping paths."""
    (tmp_path / "foo.gd").write_text("extends Node\n")
    (tmp_path / "bar.gd").write_text("extends Node\n")

    config = GdToolsConfig()
    result = run_format(config, [str(tmp_path), str(tmp_path)])
    assert result.files_checked == 2


def test_run_format_default_paths(monkeypatch):
    """Test run_format with None paths defaults to current directory."""
    monkeypatch.setattr(
        "gd_tools.format_runner.discover_gd_files_many", lambda *a, **kw: []
    )
    config = GdToolsConfig()
    result = run_format(config, None)
    assert isinstance(result, FormatResult)


# --- Verbose mode: command display ---


def test_run_format_verbose_shows_file_being_formatted(tmp_path, capsys):
    """In verbose mode, run_format prints the file being formatted."""
    from gd_tools.verbosity import Verbosity, set_verbosity

    set_verbosity(Verbosity.VERBOSE)
    (tmp_path / "player.gd").write_text("extends Node\n")
    config = GdToolsConfig()

    run_format(config, [str(tmp_path)])

    captured = capsys.readouterr()
    # Rich soft-wraps long paths at the console width (80 on CI), which
    # under xdist's longer tmp dirs can split the basename across lines;
    # collapse soft-wraps before matching.
    assert "player.gd" in captured.out.replace("\n", "")


def test_run_format_default_mode_no_file_info_shown(tmp_path, capsys):
    """In default mode, run_format does not print the file being formatted."""
    from gd_tools.verbosity import Verbosity, set_verbosity

    set_verbosity(Verbosity.DEFAULT)
    (tmp_path / "player.gd").write_text("extends Node\n")
    config = GdToolsConfig()

    run_format(config, [str(tmp_path)])

    captured = capsys.readouterr()
    assert "Formatting:" not in captured.out


# --- Verbose mode: timing display ---


def test_run_format_verbose_shows_timing(tmp_path, capsys):
    """In verbose mode, run_format prints elapsed time for the format pass."""
    from gd_tools.verbosity import Verbosity, set_verbosity

    set_verbosity(Verbosity.VERBOSE)
    (tmp_path / "player.gd").write_text("extends Node\n")
    config = GdToolsConfig()

    run_format(config, [str(tmp_path)])

    captured = capsys.readouterr()
    assert "Elapsed:" in captured.out


def test_run_format_default_mode_no_timing_shown(tmp_path, capsys):
    """In default mode, run_format does not print timing information."""
    from gd_tools.verbosity import Verbosity, set_verbosity

    set_verbosity(Verbosity.DEFAULT)
    (tmp_path / "player.gd").write_text("extends Node\n")
    config = GdToolsConfig()

    run_format(config, [str(tmp_path)])

    captured = capsys.readouterr()
    assert "Elapsed:" not in captured.out


# --- Default path resolution (FR-4) ---


def test_run_format_default_paths_uses_project_root(tmp_path, monkeypatch):
    """Empty paths discover from the project root, not the cwd."""
    project = tmp_path / "project"
    project.mkdir()
    (project / "project.godot").write_text("", encoding="utf-8")
    (project / "player.gd").write_text("extends Node\n", encoding="utf-8")
    subdir = project / "scripts"
    subdir.mkdir()
    monkeypatch.chdir(subdir)
    config = GdToolsConfig()
    result = run_format(config, [])
    assert result.files_checked == 1


def test_run_format_default_paths_falls_back_to_cwd_outside_project(
    tmp_path, monkeypatch
):
    """Outside a Godot project, empty paths fall back to '.'."""
    (tmp_path / "player.gd").write_text("extends Node\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    config = GdToolsConfig()
    result = run_format(config, [])
    assert result.files_checked == 1


def test_run_format_single_file_path(tmp_path):
    """A single .gd file path is formatted (single-file discovery)."""
    target = tmp_path / "player.gd"
    target.write_text("extends Node\n", encoding="utf-8")
    config = GdToolsConfig()
    result = run_format(config, [str(target)])
    assert result.files_checked == 1


# --- Formatting safety checks and error skipping (FR-6) ---


_SAFETY_VIOLATIONS = [
    TreeInvariantViolation(diff="tree changed"),
    FormattingStabilityViolation(diff="unstable"),
    CommentPersistenceViolation(missing_comment="# hi"),
]
_MODES = [{}, {"check": True}, {"diff": True}]
_SAFETY_MODES = [{}, {"diff": True}]


@pytest.mark.parametrize("mode_kwargs", _SAFETY_MODES)
@pytest.mark.parametrize("violation", _SAFETY_VIOLATIONS)
def test_run_format_safety_violation_skips_file(
    tmp_path, capsys, mode_kwargs, violation
):
    """A gdtoolkit safety violation skips the file, leaving it untouched."""
    original = "extends Node\nfunc _ready():\n    pass\n"
    formatted = "extends Node\n\nfunc _ready():\n\tpass\n"
    target = tmp_path / "player.gd"
    target.write_text(original, encoding="utf-8")
    config = GdToolsConfig()

    with (
        patch(
            "gd_tools.format_runner.format_code", return_value=formatted
        ) as mock_format,
        patch(
            "gd_tools.format_runner.check_formatting_safety",
            side_effect=violation,
        ) as mock_safety,
    ):
        result = run_format(config, [str(tmp_path)], **mode_kwargs)

    assert result.files_skipped == 1
    assert result.files_checked == 0
    assert result.files_formatted == 0
    assert result.files_needing_format == 0
    assert result.diffs == []
    assert target.read_text(encoding="utf-8") == original
    mock_format.assert_called_once()
    mock_safety.assert_called_once_with(
        original,
        formatted,
        max_line_length=config.format.max_line_length,
    )
    captured = capsys.readouterr()
    assert "player.gd" in captured.err
    assert "Warning" in captured.err
    assert type(violation).__name__ in captured.err


def test_run_format_check_skips_safety_validation(tmp_path):
    """``--check`` reports changed files without calling safety validation."""
    original = "extends Node\nfunc _ready():\n    pass\n"
    formatted = "extends Node\n\nfunc _ready():\n\tpass\n"
    target = tmp_path / "player.gd"
    target.write_text(original, encoding="utf-8")
    config = GdToolsConfig()

    with (
        patch(
            "gd_tools.format_runner.format_code", return_value=formatted
        ) as mock_format,
        patch("gd_tools.format_runner.check_formatting_safety") as mock_safety,
    ):
        result = run_format(config, [str(tmp_path)], check=True)

    mock_format.assert_called_once()
    mock_safety.assert_not_called()
    assert result.files_checked == 1
    assert result.files_needing_format == 1
    assert result.files_skipped == 0
    assert result.files_formatted == 0
    assert target.read_text(encoding="utf-8") == original


def test_run_format_safety_check_not_called_when_unchanged(tmp_path):
    """Safety check is skipped when formatted output equals the input."""
    original = "extends Node\n"
    (tmp_path / "player.gd").write_text(original, encoding="utf-8")
    config = GdToolsConfig()

    with (
        patch("gd_tools.format_runner.format_code", return_value=original),
        patch("gd_tools.format_runner.check_formatting_safety") as mock_safety,
    ):
        result = run_format(config, [str(tmp_path)])

    mock_safety.assert_not_called()
    assert result.files_checked == 1
    assert result.files_skipped == 0


@pytest.mark.parametrize("mode_kwargs", _SAFETY_MODES)
def test_run_format_safety_validation_runs_under_format_lock(
    tmp_path, mode_kwargs
):
    """Safety validation holds the parser lock in write and diff modes."""
    from gd_tools import format_runner

    original = "extends Node\nfunc _ready():\n    pass\n"
    formatted = "extends Node\n\nfunc _ready():\n\tpass\n"
    (tmp_path / "player.gd").write_text(original, encoding="utf-8")
    config = GdToolsConfig()
    lock_states: list[bool] = []

    def check_locked(*args, **kwargs):
        lock_states.append(format_runner._FORMAT_LOCK.locked())

    with (
        patch("gd_tools.format_runner.format_code", return_value=formatted),
        patch(
            "gd_tools.format_runner.check_formatting_safety",
            side_effect=check_locked,
        ),
    ):
        result = run_format(config, [str(tmp_path)], **mode_kwargs)

    assert lock_states == [True]
    assert result.files_checked == 1
    assert result.files_skipped == 0


@pytest.mark.parametrize("mode_kwargs", _MODES)
def test_run_format_undecodable_file_skipped(tmp_path, capsys, mode_kwargs):
    """A non-UTF-8 .gd file is skipped with a stderr warning, untouched."""
    raw = b"\xff\xfe not utf-8 \x80"
    target = tmp_path / "undecodable.gd"
    target.write_bytes(raw)
    config = GdToolsConfig()

    result = run_format(config, [str(tmp_path)], **mode_kwargs)

    assert result.files_skipped == 1
    assert result.files_checked == 0
    assert target.read_bytes() == raw
    captured = capsys.readouterr()
    assert "undecodable.gd" in captured.err
    assert "Warning" in captured.err


def test_run_format_syntax_error_in_diff_mode(tmp_path, capsys):
    """A syntax-error file is skipped in --diff mode (no diff emitted)."""
    (tmp_path / "broken.gd").write_text(
        "extends Node\nfunc ():\n    pass\n", encoding="utf-8"
    )
    config = GdToolsConfig()

    result = run_format(config, [str(tmp_path)], diff=True)

    assert result.files_skipped == 1
    assert result.files_checked == 0
    assert result.diffs == []
    captured = capsys.readouterr()
    assert "broken.gd" in captured.err


# --- Parallel execution and clean-file cache (FR-3 / AC-3) ---

_UNFORMATTED = "extends Node\nfunc _ready():\n    pass\n"
_BAD_NAME = "extends Node\n\nfunc BadFunctionName():\n    pass\n"


def _cache_dir(tmp_path):
    """Return the format cache directory a test project would use."""
    return tmp_path / ".gd-tools" / "cache" / "format"


def _cache_keys(cache_dir):
    """Return cached file-path keys from the SQLite format cache, if any."""
    db_path = cache_dir / DB_FILENAME
    if not db_path.exists():
        return []
    try:
        with sqlite3.connect(str(db_path)) as conn:
            return [
                row[0] for row in conn.execute("SELECT path FROM cache_entries")
            ]
    except sqlite3.Error:
        return []


def _count_format_calls(monkeypatch):
    """Wrap ``format_code`` with the real implementation and a call counter."""
    import gd_tools.format_runner as runner

    real = runner.format_code
    calls = []

    def counted(code, **kwargs):
        calls.append(code)
        return real(code, **kwargs)

    monkeypatch.setattr(runner, "format_code", counted)
    return calls


def _record_process_executor(monkeypatch, seen_tasks=None):
    """Swap the format process pool for an in-process executor."""
    import gd_tools.format_runner as runner

    created: list[int] = []

    class _InProcessExecutor:
        def __init__(self, max_workers):
            self.max_workers = max_workers

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def map(self, function, tasks):
            tasks = list(tasks)
            if seen_tasks is not None:
                seen_tasks.extend(tasks)
            return [function(task) for task in tasks]

    def factory(max_workers):
        created.append(max_workers)
        return _InProcessExecutor(max_workers)

    monkeypatch.setattr(runner, "_create_process_executor", factory)
    return created


_PROCESS_POOL_PAD = ("# " + "x" * 197 + "\n") * 50


def _padded_source(source: str) -> str:
    """Pad source past the aggregate process-work threshold."""
    return source + _PROCESS_POOL_PAD


def _result_tuple(result):
    """Return comparable fields from a FormatResult."""
    return (
        result.files_checked,
        result.files_formatted,
        result.files_needing_format,
        tuple(result.files_needing_format_paths),
        result.files_skipped,
        tuple(result.diffs),
    )


def test_parallel_results_match_serial_discovery_order(tmp_path):
    """Parallel format output matches serial output in discovery order."""
    (tmp_path / "a_clean.gd").write_text(
        _padded_source("extends Node\n"), encoding="utf-8"
    )
    (tmp_path / "b_bad.gd").write_text(
        _padded_source(_BAD_NAME), encoding="utf-8"
    )
    (tmp_path / "c_broken.gd").write_text(
        _padded_source("extends Node\nfunc ():\n    pass\n"),
        encoding="utf-8",
    )
    (tmp_path / "d_clean.gd").write_text(
        _padded_source("extends Node\n"), encoding="utf-8"
    )
    config = GdToolsConfig()
    cache = _cache_dir(tmp_path)

    serial = run_format(
        config,
        [str(tmp_path)],
        check=True,
        jobs=1,
        use_cache=False,
        cache_dir=cache,
    )
    parallel = run_format(
        config,
        [str(tmp_path)],
        check=True,
        jobs=4,
        use_cache=False,
        cache_dir=cache,
    )

    # One syntax-error file is skipped in each pass.
    assert serial.files_checked == parallel.files_checked == 3
    assert _result_tuple(parallel) == _result_tuple(serial)


def test_process_pool_threshold_uses_serial_for_small_or_single_job_batches(
    tmp_path, monkeypatch
):
    """Process workers start only for large >=4-file batches with jobs > 1."""
    from gdtoolkit.formatter import format_code

    clean = _padded_source(format_code(_UNFORMATTED, max_line_length=100))
    project = tmp_path / "project"
    project.mkdir()
    for index in range(4):
        (project / f"f{index}.gd").write_text(clean, encoding="utf-8")
    cache = _cache_dir(tmp_path)
    config = GdToolsConfig()
    created = _record_process_executor(monkeypatch)

    run_format(
        config,
        [str(project)],
        check=True,
        jobs=1,
        use_cache=False,
        cache_dir=cache,
    )
    assert created == []

    run_format(
        config,
        [str(project)],
        check=True,
        jobs=4,
        use_cache=False,
        cache_dir=cache,
    )
    assert created == [4]

    small = tmp_path / "small"
    small.mkdir()
    for index in range(3):
        (small / f"f{index}.gd").write_text(clean, encoding="utf-8")
    run_format(
        config,
        [str(small)],
        check=True,
        jobs=4,
        use_cache=False,
        cache_dir=cache,
    )
    assert created == [4]

    warm_project = tmp_path / "warm"
    warm_project.mkdir()
    for index in range(4):
        (warm_project / f"f{index}.gd").write_text(clean, encoding="utf-8")
    run_format(config, [str(warm_project)], check=True, jobs=4, cache_dir=cache)
    assert created == [4, 4]
    created.clear()
    warm = run_format(
        config, [str(warm_project)], check=True, jobs=4, cache_dir=cache
    )
    assert created == []
    assert warm.files_checked == 4
    assert warm.files_needing_format == 0


def test_process_pool_threshold_uses_serial_for_many_tiny_files(
    tmp_path, monkeypatch
):
    """Many tiny files stay in-process when total work cannot amortize spawn."""
    for index in range(40):
        (tmp_path / f"f{index:03d}.gd").write_text(
            "extends Node\n", encoding="utf-8"
        )
    cache = _cache_dir(tmp_path)
    created = _record_process_executor(monkeypatch)

    result = run_format(
        GdToolsConfig(),
        [str(tmp_path)],
        check=True,
        jobs=4,
        use_cache=False,
        cache_dir=cache,
    )

    assert created == []
    assert result.files_checked == 40


def test_process_worker_chunks_preserve_discovery_order(tmp_path, monkeypatch):
    """Chunked worker results flatten back into deterministic discovery order."""
    from gdtoolkit.formatter import format_code

    from gd_tools.file_discovery import discover_gd_files

    clean = format_code(_UNFORMATTED, max_line_length=100)
    sources = [
        clean,
        _BAD_NAME,
        "extends Node\nfunc ():\n    pass\n",
        clean,
        _BAD_NAME,
    ]
    for index, source in enumerate(sources):
        (tmp_path / f"f{index}.gd").write_text(
            _padded_source(source), encoding="utf-8"
        )
    config = GdToolsConfig()
    cache = _cache_dir(tmp_path)

    serial = run_format(
        config,
        [str(tmp_path)],
        check=True,
        jobs=1,
        use_cache=False,
        cache_dir=cache,
    )
    seen_tasks = []
    created = _record_process_executor(monkeypatch, seen_tasks)
    parallel = run_format(
        config,
        [str(tmp_path)],
        check=True,
        jobs=2,
        use_cache=False,
        cache_dir=cache,
    )

    assert created == [2]
    chunks = [chunk for _length, _check, _diff, chunk in seen_tasks]
    assert [len(chunk) for chunk in chunks] == [3, 2]
    ordered_paths = [item.file_path for chunk in chunks for item in chunk]
    assert ordered_paths == discover_gd_files(str(tmp_path))
    assert _result_tuple(parallel) == _result_tuple(serial)


def test_process_worker_error_propagates_without_partial_cache_writes(
    tmp_path, monkeypatch
):
    """A worker exception aborts the run and leaves no partial cache entries."""
    from gdtoolkit.formatter import format_code

    import gd_tools.format_runner as runner

    clean = format_code(_UNFORMATTED, max_line_length=100)
    for index in range(4):
        (tmp_path / f"f{index}.gd").write_text(
            _padded_source(clean), encoding="utf-8"
        )
    _record_process_executor(monkeypatch)
    real = runner.format_code
    calls = []

    def boom(code, **kwargs):
        calls.append(code)
        if len(calls) >= 2:
            raise RuntimeError("worker boom")
        return real(code, **kwargs)

    monkeypatch.setattr(runner, "format_code", boom)
    cache = _cache_dir(tmp_path)

    with pytest.raises(RuntimeError, match="worker boom"):
        run_format(
            GdToolsConfig(),
            [str(tmp_path)],
            check=True,
            jobs=4,
            use_cache=False,
            cache_dir=cache,
        )

    assert _cache_keys(cache) == []


def test_warm_cache_hit_skips_format_code(tmp_path, monkeypatch):
    """A warm cache hit returns the same verdict with zero format_code calls."""
    from gdtoolkit.formatter import format_code

    clean = format_code(_UNFORMATTED, max_line_length=100)
    (tmp_path / "clean.gd").write_text(clean, encoding="utf-8")
    calls = _count_format_calls(monkeypatch)
    cache = _cache_dir(tmp_path)
    config = GdToolsConfig()

    first = run_format(config, [str(tmp_path)], cache_dir=cache)
    assert len(calls) == 1
    assert len(_cache_keys(cache)) == 1
    assert (cache / DB_FILENAME).is_file()

    second = run_format(config, [str(tmp_path)], cache_dir=cache)
    assert len(calls) == 1
    assert _result_tuple(second) == _result_tuple(first)


def test_cache_invalidates_on_file_change(tmp_path, monkeypatch):
    """A changed file is reformatted and its entry is refreshed."""
    from gdtoolkit.formatter import format_code

    target = tmp_path / "clean.gd"
    clean = format_code(_UNFORMATTED, max_line_length=100)
    target.write_text(clean, encoding="utf-8")
    calls = _count_format_calls(monkeypatch)
    cache = _cache_dir(tmp_path)
    config = GdToolsConfig()

    first = run_format(config, [str(tmp_path)], cache_dir=cache)
    assert first.files_needing_format == 0

    target.write_text(_UNFORMATTED, encoding="utf-8")
    second = run_format(config, [str(tmp_path)], check=True, cache_dir=cache)

    assert len(calls) == 2
    assert second.files_needing_format == 1


def test_touch_with_same_content_hits_cache(tmp_path, monkeypatch):
    """A changed mtime with unchanged content is still a cache hit."""
    from gdtoolkit.formatter import format_code

    target = tmp_path / "clean.gd"
    target.write_text(
        format_code(_UNFORMATTED, max_line_length=100), encoding="utf-8"
    )
    calls = _count_format_calls(monkeypatch)
    cache = _cache_dir(tmp_path)
    config = GdToolsConfig()

    run_format(config, [str(tmp_path)], cache_dir=cache)
    assert len(calls) == 1

    stat = target.stat()
    os.utime(
        target,
        ns=(
            stat.st_atime_ns + 1_000_000_000,
            stat.st_mtime_ns + 1_000_000_000,
        ),
    )
    run_format(config, [str(tmp_path)], cache_dir=cache)
    assert len(calls) == 1


def test_cache_invalidates_on_max_line_length_change(tmp_path, monkeypatch):
    """Changing max_line_length misses the cache even for unchanged content."""
    from gdtoolkit.formatter import format_code

    (tmp_path / "clean.gd").write_text(
        format_code(_UNFORMATTED, max_line_length=100), encoding="utf-8"
    )
    calls = _count_format_calls(monkeypatch)
    cache = _cache_dir(tmp_path)
    config = GdToolsConfig()

    run_format(config, [str(tmp_path)], cache_dir=cache)
    assert len(calls) == 1

    config.format.max_line_length = 80
    run_format(config, [str(tmp_path)], cache_dir=cache)
    assert len(calls) == 2


def test_corrupt_cache_entry_fails_open(tmp_path, monkeypatch):
    """A corrupt cache entry is ignored and the file is reformatted."""
    from gdtoolkit.formatter import format_code

    (tmp_path / "clean.gd").write_text(
        format_code(_UNFORMATTED, max_line_length=100), encoding="utf-8"
    )
    calls = _count_format_calls(monkeypatch)
    cache = _cache_dir(tmp_path)
    config = GdToolsConfig()

    run_format(config, [str(tmp_path)], cache_dir=cache)
    db_path = cache / DB_FILENAME
    assert db_path.is_file()
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute("UPDATE cache_entries SET payload = ?", ("{not json",))

    run_format(config, [str(tmp_path)], cache_dir=cache)
    assert len(calls) == 2


def test_unwritable_cache_dir_fails_open(tmp_path):
    """A cache directory that cannot be created never crashes format."""
    blocked = tmp_path / "blocked-cache"
    blocked.write_text("not a directory", encoding="utf-8")
    (tmp_path / "bad.gd").write_text(_UNFORMATTED, encoding="utf-8")

    result = run_format(
        GdToolsConfig(),
        [str(tmp_path)],
        check=True,
        cache_dir=blocked,
    )
    assert result.files_needing_format == 1


def test_no_cache_forces_reformat(tmp_path, monkeypatch):
    """``--no-cache`` ignores a warm cache and re-checks every file."""
    from gdtoolkit.formatter import format_code

    (tmp_path / "clean.gd").write_text(
        format_code(_UNFORMATTED, max_line_length=100), encoding="utf-8"
    )
    calls = _count_format_calls(monkeypatch)
    cache = _cache_dir(tmp_path)
    config = GdToolsConfig()

    run_format(config, [str(tmp_path)], cache_dir=cache)
    run_format(config, [str(tmp_path)], cache_dir=cache)
    assert len(calls) == 1

    run_format(config, [str(tmp_path)], use_cache=False, cache_dir=cache)
    assert len(calls) == 2


def test_parallel_warm_cache_hits(tmp_path, monkeypatch):
    """Concurrent cache writes on a cold run are safely readable on warm."""
    from gdtoolkit.formatter import format_code

    for index in range(6):
        source = (
            "extends Node\n"
            if index % 2 == 0
            else format_code(_UNFORMATTED, max_line_length=100)
        )
        (tmp_path / f"f{index}.gd").write_text(
            _padded_source(source), encoding="utf-8"
        )
    calls = _count_format_calls(monkeypatch)
    _record_process_executor(monkeypatch)
    cache = _cache_dir(tmp_path)
    config = GdToolsConfig()

    first = run_format(config, [str(tmp_path)], jobs=4, cache_dir=cache)
    assert len(calls) == 6

    second = run_format(config, [str(tmp_path)], jobs=4, cache_dir=cache)
    assert len(calls) == 6
    assert _result_tuple(second) == _result_tuple(first)


def test_unformatted_file_is_never_cached_clean(tmp_path, monkeypatch):
    """Files needing formatting never receive a clean cache entry."""
    (tmp_path / "bad.gd").write_text(_UNFORMATTED, encoding="utf-8")
    _count_format_calls(monkeypatch)
    cache = _cache_dir(tmp_path)
    config = GdToolsConfig()

    first = run_format(config, [str(tmp_path)], check=True, cache_dir=cache)
    second = run_format(config, [str(tmp_path)], check=True, cache_dir=cache)

    assert first.files_needing_format == second.files_needing_format == 1
    assert _cache_keys(cache) == []


def test_run_format_rejects_nonpositive_jobs(tmp_path):
    """Direct callers get a clean error for invalid worker counts."""
    with pytest.raises(ValueError, match="jobs"):
        run_format(GdToolsConfig(), [str(tmp_path)], jobs=0, use_cache=False)


def test_warm_format_cache_hit_does_not_read_file(tmp_path, monkeypatch):
    """A fast clean-file hit is decided from stat data alone (F6)."""
    from pathlib import Path

    from gdtoolkit.formatter import format_code

    clean = format_code(_UNFORMATTED, max_line_length=100)
    source = tmp_path / "clean.gd"
    source.write_text(clean, encoding="utf-8")
    cache = _cache_dir(tmp_path)
    config = GdToolsConfig()
    run_format(config, [str(tmp_path)], check=True, cache_dir=cache)

    real_read = Path.read_bytes
    reads: list[str] = []

    def counting_read(self):
        reads.append(str(self))
        return real_read(self)

    monkeypatch.setattr(Path, "read_bytes", counting_read)
    result = run_format(config, [str(tmp_path)], check=True, cache_dir=cache)

    assert reads == []
    assert result.files_checked == 1
    assert result.files_needing_format == 0


# --- Cached tool versions and SQLite WAL cache store ---


def test_tool_versions_cached_once_per_process(tmp_path, monkeypatch):
    """Repeated format calls perform at most one metadata lookup."""
    from gdtoolkit.formatter import format_code

    import gd_tools.format_runner as runner

    runner._tool_versions.cache_clear()
    calls: list[str] = []

    def fake_version(name):
        calls.append(name)
        return "4.8.0"

    monkeypatch.setattr(importlib.metadata, "version", fake_version)
    try:
        clean = _padded_source(format_code(_UNFORMATTED, max_line_length=100))
        for index in range(8):
            (tmp_path / f"f{index}.gd").write_text(clean, encoding="utf-8")
        cache = _cache_dir(tmp_path)
        config = GdToolsConfig()
        _record_process_executor(monkeypatch)
        run_format(config, [str(tmp_path)], check=True, jobs=4, cache_dir=cache)
        assert len(calls) == 1
        run_format(config, [str(tmp_path)], check=True, jobs=4, cache_dir=cache)
        assert len(calls) == 1
    finally:
        runner._tool_versions.cache_clear()


def test_missing_tool_metadata_uses_stable_unknown(tmp_path, monkeypatch):
    """Missing metadata yields a stable ``unknown`` format cache key."""
    from gdtoolkit.formatter import format_code

    import gd_tools.format_runner as runner

    runner._tool_versions.cache_clear()
    calls: list[str] = []

    def missing(name):
        calls.append(name)
        raise importlib.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(importlib.metadata, "version", missing)
    try:
        assert runner._tool_versions()[1] == "unknown"
        assert len(calls) == 1
        clean = format_code(_UNFORMATTED, max_line_length=100)
        (tmp_path / "clean.gd").write_text(clean, encoding="utf-8")
        format_calls = _count_format_calls(monkeypatch)
        cache = _cache_dir(tmp_path)
        config = GdToolsConfig()
        cold = run_format(config, [str(tmp_path)], check=True, cache_dir=cache)
        warm = run_format(config, [str(tmp_path)], check=True, cache_dir=cache)
        assert len(format_calls) == 1
        assert _result_tuple(cold) == _result_tuple(warm)
    finally:
        runner._tool_versions.cache_clear()


def test_sqlite_cache_uses_wal_and_schema_version(tmp_path):
    """Format entries persist in a WAL SQLite DB under the cache dir."""
    from gdtoolkit.formatter import format_code

    (tmp_path / "clean.gd").write_text(
        format_code(_UNFORMATTED, max_line_length=100), encoding="utf-8"
    )
    cache = _cache_dir(tmp_path)
    config = GdToolsConfig()

    run_format(config, [str(tmp_path)], check=True, cache_dir=cache)

    db_path = cache / DB_FILENAME
    assert db_path.is_file()
    assert not list(cache.glob("*.json"))
    with sqlite3.connect(str(db_path)) as conn:
        mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        count = conn.execute("SELECT COUNT(*) FROM cache_entries").fetchone()[0]
    assert mode == "wal"
    assert version == SCHEMA_VERSION
    assert count == 1


def test_legacy_json_entries_are_ignored_and_removed(tmp_path, monkeypatch):
    """Old per-file JSON clean entries are ignored and deleted lazily."""
    from gdtoolkit.formatter import format_code

    import gd_tools.format_runner as runner

    clean = format_code(_UNFORMATTED, max_line_length=100)
    target = tmp_path / "clean.gd"
    target.write_text(clean, encoding="utf-8")
    stat = target.stat()
    content_hash = hashlib.sha256(target.read_bytes()).hexdigest()
    gd_version, gdtoolkit_version = runner._tool_versions()
    cache = _cache_dir(tmp_path)
    cache.mkdir(parents=True)
    legacy = cache / ("a" * 64 + ".json")
    legacy.write_text(
        json.dumps(
            {
                "schema": 1,
                "gd_tools_version": gd_version,
                "gdtoolkit_version": gdtoolkit_version,
                "max_line_length": 100,
                "path": str(target.resolve()),
                "mtime_ns": stat.st_mtime_ns,
                "size": stat.st_size,
                "sha256": content_hash,
                "clean": True,
            }
        ),
        encoding="utf-8",
    )
    calls = _count_format_calls(monkeypatch)
    config = GdToolsConfig()

    result = run_format(config, [str(tmp_path)], check=True, cache_dir=cache)

    assert len(calls) == 1
    assert result.files_checked == 1
    assert not legacy.exists()
    assert (cache / DB_FILENAME).is_file()


def test_cache_invalidates_on_tool_version_change(tmp_path, monkeypatch):
    """A changed gdtoolkit version invalidates cached format entries."""
    from gdtoolkit.formatter import format_code

    import gd_tools.format_runner as runner

    runner._tool_versions.cache_clear()
    state = {"version": "4.8.0"}
    monkeypatch.setattr(
        importlib.metadata, "version", lambda name: state["version"]
    )
    try:
        (tmp_path / "clean.gd").write_text(
            format_code(_UNFORMATTED, max_line_length=100), encoding="utf-8"
        )
        calls = _count_format_calls(monkeypatch)
        cache = _cache_dir(tmp_path)
        config = GdToolsConfig()
        run_format(config, [str(tmp_path)], check=True, cache_dir=cache)
        assert len(calls) == 1

        runner._tool_versions.cache_clear()
        state["version"] = "4.9.0"
        run_format(config, [str(tmp_path)], check=True, cache_dir=cache)
        assert len(calls) == 2
    finally:
        runner._tool_versions.cache_clear()


def test_corrupt_database_fails_open(tmp_path):
    """A non-SQLite cache file is ignored and format still succeeds."""
    (tmp_path / "bad.gd").write_text(_UNFORMATTED, encoding="utf-8")
    cache = _cache_dir(tmp_path)
    cache.mkdir(parents=True)
    (cache / DB_FILENAME).write_bytes(b"not a sqlite database")

    result = run_format(
        GdToolsConfig(), [str(tmp_path)], check=True, cache_dir=cache
    )

    assert result.files_needing_format == 1


def test_locked_cache_connection_fails_open(tmp_path, monkeypatch):
    """A connection reporting 'database is locked' never crashes format."""
    import gd_tools.tool_cache_store as store_module

    def locked(db_path, timeout_ms):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(store_module, "_connect_database", locked)
    (tmp_path / "bad.gd").write_text(_UNFORMATTED, encoding="utf-8")

    result = run_format(
        GdToolsConfig(),
        [str(tmp_path)],
        check=True,
        cache_dir=_cache_dir(tmp_path),
    )
    assert result.files_needing_format == 1


def test_concurrent_processes_share_cache(tmp_path, monkeypatch):
    """Two processes can populate the same format SQLite cache safely."""
    from gdtoolkit.formatter import format_code

    clean = format_code(_UNFORMATTED, max_line_length=100)
    for index in range(10):
        (tmp_path / f"f{index}.gd").write_text(clean, encoding="utf-8")
    cache = _cache_dir(tmp_path)
    src = Path(__file__).resolve().parents[2] / "src"
    script = (
        "import sys\n"
        f"sys.path.insert(0, {str(src)!r})\n"
        "from gd_tools.config import GdToolsConfig\n"
        "from gd_tools.format_runner import run_format\n"
        f"result = run_format(GdToolsConfig(), [{str(tmp_path)!r}], "
        f"check=True, jobs=1, cache_dir={str(cache)!r})\n"
        "print(result.files_checked, result.files_needing_format)\n"
    )
    procs = [
        subprocess.Popen(
            [sys.executable, "-c", script],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        for _ in range(2)
    ]
    for proc in procs:
        out, err = proc.communicate(timeout=120)
        assert proc.returncode == 0, err
        assert out.strip() == "10 0"

    calls = _count_format_calls(monkeypatch)
    result = run_format(
        GdToolsConfig(),
        [str(tmp_path)],
        check=True,
        jobs=4,
        cache_dir=cache,
    )
    assert calls == []
    assert result.files_checked == 10
    assert result.files_needing_format == 0
