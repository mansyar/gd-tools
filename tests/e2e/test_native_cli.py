"""Public CLI E2E coverage for the native test runtime."""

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
SRC_DIR = Path(__file__).resolve().parents[2] / "src"


def _gd_tools_command() -> list[str]:
    """Run this checkout's package, falling back to an installed CLI."""
    if (SRC_DIR / "gd_tools").is_dir():
        return [sys.executable, "-m", "gd_tools"]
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
    env.update(
        {
            "GODOT_BIN": godot_bin,
            "GD_TOOLS_NO_UPDATE_CHECK": "1",
            "PYTHONIOENCODING": "utf-8",
        }
    )
    inherited_pythonpath = env.get("PYTHONPATH")
    env["PYTHONPATH"] = (
        f"{SRC_DIR}{os.pathsep}{inherited_pythonpath}"
        if inherited_pythonpath
        else str(SRC_DIR)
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


def test_native_cli_init_installs_native_runtime_without_gut(
    tmp_path, godot_bin
):
    """Native init deploys the addon and leaves GUT opt-in."""
    project = _setup_project(tmp_path)

    result = _run_cli(["init", "--non-interactive"], project, godot_bin)

    assert result.returncode == 0, result.stdout + result.stderr
    assert (project / "addons" / "gd-tools-test" / "gd_tools_test.gd").is_file()
    assert not (project / "addons" / "gut").exists()
    assert not (project / ".gutconfig.json").exists()
    assert 'runtime = "native"' in (project / "gd-tools.toml").read_text(
        encoding="utf-8"
    )


@pytest.mark.e2e_smoke
def test_native_cli_defaults_to_native_and_writes_junit(tmp_path, godot_bin):
    """The default test command runs native suites and emits JUnit XML."""
    project = _setup_project(tmp_path)
    assert (
        _run_cli(["init", "--non-interactive"], project, godot_bin).returncode
        == 0
    )

    result = _run_cli(
        [
            "--quiet",
            "test",
            "--suite",
            "NativeFixtureSuite",
            "--junit-xml",
            ".gd-tools/native-results.xml",
        ],
        project,
        godot_bin,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    junit = project / ".gd-tools" / "native-results.xml"
    assert junit.is_file()
    content = junit.read_text(encoding="utf-8")
    assert "test_pass" in content
    assert "test_async" in content

    indexes = sorted(
        (project / ".gd-tools" / "artifacts").glob("*/artifacts.json")
    )
    assert len(indexes) == 1
    index = json.loads(indexes[0].read_text(encoding="utf-8"))
    assert index["status"] == "passed"
    native_results = [Path(entry["result"]) for entry in index["suites"]]
    assert len(native_results) == 1
    native_payload = json.loads(native_results[0].read_text(encoding="utf-8"))
    assert native_payload["status"] == "passed"
    assert {test["name"] for test in native_payload["tests"]} == {
        "test_pass",
        "test_async",
    }


def test_native_cli_enforces_tag_selection(tmp_path, godot_bin):
    """A tag with no matching suites produces discovery guidance."""
    project = _setup_project(tmp_path)
    assert (
        _run_cli(["init", "--non-interactive"], project, godot_bin).returncode
        == 0
    )

    result = _run_cli(
        ["--quiet", "test", "--tag", "does-not-exist"],
        project,
        godot_bin,
    )

    assert result.returncode == 2
    assert "No test suites were found" in result.stdout + result.stderr


def test_native_cli_preserves_exact_file_selector(tmp_path, godot_bin):
    """Selecting one file does not execute failing sibling suites."""
    project = _setup_project(tmp_path)
    assert (
        _run_cli(["init", "--non-interactive"], project, godot_bin).returncode
        == 0
    )

    result = _run_cli(
        ["--quiet", "test", "test/native_suite.gd"],
        project,
        godot_bin,
    )

    assert result.returncode == 0, result.stdout + result.stderr


def test_native_cli_selects_use_parameters_case_by_original_index(
    tmp_path, godot_bin
):
    """Selecting the second ``use_parameters`` case runs that case (F1).

    ``NativeUseParametersSuite.test_item`` asserts its parameter equals
    ``"alpha"``: the first declared case passes and the second (``beta``)
    fails when it is actually executed. Selecting ``test_item[beta]`` must
    therefore fail; before the fix the runner resolved the trimmed value
    list at index 0, ran ``alpha``, and wrongly passed while reporting
    the case as ``test_item[beta]``.
    """
    project = _setup_project(tmp_path)
    assert (
        _run_cli(["init", "--non-interactive"], project, godot_bin).returncode
        == 0
    )

    result = _run_cli(
        [
            "--quiet",
            "test",
            "--suite",
            "NativeUseParametersSuite",
            "--test",
            "test_item[beta]",
            "--junit-xml",
            ".gd-tools/native-results.xml",
        ],
        project,
        godot_bin,
    )

    assert result.returncode == 1, result.stdout + result.stderr
    content = (project / ".gd-tools" / "native-results.xml").read_text(
        encoding="utf-8"
    )
    assert "test_item[beta]" in content
    assert "test_item[alpha]" not in content

    indexes = sorted(
        (project / ".gd-tools" / "artifacts").glob("*/artifacts.json")
    )
    assert len(indexes) == 1
    index = json.loads(indexes[0].read_text(encoding="utf-8"))
    assert index["status"] == "failed"
    native_results = [Path(entry["result"]) for entry in index["suites"]]
    assert len(native_results) == 1
    native_payload = json.loads(native_results[0].read_text(encoding="utf-8"))
    assert [
        (test["name"], test["status"]) for test in native_payload["tests"]
    ] == [("test_item[beta]", "failed")]


def test_native_cli_preserves_failure_and_no_exit_exit_codes(
    tmp_path, godot_bin
):
    """Native assertion failures map to 1 unless suppression is requested."""
    project = _setup_project(tmp_path)
    assert (
        _run_cli(["init", "--non-interactive"], project, godot_bin).returncode
        == 0
    )

    failed = _run_cli(
        ["--quiet", "test", "--suite", "NativeLifecycleSuite"],
        project,
        godot_bin,
    )
    suppressed = _run_cli(
        [
            "--quiet",
            "test",
            "--suite",
            "NativeLifecycleSuite",
            "--no-exit-code",
        ],
        project,
        godot_bin,
    )

    assert failed.returncode == 1, failed.stdout + failed.stderr
    assert suppressed.returncode == 0, suppressed.stdout + suppressed.stderr


def test_native_cli_empty_selection_gives_selection_guidance(
    tmp_path, godot_bin
):
    """A missing selection explains what discovery accepts."""
    project = _setup_project(tmp_path)
    assert (
        _run_cli(["init", "--non-interactive"], project, godot_bin).returncode
        == 0
    )

    result = _run_cli(
        ["--quiet", "test", "--suite", "DoesNotExist"],
        project,
        godot_bin,
    )

    assert result.returncode == 2
    assert "No test suites were found" in result.stdout + result.stderr


@pytest.mark.slow
def test_native_cli_writes_coverage_artifacts(tmp_path, godot_bin):
    """The public native command produces plan, data, and report artifacts."""
    project = _setup_project(tmp_path)
    assert (
        _run_cli(["init", "--non-interactive"], project, godot_bin).returncode
        == 0
    )

    result = _run_cli(
        [
            "--quiet",
            "test",
            "--coverage",
            "--suite",
            "NativeCoverageSuite",
        ],
        project,
        godot_bin,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    coverage_dir = project / ".gd-tools" / "coverage"
    assert (coverage_dir / "plan.json").is_file()
    assert (coverage_dir / "coverage.json").is_file()


def test_native_cli_explicit_gut_runtime_is_rejected_with_guidance(
    tmp_path, godot_bin
):
    """``--runtime gut`` is rejected with migration guidance (FR-6)."""
    project = _setup_project(tmp_path)
    assert (
        _run_cli(["init", "--non-interactive"], project, godot_bin).returncode
        == 0
    )

    result = _run_cli(
        ["--quiet", "test", "--runtime", "gut"],
        project,
        godot_bin,
    )

    assert result.returncode == 2
    output = result.stdout + result.stderr
    assert "removed in v0.6.0" in output
    assert "gd-tools migrate" in output
    assert "docs/gut-migration.md" in output


def _mixed_status_suite_source(class_name: str, *, failed_first: bool) -> str:
    """Build a one-failure/one-error suite with a controlled test order.

    The "error" test passes its body but fails ``after_each`` (armed by an
    instance flag), which the runner reports as an infrastructure ``error``
    rather than a test ``failed``. A script-error test would not isolate
    FR-6: engine errors independently escalate the run status to ``error``
    at finish time, masking the per-test precedence being pinned here.
    """
    failure_body = ('\tassert_true(false, "deliberate failure")',)
    error_body = ("\tfail_cleanup = true",)

    def test_source(name: str, body: tuple[str, ...]) -> str:
        return "\n".join([f"func {name}() -> void:", *body])

    bodies = (
        [("test_a_fails", failure_body), ("test_b_errors", error_body)]
        if failed_first
        else [("test_a_errors", error_body), ("test_b_fails", failure_body)]
    )
    lines = [
        "extends GdToolsTest",
        f"class_name {class_name}",
        "",
        "var fail_cleanup := false",
        "",
        "func after_each() -> void:",
        "\tif fail_cleanup:",
        '\t\tassert_true(false, "deliberate cleanup failure")',
        "",
        *[test_source(name, body) for name, body in bodies],
    ]
    return "\n".join(lines) + "\n"


def test_native_cli_error_status_dominates_failed_in_both_orders(
    tmp_path, godot_bin
):
    """An errored test makes the suite ``error`` regardless of order.

    A suite holding one failed and one errored test must report
    ``status == "error"`` (exit code 2) whether the failure or the error
    runs first; ``error`` outranks ``failed``.
    """
    project = _setup_project(tmp_path)
    (project / "test" / "mixed_failed_first_suite.gd").write_text(
        _mixed_status_suite_source(
            "NativeMixedFailedFirstSuite", failed_first=True
        ),
        encoding="utf-8",
    )
    (project / "test" / "mixed_error_first_suite.gd").write_text(
        _mixed_status_suite_source(
            "NativeMixedErrorFirstSuite", failed_first=False
        ),
        encoding="utf-8",
    )
    assert (
        _run_cli(["init", "--non-interactive"], project, godot_bin).returncode
        == 0
    )

    cases = [
        (
            "NativeMixedFailedFirstSuite",
            {"test_a_fails": "failed", "test_b_errors": "error"},
        ),
        (
            "NativeMixedErrorFirstSuite",
            {"test_a_errors": "error", "test_b_fails": "failed"},
        ),
    ]
    for suite_name, expected_statuses in cases:
        result = _run_cli(
            ["--quiet", "test", "--suite", suite_name],
            project,
            godot_bin,
        )

        assert result.returncode == 2, result.stdout + result.stderr
        indexes = sorted(
            (project / ".gd-tools" / "artifacts").glob("*/artifacts.json")
        )
        assert len(indexes) == 1
        index = json.loads(indexes[0].read_text(encoding="utf-8"))
        assert index["status"] == "error", index
        native_results = [Path(entry["result"]) for entry in index["suites"]]
        assert len(native_results) == 1
        payload = json.loads(native_results[0].read_text(encoding="utf-8"))
        assert payload["status"] == "error", payload
        assert {test["name"]: test["status"] for test in payload["tests"]} == (
            expected_statuses
        )
