"""Opt-in benchmark for runner frame-stall and event-stream overhead.

Run with
``GD_TOOLS_RUN_BENCHMARK=1 pytest tests/performance/test_runner_stall_benchmark.py -s``.
The benchmark generates a deterministic headless unit project with 200
synchronous tests by default (override with ``GD_TOOLS_BENCHMARK_STALL_TESTS``),
invokes the native runner directly with an NDJSON event path, and asserts the
exact ``run_started`` + ``test_started``/``test_finished`` pairs +
``run_finished`` sequence (402 events), ``passed`` status, and 200 test
results. It reports elapsed seconds, microseconds per test, and tests per
second. Like the other native benchmarks it has no wall-clock pass/fail
assertion: measurements are evidence for
``conductor/tracks/.../verification/phase-5.md`` and ``benchmarks.md``.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(
        os.environ.get("GD_TOOLS_RUN_BENCHMARK") != "1",
        reason="set GD_TOOLS_RUN_BENCHMARK=1 to run the performance benchmark",
    ),
    pytest.mark.usefixtures("godot_bin"),
]

TEST_COUNT = 200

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


def _suite_source(test_count: int) -> str:
    """Return one deterministic suite containing only synchronous tests."""
    parts = ["extends GdToolsTest\n", "class_name RunnerStallSuite\n"]
    for index in range(test_count):
        parts.append(
            f"\nfunc test_sync_{index:04d}() -> void:\n"
            "\tassert_eq(1 + 1, 2)\n"
        )
    return "".join(parts)


def _prepare_project(project: Path, godot_bin: str, test_count: int) -> None:
    """Create, populate, and import a deterministic benchmark project."""
    shutil.copytree(NATIVE_FIXTURE, project)
    shutil.copytree(NATIVE_ADDON, project / "addons" / "gd-tools-test")
    coverage_addon = project / "addons" / "gd-tools-coverage"
    coverage_addon.mkdir(parents=True, exist_ok=True)
    shutil.copy2(COVERAGE_CORE, coverage_addon / "coverage_core.gd")
    shutil.rmtree(project / "test")
    (project / "test").mkdir()
    (project / "test" / "stall_suite.gd").write_text(
        _suite_source(test_count),
        encoding="utf-8",
    )
    importing = subprocess.run(
        [godot_bin, "--headless", "--path", str(project), "--import"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
    )
    assert importing.returncode == 0, importing.stdout + importing.stderr


def test_runner_stall_benchmark(tmp_path, godot_bin, record_property):
    """Measure synchronous-test throughput with one persistent event handle."""
    test_count = int(
        os.environ.get("GD_TOOLS_BENCHMARK_STALL_TESTS", TEST_COUNT)
    )
    project = tmp_path / "runner_stall_project"
    _prepare_project(project, godot_bin, test_count)

    manifest_path = tmp_path / "runner_stall.manifest.json"
    result_path = tmp_path / "runner_stall.result.json"
    events_path = tmp_path / "runner_stall.events.ndjson"
    manifest = {
        "protocol_version": 4,
        "project_root": str(project),
        "runtime": "native",
        "suites": [
            {
                "name": "RunnerStallSuite",
                "path": "res://test/stall_suite.gd",
                "tests": [
                    {"name": f"test_sync_{index:04d}"}
                    for index in range(test_count)
                ],
            }
        ],
        "coverage": {"enabled": False},
    }
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    env = os.environ.copy()
    env["GD_TOOLS_NATIVE_MANIFEST"] = str(manifest_path)
    env["GD_TOOLS_NATIVE_RESULT"] = str(result_path)
    env["GD_TOOLS_NATIVE_EVENTS"] = str(events_path)

    started = time.perf_counter()
    completed = subprocess.run(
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
        timeout=300,
    )
    elapsed = time.perf_counter() - started
    assert completed.returncode == 0, completed.stdout + completed.stderr

    events = [
        json.loads(line)
        for line in events_path.read_text(encoding="utf-8").splitlines()
    ]
    assert events[0]["event"] == "run_started"
    assert events[-1]["event"] == "run_finished"
    assert [event["event"] for event in events] == (
        ["run_started"]
        + ["test_started", "test_finished"] * test_count
        + ["run_finished"]
    )
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["status"] == "passed"
    assert len(payload["tests"]) == test_count

    measurements = {
        "tests": test_count,
        "events": len(events),
        "elapsed_seconds": round(elapsed, 6),
        "microseconds_per_test": round(elapsed * 1_000_000 / test_count, 1),
        "tests_per_second": round(test_count / elapsed, 1),
    }
    for key, value in measurements.items():
        record_property(key, value)
    print("runner stall benchmark:", json.dumps(measurements, sort_keys=True))
