"""Unit tests for the format runner module.

Covers FormatResult dataclass, run_format function with all modes
(default, --check, --diff), mutual exclusion, syntax error handling,
and no-files-found edge case.
"""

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
        "gd_tools.format_runner.discover_gd_files", lambda *a, **kw: []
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


@pytest.mark.parametrize("mode_kwargs", _MODES)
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
