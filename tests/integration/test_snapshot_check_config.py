"""Integration tests for ``[test] snapshot_check`` and schema sync."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from click.testing import CliRunner

from gd_tools.cli import cli
from gd_tools.config import set_explicit_project_root

pytestmark = pytest.mark.integration

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture()
def project(tmp_path):
    """A minimal Godot project with a real gd-tools.toml on disk."""
    (tmp_path / "project.godot").touch()
    yield tmp_path
    set_explicit_project_root(None)


def _invoke_test(project, *args):
    """Run the real CLI against ``project`` with a patched native runner."""
    with patch(
        "gd_tools.commands.test.run_native_test_command",
        return_value=MagicMock(),
    ) as run:
        result = CliRunner().invoke(
            cli,
            ["--project", str(project), "test", *args],
            env={"CI": ""},
        )
    return result, run


def test_config_file_snapshot_check_reaches_native_command(project):
    """A real [test] snapshot_check key enables check mode end to end."""
    (project / "gd-tools.toml").write_text(
        "[test]\nsnapshot_check = true\n", encoding="utf-8"
    )

    result, run = _invoke_test(project)

    assert result.exit_code == 0, result.output
    assert run.call_args.kwargs["snapshot_check"] is True


def test_config_file_snapshot_check_is_overridden_by_update(project):
    """--snapshot-update overrides a configured check mode on a real run."""
    (project / "gd-tools.toml").write_text(
        "[test]\nsnapshot_check = true\n", encoding="utf-8"
    )

    result, run = _invoke_test(project, "--snapshot-update")

    assert result.exit_code == 0, result.output
    assert run.call_args.kwargs["snapshot_check"] is False
    assert run.call_args.kwargs["snapshot_update"] is True


def test_checked_in_schema_declares_snapshot_check():
    """The checked-in config schema advertises the new key to editors."""
    schema = (REPO_ROOT / "docs" / "gd-tools.schema.json").read_text(
        encoding="utf-8"
    )

    assert "snapshot_check" in schema
