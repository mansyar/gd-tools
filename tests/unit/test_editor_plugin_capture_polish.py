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
    return text.replace("[", "\\[")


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
    accumulated: str, lines: list[str], limit: int = 256
) -> tuple[str, int]:
    """Port of ``dock.gd::_append_available_lines`` for one drain frame."""
    consumed = 0
    for line in lines:
        if consumed >= limit:
            break
        if line == "":
            break
        accumulated += line + "\n"
        consumed += 1
    return accumulated, consumed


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
    """Dynamic text cannot inject RichTextLabel BBCode tags."""
    assert gd_escape_bbcode("Array[int] failure") == "Array\\[int] failure"
    assert gd_escape_bbcode("[[b]]") == "\\[\\[b]]"
    assert gd_escape_bbcode("no brackets") == "no brackets"


def test_pipe_drain_is_bounded_and_accumulates():
    """A burst is consumed across frames; empty reads end a frame."""
    acc, consumed = gd_append_available_lines("", ["a", "b", "c", ""])
    assert (acc, consumed) == ("a\nb\nc\n", 3)

    acc, consumed = gd_append_available_lines(acc, ["", "ignored"])
    assert (acc, consumed) == ("a\nb\nc\n", 0)

    burst = [f"line-{i}" for i in range(500)]
    acc, consumed = gd_append_available_lines("", burst)
    assert consumed == 256
    assert acc.endswith("line-255\n")

    # The remainder is drained on the next frame without loss.
    acc, consumed = gd_append_available_lines(acc, burst[256:])
    assert consumed == 244
    assert acc.count("line-") == 500


def test_dock_source_spawns_with_execute_with_pipe_and_drains_in_process():
    """dock.gd never detaches a process and never reads pipes in a signal."""
    source = DOCK.read_text(encoding="utf-8")
    assert "OS.execute_with_pipe(" in source
    assert "OS.create_process(" not in source
    assert '"stdio"' in source and '"stderr"' in source
    assert "func _process(" in source
    process_fn = source.split("func _process(")[1].split("\n\n##")[0]
    assert "_drain_pipes()" in process_fn
    assert "OS.is_process_running(" in process_fn
    drain_fn = source.split("func _append_available_lines(")[1].split(
        "\n\nfunc "
    )[0]
    assert "get_line()" in drain_fn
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
    assert 'index_status == "error"' in source
    finished = source.split("func _on_run_finished(")[1].split("\n\nfunc ")[0]
    assert "not fresh" in finished
    assert "_coverage_is_fresh()" in finished
    assert "_read_coverage_summary()" in finished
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
    assert "set_stale_indicator(" in plugin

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
    """No dynamic string can open a BBCode tag after escaping."""
    escaped = gd_escape_bbcode(text)
    assert re.search(r"(?<!\\)\[[A-Za-z]", escaped) is None


def test_plugin_cfg_version_matches_project_version():
    """The bundled plugin advertises the same version as the distribution."""
    cfg = configparser.ConfigParser()
    cfg.read(PLUGIN_CFG, encoding="utf-8")
    plugin_version = cfg["plugin"]["version"].strip('"')
    assert plugin_version == "0.10.0"

    with PYPROJECT.open("rb") as handle:
        project = tomllib.load(handle)
    assert project["project"]["version"] == plugin_version
