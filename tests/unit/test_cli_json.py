"""CLI-level tests for root ``--json`` envelope and stdout hygiene.

Covers AC-1 (one parseable envelope across success/failure) and AC-2
(default human output stays untouched).
"""

import json
from pathlib import Path
from unittest.mock import patch

import click
import pytest
from click.testing import CliRunner

from gd_tools.cli import cli
from gd_tools.config import GdToolsConfig
from gd_tools.doctor import DoctorResult
from gd_tools.errors import GdToolsError

pytestmark = pytest.mark.unit


def _doctor_result(all_passed: bool = True) -> DoctorResult:
    """Build a minimal doctor result for command-level stubs."""
    return DoctorResult(checks=[], all_passed=all_passed)


def _parse_stdout(result: object) -> dict[str, object]:
    """Parse the single JSON envelope written by a ``--json`` invocation."""
    stdout = result.stdout  # type: ignore[attr-defined]
    assert stdout.count("\n") == 1, stdout
    parsed = json.loads(stdout)
    assert isinstance(parsed, dict)
    return parsed


class TestRootJsonFlag:
    """The root flag exists and is documented without changing help."""

    def test_root_help_lists_json_flag(self) -> None:
        result = CliRunner().invoke(cli, ["--help"])
        assert result.exit_code == 0
        assert "--json" in result.stdout

    def test_default_help_output_unchanged(self) -> None:
        result = CliRunner().invoke(cli, ["--help"])
        assert "doctor" in result.stdout
        assert "\x1b[" not in result.stdout


class TestHelpPassThrough:
    """``--help`` remains readable and is not wrapped in an envelope."""

    def test_subcommand_help_bypasses_envelope(self) -> None:
        result = CliRunner().invoke(cli, ["--json", "doctor", "--help"])
        assert result.exit_code == 0
        assert "Usage:" in result.stdout
        assert "Check the environment" in result.stdout
        with pytest.raises(json.JSONDecodeError):
            json.loads(result.stdout)

    def test_group_help_bypasses_envelope(self) -> None:
        result = CliRunner().invoke(cli, ["--json", "--help"])
        assert result.exit_code == 0
        assert "Usage:" in result.stdout
        with pytest.raises(json.JSONDecodeError):
            json.loads(result.stdout)


class TestRootParseErrorsJson:
    """Root parse failures are wrapped in one envelope (R1-T1, F1/F5)."""

    def test_bad_project_path_emits_envelope(self, tmp_path: Path) -> None:
        missing = tmp_path / "no-such-project"
        result = CliRunner().invoke(
            cli, ["--json", "--project", str(missing), "doctor"]
        )
        assert result.exit_code == 2
        envelope = _parse_stdout(result)
        assert envelope["ok"] is False
        assert envelope["exit_code"] == 2
        assert envelope["command"] == "doctor"
        assert envelope["errors"][0]["code"] == "BadParameter"
        assert "no-such-project" in json.dumps(envelope["errors"])
        assert "Error:" in result.stderr

    def test_unknown_root_option_emits_envelope(self) -> None:
        result = CliRunner().invoke(cli, ["--json", "--bogus", "doctor"])
        assert result.exit_code == 2
        envelope = _parse_stdout(result)
        assert envelope["errors"][0]["code"] == "NoSuchOption"
        assert envelope["command"] == "doctor"
        assert "Error:" in result.stderr

    def test_unknown_short_subcommand_flag_emits_envelope(self) -> None:
        """``-h`` is not a Click alias; it is a usage error, not help."""
        result = CliRunner().invoke(cli, ["--json", "doctor", "-h"])
        assert result.exit_code == 2
        envelope = _parse_stdout(result)
        assert envelope["errors"][0]["code"] == "NoSuchOption"
        assert envelope["errors"][0]["message"]
        assert "Error:" in result.stderr

    def test_root_json_after_project_value_emits_envelope(
        self, tmp_path: Path
    ) -> None:
        """Root ``--json`` after a ``--project`` value is still root."""
        missing = tmp_path / "no-such-project"
        result = CliRunner().invoke(
            cli, ["--project", str(missing), "--json", "doctor"]
        )
        assert result.exit_code == 2
        envelope = _parse_stdout(result)
        assert envelope["ok"] is False
        assert envelope["command"] == "doctor"
        assert envelope["errors"][0]["code"] == "BadParameter"

    def test_root_json_after_short_project_value_emits_envelope(
        self, tmp_path: Path
    ) -> None:
        """Root ``--json`` after a ``-p`` value is still root."""
        missing = tmp_path / "no-such-project"
        result = CliRunner().invoke(
            cli, ["-p", str(missing), "--json", "doctor"]
        )
        assert result.exit_code == 2
        envelope = _parse_stdout(result)
        assert envelope["ok"] is False
        assert envelope["command"] == "doctor"
        assert envelope["errors"][0]["code"] == "BadParameter"

    def test_unknown_command_emits_envelope(self) -> None:
        result = CliRunner().invoke(cli, ["--json", "no-such-command"])
        assert result.exit_code == 2
        envelope = _parse_stdout(result)
        assert envelope["ok"] is False
        assert envelope["exit_code"] == 2
        assert envelope["errors"][0]["code"] == "NoSuchCommand"
        assert "Error:" in result.stderr


class TestSubcommandLocalJsonFlag:
    """A subcommand's own ``--json`` must not trigger the root envelope.

    Regression tests for R2-M1: scanning every raw token for ``--json``
    hijacked subcommand-local flags such as ``config show --json``.
    """

    def test_config_show_json_bad_flag_is_not_root_envelope(self) -> None:
        result = CliRunner().invoke(
            cli, ["config", "show", "--json", "--bad-flag"]
        )
        assert result.exit_code == 2
        assert result.stdout == ""
        assert "No such option" in result.stderr
        assert "--bad-flag" in result.stderr
        with pytest.raises(json.JSONDecodeError):
            json.loads(result.stdout)

    def test_config_show_json_success_uses_local_flag(self) -> None:
        with patch(
            "gd_tools.commands.config.load_config",
            return_value=GdToolsConfig(),
        ):
            result = CliRunner().invoke(cli, ["config", "show", "--json"])
        assert result.exit_code == 0
        parsed = json.loads(result.stdout)
        assert isinstance(parsed, dict)
        assert "schema_version" not in parsed
        assert "test" in parsed


class TestSuccessEnvelope:
    """A successful ``--json`` command emits one clean stdout envelope."""

    def test_success_shape(self) -> None:
        with patch(
            "gd_tools.commands.doctor.run_doctor",
            return_value=_doctor_result(),
        ):
            result = CliRunner().invoke(cli, ["--json", "doctor"])
        assert result.exit_code == 0
        envelope = _parse_stdout(result)
        assert envelope["schema_version"] == 1
        assert envelope["command"] == "doctor"
        assert envelope["ok"] is True
        assert envelope["exit_code"] == 0
        assert envelope["data"] == {
            "all_passed": True,
            "checks": [],
            "passed": 0,
            "total": 0,
        }
        assert envelope["warnings"] == []
        assert envelope["errors"] == []
        assert "\x1b[" not in result.stdout

    def test_no_stdout_pollution_from_command_prints(self) -> None:
        """Direct click.echo/print/Rich output never reaches stdout."""

        def leaking_doctor() -> DoctorResult:
            click.echo("plain click leak")
            print("plain print leak")  # noqa: T201 - deliberate stdout probe
            from rich.console import Console

            Console().print("[bold]rich leak[/bold]")
            return _doctor_result()

        with patch(
            "gd_tools.commands.doctor.run_doctor",
            side_effect=leaking_doctor,
        ):
            result = CliRunner().invoke(cli, ["--json", "doctor"])
        envelope = _parse_stdout(result)
        assert envelope["ok"] is True
        assert "click leak" not in result.stdout
        assert "print leak" not in result.stdout
        assert "rich leak" not in result.stdout
        assert "click leak" in result.stderr
        assert "print leak" in result.stderr
        assert "rich leak" in result.stderr

    def test_update_and_addon_checks_suppressed(self) -> None:
        """FR-2: no network update check or addon warning in json mode."""
        with (
            patch("gd_tools.cli.check_for_update") as check_update,
            patch("gd_tools.cli.check_addon_version") as check_addon,
            patch(
                "gd_tools.commands.doctor.run_doctor",
                return_value=_doctor_result(),
            ),
        ):
            result = CliRunner().invoke(cli, ["--json", "doctor"])
        assert result.exit_code == 0
        check_update.assert_not_called()
        check_addon.assert_not_called()
        assert "new version" not in result.stdout
        assert "new version" not in result.stderr

    def test_direct_helper_calls_are_suppressed_in_json_mode(self) -> None:
        """update_check/addon_check guards hold even when called directly."""
        with (
            patch("gd_tools.update_check._spawn_refresh") as spawn_refresh,
            patch("gd_tools.update_check.urllib.request.urlopen") as urlopen,
            patch("gd_tools.addon_check.find_project_root") as find_root,
        ):
            from gd_tools.addon_check import check_addon_version
            from gd_tools.update_check import check_for_update

            with patch("gd_tools.update_check.is_json_mode", return_value=True):
                assert check_for_update() is None
            spawn_refresh.assert_not_called()
            urlopen.assert_not_called()

            with patch("gd_tools.addon_check.is_json_mode", return_value=True):
                check_addon_version()
            find_root.assert_not_called()


class TestFailureEnvelope:
    """Failures emit an error envelope and preserve exit codes."""

    def test_command_failure_exit_code_one(self) -> None:
        with patch(
            "gd_tools.commands.doctor.run_doctor",
            return_value=_doctor_result(all_passed=False),
        ):
            result = CliRunner().invoke(cli, ["--json", "doctor"])
        assert result.exit_code == 1
        envelope = _parse_stdout(result)
        assert envelope["ok"] is False
        assert envelope["exit_code"] == 1
        assert len(envelope["errors"]) == 1
        assert envelope["errors"][0]["code"] == "CommandError"

    def test_uncaught_gd_tools_error(self) -> None:
        with patch(
            "gd_tools.commands.doctor.run_doctor",
            side_effect=GdToolsError("bad config", exit_code=2),
        ):
            result = CliRunner().invoke(cli, ["--json", "doctor"])
        assert result.exit_code == 2
        envelope = _parse_stdout(result)
        assert envelope["ok"] is False
        assert envelope["exit_code"] == 2
        assert envelope["errors"] == [
            {"code": "GdToolsError", "message": "bad config", "hint": None}
        ]

    def test_uncaught_runtime_error(self) -> None:
        with patch(
            "gd_tools.commands.doctor.run_doctor",
            side_effect=ValueError("boom"),
        ):
            result = CliRunner().invoke(cli, ["--json", "doctor"])
        assert result.exit_code == 1
        envelope = _parse_stdout(result)
        assert envelope["errors"][0]["code"] == "ValueError"
        assert envelope["errors"][0]["message"] == "boom"

    def test_not_implemented_error(self) -> None:
        with patch(
            "gd_tools.commands.doctor.run_doctor",
            side_effect=NotImplementedError(),
        ):
            result = CliRunner().invoke(cli, ["--json", "doctor"])
        assert result.exit_code == 2
        envelope = _parse_stdout(result)
        assert envelope["errors"][0]["code"] == "NotImplementedError"

    def test_mutually_exclusive_flags_in_json_mode(self) -> None:
        result = CliRunner().invoke(
            cli, ["--json", "--verbose", "--quiet", "doctor"]
        )
        assert result.exit_code == 2
        envelope = _parse_stdout(result)
        assert envelope["ok"] is False
        assert envelope["exit_code"] == 2
        assert envelope["errors"]


class TestDefaultOutputUnchanged:
    """NFR-1: without ``--json``, behavior is byte-for-byte familiar."""

    def test_default_doctor_prints_table(self) -> None:
        with patch(
            "gd_tools.commands.doctor.run_doctor",
            return_value=_doctor_result(),
        ):
            result = CliRunner().invoke(cli, ["doctor"])
        assert result.exit_code == 0
        assert "gd-tools Doctor" in result.stdout

    def test_default_update_notice_still_on_stderr(self) -> None:
        with (
            patch("gd_tools.cli.check_for_update", return_value="9.9.9"),
            patch("gd_tools.cli.check_addon_version"),
            patch(
                "gd_tools.commands.doctor.run_doctor",
                return_value=_doctor_result(),
            ),
        ):
            result = CliRunner().invoke(cli, ["doctor"])
        assert "A new version" in result.stderr
        with pytest.raises(json.JSONDecodeError):
            json.loads(result.stdout)

    def test_stale_cache_background_refresh_leaves_output_unchanged(
        self, tmp_path: Path
    ) -> None:
        """AC-6: Background refresh activity does not alter CLI output/exit."""
        from gd_tools.update_check import check_for_update as real_check

        (tmp_path / "update-check.json").write_text("{bad", encoding="utf-8")
        with (
            patch("gd_tools.cli.check_for_update", new=real_check),
            patch("gd_tools.update_check.CACHE_DIR", tmp_path),
            patch("gd_tools.update_check._spawn_refresh") as spawn_refresh,
            patch("gd_tools.cli.check_addon_version"),
            patch(
                "gd_tools.commands.doctor.run_doctor",
                return_value=_doctor_result(),
            ),
        ):
            result = CliRunner().invoke(cli, ["doctor"])
        assert result.exit_code == 0
        assert "gd-tools Doctor" in result.stdout
        assert "A new version" not in result.output
        spawn_refresh.assert_called_once_with()

    def test_version_subcommand_json_flag_unchanged(self) -> None:
        result = CliRunner().invoke(cli, ["version", "--json"])
        assert result.exit_code == 0
        versions = json.loads(result.stdout)
        assert isinstance(versions, dict)
        assert "gd-tools" in versions
