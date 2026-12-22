"""Orchestrate isolated Godot processes for native test suites."""

from __future__ import annotations

import contextlib
import json
import math
import os
import signal
import subprocess
import sys
import threading
import uuid
from collections.abc import Iterator
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from gd_tools.atomic_io import atomic_write_json, atomic_write_text
from gd_tools.errors import NativeInterruptError
from gd_tools.native_test.artifacts import (
    ArtifactPublishError,
    NativeArtifactLayout,
    publish_artifact_index,
)
from gd_tools.native_test.flaky import is_flaky
from gd_tools.native_test.protocol import (
    NativeCoverage,
    NativeExecutionMode,
    NativeManifest,
    NativeRunResult,
    NativeSuite,
    NativeTestResult,
    write_json_atomic,
)
from gd_tools.output import print_verbose

DEFAULT_RUNNER_SCRIPT = "res://addons/gd-tools-test/gd_tools_test_runner.gd"
# Heuristic maximum number of compatible suites per worker batch. The default
# worker pool size is K = min(cpu_count, ceil(N / DEFAULT_BATCH_SIZE)) (at least
# 1); an explicit --parallel N caps the pool at N concurrent workers.
DEFAULT_BATCH_SIZE = 12
ISOLATE_SUITE = "suite"


class _ProcessRegistry:
    """Thread-safe registry of the Godot processes spawned for a run.

    Workers register their process before waiting on it and unregister once
    it has been reaped, so the abort path can find and kill every process
    still in flight when the run is interrupted.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._processes: set[subprocess.Popen[Any]] = set()

    def add(self, process: Any) -> None:
        with self._lock:
            self._processes.add(process)

    def remove(self, process: Any) -> None:
        with self._lock:
            self._processes.discard(process)

    def snapshot(self) -> list[Any]:
        with self._lock:
            return list(self._processes)


def _raise_interrupt(signum: int, frame: Any) -> None:
    """Convert a SIGTERM delivery into a KeyboardInterrupt."""
    raise KeyboardInterrupt


@contextlib.contextmanager
def _sigterm_as_interrupt() -> Iterator[None]:
    """Treat SIGTERM like Ctrl+C for the duration of the context.

    Only installed on the main thread (signal handlers must be), and only
    when the platform defines SIGTERM. The previous handler is restored on
    exit so the CLI never leaks its handler into callers.
    """
    if threading.current_thread() is not threading.main_thread() or not hasattr(
        signal, "SIGTERM"
    ):
        yield
        return
    previous = signal.signal(signal.SIGTERM, _raise_interrupt)
    try:
        yield
    finally:
        signal.signal(signal.SIGTERM, previous)


def _ignore_sigterm() -> None:
    """Stop converting further SIGTERMs while the abort path runs.

    A second SIGTERM during process-tree kills or artifact publishing must
    not abort the abort; the previous handler is restored by the enclosing
    ``_sigterm_as_interrupt`` context.
    """
    if threading.current_thread() is not threading.main_thread() or not hasattr(
        signal, "SIGTERM"
    ):
        return
    with contextlib.suppress(OSError, ValueError):
        signal.signal(signal.SIGTERM, signal.SIG_IGN)


def _kill_process_tree(pid: int, *, _platform: str | None = None) -> None:
    """Kill a process and all of its descendants, best effort.

    Godot spawns child processes (e.g. for import steps), so killing only
    the direct child would leak orphans. Windows uses ``taskkill /T /F``;
    POSIX kills the whole process group (suites are started in their own
    session via ``start_new_session``).
    """
    platform_name = _platform if _platform is not None else sys.platform
    if platform_name.startswith("win"):
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(pid)],
            capture_output=True,
            check=False,
        )
        return
    try:
        os.killpg(os.getpgid(pid), signal.SIGKILL)
    except OSError:
        with contextlib.suppress(OSError):
            os.kill(pid, signal.SIGKILL)


def _spawn_process(
    command: list[str],
    *,
    env: dict[str, str],
    registry: _ProcessRegistry,
    abort_event: threading.Event | None = None,
) -> subprocess.Popen[str]:
    """Start one Godot suite process and register it for abort handling.

    If the run was interrupted between the process being spawned and being
    registered, the process is killed here so it cannot escape the abort
    snapshot.
    """
    kwargs: dict[str, Any] = {
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "env": env,
    }
    if os.name == "posix":
        # Own session/process group so the tree kill can take descendants.
        kwargs["start_new_session"] = True
    process = subprocess.Popen(command, **kwargs)
    registry.add(process)
    if abort_event is not None and abort_event.is_set():
        # The abort snapshot was taken before this spawn registered; kill
        # the latecomer here so no tree outlives the interrupted run.
        _kill_process_tree(process.pid)
        with contextlib.suppress(Exception):
            process.communicate()
        registry.remove(process)
    return process


@dataclass
class _SuiteContext:
    """Constants shared by every per-suite worker invocation."""

    project_root: Path
    godot_binary: str
    runner_script: str
    process_timeout: float
    run_id: str
    output_dir: Path
    artifact_layout: NativeArtifactLayout | None
    coverage: NativeCoverage | None
    parallel: int = 1
    snapshot_update: bool = False
    snapshot_check: bool = False
    strict_orphans: bool = False
    # The shuffle seed behind a random-order run, so the incomplete index
    # published on interrupt can still be replayed. None when unrandomized.
    random_seed: int | None = None
    registry: _ProcessRegistry = field(default_factory=_ProcessRegistry)
    # Suites whose execution has started, in start order. The incomplete
    # index published on interrupt lists only these, so suites that never
    # began are not advertised as partially run.
    attempted: list[str] = field(default_factory=list)
    attempted_lock: threading.Lock = field(
        default_factory=threading.Lock, repr=False
    )
    abort_event: threading.Event = field(default_factory=threading.Event)

    def mark_attempted(self, suite_name: str) -> None:
        with self.attempted_lock:
            if suite_name not in self.attempted:
                self.attempted.append(suite_name)

    def attempted_snapshot(self) -> list[str]:
        with self.attempted_lock:
            return list(self.attempted)


@dataclass
class _SuiteOutcome:
    """Everything one suite execution contributes to the aggregate."""

    tests: list[NativeTestResult]
    stdout: str = ""
    stderr: str = ""
    has_failure: bool = False
    has_error: bool = False
    suite_paths: dict[str, Any] | None = None
    coverage_shard: Path | None = None
    engine_warnings: list[str] = field(default_factory=list)
    coverage_omissions: list[dict[str, Any]] = field(default_factory=list)
    # Set only for worker infrastructure failures (timeout, crash before a
    # result, protocol/result failure). Test failures and runner-reported
    # suite errors are valid results and are never retried as crashes.
    retryable: bool = False


@dataclass(frozen=True)
class NativeBatch:
    """One deterministic worker invocation in the batch plan."""

    index: int
    suite_indices: tuple[int, ...]
    suites: tuple[NativeSuite, ...]
    isolated: bool
    worker_slot: int


def default_worker_count(
    suite_count: int,
    *,
    batch_size: int = DEFAULT_BATCH_SIZE,
    cpu_count: int | None = None,
    parallel: int | None = None,
) -> int:
    """Return the effective worker count for a run.

    When ``parallel`` is omitted the default is
    ``K = min(cpu_count, ceil(suite_count / batch_size))`` with a floor of 1
    (including the zero-suite edge). When ``parallel`` is supplied it caps the
    worker pool at ``min(cpu_count, parallel, suite_count)`` (at least 1), so
    an explicit ``--parallel N`` can still spread small suite sets across up to
    N workers while never exceeding the cap. ``--parallel 1`` always yields one
    worker, which may batch compatible suites in a single process.
    """
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")
    cpus = (os.cpu_count() or 1) if cpu_count is None else cpu_count
    cpus = max(1, cpus)
    if suite_count <= 0:
        return 1
    if parallel is None:
        workers = min(cpus, math.ceil(suite_count / batch_size))
        return max(1, workers)
    return max(1, min(cpus, max(1, parallel), suite_count))


def plan_native_batches(
    suites: list[NativeSuite],
    *,
    parallel: int | None = None,
    batch_size: int = DEFAULT_BATCH_SIZE,
    cpu_count: int | None = None,
    isolate: str | bool | None = None,
) -> list[NativeBatch]:
    """Group compatible headless unit suites into deterministic batches.

    Batch-eligible suites are flattened in discovery order and split into
    consecutive chunks of at most ``batch_size`` suites. Suites that require
    isolation (``isolated``/``ISOLATED``, declared integration metadata,
    scene/resource/windowed configuration, non-native runtime, or
    ``isolate="suite"``) each become their own singleton work item. Work items
    are ordered by their first discovery index so execution and fail-fast
    decisions are deterministic.
    """
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")
    suite_total = len(suites)
    if suite_total == 0:
        return []
    workers = default_worker_count(
        suite_total,
        batch_size=batch_size,
        cpu_count=cpu_count,
        parallel=parallel,
    )
    force_isolate = isolate is True or isolate == ISOLATE_SUITE
    batchable_indices: list[int] = []
    isolated_indices: list[int] = []
    for index, suite in enumerate(suites):
        if force_isolate or not suite.batch_eligible:
            isolated_indices.append(index)
        else:
            batchable_indices.append(index)

    raw_items: list[tuple[tuple[int, ...], bool]] = []
    if batchable_indices:
        for start in range(0, len(batchable_indices), batch_size):
            chunk = tuple(batchable_indices[start : start + batch_size])
            raw_items.append((chunk, False))
    for index in isolated_indices:
        raw_items.append(((index,), True))

    raw_items.sort(key=lambda item: item[0][0])
    batches: list[NativeBatch] = []
    for item_index, (indices, isolated) in enumerate(raw_items):
        batches.append(
            NativeBatch(
                index=item_index,
                suite_indices=indices,
                suites=tuple(suites[index] for index in indices),
                isolated=isolated,
                worker_slot=item_index % workers,
            )
        )
    return batches


def _report_batch_layout(batches: list[NativeBatch], workers: int) -> None:
    """Emit the verbose-only description of the planned worker layout."""
    if not batches:
        return
    entries: list[str] = []
    for batch in batches:
        names = ", ".join(suite.name for suite in batch.suites)
        kind = "isolated" if batch.isolated else "batch"
        entries.append(
            f"{kind} {batch.index} [{names}] (slot {batch.worker_slot})"
        )
    print_verbose(
        f"Batch layout: {len(batches)} work item(s), {workers} worker(s): "
        + "; ".join(entries)
    )


def _first_failing_suite(
    batch: NativeBatch, results: list[tuple[int, _SuiteOutcome]]
) -> str | None:
    """Return the first failing suite name in batch/discovery order."""
    suite_by_index = dict(zip(batch.suite_indices, batch.suites))
    for index, outcome in sorted(results, key=lambda item: item[0]):
        if outcome.has_failure or outcome.has_error:
            return suite_by_index[index].name
    return None


def _execute_work_item(
    batch: NativeBatch, context: _SuiteContext
) -> list[tuple[int, _SuiteOutcome]]:
    """Execute one planned work item, retrying crashed batches once by suite."""
    if len(batch.suites) == 1:
        index = batch.suite_indices[0]
        suite = batch.suites[0]
        outcome = _execute_suite(index, suite, context)
        if outcome.retryable and not batch.isolated:
            print_verbose(
                f"Isolation retry: re-running {suite.name} individually "
                "after a worker failure"
            )
            outcome = _execute_suite(index, suite, context)
        return [(index, outcome)]

    for suite in batch.suites:
        context.mark_attempted(suite.name)
    batch_outcomes = _execute_batch(batch, context)
    if any(outcome.retryable for outcome in batch_outcomes):
        names = ", ".join(suite.name for suite in batch.suites)
        print_verbose(
            f"Isolation retry: batch {batch.index} worker failed; retrying "
            f"{names} individually"
        )
        return [
            (index, _execute_suite(index, suite, context))
            for index, suite in zip(batch.suite_indices, batch.suites)
        ]
    return list(zip(batch.suite_indices, batch_outcomes))


def _interrupt_message(context: _SuiteContext) -> str:
    """User-facing message for an interrupted run."""
    if context.artifact_layout is not None:
        return (
            "Test run interrupted. In-flight Godot processes were killed "
            "and the run was marked incomplete under "
            f"{context.artifact_layout.run_dir}."
        )
    return "Test run interrupted. In-flight Godot processes were killed."


def _abort_run(context: _SuiteContext) -> None:
    """Kill every in-flight suite process and mark the run incomplete.

    Only suites whose execution actually started are listed; the index is a
    record of what happened, not of what was planned. Suite paths are
    published without any realized artifacts (nothing was verified as
    written at abort time), keeping ``suite_names`` and ``suite_paths``
    aligned.
    """
    # Tell spawns racing this snapshot to clean up after themselves.
    context.abort_event.set()
    for process in context.registry.snapshot():
        if process.poll() is None:
            _kill_process_tree(process.pid)
            context.registry.remove(process)
    # Drop transient batch-shared files so an interrupted batch cannot leak
    # temp manifests/results/events/logs/screenshots into the run directory.
    for candidate in context.output_dir.glob("batch-*"):
        if candidate.is_file():
            with contextlib.suppress(OSError):
                candidate.unlink()
    if context.artifact_layout is None:
        return
    try:
        attempted = context.attempted_snapshot()
        publish_artifact_index(
            context.artifact_layout,
            status="incomplete",
            suite_names=attempted,
            suite_paths=[{} for _ in attempted],
            preflight_paths=context.artifact_layout.preflight_paths(),
            seed=context.random_seed,
        )
    except ArtifactPublishError:
        # The interrupt must surface even if the index cannot be written;
        # the run marker still lets retention identify the directory.
        pass


def select_shard(
    suites: list[NativeSuite],
    shard: int,
    total_shards: int,
) -> list[NativeSuite]:
    """Select the suites assigned to shard ``shard`` of ``total_shards``.

    Round-robin over the given (deterministic) plan order: suite ``i``
    (0-based) belongs to shard ``(i mod total_shards) + 1``. Selection is
    a pure filter; the input list is not modified.
    """
    return [
        suite for i, suite in enumerate(suites) if i % total_shards == shard - 1
    ]


def run_native_tests(
    project_root: Path,
    suites: list[NativeSuite],
    godot_binary: str,
    *,
    coverage: NativeCoverage | None = None,
    runner_script: str = DEFAULT_RUNNER_SCRIPT,
    process_timeout: float = 60.0,
    work_dir: Path | None = None,
    run_id: str | None = None,
    artifact_layout: NativeArtifactLayout | None = None,
    parallel: int | None = None,
    snapshot_update: bool = False,
    snapshot_check: bool = False,
    exitfirst: bool = False,
    random_seed: int | None = None,
    strict_orphans: bool = False,
    isolate: str | None = None,
) -> NativeRunResult:
    """Run native suites, batching compatible headless unit suites by default.

    Args:
        project_root: Godot project root.
        suites: Suites to execute.
        godot_binary: Godot executable path.
        coverage: Optional native coverage settings.
        runner_script: Godot resource path for the native runner.
        process_timeout: Maximum seconds allowed for each Godot process.
        work_dir: Directory for per-suite manifests and results. Defaults to
            ``<project_root>/.gd-tools/native``.
        run_id: Optional identifier shared with the integration preflight.
        artifact_layout: Optional run-scoped layout for publishing an artifact
            index and retaining only the latest run.
        parallel: Optional cap on worker processes. ``None`` uses the default
            ``min(cpu_count, ceil(N / batch_size))`` heuristic (at least 1);
            ``1`` runs one worker which may still batch suites; an explicit
            value caps the effective worker count. Results are always
            aggregated in discovery order regardless of completion order.
        snapshot_update: When True, the runner rewrites mismatched and
            malformed snapshots instead of failing their tests.
        snapshot_check: When True, the runner fails missing snapshots
            instead of writing them on first sight. Update mode wins when
            both flags are set.
        exitfirst: When True (fail-fast), stop dispatching new work items
            after the first failing suite is observed. In-flight batches
            finish and are collected; unstarted suites are recorded as
            skipped test entries and summarized on ``result.fail_fast``.
        random_seed: The shuffle seed a random-order run used, recorded in
            the published artifact index so the order is replayable. None
            for unrandomized runs.
        strict_orphans: When True, suites run with
            ``GD_TOOLS_STRICT_ORPHANS=1`` so leaked orphan nodes fail
            their tests instead of warning.
        isolate: When ``"suite"``, force one worker process per suite even
            for compatible headless unit suites.

    Returns:
        Aggregated native result. A process-level failure is represented as
        an error test and does not prevent later suites from running.
    """
    if isolate not in (None, ISOLATE_SUITE):
        raise ValueError("isolate must be 'suite' or None")
    project_root = project_root.resolve()
    if artifact_layout is not None:
        if run_id is not None and run_id != artifact_layout.run_id:
            raise ValueError("run_id does not match artifact layout")
        run_id = artifact_layout.run_id
        output_dir = artifact_layout.native_dir
    else:
        run_id = run_id or uuid.uuid4().hex
        output_dir = work_dir or project_root / ".gd-tools" / "native"
    output_dir.mkdir(parents=True, exist_ok=True)
    batches = plan_native_batches(suites, parallel=parallel, isolate=isolate)
    workers = default_worker_count(len(suites), parallel=parallel)
    _report_batch_layout(batches, workers)

    context = _SuiteContext(
        project_root=project_root,
        godot_binary=godot_binary,
        runner_script=runner_script,
        process_timeout=process_timeout,
        run_id=run_id,
        output_dir=output_dir,
        artifact_layout=artifact_layout,
        coverage=coverage,
        parallel=workers,
        snapshot_update=snapshot_update,
        snapshot_check=snapshot_check,
        random_seed=random_seed,
        strict_orphans=strict_orphans,
    )
    work_items = batches
    outcomes: list[tuple[int, _SuiteOutcome]] = []
    fail_fast_trigger: str | None = None
    with _sigterm_as_interrupt():
        if workers > 1 and len(work_items) > 1:
            with ThreadPoolExecutor(max_workers=workers) as executor:
                try:
                    if not exitfirst:
                        # Plain runs keep the historical submit-all-upfront
                        # dispatch; results are awaited in submission order.
                        submitted = [
                            (
                                batch,
                                executor.submit(
                                    _execute_work_item, batch, context
                                ),
                            )
                            for batch in work_items
                        ]
                        for _, future in submitted:
                            outcomes.extend(future.result())
                    else:
                        pending: dict[
                            Future[list[tuple[int, _SuiteOutcome]]], NativeBatch
                        ] = {}
                        item_iter = iter(work_items)

                        def _fill() -> None:
                            # Keep `workers` work items in flight; dispatch
                            # one new batch each time a worker frees up so a
                            # failing batch can stop queued dispatch.
                            while len(pending) < workers:
                                try:
                                    batch = next(item_iter)
                                except StopIteration:
                                    return
                                future = executor.submit(
                                    _execute_work_item, batch, context
                                )
                                pending[future] = batch

                        _fill()
                        while pending:
                            done, _ = wait(pending, return_when=FIRST_COMPLETED)
                            for future in sorted(
                                done, key=lambda item: pending[item].index
                            ):
                                batch = pending.pop(future)
                                batch_results = future.result()
                                outcomes.extend(batch_results)
                                # Keep the FIRST failing suite across
                                # observed batches as the trigger.
                                if fail_fast_trigger is None:
                                    fail_fast_trigger = _first_failing_suite(
                                        batch, batch_results
                                    )
                            if fail_fast_trigger is not None:
                                break
                            _fill()
                        if fail_fast_trigger is not None:
                            # Drain: let the in-flight batches finish and
                            # collect them; do NOT kill running processes.
                            for future in pending:
                                outcomes.extend(future.result())
                except KeyboardInterrupt:
                    # Handle the interrupt INSIDE the with-block:
                    # __exit__ calls shutdown(wait=True), which would
                    # otherwise join every still-running suite before
                    # the kill path runs. Killing first makes that
                    # join return almost immediately.
                    _ignore_sigterm()
                    executor.shutdown(wait=False, cancel_futures=True)
                    _abort_run(context)
                    raise NativeInterruptError(
                        _interrupt_message(context)
                    ) from None
        else:
            try:
                for batch in work_items:
                    batch_results = _execute_work_item(batch, context)
                    outcomes.extend(batch_results)
                    if exitfirst:
                        fail_fast_trigger = _first_failing_suite(
                            batch, batch_results
                        )
                        if fail_fast_trigger is not None:
                            break
            except KeyboardInterrupt:
                _ignore_sigterm()
                _abort_run(context)
                raise NativeInterruptError(
                    _interrupt_message(context)
                ) from None
    outcomes.sort(key=lambda item: item[0])

    all_tests: list[NativeTestResult] = []
    coverage_shards: list[Path] = []
    has_failure = False
    has_error = False
    process_stdout: list[str] = []
    process_stderr: list[str] = []
    suite_artifact_paths: list[dict[str, Any]] = []
    engine_warnings: list[str] = []
    coverage_omissions: list[dict[str, Any]] = []
    for _, outcome in outcomes:
        all_tests.extend(outcome.tests)
        if outcome.stdout:
            process_stdout.append(outcome.stdout)
        if outcome.stderr:
            process_stderr.append(outcome.stderr)
        if outcome.has_failure:
            has_failure = True
        if outcome.has_error:
            has_error = True
        if outcome.suite_paths is not None:
            suite_artifact_paths.append(outcome.suite_paths)
        if outcome.coverage_shard is not None:
            coverage_shards.append(outcome.coverage_shard)
        # R5: omissions and warnings ride the existing channels. Every
        # suite instruments the whole plan, so the same omission arrives
        # from each shard; dedupe to keep the aggregate honest.
        for warning in outcome.engine_warnings:
            if warning not in engine_warnings:
                engine_warnings.append(warning)
        for omission in outcome.coverage_omissions:
            if omission not in coverage_omissions:
                coverage_omissions.append(omission)

    fail_fast: dict[str, Any] | None = None
    skipped_suite_names: list[str] = []
    if fail_fast_trigger is not None:
        started = {index for index, _ in outcomes}
        unstarted = [
            suite for index, suite in enumerate(suites) if index not in started
        ]
        skipped_suite_names = [suite.name for suite in unstarted]
        skipped_tests: list[NativeTestResult] = []
        for suite in unstarted:
            skipped_tests.append(
                NativeTestResult(
                    suite=suite.name,
                    name="not_run",
                    status="skipped",
                    duration_seconds=0.0,
                    attempts=1,
                    message=(
                        "Suite not run: fail-fast stopped dispatch after "
                        f"suite {fail_fast_trigger!r}."
                    ),
                )
            )
        all_tests.extend(skipped_tests)
        suite_order = {suite.name: index for index, suite in enumerate(suites)}
        all_tests.sort(
            key=lambda test: suite_order.get(test.suite, len(suites))
        )
        fail_fast = {
            "trigger": fail_fast_trigger,
            "skipped": len(unstarted),
            "planned": len(suites),
        }

    coverage_output = _resolve_path(
        project_root,
        coverage.output_path if coverage and coverage.output_path else None,
    )

    merged_coverage_path: Path | None = None
    if coverage and coverage.enabled:
        # Only claim the merged path when the merge actually wrote it; a
        # failed merge leaves no output file for downstream reporting.
        if _merge_coverage_shards(coverage_shards, coverage_output):
            merged_coverage_path = coverage_output
        else:
            has_error = True
            all_tests.append(
                _process_error(
                    "<coverage>",
                    "Unable to merge native coverage shards",
                    diagnostics={
                        "kind": "coverage",
                        "expected": "valid protocol v1 coverage shards",
                        "found": "missing or invalid shard",
                        "remedy": (
                            "re-run with --coverage and --no-cache, or "
                            "run without --coverage"
                        ),
                    },
                )
            )

    if has_error:
        status = "error"
    elif has_failure:
        status = "failed"
    else:
        status = "passed"

    artifact_index_path: Path | None = None
    if artifact_layout is not None:
        # The index lists the whole plan; suites fail-fast never dispatched
        # contribute no realized artifact files, so their entries fall back
        # to the layout's (unrealized) stable paths.
        suite_paths_by_index = {
            index: outcome.suite_paths
            for index, outcome in outcomes
            if outcome.suite_paths is not None
        }
        ordered_suite_paths = [
            suite_paths_by_index.get(index)
            or artifact_layout.suite_paths(index)
            for index in range(len(suites))
        ]
        # Flaky tests aggregate here from the merged run, so parallel
        # workers contribute to one run-wide list in execution order.
        flaky_tests = [
            {"suite": test.suite, "name": test.name, "attempts": test.attempts}
            for test in all_tests
            if is_flaky(test.status, test.attempts)
        ]
        try:
            artifact_index_path = publish_artifact_index(
                artifact_layout,
                status=status,
                suite_names=[suite.name for suite in suites],
                suite_paths=ordered_suite_paths,
                preflight_paths=artifact_layout.preflight_paths(),
                omitted=coverage_omissions or None,
                skipped=skipped_suite_names or None,
                seed=random_seed,
                flaky=flaky_tests or None,
            )
        except ArtifactPublishError as exc:
            has_error = True
            all_tests.append(_process_error("<artifacts>", str(exc)))
            # Retention runs after the index is written, so a retention-only
            # failure leaves an index that disagrees with the reported status.
            # Republish so the recorded status always matches the exit code.
            try:
                artifact_index_path = publish_artifact_index(
                    artifact_layout,
                    status="error",
                    suite_names=[suite.name for suite in suites],
                    suite_paths=ordered_suite_paths,
                    preflight_paths=artifact_layout.preflight_paths(),
                    omitted=coverage_omissions or None,
                    skipped=skipped_suite_names or None,
                    seed=random_seed,
                    flaky=flaky_tests or None,
                )
            except ArtifactPublishError:
                pass
            status = "error"

    return NativeRunResult(
        run_id=run_id,
        status=status,
        tests=all_tests,
        coverage_data_path=merged_coverage_path,
        artifact_index_path=artifact_index_path,
        fail_fast=fail_fast,
        engine_warnings=engine_warnings,
        diagnostics=(
            {"coverage_omissions": coverage_omissions}
            if coverage_omissions
            else {}
        ),
        stdout="\n".join(process_stdout),
        stderr="\n".join(process_stderr),
    )


def _execute_suite(
    index: int,
    suite: NativeSuite,
    context: _SuiteContext,
) -> _SuiteOutcome:
    """Run one suite in an isolated Godot process and collect its outcome.

    Side effects are confined to this suite's own artifact paths, so the
    function is safe to run concurrently for distinct suites.
    """
    context.mark_attempted(suite.name)
    artifact_layout = context.artifact_layout
    if artifact_layout is not None:
        suite_paths = artifact_layout.suite_paths(index)
        manifest_path = suite_paths["manifest"]
        result_path = suite_paths["result"]
        events_path = suite_paths["events"]
        log_path = suite_paths["log"]
        screenshot_path = suite_paths["screenshot_base"]
    else:
        manifest_path = context.output_dir / f"suite-{index:04d}.manifest.json"
        result_path = context.output_dir / f"suite-{index:04d}.result.json"
        events_path = context.output_dir / f"suite-{index:04d}.events.ndjson"
        log_path = context.output_dir / f"suite-{index:04d}.log"
        screenshot_path = context.output_dir / f"suite-{index:04d}"
    result_path.unlink(missing_ok=True)
    events_path.unlink(missing_ok=True)
    log_path.unlink(missing_ok=True)

    suite_coverage = context.coverage or NativeCoverage()
    coverage_shard: Path | None = None
    if context.coverage and context.coverage.enabled:
        shard_path = (
            suite_paths["coverage"]
            if artifact_layout is not None
            else context.output_dir / f"suite-{index:04d}.coverage.json"
        )
        shard_path.unlink(missing_ok=True)
        coverage_shard = shard_path
        suite_coverage = context.coverage.model_copy(
            update={"output_path": shard_path}
        )

    manifest = NativeManifest(
        project_root=context.project_root,
        runtime=suite.runtime,
        suites=[suite],
        coverage=suite_coverage,
    )
    write_json_atomic(manifest_path, manifest)
    env = os.environ.copy()
    env.update(
        {
            "GD_TOOLS_NATIVE_MANIFEST": str(manifest_path),
            "GD_TOOLS_NATIVE_RESULT": str(result_path),
            "GD_TOOLS_NATIVE_EVENTS": str(events_path),
            "GD_TOOLS_NATIVE_LOG": str(log_path),
            "GD_TOOLS_NATIVE_SCREENSHOT": str(screenshot_path),
            "GD_TOOLS_NATIVE_RUN_ID": context.run_id,
            "GD_TOOLS_SUITE_NAME": suite.name,
            "GD_TOOLS_WORKER_SLOT": str(index % context.parallel),
        }
    )
    if context.snapshot_update:
        env["GD_TOOLS_SNAPSHOT_UPDATE"] = "1"
    if context.snapshot_check:
        env["GD_TOOLS_SNAPSHOT_CHECK"] = "1"
    else:
        # Clear any inherited value so disabled/default runs never inherit
        # check mode from a caller's CI environment.
        env.pop("GD_TOOLS_SNAPSHOT_CHECK", None)
    if context.strict_orphans:
        env["GD_TOOLS_STRICT_ORPHANS"] = "1"
    else:
        # Clear any inherited value so disabled/default runs never inherit
        # strict orphan enforcement from a caller's environment.
        env.pop("GD_TOOLS_STRICT_ORPHANS", None)
    command = [context.godot_binary]
    if (
        suite.integration is None
        or suite.integration.mode == NativeExecutionMode.HEADLESS
    ):
        command.append("--headless")
    command.extend(
        [
            "--path",
            str(context.project_root),
            "--script",
            context.runner_script,
            "--log-file",
            str(log_path),
        ]
    )

    process = _spawn_process(
        command,
        env=env,
        registry=context.registry,
        abort_event=context.abort_event,
    )
    try:
        stdout, stderr = process.communicate(timeout=context.process_timeout)
    except (subprocess.TimeoutExpired, TimeoutError):
        _kill_process_tree(process.pid)
        with contextlib.suppress(Exception):
            # Re-call communicate() after the kill so the direct child is
            # reaped and its pipes are closed (subprocess.run did this
            # implicitly; communicate(timeout=...) does not).
            process.communicate()
        context.registry.remove(process)
        return _SuiteOutcome(
            tests=[
                _process_error(
                    suite.name,
                    f"Godot process timed out after "
                    f"{context.process_timeout:g}s "
                    f"running suite {suite.name!r}",
                    diagnostics={
                        "kind": "process",
                        "expected": (
                            f"completion within {context.process_timeout:g}s"
                        ),
                        "found": "timeout",
                        "remedy": (
                            "increase the timeout (--timeout or "
                            "[test].timeout_seconds) and re-run"
                        ),
                    },
                )
            ],
            has_error=True,
            suite_paths=suite_paths if artifact_layout is not None else None,
            coverage_shard=coverage_shard,
            retryable=True,
        )
    context.registry.remove(process)
    returncode = process.returncode

    outcome = _SuiteOutcome(
        tests=[],
        stdout=stdout,
        stderr=stderr,
        suite_paths=suite_paths if artifact_layout is not None else None,
        coverage_shard=coverage_shard,
    )
    parsed_result = _read_native_result(result_path)
    if parsed_result is not None:
        expected_returncode = {
            "passed": 0,
            "failed": 1,
            "error": 2,
            "cancelled": 1,
        }[parsed_result.status]
        if returncode != expected_returncode:
            outcome.has_error = True
            outcome.retryable = True
            outcome.tests.append(
                _process_error(
                    suite.name,
                    "Native result status "
                    f"{parsed_result.status} disagrees with process exit "
                    f"code {returncode}",
                    diagnostics={
                        "kind": "protocol",
                        "expected": (
                            f"exit code {expected_returncode} for status "
                            f"'{parsed_result.status}'"
                        ),
                        "found": f"exit code {returncode}",
                        "remedy": (
                            "re-run the suite directly to reproduce; "
                            "report this if it persists"
                        ),
                    },
                )
            )
            return outcome
        parsed_result = parsed_result.model_copy(
            update={
                "stdout": stdout,
                "stderr": stderr,
            }
        )
        outcome.tests.extend(parsed_result.tests)
        outcome.engine_warnings = list(parsed_result.engine_warnings)
        outcome.coverage_omissions = list(
            parsed_result.diagnostics.get("coverage_omissions", [])
        )
        if artifact_layout is not None:
            suite_paths["screenshots"] = [
                Path(test.diagnostics["screenshot"])
                for test in parsed_result.tests
                if test.diagnostics.get("screenshot")
            ]
        if parsed_result.status == "failed":
            outcome.has_failure = True
        elif parsed_result.status == "error":
            outcome.has_error = True
        return outcome

    outcome.has_error = True
    outcome.retryable = True
    if result_path.is_file():
        # The runner wrote something it cannot be parsed as a protocol
        # result.json
        # result: a protocol mismatch rather than an engine crash.
        kind = "protocol"
        remedy = (
            "the runner wrote an unreadable result.json; verify the "
            "gd-tools addon version matches the CLI protocol and re-run"
        )
        found = "unparseable result.json"
    else:
        kind = "engine"
        remedy = (
            f"inspect the engine log under {log_path.parent} and "
            "re-run the suite directly"
        )
        found = "no result.json"
    message_parts = [
        f"Godot process exited with code {returncode} ({found})",
        stdout.strip(),
        stderr.strip(),
    ]
    outcome.tests.append(
        _process_error(
            suite.name,
            "; ".join(part for part in message_parts if part),
            diagnostics={
                "kind": kind,
                "expected": "a parseable native protocol result.json",
                "found": found,
                "remedy": remedy,
            },
        )
    )
    return outcome


def _suite_artifact_paths(index: int, context: _SuiteContext) -> dict[str, Any]:
    """Resolve the stable artifact paths of one suite in this run."""
    if context.artifact_layout is not None:
        return context.artifact_layout.suite_paths(index)
    return {
        "manifest": context.output_dir / f"suite-{index:04d}.manifest.json",
        "result": context.output_dir / f"suite-{index:04d}.result.json",
        "events": context.output_dir / f"suite-{index:04d}.events.ndjson",
        "log": context.output_dir / f"suite-{index:04d}.log",
        "coverage": context.output_dir / f"suite-{index:04d}.coverage.json",
        "screenshot_base": context.output_dir / f"suite-{index:04d}",
    }


def _suite_coverage_for(
    paths: dict[str, Any], context: _SuiteContext
) -> NativeCoverage:
    coverage = context.coverage or NativeCoverage()
    if context.coverage and context.coverage.enabled:
        coverage = context.coverage.model_copy(
            update={"output_path": paths["coverage"]}
        )
    return coverage


def _build_runner_env(
    *,
    manifest_path: Path,
    result_path: Path,
    events_path: Path,
    log_path: Path,
    screenshot_path: Path,
    context: _SuiteContext,
    worker_slot: int,
    suite_name: str | None,
) -> dict[str, str]:
    env = os.environ.copy()
    env.update(
        {
            "GD_TOOLS_NATIVE_MANIFEST": str(manifest_path),
            "GD_TOOLS_NATIVE_RESULT": str(result_path),
            "GD_TOOLS_NATIVE_EVENTS": str(events_path),
            "GD_TOOLS_NATIVE_LOG": str(log_path),
            "GD_TOOLS_NATIVE_SCREENSHOT": str(screenshot_path),
            "GD_TOOLS_NATIVE_RUN_ID": context.run_id,
            "GD_TOOLS_WORKER_SLOT": str(worker_slot),
        }
    )
    if suite_name is None:
        env.pop("GD_TOOLS_SUITE_NAME", None)
    else:
        env["GD_TOOLS_SUITE_NAME"] = suite_name
    if context.snapshot_update:
        env["GD_TOOLS_SNAPSHOT_UPDATE"] = "1"
    if context.snapshot_check:
        env["GD_TOOLS_SNAPSHOT_CHECK"] = "1"
    else:
        # Clear any inherited value so disabled/default runs never inherit
        # check mode from a caller's CI environment.
        env.pop("GD_TOOLS_SNAPSHOT_CHECK", None)
    if context.strict_orphans:
        env["GD_TOOLS_STRICT_ORPHANS"] = "1"
    else:
        # Clear any inherited value so disabled/default runs never inherit
        # strict orphan enforcement from a caller's environment.
        env.pop("GD_TOOLS_STRICT_ORPHANS", None)
    return env


def _cleanup_batch_files(context: _SuiteContext, batch_index: int) -> None:
    """Remove transient batch-shared files once split or after failure."""
    for candidate in context.output_dir.glob(f"batch-{batch_index:04d}*"):
        if candidate.is_file():
            with contextlib.suppress(OSError):
                candidate.unlink()


def _batch_failure_outcomes(
    batch: NativeBatch,
    context: _SuiteContext,
    *,
    message: str,
    kind: str,
    expected: str,
    found: str,
    remedy: str,
) -> list[_SuiteOutcome]:
    outcomes: list[_SuiteOutcome] = []
    for index, suite in zip(batch.suite_indices, batch.suites):
        paths = _suite_artifact_paths(index, context)
        outcomes.append(
            _SuiteOutcome(
                tests=[
                    _process_error(
                        suite.name,
                        message,
                        diagnostics={
                            "kind": kind,
                            "expected": expected,
                            "found": found,
                            "remedy": remedy,
                        },
                    )
                ],
                has_error=True,
                suite_paths=(
                    paths if context.artifact_layout is not None else None
                ),
                retryable=True,
            )
        )
    return outcomes


def _load_events(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    events: list[dict[str, Any]] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        try:
            value = json.loads(stripped)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            events.append(value)
    return events


def _write_suite_events(
    events: list[dict[str, Any]],
    suite_name: str,
    suite_status: str,
    output_path: Path,
) -> None:
    selected: list[dict[str, Any]] = []
    finished: dict[str, Any] | None = None
    for event in events:
        kind = event.get("event")
        if kind == "run_started":
            copy = dict(event)
            copy["suite"] = suite_name
            selected.append(copy)
        elif kind == "run_finished":
            finished = dict(event)
        elif event.get("suite") == suite_name:
            copy = dict(event)
            copy["suite"] = suite_name
            selected.append(copy)
    if finished is not None:
        finished["suite"] = suite_name
        finished["status"] = suite_status
        selected.append(finished)
    if not selected:
        return
    lines = "".join(
        json.dumps(event, ensure_ascii=False) + "\n" for event in selected
    )
    with contextlib.suppress(OSError):
        atomic_write_text(output_path, lines)


def _split_batch_coverage(batch_shard: Path, suite_shards: list[Path]) -> None:
    if not suite_shards or not batch_shard.is_file():
        return
    try:
        data = json.loads(
            batch_shard.read_text(encoding="utf-8", errors="replace")
        )
    except (OSError, json.JSONDecodeError):
        return
    if not isinstance(data, dict) or data.get("version") != 1:
        return
    files = data.get("files", [])
    if not isinstance(files, list):
        return
    for position, target in enumerate(suite_shards):
        payload = dict(data)
        if position == 0:
            payload["files"] = files
        else:
            payload["files"] = [
                dict(item, hits={}) for item in files if isinstance(item, dict)
            ]
        _write_json_atomic(target, payload)


def _execute_batch(
    batch: NativeBatch,
    context: _SuiteContext,
) -> list[_SuiteOutcome]:
    """Run several compatible suites in one worker process and split results."""
    stem = f"batch-{batch.index:04d}"
    manifest_path = context.output_dir / f"{stem}.manifest.json"
    result_path = context.output_dir / f"{stem}.result.json"
    events_path = context.output_dir / f"{stem}.events.ndjson"
    log_path = context.output_dir / f"{stem}.log"
    screenshot_base = context.output_dir / stem
    batch_coverage_path = context.output_dir / f"{stem}.coverage.json"

    _cleanup_batch_files(context, batch.index)
    suite_paths_list: list[dict[str, Any]] = []
    for index, suite in zip(batch.suite_indices, batch.suites):
        paths = _suite_artifact_paths(index, context)
        suite_paths_list.append(paths)
        for key in ("result", "events", "log", "coverage"):
            with contextlib.suppress(OSError):
                paths[key].unlink(missing_ok=True)
        write_json_atomic(
            paths["manifest"],
            NativeManifest(
                project_root=context.project_root,
                runtime=suite.runtime,
                suites=[suite],
                coverage=_suite_coverage_for(paths, context),
            ),
        )

    batch_coverage = context.coverage or NativeCoverage()
    batch_coverage_shard: Path | None = None
    if context.coverage and context.coverage.enabled:
        batch_coverage = context.coverage.model_copy(
            update={"output_path": batch_coverage_path}
        )
        batch_coverage_shard = batch_coverage_path
    write_json_atomic(
        manifest_path,
        NativeManifest(
            project_root=context.project_root,
            runtime=batch.suites[0].runtime,
            suites=list(batch.suites),
            coverage=batch_coverage,
        ),
    )
    env = _build_runner_env(
        manifest_path=manifest_path,
        result_path=result_path,
        events_path=events_path,
        log_path=log_path,
        screenshot_path=screenshot_base,
        context=context,
        worker_slot=batch.worker_slot,
        suite_name=None,
    )
    command = [context.godot_binary]
    if all(
        suite.integration is None
        or suite.integration.mode == NativeExecutionMode.HEADLESS
        for suite in batch.suites
    ):
        command.append("--headless")
    command.extend(
        [
            "--path",
            str(context.project_root),
            "--script",
            context.runner_script,
            "--log-file",
            str(log_path),
        ]
    )

    process = _spawn_process(
        command,
        env=env,
        registry=context.registry,
        abort_event=context.abort_event,
    )
    try:
        stdout, stderr = process.communicate(timeout=context.process_timeout)
    except (subprocess.TimeoutExpired, TimeoutError):
        _kill_process_tree(process.pid)
        with contextlib.suppress(Exception):
            process.communicate()
        context.registry.remove(process)
        _cleanup_batch_files(context, batch.index)
        return _batch_failure_outcomes(
            batch,
            context,
            message=(
                "Godot batch process timed out after "
                f"{context.process_timeout:g}s"
            ),
            kind="process",
            expected=f"completion within {context.process_timeout:g}s",
            found="timeout",
            remedy=(
                "increase the timeout (--timeout or "
                "[test].timeout_seconds) and re-run"
            ),
        )
    context.registry.remove(process)
    returncode = process.returncode

    parsed_result = _read_native_result(result_path)
    if parsed_result is None:
        if result_path.is_file():
            kind = "protocol"
            remedy = (
                "the runner wrote an unreadable result.json; verify the "
                "gd-tools addon version matches the CLI protocol and re-run"
            )
            found = "unparseable result.json"
        else:
            kind = "engine"
            remedy = (
                f"inspect the engine log under {log_path.parent} and "
                "re-run the suites directly"
            )
            found = "no result.json"
        message_parts = [
            f"Godot process exited with code {returncode} ({found})",
            stdout.strip(),
            stderr.strip(),
        ]
        _cleanup_batch_files(context, batch.index)
        return _batch_failure_outcomes(
            batch,
            context,
            message="; ".join(part for part in message_parts if part),
            kind=kind,
            expected="a parseable native protocol result.json",
            found=found,
            remedy=remedy,
        )

    expected_returncode = {
        "passed": 0,
        "failed": 1,
        "error": 2,
        "cancelled": 1,
    }[parsed_result.status]
    if returncode != expected_returncode:
        _cleanup_batch_files(context, batch.index)
        return _batch_failure_outcomes(
            batch,
            context,
            message=(
                "Native result status "
                f"{parsed_result.status} disagrees with process exit "
                f"code {returncode}"
            ),
            kind="protocol",
            expected=(
                f"exit code {expected_returncode} for status "
                f"'{parsed_result.status}'"
            ),
            found=f"exit code {returncode}",
            remedy=(
                "re-run the suites directly to reproduce; report this if "
                "it persists"
            ),
        )

    by_suite: dict[str, list[NativeTestResult]] = {
        suite.name: [] for suite in batch.suites
    }
    unattributed = [
        test for test in parsed_result.tests if test.suite not in by_suite
    ]
    if unattributed:
        entry = unattributed[0]
        _cleanup_batch_files(context, batch.index)
        return _batch_failure_outcomes(
            batch,
            context,
            message=(
                "Native worker reported an unattributed error entry "
                f"{entry.suite}/{entry.name}: {entry.message}"
            ),
            kind="protocol",
            expected="every worker result entry attributed to a batch suite",
            found=f"unattributed entry {entry.suite}/{entry.name}",
            remedy=(
                "re-run the suites individually to attribute the failure; "
                "report this if it persists"
            ),
        )
    for test in parsed_result.tests:
        by_suite[test.suite].append(test)

    statuses: list[str] = []
    for suite in batch.suites:
        tests = by_suite[suite.name]
        if any(test.status == "error" for test in tests):
            statuses.append("error")
        elif any(
            test.status in {"failed", "timeout", "crashed"} for test in tests
        ):
            statuses.append("failed")
        else:
            statuses.append("passed")

    coverage_targets: list[Path] = []
    if context.coverage and context.coverage.enabled:
        coverage_targets = [paths["coverage"] for paths in suite_paths_list]
        for target in coverage_targets:
            with contextlib.suppress(OSError):
                target.unlink(missing_ok=True)
        if batch_coverage_shard is not None:
            _split_batch_coverage(batch_coverage_shard, coverage_targets)

    events = _load_events(events_path)
    log_text: str | None = None
    if log_path.is_file():
        with contextlib.suppress(OSError):
            log_text = log_path.read_text(encoding="utf-8", errors="replace")
    omissions = list(parsed_result.diagnostics.get("coverage_omissions", []))
    engine_warnings = list(parsed_result.engine_warnings)

    outcomes: list[_SuiteOutcome] = []
    for position, (index, suite) in enumerate(
        zip(batch.suite_indices, batch.suites)
    ):
        paths = suite_paths_list[position]
        tests: list[NativeTestResult] = []
        for test in by_suite[suite.name]:
            diagnostics = dict(test.diagnostics)
            old_screenshot = diagnostics.get("screenshot")
            if old_screenshot:
                old_path = Path(str(old_screenshot))
                target_screenshot = Path(
                    f"{paths['screenshot_base']}.{test.name}.failure.png"
                )
                if old_path != target_screenshot and old_path.is_file():
                    with contextlib.suppress(OSError):
                        target_screenshot.parent.mkdir(
                            parents=True, exist_ok=True
                        )
                        old_path.replace(target_screenshot)
                        diagnostics["screenshot"] = str(target_screenshot)
                elif old_path == target_screenshot:
                    diagnostics["screenshot"] = str(target_screenshot)
            if diagnostics != test.diagnostics:
                test = test.model_copy(update={"diagnostics": diagnostics})
            tests.append(test)

        suite_status = statuses[position]
        result_payload = parsed_result.model_copy(
            update={
                "run_id": context.run_id,
                "status": suite_status,
                "tests": tests,
                "diagnostics": (
                    {"coverage_omissions": omissions} if omissions else {}
                ),
                "stdout": "",
                "stderr": "",
            }
        )
        write_json_atomic(paths["result"], result_payload)
        _write_suite_events(events, suite.name, suite_status, paths["events"])
        if log_text is not None:
            with contextlib.suppress(OSError):
                atomic_write_text(paths["log"], log_text)
        if context.artifact_layout is not None:
            paths["screenshots"] = [
                Path(test.diagnostics["screenshot"])
                for test in tests
                if test.diagnostics.get("screenshot")
            ]
        has_error = suite_status == "error"
        has_failure = suite_status == "failed"
        outcomes.append(
            _SuiteOutcome(
                tests=tests,
                stdout=stdout if position == 0 else "",
                stderr=stderr if position == 0 else "",
                has_failure=has_failure,
                has_error=has_error,
                suite_paths=(
                    paths if context.artifact_layout is not None else None
                ),
                coverage_shard=(
                    coverage_targets[position] if coverage_targets else None
                ),
                engine_warnings=list(engine_warnings),
                coverage_omissions=list(omissions),
            )
        )
    _cleanup_batch_files(context, batch.index)
    return outcomes


def _resolve_path(project_root: Path, path: Path | None) -> Path | None:
    if path is None:
        return None
    return path if path.is_absolute() else project_root / path


def _merge_coverage_shards(
    shard_paths: list[Path], output_path: Path | None
) -> bool:
    if output_path is None or not shard_paths:
        return False

    merged: dict[int, dict[int, int]] = {}
    generated_at = ""
    omitted: list[dict[str, Any]] = []
    loaded_shards = 0
    for shard_path in shard_paths:
        if not shard_path.is_file():
            continue
        try:
            data = json.loads(shard_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return False
        if not isinstance(data, dict) or data.get("version") != 1:
            return False
        loaded_shards += 1
        generated_at = str(data.get("generated_at", generated_at))
        # R5: carry the collector-reported omissions into the merged data so
        # the terminal report keeps the real reasons instead of generic
        # fallbacks. Every shard instruments the same plan, so dedupe.
        for omission in data.get("omitted", []):
            if isinstance(omission, dict) and omission not in omitted:
                omitted.append(omission)
        for file_data in data.get("files", []):
            file_id = int(file_data.get("file_id", -1))
            if file_id < 0:
                return False
            file_hits = merged.setdefault(file_id, {})
            for line_id, count in file_data.get("hits", {}).items():
                file_hits[int(line_id)] = file_hits.get(int(line_id), 0) + int(
                    count
                )

    if loaded_shards == 0:
        # Every shard was missing: merging nothing must not masquerade as
        # a successful (empty) coverage run. Report failure without
        # writing a merged document so thresholds stay honest.
        return False
    files = [
        {
            "file_id": file_id,
            "hits": {str(line_id): count for line_id, count in hits.items()},
        }
        for file_id, hits in sorted(merged.items())
    ]
    payload: dict[str, Any] = {
        "version": 1,
        "generated_at": generated_at,
        "files": files,
    }
    if omitted:
        payload["omitted"] = omitted
    return _write_json_atomic(output_path, payload)


def _write_json_atomic(path: Path, data: dict) -> bool:
    """Write a JSON document atomically, reporting failure as ``False``."""
    try:
        atomic_write_json(path, data)
    except (OSError, TypeError, ValueError):
        return False
    return True


def _read_native_result(path: Path) -> NativeRunResult | None:
    if not path.is_file():
        return None
    try:
        return NativeRunResult.model_validate_json(
            path.read_text(encoding="utf-8")
        )
    except (OSError, ValidationError, ValueError):
        return None


def _process_error(
    suite_name: str,
    message: str,
    diagnostics: dict[str, Any] | None = None,
) -> NativeTestResult:
    return NativeTestResult(
        suite=suite_name,
        name="<process>",
        status="error",
        message=message,
        diagnostics=diagnostics or {"kind": "process"},
    )
