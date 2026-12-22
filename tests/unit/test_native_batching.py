"""Unit tests for batched native suite scheduling, splitting, and retries."""

import itertools
import json
import random
import subprocess
import threading
from pathlib import Path
from unittest.mock import patch

import pytest

from gd_tools.native_test.artifacts import NativeArtifactLayout
from gd_tools.native_test.discovery import discover_native_suites
from gd_tools.native_test.orchestrator import (
    DEFAULT_BATCH_SIZE,
    default_worker_count,
    plan_native_batches,
    run_native_tests,
)
from gd_tools.native_test.protocol import (
    NativeCoverage,
    NativeExecutionMode,
    NativeSuite,
    NativeSuiteIntegration,
    NativeTest,
)

pytestmark = pytest.mark.unit

_PIDS = itertools.count(5000)


class _FakeProcess:
    def __init__(self, command, env, runner):
        self.args = command
        self.pid = next(_PIDS)
        self.returncode = None
        self._env = env
        self._runner = runner
        self._timed_out = False

    def poll(self):
        return self.returncode

    def communicate(self, timeout=None):
        if self._timed_out:
            return "", ""
        try:
            result = self._runner(self.args, env=self._env, timeout=timeout)
        except BaseException:
            self._timed_out = True
            self.returncode = -9
            raise
        self.returncode = result.returncode
        return result.stdout, result.stderr


def _spawn_adapter(runner):
    def fake_spawn(command, *, env, registry, abort_event=None):
        process = _FakeProcess(command, env, runner)
        registry.add(process)
        if abort_event is not None and abort_event.is_set():
            registry.remove(process)
            process.returncode = -9
        return process

    return fake_spawn


def _spawn_patch(runner):
    return patch(
        "gd_tools.native_test.orchestrator._spawn_process",
        side_effect=_spawn_adapter(runner),
    )


def _suite(
    name: str,
    *,
    tests: list[str] | None = None,
    isolated: bool = False,
    integration_declared: bool = False,
    integration: NativeSuiteIntegration | None = None,
) -> NativeSuite:
    return NativeSuite(
        name=name,
        path=f"res://test/{name.lower()}_test.gd",
        tests=[NativeTest(name=item) for item in (tests or ["test_example"])],
        isolated=isolated,
        integration_declared=integration_declared,
        integration=integration,
    )


def _manifest(env):
    return json.loads(Path(env["GD_TOOLS_NATIVE_MANIFEST"]).read_text("utf-8"))


def _write_runner_outputs(
    env,
    *,
    test_statuses=None,
    result_status=None,
    returncode=None,
    events=True,
    log_text="godot log line\n",
    coverage_payload=None,
    reverse=False,
    result_text=None,
):
    manifest = _manifest(env)
    suites = manifest["suites"]
    test_statuses = test_statuses or {}
    tests = []
    for suite in suites:
        suite_name = suite["name"]
        test_name = (
            suite.get("tests", [{}])[0].get("name", "test_example")
            if suite.get("tests")
            else "test_example"
        )
        tests.append(
            {
                "suite": suite_name,
                "name": test_name,
                "status": test_statuses.get(suite_name, "passed"),
                "duration_seconds": 0.01,
                "attempts": 1,
            }
        )
    if reverse:
        tests.reverse()
    if result_status is None:
        statuses = [test["status"] for test in tests]
        if "error" in statuses:
            result_status = "error"
        elif any(
            status in {"failed", "timeout", "crashed"} for status in statuses
        ):
            result_status = "failed"
        else:
            result_status = "passed"

    result_path = Path(env["GD_TOOLS_NATIVE_RESULT"])
    result_path.parent.mkdir(parents=True, exist_ok=True)
    if result_text is not None:
        result_path.write_text(result_text, encoding="utf-8")
    else:
        result_path.write_text(
            json.dumps(
                {
                    "protocol_version": 4,
                    "run_id": env.get("GD_TOOLS_NATIVE_RUN_ID", "run"),
                    "status": result_status,
                    "tests": tests,
                }
            ),
            encoding="utf-8",
        )

    events_path = env.get("GD_TOOLS_NATIVE_EVENTS")
    if events and events_path:
        suite_override = env.get("GD_TOOLS_SUITE_NAME") or ""
        runner_suite = suite_override
        if not runner_suite and len(suites) == 1:
            runner_suite = suites[0]["name"]
        worker_slot = int(env.get("GD_TOOLS_WORKER_SLOT", "0") or 0)
        event_rows = [
            {
                "event": "run_started",
                "protocol_version": 4,
                "suite": runner_suite,
                "worker_slot": worker_slot,
            }
        ]
        for test in tests:
            event_rows.append(
                {
                    "event": "test_started",
                    "suite": test["suite"],
                    "name": test["name"],
                    "worker_slot": worker_slot,
                }
            )
            event_rows.append(
                {
                    "event": "test_finished",
                    "suite": test["suite"],
                    "name": test["name"],
                    "status": test["status"],
                    "attempts": 1,
                    "worker_slot": worker_slot,
                }
            )
        event_rows.append(
            {
                "event": "run_finished",
                "protocol_version": 4,
                "suite": runner_suite,
                "worker_slot": worker_slot,
                "status": result_status,
            }
        )
        Path(events_path).write_text(
            "".join(json.dumps(row) + "\n" for row in event_rows),
            encoding="utf-8",
        )

    log_path = env.get("GD_TOOLS_NATIVE_LOG")
    if log_path and log_text is not None:
        Path(log_path).write_text(log_text, encoding="utf-8")

    coverage = manifest.get("coverage") or {}
    if coverage_payload is not None and coverage.get("enabled"):
        output_path = coverage.get("output_path")
        if output_path:
            Path(output_path).write_text(
                json.dumps(coverage_payload), encoding="utf-8"
            )

    if returncode is None:
        returncode = {"passed": 0, "failed": 1, "error": 2, "cancelled": 1}[
            result_status
        ]
    return subprocess.CompletedProcess(
        [], returncode, "stdout-line\n", "stderr-line\n"
    )


def _standard_runner(command, *, env, timeout=None):
    return _write_runner_outputs(env)


def _layout(tmp_path, run_id="batch-run"):
    return NativeArtifactLayout.create(tmp_path, run_id)


def test_default_worker_count_formula_and_edges():
    assert DEFAULT_BATCH_SIZE == 12
    assert default_worker_count(0) == 1
    assert default_worker_count(1) == 1
    assert default_worker_count(8, batch_size=8, cpu_count=20) == 1
    assert default_worker_count(9, batch_size=8, cpu_count=20) == 2
    assert default_worker_count(100, batch_size=8, cpu_count=20) == 13
    assert default_worker_count(100, batch_size=8, cpu_count=2) == 2
    assert default_worker_count(100, batch_size=8, cpu_count=1) == 1
    assert default_worker_count(4, batch_size=8, cpu_count=0) == 1
    with pytest.raises(ValueError, match="batch_size"):
        default_worker_count(4, batch_size=0)


def test_worker_count_explicit_parallel_caps_and_single_worker():
    assert default_worker_count(100, cpu_count=20, parallel=4) == 4
    assert default_worker_count(100, cpu_count=2, parallel=4) == 2
    assert default_worker_count(100, cpu_count=20, parallel=1) == 1
    assert default_worker_count(1, cpu_count=20, parallel=4) == 1
    assert default_worker_count(5, cpu_count=20, parallel=2) == 2


def test_plan_native_batches_empty_and_single():
    assert plan_native_batches([]) == []
    batch = plan_native_batches([_suite("OnlySuite")])
    assert len(batch) == 1
    assert batch[0].suite_indices == (0,)
    assert [suite.name for suite in batch[0].suites] == ["OnlySuite"]
    assert batch[0].isolated is False
    assert batch[0].worker_slot == 0


def test_plan_native_batches_batch_size_boundaries_and_balance():
    eight = [_suite(f"Suite{i:02d}") for i in range(8)]
    batches = plan_native_batches(eight, batch_size=8, cpu_count=20)
    assert len(batches) == 1
    assert batches[0].suite_indices == tuple(range(8))

    sixteen = [_suite(f"Suite{i:02d}") for i in range(16)]
    batches = plan_native_batches(sixteen, batch_size=8, cpu_count=20)
    assert [batch.suite_indices for batch in batches] == [
        tuple(range(0, 8)),
        tuple(range(8, 16)),
    ]
    assert [batch.worker_slot for batch in batches] == [0, 1]

    nine = [_suite(f"Suite{i:02d}") for i in range(9)]
    batches = plan_native_batches(nine, batch_size=8, cpu_count=20)
    assert [batch.suite_indices for batch in batches] == [
        tuple(range(8)),
        (8,),
    ]


def test_plan_native_batches_mixed_isolation_and_determinism():
    suites = [
        _suite("UnitA"),
        _suite("UnitB"),
        _suite("IsolatedFlag", isolated=True),
        _suite("UnitC"),
        _suite(
            "IntegrationScene",
            integration=NativeSuiteIntegration(scene="res://main.tscn"),
        ),
        _suite("UnitD"),
        _suite("DeclaredIntegration", integration_declared=True),
        _suite(
            "Windowed",
            integration=NativeSuiteIntegration(
                mode=NativeExecutionMode.WINDOWED
            ),
        ),
    ]
    batches = plan_native_batches(suites, batch_size=4, cpu_count=4, parallel=2)
    assert [batch.suite_indices for batch in batches] == [
        (0, 1, 3, 5),
        (2,),
        (4,),
        (6,),
        (7,),
    ]
    assert [batch.isolated for batch in batches] == [
        False,
        True,
        True,
        True,
        True,
    ]
    assert [batch.worker_slot for batch in batches] == [0, 1, 0, 1, 0]
    assert batches == plan_native_batches(
        suites, batch_size=4, cpu_count=4, parallel=2
    )


def test_plan_native_batches_force_isolate_and_random_order_input():
    suites = [_suite("UnitA"), _suite("UnitB"), _suite("UnitC")]
    isolated = plan_native_batches(suites, isolate="suite")
    assert [batch.suite_indices for batch in isolated] == [(0,), (1,), (2,)]
    assert all(batch.isolated for batch in isolated)

    shuffled = list(suites)
    random.Random(1234).shuffle(shuffled)
    first = plan_native_batches(shuffled, batch_size=2, cpu_count=4)
    second = plan_native_batches(shuffled, batch_size=2, cpu_count=4)
    assert first == second
    assert [suite.name for batch in first for suite in batch.suites] == [
        suite.name for suite in shuffled
    ]


def test_run_native_tests_rejects_unknown_isolate(tmp_path):
    with pytest.raises(ValueError, match="isolate must be 'suite' or None"):
        run_native_tests(tmp_path, [_suite("UnitA")], "godot", isolate="class")


def test_batch_run_writes_per_suite_artifacts_and_cleans_temp_files(tmp_path):
    layout = _layout(tmp_path)
    calls = []
    manifests = []

    def runner(command, *, env, timeout=None):
        manifest = _manifest(env)
        calls.append(env)
        manifests.append(manifest)
        return _write_runner_outputs(env)

    with _spawn_patch(runner):
        result = run_native_tests(
            tmp_path,
            [_suite("AlphaSuite"), _suite("BetaSuite")],
            "godot",
            artifact_layout=layout,
        )

    assert len(calls) == 1
    assert "GD_TOOLS_SUITE_NAME" not in calls[0]
    assert calls[0]["GD_TOOLS_WORKER_SLOT"] == "0"
    assert [suite["name"] for suite in manifests[0]["suites"]] == [
        "AlphaSuite",
        "BetaSuite",
    ]
    assert manifests[0]["suites"][0]["isolated"] is False
    assert manifests[0]["suites"][0]["integration_declared"] is False
    assert list(layout.native_dir.glob("batch-*")) == []
    assert result.status == "passed"
    assert [test.suite for test in result.tests] == ["AlphaSuite", "BetaSuite"]
    assert "stdout-line" in result.stdout
    assert "stderr-line" in result.stderr
    assert Path(result.artifact_index_path) == layout.index_path

    for index, suite_name in enumerate(["AlphaSuite", "BetaSuite"]):
        paths = layout.suite_paths(index)
        assert paths["manifest"].is_file()
        assert paths["result"].is_file()
        assert paths["events"].is_file()
        assert paths["log"].is_file()
        manifest = json.loads(paths["manifest"].read_text("utf-8"))
        assert [suite["name"] for suite in manifest["suites"]] == [suite_name]
        split_result = json.loads(paths["result"].read_text("utf-8"))
        assert split_result["status"] == "passed"
        assert [test["suite"] for test in split_result["tests"]] == [suite_name]
        events = [
            json.loads(line)
            for line in paths["events"].read_text("utf-8").splitlines()
            if line.strip()
        ]
        assert [event["event"] for event in events] == [
            "run_started",
            "test_started",
            "test_finished",
            "run_finished",
        ]
        assert all(event["suite"] == suite_name for event in events)
        assert events[-1]["status"] == "passed"
        assert "godot log line" in paths["log"].read_text("utf-8")

    index = json.loads(layout.index_path.read_text("utf-8"))
    assert [entry["suite"] for entry in index["suites"]] == [
        "AlphaSuite",
        "BetaSuite",
    ]
    for entry in index["suites"]:
        assert "manifest" in entry
        assert "result" in entry
        assert "events" in entry
        assert "log" in entry


def test_batch_run_preserves_discovery_order_across_parallel_batches(tmp_path):
    suites = [_suite(f"Suite{i:02d}") for i in range(16)]
    second_finished = threading.Event()
    lock = threading.Lock()
    spawned = []

    def runner(command, *, env, timeout=None):
        stem = Path(env["GD_TOOLS_NATIVE_MANIFEST"]).name
        with lock:
            spawned.append(stem)
        if stem.startswith("batch-0000"):
            assert second_finished.wait(5), "second batch did not finish"
        outcome = _write_runner_outputs(env, reverse=True)
        if stem.startswith("batch-0001"):
            second_finished.set()
        return outcome

    with _spawn_patch(runner):
        result = run_native_tests(
            tmp_path, suites, "godot", parallel=2, run_id="order-run"
        )

    assert sorted(spawned) == [
        "batch-0000.manifest.json",
        "batch-0001.manifest.json",
    ]
    assert result.status == "passed"
    assert [test.suite for test in result.tests] == [
        f"Suite{i:02d}" for i in range(16)
    ]


def test_batch_run_splits_coverage_and_merge_matches_combined(tmp_path):
    layout = _layout(tmp_path, "coverage-run")
    output_path = tmp_path / "merged-coverage.json"
    coverage = NativeCoverage(
        enabled=True,
        plan_path=tmp_path / "coverage-plan.json",
        output_path=output_path,
    )
    coverage_payload = {
        "version": 1,
        "generated_at": "2026-12-22T00:00:00Z",
        "files": [
            {
                "file_id": 0,
                "hits": {"10": 2},
                "path": "res://collector_probe.gd",
            },
            {"file_id": 1, "hits": {"20": 1}},
        ],
        "omitted": [{"file_id": 9, "path": "res://skip.gd", "reason": "test"}],
    }

    def runner(command, *, env, timeout=None):
        return _write_runner_outputs(env, coverage_payload=coverage_payload)

    with _spawn_patch(runner):
        result = run_native_tests(
            tmp_path,
            [_suite("AlphaSuite"), _suite("BetaSuite")],
            "godot",
            coverage=coverage,
            artifact_layout=layout,
        )

    assert result.status == "passed"
    first_path = layout.suite_paths(0)["coverage"]
    second_path = layout.suite_paths(1)["coverage"]
    assert first_path.is_file()
    assert second_path.is_file()
    first = json.loads(first_path.read_text("utf-8"))
    second = json.loads(second_path.read_text("utf-8"))
    assert first["files"][0]["hits"] == {"10": 2}
    assert first["files"][0]["path"] == "res://collector_probe.gd"
    assert all(item["hits"] == {} for item in second["files"])
    assert second["files"][0]["path"] == "res://collector_probe.gd"
    assert list(layout.native_dir.glob("batch-*")) == []

    merged = json.loads(output_path.read_text("utf-8"))
    assert merged["files"] == [
        {"file_id": 0, "hits": {"10": 2}},
        {"file_id": 1, "hits": {"20": 1}},
    ]
    assert merged["omitted"] == coverage_payload["omitted"]
    assert Path(result.coverage_data_path).resolve() == output_path.resolve()


def test_batch_run_moves_screenshots_into_per_suite_layout(tmp_path):
    layout = _layout(tmp_path, "screenshot-run")

    def runner(command, *, env, timeout=None):
        manifest = _manifest(env)
        tests = []
        for suite in manifest["suites"]:
            suite_name = suite["name"]
            if suite_name == "BetaSuite":
                shot = Path(
                    f"{env['GD_TOOLS_NATIVE_SCREENSHOT']}.test_shot.failure.png"
                )
                shot.write_bytes(b"png")
                tests.append(
                    {
                        "suite": suite_name,
                        "name": "test_shot",
                        "status": "failed",
                        "duration_seconds": 0.1,
                        "attempts": 1,
                        "diagnostics": {"screenshot": str(shot)},
                    }
                )
            else:
                tests.append(
                    {
                        "suite": suite_name,
                        "name": "test_ok",
                        "status": "passed",
                        "duration_seconds": 0.1,
                        "attempts": 1,
                    }
                )
        Path(env["GD_TOOLS_NATIVE_RESULT"]).write_text(
            json.dumps(
                {
                    "protocol_version": 4,
                    "run_id": env.get("GD_TOOLS_NATIVE_RUN_ID", "run"),
                    "status": "failed",
                    "tests": tests,
                }
            ),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess([], 1, "out", "err")

    with _spawn_patch(runner):
        result = run_native_tests(
            tmp_path,
            [_suite("AlphaSuite"), _suite("BetaSuite")],
            "godot",
            artifact_layout=layout,
        )

    assert result.status == "failed"
    beta_test = next(test for test in result.tests if test.suite == "BetaSuite")
    target = Path(
        f"{layout.suite_paths(1)['screenshot_base']}.test_shot.failure.png"
    )
    assert Path(beta_test.diagnostics["screenshot"]) == target
    assert target.is_file()
    assert list(layout.native_dir.glob("batch-*")) == []
    index = json.loads(layout.index_path.read_text("utf-8"))
    beta_entry = next(
        entry for entry in index["suites"] if entry["suite"] == "BetaSuite"
    )
    assert beta_entry["screenshots"] == [str(target)]


def test_parallel_one_batches_into_one_worker_manifest(tmp_path):
    calls = []
    manifests = []

    def runner(command, *, env, timeout=None):
        calls.append(env)
        manifests.append(_manifest(env))
        return _write_runner_outputs(env)

    suites = [_suite("AlphaSuite"), _suite("BetaSuite"), _suite("GammaSuite")]
    with _spawn_patch(runner):
        result = run_native_tests(
            tmp_path, suites, "godot", parallel=1, run_id="p1-run"
        )

    assert len(calls) == 1
    assert calls[0]["GD_TOOLS_WORKER_SLOT"] == "0"
    assert "GD_TOOLS_SUITE_NAME" not in calls[0]
    assert [suite["name"] for suite in manifests[0]["suites"]] == [
        "AlphaSuite",
        "BetaSuite",
        "GammaSuite",
    ]
    assert result.status == "passed"
    assert [test.suite for test in result.tests] == [
        "AlphaSuite",
        "BetaSuite",
        "GammaSuite",
    ]


def test_run_keeps_integration_and_marked_suites_isolated(tmp_path):
    suites = [
        _suite("UnitOne"),
        _suite(
            "IntegrationSuite",
            integration=NativeSuiteIntegration(scene="res://main.tscn"),
        ),
        _suite("UnitTwo"),
        _suite("MarkedSuite", isolated=True),
    ]
    manifests = []

    def runner(command, *, env, timeout=None):
        manifests.append(_manifest(env))
        return _write_runner_outputs(env)

    with _spawn_patch(runner):
        result = run_native_tests(tmp_path, suites, "godot", run_id="mixed-run")

    assert [
        [suite["name"] for suite in item["suites"]] for item in manifests
    ] == [
        ["UnitOne", "UnitTwo"],
        ["IntegrationSuite"],
        ["MarkedSuite"],
    ]
    assert [test.suite for test in result.tests] == [
        "UnitOne",
        "IntegrationSuite",
        "UnitTwo",
        "MarkedSuite",
    ]


@pytest.mark.parametrize(
    "kind",
    ("isolated", "integration", "forced"),
)
def test_isolated_singleton_crash_is_not_retried(tmp_path, kind):
    calls = []

    def runner(command, *, env, timeout=None):
        calls.append(env.get("GD_TOOLS_SUITE_NAME"))
        return subprocess.CompletedProcess([], 1, "", "worker crashed")

    suite = _suite(
        "OnlySuite",
        isolated=kind == "isolated",
        integration=(
            NativeSuiteIntegration(scene="res://main.tscn")
            if kind == "integration"
            else None
        ),
    )
    run_kwargs = {"isolate": "suite"} if kind == "forced" else {}

    with _spawn_patch(runner):
        result = run_native_tests(
            tmp_path, [suite], "godot", run_id="isolated-no-retry", **run_kwargs
        )

    assert calls == ["OnlySuite"]
    assert result.status == "error"
    assert [(test.suite, test.name, test.status) for test in result.tests] == [
        ("OnlySuite", "<process>", "error")
    ]


def test_batch_unattributed_worker_error_retries_without_misattribution(
    tmp_path,
):
    calls = []

    def runner(command, *, env, timeout=None):
        suite_name = env.get("GD_TOOLS_SUITE_NAME")
        calls.append(suite_name)
        if not suite_name:
            _write_runner_outputs(env)
            result_path = Path(env["GD_TOOLS_NATIVE_RESULT"])
            payload = json.loads(result_path.read_text("utf-8"))
            payload["status"] = "error"
            payload["tests"].append(
                {
                    "suite": "<runner>",
                    "name": "<engine>",
                    "status": "error",
                    "duration_seconds": 0.0,
                    "attempts": 1,
                    "message": "Godot engine errors were reported",
                }
            )
            result_path.write_text(json.dumps(payload), encoding="utf-8")
            return subprocess.CompletedProcess([], 2, "", "")
        return _write_runner_outputs(env)

    with _spawn_patch(runner):
        result = run_native_tests(
            tmp_path,
            [_suite("AlphaSuite"), _suite("BetaSuite")],
            "godot",
            run_id="unattributed-batch-error",
        )

    assert calls == [None, "AlphaSuite", "BetaSuite"]
    assert result.status == "passed"
    assert [(test.suite, test.name, test.status) for test in result.tests] == [
        ("AlphaSuite", "test_example", "passed"),
        ("BetaSuite", "test_example", "passed"),
    ]
    assert all(
        test.name not in {"<engine>", "<runner>"} for test in result.tests
    )


def test_batch_crash_before_output_retries_suites_individually(tmp_path):
    layout = _layout(tmp_path, "crash-before-output")
    calls = []

    def runner(command, *, env, timeout=None):
        calls.append(Path(env["GD_TOOLS_NATIVE_MANIFEST"]).name)
        if not env.get("GD_TOOLS_SUITE_NAME"):
            return subprocess.CompletedProcess([], 1, "initial", "segfault")
        return _write_runner_outputs(env)

    with (
        _spawn_patch(runner),
        patch("gd_tools.native_test.orchestrator.print_verbose") as verbose,
    ):
        result = run_native_tests(
            tmp_path,
            [_suite("AlphaSuite"), _suite("BetaSuite")],
            "godot",
            artifact_layout=layout,
        )

    assert calls == [
        "batch-0000.manifest.json",
        "suite-0000.manifest.json",
        "suite-0001.manifest.json",
    ]
    assert result.status == "passed"
    assert [test.suite for test in result.tests] == ["AlphaSuite", "BetaSuite"]
    assert all(test.name != "<process>" for test in result.tests)
    retry_messages = [
        str(call.args[0])
        for call in verbose.call_args_list
        if "Isolation retry" in str(call.args[0])
    ]
    assert len(retry_messages) == 1
    assert "AlphaSuite" in retry_messages[0]
    assert "BetaSuite" in retry_messages[0]
    assert list(layout.native_dir.glob("batch-*")) == []
    for index in (0, 1):
        assert layout.suite_paths(index)["result"].is_file()


def test_batch_crash_mid_batch_cleans_partial_files_and_retries(tmp_path):
    layout = _layout(tmp_path, "crash-mid-batch")
    calls = []

    def runner(command, *, env, timeout=None):
        calls.append(Path(env["GD_TOOLS_NATIVE_MANIFEST"]).name)
        if not env.get("GD_TOOLS_SUITE_NAME"):
            Path(env["GD_TOOLS_NATIVE_RESULT"]).write_text(
                '{"protocol_version": 4', encoding="utf-8"
            )
            Path(env["GD_TOOLS_NATIVE_EVENTS"]).write_text(
                '{"event": "run_started"}\n', encoding="utf-8"
            )
            Path(env["GD_TOOLS_NATIVE_LOG"]).write_text(
                "partial batch log", encoding="utf-8"
            )
            return subprocess.CompletedProcess([], 1, "", "crashed mid-batch")
        return _write_runner_outputs(env)

    with _spawn_patch(runner):
        result = run_native_tests(
            tmp_path,
            [_suite("AlphaSuite"), _suite("BetaSuite")],
            "godot",
            artifact_layout=layout,
        )

    assert len(calls) == 3
    assert result.status == "passed"
    assert list(layout.native_dir.glob("batch-*")) == []
    for index in (0, 1):
        paths = layout.suite_paths(index)
        events = [
            json.loads(line)
            for line in paths["events"].read_text("utf-8").splitlines()
            if line.strip()
        ]
        assert events[-1]["event"] == "run_finished"
        assert "godot log line" in paths["log"].read_text("utf-8")


def test_batch_timeout_kills_tree_and_retries_passing_suites(tmp_path):
    layout = _layout(tmp_path, "timeout-retry")
    calls = []
    killed = []

    def runner(command, *, env, timeout=None):
        calls.append(Path(env["GD_TOOLS_NATIVE_MANIFEST"]).name)
        if not env.get("GD_TOOLS_SUITE_NAME"):
            raise subprocess.TimeoutExpired(command, timeout or 1.0)
        return _write_runner_outputs(env)

    with (
        _spawn_patch(runner),
        patch(
            "gd_tools.native_test.orchestrator._kill_process_tree",
            side_effect=lambda pid: killed.append(pid),
        ),
    ):
        result = run_native_tests(
            tmp_path,
            [_suite("AlphaSuite"), _suite("BetaSuite")],
            "godot",
            artifact_layout=layout,
            process_timeout=12,
        )

    assert len(calls) == 3
    assert len(killed) == 1
    assert result.status == "passed"
    assert [test.suite for test in result.tests] == ["AlphaSuite", "BetaSuite"]
    assert list(layout.native_dir.glob("batch-*")) == []


def test_batch_retry_timeout_persists_as_error_without_second_retry(tmp_path):
    layout = _layout(tmp_path, "timeout-persists")
    calls = []
    killed = []

    def runner(command, *, env, timeout=None):
        suite_name = env.get("GD_TOOLS_SUITE_NAME")
        calls.append((Path(env["GD_TOOLS_NATIVE_MANIFEST"]).name, suite_name))
        if not suite_name or suite_name == "AlphaSuite":
            raise subprocess.TimeoutExpired(command, timeout or 1.0)
        return _write_runner_outputs(env)

    with (
        _spawn_patch(runner),
        patch(
            "gd_tools.native_test.orchestrator._kill_process_tree",
            side_effect=lambda pid: killed.append(pid),
        ),
    ):
        result = run_native_tests(
            tmp_path,
            [_suite("AlphaSuite"), _suite("BetaSuite")],
            "godot",
            artifact_layout=layout,
            process_timeout=7,
        )

    assert [suite_name for _, suite_name in calls] == [
        None,
        "AlphaSuite",
        "BetaSuite",
    ]
    assert len(killed) == 2
    assert result.status == "error"
    errors = [test for test in result.tests if test.status == "error"]
    assert len(errors) == 1
    assert errors[0].suite == "AlphaSuite"
    assert errors[0].name == "<process>"
    assert "timed out after 7s" in errors[0].message
    assert "AlphaSuite" in errors[0].message
    assert [test.suite for test in result.tests if test.status == "passed"] == [
        "BetaSuite"
    ]
    assert list(layout.native_dir.glob("batch-*")) == []


def test_batch_retry_failed_result_uses_failure_classification(tmp_path):
    calls = []

    def runner(command, *, env, timeout=None):
        suite_name = env.get("GD_TOOLS_SUITE_NAME")
        calls.append(suite_name)
        if not suite_name:
            return subprocess.CompletedProcess([], 1, "", "batch died")
        if suite_name == "AlphaSuite":
            return _write_runner_outputs(
                env,
                test_statuses={"AlphaSuite": "failed"},
                result_status="failed",
            )
        return _write_runner_outputs(env)

    with _spawn_patch(runner):
        result = run_native_tests(
            tmp_path,
            [_suite("AlphaSuite"), _suite("BetaSuite")],
            "godot",
            run_id="retry-fail",
        )

    assert calls == [None, "AlphaSuite", "BetaSuite"]
    assert result.status == "failed"
    assert [(test.suite, test.status) for test in result.tests] == [
        ("AlphaSuite", "failed"),
        ("BetaSuite", "passed"),
    ]
    assert all(test.name != "<process>" for test in result.tests)


def test_batch_retry_crash_persists_as_error_and_caps_retry(tmp_path):
    layout = _layout(tmp_path, "retry-crash")
    calls = []

    def runner(command, *, env, timeout=None):
        calls.append(env.get("GD_TOOLS_SUITE_NAME"))
        return subprocess.CompletedProcess([], 1, "", "crash again")

    with _spawn_patch(runner):
        result = run_native_tests(
            tmp_path,
            [_suite("AlphaSuite"), _suite("BetaSuite")],
            "godot",
            artifact_layout=layout,
        )

    assert calls == [None, "AlphaSuite", "BetaSuite"]
    assert result.status == "error"
    assert [(test.suite, test.name, test.status) for test in result.tests] == [
        ("AlphaSuite", "<process>", "error"),
        ("BetaSuite", "<process>", "error"),
    ]
    assert list(layout.native_dir.glob("batch-*")) == []


def test_batch_returncode_mismatch_is_retryable(tmp_path):
    calls = []

    def runner(command, *, env, timeout=None):
        suite_name = env.get("GD_TOOLS_SUITE_NAME")
        calls.append(suite_name)
        if not suite_name:
            return subprocess.CompletedProcess(
                [], 1, "out", "crash after result"
            )
        return _write_runner_outputs(env)

    with _spawn_patch(runner):
        result = run_native_tests(
            tmp_path,
            [_suite("AlphaSuite"), _suite("BetaSuite")],
            "godot",
            run_id="rc-mismatch",
        )

    assert calls == [None, "AlphaSuite", "BetaSuite"]
    assert result.status == "passed"
    assert [test.suite for test in result.tests] == ["AlphaSuite", "BetaSuite"]


def test_discovery_marks_isolated_and_integration_sources(tmp_path):
    test_dir = tmp_path / "test"
    test_dir.mkdir()
    (test_dir / "plain_suite.gd").write_text(
        "extends GdToolsTest\nclass_name PlainSuite\n"
        "func test_one():\n\tassert_true(true)\n",
        encoding="utf-8",
    )
    (test_dir / "isolated_suite.gd").write_text(
        "extends GdToolsTest\nclass_name IsolatedSuite\n"
        "const ISOLATED = true\n"
        "func test_one():\n\tassert_true(true)\n",
        encoding="utf-8",
    )
    (test_dir / "integration_suite.gd").write_text(
        "extends GdToolsTest\nclass_name IntegrationSuite\n"
        'const INTEGRATION = {"scene": "res://main.tscn"}\n'
        "func test_one():\n\tassert_true(true)\n",
        encoding="utf-8",
    )

    suites = discover_native_suites(tmp_path, ["test"])
    assert [suite.name for suite in suites] == [
        "IntegrationSuite",
        "IsolatedSuite",
        "PlainSuite",
    ]
    by_name = {suite.name: suite for suite in suites}
    assert by_name["PlainSuite"].isolated is False
    assert by_name["PlainSuite"].integration_declared is False
    assert by_name["PlainSuite"].batch_eligible is True
    assert by_name["IsolatedSuite"].isolated is True
    assert by_name["IsolatedSuite"].batch_eligible is False
    assert by_name["IntegrationSuite"].integration_declared is True
    assert by_name["IntegrationSuite"].batch_eligible is False
