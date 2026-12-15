"""The ``doctor`` command."""

import click
from rich.console import Console

from .. import output
from ..doctor import format_doctor_table, run_doctor
from ..json_envelope import set_data_payload
from ..verbosity import Verbosity, get_verbosity


@click.command()
def doctor():
    """Check the environment for required tools."""
    result = run_doctor()
    checks = [
        {
            "name": check.name,
            "passed": check.passed,
            "message": check.message,
            "fix_hint": check.fix_hint,
            "severity": check.severity,
        }
        for check in result.checks
    ]
    set_data_payload(
        {
            "all_passed": result.all_passed,
            "checks": checks,
            "passed": sum(1 for check in result.checks if check.passed),
            "total": len(result.checks),
        }
    )
    if get_verbosity() == Verbosity.QUIET:
        if result.all_passed:
            output.print_success("All checks passed")
        else:
            output.print_error("Some checks failed")
    else:
        console = Console()
        console.print(format_doctor_table(result))
    ctx = click.get_current_context()
    ctx.exit(0 if result.all_passed else 1)
