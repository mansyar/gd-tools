"""Per-arm boolean-operator coverage E2E: short-circuit arms measured
independently.

Exercises the public CLI against a fixture project with ``and``/``or``
subject suites so that the right-operand arm records only when the
operand actually evaluates under GDScript short-circuit semantics, the
``<op>_short`` arm is derived (site minus right), and behavioural
equivalence holds under instrumentation.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.usefixtures("godot_bin"),
]

NATIVE_FIXTURE = (
    Path(__file__).parent.parent
    / "fixtures"
    / "projects"
    / "native_test_project"
)


def _gd_tools_command() -> list[str]:
    """Use the installed CLI entry point when available."""
    bin_dir = Path(sys.executable).parent
    for name in ("gd-tools.exe", "gd-tools"):
        candidate = bin_dir / name
        if candidate.exists():
            return [str(candidate)]
    return [sys.executable, "-m", "gd_tools"]


def _setup_project(tmp_path: Path) -> Path:
    project = tmp_path / "native_test_project"
    shutil.copytree(NATIVE_FIXTURE, project)
    return project


def _run_cli(
    args: list[str], project: Path, godot_bin: str
) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    # Run the CLI against this checkout's src/ so worktree sessions test
    # their own code instead of a globally installed (editable) copy.
    repo_src = str(Path(__file__).resolve().parents[2] / "src")
    existing = env.get("PYTHONPATH")
    env["PYTHONPATH"] = (
        os.pathsep.join([repo_src, existing]) if existing else repo_src
    )
    env.update(
        {
            "GODOT_BIN": godot_bin,
            "GD_TOOLS_NO_UPDATE_CHECK": "1",
            "PYTHONIOENCODING": "utf-8",
        }
    )
    return subprocess.run(
        [*_gd_tools_command(), *args],
        cwd=project,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=120,
    )


def _coverage_artifacts(project: Path) -> tuple[dict, dict]:
    coverage_dir = project / ".gd-tools" / "coverage"
    plan = json.loads((coverage_dir / "plan.json").read_text(encoding="utf-8"))
    data = json.loads(
        (coverage_dir / "coverage.json").read_text(encoding="utf-8")
    )
    return plan, data


def _subject_hits(
    plan: dict, data: dict, filename: str, prefixes: tuple[str, ...]
) -> dict[tuple, int]:
    """Map (branch_type, line, operand_span, point_id) to hit counts.

    Keyed by span and id rather than branch type alone because chained
    operators emit several same-type points (one per right operand) and
    subject functions contribute same-type points on different lines.
    """
    entry = next(f for f in plan["files"] if f["path"].endswith(filename))
    ids = {
        (
            line["branch_type"],
            line["line"],
            tuple(line["operand_span"]) if line.get("operand_span") else None,
            line["id"],
        ): line["id"]
        for line in entry["lines"]
        if (line.get("branch_type") or "").startswith(prefixes)
    }
    file_data = next(
        f for f in data["files"] if f["file_id"] == entry["file_id"]
    )
    hits = file_data["hits"]
    return {
        key: int(hits.get(str(point_id), 0)) for key, point_id in ids.items()
    }


def _boolop_hits(plan: dict, data: dict) -> dict[tuple, int]:
    """Expression-arm hits for ``boolop_subject.gd`` (and/or arms)."""
    return _subject_hits(plan, data, "boolop_subject.gd", ("and_", "or_"))


def _hits_for(hits: dict, branch_type: str, line: int) -> list[int]:
    """Hit counts for one branch type on one line, ordered by point id.

    Point ids are assigned in AST visit order, which for flat operator
    chains corresponds to left-to-right operand order; the expected
    lists in the chained test rely on that correspondence.
    """
    return [
        count
        for key, count in sorted(hits.items(), key=lambda item: item[0][3])
        if key[0] == branch_type and key[1] == line
    ]


def _assert_hits(plan: dict, data: dict) -> dict[tuple, int]:
    """Assert-arm hits for ``assert_subject.gd`` (assert_true/false)."""
    return _subject_hits(plan, data, "assert_subject.gd", ("assert_",))


def _run_coverage_suite(
    tmp_path,
    godot_bin,
    suite: str,
    extra: list[str] | None = None,
    extra_files: dict[str, str] | None = None,
):
    project = _setup_project(tmp_path)
    for relative_path, content in (extra_files or {}).items():
        target = project / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")
    assert (
        _run_cli(["init", "--non-interactive"], project, godot_bin).returncode
        == 0
    )
    result = _run_cli(
        ["--quiet", "test", "--coverage", "--suite", suite, *(extra or [])],
        project,
        godot_bin,
    )
    return project, result


@pytest.mark.slow
def test_and_right_measured_when_right_evaluates(tmp_path, godot_bin):
    """``and`` with both operands evaluated records site and right only."""
    project, result = _run_coverage_suite(tmp_path, godot_bin, "AndBothSuite")

    assert result.returncode == 0, result.stdout + result.stderr
    plan, data = _coverage_artifacts(project)
    hits = _boolop_hits(plan, data)

    assert _hits_for(hits, "and_site", 6) == [1]
    assert _hits_for(hits, "and_right", 6) == [1]
    # The right operand evaluated, so the short-circuit arm never fired.
    assert _hits_for(hits, "and_short", 6) == [0]


@pytest.mark.slow
def test_and_right_not_measured_when_short_circuited(tmp_path, godot_bin):
    """``and`` with a false left operand skips the right operand."""
    project, result = _run_coverage_suite(tmp_path, godot_bin, "AndShortSuite")

    assert result.returncode == 0, result.stdout + result.stderr
    plan, data = _coverage_artifacts(project)
    hits = _boolop_hits(plan, data)

    assert _hits_for(hits, "and_site", 6) == [1]
    assert _hits_for(hits, "and_right", 6) == [0]
    assert _hits_for(hits, "and_short", 6) == [1]


@pytest.mark.slow
def test_or_right_measured_when_left_false(tmp_path, godot_bin):
    """``or`` with a false left operand evaluates the right operand."""
    project, result = _run_coverage_suite(tmp_path, godot_bin, "OrRightSuite")

    assert result.returncode == 0, result.stdout + result.stderr
    plan, data = _coverage_artifacts(project)
    hits = _boolop_hits(plan, data)

    assert _hits_for(hits, "or_site", 10) == [1]
    assert _hits_for(hits, "or_right", 10) == [1]
    assert _hits_for(hits, "or_short", 10) == [0]


@pytest.mark.slow
def test_or_right_not_measured_when_left_true(tmp_path, godot_bin):
    """``or`` with a true left operand skips the right operand."""
    project, result = _run_coverage_suite(tmp_path, godot_bin, "OrShortSuite")

    assert result.returncode == 0, result.stdout + result.stderr
    plan, data = _coverage_artifacts(project)
    hits = _boolop_hits(plan, data)

    assert _hits_for(hits, "or_site", 10) == [1]
    assert _hits_for(hits, "or_right", 10) == [0]
    assert _hits_for(hits, "or_short", 10) == [1]


@pytest.mark.slow
def test_chained_and_arms_measured_independently(tmp_path, godot_bin):
    """Each operator in a chain tracks its own right operand."""
    project, result = _run_coverage_suite(tmp_path, godot_bin, "ChainSuite")

    assert result.returncode == 0, result.stdout + result.stderr
    plan, data = _coverage_artifacts(project)
    hits = _boolop_hits(plan, data)

    # ``a and b and c`` with a=true, b=false: the first right operand (b)
    # evaluates, the second (c) never does.
    assert _hits_for(hits, "and_site", 14) == [1]
    assert _hits_for(hits, "and_right", 14) == [1, 0]
    # Short arms derive from the preceding link: short_0 = site - right_0
    # and short_1 = right_0 - right_1. b evaluated (first short never
    # fired) but c never did (second short fired once).
    assert _hits_for(hits, "and_short", 14) == [0, 1]


@pytest.mark.slow
def test_chained_and_short_arms_derive_from_preceding_link(tmp_path, godot_bin):
    """A chain short-circuited at its first link fires only ``short_0``.

    Regression: deriving every ``<op>_short`` as ``site - right`` pairs
    short_1 with the site, so with ``a`` false both shorts report 1 even
    though the second operator was never reached. Chaining each short to
    its preceding link (``short_1 = right_0 - right_1``) gives [1, 0].
    """
    suite_source = (
        "extends GdToolsTest\n"
        "class_name ChainShortSuite\n"
        "\n"
        "\n"
        "func test_chain_short_circuits_at_first_operator() -> void:\n"
        "\t# a and b and c with a=false: neither b nor c evaluates.\n"
        "\tassert_eq(BoolopCoverageSubject.new().chain(false, true, true), false)\n"
    )
    project, result = _run_coverage_suite(
        tmp_path,
        godot_bin,
        "ChainShortSuite",
        extra_files={"test/boolop_chain_short_suite.gd": suite_source},
    )

    assert result.returncode == 0, result.stdout + result.stderr
    plan, data = _coverage_artifacts(project)
    hits = _boolop_hits(plan, data)

    assert _hits_for(hits, "and_site", 14) == [1]
    assert _hits_for(hits, "and_right", 14) == [0, 0]
    assert _hits_for(hits, "and_short", 14) == [1, 0]


@pytest.mark.slow
def test_behavioral_equivalence_under_instrumentation(tmp_path, godot_bin):
    """Wrapping is semantically transparent (FR-3).

    Each right operand evaluates exactly when the original short-circuit
    semantics reach it, and returned values are unchanged.
    """
    _, result = _run_coverage_suite(tmp_path, godot_bin, "BoolopBehaviorSuite")

    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.slow
def test_assert_true_measured_when_condition_holds(tmp_path, godot_bin):
    """A passing assert records its true arm and never its false arm."""
    project, result = _run_coverage_suite(
        tmp_path, godot_bin, "AssertTrueSuite"
    )

    assert result.returncode == 0, result.stdout + result.stderr
    plan, data = _coverage_artifacts(project)
    hits = _assert_hits(plan, data)

    assert _hits_for(hits, "assert_true", 6) == [1]
    assert _hits_for(hits, "assert_false", 6) == [0]


@pytest.mark.slow
def test_unknown_branch_type_fails_loudly(tmp_path, godot_bin):
    """A plan with an unimplemented branch type must fail the run loudly.

    A v7 plan read by an older collector would silently mis-measure the
    new expression arms; the collector must refuse to activate instead
    (loud-failure handshake). The unknown type is injected into the
    cached plan between two runs — the second run hits the plan cache,
    so the collector sees the patched plan.
    """
    project, result = _run_coverage_suite(tmp_path, godot_bin, "AndBothSuite")
    assert result.returncode == 0, result.stdout + result.stderr

    plan_path = project / ".gd-tools" / "coverage" / "plan.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    subject = next(
        f for f in plan["files"] if f["path"].endswith("boolop_subject.gd")
    )
    subject["lines"].append(
        {"line": 6, "id": 9999, "type": "branch", "branch_type": "future_arm"}
    )
    plan_path.write_text(json.dumps(plan), encoding="utf-8")

    second = _run_cli(
        ["--quiet", "test", "--coverage", "--suite", "AndBothSuite"],
        project,
        godot_bin,
    )
    combined = second.stdout + second.stderr
    assert second.returncode != 0, combined
    # The collector's refusal must name the unsupported type itself; a
    # failure for any other reason would not prove the loud handshake.
    assert "future_arm" in combined, combined


@pytest.mark.slow
def test_hit_bool_records_exactly_one_arm(tmp_path, godot_bin):
    """One hit_bool call records exactly one arm and passes the value.

    A firing assert halts headless debug runs (the engine never quits),
    so the false arm cannot be observed through a real assert. This test
    drives the collector's own hit_bool entry point through both truth
    values, the same call the assert instrumentation emits.
    """
    project = _setup_project(tmp_path)
    assert (
        _run_cli(["init", "--non-interactive"], project, godot_bin).returncode
        == 0
    )
    # A coverage run installs the addon the probe drives.
    suite_result = _run_cli(
        ["--quiet", "test", "--coverage", "--suite", "AssertTrueSuite"],
        project,
        godot_bin,
    )
    assert suite_result.returncode == 0, (
        suite_result.stdout + suite_result.stderr
    )

    env = os.environ.copy()
    env.update({"GODOT_BIN": godot_bin, "PYTHONIOENCODING": "utf-8"})
    probe = subprocess.run(
        [
            godot_bin,
            "--headless",
            "--path",
            str(project),
            "--script",
            "res://collector_probe.gd",
        ],
        cwd=project,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=120,
    )
    assert probe.returncode == 0, probe.stdout + probe.stderr

    out = json.loads(
        (project / "collector_probe_out.json").read_text(encoding="utf-8")
    )
    file_hits = out["files"][0]["hits"]
    # Two calls, one arm each: the true call hit 10 only, the false call
    # hit 11 only.
    assert file_hits == {"10": 1, "11": 1}
    values = (project / "collector_probe_values.txt").read_text(
        encoding="utf-8"
    )
    assert (
        values.strip() == "activated=true kept=true dropped=false written=true"
    )
