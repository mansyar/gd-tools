"""Watch loop orchestrating event observation, coalescing and test runs."""

from __future__ import annotations

import os
import sys
import time
from collections.abc import Callable, Iterator
from enum import Enum, auto
from pathlib import Path
from typing import Protocol

from gd_tools.native_test.protocol import NativeRunResult, NativeSuite
from gd_tools.watch.coalescer import DEFAULT_DEBOUNCE_SECONDS, RunCoalescer
from gd_tools.watch.mapping import select_for_changes
from gd_tools.watch.observer import FileEvent
from gd_tools.watch.scope import WatchAction, classify_event

KEYS_HINT = "Keys: [a] run all  [f] rerun failed  [r/Enter] rerun  [q] quit"

_FAILED_STATUSES = {"failed", "timeout", "error", "crashed"}


class EventSource(Protocol):
    """Minimal interface the watch loop needs from an event source."""

    def events(self) -> Iterator[FileEvent | None]:
        """Yield file events, with ``None`` poll ticks between arrivals."""
        ...

    def stop(self) -> None:
        """Terminate the event stream."""
        ...


class WatchCommand(Enum):
    """Interactive command dispatched from a single terminal keypress."""

    RUN_ALL = auto()
    RERUN_FAILED = auto()
    RERUN = auto()
    QUIT = auto()
    NONE = auto()


def dispatch_watch_key(key: str | None) -> WatchCommand:
    """Map a single key press to an interactive watch command.

    Pure and side-effect free so tests can exercise ``a``/``f``/``r``/``q``
    and Enter without a terminal. Unknown or absent keys are a no-op.

    Args:
        key: Raw key text, or ``None`` when no key was pressed.

    Returns:
        The matching :class:`WatchCommand`, or ``NONE``.
    """
    if key is None:
        return WatchCommand.NONE
    if key in ("\r", "\n", ""):
        return WatchCommand.RERUN
    normalized = key.strip().lower()
    if normalized == "a":
        return WatchCommand.RUN_ALL
    if normalized == "f":
        return WatchCommand.RERUN_FAILED
    if normalized == "r":
        return WatchCommand.RERUN
    if normalized == "q":
        return WatchCommand.QUIT
    return WatchCommand.NONE


def is_interactive() -> bool:
    """Return whether hotkeys should be polled for this process.

    Always False under ``CI=true`` or when stdin is not a real terminal, so
    tests and non-interactive runs never block on key input.
    """
    if os.environ.get("CI", "").strip().lower() == "true":
        return False
    try:
        return bool(sys.stdin.isatty())
    except (AttributeError, OSError, ValueError):
        return False


def _posix_cbreak() -> Callable[[], None] | None:
    """Enable cbreak on POSIX stdin for an interactive watch session.

    Cbreak lets single keypresses arrive without Enter while keeping
    Ctrl+C as SIGINT. The returned callback restores the original termios
    attributes; ``None`` means hotkeys degrade to safe reads (no TTY,
    non-POSIX, or any setup failure).

    Returns:
        A restore callback when cbreak was enabled, otherwise ``None``.
    """
    if os.name == "nt":
        return None
    try:
        if not sys.stdin.isatty():
            return None
        import termios
        import tty

        descriptor = sys.stdin.fileno()
        original = termios.tcgetattr(descriptor)
        tty.setcbreak(descriptor)
    except Exception:  # noqa: BLE001 - never let terminal access crash watch
        return None

    def restore() -> None:
        try:
            termios.tcsetattr(descriptor, termios.TCSADRAIN, original)
        except Exception:  # noqa: BLE001 - restore must never crash watch
            pass

    return restore


def _read_key() -> str | None:
    """Poll one key without blocking, degrading to ``None`` on failure.

    Uses ``msvcrt`` on Windows. On POSIX, cbreak is enabled once for the
    whole interactive session by :func:`_posix_cbreak`, so a non-blocking
    select plus a single-character read is enough here; no per-keypress
    terminal mode toggling is needed. Any terminal access failure simply
    disables hotkeys.
    """
    try:
        if os.name == "nt":
            import msvcrt

            if not msvcrt.kbhit():
                return None
            key = msvcrt.getwch()
            if key in ("\x00", "\xe0"):
                msvcrt.getwch()
                return None
            return key
        import select

        if not select.select([sys.stdin], [], [], 0)[0]:
            return None
        return sys.stdin.read(1)
    except Exception:  # noqa: BLE001 - never let terminal access crash watch
        return None


def _failed_suites(
    suites: list[NativeSuite], result: NativeRunResult
) -> list[NativeSuite]:
    """Return the suites whose tests failed in ``result``.

    Per-test statuses are preferred. A run that failed at the suite/run
    level without per-test detail keeps the whole last selection so ``f``
    still has a meaningful target instead of running nothing.
    """
    failed_names = {
        test.suite for test in result.tests if test.status in _FAILED_STATUSES
    }
    if failed_names:
        return [
            suite
            for suite in suites
            if suite.name in failed_names or suite.path in failed_names
        ]
    if result.status in ("failed", "error"):
        return list(suites)
    return []


def watch_loop(
    project_root: Path,
    *,
    discover: Callable[[], list[NativeSuite]],
    runner: Callable[[list[NativeSuite]], NativeRunResult],
    event_source: EventSource,
    clock: Callable[[], float],
    sleep: Callable[[float], None] = time.sleep,
    debounce_seconds: float = DEFAULT_DEBOUNCE_SECONDS,
    output: Callable[[str], None] = print,
    interactive: bool | None = None,
    key_source: Callable[[], str | None] | None = None,
    terminal_setup: Callable[[], Callable[[], None] | None] | None = None,
) -> int:
    """Run the watch session until interrupted or quit.

    Performs one full-suite run up front, then observes file events: each
    coalesced change re-runs the graph/stem selected suites, or the full
    suite when a global config or unmapped runtime change requires it. In
    interactive TTY sessions, ``a``/``f``/``r``/Enter/``q`` dispatch the
    matching command; hotkeys are never polled under ``CI=true`` or a
    non-TTY stdin. On POSIX, an interactive session enables cbreak once
    and restores the original terminal attributes on exit. The session
    ends on Ctrl+C, ``q``, or source shutdown.

    Args:
        project_root: Godot project root.
        discover: Returns the currently runnable suites; invoked once per
            run so new files and active filters are re-applied each time.
        runner: Executes the given suites and returns the run result.
        event_source: Object exposing ``events()`` (yields
            :class:`FileEvent` or ``None`` ticks) and ``stop()``.
        clock: Monotonic time callable for the coalescer.
        sleep: Wait between poll ticks; injectable for tests.
        debounce_seconds: Quiet period after the latest change before a
            run becomes due; injectable for tests and fast e2e.
        output: Status-line sink.
        interactive: Enable hotkey polling; ``None`` auto-detects a real
            terminal (disabled under ``CI=true``).
        key_source: Injectable key poll callback for deterministic tests.
        terminal_setup: Injectable cbreak setup returning a restore
            callback; ``None`` uses :func:`_posix_cbreak`.

    Returns:
        The process exit code: always ``0`` for a watch session.
    """
    if interactive is None:
        interactive = key_source is not None or is_interactive()
    poll: Callable[[], str | None] | None = (
        key_source
        if key_source is not None
        else (_read_key if interactive else None)
    )

    coalescer = RunCoalescer(clock=clock, debounce_seconds=debounce_seconds)
    run_number = 0
    changed: set[str] = set()
    last_selection: list[NativeSuite] = []
    failed_suites: list[NativeSuite] = []

    def run(suites: list[NativeSuite]) -> None:
        nonlocal run_number, last_selection, failed_suites
        run_number += 1
        last_selection = list(suites)
        result = runner(suites)
        failed_suites = _failed_suites(suites, result)
        output(f"Run {run_number}: {result.status} ({len(result.tests)} tests)")

    if interactive:
        output(KEYS_HINT)
        if terminal_setup is None:
            terminal_setup = _posix_cbreak
        restore_terminal = terminal_setup()
    else:
        restore_terminal = None
    try:
        run(discover())
        event_stream: Iterator[FileEvent | None] = event_source.events()
        for event in event_stream:
            if event is None:
                sleep(0.05)
                if poll is not None:
                    command = dispatch_watch_key(poll())
                    if command is WatchCommand.QUIT:
                        output("Quitting watch session.")
                        break
                    if command is WatchCommand.RUN_ALL:
                        run(discover())
                        continue
                    if command is WatchCommand.RERUN_FAILED:
                        if failed_suites:
                            run(failed_suites)
                        else:
                            output("No failed suites to re-run.")
                        continue
                    if command is WatchCommand.RERUN and last_selection:
                        run(last_selection)
                        continue
                if coalescer.should_run():
                    coalescer.start_run()
                    suites = discover()
                    selection = select_for_changes(
                        changed, project_root, suites
                    )
                    if selection.run_all:
                        if selection.global_change:
                            output("Global config changed; running full suite.")
                        for path in selection.unmapped:
                            output(
                                f"No suite mapped for '{path}';"
                                " running full suite."
                            )
                        run(suites)
                    elif selection.selected:
                        run(selection.selected)
                    else:
                        for path in selection.ignored:
                            output(f"Ignoring non-runtime change '{path}'.")
                    changed.clear()
                    coalescer.finish_run()
            else:
                if classify_event(event.event_type) is WatchAction.RUN:
                    coalescer.notify_change()
                    changed.add(event.path)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            event_source.stop()
        finally:
            if restore_terminal is not None:
                restore_terminal()
    return 0
