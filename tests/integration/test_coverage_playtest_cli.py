"""Integration tests for the ``coverage run`` CLI command.

These tests drive the full CLI path -- plan generation, windowed game
launch with the coverage env, data collection and report generation --
against a real Godot binary using a prepared fixture project whose main
scene exercises an instrumented subject.

The windowed launch requires a display server.  CI provides one via
``xvfb-run`` on the ubuntu leg of the integration job (see
``.github/workflows/ci.yml``); the test also skips defensively when no
display is detected on Linux so local headless runs stay clean.
"""

import json
import os
import re
import shutil
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner
from conftest import import_godot_project

from gd_tools.cli import cli
from gd_tools.init import register_coverage_autoload

pytestmark = pytest.mark.integration

# macOS arm64 CI runners share three xdist workers with the rest of the
# integration suite; concurrent Godot launches can push engine boot past
# 40s.  Keep the auto-close timeout well above that contention window so
# the 5s periodic snapshot lands before the CLI kills the lingering game.
PLAYTEST_TIMEOUT_SECONDS = 90

FIXTURES_DIR = Path(__file__).parent.parent / "fixtures"
AUTOLOAD_FIXTURE = FIXTURES_DIR / "autoload_coverage"
COVERAGE_ADDON = (
    Path(__file__).parents[2]
    / "src"
    / "gd_tools"
    / "addons"
    / "gd-tools-coverage"
)

if sys.platform == "linux" and not os.environ.get("DISPLAY"):
    pytest.skip(
        "windowed Godot launch requires a display server on Linux",
        allow_module_level=True,
    )

SUBJECT_SOURCE = (
    "\n".join(
        [
            "extends RefCounted",
            "",
            "",
            "func do_work() -> int:",
            "\tvar value: int = 1",
            "\tif value > 0:",
            "\t\tvalue = value + 1",
            "\treturn value",
        ]
    )
    + "\n"
)

CLEAN_SCENE_SOURCE = (
    "\n".join(
        [
            "extends Node",
            "",
            "",
            "func _ready() -> void:",
            '\tvar Subject: Script = load("res://scripts/playtest_subject.gd")',
            "\tvar subject: Object = Subject.new()",
            "\tsubject.do_work()",
            "\tawait get_tree().create_timer(0.5).timeout",
            "\tget_tree().quit()",
        ]
    )
    + "\n"
)

# Stays alive well past the --timeout so the CLI must close it.
LINGER_SCENE_SOURCE = (
    "\n".join(
        [
            "extends Node",
            "",
            "",
            "func _ready() -> void:",
            '\tvar Subject: Script = load("res://scripts/playtest_subject.gd")',
            "\tvar subject: Object = Subject.new()",
            "\tsubject.do_work()",
            "\tawait get_tree().create_timer(300.0).timeout",
            "\tget_tree().quit()",
        ]
    )
    + "\n"
)

MAIN_SCENE_SOURCE = (
    "\n".join(
        [
            "[gd_scene load_steps=2 format=3]",
            "",
            '[ext_resource type="Script" path="res://scripts/main_scene.gd" id="1"]',
            "",
            '[node name="Main" type="Node"]',
            'script = ExtResource("1")',
        ]
    )
    + "\n"
)


def _write_project_scripts(project: Path, scene: str, subject: str) -> None:
    """Write the subject/scene scripts and main scene into ``project``."""
    (project / "scripts" / "playtest_subject.gd").write_text(
        subject, encoding="utf-8", newline="\n"
    )
    (project / "scripts" / "main_scene.gd").write_text(
        scene, encoding="utf-8", newline="\n"
    )
    (project / "main.tscn").write_text(
        MAIN_SCENE_SOURCE, encoding="utf-8", newline="\n"
    )


@pytest.fixture(scope="module")
def imported_base_project(tmp_path_factory, godot_bin):
    """Prepare and import the fixture project once for the whole module.

    The subject and scene scripts are plain GDScript (no ``class_name``),
    so tests can copy this imported project and rewrite script contents
    afterwards without re-importing: the global script class cache only
    depends on ``class_name`` declarations, and Godot's per-script ``.uid``
    files follow the file path, not the content.
    """
    base = tmp_path_factory.mktemp("playtest_cli_base") / "base"
    shutil.copytree(AUTOLOAD_FIXTURE, base)
    shutil.copytree(COVERAGE_ADDON, base / "addons" / "gd-tools-coverage")
    _write_project_scripts(base, CLEAN_SCENE_SOURCE, SUBJECT_SOURCE)
    project_godot = base / "project.godot"
    content = project_godot.read_text(encoding="utf-8")
    content = re.sub(
        r'(config/name="[^"]*")',
        r'\1\nrun/main_scene="res://main.tscn"',
        content,
        count=1,
    )
    project_godot.write_text(content, encoding="utf-8")
    register_coverage_autoload(base)
    import_godot_project(godot_bin, base)
    return base


def _prepare_cli_project(
    imported_base: Path,
    tmp_path: Path,
    scene: str,
    subject: str = SUBJECT_SOURCE,
) -> Path:
    """Fork the imported base project and point it at this test's scene."""
    project = tmp_path / "playtest_cli_project"
    shutil.copytree(imported_base, project)
    _write_project_scripts(project, scene, subject)
    return project


def _run_cli(project: Path, args: list[str]):
    """Invoke ``coverage run`` from inside the project directory."""
    runner = CliRunner()
    cwd = Path.cwd()
    os.chdir(project)
    try:
        # The fixture deploys the coverage addon without a _version.txt
        # stamp; suppress the startup addon gate (as the e2e suites do)
        # so the launch path is exercised end to end.
        return runner.invoke(
            cli,
            ["coverage", "run", *args],
            env={"GD_TOOLS_NO_UPDATE_CHECK": "1"},
        )
    finally:
        os.chdir(cwd)


def test_coverage_run_reports_after_clean_exit(imported_base_project, tmp_path):
    """A scene that quits cleanly produces a report and exits 0."""
    project = _prepare_cli_project(
        imported_base_project, tmp_path, CLEAN_SCENE_SOURCE
    )
    result = _run_cli(project, ["--report-format", "text"])
    assert result.exit_code == 0, result.output
    assert "Report written to:" in result.output

    coverage_dir = project / ".gd-tools" / "coverage"
    assert (coverage_dir / "plan.json").is_file()
    coverage_json = coverage_dir / "coverage.json"
    assert coverage_json.is_file()
    assert (coverage_dir / "coverage_report.txt").is_file()
    report_text = (coverage_dir / "coverage_report.txt").read_text(
        encoding="utf-8"
    )
    assert "playtest_subject.gd" in report_text


def test_coverage_run_timeout_closes_game_and_reports(
    imported_base_project, tmp_path
):
    """--timeout closes a lingering game and reports the last snapshot."""
    project = _prepare_cli_project(
        imported_base_project, tmp_path, LINGER_SCENE_SOURCE
    )
    # The close-and-report semantics this test exists to prove are
    # unchanged; only the boot headroom scales with xdist contention.
    result = _run_cli(
        project,
        [
            "--timeout",
            str(PLAYTEST_TIMEOUT_SECONDS),
            "--report-format",
            "text",
        ],
    )
    assert result.exit_code == 0, result.output
    assert "Report written to:" in result.output
    assert (
        f"Playtest session reached the {PLAYTEST_TIMEOUT_SECONDS}s timeout"
        in result.output
    )

    coverage_dir = project / ".gd-tools" / "coverage"
    assert (coverage_dir / "coverage_report.txt").is_file()


EXPRESSION_SUBJECT_SOURCE = (
    "\n".join(
        [
            "extends RefCounted",
            "",
            "",
            "func both(a: bool, b: bool) -> bool:",
            "\treturn a and b",
            "",
            "",
            "func pick(x: int) -> int:",
            "\treturn 10 if x > 0 else 20",
            "",
            "",
            "func check(ok: bool) -> void:",
            '\tassert(ok, "must hold")',
        ]
    )
    + "\n"
)

# Exercise the short-circuit arm (``false and b`` never evaluates ``b``),
# both ternary arms and a passing assert. A failing assert would abort the
# game, so the ``assert_false`` arm can only ever be unmeasured here.
EXPRESSION_SCENE_SOURCE = (
    "\n".join(
        [
            "extends Node",
            "",
            "",
            "func _ready() -> void:",
            '\tvar Subject: Script = load("res://scripts/playtest_subject.gd")',
            "\tvar subject: Object = Subject.new()",
            "\tsubject.both(false, true)",
            "\tsubject.pick(1)",
            "\tsubject.pick(-1)",
            "\tsubject.check(true)",
            "\tawait get_tree().create_timer(0.5).timeout",
            "\tget_tree().quit()",
        ]
    )
    + "\n"
)

EXPECTED_EXPRESSION_TYPES = {
    "and_site",
    "and_right",
    "and_short",
    "ternary_true",
    "ternary_false",
    "assert_true",
    "assert_false",
}


def test_coverage_run_measures_expression_arms(imported_base_project, tmp_path):
    """Playtest coverage measures and/or/assert arms with v10 plans."""
    project = _prepare_cli_project(
        imported_base_project,
        tmp_path,
        EXPRESSION_SCENE_SOURCE,
        subject=EXPRESSION_SUBJECT_SOURCE,
    )
    # This scene quits cleanly after 0.5s, so no --timeout is needed: it
    # must run to full exit regardless of engine boot time under xdist.
    result = _run_cli(project, ["--report-format", "text"])
    assert result.exit_code == 0, result.output

    coverage_dir = project / ".gd-tools" / "coverage"
    plan = json.loads((coverage_dir / "plan.json").read_text(encoding="utf-8"))
    coverage = json.loads(
        (coverage_dir / "coverage.json").read_text(encoding="utf-8")
    )

    assert plan["version"] == 10
    subject = next(
        f for f in plan["files"] if "playtest_subject.gd" in f["path"]
    )
    arm_points = {
        entry["id"]: entry["branch_type"]
        for entry in subject["lines"]
        if entry.get("branch_type") in EXPECTED_EXPRESSION_TYPES
    }
    assert set(arm_points.values()) == EXPECTED_EXPRESSION_TYPES

    hits = {}
    for file_data in coverage["files"]:
        if file_data["file_id"] == subject["file_id"]:
            hits = {int(k): v for k, v in file_data["hits"].items()}
    by_type: dict[str, int] = {}
    for point_id, arm_type in arm_points.items():
        by_type[arm_type] = by_type.get(arm_type, 0) + hits.get(point_id, 0)

    # ``false and b`` skips the right operand: the short arm is derived
    # as site minus right, and the right arm records no hit.
    assert by_type["and_site"] == 1
    assert by_type["and_right"] == 0
    assert by_type["and_short"] == 1
    assert by_type["ternary_true"] == 1
    assert by_type["ternary_false"] == 1
    assert by_type["assert_true"] == 1
    assert by_type["assert_false"] == 0


# A script the plan generator can parse (it has trackable statements) but
# Godot cannot compile: the undefined type makes the collector's reload
# fail, so the runtime records the file in ``omitted`` instead of
# instrumenting it. The scene never loads this script, so the session
# itself still runs and quits cleanly.
UNINSTRUMENTABLE_SOURCE = (
    "\n".join(
        [
            "extends RefCounted",
            "",
            "",
            "func broken() -> int:",
            "\tvar value: UndefinedCoverageType = 1",
            "\treturn value",
        ]
    )
    + "\n"
)


def _prepare_project_with_uninstrumentable(imported_base, tmp_path) -> Path:
    """Fork the base project and add the uninstrumentable script."""
    project = _prepare_cli_project(imported_base, tmp_path, CLEAN_SCENE_SOURCE)
    (project / "scripts" / "uninstrumentable.gd").write_text(
        UNINSTRUMENTABLE_SOURCE, encoding="utf-8", newline="\n"
    )
    return project


def _flatten(output: str) -> str:
    """Collapse wrapped rich-console output to single spaces for matching."""
    return " ".join(output.split())


def test_coverage_run_warns_on_uninstrumentable_target(
    imported_base_project, tmp_path
):
    """An uninstrumentable plan target warns partial + instrumented set (FR-4).

    Without a ``--min`` gate the run still exits 0, but the omission is
    explicit: the partial warning names the target with its cause, and
    the summary distinguishes the instrumented set's percentage from
    the whole-plan percentage.
    """
    project = _prepare_project_with_uninstrumentable(
        imported_base_project, tmp_path
    )
    result = _run_cli(project, ["--report-format", "text"])
    assert result.exit_code == 0, result.output
    flat = _flatten(result.output)
    assert "Coverage is partial" in flat
    assert "uninstrumentable.gd" in flat
    assert "Cause:" in flat

    coverage_dir = project / ".gd-tools" / "coverage"
    plan = json.loads((coverage_dir / "plan.json").read_text(encoding="utf-8"))
    coverage = json.loads(
        (coverage_dir / "coverage.json").read_text(encoding="utf-8")
    )
    uninstrumentable = next(
        f for f in plan["files"] if "uninstrumentable.gd" in f["path"]
    )
    omitted_ids = {entry["file_id"] for entry in coverage.get("omitted", [])}
    assert uninstrumentable["file_id"] in omitted_ids

    plan_count = len(plan["files"])
    assert plan_count >= 2
    assert f"{plan_count - 1}/{plan_count} instrumented" in flat
    assert "whole plan" in flat
    assert (coverage_dir / "coverage_report.txt").is_file()


def test_coverage_run_min_gate_refuses_partial_measurement(
    imported_base_project, tmp_path
):
    """``--min`` over a partial measurement refuses with exit 2 (FR-4).

    The refusal is distinct from the exit-1 percentage threshold: the
    report is still written so the partial figures stay inspectable,
    but the gate verdict is not issued over an incomplete measurement.
    """
    project = _prepare_project_with_uninstrumentable(
        imported_base_project, tmp_path
    )
    result = _run_cli(project, ["--report-format", "text", "--min", "1"])
    assert result.exit_code == 2, result.output
    flat = _flatten(result.output)
    assert "Coverage measurement is incomplete" in flat
    assert "uninstrumentable.gd" in flat
    assert "Cause:" in flat

    coverage_dir = project / ".gd-tools" / "coverage"
    assert (coverage_dir / "coverage_report.txt").is_file()
