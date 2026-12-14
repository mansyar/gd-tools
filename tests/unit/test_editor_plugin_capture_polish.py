"""Regression tests for the editor plugin pipe capture and dock polish.

Phase 2 replaces the detached process runner with pipe-based output capture,
adds stale-artifact gating and rich diagnostics, resolves the CLI from three
sources, and polishes the dock UX. The editor scripts are GDScript nodes that
need a running editor to execute, so this module keeps faithful Python ports
of their pure helpers, asserts the ports on representative inputs, and guards
the real GDScript sources against silently drifting away from the tested
behavior. Headless Godot execution of the real scripts is Phase 3 scope.
"""

from __future__ import annotations

import configparser
import re
from pathlib import Path

import pytest

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib

pytestmark = pytest.mark.unit

SRC = (
    Path(__file__).resolve().parents[2]
    / "src"
    / "gd_tools"
    / "addons"
    / "gd-tools-editor"
)
DOCK = SRC / "dock.gd"
PLUGIN = SRC / "plugin.gd"
OVERLAY = SRC / "coverage_overlay.gd"
PLUGIN_CFG = SRC / "plugin.cfg"
PYPROJECT = Path(__file__).resolve().parents[2] / "pyproject.toml"

VENV_CANDIDATES = (
    ".venv/bin/gd-tools",
    ".venv/Scripts/gd-tools.exe",
    "venv/bin/gd-tools",
    "venv/Scripts/gd-tools.exe",
)


# ---------------------------------------------------------------------------
# Faithful ports of the GDScript helpers under test
# ---------------------------------------------------------------------------


def gd_escape_bbcode(text: str) -> str:
    """Port of ``dock.gd::_escape_bbcode``: escape literal ``[`` tags."""
    return text.replace("[", "[lb]")


def gd_resolve_cli(
    settings_value: str, existing: set[str], on_path: str
) -> str:
    """Port of the pure decision part of ``_resolve_cli_executable``."""
    if settings_value and settings_value in existing:
        return settings_value
    for candidate in VENV_CANDIDATES:
        if candidate in existing:
            return candidate
    return on_path


def gd_append_available_lines(
    accumulated: str,
    partial: str,
    reads: list[tuple[str, int]],
    limit: int = 256,
) -> tuple[str, str, int]:
    """Port of ``dock.gd::_append_available_lines`` for one drain frame.

    Each read pairs a line with its ``FileAccess.get_error()`` code. An OK
    code means a complete line -- even an empty one, which is a real blank
    line and must be preserved. A non-OK code that still returned text is an
    unterminated line, buffered in ``partial`` instead of being dropped (N1).
    A negative limit drains everything.
    """
    consumed = 0
    for line, error in reads:
        if limit >= 0 and consumed >= limit:
            break
        if error == 0:
            accumulated += partial + line + "\n"
            partial = ""
            consumed += 1
            continue
        if line:
            partial += line
            consumed += 1
            continue
        break
    return accumulated, partial, consumed


def gd_flush_partial(accumulated: str, partial: str) -> str:
    """Port of ``dock.gd::_flush_stream_partials`` for one stream."""
    return accumulated + partial + "\n" if partial else accumulated


def gd_should_render_failure(
    cancelled: bool, fresh: bool, index_status: str, exit_code: int
) -> bool:
    """Port of ``dock.gd::_on_run_finished``'s early-failure guard (F3).

    ``exit_code`` is deliberately ignored: a fresh "failed" run must still
    render its results even when the CLI exited nonzero.
    """
    return (
        cancelled
        or not fresh
        or index_status in ("error", "incomplete", "cancelled")
    )


def gd_all_tests_passed(
    failed: int, exit_code: int, has_summary: bool = True
) -> bool:
    """Port of the ``dock.gd::_render_results`` success header gate.

    An empty summary has no failures, so it must not claim success (N3).
    """
    return has_summary and failed == 0 and exit_code == 0


def gd_stale_banner_forward(stale: bool) -> bool | None:
    """Port of ``plugin.gd::_on_resource_saved``'s banner call (F5).

    A non-stale save forwards nothing: it must never clear a banner that
    another (covered) resource made stale.
    """
    return True if stale else None


def gd_toml_scalar(raw: str) -> str:
    """Port of ``dock.gd::_toml_scalar``: decode one TOML scalar (F4, N2)."""
    value = raw.strip()
    if len(value) >= 2 and value[0] in ('"', "'"):
        quote = value[0]
        closing = value.find(quote, 1)
        return value[1:closing] if closing > 0 else ""
    comment = value.find("#")
    if comment >= 0:
        value = value[:comment].strip()
    return value


def gd_coverage_dir_from_toml(text: str, fallback: str) -> str:
    """Port of ``dock.gd::_coverage_dir``'s minimal TOML line reader (F4)."""
    section = ""
    configured = ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("["):
            close = line.find("]")
            if close > 0:
                section = line[1:close].strip()
                continue
        if section != "coverage":
            continue
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key.strip() != "output_dir":
            continue
        configured = gd_toml_scalar(value)
        break
    directory = configured.rstrip("/")
    if not directory:
        return fallback
    if directory.startswith(("res://", "user://")):
        return directory
    return "res://" + directory.removeprefix("./")


def gd_artifacts_fresh(
    launch_path: str,
    launch_mtime: int,
    current_path: str,
    current_mtime: int,
) -> bool:
    """Port of ``dock.gd::_artifacts_are_fresh``."""
    if not current_path:
        return False
    if current_path != launch_path:
        return True
    return current_mtime > launch_mtime


def gd_coverage_fresh(
    launch_mtime: int, current_mtime: int, exists: bool
) -> bool:
    """Port of ``dock.gd::_coverage_is_fresh``."""
    if not exists:
        return False
    return current_mtime > launch_mtime


def gd_format_diagnostics(index: dict, exit_code: int) -> list[str]:
    """Port of ``dock.gd::_format_diagnostics`` (pre-BBCode-escaping)."""
    lines: list[str] = []
    if exit_code != 0:
        lines.append(f"CLI exited with code {exit_code}.")
    if str(index.get("status", "")) == "error":
        lines.append("Run status: error")
    preflight = index.get("preflight", {})
    if isinstance(preflight, dict):
        result_path = str(preflight.get("result", ""))
        if result_path:
            lines.append(f"Preflight result: {result_path}")
    omitted = index.get("omitted", [])
    if isinstance(omitted, list) and omitted:
        lines.append(f"Omitted coverage targets: {len(omitted)}")
    skipped = sum(
        1
        for suite in index.get("suites", [])
        if str(suite.get("fail_fast", "")) == "skipped"
    )
    if skipped:
        lines.append(f"Skipped suites (fail-fast): {skipped}")
    return lines


# ---------------------------------------------------------------------------
# FR-3 / AC-3: pipe capture, Stop, and unload cleanup
# ---------------------------------------------------------------------------


def test_bbcode_brackets_render_literally():
    """Dynamic text uses RichTextLabel's [lb] escape, not a backslash."""
    assert gd_escape_bbcode("Array[int] failure") == "Array[lb]int] failure"
    assert gd_escape_bbcode("[[b]]") == "[lb][lb]b]]"
    assert gd_escape_bbcode("no brackets") == "no brackets"


def test_pipe_drain_is_bounded_and_accumulates():
    """A burst is consumed across frames; blank lines survive, EOF ends it."""
    acc, partial, consumed = gd_append_available_lines(
        "", "", [("a", 0), ("", 0), ("c", 0), ("", 18)]
    )
    assert (acc, partial, consumed) == ("a\n\nc\n", "", 3)

    # ERR_BUSY (no data right now) ends the frame without losing later data.
    acc, partial, consumed = gd_append_available_lines(
        acc, partial, [("", 14), ("later", 0)]
    )
    assert (acc, partial, consumed) == ("a\n\nc\n", "", 0)
    acc, partial, consumed = gd_append_available_lines(
        acc, partial, [("later", 0)], limit=-1
    )
    assert (acc, partial, consumed) == ("a\n\nc\nlater\n", "", 1)

    burst = [(f"line-{i}", 0) for i in range(500)] + [("", 18)]
    acc, partial, consumed = gd_append_available_lines("", "", burst)
    assert consumed == 256
    assert acc.endswith("line-255\n")

    # The remainder is drained by the final unbounded pass without loss.
    acc, partial, consumed = gd_append_available_lines(
        acc, partial, burst[256:], limit=-1
    )
    assert consumed == 244
    assert acc.count("line-") == 500


def test_pipe_drain_keeps_unterminated_lines():
    """A line with no newline is buffered, not dropped (N1)."""
    # A final line at EOF: text returned with ERR_FILE_EOF.
    acc, partial, consumed = gd_append_available_lines(
        "", "", [("first", 0), ("", 0), ("tail", 18)]
    )
    # Two complete lines (the blank one included) plus the buffered tail.
    assert (acc, partial, consumed) == ("first\n\n", "tail", 3)
    assert gd_flush_partial(acc, partial) == "first\n\ntail\n"

    # A partial live write, completed by the next read.
    acc, partial, consumed = gd_append_available_lines("", "", [("part1", 14)])
    assert (acc, partial, consumed) == ("", "part1", 1)
    acc, partial, consumed = gd_append_available_lines(
        acc, partial, [("part2", 0)]
    )
    assert (acc, partial, consumed) == ("part1part2\n", "", 1)

    # A partial write followed by no data keeps both halves pending.
    acc, partial, consumed = gd_append_available_lines("", "", [("par", 14)])
    acc, partial, consumed = gd_append_available_lines(
        acc, partial, [("tial", 14)]
    )
    assert (acc, partial) == ("", "partial")
    assert gd_flush_partial(acc, partial) == "partial\n"


def test_fresh_failed_run_renders_results_despite_nonzero_exit():
    """A nonzero exit code alone must not suppress fresh results (F3)."""
    assert gd_should_render_failure(False, True, "failed", 1) is False
    assert gd_should_render_failure(False, True, "passed", 1) is False
    assert gd_should_render_failure(True, True, "passed", 0) is True
    assert gd_should_render_failure(False, False, "passed", 0) is True
    for status in ("error", "incomplete", "cancelled"):
        assert gd_should_render_failure(False, True, status, 0) is True


def test_success_header_needs_zero_failures_and_zero_exit():
    """An empty diagnostics list is not proof that tests passed (F6, N3)."""
    assert gd_all_tests_passed(0, 0) is True
    assert gd_all_tests_passed(1, 0) is False
    assert gd_all_tests_passed(0, 1) is False
    assert gd_all_tests_passed(0, 0, has_summary=False) is False


def test_dock_source_spawns_with_execute_with_pipe_and_drains_in_process():
    """dock.gd never detaches a process and never reads pipes in a signal."""
    source = DOCK.read_text(encoding="utf-8")
    assert "OS.execute_with_pipe(" in source
    assert "OS.create_process(" not in source
    assert "OS.execute_with_pipe(executable, args, false)" in source
    assert '"stdio"' in source and '"stderr"' in source
    assert "func _process(" in source
    process_fn = source.split("func _process(")[1].split("\n\n##")[0]
    assert "_drain_pipes()" in process_fn
    assert "_drain_pipes(-1)" in process_fn
    assert "OS.is_process_running(" in process_fn
    drain_fn = source.split("func _append_available_lines(")[1].split(
        "\n\nfunc "
    )[0]
    assert "get_line()" in drain_fn
    assert "get_error()" in drain_fn
    assert "_stream_partials[" in drain_fn
    assert "_flush_stream_partials()" in source
    assert "MAX_LINES_PER_FRAME" in drain_fn


def test_stop_button_and_unload_cleanup_are_wired():
    """Stop cancels the child; plugin teardown terminates it too."""
    dock = DOCK.read_text(encoding="utf-8")
    assert "func _on_stop_pressed()" in dock
    assert "OS.kill(_process_id)" in dock
    assert "func terminate_running_process()" in dock

    plugin = PLUGIN.read_text(encoding="utf-8")
    exit_fn = plugin.split("func _exit_tree() -> void:")[1].split("\n\nfunc ")[
        0
    ]
    assert "terminate_running_process" in exit_fn
    assert "queue_free" in exit_fn


# ---------------------------------------------------------------------------
# FR-4 / AC-4: stale-artifact guard and rich diagnostics
# ---------------------------------------------------------------------------


def test_stale_artifact_guard_rejects_prior_run_data():
    """Only a newly written index/coverage file may be rendered."""
    stale = ("res://.gd-tools/artifacts/old/artifacts.json", 100)
    fresh = ("res://.gd-tools/artifacts/new/artifacts.json", 200)

    assert gd_artifacts_fresh(*stale, *stale) is False  # same mtime
    assert gd_artifacts_fresh(*stale, *fresh) is True  # new run id
    assert gd_artifacts_fresh(*stale, stale[0], 101) is True  # rewritten
    assert gd_artifacts_fresh(*stale, "", 0) is False  # nothing present

    assert gd_coverage_fresh(100, 100, True) is False
    assert gd_coverage_fresh(100, 101, True) is True
    assert gd_coverage_fresh(0, 101, True) is True  # newly created
    assert gd_coverage_fresh(0, 0, False) is False


def test_diagnostics_cover_exit_error_preflight_omitted_and_skipped():
    """Every diagnosed condition is surfaced exactly once."""
    index = {
        "status": "error",
        "preflight": {"result": "preflight.result.json"},
        "omitted": [{"path": "a.gd", "reason": "parse"}],
        "suites": [{"fail_fast": "skipped"}],
    }
    assert gd_format_diagnostics(index, 2) == [
        "CLI exited with code 2.",
        "Run status: error",
        "Preflight result: preflight.result.json",
        "Omitted coverage targets: 1",
        "Skipped suites (fail-fast): 1",
    ]
    assert gd_format_diagnostics({}, 0) == []


def test_dock_source_gates_stale_artifacts_before_rendering():
    """The success path is unreachable for early failures or stale files."""
    source = DOCK.read_text(encoding="utf-8")
    for token in (
        "_launch_index_path",
        "_launch_index_mtime",
        "_launch_coverage_mtime",
        "func _snapshot_launch()",
        "func _artifacts_are_fresh()",
        "func _coverage_is_fresh()",
        "func _format_diagnostics(",
        '"fail_fast"',
        '"omitted"',
        '"preflight"',
        '"status"',
    ):
        assert token in source
    assert "var fresh := _artifacts_are_fresh()" in source
    finished = source.split("func _on_run_finished(")[1].split("\n\nfunc ")[0]
    assert "not fresh" in finished
    assert "index_status in" in finished
    for status in ("error", "incomplete", "cancelled"):
        assert f'"{status}"' in finished
    assert "exit_code != 0" not in finished
    assert "exit_code" in finished  # still surfaced in diagnostics
    assert "_coverage_is_fresh()" in finished
    assert "_read_coverage_summary()" in finished
    assert "coverage_updated.emit()" in finished
    assert 'status == "error"' in source


# ---------------------------------------------------------------------------
# FR-5 / AC-5: CLI executable resolution
# ---------------------------------------------------------------------------


def test_cli_resolution_precedence():
    """EditorSettings override, then venv, then PATH, then empty."""
    assert gd_resolve_cli(
        "C:/tools/gd-tools.exe", {"C:/tools/gd-tools.exe"}, "p"
    ) == ("C:/tools/gd-tools.exe")
    assert (
        gd_resolve_cli("", {VENV_CANDIDATES[1]}, "on-path")
        == VENV_CANDIDATES[1]
    )
    assert gd_resolve_cli("missing", set(), "on-path") == "on-path"
    assert gd_resolve_cli("", set(), "") == ""
    # A stale override that no longer exists must not win over a real venv.
    assert (
        gd_resolve_cli("gone", {VENV_CANDIDATES[0]}, "p") == VENV_CANDIDATES[0]
    )


def test_dock_source_resolves_cli_from_three_sources():
    """All documented resolution sources appear in the real dock script."""
    source = DOCK.read_text(encoding="utf-8")
    assert 'const EDITOR_SETTING_CLI_PATH := "gd_tools/cli_path"' in source
    assert "get_editor_settings()" in source
    assert "get_setting(" in source
    assert "OS.find_executable(CLI_NAME)" not in source  # removed in 4.7
    assert 'OS.get_environment("PATH")' in source
    assert "func _find_on_path()" in source
    for candidate in VENV_CANDIDATES:
        assert f'"{candidate}"' in source
    assert "MISSING_CLI_MESSAGE" in source


# ---------------------------------------------------------------------------
# FR-6 / AC-6: dock layout, resource_saved wiring, and version bump
# ---------------------------------------------------------------------------


def test_dock_source_has_polished_layout_and_selectable_output():
    """Margin/full-rect layout, selectable labels, Stop and log widgets."""
    source = DOCK.read_text(encoding="utf-8")
    assert "MarginContainer.new()" in source
    assert "Control.PRESET_FULL_RECT" in source
    assert "selection_enabled = true" in source
    assert "_escape_bbcode(" in source
    assert "_log_label" in source
    assert "_stop_button" in source
    assert "_stale_label" in source
    assert "func set_stale_indicator(" in source


def test_resource_saved_wires_plugin_to_overlay_and_dock():
    """The plugin forwards resource_saved to stale-aware consumers."""
    plugin = PLUGIN.read_text(encoding="utf-8")
    assert "resource_saved.connect(" in plugin
    assert "func _on_resource_saved(" in plugin
    assert "is_stale_for_resource" in plugin
    saved = plugin.split("func _on_resource_saved(")[1].split("\n\nfunc ")[0]
    assert "set_stale_indicator(true)" in saved
    # An unrelated save must never forward "false" and clear the banner (F5).
    assert "set_stale_indicator(false)" not in saved
    assert "stale" in saved
    # A covered save raises the banner; an unrelated save forwards nothing.
    assert gd_stale_banner_forward(True) is True
    assert gd_stale_banner_forward(False) is None

    overlay = OVERLAY.read_text(encoding="utf-8")
    assert "func on_resource_saved(" in overlay
    assert "func is_stale_for_resource(" in overlay
    assert "STALE_ALPHA_FACTOR" in overlay


@pytest.mark.parametrize(
    "text",
    [
        "Array[int]",
        "[b]not bold[/b]",
        "a [color=red] tag",
    ],
)
def test_escaped_dynamic_text_is_inert_bbcode(text: str):
    """Only the [lb] escape remains; it cannot open a real BBCode tag."""
    escaped = gd_escape_bbcode(text)
    # "[lb]" is RichTextLabel's literal-bracket escape and round-trips
    # through get_parsed_text(); any other "[word" would be an injected tag.
    assert re.search(r"\[(?!lb\])[A-Za-z]", escaped) is None


def test_plugin_cfg_version_matches_project_version():
    """The bundled plugin advertises the same version as the distribution."""
    cfg = configparser.ConfigParser()
    cfg.read(PLUGIN_CFG, encoding="utf-8")
    plugin_version = cfg["plugin"]["version"].strip('"')
    assert plugin_version == "0.10.0"

    with PYPROJECT.open("rb") as handle:
        project = tomllib.load(handle)
    assert project["project"]["version"] == plugin_version


# ---------------------------------------------------------------------------
# Phase R1: gd-tools.toml output_dir parsing, BBCode escape and result gates
# ---------------------------------------------------------------------------


def test_coverage_dir_toml_parser_handles_comments_and_quoting():
    """Only [coverage] output_dir counts; comments and quotes are ignored."""
    fallback = "res://.gd-tools/coverage"
    toml = (
        '"$schema" = "https://json.schemastore.org/gd-tools.json"\n'
        "# output_dir = 'res://ignored/comment'\n"
        "\n"
        "[coverage]\n"
        "output_dir = '.gd-tools/reports/coverage/'\n"
    )
    assert tomllib.loads(toml)["coverage"]["output_dir"].rstrip("/") == (
        ".gd-tools/reports/coverage"
    )
    assert gd_coverage_dir_from_toml(toml, fallback) == (
        "res://.gd-tools/reports/coverage"
    )

    # Double quotes, a res:// path and an inline comment all work too.
    assert (
        gd_coverage_dir_from_toml(
            '[coverage]\noutput_dir = "res://coverage/data" # keep\n', fallback
        )
        == "res://coverage/data"
    )
    assert (
        gd_coverage_dir_from_toml(
            '[coverage]\noutput_dir = "user://coverage"\n', fallback
        )
        == "user://coverage"
    )

    # A key outside [coverage] and a malformed value both fall back.
    assert (
        gd_coverage_dir_from_toml(
            'output_dir = "res://elsewhere"\n[other]\noutput_dir = "x"\n',
            fallback,
        )
        == fallback
    )
    assert (
        gd_coverage_dir_from_toml(
            "[coverage]\noutput_dir = 'unterminated\n", fallback
        )
        == fallback
    )

    # N2: an inline comment ending with the value's own quote character must
    # not confuse the closing-quote scan, and a section header may carry a
    # trailing comment.
    assert (
        gd_coverage_dir_from_toml(
            "[coverage] # the coverage block\n"
            'output_dir = "res://custom" # "docs"\n',
            fallback,
        )
        == "res://custom"
    )


def test_dock_uses_toml_line_reader_instead_of_configfile():
    """Both coverage dir readers must parse TOML, not ConfigFile (F4)."""
    for script in (DOCK, OVERLAY):
        source = script.read_text(encoding="utf-8")
        assert "ConfigFile.new()" not in source
        assert "config.get_value(" not in source
        assert "func _toml_scalar(" in source
        coverage_fn = source.split("func _coverage_dir(")[1].split("\n\nfunc ")[
            0
        ]
        assert "FileAccess.open(CONFIG_PATH" in coverage_fn
        assert 'begins_with("#")' in coverage_fn
        assert 'section != "coverage"' in coverage_fn
        assert '"output_dir"' in coverage_fn


def test_dock_source_gates_success_header_on_result():
    """'All tests passed' requires zero failures and exit code zero (F6)."""
    source = DOCK.read_text(encoding="utf-8")
    render_fn = source.split("func _render_results(")[1].split("\n\nfunc ")[0]
    assert "All tests passed." in render_fn
    assert "failed == 0 and exit_code == 0" in render_fn
    assert "diagnostics.is_empty()" not in render_fn
