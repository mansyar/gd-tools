"""End-to-end tests for batched native workers and suite isolation.

These exercise the real CLI against a Godot project: ``ISOLATED = true`` and
integration suites stay isolated while compatible unit suites share a batch,
``--isolate=suite`` forces one process per suite, sharded runs keep batched
artifact parity, and ``--exitfirst`` stops dispatching queued batches while
in-flight work drains.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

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

_PASS_SUITE = """\
extends GdToolsTest

class_name {cls}
{marker}

func test_ok() -> void:
\tassert_true(true, "always passes")
"""

_FAIL_SUITE = """\
extends GdToolsTest

class_name {cls}

func test_fail() -> void:
\tassert_true(false, "intentional failure for exit-first batching")
"""

_INTEGRATION_SUITE = """\
extends GdToolsTest

class_name IntegrationE2ESuite

const INTEGRATION := {
\t"scene": "res://scenes/doubler_scene.tscn",
}

func test_scene_is_attached() -> void:
\tvar context = get_test_context()
\tassert_not_null(context.get_scene_root())
\tassert_eq(context.get_scene_root().scene_ping(), "scene")
"""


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


def _base_env(godot_bin: str) -> dict[str, str]:
    import os

    env = dict(os.environ)
    env["GODOT_BIN"] = godot_bin
    env["GD_TOOLS_NO_UPDATE_CHECK"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    inherited_pythonpath = env.get("PYTHONPATH")
    env["PYTHONPATH"] = (
        f"{SRC_DIR}{os.pathsep}{inherited_pythonpath}"
        if inherited_pythonpath
        else str(SRC_DIR)
    )
    return env


def _run_cli(
    args: list[str], project: Path, godot_bin: str
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        _gd_tools_command() + args,
        cwd=project,
        env=_base_env(godot_bin),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=180,
    )


def _prepare_project(
    tmp_path: Path,
    godot_bin: str,
    files: dict[str, str],
    *,
    directory: str = "isolate_project",
) -> Path:
    project = tmp_path / directory
    shutil.copytree(NATIVE_FIXTURE, project)
    shutil.rmtree(project / "test", ignore_errors=True)
    shutil.copytree(
        NATIVE_ADDON, project / "addons" / "gd-tools-test", dirs_exist_ok=True
    )
    (project / "addons" / "gd-tools-coverage").mkdir(
        parents=True, exist_ok=True
    )
    shutil.copy2(
        COVERAGE_CORE,
        project / "addons" / "gd-tools-coverage" / "coverage_core.gd",
    )
    for rel, body in files.items():
        target = project / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")
    result = _run_cli(["init", "--non-interactive"], project, godot_bin)
    assert result.returncode == 0, result.stdout + result.stderr
    return project


def _junit_class_names(path: Path) -> set[str]:
    root = ET.parse(path).getroot()
    return {
        case.attrib["classname"]
        for case in root.iter("testcase")
        if "classname" in case.attrib
    }


def _only_run_dir(project: Path) -> Path:
    artifacts_root = project / ".gd-tools" / "artifacts"
    run_dirs = [d for d in artifacts_root.iterdir() if d.is_dir()]
    assert len(run_dirs) == 1, sorted(p.name for p in artifacts_root.iterdir())
    return run_dirs[0]


def _artifact_index(project: Path) -> dict:
    run_dir = _only_run_dir(project)
    return json.loads((run_dir / "artifacts.json").read_text(encoding="utf-8"))


def _resolve(project: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else project / path


def _assert_per_suite_artifacts(
    project: Path, expected_names: list[str]
) -> None:
    payload = _artifact_index(project)
    entries = payload["suites"]
    assert [entry["suite"] for entry in entries] == expected_names
    run_dir = _only_run_dir(project)
    native_dir = run_dir / "native"
    assert not list(native_dir.glob("batch-*"))
    for entry, suite_name in zip(entries, expected_names):
        for key in ("manifest", "result", "events", "log"):
            assert key in entry, (suite_name, key, entry)
            assert _resolve(project, entry[key]).is_file()
        result = json.loads(
            _resolve(project, entry["result"]).read_text(encoding="utf-8")
        )
        assert [test["suite"] for test in result["tests"]] == [suite_name]
        events = [
            json.loads(line)
            for line in _resolve(project, entry["events"])
            .read_text(encoding="utf-8")
            .splitlines()
            if line.strip()
        ]
        assert any(
            event.get("event") == "run_started"
            and event.get("suite") == suite_name
            for event in events
        )
        assert any(
            event.get("event") == "test_finished"
            and event.get("suite") == suite_name
            for event in events
        )
        assert events[-1].get("event") == "run_finished"


def test_batched_units_isolated_markers_and_integration_suite_run_together(
    tmp_path: Path, godot_bin: str
) -> None:
    files = {
        "test/unit_batch_01.gd": _PASS_SUITE.format(
            cls="UnitBatchE2E01", marker=""
        ),
        "test/unit_batch_02.gd": _PASS_SUITE.format(
            cls="UnitBatchE2E02", marker=""
        ),
        "test/unit_batch_03.gd": _PASS_SUITE.format(
            cls="UnitBatchE2E03", marker=""
        ),
        "test/isolated_marker_suite.gd": _PASS_SUITE.format(
            cls="IsolatedMarkerSuite", marker="const ISOLATED = true"
        ),
        "test/integration_suite.gd": _INTEGRATION_SUITE,
    }
    project = _prepare_project(tmp_path, godot_bin, files)

    result = _run_cli(
        ["--verbose", "test", "--junit-xml", "iso.xml"], project, godot_bin
    )

    assert result.returncode == 0, result.stdout + result.stderr
    output = result.stdout + result.stderr
    normalized = " ".join(output.split())
    assert "Batch layout:" in normalized
    assert "isolated 0 [IntegrationE2ESuite]" in normalized
    assert "isolated 1 [IsolatedMarkerSuite]" in normalized
    assert (
        "batch 2 [UnitBatchE2E01, UnitBatchE2E02, UnitBatchE2E03]" in normalized
    )
    assert _junit_class_names(project / "iso.xml") == {
        "IntegrationE2ESuite",
        "IsolatedMarkerSuite",
        "UnitBatchE2E01",
        "UnitBatchE2E02",
        "UnitBatchE2E03",
    }
    _assert_per_suite_artifacts(
        project,
        [
            "IntegrationE2ESuite",
            "IsolatedMarkerSuite",
            "UnitBatchE2E01",
            "UnitBatchE2E02",
            "UnitBatchE2E03",
        ],
    )


def test_isolate_suite_flag_forces_each_suite_into_own_worker(
    tmp_path: Path, godot_bin: str
) -> None:
    files = {
        f"test/isolate_flag_{i:02d}.gd": _PASS_SUITE.format(
            cls=f"IsolateFlagE2E{i:02d}", marker=""
        )
        for i in range(1, 5)
    }
    project = _prepare_project(
        tmp_path, godot_bin, files, directory="isolate_flag_project"
    )

    result = _run_cli(
        [
            "--verbose",
            "test",
            "--isolate=suite",
            "--junit-xml",
            "isoflag.xml",
        ],
        project,
        godot_bin,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    output = result.stdout + result.stderr
    for index, suite_name in enumerate(
        [
            "IsolateFlagE2E01",
            "IsolateFlagE2E02",
            "IsolateFlagE2E03",
            "IsolateFlagE2E04",
        ]
    ):
        assert f"isolated {index} [{suite_name}]" in output
    assert _junit_class_names(project / "isoflag.xml") == {
        f"IsolateFlagE2E{i:02d}" for i in range(1, 5)
    }
    _assert_per_suite_artifacts(
        project, [f"IsolateFlagE2E{i:02d}" for i in range(1, 5)]
    )


def test_sharded_batched_units_keep_suite_identity_and_artifacts(
    tmp_path: Path, godot_bin: str
) -> None:
    files = {
        f"test/shard_batch_suite_{i:02d}.gd": _PASS_SUITE.format(
            cls=f"ShardBatchSuite{i:02d}", marker=""
        )
        for i in range(1, 31)
    }
    project = _prepare_project(
        tmp_path, godot_bin, files, directory="sharded_batch_project"
    )

    result = _run_cli(
        ["test", "--shard", "1/2", "--junit-xml", "shard.xml"],
        project,
        godot_bin,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Running shard 1/2 (15 of 30 suites)" in result.stdout
    expected = [f"ShardBatchSuite{i:02d}" for i in range(1, 31, 2)]
    assert _junit_class_names(project / "shard.xml") == set(expected)
    _assert_per_suite_artifacts(project, expected)


def test_exitfirst_stops_remaining_batches_and_drains_inflight(
    tmp_path: Path, godot_bin: str
) -> None:
    files = {}
    for i in range(1, 21):
        if i == 3:
            files[f"test/fail_batch_suite_{i:02d}.gd"] = _FAIL_SUITE.format(
                cls=f"FailBatchSuite{i:02d}"
            )
        else:
            files[f"test/fail_batch_suite_{i:02d}.gd"] = _PASS_SUITE.format(
                cls=f"FailBatchSuite{i:02d}", marker=""
            )
    project = _prepare_project(
        tmp_path, godot_bin, files, directory="exitfirst_batch_project"
    )

    result = _run_cli(
        [
            "test",
            "--exitfirst",
            "--parallel",
            "1",
            "--junit-xml",
            "ef.xml",
        ],
        project,
        godot_bin,
    )

    assert result.returncode == 1, result.stdout + result.stderr
    assert (
        "Stopped early: fail-fast after suite FailBatchSuite03 "
        "(8 of 20 suites skipped)" in result.stdout
    )
    names = [f"FailBatchSuite{i:02d}" for i in range(1, 21)]
    assert _junit_class_names(project / "ef.xml") == set(names)
    payload = _artifact_index(project)
    entries = payload["suites"]
    assert [entry["suite"] for entry in entries] == names
    assert [entry.get("fail_fast") for entry in entries] == [
        *([None] * 12),
        *(["skipped"] * 8),
    ]
    assert all("manifest" in entry for entry in entries[:12])
    assert all("manifest" not in entry for entry in entries[12:])
