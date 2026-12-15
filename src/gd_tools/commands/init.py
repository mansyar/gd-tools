"""The ``init`` command."""

import click

from ..errors import GdToolsError
from ..init import run_init
from ..json_envelope import capture_error, set_data_payload


@click.command()
@click.option(
    "--non-interactive",
    is_flag=True,
    help="Run without interactive prompts.",
)
def init(non_interactive):
    """Initialize a new gd-tools configuration."""
    try:
        run_init(non_interactive=non_interactive)
    except GdToolsError as e:
        capture_error(e)
        click.echo(f"Error: {e}", err=True)
        ctx = click.get_current_context()
        ctx.exit(e.exit_code)

    set_data_payload(
        {"initialized": True, "non_interactive": bool(non_interactive)}
    )
    ctx = click.get_current_context()
    ctx.exit(0)
