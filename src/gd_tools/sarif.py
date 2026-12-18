"""Shared SARIF 2.1.0 formatter for gd-tools reports.

Builds the ``$schema`` / ``version`` / ``runs`` document consumed by
GitHub Code Scanning and other SARIF uploaders. The builder is
tool-agnostic: callers pass generic results (see :class:`SarifResult`)
and optional rule metadata, so both ``lint --report-format sarif`` and
the later unified ``check`` command can reuse it.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from gd_tools import __version__

SARIF_SCHEMA_URI = "https://json.schemastore.org/sarif-2.1.0.json"
"""Schema URI emitted as the top-level ``$schema`` property."""

SARIF_VERSION = "2.1.0"
"""SARIF specification version emitted as the top-level ``version``."""

DEFAULT_TOOL_NAME = "gd-tools"

# Higher wins when merging severities into a rule's default level.
_SEVERITY_RANK = {"none": 0, "note": 1, "warning": 2, "error": 3}
_SEVERITY_ALIASES = {
    "error": "error",
    "warning": "warning",
    "warn": "warning",
    "note": "note",
    "info": "note",
    "informational": "note",
    "none": "none",
}

_RULE_ID_KEYS = ("rule_id", "ruleId", "rule", "id")
_MESSAGE_KEYS = ("message", "text")
_LEVEL_KEYS = ("level", "severity")
_URI_KEYS = ("uri", "file", "path", "artifact_uri")
_LINE_KEYS = ("line", "start_line", "startLine")
_COLUMN_KEYS = ("column", "start_column", "startColumn")


@dataclass(frozen=True)
class SarifRule:
    """Metadata for one SARIF reporting descriptor (a rule).

    Attributes:
        id: Stable rule identifier referenced by results.
        name: Optional display name; defaults to ``id`` when emitted.
        short_description: Optional one-line summary of the rule.
        full_description: Optional detailed description of the rule.
        level: Optional default SARIF level (``error``, ``warning``,
            ``note``, or ``none``); gd-style severities are mapped.
        help_uri: Optional URI pointing at rule documentation.
    """

    id: str
    name: str | None = None
    short_description: str | None = None
    full_description: str | None = None
    level: str | None = None
    help_uri: str | None = None


@dataclass(frozen=True)
class SarifResult:
    """One generic SARIF result, before serialization.

    Attributes:
        rule_id: Identifier of the rule that produced the result.
        message: Human-readable description of the finding.
        level: SARIF level or gd-style severity (``error``,
            ``warning``, ``warn``, ``note``, ``info``); unknown values
            map to ``warning``.
        uri: Artifact path; ``res://`` is stripped and separators are
            normalized to POSIX form when emitted.
        line: 1-based line number, or ``None`` when unknown.
        column: 1-based column number, or ``None`` when unknown.
    """

    rule_id: str = ""
    message: str = ""
    level: str = "warning"
    uri: str = ""
    line: int | None = None
    column: int | None = None


def severity_to_sarif_level(severity: object) -> str:
    """Map a gd-style severity onto the SARIF level enum.

    Args:
        severity: Severity such as ``"error"``, ``"warning"``,
            ``"warn"``, ``"note"``, or ``"info"`` (case-insensitive).

    Returns:
        One of ``"error"``, ``"warning"``, ``"note"``, or ``"none"``.
        Unknown values fall back to ``"warning"`` so a finding is
        never silently dropped from code-scanning results.
    """
    key = str(severity).strip().lower()
    return _SEVERITY_ALIASES.get(key, "warning")


def normalize_sarif_uri(path: object) -> str:
    """Normalize an artifact path into a relative POSIX SARIF URI.

    Backslashes become forward slashes, a leading ``res://`` prefix
    (with either separator) is stripped, and a leading ``./`` is
    removed, so ``res://src\\player.gd`` becomes ``src/player.gd``.

    Args:
        path: The path to normalize.

    Returns:
        The normalized URI (empty when ``path`` is empty).
    """
    uri = str(path).replace("\\", "/")
    if uri.lower().startswith("res://"):
        uri = uri[len("res://") :]
    while uri.startswith("./"):
        uri = uri[2:]
    return uri


normalize_uri = normalize_sarif_uri
"""Alias for :func:`normalize_sarif_uri`."""


def _pick(source: object, keys: tuple[str, ...]) -> object:
    """Return the first present value among ``keys`` on a mapping/object."""
    for key in keys:
        if isinstance(source, Mapping):
            if key in source:
                return source[key]
        elif hasattr(source, key):
            return getattr(source, key)
    return None


def _as_int(value: object) -> int | None:
    """Coerce ``value`` to ``int`` when numeric, else ``None``."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value)
    return None


def _coerce_result(item: object) -> SarifResult:
    """Normalize a mapping/object/dataclass result to ``SarifResult``."""
    if isinstance(item, SarifResult):
        return item
    if isinstance(item, Mapping) or (
        hasattr(item, "message") and hasattr(item, "rule")
    ):
        rule_id = _pick(item, _RULE_ID_KEYS)
        message = _pick(item, _MESSAGE_KEYS)
        level = _pick(item, _LEVEL_KEYS)
        uri = _pick(item, _URI_KEYS)
        return SarifResult(
            rule_id="" if rule_id is None else str(rule_id),
            message="" if message is None else str(message),
            level="warning" if level is None else str(level),
            uri="" if uri is None else str(uri),
            line=_as_int(_pick(item, _LINE_KEYS)),
            column=_as_int(_pick(item, _COLUMN_KEYS)),
        )
    raise TypeError(
        "SARIF results must be SarifResult, mappings, or objects with "
        f"rule/message attributes, not {type(item).__name__!r}"
    )


def _description_text(value: object) -> str | None:
    """Extract text from a SARIF description (string or ``{"text": ...}``)."""
    if isinstance(value, Mapping):
        text = value.get("text")
        return None if text is None else str(text)
    return None if value is None else str(value)


def _coerce_rule(item: object) -> SarifRule:
    """Normalize a mapping/object/dataclass rule to ``SarifRule``."""
    if isinstance(item, SarifRule):
        return item
    if isinstance(item, Mapping) or hasattr(item, "id"):
        rule_id = _pick(item, ("id", "rule_id", "ruleId"))
        if rule_id is None:
            raise TypeError("SARIF rules require an 'id'")
        name = _pick(item, ("name",))
        short = _pick(
            item, ("short_description", "shortDescription", "description")
        )
        full = _pick(item, ("full_description", "fullDescription"))
        level = _pick(item, ("level", "default_level", "defaultLevel"))
        if level is None:
            config = _pick(item, ("defaultConfiguration",))
            if isinstance(config, Mapping):
                level = config.get("level")
        help_uri = _pick(item, ("help_uri", "helpUri"))
        return SarifRule(
            id=str(rule_id),
            name=None if name is None else str(name),
            short_description=_description_text(short),
            full_description=_description_text(full),
            level=None if level is None else str(level),
            help_uri=None if help_uri is None else str(help_uri),
        )
    raise TypeError(
        "SARIF rules must be SarifRule, mappings, or objects with an "
        f"'id' attribute, not {type(item).__name__!r}"
    )


def _rule_descriptor(rule: SarifRule) -> dict[str, object]:
    """Serialize one rule as a SARIF reporting descriptor."""
    descriptor: dict[str, object] = {
        "id": rule.id,
        "name": rule.name or rule.id,
        "shortDescription": {"text": rule.short_description or rule.id},
    }
    if rule.full_description:
        descriptor["fullDescription"] = {"text": rule.full_description}
    if rule.help_uri:
        descriptor["helpUri"] = rule.help_uri
    if rule.level:
        descriptor["defaultConfiguration"] = {
            "level": severity_to_sarif_level(rule.level)
        }
    return descriptor


def _result_descriptor(result: SarifResult) -> dict[str, object]:
    """Serialize one result as a SARIF ``result`` object."""
    descriptor: dict[str, object] = {
        "level": severity_to_sarif_level(result.level),
        "message": {"text": result.message},
    }
    if result.rule_id:
        descriptor["ruleId"] = result.rule_id
    uri = normalize_sarif_uri(result.uri)
    if uri:
        physical: dict[str, object] = {"artifactLocation": {"uri": uri}}
        region: dict[str, object] = {}
        if result.line is not None and result.line >= 1:
            region["startLine"] = result.line
        if result.column is not None and result.column >= 1:
            region["startColumn"] = result.column
        if region:
            physical["region"] = region
        descriptor["locations"] = [{"physicalLocation": physical}]
    return descriptor


def format_sarif_report(
    results: Iterable[object] | None = None,
    *,
    rules: Iterable[object] | None = None,
    tool_name: str = DEFAULT_TOOL_NAME,
    tool_version: str | None = None,
) -> dict[str, object]:
    """Build a SARIF 2.1.0 report dict for ``results``.

    The returned mapping is JSON-serializable and contains ``$schema``,
    ``version: "2.1.0"``, and a single run whose ``tool.driver`` carries
    the tool name, version, and rule metadata and whose ``results``
    list holds one entry per finding (``[]`` when there are none).

    Rules supplied by the caller are preserved verbatim (after
    normalization); any ``ruleId`` referenced by a result without
    supplied metadata gets a derived descriptor whose default level is
    the most severe level seen for that rule.

    Args:
        results: Findings as :class:`SarifResult` instances, mappings
            with ``rule_id``/``ruleId``/``rule``, ``message``,
            ``level``/``severity``, ``uri``/``file``, ``line``, and
            ``column`` keys, or objects exposing those attributes
            (such as lint issues).
        rules: Optional rule metadata as :class:`SarifRule` instances
            or mappings (gd-style keys or already-SARIF-shaped dicts).
        tool_name: ``tool.driver.name`` value.
        tool_version: ``tool.driver`` version; defaults to the
            installed gd-tools version.

    Returns:
        The SARIF report as a plain ``dict``.

    Raises:
        TypeError: If a result or rule has an unsupported shape.
    """
    coerced = [_coerce_result(item) for item in (results or [])]

    descriptors: list[dict[str, object]] = []
    known: dict[str, SarifRule] = {}
    for item in rules or []:
        rule = _coerce_rule(item)
        if rule.id not in known:
            known[rule.id] = rule
            descriptors.append(_rule_descriptor(rule))

    # Derive metadata for referenced rules the caller did not describe,
    # using the most severe level seen for each rule.
    derived_levels: dict[str, str] = {}
    for result in coerced:
        if not result.rule_id or result.rule_id in known:
            continue
        level = severity_to_sarif_level(result.level)
        existing = derived_levels.get(result.rule_id)
        if existing is None or _SEVERITY_RANK[level] > _SEVERITY_RANK[existing]:
            derived_levels[result.rule_id] = level
    for rule_id in sorted(derived_levels):
        descriptors.append(
            _rule_descriptor(
                SarifRule(id=rule_id, level=derived_levels[rule_id])
            )
        )

    version = __version__ if tool_version is None else tool_version
    driver: dict[str, object] = {
        "name": tool_name or DEFAULT_TOOL_NAME,
        "rules": descriptors,
    }
    if version:
        driver["version"] = version
        driver["semanticVersion"] = version

    return {
        "$schema": SARIF_SCHEMA_URI,
        "version": SARIF_VERSION,
        "runs": [
            {
                "tool": {"driver": driver},
                "results": [_result_descriptor(result) for result in coerced],
            }
        ],
    }
