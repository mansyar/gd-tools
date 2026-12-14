"""Unit tests for the ``--strict-orphans`` flag on ``test``."""

from unittest.mock import MagicMock, patch

import pytest
from click.testing import CliRunner

from gd_tools.cli import cli
from gd_tools.config import GdToolsConfig, TestConfig

pytestmark = pytest.mark.unit


def _invoke_test(args, config=None, env=None):
    """Invoke `test` with a real config and a patched native command.

    A real :class:`GdToolsConfig` is used rather than a ``MagicMock``
    because the command resolves ``strict_orphans`` against the config
    whenever the flags are absent — a mock attribute is always truthy
    and would silently make every assertion pass.

    Returns ``(result, mock_run)``.
    """
    runner = CliRunner()
    cfg = config if config is not None else GdToolsConfig()
    with (
        patch("gd_tools.commands.test.load_config", return_value=cfg),
        patch(
            "gd_tools.commands.test.run_native_test_command",
            return_value=MagicMock(),
        ) as mock_run,
    ):
        result = runner.invoke(cli, args, env=env)
    return result, mock_run


# --- flag surface ---


def test_test_help_exposes_strict_orphans_flags():
    """The test command documents --strict-orphans and its negation."""
    result = CliRunner().invoke(cli, ["test", "--help"])

    assert result.exit_code == 0
    assert "--strict-orphans" in result.output
    assert "--no-strict-orphans" in result.output


def test_strict_orphans_flag_forwarded():
    """--strict-orphans forwards strict_orphans=True to the native command."""
    result, mock_run = _invoke_test(["test", "--strict-orphans"])

    assert result.exit_code == 0
    assert mock_run.call_args.kwargs["strict_orphans"] is True


def test_strict_orphans_absent_is_false_by_default():
    """With no flag and no config key, orphan mode stays warn-only."""
    result, mock_run = _invoke_test(["test"])

    assert result.exit_code == 0
    assert mock_run.call_args.kwargs["strict_orphans"] is False


def test_no_strict_orphans_overrides_a_configured_opt_in():
    """--no-strict-orphans unstricts a project that opted in via config."""
    config = GdToolsConfig(test=TestConfig(strict_orphans=True))
    result, mock_run = _invoke_test(
        ["test", "--no-strict-orphans"], config=config
    )

    assert result.exit_code == 0
    assert mock_run.call_args.kwargs["strict_orphans"] is False


def test_no_strict_orphans_alone_stays_off():
    """--no-strict-orphans on an unconfigured project changes nothing."""
    result, mock_run = _invoke_test(["test", "--no-strict-orphans"])

    assert result.exit_code == 0
    assert mock_run.call_args.kwargs["strict_orphans"] is False


# --- config resolution ---


def test_config_strict_orphans_used_when_flag_absent():
    """[test] strict_orphans opts a project in without any CLI flag."""
    config = GdToolsConfig(test=TestConfig(strict_orphans=True))
    result, mock_run = _invoke_test(["test"], config=config)

    assert result.exit_code == 0
    assert mock_run.call_args.kwargs["strict_orphans"] is True


def test_strict_orphans_forwarded_to_watch_mode():
    """--strict-orphans is forwarded into the watch session."""
    runner = CliRunner()
    with (
        patch(
            "gd_tools.commands.test.load_config",
            return_value=GdToolsConfig(),
        ),
        patch(
            "gd_tools.commands.test.run_watch_mode", return_value=0
        ) as mock_watch,
    ):
        result = runner.invoke(
            cli,
            ["test", "--strict-orphans", "--watch"],
            env={"CI": ""},
        )

    assert result.exit_code == 0
    assert mock_watch.call_args.kwargs["strict_orphans"] is True
