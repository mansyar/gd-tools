"""Agent onboarding scaffolding for ``gd-tools init``.

Provides idempotent helpers that:

- Upsert a marker-delimited managed block in the project's
  ``AGENTS.md`` (creating the file if missing, appending if the
  markers are absent, replacing only inside the markers if present,
  and refusing malformed marker pairs without touching the file).
- Deploy the bundled ``gd-tools`` agent skill (``SKILL.md``) to a
  skill directory inside the project root, backing up a customized
  existing file to a per-directory ``.backups/`` folder first (the
  same convention as the addon deployments in :mod:`gd_tools.init`).

All writes are explicit UTF-8. Errors raise
:class:`~gd_tools.errors.ConfigError` (exit code 2) so callers can map
them directly to the CLI's configuration-error exit path.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from .errors import ConfigError

MARKER_START = "<!-- gd-tools:start -->"
MARKER_END = "<!-- gd-tools:end -->"

AGENTS_MD_FILENAME = "AGENTS.md"
SKILL_FILENAME = "SKILL.md"

#: Default skill directory, relative to the project root.
DEFAULT_SKILL_DIR = ".agents/skills/gd-tools"

#: Name of the per-skill-directory backup folder used before
#: overwriting a customized ``SKILL.md`` (mirrors ``init.py``).
SKILL_BACKUPS_DIRNAME = ".backups"

#: Default instructions placed between the AGENTS.md markers.
DEFAULT_AGENTS_MD_SNIPPET = """\
## gd-tools

This project uses gd-tools for Godot testing, linting, formatting,
and coverage. Prefer gd-tools over invoking Godot, gdlint, or
gdformat directly.

- Run commands from the project root (or pass `--project <path>`).
- For machine-readable output, use the root `--json` flag, e.g.
  `gd-tools --json test`. Stdout is a single envelope with
  `schema_version: 1`, `ok`, `exit_code`, `data`, `warnings`, and
  `errors`; human output goes to stderr. Parse `data` instead of
  scraping terminal text.
- Use `--compact` on `test` and `coverage show` for one-line
  failure / uncovered-file summaries.
- Exit codes: `0` success, `1` tool failure (tests, lint, or
  coverage), `2` configuration or usage error.
- See the bundled `gd-tools` skill for full command and envelope
  details."""


def _detect_newline(text: str) -> str:
    """Return the dominant line ending in ``text`` (CRLF if present)."""
    return "\r\n" if "\r\n" in text else "\n"


def render_managed_block(
    snippet: str | None = None, newline: str = "\n"
) -> str:
    """Render the marker-delimited AGENTS.md block.

    Args:
        snippet: Instructions between the markers. Defaults to
            :data:`DEFAULT_AGENTS_MD_SNIPPET`.
        newline: Line ending used inside the block.

    Returns:
        ``MARKER_START`` + snippet + ``MARKER_END`` joined by
        ``newline`` (no trailing newline after the end marker).
    """
    body = DEFAULT_AGENTS_MD_SNIPPET if snippet is None else snippet
    body = body.strip("\r\n")
    lines = body.replace("\r\n", "\n").split("\n")
    return newline.join([MARKER_START, *lines, MARKER_END])


def upsert_agents_md(project_root: Path, snippet: str | None = None) -> Path:
    """Create or update the managed gd-tools block in ``AGENTS.md``.

    Args:
        project_root: Path to the Godot project root.
        snippet: Optional replacement instructions between the
            markers. Defaults to
            :data:`DEFAULT_AGENTS_MD_SNIPPET`.

    Returns:
        The path to ``<project_root>/AGENTS.md``.

    Raises:
        ConfigError: If the existing file's markers are malformed
            (unclosed, reversed, or duplicated). The file is left
            untouched in that case.
    """
    agents_md = Path(project_root) / AGENTS_MD_FILENAME
    if not agents_md.exists():
        agents_md.parent.mkdir(parents=True, exist_ok=True)
        block = render_managed_block(snippet)
        new_text = block + "\n"
        with agents_md.open("w", encoding="utf-8", newline="") as f:
            f.write(new_text)
        return agents_md

    with agents_md.open("r", encoding="utf-8", newline="") as f:
        text = f.read()

    newline = _detect_newline(text)
    block = render_managed_block(snippet, newline=newline)
    start_count = text.count(MARKER_START)
    end_count = text.count(MARKER_END)

    if start_count == 0 and end_count == 0:
        if not text:
            new_text = block + newline
        elif text.endswith(newline + newline):
            new_text = text + block + newline
        elif text.endswith(newline):
            new_text = text + newline + block + newline
        else:
            new_text = text + newline + newline + block + newline
    elif start_count == 1 and end_count == 1:
        start_idx = text.index(MARKER_START)
        end_idx = text.index(MARKER_END)
        if start_idx > end_idx:
            raise ConfigError(
                f"{AGENTS_MD_FILENAME} has malformed gd-tools "
                "markers (end marker before start marker); "
                "leaving the file untouched. Fix or remove the "
                f"markers ({MARKER_START} / {MARKER_END}) manually."
            )
        suffix_start = end_idx + len(MARKER_END)
        new_text = text[:start_idx] + block + text[suffix_start:]
    else:
        raise ConfigError(
            f"{AGENTS_MD_FILENAME} has malformed gd-tools "
            f"markers ({start_count} start / {end_count} end); "
            "leaving the file untouched. Fix or remove the "
            f"markers ({MARKER_START} / {MARKER_END}) manually."
        )

    if new_text != text:
        with agents_md.open("w", encoding="utf-8", newline="") as f:
            f.write(new_text)
    return agents_md


def bundled_skill_path() -> Path:
    """Return the path to the bundled ``SKILL.md`` package asset.

    Returns:
        Path inside the installed ``gd_tools.assets`` package data.
    """
    return Path(__file__).parent / "assets" / "agent_skill" / SKILL_FILENAME


def resolve_skill_dir(
    project_root: Path,
    skill_dir: str | Path = DEFAULT_SKILL_DIR,
) -> Path:
    """Resolve ``skill_dir`` and require it to stay inside the root.

    Args:
        project_root: Path to the Godot project root.
        skill_dir: Relative (to the root) or absolute destination
            directory for the skill. Empty values, the project root
            itself, and any path escaping the root (including via
            ``..`` or symlinks) are rejected.

    Returns:
        The resolved absolute skill directory path.

    Raises:
        ConfigError: If ``skill_dir`` is empty or escapes
            ``project_root`` (exit code 2).
    """
    if isinstance(skill_dir, str) and not skill_dir.strip():
        raise ConfigError(
            "--skill-dir must not be empty; pass a directory "
            f"inside the project root (default: {DEFAULT_SKILL_DIR})."
        )
    raw = Path(skill_dir).expanduser()
    if not raw.parts:
        raise ConfigError(
            "--skill-dir must name a directory inside the project "
            f"root (default: {DEFAULT_SKILL_DIR})."
        )

    root = Path(project_root).expanduser().resolve()
    candidate = raw if raw.is_absolute() else root / raw
    resolved = candidate.resolve()
    if resolved == root:
        raise ConfigError(
            "--skill-dir must name a directory inside the project "
            f"root, not the root itself (default: "
            f"{DEFAULT_SKILL_DIR})."
        )
    try:
        resolved.relative_to(root)
    except ValueError:
        raise ConfigError(
            f"--skill-dir '{skill_dir}' escapes the project root "
            f"'{root}'; pass a directory inside the project "
            f"(default: {DEFAULT_SKILL_DIR})."
        ) from None
    return resolved


def install_agent_skill(
    project_root: Path,
    skill_dir: str | Path = DEFAULT_SKILL_DIR,
) -> Path:
    """Deploy the bundled ``SKILL.md`` into ``skill_dir``.

    Idempotent when the deployed file already matches the bundled
    asset. If an existing ``SKILL.md`` differs (user-customized), it
    is copied to ``<skill_dir>/.backups/SKILL.md.bak`` before being
    overwritten, following the per-directory ``.backups/``
    convention in :mod:`gd_tools.init`.

    Args:
        project_root: Path to the Godot project root.
        skill_dir: Destination directory (see
            :func:`resolve_skill_dir`).

    Returns:
        The path to the deployed ``SKILL.md``.

    Raises:
        ConfigError: If ``skill_dir`` escapes the project root, or
            the bundled asset is missing from the installed package.
    """
    source = bundled_skill_path()
    if not source.is_file():
        raise ConfigError(
            f"Bundled gd-tools skill asset not found at {source}; "
            "the installation appears incomplete."
        )

    target_dir = resolve_skill_dir(project_root, skill_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / SKILL_FILENAME

    if target.exists():
        bundled_bytes = source.read_bytes()
        if target.read_bytes() == bundled_bytes:
            return target
        backups_dir = target_dir / SKILL_BACKUPS_DIRNAME
        backups_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target, backups_dir / f"{SKILL_FILENAME}.bak")

    shutil.copy2(source, target)
    return target


def scaffold_agent_onboarding(
    project_root: Path,
    skill_dir: str | Path = DEFAULT_SKILL_DIR,
    snippet: str | None = None,
) -> dict[str, Path]:
    """Deploy both the ``AGENTS.md`` block and the bundled skill.

    The skill directory is validated before anything is written, so
    an invalid ``skill_dir`` leaves the project untouched.

    Args:
        project_root: Path to the Godot project root.
        skill_dir: Destination directory for the skill (see
            :func:`resolve_skill_dir`).
        snippet: Optional replacement ``AGENTS.md`` instructions.

    Returns:
        Mapping with ``agents_md`` and ``skill_path`` keys (matching
        the ``init --json`` payload field names) and their paths.

    Raises:
        ConfigError: If ``skill_dir`` escapes the project root or
            the existing ``AGENTS.md`` markers are malformed.
    """
    resolved_skill_dir = resolve_skill_dir(project_root, skill_dir)
    agents_md = upsert_agents_md(project_root, snippet=snippet)
    skill_path = install_agent_skill(project_root, resolved_skill_dir)
    return {"agents_md": agents_md, "skill_path": skill_path}
