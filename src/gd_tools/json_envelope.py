"""Universal JSON envelope for machine-readable CLI output.

When ``--json`` is active, a command emits exactly one JSON object on
stdout; all human-readable output is routed to stderr.  The state is
module-level (mirroring :mod:`gd_tools.verbosity`) so any helper can
check it without threading a parameter through every call site.
"""

from __future__ import annotations

import json
from typing import Any

import click

from .errors import structured_error

SCHEMA_VERSION = 1

_json_mode = False
_warnings: list[str] = []
_data_payload: dict[str, Any] = {}
_captured_errors: list[dict[str, Any]] = []


def set_json_mode(enabled: bool) -> None:
    """Enable or disable JSON output mode.

    Args:
        enabled: True to route human output to stderr and collect
            warnings for the envelope.
    """
    global _json_mode
    _json_mode = enabled


def is_json_mode() -> bool:
    """Return whether JSON output mode is active.

    Returns:
        True when ``--json`` was passed to the root command.
    """
    return _json_mode


def reset_json_mode() -> None:
    """Disable JSON mode and clear collected warnings, data, and errors."""
    global _json_mode
    _json_mode = False
    _warnings.clear()
    _data_payload.clear()
    _captured_errors.clear()


def set_data_payload(data: dict[str, Any]) -> None:
    """Store a command's structured payload for the group-level envelope.

    Commands call this with values they already computed for human output.
    It is always safe to call, including outside JSON mode; the group only
    reads the payload when it builds an envelope.

    Args:
        data: Command-specific mapping to place in ``envelope["data"]``.
    """
    _data_payload.clear()
    _data_payload.update(data)


def drain_data_payload() -> dict[str, Any]:
    """Return and clear the stored command payload.

    Returns:
        A fresh mapping with the data recorded since the last drain, or
        ``{}`` when the command produced no structured payload.
    """
    drained = dict(_data_payload)
    _data_payload.clear()
    return drained


def capture_warning(message: str) -> None:
    """Store a warning for inclusion in the envelope.

    No-op outside JSON mode.  The message is captured *in addition* to
    being written to stderr, so machine consumers see it in ``warnings``
    while humans still see it on the terminal.

    Args:
        message: The warning text to record.
    """
    if _json_mode:
        _warnings.append(message)


def drain_warnings() -> list[str]:
    """Return and clear all captured warnings.

    Returns:
        A fresh list of warning strings collected since the last drain.
    """
    drained = list(_warnings)
    _warnings.clear()
    return drained


def build_envelope(
    command: str,
    *,
    exit_code: int = 0,
    data: dict[str, Any] | None = None,
    warnings: list[str] | None = None,
    errors: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build the single JSON object emitted on stdout.

    Args:
        command: Name of the subcommand that produced the envelope.
        exit_code: Process exit code; zero marks success.
        data: Command-specific structured payload.
        warnings: Non-fatal messages collected during the run.
        errors: Structured error objects (empty on success).

    Returns:
        A fresh mapping with the seven universal envelope fields.
    """
    return {
        "schema_version": SCHEMA_VERSION,
        "command": command,
        "ok": exit_code == 0,
        "exit_code": exit_code,
        "data": {} if data is None else data,
        "warnings": [] if warnings is None else warnings,
        "errors": [] if errors is None else errors,
    }


def error_entry(
    code: str,
    message: str,
    hint: str | None = None,
) -> dict[str, Any]:
    """Build a single structured error object.

    Args:
        code: Stable machine-readable error identifier.
        message: Human-readable description of the failure.
        hint: Optional remediation advice.

    Returns:
        The ``{code, message, hint}`` mapping.
    """
    return {"code": code, "message": message, "hint": hint}


def error_from_exception(exc: BaseException) -> dict[str, Any]:
    """Convert an exception into a structured error object.

    Args:
        exc: The exception that caused the failure.

    Returns:
        A ``{code, message, hint}`` mapping.  ``code`` is the exception
        class name, which keeps codes stable without a central registry.
    """
    structured = structured_error(exc)
    return error_entry(
        structured["code"],
        structured["message"],
        structured["hint"],
    )


def capture_error(exc_or_entry: BaseException | dict[str, Any]) -> None:
    """Record a structured error for a caught subcommand exception.

    Subcommands that catch a :class:`GdToolsError` and convert it to
    ``ctx.exit(...)`` would otherwise collapse to a generic ``CommandError``
    in the group-level envelope.  Calling this in the ``except`` block keeps
    the real code, message, and hint.  No-op outside JSON mode.

    Args:
        exc_or_entry: An exception to convert, or an already-structured
            ``{code, message, hint}`` mapping.
    """
    if not _json_mode:
        return
    if isinstance(exc_or_entry, dict):
        _captured_errors.append(dict(exc_or_entry))
    else:
        _captured_errors.append(error_from_exception(exc_or_entry))


def drain_errors() -> list[dict[str, Any]]:
    """Return and clear structured errors captured during this invocation.

    Returns:
        A fresh list of captured ``{code, message, hint}`` mappings.
    """
    drained = list(_captured_errors)
    _captured_errors.clear()
    return drained


def exit_code_from_exception(exc: BaseException) -> int:
    """Map an exception to the process exit code it should produce.

    Args:
        exc: The exception that caused the failure.

    Returns:
        2 for usage/configuration errors, 1 for runtime failures.
    """
    from .errors import GdToolsError

    if isinstance(exc, GdToolsError):
        return exc.exit_code
    if isinstance(exc, (click.UsageError, NotImplementedError)):
        return 2
    if isinstance(exc, click.ClickException):
        return 1
    return 1


def emit_envelope(envelope: dict[str, Any]) -> None:
    """Write the envelope as exactly one JSON line on stdout.

    Args:
        envelope: The mapping produced by :func:`build_envelope`.
    """
    click.echo(json.dumps(envelope, ensure_ascii=False))
