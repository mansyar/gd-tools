"""Unit tests for the ``migrate`` CLI command."""

import pytest
from click.testing import CliRunner

from gd_tools.cli import cli

pytestmark = pytest.mark.unit


def test_migrate_outside_project_exits_2_without_traceback(
    tmp_path, monkeypatch
):
    """migrate with no project root reports an error and exits 2 (FR-9)."""
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(cli, ["migrate"])

    assert result.exit_code == 2
    assert result.exception is None or isinstance(result.exception, SystemExit)
    combined = result.output + result.stderr
    assert "Error:" in combined
    assert "project.godot" in combined
    assert "Traceback" not in combined
