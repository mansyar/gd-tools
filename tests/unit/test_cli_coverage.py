"""CLI tests for `gd-tools coverage run` startup parity gates.

Phase 2 brings the playtest command to parity with `gd-tools test
--coverage`: the coverage addon gate refuses before a session is
launched, a percentage-threshold failure exits 1, and a partial
measurement under an omission gate exits 2.
"""

from unittest.mock import MagicMock, patch

import pytest
from click.testing import CliRunner

from gd_tools.cli import cli
from gd_tools.errors import CoverageThresholdError

pytestmark = pytest.mark.unit

_REFUSAL = (
    "Error: Coverage addon is outdated (v0.1.0 deployed, "
    "v0.3.0 installed). Run `gd-tools init` to update. "
    "Aborted before running tests."
)


def _stderr_text(result) -> str:
    try:
        return result.stderr or ""
    except ValueError:
        return ""


def _invoke(gate_return, run_side_effect=None, run_return=None):
    """Invoke `coverage run` with config and the playtest launch mocked."""
    runner = CliRunner()
    mock_run = MagicMock(side_effect=run_side_effect, return_value=run_return)
    with (
        patch("gd_tools.commands.coverage.load_config", MagicMock()),
        patch(
            "gd_tools.commands.coverage.check_coverage_addon_gate",
            return_value=gate_return,
        ),
        patch("gd_tools.commands.coverage.run_playtest_coverage", mock_run),
    ):
        result = runner.invoke(cli, ["coverage", "run"])
    return result, mock_run


def test_coverage_run_addon_gate_refusal_exits_2_without_launching():
    result, mock_run = _invoke(gate_return=_REFUSAL)

    assert result.exit_code == 2
    assert _REFUSAL in (result.output + _stderr_text(result))
    mock_run.assert_not_called()


def test_coverage_run_gate_pass_launches_playtest():
    result, mock_run = _invoke(gate_return=None, run_return=MagicMock())

    assert result.exit_code == 0, result.output
    mock_run.assert_called_once()


def test_coverage_run_percent_threshold_failure_exits_1():
    result, _mock_run = _invoke(
        gate_return=None,
        run_side_effect=CoverageThresholdError(
            "Error: Coverage 40.0% is below the minimum threshold of 80.0%."
        ),
    )

    assert result.exit_code == 1


def test_coverage_run_partial_gate_failure_exits_2():
    result, _mock_run = _invoke(
        gate_return=None,
        run_side_effect=CoverageThresholdError(
            "Error: Coverage measurement is incomplete: 1 of 2 plan "
            "targets could not be instrumented; the --min gate cannot "
            "be evaluated over a partial measurement.",
            exit_code=2,
        ),
    )

    assert result.exit_code == 2
