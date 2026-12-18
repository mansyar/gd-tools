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

import click

from .errors import ConfigError
from .json_envelope import capture_warning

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


def _resolved_project_root(project_root: Path) -> Path:
    """Return the canonical (symlink-resolved) project root."""
    return Path(project_root).expanduser().resolve()


def _require_resolved_inside(
    path: Path, root: Path, *, description: str
) -> Path:
    """Resolve ``path`` and require it to stay inside ``root``.

    This catches final-component symlinks (e.g. ``AGENTS.md`` linking
    outside the project) that a purely lexical containment check on
    the parent directory would miss. Symlinks resolving inside the
    root are allowed.
    """
    resolved = Path(path).expanduser().resolve()
    try:
        resolved.relative_to(root)
    except ValueError:
        raise ConfigError(
            f"{description} '{path}' resolves to '{resolved}', "
            f"which is outside the project root '{root}'; "
            "refusing to follow it."
        ) from None
    return resolved


def _require_skill_target_inside(target: Path, target_dir: Path) -> Path:
    """Require the resolved ``SKILL.md`` target inside ``target_dir``."""
    resolved_dir = Path(target_dir).expanduser().resolve()
    resolved = Path(target).expanduser().resolve()
    try:
        resolved.relative_to(resolved_dir)
    except ValueError:
        raise ConfigError(
            f"{SKILL_FILENAME} target '{target}' resolves to "
            f"'{resolved}', which is outside the skill directory "
            f"'{resolved_dir}'; refusing to follow it."
        ) from None
    return resolved


def _require_backups_inside(backups_dir: Path, root: Path) -> Path:
    """Require the resolved ``.backups`` dir inside the project root."""
    resolved = Path(backups_dir).expanduser().resolve()
    try:
        resolved.relative_to(root)
    except ValueError:
        raise ConfigError(
            "SKILL.md backups directory "
            f"'{backups_dir}' resolves to '{resolved}', which is "
            f"outside the project root '{root}'; refusing to "
            "follow it."
        ) from None
    return resolved


def _require_backup_path_inside(backup_path: Path, backups_dir: Path) -> Path:
    """Require the resolved backup file inside the backups dir."""
    resolved_dir = Path(backups_dir).expanduser().resolve()
    resolved = Path(backup_path).expanduser().resolve()
    try:
        resolved.relative_to(resolved_dir)
    except ValueError:
        raise ConfigError(
            f"SKILL.md backup target '{backup_path}' resolves to "
            f"'{resolved}', which is outside the backups "
            f"directory '{resolved_dir}'; refusing to follow it."
        ) from None
    return resolved


def _warn_skill_backed_up(backup_path: Path) -> None:
    """Warn that a customized ``SKILL.md`` was backed up.

    Mirrors the addon installers in :mod:`gd_tools.init`: a human
    warning on stderr naming ``SKILL.md`` and its ``.bak`` path,
    captured into the ``--json`` envelope warnings so stdout stays
    envelope-only.
    """
    message = (
        f"Warning: {SKILL_FILENAME} was modified. "
        f"Backed up to {backup_path} before overwriting."
    )
    capture_warning(message)
    click.echo(message, err=True)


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
            (unclosed, reversed, or duplicated), if ``AGENTS.md``
            resolves (via symlink) outside the project root, or on
            I/O / UTF-8 decode errors. The file is left untouched
            in every such case.
    """
    agents_md = Path(project_root) / AGENTS_MD_FILENAME
    root = _resolved_project_root(project_root)
    _require_resolved_inside(agents_md, root, description=AGENTS_MD_FILENAME)
    if not agents_md.exists():
        try:
            agents_md.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ConfigError(
                f"Could not create directory '{agents_md.parent}' "
                f"for {AGENTS_MD_FILENAME}: {exc}"
            ) from exc
        block = render_managed_block(snippet)
        new_text = block + "\n"
        try:
            with agents_md.open("w", encoding="utf-8", newline="") as f:
                f.write(new_text)
        except (OSError, UnicodeDecodeError) as exc:
            raise ConfigError(f"Could not write '{agents_md}': {exc}") from exc
        return agents_md

    try:
        with agents_md.open("r", encoding="utf-8", newline="") as f:
            text = f.read()
    except UnicodeDecodeError as exc:
        raise ConfigError(
            f"'{agents_md}' is not valid UTF-8; "
            f"leaving the file untouched. {exc}"
        ) from exc
    except OSError as exc:
        raise ConfigError(f"Could not read '{agents_md}': {exc}") from exc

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
        try:
            with agents_md.open("w", encoding="utf-8", newline="") as f:
                f.write(new_text)
        except (OSError, UnicodeDecodeError) as exc:
            raise ConfigError(f"Could not write '{agents_md}': {exc}") from exc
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


def _bundled_skill_or_raise() -> Path:
    """Return the bundled skill asset, requiring it to exist."""
    source = bundled_skill_path()
    if not source.is_file():
        raise ConfigError(
            f"Bundled gd-tools skill asset not found at {source}; "
            "the installation appears incomplete."
        )
    return source


def _skill_needs_backup(source: Path, target: Path) -> bool:
    """Return True when the existing ``SKILL.md`` differs (customized)."""
    try:
        bundled_bytes = source.read_bytes()
    except OSError as exc:
        raise ConfigError(
            f"Could not read bundled skill asset '{source}': {exc}"
        ) from exc
    try:
        existing_bytes = target.read_bytes()
    except OSError as exc:
        raise ConfigError(
            f"Could not read existing skill file '{target}': {exc}"
        ) from exc
    return existing_bytes != bundled_bytes


def _check_skill_dir_creatable(target_dir: Path, skill_dir) -> None:
    """Require ``target_dir`` creatable / an existing directory.

    Rejects when ``target_dir`` (or its nearest existing ancestor)
    exists but is not a directory, e.g. ``--skill-dir`` naming an
    existing file. Runs in preflight so the failure aborts before
    any write.
    """
    if target_dir.is_symlink() or target_dir.exists():
        if not target_dir.is_dir():
            raise ConfigError(
                f"--skill-dir '{skill_dir}' resolves to "
                f"'{target_dir}', which exists but is not a "
                "directory; choose a different skill directory "
                "inside the project."
            )
        return
    ancestor = target_dir
    while not ancestor.exists() and not ancestor.is_symlink():
        parent = ancestor.parent
        if parent == ancestor:
            break
        ancestor = parent
    if not ancestor.is_dir():
        raise ConfigError(
            f"Could not create skill directory '{target_dir}' "
            f"for --skill-dir '{skill_dir}': ancestor "
            f"'{ancestor}' is not a directory; remove or rename "
            "it and re-run init."
        )


def _preflight_skill_install(
    project_root: Path, skill_dir: str | Path
) -> tuple[Path, Path]:
    """Validate everything needed for the skill install up front.

    Checks the bundled asset exists, the target directory is
    creatable (or already a directory), a final-component
    ``SKILL.md`` symlink stays inside the resolved target dir, and
    — when a customized file will be backed up — the ``.backups``
    dir and backup file resolve inside the project. Raises
    ``ConfigError`` before anything is written.

    Returns:
        ``(bundled_source, resolved_target_dir)``.
    """
    source = _bundled_skill_or_raise()
    target_dir = resolve_skill_dir(project_root, skill_dir)
    _check_skill_dir_creatable(target_dir, skill_dir)
    target = target_dir / SKILL_FILENAME
    if target.is_symlink() or target.exists():
        _require_skill_target_inside(target, target_dir)
    if target.exists() and _skill_needs_backup(source, target):
        root = _resolved_project_root(project_root)
        backups_dir = target_dir / SKILL_BACKUPS_DIRNAME
        _require_backups_inside(backups_dir, root)
        backup_path = backups_dir / f"{SKILL_FILENAME}.bak"
        _require_backup_path_inside(backup_path, backups_dir)
    return source, target_dir


def install_agent_skill(
    project_root: Path,
    skill_dir: str | Path = DEFAULT_SKILL_DIR,
) -> Path:
    """Deploy the bundled ``SKILL.md`` into ``skill_dir``.

    Idempotent when the deployed file already matches the bundled
    asset. If an existing ``SKILL.md`` differs (user-customized), it
    is copied to ``<skill_dir>/.backups/SKILL.md.bak`` before being
    overwritten, following the per-directory ``.backups/``
    convention in :mod:`gd_tools.init`. Backing up a customized
    file emits a warning (stderr in human mode, captured into the
    ``--json`` envelope warnings) naming ``SKILL.md`` and its
    ``.bak`` path.

    Args:
        project_root: Path to the Godot project root.
        skill_dir: Destination directory (see
            :func:`resolve_skill_dir`).

    Returns:
        The path to the deployed ``SKILL.md``.

    Raises:
        ConfigError: If ``skill_dir`` escapes the project root, the
            bundled asset is missing from the installed package, a
            final-component symlink (``SKILL.md``, ``.backups``, or
            the backup file) resolves outside the project / skill
            directory, or on I/O errors while reading, creating
            directories, backing up, or copying.
    """
    source, target_dir = _preflight_skill_install(project_root, skill_dir)
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ConfigError(
            f"Could not create skill directory '{target_dir}': {exc}"
        ) from exc
    target = target_dir / SKILL_FILENAME
    if target.is_symlink() or target.exists():
        _require_skill_target_inside(target, target_dir)

    if target.exists():
        if not _skill_needs_backup(source, target):
            return target
        root = _resolved_project_root(project_root)
        backups_dir = target_dir / SKILL_BACKUPS_DIRNAME
        _require_backups_inside(backups_dir, root)
        backup_path = backups_dir / f"{SKILL_FILENAME}.bak"
        _require_backup_path_inside(backup_path, backups_dir)
        try:
            backups_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, backup_path)
        except OSError as exc:
            raise ConfigError(
                f"Could not back up existing skill file "
                f"'{target}' to '{backup_path}': {exc}"
            ) from exc
        _warn_skill_backed_up(backup_path)

    try:
        shutil.copy2(source, target)
    except OSError as exc:
        raise ConfigError(
            f"Could not install bundled skill from '{source}' "
            f"to '{target}': {exc}"
        ) from exc
    return target


def scaffold_agent_onboarding(
    project_root: Path,
    skill_dir: str | Path = DEFAULT_SKILL_DIR,
    snippet: str | None = None,
) -> dict[str, Path]:
    """Deploy both the ``AGENTS.md`` block and the bundled skill.

    Everything is preflighted before anything is written — bundled
    asset, skill-directory creatability, and final-component
    symlink containment for ``AGENTS.md``, ``SKILL.md``, and the
    backup path — so a preflight failure (e.g. ``--skill-dir``
    naming an existing file) leaves the project untouched.

    Args:
        project_root: Path to the Godot project root.
        skill_dir: Destination directory for the skill (see
            :func:`resolve_skill_dir`).
        snippet: Optional replacement ``AGENTS.md`` instructions.

    Returns:
        Mapping with ``agents_md`` and ``skill_path`` keys (matching
        the ``init --json`` payload field names) and their paths.

    Raises:
        ConfigError: If ``skill_dir`` escapes the project root, the
            existing ``AGENTS.md`` markers are malformed, any
            final-component symlink escapes the project, or on
            I/O / UTF-8 decode errors.
    """
    root = _resolved_project_root(project_root)
    _require_resolved_inside(
        Path(project_root) / AGENTS_MD_FILENAME,
        root,
        description=AGENTS_MD_FILENAME,
    )
    _source, resolved_skill_dir = _preflight_skill_install(
        project_root, skill_dir
    )
    agents_path = upsert_agents_md(project_root, snippet=snippet)
    skill_path = install_agent_skill(project_root, resolved_skill_dir)
    return {"agents_md": agents_path, "skill_path": skill_path}
