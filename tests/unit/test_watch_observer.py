"""Unit tests for the watch-mode event source abstraction and watchdog adapter."""

import os
import queue
import time
from types import SimpleNamespace

import pytest
from watchdog.events import (
    FileCreatedEvent,
    FileDeletedEvent,
    FileModifiedEvent,
    FileMovedEvent,
)

from gd_tools.watch.observer import (
    FileEvent,
    WatchdogEventSource,
    _relative_posix,
)
from gd_tools.watch.scope import is_watched_path

pytestmark = pytest.mark.unit


def _write(root, relative: str, content: str = "extends Node\n") -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _collect(source, predicate, timeout=3.0, generator=None):
    """Poll the event source until predicate holds or the timeout elapses."""
    if generator is None:
        generator = source.events()
    deadline = time.monotonic() + timeout
    collected: list[FileEvent] = []
    while time.monotonic() < deadline:
        event = next(generator)
        if event is not None:
            collected.append(event)
            if predicate(collected):
                return collected
    return collected


def test_is_watched_path_accepts_scope_files():
    """Plain .gd paths inside the project are watched."""
    assert is_watched_path("src/enemy.gd") is True
    assert is_watched_path("addons/my_addon/custom.gd") is True


def test_is_watched_path_rejects_non_godot_and_excluded():
    """Non-Godot files and standard excludes are not watched."""
    assert is_watched_path("README.md") is False
    assert is_watched_path(".godot/imported/cache.gd") is False
    assert is_watched_path(".gd-tools/artifacts/run/cover.gd") is False
    assert is_watched_path("addons/gd-tools-coverage/coverage.gd") is False


def test_adapter_reports_created_gd_file(tmp_path):
    """Creating a watched .gd file yields a created FileEvent."""
    source = WatchdogEventSource(tmp_path)
    try:
        _write(tmp_path, "src/enemy.gd")
        events = _collect(
            source, lambda evs: any(e.event_type == "created" for e in evs)
        )
        created = [e for e in events if e.event_type == "created"]
        assert created and created[0].path == "src/enemy.gd"
    finally:
        source.stop()


def test_adapter_reports_modified_gd_file(tmp_path):
    """Modifying a watched .gd file yields a modified FileEvent."""
    _write(tmp_path, "src/enemy.gd")
    source = WatchdogEventSource(tmp_path)
    try:
        generator = source.events()
        # Event-driven readiness probe: the observer is confirmed live
        # once it reports the prime file, replacing the fixed sleep.
        _write(tmp_path, "src/prime.gd")
        _collect(
            source,
            lambda evs: any(e.path == "src/prime.gd" for e in evs),
            generator=generator,
        )
        path = tmp_path / "src" / "enemy.gd"
        path.write_text("extends Node\n# touched\n", encoding="utf-8")
        events = _collect(
            source,
            lambda evs: any(
                e.path == "src/enemy.gd" and e.event_type == "modified"
                for e in evs
            ),
            generator=generator,
        )
        modified = [
            e
            for e in events
            if e.event_type == "modified" and e.path == "src/enemy.gd"
        ]
        assert modified and modified[0].path == "src/enemy.gd"
    finally:
        source.stop()


def test_adapter_reports_deleted_gd_file(tmp_path):
    """Deleting a watched .gd file yields a deleted FileEvent."""
    _write(tmp_path, "src/enemy.gd")
    source = WatchdogEventSource(tmp_path)
    try:
        generator = source.events()
        # Event-driven readiness probe: the observer is confirmed live
        # once it reports the prime file, replacing the fixed sleep.
        _write(tmp_path, "src/prime.gd")
        _collect(
            source,
            lambda evs: any(e.path == "src/prime.gd" for e in evs),
            generator=generator,
        )
        (tmp_path / "src" / "enemy.gd").unlink()
        events = _collect(
            source,
            lambda evs: any(
                e.path == "src/enemy.gd" and e.event_type == "deleted"
                for e in evs
            ),
            generator=generator,
        )
        deleted = [
            e
            for e in events
            if e.event_type == "deleted" and e.path == "src/enemy.gd"
        ]
        assert deleted and deleted[0].path == "src/enemy.gd"
    finally:
        source.stop()


_EVENT_CLASSES = {
    "created": FileCreatedEvent,
    "modified": FileModifiedEvent,
    "deleted": FileDeletedEvent,
}


def _run_through_filter(
    tmp_path, relative: str, event_types
) -> list[FileEvent]:
    """Drive real watchdog events for ``relative`` through the filter.

    Returns the events the adapter queued (empty when everything was
    filtered out). The real observer wiring (any event -> _enqueue) is
    covered by the report tests above; these tests exercise the scope
    filter itself, deterministically.
    """
    source = WatchdogEventSource(tmp_path)
    try:
        for event_type in event_types:
            event_cls = _EVENT_CLASSES[event_type]
            source._enqueue(event_cls(str(tmp_path / relative)))
        events: list[FileEvent] = []
        while True:
            try:
                events.append(source._queue.get_nowait())
            except queue.Empty:
                return events
    finally:
        source.stop()


def test_adapter_ignores_non_godot_files(tmp_path):
    """Non-Godot file activity produces no events."""
    for relative in ("notes.txt", "README.md", "art/icon.png"):
        events = _run_through_filter(
            tmp_path, relative, ("created", "modified")
        )
        assert events == []


def test_adapter_accepts_scene_resource_and_config(tmp_path):
    """Scenes, resources, and root project.godot are watched."""
    for relative in (
        "src/enemy.gd",
        "scenes/enemy.tscn",
        "data/stats.tres",
        "project.godot",
    ):
        events = _run_through_filter(tmp_path, relative, ("modified",))
        assert [event.path for event in events] == [relative]


def test_adapter_translates_moved_event_to_dest_path(tmp_path):
    """An atomic save (temp renamed onto a target) emits a moved event."""
    source = WatchdogEventSource(tmp_path)
    try:
        destination = str(tmp_path / "src" / "enemy.gd")
        source._enqueue(
            FileMovedEvent(str(tmp_path / "src" / "tmp_ab12"), destination)
        )
        event = source._queue.get_nowait()
        assert event == FileEvent("src/enemy.gd", "moved")
    finally:
        source.stop()


def test_adapter_ignores_moved_event_outside_scope(tmp_path):
    """A move whose destination is excluded or outside the project drops."""
    source = WatchdogEventSource(tmp_path)
    try:
        source._enqueue(
            FileMovedEvent(
                str(tmp_path / "src" / "tmp.gd"),
                str(tmp_path / ".godot" / "cache.gd"),
            )
        )
        source._enqueue(
            FileMovedEvent(
                str(tmp_path / "src" / "tmp.gd"),
                str(tmp_path.parent / "elsewhere.gd"),
            )
        )
        with pytest.raises(queue.Empty):
            source._queue.get_nowait()
    finally:
        source.stop()


def test_adapter_ignores_excluded_directories(tmp_path):
    """Events inside standard excludes are filtered out."""
    for relative in (
        ".godot/imported/cache.gd",
        "addons/gd-tools-test/gd_tools_test.gd",
    ):
        events = _run_through_filter(
            tmp_path, relative, ("created", "modified")
        )
        assert events == []


def test_adapter_stop_terminates_event_stream(tmp_path):
    """After stop(), the events generator finishes instead of blocking."""
    source = WatchdogEventSource(tmp_path)
    generator = source.events()
    next(generator, None)
    source.stop()
    assert next(generator, None) is None


@pytest.mark.skipif(os.name != "nt", reason="Windows path prefix")
def test_relative_posix_handles_extended_length_prefix(tmp_path):
    r"""Windows \\?\ paths resolve to project-relative posix paths."""
    extended = "\\\\?\\" + str(tmp_path / "src" / "enemy.gd")
    assert _relative_posix(extended, tmp_path) == "src/enemy.gd"


def test_relative_posix_outside_root_returns_none(tmp_path):
    """Paths outside the project root resolve to None."""
    outside = tmp_path.parent / "elsewhere.gd"
    assert _relative_posix(str(outside), tmp_path) is None


def test_enqueue_survives_unresolvable_paths(tmp_path):
    """Out-of-scope watchdog events are dropped without raising."""
    handler = WatchdogEventSource(tmp_path)._handler()
    stranger = SimpleNamespace(
        event_type="modified",
        src_path=str(tmp_path.parent / "elsewhere.gd"),
    )
    handler.on_any_event(stranger)
