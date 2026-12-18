"""CLI entry point for gd-tools."""

import sys
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any

import click
from click.shell_completion import (
    BashComplete,
    add_completion_class,
)

from . import __version__
from .addon_check import check_addon_version
from .commands.addons import addons
from .commands.check import check
from .commands.clean import clean
from .commands.completion import create_completion_command
from .commands.config import config
from .commands.coverage import coverage
from .commands.doctor import doctor
from .commands.format import format
from .commands.init import init
from .commands.install_hooks import install_hooks
from .commands.lint import lint
from .commands.migrate import migrate
from .commands.test import test
from .commands.version import version
from .config import set_explicit_project_root
from .json_envelope import (
    build_envelope,
    drain_data_payload,
    drain_errors,
    drain_warnings,
    emit_envelope,
    error_entry,
    error_from_exception,
    exit_code_from_exception,
    reset_json_mode,
    set_json_mode,
)
from .update_check import check_for_update
from .verbosity import Verbosity, set_verbosity


def _configure_windows_utf8() -> None:
    """Reconfigure stdout/stderr to UTF-8 on Windows.

    Windows defaults to the system codepage (e.g. cp1252) for console
    output, which cannot encode Unicode characters used by Rich (✓, ✗,
    ⚠). This reconfigures the standard streams to UTF-8, matching the
    effect of setting PYTHONUTF8=1.
    """
    if sys.platform != "win32":
        return
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8")
            except (ValueError, OSError):
                pass


_configure_windows_utf8()


_SOURCE_POWERSHELL = """Register-ArgumentCompleter -Native -CommandName %(prog_name)s -ScriptBlock {
    param($wordToComplete, $commandAst, $cursorPosition)

    $words = $commandAst.CommandElements | ForEach-Object { $_.ToString() }
    $env:COMP_WORDS = $words -join ' '
    $commandElements = $commandAst.CommandElements
    $env:COMP_CWORD = $commandElements.Count
    for ($i = 0; $i -lt $commandElements.Count; $i++) {
        if ($cursorPosition -le $commandElements[$i].Extent.StartOffset) {
            $env:COMP_CWORD = $i
            break
        }
    }

    $env:%(complete_var)s = "powershell_complete"
    %(prog_name)s | ForEach-Object {
        $values = $_.Split(",")
        if ($values[0] -eq "dir") {
            [System.Management.Automation.CompletionResult]::new($values[1], $values[1], "ParameterValue", $values[1])
        } elseif ($values[0] -eq "file") {
            [System.Management.Automation.CompletionResult]::new($values[1], $values[1], "ParameterValue", $values[1])
        } else {
            $help = if ($values[2] -eq "_") { "" } else { $values[2] }
            [System.Management.Automation.CompletionResult]::new($values[1], $values[1], "ParameterValue", $help)
        }
    }

    $env:COMP_WORDS = $null
    $env:COMP_CWORD = 0
    $env:%(complete_var)s = $null
}
"""


class PowerShellComplete(BashComplete):
    """Shell completion for PowerShell.

    Click 8.2.x does not include a PowerShell completion class.
    This subclass reuses BashComplete's completion args and
    format_completion, providing a PowerShell-compatible source
    template using Register-ArgumentCompleter.
    """

    name = "powershell"
    source_template = _SOURCE_POWERSHELL


add_completion_class(PowerShellComplete)


def _coerce_exit_code(code: Any) -> int:
    """Normalize a ``SystemExit`` code to an integer exit status.

    Args:
        code: The value carried by ``SystemExit.code``.

    Returns:
        The integer code, or 1 when Click passed a message string.
    """
    if code is None:
        return 0
    if isinstance(code, int):
        return code
    return 1


def _command_from_args(args: list[str]) -> str:
    """Extract the subcommand name from raw args during root parsing.

    Root-level parse failures happen before a Click context exists, so the
    envelope needs a best-effort command name derived from the raw tokens.

    Args:
        args: Raw command-line tokens.

    Returns:
        The first token that is neither an option nor an option value, or
        ``"cli"`` when no subcommand can be identified.
    """
    value_options = {"--project", "-p"}
    skip_next = False
    for arg in args:
        if skip_next:
            skip_next = False
            continue
        if arg in value_options:
            skip_next = True
            continue
        if arg.startswith("-"):
            continue
        return arg
    return "cli"


def _has_root_json_flag(args: list[str]) -> bool:
    """Return whether ``--json`` appears in root-option position.

    Only tokens before the first positional subcommand token count, so a
    subcommand-local ``--json`` (for example ``config show --json``) never
    triggers the root envelope (R2-M1). Values of ``--project``/``-p`` are
    skipped so ``--project <path> --json <command>`` is still root.

    Args:
        args: Raw command-line tokens.

    Returns:
        True when a ``--json`` token precedes the subcommand token.
    """
    value_options = {"--project", "-p"}
    skip_next = False
    for arg in args:
        if skip_next:
            skip_next = False
            continue
        if arg in value_options:
            skip_next = True
            continue
        if arg.startswith("-"):
            if arg == "--json":
                return True
            continue
        return False
    return False


class GdToolsGroup(click.Group):
    """Custom Click group that converts NotImplementedError to exit code 2.

    Stub commands raise ``NotImplementedError`` to indicate they are not
    yet implemented. This class catches that exception and exits with
    code 2 (configuration/usage error), consistent with the gd-tools
    error convention.
    """

    def main(
        self,
        args: list[str] | tuple[str, ...] | None = None,
        prog_name: str | None = None,
        complete_var: str | None = None,
        standalone_mode: bool = True,
        windows_expand_args: bool = True,
        **extra: Any,
    ) -> Any:
        """Wrap root-level Click parse errors in a JSON envelope.

        ``--json`` is a root option, so Click parses it in the same pass as
        ``--project`` and every other root option.  A bad root option never
        reaches :meth:`invoke`, where the normal envelope logic lives, and
        would otherwise leak Click's plain-text error to stdout.  Detect a
        root-position ``--json`` (before the subcommand token) in the raw
        tokens and parse in non-standalone mode so those errors can be
        converted to the standard single-line envelope.

        Args:
            args: Raw command-line tokens, or ``None`` for ``sys.argv``.
            prog_name: Program name used in help and usage text.
            complete_var: Environment variable used for shell completion.
            standalone_mode: Click's error-handling mode; forced off for
                JSON mode so parse errors can be caught here.
            windows_expand_args: Forwarded to Click for Windows globbing.
            **extra: Additional Click context keyword arguments.

        Returns:
            The command's exit code, or Click's return value outside JSON
            mode.

        Raises:
            SystemExit: With the final exit code, so both console scripts
                and ``CliRunner`` observe the same status.
        """
        raw_args = list(sys.argv[1:] if args is None else args)
        if not _has_root_json_flag(raw_args):
            return super().main(
                args=args,
                prog_name=prog_name,
                complete_var=complete_var,
                standalone_mode=standalone_mode,
                windows_expand_args=windows_expand_args,
                **extra,
            )

        reset_json_mode()
        set_json_mode(True)
        command = _command_from_args(raw_args)
        try:
            rv = super().main(
                args=raw_args,
                prog_name=prog_name,
                complete_var=complete_var,
                standalone_mode=False,
                windows_expand_args=windows_expand_args,
                **extra,
            )
        except click.ClickException as exc:
            failure: BaseException = exc
            exit_code = exit_code_from_exception(exc)
        except click.exceptions.Exit as exc:
            # Root --help/--version print readable text before the group
            # callback runs; leave that output untouched.
            raise SystemExit(exc.exit_code)
        except SystemExit:
            # The group already emitted its envelope before raising.
            raise
        except Exception as exc:
            failure = exc
            exit_code = exit_code_from_exception(exc)
        else:
            if isinstance(rv, int) and rv != 0:
                raise SystemExit(rv)
            return rv

        click.echo(f"Error: {failure}", err=True)
        emit_envelope(
            build_envelope(
                command,
                exit_code=exit_code,
                data=drain_data_payload(),
                warnings=drain_warnings(),
                errors=[error_from_exception(failure)],
            )
        )
        raise SystemExit(exit_code)

    def invoke(self, ctx: click.Context) -> Any:
        """Invoke the group, optionally wrapping output in a JSON envelope.

        Performs an update check before dispatching to the subcommand,
        unless quiet mode or JSON mode is active. In JSON mode stdout is
        reserved for one envelope: all subcommand output is redirected to
        stderr and the envelope is emitted after the command finishes.

        ``--help`` is always passed through unwrapped so the readable help
        text still lands on stdout.

        Args:
            ctx: The Click context for this invocation.

        Returns:
            The result of the underlying command invocation.

        Raises:
            SystemExit: With the command's exit code, preserving failure
                status for machine consumers.
        """
        # Use raw ctx.params here — set_verbosity() runs inside the group
        # callback (invoked by super().invoke below), so get_verbosity()
        # is not yet set at this point.
        json_mode = bool(ctx.params.get("json_mode", False))
        reset_json_mode()
        set_json_mode(json_mode)
        quiet = bool(ctx.params.get("quiet", False))
        if not quiet and not json_mode:
            latest = check_for_update()
            if latest is not None:
                click.echo(
                    f"A new version of gd-tools is available: {latest} "
                    f"(you have {__version__}).\n"
                    f"Run `pip install --upgrade gd-tools-cli` to update.",
                    err=True,
                )
            check_addon_version()

        help_requested = any(arg == "--help" for arg in ctx.args)
        if not json_mode or help_requested:
            try:
                return super().invoke(ctx)
            except NotImplementedError:
                click.echo(
                    "Error: This command is not yet implemented.",
                    err=True,
                )
                ctx.exit(2)

        failure: BaseException | None = None
        command_exit_code: int | None = None
        with redirect_stdout(sys.stderr):
            try:
                super().invoke(ctx)
            except click.exceptions.Exit as exc:
                command_exit_code = _coerce_exit_code(exc.exit_code)
            except SystemExit as exc:
                command_exit_code = _coerce_exit_code(exc.code)
            except NotImplementedError as exc:
                failure = exc
            except Exception as exc:
                failure = exc

        command = ctx.invoked_subcommand or ctx.info_name or "cli"

        if failure is not None:
            exit_code = exit_code_from_exception(failure)
            click.echo(f"Error: {failure}", err=True)
            emit_envelope(
                build_envelope(
                    command,
                    exit_code=exit_code,
                    data=drain_data_payload(),
                    warnings=drain_warnings(),
                    errors=[error_from_exception(failure)],
                )
            )
            ctx.exit(exit_code)

        exit_code = command_exit_code if command_exit_code is not None else 0
        # A subcommand that caught its own GdToolsError and called
        # ctx.exit() records the real structured error here.  Fall back to
        # a generic CommandError only when nothing was captured.
        errors: list[dict[str, Any]] = drain_errors()
        if exit_code != 0 and not errors:
            errors.append(
                error_entry(
                    "CommandError",
                    f"Command '{command}' exited with status {exit_code}.",
                )
            )
        emit_envelope(
            build_envelope(
                command,
                exit_code=exit_code,
                data=drain_data_payload(),
                warnings=drain_warnings(),
                errors=errors,
            )
        )
        if command_exit_code is not None:
            raise SystemExit(exit_code)
        return None


@click.group(cls=GdToolsGroup)
@click.version_option(
    version=__version__,
    prog_name="gd-tools",
    message="%(prog)s %(version)s",
)
@click.option(
    "--verbose",
    "-v",
    is_flag=True,
    default=False,
    help="Show verbose output including underlying commands and timing.",
)
@click.option(
    "--quiet",
    "-q",
    is_flag=True,
    default=False,
    help="Suppress non-essential output (update checks, progress info).",
)
@click.option(
    "--project",
    "-p",
    "project_path",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    default=None,
    help="Path to the Godot project root. Defaults to discovery from "
    "the current working directory.",
)
@click.option(
    "--json",
    "json_mode",
    is_flag=True,
    default=False,
    help="Emit one JSON envelope on stdout; send human output to stderr.",
)
def cli(
    verbose: bool,
    quiet: bool,
    project_path: Path | None,
    json_mode: bool,
):
    """gd-tools: A modern development workflow CLI for GDScript."""
    set_explicit_project_root(project_path)
    if verbose and quiet:
        click.echo(
            "Error: --verbose and --quiet are mutually exclusive.", err=True
        )
        ctx = click.get_current_context()
        ctx.exit(2)
    if verbose:
        set_verbosity(Verbosity.VERBOSE)
    elif quiet:
        set_verbosity(Verbosity.QUIET)
    else:
        set_verbosity(Verbosity.DEFAULT)


# Register the extracted commands, preserving the original help order:
# init, doctor, addons, version, clean, install-hooks, test, migrate,
# lint, format, coverage, config, completion.
cli.add_command(init)
cli.add_command(doctor)
cli.add_command(addons)
cli.add_command(version)
cli.add_command(clean)
cli.add_command(install_hooks)


cli.add_command(test)
cli.add_command(migrate)
cli.add_command(lint)
cli.add_command(format)
cli.add_command(check)
cli.add_command(coverage)
cli.add_command(config)
cli.add_command(create_completion_command(cli))
