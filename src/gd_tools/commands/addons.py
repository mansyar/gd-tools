"""The ``addons`` command group (status / update)."""

from pathlib import Path

import click

from .. import output
from ..addons_manager import (
    AddonStatus,
    get_addons_status,
    update_addons,
)
from ..config import find_project_root
from ..errors import GdToolsError
from ..json_envelope import capture_error, set_data_payload
from ..verbosity import Verbosity, get_verbosity


def _resolve_root() -> Path:
    """Resolve the Godot project root for an addons invocation.

    Returns:
        Path to the directory containing ``project.godot``.
    """
    return find_project_root()


def _status_payload(statuses: list[AddonStatus], *, check: bool) -> dict:
    """Build the ``addons status --json`` payload.

    Args:
        statuses: Per-addon status rows.
        check: Whether ``--check`` mode was requested.

    Returns:
        Mapping with cli_version, addons, all_current,
        needs_update, and check.
    """
    needs = [s.name for s in statuses if s.needs_update]
    return {
        "cli_version": statuses[0].cli_version if statuses else None,
        "addons": [s.to_dict() for s in statuses],
        "all_current": not needs,
        "needs_update": needs,
        "check": check,
    }


@click.group()
def addons():
    """Inspect and update gd-tools' managed Godot addons."""


@addons.command()
@click.option(
    "--check",
    is_flag=True,
    default=False,
    help="Exit 1 when any managed addon is missing, unparseable, "
    "or outdated (deployed newer than the CLI is compatible).",
)
def status(check: bool):
    """Show managed addon versions vs the CLI version."""
    ctx = click.get_current_context()
    try:
        root = _resolve_root()
        statuses = get_addons_status(root)
    except GdToolsError as exc:
        capture_error(exc)
        click.echo(f"Error: {exc}", err=True)
        ctx.exit(exc.exit_code)

    set_data_payload(_status_payload(statuses, check=check))

    if get_verbosity() != Verbosity.QUIET:
        click.echo(f"CLI version: {statuses[0].cli_version}")
        for entry in statuses:
            deployed = entry.deployed_version or "-"
            click.echo(
                f"{entry.name}: {entry.status} "
                f"(deployed {deployed}, CLI {entry.cli_version})"
            )
            if entry.detail:
                click.echo(f"  {entry.detail}")

    if check and any(s.needs_update for s in statuses):
        ctx.exit(1)
    ctx.exit(0)


@addons.command()
@click.option(
    "--dry-run",
    is_flag=True,
    default=False,
    help="Report what would be installed without writing any files.",
)
def update(dry_run: bool):
    """Install missing or outdated managed addons.

    Addons deployed newer than the CLI are left untouched (never
    downgraded).  Replaced managed files that differ are preserved
    under each addon's ``.backups/`` directory by the installers.
    """
    ctx = click.get_current_context()
    try:
        root = _resolve_root()
        result = update_addons(root, dry_run=dry_run)
    except GdToolsError as exc:
        capture_error(exc)
        click.echo(f"Error: {exc}", err=True)
        ctx.exit(exc.exit_code)

    set_data_payload(
        {
            "cli_version": (
                result.statuses_after[0].cli_version
                if result.statuses_after
                else None
            ),
            "dry_run": result.dry_run,
            "planned": list(result.planned),
            "updated": list(result.updated),
            "skipped": list(result.skipped),
            "addons": [s.to_dict() for s in result.statuses_after],
            "all_current": not any(
                s.needs_update for s in result.statuses_after
            ),
        }
    )

    if get_verbosity() != Verbosity.QUIET:
        if dry_run:
            if result.planned:
                for name in result.planned:
                    click.echo(f"Would update: {name}")
            else:
                click.echo("All managed addons are current")
        elif result.updated:
            for name in result.updated:
                output.print_success(f"Updated {name}")
        else:
            click.echo("All managed addons are current")
    ctx.exit(0)
