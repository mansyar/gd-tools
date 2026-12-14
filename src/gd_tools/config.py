"""Configuration system for gd-tools.

Provides Pydantic v2 models for typed loading, validation, and
default resolution of ``gd-tools.toml`` configuration files.
See TDD §3.2 for model definitions and PRD §6 for config format.
"""

import json
import sys
from pathlib import Path
from typing import Literal

import tomli_w
import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)
from rich.table import Table

from gd_tools.errors import ConfigError

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib

DEFAULT_EXCLUDES = ["addons", ".godot", ".gd-tools", ".git"]


class GodotConfig(BaseModel):
    """Configuration for the Godot binary.

    Attributes:
        binary: Path to the Godot binary. If None, auto-detection
            is used (Track 4).
    """

    model_config = ConfigDict(extra="forbid")

    binary: str | None = None


class TestConfig(BaseModel):
    """Configuration for test discovery and native execution.

    Attributes:
        test_dirs: Directories containing test files.
        prefix: Test file prefix.
        suffix: Test file suffix.
        runtime: Test execution runtime. Only ``"native"`` is valid;
            the GUT runtime was removed in v0.6.0.
        timeout_seconds: Default per-test timeout for native async tests.
        retries: Number of explicit opt-in retries per native test.
        tags: Optional native suite tag filters.
        parallel: Number of suites to run concurrently (1-32), or
            None for sequential execution.
        durations: Number of slowest tests to report (0 shows all),
            or None to disable durations reporting.
        random_order: Shuffle the suite and test-method execution
            order. Off by default; opt in per project.
        seed: Shuffle seed for random ordering, or None to generate a
            fresh seed on every run.
        strict_orphans: Fail tests that leak orphan nodes instead of
            warning. Off by default; opt in per project.
        snapshot_check: Fail missing snapshots instead of writing them.
            Off by default; CI=true enables it per invocation unless
            --snapshot-update is passed.
    """

    __test__ = False

    model_config = ConfigDict(extra="forbid")

    test_dirs: list[str] = Field(default_factory=lambda: ["test", "tests"])
    prefix: str = "test_"
    suffix: str = ".gd"
    runtime: Literal["native"] = "native"
    timeout_seconds: float = Field(default=5.0, gt=0)
    retries: int = Field(default=0, ge=0)
    tags: list[str] = Field(default_factory=list)
    parallel: int | None = Field(default=None, ge=1, le=32)
    durations: int | None = Field(default=None, ge=0)
    random_order: bool = False
    seed: int | None = Field(default=None, ge=0)
    strict_orphans: bool = False
    snapshot_check: bool = False

    @model_validator(mode="before")
    @classmethod
    def _reject_gut_runtime(cls, data: object) -> object:
        """Reject the removed GUT runtime with migration guidance.

        Args:
            data: The raw configuration mapping being validated.

        Returns:
            The unchanged data when valid.

        Raises:
            ValueError: If ``runtime = "gut"`` is set; the GUT runtime
                was removed in v0.6.0.
        """
        if isinstance(data, dict):
            test_section = data.get("test", data)
            if (
                isinstance(test_section, dict)
                and test_section.get("runtime") == "gut"
            ):
                raise ValueError(
                    'test.runtime = "gut": GUT runtime support was '
                    "removed in v0.6.0. The native runtime is the "
                    "default. Run `gd-tools migrate` or see "
                    "docs/gut-migration.md."
                )
        return data


class LintConfig(BaseModel):
    """Configuration for linting.

    Attributes:
        exclude: List of directories excluded from linting.
        jobs: Optional persistent worker count (at least 1), or None.
            Validated by the config schema; an invocation sets its worker
            count with ``--jobs`` / ``-j``.
        cache: Optional cache toggle. Validated by the config schema; an
            invocation currently disables lint caching with ``--no-cache``.
    """

    model_config = ConfigDict(extra="forbid")

    exclude: list[str] = Field(default_factory=lambda: DEFAULT_EXCLUDES.copy())
    jobs: int | None = Field(default=None, ge=1)
    cache: bool = True


class FormatConfig(BaseModel):
    """Configuration for formatting.

    Attributes:
        exclude: List of directories excluded from formatting.
        max_line_length: Maximum line length for formatted output.
        jobs: Optional persistent worker count (at least 1), or None.
            Validated by the config schema; an invocation sets its worker
            count with ``--jobs`` / ``-j``.
        cache: Optional cache toggle. Validated by the config schema; an
            invocation currently disables format caching with ``--no-cache``.
    """

    model_config = ConfigDict(extra="forbid")

    exclude: list[str] = Field(default_factory=lambda: DEFAULT_EXCLUDES.copy())
    max_line_length: int = 100
    jobs: int | None = Field(default=None, ge=1)
    cache: bool = True


class CoverageConfig(BaseModel):
    """Configuration for code coverage.

    Attributes:
        enabled: Whether coverage is enabled.
        min_percent: Minimum coverage percentage threshold.
        format: Report format (html, lcov, cobertura, text, json,
            github-actions).
        output_dir: Directory for coverage data and reports.
        exclude: Directories excluded from coverage measurement.
        test_dirs: Directories containing test files.
    """

    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    min_percent: int = 0
    format: str = "html"
    output_dir: str = ".gd-tools/coverage"
    exclude: list[str] = Field(default_factory=lambda: DEFAULT_EXCLUDES.copy())
    test_dirs: list[str] = Field(default_factory=lambda: ["test", "tests"])


class GdToolsConfig(BaseModel):
    """Root configuration model for gd-tools.

    Contains all configuration sections and a field validator
    that enforces coverage format and min_percent constraints.

    Attributes:
        godot: Godot binary configuration.
        test: Test discovery configuration.
        lint: Linting configuration.
        format: Formatting configuration.
        coverage: Coverage configuration.
    """

    model_config = ConfigDict(extra="forbid")

    godot: GodotConfig = Field(default_factory=GodotConfig)
    test: TestConfig = Field(default_factory=TestConfig)
    lint: LintConfig = Field(default_factory=LintConfig)
    format: FormatConfig = Field(default_factory=FormatConfig)
    coverage: CoverageConfig = Field(default_factory=CoverageConfig)

    @model_validator(mode="before")
    @classmethod
    def _ignore_schema_key(cls, data: object) -> object:
        """Accept and ignore a top-level ``$schema`` key.

        The standard JSON-Schema editor annotation is allowed in
        ``gd-tools.toml`` so users can point editors at the published
        schema; it carries no runtime meaning. All other unknown keys
        are still rejected by ``extra='forbid'``.
        """
        if isinstance(data, dict):
            data.pop("$schema", None)
        return data

    @field_validator("coverage")
    @classmethod
    def validate_coverage(cls, v: CoverageConfig) -> CoverageConfig:
        """Validate coverage format and min_percent constraints.

        Args:
            v: The coverage configuration to validate.

        Returns:
            The validated coverage configuration.

        Raises:
            ValueError: If format is not in {html, lcov, cobertura,
                text, json, github-actions} or min_percent is
                outside [0, 100].
        """
        valid_formats = (
            "html",
            "lcov",
            "cobertura",
            "text",
            "json",
            "github-actions",
        )
        if v.format not in valid_formats:
            raise ValueError(
                f"Invalid coverage format: {v.format}. "
                f"Valid values: {', '.join(valid_formats)}"
            )
        if not 0 <= v.min_percent <= 100:
            raise ValueError(f"min_percent must be 0-100, got {v.min_percent}")
        return v


# Module-level explicit project root (set by the CLI's global
# ``--project`` option). When set, ``find_project_root`` returns it
# directly instead of walking up from the working directory.
_explicit_project_root: Path | None = None


def set_explicit_project_root(path: Path | None) -> None:
    """Anchor project discovery to an explicit root directory.

    Args:
        path: Directory to treat as the project root, or ``None`` to
            clear the anchor and restore cwd-based discovery.
    """
    global _explicit_project_root
    _explicit_project_root = path.resolve() if path is not None else None


def find_project_root(
    start_path: Path | None = None,
) -> Path:
    """Walk up from start_path to find the nearest project.godot.

    When an explicit project root has been set (via
    :func:`set_explicit_project_root`, wired to the CLI's global
    ``--project`` option), it is returned directly and the walk is
    skipped.

    Args:
        start_path: Directory to start searching from.
            Defaults to the current working directory.

    Returns:
        The directory containing ``project.godot``.

    Raises:
        ConfigError: If ``project.godot`` is not found in any
            parent directory, or if the explicit root does not
            contain ``project.godot``.
    """
    if _explicit_project_root is not None:
        if (_explicit_project_root / "project.godot").is_file():
            return _explicit_project_root
        raise ConfigError(
            "--project directory does not contain project.godot: "
            f"{_explicit_project_root}"
        )
    if start_path is None:
        start_path = Path.cwd()
    current = start_path.resolve()
    while True:
        if (current / "project.godot").is_file():
            return current
        if current == current.parent:
            raise ConfigError(
                "project.godot not found in any parent "
                f"directory starting from {start_path}"
            )
        current = current.parent


def load_config(
    project_root: Path | None = None,
) -> GdToolsConfig:
    """Load gd-tools.toml configuration from the project root.

    If ``project_root`` is None, discovers it via
    :func:`find_project_root`.

    Args:
        project_root: Path to the project root directory.
            If None, the project root is discovered
            automatically.

    Returns:
        A typed ``GdToolsConfig`` object. If
        ``gd-tools.toml`` is missing, returns an object
        with all default values.

    Raises:
        ConfigError: If the TOML file is invalid or contains
            values that fail Pydantic validation.
    """
    if project_root is None:
        project_root = find_project_root()

    config_file = project_root / "gd-tools.toml"
    if not config_file.is_file():
        return GdToolsConfig()

    try:
        with open(config_file, "rb") as f:
            data = tomllib.load(f)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"Invalid TOML in {config_file}: {exc}") from exc

    try:
        return GdToolsConfig(**data)
    except ValidationError as exc:
        raise ConfigError(
            f"Invalid configuration in {config_file}: " f"{exc}"
        ) from exc


def save_config(
    config: GdToolsConfig,
    project_root: Path,
) -> None:
    """Write a GdToolsConfig to gd-tools.toml in the project root.

    Produces valid TOML that round-trips through
    :func:`load_config`.

    Args:
        config: The configuration to serialize.
        project_root: Path to the project root directory.
    """
    config_file = project_root / "gd-tools.toml"
    data = config.model_dump(exclude_none=True)
    with open(config_file, "wb") as f:
        tomli_w.dump(data, f)


def generate_gdlintrc(
    config: GdToolsConfig,
    project_root: Path,
) -> None:
    """Generate a gdlintrc file from the lint exclude list.

    Writes the excludes as a YAML set to ``gdlintrc`` in
    the project root, using the ``!!set`` tag format that
    gdtoolkit expects. Overwrites the file if it already
    exists.

    Args:
        config: The configuration to read excludes from.
        project_root: Path to the project root directory.
    """
    rc_file = project_root / "gdlintrc"
    rc_file.write_text(gdlintrc_content(config), encoding="utf-8")


def gdlintrc_content(config: GdToolsConfig) -> str:
    """Return the expected gdlintrc file content for a config.

    Args:
        config: The configuration to read excludes from.

    Returns:
        YAML string with the ``excluded_directories`` set.
    """
    data = {"excluded_directories": set(config.lint.exclude)}
    return yaml.dump(data, default_flow_style=False, sort_keys=True)


def generate_gdformatrc(
    config: GdToolsConfig,
    project_root: Path,
) -> None:
    """Generate a gdformatrc file from the format configuration.

    Writes bare-``gdformat``-compatible YAML to ``gdformatrc`` in
    the project root. Overwrites the file if it already exists.

    Args:
        config: The configuration to read excludes from.
        project_root: Path to the project root directory.
    """
    rc_file = project_root / "gdformatrc"
    rc_file.write_text(gdformatrc_content(config), encoding="utf-8")


def gdformatrc_content(config: GdToolsConfig) -> str:
    """Return the expected gdformatrc file content for a config.

    Bare ``gdformat`` loads ``gdformatrc`` as YAML, so the content is
    a YAML mapping with ``excluded_directories`` (a ``!!set``, matching
    the ``gdlintrc`` format) and ``line_length`` taken from
    ``config.format.max_line_length``. Other gdtoolkit options
    (``use_spaces``, ``safety_checks``) have no gd-tools counterpart
    and are omitted.

    Args:
        config: The configuration to read excludes from.

    Returns:
        YAML string with the ``excluded_directories`` set and
        ``line_length``, newline-terminated.
    """
    data = {
        "excluded_directories": set(config.format.exclude),
        "line_length": config.format.max_line_length,
    }
    return yaml.dump(data, default_flow_style=False, sort_keys=True)


# --- Path Validation ---


def validate_paths(
    config: GdToolsConfig,
    project_root: Path,
) -> list[str]:
    """Validate filesystem paths referenced in a configuration.

    Checks the following paths and returns a warning for each that
    does not exist:

    - ``test.test_dirs``: each directory must exist.
    - ``godot.binary``: if set (not None), the file must exist.
    - ``coverage.output_dir``: the parent directory must exist.
    - ``lint.exclude`` / ``format.exclude`` / ``coverage.exclude``:
      each directory must exist.

    All checks are non-fatal; the returned warnings are advisory.

    Args:
        config: The configuration to validate.
        project_root: The project root directory paths are
            resolved relative to.

    Returns:
        A list of warning message strings. Empty if all paths
        are valid.
    """
    warnings: list[str] = []

    for test_dir in config.test.test_dirs:
        full_path = project_root / test_dir
        if not full_path.is_dir():
            warnings.append(
                f"test.test_dirs: directory '{test_dir}' does not exist"
            )

    if config.godot.binary is not None:
        binary_path = Path(config.godot.binary)
        if not binary_path.is_absolute():
            binary_path = project_root / binary_path
        if not binary_path.is_file():
            warnings.append(
                f"godot.binary: file '{config.godot.binary}' does not exist"
            )

    output_path = Path(config.coverage.output_dir)
    if not output_path.is_absolute():
        output_path = project_root / output_path
    if not output_path.parent.is_dir():
        warnings.append(
            f"coverage.output_dir: parent directory of "
            f"'{config.coverage.output_dir}' does not exist"
        )

    for exclude_dir in config.lint.exclude:
        full_path = project_root / exclude_dir
        if not full_path.is_dir():
            warnings.append(
                f"lint.exclude: directory '{exclude_dir}' does not exist"
            )

    for exclude_dir in config.format.exclude:
        full_path = project_root / exclude_dir
        if not full_path.is_dir():
            warnings.append(
                f"format.exclude: directory '{exclude_dir}' does not exist"
            )

    for exclude_dir in config.coverage.exclude:
        full_path = project_root / exclude_dir
        if not full_path.is_dir():
            warnings.append(
                f"coverage.exclude: directory '{exclude_dir}' "
                f"does not exist"
            )

    return warnings


# --- Config Formatting Helpers ---


def format_config_table(config: GdToolsConfig) -> Table:
    """Build a Rich table displaying the resolved configuration.

    The table has three columns — Section, Key, Value — and one row
    per setting across all five sections (godot, test, lint, format,
    coverage).

    Args:
        config: The resolved configuration to display.

    Returns:
        A Rich ``Table`` ready to be printed by a ``Console``.
    """
    table = Table(title="gd-tools Configuration")
    table.add_column("Section", style="cyan")
    table.add_column("Key", style="white")
    table.add_column("Value", style="green")

    data = config.model_dump()
    for section in ("godot", "test", "lint", "format", "coverage"):
        for key, value in data[section].items():
            table.add_row(section, key, str(value))

    return table


def format_config_toml(config: GdToolsConfig) -> str:
    """Serialize the configuration to a TOML string.

    Keys with ``None`` values are omitted because TOML has no null
    type.

    Args:
        config: The resolved configuration to serialize.

    Returns:
        A TOML string representing the configuration.
    """
    data = config.model_dump()

    def _strip_none(obj):
        if isinstance(obj, dict):
            return {k: _strip_none(v) for k, v in obj.items() if v is not None}
        return obj

    return tomli_w.dumps(_strip_none(data))


def format_config_json(config: GdToolsConfig) -> str:
    """Serialize the configuration to a JSON string.

    Args:
        config: The resolved configuration to serialize.

    Returns:
        A JSON string representing the configuration.
    """
    return json.dumps(config.model_dump(), indent=2)
