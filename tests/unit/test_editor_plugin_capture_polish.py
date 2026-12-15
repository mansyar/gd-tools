"""Regression tests for the editor plugin pipe capture and dock polish.

Phase 2 replaces the detached process runner with pipe-based output capture,
adds stale-artifact gating and rich diagnostics, resolves the CLI from three
sources, and polishes the dock UX. The editor scripts are GDScript nodes that
need a running editor to execute, so this module keeps faithful Python ports
of their pure helpers, asserts the ports on representative inputs, and guards
the real GDScript sources against silently drifting away from the tested
behavior. Headless Godot execution of the real scripts is Phase 3 scope.

Review round R1 covers Suite > Test tree correctness: real-artifact manifest
script lookup, surfaced suite counts, filesystem paths for CLI arguments,
sibling-prefix rejection, single-parse completion, and reset of the run mode
on early or cancelled completions. The ports below mirror those fixes.
"""

from __future__ import annotations

import configparser
import re
from pathlib import Path

import pytest

from gd_tools.file_discovery import discover_gd_files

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


# --- Phase 1: Suite > Test tree model and click-to-jump target resolution ---


def gd_status_bucket(status: str) -> str:
    """Port of ``dock.gd::_status_bucket``."""
    if status == "passed":
        return "passed"
    if status in ("failed", "error", "timeout", "crashed"):
        return "failed"
    if status in ("skipped", "pending"):
        return "skipped"
    return ""


def gd_suite_script_from_manifest(manifest: dict, suite_name: str) -> str:
    """Port of ``dock.gd::_suite_script_from_manifest`` (F2)."""
    for suite in manifest.get("suites", []):
        if not isinstance(suite, dict):
            continue
        script = str(suite.get("path", ""))
        if not script:
            continue
        if not suite_name or str(suite.get("name", "")) == suite_name:
            return script
    return ""


def gd_suite_scripts_from_artifacts(
    index: dict,
    manifests: dict[str, dict] | None = None,
    preflight: dict | None = None,
) -> dict[str, str]:
    """Port of ``dock.gd::_suite_scripts_from_artifacts`` (F2).

    ``manifests`` maps each index ``manifest`` path to its parsed JSON so the
    port stays pure; ``preflight`` is the optional fallback result.
    """
    manifests = manifests or {}
    preflight = preflight or {}
    scripts: dict[str, str] = {}
    for entry in index.get("suites", []):
        name = str(entry.get("suite", ""))
        script = str(entry.get("script", ""))
        if not script:
            script = gd_suite_script_from_manifest(
                manifests.get(str(entry.get("manifest", "")), {}), name
            )
        if not script:
            script = gd_suite_script_from_manifest(preflight, name)
        if script:
            scripts[name] = script
    return scripts


def gd_build_test_tree_model(
    index: dict,
    suite_results: dict,
    suite_scripts: dict | None = None,
) -> list[dict]:
    """Port of ``dock.gd::_build_test_tree_model`` (FR-1, AC-1, F2)."""
    suite_scripts = suite_scripts or {}
    model: list[dict] = []
    for entry in index.get("suites", []):
        result = suite_results.get(str(entry.get("result", "")), {})
        if not result:
            continue
        counts = {"passed": 0, "failed": 0, "skipped": 0}
        duration = 0.0
        tests = []
        for test in result.get("tests", []):
            status = str(test.get("status", ""))
            bucket = gd_status_bucket(status)
            if bucket in counts:
                counts[bucket] += 1
            test_duration = float(test.get("duration_seconds", 0.0))
            duration += test_duration
            tests.append(
                {
                    "name": str(test.get("name", "?")),
                    "suite": str(test.get("suite", entry.get("suite", "?"))),
                    "status": status,
                    "duration": test_duration,
                    "message": str(test.get("message", "")),
                    "first_failure_message": str(
                        test.get("first_failure_message", "")
                    ),
                    "diagnostics": test.get("diagnostics", {}),
                }
            )
        if counts["failed"] > 0:
            suite_status = "failed"
        elif counts["passed"] > 0:
            suite_status = "passed"
        elif counts["skipped"] > 0:
            suite_status = "skipped"
        else:
            suite_status = "empty"
        suite_name = str(entry.get("suite", result.get("suite", "?")))
        script = str(entry.get("script", result.get("path", "")))
        if not script:
            script = str(suite_scripts.get(suite_name, ""))
        model.append(
            {
                "name": suite_name,
                "script": script,
                "status": suite_status,
                "passed": counts["passed"],
                "failed": counts["failed"],
                "skipped": counts["skipped"],
                "duration": duration,
                "tests": tests,
            }
        )
    return model


def gd_is_path_char(character: str) -> bool:
    """Port of the explicit path-character test in dock.gd."""
    if "a" <= character <= "z" or "A" <= character <= "Z":
        return True
    if "0" <= character <= "9":
        return True
    return character in ("/", "\\", ":", ".", "-", "_", "~")


def gd_is_digit_char(character: str) -> bool:
    """Port of ``dock.gd::_is_digit_char``."""
    return "0" <= character <= "9"


def gd_extract_location(text: str) -> dict:
    """Port of ``dock.gd::_extract_location``: find ``<path>.gd:<line>``."""
    search_from = 0
    while search_from < len(text):
        marker = text.find(".gd", search_from)
        if marker < 0:
            break
        colon = marker + 3
        if colon < len(text) and text[colon] == ":":
            digit_start = colon + 1
            cursor = digit_start
            while cursor < len(text) and gd_is_digit_char(text[cursor]):
                cursor += 1
            if cursor > digit_start:
                line = int(text[digit_start:cursor])
                start = marker
                while start > 0 and gd_is_path_char(text[start - 1]):
                    start -= 1
                path = text[start : marker + 3]
                if path:
                    return {"path": path, "line": line}
                search_from = cursor
            else:
                search_from = marker + 3
        else:
            search_from = marker + 3
    return {"path": "", "line": 0}


def gd_location_from_diagnostics(value: object) -> dict:
    """Port of ``dock.gd::_location_from_diagnostics`` (F10)."""
    if isinstance(value, dict):
        path = ""
        line = 0
        for key in ("file", "source", "path", "script"):
            if key in value:
                path = str(value[key])
                break
        for key in ("line", "line_number", "source_line"):
            if key in value:
                line = int(value[key])
                break
        if path and line > 0:
            return {"path": path, "line": line}
        for item in value.values():
            found = gd_location_from_diagnostics(item)
            if found:
                return found
    elif isinstance(value, (list, tuple)):
        for item in value:
            found = gd_location_from_diagnostics(item)
            if found:
                return found
    return {}


def gd_normalize_script_path(raw: str, project_root: str) -> str:
    """Port of ``dock.gd::_normalize_script_path`` (Windows/POSIX paths)."""
    path = raw.strip().replace("\\", "/")
    if not path:
        return ""
    if path.startswith("res://"):
        return path
    if path.startswith("user://"):
        return ""
    if path.startswith("./"):
        path = path[2:]
    if not path.endswith(".gd"):
        return ""
    root = project_root.replace("\\", "/").rstrip("/")
    if path.startswith(root + "/"):
        path = path[len(root) + 1 :]
    elif path.startswith("/") or (len(path) >= 3 and path[1] == ":"):
        # A sibling sharing only the root prefix (F5) is out of project.
        return ""
    return "res://" + path.removeprefix("./")


def gd_method_line(source: str, method_name: str) -> int:
    """Port of ``dock.gd::_method_line`` (parameterized names stripped)."""
    name = method_name.strip()
    bracket = name.find("[")
    if bracket > 0:
        name = name[:bracket]
    if not name:
        return 0
    needle = f"func {name}("
    for index, line in enumerate(source.split("\n"), start=1):
        if line.strip().startswith(needle):
            return index
    return 0


def gd_parse_jump_target(
    failure: dict,
    fallback_script: str = "",
    script_source: str = "",
    project_root: str = "",
) -> dict:
    """Port of ``dock.gd::_parse_jump_target`` (FR-2, AC-2)."""
    found = gd_location_from_diagnostics(failure.get("diagnostics", {}))
    if not found:
        text = (
            str(failure.get("message", ""))
            + "\n"
            + str(failure.get("first_failure_message", ""))
        )
        found = gd_extract_location(text)
    if found:
        script = gd_normalize_script_path(
            str(found.get("path", "")), project_root
        )
        line = int(found.get("line", 0))
        if script and line > 0:
            return {"script": script, "line": line, "source": "diagnostic"}
    if not fallback_script:
        return {"script": "", "line": 0, "source": "none"}
    line = gd_method_line(script_source, str(failure.get("name", "")))
    if line <= 0:
        line = 1
    return {"script": fallback_script, "line": line, "source": "fallback"}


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


# ---------------------------------------------------------------------------
# Phase 1 / AC-1, AC-2: Suite > Test tree and click-to-jump
# ---------------------------------------------------------------------------

_TREE_INDEX = {
    "status": "failed",
    "suites": [
        {
            "suite": "MathSuite",
            "script": "res://test/test_math.gd",
            "result": "res://tree-fixtures/math.json",
        },
        {
            "suite": "StringSuite",
            "script": "res://test/test_string.gd",
            "result": "res://tree-fixtures/string.json",
        },
    ],
}
_TREE_RESULTS = {
    "res://tree-fixtures/math.json": {
        "suite": "MathSuite",
        "path": "res://test/test_math.gd",
        "tests": [
            {
                "suite": "MathSuite",
                "name": "test_add",
                "status": "passed",
                "duration_seconds": 0.1,
            },
            {
                "suite": "MathSuite",
                "name": "test_divide",
                "status": "failed",
                "duration_seconds": 0.25,
                "message": "res://test/test_math.gd:42 - expected 2 but got 3",
            },
            {
                "suite": "MathSuite",
                "name": "test_item[beta]",
                "status": "error",
                "duration_seconds": 0.05,
                "message": "assertion failed",
                "diagnostics": {"file": "res://test/test_math.gd", "line": 17},
            },
        ],
    },
    "res://tree-fixtures/string.json": {
        "suite": "StringSuite",
        "path": "res://test/test_string.gd",
        "tests": [
            {
                "suite": "StringSuite",
                "name": "test_trim",
                "status": "skipped",
                "duration_seconds": 0.0,
            },
        ],
    },
}
_MATH_SOURCE = (
    "extends Node\n\n"
    "func test_add():\n\tpass\n\n"
    "func test_divide():\n\tassert(true)\n\n"
    "func test_item(param):\n\tassert(true)\n"
)


def test_tree_model_populates_rollups_statuses_and_durations():
    """AC-1: suite rollups, per-test statuses, durations and messages."""
    model = gd_build_test_tree_model(_TREE_INDEX, _TREE_RESULTS)
    assert len(model) == 2
    math, string = model
    assert math["name"] == "MathSuite"
    assert math["script"] == "res://test/test_math.gd"
    assert math["status"] == "failed"
    assert (math["passed"], math["failed"], math["skipped"]) == (1, 2, 0)
    assert math["duration"] == pytest.approx(0.4)
    assert [(t["name"], t["status"]) for t in math["tests"]] == [
        ("test_add", "passed"),
        ("test_divide", "failed"),
        ("test_item[beta]", "error"),
    ]
    assert math["tests"][1]["message"] == (
        "res://test/test_math.gd:42 - expected 2 but got 3"
    )
    assert math["tests"][2]["diagnostics"] == {
        "file": "res://test/test_math.gd",
        "line": 17,
    }
    assert string["status"] == "skipped"
    assert (string["passed"], string["failed"], string["skipped"]) == (0, 0, 1)
    assert string["duration"] == 0.0


def test_tree_model_skips_missing_results():
    """A suite whose result JSON is absent yields no stale tree node."""
    index = {"suites": [{"suite": "X", "result": "res://missing.json"}]}
    assert gd_build_test_tree_model(index, {}) == []


def test_jump_target_resolves_inline_line_and_structured_diagnostics():
    """AC-2: res:// path + line from messages and structured diagnostics."""
    assert gd_parse_jump_target(
        {
            "name": "test_divide",
            "message": "res://test/test_math.gd:42 - expected 2 but got 3",
        }
    ) == {
        "script": "res://test/test_math.gd",
        "line": 42,
        "source": "diagnostic",
    }
    assert gd_parse_jump_target(
        {
            "name": "test_item[beta]",
            "message": "assertion failed",
            "diagnostics": {"file": "res://test/test_math.gd", "line": 17},
        }
    ) == {
        "script": "res://test/test_math.gd",
        "line": 17,
        "source": "diagnostic",
    }
    # Nested diagnostics arrays are searched as well.
    assert gd_location_from_diagnostics(
        {"frames": [{"source": "res://a.gd", "line_number": 8}]}
    ) == {"path": "res://a.gd", "line": 8}


@pytest.mark.parametrize(
    "raw, project_root, expected",
    [
        ("res://test/test_math.gd", "C:/proj", "res://test/test_math.gd"),
        ("test/test_math.gd", "C:/proj", "res://test/test_math.gd"),
        ("./test/test_math.gd", "C:/proj", "res://test/test_math.gd"),
        ("C:/proj/test/test_math.gd", "C:/proj", "res://test/test_math.gd"),
        ("C:\\proj\\test\\test_math.gd", "C:/proj", "res://test/test_math.gd"),
        ("/proj/test/test_math.gd", "/proj", "res://test/test_math.gd"),
        ("user://cache.gd", "C:/proj", ""),
        ("C:/elsewhere/test.gd", "C:/proj", ""),
        # F5: a sibling sharing only the root prefix is out of project.
        ("C:/proj-other/test.gd", "C:/proj", ""),
        ("C:\\proj-other\\test.gd", "C:/proj", ""),
    ],
)
def test_jump_path_normalization(raw, project_root, expected):
    """AC-2 edge: Windows/POSIX absolute paths and relative paths normalize."""
    assert gd_normalize_script_path(raw, project_root) == expected


def test_jump_fallback_strips_parameterized_suffix():
    """AC-2 edge: test_item[beta] falls back to func test_item line 9."""
    assert gd_method_line(_MATH_SOURCE, "test_item[beta]") == 9
    assert gd_method_line(_MATH_SOURCE, "test_missing") == 0
    assert gd_parse_jump_target(
        {"name": "test_item[beta]", "message": "no explicit location"},
        "res://test/test_math.gd",
        _MATH_SOURCE,
    ) == {
        "script": "res://test/test_math.gd",
        "line": 9,
        "source": "fallback",
    }
    assert (
        gd_parse_jump_target(
            {"name": "test_missing"}, "res://test/test_math.gd", _MATH_SOURCE
        )["line"]
        == 1
    )
    assert gd_parse_jump_target({}) == {
        "script": "",
        "line": 0,
        "source": "none",
    }


def test_extract_location_handles_text_without_digits():
    """A '.gd:' without a line number cannot stall the scanner."""
    assert gd_extract_location("see foo.gd: later") == {"path": "", "line": 0}
    assert gd_extract_location("no path here") == {"path": "", "line": 0}


_REAL_INDEX = {
    "suites": [
        {
            "suite": "MathSuite",
            "manifest": "res://real-fixtures/suite.manifest.json",
            "result": "res://real-fixtures/suite.result.json",
            "events": "res://real-fixtures/events.jsonl",
            "log": "res://real-fixtures/run.log",
        },
    ],
}
_REAL_MANIFEST = {
    "suites": [{"name": "MathSuite", "path": "res://test/test_math.gd"}],
}
_REAL_RESULT = {
    "suite": "MathSuite",
    "tests": [
        {
            "suite": "MathSuite",
            "name": "test_divide",
            "status": "failed",
            "duration_seconds": 0.25,
            "message": "res://test/test_math.gd:42 - expected 2 but got 3",
        },
        {
            "suite": "MathSuite",
            "name": "test_item[beta]",
            "status": "error",
            "duration_seconds": 0.05,
            "message": "assertion failed",
        },
    ],
}


def test_tree_derives_suite_script_from_real_manifest():
    """F2: real index entries carry no script; the manifest is authoritative."""
    assert "script" not in _REAL_INDEX["suites"][0]
    assert "path" not in _REAL_RESULT
    scripts = gd_suite_scripts_from_artifacts(
        _REAL_INDEX,
        {"res://real-fixtures/suite.manifest.json": _REAL_MANIFEST},
    )
    assert scripts == {"MathSuite": "res://test/test_math.gd"}
    model = gd_build_test_tree_model(
        _REAL_INDEX,
        {"res://real-fixtures/suite.result.json": _REAL_RESULT},
        scripts,
    )
    assert len(model) == 1
    assert model[0]["name"] == "MathSuite"
    assert model[0]["script"] == "res://test/test_math.gd"
    assert (model[0]["passed"], model[0]["failed"]) == (0, 2)
    assert gd_parse_jump_target(model[0]["tests"][0]) == {
        "script": "res://test/test_math.gd",
        "line": 42,
        "source": "diagnostic",
    }
    assert gd_parse_jump_target(
        model[0]["tests"][1], model[0]["script"], _MATH_SOURCE
    ) == {
        "script": "res://test/test_math.gd",
        "line": 9,
        "source": "fallback",
    }


def test_tree_falls_back_to_preflight_result_for_script():
    """F2: preflight.result.json supplies the script when no manifest exists."""
    index = {
        "suites": [
            {
                "suite": "MathSuite",
                "manifest": "",
                "result": "res://real-fixtures/suite.result.json",
            },
        ],
        "preflight": {"result": "res://real-fixtures/preflight.result.json"},
    }
    scripts = gd_suite_scripts_from_artifacts(index, {}, _REAL_MANIFEST)
    assert scripts == {"MathSuite": "res://test/test_math.gd"}


def test_globalized_cli_path_is_a_real_scannable_file(tmp_path):
    """F1: globalized res:// arguments point at a file discovery can scan."""
    script = tmp_path / "test_math.gd"
    script.write_text("extends GdToolsTest\n", encoding="utf-8")
    generated = gd_globalize_cli_path("res://test_math.gd", str(tmp_path))
    assert generated == str(script)
    assert discover_gd_files(generated) == [generated]
    assert gd_build_test_file_arguments(
        "res://test_math.gd", "extends GdToolsTest\n", str(tmp_path)
    ) == ["test", generated]


def test_dock_source_renders_tree_and_wires_click_to_jump():
    """FR-1/FR-2: interactive Tree, status styling, jump handler wiring."""
    source = DOCK.read_text(encoding="utf-8")
    for token in (
        "func _build_test_tree_model(",
        "func _parse_jump_target(",
        "func _normalize_script_path(",
        "func _extract_location(",
        "func _method_line(",
        "func _populate_tree_from_index(",
        "func _populate_tree(",
        "func _tree_suite_display(",
        "func _suite_scripts_from_artifacts(",
        "func _on_tree_item_activated(",
        "item_activated.connect(_on_tree_item_activated)",
        "EditorInterface.edit_script(",
        "TREE_STATUS_COLORS",
        "set_metadata(0,",
    ):
        assert token in source
    jump_fn = source.split("func _resolve_and_jump(")[1].split("\n\nfunc ")[0]
    assert "perform_navigation" in jump_fn
    assert "not perform_navigation" in jump_fn  # headless-safe resolution


def test_dock_source_clears_tree_on_launch_failure_and_empty_results():
    """Stale/failed clearing: no prior run's tree survives a bad launch."""
    source = DOCK.read_text(encoding="utf-8")
    assert "func _clear_tree()" in source
    for function_name in (
        "func _snapshot_launch()",
        "func _render_failure(",
        "func _render_results(",
    ):
        body = source.split(function_name)[1].split("\n\nfunc ")[0]
        assert "_clear_tree()" in body
    finished = source.split("func _on_run_finished(")[1].split("\n\nfunc ")[0]
    # F7: parsed results are loaded once and shared by summary and tree.
    assert "_load_suite_results(index)" in finished
    assert "_suite_scripts_from_artifacts(index)" in finished
    assert (
        "_populate_tree_from_index(index, suite_results, suite_scripts)"
        in finished
    )


# ---------------------------------------------------------------------------
# Phase 2 / FR-3, FR-4, FR-5: dock actions and non-test completion
# ---------------------------------------------------------------------------


def gd_is_test_script(script_path: str, script_source: str) -> bool:
    """Port of ``dock.gd::_is_test_script``."""
    if not script_path:
        return False
    if "extends GdToolsTest" in script_source:
        return True
    return script_path.rsplit("/", 1)[-1].startswith("test_")


def gd_globalize_cli_path(path: str, project_root: str = "") -> str:
    """Port of ``dock.gd::_globalize_cli_path`` (F1).

    ``project_root`` stands in for ``ProjectSettings.globalize_path("res://")``
    so the port stays pure. A non-``res://`` path is passed through unchanged.
    """
    if not path or not path.startswith("res://") or not project_root:
        return path
    return str(Path(project_root) / path[len("res://") :])


def gd_build_test_file_arguments(
    script_path: str,
    script_source: str,
    project_root: str = "",
) -> list[str]:
    """Port of ``dock.gd::_build_test_file_arguments`` (Run File, F1)."""
    if not gd_is_test_script(script_path, script_source):
        return []
    return ["test", gd_globalize_cli_path(script_path, project_root)]


def gd_build_selected_arguments(
    data: dict, project_root: str = ""
) -> list[str]:
    """Port of ``dock.gd::_build_selected_arguments`` (Run Selected, F1)."""
    kind = str(data.get("kind", ""))
    name = str(data.get("name", ""))
    script_path = str(data.get("script", ""))
    if kind == "suite" and name:
        return ["test", "--suite", name]
    if kind == "test" and name:
        return ["test", "--test", name]
    if script_path:
        return ["test", gd_globalize_cli_path(script_path, project_root)]
    return []


def gd_build_lint_arguments(path: str, project_root: str = "") -> list[str]:
    """Port of ``dock.gd::_build_lint_arguments`` (F1)."""
    return ["lint"] + (
        [gd_globalize_cli_path(path, project_root)] if path else []
    )


def gd_build_format_arguments(path: str, project_root: str = "") -> list[str]:
    """Port of ``dock.gd::_build_format_arguments`` (non-destructive, F1)."""
    return ["format", "--check"] + (
        [gd_globalize_cli_path(path, project_root)] if path else []
    )


def gd_non_test_status_text(mode: str, exit_code: int) -> str:
    """Port of ``dock.gd::_non_test_status_text``."""
    if exit_code == 0:
        return f"gd-tools {mode} completed successfully"
    return f"gd-tools {mode} exited with code {exit_code}"


def gd_non_test_result_text(mode: str, exit_code: int) -> str:
    """Port of ``dock.gd::_non_test_result_text``."""
    if exit_code == 0:
        return f"gd-tools {mode} found no issues."
    return f"gd-tools {mode} reported issues (exit {exit_code}). See log."


def _rooted(root: str, path: str) -> str:
    """OS-native filesystem path for a ``res://`` script under ``root``."""
    return str(Path(root) / path.removeprefix("res://"))


@pytest.mark.parametrize(
    ("path", "source", "expected"),
    [
        (
            "res://test/test_math.gd",
            "extends GdToolsTest\n",
            ["test", _rooted("C:/proj", "res://test/test_math.gd")],
        ),
        (
            "res://test/test_math.gd",
            "extends Node\n",
            ["test", _rooted("C:/proj", "res://test/test_math.gd")],
        ),
        ("res://subject.gd", "extends Node\n", []),
        ("", "extends GdToolsTest\n", []),
    ],
)
def test_gd_run_file_arguments_are_path_scoped_and_guarded(
    path, source, expected
):
    """FR-3/F1: Run File scopes to a real path and rejects non-test scripts."""
    assert gd_build_test_file_arguments(path, source, "C:/proj") == expected


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (
            {"kind": "suite", "name": "MathSuite", "script": "res://t.gd"},
            ["test", "--suite", "MathSuite"],
        ),
        (
            {"kind": "test", "name": "test_divide", "script": "res://t.gd"},
            ["test", "--test", "test_divide"],
        ),
        (
            {"kind": "test", "script": "res://t.gd"},
            ["test", _rooted("C:/proj", "res://t.gd")],
        ),
        ({}, []),
    ],
)
def test_gd_selected_arguments_use_suite_test_or_path(data, expected):
    """FR-3/F1: selectors are path-independent; the path fallback is real."""
    assert gd_build_selected_arguments(data, "C:/proj") == expected


def test_gd_lint_and_format_arguments_are_non_destructive():
    """FR-4/FR-5/F1: lint is path-scoped; format defaults to --check."""
    generated = _rooted("C:/proj", "res://test/test_math.gd")
    assert gd_build_lint_arguments("res://test/test_math.gd", "C:/proj") == [
        "lint",
        generated,
    ]
    assert gd_build_lint_arguments("") == ["lint"]
    assert gd_build_format_arguments("res://test/test_math.gd", "C:/proj") == [
        "format",
        "--check",
        generated,
    ]
    assert gd_build_format_arguments("") == ["format", "--check"]


def test_gd_non_test_completion_text():
    """AC-4: non-test completion text never mentions test artifacts."""
    assert gd_non_test_status_text("lint", 0) == (
        "gd-tools lint completed successfully"
    )
    assert gd_non_test_status_text("format", 1) == (
        "gd-tools format exited with code 1"
    )
    assert (
        gd_non_test_result_text("lint", 0) == "gd-tools lint found no issues."
    )
    assert "reported issues" in gd_non_test_result_text("format", 1)
    for message in (
        gd_non_test_status_text("lint", 0),
        gd_non_test_result_text("format", 1),
    ):
        assert "artifact" not in message.lower()


def test_dock_source_adds_actions_with_mode_aware_completion():
    """FR-3/FR-4/FR-5: four new actions, shared lock, non-test finish."""
    source = DOCK.read_text(encoding="utf-8")
    for token in (
        'const RUN_MODE_TEST := "test"',
        'const RUN_MODE_LINT := "lint"',
        'const RUN_MODE_FORMAT := "format"',
        "var _run_mode: String = RUN_MODE_TEST",
        "func _start_cli(",
        "mode: String = RUN_MODE_TEST",
        "func _is_test_script(",
        "func _build_test_file_arguments(",
        "func _selected_tree_data(",
        "func _build_selected_arguments(",
        "func _build_lint_arguments(",
        "func _build_format_arguments(",
        "func _render_non_test_finished(",
        "func _non_test_status_text(",
        "func _non_test_result_text(",
        "func _report_no_action(",
        "func _on_run_file_pressed(",
        "func _on_run_selected_pressed(",
        "func _on_lint_pressed(",
        "func _on_format_pressed(",
        "_run_file_button.pressed.connect(_on_run_file_pressed)",
        "_run_selected_button.pressed.connect(_on_run_selected_pressed)",
        "_lint_button.pressed.connect(_on_lint_pressed)",
        "_format_button.pressed.connect(_on_format_pressed)",
        '_run_file_button.text = "Run File"',
        '_run_selected_button.text = "Run Selected"',
        '_lint_button.text = "Lint"',
        '_format_button.text = "Format"',
    ):
        assert token in source

    disabled = source.split("func _set_buttons_disabled(")[1].split(
        "\n\nfunc "
    )[0]
    for button in (
        "_run_button",
        "_coverage_button",
        "_run_file_button",
        "_run_selected_button",
        "_lint_button",
        "_format_button",
    ):
        assert f"{button}.disabled = disabled" in disabled
    assert "_stop_button" not in disabled

    finished = source.split("func _on_run_finished(")[1].split("\n\nfunc ")[0]
    assert "if _run_mode != RUN_MODE_TEST:" in finished
    assert "_render_non_test_finished(exit_code)" in finished
    assert "return" in finished
    # F8: cancelled non-test runs and exit 127 both reset the run mode.
    assert "if _run_cancelled:" in finished
    assert "_render_non_test_cancelled()" in finished
    assert "if exit_code == EXIT_NOT_FOUND:" in finished
    assert finished.count("_run_mode = RUN_MODE_TEST") >= 2
    cancelled = source.split("func _render_non_test_cancelled(")[1].split(
        "\n\nfunc "
    )[0]
    assert '"Run stopped by user"' in cancelled
    assert "Run stopped by user." in cancelled
    non_test = source.split("func _render_non_test_finished(")[1].split(
        "\n\nfunc "
    )[0]
    for forbidden in (
        "_artifacts_are_fresh",
        "_load_json",
        "_populate_tree",
        "No test artifacts found",
        "coverage_updated",
    ):
        assert forbidden not in non_test
    format_args = source.split("func _build_format_arguments(")[1].split(
        "\n\nfunc "
    )[0]
    assert '"--check"' in format_args
    assert '"--diff"' not in format_args


# ---------------------------------------------------------------------------
# Phase 3 / FR-5, NFR-2: dock layout, tooltips and defensive plugin teardown
# ---------------------------------------------------------------------------


def test_dock_source_wraps_actions_and_documents_tooltips():
    """Seven actions wrap into two columns and each carries a tooltip."""
    source = DOCK.read_text(encoding="utf-8")
    ui = source.split("func _build_ui() -> void:")[1].split("\n\nfunc ")[0]
    # A two-column grid keeps every button inside the narrow dock, and the
    # layout stays headless-buildable (no EditorInterface in this path).
    assert "GridContainer.new()" in ui
    assert "buttons.columns = 2" in ui
    assert "_tree.hide_root = true" in ui  # F6: no synthetic root row
    assert "HBoxContainer.new()" not in ui
    assert "EditorInterface" not in ui
    for name in (
        "_run_button",
        "_coverage_button",
        "_run_file_button",
        "_run_selected_button",
        "_lint_button",
        "_format_button",
        "_stop_button",
    ):
        assert f"{name}.tooltip_text" in ui
    # Format advertises its non-destructive --check behaviour explicitly.
    format_ui = ui.split("_format_button.tooltip_text")[1].split(
        "_format_button.pressed"
    )[0]
    assert "--check" in format_ui
    assert "--diff" not in format_ui


def test_plugin_exit_teardown_is_null_safe():
    """The coverage signal disconnect guards both ends of the link."""
    plugin = PLUGIN.read_text(encoding="utf-8")
    exit_fn = plugin.split("func _exit_tree() -> void:")[1].split("\n\nfunc ")[
        0
    ]
    assert "if _dock and _overlay" in exit_fn
    assert "_dock.coverage_updated.is_connected(" in exit_fn
    assert "_dock.coverage_updated.disconnect(" in exit_fn
    # Cleanup still terminates the child and frees both nodes (AC-3).
    assert "terminate_running_process" in exit_fn
    assert "queue_free" in exit_fn
