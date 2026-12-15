"""Unit tests for the shared output module.

Tests the rendering helpers (print_success, print_error, print_warning,
print_info, print_always, print_summary, print_table) and the shared
Console instance for consistent terminal detection behavior.
"""

import pytest
from rich.console import Console
from rich.table import Table

from gd_tools.output import (
    console,
    print_always,
    print_error,
    print_info,
    print_success,
    print_summary,
    print_table,
    print_verbose,
    print_warning,
)
from gd_tools.verbosity import Verbosity, set_verbosity

pytestmark = pytest.mark.unit


def _install_forced_console(monkeypatch):
    """Install a color-forced console isolated from the runner env.

    Rich honours ``NO_COLOR`` and, on Windows, ``TERM=dumb`` when it
    constructs a console: both strip ANSI codes even with
    ``force_terminal=True``. Clearing both variables before the
    console is built — and passing explicit color options — makes
    the ANSI assertions below deterministic in any environment.
    """
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("TERM", raising=False)
    monkeypatch.setattr(
        "gd_tools.output.console",
        Console(
            force_terminal=True,
            no_color=False,
            color_system="standard",
        ),
    )


# --- print_success ---


def test_print_success_contains_ok_marker(capsys):
    """print_success() renders [OK] marker and the message."""
    print_success("All good")
    captured = capsys.readouterr()
    assert "[OK]" in captured.out
    assert "All good" in captured.out


def test_print_success_green_color(capsys, monkeypatch):
    """print_success() renders in green (ANSI codes present when forced)."""
    _install_forced_console(monkeypatch)
    print_success("All good")
    captured = capsys.readouterr()
    assert "\x1b[32" in captured.out  # green


# --- print_error ---


def test_print_error_contains_fail_marker(capsys):
    """print_error() renders [FAIL] marker and the message."""
    print_error("Something broke")
    captured = capsys.readouterr()
    assert "[FAIL]" in captured.out
    assert "Something broke" in captured.out


def test_print_error_red_color(capsys, monkeypatch):
    """print_error() renders in red (ANSI codes present when forced)."""
    _install_forced_console(monkeypatch)
    print_error("Something broke")
    captured = capsys.readouterr()
    assert "\x1b[31" in captured.out  # red


# --- print_warning ---


def test_print_warning_contains_message(capsys):
    """print_warning() renders the message."""
    print_warning("Heads up")
    captured = capsys.readouterr()
    assert "Heads up" in captured.out


def test_print_warning_yellow_color(capsys, monkeypatch):
    """print_warning() renders in yellow (ANSI codes present when forced)."""
    _install_forced_console(monkeypatch)
    print_warning("Heads up")
    captured = capsys.readouterr()
    assert "\x1b[33" in captured.out  # yellow


# --- print_info ---


def test_print_info_contains_message(capsys):
    """print_info() renders the message."""
    print_info("FYI")
    captured = capsys.readouterr()
    assert "FYI" in captured.out


def test_print_info_cyan_color(capsys, monkeypatch):
    """print_info() renders in cyan (ANSI codes present when forced)."""
    _install_forced_console(monkeypatch)
    print_info("FYI")
    captured = capsys.readouterr()
    assert "\x1b[36" in captured.out  # cyan


# --- print_summary ---


def test_print_summary_contains_counts(capsys):
    """print_summary() renders the counts string and files_checked."""
    print_summary("fail", "3 errors, 2 warnings", 5)
    captured = capsys.readouterr()
    assert "3 errors, 2 warnings" in captured.out
    assert "5 files checked" in captured.out


def test_print_summary_pass_green(capsys, monkeypatch):
    """print_summary() with status='pass' renders in green."""
    _install_forced_console(monkeypatch)
    print_summary("pass", "5 passed", 5)
    captured = capsys.readouterr()
    assert "\x1b[32" in captured.out  # green


def test_print_summary_fail_red(capsys, monkeypatch):
    """print_summary() with status='fail' renders in red."""
    _install_forced_console(monkeypatch)
    print_summary("fail", "3 errors", 5)
    captured = capsys.readouterr()
    assert "\x1b[31" in captured.out  # red


def test_print_summary_warning_yellow(capsys, monkeypatch):
    """print_summary() with status='warning' renders in yellow."""
    _install_forced_console(monkeypatch)
    print_summary("warning", "2 warnings", 3)
    captured = capsys.readouterr()
    assert "\x1b[33" in captured.out  # yellow


def test_print_summary_extra_info(capsys):
    """print_summary() includes extra_info when provided."""
    print_summary("pass", "5 passed", 5, extra_info="duration: 1.2s")
    captured = capsys.readouterr()
    assert "duration: 1.2s" in captured.out


def test_print_summary_no_files_checked_omitted(capsys):
    """print_summary() omits 'files checked' when files_checked is 0."""
    print_summary("pass", "All done", 0)
    captured = capsys.readouterr()
    assert "All done" in captured.out
    assert "files checked" not in captured.out


# --- print_table ---


def test_print_table_renders_table(capsys):
    """print_table() renders a Rich Table via the shared console."""
    table = Table(title="Test Table")
    table.add_column("Name")
    table.add_row("Alice")
    print_table(table)
    captured = capsys.readouterr()
    assert "Alice" in captured.out
    assert "Name" in captured.out


# --- Shared Console instance ---


def test_console_is_rich_console():
    """The shared console instance is a rich.console.Console."""
    assert isinstance(console, Console)


def test_console_no_ansi_when_piped(capsys):
    """The shared console does not emit ANSI codes when stdout is piped."""
    print_info("test message")
    captured = capsys.readouterr()
    assert "\x1b[" not in captured.out  # no ANSI escape codes


# --- Verbosity: print_info ---


def test_print_info_suppressed_when_quiet(capsys):
    """print_info() produces no output when verbosity is QUIET."""
    set_verbosity(Verbosity.QUIET)
    print_info("hidden")
    captured = capsys.readouterr()
    assert captured.out == ""


def test_print_info_shown_when_default(capsys):
    """print_info() renders normally when verbosity is DEFAULT."""
    print_info("visible")
    captured = capsys.readouterr()
    assert "visible" in captured.out


def test_print_info_shown_when_verbose(capsys):
    """print_info() renders normally when verbosity is VERBOSE."""
    set_verbosity(Verbosity.VERBOSE)
    print_info("visible")
    captured = capsys.readouterr()
    assert "visible" in captured.out


# --- Verbosity: print_warning ---


def test_print_warning_suppressed_when_quiet(capsys):
    """print_warning() produces no output when verbosity is QUIET."""
    set_verbosity(Verbosity.QUIET)
    print_warning("hidden")
    captured = capsys.readouterr()
    assert captured.out == ""


def test_print_warning_shown_when_default(capsys):
    """print_warning() renders normally when verbosity is DEFAULT."""
    print_warning("visible")
    captured = capsys.readouterr()
    assert "visible" in captured.out


# --- Verbosity: print_success (always renders) ---


def test_print_success_renders_when_quiet(capsys):
    """print_success() always renders, even when QUIET."""
    set_verbosity(Verbosity.QUIET)
    print_success("visible")
    captured = capsys.readouterr()
    assert "visible" in captured.out


# --- Verbosity: print_error (always renders) ---


def test_print_error_renders_when_quiet(capsys):
    """print_error() always renders, even when QUIET."""
    set_verbosity(Verbosity.QUIET)
    print_error("visible")
    captured = capsys.readouterr()
    assert "visible" in captured.out


# --- Verbosity: print_summary (always renders) ---


def test_print_summary_renders_when_quiet(capsys):
    """print_summary() always renders, even when QUIET."""
    set_verbosity(Verbosity.QUIET)
    print_summary("pass", "5 passed", 5)
    captured = capsys.readouterr()
    assert "5 passed" in captured.out


# --- Verbosity: print_table (always renders) ---


def test_print_table_renders_when_quiet(capsys):
    """print_table() always renders, even when QUIET."""
    set_verbosity(Verbosity.QUIET)
    table = Table(title="Test")
    table.add_column("Name")
    table.add_row("Alice")
    print_table(table)
    captured = capsys.readouterr()
    assert "Alice" in captured.out


# --- Verbosity: print_verbose ---


def test_print_verbose_renders_when_verbose(capsys):
    """print_verbose() renders when verbosity is VERBOSE."""
    set_verbosity(Verbosity.VERBOSE)
    print_verbose("debug info")
    captured = capsys.readouterr()
    assert "debug info" in captured.out


def test_print_verbose_suppressed_when_default(capsys):
    """print_verbose() produces no output when verbosity is DEFAULT."""
    print_verbose("debug info")
    captured = capsys.readouterr()
    assert captured.out == ""


def test_print_verbose_suppressed_when_quiet(capsys):
    """print_verbose() produces no output when verbosity is QUIET."""
    set_verbosity(Verbosity.QUIET)
    print_verbose("debug info")
    captured = capsys.readouterr()
    assert captured.out == ""


# --- Verbosity: print_always (renders even when QUIET) ---


def test_print_always_renders_when_quiet(capsys):
    """print_always() renders even when verbosity is QUIET."""
    set_verbosity(Verbosity.QUIET)
    try:
        print_always("replay with --seed 42")
        captured = capsys.readouterr()
    finally:
        # The level is module-global; leaking QUIET would silence the
        # assertions of every later test in this file.
        set_verbosity(Verbosity.DEFAULT)

    assert "replay with --seed 42" in captured.out


def test_print_always_renders_when_default(capsys):
    """print_always() renders normally when verbosity is DEFAULT."""
    print_always("visible")
    captured = capsys.readouterr()
    assert "visible" in captured.out


# --- JSON mode: routes human output to stderr, captures warnings ---


def test_json_mode_routes_messages_to_stderr(capsys):
    """FR-2: no human-readable text reaches stdout in JSON mode."""
    from gd_tools.json_envelope import set_json_mode

    set_json_mode(True)
    print_success("done")
    print_error("failed")
    print_warning("stale")
    print_info("fyi")
    print_summary("pass", "5 passed")
    captured = capsys.readouterr()
    assert captured.out == ""
    for text in ("[OK] done", "[FAIL] failed", "stale", "fyi", "5 passed"):
        assert text in captured.err
    assert "\x1b[" not in captured.err


def test_json_mode_captures_warnings(capsys):
    """Warnings are both written to stderr and stored for the envelope."""
    from gd_tools.json_envelope import drain_warnings, set_json_mode

    set_json_mode(True)
    print_warning("stale addon")
    print_info("a note")
    assert "stale addon" in capsys.readouterr().err
    assert drain_warnings() == ["stale addon", "a note"]


def test_json_mode_skips_table(capsys):
    """Rich tables are human-only and are not rendered in JSON mode."""
    from gd_tools.json_envelope import set_json_mode

    set_json_mode(True)
    table = Table(title="Test")
    table.add_column("Name")
    table.add_row("Alice")
    print_table(table)
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""
