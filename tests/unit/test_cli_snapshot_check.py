"""Unit tests for snapshot check mode on the ``test`` command."""

from unittest.mock import MagicMock, patch

import pytest
from click.testing import CliRunner

from gd_tools.cli import cli
from gd_tools.config import GdToolsConfig, TestConfig

pytestmark = pytest.mark.unit


def _invoke_test(args, config=None, env=None):
    """Invoke `test` with a real config and a patched native command.

    CI is forced empty unless a test overrides it, so an ambient CI variable
    on the developer machine cannot silently enable check mode.

    Returns ``(result, mock_run)``.
    """
    runner = CliRunner()
    cfg = config if config is not None else GdToolsConfig()
    merged_env = {"CI": ""} if env is None else env
    with (
        patch("gd_tools.commands.test.load_config", return_value=cfg),
        patch(
            "gd_tools.commands.test.run_native_test_command",
            return_value=MagicMock(),
        ) as mock_run,
    ):
        result = runner.invoke(cli, args, env=merged_env)
    return result, mock_run


# --- flag surface ---


def test_test_help_exposes_snapshot_check_flag():
    """The test command documents --snapshot-check beside --snapshot-update."""
    result = CliRunner().invoke(cli, ["test", "--help"])

    assert result.exit_code == 0
    assert "--snapshot-check" in result.output
    assert "--snapshot-update" in result.output


def test_snapshot_check_flag_forwarded():
    """--snapshot-check forwards snapshot_check=True to the native command."""
    result, mock_run = _invoke_test(["test", "--snapshot-check"])

    assert result.exit_code == 0
    assert mock_run.call_args.kwargs["snapshot_check"] is True


def test_snapshot_check_absent_is_false_by_default():
    """With no flag, config key, or CI, check mode stays off."""
    result, mock_run = _invoke_test(["test"])

    assert result.exit_code == 0
    assert mock_run.call_args.kwargs["snapshot_check"] is False


# --- config and CI resolution ---


def test_config_snapshot_check_used_when_flag_absent():
    """[test] snapshot_check opts a project in without any CLI flag."""
    config = GdToolsConfig(test=TestConfig(snapshot_check=True))
    result, mock_run = _invoke_test(["test"], config=config)

    assert result.exit_code == 0
    assert mock_run.call_args.kwargs["snapshot_check"] is True


def test_ci_true_enables_snapshot_check():
    """CI=true implies check mode so missing snapshots fail in CI."""
    result, mock_run = _invoke_test(["test"], env={"CI": "true"})

    assert result.exit_code == 0
    assert mock_run.call_args.kwargs["snapshot_check"] is True


def test_ci_true_is_case_insensitive():
    """A uppercase CI=TRUE also enables check mode."""
    result, mock_run = _invoke_test(["test"], env={"CI": "TRUE"})

    assert result.exit_code == 0
    assert mock_run.call_args.kwargs["snapshot_check"] is True


def test_ci_false_leaves_snapshot_check_off():
    """CI set to something other than true does not enable check mode."""
    result, mock_run = _invoke_test(["test"], env={"CI": "false"})

    assert result.exit_code == 0
    assert mock_run.call_args.kwargs["snapshot_check"] is False


# --- override and mutual exclusion ---


def test_snapshot_update_overrides_configured_check():
    """--snapshot-update wins over [test] snapshot_check for one run."""
    config = GdToolsConfig(test=TestConfig(snapshot_check=True))
    result, mock_run = _invoke_test(
        ["test", "--snapshot-update"], config=config
    )

    assert result.exit_code == 0
    assert mock_run.call_args.kwargs["snapshot_check"] is False
    assert mock_run.call_args.kwargs["snapshot_update"] is True


def test_snapshot_update_overrides_ci_check():
    """--snapshot-update wins over the implicit CI=true check mode."""
    result, mock_run = _invoke_test(
        ["test", "--snapshot-update"], env={"CI": "true"}
    )

    assert result.exit_code == 0
    assert mock_run.call_args.kwargs["snapshot_check"] is False
    assert mock_run.call_args.kwargs["snapshot_update"] is True


def test_snapshot_check_and_snapshot_update_are_exclusive():
    """Explicit check and update flags together exit 2 before dispatch."""
    result, mock_run = _invoke_test(
        ["test", "--snapshot-check", "--snapshot-update"]
    )

    assert result.exit_code == 2
    assert "--snapshot-check and --snapshot-update cannot be combined" in (
        result.output
    )
    mock_run.assert_not_called()


# --- watch mode ---


def test_snapshot_check_forwarded_to_watch_mode():
    """--snapshot-check is forwarded into the watch session."""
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
            ["test", "--snapshot-check", "--watch"],
            env={"CI": ""},
        )

    assert result.exit_code == 0
    assert mock_watch.call_args.kwargs["snapshot_check"] is True
