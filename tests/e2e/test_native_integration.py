"""E2E contracts for native scene and resource integration."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from textwrap import dedent

import pytest

from conftest import import_godot_project

from gd_tools.config import GdToolsConfig, GodotConfig, TestConfig
from gd_tools.native_test.command import run_native_test_command
from gd_tools.native_test.discovery import discover_native_suites
from gd_tools.native_test.orchestrator import run_native_tests
from gd_tools.native_test.preflight import (
    NativePreflightError,
    run_native_preflight,
)
from gd_tools.native_test.protocol import (
    NativeManifest,
    NativeRunResult,
    RuntimeMode,
)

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


def _prepare_project(
    tmp_path: Path, godot_bin: str, files: dict[str, str]
) -> Path:
    """Copy the fixture, add integration fixtures, and import the project."""
    project = tmp_path / "native_integration_project"
    shutil.copytree(NATIVE_FIXTURE, project)
    for relative_path, content in files.items():
        path = project / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(dedent(content), encoding="utf-8")
    shutil.copytree(NATIVE_ADDON, project / "addons" / "gd-tools-test")
    (project / "addons" / "gd-tools-coverage").mkdir(
        parents=True, exist_ok=True
    )
    shutil.copy2(
        COVERAGE_CORE,
        project / "addons" / "gd-tools-coverage" / "coverage_core.gd",
    )

    import_godot_project(godot_bin, project)
    return project


def _run_native(
    project: Path,
    godot_bin: str,
    suite_path: Path,
    *,
    retries: int = 0,
    test_timeout: float = 2.0,
    strict_orphans: bool = False,
):
    """Run discovery, Godot preflight, and the native suite runner."""
    suites = discover_native_suites(
        project,
        [str(suite_path)],
        timeout_seconds=test_timeout,
        retries=retries,
    )
    assert suites
    manifest = NativeManifest(
        project_root=project,
        runtime=RuntimeMode.NATIVE,
        suites=suites,
    )
    artifact_dir = project / ".gd-tools" / "artifacts" / "integration"
    preflight = run_native_preflight(
        project,
        manifest,
        godot_binary=godot_bin,
        run_dir=artifact_dir / "preflight",
        timeout_seconds=30,
    )
    result = run_native_tests(
        project,
        preflight.suites,
        godot_bin,
        work_dir=artifact_dir / "native",
        process_timeout=30,
        run_id="integration",
        strict_orphans=strict_orphans,
    )
    return preflight, result


def _integration_files() -> dict[str, str]:
    """Return a scene/resource/suite fixture for the integration contract."""
    return {
        "scripts/integration_subject.gd": """
            extends Node
            class_name IntegrationSubject

            signal pulse

            @export var configured_resource: Resource

            func _ready() -> void:
                pass

            func emit_pulse_after_delay() -> void:
                await get_tree().create_timer(0.05).timeout
                pulse.emit()
        """,
        "scripts/integration_resource.gd": """
            extends Resource
            class_name IntegrationResource

            @export var value: int = 0
        """,
        "scenes/main.tscn": """
            [gd_scene load_steps=2 format=3]

            [ext_resource type="Script" path="res://scripts/integration_subject.gd" id="1"]

            [node name="Main" type="Node"]
            script = ExtResource("1")

            [node name="Content" type="Node" parent="."]

            [node name="Target" type="Node" parent="Content"]

            [node name="TargetExtra" type="Node" parent="Content"]
        """,
        "scenes/alternate.tscn": """
            [gd_scene load_steps=2 format=3]

            [ext_resource type="Script" path="res://scripts/integration_subject.gd" id="1"]

            [node name="Alternate" type="Node"]
            script = ExtResource("1")

            [node name="Content" type="Node" parent="."]

            [node name="Target" type="Node" parent="Content"]
        """,
        "resources/settings.tres": """
            [gd_resource type="Resource" script_class="IntegrationResource" load_steps=2 format=3]

            [ext_resource type="Script" path="res://scripts/integration_resource.gd" id="1"]

            [resource]
            script = ExtResource("1")
            value = 7
        """,
        "resources/extra.tres": """
            [gd_resource type="Resource" script_class="IntegrationResource" load_steps=2 format=3]

            [ext_resource type="Script" path="res://scripts/integration_resource.gd" id="1"]

            [resource]
            script = ExtResource("1")
            value = 9
        """,
        "test/integration_suite.gd": """
            extends GdToolsTest
            class_name IntegrationSuite

            const INTEGRATION := {
                "scene": "res://scenes/main.tscn",
                "resources": {
                    "settings": "res://resources/settings.tres"
                },
                "tests": {
                    "test_scene_defaults_pass": {},
                    "test_scene_override_pass": {
                        "scene": "res://scenes/alternate.tscn",
                        "resources": {
                            "extra": "res://resources/extra.tres"
                        }
                    },
                    "test_resource_only_pass": {
                        "scene": null
                    },
                    "test_scene_without_resources_pass": {
                        "resources": {
                            "settings": null
                        }
                    },
                    "test_no_auto_assignment_pass": {},
                    "test_missing_lookups": {}
                }
            }

            func before_each() -> void:
                var context = get_test_context()
                assert_not_null(context, "integration context is attached before hooks")
                if context.get_integration().get("scene", null) != null:
                    assert_not_null(context.get_scene_root(), "scene is ready before hooks")

            func after_each() -> void:
                assert_not_null(get_test_context(), "integration context remains through cleanup")

            func test_scene_defaults_pass() -> void:
                var context = get_test_context()
                var root = context.get_scene_root()
                assert_not_null(root)
                assert_eq(root.name, "Main")
                assert_not_null(context.find_node("Content/Target"))
                var found: Array[String] = []
                for node in context.find_nodes("Target*"):
                    found.append(String(node.name))
                found.sort()
                assert_eq(found, ["Target", "TargetExtra"])
                var settings = context.get_resource("settings")
                assert_not_null(settings)
                assert_eq(settings.get("value"), 7)
                assert_null(root.get("configured_resource"))
                root.call("emit_pulse_after_delay")
                assert_true(await context.wait_for_signal(root.pulse, 1.0))

            func test_scene_override_pass() -> void:
                var context = get_test_context()
                var root = context.get_scene_root()
                assert_not_null(root)
                assert_eq(root.name, "Alternate")
                assert_eq(context.get_resource("settings").get("value"), 7)
                assert_eq(context.get_resource("extra").get("value"), 9)

            func test_resource_only_pass() -> void:
                var context = get_test_context()
                assert_null(context.get_scene_root())
                assert_not_null(context.get_resource("settings"))

            func test_scene_without_resources_pass() -> void:
                var context = get_test_context()
                assert_not_null(context.get_scene_root())
                assert_true(context.get_integration().get("resources", {}).is_empty())

            func test_no_auto_assignment_pass() -> void:
                var context = get_test_context()
                var root = context.get_scene_root()
                assert_null(root.get("configured_resource"))
                root.set("configured_resource", context.get_resource("settings"))
                assert_eq(root.get("configured_resource").get("value"), 7)

            func test_missing_lookups() -> void:
                var context = get_test_context()
                assert_null(context.find_node("MissingNode"))
                assert_null(context.get_resource("missing_resource"))
        """,
    }


def test_native_integration_context_supports_scenes_resources_and_diagnostics(
    tmp_path, godot_bin
):
    """The native runner exposes deterministic scene/resource context helpers."""
    project = _prepare_project(
        tmp_path,
        godot_bin,
        _integration_files(),
    )
    preflight, result = _run_native(
        project,
        godot_bin,
        project / "test" / "integration_suite.gd",
    )

    assert preflight.status == "ok"
    assert result.status == "failed"
    details = {test.name: test for test in result.tests}
    assert details["test_scene_defaults_pass"].status == "passed"
    assert details["test_scene_override_pass"].status == "passed"
    assert details["test_resource_only_pass"].status == "passed"
    assert details["test_scene_without_resources_pass"].status == "passed"
    assert details["test_no_auto_assignment_pass"].status == "passed"

    missing = details["test_missing_lookups"]
    assert missing.status == "failed"
    # Assert the structured kind and the requested identifier separately, so
    # a diagnostic that loses the path cannot still pass on a stray substring.
    failures = missing.diagnostics["failures"]
    kinds = {failure["assertion"]: failure for failure in failures}
    assert set(kinds) == {"integration_node", "integration_resource"}
    assert "MissingNode" in kinds["integration_node"]["message"]
    assert "missing_resource" in kinds["integration_resource"]["message"]
    assert kinds["integration_resource"]["actual"] == "missing_resource"

    suite = preflight.suites[0]
    assert suite.integration is not None
    assert suite.integration.scene == "res://scenes/main.tscn"
    assert suite.integration.resources == {
        "settings": "res://resources/settings.tres"
    }
    test_metadata = {test.name: test.integration for test in suite.tests}
    assert test_metadata["test_scene_override_pass"].scene == (
        "res://scenes/alternate.tscn"
    )
    assert test_metadata["test_scene_override_pass"].resources["extra"] == (
        "res://resources/extra.tres"
    )
    assert test_metadata["test_resource_only_pass"].scene is None


def _invalid_integration_files(
    *, scene_path: str | None, resource_path: str | None
) -> dict[str, str]:
    """Build a suite whose declared asset is missing at runtime."""
    resources = {} if resource_path is None else {"missing": resource_path}
    integration = {"scene": scene_path, "resources": resources}
    return {"test/invalid_integration_suite.gd": dedent(f"""
            extends GdToolsTest
            class_name InvalidIntegrationSuite

            const INTEGRATION := {json.dumps(integration)}

            func test_not_run() -> void:
                pass
            """).strip() + "\n"}


def test_native_preflight_rejects_missing_resource(tmp_path, godot_bin):
    """Missing declared resources fail before the suite process starts."""
    project = _prepare_project(
        tmp_path,
        godot_bin,
        _invalid_integration_files(
            scene_path=None,
            resource_path="res://resources/missing.tres",
        ),
    )
    with pytest.raises(NativePreflightError, match="missing.tres"):
        _run_native(
            project,
            godot_bin,
            project / "test" / "invalid_integration_suite.gd",
        )


def test_native_runner_reports_runtime_scene_load_failure(tmp_path, godot_bin):
    """A valid non-scene resource fails the runner's scene type check."""
    files = _invalid_integration_files(
        scene_path="res://resources/not_scene.tres",
        resource_path=None,
    )
    files["resources/not_scene.tres"] = dedent("""
        [gd_resource type="Resource" format=3]

        [resource]
        """).lstrip()
    project = _prepare_project(tmp_path, godot_bin, files)
    preflight, result = _run_native(
        project,
        godot_bin,
        project / "test" / "invalid_integration_suite.gd",
    )

    assert preflight.status == "ok"
    assert result.status == "error"
    assert len(result.tests) == 1
    failure = result.tests[0]
    # The diagnostic must name the offending asset, not just report a failure.
    assert failure.status == "error"
    assert "PackedScene" in failure.message, failure.message
    assert "not_scene.tres" in failure.message, failure.message
    assert failure.suite == "InvalidIntegrationSuite"
    failure = result.tests[0]
    assert failure.name == "test_not_run"
    assert failure.status == "error"


def _teardown_files() -> dict[str, str]:
    """Return fixtures that record after_each and scene exit ordering."""
    return {
        "scripts/teardown_subject.gd": """
            extends Node
            class_name TeardownSubject

            func _append_marker(value: String) -> void:
                var file = FileAccess.open("res://teardown.log", FileAccess.READ_WRITE)
                if file == null:
                    file = FileAccess.open("res://teardown.log", FileAccess.WRITE)
                if file == null:
                    return
                file.seek_end()
                file.store_line(value)
                file.close()

            func _exit_tree() -> void:
                _append_marker("exit")
        """,
        "scenes/teardown.tscn": """
            [gd_scene load_steps=2 format=3]

            [ext_resource type="Script" path="res://scripts/teardown_subject.gd" id="1"]

            [node name="Teardown" type="Node"]
            script = ExtResource("1")
        """,
        "test/teardown_suite.gd": """
            extends GdToolsTest
            class_name TeardownSuite

            const INTEGRATION := {
                "scene": "res://scenes/teardown.tscn",
                "resources": {}
            }

            func _append_marker(value: String) -> void:
                var file = FileAccess.open("res://teardown.log", FileAccess.READ_WRITE)
                if file == null:
                    file = FileAccess.open("res://teardown.log", FileAccess.WRITE)
                if file == null:
                    return
                file.seek_end()
                file.store_line(value)
                file.close()

            func after_each() -> void:
                var context = get_test_context()
                assert_not_null(context)
                assert_not_null(context.get_scene_root())
                _append_marker("after")

            func test_pass() -> void:
                pass

            func test_failure() -> void:
                assert_true(false, "intentional test failure")

            func test_timeout() -> void:
                await get_tree().create_timer(1.0).timeout
        """,
    }


def _retry_files() -> dict[str, str]:
    """Return a suite that requires fresh scene, context, and resource state."""
    return {
        "scripts/retry_subject.gd": """
            extends Node
            class_name RetrySubject
        """,
        "scripts/retry_resource.gd": """
            extends Resource
            class_name RetryResource

            @export var value: int = 0
        """,
        "scenes/retry.tscn": """
            [gd_scene load_steps=2 format=3]

            [ext_resource type="Script" path="res://scripts/retry_subject.gd" id="1"]

            [node name="Retry" type="Node"]
            script = ExtResource("1")
        """,
        "resources/retry_settings.tres": """
            [gd_resource type="Resource" script_class="RetryResource" load_steps=2 format=3]

            [ext_resource type="Script" path="res://scripts/retry_resource.gd" id="1"]

            [resource]
            script = ExtResource("1")
            value = 7
        """,
        "test/retry_suite.gd": """
            extends GdToolsTest
            class_name RetrySuite

            const INTEGRATION := {
                "scene": "res://scenes/retry.tscn",
                "resources": {
                    "settings": "res://resources/retry_settings.tres"
                }
            }

            func test_retry() -> void:
                var state = _gd_tools_get_suite_state()
                var attempt := int(state.get("attempt", 0))
                state["attempt"] = attempt + 1
                var context = get_test_context()
                var root = context.get_scene_root()
                var resource = context.get_resource("settings")
                assert_not_null(root)
                assert_not_null(resource)
                if attempt == 0:
                    state["first_root_id"] = root.get_instance_id()
                    state["first_context_id"] = context.get_instance_id()
                    resource.set("value", 99)
                    assert_true(false, "retry once")
                else:
                    assert_true(
                        root.get_instance_id() != int(state["first_root_id"])
                    )
                    assert_true(
                        context.get_instance_id()
                        != int(state["first_context_id"])
                    )
                    assert_eq(resource.get("value"), 7)
        """,
    }


def _cleanup_error_files() -> dict[str, str]:
    """Return a suite whose cleanup assertion must be infrastructure-fatal."""
    return {
        **_teardown_files(),
        "test/teardown_suite.gd": """
            extends GdToolsTest
            class_name CleanupErrorSuite

            const INTEGRATION := {
                "scene": "res://scenes/teardown.tscn",
                "resources": {}
            }

            func after_each() -> void:
                assert_true(false, "cleanup exploded")

            func test_cleanup_error() -> void:
                pass
        """,
    }


def _cleanup_error_after_failing_body_files() -> dict[str, str]:
    """Return a suite whose body fails before a failing after_each hook."""
    return {
        **_teardown_files(),
        "test/teardown_suite.gd": """
            extends GdToolsTest
            class_name CleanupAfterBodyFailureSuite

            const INTEGRATION := {
                "scene": "res://scenes/teardown.tscn",
                "resources": {}
            }

            func after_each() -> void:
                assert_true(false, "cleanup exploded")

            func test_body_then_cleanup_error() -> void:
                assert_true(false, "body failed first")
        """,
    }


def test_native_integration_tears_down_after_each_for_pass_failure_and_timeout(
    tmp_path, godot_bin
):
    """Scenes remain for after_each and exit only after the hook completes."""
    project = _prepare_project(tmp_path, godot_bin, _teardown_files())
    preflight, result = _run_native(
        project,
        godot_bin,
        project / "test" / "teardown_suite.gd",
        test_timeout=0.5,
    )

    assert preflight.status == "ok"
    assert [test.status for test in result.tests] == [
        "passed",
        "failed",
        "timeout",
    ]
    markers = (
        (project / "teardown.log").read_text(encoding="utf-8").splitlines()
    )
    assert markers == ["after", "exit", "after", "exit", "after", "exit"]


def test_native_integration_retry_uses_fresh_attempt_state(tmp_path, godot_bin):
    """A retry receives a new scene/context and an isolated resource value."""
    project = _prepare_project(tmp_path, godot_bin, _retry_files())
    preflight, result = _run_native(
        project,
        godot_bin,
        project / "test" / "retry_suite.gd",
        retries=1,
    )

    assert preflight.status == "ok"
    assert result.status == "passed"
    assert result.tests[0].status == "passed"
    assert result.tests[0].attempts == 2


def test_native_integration_cleanup_failure_is_infrastructure_error(
    tmp_path, godot_bin
):
    """A failure raised by after_each is not reported as an ordinary test failure."""
    project = _prepare_project(tmp_path, godot_bin, _cleanup_error_files())
    preflight, result = _run_native(
        project,
        godot_bin,
        project / "test" / "teardown_suite.gd",
    )

    assert preflight.status == "ok"
    assert result.status == "error"
    assert result.tests[0].status == "error"
    assert "cleanup exploded" in result.tests[0].message


def test_native_integration_cleanup_error_after_failing_body_keeps_body_diagnostics(
    tmp_path, godot_bin
):
    """An after_each error after a failing body is "error" and keeps both causes.

    FR-2: a cleanup failure outranks a preceding body failure (the test is an
    infrastructure ``error``, not ``failed``), but the body's assertion must
    still be visible in both the message and the structured diagnostics so the
    actionable failure is not lost behind the cleanup error.
    """
    project = _prepare_project(
        tmp_path, godot_bin, _cleanup_error_after_failing_body_files()
    )
    preflight, result = _run_native(
        project,
        godot_bin,
        project / "test" / "teardown_suite.gd",
    )

    assert preflight.status == "ok"
    assert result.status == "error"
    assert len(result.tests) == 1
    test = result.tests[0]
    assert test.status == "error"
    assert "body failed first" in test.message, test.message
    assert "cleanup exploded" in test.message, test.message
    failures = test.diagnostics["failures"]
    messages = [failure["message"] for failure in failures]
    assert "body failed first" in messages, failures
    assert "cleanup exploded" in messages, failures


def _after_each_timeout_files() -> dict[str, str]:
    """Return a suite whose body fails before its after_each hook times out."""
    return {
        **_teardown_files(),
        "test/teardown_suite.gd": """
            extends GdToolsTest
            class_name AfterEachTimeoutSuite

            const INTEGRATION := {
                "scene": "res://scenes/teardown.tscn",
                "resources": {}
            }

            func after_each() -> void:
                await get_tree().create_timer(1.0).timeout

            func test_body_fails_then_after_each_times_out() -> void:
                assert_true(false, "body failed first")
        """,
    }


def test_native_integration_after_each_timeout_after_failing_body_is_error(
    tmp_path, godot_bin
):
    """A timed-out after_each outranks a body failure and is an error.

    FR-2: an after_each hook that exceeds the per-test timeout classifies the
    test as ``error`` (not ``failed``), while the body's own failure stays
    visible in the message. The timeout is driven through ``_run_native``'s
    existing ``test_timeout`` helper, which sets the manifest's per-test
    timeout; no new configuration mechanism is introduced.
    """
    project = _prepare_project(tmp_path, godot_bin, _after_each_timeout_files())
    preflight, result = _run_native(
        project,
        godot_bin,
        project / "test" / "teardown_suite.gd",
        test_timeout=0.5,
    )

    assert preflight.status == "ok"
    assert result.status == "error"
    assert len(result.tests) == 1
    test = result.tests[0]
    assert test.status == "error"
    assert "body failed first" in test.message, test.message
    assert "after_each timed out" in test.message, test.message


def _after_each_script_error_files() -> dict[str, str]:
    """Return a suite whose after_each hook raises a real GDScript error."""
    return {
        **_teardown_files(),
        "test/teardown_suite.gd": """
            extends GdToolsTest
            class_name AfterEachScriptErrorSuite

            const INTEGRATION := {
                "scene": "res://scenes/teardown.tscn",
                "resources": {}
            }

            func after_each() -> void:
                # Calling a nonexistent method through a Variant aborts the
                # hook with a real SCRIPT ERROR that the runner's logger trap
                # captures, unlike push_error().
                var value: Variant = RefCounted.new()
                value.nonexistent_method_in_after_each()

            func test_after_each_script_error() -> void:
                assert_true(true, "body passed")
        """,
    }


def test_native_integration_after_each_script_error_is_the_tests_error(
    tmp_path, godot_bin
):
    """A script error in after_each is attributed to that test, exit 2.

    FR-2: before the fix, the post-run engine-log scan escalated the suite via
    a synthetic ``<engine>`` entry while the offending test kept its original
    verdict. The runner must classify the test itself as ``error``.
    """
    project = _prepare_project(
        tmp_path, godot_bin, _after_each_script_error_files()
    )
    suites = discover_native_suites(
        project, [str(project / "test" / "teardown_suite.gd")]
    )
    preflight = run_native_preflight(
        project,
        NativeManifest(
            project_root=project, runtime=RuntimeMode.NATIVE, suites=suites
        ),
        godot_binary=godot_bin,
        run_dir=project / ".gd-tools" / "artifacts" / "direct" / "preflight",
        timeout_seconds=30,
    )
    assert preflight.status == "ok"

    returncode, result = _run_runner_headless(
        project, godot_bin, preflight.suites
    )

    assert result.status == "error"
    assert returncode == 2, result.tests
    by_name = {test.name: test for test in result.tests}
    offending = by_name["test_after_each_script_error"]
    assert offending.status == "error", offending.message
    assert (
        "nonexistent_method_in_after_each" in offending.message
    ), offending.message


def _windowed_files(mode: str, failing: bool) -> dict[str, str]:
    assertion = "assert_true(false, 'windowed failure')" if failing else "pass"
    return {
        "scenes/window.tscn": """
            [gd_scene format=3]

            [node name="Window" type="Node"]
        """,
        "test/windowed_suite.gd": f"""
            extends GdToolsTest
            class_name WindowedSuite

            const INTEGRATION := {{
                "scene": "res://scenes/window.tscn",
                "mode": "{mode}",
                "tests": {{}}
            }}

            func test_windowed() -> void:
                {assertion}
        """,
    }


def _run_runner_headless(project: Path, godot_bin: str, suites):
    """Drive the bundled runner itself with a headless display server.

    The orchestrator omits ``--headless`` for a windowed suite, so this
    reproduces the case the runner's own display guard exists for: a windowed
    suite running on a headless renderer.
    """
    artifact_dir = project / ".gd-tools" / "artifacts" / "direct"
    manifest_path = artifact_dir / "suite-0000.manifest.json"
    result_path = artifact_dir / "suite-0000.result.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest = NativeManifest(
        project_root=project, runtime=RuntimeMode.NATIVE, suites=suites
    )
    manifest_path.write_text(manifest.model_dump_json(), encoding="utf-8")
    env = {
        **os.environ,
        "GD_TOOLS_NATIVE_MANIFEST": str(manifest_path),
        "GD_TOOLS_NATIVE_RESULT": str(result_path),
        "GD_TOOLS_NATIVE_EVENTS": str(artifact_dir / "events.ndjson"),
        "GD_TOOLS_NATIVE_LOG": str(artifact_dir / "runner.log"),
        "GD_TOOLS_NATIVE_SCREENSHOT": str(artifact_dir / "suite-0000"),
        "GD_TOOLS_NATIVE_RUN_ID": "direct",
    }
    completed = subprocess.run(
        [
            godot_bin,
            "--headless",
            "--path",
            str(project),
            "--script",
            "res://addons/gd-tools-test/gd_tools_test_runner.gd",
            "--log-file",
            str(artifact_dir / "godot.log"),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        env=env,
        check=False,
    )
    result = NativeRunResult.model_validate_json(
        result_path.read_text(encoding="utf-8")
    )
    return completed.returncode, result


def test_native_windowed_suite_without_a_display_is_an_explicit_error(
    tmp_path, godot_bin
):
    """A windowed suite on a headless renderer fails explicitly, never falls back."""
    project = _prepare_project(
        tmp_path, godot_bin, _windowed_files("windowed", False)
    )
    suites = discover_native_suites(
        project, [str(project / "test" / "windowed_suite.gd")]
    )
    preflight = run_native_preflight(
        project,
        NativeManifest(
            project_root=project, runtime=RuntimeMode.NATIVE, suites=suites
        ),
        godot_binary=godot_bin,
        run_dir=project / ".gd-tools" / "artifacts" / "direct" / "preflight",
        timeout_seconds=30,
    )
    assert preflight.status == "ok"
    assert preflight.suites[0].integration.mode.value == "windowed"

    returncode, result = _run_runner_headless(
        project, godot_bin, preflight.suites
    )

    assert result.status == "error"
    assert returncode == 2, result.tests
    # No test may have run: the guard is a suite-level infrastructure failure.
    assert [test.name for test in result.tests] == ["<suite>"]
    assert "requires a display" in result.tests[0].message
    assert not list(
        (project / ".gd-tools" / "artifacts" / "direct" / "native").glob(
            "*.failure.png"
        )
    )


# Evidence that the host cannot run a windowed Godot process at all.
#
# A GitHub-hosted runner is a Server container with neither a GPU nor an
# audio endpoint, and a windowed Godot start-up dies on whichever it
# reaches first.  Both platforms and both failure modes are listed because
# the wording is Godot's, not ours:
#
#   linux    "x11"/"wayland" display-server wording
#   windows  WASAPI audio initialisation, reported as
#            'WASAPI: init_output_device error' -> ERR_CANT_OPEN
#
# The list is intentionally evidence-based rather than exhaustive; the
# structural guard in the helper below is what makes it safe, since only
# <process> and <engine> entries are ever considered.
_WINDOWED_UNSUPPORTED_MARKERS = (
    "display",
    "renderer",
    "x11",
    "wayland",
    "rendering",
    "video card",
    "vulkan",
    "opengl",
    "d3d12",
    "wasapi",
    "init_output_device",
    "audio",
    "err_cant_open",
)


def _engine_detail(result) -> str:
    """Engine- and process-level detail for use as an assertion message.

    The ``<engine>`` entry's own message is deliberately generic
    ("Godot engine errors were reported"), so the useful text has to come
    from its diagnostics.  Without this a mismatch reports only a status
    and the actual Godot wording must be recovered from a CI log.
    """
    parts = []
    for test in result.tests:
        if test.name not in ("<process>", "<engine>"):
            continue
        errors = test.diagnostics.get("engine_errors") or []
        parts.append(f"{test.name}: {'; '.join(errors) or test.message}")
    return "; ".join(parts) or "no engine-level error reported"


def _skip_without_windowed_support(result):
    """Skip a windowed assertion when the host cannot run a windowed Godot.

    Only a process- or engine-level failure is treated as an environment
    limitation.  A test failure that merely mentions a window is a real
    failure, so it is never converted into a skip -- that is what keeps a
    genuine engine bug from hiding behind a skip.

    The evidence is read from ``diagnostics["engine_errors"]`` as well as
    the message.  Searching the message alone could never work: the
    ``<engine>`` message is a fixed string, so for any platform whose
    wording is absent from the marker list the identical condition skipped
    on Linux and failed on Windows.
    """
    for test in result.tests:
        if test.name not in ("<process>", "<engine>"):
            continue
        haystack = " ".join(
            [test.message or "", *(test.diagnostics.get("engine_errors") or [])]
        ).lower()
        if any(m in haystack for m in _WINDOWED_UNSUPPORTED_MARKERS):
            pytest.skip(
                "This host cannot run a windowed Godot process "
                f"(windowed suites are therefore UNVERIFIED here): "
                f"{haystack.strip()}"
            )


def test_native_windowed_failure_captures_screenshot_after_each(
    tmp_path, godot_bin
):
    """A failed windowed test records an atomic screenshot artifact."""
    project = _prepare_project(
        tmp_path, godot_bin, _windowed_files("windowed", True)
    )
    preflight, result = _run_native(
        project,
        godot_bin,
        project / "test" / "windowed_suite.gd",
    )
    _skip_without_windowed_support(result)

    screenshot = (
        project
        / ".gd-tools"
        / "artifacts"
        / "integration"
        / "native"
        / "suite-0000.test_windowed.failure.png"
    )
    assert preflight.status == "ok"
    assert result.status == "failed", _engine_detail(result)
    assert result.tests[0].status == "failed"
    assert result.tests[0].diagnostics["screenshot"] == str(screenshot)
    assert screenshot.is_file()
    assert screenshot.stat().st_size > 0


def _windowed_multi_failure_files() -> dict[str, str]:
    """A windowed suite with two independent failing tests."""
    return {
        "scenes/window.tscn": """
            [gd_scene format=3]

            [node name="Window" type="Node"]
        """,
        "test/windowed_multi_suite.gd": """
            extends GdToolsTest
            class_name WindowedMultiSuite

            const INTEGRATION := {
                "scene": "res://scenes/window.tscn",
                "mode": "windowed"
            }

            func test_first_failure() -> void:
                assert_true(false, "first windowed failure")

            func test_second_failure() -> void:
                assert_true(false, "second windowed failure")
        """,
    }


def test_native_windowed_failures_keep_one_screenshot_each(tmp_path, godot_bin):
    """Each failing windowed test keeps its own screenshot instead of sharing one."""
    project = _prepare_project(
        tmp_path, godot_bin, _windowed_multi_failure_files()
    )
    _, result = _run_native(
        project,
        godot_bin,
        project / "test" / "windowed_multi_suite.gd",
    )
    _skip_without_windowed_support(result)

    native_dir = project / ".gd-tools" / "artifacts" / "integration" / "native"
    screenshots = {
        test.name: test.diagnostics.get("screenshot") for test in result.tests
    }
    assert set(screenshots) == {
        "test_first_failure",
        "test_second_failure",
    }, _engine_detail(result)
    assert len(set(screenshots.values())) == 2, screenshots
    for test_name, path in screenshots.items():
        expected = native_dir / f"suite-0000.{test_name}.failure.png"
        assert path == str(expected)
        assert expected.is_file(), expected
        assert expected.stat().st_size > 0


def _scene_coverage_files() -> dict[str, str]:
    """Return a scene whose exercised code lives outside the suite script."""
    return {
        "scripts/scene_covered.gd": """
            extends Node
            class_name SceneCovered


            func covered_label() -> String:
                if is_ready():
                    return "ready"
                return "pending"


            func is_ready() -> bool:
                return true


            func uncovered_branch() -> String:
                if false:
                    return "never"
                return "always"
            """,
        "scenes/covered.tscn": """
            [gd_scene load_steps=2 format=3]

            [ext_resource type="Script" path="res://scripts/scene_covered.gd" id="1"]

            [node name="Covered" type="Node"]
            script = ExtResource("1")
            """,
        "test/scene_coverage_suite.gd": """
            extends GdToolsTest
            class_name SceneCoverageSuite

            const INTEGRATION := {"scene": "res://scenes/covered.tscn"}


            func test_scene_code_is_covered() -> void:
                var root := get_test_context().get_scene_root()
                assert_not_null(root, "scene root")
                assert_eq(root.covered_label(), "ready")
            """,
    }


def test_native_coverage_reaches_scripts_driven_by_scenes(
    tmp_path, godot_bin, monkeypatch
):
    """Scene-executed production code contributes to the coverage report."""
    project = _prepare_project(tmp_path, godot_bin, _scene_coverage_files())
    monkeypatch.chdir(project)
    config = GdToolsConfig(
        godot=GodotConfig(binary=godot_bin),
        test=TestConfig(test_dirs=["test"]),
    )

    result = run_native_test_command(
        config,
        suite="SceneCoverageSuite",
        coverage=True,
        timeout=30,
    )

    assert result.failed == 0
    assert result.coverage_data_path is not None
    coverage_data = json.loads(
        result.coverage_data_path.read_text(encoding="utf-8")
    )
    plan = json.loads(
        (project / ".gd-tools" / "coverage" / "plan.json").read_text(
            encoding="utf-8"
        )
    )
    path_by_id = {entry["file_id"]: entry["path"] for entry in plan["files"]}
    hits_by_path: dict[str, int] = {}
    for entry in coverage_data["files"]:
        path = path_by_id.get(entry["file_id"])
        assert path is not None, f"unknown file_id {entry['file_id']}"
        hits_by_path[path] = sum(entry["hits"].values())
    assert hits_by_path.get("res://scripts/scene_covered.gd", 0) > 0
    planned = set(path_by_id.values())
    assert "res://scripts/scene_covered.gd" in planned
    assert not any(path.startswith("res://addons/") for path in planned)


def _mock_coverage_files() -> dict[str, str]:
    """Return two mock-driven suites for coverage-honesty verification."""
    return {
        "test/coverage_stub_suite.gd": """
extends GdToolsTest
class_name CoverageStubSuite

const SUBJECT := preload("res://scripts/mock_subject.gd")


func test_stubbed_double_never_runs_the_real_script() -> void:
\tvar d = double(SUBJECT)
\tstub(d, "add").to_return(99)
\tassert_eq(d.add(2, 3), 99)
\tassert_called(d, "add")
""",
        "test/coverage_partial_suite.gd": """
extends GdToolsTest
class_name CoveragePartialSuite

const SUBJECT := preload("res://scripts/mock_subject.gd")


func test_partial_double_super_runs_the_real_script() -> void:
\tvar p = partial_double(SUBJECT)
\tassert_eq(p.add(2, 3), 5)
""",
    }


def test_native_coverage_stays_honest_with_doubles_and_stubs(
    tmp_path, godot_bin, monkeypatch
):
    """Doubles and stubs never distort coverage output (spec FR-6).

    Generated double scripts exist only in memory, so they must never show
    up in a coverage plan or report. Stubbing must not invent hits for the
    real script, while real execution through a partial double's super()
    must still be measured.
    """
    project = _prepare_project(tmp_path, godot_bin, _mock_coverage_files())
    monkeypatch.chdir(project)
    config = GdToolsConfig(
        godot=GodotConfig(binary=godot_bin),
        test=TestConfig(test_dirs=["test"]),
    )

    # Run 1: only stubbed full doubles run -- the real script never executes.
    stub_result = run_native_test_command(
        config,
        suite="CoverageStubSuite",
        coverage=True,
        timeout=30,
    )
    assert stub_result.failed == 0
    assert stub_result.coverage_data_path is not None

    plan = json.loads(
        (project / ".gd-tools" / "coverage" / "plan.json").read_text(
            encoding="utf-8"
        )
    )
    stub_data = json.loads(
        stub_result.coverage_data_path.read_text(encoding="utf-8")
    )

    path_by_id = {entry["file_id"]: entry["path"] for entry in plan["files"]}
    # No generated or in-memory script is planned: every planned path exists
    # on disk, and the addon's mock machinery is not a coverage target.
    for path in path_by_id.values():
        assert (project / path.removeprefix("res://")).is_file(), path
        assert not path.startswith("res://addons/"), path
    assert "res://scripts/mock_subject.gd" in path_by_id.values()

    # The report contains no file_id outside the plan (no anonymous scripts).
    for entry in stub_data["files"]:
        assert entry["file_id"] in path_by_id, entry["file_id"]

    hits_by_path = {
        path_by_id[entry["file_id"]]: sum(entry["hits"].values())
        for entry in stub_data["files"]
    }
    # Stubbing invents nothing: the stubbed double never runs real code.
    assert hits_by_path.get("res://scripts/mock_subject.gd", 0) == 0

    # Run 2: a partial double's super() runs real code -- it must be measured.
    partial_result = run_native_test_command(
        config,
        suite="CoveragePartialSuite",
        coverage=True,
        timeout=30,
    )
    assert partial_result.failed == 0
    assert partial_result.coverage_data_path is not None
    partial_data = json.loads(
        partial_result.coverage_data_path.read_text(encoding="utf-8")
    )
    partial_hits_by_path = {
        path_by_id[entry["file_id"]]: sum(entry["hits"].values())
        for entry in partial_data["files"]
    }
    assert partial_hits_by_path.get("res://scripts/mock_subject.gd", 0) > 0


def test_native_windowed_pass_and_headless_failure_skip_screenshots(
    tmp_path, godot_bin
):
    """Only failed or timed-out windowed tests create screenshot artifacts."""
    passing_project = _prepare_project(
        tmp_path / "passing", godot_bin, _windowed_files("windowed", False)
    )
    _, passing = _run_native(
        passing_project,
        godot_bin,
        passing_project / "test" / "windowed_suite.gd",
    )
    _skip_without_windowed_support(passing)
    assert passing.status == "passed", _engine_detail(passing)
    assert not list(
        (
            passing_project
            / ".gd-tools"
            / "artifacts"
            / "integration"
            / "native"
        ).glob("*.failure.png")
    )

    headless_project = _prepare_project(
        tmp_path / "headless", godot_bin, _windowed_files("headless", True)
    )
    _, headless = _run_native(
        headless_project,
        godot_bin,
        headless_project / "test" / "windowed_suite.gd",
    )
    assert headless.status == "failed"
    assert not list(
        (
            headless_project
            / ".gd-tools"
            / "artifacts"
            / "integration"
            / "native"
        ).glob("*.failure.png")
    )


def test_native_context_screenshot_write_failure_is_infrastructure(
    tmp_path, godot_bin
):
    """A screenshot write error is surfaced as an infrastructure failure."""
    files = {
        "scenes/window.tscn": """
            [gd_scene format=3]

            [node name="Window" type="Node"]
        """,
        "screenshot-blocker": "not a directory",
        "test/windowed_suite.gd": """
            extends GdToolsTest
            class_name WindowedScreenshotFailureSuite

            const INTEGRATION := {
                "scene": "res://scenes/window.tscn",
                "mode": "windowed"
            }

            func test_invalid_screenshot_path() -> void:
                var result = get_test_context().capture_screenshot(
                    "res://screenshot-blocker/failure.png"
                )
                assert_false(result.get("ok", true))
                assert_true(
                    "screenshot" in result.get("message", "").to_lower(),
                    "screenshot failure should be actionable"
                )
        """,
    }
    project = _prepare_project(tmp_path, godot_bin, files)
    _, result = _run_native(
        project,
        godot_bin,
        project / "test" / "windowed_suite.gd",
    )
    _skip_without_windowed_support(result)
    assert result.status == "error"
    engine_result = next(
        (test for test in result.tests if test.name == "<engine>"), None
    )
    assert engine_result is not None, [t.name for t in result.tests]
    # Assert the structured engine error rather than Godot's English text,
    # which is version and locale specific.
    engine_errors = engine_result.diagnostics.get("engine_errors", [])
    assert any("failure.png" in error for error in engine_errors), engine_errors


def _retain_resource_files() -> dict[str, str]:
    """A suite that keeps the declared resource alive between attempts."""
    return {
        "scripts/retry_resource.gd": """
            extends Resource
            class_name RetryResource

            var value: int = 7
            """,
        "scenes/retry.tscn": """
            [gd_scene format=3]

            [node name="Retry" type="Node"]
            """,
        "resources/retry_settings.tres": """
            [gd_resource type="Resource" script_class="RetryResource" load_steps=2 format=3]

            [ext_resource type="Script" path="res://scripts/retry_resource.gd" id="1"]

            [resource]
            script = ExtResource("1")
            value = 7
            """,
        "test/retain_suite.gd": """
            extends GdToolsTest
            class_name RetainSuite

            const INTEGRATION := {
                "scene": "res://scenes/retry.tscn",
                "resources": {
                    "settings": "res://resources/retry_settings.tres"
                }
            }

            func test_retain() -> void:
                var state = _gd_tools_get_suite_state()
                var attempt := int(state.get("attempt", 0))
                state["attempt"] = attempt + 1
                var resource = get_test_context().get_resource("settings")
                assert_not_null(resource)
                if attempt == 0:
                    resource.set("value", 99)
                    state["retained"] = resource
                    assert_true(false, "retry once")
                else:
                    assert_eq(resource.get("value"), 7)
            """,
    }


def test_native_retry_isolates_retained_declared_resource(tmp_path, godot_bin):
    """A declared resource stays pristine even when a suite retains it."""
    project = _prepare_project(tmp_path, godot_bin, _retain_resource_files())

    _, result = _run_native(
        project,
        godot_bin,
        project / "test" / "retain_suite.gd",
        retries=1,
    )

    test = next(t for t in result.tests if t.name == "test_retain")
    assert test.status == "passed", test.diagnostics


def test_native_screenshot_failure_keeps_original_failure_message(
    tmp_path, godot_bin
):
    """An unwritable screenshot must not erase the real assertion message."""
    project = _prepare_project(
        tmp_path, godot_bin, _windowed_files("windowed", True)
    )
    blocker = (
        project
        / ".gd-tools"
        / "artifacts"
        / "integration"
        / "native"
        / "suite-0000.test_windowed.failure.png"
    )
    blocker.mkdir(parents=True)

    _, result = _run_native(
        project,
        godot_bin,
        project / "test" / "windowed_suite.gd",
    )
    _skip_without_windowed_support(result)

    test = next(t for t in result.tests if t.name == "test_windowed")
    assert test.status == "error"
    assert "windowed failure" in test.message, test.message
    assert "screenshot capture failed" in test.message.lower(), test.message


def _parameterized_signal_files() -> dict[str, str]:
    """Return a scene/suite fixture exercising parameterized context waits."""
    return {
        "scripts/parameterized_subject.gd": """
            extends Node
            class_name ParameterizedSubject

            signal pulse0
            signal pulse1(amount: int)
            signal pulse2(amount: int, label: String)

            func emit_pulse0_after_delay() -> void:
                await get_tree().create_timer(0.05).timeout
                pulse0.emit()

            func emit_pulse1_after_delay() -> void:
                await get_tree().create_timer(0.05).timeout
                pulse1.emit(42)

            func emit_pulse2_after_delay() -> void:
                await get_tree().create_timer(0.05).timeout
                pulse2.emit(42, "started")
        """,
        "scenes/parameterized_main.tscn": """
            [gd_scene load_steps=2 format=3]

            [ext_resource type="Script" path="res://scripts/parameterized_subject.gd" id="1"]

            [node name="Main" type="Node"]
            script = ExtResource("1")
        """,
        "test/parameterized_context_suite.gd": """
            extends GdToolsTest
            class_name ParameterizedContextSuite

            const INTEGRATION := {
                "scene": "res://scenes/parameterized_main.tscn",
                "tests": {
                    "test_context_wait_zero_arg_resolves": {},
                    "test_context_wait_one_arg_resolves": {},
                    "test_context_wait_multi_arg_resolves": {},
                    "test_context_wait_timeout_disconnects": {}
                }
            }

            func test_context_wait_zero_arg_resolves() -> void:
                var context = get_test_context()
                var root = context.get_scene_root()
                root.call("emit_pulse0_after_delay")
                assert_true(await context.wait_for_signal(root.pulse0, 1.0))

            func test_context_wait_one_arg_resolves() -> void:
                var context = get_test_context()
                var root = context.get_scene_root()
                root.call("emit_pulse1_after_delay")
                assert_true(await context.wait_for_signal(root.pulse1, 1.0))

            func test_context_wait_multi_arg_resolves() -> void:
                var context = get_test_context()
                var root = context.get_scene_root()
                root.call("emit_pulse2_after_delay")
                assert_true(await context.wait_for_signal(root.pulse2, 1.0))

            func test_context_wait_timeout_disconnects() -> void:
                var context = get_test_context()
                var root = context.get_scene_root()
                var received: bool = await context.wait_for_signal(root.pulse1, 0.1)
                assert_false(received)
                assert_true(root.get_signal_connection_list("pulse1").is_empty())
                clear_failures()
        """,
    }


def test_native_context_wait_for_signal_supports_parameterized_signals(
    tmp_path, godot_bin
):
    """Context waits resolve for 0/1/multi-arg signals and time out cleanly."""
    project = _prepare_project(
        tmp_path, godot_bin, _parameterized_signal_files()
    )

    _, result = _run_native(
        project,
        godot_bin,
        project / "test" / "parameterized_context_suite.gd",
    )

    assert result.status == "passed", result.tests
    for test in result.tests:
        assert test.status == "passed", (test.name, test.diagnostics)
    assert {test.name for test in result.tests} == {
        "test_context_wait_zero_arg_resolves",
        "test_context_wait_one_arg_resolves",
        "test_context_wait_multi_arg_resolves",
        "test_context_wait_timeout_disconnects",
    }


def _detached_queue_free_files() -> dict[str, str]:
    """Return a sync unit suite that queue_frees a detached node."""
    return {
        "test/detached_queue_free_suite.gd": """
            extends GdToolsTest
            class_name DetachedQueueFreeSuite

            func test_detached_queue_free_is_not_an_orphan() -> void:
                var detached := Node.new()
                detached.queue_free()
        """,
    }


def test_native_detached_queue_free_is_not_reported_as_orphan(
    tmp_path, godot_bin
):
    """A detached queued deletion gets a frame before orphan measurement."""
    project = _prepare_project(
        tmp_path, godot_bin, _detached_queue_free_files()
    )

    for strict_orphans in (False, True):
        _, result = _run_native(
            project,
            godot_bin,
            project / "test" / "detached_queue_free_suite.gd",
            strict_orphans=strict_orphans,
        )

        assert result.status == "passed", (strict_orphans, result.tests)
        [test] = result.tests
        assert test.status == "passed", (strict_orphans, test.diagnostics)
        assert "orphan_nodes_leaked" not in test.diagnostics
