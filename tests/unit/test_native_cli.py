"""Unit tests for native and legacy test CLI dispatch."""

from unittest.mock import MagicMock, patch

import pytest
from click.testing import CliRunner

from gd_tools.cli import cli
from gd_tools.test_results import TestResult

pytestmark = pytest.mark.unit


def _result() -> TestResult:
    return TestResult(
        total=1,
        passed=1,
        failed=0,
        skipped=0,
        duration=0.1,
        junit_xml_path=None,
        coverage_data_path=None,
        stdout="",
        stderr="",
        test_details=[],
    )


def test_test_help_exposes_native_runtime_selector():
    """The public test command exposes the native/GUT runtime choice."""
    result = CliRunner().invoke(cli, ["test", "--help"])

    assert result.exit_code == 0
    assert "--runtime" in result.output
    assert "--tag" in result.output
    assert "--test-timeout" in result.output
    assert "native" in result.output
    assert "gut" in result.output


def test_test_defaults_to_native_runtime_dispatch():
    """The default command routes to the native runner."""
    config = MagicMock()
    with (
        patch("gd_tools.commands.test.load_config", return_value=config),
        patch(
            "gd_tools.commands.test.run_native_test_command",
            return_value=_result(),
        ) as native_run,
    ):
        result = CliRunner().invoke(cli, ["test"])

    assert result.exit_code == 0
    native_run.assert_called_once()


def test_test_explicit_native_and_no_exit_dispatch_native_options():
    """Explicit native selection forwards suppression to the native adapter."""
    config = MagicMock()
    with (
        patch("gd_tools.commands.test.load_config", return_value=config),
        patch(
            "gd_tools.commands.test.run_native_test_command",
            return_value=_result(),
        ) as native_run,
    ):
        result = CliRunner().invoke(
            cli, ["test", "--runtime", "native", "--no-exit-code"]
        )

    assert result.exit_code == 0
    assert native_run.call_args.kwargs["no_exit_code"] is True


def test_test_forwards_native_tags_and_test_timeout():
    """Native tag and per-test timeout options reach the adapter."""
    config = MagicMock()
    with (
        patch("gd_tools.commands.test.load_config", return_value=config),
        patch(
            "gd_tools.commands.test.run_native_test_command",
            return_value=_result(),
        ) as native_run,
    ):
        result = CliRunner().invoke(
            cli,
            [
                "test",
                "--tag",
                "smoke",
                "--tag",
                "fast",
                "--test-timeout",
                "1.5",
            ],
        )

    assert result.exit_code == 0
    assert native_run.call_args.kwargs["tags"] == ["smoke", "fast"]
    assert native_run.call_args.kwargs["test_timeout"] == 1.5


def test_test_runtime_gut_is_rejected_with_removal_message():
    """`--runtime gut` is rejected: the bridge was removed in v0.6.0."""
    result = CliRunner().invoke(cli, ["test", "--runtime", "gut"])

    assert result.exit_code == 2
    assert "removed in v0.6.0" in result.output
    assert "gd-tools migrate" in result.output
    assert "docs/gut-migration.md" in result.output


def test_test_config_runtime_gut_is_rejected_with_removal_message():
    """`test.runtime = "gut"` in the project config is rejected the same way."""
    config = MagicMock()
    config.test.runtime = "gut"
    with patch("gd_tools.commands.test.load_config", return_value=config):
        result = CliRunner().invoke(cli, ["test"])

    assert result.exit_code == 2
    assert "removed in v0.6.0" in result.output
    assert "gd-tools migrate" in result.output
    assert "docs/gut-migration.md" in result.output


def test_test_invalid_runtime_exits_2():
    """Unknown runtime names are configuration errors."""
    result = CliRunner().invoke(cli, ["test", "--runtime", "pytest"])

    assert result.exit_code == 2


def test_test_help_documents_batching_and_isolate():
    """Help describes batching by default, the worker cap, and --isolate."""
    result = CliRunner().invoke(cli, ["test", "--help"])

    assert result.exit_code == 0
    normalized = " ".join(result.output.split())
    assert "--isolate" in normalized
    assert "batched by default" in normalized
    assert "--parallel 1 runs one worker" in normalized
    assert "--isolate=suite" in normalized
    assert "own Godot worker process" in normalized


@pytest.mark.parametrize(
    "args",
    [
        ["test", "--isolate=suite"],
        ["test", "--isolate", "suite"],
    ],
)
def test_test_forwards_isolate_suite(args):
    """Both --isolate=suite spellings reach the native adapter."""
    config = MagicMock()
    with (
        patch("gd_tools.commands.test.load_config", return_value=config),
        patch(
            "gd_tools.commands.test.run_native_test_command",
            return_value=_result(),
        ) as native_run,
    ):
        result = CliRunner().invoke(cli, args)

    assert result.exit_code == 0
    assert native_run.call_args.kwargs["isolate"] == "suite"


def test_test_rejects_unknown_isolate_mode():
    """Only --isolate=suite is supported in this phase."""
    result = CliRunner().invoke(cli, ["test", "--isolate", "module"])

    assert result.exit_code == 2
    assert "Invalid value for '--isolate'" in result.output


def test_test_forwards_isolate_and_parallel_one():
    """Isolation and the single-worker cap can be combined."""
    config = MagicMock()
    with (
        patch("gd_tools.commands.test.load_config", return_value=config),
        patch(
            "gd_tools.commands.test.run_native_test_command",
            return_value=_result(),
        ) as native_run,
    ):
        result = CliRunner().invoke(
            cli, ["test", "--isolate=suite", "--parallel", "1"]
        )

    assert result.exit_code == 0
    assert native_run.call_args.kwargs["isolate"] == "suite"
    assert native_run.call_args.kwargs["parallel"] == 1


def test_watch_forwards_isolate_suite(monkeypatch):
    """Watch mode passes --isolate=suite to every native rerun."""
    monkeypatch.delenv("CI", raising=False)
    config = MagicMock()
    with (
        patch("gd_tools.commands.test.load_config", return_value=config),
        patch("gd_tools.commands.test.check_coverage_addon_gate"),
        patch(
            "gd_tools.commands.test.run_watch_mode", return_value=0
        ) as watch_run,
    ):
        result = CliRunner().invoke(cli, ["test", "--watch", "--isolate=suite"])

    assert result.exit_code == 0
    assert watch_run.call_args.kwargs["isolate"] == "suite"
