"""The ``init`` command."""

from pathlib import Path

import click

from ..agent_scaffolding import DEFAULT_SKILL_DIR
from ..config import find_project_root
from ..errors import GdToolsError
from ..init import run_init
from ..json_envelope import capture_error, set_data_payload


def _relative_posix(value: object, derived: str | None) -> str | None:
    """Render a scaffolded path as a project-relative POSIX string.

    ``run_init`` returns absolute paths inside the project root, but the
    ``--json`` payload carries project-relative POSIX strings. Absolute
    paths are relativized against the discovered project root (falling
    back to the current directory). When a path cannot be relativized —
    for example when ``run_init`` is mocked with a synthetic absolute
    path — the ``derived`` value built from the CLI options is used.
    """
    if isinstance(value, str):
        return value.replace("\\", "/")
    if not isinstance(value, Path):
        return derived
    if not value.is_absolute():
        return value.as_posix()
    bases: list[Path] = []
    try:
        bases.append(find_project_root())
    except GdToolsError:
        pass
    bases.append(Path.cwd())
    for base in bases:
        try:
            return value.resolve().relative_to(base.resolve()).as_posix()
        except ValueError:
            continue
    return derived


def _derived_skill_path(skill_dir: str) -> str:
    """Build the expected project-relative ``SKILL.md`` path for ``skill_dir``."""
    return (Path(skill_dir) / "SKILL.md").as_posix()


@click.command()
@click.option(
    "--non-interactive",
    is_flag=True,
    help="Run without interactive prompts.",
)
@click.option(
    "--no-agent-setup",
    is_flag=True,
    help=(
        "Skip agent onboarding scaffolding (the managed AGENTS.md block "
        "and the bundled gd-tools skill)."
    ),
)
@click.option(
    "--skill-dir",
    default=DEFAULT_SKILL_DIR,
    show_default=True,
    help="Project-relative directory to install the bundled gd-tools skill into.",
)
def init(non_interactive, no_agent_setup, skill_dir):
    """Initialize a new gd-tools configuration."""
    agent_setup = not no_agent_setup
    try:
        result = run_init(
            non_interactive=bool(non_interactive),
            agent_setup=agent_setup,
            skill_dir=skill_dir,
        )
    except GdToolsError as e:
        capture_error(e)
        click.echo(f"Error: {e}", err=True)
        ctx = click.get_current_context()
        ctx.exit(e.exit_code)

    if agent_setup:
        scaffolded = result if isinstance(result, dict) else {}
        agents_md_value = scaffolded.get("agents_md")
        skill_path_value = scaffolded.get("skill_path")
        agents_md = _relative_posix(agents_md_value, "AGENTS.md")
        skill_path = _relative_posix(
            skill_path_value, _derived_skill_path(skill_dir)
        )
        # A relative --skill-dir always yields a project-relative payload
        # path; prefer it when the returned absolute path could not be
        # relativized (handled inside _relative_posix via ``derived``).
        if skill_path_value is None and not Path(skill_dir).is_absolute():
            skill_path = _derived_skill_path(skill_dir)
        if agents_md_value is None:
            agents_md = "AGENTS.md"
    else:
        agents_md = None
        skill_path = None

    set_data_payload(
        {
            "initialized": True,
            "non_interactive": bool(non_interactive),
            "agent_setup": agent_setup,
            "agents_md": agents_md,
            "skill_path": skill_path,
        }
    )
    ctx = click.get_current_context()
    ctx.exit(0)
