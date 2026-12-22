"""Unit tests for the native test CLI adapter."""

import json
import os
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from gd_tools.coverage.plan_generator import (
    CoveragePlan,
    PLAN_VERSION,
    read_plan_json,
)
from gd_tools.errors import (
    ConfigError,
    CoverageThresholdError,
    GdToolsError,
    GitChangeError,
    TestFailureError,
)
from gd_tools.native_test.command import (
    _generate_native_report,
    _narrow_changed_suites,
    _prepare_coverage,
    _test_directories,
    _write_junit_xml,
    run_native_test_command,
)
from gd_tools.native_test.preflight import NativePreflightError
from gd_tools.native_test.protocol import (
    NativeExecutionMode,
    NativePreflightResult,
    NativeRunResult,
    NativeSuite,
    NativeSuiteIntegration,
    NativeTest,
    NativeTestResult,
    RuntimeMode,
)
from gd_tools.test_results import TestDetail, TestResult

pytestmark = pytest.mark.unit


def _native_result(
    status: str = "passed",
    tests: list[NativeTestResult] | None = None,
) -> NativeRunResult:
    return NativeRunResult(
        run_id="run-1",
        status=status,
        tests=(
            tests
            if tests is not None
            else [
                NativeTestResult(
                    suite="ExampleSuite", name="test_ok", status="passed"
                )
            ]
        ),
    )


def _config() -> SimpleNamespace:
    return SimpleNamespace(
        godot=SimpleNamespace(),
        test=SimpleNamespace(
            test_dirs=["test"],
            timeout_seconds=5.0,
            retries=0,
            tags=[],
        ),
        coverage=SimpleNamespace(
            output_dir=".gd-tools/coverage",
            exclude=[],
            test_dirs=["test"],
            format="text",
        ),
    )


def _preflight(suites: list[NativeSuite]) -> NativePreflightResult:
    return NativePreflightResult(status="ok", suites=suites)


def test_test_directories_preserves_explicit_file_selector(tmp_path):
    """The adapter keeps an explicit file path exact for discovery."""
    selected = tmp_path / "test" / "selected.gd"
    selected.parent.mkdir(parents=True)
    selected.touch()

    assert _test_directories(tmp_path, [str(selected)], _config()) == [
        str(selected)
    ]


def test_to_test_result_normalizes_statuses_and_writes_junit(tmp_path):
    """Native statuses map to the existing TestResult contract and JUnit XML."""
    from gd_tools.native_test.command import _to_test_result

    native = _native_result(
        "failed",
        [
            NativeTestResult(
                suite="ExampleSuite",
                name="test_pass",
                status="passed",
                duration_seconds=0.1,
            ),
            NativeTestResult(
                suite="ExampleSuite",
                name="test_fail",
                status="failed",
                duration_seconds=0.2,
                message="expected true",
            ),
            NativeTestResult(
                suite="ExampleSuite",
                name="test_skip",
                status="skipped",
                duration_seconds=0.0,
            ),
        ],
    )

    result = _to_test_result(native, tmp_path, str(tmp_path / "results.xml"))

    assert isinstance(result, TestResult)
    assert (result.total, result.passed, result.failed, result.skipped) == (
        3,
        1,
        1,
        1,
    )
    assert [detail.status for detail in result.test_details] == [
        "pass",
        "fail",
        "skip",
    ]
    root = ET.parse(tmp_path / "results.xml").getroot()
    assert root.find("testsuite").attrib["tests"] == "3"
    assert root.find("testsuite/testcase/failure") is not None
    assert root.find("testsuite/testcase[3]/skipped") is not None


def test_to_test_result_maps_retry_metadata(tmp_path):
    """Retry attempts and the first failure message reach the details."""
    from gd_tools.native_test.command import _to_test_result

    native = _native_result(
        "passed",
        [
            NativeTestResult(
                suite="ExampleSuite",
                name="test_flaky",
                status="passed",
                attempts=2,
                first_failure_message="expected 1 to be 2",
            ),
        ],
    )

    result = _to_test_result(native, tmp_path, str(tmp_path / "results.xml"))

    detail = result.test_details[0]
    assert (detail.attempts, detail.first_failure_message) == (
        2,
        "expected 1 to be 2",
    )


def test_run_native_command_propagates_filters_and_timeout(tmp_path):
    """The adapter passes discovery filters and the process timeout through."""
    suite = NativeSuite(name="ExampleSuite", path="res://test/example.gd")
    native = _native_result()
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[suite],
        ) as discover,
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            return_value=_preflight([suite]),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests", return_value=native
        ) as run,
        patch("gd_tools.native_test.command._generate_native_report"),
        patch("gd_tools.native_test.command.format_test_results"),
    ):
        result = run_native_test_command(
            _config(),
            suite="ExampleSuite",
            test_name="test_ok",
            tags=["smoke"],
            test_timeout=1.5,
            timeout=42,
        )

    assert result.failed == 0
    discover.assert_called_once_with(
        tmp_path,
        ["test"],
        suite="ExampleSuite",
        test="test_ok",
        tags=["smoke"],
        timeout_seconds=1.5,
        retries=0,
    )
    assert run.call_args.kwargs["process_timeout"] == 42.0
    assert run.call_args.kwargs["coverage"] is None


def test_run_native_command_forwards_durations_to_reporting():
    """The durations setting reaches format_test_results."""
    suite = NativeSuite(name="ExampleSuite", path="res://test/example.gd")
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=Path("."),
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[suite],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            return_value=_preflight([suite]),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests",
            return_value=_native_result(),
        ),
        patch("gd_tools.native_test.command._generate_native_report"),
        patch("gd_tools.native_test.command.format_test_results") as fmt,
    ):
        run_native_test_command(_config(), durations=7)

    assert fmt.call_args.kwargs["durations"] == 7


def test_run_native_command_durations_default_is_none():
    """Without a durations argument, reporting sees durations=None."""
    suite = NativeSuite(name="ExampleSuite", path="res://test/example.gd")
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=Path("."),
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[suite],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            return_value=_preflight([suite]),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests",
            return_value=_native_result(),
        ),
        patch("gd_tools.native_test.command._generate_native_report"),
        patch("gd_tools.native_test.command.format_test_results") as fmt,
    ):
        run_native_test_command(_config())

    assert fmt.call_args.kwargs["durations"] is None


def test_run_native_command_durations_renders_slowest_table(capsys):
    """A real run with durations=2 prints the two slowest tests.

    Also proves composition: the table renders alongside the suite
    filter and parallel count, which still reach discovery and the
    native runner.
    """
    suite = NativeSuite(name="ExampleSuite", path="res://test/example.gd")
    native = _native_result(
        tests=[
            NativeTestResult(
                suite="ExampleSuite",
                name="test_a",
                status="passed",
                duration_seconds=2.0,
            ),
            NativeTestResult(
                suite="ExampleSuite",
                name="test_b",
                status="passed",
                duration_seconds=0.7,
            ),
            NativeTestResult(
                suite="ExampleSuite",
                name="test_c",
                status="passed",
                duration_seconds=0.3,
            ),
        ]
    )
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=Path("."),
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[suite],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            return_value=_preflight([suite]),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests",
            return_value=native,
        ),
        patch("gd_tools.native_test.command._generate_native_report"),
    ):
        run_native_test_command(
            _config(), durations=2, suite="ExampleSuite", parallel=2
        )

    captured = capsys.readouterr()
    assert "Slowest Tests" in captured.out
    assert "test_a" in captured.out
    assert "test_b" in captured.out
    assert "test_c" not in captured.out


def test_run_native_command_preflights_once_before_suite_processes(
    tmp_path,
):
    """Import, one preflight, and isolated suite execution stay ordered."""
    plain = NativeSuite(
        name="PlainSuite",
        path="res://test/plain.gd",
        tests=[NativeTest(name="test_ok")],
    )
    windowed = NativeSuite(
        name="WindowedSuite",
        path="res://test/windowed.gd",
        tests=[NativeTest(name="test_ok")],
        integration=NativeSuiteIntegration(mode=NativeExecutionMode.WINDOWED),
    )
    native = _native_result()
    events = []

    def fake_import(*args, **kwargs):
        events.append("import")

    def fake_preflight(project_root, manifest, **kwargs):
        events.append("preflight")
        assert manifest.suites == [plain, windowed]
        assert kwargs["godot_binary"] == "godot"
        assert kwargs["timeout_seconds"] == 42.0
        return _preflight([windowed, plain])

    def fake_run(project_root, suites, godot_binary, **kwargs):
        events.append("suites")
        assert suites == [windowed, plain]
        assert suites[0].integration.mode == NativeExecutionMode.WINDOWED
        assert kwargs["run_id"]
        assert kwargs["work_dir"] == (
            tmp_path / ".gd-tools" / "artifacts" / kwargs["run_id"] / "native"
        )
        return native

    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch(
            "gd_tools.native_test.command._import_project",
            side_effect=fake_import,
        ),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[plain, windowed],
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            side_effect=fake_preflight,
        ) as preflight,
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests",
            side_effect=fake_run,
        ) as run,
        patch("gd_tools.native_test.command._generate_native_report"),
        patch("gd_tools.native_test.command.format_test_results"),
    ):
        result = run_native_test_command(_config(), timeout=42)

    assert result.failed == 0
    assert events == ["import", "preflight", "suites"]
    preflight.assert_called_once()
    run.assert_called_once()
    run_id = run.call_args.kwargs["run_id"]
    assert preflight.call_args.kwargs["run_dir"] == (
        tmp_path / ".gd-tools" / "artifacts" / run_id / "preflight"
    )


def _run_with_preflight_capture(tmp_path, suites, **command_kwargs):
    """Drive run_native_test_command and capture the preflight manifest."""
    captured: dict = {}

    def fake_preflight(project_root, manifest, **kwargs):
        captured["manifest"] = manifest
        captured["kwargs"] = kwargs
        return _preflight(suites)

    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=suites,
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            side_effect=fake_preflight,
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests",
            return_value=_native_result(),
        ),
        patch("gd_tools.native_test.command._generate_native_report"),
        patch("gd_tools.native_test.command.format_test_results"),
        patch("gd_tools.native_test.command.output.print_info") as notice,
    ):
        run_native_test_command(_config(), **command_kwargs)
        captured["notice_calls"] = notice.call_args_list

    return captured


def test_preflight_manifest_declares_native_runtime_for_native_only_runs(
    tmp_path,
):
    """A native-only run keeps the native runtime marker on the manifest."""
    manifest = _run_with_preflight_capture(
        tmp_path,
        [NativeSuite(name="ExampleSuite", path="res://test/example.gd")],
    )["manifest"]

    assert manifest.runtime == RuntimeMode.NATIVE


def test_preflight_cache_uses_project_scoped_directory(tmp_path):
    """The cache lives at project scope so entries survive across run ids."""
    captured = _run_with_preflight_capture(
        tmp_path,
        [NativeSuite(name="ExampleSuite", path="res://test/example.gd")],
    )

    assert captured["kwargs"]["cache_dir"] == (
        tmp_path / ".gd-tools" / "native" / "preflight-cache"
    )


def test_no_cache_flag_bypasses_the_preflight_cache(tmp_path):
    """``--no-cache`` disables both preflight-cache read and write."""
    captured = _run_with_preflight_capture(
        tmp_path,
        [NativeSuite(name="ExampleSuite", path="res://test/example.gd")],
        no_cache=True,
    )

    assert captured["kwargs"]["use_cache"] is False


def test_native_only_run_prints_no_bridge_notice(tmp_path):
    """Pure native runs do not mention the bridge."""
    native = NativeSuite(name="ExampleSuite", path="res://test/example.gd")
    captured = _run_with_preflight_capture(tmp_path, [native])

    notices = [str(call.args[0]) for call in captured["notice_calls"]]
    assert not any("compatibility bridge" in notice for notice in notices)


def test_run_native_command_propagates_preflight_failure(tmp_path):
    """Preflight infrastructure failures stop before suite execution."""
    suite = NativeSuite(name="ExampleSuite", path="res://test/example.gd")
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[suite],
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            side_effect=NativePreflightError("invalid integration declaration"),
        ),
        patch("gd_tools.native_test.command.run_native_tests") as run,
    ):
        with pytest.raises(NativePreflightError, match="invalid integration"):
            run_native_test_command(_config())

    run.assert_not_called()
    indexes = list(
        (tmp_path / ".gd-tools" / "artifacts").glob("*/artifacts.json")
    )
    assert len(indexes) == 1
    index = json.loads(indexes[0].read_text(encoding="utf-8"))
    assert index["status"] == "error"
    assert index["preflight"]["result"].endswith("preflight.result.json")


def test_run_native_command_marks_the_run_before_preflight_runs(tmp_path):
    """A run that dies before publishing an index is still prunable.

    The marker is written before preflight, so a run that never reaches
    ``publish_artifact_index`` still leaves a directory retention recognizes.
    Without this, the write would be reachable only through pre-existing
    prune tests, which hand-build the marker instead of calling the writer.
    """
    suite = NativeSuite(name="ExampleSuite", path="res://test/example.gd")
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[suite],
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            side_effect=RuntimeError("preflight process died"),
        ),
    ):
        with pytest.raises(RuntimeError, match="preflight process died"):
            run_native_test_command(_config())

    run_dirs = [
        path
        for path in (tmp_path / ".gd-tools" / "artifacts").iterdir()
        if path.is_dir()
    ]
    assert len(run_dirs) == 1
    assert (run_dirs[0] / ".gdtools-run").exists()
    assert not (run_dirs[0] / "artifacts.json").exists()


def test_run_native_command_reports_a_failing_run_directory_creation(tmp_path):
    """An unwritable artifact root is an environment error, not a traceback."""
    suite = NativeSuite(name="ExampleSuite", path="res://test/example.gd")
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[suite],
        ),
        patch(
            "gd_tools.native_test.command.mark_run_started",
            side_effect=OSError("no space left on device"),
        ),
    ):
        with pytest.raises(GdToolsError, match="run directory") as excinfo:
            run_native_test_command(_config())

    assert excinfo.value.exit_code == 2
    assert "no space left on device" in str(excinfo.value)


def test_run_native_command_empty_suites_gives_gut_guidance(tmp_path):
    """A GUT-only or empty project gets actionable runtime guidance."""
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[],
        ),
    ):
        with pytest.raises(
            ConfigError, match=r"Add a suite extending GdToolsTest"
        ):
            run_native_test_command(_config())


def test_run_native_command_raises_failure_unless_no_exit_code(tmp_path):
    """Test failures preserve the existing exit-code contract."""
    suite = NativeSuite(name="ExampleSuite", path="res://test/example.gd")
    native = _native_result(
        "failed",
        [
            NativeTestResult(
                suite="ExampleSuite", name="test_fail", status="failed"
            )
        ],
    )
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[suite],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            return_value=_preflight([suite]),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests", return_value=native
        ),
        patch("gd_tools.native_test.command._generate_native_report"),
        patch("gd_tools.native_test.command.format_test_results"),
    ):
        with pytest.raises(TestFailureError):
            run_native_test_command(_config())
        result = run_native_test_command(_config(), no_exit_code=True)

    assert result.failed == 1


def test_run_native_command_prioritizes_test_failure_over_coverage_threshold(
    tmp_path,
):
    """A test failure remains the primary error when coverage also fails."""
    suite = NativeSuite(name="ExampleSuite", path="res://test/example.gd")
    native = _native_result(
        "failed",
        [
            NativeTestResult(
                suite="ExampleSuite", name="test_fail", status="failed"
            )
        ],
    )
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[suite],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            return_value=_preflight([suite]),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests", return_value=native
        ),
        patch(
            "gd_tools.native_test.command._generate_native_report",
            side_effect=CoverageThresholdError("below threshold"),
        ),
    ):
        with pytest.raises(TestFailureError):
            run_native_test_command(_config(), coverage=True, min_percent=100)

    # Results are always rendered before the coverage error is raised, so
    # the JUnit XML exists even when the threshold also fails (FR-8).
    assert (tmp_path / ".gd-tools" / "results.xml").is_file()


def test_run_native_command_renders_results_before_coverage_threshold(
    tmp_path, capsys
):
    """Coverage-only failure still renders results, seed, and fail-fast notes.

    With every test passing, a threshold failure is the only error; the
    JUnit XML, formatted results, random-order seed line, and fail-fast
    warning must all appear before ``CoverageThresholdError`` propagates,
    and the threshold error must still be the one raised (FR-8).
    """
    suite = NativeSuite(name="ExampleSuite", path="res://test/example.gd")
    native = _native_result("passed")
    native.fail_fast = {"trigger": "ExampleSuite", "skipped": 1, "planned": 2}
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[suite],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            return_value=_preflight([suite]),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests", return_value=native
        ),
        patch(
            "gd_tools.native_test.command._generate_native_report",
            side_effect=CoverageThresholdError("below threshold"),
        ),
        patch(
            "gd_tools.native_test.command.format_test_results"
        ) as format_results,
    ):
        with pytest.raises(CoverageThresholdError):
            run_native_test_command(
                _config(),
                coverage=True,
                min_percent=100,
                random_order=True,
                seed=42,
            )

    assert (tmp_path / ".gd-tools" / "results.xml").is_file()
    format_results.assert_called_once()
    out = capsys.readouterr().out
    assert "Random order: seed 42" in out
    assert "Stopped early: fail-fast after suite ExampleSuite" in out


def test_run_native_command_failed_coverage_merge_renders_and_raises(
    tmp_path,
):
    """A failed coverage merge renders results, then raises the coverage error.

    The native result carries ``coverage_data_path=None`` (no merged file
    was written) plus a ``<coverage>`` infrastructure error. The real
    ``_generate_native_report`` must not mask that error by failing to read
    a nonexistent coverage file: JUnit XML and formatted results are
    written first, and the raised error is ``GdToolsError`` naming the
    merge failure, not a ``CoveragePlanError``.
    """
    suite = NativeSuite(name="ExampleSuite", path="res://test/example.gd")
    native = _native_result(
        "error",
        [
            NativeTestResult(
                suite="ExampleSuite", name="test_ok", status="passed"
            ),
            NativeTestResult(
                suite="<coverage>",
                name="<process>",
                status="error",
                message="Unable to merge native coverage shards",
                diagnostics={
                    "kind": "coverage",
                    "expected": "valid protocol v1 coverage shards",
                    "found": "missing or invalid shard",
                    "remedy": (
                        "re-run with --coverage and --no-cache, or "
                        "run without --coverage"
                    ),
                },
            ),
        ],
    )
    assert native.coverage_data_path is None
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[suite],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            return_value=_preflight([suite]),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests", return_value=native
        ),
        patch(
            "gd_tools.native_test.command.format_test_results"
        ) as format_results,
    ):
        with pytest.raises(
            GdToolsError, match="Unable to merge native coverage shards"
        ):
            run_native_test_command(_config(), coverage=True)

    assert (tmp_path / ".gd-tools" / "results.xml").is_file()
    format_results.assert_called_once()


def test_run_native_command_raises_infrastructure_error(tmp_path):
    """A native runtime error maps to the configuration exit class."""
    suite = NativeSuite(name="ExampleSuite", path="res://test/example.gd")
    native = _native_result(
        "error",
        [
            NativeTestResult(
                suite="ExampleSuite", name="<process>", status="error"
            )
        ],
    )
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[suite],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            return_value=_preflight([suite]),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests", return_value=native
        ),
    ):
        with pytest.raises(GdToolsError, match="infrastructure"):
            run_native_test_command(_config())


# --- Phase 6: reporting and exit codes for integration runs ---


def test_run_native_command_surfaces_the_published_artifact_index(tmp_path):
    """A completed run reports the index path it actually received."""
    from gd_tools.native_test.command import _to_test_result

    index_path = tmp_path / "run-1" / "artifacts.json"
    native = _native_result(
        status="passed",
        tests=[{"name": "test_pass", "status": "passed", "suite": "S"}],
    )
    native = native.model_copy(update={"artifact_index_path": index_path})

    result = _to_test_result(native, tmp_path, str(tmp_path / "results.xml"))

    assert result.artifact_index_path == index_path
    junit = (tmp_path / "results.xml").read_text(encoding="utf-8")
    assert f'name="artifact_index" value="{index_path}"' in junit
    # A run with no published index reports none rather than a placeholder.
    without = _native_result(
        status="passed",
        tests=[{"name": "test_pass", "status": "passed", "suite": "S"}],
    )
    assert _to_test_result(without, tmp_path, None).artifact_index_path is None


def test_run_native_command_reports_infrastructure_error_before_raising(
    tmp_path,
):
    """Infrastructure failures still publish JUnit, artifacts, and CLI output."""
    junit_path = tmp_path / "results.xml"
    artifact_index = (
        tmp_path / ".gd-tools" / "artifacts" / "run-1" / "artifacts.json"
    )
    suite = NativeSuite(name="ExampleSuite", path="res://test/example.gd")
    native = _native_result(
        "error",
        [
            NativeTestResult(
                suite="ExampleSuite",
                name="<suite>",
                status="error",
                message="Suite could not load",
                diagnostics={"screenshot": "suite-0000.failure.png"},
            ),
            NativeTestResult(
                suite="LaterSuite",
                name="test_ok",
                status="passed",
            ),
        ],
    )
    native.artifact_index_path = artifact_index
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[suite],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            return_value=_preflight([suite]),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests", return_value=native
        ),
        patch("gd_tools.native_test.command._generate_native_report") as report,
        patch(
            "gd_tools.native_test.command.format_test_results"
        ) as format_results,
    ):
        with pytest.raises(GdToolsError, match="Suite could not load"):
            run_native_test_command(_config(), junit_xml=str(junit_path))

    report.assert_called_once()
    format_results.assert_called_once()
    assert junit_path.is_file()
    root = ET.parse(junit_path).getroot()
    assert root.find("testsuite").attrib["tests"] == "2"
    failures = root.findall("testsuite/testcase/failure")
    assert len(failures) == 1
    assert "screenshot" in failures[0].text
    assert (
        root.find("testsuite/testcase[2]").attrib["classname"] == "LaterSuite"
    )
    artifact_property = root.find("testsuite/properties/property")
    assert artifact_property is not None
    assert artifact_property.attrib["name"] == "artifact_index"
    assert artifact_property.attrib["value"] == str(artifact_index)


def test_run_native_command_infrastructure_error_dominates_test_failure(
    tmp_path,
):
    """Infrastructure failures stay exit-2 beside test and coverage failures."""
    suite = NativeSuite(name="ExampleSuite", path="res://test/example.gd")
    native = _native_result(
        "error",
        [
            NativeTestResult(
                suite="ExampleSuite",
                name="test_fail",
                status="failed",
                message="assertion failed",
            ),
            NativeTestResult(
                suite="ExampleSuite",
                name="<process>",
                status="error",
                message="windowed display unavailable",
            ),
        ],
    )
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[suite],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            return_value=_preflight([suite]),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests", return_value=native
        ),
        patch(
            "gd_tools.native_test.command._generate_native_report",
            side_effect=CoverageThresholdError("below threshold"),
        ),
    ):
        with pytest.raises(GdToolsError, match="windowed display unavailable"):
            run_native_test_command(_config(), coverage=True, min_percent=100)

    junit_path = tmp_path / ".gd-tools" / "results.xml"
    assert junit_path.is_file()
    root = ET.parse(junit_path).getroot()
    assert root.find("testsuite").attrib["tests"] == "2"


def test_native_report_still_reconciles_when_threshold_fails(tmp_path):
    """R6: the report and the omission gate survive a threshold failure.

    The legacy seam reports the coverage and evaluates the omission gate even
    when generate_report raises the threshold error, so `--min` plus
    omissions exits 2 with the partial block visible. The native seam must
    reach the same shared `_report_coverage` on that path instead of
    short-circuiting, or the two runtimes disagree exactly when the gate
    matters most.
    """
    coverage_dir = tmp_path / ".gd-tools" / "coverage"
    coverage_dir.mkdir(parents=True)
    (coverage_dir / "plan.json").write_text(
        json.dumps(
            {
                "version": PLAN_VERSION,
                "generated_by": "gd-tools-test",
                "files": [
                    {
                        "file_id": 0,
                        "path": "res://scripts/a.gd",
                        "source_hash": "sha256:test",
                        "lines": [],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    coverage_path = tmp_path / "coverage.json"
    coverage_path.write_text(
        json.dumps(
            {
                "version": 1,
                "generated_at": "2026-09-28T00:00:00",
                "files": [],
            }
        ),
        encoding="utf-8",
    )
    result = _native_result().model_copy(
        update={"coverage_data_path": coverage_path}
    )
    summary = object()
    error = CoverageThresholdError(
        "below threshold",
        report_result=SimpleNamespace(summary=summary, file_summaries=[]),
    )
    with (
        patch(
            "gd_tools.native_test.command.reporter.generate_report",
            side_effect=error,
        ),
        patch(
            "gd_tools.native_test.command._report_coverage"
        ) as report_coverage,
    ):
        with pytest.raises(CoverageThresholdError) as excinfo:
            _generate_native_report(
                _config(),
                tmp_path,
                result,
                coverage=True,
                min_percent=90,
                show_uncovered=False,
                no_cache=False,
            )

    assert excinfo.value is error
    report_coverage.assert_called_once()
    assert report_coverage.call_args.args[2] is summary


def test_prepare_coverage_exposes_in_memory_plan(tmp_path):
    """_prepare_coverage publishes the generated plan for later reuse."""
    (tmp_path / "a.gd").write_text(
        "extends Node\nfunc _ready():\n    print(1)\n", encoding="utf-8"
    )
    cache: dict[str, CoveragePlan] = {}

    settings, output_dir = _prepare_coverage(
        _config(),
        tmp_path,
        coverage=True,
        no_cache=False,
        plan_cache=cache,
    )

    assert settings is not None
    assert output_dir is not None
    assert cache["plan"] == read_plan_json(str(output_dir / "plan.json"))


def test_native_report_reuses_in_memory_plan(tmp_path):
    """The native report accepts the plan without re-reading plan.json."""
    plan = CoveragePlan(version=PLAN_VERSION, generated_by="gd-tools", files=[])
    coverage_dir = tmp_path / ".gd-tools" / "coverage"
    coverage_dir.mkdir(parents=True)
    (coverage_dir / "plan.json").write_text(
        json.dumps(
            {
                "version": PLAN_VERSION,
                "generated_by": "gd-tools",
                "files": [],
            }
        ),
        encoding="utf-8",
    )
    coverage_path = tmp_path / "coverage.json"
    coverage_path.write_text(
        json.dumps({"version": 1, "generated_at": "t", "files": []}),
        encoding="utf-8",
    )
    result = _native_result().model_copy(
        update={"coverage_data_path": coverage_path}
    )
    report = SimpleNamespace(
        summary=object(),
        file_summaries=[],
        output_path=tmp_path / "coverage_report.txt",
    )
    with (
        patch(
            "gd_tools.native_test.command.plan_generator.read_plan_json"
        ) as read_plan,
        patch(
            "gd_tools.native_test.command.reporter.generate_report",
            return_value=report,
        ) as generate_report,
        patch(
            "gd_tools.native_test.command._report_coverage"
        ) as report_coverage,
    ):
        _generate_native_report(
            _config(),
            tmp_path,
            result,
            coverage=True,
            min_percent=None,
            show_uncovered=False,
            no_cache=False,
            plan=plan,
        )

    read_plan.assert_not_called()
    assert generate_report.call_args.args[0] is plan
    report_coverage.assert_called_once()


def test_run_native_command_forwards_snapshot_update_to_orchestrator(tmp_path):
    """The adapter passes the --snapshot-update flag to the orchestrator."""
    suite = NativeSuite(name="ExampleSuite", path="res://test/example.gd")
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[suite],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            return_value=_preflight([suite]),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests",
            return_value=_native_result(),
        ) as run,
        patch("gd_tools.native_test.command._generate_native_report"),
        patch("gd_tools.native_test.command.format_test_results"),
    ):
        run_native_test_command(_config(), snapshot_update=True)

    assert run.call_args.kwargs["snapshot_update"] is True


def test_run_native_command_forwards_snapshot_check_to_orchestrator(tmp_path):
    """The adapter passes the resolved --snapshot-check to the orchestrator."""
    suite = NativeSuite(name="ExampleSuite", path="res://test/example.gd")
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[suite],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            return_value=_preflight([suite]),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests",
            return_value=_native_result(),
        ) as run,
        patch("gd_tools.native_test.command._generate_native_report"),
        patch("gd_tools.native_test.command.format_test_results"),
    ):
        run_native_test_command(_config(), snapshot_check=True)

    assert run.call_args.kwargs["snapshot_check"] is True


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        ({}, False),
        ({"test_name": "test_one"}, True),
        ({"suite": "ExampleSuite"}, True),
        ({"tags": ["smoke"]}, True),
        ({"changed": True}, True),
        ({"shard": (1, 2)}, True),
    ],
)
def test_run_native_command_detects_filtered_runs_for_snapshots(
    tmp_path, filters, expected
):
    """Filtered runs suppress obsolete-snapshot reports; full runs do not."""
    suite = NativeSuite(name="ExampleSuite", path="res://test/example.gd")
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[suite],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            return_value=_preflight([suite]),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests",
            return_value=_native_result(),
        ),
        patch(
            "gd_tools.native_test.command.collect_changed_files",
            return_value=["test/example.gd"],
        ),
        patch(
            "gd_tools.native_test.command._narrow_changed_suites",
            side_effect=lambda root, suites, files, base: suites,
        ),
        patch("gd_tools.native_test.command._generate_native_report"),
        patch("gd_tools.native_test.command.format_test_results"),
        patch(
            "gd_tools.native_test.command.build_snapshot_summary",
            return_value=None,
        ) as build_summary,
    ):
        run_native_test_command(_config(), **filters)

    assert build_summary.call_args.kwargs["filtered"] is expected


def test_run_native_command_forwards_strict_orphans_to_orchestrator(
    tmp_path,
):
    """The adapter passes strict_orphans through (default False)."""
    suite = NativeSuite(name="ExampleSuite", path="res://test/example.gd")
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[suite],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            return_value=_preflight([suite]),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests",
            return_value=_native_result(),
        ) as run,
        patch("gd_tools.native_test.command._generate_native_report"),
        patch("gd_tools.native_test.command.format_test_results"),
    ):
        run_native_test_command(_config(), strict_orphans=True)
        assert run.call_args.kwargs["strict_orphans"] is True

        run_native_test_command(_config())
        assert run.call_args.kwargs["strict_orphans"] is False


def test_run_native_command_forwards_parallel_to_orchestrator(tmp_path):
    """The adapter passes the parallel worker count to the orchestrator."""
    suite = NativeSuite(name="ExampleSuite", path="res://test/example.gd")
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[suite],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            return_value=_preflight([suite]),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests",
            return_value=_native_result(),
        ) as run,
        patch("gd_tools.native_test.command._generate_native_report"),
        patch("gd_tools.native_test.command.format_test_results"),
    ):
        run_native_test_command(_config(), parallel=4)

    assert run.call_args.kwargs["parallel"] == 4


def test_run_native_command_parallel_omitted_runs_sequential(tmp_path):
    """parallel=None propagates the sequential default to the orchestrator."""
    suite = NativeSuite(name="ExampleSuite", path="res://test/example.gd")
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[suite],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            return_value=_preflight([suite]),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests",
            return_value=_native_result(),
        ) as run,
        patch("gd_tools.native_test.command._generate_native_report"),
        patch("gd_tools.native_test.command.format_test_results"),
    ):
        run_native_test_command(_config())

    assert run.call_args.kwargs["parallel"] is None


def test_run_native_command_parallel_failed_tests_raise_exit_1(tmp_path):
    """A failed suite under parallel still raises TestFailureError (exit 1)."""
    suite = NativeSuite(name="ExampleSuite", path="res://test/example.gd")
    failed = _native_result(
        status="failed",
        tests=[
            NativeTestResult(
                suite="ExampleSuite",
                name="test_ok",
                status="passed",
            ),
            NativeTestResult(
                suite="ExampleSuite",
                name="test_bad",
                status="failed",
            ),
        ],
    )
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[suite],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            return_value=_preflight([suite]),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests",
            return_value=failed,
        ),
        patch("gd_tools.native_test.command._generate_native_report"),
        patch("gd_tools.native_test.command.format_test_results"),
    ):
        with pytest.raises(TestFailureError):
            run_native_test_command(_config(), parallel=2)


def test_run_native_command_parallel_infrastructure_error_exits_2(tmp_path):
    """An infrastructure error under parallel still exits with code 2."""
    suite = NativeSuite(name="ExampleSuite", path="res://test/example.gd")
    error = _native_result(
        status="error",
        tests=[
            NativeTestResult(
                suite="ExampleSuite",
                name="test_ok",
                status="error",
                message="engine crashed",
            ),
        ],
    )
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[suite],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            return_value=_preflight([suite]),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests",
            return_value=error,
        ),
        patch("gd_tools.native_test.command._generate_native_report"),
        patch("gd_tools.native_test.command.format_test_results"),
    ):
        with pytest.raises(GdToolsError) as excinfo:
            run_native_test_command(_config(), parallel=2)

    assert excinfo.value.exit_code == 2


def test_changed_empty_change_set_exits_early_without_godot(tmp_path):
    """--changed with no changes reports and returns before any Godot work."""
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.collect_changed_files",
            return_value=[],
        ),
        patch("gd_tools.native_test.command.find_godot") as find_godot,
        patch("gd_tools.native_test.command.output.print_info") as notice,
    ):
        result = run_native_test_command(_config(), changed=True)

    assert result.total == 0
    find_godot.assert_not_called()
    assert "no changes detected" in notice.call_args.args[0]


def test_changed_narrows_discovery_to_mapped_suites(tmp_path):
    """--changed runs only the suites mapped from the changed files."""
    enemy = NativeSuite(name="TestEnemy", path="res://tests/test_enemy.gd")
    player = NativeSuite(name="TestPlayer", path="res://tests/test_player.gd")
    native = _native_result()
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[enemy, player],
        ),
        patch(
            "gd_tools.native_test.command.collect_changed_files",
            return_value=[Path("src/enemy.gd")],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            side_effect=lambda project_root, manifest, **kw: _preflight(
                list(manifest.suites)
            ),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests",
            return_value=native,
        ) as run,
        patch("gd_tools.native_test.command._generate_native_report"),
        patch("gd_tools.native_test.command.format_test_results"),
        patch("gd_tools.native_test.command.output.print_info") as notice,
    ):
        run_native_test_command(_config(), changed=True)

    executed = run.call_args.args[1]
    assert [suite.path for suite in executed] == ["res://tests/test_enemy.gd"]
    assert any(
        "--changed: 1 of 2 suites selected" in call.args[0]
        for call in notice.call_args_list
    )


def test_changed_unmapped_file_falls_back_to_full_suite(tmp_path):
    """A change that maps to no suite runs everything with a notice."""
    enemy = NativeSuite(name="TestEnemy", path="res://tests/test_enemy.gd")
    player = NativeSuite(name="TestPlayer", path="res://tests/test_player.gd")
    native = _native_result()
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[enemy, player],
        ),
        patch(
            "gd_tools.native_test.command.collect_changed_files",
            return_value=[Path("src/helper.gd")],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            return_value=_preflight([enemy, player]),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests",
            return_value=native,
        ) as run,
        patch("gd_tools.native_test.command._generate_native_report"),
        patch("gd_tools.native_test.command.format_test_results"),
        patch("gd_tools.native_test.command.output.print_info") as notice,
    ):
        run_native_test_command(_config(), changed=True)

    executed = run.call_args.args[1]
    assert [suite.path for suite in executed] == [
        "res://tests/test_enemy.gd",
        "res://tests/test_player.gd",
    ]
    assert any(
        "No suite mapped for 'src/helper.gd'" in call.args[0]
        for call in notice.call_args_list
    )


def test_changed_global_config_selects_every_suite(tmp_path):
    """A project.godot change selects all suites with an explicit notice."""
    enemy = NativeSuite(name="TestEnemy", path="res://tests/test_enemy.gd")
    player = NativeSuite(name="TestPlayer", path="res://tests/test_player.gd")
    native = _native_result()
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[enemy, player],
        ),
        patch(
            "gd_tools.native_test.command.collect_changed_files",
            return_value=[Path("project.godot")],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            return_value=_preflight([enemy, player]),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests",
            return_value=native,
        ) as run,
        patch("gd_tools.native_test.command._generate_native_report"),
        patch("gd_tools.native_test.command.format_test_results"),
        patch("gd_tools.native_test.command.output.print_info") as notice,
    ):
        run_native_test_command(_config(), changed=True)

    executed = run.call_args.args[1]
    assert [suite.path for suite in executed] == [
        "res://tests/test_enemy.gd",
        "res://tests/test_player.gd",
    ]
    assert any(
        "all 2 suites selected (global config change)" in call.args[0]
        for call in notice.call_args_list
    )


def test_changed_non_runtime_only_runs_nothing(tmp_path):
    """A docs-only change exits cleanly with no suites and no Godot run."""
    enemy = NativeSuite(name="TestEnemy", path="res://tests/test_enemy.gd")
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[enemy],
        ),
        patch(
            "gd_tools.native_test.command.collect_changed_files",
            return_value=[Path("README.md")],
        ),
        patch("gd_tools.native_test.command.run_native_tests") as run,
        patch("gd_tools.native_test.command.output.print_info") as notice,
    ):
        result = run_native_test_command(_config(), changed=True)

    assert result.total == 0
    run.assert_not_called()
    assert any(
        "no affected suites" in call.args[0] for call in notice.call_args_list
    )


def test_changed_base_flag_switches_the_change_source(tmp_path):
    """--base forwards the ref to change collection."""
    enemy = NativeSuite(name="TestEnemy", path="res://tests/test_enemy.gd")
    native = _native_result()
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[enemy],
        ),
        patch(
            "gd_tools.native_test.command.collect_changed_files",
            return_value=[Path("src/enemy.gd")],
        ) as collect,
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            return_value=_preflight([enemy]),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests",
            return_value=native,
        ),
        patch("gd_tools.native_test.command._generate_native_report"),
        patch("gd_tools.native_test.command.format_test_results"),
    ):
        run_native_test_command(_config(), changed=True, base="main")

    collect.assert_called_once_with(tmp_path, "main")


def test_changed_collection_error_propagates_exit_2(tmp_path):
    """Git failures surface as GdToolsError (exit 2) with the message."""
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.collect_changed_files",
            side_effect=GitChangeError(
                "Not a git repository: --changed requires the project to "
                "be tracked by git."
            ),
        ),
        pytest.raises(GitChangeError) as exc_info,
    ):
        run_native_test_command(_config(), changed=True)

    assert exc_info.value.exit_code == 2


def test_changed_verbose_prints_per_file_mapping(tmp_path):
    """--verbose prints each changed file's mapping detail."""
    enemy = NativeSuite(name="TestEnemy", path="res://tests/test_enemy.gd")
    player = NativeSuite(name="TestPlayer", path="res://tests/test_player.gd")
    native = _native_result()
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[enemy, player],
        ),
        patch(
            "gd_tools.native_test.command.collect_changed_files",
            return_value=[Path("src/enemy.gd")],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            return_value=_preflight([enemy, player]),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests",
            return_value=native,
        ),
        patch("gd_tools.native_test.command._generate_native_report"),
        patch("gd_tools.native_test.command.format_test_results"),
        patch("gd_tools.native_test.command.output.print_verbose") as verbose,
    ):
        run_native_test_command(_config(), changed=True)

    assert any(
        "src/enemy.gd" in call.args[0]
        and "res://tests/test_enemy.gd" in call.args[0]
        for call in verbose.call_args_list
    )


def test_changed_verbose_detail_reports_graph_selected_suites(tmp_path):
    """Verbose detail reflects graph impact, not just the naming stem."""
    (tmp_path / "project.godot").write_text(
        'config_version=5\n\n[application]\nconfig/name="detail"\n',
        encoding="utf-8",
    )
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "src" / "helper.gd").write_text(
        "extends Node\n", encoding="utf-8"
    )
    (tmp_path / "src" / "shared.gd").write_text(
        "extends Node\n", encoding="utf-8"
    )
    (tmp_path / "tests" / "test_enemy.gd").write_text(
        "extends GdToolsTest\n"
        'const Helper = preload("res://src/helper.gd")\n'
        'const Shared = preload("res://src/shared.gd")\n',
        encoding="utf-8",
    )
    (tmp_path / "tests" / "test_player.gd").write_text(
        "extends GdToolsTest\n"
        'const Shared = preload("res://src/shared.gd")\n',
        encoding="utf-8",
    )
    enemy = NativeSuite(name="TestEnemy", path="res://tests/test_enemy.gd")
    player = NativeSuite(name="TestPlayer", path="res://tests/test_player.gd")
    suites = [enemy, player]

    with (
        patch("gd_tools.native_test.command.output.print_info"),
        patch("gd_tools.native_test.command.output.print_verbose") as verbose,
    ):
        selected = _narrow_changed_suites(
            tmp_path, suites, [Path("src/helper.gd")], None
        )
        assert selected == [enemy]
        detail = [call.args[0] for call in verbose.call_args_list]
        assert any(
            "src/helper.gd" in line
            and "res://tests/test_enemy.gd" in line
            and "no mapping" not in line
            for line in detail
        )

        selected = _narrow_changed_suites(
            tmp_path, suites, [Path("src/shared.gd")], None
        )
        assert selected == suites
        detail = [call.args[0] for call in verbose.call_args_list]
        assert any(
            "src/shared.gd" in line
            and "transitive dependency (2 suites)" in line
            for line in detail
        )


def test_changed_mixed_batch_reports_ignored_changes_once(tmp_path):
    """A mixed batch narrows to runtime suites and reports ignores once."""
    enemy = NativeSuite(name="TestEnemy", path="res://tests/test_enemy.gd")
    player = NativeSuite(name="TestPlayer", path="res://tests/test_player.gd")
    native = _native_result()
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[enemy, player],
        ),
        patch(
            "gd_tools.native_test.command.collect_changed_files",
            return_value=[Path("src/enemy.gd"), Path("README.md")],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            return_value=_preflight([enemy]),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests",
            return_value=native,
        ) as run,
        patch("gd_tools.native_test.command._generate_native_report"),
        patch("gd_tools.native_test.command.format_test_results"),
        patch("gd_tools.native_test.command.output.print_info") as notice,
    ):
        run_native_test_command(_config(), changed=True)

    assert [suite.path for suite in run.call_args.args[1]] == [enemy.path]
    messages = [call.args[0] for call in notice.call_args_list]
    assert any("--changed: 1 of 2 suites selected" in msg for msg in messages)
    assert any(
        "--changed: ignoring 1 non-runtime change(s)." in msg
        for msg in messages
    )


def test_changed_global_config_with_ignored_still_runs_all(tmp_path):
    """Global config plus ignored files selects every suite and runs them."""
    enemy = NativeSuite(name="TestEnemy", path="res://tests/test_enemy.gd")
    player = NativeSuite(name="TestPlayer", path="res://tests/test_player.gd")
    native = _native_result()
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[enemy, player],
        ),
        patch(
            "gd_tools.native_test.command.collect_changed_files",
            return_value=[Path("project.godot"), Path("README.md")],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            return_value=_preflight([enemy, player]),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests",
            return_value=native,
        ) as run,
        patch("gd_tools.native_test.command._generate_native_report"),
        patch("gd_tools.native_test.command.format_test_results"),
        patch("gd_tools.native_test.command.output.print_info") as notice,
    ):
        run_native_test_command(_config(), changed=True)

    assert [suite.path for suite in run.call_args.args[1]] == [
        enemy.path,
        player.path,
    ]
    messages = [call.args[0] for call in notice.call_args_list]
    assert any(
        "all 2 suites selected (global config change)" in msg
        for msg in messages
    )
    assert any(
        "--changed: ignoring 1 non-runtime change(s)." in msg
        for msg in messages
    )


def test_changed_composes_with_parallel(tmp_path):
    """--changed + --parallel runs the narrowed suites concurrently."""
    enemy = NativeSuite(name="TestEnemy", path="res://tests/test_enemy.gd")
    player = NativeSuite(name="TestPlayer", path="res://tests/test_player.gd")
    native = _native_result()
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[enemy, player],
        ),
        patch(
            "gd_tools.native_test.command.collect_changed_files",
            return_value=[Path("src/enemy.gd")],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            side_effect=lambda project_root, manifest, **kw: _preflight(
                list(manifest.suites)
            ),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests",
            return_value=native,
        ) as run,
        patch("gd_tools.native_test.command._generate_native_report"),
        patch("gd_tools.native_test.command.format_test_results"),
        patch("gd_tools.native_test.command.output.print_info"),
    ):
        run_native_test_command(_config(), changed=True, parallel=2)

    assert [suite.path for suite in run.call_args.args[1]] == [
        "res://tests/test_enemy.gd"
    ]
    assert run.call_args.kwargs["parallel"] == 2


def test_changed_composes_with_coverage(tmp_path):
    """--changed + --coverage instruments only the executed (narrowed) suites."""
    enemy = NativeSuite(name="TestEnemy", path="res://tests/test_enemy.gd")
    player = NativeSuite(name="TestPlayer", path="res://tests/test_player.gd")
    native = _native_result()
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[enemy, player],
        ),
        patch(
            "gd_tools.native_test.command.collect_changed_files",
            return_value=[Path("src/enemy.gd")],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=("coverage-settings", None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            side_effect=lambda project_root, manifest, **kw: _preflight(
                list(manifest.suites)
            ),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests",
            return_value=native,
        ) as run,
        patch("gd_tools.native_test.command._generate_native_report"),
        patch("gd_tools.native_test.command.format_test_results"),
        patch("gd_tools.native_test.command.output.print_info"),
    ):
        run_native_test_command(_config(), changed=True, coverage=True)

    assert [suite.path for suite in run.call_args.args[1]] == [
        "res://tests/test_enemy.gd"
    ]
    assert run.call_args.kwargs["coverage"] == "coverage-settings"


def test_changed_with_suite_filter_maps_within_selection(tmp_path):
    """--suite narrows discovery first; --changed maps within that
    selection (the already-filtered suites are the mapping domain)."""
    player = NativeSuite(name="TestPlayer", path="res://tests/test_player.gd")
    native = _native_result()
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[player],
        ),
        patch(
            "gd_tools.native_test.command.collect_changed_files",
            return_value=[Path("src/player.gd")],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            side_effect=lambda project_root, manifest, **kw: _preflight(
                list(manifest.suites)
            ),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests",
            return_value=native,
        ) as run,
        patch("gd_tools.native_test.command._generate_native_report"),
        patch("gd_tools.native_test.command.format_test_results"),
        patch("gd_tools.native_test.command.output.print_info"),
    ):
        run_native_test_command(_config(), changed=True)

    assert [suite.path for suite in run.call_args.args[1]] == [
        "res://tests/test_player.gd"
    ]


def test_changed_with_suite_filter_falls_back_to_filtered_selection(tmp_path):
    """A change mapping outside the --suite selection falls back to the
    filtered selection, not the full discovery set."""
    player = NativeSuite(name="TestPlayer", path="res://tests/test_player.gd")
    native = _native_result()
    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[player],
        ),
        patch(
            "gd_tools.native_test.command.collect_changed_files",
            return_value=[Path("src/enemy.gd")],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            side_effect=lambda project_root, manifest, **kw: _preflight(
                list(manifest.suites)
            ),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests",
            return_value=native,
        ) as run,
        patch("gd_tools.native_test.command._generate_native_report"),
        patch("gd_tools.native_test.command.format_test_results"),
        patch("gd_tools.native_test.command.output.print_info") as notice,
    ):
        run_native_test_command(_config(), changed=True)

    assert [suite.path for suite in run.call_args.args[1]] == [
        "res://tests/test_player.gd"
    ]
    assert any(
        "No suite mapped for 'src/enemy.gd'" in call.args[0]
        for call in notice.call_args_list
    )


def test_write_junit_xml_is_atomic(tmp_path, monkeypatch):
    """JUnit results are written through a final rename, not in place."""
    path = tmp_path / "results.xml"
    path.write_text("<stale/>", encoding="utf-8")
    calls = []
    real_replace = os.replace

    def spy(src, dst):
        calls.append((src, dst))
        return real_replace(src, dst)

    monkeypatch.setattr(os, "replace", spy)

    _write_junit_xml(path, [], 0.0)

    assert calls, "JUnit XML was written without a temp+replace"
    assert ET.parse(path).getroot().tag == "testsuites"
    assert sorted(i.name for i in tmp_path.iterdir()) == ["results.xml"]


def _junit_detail(name, status="pass", attempts=1):
    """Build a minimal TestDetail for JUnit writer tests."""
    return TestDetail(
        name=name,
        suite="ExampleSuite",
        status=status,
        message="",
        duration=0.1,
        attempts=attempts,
        first_failure_message="",
        diagnostics=None,
    )


def test_write_junit_xml_marks_flaky_testcase(tmp_path):
    """A test that passed after a retry carries flaky properties."""
    _write_junit_xml(
        tmp_path / "results.xml",
        [_junit_detail("test_flaky", attempts=2), _junit_detail("test_ok")],
        0.2,
    )

    cases = (
        ET.parse(tmp_path / "results.xml")
        .getroot()
        .findall("testsuite/testcase")
    )
    flaky_props = {
        prop.attrib["name"]: prop.attrib["value"]
        for prop in cases[0].find("properties")
    }
    assert flaky_props == {"flaky": "true", "attempts": "2"}
    assert cases[1].find("properties") is None


def test_write_junit_xml_omits_properties_when_nothing_flaky(tmp_path):
    """A run without flaky tests leaves every testcase untouched."""
    _write_junit_xml(
        tmp_path / "results.xml",
        [_junit_detail("test_ok"), _junit_detail("test_other")],
        0.2,
    )

    cases = (
        ET.parse(tmp_path / "results.xml")
        .getroot()
        .findall("testsuite/testcase")
    )
    assert all(case.find("properties") is None for case in cases)


def test_write_junit_xml_never_marks_unpassed_testcase(tmp_path):
    """A failed test with retries is not flaky, whatever the attempts."""
    _write_junit_xml(
        tmp_path / "results.xml",
        [_junit_detail("test_fail", status="fail", attempts=3)],
        0.1,
    )

    case = (
        ET.parse(tmp_path / "results.xml").getroot().find("testsuite/testcase")
    )
    assert case.find("properties") is None


def test_run_native_command_forwards_isolate_and_merges_metadata(tmp_path):
    """Discovery isolation metadata survives preflight and isolate is forwarded."""
    discovered = NativeSuite(
        name="ExampleSuite",
        path="res://test/example.gd",
        tests=[NativeTest(name="test_ok")],
        isolated=True,
        integration_declared=True,
    )
    resolved = discovered.model_copy(
        update={"isolated": False, "integration_declared": False}
    )
    captured = {}

    def fake_run(project_root, suites, godot_binary, **kwargs):
        captured["suites"] = suites
        captured["kwargs"] = kwargs
        return _native_result()

    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[discovered],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            return_value=_preflight([resolved]),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests",
            side_effect=fake_run,
        ),
        patch("gd_tools.native_test.command._generate_native_report"),
        patch("gd_tools.native_test.command.format_test_results"),
    ):
        run_native_test_command(_config(), isolate="suite")

    assert captured["kwargs"]["isolate"] == "suite"
    assert captured["suites"][0].isolated is True
    assert captured["suites"][0].integration_declared is True


def test_preflight_merge_uses_suite_path_for_duplicate_names(tmp_path):
    """Same-named suites in different dirs keep their own isolation metadata."""
    isolated_suite = NativeSuite(
        name="SharedSuite",
        path="res://test/a/shared_test.gd",
        tests=[NativeTest(name="test_a")],
        isolated=True,
        integration_declared=True,
    )
    plain_suite = NativeSuite(
        name="SharedSuite",
        path="res://test/b/shared_test.gd",
        tests=[NativeTest(name="test_b")],
    )
    resolved_suites = [
        suite.model_copy(
            update={"isolated": False, "integration_declared": False}
        )
        for suite in (isolated_suite, plain_suite)
    ]
    captured = {}

    def fake_run(project_root, suites, godot_binary, **kwargs):
        captured["suites"] = suites
        return _native_result()

    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._import_project"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=[isolated_suite, plain_suite],
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            return_value=_preflight(resolved_suites),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests",
            side_effect=fake_run,
        ),
        patch("gd_tools.native_test.command._generate_native_report"),
        patch("gd_tools.native_test.command.format_test_results"),
    ):
        run_native_test_command(_config())

    by_path = {suite.path: suite for suite in captured["suites"]}
    assert by_path[isolated_suite.path].isolated is True
    assert by_path[isolated_suite.path].integration_declared is True
    assert by_path[plain_suite.path].isolated is False
    assert by_path[plain_suite.path].integration_declared is False
