"""Opt-in deterministic multi-suite batching benchmark.

Run with ``GD_TOOLS_RUN_BENCHMARK=1 pytest tests/performance/test_native_batching_benchmark.py -s``.
The benchmark generates a deterministic synthetic project with 100 headless
unit suites (override with ``GD_TOOLS_BENCHMARK_SUITES``; default 12-suite
batches mean 9 worker processes on a 20-CPU host), then runs the native test
CLI twice under ``--no-exit-code``: a cold run (populates import/preflight
caches) and a warm run. It reports wall-clock time plus the number of distinct
Godot process IDs observed while each run was active (polled every 0.03s).

Like the other native performance benchmarks it is excluded from the default
suite because process-spawn-heavy timings are noisy on shared CI workers.
There is deliberately no wall-clock pass/fail assertion: the measurements are
evidence for ``conductor/tracks/.../verification/benchmarks.md`` (the command
still exits non-zero if the CLI run itself fails).
"""

from __future__ import annotations

import csv
import io
import json
import os
import shutil
import subprocess
import sys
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

SUITE_COUNT = 100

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


SRC_DIR = Path(__file__).resolve().parents[2] / "src"


def _cli_command() -> list[str]:
    """Run this checkout's package, falling back to an installed CLI."""
    if (SRC_DIR / "gd_tools").is_dir():
        return [sys.executable, "-m", "gd_tools"]
    bin_dir = Path(sys.executable).parent
    for name in ("gd-tools.exe", "gd-tools"):
        candidate = bin_dir / name
        if candidate.exists():
            return [str(candidate)]
    return [sys.executable, "-m", "gd_tools"]


def _environment(godot_bin: str) -> dict[str, str]:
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
    return env


def _suite_source(index: int) -> str:
    """Return one deterministic synthetic headless unit suite."""
    suite_name = f"BatchBenchSuite{index:03d}"
    return (
        "extends GdToolsTest\n\n"
        f"class_name {suite_name}\n\n"
        "func test_alpha() -> void:\n"
        "    assert_eq(1 + 1, 2)\n\n"
        "func test_beta() -> void:\n"
        "    assert_true(true)\n"
    )


def generate_batch_fixture(project: Path, godot_bin: str) -> Path:
    """Create and initialize a deterministic project with synthetic suites."""
    suite_count = int(os.environ.get("GD_TOOLS_BENCHMARK_SUITES", SUITE_COUNT))
    shutil.copytree(NATIVE_FIXTURE, project)
    shutil.copytree(NATIVE_ADDON, project / "addons" / "gd-tools-test")
    coverage_addon = project / "addons" / "gd-tools-coverage"
    coverage_addon.mkdir(parents=True, exist_ok=True)
    shutil.copy2(COVERAGE_CORE, coverage_addon / "coverage_core.gd")

    shutil.rmtree(project / "test")
    (project / "test").mkdir()
    for index in range(suite_count):
        (project / "test" / f"bench_{index:03d}_suite.gd").write_text(
            _suite_source(index),
            encoding="utf-8",
        )

    result = subprocess.run(
        [*_cli_command(), "init", "--non-interactive"],
        cwd=project,
        env=_environment(godot_bin),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return project


def _matching_pids(image_name: str, project: Path | None = None) -> set[int]:
    """Return currently running PIDs whose executable matches ``image_name``.

    When psutil is available (it is used only by this opt-in benchmark, never
    by the product), filter to runner processes for ``project`` so unrelated
    Godot windows on a developer machine are not counted. Without psutil fall
    back to counting every matching executable name.
    """
    try:
        import psutil
    except ImportError:
        psutil = None
    if psutil is not None:
        runner_name = "gd_tools_test_runner.gd"
        project_text = str(project) if project is not None else None
        pids: set[int] = set()
        for proc in psutil.process_iter(["pid", "name"]):
            try:
                if (proc.info["name"] or "").lower() != image_name.lower():
                    continue
                command_line = " ".join(proc.cmdline())
                if runner_name not in command_line:
                    continue
                if project_text and project_text not in command_line:
                    continue
                pids.add(int(proc.info["pid"]))
            except (
                psutil.NoSuchProcess,
                psutil.AccessDenied,
                psutil.ZombieProcess,
            ):
                continue
        return pids
    if os.name == "nt":
        completed = subprocess.run(
            [
                "tasklist",
                "/FI",
                f"IMAGENAME eq {image_name}",
                "/FO",
                "CSV",
                "/NH",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
        pids: set[int] = set()
        for row in csv.reader(io.StringIO(completed.stdout)):
            if len(row) < 2 or row[0].upper() == "INFO:":
                continue
            try:
                pids.add(int(row[1]))
            except ValueError:
                continue
        return pids
    completed = subprocess.run(
        ["ps", "-eo", "pid=,comm="],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=10,
    )
    pids = set()
    for line in completed.stdout.splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) != 2:
            continue
        pid_text, name = parts
        if Path(name.strip()).name.lower() == image_name.lower():
            try:
                pids.add(int(pid_text))
            except ValueError:
                continue
    return pids


def run_measured(
    project: Path, godot_bin: str, extra: list[str] | None = None
) -> dict[str, object]:
    """Run the CLI while polling for distinct Godot process IDs."""
    command = [
        *_cli_command(),
        "--quiet",
        "test",
        "--no-exit-code",
        *(extra or []),
    ]
    image_name = Path(godot_bin).name
    observed_pids: set[int] = set()
    started = time.perf_counter()
    process = subprocess.Popen(
        command,
        cwd=project,
        env=_environment(godot_bin),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    try:
        while process.poll() is None:
            observed_pids.update(_matching_pids(image_name, project))
            time.sleep(0.03)
        stdout, stderr = process.communicate(timeout=30)
    finally:
        if process.poll() is None:
            process.kill()
            process.communicate()
    elapsed = time.perf_counter() - started
    assert process.returncode == 0, stdout + stderr
    return {
        "command": command,
        "elapsed_seconds": round(elapsed, 4),
        "observed_godot_processes": len(observed_pids),
        "suite_count": int(
            os.environ.get("GD_TOOLS_BENCHMARK_SUITES", SUITE_COUNT)
        ),
        "stdout": stdout,
        "stderr": stderr,
    }


@pytest.fixture()
def batching_benchmark_project(tmp_path, godot_bin) -> Path:
    """Generate the deterministic synthetic benchmark project."""
    project = tmp_path / "native_batching_benchmark"
    return generate_batch_fixture(project, godot_bin)


def test_multi_suite_batching_benchmark(batching_benchmark_project, godot_bin):
    """Record wall time and Godot process count for the synthetic suites.

    The first run measures a cold project (including import and preflight cache
    population); the second measures the steady-state run with those caches
    warm. Neither number is asserted, so the benchmark never gates CI on
    wall-clock timing.
    """
    for label in ("cold", "warm"):
        measurement = run_measured(batching_benchmark_project, godot_bin)
        measurement.pop("command")
        measurement.pop("stdout")
        measurement.pop("stderr")
        measurement["run"] = label
        print("batching benchmark:", json.dumps(measurement, sort_keys=True))
