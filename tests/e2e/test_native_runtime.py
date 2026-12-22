"""E2E checks for the native Godot test runtime."""

import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from textwrap import dedent
from xml.etree import ElementTree as ET

import pytest

from conftest import import_godot_project

from gd_tools.config import GdToolsConfig, GodotConfig, TestConfig
from gd_tools.coverage.plan_generator import generate_plan, write_plan_json
from gd_tools.native_test.command import run_native_test_command
from gd_tools.native_test.orchestrator import run_native_tests
from gd_tools.native_test.protocol import NativeSuite, NativeTest

pytestmark = pytest.mark.e2e

NATIVE_FIXTURE = (
    Path(__file__).parent.parent
    / "fixtures"
    / "projects"
    / "native_test_project"
)
NATIVE_ADDON = (
    Path(__file__).parent.parent.parent
    / "src"
    / "gd_tools"
    / "addons"
    / "gd-tools-test"
)
COVERAGE_CORE = (
    Path(__file__).parent.parent.parent
    / "src"
    / "gd_tools"
    / "addons"
    / "gd-tools-coverage"
    / "coverage_core.gd"
)


@pytest.fixture(scope="session")
def native_project_template(godot_bin, tmp_path_factory) -> Path:
    """Build one pristine, pre-imported native project per worker session."""
    template = (
        tmp_path_factory.mktemp("native_template") / "native_test_project"
    )
    shutil.copytree(NATIVE_FIXTURE, template)
    shutil.copytree(NATIVE_ADDON, template / "addons" / "gd-tools-test")
    (template / "addons" / "gd-tools-coverage").mkdir(
        parents=True, exist_ok=True
    )
    shutil.copy2(
        COVERAGE_CORE,
        template / "addons" / "gd-tools-coverage" / "coverage_core.gd",
    )

    import_godot_project(godot_bin, template)
    return template


def _prepare_project(template: Path, tmp_path: Path) -> Path:
    """Copy the imported session template into an isolated per-test project."""
    project = tmp_path / "native_test_project"
    shutil.copytree(template, project, symlinks=False)
    return project


def _run_native_manifest(
    project: Path,
    godot_bin: str,
    manifest: dict,
    result_path: Path,
    *,
    events_path: Path | None = None,
    log_path: Path | None = None,
    extra_env: dict | None = None,
):
    """Run the native Godot runner with optional event and log artifacts."""
    env = os.environ.copy()
    if extra_env:
        env.update(extra_env)
    env["GD_TOOLS_NATIVE_MANIFEST"] = str(
        result_path.with_suffix(".manifest.json")
    )
    env["GD_TOOLS_NATIVE_RESULT"] = str(result_path)
    if events_path is not None:
        env["GD_TOOLS_NATIVE_EVENTS"] = str(events_path)
    if log_path is not None:
        env["GD_TOOLS_NATIVE_LOG"] = str(log_path)
    result_path.with_suffix(".manifest.json").write_text(
        json.dumps(manifest),
        encoding="utf-8",
    )
    command = [
        godot_bin,
        "--headless",
        "--path",
        str(project),
        "--script",
        "res://addons/gd-tools-test/gd_tools_test_runner.gd",
    ]
    if log_path is not None:
        command.extend(["--log-file", str(log_path)])
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=30,
    )


def test_native_fixture_loads_without_gut(
    godot_bin, tmp_path, native_project_template
):
    """A native fixture must load without a GUT installation."""
    project = _prepare_project(native_project_template, tmp_path)

    result = subprocess.run(
        [
            godot_bin,
            "--headless",
            "--path",
            str(project),
            "--script",
            "res://test/load_native_suite.gd",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Parser Error" not in result.stdout + result.stderr
    assert not (project / "addons" / "gut").exists()


def _manifest(project, path, names, suite_name):
    """Build a native manifest selecting specific methods from one suite."""
    return {
        "protocol_version": 4,
        "project_root": str(project),
        "runtime": "native",
        "suites": [
            {
                "name": suite_name,
                "path": path,
                "tests": [{"name": name} for name in names],
            }
        ],
        "coverage": {"enabled": False},
    }


SATISFYING_METHODS = [
    "test_gt_passes_when_greater",
    "test_gte_passes_when_equal",
    "test_lt_passes_when_less",
    "test_lte_passes_when_equal",
    "test_between_passes_in_range",
    "test_between_inclusive_lower_bound",
    "test_between_inclusive_upper_bound",
    "test_almost_eq_passes_within_delta",
    "test_has_passes_for_present_element",
    "test_in_passes_for_present_element",
    "test_has_argument_order",
    "test_in_argument_order",
    "test_has_works_on_dictionary",
    "test_has_works_on_string_via_contains",
    "test_has_method_passes_for_existing_method",
    "test_is_passes_for_same_instance",
    "test_is_passes_for_shared_array",
]

FAILING_METHODS = [
    "test_gt_fails_when_not_greater",
    "test_gte_fails_when_less",
    "test_lt_fails_when_not_less",
    "test_lte_fails_when_greater",
    "test_between_fails_below_lower_bound",
    "test_between_fails_above_upper_bound",
    "test_between_fails_when_bounds_inverted",
    "test_almost_eq_fails_outside_delta",
    "test_has_fails_for_absent_element",
    "test_in_fails_for_absent_element",
    "test_has_method_fails_for_missing_method",
    "test_is_fails_for_distinct_instances",
]

TYPE_SAFETY_METHODS = [
    "test_between_rejects_non_numeric_value",
    "test_between_rejects_non_numeric_bound",
    "test_almost_eq_rejects_non_numeric",
    "test_has_rejects_non_container",
    "test_in_rejects_non_container",
    "test_has_method_rejects_non_object",
    "test_is_rejects_value_types",
    "test_is_rejects_null",
]


def _single_failure(payload, name):
    """Return the one recorded failure for a test, asserting there is exactly one."""
    entry = next(item for item in payload["tests"] if item["name"] == name)
    failures = entry["diagnostics"]["failures"]
    assert len(failures) == 1, f"{name} recorded {failures}"
    return failures[0]


def test_native_new_assertions_pass_on_satisfying_input(
    godot_bin, tmp_path, native_project_template
):
    """Every GUT-core assertion passes when its contract is satisfied (R5)."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "satisfying.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _manifest(
            project,
            "res://test/assertion_suite.gd",
            SATISFYING_METHODS,
            "NativeAssertionSuite",
        ),
        result_path,
    )

    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert len(payload["tests"]) == len(SATISFYING_METHODS), payload["tests"]
    assert result.returncode == 0, result.stdout + result.stderr
    assert payload["status"] == "passed"
    for entry in payload["tests"]:
        assert entry["status"] == "passed", (entry["name"], entry["message"])


def test_native_new_assertions_report_values_and_message_detail(
    godot_bin, tmp_path, native_project_template
):
    """A violated assertion reports values and names the specific detail (R5, R6)."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "violated.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _manifest(
            project,
            "res://test/assertion_failures_suite.gd",
            FAILING_METHODS,
            "NativeAssertionFailuresSuite",
        ),
        result_path,
    )

    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert len(payload["tests"]) == len(FAILING_METHODS), payload["tests"]
    assert result.returncode == 1, result.stdout + result.stderr

    # R5: assert_between must name the violated bound and its value.
    lower = _single_failure(payload, "test_between_fails_below_lower_bound")
    assert lower["assertion"] == "assert_between"
    assert "0" in lower["message"], lower
    upper = _single_failure(payload, "test_between_fails_above_upper_bound")
    assert upper["assertion"] == "assert_between"
    assert "10" in upper["message"], upper

    # R5: assert_has / assert_in must name the missing element.
    has_failure = _single_failure(payload, "test_has_fails_for_absent_element")
    assert has_failure["assertion"] == "assert_has"
    assert "99" in has_failure["message"], has_failure
    in_failure = _single_failure(payload, "test_in_fails_for_absent_element")
    assert in_failure["assertion"] == "assert_in"
    assert "missing" in in_failure["message"], in_failure

    # R5: assert_almost_eq must name the observed delta and the allowance.
    almost = _single_failure(payload, "test_almost_eq_fails_outside_delta")
    assert almost["assertion"] == "assert_almost_eq"
    assert "0.1" in almost["message"], almost

    # R5: assert_has_method must name the object's type and the method.
    method = _single_failure(
        payload, "test_has_method_fails_for_missing_method"
    )
    assert method["assertion"] == "assert_has_method"
    assert "definitely_not_a_method" in method["message"], method

    # R5: assert_is must name both types and the distinctness.
    identity = _single_failure(payload, "test_is_fails_for_distinct_instances")
    assert identity["assertion"] == "assert_is"
    assert "distinct" in identity["message"].lower(), identity

    # R6: every failure still populates actual and expected.
    for name in FAILING_METHODS:
        failure = _single_failure(payload, name)
        assert failure["actual"] != "", name
        assert failure["expected"] != "", name


def test_native_assertions_are_attributed_to_user_code(
    godot_bin, tmp_path, native_project_template
):
    """A new assertion is attributed to the user's line, not the base class (R6)."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "attributed.json"
    _run_native_manifest(
        project,
        godot_bin,
        _manifest(
            project,
            "res://test/assertion_failures_suite.gd",
            FAILING_METHODS,
            "NativeAssertionFailuresSuite",
        ),
        result_path,
    )

    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert len(payload["tests"]) == len(FAILING_METHODS), payload["tests"]
    for name in FAILING_METHODS:
        failure = _single_failure(payload, name)
        assert "assertion_failures_suite.gd" in failure["source"], failure
        assert "gd_tools_test.gd" not in failure["source"], failure
        assert failure["line"] > 0, failure


def test_native_assertion_type_mismatch_fails_the_test_not_the_run(
    godot_bin, tmp_path, native_project_template
):
    """A wrong-typed argument fails the test; it must never escalate the run (R4)."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "type-safety.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _manifest(
            project,
            "res://test/assertion_type_safety_suite.gd",
            TYPE_SAFETY_METHODS,
            "NativeAssertionTypeSafetySuite",
        ),
        result_path,
        # The log path must be set or the capture never runs, which would make
        # the `engine_errors` assertion below vacuously true. Found by code
        # review: this line was absent and the assertion proved nothing.
        log_path=tmp_path / "type-safety.log",
    )

    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert len(payload["tests"]) == len(TYPE_SAFETY_METHODS), payload["tests"]

    # The R4 guarantee: every method here fails BY DESIGN, so exit 1 is correct.
    # Exit 2 is the failure this test exists to prevent -- a GDScript runtime
    # error is captured by the runner and escalates the whole run to an
    # environment failure, misrepresenting one bad call as a broken install.
    assert result.returncode == 1, result.stdout + result.stderr
    assert payload["status"] == "failed"
    assert payload["engine_errors"] == [], payload["engine_errors"]
    assert all(
        entry["status"] != "error" for entry in payload["tests"]
    ), payload

    # Every one records an actionable failure naming the type problem.
    for name in TYPE_SAFETY_METHODS:
        entry = next(item for item in payload["tests"] if item["name"] == name)
        assert entry["status"] == "failed", (name, entry["status"])
        message = _single_failure(payload, name)["message"]
        assert (
            "int" in message
            or "String" in message
            or "float" in message
            or "Nil" in message
        ), (name, message)
        assert "expects" in message or "identity" in message, (name, message)


# Methods whose container is valid but whose ELEMENT the container cannot hold.
# Found by code review: the container was type-checked, the element was not, so
# `assert_has("abc", 5)` reached `String.contains(5)` and raised a SCRIPT ERROR.
ELEMENT_MISMATCH_METHODS = [
    "test_has_rejects_element_a_string_container_cannot_hold",
    "test_in_rejects_element_a_string_container_cannot_hold",
    "test_has_rejects_element_a_packed_int_array_cannot_hold",
]

# The valid counterpart, which must KEEP passing: a correct element is
# unaffected by the new check, so this guards against over-rejecting.
ACCEPTING_ELEMENT_METHOD = (
    "test_has_accepts_an_element_a_string_container_can_hold"
)


def test_native_membership_element_mismatch_fails_the_test_not_the_run(
    godot_bin, tmp_path, native_project_template
):
    """A wrong-typed membership ELEMENT fails the test; it must not raise (R4).

    The container check alone was insufficient. Before this fix each of these
    recorded a MISSING-ELEMENT message ("String does not contain 5") because
    the raise happened inside `contains()` rather than at the assertion. The run
    still exited 1 by accident, so the exit-code criterion passed while the
    message described the wrong problem and stderr carried a SCRIPT ERROR that
    the engine-diagnostics capture could not see.
    """
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "element-mismatch.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _manifest(
            project,
            "res://test/assertion_type_safety_suite.gd",
            ELEMENT_MISMATCH_METHODS + [ACCEPTING_ELEMENT_METHOD],
            "NativeAssertionTypeSafetySuite",
        ),
        result_path,
        log_path=tmp_path / "element-mismatch.log",
    )

    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert len(payload["tests"]) == len(ELEMENT_MISMATCH_METHODS) + 1, payload[
        "tests"
    ]

    # Exit 1, not 2. A wrong-typed argument is a test failure; escalating it to
    # an environment failure is the outcome R4 exists to prevent.
    assert result.returncode == 1, result.stdout + result.stderr
    assert payload["engine_errors"] == [], payload["engine_errors"]

    for name in ELEMENT_MISMATCH_METHODS:
        message = _single_failure(payload, name)["message"]
        # The message must name the ELEMENT as the problem. The argument
        # position follows each assertion's own signature, which is inverted
        # for `assert_in` on purpose: the element is argument 1 there, not 2.
        position = 1 if name.startswith("test_in_") else 2
        assert "expects" in message, (name, message)
        assert f"argument {position}" in message, (name, message)
        # It must NOT read as a missing element, which is what it said before.
        assert "does not contain" not in message, (name, message)

    # The valid counterpart must still pass, so the new check does not
    # over-reject: a correct element is unaffected by it.
    passing = next(
        item
        for item in payload["tests"]
        if item["name"] == ACCEPTING_ELEMENT_METHOD
    )
    assert passing["status"] == "passed", passing


def test_native_script_errors_are_captured_and_escalate(
    godot_bin, tmp_path, native_project_template
):
    """A GDScript SCRIPT ERROR must be captured and must exit 2.

    Found by code review: `_capture_engine_diagnostics` matched only lines
    beginning "ERROR:", but GDScript reports a runtime script error as
    "SCRIPT ERROR:". Every such error was written to the captured log and then
    ignored, so `engine_errors` stayed empty and the exit-2 escalation that is
    supposed to catch a broken run never fired.
    """
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "script-error.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _manifest(
            project,
            "res://test/engine_error_suite.gd",
            [
                "test_raises_a_runtime_script_error",
                "test_after_the_error_also_reports",
            ],
            "NativeEngineErrorSuite",
        ),
        result_path,
        log_path=tmp_path / "script-error.log",
    )

    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert result.returncode == 2, result.stdout + result.stderr
    assert payload["status"] == "error", payload["status"]
    assert payload["engine_errors"], "the SCRIPT ERROR was not captured"
    assert any(
        "no_such_method_exists" in line for line in payload["engine_errors"]
    ), payload["engine_errors"]

    # The runner kept going: the error is captured, not a suite that aborted.
    names = [entry["name"] for entry in payload["tests"]]
    assert "test_after_the_error_also_reports" in names, names


def test_native_runner_executes_manifest(
    godot_bin, tmp_path, native_project_template
):
    """The native runner executes sync/async tests from a manifest."""
    project = _prepare_project(native_project_template, tmp_path)
    manifest_path = tmp_path / "manifest.json"
    result_path = tmp_path / "native-result.json"
    manifest_path.write_text(
        json.dumps(
            {
                "protocol_version": 4,
                "project_root": str(project),
                "runtime": "native",
                "suites": [
                    {
                        "name": "NativeFixtureSuite",
                        "path": "res://test/native_suite.gd",
                        "tags": ["native"],
                        "tests": [
                            {"name": "test_pass", "timeout_seconds": 5.0},
                            {"name": "test_async", "timeout_seconds": 5.0},
                        ],
                    }
                ],
                "coverage": {"enabled": False},
            }
        ),
        encoding="utf-8",
    )

    env = os.environ.copy()
    env["GD_TOOLS_NATIVE_MANIFEST"] = str(manifest_path)
    env["GD_TOOLS_NATIVE_RESULT"] = str(result_path)
    result = subprocess.run(
        [
            godot_bin,
            "--headless",
            "--path",
            str(project),
            "--script",
            "res://addons/gd-tools-test/gd_tools_test_runner.gd",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=30,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["protocol_version"] == 4
    assert payload["status"] == "passed"
    assert [test["name"] for test in payload["tests"]] == [
        "test_pass",
        "test_async",
    ]
    assert all(test["status"] == "passed" for test in payload["tests"])


def test_native_runner_runs_lifecycle_hooks_after_failure(
    godot_bin, tmp_path, native_project_template
):
    """Lifecycle hooks run in order and cleanup follows a failed test."""
    project = _prepare_project(native_project_template, tmp_path)
    manifest_path = tmp_path / "lifecycle-manifest.json"
    result_path = tmp_path / "lifecycle-result.json"
    manifest_path.write_text(
        json.dumps(
            {
                "protocol_version": 4,
                "project_root": str(project),
                "runtime": "native",
                "suites": [
                    {
                        "name": "NativeLifecycleSuite",
                        "path": "res://test/lifecycle_suite.gd",
                        "tests": [
                            {"name": "test_pass"},
                            {"name": "test_fail"},
                        ],
                    }
                ],
                "coverage": {"enabled": False},
            }
        ),
        encoding="utf-8",
    )

    env = os.environ.copy()
    env["GD_TOOLS_NATIVE_MANIFEST"] = str(manifest_path)
    env["GD_TOOLS_NATIVE_RESULT"] = str(result_path)
    result = subprocess.run(
        [
            godot_bin,
            "--headless",
            "--path",
            str(project),
            "--script",
            "res://addons/gd-tools-test/gd_tools_test_runner.gd",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=30,
    )

    assert result.returncode == 1, result.stdout + result.stderr
    events = (
        (project / "lifecycle.log").read_text(encoding="utf-8").splitlines()
    )
    assert events == [
        "before_all",
        "before_each",
        "test_pass",
        "after_each",
        "before_each",
        "test_fail",
        "after_each",
        "after_all",
    ]
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["status"] == "failed"
    assert [test["status"] for test in payload["tests"]] == [
        "passed",
        "failed",
    ]


def test_native_runner_reports_lifecycle_failures_and_preserves_suite_state(
    godot_bin, tmp_path, native_project_template
):
    """Setup/teardown failures and suite state affect the native result."""
    project = _prepare_project(native_project_template, tmp_path)
    manifest = {
        "protocol_version": 4,
        "project_root": str(project),
        "runtime": "native",
        "suites": [
            {
                "name": "NativeBeforeAllFailureSuite",
                "path": "res://test/review_before_all_suite.gd",
                "tests": [{"name": "test_never_reports_green"}],
            },
            {
                "name": "NativeAfterAllFailureSuite",
                "path": "res://test/review_after_all_suite.gd",
                "tests": [{"name": "test_pass"}],
            },
            {
                "name": "NativeReviewStateSuite",
                "path": "res://test/review_state_suite.gd",
                "tests": [{"name": "test_uses_suite_state"}],
            },
        ],
        "coverage": {"enabled": False},
    }
    result_path = tmp_path / "review-lifecycle-result.json"

    process = _run_native_manifest(project, godot_bin, manifest, result_path)

    assert process.returncode == 1, process.stdout + process.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["status"] == "failed"
    results = payload["tests"]
    before_result = next(
        test for test in results if test["name"] == "before_all"
    )
    after_result = next(test for test in results if test["name"] == "after_all")
    state_result = next(
        test for test in results if test["name"] == "test_uses_suite_state"
    )
    assert before_result["status"] == "failed"
    assert before_result["suite"] == "NativeBeforeAllFailureSuite"
    assert after_result["status"] == "failed"
    assert after_result["suite"] == "NativeAfterAllFailureSuite"
    assert state_result["status"] == "passed"


def test_native_runner_bounds_lifecycle_timeout_and_runs_cleanup(
    godot_bin, tmp_path, native_project_template
):
    """A hanging setup hook is bounded and cleanup still runs."""
    project = _prepare_project(native_project_template, tmp_path)
    manifest = {
        "protocol_version": 4,
        "project_root": str(project),
        "runtime": "native",
        "suites": [
            {
                "name": "NativeReviewTimeoutCleanupSuite",
                "path": "res://test/review_timeout_cleanup_suite.gd",
                "tests": [
                    {
                        "name": "test_pass",
                        "timeout_seconds": 0.05,
                    }
                ],
            }
        ],
        "coverage": {"enabled": False},
    }
    result_path = tmp_path / "review-timeout-result.json"
    log_path = tmp_path / "godot-timeout.log"

    process = _run_native_manifest(
        project,
        godot_bin,
        manifest,
        result_path,
        log_path=log_path,
    )

    assert process.returncode == 1, process.stdout + process.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    test = payload["tests"][0]
    assert test["status"] == "timeout"
    assert test["duration_seconds"] < 0.5
    assert (project / "review-timeout.log").read_text(
        encoding="utf-8"
    ).splitlines() == ["after_each"]


def test_native_runner_captures_engine_errors_and_warnings(
    godot_bin, tmp_path, native_project_template
):
    """Godot engine diagnostics fail the run and appear in native JSON."""
    project = _prepare_project(native_project_template, tmp_path)
    manifest = {
        "protocol_version": 4,
        "project_root": str(project),
        "runtime": "native",
        "suites": [
            {
                "name": "NativeEngineDiagnosticsSuite",
                "path": "res://test/engine_diagnostics_suite.gd",
                "tests": [{"name": "test_engine_diagnostics"}],
            }
        ],
        "coverage": {"enabled": False},
    }
    result_path = tmp_path / "engine-diagnostics-result.json"
    log_path = tmp_path / "godot-engine.log"

    process = _run_native_manifest(
        project,
        godot_bin,
        manifest,
        result_path,
        log_path=log_path,
    )

    assert process.returncode == 2, process.stdout + process.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["status"] == "error"
    assert any(
        "native engine error" in item for item in payload["engine_errors"]
    )
    assert any(
        "native engine warning" in item for item in payload["engine_warnings"]
    )


def test_native_assertions_report_values_and_source(
    godot_bin, tmp_path, native_project_template
):
    """Assertion failures include values, message, and source location."""
    project = _prepare_project(native_project_template, tmp_path)
    manifest_path = tmp_path / "assertion-manifest.json"
    result_path = tmp_path / "assertion-result.json"
    manifest_path.write_text(
        json.dumps(
            {
                "protocol_version": 4,
                "project_root": str(project),
                "runtime": "native",
                "suites": [
                    {
                        "name": "NativeAssertionSuite",
                        "path": "res://test/assertion_suite.gd",
                        "tests": [{"name": "test_structured_failure"}],
                    }
                ],
                "coverage": {"enabled": False},
            }
        ),
        encoding="utf-8",
    )

    env = os.environ.copy()
    env["GD_TOOLS_NATIVE_MANIFEST"] = str(manifest_path)
    env["GD_TOOLS_NATIVE_RESULT"] = str(result_path)
    result = subprocess.run(
        [
            godot_bin,
            "--headless",
            "--path",
            str(project),
            "--script",
            "res://addons/gd-tools-test/gd_tools_test_runner.gd",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=30,
    )

    assert result.returncode == 1, result.stdout + result.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    failure = payload["tests"][0]["diagnostics"]["failures"][0]
    assert failure["assertion"] == "assert_eq"
    assert failure["actual"] == "1"
    assert failure["expected"] == "2"
    assert failure["message"] == "values differ"
    assert "assertion_suite.gd" in failure["source"]
    assert failure["line"] > 0


def test_native_skipped_tests_report_status_and_reason(
    godot_bin, tmp_path, native_project_template
):
    """A skip reports `skipped` with its reason and does not consume a retry."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "skip-status-result.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        {
            "protocol_version": 4,
            "project_root": str(project),
            "runtime": "native",
            "suites": [
                {
                    "name": "NativeSkipSuite",
                    "path": "res://test/skip_suite.gd",
                    "tests": [
                        {"name": "test_skips_with_reason", "retries": 2},
                        {"name": "test_skips_without_reason"},
                        {"name": "test_pending_test_alias"},
                    ],
                }
            ],
            "coverage": {"enabled": False},
        },
        result_path,
    )

    payload = json.loads(result_path.read_text(encoding="utf-8"))
    by_name = {test["name"]: test for test in payload["tests"]}
    with_reason = by_name["test_skips_with_reason"]
    without_reason = by_name["test_skips_without_reason"]
    pending = by_name["test_pending_test_alias"]

    assert result.returncode == 0, result.stdout + result.stderr
    assert with_reason["status"] == "skipped"
    assert with_reason["message"] == "no network in sandbox"
    # A skip is terminal, so the configured retry is never consumed.
    assert with_reason["attempts"] == 1
    assert without_reason["status"] == "skipped"
    assert without_reason["message"] != ""
    assert pending["status"] == "skipped"
    assert pending["message"] == "alias path"


def test_native_post_skip_assertions_are_discarded(
    godot_bin, tmp_path, native_project_template
):
    """A failure recorded after a skip is discarded; one before it survives."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "skip-guard-result.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        {
            "protocol_version": 4,
            "project_root": str(project),
            "runtime": "native",
            "suites": [
                {
                    "name": "NativeSkipSuite",
                    "path": "res://test/skip_suite.gd",
                    "tests": [
                        {"name": "test_assertion_after_skip_is_discarded"},
                        {"name": "test_fail_after_skip_is_discarded"},
                        {"name": "test_failure_before_skip_still_fails"},
                    ],
                }
            ],
            "coverage": {"enabled": False},
        },
        result_path,
    )

    payload = json.loads(result_path.read_text(encoding="utf-8"))
    by_name = {test["name"]: test for test in payload["tests"]}
    after_assert = by_name["test_assertion_after_skip_is_discarded"]
    after_fail = by_name["test_fail_after_skip_is_discarded"]
    before_skip = by_name["test_failure_before_skip_still_fails"]

    assert result.returncode == 1, result.stdout + result.stderr
    assert after_assert["status"] == "skipped"
    assert after_assert["diagnostics"]["failures"] == []
    assert after_fail["status"] == "skipped"
    assert after_fail["diagnostics"]["failures"] == []
    assert before_skip["status"] == "failed"
    assert (
        before_skip["diagnostics"]["failures"][0]["message"] == "real failure"
    )


def test_native_all_skipped_suite_exits_zero(
    godot_bin, tmp_path, native_project_template
):
    """A suite whose every test skips does not escalate the run."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "all-skip-result.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        {
            "protocol_version": 4,
            "project_root": str(project),
            "runtime": "native",
            "suites": [
                {
                    "name": "NativeSkipSuite",
                    "path": "res://test/skip_suite.gd",
                    "tests": [
                        {"name": "test_skips_with_reason"},
                        {"name": "test_skips_without_reason"},
                        {"name": "test_assertion_after_skip_is_discarded"},
                        {"name": "test_fail_after_skip_is_discarded"},
                        {"name": "test_pending_test_alias"},
                    ],
                }
            ],
            "coverage": {"enabled": False},
        },
        result_path,
    )

    payload = json.loads(result_path.read_text(encoding="utf-8"))

    assert result.returncode == 0, result.stdout + result.stderr
    assert payload["status"] == "passed"
    # Assert the suite actually ran: a suite that fails to load is dropped
    # silently, which would satisfy `all()` over an empty test list.
    assert len(payload["tests"]) == 5, payload["tests"]
    assert all(test["status"] == "skipped" for test in payload["tests"])


def test_native_runner_emits_structured_events(
    godot_bin, tmp_path, native_project_template
):
    """The runner writes parseable NDJSON lifecycle events when requested."""
    project = _prepare_project(native_project_template, tmp_path)
    manifest_path = tmp_path / "event-manifest.json"
    result_path = tmp_path / "event-result.json"
    events_path = tmp_path / "events.ndjson"
    manifest_path.write_text(
        json.dumps(
            {
                "protocol_version": 4,
                "project_root": str(project),
                "runtime": "native",
                "suites": [
                    {
                        "name": "NativeFixtureSuite",
                        "path": "res://test/native_suite.gd",
                        "tests": [{"name": "test_pass"}],
                    }
                ],
                "coverage": {"enabled": False},
            }
        ),
        encoding="utf-8",
    )

    env = os.environ.copy()
    env["GD_TOOLS_NATIVE_MANIFEST"] = str(manifest_path)
    env["GD_TOOLS_NATIVE_RESULT"] = str(result_path)
    env["GD_TOOLS_NATIVE_EVENTS"] = str(events_path)
    result = subprocess.run(
        [
            godot_bin,
            "--headless",
            "--path",
            str(project),
            "--script",
            "res://addons/gd-tools-test/gd_tools_test_runner.gd",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=30,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    events = [
        json.loads(line)
        for line in events_path.read_text(encoding="utf-8").splitlines()
    ]
    assert [event["event"] for event in events] == [
        "run_started",
        "test_started",
        "test_finished",
        "run_finished",
    ]
    assert events[2]["status"] == "passed"
    assert all(event["suite"] == "NativeFixtureSuite" for event in events)
    assert all(event["worker_slot"] == 0 for event in events)


def test_native_runner_events_carry_env_suite_identity(
    godot_bin, tmp_path, native_project_template
):
    """Env-provided suite name and worker slot are stamped into events."""
    project = _prepare_project(native_project_template, tmp_path)
    manifest_path = tmp_path / "slot-manifest.json"
    result_path = tmp_path / "slot-result.json"
    events_path = tmp_path / "slot-events.ndjson"
    manifest_path.write_text(
        json.dumps(
            {
                "protocol_version": 4,
                "project_root": str(project),
                "runtime": "native",
                "suites": [
                    {
                        "name": "NativeFixtureSuite",
                        "path": "res://test/native_suite.gd",
                        "tests": [{"name": "test_pass"}],
                    }
                ],
                "coverage": {"enabled": False},
            }
        ),
        encoding="utf-8",
    )

    env = os.environ.copy()
    env["GD_TOOLS_NATIVE_MANIFEST"] = str(manifest_path)
    env["GD_TOOLS_NATIVE_RESULT"] = str(result_path)
    env["GD_TOOLS_NATIVE_EVENTS"] = str(events_path)
    env["GD_TOOLS_SUITE_NAME"] = "EnvNamedSuite"
    env["GD_TOOLS_WORKER_SLOT"] = "3"
    result = subprocess.run(
        [
            godot_bin,
            "--headless",
            "--path",
            str(project),
            "--script",
            "res://addons/gd-tools-test/gd_tools_test_runner.gd",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=30,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    events = [
        json.loads(line)
        for line in events_path.read_text(encoding="utf-8").splitlines()
    ]
    assert events, "expected at least one NDJSON event"
    assert all(event["suite"] == "EnvNamedSuite" for event in events)
    assert all(event["worker_slot"] == 3 for event in events)


def _parse_event_bytes(raw: bytes) -> list[dict]:
    """Parse a completed NDJSON stream and assert line-friendly bytes."""
    assert raw.endswith(b"\n")
    lines = raw.decode("utf-8").splitlines()
    assert lines and all(line.strip() for line in lines)
    return [json.loads(line) for line in lines]


def test_native_runner_event_stream_truncates_and_handles_unicode_path(
    godot_bin, tmp_path, native_project_template
):
    """One-open event stream truncates stale bytes and supports Unicode."""
    project = _prepare_project(native_project_template, tmp_path)
    events_path = tmp_path / "événements-测试" / "native events.ndjson"
    events_path.parent.mkdir(parents=True)
    events_path.write_text("stale line\nstale line\n", encoding="utf-8")
    result_path = tmp_path / "unicode-result.json"
    manifest = _manifest(
        project,
        "res://test/native_suite.gd",
        ["test_pass"],
        "NativeFixtureSuite",
    )

    result = _run_native_manifest(
        project,
        godot_bin,
        manifest,
        result_path,
        events_path=events_path,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    events = _parse_event_bytes(events_path.read_bytes())
    assert [event["event"] for event in events] == [
        "run_started",
        "test_started",
        "test_finished",
        "run_finished",
    ]
    assert all(event["suite"] == "NativeFixtureSuite" for event in events)


def test_native_runner_event_stream_closes_on_protocol_error(
    godot_bin, tmp_path, native_project_template
):
    """The early error finisher flushes and closes run_finished."""
    project = _prepare_project(native_project_template, tmp_path)
    events_path = tmp_path / "protocol-error-events.ndjson"
    result_path = tmp_path / "protocol-error-result.json"
    manifest = _manifest(
        project,
        "res://test/native_suite.gd",
        ["test_pass"],
        "NativeFixtureSuite",
    )
    manifest["protocol_version"] = 999

    result = _run_native_manifest(
        project,
        godot_bin,
        manifest,
        result_path,
        events_path=events_path,
    )

    assert result.returncode == 2, result.stdout + result.stderr
    events = _parse_event_bytes(events_path.read_bytes())
    assert [event["event"] for event in events] == ["run_finished"]
    assert events[0]["status"] == "error"
    assert json.loads(result_path.read_text(encoding="utf-8"))["status"] == (
        "error"
    )


def test_native_runner_event_stream_records_failed_run(
    godot_bin, tmp_path, native_project_template
):
    """A failing test still produces the full ordered event sequence."""
    project = _prepare_project(native_project_template, tmp_path)
    events_path = tmp_path / "failed-run-events.ndjson"
    result_path = tmp_path / "failed-run-result.json"
    manifest = _manifest(
        project,
        "res://test/assertion_failures_suite.gd",
        ["test_gt_fails_when_not_greater"],
        "AssertionFailuresSuite",
    )

    result = _run_native_manifest(
        project,
        godot_bin,
        manifest,
        result_path,
        events_path=events_path,
    )

    assert result.returncode == 1, result.stdout + result.stderr
    events = _parse_event_bytes(events_path.read_bytes())
    assert [event["event"] for event in events] == [
        "run_started",
        "test_started",
        "test_finished",
        "run_finished",
    ]
    assert events[1]["name"] == "test_gt_fails_when_not_greater"
    assert events[2]["status"] == "failed"
    assert events[3]["status"] == "failed"
    assert json.loads(result_path.read_text(encoding="utf-8"))["status"] == (
        "failed"
    )


def test_native_runner_event_stream_flushes_before_forced_termination(
    godot_bin, tmp_path, native_project_template
):
    """A killed runner leaves complete flushed NDJSON lines, not a partial."""
    project = _prepare_project(native_project_template, tmp_path)
    suite_file = project / "test" / "long_running_suite.gd"
    marker_path = tmp_path / "test_started.marker"
    marker_literal = json.dumps(marker_path.as_posix())
    suite_file.write_text(
        "extends GdToolsTest\n\n\n"
        "func test_sleeps() -> void:\n"
        f"\tvar marker = FileAccess.open({marker_literal}, FileAccess.WRITE)\n"
        "\tif marker != null:\n"
        '\t\tmarker.store_line("started")\n'
        "\t\tmarker.close()\n"
        "\tawait wait_seconds(30.0)\n",
        encoding="utf-8",
    )
    events_path = tmp_path / "forced-stop-events.ndjson"
    result_path = tmp_path / "forced-stop-result.json"
    manifest_path = result_path.with_suffix(".manifest.json")
    manifest = {
        "protocol_version": 4,
        "project_root": str(project),
        "runtime": "native",
        "suites": [
            {
                "name": "LongRunningSuite",
                "path": "res://test/long_running_suite.gd",
                "tests": [{"name": "test_sleeps", "timeout_seconds": 30.0}],
            }
        ],
        "coverage": {"enabled": False},
    }
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    env = os.environ.copy()
    env["GD_TOOLS_NATIVE_MANIFEST"] = str(manifest_path)
    env["GD_TOOLS_NATIVE_RESULT"] = str(result_path)
    env["GD_TOOLS_NATIVE_EVENTS"] = str(events_path)
    process = subprocess.Popen(
        [
            godot_bin,
            "--headless",
            "--path",
            str(project),
            "--script",
            "res://addons/gd-tools-test/gd_tools_test_runner.gd",
        ],
        # DEVNULL: a fresh project copy can emit a burst of startup logs, and
        # an unread pipe would block Godot before it reaches the runner.
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=env,
    )
    try:
        deadline = time.monotonic() + 20
        # Windows locks an open FileAccess handle against readers, so wait on
        # a closed marker file the suite writes once its body starts.
        while time.monotonic() < deadline and process.poll() is None:
            if marker_path.is_file():
                break
            time.sleep(0.01)
        assert marker_path.is_file(), "runner never reached the test body"
        assert process.poll() is None, "runner exited before forced stop"
        process.kill()
        process.wait(timeout=10)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=10)

    events = _parse_event_bytes(events_path.read_bytes())
    assert [event["event"] for event in events] == [
        "run_started",
        "test_started",
    ]


def test_native_runner_keeps_hooks_timers_and_queue_cleanup_working(
    godot_bin, tmp_path, native_project_template
):
    """Sync hooks, timer awaits, and deferred cleanup still progress."""
    project = _prepare_project(native_project_template, tmp_path)
    suite_file = project / "test" / "mixed_runtime_suite.gd"
    suite_file.write_text(
        "extends GdToolsTest\n\n\n"
        "func before_each() -> void:\n"
        "\tassert_true(true)\n\n\n"
        "func after_each() -> void:\n"
        "\tvar node := Node.new()\n"
        "\tadd_child(node)\n"
        "\tnode.queue_free()\n\n\n"
        "func test_sync() -> void:\n"
        "\tassert_eq(1 + 1, 2)\n\n\n"
        "func test_timer() -> void:\n"
        "\tawait wait_seconds(0.01)\n"
        "\tassert_true(true)\n",
        encoding="utf-8",
    )
    events_path = tmp_path / "mixed-events.ndjson"
    result_path = tmp_path / "mixed-result.json"
    manifest = _manifest(
        project,
        "res://test/mixed_runtime_suite.gd",
        ["test_sync", "test_timer"],
        "MixedRuntimeSuite",
    )

    result = _run_native_manifest(
        project,
        godot_bin,
        manifest,
        result_path,
        events_path=events_path,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    events = _parse_event_bytes(events_path.read_bytes())
    assert [event["event"] for event in events] == [
        "run_started",
        "test_started",
        "test_finished",
        "test_started",
        "test_finished",
        "run_finished",
    ]
    assert [event["name"] for event in events if "name" in event] == [
        "test_sync",
        "test_sync",
        "test_timer",
        "test_timer",
    ]
    finished = [event for event in events if event["event"] == "test_finished"]
    assert [event["status"] for event in finished] == ["passed", "passed"]


def test_native_runner_marks_timed_out_tests(
    godot_bin, tmp_path, native_project_template
):
    """A test exceeding its manifest timeout gets a timeout result."""
    project = _prepare_project(native_project_template, tmp_path)
    manifest_path = tmp_path / "timeout-manifest.json"
    result_path = tmp_path / "timeout-result.json"
    manifest_path.write_text(
        json.dumps(
            {
                "protocol_version": 4,
                "project_root": str(project),
                "runtime": "native",
                "suites": [
                    {
                        "name": "NativeTimeoutSuite",
                        "path": "res://test/timeout_suite.gd",
                        "tests": [
                            {
                                "name": "test_hangs",
                                "timeout_seconds": 0.05,
                            }
                        ],
                    }
                ],
                "coverage": {"enabled": False},
            }
        ),
        encoding="utf-8",
    )

    env = os.environ.copy()
    env["GD_TOOLS_NATIVE_MANIFEST"] = str(manifest_path)
    env["GD_TOOLS_NATIVE_RESULT"] = str(result_path)
    result = subprocess.run(
        [
            godot_bin,
            "--headless",
            "--path",
            str(project),
            "--script",
            "res://addons/gd-tools-test/gd_tools_test_runner.gd",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=30,
    )

    assert result.returncode == 1, result.stdout + result.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["status"] == "failed"
    assert payload["tests"][0]["status"] == "timeout"
    assert payload["tests"][0]["duration_seconds"] < 1.0


def test_native_runner_retries_failed_test_with_fresh_instance(
    godot_bin, tmp_path, native_project_template
):
    """Retry settings create a fresh attempt and report the attempt count."""
    project = _prepare_project(native_project_template, tmp_path)
    retry_script = project / "test" / "retry_suite.gd"
    # Count attempts through a marker file instead of a script static var:
    # Godot 4.7 intermittently crashes on exit (0xC0000005) when a suite
    # script declares a static var, which would make the process exit code
    # disagree with the passing result.
    retry_script.write_text(
        "extends GdToolsTest\n"
        "\n\n"
        'const MARKER := "res://.retry_attempted"\n'
        "\n\n"
        "func test_retry() -> void:\n"
        "    if FileAccess.file_exists(MARKER):\n"
        "        DirAccess.remove_absolute(MARKER)\n"
        "        assert_true(true)\n"
        "    else:\n"
        "        var marker := FileAccess.open(MARKER, FileAccess.WRITE)\n"
        '        marker.store_line("attempted")\n'
        "        marker.close()\n"
        '        assert_true(false, "first attempt fails")\n',
        encoding="utf-8",
    )
    suite = NativeSuite(
        name="NativeRetrySuite",
        path="res://test/retry_suite.gd",
        tests=[NativeTest(name="test_retry", retries=1)],
    )

    result = run_native_tests(
        project,
        [suite],
        godot_bin,
        work_dir=tmp_path / "retry-orchestrated",
    )

    assert result.status == "passed"
    assert len(result.tests) == 1
    assert result.tests[0].status == "passed"
    assert result.tests[0].attempts == 2
    assert result.tests[0].first_failure_message == "first attempt fails"


def test_native_runner_reports_timeout_recovery_first_failure(
    godot_bin, tmp_path, native_project_template
):
    """A timeout recovered by a retry carries the attempt-1 timeout message."""
    project = _prepare_project(native_project_template, tmp_path)
    timeout_script = project / "test" / "timeout_recovery_suite.gd"
    # Marker file pattern: attempt 1 sleeps past the per-test timeout after
    # writing the marker, attempt 2 sees the marker and passes immediately.
    timeout_script.write_text(
        "extends GdToolsTest\n"
        "\n\n"
        'const MARKER := "res://.timeout_attempted"\n'
        "\n\n"
        "func test_slow_then_fast() -> void:\n"
        "    if FileAccess.file_exists(MARKER):\n"
        "        DirAccess.remove_absolute(MARKER)\n"
        "        assert_true(true)\n"
        "    else:\n"
        "        var marker := FileAccess.open(MARKER, FileAccess.WRITE)\n"
        '        marker.store_line("attempted")\n'
        "        marker.close()\n"
        "        await get_tree().create_timer(2.0).timeout\n"
        "        assert_true(true)\n",
        encoding="utf-8",
    )
    suite = NativeSuite(
        name="NativeTimeoutRecoverySuite",
        path="res://test/timeout_recovery_suite.gd",
        tests=[
            NativeTest(
                name="test_slow_then_fast",
                timeout_seconds=0.5,
                retries=1,
            )
        ],
    )

    result = run_native_tests(
        project,
        [suite],
        godot_bin,
        work_dir=tmp_path / "timeout-recovery",
    )

    assert result.status == "passed"
    assert result.tests[0].status == "passed"
    assert result.tests[0].attempts == 2
    first_failure = result.tests[0].first_failure_message
    assert first_failure.startswith("Test timed out after")


def test_native_runner_supports_async_helpers(
    godot_bin, tmp_path, native_project_template
):
    """Native tests can await process, physics, timer, and signal events."""
    project = _prepare_project(native_project_template, tmp_path)
    manifest_path = tmp_path / "async-manifest.json"
    result_path = tmp_path / "async-result.json"
    manifest_path.write_text(
        json.dumps(
            {
                "protocol_version": 4,
                "project_root": str(project),
                "runtime": "native",
                "suites": [
                    {
                        "name": "NativeAsyncHelpersSuite",
                        "path": "res://test/async_helpers_suite.gd",
                        "tests": [
                            {"name": "test_process_frame"},
                            {"name": "test_physics_frames"},
                            {"name": "test_timer"},
                            {"name": "test_signal"},
                        ],
                    }
                ],
                "coverage": {"enabled": False},
            }
        ),
        encoding="utf-8",
    )

    env = os.environ.copy()
    env["GD_TOOLS_NATIVE_MANIFEST"] = str(manifest_path)
    env["GD_TOOLS_NATIVE_RESULT"] = str(result_path)
    result = subprocess.run(
        [
            godot_bin,
            "--headless",
            "--path",
            str(project),
            "--script",
            "res://addons/gd-tools-test/gd_tools_test_runner.gd",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=30,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["status"] == "passed"
    assert len(payload["tests"]) == 4
    assert all(test["status"] == "passed" for test in payload["tests"])


BOUNDED_WAIT_METHODS = [
    "test_wait_for_signal_true_when_emitted",
    "test_wait_for_signal_false_when_never_emitted",
    "test_wait_for_signal_default_budget_when_emitted",
    "test_wait_for_signal_records_no_own_failure",
    "test_wait_for_signal_resolves_before_budget",
]


def test_native_wait_for_signal_is_bounded(
    godot_bin, tmp_path, native_project_template
):
    """A signal wait returns a real bool, resolves early, and records nothing."""
    project = _prepare_project(native_project_template, tmp_path)
    manifest_path = tmp_path / "bounded-wait-manifest.json"
    result_path = tmp_path / "bounded-wait-result.json"
    manifest_path.write_text(
        json.dumps(
            {
                "protocol_version": 4,
                "project_root": str(project),
                "runtime": "native",
                "suites": [
                    {
                        "name": "NativeAsyncHelpersSuite",
                        "path": "res://test/async_helpers_suite.gd",
                        "tests": [
                            # Generous per-test budget so a wait that blocked for
                            # its whole 15s window would finish and be reported
                            # rather than being cut short as a timeout.
                            {"name": name, "timeout_seconds": 60.0}
                            for name in BOUNDED_WAIT_METHODS
                        ],
                    }
                ],
                "coverage": {"enabled": False},
            }
        ),
        encoding="utf-8",
    )

    env = os.environ.copy()
    env["GD_TOOLS_NATIVE_MANIFEST"] = str(manifest_path)
    env["GD_TOOLS_NATIVE_RESULT"] = str(result_path)
    result = subprocess.run(
        [
            godot_bin,
            "--headless",
            "--path",
            str(project),
            "--script",
            "res://addons/gd-tools-test/gd_tools_test_runner.gd",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=120,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["status"] == "passed"
    assert len(payload["tests"]) == len(BOUNDED_WAIT_METHODS)
    assert all(test["status"] == "passed" for test in payload["tests"])

    by_name = {test["name"]: test for test in payload["tests"]}
    early = by_name["test_wait_for_signal_resolves_before_budget"]
    assert early["duration_seconds"] < 5.0, (
        "wait_for_signal blocked for its whole budget instead of resolving "
        f"when the signal fired: {early['duration_seconds']}s"
    )


def _run_suite_timeout_manifest(project, godot_bin, tmp_path, tag, test_specs):
    """Run one manifest over the suite-timeout fixture and return the payload."""
    manifest_path = tmp_path / f"{tag}-manifest.json"
    result_path = tmp_path / f"{tag}-result.json"
    manifest_path.write_text(
        json.dumps(
            {
                "protocol_version": 4,
                "project_root": str(project),
                "runtime": "native",
                "suites": [
                    {
                        "name": "NativeSuiteTimeoutSuite",
                        "path": "res://test/suite_timeout_suite.gd",
                        "tests": [
                            {"name": name, "timeout_seconds": timeout}
                            for name, timeout in test_specs
                        ],
                    }
                ],
                "coverage": {"enabled": False},
            }
        ),
        encoding="utf-8",
    )
    env = os.environ.copy()
    env["GD_TOOLS_NATIVE_MANIFEST"] = str(manifest_path)
    env["GD_TOOLS_NATIVE_RESULT"] = str(result_path)
    result = subprocess.run(
        [
            godot_bin,
            "--headless",
            "--path",
            str(project),
            "--script",
            "res://addons/gd-tools-test/gd_tools_test_runner.gd",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=120,
    )
    # 0 pass, 1 test/coverage failure, 2 environment or engine failure. This
    # helper must not require 0: a starved `before_all` legitimately produces
    # exit 1, and treating that as an infrastructure error would hide the very
    # failure the test is looking for.
    assert result.returncode in (0, 1), result.stdout + result.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    # The runner reports hook outcomes as synthetic entries in `tests`
    # (`before_all` appears there with its own status), so the count is not
    # the number of declared tests. Require every declared name instead --
    # that still catches a suite that failed to load, which reports an empty
    # list, without depending on how hooks are surfaced.
    declared = {name for name, _ in test_specs}
    reported = {test.get("name") for test in payload["tests"]}
    assert (
        declared <= reported
    ), f"runner did not report every declared test: missing {declared - reported}"
    return payload


SUITE_TIMEOUT_PROBE = "test_before_all_really_completed"


def test_native_suite_budget_ignores_declaration_order(
    godot_bin, tmp_path, native_project_template
):
    """The suite budget is the maximum declared timeout, not the first one."""
    project = _prepare_project(native_project_template, tmp_path)

    # Same multiset of timeouts, opposite order. `_suite_timeout` returns
    # inside its first loop iteration, so the smallest-first run gets a
    # budget too small for `before_all` and the largest-first run does not.
    # Asserting the two agree is what distinguishes a real fix (max across
    # all tests) from a re-ordering that merely moves the symptom.
    small_first = _run_suite_timeout_manifest(
        project,
        godot_bin,
        tmp_path,
        "small-first",
        [
            ("test_first_short_budget", 0.2),
            ("test_second_long_budget", 5.0),
            (SUITE_TIMEOUT_PROBE, 5.0),
        ],
    )
    large_first = _run_suite_timeout_manifest(
        project,
        godot_bin,
        tmp_path,
        "large-first",
        [
            ("test_second_long_budget", 5.0),
            ("test_first_short_budget", 0.2),
            (SUITE_TIMEOUT_PROBE, 5.0),
        ],
    )

    def probe_outcome(payload):
        by_name = {test["name"]: test for test in payload["tests"]}
        return by_name[SUITE_TIMEOUT_PROBE]["status"]

    assert probe_outcome(small_first) == "passed", (
        "before_all was starved by the first test's declared budget; the "
        "suite budget must be the maximum across all tests"
    )
    assert probe_outcome(small_first) == probe_outcome(large_first)


def test_native_empty_suite_keeps_default_budget(
    godot_bin, tmp_path, native_project_template
):
    """An empty suite still gets the default budget, not a zero floor."""
    project = _prepare_project(native_project_template, tmp_path)

    payload = _run_suite_timeout_manifest(
        project, godot_bin, tmp_path, "empty", []
    )

    # An empty suite produces no test results, so there is nothing in the
    # payload to assert on. `before_all` sleeps past the 0.001 floor, so it
    # only writes its marker if the empty-suite fallback is still the
    # documented 5.0. Asserting on the marker is a real observation; a
    # `status == "passed"` check here would pass either way.
    assert payload["status"] == "passed"
    # Only the synthetic `before_all` hook entry; no test method ran.
    reported = {test.get("name") for test in payload["tests"]}
    assert not any(
        name.startswith("test_") for name in reported
    ), f"an empty suite ran test methods: {reported}"
    assert (
        project / "suite_timeout_completed.log"
    ).exists(), (
        "before_all did not complete; the empty-suite budget is no longer 5.0"
    )


def test_native_orchestrator_runs_multiple_real_suites(
    godot_bin, tmp_path, native_project_template
):
    """The Python orchestrator aggregates isolated real Godot processes."""
    project = _prepare_project(native_project_template, tmp_path)
    suites = [
        NativeSuite(
            name="NativeFixtureSuite",
            path="res://test/native_suite.gd",
            tests=[NativeTest(name="test_pass")],
        ),
        NativeSuite(
            name="NativeAsyncHelpersSuite",
            path="res://test/async_helpers_suite.gd",
            tests=[NativeTest(name="test_process_frame")],
        ),
    ]

    result = run_native_tests(
        project,
        suites,
        godot_bin,
        work_dir=tmp_path / "orchestrated",
    )

    assert result.status == "passed"
    assert len(result.tests) == 2
    assert {test.suite for test in result.tests} == {
        "NativeFixtureSuite",
        "NativeAsyncHelpersSuite",
    }
    assert all(test.status == "passed" for test in result.tests)
    assert all(test.first_failure_message == "" for test in result.tests)


def test_native_orchestrator_continues_after_process_crash(
    godot_bin, tmp_path, native_project_template
):
    """A crashed suite is recorded without hiding later suite results."""
    project = _prepare_project(native_project_template, tmp_path)
    crash_script = project / "test" / "native_crash_suite.gd"
    crash_script.write_text(
        "extends GdToolsTest\n\n\n"
        "func test_crashes_process() -> void:\n"
        '    OS.crash("intentional native crash")\n',
        encoding="utf-8",
    )
    suites = [
        NativeSuite(
            name="NativeCrashSuite",
            path="res://test/native_crash_suite.gd",
            tests=[NativeTest(name="test_crashes_process")],
        ),
        NativeSuite(
            name="NativeFixtureSuite",
            path="res://test/native_suite.gd",
            tests=[NativeTest(name="test_pass")],
        ),
    ]

    result = run_native_tests(
        project,
        suites,
        godot_bin,
        work_dir=tmp_path / "crash-orchestrated",
    )

    assert result.status == "error"
    assert any(
        test.suite == "NativeCrashSuite" and test.status == "error"
        for test in result.tests
    )
    assert any(
        test.suite == "NativeFixtureSuite" and test.status == "passed"
        for test in result.tests
    )


def test_native_command_runs_real_suite_and_writes_junit(
    godot_bin, tmp_path, monkeypatch, native_project_template
):
    """The native CLI adapter runs a real suite and produces JUnit output."""
    project = _prepare_project(native_project_template, tmp_path)
    monkeypatch.chdir(project)
    config = GdToolsConfig(
        godot=GodotConfig(binary=godot_bin),
        test=TestConfig(test_dirs=["test"]),
    )
    junit_path = tmp_path / "native-results.xml"

    result = run_native_test_command(
        config,
        suite="NativeFixtureSuite",
        junit_xml=str(junit_path),
        timeout=30,
    )

    assert result.total == 2
    assert result.failed == 0
    assert result.junit_xml_path == junit_path
    assert junit_path.is_file()
    assert "test_pass" in junit_path.read_text(encoding="utf-8")


def test_native_command_runs_plain_suite_through_preflight(
    godot_bin, tmp_path, monkeypatch, native_project_template
):
    """Plain native suites pass through preflight with default headless mode."""
    project = _prepare_project(native_project_template, tmp_path)
    monkeypatch.chdir(project)
    config = GdToolsConfig(
        godot=GodotConfig(binary=godot_bin),
        test=TestConfig(test_dirs=["test"]),
    )
    junit_path = tmp_path / "plain-results.xml"

    result = run_native_test_command(
        config,
        suite="NativeFixtureSuite",
        test_name="test_pass",
        tags=["smoke"],
        junit_xml=str(junit_path),
        timeout=30,
    )

    assert (result.total, result.passed, result.failed) == (1, 1, 0)
    junit = junit_path.read_text(encoding="utf-8")
    assert "test_pass" in junit
    assert "test_async" not in junit

    run_dirs = [
        path
        for path in (project / ".gd-tools" / "artifacts").iterdir()
        if path.is_dir()
    ]
    assert len(run_dirs) == 1
    run_dir = run_dirs[0]
    preflight_result = json.loads(
        (run_dir / "preflight" / "preflight.result.json").read_text(
            encoding="utf-8"
        )
    )
    assert preflight_result["status"] == "ok"
    assert preflight_result["suites"][0]["integration"] == {
        "scene": None,
        "resources": {},
        "mode": "headless",
    }
    assert preflight_result["suites"][0]["tests"][0]["integration"] == {
        "scene": None,
        "resources": {},
    }

    suite_manifest = json.loads(
        (run_dir / "native" / "suite-0000.manifest.json").read_text(
            encoding="utf-8"
        )
    )
    assert suite_manifest["suites"][0]["integration"]["mode"] == "headless"
    suite_result = json.loads(
        (run_dir / "native" / "suite-0000.result.json").read_text(
            encoding="utf-8"
        )
    )
    assert suite_result["run_id"] == run_dir.name
    assert [test["name"] for test in suite_result["tests"]] == ["test_pass"]


@pytest.mark.e2e_smoke
def test_native_command_runs_real_coverage(
    godot_bin, tmp_path, monkeypatch, native_project_template
):
    """The native CLI adapter reuses the existing coverage report pipeline."""
    project = _prepare_project(native_project_template, tmp_path)
    monkeypatch.chdir(project)
    config = GdToolsConfig(
        godot=GodotConfig(binary=godot_bin),
        test=TestConfig(test_dirs=["test"]),
    )

    result = run_native_test_command(
        config,
        suite="NativeCoverageSuite",
        coverage=True,
        timeout=30,
    )

    assert result.failed == 0
    assert result.coverage_data_path is not None
    assert result.coverage_data_path.is_file()
    assert (project / ".gd-tools" / "coverage" / "plan.json").is_file()


def test_native_runner_collects_line_and_branch_coverage(
    godot_bin, tmp_path, native_project_template
):
    """Native coverage records statement and branch hits without GUT."""
    project = _prepare_project(native_project_template, tmp_path)
    plan_path = tmp_path / "native-plan.json"
    coverage_path = tmp_path / "native-coverage.json"
    result_path = tmp_path / "coverage-result.json"
    plan_path.write_text(
        json.dumps(
            {
                "version": 1,
                "generated_by": "gd-tools-test",
                "files": [
                    {
                        "file_id": 0,
                        "path": "res://scripts/coverage_subject.gd",
                        "source_hash": "sha256:test",
                        "lines": [
                            {
                                "line": 5,
                                "id": 0,
                                "type": "branch",
                                "branch_type": "if_true",
                            },
                            {
                                "line": 6,
                                "id": 1,
                                "type": "statement",
                                "branch_type": None,
                            },
                            {
                                "line": 7,
                                "id": 2,
                                "type": "branch",
                                "branch_type": "if_false",
                            },
                            {
                                "line": 8,
                                "id": 3,
                                "type": "statement",
                                "branch_type": None,
                            },
                        ],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    manifest_path = tmp_path / "coverage-manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "protocol_version": 4,
                "project_root": str(project),
                "runtime": "native",
                "suites": [
                    {
                        "name": "NativeCoverageSuite",
                        "path": "res://test/coverage_suite.gd",
                        "tests": [
                            {"name": "test_statement_and_branch_coverage"}
                        ],
                    }
                ],
                "coverage": {
                    "enabled": True,
                    "plan_path": str(plan_path),
                    "output_path": str(coverage_path),
                },
            }
        ),
        encoding="utf-8",
    )

    env = os.environ.copy()
    env["GD_TOOLS_NATIVE_MANIFEST"] = str(manifest_path)
    env["GD_TOOLS_NATIVE_RESULT"] = str(result_path)
    result = subprocess.run(
        [
            godot_bin,
            "--headless",
            "--path",
            str(project),
            "--script",
            "res://addons/gd-tools-test/gd_tools_test_runner.gd",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=30,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert coverage_path.is_file()
    coverage = json.loads(coverage_path.read_text(encoding="utf-8"))
    assert coverage["version"] == 1
    assert coverage["files"][0]["file_id"] == 0
    hits = coverage["files"][0]["hits"]
    assert hits["0"] > 0
    assert hits["1"] > 0
    assert hits["2"] > 0
    assert hits["3"] > 0


def test_native_coverage_warns_and_continues_past_uninstrumentable_target(
    godot_bin, tmp_path, native_project_template
):
    """A target that cannot be instrumented warns, is skipped, and the rest run.

    Covers spec R1, R2, R3, and R4 in one Godot spawn. Three distinct defects
    are combined in a single plan so the per-spawn flake cost stays low:

    * ``missing_target.gd`` does not exist, so ``load()`` returns null. This is
      a stale plan, and R4 requires a message that says so.
    * ``never_called.gd`` loads and is instrumented successfully but is never
      executed. R3 requires it to appear with an empty ``hits`` object, which
      is what makes ``files[]`` the *instrumented set* rather than the hit set.
      Without that entry an instrumented-but-unexercised file is
      indistinguishable from one that could not be instrumented at all.
    * ``coverage_subject.gd`` is executed normally and must still be reported
      with real hit counts.

    R2 is the sharpest regression here. ``activate()`` used to return on the
    first failing target, leaving ``_active`` false, so ``write()`` bailed out
    and the coverage file was never written at all -- one uncompilable script
    cost the project its entire coverage. R1 is asserted via ``engine_errors``:
    a per-target problem must be a WARNING, never an ERROR, or the runner's
    error promotion escalates the whole run to exit 2.
    """
    project = _prepare_project(native_project_template, tmp_path)
    (project / "scripts" / "never_called.gd").write_text(
        "extends RefCounted\n\n\nfunc unused() -> int:\n\treturn 1\n",
        encoding="utf-8",
    )

    plan_path = tmp_path / "native-plan.json"
    coverage_path = tmp_path / "native-coverage.json"
    result_path = tmp_path / "omission-result.json"
    log_path = tmp_path / "omission.log"
    plan_path.write_text(
        json.dumps(
            {
                "version": 1,
                "generated_by": "gd-tools-test",
                "files": [
                    {
                        "file_id": 0,
                        "path": "res://scripts/coverage_subject.gd",
                        "source_hash": "sha256:test",
                        "lines": [
                            {
                                "line": 5,
                                "id": 0,
                                "type": "branch",
                                "branch_type": "if_true",
                            },
                            {
                                "line": 6,
                                "id": 1,
                                "type": "statement",
                                "branch_type": None,
                            },
                        ],
                    },
                    {
                        "file_id": 1,
                        "path": "res://scripts/missing_target.gd",
                        "source_hash": "sha256:test",
                        "lines": [{"line": 1, "id": 0, "type": "statement"}],
                    },
                    {
                        "file_id": 2,
                        "path": "res://scripts/never_called.gd",
                        "source_hash": "sha256:test",
                        "lines": [{"line": 5, "id": 0, "type": "statement"}],
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    manifest_path = tmp_path / "omission-manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "protocol_version": 4,
                "project_root": str(project),
                "runtime": "native",
                "suites": [
                    {
                        "name": "NativeCoverageSuite",
                        "path": "res://test/coverage_suite.gd",
                        "tests": [
                            {"name": "test_statement_and_branch_coverage"}
                        ],
                    }
                ],
                "coverage": {
                    "enabled": True,
                    "plan_path": str(plan_path),
                    "output_path": str(coverage_path),
                },
            }
        ),
        encoding="utf-8",
    )

    result = _run_native_manifest(
        project,
        godot_bin,
        json.loads(manifest_path.read_text(encoding="utf-8")),
        result_path,
        log_path=log_path,
    )
    payload = json.loads(result_path.read_text(encoding="utf-8"))

    # R1: a per-target problem is a warning, so the run is not escalated.
    assert result.returncode == 0, result.stdout + result.stderr
    assert payload["engine_errors"] == [], payload["engine_errors"]

    # R2: the collector continued past the bad target, so coverage was written
    # at all. Before R2 this file did not exist.
    assert coverage_path.is_file(), (
        "the collector aborted on the first uninstrumentable target, so no "
        "coverage was written for any file"
    )
    coverage = json.loads(coverage_path.read_text(encoding="utf-8"))
    by_id = {entry["file_id"]: entry["hits"] for entry in coverage["files"]}

    # The executed subject still reports real hits.
    assert by_id[0]["0"] > 0, by_id[0]
    assert by_id[0]["1"] > 0, by_id[0]

    # R3: instrumented but never executed -> present with an empty hits object.
    # Absent before R3, which made it indistinguishable from file_id 1.
    assert 2 in by_id, "instrumented-but-unexecuted target missing from files[]"
    assert by_id[2] == {}, by_id[2]

    # R3: the uninstrumentable target must NOT appear -- that is what the
    # absence of file_id 1 tells us, now that 2's presence is meaningful.
    assert 1 not in by_id, "an uninstrumentable target must not be reported"

    # R4: the message must name the file and point at a stale plan rather than
    # at gd-tools' own instrumentation.
    combined = result.stdout + result.stderr
    assert "missing_target.gd" in combined, combined
    assert "plan" in combined, combined

    # R5: the additive `omitted` key carries the reason the collector itself
    # derived, so the terminal report never has to guess it back.
    assert coverage["omitted"] == [
        {
            "file_id": 1,
            "path": "res://scripts/missing_target.gd",
            "reason": (
                "The coverage plan references a file that no longer exists: "
                "res://scripts/missing_target.gd"
            ),
            "fix": "The plan is stale. Re-run with --no-cache to regenerate it.",
        }
    ], coverage.get("omitted")

    # AC 9 / R5: the omission reaches the run result through the existing
    # channels -- a warning line and the structured diagnostics dict -- with
    # the protocol version unchanged.
    assert payload["protocol_version"] == 4
    assert any(
        "missing_target.gd" in warning for warning in payload["engine_warnings"]
    ), payload["engine_warnings"]
    assert payload["diagnostics"]["coverage_omissions"] == coverage["omitted"]


def test_native_coverage_demotes_activation_engine_errors_when_target_fails_to_load(
    godot_bin, tmp_path, native_project_template
):
    """A target that loads badly warns and continues; the run still exits 0.

    Covers the load-failure omission class (spec §1.3 calls it the important
    case). ``broken.gd`` exists and parses, but ``preload()`` points at a file
    that does not exist, so the collector's ``load()``/``reload()`` fails and
    Godot *itself* prints ``SCRIPT ERROR:`` and ``ERROR:`` lines into the log
    while the collector attempts instrumentation. The runner must demote those
    activation-window errors to warnings -- they are the omission's evidence,
    not a run failure -- or `:729` escalates the whole run to exit 2 even
    though the collector behaved correctly. Legacy (GUT) exits 0 for the same
    scenario, and the two runtimes must agree.
    """
    project = _prepare_project(native_project_template, tmp_path)
    (project / "scripts" / "broken.gd").write_text(
        'const Gone = preload("res://scripts/gone.gd")\n\n\n'
        "func triple(value: int) -> int:\n\treturn value * 3\n",
        encoding="utf-8",
    )

    plan_path = tmp_path / "loadfail-plan.json"
    coverage_path = tmp_path / "loadfail-coverage.json"
    result_path = tmp_path / "loadfail-result.json"
    log_path = tmp_path / "loadfail.log"
    plan_path.write_text(
        json.dumps(
            {
                "version": 1,
                "generated_by": "gd-tools-test",
                "files": [
                    {
                        "file_id": 0,
                        "path": "res://scripts/coverage_subject.gd",
                        "source_hash": "sha256:test",
                        "lines": [
                            {
                                "line": 5,
                                "id": 0,
                                "type": "branch",
                                "branch_type": "if_true",
                            },
                            {
                                "line": 6,
                                "id": 1,
                                "type": "statement",
                                "branch_type": None,
                            },
                        ],
                    },
                    {
                        "file_id": 1,
                        "path": "res://scripts/broken.gd",
                        "source_hash": "sha256:test",
                        "lines": [{"line": 5, "id": 0, "type": "statement"}],
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    manifest_path = tmp_path / "loadfail-manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "protocol_version": 4,
                "project_root": str(project),
                "runtime": "native",
                "suites": [
                    {
                        "name": "NativeCoverageSuite",
                        "path": "res://test/coverage_suite.gd",
                        "tests": [
                            {"name": "test_statement_and_branch_coverage"}
                        ],
                    }
                ],
                "coverage": {
                    "enabled": True,
                    "plan_path": str(plan_path),
                    "output_path": str(coverage_path),
                },
            }
        ),
        encoding="utf-8",
    )

    result = _run_native_manifest(
        project,
        godot_bin,
        json.loads(manifest_path.read_text(encoding="utf-8")),
        result_path,
        log_path=log_path,
    )
    payload = json.loads(result_path.read_text(encoding="utf-8"))

    # R1: instrumentation-attributable engine output is demoted, so the run
    # is not escalated. Before the demotion this exited 2 via :729.
    assert result.returncode == 0, result.stdout + result.stderr
    assert payload["engine_errors"] == [], payload["engine_errors"]

    # R2: coverage was still written for the instrumented set.
    assert coverage_path.is_file()
    coverage = json.loads(coverage_path.read_text(encoding="utf-8"))
    by_id = {entry["file_id"]: entry["hits"] for entry in coverage["files"]}
    assert by_id[0]["0"] > 0, by_id[0]

    # R5: the omission declares itself with the broken-script message, not
    # the stale-plan one -- R4 keeps the two causes distinct. The Godot
    # error code rides the reason so diagnostics stay actionable.
    assert len(coverage["omitted"]) == 1, coverage.get("omitted")
    omission = coverage["omitted"][0]
    assert omission["file_id"] == 1
    assert omission["path"] == "res://scripts/broken.gd"
    assert omission["reason"].startswith(
        "Trackers could not be injected, so the script did not reload "
        "(Godot error code "
    ), omission["reason"]
    assert "no longer exists" not in omission["reason"], omission["reason"]
    assert "SCRIPT ERROR" in omission["fix"], omission["fix"]

    # The demoted engine output lands in the warnings channel.
    assert any(
        "broken.gd" in warning for warning in payload["engine_warnings"]
    ), payload["engine_warnings"]


INFERRED_SUBJECT = (
    "extends RefCounted\n"
    "\n"
    "\n"
    "func pick(a: bool) -> int:\n"
    "\tvar value := 10 if a else 20\n"
    "\treturn value\n"
)


def _plan_for_subject(project: Path, tmp_path: Path, plan_path: Path):
    """Plan the project, keep only the inferred subject, return its lines."""
    plan = generate_plan(
        str(project), exclude_dirs=["addons", ".godot"], test_dirs=["test"]
    )
    staged = tmp_path / "full-plan.json"
    write_plan_json(plan, str(staged))
    document = json.loads(staged.read_text(encoding="utf-8"))
    document["files"] = [
        entry
        for entry in document["files"]
        if entry["path"] == "res://scripts/inferred_subject.gd"
    ]
    assert len(document["files"]) == 1, document["files"]
    plan_path.write_text(json.dumps(document), encoding="utf-8")
    return document["files"][0]


def test_native_coverage_annotates_inferred_declarations(
    godot_bin, tmp_path, native_project_template
):
    """A plan carrying warning_ignores instruments a wrapped ``:=`` file.

    Godot treats INFERENCE_ON_VARIANT as an error by default. When the
    collector wraps a ternary operand with the value-preserving ``hit_ret``
    wrapper (statically Variant), a ``var x := <wrapped>`` declaration
    infers from Variant and the instrumented script fails to reload — the
    file drops out of coverage entirely (the reported Class-1 failure). The
    plan annotates such statements; the collector must inline the
    annotation on the same line so the script compiles and both ternary
    arms record distinct hits.
    """
    project = _prepare_project(native_project_template, tmp_path)
    (project / "scripts" / "inferred_subject.gd").write_text(
        INFERRED_SUBJECT, encoding="utf-8"
    )
    (project / "test" / "inferred_suite.gd").write_text(
        "extends GdToolsTest\n"
        "\n"
        "func test_inferred_arms_cover_both_branches() -> void:\n"
        '\tvar subject := preload("res://scripts/inferred_subject.gd").new()\n'
        "\tassert_eq(subject.pick(true), 10)\n"
        "\tassert_eq(subject.pick(false), 20)\n",
        encoding="utf-8",
    )

    plan_path = tmp_path / "native-plan.json"
    coverage_path = tmp_path / "native-coverage.json"
    result_path = tmp_path / "coverage-result.json"
    subject = _plan_for_subject(project, tmp_path, plan_path)
    branch_ids = {
        entry["branch_type"]: entry["id"]
        for entry in subject["lines"]
        if entry["branch_type"]
    }
    statement_ids = [
        entry["id"]
        for entry in subject["lines"]
        if entry["type"] == "statement"
    ]

    manifest = {
        "protocol_version": 4,
        "project_root": str(project),
        "runtime": "native",
        "suites": [
            {
                "name": "InferredSuite",
                "path": "res://test/inferred_suite.gd",
                "tests": [{"name": "test_inferred_arms_cover_both_branches"}],
            }
        ],
        "coverage": {
            "enabled": True,
            "plan_path": str(plan_path),
            "output_path": str(coverage_path),
        },
    }
    result = _run_native_manifest(project, godot_bin, manifest, result_path)
    output = result.stdout + result.stderr

    assert result.returncode == 0, output
    assert "inferred from a Variant" not in output, output
    assert coverage_path.is_file()
    coverage = json.loads(coverage_path.read_text(encoding="utf-8"))
    assert "omitted" not in coverage, coverage.get("omitted")
    assert len(coverage["files"]) == 1, coverage["files"]
    assert coverage["files"][0]["file_id"] == subject["file_id"]
    hits = coverage["files"][0]["hits"]
    assert hits[str(branch_ids["ternary_true"])] > 0, hits
    assert hits[str(branch_ids["ternary_false"])] > 0, hits
    for statement_id in statement_ids:
        assert hits[str(statement_id)] > 0, hits


def test_coverage_repro_omission_classes_from_bug_report(
    godot_bin, tmp_path, native_project_template
):
    """Repro fixture for the two omission classes in the adoption report.

    Class 1 was a ``var x := <wrapped ternary>`` failing to reload under
    INFERENCE_ON_VARIANT once the operand was wrapped (fixed by plan
    ``warning_ignores`` + collector annotation injection). Class 2 was
    pure-const/definition modules silently vanishing: the plan gave them
    zero points, the collector skipped them without an omission record, and
    the reconciler substituted its generic "the runtime did not report why"
    reason. The dependency hypothesis (a ``class_name`` module refusing
    ``reload()`` because a dependent was already loaded) is exercised here
    too: the suite loads a consumer that preloads the definition module,
    so the engine log will show whether reload refusal is real.
    """
    project = _prepare_project(native_project_template, tmp_path)
    (project / "scripts" / "waypoint_data.gd").write_text(
        "class_name TrackWaypoints\n"
        "extends RefCounted\n"
        "\n"
        "const POINTS: Array[Vector2] = [\n"
        "\tVector2(0, 0),\n"
        "\tVector2(1, 0),\n"
        "]\n",
        encoding="utf-8",
    )
    (project / "scripts" / "part_def.gd").write_text(
        "class_name PartDef\n"
        "extends Resource\n"
        "\n"
        '@export var label: String = ""\n'
        "\n"
        "\n"
        "func cost_for(quantity: int) -> int:\n"
        "\treturn quantity * 2\n",
        encoding="utf-8",
    )
    (project / "scripts" / "consumer.gd").write_text(
        "class_name PartConsumer\n"
        "extends RefCounted\n"
        "\n"
        "\n"
        "func total(quantity: int) -> int:\n"
        '\tvar part = preload("res://scripts/part_def.gd").new()\n'
        "\treturn part.cost_for(quantity)\n",
        encoding="utf-8",
    )
    (project / "scripts" / "inferred_subject.gd").write_text(
        INFERRED_SUBJECT, encoding="utf-8"
    )
    (project / "test" / "repro_suite.gd").write_text(
        "extends GdToolsTest\n"
        "\n"
        "func test_repro_classes_all_measured() -> void:\n"
        '\tvar subject = preload("res://scripts/inferred_subject.gd").new()\n'
        "\tassert_eq(subject.pick(true), 10)\n"
        "\tassert_eq(subject.pick(false), 20)\n"
        '\tvar part = preload("res://scripts/part_def.gd").new()\n'
        "\tassert_eq(part.cost_for(2), 4)\n"
        '\tvar consumer = preload("res://scripts/consumer.gd").new()\n'
        "\tassert_eq(consumer.total(3), 6)\n",
        encoding="utf-8",
    )

    plan_path = tmp_path / "native-plan.json"
    coverage_path = tmp_path / "native-coverage.json"
    result_path = tmp_path / "coverage-result.json"
    plan = generate_plan(
        str(project), exclude_dirs=["addons", ".godot"], test_dirs=["test"]
    )
    staged = tmp_path / "full-plan.json"
    write_plan_json(plan, str(staged))
    plan_path.write_text(staged.read_text(encoding="utf-8"), encoding="utf-8")

    planned_paths = [
        entry["path"]
        for entry in json.loads(plan_path.read_text(encoding="utf-8"))["files"]
    ]
    assert "res://scripts/waypoint_data.gd" not in planned_paths, planned_paths
    assert "res://scripts/part_def.gd" in planned_paths, planned_paths
    assert "res://scripts/consumer.gd" in planned_paths, planned_paths
    assert "res://scripts/inferred_subject.gd" in planned_paths, planned_paths

    manifest = {
        "protocol_version": 4,
        "project_root": str(project),
        "runtime": "native",
        "suites": [
            {
                "name": "ReproSuite",
                "path": "res://test/repro_suite.gd",
                "tests": [{"name": "test_repro_classes_all_measured"}],
            }
        ],
        "coverage": {
            "enabled": True,
            "plan_path": str(plan_path),
            "output_path": str(coverage_path),
        },
    }
    result = _run_native_manifest(project, godot_bin, manifest, result_path)
    output = result.stdout + result.stderr

    assert result.returncode == 0, output
    assert "inferred from a Variant" not in output, output
    assert "did not reload" not in output, output
    assert coverage_path.is_file()
    coverage = json.loads(coverage_path.read_text(encoding="utf-8"))
    assert "omitted" not in coverage, coverage.get("omitted")
    hits_by_file = {
        entry["file_id"]: entry["hits"] for entry in coverage["files"]
    }
    planned = {
        entry["path"]: entry
        for entry in json.loads(plan_path.read_text(encoding="utf-8"))["files"]
    }
    for path in (
        "res://scripts/part_def.gd",
        "res://scripts/consumer.gd",
        "res://scripts/inferred_subject.gd",
    ):
        file_id = planned[path]["file_id"]
        assert hits_by_file[file_id], f"{path} recorded no hits: {hits_by_file}"
    subject_id = planned["res://scripts/inferred_subject.gd"]["file_id"]
    arms = {
        entry["branch_type"]: entry["id"]
        for entry in planned["res://scripts/inferred_subject.gd"]["lines"]
        if entry["branch_type"]
    }
    assert hits_by_file[subject_id][str(arms["ternary_true"])] > 0
    assert hits_by_file[subject_id][str(arms["ternary_false"])] > 0


def test_native_omission_reports_reload_error_code(
    godot_bin, tmp_path, native_project_template
):
    """A reload failure records its error code instead of a vague reason.

    Without the plan's ``warning_ignores`` (e.g. a plan produced before the
    annotation existed), the wrapped-operand inferred declaration fails to
    reload. The omission must say so — carrying the Godot error code and a
    fix that points at the real mechanism — rather than telling the user
    to fix their own syntax, which is not broken.
    """
    project = _prepare_project(native_project_template, tmp_path)
    (project / "scripts" / "inferred_subject.gd").write_text(
        INFERRED_SUBJECT, encoding="utf-8"
    )

    plan_path = tmp_path / "native-plan.json"
    coverage_path = tmp_path / "native-coverage.json"
    result_path = tmp_path / "coverage-result.json"
    subject = _plan_for_subject(project, tmp_path, plan_path)
    # Simulate a plan from before warning_ignores existed: the failure mode
    # the reporter hit, reproducibly.
    subject.pop("warning_ignores", None)
    plan_path.write_text(
        json.dumps({"version": 1, "generated_by": "test", "files": [subject]}),
        encoding="utf-8",
    )

    manifest = {
        "protocol_version": 4,
        "project_root": str(project),
        "runtime": "native",
        "suites": [
            {
                "name": "NativeCoverageSuite",
                "path": "res://test/coverage_suite.gd",
                "tests": [{"name": "test_statement_and_branch_coverage"}],
            }
        ],
        "coverage": {
            "enabled": True,
            "plan_path": str(plan_path),
            "output_path": str(coverage_path),
        },
    }
    result = _run_native_manifest(project, godot_bin, manifest, result_path)
    output = result.stdout + result.stderr

    assert result.returncode == 0, output
    # The engine's own diagnosis stays visible in the run log.
    assert "inferred from a Variant" in output, output
    assert coverage_path.is_file()
    coverage = json.loads(coverage_path.read_text(encoding="utf-8"))
    assert len(coverage.get("omitted", [])) == 1, coverage.get("omitted")
    omission = coverage["omitted"][0]
    assert omission["file_id"] == subject["file_id"]
    assert "error code" in omission["reason"], omission
    assert "Fix the script's own syntax" not in (
        omission["reason"] + omission["fix"]
    ), omission


MOCKING_METHODS = [
    "test_double_returns_instance_extending_target",
    "test_double_accepts_path_string",
    "test_double_unstubbed_variant_method_returns_null",
    "test_double_unstubbed_typed_method_returns_type_default",
    "test_double_does_not_run_real_implementation",
    "test_double_returns_fresh_instance_per_call",
    "test_partial_double_runs_real_implementation",
    "test_partial_double_keeps_side_effects",
    "test_assert_property_is_passes_on_matching_value",
    "test_assert_property_is_fails_with_expected_and_actual",
    "test_assert_property_is_fails_for_missing_property",
    "test_assert_property_is_works_on_partial_double",
]


STUBBING_METHODS = [
    "test_stub_to_return_overrides_double",
    "test_stub_to_return_on_partial_double",
    "test_stub_to_call_super_on_full_double",
    "test_stub_to_call_super_on_partial_runs_real",
    "test_stub_with_exact_arguments_matches_only_those",
    "test_stub_with_any_wildcard_matches_any_value",
    "test_stub_without_arguments_is_default_fallback",
    "test_stub_to_return_null_on_untyped_method",
    "test_stub_to_return_typed_value_on_typed_method",
    "test_stub_applies_only_to_its_own_double",
    "test_stubs_do_not_leak_into_the_next_test",
    "test_double_records_calls_with_arguments",
    "test_to_return_seq_returns_values_in_order",
    "test_to_return_seq_repeats_final_value_on_exhaustion",
    "test_to_return_seq_composes_with_specificity_tiers",
    "test_to_fail_records_a_failure_at_call_time",
    "test_to_fail_zero_value_lets_execution_continue",
]


SCRIPT_ERROR_METHODS = [
    "test_script_error_aborts_the_test_body",
    "test_the_rest_of_the_suite_still_runs",
]


def test_native_aborted_test_is_reported_as_error(
    godot_bin, tmp_path, native_project_template
):
    """A script runtime error mid-test-body must not be reported as passed."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "script-error.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _manifest(
            project,
            "res://test/script_error_suite.gd",
            SCRIPT_ERROR_METHODS,
            "NativeScriptErrorSuite",
        ),
        result_path,
    )

    payload = json.loads(result_path.read_text(encoding="utf-8"))
    by_name = {entry["name"]: entry for entry in payload["tests"]}
    aborted = by_name["test_script_error_aborts_the_test_body"]
    assert aborted["status"] == "error", (aborted["status"], aborted["message"])
    assert "nonexistent_method_on_purpose" in aborted["message"], aborted[
        "message"
    ]
    # A suite with an errored test is not a passing run. Per-test "error"
    # status maps to the protocol's infrastructure exit code (2), matching
    # hook failures and missing-method errors.
    assert payload["status"] != "passed", payload["status"]
    assert result.returncode == 2, result.stdout + result.stderr
    # The rest of the suite is unaffected by the earlier abort.
    survivor = by_name["test_the_rest_of_the_suite_still_runs"]
    assert survivor["status"] == "passed", survivor["message"]


def test_native_stub_matching_and_recording(
    godot_bin, tmp_path, native_project_template
):
    """stub() chains follow the spec's matching precedence and record calls."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "stubbing.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _manifest(
            project,
            "res://test/stubbing_suite.gd",
            STUBBING_METHODS,
            "NativeStubbingSuite",
        ),
        result_path,
    )

    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert len(payload["tests"]) == len(STUBBING_METHODS), payload["tests"]
    assert result.returncode == 0, result.stdout + result.stderr
    assert payload["status"] == "passed"
    for entry in payload["tests"]:
        assert entry["status"] == "passed", (entry["name"], entry["message"])


CALL_ASSERTION_METHODS = [
    "test_assert_called_passes_after_a_call",
    "test_assert_not_called_passes_without_calls",
    "test_assert_call_count_matches_exact_number_of_calls",
    "test_assert_call_arguments_matches_recorded_arguments",
    "test_assert_call_arguments_checks_specific_call_index",
    "test_assertions_count_methods_independently",
    "test_assert_called_failure_diagnostic_names_method",
    "test_assert_not_called_failure_diagnostic_shows_count",
    "test_assert_call_count_failure_diagnostic_shows_expected_and_actual",
    "test_assert_call_arguments_failure_diagnostic_shows_both_argument_sets",
    "test_assertions_read_the_call_recorder_not_script_state",
    "test_assertion_on_a_null_target_fails_cleanly",
    "test_assert_call_arguments_wildcard_matches_any_value",
    "test_assert_call_arguments_wildcard_matches_in_any_position",
    "test_assert_call_arguments_wildcard_still_checks_other_arguments",
    "test_assert_call_arguments_wildcard_requires_same_arity",
    "test_assert_call_count_failure_lists_recorded_calls",
    "test_assert_not_called_failure_lists_recorded_calls",
    "test_assert_call_arguments_failure_shows_per_argument_diff",
    "test_assert_call_arguments_failure_diff_skips_wildcard_positions",
    "test_failure_call_list_is_bounded",
    "test_assert_call_order_passes_in_order",
    "test_assert_call_order_ignores_unlisted_methods",
    "test_assert_call_order_handles_repeated_calls",
    "test_assert_call_order_fails_when_order_is_reversed",
    "test_assert_call_order_fails_when_method_never_called",
    "test_assert_call_order_requires_a_double",
]


def test_native_call_assertions(godot_bin, tmp_path, native_project_template):
    """assert_called*/assert_call_* assertions read recorded double calls."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "call-assertions.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _manifest(
            project,
            "res://test/call_assertion_suite.gd",
            CALL_ASSERTION_METHODS,
            "NativeCallAssertionSuite",
        ),
        result_path,
    )

    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert len(payload["tests"]) == len(CALL_ASSERTION_METHODS), payload[
        "tests"
    ]
    assert result.returncode == 0, result.stdout + result.stderr
    assert payload["status"] == "passed"
    for entry in payload["tests"]:
        assert entry["status"] == "passed", (entry["name"], entry["message"])


VALIDATION_METHODS = [
    "test_stub_on_nonexistent_method_fails_the_test",
    "test_stub_on_a_partial_double_missing_method_fails_the_test",
    "test_stub_requires_a_double",
    "test_double_on_a_non_script_value_fails_the_test",
    "test_partial_double_on_a_non_script_value_fails_the_test",
]


def test_native_mock_fail_fast_validation(
    godot_bin, tmp_path, native_project_template
):
    """Invalid mocking usage fails the test immediately with diagnostics."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "validation.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _manifest(
            project,
            "res://test/validation_suite.gd",
            VALIDATION_METHODS,
            "NativeValidationSuite",
        ),
        result_path,
    )

    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert len(payload["tests"]) == len(VALIDATION_METHODS), payload["tests"]
    assert result.returncode == 0, result.stdout + result.stderr
    assert payload["status"] == "passed"
    for entry in payload["tests"]:
        assert entry["status"] == "passed", (entry["name"], entry["message"])


def test_native_double_and_partial_double_semantics(
    godot_bin, tmp_path, native_project_template
):
    """double()/partial_double() follow GUT semantics for unstubbed calls."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "mocking.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _manifest(
            project,
            "res://test/mocking_suite.gd",
            MOCKING_METHODS,
            "NativeMockingSuite",
        ),
        result_path,
    )

    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert len(payload["tests"]) == len(MOCKING_METHODS), payload["tests"]
    assert result.returncode == 0, result.stdout + result.stderr
    assert payload["status"] == "passed"
    for entry in payload["tests"]:
        assert entry["status"] == "passed", (entry["name"], entry["message"])


def _parameters_manifest(project, path, suite_name, tests):
    """Build a manifest whose tests carry preflight-resolved parameter metadata."""
    manifest = _manifest(project, path, [], suite_name)
    manifest["suites"][0]["tests"] = tests
    return manifest


def test_native_runner_expands_parameterized_cases(
    godot_bin, tmp_path, native_project_template
):
    """Each value set becomes a first-class case with its own result entry.

    Cases run in declaration order, each with its own lifecycle hooks, and
    a failing case fails only itself.
    """
    project = _prepare_project(native_project_template, tmp_path)
    manifest = _parameters_manifest(
        project,
        "res://test/parameterize_suite.gd",
        "ParameterizeSuite",
        [
            {
                "name": "test_ranked",
                "parameters": {
                    "names": ["value", "label"],
                    "values": [[1, "admin"], [2, "user"]],
                },
            },
            {"name": "test_plain"},
        ],
    )
    result_path = tmp_path / "result.json"

    process = _run_native_manifest(project, godot_bin, manifest, result_path)

    assert process.returncode == 1, process.stdout + process.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["status"] == "failed"
    names = [entry["name"] for entry in payload["tests"]]
    assert names == [
        "test_ranked[1-admin]",
        "test_ranked[2-user]",
        "test_plain",
    ]
    statuses = {entry["name"]: entry["status"] for entry in payload["tests"]}
    assert statuses["test_ranked[1-admin]"] == "passed"
    assert statuses["test_ranked[2-user]"] == "failed"
    assert statuses["test_plain"] == "passed"


def test_native_runner_parameterizes_async_methods_and_unstable_values(
    godot_bin, tmp_path, native_project_template
):
    """Async methods parameterize identically; unstable values use indexes."""
    project = _prepare_project(native_project_template, tmp_path)
    manifest = _parameters_manifest(
        project,
        "res://test/parameterize_suite.gd",
        "ParameterizeSuite",
        [
            {
                "name": "test_async_value",
                "parameters": {
                    "names": ["value", "label"],
                    "values": [[1, "a"], [2, "b"]],
                },
            },
            {
                "name": "test_payload",
                "parameters": {
                    "names": ["payload"],
                    "values": [[{"a": 1}], [{"b": 2}]],
                },
            },
        ],
    )
    result_path = tmp_path / "result.json"

    process = _run_native_manifest(project, godot_bin, manifest, result_path)

    assert process.returncode == 0, process.stdout + process.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    names = [entry["name"] for entry in payload["tests"]]
    assert names == [
        "test_async_value[1-a]",
        "test_async_value[2-b]",
        "test_payload[0]",
        "test_payload[1]",
    ]
    assert all(entry["status"] == "passed" for entry in payload["tests"])


def test_native_runner_expands_use_parameters_cases(
    godot_bin, tmp_path, native_project_template
):
    """use_parameters cases resolve the current value inside the test body."""
    project = _prepare_project(native_project_template, tmp_path)
    manifest = _parameters_manifest(
        project,
        "res://test/use_parameters_suite.gd",
        "UseParametersSuite",
        [
            {
                "name": "test_item",
                "parameters": {
                    "names": ["value"],
                    "values": [["alpha"], ["beta"]],
                },
            },
            {
                "name": "test_flag",
                "parameters": {
                    "names": ["value"],
                    "values": [["on"], ["off"]],
                },
            },
        ],
    )
    result_path = tmp_path / "result.json"

    process = _run_native_manifest(project, godot_bin, manifest, result_path)

    assert process.returncode == 1, process.stdout + process.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    names = [entry["name"] for entry in payload["tests"]]
    assert names == [
        "test_item[alpha]",
        "test_item[beta]",
        "test_flag[on]",
        "test_flag[off]",
    ]
    statuses = {entry["name"]: entry["status"] for entry in payload["tests"]}
    assert statuses["test_item[alpha]"] == "passed"
    assert statuses["test_item[beta]"] == "failed"
    assert statuses["test_flag[on]"] == "passed"
    assert statuses["test_flag[off]"] == "passed"


def test_native_runner_skips_parameterized_test_without_values(
    godot_bin, tmp_path, native_project_template
):
    """An empty values list marks the test skipped with an explicit reason."""
    project = _prepare_project(native_project_template, tmp_path)
    manifest = _parameters_manifest(
        project,
        "res://test/parameterize_suite.gd",
        "ParameterizeSuite",
        [
            {
                "name": "test_ranked",
                "parameters": {"names": ["value", "label"], "values": []},
            },
        ],
    )
    result_path = tmp_path / "result.json"

    process = _run_native_manifest(project, godot_bin, manifest, result_path)

    assert process.returncode == 0, process.stdout + process.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["status"] == "passed"
    assert len(payload["tests"]) == 1
    entry = payload["tests"][0]
    assert entry["name"] == "test_ranked"
    assert entry["status"] == "skipped"
    assert "No parameter values declared" in entry["message"]


def test_native_command_selects_single_parameterized_case(
    godot_bin, tmp_path, monkeypatch, native_project_template
):
    """``--test name[case]`` runs exactly the matching case end to end."""
    project = _prepare_project(native_project_template, tmp_path)
    monkeypatch.chdir(project)
    config = GdToolsConfig(
        godot=GodotConfig(binary=godot_bin),
        test=TestConfig(test_dirs=["test"]),
    )
    junit_path = tmp_path / "case-results.xml"

    result = run_native_test_command(
        config,
        suite="NativeParameterizeSuite",
        test_name="test_ranked[1-admin]",
        tags=[],
        junit_xml=str(junit_path),
        timeout=30,
    )

    assert (result.total, result.passed, result.failed) == (1, 1, 0)
    junit = junit_path.read_text(encoding="utf-8")
    assert "test_ranked[1-admin]" in junit
    assert "test_ranked[2-user]" not in junit
    assert "test_plain" not in junit


def test_native_command_covers_parameterized_cases(
    godot_bin, tmp_path, monkeypatch, native_project_template
):
    """Coverage data is produced for a run containing parameterized cases.

    Coverage is aggregated per source line across the whole run, so every
    case of a parameterized method contributes hits without per-case
    attribution plumbing. The suite deliberately includes failing cases.
    """
    project = _prepare_project(native_project_template, tmp_path)
    monkeypatch.chdir(project)
    config = GdToolsConfig(
        godot=GodotConfig(binary=godot_bin),
        test=TestConfig(test_dirs=["test"]),
    )

    result = run_native_test_command(
        config,
        suite="NativeParameterizeSuite",
        coverage=True,
        no_exit_code=True,
        timeout=30,
    )

    # test_ranked[2-user] fails by design.
    assert (result.total, result.passed, result.failed) == (7, 6, 1), result
    assert result.coverage_data_path is not None
    assert result.coverage_data_path.is_file()
    payload = json.loads(result.coverage_data_path.read_text(encoding="utf-8"))
    assert payload.get("files"), payload


def test_native_suite_skip_in_before_all_skips_every_test(
    godot_bin, tmp_path, native_project_template
):
    """skip_test() in before_all marks every suite test skipped with the reason.

    Per-test entries are still produced (including each expanded
    parameterized case), no test body or hook ever runs, and a skip
    consumes no retry.
    """
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "suite-skip-result.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        {
            "protocol_version": 4,
            "project_root": str(project),
            "runtime": "native",
            "suites": [
                {
                    "name": "NativeSuiteSkipSuite",
                    "path": "res://test/suite_skip_suite.gd",
                    "tests": [
                        {"name": "test_skipped_by_suite", "retries": 3},
                        {
                            "name": "test_async_case",
                            "retries": 3,
                            "parameters": {
                                "names": ["value"],
                                "values": [[1], [2]],
                            },
                        },
                    ],
                }
            ],
            "coverage": {"enabled": False},
        },
        result_path,
    )

    payload = json.loads(result_path.read_text(encoding="utf-8"))
    entries = payload["tests"]
    by_name = {test["name"]: test for test in entries}

    assert result.returncode == 0, result.stdout + result.stderr
    assert by_name["test_skipped_by_suite"]["status"] == "skipped"
    assert by_name["test_async_case[1]"]["status"] == "skipped"
    assert by_name["test_async_case[2]"]["status"] == "skipped"
    for entry in entries:
        assert entry["message"] == "suite environment unavailable"
        # A suite-level skip is terminal and never consumes a retry.
        assert entry["attempts"] == 1
    # Test bodies and hooks must never have run.
    assert not (project / "suite_skip_hook_ran.txt").exists()


@pytest.mark.e2e_smoke
def test_native_parallel_run_matches_sequential_outcomes(
    godot_bin, tmp_path, monkeypatch, native_project_template
):
    """A parallel CLI run produces the same outcomes as the sequential run.

    Exit status, the discovery-ordered JUnit test list, and the merged
    coverage report must be structurally identical across both modes on
    the same fixture project.
    """
    project = _prepare_project(native_project_template, tmp_path)
    shutil.rmtree(project / "test")
    (project / "test").mkdir()
    suite_names = [
        "ParallelAlphaSuite",
        "ParallelBetaSuite",
        "ParallelGammaSuite",
    ]
    for index, suite_name in enumerate(suite_names):
        (project / "test" / f"parallel_{index}_suite.gd").write_text(
            "extends GdToolsTest\n\n\n"
            "func test_always_passes() -> void:\n"
            "    assert_true(true)\n",
            encoding="utf-8",
        )
    monkeypatch.chdir(project)
    config = GdToolsConfig(
        godot=GodotConfig(binary=godot_bin),
        test=TestConfig(test_dirs=["test"]),
    )

    def _run(parallel):
        return run_native_test_command(
            config,
            coverage=True,
            junit_xml=str(tmp_path / f"junit-{parallel}.xml"),
            timeout=30,
            parallel=parallel,
        )

    sequential = _run(None)
    sequential_junit = ET.parse(tmp_path / "junit-None.xml")
    sequential_cases = [
        (case.get("classname"), case.get("name"))
        for case in sequential_junit.getroot().iter("testcase")
    ]
    sequential_coverage = json.loads(
        sequential.coverage_data_path.read_text(encoding="utf-8")
    )
    sequential_coverage.pop("generated_at")

    parallel = _run(2)
    parallel_junit = ET.parse(tmp_path / "junit-2.xml")
    parallel_cases = [
        (case.get("classname"), case.get("name"))
        for case in parallel_junit.getroot().iter("testcase")
    ]
    parallel_coverage = json.loads(
        parallel.coverage_data_path.read_text(encoding="utf-8")
    )
    parallel_coverage.pop("generated_at")

    assert parallel.total == sequential.total
    assert parallel.failed == sequential.failed
    assert parallel_cases == sequential_cases
    assert parallel_cases, "expected JUnit test cases in both runs"
    assert parallel_coverage == sequential_coverage


def test_parallel_retry_flaky_metadata_survives_merge(
    godot_bin, tmp_path, monkeypatch, native_project_template
):
    """Flaky tests from parallel workers keep retry metadata after the merge.

    Each worker suite recovers on its second attempt; the merged run must
    carry attempts and the first-attempt failure message for both, so the
    terminal panel can list every flaky test regardless of which worker
    ran it.
    """
    project = _prepare_project(native_project_template, tmp_path)
    shutil.rmtree(project / "test")
    (project / "test").mkdir()
    for index in range(2):
        # Marker-file pattern (per-suite name): attempt 1 fails after
        # writing the marker, attempt 2 sees it and passes.
        (project / "test" / f"flaky_{index}_suite.gd").write_text(
            "extends GdToolsTest\n"
            "\n\n"
            f'const MARKER := "res://.retry_attempted_{index}"\n'
            "\n\n"
            "func test_flaky() -> void:\n"
            "    if FileAccess.file_exists(MARKER):\n"
            "        DirAccess.remove_absolute(MARKER)\n"
            "        assert_true(true)\n"
            "    else:\n"
            "        var marker := FileAccess.open(MARKER, FileAccess.WRITE)\n"
            '        marker.store_line("attempted")\n'
            "        marker.close()\n"
            f'        assert_true(false, "first attempt fails {index}")\n',
            encoding="utf-8",
        )
    monkeypatch.chdir(project)
    config = GdToolsConfig(
        godot=GodotConfig(binary=godot_bin),
        test=TestConfig(test_dirs=["test"], retries=1),
    )

    result = run_native_test_command(
        config,
        timeout=60,
        parallel=2,
        no_exit_code=True,
    )

    flaky = [
        (detail.suite, detail.attempts, detail.first_failure_message)
        for detail in result.test_details
    ]
    assert result.failed == 0
    assert ("flaky_0_suite", 2, "first attempt fails 0") in flaky
    assert ("flaky_1_suite", 2, "first attempt fails 1") in flaky


SIGNAL_PASSING_METHODS = [
    "test_watch_node_target_and_assert_emitted",
    "test_watch_refcounted_target_and_assert_emitted",
    "test_not_emitted_passes_without_emission",
    "test_emit_count_passes_on_exact_count",
    "test_with_args_passes_on_any_matching_emission",
    "test_with_args_any_wildcard_matches",
    "test_emit_wait_passes_after_emission",
]


SIGNAL_FAILING_METHODS = [
    "test_emitted_fails_without_emission",
    "test_not_emitted_fails_when_emitted",
    "test_emit_count_fails_on_wrong_count",
    "test_with_args_fails_when_no_emission_matches",
    "test_emit_wait_fails_on_timeout",
]


def _signal_assertion_manifest(
    project,
    names,
    suite_name="NativeSignalAssertionSuite",
    suite_path="res://test/signal_assertion_suite.gd",
):
    """Build a native manifest over a signal assertion fixture suite."""
    return {
        "protocol_version": 4,
        "project_root": str(project),
        "runtime": "native",
        "suites": [
            {
                "name": suite_name,
                "path": suite_path,
                "tests": [{"name": name} for name in names],
            }
        ],
        "coverage": {"enabled": False},
    }


def test_native_signal_watch_captures_emissions(
    godot_bin, tmp_path, native_project_template
):
    """watch_signals captures emissions for node and refcounted targets."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "signal-passing.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _signal_assertion_manifest(project, SIGNAL_PASSING_METHODS),
        result_path,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert len(payload["tests"]) == len(SIGNAL_PASSING_METHODS)
    for entry in payload["tests"]:
        assert entry["status"] == "passed", (entry["name"], entry["message"])


def test_native_signal_assertions_fail_with_capture_detail(
    godot_bin, tmp_path, native_project_template
):
    """A violated signal assertion records one failure naming the signal."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "signal-failing.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _signal_assertion_manifest(project, SIGNAL_FAILING_METHODS),
        result_path,
    )

    assert result.returncode == 1, result.stdout + result.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    signal_names = {
        "test_emitted_fails_without_emission": "probe_signal",
        "test_not_emitted_fails_when_emitted": "probe_signal",
        "test_emit_count_fails_on_wrong_count": "probe_signal",
        "test_with_args_fails_when_no_emission_matches": "ping",
        "test_emit_wait_fails_on_timeout": "probe_signal",
    }
    for name, signal_name in signal_names.items():
        failure = _single_failure(payload, name)
        assert failure["assertion"].startswith("assert_signal_"), failure
        assert signal_name in failure["message"], failure


def test_native_signal_assertions_guide_unwatched_target(
    godot_bin, tmp_path, native_project_template
):
    """An assertion on an unwatched object fails with actionable guidance."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "signal-unwatched.json"
    unwatched = [
        "test_unwatched_target_fails_with_guidance",
        "test_unwatched_not_emitted_fails_with_guidance",
    ]
    result = _run_native_manifest(
        project,
        godot_bin,
        _signal_assertion_manifest(project, unwatched),
        result_path,
    )

    assert result.returncode == 1, result.stdout + result.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    for name in unwatched:
        failure = _single_failure(payload, name)
        assert "watch_signals" in failure["message"], failure


def test_native_signal_watch_is_per_test(
    godot_bin, tmp_path, native_project_template
):
    """Recordings from an emitting test never leak into a later test."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "signal-isolation.json"
    isolation = [
        "test_watch_node_target_and_assert_emitted",
        "test_capture_resets_between_tests",
    ]
    result = _run_native_manifest(
        project,
        godot_bin,
        _signal_assertion_manifest(project, isolation),
        result_path,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert all(
        entry["status"] == "passed" for entry in payload["tests"]
    ), payload["tests"]


def test_native_signal_assertion_detail_per_assertion(
    godot_bin, tmp_path, native_project_template
):
    """Each signal assertion records its own assertion name and detail."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "signal-detail.json"
    expectations = {
        "test_emit_count_fails_on_wrong_count": (
            "assert_signal_emit_count",
            "2 time(s)",
        ),
        "test_with_args_fails_when_no_emission_matches": (
            "assert_signal_emitted_with_args",
            "captured",
        ),
        "test_emit_wait_fails_on_timeout": (
            "assert_signal_emitted_after",
            "timed out",
        ),
    }
    result = _run_native_manifest(
        project,
        godot_bin,
        _signal_assertion_manifest(project, list(expectations)),
        result_path,
    )

    assert result.returncode == 1, result.stdout + result.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    for name, (assertion_name, detail) in expectations.items():
        failure = _single_failure(payload, name)
        assert failure["assertion"] == assertion_name, failure
        assert detail in failure["message"], failure


SIGNAL_EDGE_METHODS = [
    "test_watch_double_target_and_assert_emitted",
    "test_freed_watch_target_is_safe_at_teardown",
    "test_multiple_watch_targets_in_one_test",
]


def test_native_signal_edge_cases_doubles_freed_and_multi_watch(
    godot_bin, tmp_path, native_project_template
):
    """Doubles are watchable, freed targets tear down safely, multi-watch works."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "signal-edge.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _signal_assertion_manifest(project, SIGNAL_EDGE_METHODS),
        result_path,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert len(payload["tests"]) == len(SIGNAL_EDGE_METHODS)
    for entry in payload["tests"]:
        assert entry["status"] == "passed", (entry["name"], entry["message"])


HOOK_SCOPE_METHODS = [
    "test_hook_watched_signal_emission_is_captured",
    "test_hook_watch_covers_whole_test_body",
    "test_hook_watch_isolated_between_tests",
]


def test_native_signal_watch_in_before_each_is_captured(
    godot_bin, tmp_path, native_project_template
):
    """A watch opened in before_each captures hook emissions for the test."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "signal-hook-scope.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _signal_assertion_manifest(
            project,
            HOOK_SCOPE_METHODS,
            suite_name="NativeSignalHookScopeSuite",
            suite_path="res://test/signal_hook_scope_suite.gd",
        ),
        result_path,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert len(payload["tests"]) == len(HOOK_SCOPE_METHODS)
    for entry in payload["tests"]:
        assert entry["status"] == "passed", (entry["name"], entry["message"])


PARAMETERIZED_WAIT_METHODS = [
    "test_wait_for_signal_zero_arg_resolves",
    "test_wait_for_signal_one_arg_resolves",
    "test_wait_for_signal_multi_arg_resolves",
    "test_assert_signal_emitted_after_one_arg_resolves",
    "test_wait_for_signal_timeout_disconnects",
]


def test_native_wait_for_signal_supports_parameterized_signals(
    godot_bin, tmp_path, native_project_template
):
    """wait_for_signal resolves for 0/1/multi-arg signals and cleans up (FR-1)."""
    project = _prepare_project(native_project_template, tmp_path)
    suite_path = project / "test" / "parameterized_wait_suite.gd"
    suite_path.write_text(
        dedent("""\
            extends GdToolsTest

            signal hit0
            signal hit1(amount: int)
            signal hit2(amount: int, label: String)

            func _emit_hit0() -> void:
                await get_tree().create_timer(0.05).timeout
                hit0.emit()

            func _emit_hit1() -> void:
                await get_tree().create_timer(0.05).timeout
                hit1.emit(42)

            func _emit_hit2() -> void:
                await get_tree().create_timer(0.05).timeout
                hit2.emit(42, "started")

            func test_wait_for_signal_zero_arg_resolves() -> void:
                _emit_hit0()
                assert_true(await wait_for_signal(hit0, 1.0))

            func test_wait_for_signal_one_arg_resolves() -> void:
                _emit_hit1()
                assert_true(await wait_for_signal(hit1, 1.0))

            func test_wait_for_signal_multi_arg_resolves() -> void:
                _emit_hit2()
                assert_true(await wait_for_signal(hit2, 1.0))

            func test_assert_signal_emitted_after_one_arg_resolves() -> void:
                _emit_hit1()
                await assert_signal_emitted_after(hit1, 1.0)

            func test_wait_for_signal_timeout_disconnects() -> void:
                var received: bool = await wait_for_signal(hit1, 0.1)
                assert_false(received)
                assert_true(get_signal_connection_list("hit1").is_empty())
            """),
        encoding="utf-8",
    )
    result_path = tmp_path / "parameterized-wait.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _manifest(
            project,
            "res://test/parameterized_wait_suite.gd",
            PARAMETERIZED_WAIT_METHODS,
            "NativeParameterizedWaitSuite",
        ),
        result_path,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert len(payload["tests"]) == len(PARAMETERIZED_WAIT_METHODS)
    for entry in payload["tests"]:
        assert entry["status"] == "passed", (entry["name"], entry["message"])


STRICT_ARGS_METHODS = [
    "test_empty_pattern_rejects_call_with_arguments",
    "test_empty_pattern_matches_zero_arg_call",
    "test_any_pattern_matches_one_arg_call",
    "test_default_stub_fallback_matches_call_with_arguments",
    "test_signal_empty_pattern_rejects_emission_with_args",
    "test_signal_empty_pattern_matches_zero_arg_emission",
    "test_signal_any_pattern_matches_emission_with_args",
    "test_unwatched_target_fails_cleanly",
]


def test_native_empty_argument_pattern_is_strict(
    godot_bin, tmp_path, native_project_template
):
    """An explicit [] pattern matches only zero-arg calls/emissions (FR-2/FR-4).

    The stub() default stays a fallback for calls with arguments, and an
    assertion on an unwatched target records a clean guidance failure
    instead of crashing the suite with a script error.
    """
    project = _prepare_project(native_project_template, tmp_path)
    (project / "scripts" / "strict_args_subject.gd").write_text(
        dedent("""\
            extends RefCounted

            func ping() -> int:
                return 1

            func greet(name):
                return name
            """),
        encoding="utf-8",
    )
    suite_path = project / "test" / "strict_args_suite.gd"
    suite_path.write_text(
        dedent("""\
            extends GdToolsTest

            const SUBJECT := preload("res://scripts/strict_args_subject.gd")

            class Emitter:
                signal ping(value)
                signal pong

            func _emitter() -> Emitter:
                return Emitter.new()

            func test_empty_pattern_rejects_call_with_arguments() -> void:
                var d = double(SUBJECT)
                d.greet("world")
                assert_call_arguments(d, "greet", [])
                var failures := get_failures()
                clear_failures()
                assert_eq(
                    failures.size(),
                    1,
                    "empty pattern must reject a 1-arg call: " + str(failures)
                )
                if failures.size() == 1:
                    var message := str(failures[0]["message"])
                    assert_true("greet" in message, "names method: " + message)
                    assert_true("[]" in message, "shows expected: " + message)
                    assert_true(
                        '["world"]' in message, "shows actual: " + message
                    )

            func test_empty_pattern_matches_zero_arg_call() -> void:
                var d = double(SUBJECT)
                d.ping()
                assert_call_arguments(d, "ping", [])
                assert_eq(
                    get_failures().size(),
                    0,
                    "empty pattern matches a 0-arg call: " + str(get_failures())
                )
                clear_failures()

            func test_any_pattern_matches_one_arg_call() -> void:
                var d = double(SUBJECT)
                d.greet("world")
                assert_call_arguments(d, "greet", ["any"])
                assert_eq(get_failures().size(), 0, str(get_failures()))
                clear_failures()

            func test_default_stub_fallback_matches_call_with_arguments() -> void:
                var d = double(SUBJECT)
                stub(d, "greet").to_return("stubbed")
                assert_eq(d.greet("world"), "stubbed")

            func test_signal_empty_pattern_rejects_emission_with_args() -> void:
                var emitter := _emitter()
                watch_signals(emitter)
                emitter.ping.emit(7)
                assert_signal_emitted_with_args(emitter, "ping", [])
                var failures := get_failures()
                clear_failures()
                assert_eq(
                    failures.size(),
                    1,
                    "empty pattern must reject a 1-arg emission: " + str(failures)
                )

            func test_signal_empty_pattern_matches_zero_arg_emission() -> void:
                var emitter := _emitter()
                watch_signals(emitter)
                emitter.pong.emit()
                assert_signal_emitted_with_args(emitter, "pong", [])
                assert_eq(get_failures().size(), 0, str(get_failures()))
                clear_failures()

            func test_signal_any_pattern_matches_emission_with_args() -> void:
                var emitter := _emitter()
                watch_signals(emitter)
                emitter.ping.emit(7)
                assert_signal_emitted_with_args(emitter, "ping", ["any"])
                assert_eq(get_failures().size(), 0, str(get_failures()))
                clear_failures()

            func test_unwatched_target_fails_cleanly() -> void:
                assert_signal_emitted(_emitter(), "ping")
            """),
        encoding="utf-8",
    )
    result_path = tmp_path / "strict-args.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _manifest(
            project,
            "res://test/strict_args_suite.gd",
            STRICT_ARGS_METHODS,
            "NativeStrictArgsSuite",
        ),
        result_path,
    )

    # Exactly one intentional failure: exit 1, never an engine/script error.
    assert result.returncode == 1, result.stdout + result.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["engine_errors"] == [], payload["engine_errors"]
    assert len(payload["tests"]) == len(STRICT_ARGS_METHODS)
    for entry in payload["tests"]:
        if entry["name"] == "test_unwatched_target_fails_cleanly":
            assert entry["status"] == "failed", (entry["name"], entry["status"])
        else:
            assert entry["status"] == "passed", (
                entry["name"],
                entry["message"],
            )
    failure = _single_failure(payload, "test_unwatched_target_fails_cleanly")
    assert failure["assertion"] == "assert_signal_emitted", failure
    message = failure["message"]
    assert "assert_signal_emitted()" in message, message
    assert "not watched" in message, message
    assert "watch_signals(" in message, message


ORPHAN_AUTOFREE_PASSING_METHODS = [
    "test_auto_free_returns_target_and_defers_free",
    "test_autofree_alias_returns_target",
    "test_auto_free_out_of_tree_subtree_passes_orphan_assertion",
    "test_add_child_auto_free_adds_child_and_returns_it",
    "test_add_child_autofree_alias",
    "test_add_child_auto_free_with_legible_unique_name",
    # Order matters: the LIFO register test must run immediately before the
    # test that reads the recorded free order back from disk.
    "test_auto_free_cleanup_is_lifo",
    "test_auto_free_cleanup_lifo_order_is_reverse_registration",
    "test_auto_free_refcounted_target_is_returned_and_skipped",
    "test_auto_free_non_node_object_is_returned",
    "test_auto_free_already_freed_target_is_ignored",
    "test_auto_free_passed_already_freed_target_is_ignored",
    "test_auto_free_queued_target_is_ignored",
    "test_auto_free_null_is_ignored",
    "test_get_orphan_node_count_tracks_untracked_nodes",
]

EXPECT_PUSH_ERROR_PASSING_METHODS = [
    "test_expect_push_error_matches_substring",
    "test_expect_push_error_empty_pattern_matches_any",
    "test_expect_push_error_is_count_aware",
    "test_get_captured_push_errors_returns_every_error_in_order",
    "test_expect_push_error_matches_earliest_matching_expectation",
]


def test_native_auto_free_helpers_pass_and_teardown_releases_orphans(
    godot_bin, tmp_path, native_project_template
):
    """auto_free/autofree/add_child_auto_free pass and teardown frees (FR-1/FR-2)."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "orphan-autofree.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _manifest(
            project,
            "res://test/orphan_autofree_suite.gd",
            ORPHAN_AUTOFREE_PASSING_METHODS,
            "NativeOrphanAutofreeSuite",
        ),
        result_path,
        log_path=tmp_path / "orphan-autofree.log",
    )

    # The pending out-of-tree subtree and in-tree children are only freed by
    # runner teardown, after the last test body finishes. A zero orphan
    # delta on every test therefore proves teardown released them all.
    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["status"] == "passed", payload["status"]
    assert payload["engine_errors"] == [], payload["engine_errors"]
    assert len(payload["tests"]) == len(ORPHAN_AUTOFREE_PASSING_METHODS)
    for entry in payload["tests"]:
        assert entry["status"] == "passed", (entry["name"], entry["message"])
        assert "orphan_nodes_leaked" not in entry["diagnostics"], entry


def test_native_assert_no_new_orphans_fails_on_untracked_leak(
    godot_bin, tmp_path, native_project_template
):
    """An untracked orphan fails assert_no_new_orphans with its shape (FR-2)."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "orphan-assert.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _manifest(
            project,
            "res://test/orphan_leak_suite.gd",
            ["test_assert_no_new_orphans_fails_on_untracked_leak"],
            "NativeOrphanLeakSuite",
        ),
        result_path,
        log_path=tmp_path / "orphan-assert.log",
    )

    assert result.returncode == 1, result.stdout + result.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["status"] == "failed", payload["status"]
    assert payload["engine_errors"] == [], payload["engine_errors"]
    failure = _single_failure(
        payload, "test_assert_no_new_orphans_fails_on_untracked_leak"
    )
    assert failure["assertion"] == "assert_no_new_orphans", failure
    assert failure["actual"] == "1", failure
    assert failure["expected"] == "0", failure
    assert "untracked leak must be reported" in failure["message"], failure
    assert "1 new orphan node(s) leaked" in failure["message"], failure
    # The explicit assertion reports at the fixture call site, unlike the
    # runner-synthesized strict-orphan failure (runner source, line 0).
    assert "orphan_leak_suite.gd" in failure["source"], failure
    assert failure["line"] > 0, failure
    # The fixture frees the node after asserting, so the runner-level
    # per-test delta stays zero and no leak diagnostic is synthesized.
    entry = payload["tests"][0]
    assert "orphan_nodes_leaked" not in entry["diagnostics"], entry


def test_native_orphan_leak_warns_by_default_and_fails_when_strict(
    godot_bin, tmp_path, native_project_template
):
    """A silent leak warns by default and fails the test under strict (FR-3)."""
    project = _prepare_project(native_project_template, tmp_path)
    manifest = _manifest(
        project,
        "res://test/orphan_leak_suite.gd",
        ["test_leaks_orphan_node"],
        "NativeOrphanLeakSuite",
    )

    default_path = tmp_path / "orphan-leak-default.json"
    default_result = _run_native_manifest(
        project,
        godot_bin,
        manifest,
        default_path,
        log_path=tmp_path / "orphan-leak-default.log",
    )
    assert default_result.returncode == 0, (
        default_result.stdout + default_result.stderr
    )
    payload = json.loads(default_path.read_text(encoding="utf-8"))
    assert payload["status"] == "passed", payload["status"]
    entry = payload["tests"][0]
    assert entry["status"] == "passed", (entry["name"], entry["message"])
    assert entry["diagnostics"].get("orphan_nodes_leaked") == 1, entry
    assert entry["diagnostics"].get("failures") == [], entry
    assert any(
        "leaked 1 orphan node(s)" in warning
        for warning in payload["engine_warnings"]
    ), payload["engine_warnings"]

    strict_path = tmp_path / "orphan-leak-strict.json"
    strict_result = _run_native_manifest(
        project,
        godot_bin,
        manifest,
        strict_path,
        log_path=tmp_path / "orphan-leak-strict.log",
        extra_env={"GD_TOOLS_STRICT_ORPHANS": "1"},
    )
    assert strict_result.returncode == 1, (
        strict_result.stdout + strict_result.stderr
    )
    payload = json.loads(strict_path.read_text(encoding="utf-8"))
    assert payload["status"] == "failed", payload["status"]
    assert payload["engine_errors"] == [], payload["engine_errors"]
    entry = payload["tests"][0]
    assert entry["status"] == "failed", (entry["name"], entry["message"])
    assert entry["diagnostics"].get("orphan_nodes_leaked") == 1, entry
    failure = _single_failure(payload, "test_leaks_orphan_node")
    assert failure["assertion"] == "assert_no_new_orphans", failure
    assert failure["actual"] == "1", failure
    assert failure["expected"] == "0", failure
    assert "leaked 1 orphan node(s)" in failure["message"], failure


def test_native_strict_orphans_command_fails_leaking_suite(
    godot_bin, tmp_path, monkeypatch, native_project_template
):
    """run_native_test_command(strict_orphans=True) fails a leaking test (FR-5)."""
    project = _prepare_project(native_project_template, tmp_path)
    monkeypatch.chdir(project)
    config = GdToolsConfig(
        godot=GodotConfig(binary=godot_bin),
        test=TestConfig(test_dirs=["test"]),
    )

    default_result = run_native_test_command(
        config,
        suite="NativeOrphanLeakSuite",
        test_name="test_leaks_orphan_node",
        timeout=60,
        no_exit_code=True,
    )
    assert (
        default_result.total,
        default_result.passed,
        default_result.failed,
    ) == (
        1,
        1,
        0,
    ), default_result.test_details

    strict_result = run_native_test_command(
        config,
        suite="NativeOrphanLeakSuite",
        test_name="test_leaks_orphan_node",
        strict_orphans=True,
        timeout=60,
        no_exit_code=True,
    )
    assert (
        strict_result.total,
        strict_result.passed,
        strict_result.failed,
    ) == (
        1,
        0,
        1,
    ), strict_result.test_details
    detail = strict_result.test_details[0]
    assert detail.status == "fail", detail
    assert "leaked 1 orphan node(s)" in (detail.message or ""), detail
    assert detail.diagnostics.get("orphan_nodes_leaked") == 1, detail


def test_native_expect_push_error_matches_and_demotes_expected_errors(
    godot_bin, tmp_path, native_project_template
):
    """Matched push_errors exit cleanly with no engine errors (FR-4)."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "expect-push-error.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _manifest(
            project,
            "res://test/expect_push_error_suite.gd",
            EXPECT_PUSH_ERROR_PASSING_METHODS,
            "NativeExpectPushErrorSuite",
        ),
        result_path,
        log_path=tmp_path / "expect-push-error.log",
    )

    # Demotion is only non-vacuous with log capture on: every method emits
    # real push_error()s, yet the payload must report zero engine errors.
    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["status"] == "passed", payload["status"]
    assert payload["engine_errors"] == [], payload["engine_errors"]
    assert len(payload["tests"]) == len(EXPECT_PUSH_ERROR_PASSING_METHODS)
    for entry in payload["tests"]:
        assert entry["status"] == "passed", (entry["name"], entry["message"])


def test_native_unmet_expect_push_error_fails(
    godot_bin, tmp_path, native_project_template
):
    """Queued expectations that never occur fail their test (FR-4)."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "expect-push-error-unmet.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _manifest(
            project,
            "res://test/expect_push_error_failures_suite.gd",
            [
                "test_unmet_expectation_fails",
                "test_partially_met_expectations_fail",
            ],
            "NativeExpectPushErrorFailuresSuite",
        ),
        result_path,
        log_path=tmp_path / "expect-push-error-unmet.log",
    )

    assert result.returncode == 1, result.stdout + result.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["status"] == "failed", payload["status"]
    assert payload["engine_errors"] == [], payload["engine_errors"]

    unmet = _single_failure(payload, "test_unmet_expectation_fails")
    assert unmet["assertion"] == "expect_push_error", unmet
    assert "never emitted" in unmet["actual"], unmet
    assert "never occurred" in unmet["message"], unmet

    partial = _single_failure(payload, "test_partially_met_expectations_fail")
    assert partial["assertion"] == "expect_push_error", partial
    assert (
        "Expected 1 push_error(s) that never occurred" in partial["message"]
    ), partial


def test_native_unexpected_push_error_still_escalates_run(
    godot_bin, tmp_path, native_project_template
):
    """Unmatched push_errors still escalate the run to error (FR-4)."""
    project = _prepare_project(native_project_template, tmp_path)

    unexpected_path = tmp_path / "push-error-unexpected.json"
    unexpected_result = _run_native_manifest(
        project,
        godot_bin,
        _manifest(
            project,
            "res://test/expect_push_error_failures_suite.gd",
            ["test_unexpected_push_error_escalates_run"],
            "NativeExpectPushErrorFailuresSuite",
        ),
        unexpected_path,
        log_path=tmp_path / "push-error-unexpected.log",
    )
    assert unexpected_result.returncode == 2, (
        unexpected_result.stdout + unexpected_result.stderr
    )
    payload = json.loads(unexpected_path.read_text(encoding="utf-8"))
    assert payload["status"] == "error", payload["status"]
    assert payload["engine_errors"] == ["unexpected boom"], payload[
        "engine_errors"
    ]
    assert any(
        entry["name"] == "<engine>" and entry["status"] == "error"
        for entry in payload["tests"]
    ), payload["tests"]

    # Count-aware demotion: one of the two identical errors is matched, the
    # extra one remains and escalates on its own.
    extra_path = tmp_path / "push-error-extra.json"
    extra_result = _run_native_manifest(
        project,
        godot_bin,
        _manifest(
            project,
            "res://test/expect_push_error_failures_suite.gd",
            ["test_extra_error_beyond_expectation_escalates_run"],
            "NativeExpectPushErrorFailuresSuite",
        ),
        extra_path,
        log_path=tmp_path / "push-error-extra.log",
    )
    assert extra_result.returncode == 2, (
        extra_result.stdout + extra_result.stderr
    )
    payload = json.loads(extra_path.read_text(encoding="utf-8"))
    assert payload["status"] == "error", payload["status"]
    assert payload["engine_errors"] == ["dup"], payload["engine_errors"]


def test_native_script_error_is_not_swallowed_by_expect_push_error(
    godot_bin, tmp_path, native_project_template
):
    """A script error under a pending expectation still errors the run (FR-4)."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "push-error-script.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _manifest(
            project,
            "res://test/expect_push_error_failures_suite.gd",
            ["test_script_error_is_not_swallowed_by_expectation"],
            "NativeExpectPushErrorFailuresSuite",
        ),
        result_path,
        log_path=tmp_path / "push-error-script.log",
    )

    assert result.returncode == 2, result.stdout + result.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["status"] == "error", payload["status"]
    entry = payload["tests"][0]
    assert entry["status"] == "error", (entry["name"], entry["message"])
    assert any(
        "no_such_method_exists" in error for error in payload["engine_errors"]
    ), payload["engine_errors"]


# --- Phase 1: Godot-type assertions (FR-1, NFR-1, NFR-2, AC-1) -------------

GODOT_TYPE_PASSING_METHODS = [
    "test_almost_eq_vector2_passes",
    "test_almost_eq_vector3_passes",
    "test_almost_eq_vector4_passes",
    "test_almost_eq_color_passes",
    "test_almost_eq_quaternion_passes",
    "test_almost_eq_basis_passes",
    "test_almost_eq_transform2d_passes",
    "test_almost_eq_transform3d_passes",
    "test_almost_eq_rect2_passes",
    "test_almost_eq_aabb_passes",
    "test_almost_eq_plane_passes",
    "test_almost_eq_numeric_still_passes",
    "test_almost_eq_mixed_numeric_passes",
    "test_almost_ne_mixed_numeric_passes",
    "test_almost_ne_math_types_pass",
    "test_is_instance_of_accepts_script",
    "test_is_instance_of_accepts_class_name",
    "test_is_instance_of_accepts_subclass_script",
    "test_is_instance_of_accepts_base_class_name",
    "test_typeof_passes",
    "test_not_in_passes_when_absent",
    "test_does_not_have_passes_when_absent",
    "test_not_has_method_passes_when_absent",
    "test_has_signal_passes_when_present",
    "test_empty_passes_when_empty",
    "test_not_empty_passes_when_populated",
    "test_freed_passes_for_null_and_freed_instance",
    "test_string_contains_passes",
    "test_match_passes",
    "test_packed_vector4_membership_passes",
]

GODOT_TYPE_FAILING_METHODS = [
    "test_almost_eq_vector2_fails_outside_delta",
    "test_almost_eq_vector3_fails_outside_delta",
    "test_almost_eq_vector4_fails_outside_delta",
    "test_almost_eq_color_fails_outside_delta",
    "test_almost_eq_quaternion_fails_outside_delta",
    "test_almost_eq_basis_fails_outside_delta",
    "test_almost_eq_transform2d_fails_outside_delta",
    "test_almost_eq_transform3d_fails_outside_delta",
    "test_almost_eq_rect2_fails_outside_delta",
    "test_almost_eq_aabb_fails_outside_delta",
    "test_almost_eq_plane_fails_outside_delta",
    "test_almost_ne_fails_when_values_match",
    "test_almost_ne_fails_numeric_when_values_match",
    "test_is_instance_of_fails_wrong_script",
    "test_is_instance_of_fails_wrong_class_name",
    "test_typeof_fails_wrong_type",
    "test_not_in_fails_when_present",
    "test_does_not_have_fails_when_present",
    "test_not_has_method_fails_when_present",
    "test_has_signal_fails_when_absent",
    "test_empty_fails_when_populated",
    "test_not_empty_fails_when_empty",
    "test_freed_fails_for_live_object",
    "test_string_contains_fails_when_absent",
    "test_match_fails_when_no_match",
    "test_eq_formats_string_failure",
    "test_eq_formats_float_failure",
    "test_eq_formats_node_failure",
    "test_eq_formats_object_failure",
    "test_typeof_formats_freed_failure",
]

FREED_SAFETY_METHODS = [
    "test_has_method_on_freed_node",
    "test_has_signal_on_null",
    "test_is_instance_of_on_freed_node",
    "test_not_has_method_on_freed_node",
    "test_property_is_on_freed_node",
    "test_empty_on_null",
    "test_is_on_freed_node",
]

FREED_ARGUMENT_METHODS = [
    "test_stub_on_freed_node",
    "test_spy_on_freed_node",
    "test_assert_called_on_freed_node",
    "test_watch_signals_on_freed_node",
    "test_assert_has_on_freed_node",
    "test_assert_not_in_on_freed_node",
    "test_assert_string_contains_on_freed_node",
    "test_assert_match_on_freed_node",
    "test_assert_gt_on_freed_node",
]


def test_native_godot_type_assertions_pass_on_satisfying_input(
    godot_bin, tmp_path, native_project_template
):
    """Every new Godot-type assertion passes when its contract holds (AC-1)."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "godot-types-passing.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _manifest(
            project,
            "res://test/godot_type_assertions_suite.gd",
            GODOT_TYPE_PASSING_METHODS,
            "NativeGodotTypeAssertionsSuite",
        ),
        result_path,
        log_path=tmp_path / "godot-types-passing.log",
    )

    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert len(payload["tests"]) == len(GODOT_TYPE_PASSING_METHODS), payload
    assert result.returncode == 0, result.stdout + result.stderr
    assert payload["status"] == "passed"
    assert payload["engine_errors"] == [], payload["engine_errors"]
    for entry in payload["tests"]:
        assert entry["status"] == "passed", (entry["name"], entry["message"])


def test_native_godot_type_assertions_report_formatted_failures(
    godot_bin, tmp_path, native_project_template
):
    """New assertions record clean, type-aware failures (FR-1, R5, R6, AC-1)."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "godot-types-failures.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _manifest(
            project,
            "res://test/godot_type_assertion_failures_suite.gd",
            GODOT_TYPE_FAILING_METHODS,
            "NativeGodotTypeAssertionFailuresSuite",
        ),
        result_path,
        log_path=tmp_path / "godot-types-failures.log",
    )

    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert len(payload["tests"]) == len(GODOT_TYPE_FAILING_METHODS), payload
    assert result.returncode == 1, result.stdout + result.stderr
    assert payload["status"] == "failed"
    assert payload["engine_errors"] == [], payload["engine_errors"]

    for name in GODOT_TYPE_FAILING_METHODS:
        failure = _single_failure(payload, name)
        assert failure["actual"] != "", (name, failure)
        assert failure["expected"] != "", (name, failure)
        assert "assertion_failures_suite.gd" in failure["source"], (
            name,
            failure,
        )
        assert failure["line"] > 0, (name, failure)

    for name in GODOT_TYPE_FAILING_METHODS:
        failure = _single_failure(payload, name)
        if name.startswith("test_almost_eq_"):
            assert failure["assertion"] == "assert_almost_eq", failure
            assert "difference" in failure["message"], failure
            assert "allowance" in failure["message"], failure
        elif name.startswith("test_almost_ne_"):
            assert failure["assertion"] == "assert_almost_ne", failure
            assert "allowance" in failure["message"], failure
        elif name.startswith("test_is_instance_of_"):
            assert failure["assertion"] == "assert_is_instance_of", failure
        elif name.startswith("test_typeof_"):
            assert failure["assertion"] == "assert_typeof", failure
        elif name.startswith("test_not_in_"):
            assert failure["assertion"] == "assert_not_in", failure
        elif name.startswith("test_does_not_have_"):
            assert failure["assertion"] == "assert_does_not_have", failure
        elif name.startswith("test_not_has_method_"):
            assert failure["assertion"] == "assert_not_has_method", failure
        elif name.startswith("test_has_signal_"):
            assert failure["assertion"] == "assert_has_signal", failure
        elif name.startswith("test_empty_"):
            assert failure["assertion"] == "assert_empty", failure
        elif name.startswith("test_not_empty_"):
            assert failure["assertion"] == "assert_not_empty", failure
        elif name.startswith("test_freed_"):
            assert failure["assertion"] == "assert_freed", failure
        elif name.startswith("test_string_contains_"):
            assert failure["assertion"] == "assert_string_contains", failure
        elif name.startswith("test_match_"):
            assert failure["assertion"] == "assert_match", failure
        elif name.startswith("test_eq_formats_"):
            assert failure["assertion"] == "assert_eq", failure

    # Type-aware formatting: strings are quoted and typed, floats keep their
    # fractional form and type, nodes carry their identity, objects their class.
    string_failure = _single_failure(payload, "test_eq_formats_string_failure")
    assert '"hello"' in string_failure["actual"], string_failure
    assert "String" in string_failure["actual"], string_failure
    float_failure = _single_failure(payload, "test_eq_formats_float_failure")
    assert "1.5" in float_failure["actual"], float_failure
    assert "float" in float_failure["actual"], float_failure
    node_failure = _single_failure(payload, "test_eq_formats_node_failure")
    assert "ActualNode" in node_failure["actual"], node_failure
    assert "Node" in node_failure["actual"], node_failure
    object_failure = _single_failure(payload, "test_eq_formats_object_failure")
    assert (
        "NativeTypeAssertionSubject" in object_failure["actual"]
    ), object_failure
    freed_failure = _single_failure(
        payload, "test_typeof_formats_freed_failure"
    )
    assert freed_failure["actual"] == "<freed instance>", freed_failure


def test_native_freed_and_null_assertions_fail_cleanly(
    godot_bin, tmp_path, native_project_template
):
    """Freed/null targets produce failures, never script errors (NFR-2, AC-1)."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "freed-safety.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _manifest(
            project,
            "res://test/freed_object_safety_suite.gd",
            FREED_SAFETY_METHODS,
            "NativeFreedObjectSafetySuite",
        ),
        result_path,
        log_path=tmp_path / "freed-safety.log",
    )

    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert len(payload["tests"]) == len(FREED_SAFETY_METHODS), payload
    assert result.returncode == 1, result.stdout + result.stderr
    assert payload["status"] == "failed"
    assert payload["engine_errors"] == [], payload["engine_errors"]
    assert all(
        entry["status"] == "failed" for entry in payload["tests"]
    ), payload

    for name in FREED_SAFETY_METHODS:
        failure = _single_failure(payload, name)
        message = failure["message"]
        assert "expects" in message or "identity" in message, (name, message)
        assert (
            "freed" in message or "Nil" in message or "identity" in (message)
        ), (name, message)


def test_native_freed_argument_guards_fail_cleanly(
    godot_bin, tmp_path, native_project_template
):
    """Freed arguments record failures, never script errors (NFR-2, F1/F2)."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "freed-arguments.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _manifest(
            project,
            "res://test/freed_object_safety_suite.gd",
            FREED_ARGUMENT_METHODS,
            "NativeFreedObjectSafetySuite",
        ),
        result_path,
        log_path=tmp_path / "freed-arguments.log",
    )

    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert len(payload["tests"]) == len(FREED_ARGUMENT_METHODS), payload
    assert result.returncode == 1, result.stdout + result.stderr
    assert payload["status"] == "failed"
    assert payload["engine_errors"] == [], payload["engine_errors"]
    for name in FREED_ARGUMENT_METHODS:
        entry = next(item for item in payload["tests"] if item["name"] == name)
        assert entry["status"] == "failed", (name, entry["message"])
        failure = _single_failure(payload, name)
        assert failure["message"] != "", failure


def test_native_assert_is_still_reference_identity(
    godot_bin, tmp_path, native_project_template
):
    """NFR-1: assert_is keeps its reference-identity semantics."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "identity-compat.json"
    _run_native_manifest(
        project,
        godot_bin,
        _manifest(
            project,
            "res://test/assertion_suite.gd",
            [
                "test_is_passes_for_same_instance",
                "test_is_passes_for_shared_array",
            ],
            "NativeAssertionSuite",
        ),
        result_path,
    )
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert all(
        entry["status"] == "passed" for entry in payload["tests"]
    ), payload


def test_native_packed_vector4_element_mismatch_fails_cleanly(
    godot_bin, tmp_path, native_project_template
):
    """A wrong-typed PackedVector4Array element is a clean failure (FR-1, R4)."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "packed-vector4-mismatch.json"
    manifest = _manifest(
        project,
        "res://test/type_safety_extended_suite.gd",
        ["test_has_rejects_non_vector4_for_packed_vector4"],
        "NativeTypeSafetyExtendedSuite",
    )
    result = _run_native_manifest(
        project,
        godot_bin,
        manifest,
        result_path,
        log_path=tmp_path / "packed-vector4-mismatch.log",
    )
    assert result.returncode == 1, result.stdout + result.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["engine_errors"] == [], payload["engine_errors"]
    failure = _single_failure(
        payload, "test_has_rejects_non_vector4_for_packed_vector4"
    )
    assert "expects" in failure["message"], failure
    assert "argument 2" in failure["message"], failure


# --- Phase 2: Doubler edge cases & spy/stub ergonomics (FR-2, FR-3) ---------

DOUBLER_EDGE_METHODS = [
    "test_deep_captured_arguments_are_isolated_from_mutation",
    "test_void_coroutine_super_is_awaited",
    "test_signal_return_default_is_a_signal",
    "test_typed_array_return_default_is_typed",
    "test_typed_dictionary_return_default_is_empty",
    "test_typed_dictionary_return_default_is_typed",
    "test_partial_double_node_proxy_leaves_no_orphan",
    "test_collect_methods_filters_synthetic_and_duplicate_names",
    "test_inner_class_script_can_be_doubled",
    "test_in_memory_script_can_be_doubled",
    "test_class_db_class_can_be_doubled",
    "test_packed_scene_script_can_be_doubled",
    "test_init_args_are_forwarded_to_constructor",
    "test_node_double_is_registered_for_auto_free",
]

SPY_STUB_METHODS = [
    "test_spy_forwards_calls_to_the_real_instance",
    "test_spy_records_forwarded_calls",
    "test_to_call_invokes_the_callable_with_arguments",
    "test_to_do_nothing_prevents_partial_super",
    "test_assert_called_matches_expected_arguments",
    "test_assert_called_expected_arguments_failure_is_clean",
    "test_assert_called_empty_args_rejects_calls_with_arguments",
    "test_assert_called_empty_args_matches_zero_argument_call",
]


def test_native_doubler_edge_cases(
    godot_bin, tmp_path, native_project_template
):
    """The Doubler handles coroutines, typed returns and unusual targets (AC-2)."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "doubler-edge.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _manifest(
            project,
            "res://test/doubler_edge_suite.gd",
            DOUBLER_EDGE_METHODS,
            "NativeDoublerEdgeSuite",
        ),
        result_path,
        log_path=tmp_path / "doubler-edge.log",
    )

    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert len(payload["tests"]) == len(DOUBLER_EDGE_METHODS), payload
    assert result.returncode == 0, result.stdout + result.stderr
    assert payload["status"] == "passed"
    assert payload["engine_errors"] == [], payload["engine_errors"]
    for entry in payload["tests"]:
        assert entry["status"] == "passed", (entry["name"], entry["message"])


def test_native_spy_and_callable_stubs(
    godot_bin, tmp_path, native_project_template
):
    """spy(), to_call(), to_do_nothing() and assert_called args work (AC-3)."""
    project = _prepare_project(native_project_template, tmp_path)
    result_path = tmp_path / "spy-stub.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _manifest(
            project,
            "res://test/spy_stub_suite.gd",
            SPY_STUB_METHODS,
            "NativeSpyStubSuite",
        ),
        result_path,
        log_path=tmp_path / "spy-stub.log",
    )

    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert len(payload["tests"]) == len(SPY_STUB_METHODS), payload
    assert result.returncode == 0, result.stdout + result.stderr
    assert payload["status"] == "passed"
    assert payload["engine_errors"] == [], payload["engine_errors"]
    for entry in payload["tests"]:
        assert entry["status"] == "passed", (entry["name"], entry["message"])
