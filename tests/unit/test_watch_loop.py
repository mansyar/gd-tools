"""Unit tests for the watch loop orchestration."""

import os
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from gd_tools.native_test.protocol import (
    NativeRunResult,
    NativeSuite,
    NativeTestResult,
)

from gd_tools.watch.loop import (
    KEYS_HINT,
    WatchCommand,
    _failed_suites,
    _posix_cbreak,
    _read_key,
    dispatch_watch_key,
    is_interactive,
    watch_loop,
)
from gd_tools.watch.observer import FileEvent

pytestmark = pytest.mark.unit

SUITE = NativeSuite(name="test_enemy", path="res://tests/test_enemy.gd")


class FakeClock:
    """Controllable monotonic clock."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class FakeEventSource:
    """Scripted event source supporting mid-run pushes."""

    def __init__(self, *events) -> None:
        self._events = list(events)
        self._index = 0
        self.stopped = False

    def push(self, event) -> None:
        self._events.append(event)

    def events(self):
        while not self.stopped:
            if self._index < len(self._events):
                event = self._events[self._index]
                self._index += 1
                yield event
            else:
                yield None

    def stop(self) -> None:
        self.stopped = True


class FakeRunner:
    """Records run invocations; hooks fire before each run returns."""

    def __init__(self, on_call=None) -> None:
        self.calls: list[list[str]] = []
        self._on_call = on_call

    def __call__(self, suites):
        self.calls.append([s.path for s in suites])
        if self._on_call is not None:
            self._on_call(len(self.calls))
        return NativeRunResult(
            run_id=f"r{len(self.calls)}", status="passed", tests=[]
        )


def _run_loop(source, discover, runner, clock, output):
    return watch_loop(
        Path(".").resolve(),
        discover=discover,
        runner=runner,
        event_source=source,
        clock=clock,
        sleep=lambda seconds: clock.advance(0.5),
        output=output.append,
    )


def test_initial_full_run_then_mapped_rerun():
    """The loop runs the full suite once, then re-runs the mapped suite."""
    clock = FakeClock()
    source = FakeEventSource(FileEvent("src/enemy.gd", "modified"))
    discover_calls: list[int] = []

    def discover():
        discover_calls.append(1)
        return [SUITE]

    def on_call(n):
        if n >= 2:
            source.stop()

    runner = FakeRunner(on_call)
    output: list[str] = []

    exit_code = _run_loop(source, discover, runner, clock, output)

    assert exit_code == 0
    assert len(runner.calls) == 2
    assert runner.calls[0] == ["res://tests/test_enemy.gd"]
    assert runner.calls[1] == ["res://tests/test_enemy.gd"]
    assert len(discover_calls) == 2
    assert source.stopped is True


def test_no_match_falls_back_to_full_run_with_explicit_status():
    """A changed file with no mapped suite re-runs everything, with a note."""
    clock = FakeClock()
    source = FakeEventSource(FileEvent("src/player.gd", "modified"))
    discover_calls: list[int] = []

    def discover():
        discover_calls.append(1)
        return [SUITE]

    def on_call(n):
        if n >= 2:
            source.stop()

    runner = FakeRunner(on_call)
    output: list[str] = []

    _run_loop(source, discover, runner, clock, output)

    assert runner.calls[1] == ["res://tests/test_enemy.gd"]
    assert any("full suite" in line for line in output)
    assert any("src/player.gd" in line for line in output)


def test_events_during_run_queue_exactly_one_rerun():
    """Bursts of saves during a run produce one further run, not many."""
    clock = FakeClock()
    source = FakeEventSource()
    discover_calls: list[int] = []

    def discover():
        discover_calls.append(1)
        return [SUITE]

    def on_call(n):
        if n == 1:
            source.push(FileEvent("src/enemy.gd", "modified"))
            source.push(FileEvent("src/enemy.gd", "modified"))
        elif n == 2:
            source.push(FileEvent("src/enemy.gd", "modified"))
            source.push(FileEvent("src/enemy.gd", "created"))
        else:
            source.stop()

    runner = FakeRunner(on_call)
    output: list[str] = []

    _run_loop(source, discover, runner, clock, output)

    assert len(runner.calls) == 3
    assert len(discover_calls) == 3
    assert runner.calls[1] == ["res://tests/test_enemy.gd"]
    assert runner.calls[2] == ["res://tests/test_enemy.gd"]


def test_keyboard_interrupt_exits_cleanly():
    """Ctrl+C during the watch phase stops the source and exits 0."""
    clock = FakeClock()

    class InterruptingSource:
        def __init__(self) -> None:
            self.stopped = False

        def events(self):
            raise KeyboardInterrupt
            yield  # pragma: no cover - makes this a generator

        def stop(self) -> None:
            self.stopped = True

    source = InterruptingSource()
    discover_calls: list[int] = []

    def discover():
        discover_calls.append(1)
        return [SUITE]

    runner = FakeRunner()
    output: list[str] = []

    exit_code = _run_loop(source, discover, runner, clock, output)

    assert exit_code == 0
    assert source.stopped is True
    assert len(runner.calls) == 1


def test_output_reports_run_status_lines():
    """Each run prints a status line with the run outcome."""
    clock = FakeClock()
    source = FakeEventSource(FileEvent("src/enemy.gd", "modified"))
    discover_calls: list[int] = []

    def discover():
        discover_calls.append(1)
        return [SUITE]

    def on_call(n):
        if n >= 2:
            source.stop()

    runner = FakeRunner(on_call)
    output: list[str] = []

    _run_loop(source, discover, runner, clock, output)

    assert len([line for line in output if "passed" in line]) == 2


def test_coalesced_batch_reruns_all_mapped_suites():
    """Multiple changed files map to all affected suites in one run."""
    clock = FakeClock()
    source = FakeEventSource(
        FileEvent("src/enemy.gd", "modified"),
        FileEvent("src/player.gd", "modified"),
    )
    suites = [
        SUITE,
        NativeSuite(name="test_player", path="res://tests/test_player.gd"),
    ]

    def discover():
        return list(suites)

    def on_call(n):
        if n >= 2:
            source.stop()

    runner = FakeRunner(on_call)
    output: list[str] = []

    _run_loop(source, discover, runner, clock, output)

    assert runner.calls[1] == [
        "res://tests/test_enemy.gd",
        "res://tests/test_player.gd",
    ]


def test_batch_with_any_unmapped_file_falls_back_to_full_suite():
    """One unmapped file in a batch forces a full-suite fallback run."""
    clock = FakeClock()
    source = FakeEventSource(
        FileEvent("src/enemy.gd", "modified"),
        FileEvent("src/helper.gd", "modified"),
    )

    def discover():
        return [SUITE]

    def on_call(n):
        if n >= 2:
            source.stop()

    runner = FakeRunner(on_call)
    output: list[str] = []

    _run_loop(source, discover, runner, clock, output)

    assert runner.calls[1] == ["res://tests/test_enemy.gd"]
    assert any("src/helper.gd" in line for line in output)


def test_zero_debounce_reruns_without_clock_advance():
    """debounce_seconds=0.0 lets an event trigger a rerun with no wait."""
    clock = FakeClock()
    source = FakeEventSource(FileEvent("src/enemy.gd", "modified"))

    def discover():
        return [SUITE]

    def on_call(n):
        if n >= 2:
            source.stop()

    runner = FakeRunner(on_call)
    output: list[str] = []

    exit_code = watch_loop(
        Path(".").resolve(),
        discover=discover,
        runner=runner,
        event_source=source,
        clock=clock,
        sleep=lambda _seconds: None,
        output=output.append,
        debounce_seconds=0.0,
    )

    assert exit_code == 0
    assert len(runner.calls) == 2


class ScriptedKeys:
    """Return queued keys once, then ``None`` for every later poll."""

    def __init__(self, *keys) -> None:
        self._keys = list(keys)

    def __call__(self) -> str | None:
        if self._keys:
            return self._keys.pop(0)
        return None


class FailingRunner:
    """Fail the first run so the ``f`` hotkey has a target."""

    def __init__(self, source) -> None:
        self.source = source
        self.calls: list[list[str]] = []

    def __call__(self, suites):
        self.calls.append([suite.path for suite in suites])
        if len(self.calls) == 1:
            return NativeRunResult(
                run_id="r1",
                status="failed",
                tests=[
                    NativeTestResult(
                        suite=SUITE.path, name="test_x", status="failed"
                    )
                ],
            )
        self.source.stop()
        return NativeRunResult(run_id="r2", status="passed", tests=[])


def _interactive_loop(source, keys, runner, output):
    """Run a watch loop with injected keys and no real terminal access."""
    return watch_loop(
        Path(".").resolve(),
        discover=lambda: [SUITE],
        runner=runner,
        event_source=source,
        clock=FakeClock(),
        sleep=lambda _seconds: None,
        output=output.append,
        interactive=True,
        key_source=ScriptedKeys(*keys),
    )


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        ("a", WatchCommand.RUN_ALL),
        ("A", WatchCommand.RUN_ALL),
        (" f ", WatchCommand.RERUN_FAILED),
        ("r", WatchCommand.RERUN),
        ("\r", WatchCommand.RERUN),
        ("\n", WatchCommand.RERUN),
        ("", WatchCommand.RERUN),
        ("q", WatchCommand.QUIT),
        (None, WatchCommand.NONE),
        ("z", WatchCommand.NONE),
    ],
)
def test_dispatch_watch_key(key, expected):
    """Pure dispatcher recognizes every documented key."""
    assert dispatch_watch_key(key) is expected


def test_is_interactive_respects_ci_and_tty(monkeypatch):
    """Hotkeys stay off under CI and non-TTY stdin."""
    monkeypatch.setenv("CI", "true")
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(isatty=lambda: True))
    assert is_interactive() is False

    monkeypatch.delenv("CI")
    assert is_interactive() is True

    monkeypatch.setattr(sys, "stdin", SimpleNamespace(isatty=lambda: False))
    assert is_interactive() is False


def test_interactive_banner_prints_keys_hint():
    """Interactive sessions advertise the available hotkeys."""
    source = FakeEventSource()
    output: list[str] = []
    runner = FakeRunner(lambda n: source.stop() if n >= 1 else None)

    _interactive_loop(source, (), runner, output)

    assert KEYS_HINT in output


def test_key_a_runs_all_suites():
    """``a`` triggers a fresh full-suite run."""
    source = FakeEventSource()
    output: list[str] = []
    runner = FakeRunner(lambda n: source.stop() if n >= 2 else None)

    _interactive_loop(source, ("a",), runner, output)

    assert runner.calls == [[SUITE.path], [SUITE.path]]


def test_key_enter_reruns_last_selection():
    """Enter and ``r`` rerun the most recent selection."""
    source = FakeEventSource()
    output: list[str] = []
    runner = FakeRunner(lambda n: source.stop() if n >= 2 else None)

    _interactive_loop(source, ("\r",), runner, output)

    assert len(runner.calls) == 2


def test_key_f_without_failures_reports_and_does_not_run():
    """``f`` with no prior failures prints guidance and skips the run."""
    source = FakeEventSource()
    output: list[str] = []
    runner = FakeRunner()

    _interactive_loop(source, ("f", "q"), runner, output)

    assert "No failed suites to re-run." in output
    assert len(runner.calls) == 1


def test_key_f_reruns_failed_suites():
    """``f`` reruns only suites with failed tests."""
    source = FakeEventSource()
    output: list[str] = []
    runner = FailingRunner(source)

    _interactive_loop(source, ("f",), runner, output)

    assert runner.calls == [[SUITE.path], [SUITE.path]]


def test_key_q_quits_and_stops_source():
    """``q`` ends the session cleanly without another run."""
    source = FakeEventSource()
    output: list[str] = []
    runner = FakeRunner()

    exit_code = _interactive_loop(source, ("q",), runner, output)

    assert exit_code == 0
    assert source.stopped is True
    assert "Quitting watch session." in output
    assert len(runner.calls) == 1


def test_failed_suites_from_test_statuses():
    """Per-test failures identify the suites to re-run."""
    result = NativeRunResult(
        run_id="r1",
        status="passed",
        tests=[
            NativeTestResult(suite=SUITE.path, name="ok", status="passed"),
            NativeTestResult(suite=SUITE.path, name="bad", status="failed"),
        ],
    )

    assert _failed_suites([SUITE], result) == [SUITE]


def test_failed_suites_run_level_fallback():
    """A run-level failure keeps the whole selection as the re-run target."""
    result = NativeRunResult(run_id="r1", status="error", tests=[])

    assert _failed_suites([SUITE], result) == [SUITE]
    assert (
        _failed_suites(
            [SUITE],
            NativeRunResult(run_id="r2", status="passed", tests=[]),
        )
        == []
    )


class _FakeTTY:
    """Fake termios/tty modules for platform-safe cbreak lifecycle tests."""

    def __init__(self, *, fail_setcbreak: bool = False) -> None:
        self.cbreak_calls: list[int] = []
        self.restore_calls: list[tuple[int, int, object]] = []
        self.fail_setcbreak = fail_setcbreak
        self.termios = SimpleNamespace(
            TCSADRAIN=2,
            tcgetattr=self._tcgetattr,
            tcsetattr=self._tcsetattr,
        )
        self.tty = SimpleNamespace(setcbreak=self._setcbreak)

    def _tcgetattr(self, descriptor: int):
        return ("original", descriptor)

    def _tcsetattr(self, descriptor: int, when: int, attributes) -> None:
        self.restore_calls.append((descriptor, when, attributes))

    def _setcbreak(self, descriptor: int) -> None:
        if self.fail_setcbreak:
            raise OSError("no terminal")
        self.cbreak_calls.append(descriptor)


def _patch_posix_terminal(monkeypatch, fake: _FakeTTY, *, isatty: bool = True):
    monkeypatch.setattr(os, "name", "posix")
    monkeypatch.setitem(sys.modules, "termios", fake.termios)
    monkeypatch.setitem(sys.modules, "tty", fake.tty)
    monkeypatch.setattr(
        sys,
        "stdin",
        SimpleNamespace(isatty=lambda: isatty, fileno=lambda: 7),
    )


def test_posix_cbreak_enables_and_restores(monkeypatch):
    """POSIX setup enables cbreak once and restores the original attributes."""
    fake = _FakeTTY()
    _patch_posix_terminal(monkeypatch, fake)

    restore = _posix_cbreak()

    assert fake.cbreak_calls == [7]
    restore()
    assert fake.restore_calls == [(7, 2, ("original", 7))]


def test_posix_cbreak_degrades_without_a_tty(monkeypatch):
    """Non-TTY stdin and setup failures disable hotkeys without crashing."""
    fake = _FakeTTY()
    _patch_posix_terminal(monkeypatch, fake, isatty=False)
    assert _posix_cbreak() is None
    assert fake.cbreak_calls == []

    failing = _FakeTTY(fail_setcbreak=True)
    _patch_posix_terminal(monkeypatch, failing)
    assert _posix_cbreak() is None

    monkeypatch.setattr(os, "name", "nt")
    assert _posix_cbreak() is None


def test_read_key_posix_relies_on_session_cbreak(monkeypatch):
    """A POSIX key read does not toggle raw mode per keypress."""
    fake = _FakeTTY()
    _patch_posix_terminal(monkeypatch, fake)
    monkeypatch.setitem(
        sys.modules,
        "select",
        SimpleNamespace(select=lambda *args: ([sys.stdin], [], [])),
    )
    monkeypatch.setattr(sys.stdin, "read", lambda size: "r", raising=False)

    assert _read_key() == "r"
    assert fake.cbreak_calls == []
    assert fake.restore_calls == []


def test_interactive_watch_loop_restores_terminal(monkeypatch):
    """An interactive session restores the terminal even after quitting."""
    source = FakeEventSource()
    output: list[str] = []
    restore = MagicMock()
    setup = MagicMock(return_value=restore)
    runner = FakeRunner(lambda n: source.stop() if n >= 2 else None)

    watch_loop(
        Path(".").resolve(),
        discover=lambda: [SUITE],
        runner=runner,
        event_source=source,
        clock=FakeClock(),
        sleep=lambda _seconds: None,
        output=output.append,
        interactive=True,
        key_source=ScriptedKeys("q"),
        terminal_setup=setup,
    )

    setup.assert_called_once_with()
    restore.assert_called_once_with()
    assert source.stopped is True
