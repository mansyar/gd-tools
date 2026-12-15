"""Tests for the universal JSON envelope helpers.

Covers FR-1 (envelope shape), FR-5 (structured errors) and NFR-2
(one clean, ANSI-free JSON document on stdout).
"""

import json

import click
import pytest

from gd_tools.errors import GdToolsError
from gd_tools.json_envelope import (
    SCHEMA_VERSION,
    build_envelope,
    capture_error,
    capture_warning,
    drain_data_payload,
    drain_errors,
    drain_warnings,
    emit_envelope,
    error_entry,
    error_from_exception,
    exit_code_from_exception,
    is_json_mode,
    reset_json_mode,
    set_data_payload,
    set_json_mode,
)

pytestmark = pytest.mark.unit


class TestJsonModeState:
    """Json-mode state is a module-level get/set pair, like verbosity."""

    def test_defaults_to_disabled(self) -> None:
        reset_json_mode()
        assert is_json_mode() is False

    def test_setter_toggles_state(self) -> None:
        reset_json_mode()
        set_json_mode(True)
        assert is_json_mode() is True
        set_json_mode(False)
        assert is_json_mode() is False

    def test_reset_clears_state_and_warnings(self) -> None:
        set_json_mode(True)
        capture_warning("first")
        capture_warning("second")
        reset_json_mode()
        assert is_json_mode() is False
        assert drain_warnings() == []

    def test_warning_capture_only_in_json_mode(self) -> None:
        reset_json_mode()
        capture_warning("ignored")
        assert drain_warnings() == []
        set_json_mode(True)
        capture_warning("kept")
        assert drain_warnings() == ["kept"]
        assert drain_warnings() == []

    def test_drain_warnings_returns_copy(self) -> None:
        set_json_mode(True)
        capture_warning("original")
        drained = drain_warnings()
        drained.append("mutated")
        assert drain_warnings() == []


class TestDataPayloadState:
    """Phase 2: commands hand structured data to the group-level envelope."""

    def test_reset_clears_data_payload(self) -> None:
        set_json_mode(True)
        set_data_payload({"total": 3})
        reset_json_mode()
        assert drain_data_payload() == {}

    def test_drain_returns_and_clears_payload(self) -> None:
        set_json_mode(True)
        set_data_payload({"total": 3})
        assert drain_data_payload() == {"total": 3}
        assert drain_data_payload() == {}

    def test_payload_recorded_outside_json_mode(self) -> None:
        # Commands always call set_data_payload; only the group reads it.
        reset_json_mode()
        set_data_payload({"ok": True})
        assert drain_data_payload() == {"ok": True}


class TestCapturedErrors:
    """F3: commands record caught errors for the group-level envelope."""

    def test_capture_only_in_json_mode(self) -> None:
        reset_json_mode()
        capture_error(GdToolsError("ignored"))
        assert drain_errors() == []
        set_json_mode(True)
        capture_error(GdToolsError("kept"))
        assert drain_errors() == [
            {"code": "GdToolsError", "message": "kept", "hint": None}
        ]
        assert drain_errors() == []

    def test_reset_clears_captured_errors(self) -> None:
        set_json_mode(True)
        capture_error(GdToolsError("first"))
        reset_json_mode()
        assert drain_errors() == []

    def test_capture_exception_or_prebuilt_entry(self) -> None:
        set_json_mode(True)
        capture_error(ValueError("boom"))
        capture_error(error_entry("Custom", "explicit", "hint"))
        assert drain_errors() == [
            {"code": "ValueError", "message": "boom", "hint": None},
            {"code": "Custom", "message": "explicit", "hint": "hint"},
        ]

    def test_drain_returns_copy(self) -> None:
        set_json_mode(True)
        capture_error(ValueError("boom"))
        errors = drain_errors()
        errors.append(error_entry("Extra", "extra"))
        assert drain_errors() == []


class TestEnvelopeShape:
    """FR-1: every envelope carries the same seven top-level fields."""

    def test_success_envelope_has_all_fields(self) -> None:
        envelope = build_envelope("doctor")
        assert set(envelope) == {
            "schema_version",
            "command",
            "ok",
            "exit_code",
            "data",
            "warnings",
            "errors",
        }
        assert envelope["schema_version"] == SCHEMA_VERSION
        assert envelope["command"] == "doctor"
        assert envelope["ok"] is True
        assert envelope["exit_code"] == 0
        assert envelope["data"] == {}
        assert envelope["warnings"] == []
        assert envelope["errors"] == []

    def test_failure_envelope_is_not_ok(self) -> None:
        envelope = build_envelope(
            "test",
            exit_code=1,
            warnings=["stale addon"],
            errors=[error_entry("TestFailureError", "tests failed")],
        )
        assert envelope["ok"] is False
        assert envelope["exit_code"] == 1
        assert envelope["warnings"] == ["stale addon"]
        assert envelope["errors"] == [
            {
                "code": "TestFailureError",
                "message": "tests failed",
                "hint": None,
            }
        ]

    def test_data_is_not_shared_between_envelopes(self) -> None:
        first = build_envelope("version", data={"version": "1.0"})
        second = build_envelope("version")
        first["data"]["version"] = "2.0"
        assert second["data"] == {}

    def test_schema_version_is_one(self) -> None:
        assert SCHEMA_VERSION == 1


class TestStructuredErrors:
    """FR-5: failures map to ``{code, message, hint}`` objects."""

    def test_error_entry_fields(self) -> None:
        assert error_entry("ConfigError", "bad config", "run init") == {
            "code": "ConfigError",
            "message": "bad config",
            "hint": "run init",
        }

    def test_gd_tools_error_uses_class_name(self) -> None:
        error = GdToolsError("missing godot")
        result = error_from_exception(error)
        assert result["code"] == "GdToolsError"
        assert result["message"] == "missing godot"
        assert result["hint"] is None

    def test_structured_error_preserves_hint(self) -> None:
        error = GdToolsError("bad config")
        error.hint = "set the project path"
        result = error_from_exception(error)
        assert result["hint"] == "set the project path"

    def test_click_exception_uses_formatted_message(self) -> None:
        error = click.BadParameter("bad value", param_hint="--base")
        result = error_from_exception(error)
        assert result["code"] == "BadParameter"
        assert "bad value" in result["message"]

    def test_runtime_error_uses_class_name(self) -> None:
        result = error_from_exception(ValueError("boom"))
        assert result == {
            "code": "ValueError",
            "message": "boom",
            "hint": None,
        }

    def test_exit_code_from_gd_tools_error(self) -> None:
        assert exit_code_from_exception(GdToolsError("x")) == 2
        assert exit_code_from_exception(GdToolsError("x", exit_code=3)) == 3

    def test_exit_code_from_click_error(self) -> None:
        assert exit_code_from_exception(click.UsageError("x")) == 2
        assert exit_code_from_exception(click.ClickException("x")) == 1

    def test_exit_code_from_runtime_error(self) -> None:
        assert exit_code_from_exception(ValueError("x")) == 1
        assert exit_code_from_exception(NotImplementedError()) == 2


class TestEmitEnvelope:
    """NFR-2: exactly one parseable, ANSI-free JSON document on stdout."""

    def test_emit_writes_single_json_line(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        envelope = build_envelope("doctor", data={"ok": True})
        emit_envelope(envelope)
        stdout = capsys.readouterr().out
        assert stdout.count("\n") == 1
        assert json.loads(stdout) == envelope

    def test_emit_has_no_ansi_escapes(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        emit_envelope(build_envelope("doctor", warnings=["\u26a0 warning"]))
        stdout = capsys.readouterr().out
        assert "\x1b[" not in stdout
        assert json.loads(stdout)["warnings"] == ["\u26a0 warning"]

    def test_emit_preserves_non_ascii(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        emit_envelope(build_envelope("doctor", data={"name": "caf\u00e9"}))
        assert (
            json.loads(capsys.readouterr().out)["data"]["name"] == "caf\u00e9"
        )
