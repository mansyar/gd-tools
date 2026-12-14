"""Integration tests for the coverage tracker's playtest mode.

These tests drive the real Godot binary against a prepared fixture
project: the ``gd-tools-coverage`` addon is installed as an autoload and
a driver script executes an instrumented subject before quitting.  The
tests assert the tracker's playtest behavior (periodic + exit flush)
entirely from the outside, through the coverage output JSON file.

The GUT-era GDScript suites under ``tests/fixtures/gdscript/`` have no
live driver anymore (their e2e runners were removed with the legacy GUT
runtime), so Python-driven Godot runs are the live way to exercise addon
behavior -- mirroring ``tests/e2e/test_native_runtime.py``.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import import_godot_project

from gd_tools.coverage.plan_generator import PLAN_VERSION
from gd_tools.init import register_coverage_autoload

pytestmark = pytest.mark.integration

FIXTURES_DIR = Path(__file__).parent.parent / "fixtures"
AUTOLOAD_FIXTURE = FIXTURES_DIR / "autoload_coverage"
COVERAGE_ADDON = (
    Path(__file__).parents[2]
    / "src"
    / "gd_tools"
    / "addons"
    / "gd-tools-coverage"
)

# The subject under instrumentation. Line numbers are load-bearing: the
# plan below tracks exactly lines 5 (statement), 6 (if_true branch), and
# 7 (statement) of this source. The methods appended after ``do_work``
# are exercised by the unentered-branch regression tests, which build
# their own plans against the line numbers below.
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
            "",
            "",
            "func not_entered_if() -> int:",
            "\tvar value: int = 0",
            "\tif value > 0:",
            "\t\tvalue = value + 1",
            "\treturn value",
            "",
            "",
            "func empty_for() -> int:",
            "\tvar total: int = 0",
            "\tfor i in range(0):",
            "\t\ttotal = total + i",
            "\treturn total",
            "",
            "",
            "func empty_while() -> int:",
            "\tvar remaining: int = 0",
            "\twhile remaining > 0:",
            "\t\tremaining = remaining - 1",
            "\treturn remaining",
            "",
            "",
            "func not_entered_if_multiline() -> int:",
            "\tvar value: int = 0",
            "\tif (",
            "\t\tvalue > 0",
            "\t):",
            "\t\tvalue = value + 1",
            "\treturn value",
            "",
            "",
            "func empty_for_multiline() -> int:",
            "\tvar total: int = 0",
            "\tfor i in range(",
            "\t\t0",
            "\t):",
            "\t\ttotal = total + i",
            "\treturn total",
            "",
            "",
            "func empty_while_multiline() -> int:",
            "\tvar remaining: int = 0",
            "\twhile (",
            "\t\tremaining > 0",
            "\t):",
            "\t\tremaining = remaining - 1",
            "\treturn remaining",
            "",
            "",
            "func empty_for_typed_multiline() -> int:",
            "\tvar total: int = 0",
            "\tfor x: int in [",
            "\t]:",
            "\t\ttotal = total + x",
            "\treturn total",
            "",
            "",
            "static func static_work() -> int:",
            "\tvar value: int = 3",
            "\tif value > 0:",
            "\t\tvalue = value + 1",
            "\treturn value",
            "",
            "",
            "func inferred_ternary(flag: bool = true) -> int:",
            "\tvar value := 10 if flag else 20",
            "\treturn value",
            "",
            "",
            "func blank_line_body() -> int:",
            "",
            "\tvar value: int = 5",
            "\tif value > 0:",
            "",
            "\t\tvalue = value + 2",
            "\treturn value",
        ]
    )
    + "\n"
)

# SceneTree driver: executes the subject, then exercises one playtest
# flush path depending on GD_TOOLS_PLAYTEST_DRIVER_MODE and reports via
# stdout markers that the coverage output existed at that moment.
DRIVER_SOURCE = (
    "\n".join(
        [
            "extends SceneTree",
            "",
            "",
            "func _init() -> void:",
            '\tcall_deferred("_run")',
            "",
            "",
            "func _run() -> void:",
            "\tawait process_frame",
            '\tvar Subject: Script = load("res://scripts/playtest_subject.gd")',
            "\tvar subject: Object = Subject.new()",
            '\tvar method: String = OS.get_environment("GD_TOOLS_PLAYTEST_SUBJECT_METHOD")',
            "\tif method.is_empty():",
            '\t\tmethod = "do_work"',
            "\tsubject.call(method)",
            '\tvar tracker: Node = root.get_node("_GDTCoverage")',
            '\tvar mode: String = OS.get_environment("GD_TOOLS_PLAYTEST_DRIVER_MODE")',
            '\tvar output: String = OS.get_environment("GD_TOOLS_COVERAGE_OUTPUT")',
            '\tif mode == "notify_exit":',
            "\t\ttracker.notification(Node.NOTIFICATION_WM_CLOSE_REQUEST)",
            "\t\tif FileAccess.file_exists(output):",
            '\t\t\tprint("EXIT_FLUSH_OK")',
            '\telif mode == "notify_exit_no_output":',
            "\t\ttracker.notification(Node.NOTIFICATION_WM_CLOSE_REQUEST)",
            '\telif mode == "wait_periodic":',
            "\t\tawait create_timer(1.0).timeout",
            "\t\tif FileAccess.file_exists(output):",
            '\t\t\tprint("PERIODIC_FLUSH_OK")',
            "\tquit()",
        ]
    )
    + "\n"
)


def _playtest_plan() -> dict:
    """Return a minimal coverage plan tracking the playtest subject."""
    return {
        "version": PLAN_VERSION,
        "generated_by": "playtest-integration-test",
        "files": [
            {
                "file_id": 0,
                "path": "res://scripts/playtest_subject.gd",
                "source_hash": "sha256:test",
                "lines": [
                    {
                        "line": 5,
                        "id": 0,
                        "type": "statement",
                        "branch_type": None,
                    },
                    {
                        "line": 6,
                        "id": 1,
                        "type": "branch",
                        "branch_type": "if_true",
                    },
                    {
                        "line": 7,
                        "id": 2,
                        "type": "statement",
                        "branch_type": None,
                    },
                ],
            }
        ],
    }


def _statement_point(line: int, point_id: int) -> dict:
    return {
        "line": line,
        "id": point_id,
        "type": "statement",
        "branch_type": None,
    }


def _branch_point(line: int, point_id: int, branch_type: str) -> dict:
    return {
        "line": line,
        "id": point_id,
        "type": "branch",
        "branch_type": branch_type,
    }


def _plan_with_lines(lines: list[dict]) -> dict:
    """Return a playtest plan tracking ``lines`` of the subject source."""
    return {
        "version": PLAN_VERSION,
        "generated_by": "playtest-integration-test",
        "files": [
            {
                "file_id": 0,
                "path": "res://scripts/playtest_subject.gd",
                "source_hash": "sha256:test",
                "lines": lines,
            }
        ],
    }


def _subject_line(text: str) -> int:
    """Return the 1-based line number of the first subject line with ``text``."""
    for number, line in enumerate(SUBJECT_SOURCE.splitlines(), start=1):
        if text in line:
            return number
    raise AssertionError(f"{text!r} not found in SUBJECT_SOURCE")


def _subject_line_after(anchor_line: int, text: str) -> int:
    """Return the first line at/after ``anchor_line`` containing ``text``."""
    lines = SUBJECT_SOURCE.splitlines()
    for number in range(anchor_line, len(lines) + 1):
        if text in lines[number - 1]:
            return number
    raise AssertionError(f"{text!r} not found at/after line {anchor_line}")


def _operand_span(line_number: int, needle: str) -> list[int]:
    """Return the single-line 1-based ``operand_span`` for ``needle``."""
    line_text = SUBJECT_SOURCE.splitlines()[line_number - 1]
    start = line_text.index(needle) + 1
    return [line_number, start, line_number, start + len(needle)]


@pytest.fixture(scope="module")
def imported_playtest_base(tmp_path_factory, godot_bin):
    """Prepare and import the playtest fixture project once for the module.

    Every test runs the same driver scene, so each test copies this
    imported base project (plain scripts, no ``class_name``) without
    needing a re-import.
    """
    base = tmp_path_factory.mktemp("playtest_base") / "base"
    shutil.copytree(AUTOLOAD_FIXTURE, base)
    shutil.copytree(COVERAGE_ADDON, base / "addons" / "gd-tools-coverage")
    (base / "scripts" / "playtest_subject.gd").write_text(
        SUBJECT_SOURCE, encoding="utf-8", newline="\n"
    )
    (base / "playtest_driver.gd").write_text(
        DRIVER_SOURCE, encoding="utf-8", newline="\n"
    )
    register_coverage_autoload(base)
    import_godot_project(godot_bin, base)
    return base


def _prepare_playtest_project(base: Path, tmp_path: Path) -> Path:
    """Fork the imported base project for one test session."""
    project = tmp_path / "playtest_project"
    shutil.copytree(base, project)
    return project


def _run_playtest(
    tmp_path: Path,
    project: Path,
    godot_bin: str,
    plan: dict,
    extra_env: dict[str, str],
    driver_mode: str | None,
) -> tuple[subprocess.CompletedProcess[str], Path]:
    """Run the playtest driver with the given env and return (result, output)."""
    plan_path = tmp_path / "playtest-plan.json"
    output_path = tmp_path / "playtest-coverage.json"
    plan_path.write_text(json.dumps(plan), encoding="utf-8")

    env = os.environ.copy()
    env["GD_TOOLS_COVERAGE_PLAN"] = str(plan_path)
    env["GD_TOOLS_COVERAGE_OUTPUT"] = str(output_path)
    if driver_mode is not None:
        env["GD_TOOLS_PLAYTEST_DRIVER_MODE"] = driver_mode
    env.update(extra_env)

    result = subprocess.run(
        [
            godot_bin,
            "--headless",
            "--path",
            str(project),
            "--script",
            "res://playtest_driver.gd",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=60,
        cwd=str(project),
    )
    return result, output_path


def test_playtest_exit_flush_writes_coverage_on_close(
    godot_bin, imported_playtest_base, tmp_path
):
    """Playtest mode finalizes and writes coverage data on window close."""
    project = _prepare_playtest_project(imported_playtest_base, tmp_path)
    result, output_path = _run_playtest(
        tmp_path,
        project,
        godot_bin,
        _playtest_plan(),
        {"GD_TOOLS_COVERAGE_PLAYTEST": "1"},
        driver_mode="notify_exit",
    )
    assert result.returncode == 0, result.stderr
    assert "EXIT_FLUSH_OK" in result.stdout

    data = json.loads(output_path.read_text(encoding="utf-8"))
    assert data["version"] == 1
    assert len(data["files"]) == 1
    hits = data["files"][0]["hits"]
    assert hits["0"] == 1  # statement
    assert hits["1"] == 1  # if_true branch
    assert hits["2"] == 1  # statement


def test_playtest_periodic_flush_writes_before_exit(
    godot_bin, imported_playtest_base, tmp_path
):
    """Periodic flush writes the output file while the game is still running."""
    project = _prepare_playtest_project(imported_playtest_base, tmp_path)
    result, output_path = _run_playtest(
        tmp_path,
        project,
        godot_bin,
        _playtest_plan(),
        {
            "GD_TOOLS_COVERAGE_PLAYTEST": "1",
            "GD_TOOLS_COVERAGE_PLAYTEST_INTERVAL": "0.25",
        },
        driver_mode="wait_periodic",
    )
    assert result.returncode == 0, result.stderr
    assert "PERIODIC_FLUSH_OK" in result.stdout

    data = json.loads(output_path.read_text(encoding="utf-8"))
    assert data["files"][0]["hits"]


def test_playtest_without_output_env_exits_cleanly(
    godot_bin, imported_playtest_base, tmp_path
):
    """Playtest mode with no output path warns once, not again at exit."""
    project = _prepare_playtest_project(imported_playtest_base, tmp_path)
    result, output_path = _run_playtest(
        tmp_path,
        project,
        godot_bin,
        _playtest_plan(),
        {
            "GD_TOOLS_COVERAGE_PLAYTEST": "1",
            "GD_TOOLS_COVERAGE_OUTPUT": "",
        },
        driver_mode="notify_exit_no_output",
    )
    assert result.returncode == 0, result.stderr
    assert "Cannot write coverage output" not in result.stderr
    assert "SCRIPT ERROR" not in result.stderr
    assert not output_path.exists()


def test_playtest_inactive_without_env(
    godot_bin, imported_playtest_base, tmp_path
):
    """Without the playtest env var the tracker must not write anything."""
    project = _prepare_playtest_project(imported_playtest_base, tmp_path)
    result, output_path = _run_playtest(
        tmp_path,
        project,
        godot_bin,
        _playtest_plan(),
        {},
        driver_mode=None,
    )
    assert result.returncode == 0, result.stderr
    assert not output_path.exists()


# Each case runs one subject method whose branch/loop body never executes.
# The plan tracks the enclosing statement, the branch point, the body
# statement, and the trailing return statement (ids 0..3), so the
# expected hits prove the method ran while the branch recorded nothing.
_UNENTERED_CASES = [
    pytest.param(
        "not_entered_if",
        [
            _statement_point(12, 0),
            _branch_point(13, 1, "if_true"),
            _statement_point(14, 2),
            _statement_point(15, 3),
        ],
        {0: 1, 1: 0, 2: 0, 3: 1},
        id="if_false_single_line",
    ),
    pytest.param(
        "empty_for",
        [
            _statement_point(19, 0),
            _branch_point(20, 1, "loop_body"),
            _statement_point(21, 2),
            _statement_point(22, 3),
        ],
        {0: 1, 1: 0, 2: 0, 3: 1},
        id="for_zero_iterations_single_line",
    ),
    pytest.param(
        "empty_while",
        [
            _statement_point(26, 0),
            _branch_point(27, 1, "loop_body"),
            _statement_point(28, 2),
            _statement_point(29, 3),
        ],
        {0: 1, 1: 0, 2: 0, 3: 1},
        id="while_zero_iterations_single_line",
    ),
    pytest.param(
        "not_entered_if_multiline",
        [
            _statement_point(33, 0),
            _branch_point(34, 1, "if_true"),
            _statement_point(37, 2),
            _statement_point(38, 3),
        ],
        {0: 1, 1: 0, 2: 0, 3: 1},
        id="if_false_multiline_header",
    ),
    pytest.param(
        "empty_for_multiline",
        [
            _statement_point(42, 0),
            _branch_point(43, 1, "loop_body"),
            _statement_point(46, 2),
            _statement_point(47, 3),
        ],
        {0: 1, 1: 0, 2: 0, 3: 1},
        id="for_zero_iterations_multiline_header",
    ),
    pytest.param(
        "empty_while_multiline",
        [
            _statement_point(51, 0),
            _branch_point(52, 1, "loop_body"),
            _statement_point(55, 2),
            _statement_point(56, 3),
        ],
        {0: 1, 1: 0, 2: 0, 3: 1},
        id="while_zero_iterations_multiline_header",
    ),
    pytest.param(
        "empty_for_typed_multiline",
        [
            _statement_point(60, 0),
            _branch_point(61, 1, "loop_body"),
            _statement_point(63, 2),
            _statement_point(64, 3),
        ],
        {0: 1, 1: 0, 2: 0, 3: 1},
        id="for_zero_iterations_typed_multiline_header",
    ),
]


@pytest.mark.parametrize("method,points,expected", _UNENTERED_CASES)
def test_playtest_unentered_branches_record_no_hits(
    godot_bin, imported_playtest_base, tmp_path, method, points, expected
):
    """Unentered if/loop bodies record 0 hits for their branch point.

    Regression: ``if_true``/``loop_body`` trackers injected before the
    header line fired whenever the enclosing statement ran, marking
    untaken branches covered. The trackers now inject inside the body
    after the header (resolving multiline headers to their colon line),
    so a never-entered body leaves its branch point at 0 while the
    statements around it still record.
    """
    project = _prepare_playtest_project(imported_playtest_base, tmp_path)
    result, output_path = _run_playtest(
        tmp_path,
        project,
        godot_bin,
        _plan_with_lines(points),
        {
            "GD_TOOLS_COVERAGE_PLAYTEST": "1",
            "GD_TOOLS_PLAYTEST_SUBJECT_METHOD": method,
        },
        driver_mode="notify_exit",
    )
    assert result.returncode == 0, result.stderr
    assert "EXIT_FLUSH_OK" in result.stdout

    data = json.loads(output_path.read_text(encoding="utf-8"))
    hits = data["files"][0]["hits"]
    for point_id, expected_hits in expected.items():
        assert hits.get(str(point_id), 0) == expected_hits


def test_playtest_static_func_is_instrumented(
    godot_bin, imported_playtest_base, tmp_path
):
    """A ``static func`` body instruments and records hits (FR-2).

    Regression: ``static func`` headers were once at risk of being
    treated as uninstrumentable, silently omitting the file. The driver
    calls the static method through an instance; every tracked point
    must record and the file must not appear in ``omitted``.
    """
    func_line = _subject_line("static func static_work")
    points = [
        _statement_point(
            _subject_line_after(func_line, "var value: int = 3"), 0
        ),
        _branch_point(
            _subject_line_after(func_line, "if value > 0:"), 1, "if_true"
        ),
        _statement_point(
            _subject_line_after(func_line, "value = value + 1"), 2
        ),
        _statement_point(_subject_line_after(func_line, "return value"), 3),
    ]
    project = _prepare_playtest_project(imported_playtest_base, tmp_path)
    result, output_path = _run_playtest(
        tmp_path,
        project,
        godot_bin,
        _plan_with_lines(points),
        {
            "GD_TOOLS_COVERAGE_PLAYTEST": "1",
            "GD_TOOLS_PLAYTEST_SUBJECT_METHOD": "static_work",
        },
        driver_mode="notify_exit",
    )
    assert result.returncode == 0, result.stderr
    assert "EXIT_FLUSH_OK" in result.stdout
    assert "SCRIPT ERROR" not in result.stderr

    data = json.loads(output_path.read_text(encoding="utf-8"))
    assert not data.get("omitted"), data.get("omitted")
    hits = data["files"][0]["hits"]
    for point_id in range(4):
        assert hits.get(str(point_id), 0) == 1


def test_playtest_warning_ignores_on_inferred_ternary(
    godot_bin, imported_playtest_base, tmp_path
):
    """``:=`` with wrapped ternary operands needs the plan annotation (FR-2).

    Wrapping the ternary arms makes the initializer statically
    ``Variant``; without the plan's same-line
    ``@warning_ignore("inference_on_variant")`` the instrumented file
    fails to reload (INFERENCE_ON_VARIANT is an error by default) and
    the playtest silently loses the file. With it, the true arm records
    and no omission is reported.
    """
    func_line = _subject_line("func inferred_ternary")
    var_line = _subject_line_after(func_line, "var value := 10 if flag else 20")
    true_point = _branch_point(var_line, 1, "ternary_true")
    true_point["operand_span"] = _operand_span(var_line, "10")
    false_point = _branch_point(var_line, 2, "ternary_false")
    false_point["operand_span"] = _operand_span(var_line, "20")
    points = [
        _statement_point(var_line, 0),
        true_point,
        false_point,
        _statement_point(_subject_line_after(func_line, "return value"), 3),
    ]
    plan = _plan_with_lines(points)
    plan["files"][0]["warning_ignores"] = [
        {"line": var_line, "warning": "inference_on_variant"}
    ]

    project = _prepare_playtest_project(imported_playtest_base, tmp_path)
    result, output_path = _run_playtest(
        tmp_path,
        project,
        godot_bin,
        plan,
        {
            "GD_TOOLS_COVERAGE_PLAYTEST": "1",
            "GD_TOOLS_PLAYTEST_SUBJECT_METHOD": "inferred_ternary",
        },
        driver_mode="notify_exit",
    )
    assert result.returncode == 0, result.stderr
    assert "EXIT_FLUSH_OK" in result.stdout
    assert "SCRIPT ERROR" not in result.stderr

    data = json.loads(output_path.read_text(encoding="utf-8"))
    assert not data.get("omitted"), data.get("omitted")
    hits = data["files"][0]["hits"]
    assert hits.get("0", 0) == 1  # var statement
    assert hits.get("1", 0) == 1  # ternary_true arm (default flag)
    assert hits.get("2", 0) == 0  # ternary_false arm
    assert hits.get("3", 0) == 1  # return statement


def test_playtest_blank_line_body_indent(
    godot_bin, imported_playtest_base, tmp_path
):
    """Blank lines after a header must not corrupt tracker indent (FR-2).

    Body-indent detection skips blank lines when choosing the tracker
    indentation; a blank line between the ``func``/``if`` header and its
    first statement used to risk mis-indented trackers that break the
    instrumented reload.
    """
    func_line = _subject_line("func blank_line_body")
    points = [
        _statement_point(
            _subject_line_after(func_line, "var value: int = 5"), 0
        ),
        _branch_point(
            _subject_line_after(func_line, "if value > 0:"), 1, "if_true"
        ),
        _statement_point(
            _subject_line_after(func_line, "value = value + 2"), 2
        ),
        _statement_point(_subject_line_after(func_line, "return value"), 3),
    ]
    project = _prepare_playtest_project(imported_playtest_base, tmp_path)
    result, output_path = _run_playtest(
        tmp_path,
        project,
        godot_bin,
        _plan_with_lines(points),
        {
            "GD_TOOLS_COVERAGE_PLAYTEST": "1",
            "GD_TOOLS_PLAYTEST_SUBJECT_METHOD": "blank_line_body",
        },
        driver_mode="notify_exit",
    )
    assert result.returncode == 0, result.stderr
    assert "EXIT_FLUSH_OK" in result.stdout
    assert "SCRIPT ERROR" not in result.stderr

    data = json.loads(output_path.read_text(encoding="utf-8"))
    assert not data.get("omitted"), data.get("omitted")
    hits = data["files"][0]["hits"]
    for point_id in range(4):
        assert hits.get(str(point_id), 0) == 1
