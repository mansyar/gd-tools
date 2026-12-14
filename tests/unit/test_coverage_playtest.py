"""Unit tests for the playtest coverage orchestrator (Roadmap Track 34).

These tests mock the Godot subprocess boundary (``find_godot`` and
``run_godot``) and the project-root discovery, but exercise the real
plan generator and reporters against a tiny on-disk project.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from gd_tools.config import GdToolsConfig
from gd_tools.coverage.playtest import run_playtest_coverage
from gd_tools.errors import GdToolsError
from gd_tools.godot import GodotInfo

pytestmark = pytest.mark.unit

GODOT_INFO = GodotInfo(path="godot-fake", version="4.7.1", is_valid=True)

PROJECT_GODOT_TEMPLATE = """
config_version=5

[application]

config/name="Playtest Fixture"
run/main_scene="{main_scene}"
"""


def _make_project(
    tmp_path: Path, main_scene: str | None, *, with_autoload: bool = True
) -> Path:
    """Create a minimal Godot project with one instrumentable script."""
    project = tmp_path / "proj"
    (project / "scripts").mkdir(parents=True)
    (project / "scripts" / "subject.gd").write_text(
        "extends Node\n\n"
        "func score() -> int:\n\treturn 1\n\n"
        "func unused() -> void:\n\treturn\n",
        encoding="utf-8",
    )
    godot_file = 'config_version=5\n\n[application]\n\nconfig/name="P"\n'
    if main_scene is not None:
        godot_file += f'run/main_scene="{main_scene}"\n'
    if with_autoload:
        godot_file += (
            "\n[autoload]\n\n_GDTCoverage="
            '"*res://addons/gd-tools-coverage/coverage.gd"\n'
        )
    (project / "project.godot").write_text(godot_file, encoding="utf-8")
    return project


def _fake_run_godot(captured: dict):
    """Build a run_godot stand-in that records its call and writes data."""

    def _run(binary, project_path, args, env=None, timeout=None):
        captured["binary"] = binary
        captured["project_path"] = project_path
        captured["args"] = args
        captured["env"] = env or {}
        captured["timeout"] = timeout
        plan_path = Path(env["GD_TOOLS_COVERAGE_PLAN"])
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        first = plan["files"][0]
        line_id = first["lines"][0]["id"]
        output_path = Path(env["GD_TOOLS_COVERAGE_OUTPUT"])
        output_path.write_text(
            json.dumps(
                {
                    "version": 1,
                    "generated_at": "2026-09-30T00:00:00Z",
                    "files": [
                        {
                            "file_id": first["file_id"],
                            "hits": {str(line_id): 1},
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(
            args=binary, returncode=0, stdout="", stderr=""
        )

    return _run


@pytest.fixture()
def playtest_env(tmp_path, monkeypatch):
    """Patch the subprocess and project-root seams for playtest runs."""
    project = _make_project(tmp_path, main_scene="res://scenes/main.tscn")
    captured: dict = {}
    monkeypatch.setattr(
        "gd_tools.coverage.playtest.find_project_root", lambda: project
    )
    monkeypatch.setattr(
        "gd_tools.coverage.playtest.find_godot", lambda config: GODOT_INFO
    )
    monkeypatch.setattr(
        "gd_tools.coverage.playtest.run_godot", _fake_run_godot(captured)
    )
    return {"project": project, "captured": captured}


def test_playtest_launches_windowed_with_coverage_env(playtest_env):
    config = GdToolsConfig()
    run_playtest_coverage(config)

    captured = playtest_env["captured"]
    args = captured["args"]
    assert "--headless" not in args
    env = captured["env"]
    output_dir = playtest_env["project"] / config.coverage.output_dir
    assert env["GD_TOOLS_COVERAGE_PLAYTEST"] == "1"
    assert Path(env["GD_TOOLS_COVERAGE_PLAN"]) == output_dir / "plan.json"
    assert Path(env["GD_TOOLS_COVERAGE_OUTPUT"]) == output_dir / "coverage.json"
    assert (output_dir / "plan.json").is_file()


def test_playtest_explicit_scene_is_passed_through(playtest_env):
    config = GdToolsConfig()
    run_playtest_coverage(config, scene="res://scenes/level1.tscn")

    args = playtest_env["captured"]["args"]
    assert "res://scenes/level1.tscn" in args


def test_playtest_without_scene_uses_main_scene(playtest_env):
    config = GdToolsConfig()
    run_playtest_coverage(config)

    args = playtest_env["captured"]["args"]
    assert "res://scenes/main.tscn" in args


def test_playtest_waits_for_game_exit_and_reports(playtest_env):
    config = GdToolsConfig()
    result = run_playtest_coverage(config, report_format="text")

    assert result.output_path is not None
    assert result.output_path.is_file()


def test_playtest_passes_timeout_to_godot_process(playtest_env):
    config = GdToolsConfig()
    run_playtest_coverage(config, timeout=30)

    assert playtest_env["captured"]["timeout"] == 30


# --- --min-branch gate (Phase 2) ---


def test_playtest_min_branch_exempts_branchless_project(playtest_env):
    """A project with zero branch points passes --min-branch."""
    config = GdToolsConfig()

    result = run_playtest_coverage(config, min_branch_percent=100)

    assert result.output_path is not None


def test_playtest_min_branch_fails_on_uncovered_branch(playtest_env):
    project = playtest_env["project"]
    (project / "scripts" / "subject.gd").write_text(
        "extends Node\n\n"
        "func score(a: int) -> int:\n"
        "\treturn a if a > 0 else 0\n",
        encoding="utf-8",
    )
    config = GdToolsConfig()

    with pytest.raises(GdToolsError) as exc:
        run_playtest_coverage(config, min_branch_percent=100)

    assert "Branch coverage" in str(exc.value)


def test_playtest_min_branch_unset_does_not_raise(playtest_env):
    project = playtest_env["project"]
    (project / "scripts" / "subject.gd").write_text(
        "extends Node\n\n"
        "func score(a: int) -> int:\n"
        "\treturn a if a > 0 else 0\n",
        encoding="utf-8",
    )
    config = GdToolsConfig()

    result = run_playtest_coverage(config)

    assert result.output_path is not None


# --- Phase 3: result collection & exit semantics ---


def test_playtest_clean_exit_reports_hit_lines(playtest_env):
    config = GdToolsConfig()
    result = run_playtest_coverage(config, report_format="text")

    plan = json.loads(
        (
            playtest_env["project"] / config.coverage.output_dir / "plan.json"
        ).read_text(encoding="utf-8")
    )
    total_lines = sum(len(f["lines"]) for f in plan["files"])
    report = result.output_path.read_text(encoding="utf-8")
    assert "50.0%" in report
    assert str(total_lines) in report


def test_playtest_crash_with_data_warns_and_reports_partial(
    playtest_env, monkeypatch
):
    warnings: list[str] = []
    monkeypatch.setattr(
        "gd_tools.coverage.playtest.output.print_warning",
        lambda message: warnings.append(message),
    )

    def crash_after_snapshot(
        binary, project_path, args, env=None, timeout=None
    ):
        _fake_run_godot({})(binary, project_path, args, env, timeout)
        return subprocess.CompletedProcess(
            args=binary, returncode=1, stdout="", stderr="segfault"
        )

    monkeypatch.setattr(
        "gd_tools.coverage.playtest.run_godot", crash_after_snapshot
    )
    config = GdToolsConfig()
    result = run_playtest_coverage(config, report_format="text")

    assert result.output_path.is_file()
    assert any("partial" in w.lower() for w in warnings)


def test_playtest_timeout_collects_last_snapshot(playtest_env, monkeypatch):
    warnings: list[str] = []
    monkeypatch.setattr(
        "gd_tools.coverage.playtest.output.print_warning",
        lambda message: warnings.append(message),
    )

    def snapshot_then_timeout(
        binary, project_path, args, env=None, timeout=None
    ):
        _fake_run_godot({})(binary, project_path, args, env, timeout)
        raise subprocess.TimeoutExpired(cmd=binary, timeout=timeout)

    monkeypatch.setattr(
        "gd_tools.coverage.playtest.run_godot", snapshot_then_timeout
    )
    config = GdToolsConfig()
    result = run_playtest_coverage(config, timeout=30, report_format="text")

    assert result.output_path.is_file()
    assert any("timeout" in w.lower() for w in warnings)


def test_playtest_min_percent_below_threshold_raises_exit_1(playtest_env):
    config = GdToolsConfig()
    with pytest.raises(GdToolsError) as excinfo:
        run_playtest_coverage(config, min_percent=99)
    assert excinfo.value.exit_code == 1


def test_playtest_min_percent_met_does_not_raise(playtest_env):
    config = GdToolsConfig()
    run_playtest_coverage(config, min_percent=50)


def test_playtest_missing_main_scene_and_scene_raises_exit_2(
    tmp_path, monkeypatch
):
    project = _make_project(tmp_path, main_scene=None)
    monkeypatch.setattr(
        "gd_tools.coverage.playtest.find_project_root", lambda: project
    )
    monkeypatch.setattr(
        "gd_tools.coverage.playtest.find_godot", lambda config: GODOT_INFO
    )
    config = GdToolsConfig()

    with pytest.raises(GdToolsError) as excinfo:
        run_playtest_coverage(config)
    assert excinfo.value.exit_code == 2
    assert "--scene" in str(excinfo.value)


def test_playtest_missing_project_raises_exit_2(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "gd_tools.coverage.playtest.find_project_root", lambda: tmp_path
    )
    monkeypatch.setattr(
        "gd_tools.coverage.playtest.find_godot", lambda config: GODOT_INFO
    )
    config = GdToolsConfig()

    with pytest.raises(GdToolsError) as excinfo:
        run_playtest_coverage(config)
    assert excinfo.value.exit_code == 2
    assert "project.godot" in str(excinfo.value)


def test_playtest_launch_failure_without_data_raises_exit_2(
    playtest_env, monkeypatch
):
    def fail_without_data(binary, project_path, args, env=None, timeout=None):
        return subprocess.CompletedProcess(
            args=binary, returncode=1, stdout="", stderr="boom"
        )

    monkeypatch.setattr(
        "gd_tools.coverage.playtest.run_godot", fail_without_data
    )
    config = GdToolsConfig()

    with pytest.raises(GdToolsError) as excinfo:
        run_playtest_coverage(config)
    assert excinfo.value.exit_code == 2
    assert "boom" in str(excinfo.value)


def test_playtest_clean_exit_without_data_raises_exit_2(
    playtest_env, monkeypatch
):
    def succeed_without_data(
        binary, project_path, args, env=None, timeout=None
    ):
        return subprocess.CompletedProcess(
            args=binary, returncode=0, stdout="", stderr=""
        )

    monkeypatch.setattr(
        "gd_tools.coverage.playtest.run_godot", succeed_without_data
    )
    config = GdToolsConfig()

    with pytest.raises(GdToolsError) as excinfo:
        run_playtest_coverage(config)
    assert excinfo.value.exit_code == 2
    assert "no coverage data" in str(excinfo.value).lower()


def test_playtest_supports_lcov_report_format(playtest_env):
    config = GdToolsConfig()
    result = run_playtest_coverage(config, report_format="lcov")

    assert result.output_path.suffix == ".info"


def test_playtest_supports_json_report_format(playtest_env):
    """Regression: coverage run --report-format json completes end-to-end.

    The json format was advertised by the CLI but rejected by the
    reporter after the session completed, wasting the playtest.
    """
    config = GdToolsConfig()
    result = run_playtest_coverage(config, report_format="json")

    assert result.output_path.suffix == ".json"
    payload = json.loads(result.output_path.read_text(encoding="utf-8"))
    assert "totals" in payload
    assert "files" in payload


# --- periodic flush interval ---


def test_playtest_sets_flush_interval_from_timeout(playtest_env):
    """The periodic flush interval is derived from --timeout (timeout / 2)."""
    config = GdToolsConfig()
    run_playtest_coverage(config, timeout=8)

    env = playtest_env["captured"]["env"]
    assert env["GD_TOOLS_COVERAGE_PLAYTEST_INTERVAL"] == "4.0"


def test_playtest_does_not_report_stale_coverage_data(
    playtest_env, monkeypatch
):
    """A session with no new data must fail even if old coverage.json exists."""
    project = playtest_env["project"]
    output_dir = project / ".gd-tools" / "coverage"
    output_dir.mkdir(parents=True, exist_ok=True)
    stale = {
        "version": 1,
        "generated_at": "2026-01-01T00:00:00Z",
        "files": [{"file_id": 1, "hits": {"1": 99}}],
    }
    (output_dir / "coverage.json").write_text(
        json.dumps(stale), encoding="utf-8"
    )

    def _no_data_run_godot(binary, project_path, args, env=None, timeout=None):
        return subprocess.CompletedProcess(
            [binary, "--path", str(project_path), *args], returncode=0
        )

    monkeypatch.setattr(
        "gd_tools.coverage.playtest.run_godot", _no_data_run_godot
    )
    with pytest.raises(GdToolsError) as excinfo:
        run_playtest_coverage(GdToolsConfig())
    assert excinfo.value.exit_code == 2


def test_playtest_uses_default_interval_without_timeout(playtest_env):
    """Without --timeout the default 5s flush interval is used."""
    config = GdToolsConfig()
    run_playtest_coverage(config)

    env = playtest_env["captured"]["env"]
    assert env["GD_TOOLS_COVERAGE_PLAYTEST_INTERVAL"] == "5.0"


# --- startup parity gates (Phase 2: addon / autoload / Godot / omissions) ---


def test_playtest_missing_autoload_raises_exit_2_before_launch(
    tmp_path, monkeypatch
):
    """Without the _GDTCoverage autoload the tracker cannot run: fail fast."""
    project = _make_project(
        tmp_path, main_scene="res://scenes/main.tscn", with_autoload=False
    )
    captured: dict = {}
    monkeypatch.setattr(
        "gd_tools.coverage.playtest.find_project_root", lambda: project
    )
    monkeypatch.setattr(
        "gd_tools.coverage.playtest.find_godot", lambda config: GODOT_INFO
    )
    monkeypatch.setattr(
        "gd_tools.coverage.playtest.run_godot", _fake_run_godot(captured)
    )
    config = GdToolsConfig()

    with pytest.raises(GdToolsError) as excinfo:
        run_playtest_coverage(config)

    assert excinfo.value.exit_code == 2
    assert "_GDTCoverage" in str(excinfo.value)
    assert "gd-tools init" in str(excinfo.value)
    assert captured == {}, "the game session must not launch without data"


def test_playtest_invalid_godot_version_warns_and_continues(
    playtest_env, monkeypatch
):
    """An unsupported Godot warns (like `gd-tools init`), then runs."""
    warnings: list[str] = []
    monkeypatch.setattr(
        "gd_tools.coverage.playtest.output.print_warning", warnings.append
    )
    monkeypatch.setattr(
        "gd_tools.coverage.playtest.find_godot",
        lambda config: GodotInfo(
            path="godot-old", version="4.4.0", is_valid=False
        ),
    )

    result = run_playtest_coverage(GdToolsConfig())

    assert result.output_path is not None
    assert any("4.4.0" in w and "4.5.0" in w for w in warnings), warnings
    assert playtest_env["captured"] != {}, "the session still launched"


def _add_second_script(project: Path) -> None:
    """Add a script the fake playtest session will not instrument."""
    (project / "scripts" / "other.gd").write_text(
        "extends Node\n\nfunc helper() -> int:\n\treturn 2\n",
        encoding="utf-8",
    )


def test_playtest_omission_warns_with_instrumented_figure(
    playtest_env, monkeypatch
):
    """An uninstrumented plan target is named, with both figures shown."""
    _add_second_script(playtest_env["project"])
    warnings: list[str] = []
    infos: list[str] = []
    monkeypatch.setattr(
        "gd_tools.coverage.playtest.output.print_warning", warnings.append
    )
    monkeypatch.setattr(
        "gd_tools.coverage.playtest.output.print_info", infos.append
    )

    result = run_playtest_coverage(GdToolsConfig())

    assert result.output_path is not None
    assert any("partial" in w.lower() for w in warnings), warnings
    # Exactly one scripted path is named as the omitted target.
    named = [w for w in warnings if "res://scripts/" in w]
    assert len(named) == 1, named
    assert ("subject.gd" in named[0]) != ("other.gd" in named[0]), named
    assert any("1/2 instrumented" in i for i in infos), infos
    assert any("whole plan" in i for i in infos), infos


def test_playtest_omission_with_min_gate_raises_exit_2(
    playtest_env, monkeypatch
):
    """--min over a partial measurement refuses with exit 2 (FR-4)."""
    _add_second_script(playtest_env["project"])
    warnings: list[str] = []
    monkeypatch.setattr(
        "gd_tools.coverage.playtest.output.print_warning", warnings.append
    )

    with pytest.raises(GdToolsError) as excinfo:
        run_playtest_coverage(GdToolsConfig(), min_percent=1)

    assert excinfo.value.exit_code == 2
    assert "incomplete" in str(excinfo.value)
    assert "--min 1" in str(excinfo.value)
    named = [w for w in warnings if "res://scripts/" in w]
    assert len(named) == 1, named
    # The partial report is still written so the figures stay inspectable.
    assert excinfo.value.report_result.output_path.is_file()


def test_playtest_omission_with_min_branch_gate_raises_exit_2(playtest_env):
    """--min-branch alone also refuses a partial measurement (FR-4)."""
    _add_second_script(playtest_env["project"])

    with pytest.raises(GdToolsError) as excinfo:
        run_playtest_coverage(GdToolsConfig(), min_branch_percent=1)

    assert excinfo.value.exit_code == 2
    assert "incomplete" in str(excinfo.value)
    assert "--min-branch 1" in str(excinfo.value)
