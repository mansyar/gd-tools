"""Interactive watch session: wires the watch loop to the native runtime."""

from __future__ import annotations

import time
from collections.abc import Callable

import click

from gd_tools.config import GdToolsConfig, find_project_root
from gd_tools.errors import GdToolsError, TestFailureError
from gd_tools.godot import find_godot
from gd_tools.native_test.command import run_native_test_command
from gd_tools.native_test.discovery import (
    NativeDiscoveryError,
    discover_native_suites,
)
from gd_tools.native_test.ordering import resolve_seed
from gd_tools.native_test.protocol import (
    NativeRunResult,
    NativeSuite,
    NativeTestResult,
)
from gd_tools.test_results import TestResult
from gd_tools.watch.coalescer import DEFAULT_DEBOUNCE_SECONDS
from gd_tools.watch.loop import watch_loop
from gd_tools.watch.observer import WatchdogEventSource
from gd_tools.watch.scope import resolve_watched_files

WATCH_BANNER = (
    "Watching {count} files (.gd, .tscn, .tres, project.godot; "
    "atomic-save moves included). Press Ctrl+C or 'q' to stop; "
    "TTY keys: a=all, f=failed, r/Enter=rerun."
)

_STATUS_MAP = {
    "pass": "passed",
    "fail": "failed",
    "skip": "skipped",
}


def _watch_result(result: TestResult | None, status: str) -> NativeRunResult:
    """Map a native command result into the loop's summary result.

    The per-test breakdown is carried over (with statuses translated to
    the native protocol vocabulary) so the watch loop can report how many
    tests each run executed.
    """
    if result is None:
        return NativeRunResult(run_id="watch", status=status)
    tests = [
        NativeTestResult(
            suite=detail.suite,
            name=detail.name,
            status=_STATUS_MAP.get(detail.status, "error"),
            duration_seconds=detail.duration,
            message=detail.message,
        )
        for detail in result.test_details
    ]
    return NativeRunResult(run_id="watch", status=status, tests=tests)


def run_watch_mode(
    config: GdToolsConfig,
    *,
    coverage: bool = False,
    min_percent: int | None = None,
    min_branch_percent: int | None = None,
    suite: str | None = None,
    test_name: str | None = None,
    junit_xml: str | None = None,
    timeout: int | None = 300,
    tags: tuple[str, ...] | None = None,
    test_timeout: float | None = None,
    show_uncovered: bool = False,
    no_cache: bool = False,
    parallel: int | None = None,
    durations: int | None = None,
    snapshot_update: bool = False,
    snapshot_check: bool = False,
    exitfirst: bool = False,
    random_order: bool = False,
    seed: int | None = None,
    strict_orphans: bool = False,
    isolate: str | None = None,
    event_source: WatchdogEventSource | None = None,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
    debounce_seconds: float = DEFAULT_DEBOUNCE_SECONDS,
    output: Callable[[str], None] = click.echo,
    interactive: bool | None = None,
    key_source: Callable[[], str | None] | None = None,
) -> int:
    """Run the interactive watch session and return the process exit code.

    Validates the environment up front (startup failures propagate as
    ``GdToolsError`` so the CLI exits 2), prints the watching banner, then
    loops: a debounced save of a watched ``.gd``/``.tscn``/``.tres`` file
    (including an atomic-save ``moved`` event) or root ``project.godot``
    triggers exactly one re-run of the dependency-graph selected affected
    suites, with a full run for global config or an unmapped runtime file.
    Per-run failures are reported and do not abort the session; Ctrl+C or
    the ``q`` hotkey ends it. Hotkeys are active only on a real TTY and are
    bypassed under ``CI=true``.

    Args:
        config: Project configuration.
        coverage: Collect and report coverage on every run.
        min_percent: Optional coverage threshold.
        min_branch_percent: Optional branch coverage threshold, forwarded
            to every watch re-run.
        suite: Optional exact suite filter applied on every run.
        test_name: Optional exact test filter applied on every run.
        junit_xml: Optional JUnit XML output path per run.
        timeout: Godot import and per-suite process timeout in seconds.
        tags: Optional suite tag filters; defaults to configured tags.
        test_timeout: Optional per-test timeout override in seconds.
        show_uncovered: Include uncovered lines in coverage summaries.
        no_cache: Bypass the coverage plan cache.
        parallel: Optional worker count forwarded to every watch re-run.
        durations: Optional slowest-tests count forwarded to every watch
            re-run; 0 lists every test, None disables the report.
        snapshot_update: Rewrite mismatched snapshots instead of failing
            their tests, on every watch re-run.
        snapshot_check: Fail missing snapshots instead of writing them,
            on every watch re-run.
        random_order: Shuffle the execution order of the selected suites
            and of the test methods within each suite, on every re-run.
        seed: Shuffle seed forwarded to every re-run. Passing one pins the
            whole session to a single reproducible order.
        strict_orphans: Fail tests that leak orphan nodes instead of
            warning, on every watch re-run.
        isolate: Optional suite isolation mode (``"suite"``) forwarded to
            every watch re-run; None keeps default batching.
        event_source: Injectable event source (defaults to watchdog).
        clock: Injectable clock for debounce timing.
        sleep: Injectable sleep used between poll ticks.
        debounce_seconds: Quiet period after the latest change before a
            run becomes due; injectable for tests and fast e2e.
        output: Injectable output sink (defaults to ``click.echo``).
        interactive: Enable the TTY hotkey loop; ``None`` auto-detects a
            real terminal and disables it under ``CI=true``.
        key_source: Injectable poll callback returning the pressed key (or
            ``None``); used by tests to drive hotkeys deterministically.

    Returns:
        The process exit code (0 after a clean Ctrl+C or ``q`` shutdown).
    """
    project_root = find_project_root()
    godot_info = find_godot(config.godot)
    if not godot_info.is_valid:
        raise GdToolsError(
            f"Godot {godot_info.version} is not supported; "
            "gd-tools requires Godot 4.5+"
        )

    watched = resolve_watched_files(project_root)
    banner = WATCH_BANNER.format(count=len(watched))
    output(banner)

    # One seed for the whole session keeps successive re-runs comparable; a
    # fresh seed per re-run would make two watch runs incomparable (FR-18).
    # An explicit seed pins it, otherwise it is generated once here.
    session_seed: int | None = None
    if random_order:
        session_seed = resolve_seed(seed, None)

    selected_tags = list(tags) if tags else list(config.test.tags)
    effective_test_timeout = (
        test_timeout
        if test_timeout is not None
        else config.test.timeout_seconds
    )
    test_dirs = list(config.test.test_dirs)
    retries = config.test.retries

    last_discovered: list[NativeSuite] = []

    def discover() -> list[NativeSuite]:
        """Resolve the current suites; transient discovery gaps yield none."""
        nonlocal last_discovered
        try:
            last_discovered = discover_native_suites(
                project_root,
                test_dirs,
                suite=suite,
                test=test_name,
                tags=selected_tags,
                timeout_seconds=effective_test_timeout,
                retries=retries,
            )
        except NativeDiscoveryError:
            last_discovered = []
        return last_discovered

    def runner(suites: list[NativeSuite]) -> NativeRunResult:
        """Execute one run through the existing native command pipeline.

        A single narrowed suite uses the exact ``suite`` filter (existing
        convention); a multi-suite narrowed selection passes the exact
        ``suite_paths`` so only those suites execute instead of degrading to
        a full run. Full runs preserve the caller's configured ``--suite``
        (``discover()`` already applies it) and otherwise pass no narrowing
        filter at all. The native run's per-test breakdown is carried back
        so the loop can report test counts and track failed suites for the
        ``f`` hotkey.
        """
        selected_paths = {selected.path for selected in suites}
        all_paths = {found.path for found in last_discovered}
        is_full = bool(selected_paths) and selected_paths == all_paths
        # discover() already applied the configured --suite, so the
        # full-run shortcut must not drop it.
        suite_filter: str | None = suite
        suite_paths: list[str] | None = None
        if not is_full:
            if len(suites) == 1:
                suite_filter = suites[0].name
            elif suites:
                suite_paths = [selected.path for selected in suites]
        click.clear()
        output(banner)
        native_kwargs = {
            "coverage": coverage,
            "min_percent": min_percent,
            "min_branch_percent": min_branch_percent,
            "suite": suite_filter,
            "suite_paths": suite_paths,
            "test_name": test_name,
            "junit_xml": junit_xml,
            "timeout": timeout,
            "tags": selected_tags,
            "test_timeout": test_timeout,
            "show_uncovered": show_uncovered,
            "no_cache": no_cache,
            "parallel": parallel,
            "durations": durations,
            "snapshot_update": snapshot_update,
            "snapshot_check": snapshot_check,
            "exitfirst": exitfirst,
            "random_order": random_order,
            "seed": session_seed,
            "strict_orphans": strict_orphans,
        }
        if isolate is not None:
            native_kwargs["isolate"] = isolate
        try:
            result = run_native_test_command(config, **native_kwargs)
        except TestFailureError as exc:
            return _watch_result(getattr(exc, "result", None), "failed")
        except GdToolsError as exc:
            output(f"Error: {exc}")
            return NativeRunResult(run_id="watch", status="error")
        return _watch_result(result, "passed")

    return watch_loop(
        project_root,
        discover=discover,
        runner=runner,
        event_source=event_source or WatchdogEventSource(project_root),
        clock=clock,
        sleep=sleep,
        debounce_seconds=debounce_seconds,
        output=output,
        interactive=interactive,
        key_source=key_source,
    )
