"""E2E checks for the native snapshot-testing subsystem.

Mirrors the harness helpers from ``test_native_runtime.py`` (the repo
convention keeps each e2e module self-contained) and drives the
snapshot-related fixture suites through the native Godot runner.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from click.testing import CliRunner

from conftest import import_godot_project
from gd_tools.cli import cli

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


def _prepare_project(tmp_path: Path, godot_bin: str) -> Path:
    """Copy the clean fixture and import the native addon class cache."""
    project = tmp_path / "native_test_project"
    shutil.copytree(NATIVE_FIXTURE, project)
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


def _run_native_manifest(
    project: Path,
    godot_bin: str,
    manifest: dict,
    result_path: Path,
    *,
    events_path: Path | None = None,
    log_path: Path | None = None,
    extra_env: dict[str, str] | None = None,
):
    """Run the native Godot runner with optional event and log artifacts."""
    env = os.environ.copy()
    env.update(extra_env or {})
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


def _snapshot_manifest(
    project: Path,
    names: list[str],
    suite_name: str = "NativeSnapshotSerializerSuite",
    suite_path: str = "res://test/snapshot_serializer_suite.gd",
) -> dict:
    """Build a native manifest over a snapshot fixture suite."""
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


SERIALIZER_PASSING_METHODS = [
    "test_renders_primitives",
    "test_renders_arrays_multiline",
    "test_renders_empty_containers_compact",
    "test_sorts_dictionary_keys",
    "test_renders_nested_containers_indented",
    "test_render_is_deterministic_across_calls",
]

OBJECT_NODE_METHODS = [
    "test_renders_script_object_properties",
    "test_renders_object_without_script",
    "test_renders_node_tree_structure",
    "test_renders_node_without_script",
]

CYCLE_METHODS = [
    "test_renders_self_referencing_dictionary_as_ref",
    "test_renders_self_referencing_array_as_ref",
    "test_renders_object_cycle_as_ref",
    "test_cyclic_render_is_deterministic",
]

STORE_METHODS = [
    "test_write_creates_versioned_snapshot_file",
    "test_read_round_trips_stored_value",
    "test_read_missing_snapshot_reports_not_found",
    "test_read_malformed_snapshot_reports_error",
    "test_read_malformed_header_line_reports_clean_error",
    "test_read_missing_header_field_reports_clean_error",
]

ASSERT_METHODS = [
    "test_first_run_writes_and_passes",
    "test_multiple_auto_named_snapshots",
    "test_explicit_snapshot_name",
    "test_mismatch_fails_and_reports_diff",
    "test_io_error_fails_closed",
    "test_snapshot_name_with_separator_fails_cleanly",
    "test_parameterized_case_snapshots",
]


def _single_failure(payload: dict, name: str) -> dict:
    """Return the one failure recorded for a test entry."""
    for entry in payload["tests"]:
        if entry["name"] == name:
            failures = entry.get("failures", [])
            assert len(failures) == 1, (name, failures)
            return failures[0]
    pytest.fail(f"test {name} missing from results: {payload}")


def test_native_snapshot_serializer_renders_values(godot_bin, tmp_path):
    """The serializer renders primitives, arrays, and dicts canonically."""
    project = _prepare_project(tmp_path, godot_bin)
    result_path = tmp_path / "snapshot-serializer.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _snapshot_manifest(project, SERIALIZER_PASSING_METHODS),
        result_path,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert len(payload["tests"]) == len(SERIALIZER_PASSING_METHODS)
    for entry in payload["tests"]:
        assert entry["status"] == "passed", (entry["name"], entry["message"])


def test_native_snapshot_serializer_renders_objects_and_nodes(
    godot_bin, tmp_path
):
    """Tier 2/3: script objects dump declared properties; nodes dump trees."""
    project = _prepare_project(tmp_path, godot_bin)
    result_path = tmp_path / "snapshot-objects.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _snapshot_manifest(project, OBJECT_NODE_METHODS),
        result_path,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    for entry in payload["tests"]:
        assert entry["status"] == "passed", (entry["name"], entry["message"])


def test_native_snapshot_serializer_renders_cycles_as_refs(godot_bin, tmp_path):
    """Self-referencing containers and object cycles render as <ref>."""
    project = _prepare_project(tmp_path, godot_bin)
    result_path = tmp_path / "snapshot-cycles.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _snapshot_manifest(project, CYCLE_METHODS),
        result_path,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    for entry in payload["tests"]:
        assert entry["status"] == "passed", (entry["name"], entry["message"])


def _with_parameter_cases(manifest: dict) -> dict:
    """Attach preflight-style parameter metadata to the parameterized test."""
    for suite in manifest["suites"]:
        for test in suite["tests"]:
            if test["name"] == "test_parameterized_case_snapshots":
                test["parameters"] = {
                    "names": ["value"],
                    "values": [["alpha"], ["beta"]],
                }
    return manifest


def test_native_snapshot_assert_flow(godot_bin, tmp_path):
    """assert_snapshot writes on first run, matches later, and fails on drift."""
    project = _prepare_project(tmp_path, godot_bin)
    manifest = _with_parameter_cases(
        _snapshot_manifest(
            project,
            ASSERT_METHODS,
            suite_name="NativeSnapshotAssertSuite",
            suite_path="res://test/snapshot_assert_suite.gd",
        )
    )

    # Run 1: first-run snapshots are written and the tests still pass.
    first_path = tmp_path / "snapshot-assert-1.json"
    first = _run_native_manifest(project, godot_bin, manifest, first_path)
    assert first.returncode == 0, first.stdout + first.stderr
    first_payload = json.loads(first_path.read_text(encoding="utf-8"))
    for entry in first_payload["tests"]:
        assert entry["status"] == "passed", (entry["name"], entry["message"])

    written = {
        entry["name"]: entry.get("diagnostics", {}).get("snapshots_written", [])
        for entry in first_payload["tests"]
    }
    assert written["test_first_run_writes_and_passes"] == [
        "NativeSnapshotAssertSuite/test_first_run_writes_and_passes/"
        "test_first_run_writes_and_passes_1"
    ]
    snapshot_file = (
        project
        / ".gd-tools"
        / "snapshots"
        / "NativeSnapshotAssertSuite"
        / "test_first_run_writes_and_passes"
        / "test_first_run_writes_and_passes_1.snap"
    )
    assert snapshot_file.exists()
    content = snapshot_file.read_text(encoding="utf-8")
    assert content.startswith("# gd-tools snapshot v1\n")
    assert "\r" not in content

    # Run 2: stored snapshots match, nothing new is written.
    second_path = tmp_path / "snapshot-assert-2.json"
    second = _run_native_manifest(project, godot_bin, manifest, second_path)
    assert second.returncode == 0, second.stdout + second.stderr
    second_payload = json.loads(second_path.read_text(encoding="utf-8"))
    for entry in second_payload["tests"]:
        assert entry["status"] == "passed", (entry["name"], entry["message"])
        assert entry.get("diagnostics", {}).get("snapshots_written", []) == []
    # Every matching comparison is counted for the run summary.
    matched_total = sum(
        int(entry.get("diagnostics", {}).get("snapshots_matched", 0))
        for entry in second_payload["tests"]
    )
    assert matched_total >= 1, second_payload["tests"]

    # Run 3: a tampered stored snapshot fails its owning test.
    snapshot_file.write_text(
        content.replace('{\n  "a": 1\n}', '"tampered"'),
        encoding="utf-8",
        newline="\n",
    )
    third_path = tmp_path / "snapshot-assert-3.json"
    third = _run_native_manifest(project, godot_bin, manifest, third_path)
    assert third.returncode == 1, third.stdout + third.stderr
    third_payload = json.loads(third_path.read_text(encoding="utf-8"))
    entry = next(
        t
        for t in third_payload["tests"]
        if t["name"] == "test_first_run_writes_and_passes"
    )
    assert entry["status"] == "failed", (entry["message"],)
    failures = entry["diagnostics"]["failures"]
    assert len(failures) == 1
    assert failures[0]["assertion"] == "assert_snapshot"
    assert "the rendered output differs" in failures[0]["message"]
    assert '- "tampered"' in failures[0]["message"]
    assert "+ {" in failures[0]["message"]
    assert failures[0]["message"].index('- "tampered"') < failures[0][
        "message"
    ].index("+ {")


def test_native_snapshot_parallel_and_selection_compat(godot_bin, tmp_path):
    """Snapshots stay stable across subset runs and concurrent suite runs."""
    project = _prepare_project(tmp_path, godot_bin)
    assert_manifest = _with_parameter_cases(
        _snapshot_manifest(
            project,
            ASSERT_METHODS,
            suite_name="NativeSnapshotAssertSuite",
            suite_path="res://test/snapshot_assert_suite.gd",
        )
    )

    # Prime stored snapshots, then re-run only one selected test.
    primed_path = tmp_path / "snapshot-assert-prime.json"
    primed = _run_native_manifest(
        project, godot_bin, assert_manifest, primed_path
    )
    assert primed.returncode == 0, primed.stdout + primed.stderr
    subset_manifest = _snapshot_manifest(
        project,
        ["test_first_run_writes_and_passes"],
        suite_name="NativeSnapshotAssertSuite",
        suite_path="res://test/snapshot_assert_suite.gd",
    )
    subset_path = tmp_path / "snapshot-assert-subset.json"
    subset = _run_native_manifest(
        project, godot_bin, subset_manifest, subset_path
    )
    assert subset.returncode == 0, subset.stdout + subset.stderr
    subset_payload = json.loads(subset_path.read_text(encoding="utf-8"))
    assert len(subset_payload["tests"]) == 1
    assert subset_payload["tests"][0]["status"] == "passed", (
        subset_payload["tests"][0]["message"],
    )
    assert (
        subset_payload["tests"][0]["diagnostics"].get("snapshots_written", [])
        == []
    )

    # Concurrent suites in one project write disjoint snapshot directories.
    store_manifest = _snapshot_manifest(
        project,
        STORE_METHODS,
        suite_name="NativeSnapshotStoreSuite",
        suite_path="res://test/snapshot_store_suite.gd",
    )
    env = os.environ.copy()
    processes = []
    for label, manifest, result_name in (
        ("assert", assert_manifest, "snapshot-assert-parallel.json"),
        ("store", store_manifest, "snapshot-store-parallel.json"),
    ):
        result_path = tmp_path / result_name
        child_env = env.copy()
        child_env["GD_TOOLS_NATIVE_MANIFEST"] = str(
            result_path.with_suffix(".manifest.json")
        )
        child_env["GD_TOOLS_NATIVE_RESULT"] = str(result_path)
        result_path.with_suffix(".manifest.json").write_text(
            json.dumps(manifest), encoding="utf-8"
        )
        processes.append(
            (
                label,
                result_path,
                subprocess.Popen(
                    [
                        godot_bin,
                        "--headless",
                        "--path",
                        str(project),
                        "--script",
                        "res://addons/gd-tools-test/gd_tools_test_runner.gd",
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    env=child_env,
                ),
            )
        )
    for label, result_path, process in processes:
        stdout, stderr = process.communicate(timeout=60)
        assert process.returncode == 0, (label, stdout, stderr)
        payload = json.loads(result_path.read_text(encoding="utf-8"))
        for entry in payload["tests"]:
            assert entry["status"] == "passed", (
                label,
                entry["name"],
                entry["message"],
            )


def test_native_snapshot_update_flag_rewrites_mismatch(godot_bin, tmp_path):
    """--snapshot-update mode rewrites mismatches and reports them as updated."""
    project = _prepare_project(tmp_path, godot_bin)
    result_path = tmp_path / "snapshot-update.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _snapshot_manifest(
            project,
            ["test_update_mode_rewrites_mismatch"],
            suite_name="NativeSnapshotUpdateSuite",
            suite_path="res://test/snapshot_update_suite.gd",
        ),
        result_path,
        extra_env={"GD_TOOLS_SNAPSHOT_UPDATE": "1"},
    )

    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    entry = payload["tests"][0]
    assert entry["status"] == "passed", (entry["message"],)
    assert entry.get("diagnostics", {}).get("snapshots_updated", []) == [
        "NativeSnapshotUpdateSuite/test_update_mode_rewrites_mismatch/rewritten"
    ]
    snapshot_file = (
        project
        / ".gd-tools"
        / "snapshots"
        / "NativeSnapshotUpdateSuite"
        / "test_update_mode_rewrites_mismatch"
        / "rewritten.snap"
    )
    assert snapshot_file.exists()
    content = snapshot_file.read_text(encoding="utf-8")
    assert '"fresh"' in content
    assert '"stale"' not in content


def test_native_snapshot_store_round_trip(godot_bin, tmp_path):
    """The snapshot store writes versioned files and reads them back."""
    project = _prepare_project(tmp_path, godot_bin)
    result_path = tmp_path / "snapshot-store.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _snapshot_manifest(
            project,
            STORE_METHODS,
            suite_name="NativeSnapshotStoreSuite",
            suite_path="res://test/snapshot_store_suite.gd",
        ),
        result_path,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    for entry in payload["tests"]:
        assert entry["status"] == "passed", (entry["name"], entry["message"])


def test_native_snapshot_diff_direction_on_replacement_and_deletion(
    godot_bin, tmp_path
):
    """Diff lines mark stored lines as removed and rendered lines as added.

    A replaced line appears as `- <stored>` before `+ <rendered>`; a line
    present only in the stored snapshot is removed (`-`), never added.
    """
    project = _prepare_project(tmp_path, godot_bin)
    manifest = _snapshot_manifest(
        project,
        ["test_first_run_writes_and_passes"],
        suite_name="NativeSnapshotAssertSuite",
        suite_path="res://test/snapshot_assert_suite.gd",
    )
    snapshot_file = (
        project
        / ".gd-tools"
        / "snapshots"
        / "NativeSnapshotAssertSuite"
        / "test_first_run_writes_and_passes"
        / "test_first_run_writes_and_passes_1.snap"
    )

    def run_and_message(label):
        result_path = tmp_path / f"snapshot-diff-{label}.json"
        result = _run_native_manifest(project, godot_bin, manifest, result_path)
        assert result.returncode == 1, result.stdout + result.stderr
        payload = json.loads(result_path.read_text(encoding="utf-8"))
        entry = payload["tests"][0]
        assert entry["status"] == "failed", (entry["name"], entry["status"])
        failures = entry["diagnostics"]["failures"]
        assert len(failures) == 1, failures
        assert failures[0]["assertion"] == "assert_snapshot", failures[0]
        return failures[0]["message"]

    # Prime the stored snapshot, then replace its content with one line.
    prime_path = tmp_path / "snapshot-diff-prime.json"
    prime = _run_native_manifest(project, godot_bin, manifest, prime_path)
    assert prime.returncode == 0, prime.stdout + prime.stderr
    content = snapshot_file.read_text(encoding="utf-8")
    dict_block = '{\n  "a": 1\n}'
    assert dict_block in content, content
    snapshot_file.write_text(
        content.replace(dict_block, '"tampered"'),
        encoding="utf-8",
        newline="\n",
    )

    # Replacement: the stored line is removed before the rendered block.
    message = run_and_message("replacement")
    assert '- "tampered"' in message, message
    assert "+ {" in message, message
    assert message.index('- "tampered"') < message.index("+ {"), message

    # Deletion: stored-only lines are removals, rendered lines additions.
    snapshot_file.write_text(
        content.replace(dict_block, "[\n  1,\n  2,\n  3\n]"),
        encoding="utf-8",
        newline="\n",
    )
    message = run_and_message("deletion")
    assert "-   2," in message, message
    assert "+   2," not in message, message
    assert '+   "a": 1' in message, message
    assert '-   "a": 1' not in message, message
    assert message.index("- [") < message.index("+ {"), message


GODOT_TYPES_METHODS = [
    "test_renders_string_name_and_node_path",
    "test_renders_vector_types",
    "test_renders_rect_aabb_plane_basis_quaternion",
    "test_renders_transform_projection_and_color",
    "test_renders_opaque_engine_refs",
    "test_renders_all_packed_arrays",
    "test_escapes_carriage_return",
    "test_sorts_dictionary_keys_by_type_then_text",
    "test_renders_scriptless_node_spatial_properties",
    "test_renders_scriptless_resource_properties",
]

CHECK_MODE_METHODS = [
    "test_check_mode_fails_missing_snapshot",
    "test_check_mode_accepts_existing_snapshot",
]


def test_native_snapshot_serializer_godot_types(godot_bin, tmp_path):
    """Every Godot built-in type renders into deterministic canonical text."""
    project = _prepare_project(tmp_path, godot_bin)
    result_path = tmp_path / "snapshot-godot-types.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _snapshot_manifest(
            project,
            GODOT_TYPES_METHODS,
            suite_name="NativeSnapshotGodotTypesSuite",
            suite_path="res://test/snapshot_godot_types_suite.gd",
        ),
        result_path,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert len(payload["tests"]) == len(GODOT_TYPES_METHODS)
    for entry in payload["tests"]:
        assert entry["status"] == "passed", (entry["name"], entry["message"])


def test_native_snapshot_check_mode(godot_bin, tmp_path):
    """Check mode fails a missing snapshot and never creates the file."""
    project = _prepare_project(tmp_path, godot_bin)
    result_path = tmp_path / "snapshot-check-mode.json"
    result = _run_native_manifest(
        project,
        godot_bin,
        _snapshot_manifest(
            project,
            CHECK_MODE_METHODS,
            suite_name="NativeSnapshotCheckModeSuite",
            suite_path="res://test/snapshot_check_mode_suite.gd",
        ),
        result_path,
        extra_env={"GD_TOOLS_SNAPSHOT_CHECK": "1"},
    )

    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    for entry in payload["tests"]:
        assert entry["status"] == "passed", (entry["name"], entry["message"])

    missing = (
        project
        / ".gd-tools"
        / "snapshots"
        / "NativeSnapshotCheckModeSuite"
        / "test_check_mode_fails_missing_snapshot"
        / "missing.snap"
    )
    assert not missing.exists()


def test_cli_ci_check_mode_fails_missing_snapshot(
    godot_bin, tmp_path, monkeypatch
):
    """CI=true enables check mode at the CLI; --snapshot-update overrides it."""
    project = _prepare_project(tmp_path, godot_bin)
    (project / "gd-tools.toml").write_text(
        "[godot]\nbinary = '" + godot_bin + "'\n[test]\ntest_dirs = ['test']\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(project)
    args = [
        "test",
        "--suite",
        "NativeSnapshotAssertSuite",
        "--test",
        "test_first_run_writes_and_passes",
        "--timeout",
        "30",
    ]
    snapshots_dir = project / ".gd-tools" / "snapshots"

    # CI=true implies check mode: a missing snapshot fails and is not written.
    result = CliRunner().invoke(cli, args, env={"CI": "true"})
    assert result.exit_code == 1, result.output
    assert not list(snapshots_dir.rglob("*.snap"))

    # --snapshot-update wins over the implicit CI check mode.
    result = CliRunner().invoke(
        cli, args + ["--snapshot-update"], env={"CI": "true"}
    )
    assert result.exit_code == 0, result.output
    assert list(snapshots_dir.rglob("*.snap"))


ROUND_TRIP_METHOD = "test_snapshot_round_trip_for_godot_types"
ROUND_TRIP_SNAPSHOT_COUNT = 35


def test_native_snapshot_godot_types_round_trip(godot_bin, tmp_path):
    """Godot type baselines are written once, then matched byte-for-byte."""
    project = _prepare_project(tmp_path, godot_bin)
    manifest = _snapshot_manifest(
        project,
        [ROUND_TRIP_METHOD],
        suite_name="NativeSnapshotGodotTypesSuite",
        suite_path="res://test/snapshot_godot_types_suite.gd",
    )

    first_path = tmp_path / "snapshot-godot-types-round-trip-1.json"
    first = _run_native_manifest(project, godot_bin, manifest, first_path)
    assert first.returncode == 0, first.stdout + first.stderr
    first_payload = json.loads(first_path.read_text(encoding="utf-8"))
    entry = first_payload["tests"][0]
    assert entry["status"] == "passed", (entry["name"], entry["message"])
    written = entry.get("diagnostics", {}).get("snapshots_written", [])
    assert len(written) == ROUND_TRIP_SNAPSHOT_COUNT, written

    snapshot_dir = (
        project
        / ".gd-tools"
        / "snapshots"
        / "NativeSnapshotGodotTypesSuite"
        / ROUND_TRIP_METHOD
    )
    files = sorted(snapshot_dir.glob("*.snap"))
    assert len(files) == ROUND_TRIP_SNAPSHOT_COUNT, files
    for path in files:
        content = path.read_text(encoding="utf-8")
        assert content.startswith("# gd-tools snapshot v1\n"), path
        assert "\r" not in content, path
    assert "Vector2(1.0, 2.0)" in (snapshot_dir / "vector2.snap").read_text(
        encoding="utf-8"
    )

    second_path = tmp_path / "snapshot-godot-types-round-trip-2.json"
    second = _run_native_manifest(project, godot_bin, manifest, second_path)
    assert second.returncode == 0, second.stdout + second.stderr
    second_payload = json.loads(second_path.read_text(encoding="utf-8"))
    entry = second_payload["tests"][0]
    assert entry["status"] == "passed", (entry["name"], entry["message"])
    diagnostics = entry.get("diagnostics", {})
    assert diagnostics.get("snapshots_written", []) == [], diagnostics
    assert (
        diagnostics.get("snapshots_matched", 0) == ROUND_TRIP_SNAPSHOT_COUNT
    ), diagnostics
