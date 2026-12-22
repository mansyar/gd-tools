"""Unit contracts for the native runner event handle and frame waits."""

import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

RUNNER = (
    Path(__file__).parents[2]
    / "src"
    / "gd_tools"
    / "addons"
    / "gd-tools-test"
    / "gd_tools_test_runner.gd"
)


def _source() -> str:
    """Return the runner source for static contract checks."""
    return RUNNER.read_text(encoding="utf-8")


def _function_body(source: str, name: str) -> str:
    """Extract one top-level GDScript function body from the runner."""
    marker = f"func {name}("
    assert source.count(marker) == 1, f"expected one {marker!r} in runner"
    start = source.index(marker)
    next_function = source.find("\nfunc ", start + len(marker))
    return source[start : next_function if next_function != -1 else len(source)]


def test_runner_opens_one_event_handle_for_the_whole_run():
    """Events reuse one handle instead of reopening, seeking, and closing."""
    source = _source()
    open_body = _function_body(source, "_open_event_stream")
    emit_body = _function_body(source, "_emit_event")

    assert open_body.count("FileAccess.open(") == 1
    assert "FileAccess.WRITE" in open_body
    assert "READ_WRITE" not in open_body
    assert "store_line(JSON.stringify(event))" in emit_body
    assert ".flush()" in emit_body
    for forbidden in ("FileAccess.open", "seek_end", "close"):
        assert forbidden not in emit_body


def test_runner_opens_before_manifest_and_closes_on_both_finish_paths():
    """Success and error finishers close the stream after run_finished."""
    source = _source()
    run_body = _function_body(source, "_run")
    assert run_body.index("_open_event_stream()") < run_body.index(
        "_load_manifest()"
    )

    for finish_name in ("_finish_with_error", "_finish_with_status"):
        finish_body = _function_body(source, finish_name)
        assert "run_finished" in finish_body
        emit_index = finish_body.index("_emit_event(")
        close_index = finish_body.index("_close_event_stream()")
        write_index = finish_body.index("_write_result()")
        assert emit_index < close_index < write_index

    close_body = _function_body(source, "_close_event_stream")
    assert ".flush()" in close_body
    assert ".close()" in close_body
    assert "_events_file = null" in close_body


def test_runner_flushes_each_event_for_crash_and_interrupt_streams():
    """Each NDJSON line is flushed immediately, not only on shutdown."""
    emit_body = _function_body(_source(), "_emit_event")
    store_index = emit_body.index("store_line(")
    flush_index = emit_body.index(".flush()")
    assert store_index < flush_index
    assert emit_body.index(".flush()") == emit_body.rindex(".flush()")


def test_invocation_does_not_stall_on_a_frame_before_running_code():
    """Test and hook invocation starts in the current frame."""
    invoke_body = _function_body(_source(), "_invoke_test")
    assert "await process_frame" not in invoke_body
    assert "Engine.get_process_frames()" in invoke_body


def test_frame_awaits_are_guarded_by_required_progression():
    """Only integration/deferred/windowed/timer paths await a frame."""
    source = _source()
    allowed_guards = {
        "_run_suite": "_suite_used_frame_progression",
        "_run_test_attempt": "orphan_delta > 0 and not frame_awaited",
        "_await_test_frame_if_needed": "needs_frame",
    }
    function_names = re.findall(r"^func ([A-Za-z0-9_]+)\(", source, re.M)
    assert function_names
    for name in function_names:
        body = _function_body(source, name)
        if "await process_frame" not in body:
            continue
        assert name in allowed_guards, f"unconditional frame wait in {name}"
        assert allowed_guards[name] in body
        assert not re.search(r"^await process_frame", body, re.M)

    assert "if _suite_used_frame_progression:" in _function_body(
        source, "_run_suite"
    )
    assert "await process_frame" not in _function_body(
        source, "_teardown_integration"
    )
    assert "await _teardown_integration" not in source
    helper_body = _function_body(source, "_await_test_frame_if_needed")
    assert "-> bool:" in helper_body.splitlines()[0]
    assert "if not needs_frame:" in helper_body
    assert "return false" in helper_body
    assert "return true" in helper_body
    assert "or _attempt_used_frame_progression" in helper_body


def test_waits_for_completion_signal_only_when_call_suspended():
    """Synchronous hooks/bodies must not lose their completion wakeup."""
    source = _source()
    for name in ("_run_optional_call", "_await_test_call"):
        body = _function_body(source, name)
        assert "if not _test_completed:" in body
        assert "if not _test_completed:\n\t\tawait test_call_completed" in body


def test_teardown_and_suite_cleanup_guard_deferred_scene_frames():
    """Scene removal and suite teardown only await when they queued work."""
    source = _source()
    teardown_body = _function_body(source, "_teardown_integration")
    assert "var removed_scene := false" in teardown_body
    assert "removed_scene = true" in teardown_body
    # The integration teardown itself never awaits: its caller awaits once
    # through _await_test_frame_if_needed after queueing the test context.
    assert "await process_frame" not in teardown_body
    attempt_body = _function_body(source, "_run_test_attempt")
    assert attempt_body.index(
        "await _await_test_frame_if_needed("
    ) < attempt_body.index("if orphan_delta > 0 and not frame_awaited:")
    assert attempt_body.index(
        "if orphan_delta > 0 and not frame_awaited:"
    ) < attempt_body.index("\t\tawait process_frame")
    suite_body = _function_body(source, "_run_suite")
    assert suite_body.index("suite_context.queue_free()") < suite_body.index(
        "if _suite_used_frame_progression:"
    )
