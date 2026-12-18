"""Inspect and update the managed gd-tools addons.

The addons managed here (``gd-tools-coverage``, ``gd-tools-test``, and
``gd-tools-editor``) are deployed into a Godot project by the installers
in :mod:`gd_tools.init`.  This module only *inspects* their deployed
``_version.txt`` stamps and *dispatches* to those installers; it never
copies addon files itself, so the installers' per-addon ``.backups/``
behavior for user-modified files is preserved.

Status semantics:

- ``missing`` — one or more managed files are absent.
- ``unparseable`` — files are present but the version stamp is absent
  or cannot be parsed as a version.
- ``outdated`` — deployed version is older than the CLI version.
- ``current`` — deployed version equals the CLI version.
- ``newer`` — deployed version is newer than the CLI version.  This is
  treated as compatible: addons are never downgraded.
"""

from dataclasses import dataclass
from pathlib import Path

from packaging.version import InvalidVersion
from packaging.version import parse as parse_version

from . import __version__
from .init import (
    COVERAGE_ADDON_FILES,
    EDITOR_PLUGIN_FILES,
    NATIVE_TEST_ADDON_FILES,
    # Resolved via globals() in update_addons() by installer_name,
    # so patching these module attributes swaps the installer used.
    install_coverage_addon,  # noqa: F401
    install_editor_plugin,  # noqa: F401
    install_native_test_addon,  # noqa: F401
)

#: Version stamp file the ``init`` installers write into each addon.
VERSION_FILENAME = "_version.txt"

STATUS_CURRENT = "current"
STATUS_MISSING = "missing"
STATUS_OUTDATED = "outdated"
STATUS_UNPARSEABLE = "unparseable"
STATUS_NEWER = "newer"

#: Statuses that ``update`` remediates by reinstalling the addon.
NEEDS_UPDATE_STATUSES = frozenset(
    {STATUS_MISSING, STATUS_OUTDATED, STATUS_UNPARSEABLE}
)


@dataclass(frozen=True)
class AddonSpec:
    """Static description of one managed addon.

    Attributes:
        name: Addon directory name under ``addons/``.
        label: Short human-readable label.
        files: Managed files the installer deploys.
        installer_name: Name of the ``init`` installer function.  The
            callable is resolved through this module's globals at call
            time so tests can patch ``gd_tools.addons_manager`` names.
    """

    name: str
    label: str
    files: tuple[str, ...]
    installer_name: str


#: The addons ``gd-tools addons`` manages, in display order.
MANAGED_ADDONS: tuple[AddonSpec, ...] = (
    AddonSpec(
        name="gd-tools-coverage",
        label="Coverage",
        files=tuple(COVERAGE_ADDON_FILES),
        installer_name="install_coverage_addon",
    ),
    AddonSpec(
        name="gd-tools-test",
        label="Native test",
        files=tuple(NATIVE_TEST_ADDON_FILES),
        installer_name="install_native_test_addon",
    ),
    AddonSpec(
        name="gd-tools-editor",
        label="Editor",
        files=tuple(EDITOR_PLUGIN_FILES),
        installer_name="install_editor_plugin",
    ),
)


@dataclass
class AddonStatus:
    """Inspection result for one managed addon.

    Attributes:
        name: Addon directory name under ``addons/``.
        label: Short human-readable label.
        status: One of ``current``, ``missing``, ``outdated``,
            ``unparseable``, or ``newer``.
        deployed_version: Version stamp read from the project, or
            ``None`` when no stamp could be read.
        cli_version: Installed gd-tools CLI version compared against.
        needs_update: True when ``addons update`` would reinstall.
        detail: Human-readable explanation of the status.
    """

    name: str
    label: str
    status: str
    deployed_version: str | None
    cli_version: str
    needs_update: bool
    detail: str = ""

    @property
    def directory(self) -> str:
        """Return the addon path relative to the project root."""
        return f"addons/{self.name}"

    def to_dict(self) -> dict:
        """Return a JSON-serializable mapping of this status.

        Returns:
            Mapping with name, label, status, deployed and CLI
            versions, needs-update flag, directory, and detail.
        """
        return {
            "name": self.name,
            "label": self.label,
            "status": self.status,
            "deployed_version": self.deployed_version,
            "cli_version": self.cli_version,
            "needs_update": self.needs_update,
            "directory": self.directory,
            "detail": self.detail,
        }


@dataclass
class AddonUpdateResult:
    """Outcome of an :func:`update_addons` call.

    Attributes:
        dry_run: True when no installers ran.
        planned: Addon names that needed (or would need) an update.
        updated: Addon names actually reinstalled.
        skipped: Addon names already current or newer.
        statuses_before: Statuses inspected before any update.
        statuses_after: Statuses after the update (equal to
            ``statuses_before`` for a dry run).
    """

    dry_run: bool
    planned: list[str]
    updated: list[str]
    skipped: list[str]
    statuses_before: list[AddonStatus]
    statuses_after: list[AddonStatus]


def _read_version_stamp(version_file: Path) -> str | None:
    """Read and strip a ``_version.txt`` stamp, or ``None``.

    Args:
        version_file: Path to the stamp file.

    Returns:
        The stripped stamp text, or ``None`` when the file is missing
        or unreadable.
    """
    try:
        return version_file.read_text(encoding="utf-8").strip()
    except OSError:
        return None


def _classify_version(deployed: str, cli_version: str) -> tuple[str, str]:
    """Classify a deployed version string against the CLI version.

    Args:
        deployed: Raw version stamp text.
        cli_version: Installed CLI version string.

    Returns:
        ``(status, detail)`` where status is ``current``,
        ``outdated``, ``unparseable``, or ``newer``.
    """
    try:
        deployed_parsed = parse_version(deployed)
        cli_parsed = parse_version(cli_version)
    except (InvalidVersion, TypeError, ValueError):
        return (
            STATUS_UNPARSEABLE,
            f"Unparseable deployed version: {deployed!r}",
        )
    if deployed_parsed < cli_parsed:
        return (
            STATUS_OUTDATED,
            f"Outdated (v{deployed} deployed, " f"v{cli_version} available)",
        )
    if deployed_parsed > cli_parsed:
        return (
            STATUS_NEWER,
            f"Newer than CLI (v{deployed} deployed, "
            f"v{cli_version} installed); compatible, "
            "will not downgrade",
        )
    return STATUS_CURRENT, f"Installed (v{deployed})"


def _inspect_one(
    spec: AddonSpec, project_root: Path, cli_version: str
) -> AddonStatus:
    """Inspect a single managed addon under ``project_root``.

    Args:
        spec: The addon to inspect.
        project_root: Path to the Godot project root.
        cli_version: Installed CLI version string.

    Returns:
        The addon's :class:`AddonStatus`.
    """
    addon_dir = project_root / "addons" / spec.name
    version_file = addon_dir / VERSION_FILENAME
    deployed = _read_version_stamp(version_file)

    # A parseable stamp newer than the CLI wins over the legacy
    # missing-file checks below: a future CLI may have renamed or
    # dropped a file this CLI still lists, and that must not cause a
    # downgrade of a newer-than-CLI addon.
    if deployed:
        try:
            is_newer = parse_version(deployed) > parse_version(cli_version)
        except (InvalidVersion, TypeError, ValueError):
            is_newer = False
        if is_newer:
            status, detail = _classify_version(deployed, cli_version)
            return AddonStatus(
                name=spec.name,
                label=spec.label,
                status=status,
                deployed_version=deployed,
                cli_version=cli_version,
                needs_update=False,
                detail=detail,
            )

    missing_files = [
        name for name in spec.files if not (addon_dir / name).is_file()
    ]
    if missing_files:
        return AddonStatus(
            name=spec.name,
            label=spec.label,
            status=STATUS_MISSING,
            deployed_version=deployed or None,
            cli_version=cli_version,
            needs_update=True,
            detail=("Missing addon files: " + ", ".join(missing_files)),
        )
    if deployed is None:
        return AddonStatus(
            name=spec.name,
            label=spec.label,
            status=STATUS_UNPARSEABLE,
            deployed_version=None,
            cli_version=cli_version,
            needs_update=True,
            detail="Version file missing",
        )
    status, detail = _classify_version(deployed, cli_version)
    return AddonStatus(
        name=spec.name,
        label=spec.label,
        status=status,
        deployed_version=deployed,
        cli_version=cli_version,
        needs_update=status in NEEDS_UPDATE_STATUSES,
        detail=detail,
    )


def get_addons_status(
    project_root: Path, cli_version: str | None = None
) -> list[AddonStatus]:
    """Inspect every managed addon under ``project_root``.

    Args:
        project_root: Path to the Godot project root.
        cli_version: CLI version to compare against; defaults to the
            installed package version.

    Returns:
        One :class:`AddonStatus` per managed addon, in display order.
    """
    version = __version__ if cli_version is None else cli_version
    return [
        _inspect_one(spec, project_root, version) for spec in MANAGED_ADDONS
    ]


def update_addons(
    project_root: Path,
    *,
    dry_run: bool = False,
    cli_version: str | None = None,
) -> AddonUpdateResult:
    """Install missing or outdated managed addons.

    Only addons whose status needs an update are reinstalled, via the
    matching ``init`` installer (which preserves user-modified files
    under the addon's ``.backups/`` directory).  Addons already current
    or newer than the CLI are skipped, so running this twice installs
    nothing the second time.

    Args:
        project_root: Path to the Godot project root.
        dry_run: When True, report what would be updated without
            writing anything.
        cli_version: CLI version to compare against; defaults to the
            installed package version.

    Returns:
        An :class:`AddonUpdateResult` describing planned, updated,
        and skipped addons plus before/after statuses.

    Raises:
        OSError: If an installer fails while writing files.
    """
    before = get_addons_status(project_root, cli_version)
    planned = [s.name for s in before if s.needs_update]
    skipped = [s.name for s in before if not s.needs_update]
    if dry_run:
        return AddonUpdateResult(
            dry_run=True,
            planned=planned,
            updated=[],
            skipped=skipped,
            statuses_before=before,
            statuses_after=before,
        )

    specs = {spec.name: spec for spec in MANAGED_ADDONS}
    updated: list[str] = []
    for status in before:
        if not status.needs_update:
            continue
        installer = globals()[specs[status.name].installer_name]
        installer(project_root)
        updated.append(status.name)
    after = get_addons_status(project_root, cli_version)
    return AddonUpdateResult(
        dry_run=False,
        planned=planned,
        updated=updated,
        skipped=skipped,
        statuses_before=before,
        statuses_after=after,
    )
