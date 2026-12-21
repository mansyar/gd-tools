"""Coverage reporter module.

Reads instrumentation plan JSON (from the plan generator) and coverage
data JSON (from the GDScript runtime hooks), cross-references them by
``file_id`` to compute line and branch coverage metrics, and dispatches
to format-specific reporters (HTML, LCOV, Cobertura, terminal).

This module is the final reporting layer of the hybrid coverage system
(Architecture C: Python plan gen -> GDScript runtime instrumentation ->
Python reporting).
"""

from __future__ import annotations

import itertools
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from gd_tools.atomic_io import atomic_write_text
from gd_tools.coverage.plan_generator import CoveragePlan, FilePlan
from gd_tools.errors import CoveragePlanError, CoverageThresholdError
from gd_tools.gh_annotations import (
    escape_gh_message_data,
    escape_gh_property,
)

if TYPE_CHECKING:
    from rich.console import Group

# --- Data structures (FR-1, FR-2, FR-3) ---


@dataclass
class FileCoverage:
    """Coverage data for a single file from the runtime tracker.

    Attributes:
        file_id: Sequential identifier matching the plan's ``file_id``.
        hits: Mapping of line ID (string key) to hit count.
    """

    file_id: int
    hits: dict[str, int]


@dataclass
class OmittedTarget:
    """A plan target the runtime could not instrument, with the reason why.

    Carried in the coverage data JSON's additive ``omitted`` key. The
    identity of an omission is still derived from the plan and the
    instrumented set; this type exists only to carry the **reason**, which
    a diff cannot know -- a stale plan and a broken script are different
    bugs with different fixes, and only the runtime can tell them apart.

    Attributes:
        file_id: The plan ``file_id`` of the omitted target.
        path: ``res://`` path from the plan.
        reason: Why the target could not be instrumented.
        fix: What the user should do about it. May be empty.
    """

    file_id: int
    path: str
    reason: str
    fix: str = ""


@dataclass
class CoverageData:
    """Top-level container for runtime coverage data.

    Attributes:
        version: Schema version (currently 1).
        generated_at: ISO timestamp from the runtime tracker, or None.
        files: List of per-file coverage data. Since R3 this is the
            **instrumented** set: a file that was instrumented but never
            executed is present with an empty ``hits`` mapping, so it is
            distinguishable from one that failed to instrument.
        omitted: Targets the runtime could not instrument, with reasons.
            Optional and additive -- data written by an older gd-tools has
            no ``omitted`` key and parses to an empty list.
    """

    version: int
    generated_at: str | None = None
    files: list[FileCoverage] = field(default_factory=list)
    omitted: list[OmittedTarget] = field(default_factory=list)


@dataclass
class CoverageSummary:
    """Overall coverage summary across all files.

    Attributes:
        line_rate: Fraction of executable lines covered (0.0-1.0).
        branch_rate: Fraction of branch points covered (0.0-1.0).
        covered_lines: Count of lines with hit count > 0.
        total_lines: Total executable lines in the plan.
        covered_branches: Count of branches with hit count > 0.
        total_branches: Total branch points in the plan.
    """

    line_rate: float
    branch_rate: float
    covered_lines: int
    total_lines: int
    covered_branches: int
    total_branches: int


@dataclass
class FileSummary:
    """Per-file coverage summary.

    Attributes:
        file_id: Sequential identifier from the plan.
        path: Godot resource path (``res://``) from the plan.
        line_rate: Fraction of executable lines covered (0.0-1.0).
        branch_rate: Fraction of branch points covered (0.0-1.0).
        covered_lines: Count of lines with hit count > 0.
        total_lines: Total executable lines in this file's plan.
        covered_branches: Count of branches with hit count > 0.
        total_branches: Total branch points in this file's plan.
        uncovered_lines: Line numbers with zero hits.
        uncovered_branches: Line numbers of branch points with zero hits.

        uncovered_branch_types: Branch types aligned index-for-index with
        ``uncovered_branches`` (e.g. ``and_short`` for a derived
        short-circuit arm), so renderers can label the specific arm that
        is uncovered rather than guessing from the line number.
    """

    file_id: int
    path: str
    line_rate: float
    branch_rate: float
    covered_lines: int
    total_lines: int
    covered_branches: int
    total_branches: int
    uncovered_lines: list[int]
    uncovered_branches: list[int] = field(default_factory=list)

    uncovered_branch_types: list[str] = field(default_factory=list)


@dataclass
class ReportResult:
    """Result of a report generation operation.

    Attributes:
        output_path: Path to the generated report file or directory.
        format: Report format (``"html"``, ``"lcov"``, ``"cobertura"``,
            ``"text"``).
        summary: Overall coverage summary.
        file_summaries: Per-file coverage breakdowns.
        threshold_met: Whether coverage met the minimum threshold.
    """

    output_path: Path
    format: str
    summary: CoverageSummary
    file_summaries: list[FileSummary]
    threshold_met: bool


# --- JSON I/O (FR-1) ---


def read_coverage_json(path: Path) -> CoverageData:
    """Read a coverage data JSON file produced by the runtime tracker.

    The expected format matches Track 11's runtime output: each file
    entry has ``file_id`` (int) and ``hits`` (dict with string keys).
    A ``path`` field is NOT required in the coverage data — path
    resolution happens at report-generation time via the plan.

    Args:
        path: Path to the coverage data JSON file.

    Returns:
        The deserialized :class:`CoverageData`.

    Raises:
        CoveragePlanError: If the file is missing, contains invalid
            JSON, or has a version mismatch.
    """
    cov_path = Path(path)
    if not cov_path.exists():
        raise CoveragePlanError(
            f"[Error] Coverage data file not found: {path}\n"
            f"  Cause: The file does not exist at the specified path.\n"
            f"  Fix: Ensure the coverage data file was generated by "
            "'gd-tools coverage run' and the path is correct."
        )

    try:
        data = json.loads(cov_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CoveragePlanError(
            f"[Error] Invalid JSON in coverage data file\n"
            f"  Cause: {exc}\n"
            f"  Fix: Ensure the file is valid JSON generated by "
            "'gd-tools coverage run'."
        ) from exc

    return parse_coverage_payload(data)


def parse_coverage_payload(data: object) -> CoverageData:
    """Validate an already-parsed coverage payload and build the model.

    Lets callers that already decoded the JSON (the baseline loader)
    validate it in memory without a temporary-file round-trip.

    Args:
        data: The decoded coverage data JSON value.

    Returns:
        The validated :class:`CoverageData`.

    Raises:
        CoveragePlanError: If the payload does not match the schema.
    """
    if not isinstance(data, dict):
        raise CoveragePlanError(
            "[Error] Coverage data must be a JSON object\n"
            "  Cause: The top-level JSON value is not an object.\n"
            "  Fix: Ensure the file contains a JSON object with "
            "'version' and 'files' fields."
        )

    version = data.get("version")
    if version != 1:
        raise CoveragePlanError(
            f"[Error] Unsupported coverage data version: {version}\n"
            f"  Cause: Expected version 1, got {version}.\n"
            f"  Fix: Regenerate the coverage data with the current "
            "version of gd-tools."
        )

    if "files" not in data:
        raise CoveragePlanError(
            "[Error] Missing required field: files\n"
            "  Cause: The coverage data JSON does not contain a "
            "'files' field.\n"
            "  Fix: Ensure the coverage data was generated by "
            "'gd-tools coverage run'."
        )

    files_data = data["files"]
    if not isinstance(files_data, list):
        raise CoveragePlanError(
            "[Error] Coverage data 'files' field must be a list\n"
            "  Cause: The 'files' field is not a JSON array.\n"
            "  Fix: Ensure the coverage data was generated by "
            "'gd-tools coverage run'."
        )

    files: list[FileCoverage] = []
    for fdata in files_data:
        if not isinstance(fdata, dict):
            raise CoveragePlanError(
                "[Error] Invalid coverage file entry\n"
                "  Cause: An entry in the 'files' array is not a "
                "JSON object.\n"
                "  Fix: Ensure the coverage data was generated by "
                "'gd-tools coverage run'."
            )
        if "file_id" not in fdata:
            raise CoveragePlanError(
                "[Error] Missing required field: file_id\n"
                "  Cause: A coverage file entry does not contain a "
                "'file_id' field.\n"
                "  Fix: Ensure the coverage data was generated by "
                "'gd-tools coverage run'."
            )
        if "hits" not in fdata:
            raise CoveragePlanError(
                "[Error] Missing required field: hits\n"
                "  Cause: A coverage file entry does not contain a "
                "'hits' field.\n"
                "  Fix: Ensure the coverage data was generated by "
                "'gd-tools coverage run'."
            )
        hits_data = fdata["hits"]
        if not isinstance(hits_data, dict):
            raise CoveragePlanError(
                "[Error] Coverage 'hits' field must be a dict\n"
                "  Cause: The 'hits' field is not a JSON object.\n"
                "  Fix: Ensure the coverage data was generated by "
                "'gd-tools coverage run'."
            )

        # Ensure all hit counts are ints (JSON may produce them as such,
        # but we normalize for safety)
        hits = {str(k): int(v) for k, v in hits_data.items()}

        files.append(FileCoverage(file_id=fdata["file_id"], hits=hits))

    return CoverageData(
        version=data["version"],
        generated_at=data.get("generated_at"),
        files=files,
        omitted=_read_omitted(data),
    )


def _read_omitted(data: dict[str, Any]) -> list[OmittedTarget]:
    """Parse the optional, additive ``omitted`` key (spec R5).

    Absent means no omissions were reported, which is what data written by
    an older gd-tools looks like. ``file_id``, ``path`` and ``reason`` are
    required; ``fix`` is optional because a hint is not always possible.

    Args:
        data: The validated top-level coverage data object.

    Returns:
        The omitted targets, or an empty list when the key is absent.
    """
    if "omitted" not in data:
        return []

    omitted_data = data["omitted"]
    if not isinstance(omitted_data, list):
        raise CoveragePlanError(
            "[Error] Coverage data 'omitted' field must be a list\n"
            "  Cause: The 'omitted' field is not a JSON array.\n"
            "  Fix: Ensure the coverage data was generated by "
            "'gd-tools coverage run'."
        )

    omitted: list[OmittedTarget] = []
    for entry in omitted_data:
        if not isinstance(entry, dict):
            raise CoveragePlanError(
                "[Error] Invalid omitted entry\n"
                "  Cause: An entry in the 'omitted' array is not a "
                "JSON object.\n"
                "  Fix: Ensure the coverage data was generated by "
                "'gd-tools coverage run'."
            )
        for required in ("file_id", "path", "reason"):
            if required not in entry:
                raise CoveragePlanError(
                    f"[Error] Missing required field: {required}\n"
                    "  Cause: An omitted entry does not contain a "
                    f"'{required}' field.\n"
                    "  Fix: Ensure the coverage data was generated by "
                    "'gd-tools coverage run'."
                )
        try:
            file_id = int(entry["file_id"])
        except (TypeError, ValueError):
            raise CoveragePlanError(
                "[Error] Invalid omitted entry\n"
                f"  Cause: The 'file_id' of an omitted entry is not an "
                f"integer: {entry['file_id']!r}.\n"
                "  Fix: Ensure the coverage data was generated by "
                "'gd-tools coverage run'."
            ) from None
        omitted.append(
            OmittedTarget(
                file_id=file_id,
                path=str(entry["path"]),
                reason=str(entry["reason"]),
                fix=str(entry.get("fix", "")),
            )
        )

    return omitted


def merge_coverage_data(files: list[Path]) -> CoverageData:
    """Merge multiple coverage data files (for parallel CI shards).

    Sums hit counts per ``file_id``/``line_id`` across all input files.
    Files that appear in only one shard are included as-is.

    Args:
        files: List of paths to coverage data JSON files.

    Returns:
        A merged :class:`CoverageData` with summed hit counts.
    """
    if not files:
        return CoverageData(version=1)

    merged_files: dict[int, dict[str, int]] = {}
    generated_at: str | None = None
    merged_omitted: list[OmittedTarget] = []

    for fpath in files:
        data = read_coverage_json(fpath)
        if generated_at is None:
            generated_at = data.generated_at

        for omission in data.omitted:
            if omission not in merged_omitted:
                merged_omitted.append(omission)

        for fc in data.files:
            if fc.file_id not in merged_files:
                merged_files[fc.file_id] = {}
            for line_id, count in fc.hits.items():
                merged_files[fc.file_id][line_id] = (
                    merged_files[fc.file_id].get(line_id, 0) + count
                )

    result_files = [
        FileCoverage(file_id=fid, hits=hits)
        for fid, hits in merged_files.items()
    ]

    return CoverageData(
        version=1,
        generated_at=generated_at,
        files=result_files,
        omitted=merged_omitted,
    )


def write_coverage_json(data: CoverageData, path: Path | str) -> None:
    """Write coverage data to a JSON file.

    Serializes a :class:`CoverageData` object to the same JSON format
    produced by the runtime tracker, ensuring round-trip compatibility
    with :func:`read_coverage_json`. The additive ``omitted`` key is
    carried when present so that merged output keeps the reason a
    target could not be instrumented.

    Args:
        data: The coverage data to serialize.
        path: Path to the output JSON file (a Path or a string).
    """
    data_dict: dict[str, Any] = {
        "version": data.version,
        "generated_at": data.generated_at,
        "files": [
            {"file_id": fc.file_id, "hits": fc.hits} for fc in data.files
        ],
    }
    if data.omitted:
        data_dict["omitted"] = [
            {
                "file_id": target.file_id,
                "path": target.path,
                "reason": target.reason,
                "fix": target.fix,
            }
            for target in data.omitted
        ]
    atomic_write_text(path, json.dumps(data_dict, indent=2))


# --- Coverage computation (FR-2) ---


def compute_file_summary(
    file_plan: FilePlan, file_data: FileCoverage
) -> FileSummary:
    """Compute per-file coverage metrics.

    Cross-references a file's instrumentation plan with its runtime
    coverage data to produce coverage rates and uncovered line list.

    Args:
        file_plan: The file's instrumentation plan.
        file_data: The file's runtime coverage data.

    Returns:
        A :class:`FileSummary` with coverage metrics.
    """
    covered_branches = 0
    total_branches = 0
    uncovered_branches: list[int] = []
    uncovered_branch_types: list[str] = []

    # Deduplicate by source line: several plan points (statement, branch,
    # site) can share one line, but the line counts once with max hits.
    line_to_max_hit: dict[int, int] = {}
    for line in file_plan.lines:
        hit_count = file_data.hits.get(str(line.id), 0)
        line_to_max_hit[line.line] = max(
            line_to_max_hit.get(line.line, 0), hit_count
        )
        if line.type == "branch":
            total_branches += 1
            if hit_count > 0:
                covered_branches += 1
            else:
                uncovered_branches.append(line.line)
                uncovered_branch_types.append(line.branch_type or "unknown")

    total_lines = len(line_to_max_hit)
    covered_lines = sum(1 for h in line_to_max_hit.values() if h > 0)
    uncovered_lines = sorted(ln for ln, h in line_to_max_hit.items() if h == 0)

    line_rate = covered_lines / total_lines if total_lines > 0 else 0.0
    branch_rate = (
        covered_branches / total_branches if total_branches > 0 else 0.0
    )

    return FileSummary(
        file_id=file_plan.file_id,
        path=file_plan.path,
        line_rate=line_rate,
        branch_rate=branch_rate,
        covered_lines=covered_lines,
        total_lines=total_lines,
        covered_branches=covered_branches,
        total_branches=total_branches,
        uncovered_lines=uncovered_lines,
        uncovered_branches=uncovered_branches,
        uncovered_branch_types=uncovered_branch_types,
    )


def compute_file_summaries(
    plan: CoveragePlan, data: CoverageData
) -> list[FileSummary]:
    """Compute one :class:`FileSummary` per plan file, in plan order.

    Files absent from the coverage data are treated as zero hits, so
    the result always aligns index-for-index with ``plan.files``.
    """
    coverage_by_id = {fc.file_id: fc for fc in data.files}
    summaries: list[FileSummary] = []
    for file_plan in plan.files:
        file_data = coverage_by_id.get(
            file_plan.file_id,
            FileCoverage(file_id=file_plan.file_id, hits={}),
        )
        summaries.append(compute_file_summary(file_plan, file_data))
    return summaries


def compute_summary(
    plan: CoveragePlan,
    data: CoverageData,
    *,
    exclude_ids: frozenset[int] = frozenset(),
    file_summaries: list[FileSummary] | None = None,
) -> CoverageSummary:
    """Compute overall coverage metrics across all files.

    Aggregates per-file coverage into an overall summary. Files in the
    plan but missing from coverage data are treated as 0 hits.

    Args:
        plan: The full instrumentation plan.
        data: The runtime coverage data.
        exclude_ids: Plan ``file_id`` values to leave out of the totals.
            Used to compute the instrumented-set figure (spec R6) by
            dropping the targets the runtime could not instrument. Defaults
            to excluding nothing, so the plan-wide figure is unchanged.
        file_summaries: Optional precomputed per-file summaries aligned
            with ``plan.files``. When provided, aggregation reuses them
            instead of recomputing every file's metrics.

    Returns:
        A :class:`CoverageSummary` with aggregated coverage metrics.
    """
    if file_summaries is None:
        file_summaries = compute_file_summaries(plan, data)

    total_covered_lines = 0
    total_lines = 0
    total_covered_branches = 0
    total_branches = 0

    for fs in file_summaries:
        if fs.file_id in exclude_ids:
            continue
        total_covered_lines += fs.covered_lines
        total_lines += fs.total_lines
        total_covered_branches += fs.covered_branches
        total_branches += fs.total_branches

    line_rate = total_covered_lines / total_lines if total_lines > 0 else 0.0
    branch_rate = (
        total_covered_branches / total_branches if total_branches > 0 else 0.0
    )

    return CoverageSummary(
        line_rate=line_rate,
        branch_rate=branch_rate,
        covered_lines=total_covered_lines,
        total_lines=total_lines,
        covered_branches=total_covered_branches,
        total_branches=total_branches,
    )


# --- Uncovered detail rendering (Phase 2) ---


_BRANCH_TYPE_DISPLAY: dict[str, str] = {
    "if_true": "if",
    "if_false": "else",
    "elif_true": "elif",
    "loop_body": "loop",
    "match_case": "match",
}


def _line_range_tokens(lines: list[int]) -> list[str]:
    """Coalesce line numbers into sorted, individual range tokens.

    Consecutive numbers are grouped (e.g., ``[1, 2, 3, 5, 6]`` becomes
    ``["1-3", "5-6"]``). Duplicate line numbers are collapsed.
    """
    sorted_lines = sorted(set(lines))
    if not sorted_lines:
        return []

    tokens: list[str] = []
    start = sorted_lines[0]
    end = sorted_lines[0]

    for num in sorted_lines[1:]:
        if num == end + 1:
            end = num
        else:
            tokens.append(str(start) if start == end else f"{start}-{end}")
            start = num
            end = num

    tokens.append(str(start) if start == end else f"{start}-{end}")
    return tokens


def _format_line_ranges(lines: list[int]) -> str:
    """Format line numbers as a human-readable range string.

    Args:
        lines: List of line numbers (need not be sorted).

    Returns:
        A comma-separated string of individual numbers and ranges,
        or an empty string if *lines* is empty.
    """
    return ", ".join(_line_range_tokens(lines))


def build_uncovered_summary(fs: FileSummary) -> dict[str, Any]:
    """Build one JSON-safe uncovered-code summary for a file.

    The ``summary`` field is the compact terminal form (``path: ranges
    [branch ...]``); the other fields let consumers build their own
    rendering without re-parsing it. Files with no uncovered lines or
    branches still produce a summary so callers can handle them uniformly;
    :func:`build_uncovered_summaries` filters them out.
    """
    ranges = _line_range_tokens(fs.uncovered_lines)
    branch_lines = sorted(set(fs.uncovered_branches))
    annotation = (
        "[branch " + ", ".join(str(line) for line in branch_lines) + "]"
        if branch_lines
        else ""
    )
    summary = f"{fs.path}: {', '.join(ranges)}" if ranges else fs.path
    if annotation:
        summary = f"{summary} {annotation}"
    return {
        "path": fs.path,
        "uncovered_lines": ", ".join(ranges),
        "uncovered_line_ranges": ranges,
        "uncovered_branches": [
            {
                "line": line,
                "type": _BRANCH_TYPE_DISPLAY.get(arm_type, arm_type),
            }
            for line, arm_type in itertools.zip_longest(
                fs.uncovered_branches,
                fs.uncovered_branch_types,
                fillvalue="unknown",
            )
        ],
        "branch_annotation": annotation,
        "summary": summary,
    }


def build_uncovered_summaries(
    file_summaries: list[FileSummary],
) -> list[dict[str, Any]]:
    """Build compact uncovered summaries, sorted by path.

    Fully covered files are omitted. The result is deterministic for a
    given set of summaries, so it is safe to compare across runs.
    """
    summaries = [
        build_uncovered_summary(fs)
        for fs in file_summaries
        if fs.uncovered_lines or fs.uncovered_branches
    ]
    return sorted(summaries, key=lambda item: item["path"])


def render_uncovered_panels(
    file_summaries: list[FileSummary],
    plan: CoveragePlan,
) -> Group | None:
    """Render per-file Rich panels showing uncovered lines and branches.

    For each file with at least one uncovered line or branch, a
    :class:`~rich.panel.Panel` is created with the file path as the
    title and two content lines:

    - **Uncovered lines** — line numbers formatted as ranges.
    - **Uncovered branches** — branch line numbers annotated with
      their branch type (e.g., ``42 (if)``).

    Files with full coverage are omitted.

    Args:
        file_summaries: Per-file coverage summaries.
        plan: The instrumentation plan (used to look up branch types).

    Returns:
        A :class:`~rich.console.Group` of panels, or ``None`` if
        every file has full coverage.
    """
    from rich.console import Group
    from rich.panel import Panel

    plan_by_id = {fp.file_id: fp for fp in plan.files}
    panels: list[Panel] = []

    for fs in file_summaries:
        if not fs.uncovered_lines and not fs.uncovered_branches:
            continue

        file_plan = plan_by_id.get(fs.file_id)
        content_parts: list[str] = []

        if fs.uncovered_lines:
            ranges_str = _format_line_ranges(fs.uncovered_lines)
            content_parts.append(f"Uncovered lines: {ranges_str}")

        if fs.uncovered_branches:
            if file_plan is not None:
                # ``uncovered_branches`` repeats the line number once per
                # uncovered branch point, and ``uncovered_branch_types``
                # carries the matching branch type for each entry (see
                # :func:`compute_file_summary`), so each arm is labeled
                # with what it actually is.
                branch_parts: list[str] = []
                for line_num, arm_type in zip(
                    fs.uncovered_branches,
                    fs.uncovered_branch_types,
                    strict=False,
                ):
                    display = _BRANCH_TYPE_DISPLAY.get(arm_type, arm_type)
                    branch_parts.append(f"{line_num} ({display})")
            else:
                branch_parts = [str(ln) for ln in fs.uncovered_branches]
            content_parts.append(
                f"Uncovered branches: {', '.join(branch_parts)}"
            )

        panels.append(Panel("\n".join(content_parts), title=fs.path))

    if not panels:
        return None

    return Group(*panels)


# --- GitHub Actions annotations (Roadmap Track 31) ---


def _res_path_to_repo_path(path: str) -> str:
    """Convert a Godot ``res://`` path to a repo-relative path.

    GitHub's ``file=`` annotation attribute expects a path relative
    to the repository root, not a Godot resource path.
    """
    if path.startswith("res://"):
        return path[len("res://") :]
    return path


def render_github_actions_annotations(
    summary: CoverageSummary,
    file_summaries: list[FileSummary],
    min_percent: int | None = None,
    gate_failed: bool = False,
) -> str:
    """Render coverage results as GitHub Actions workflow annotations.

    Emits a summary ``::error`` (``title=Coverage gate``) when
    ``gate_failed`` is set and one ``::warning`` per file whose line
    coverage is below ``min_percent``.  With no threshold configured
    (``min_percent`` of ``None``) no annotations are emitted.  File
    paths are converted from Godot ``res://`` resource paths to
    repo-relative POSIX paths and escaped per the official workflow
    log-command spec.  Output is deterministic: the gate summary
    first, then files sorted by path.

    Args:
        summary: Overall coverage summary.
        file_summaries: Per-file coverage breakdowns.
        min_percent: Minimum line coverage percentage (0-100), or
            ``None`` when no threshold is configured.
        gate_failed: Whether the overall coverage gate failed.

    Returns:
        Workflow log commands, one per line, or an empty string.
    """
    if min_percent is None:
        return ""
    lines = []
    if gate_failed:
        message = escape_gh_message_data(
            f"Total coverage {summary.line_rate * 100:.1f}%"
            f" is below minimum {min_percent}%"
        )
        lines.append(f"::error title=Coverage gate::{message}")
    for fs in sorted(file_summaries, key=lambda fs: fs.path):
        file_pct = fs.line_rate * 100
        if file_pct >= min_percent:
            continue
        message = escape_gh_message_data(
            f"Coverage {file_pct:.1f}% below minimum {min_percent}%"
        )
        repo_path = _res_path_to_repo_path(fs.path).replace("\\", "/")
        lines.append(
            f"::warning file={escape_gh_property(repo_path)}::{message}"
        )
    if not lines:
        return ""
    return "\n".join(lines) + "\n"


# --- Report dispatch and threshold (FR-3) ---

_SUPPORTED_FORMATS = {
    "html",
    "lcov",
    "cobertura",
    "text",
    "json",
    "github-actions",
}


def _coverage_metrics_to_json(
    summary: CoverageSummary | FileSummary,
) -> dict[str, Any]:
    """Serialize the shared six coverage metrics for JSON reports."""
    return {
        "covered_lines": summary.covered_lines,
        "total_lines": summary.total_lines,
        "line_rate": summary.line_rate,
        "covered_branches": summary.covered_branches,
        "total_branches": summary.total_branches,
        "branch_rate": summary.branch_rate,
    }


def _write_json_report(
    output_path: Path,
    summary: CoverageSummary,
    file_summaries: list[FileSummary],
) -> None:
    """Write a deterministic machine-readable JSON coverage report.

    The payload mirrors the coverage-diff JSON shape: a ``totals``
    block with the overall metrics and a ``files`` list (sorted by
    path) with per-file metrics plus uncovered line/branch lists.
    """
    payload = {
        "totals": _coverage_metrics_to_json(summary),
        "files": [
            {
                "path": fs.path,
                **_coverage_metrics_to_json(fs),
                "uncovered_lines": fs.uncovered_lines,
                "uncovered_branches": fs.uncovered_branches,
            }
            for fs in sorted(file_summaries, key=lambda fs: fs.path)
        ],
    }
    output_path.write_text(
        json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8"
    )


def generate_report(
    plan: CoveragePlan,
    data: CoverageData,
    output_dir: Path,
    format: str = "html",
    min_threshold: float | None = None,
    min_branch_threshold: float | None = None,
    annotate_min_percent: int | None = None,
    gate_failed: bool = False,
    *,
    file_summaries: list[FileSummary] | None = None,
    summary: CoverageSummary | None = None,
) -> ReportResult:
    """Generate a coverage report in the specified format.

    Dispatches to a format-specific reporter after computing coverage
    metrics.  If ``min_threshold`` is set and the overall line coverage
    rate falls below it, or ``min_branch_threshold`` is set and the
    overall branch rate falls below it,
    :class:`CoverageThresholdError` is raised after the report file has
    been written.  For the
    ``github-actions`` format, ``annotate_min_percent`` supplies the
    threshold for annotation rendering (without gating) when no
    ``min_threshold`` gate applies, and ``gate_failed`` marks the
    summary annotation when the caller has already evaluated the
    gate itself.

    Args:
        plan: The instrumentation plan.
        data: The runtime coverage data.
        output_dir: Directory where the report file is written.
        format: Report format — one of ``"html"``, ``"lcov"``,
            ``"cobertura"``, ``"text"``, ``"json"``,
            ``"github-actions"``.
        min_threshold: Minimum line coverage rate (0.0-1.0).  If
            ``None``, no line threshold check is performed.
        min_branch_threshold: Minimum branch coverage rate (0.0-1.0).
            Exempt (passes) when the plan records zero branch points.
            If ``None``, no branch threshold check is performed.
        annotate_min_percent: Minimum coverage percentage used only
            for ``github-actions`` annotation rendering.  Falls back
            to ``min_threshold`` when ``None``.
        gate_failed: Whether the caller already determined the
            coverage gate failed (used for ``github-actions``).
        file_summaries: Optional precomputed per-file summaries aligned
            with ``plan.files``; computed once when omitted.
        summary: Optional precomputed overall summary; derived from the
            per-file summaries when omitted.

    Returns:
        A :class:`ReportResult` with the report path, summary, and
        file-level breakdowns.

    Raises:
        CoveragePlanError: If ``format`` is not a supported format.
        CoverageThresholdError: If ``min_threshold`` is set and
            ``line_rate < min_threshold``, or ``min_branch_threshold``
            is set and ``branch_rate < min_branch_threshold`` (exempted
            when the plan has zero branch points).
    """
    if format not in _SUPPORTED_FORMATS:
        raise CoveragePlanError(
            f"[Error] Unsupported report format: '{format}'\n"
            f"  Cause: The format '{format}' is not supported.\n"
            f"  Fix: Use one of: "
            f"{', '.join(sorted(_SUPPORTED_FORMATS))}"
        )

    if file_summaries is None:
        file_summaries = compute_file_summaries(plan, data)
    if summary is None:
        summary = compute_summary(plan, data, file_summaries=file_summaries)

    threshold_met = True
    if min_threshold is not None:
        threshold_met = summary.line_rate >= min_threshold
    if min_branch_threshold is not None and summary.total_branches > 0:
        threshold_met = (
            threshold_met and summary.branch_rate >= min_branch_threshold
        )

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if format == "text":
        from gd_tools.coverage.terminal_reporter import (
            generate_terminal_report,
        )

        output_path = output_dir / "coverage_report.txt"
        report_text = generate_terminal_report(
            plan,
            data,
            color=False,
            file_summaries=file_summaries,
            summary=summary,
        )
        output_path.write_text(report_text, encoding="utf-8")
    elif format == "lcov":
        from gd_tools.coverage.lcov_reporter import generate_lcov_report

        output_path = output_dir / "coverage.info"
        generate_lcov_report(plan, data, output_path)
    elif format == "cobertura":
        from gd_tools.coverage.cobertura_reporter import (
            generate_cobertura_report,
        )

        output_path = output_dir / "cobertura.xml"
        generate_cobertura_report(plan, data, output_path)
    elif format == "json":
        output_path = output_dir / "coverage_report.json"
        _write_json_report(output_path, summary, file_summaries)
    elif format == "github-actions":
        output_path = output_dir / "coverage.github-actions.txt"
        annotate_min = annotate_min_percent
        if annotate_min is None and min_threshold is not None:
            annotate_min = round(min_threshold * 100)
        report_text = render_github_actions_annotations(
            summary,
            file_summaries,
            min_percent=annotate_min,
            gate_failed=gate_failed or not threshold_met,
        )
        output_path.write_text(report_text, encoding="utf-8")
    else:  # html (format already validated above)
        from gd_tools.coverage.html_reporter import generate_html_report

        output_path = generate_html_report(
            plan,
            data,
            output_dir,
            file_summaries=file_summaries,
            summary=summary,
        )

    result = ReportResult(
        output_path=output_path,
        format=format,
        summary=summary,
        file_summaries=file_summaries,
        threshold_met=threshold_met,
    )

    if not threshold_met:
        if min_threshold is not None and summary.line_rate < min_threshold:
            cause = (
                f"Line coverage {summary.line_rate:.2%} is "
                f"below minimum {min_threshold:.2%}."
            )
        else:
            cause = (
                f"Branch coverage {summary.branch_rate:.2%} is "
                f"below minimum {min_branch_threshold:.2%}."
            )
        raise CoverageThresholdError(
            f"[Error] Coverage threshold not met\n"
            f"  Cause: {cause}\n"
            f"  Fix: Increase test coverage or lower the minimum "
            "threshold.",
            report_result=result,
        )

    return result
