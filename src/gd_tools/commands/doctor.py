"""The ``doctor`` command."""

import click
from rich.console import Console

from .. import output
from ..doctor import (
    DoctorFixResult,
    DoctorResult,
    fix_doctor_issues,
    format_doctor_table,
    run_doctor,
)
from ..errors import GdToolsError
from ..json_envelope import capture_error, set_data_payload
from ..verbosity import Verbosity, get_verbosity


def _check_dict(check) -> dict:
    """Convert one check result to its payload mapping.

    Args:
        check: The check result to serialize.

    Returns:
        Mapping with name, passed, message, fix_hint, and severity.
    """
    return {
        "name": check.name,
        "passed": check.passed,
        "message": check.message,
        "fix_hint": check.fix_hint,
        "severity": check.severity,
    }


def _result_payload(result: DoctorResult) -> dict:
    """Build the base ``--json`` payload for a doctor result.

    Args:
        result: The doctor result to serialize.

    Returns:
        Mapping with all_passed, checks, passed, and total.
    """
    return {
        "all_passed": result.all_passed,
        "checks": [_check_dict(check) for check in result.checks],
        "passed": sum(1 for check in result.checks if check.passed),
        "total": len(result.checks),
    }


@click.command()
@click.option(
    "--fix",
    is_flag=True,
    default=False,
    help="Apply safe, idempotent fixes for missing or stale managed "
    "addons and gd-tools scaffolding files, then re-run the checks.",
)
def doctor(fix: bool):
    """Check the environment for required tools.

    With ``--fix``, safe remediations (managed addons, gd-tools.toml,
    gdlintrc, gdformatrc, .gd-tools/) are applied first and the checks
    are re-run; fixed vs remaining checks are reported.  Non-fixable
    failures (for example a missing Godot binary) are left in place.
    """
    ctx = click.get_current_context()
    if not fix:
        result = run_doctor()
        set_data_payload(_result_payload(result))
        if get_verbosity() == Verbosity.QUIET:
            if result.all_passed:
                output.print_success("All checks passed")
            else:
                output.print_error("Some checks failed")
        else:
            console = Console()
            console.print(format_doctor_table(result))
        ctx.exit(0 if result.all_passed else 1)

    try:
        fix_result: DoctorFixResult = fix_doctor_issues()
    except GdToolsError as exc:
        capture_error(exc)
        result = run_doctor()
        payload = _result_payload(result)
        payload.update(
            {
                "fix": True,
                "fixed": [],
                "fixed_checks": [],
                "remaining": [c.name for c in result.checks if not c.passed],
                "remaining_checks": [
                    _check_dict(c) for c in result.checks if not c.passed
                ],
                "errors": [str(exc)],
            }
        )
        set_data_payload(payload)
        click.echo(f"Error: {exc}", err=True)
        ctx.exit(exc.exit_code)

    if fix_result.config_error is not None:
        capture_error(fix_result.config_error)

    result = run_doctor()
    remaining = [c for c in result.checks if not c.passed]
    payload = _result_payload(result)
    payload.update(
        {
            "fix": True,
            "fixed": fix_result.fixed_names,
            "fixed_checks": [
                {"name": action.name, "action": action.action}
                for action in fix_result.fixed
            ],
            "remaining": [c.name for c in remaining],
            "remaining_checks": [_check_dict(c) for c in remaining],
            "errors": list(fix_result.errors),
        }
    )
    set_data_payload(payload)

    if get_verbosity() == Verbosity.QUIET:
        if result.all_passed:
            output.print_success("All checks passed")
        else:
            output.print_error("Some checks failed")
    else:
        console = Console()
        console.print(format_doctor_table(result))
        for action in fix_result.fixed:
            output.print_success(f"Fixed {action.name}: {action.action}")
        for check in remaining:
            output.print_error(
                f"Remaining failure: {check.name} - {check.message}"
            )
        for error in fix_result.errors:
            output.print_error(f"Fix failed: {error}")
    if fix_result.config_error is not None:
        ctx.exit(fix_result.config_error.exit_code)
    ctx.exit(0 if result.all_passed else 1)
