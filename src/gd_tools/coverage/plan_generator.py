"""Coverage plan generator module.

Parses GDScript source files using gdtoolkit's Lark parser, walks
the resulting AST to identify trackable statements and branch points,
and emits an instrumentation plan JSON file.

The generated plan is consumed by the GDScript runtime tracker
(Track 10) and pre/post-run hooks (Track 11) for code coverage
instrumentation.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path, PurePath

from gdtoolkit.parser import parser as gd_parser
from lark import Token, Tree
from lark.exceptions import LarkError
from lark.visitors import Visitor
from rich.console import Console

from gd_tools import __version__
from gd_tools.atomic_io import atomic_write_text
from gd_tools.errors import CoveragePlanError
from gd_tools.file_discovery import discover_gd_files

PLAN_VERSION = 10
"""Current coverage plan JSON schema version.

Bumped 1 -> 2 when ``excluded_lines`` was introduced (Track 30) so
stale cached plans regenerate instead of silently dropping exclusions.

Bumped 2 -> 3 when ternary branch points became anchored to their
enclosing statement. Version 2 plans record ``LinePlan.line`` at a
ternary's first-operand line, so reusing one would re-inject trackers on
the stale lines and reproduce the parse failures this bump exists to
prevent.

Bumped 3 -> 4 when statement points on class-member declaration lines
and function signature lines were dropped, and 4 -> 5 when points on
bracket-continuation lines (inside open brackets, or after backslash
continuations) were dropped as well. Version 4 plans can carry such
points (a lambda body written inline squashes its statements onto the
continuation line), so reusing one would inject trackers where GDScript
permits no statement and break the instrumented file.

Bumped 5 -> 6 when ternary branch points gained ``operand_span``
(Ternary Branch Separation). Version 5 plans carry no operand
positions, so reusing one would inject anchor-line trackers instead of
operand-wrapping calls and silently restore the shared-arm limitation.

Bumped 6 -> 7 when boolean short-circuit operators (``and``/``or``) and
``assert`` conditions gained branch points (Expression-Level Branch
Coverage). Version 6 plans carry no expression points, so reusing one
would silently under-measure branch coverage for expressions and let
``--min-branch`` pass on files with untested short-circuit paths.

Bumped 7 -> 8 when per-file ``warning_ignores`` annotations were added
and files with zero trackable points were excluded from the plan.
Version 7 plans keep zero-point files as silent-omission targets and
lack the annotations the collector needs to keep wrapped-operand
inferred declarations compiling under default warning settings.

Bumped 8 -> 9 when ``and``/``or`` (and ternary) expression points
inside ``elif`` guards and ``match`` pattern guards were re-anchored
from the enclosing ``if``/``match`` line to the branch header line.
Version 8 plans attribute those arms to the wrong line, so reusing one
would misreport branch coverage for elif/match guards.

Bumped 9 -> 10 when ``<op>_site`` points changed from ``"branch"``
to ``"site"`` so stale v9 plans regenerate and do not inflate branch
denominators with operator entry sites.
"""

INSTRUMENT_CACHE_VERSION = 1
"""Schema version for the instrumented-source cache sidecar."""

INSTRUMENT_CACHE_FILENAME = "plan.instrumented.json"
"""Instrumented-source cache file written beside ``plan.json``."""

NATIVE_TRACKER_NAME = "GdToolsNativeCoverage"
"""Tracker symbol injected for native runner coverage."""

PLAYTEST_TRACKER_NAME = "GdToolsCoverage"
"""Tracker symbol injected for playtest coverage."""

# --- Data structures (FR-1) ---


@dataclass
class LinePlan:
    """A single trackable point in a GDScript file.

    Attributes:
        line: 1-indexed line number in the source file.
        id: Unique identifier within the file (sequential 0-indexed).
        type: Either "statement", "branch", or "site".
        branch_type: Branch type string if type is "branch" or "site",
            else None.
        operand_span: For ternary and expression branch points, the source
            span of the wrapped operand expression as a ``(start_line,
            start_col, end_line, end_col)`` tuple -- 1-based lines and
            columns with an exclusive end -- so the injector can wrap the
            operand textually. ``None`` for every other point type,
            including derived short-circuit arms (which are never
            line-injected nor span-wrapped).
    """

    line: int
    id: int
    type: str
    branch_type: str | None = None
    operand_span: tuple[int, int, int, int] | None = None


@dataclass
class FilePlan:
    """Per-file entry in a coverage plan.

    Attributes:
        file_id: Sequential 0-indexed file identifier.
        path: Godot resource path with ``res://`` prefix.
        source_hash: SHA-256 hash prefixed with ``sha256:``.
        lines: List of trackable points in this file.
        excluded_lines: Sorted 1-based line numbers excluded from
            instrumentation via ``# gd-tools: no cover`` annotations.
        warning_ignores: Annotations the collector must inline before a
            statement for the instrumented source to compile under
            default warning settings. Each entry is
            ``{"line": <1-based line>, "warning": <warning name>}``;
            populated only for ``:=`` inferred declarations whose
            initializer contains a span-wrapped operand (see
            :class:`CoverageVisitor`).
    """

    file_id: int
    path: str
    source_hash: str
    lines: list[LinePlan] = field(default_factory=list)
    excluded_lines: list[int] = field(default_factory=list)
    warning_ignores: list[dict[str, str | int]] = field(default_factory=list)


@dataclass
class CoveragePlan:
    """Top-level container for a coverage plan.

    Attributes:
        version: Schema version (see :data:`PLAN_VERSION`).
        generated_by: Name of the tool that generated this plan.
        files: List of per-file plans.
    """

    version: int
    generated_by: str
    files: list[FilePlan] = field(default_factory=list)


@dataclass
class CacheStatus:
    """Outcome of a cached plan generation attempt.

    Attributes:
        hit: ``True`` if the cached plan was reused without regeneration.
        reason: Human-readable explanation of the cache outcome
            (e.g. ``"3 files unchanged"`` or ``"1 changed"``).
    """

    hit: bool
    reason: str


# --- JSON I/O (FR-5) ---


def write_plan_json(plan: CoveragePlan, output_path: str) -> None:
    """Serialize a :class:`CoveragePlan` to a JSON file.

    The write is crash-safe: the plan cache is read back on later runs,
    so a truncated file must never replace a good one. See
    :mod:`gd_tools.atomic_io`.

    Args:
        plan: The coverage plan to serialize.
        output_path: Path to the output JSON file.
    """
    files: list[dict[str, object]] = []
    for fp in plan.files:
        entry: dict[str, object] = {
            "file_id": fp.file_id,
            "path": fp.path,
            "source_hash": fp.source_hash,
            "excluded_lines": fp.excluded_lines,
            "lines": [
                {
                    "line": lp.line,
                    "id": lp.id,
                    "type": lp.type,
                    "branch_type": lp.branch_type,
                    "operand_span": (
                        list(lp.operand_span) if lp.operand_span else None
                    ),
                }
                for lp in fp.lines
            ],
        }
        if fp.warning_ignores:
            entry["warning_ignores"] = fp.warning_ignores
        files.append(entry)
    data = {
        "version": plan.version,
        "generated_by": plan.generated_by,
        "files": files,
    }
    atomic_write_text(output_path, json.dumps(data, separators=(",", ":")))


def read_plan_json(path: str) -> CoveragePlan:
    """Deserialize a JSON file to a :class:`CoveragePlan` object.

    Args:
        path: Path to the JSON plan file.

    Returns:
        The deserialized :class:`CoveragePlan`.

    Raises:
        CoveragePlanError: If the file is missing, contains invalid
            JSON, or has a schema mismatch.
    """
    plan_path = Path(path)
    if not plan_path.exists():
        raise CoveragePlanError(f"Plan file not found: {path}")

    try:
        data = json.loads(plan_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CoveragePlanError(f"Invalid JSON in plan file: {exc}") from exc

    return parse_plan_payload(data)


def parse_plan_payload(data: object) -> CoveragePlan:
    """Validate an already-parsed plan payload and build a plan.

    Lets callers that already hold a decoded JSON value (the baseline
    loader, the warm cache path) validate it without a file round-trip
    or a second parse.

    Args:
        data: The decoded plan JSON value.

    Returns:
        The validated :class:`CoveragePlan`.

    Raises:
        CoveragePlanError: If the payload does not match the plan schema.
    """
    if not isinstance(data, dict):
        raise CoveragePlanError("Plan JSON must be a JSON object")

    version = data.get("version")
    if version != PLAN_VERSION:
        raise CoveragePlanError(
            f"Unsupported plan version: {version} (expected {PLAN_VERSION}). "
            "Delete this plan file or re-run gd-tools to regenerate it."
        )

    if "generated_by" not in data:
        raise CoveragePlanError("Missing required field: generated_by")

    if "files" not in data:
        raise CoveragePlanError("Missing required field: files")

    files_data = data["files"]
    if not isinstance(files_data, list):
        raise CoveragePlanError("Plan 'files' field must be a list")

    files: list[FilePlan] = []
    for fdata in files_data:
        if not isinstance(fdata, dict):
            raise CoveragePlanError("Each file entry must be a JSON object")
        for required in ("file_id", "path", "source_hash"):
            if required not in fdata:
                raise CoveragePlanError(
                    f"Missing required field in file entry: {required}"
                )
        lines = [
            LinePlan(
                line=lp["line"],
                id=lp["id"],
                type=lp["type"],
                branch_type=lp.get("branch_type"),
                operand_span=(
                    tuple(span) if (span := lp.get("operand_span")) else None
                ),
            )
            for lp in fdata.get("lines", [])
        ]
        files.append(
            FilePlan(
                file_id=fdata["file_id"],
                path=fdata["path"],
                source_hash=fdata["source_hash"],
                lines=lines,
                excluded_lines=fdata.get("excluded_lines", []),
                warning_ignores=fdata.get("warning_ignores", []),
            )
        )

    return CoveragePlan(
        version=data["version"],
        generated_by=data["generated_by"],
        files=files,
    )


# --- AST Parsing (FR-3) ---


def parse_gdscript(source: str) -> Tree:
    """Parse GDScript source and return a Lark AST tree with metadata.

    Args:
        source: Raw GDScript source code.

    Returns:
        A Lark :class:`~lark.Tree` with line metadata enabled.
    """
    return gd_parser.parse(source, gather_metadata=True)


# --- Exclusion annotations (Track 30) ---

ANNOTATION_TOKEN = "# gd-tools: no cover"

_ANNOTATION_RE = re.compile(r"^gd-tools:\s*no cover(?:\s+(start|end))?$")
_FUNC_DEF_RE = re.compile(r"^\s*(?:static\s+)?func\b")

Annotation = tuple[int, str | None]
"""A (1-based line number, "start" | "end" | None) pair."""


def _scan_annotations(source: str) -> list[Annotation]:
    """Scan source lines for ``# gd-tools: no cover`` comment annotations.

    Only real comments match: text inside single- or triple-quoted
    string literals is skipped by a lightweight per-line lexer.

    Args:
        source: Raw GDScript source code.

    Returns:
        Annotations in source order as ``(line, kind)`` pairs where
        ``kind`` is ``"start"``, ``"end"``, or ``None`` (line form).
    """
    annotations: list[Annotation] = []
    in_triple: str | None = None

    for lineno, raw in enumerate(source.splitlines(), 1):
        text = raw
        if in_triple is not None:
            end_idx = text.find(in_triple)
            if end_idx == -1:
                continue
            text = text[end_idx + len(in_triple) :]
            in_triple = None

        comment: str | None = None
        i = 0
        while i < len(text):
            ch = text[i]
            if text.startswith('"""', i) or text.startswith("'''", i):
                closer = text[i : i + 3]
                j = text.find(closer, i + 3)
                if j == -1:
                    in_triple = closer
                    break
                i = j + 3
                continue
            if ch in ('"', "'"):
                i += 1
                closed = False
                while i < len(text):
                    if text[i] == "\\":
                        i += 2
                        continue
                    if text[i] == ch:
                        i += 1
                        closed = True
                        break
                    i += 1
                if not closed:
                    break
                continue
            if ch == "#":
                comment = text[i + 1 :]
                break
            i += 1

        if comment is None:
            continue
        match = _ANNOTATION_RE.match(comment.strip())
        if match:
            annotations.append((lineno, match.group(1)))

    return annotations


def _func_span_end(lines: list[str], def_idx: int) -> int:
    """Return the last 1-based line of the function whose def is at ``def_idx``.

    A function body spans every subsequent non-blank line indented
    deeper than the ``func`` definition line. Blank lines do not
    extend the span.

    Args:
        lines: Source lines (0-indexed list).
        def_idx: 0-based index of the ``func`` definition line.

    Returns:
        The last body line as a 1-based line number (the def line
        itself when the body is empty).
    """
    def_indent = len(lines[def_idx]) - len(lines[def_idx].lstrip())
    end = def_idx
    for j in range(def_idx + 1, len(lines)):
        stripped = lines[j].strip()
        if not stripped:
            continue
        indent = len(lines[j]) - len(lines[j].lstrip())
        if indent <= def_indent:
            break
        end = j
    return end + 1


def find_excluded_lines(source: str) -> tuple[list[int], list[str]]:
    """Resolve ``# gd-tools: no cover`` annotations to excluded line numbers.

    Semantics are flat (first-match, no nesting):

    - An annotation (line or ``start`` form) on a ``func`` definition
      line excludes the entire function body.
    - ``start`` opens a block closed by the first matching ``end``;
      a nested ``start`` is ignored with a warning, a ``start`` with
      no ``end`` excludes to end of file with a warning, and a stray
      ``end`` is ignored with a warning.
    - Otherwise the annotation excludes its own line only.

    Args:
        source: Raw GDScript source code.

    Returns:
        A tuple of (sorted 1-based excluded line numbers, warning
        messages without file context).
    """
    if "gd-tools:" not in source:
        return [], []

    lines = source.splitlines()
    annotations = _scan_annotations(source)

    func_spans: dict[int, int] = {}
    for idx, text in enumerate(lines):
        if _FUNC_DEF_RE.match(text):
            func_spans[idx + 1] = _func_span_end(lines, idx)

    excluded: set[int] = set()
    consumed: set[int] = set()
    warnings: list[str] = []

    # Function-level exclusions take precedence and are handled first.
    for lineno, kind in annotations:
        if lineno in func_spans and kind in (None, "start"):
            excluded.update(range(lineno, func_spans[lineno] + 1))
            consumed.add(lineno)

    open_start: int | None = None
    for lineno, kind in annotations:
        if lineno in consumed or lineno in excluded:
            continue
        if kind == "start":
            if open_start is None:
                open_start = lineno
            else:
                warnings.append(
                    f"line {lineno}: nested '{ANNOTATION_TOKEN} start' ignored"
                )
        elif kind == "end":
            if open_start is not None:
                excluded.update(range(open_start, lineno + 1))
                open_start = None
            else:
                warnings.append(
                    f"line {lineno}: '{ANNOTATION_TOKEN} end' without "
                    "matching start ignored"
                )
        else:
            excluded.add(lineno)

    if open_start is not None:
        warnings.append(
            f"line {open_start}: unterminated '{ANNOTATION_TOKEN} start' "
            "- excluding to end of file"
        )
        excluded.update(range(open_start, len(lines) + 1))

    return sorted(excluded), warnings


# --- Coverage Visitor (FR-2, FR-3) ---

#: AST node names tracked as statements.
STATEMENT_NODES = frozenset(
    {
        "expr_stmt",
        "return_stmt",
        "func_var_assigned",
        "func_var_typed_assgnd",
        "func_var_inf",
        "break_stmt",
        "continue_stmt",
    }
)

#: AST node names for control-flow statements. These are not tracked as
#: statements themselves, but each begins with a keyword, so its line is a legal
#: tracker insertion point and may anchor a ternary found in its header.
STATEMENT_HEADER_NODES = frozenset(
    {
        "if_stmt",
        "while_stmt",
        "for_stmt",
        "for_stmt_typed",
        "match_stmt",
    }
)

#: Every node whose line may serve as a tracker insertion point: a ternary is
#: anchored to the nearest enclosing node in this set. Class-body initializers
#: (``var x = ...`` inside a ``class``) are deliberately absent -- no statement
#: node encloses them and their line is not a legal insertion point.
ANCHOR_NODES = STATEMENT_NODES | STATEMENT_HEADER_NODES


#: AST node names for class-level member variable declarations. A point
#: recorded on a member declaration's own line would have its tracker
#: injected into the class body, where GDScript permits no statement, so
#: those lines are never legal insertion points.
CLASS_MEMBER_NODES = frozenset({"class_var_stmt", "static_class_var_stmt"})


def _collect_illegal_lines(root: Tree) -> set[int]:
    """Collect the lines on which no tracker call may be injected.

    The collector inserts each tracker as its own line immediately *before*
    the recorded line, so a recorded line must be one where a statement may
    begin. Two AST contexts violate that:

    - A class-member declaration line (``class_var_stmt`` and its
      ``static`` wrapper). Statements squash onto such lines when a lambda
      body is written inline, and injecting before the line would place a
      statement into the class body.
    - Any line within a function signature span (``func_header``), including
      multi-line signatures. A lambda in a default parameter squashes its
      body statement onto a signature line.

    Args:
        root: Root of the parsed GDScript AST.

    Returns:
        Set of 1-indexed line numbers where a tracker may not be injected.
    """
    illegal: set[int] = set()

    def walk(node: Tree) -> None:
        if node.data in CLASS_MEMBER_NODES:
            illegal.add(node.meta.line)
        elif node.data == "func_header":
            end_line = getattr(node.meta, "end_line", None) or node.meta.line
            illegal.update(range(node.meta.line, end_line + 1))
        for child in node.children:
            if isinstance(child, Tree):
                walk(child)

    walk(root)
    return illegal


def _collect_continuation_lines(source: str) -> set[int]:
    """Collect the lines that continue an expression from a previous line.

    A tracker is injected as its own line immediately before the recorded
    line, so the recorded line must be one where a statement may begin.
    Two textual contexts violate that regardless of AST shape:

    - A line whose start sits inside a bracket opened on an earlier line
      (the line continues a multi-line expression).
    - A line whose previous line ends with a backslash continuation.

    Both are detected by a small lexer that tracks bracket depth across
    lines while skipping string literals (including triple-quoted ones)
    and comments. A comment line ending in a backslash is over-marked:
    the point is dropped rather than mis-injected, which errs on the safe
    side.

    Args:
        source: Full GDScript source text.

    Returns:
        Set of 1-indexed line numbers where a tracker may not be injected.
    """
    illegal: set[int] = set()
    depth = 0
    quote: str | None = None
    escaped = False
    line = 1
    i = 0
    n = len(source)
    while i < n:
        ch = source[i]
        if quote is not None:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                quote = None
            i += 1
            continue
        if ch in "\"'":
            triple = ch * 3
            if source[i : i + 3] == triple:
                end = source.find(triple, i + 3)
                if end == -1:
                    break
                line += source.count("\n", i, end + 3)
                i = end + 3
                continue
            quote = ch
            i += 1
            continue
        if ch == "#":
            while i < n and source[i] != "\n":
                i += 1
            continue
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(depth - 1, 0)
        elif ch == "\n":
            ends_backslash = i > 0 and source[i - 1] == "\\"
            if depth > 0 or ends_backslash:
                illegal.add(line + 1)
            line += 1
        i += 1
    return illegal


#: AST node names for boolean short-circuit operators (``and``/``or``).
#: gdtoolkit emits the ``asless_`` variants when the operator expression
#: appears in a comparison-less context (e.g. ``a or b and c`` nests an
#: ``asless_and_test`` inside the ``or_test``).
BOOL_OPERATOR_NODES = frozenset(
    {
        "and_test",
        "or_test",
        "asless_and_test",
        "asless_or_test",
    }
)

#: AST nodes whose branch points are anchored like ternaries: mapped to the
#: nearest enclosing :data:`ANCHOR_NODES` line. ``assert`` is excluded -- an
#: assert is itself a statement, so its own line is always a legal anchor.
_EXPRESSION_ANCHOR_NODES = frozenset({"test_expr", *BOOL_OPERATOR_NODES})

#: Branch-header nodes whose guard expressions anchor to the branch header
#: line instead of the enclosing statement line: an ``and``/``or`` chain
#: (or ternary) inside an ``elif`` guard anchors to the ``elif`` header,
#: and one inside a ``match`` pattern guard anchors to the case header,
#: rather than the enclosing ``if``/``match`` line. These lines are
#: keyword/case labels rather than statement insertion points, so they
#: stay out of :data:`ANCHOR_NODES`; expression points are span-wrapped
#: (never line-injected), so the header line is their correct anchor.
BRANCH_GUARD_ANCHOR_NODES = frozenset(
    {"elif_branch", "match_branch", "guarded_match_branch"}
)


def _map_expression_anchors(root: Tree) -> dict[int, int]:
    """Map ``id()`` of each ternary or boolean-operator node to its anchor
    line.

    An expression branch point is only instrumentable when recorded at a
    line where a statement may begin, so it is anchored to the nearest
    enclosing node in :data:`ANCHOR_NODES`. An expression inside an
    ``elif`` guard or a ``match`` pattern guard anchors to that branch
    header's line instead (see :data:`BRANCH_GUARD_ANCHOR_NODES`). An
    expression with no such node
    -- one inside a class-level initializer or a default parameter value --
    has no legal insertion point and is not tracked.

    A recursive walk is required rather than the flat bottom-up visitor:
    :meth:`lark.visitors.Visitor.visit` exposes no ancestry, so a ternary
    encountered in a class-level ``const`` initializer would otherwise be
    attributed to whichever statement happened to be visited next -- for
    example a ``print()`` several lines later in the file.

    Keys are object identities valid only for the duration of a single
    traversal, so the map must be built and consumed within one
    :meth:`CoverageVisitor.visit` call.

    Args:
        root: Root of the parsed GDScript AST.

    Returns:
        Mapping from ``id()`` of each ternary or boolean-operator node to
        its anchor line, containing only anchorable expressions.
    """
    anchors: dict[int, int] = {}

    def walk(node: Tree, enclosing: int | None) -> None:
        if node.data in ANCHOR_NODES or node.data in BRANCH_GUARD_ANCHOR_NODES:
            enclosing = node.meta.line
        if node.data in _EXPRESSION_ANCHOR_NODES and enclosing is not None:
            anchors[id(node)] = enclosing
        for child in node.children:
            if isinstance(child, Tree):
                walk(child, enclosing)

    walk(root, None)
    return anchors


def _node_span(node: Tree | Token) -> tuple[int, int, int, int]:
    """Return the source span of an AST node or token.

    Works uniformly for lark trees (``meta`` attributes) and tokens
    (direct attributes), which ternary operands may be either of. Lines
    and columns are 1-based; the end position is exclusive.

    Args:
        node: A lark ``Tree`` or ``Token``.

    Returns:
        A ``(start_line, start_col, end_line, end_col)`` tuple.
    """
    if isinstance(node, Tree):
        meta = node.meta
        return (meta.line, meta.column, meta.end_line, meta.end_column)
    return (node.line, node.column, node.end_line, node.end_column)


def _span_contains(
    outer: tuple[int, int, int, int],
    inner: tuple[int, int, int, int],
) -> bool:
    """Return whether span ``inner`` lies entirely within span ``outer``.

    Spans are ``(start_line, start_col, end_line, end_col)`` tuples with
    1-based lines and columns and an exclusive end.
    """
    o_sl, o_sc, o_el, o_ec = outer
    i_sl, i_sc, i_el, i_ec = inner
    starts_inside = i_sl > o_sl or (i_sl == o_sl and i_sc >= o_sc)
    ends_inside = i_el < o_el or (i_el == o_el and i_ec <= o_ec)
    return starts_inside and ends_inside


class CoverageVisitor(Visitor):
    """Lark AST visitor that identifies trackable statements and branches.

    Walks the parsed GDScript AST and collects :class:`LinePlan` entries
    for each trackable statement and branch point.

    Attributes:
        points: List of collected trackable points.
        warning_ignores: Statement annotations the collector must inline
            for the instrumented source to compile (see
            :meth:`func_var_inf`).
    """

    def __init__(
        self,
        excluded_lines: set[int] | None = None,
        source: str | None = None,
    ) -> None:
        self.points: list[LinePlan] = []
        self.warning_ignores: list[dict[str, str | int]] = []
        self._next_id: int = 0
        self._excluded_lines = excluded_lines or set()
        self._source = source
        self._expression_anchors: dict[int, int] = {}
        self._illegal_lines: set[int] = set()
        self._operand_spans_by_start: dict[
            int, list[tuple[int, int, int, int]]
        ] = {}

    def visit(self, tree: Tree) -> Tree:
        """Resolve expression anchors and illegal lines, then walk bottom-up.

        :meth:`visit` is overridden so that anchor resolution cannot be
        bypassed by a caller that only invokes ``visit()``, which is how
        :func:`generate_plan` drives this visitor.
        """
        self._expression_anchors = _map_expression_anchors(tree)
        self._illegal_lines = _collect_illegal_lines(tree)
        if self._source is not None:
            self._illegal_lines |= _collect_continuation_lines(self._source)
        return super().visit(tree)

    def _add_point(
        self,
        tree: Tree,
        point_type: str,
        branch_type: str | None = None,
        line: int | None = None,
        operand_span: tuple[int, int, int, int] | None = None,
    ) -> None:
        """Extract line number and append a new :class:`LinePlan`.

        Args:
            tree: The AST node being tracked.
            point_type: Either "statement", "branch", or "site".
            branch_type: Branch type string if ``point_type`` is
                "branch" or "site", otherwise ``None``.
            line: Explicit 1-indexed line to record, or ``None`` to use
                the node's own line. Used by ternary branches, which are
                anchored to their enclosing statement. The exclusion
                check applies to whichever line is recorded.
            operand_span: Source span of the tracked expression, for
                ternary branch points (see :class:`LinePlan`).
                Points on lines where no tracker may be injected (class
                member declaration lines, function signature spans) are
                dropped silently rather than recorded.
        """
        resolved_line = line if line is not None else tree.meta.line
        if (
            resolved_line in self._excluded_lines
            or resolved_line in self._illegal_lines
        ):
            return
        self.points.append(
            LinePlan(
                line=resolved_line,
                id=self._next_id,
                type=point_type,
                branch_type=branch_type,
                operand_span=operand_span,
            )
        )
        if operand_span is not None:
            self._operand_spans_by_start.setdefault(operand_span[0], []).append(
                operand_span
            )
        self._next_id += 1

    # --- Statement methods ---

    def expr_stmt(self, tree: Tree) -> None:
        """Track expression statements."""
        self._add_point(tree, "statement")

    def return_stmt(self, tree: Tree) -> None:
        """Track return statements."""
        self._add_point(tree, "statement")

    def func_var_assigned(self, tree: Tree) -> None:
        """Track inferred-type variable assignments in functions."""
        self._add_point(tree, "statement")

    def func_var_typed_assgnd(self, tree: Tree) -> None:
        """Track typed variable assignments in functions."""
        self._add_point(tree, "statement")

    def func_var_inf(self, tree: Tree) -> None:
        """Track ``:=`` inferred-type variable assignments.

        When the initializer contains a span-wrapped operand (a ternary
        arm or boolop operand), the value-preserving wrapper returns
        ``Variant`` and the whole initializer becomes statically
        ``Variant``. Godot 4.x treats ``INFERENCE_ON_VARIANT`` as an
        error by default, so such statements are recorded in
        :attr:`warning_ignores` and the collector annotates them with
        ``@warning_ignore("inference_on_variant")``.

        Runs bottom-up, so operand points from the initializer subtree
        are already recorded when this handler fires. Untyped ``var x =
        ...`` assignments (:meth:`func_var_assigned`) need no
        annotation: Godot warns only for ``:=`` inference (verified
        against Godot 4.7.2).
        """
        self._add_point(tree, "statement")
        statement_span = _node_span(tree)
        start_line, end_line = statement_span[0], statement_span[2]
        has_wrapped_operand = any(
            _span_contains(statement_span, span)
            for line_no in range(start_line, end_line + 1)
            for span in self._operand_spans_by_start.get(line_no, ())
        )
        if has_wrapped_operand:
            self.warning_ignores.append(
                {
                    "line": tree.meta.line,
                    "warning": "inference_on_variant",
                }
            )

    def break_stmt(self, tree: Tree) -> None:
        """Track break statements."""
        self._add_point(tree, "statement")

    def continue_stmt(self, tree: Tree) -> None:
        """Track continue statements."""
        self._add_point(tree, "statement")

    # --- Branch methods ---

    def if_branch(self, tree: Tree) -> None:
        """Track if branch as ``if_true``."""
        self._add_point(tree, "branch", "if_true")

    def elif_branch(self, tree: Tree) -> None:
        """Track elif branch as ``elif_true``."""
        self._add_point(tree, "branch", "elif_true")

    def else_branch(self, tree: Tree) -> None:
        """Track else branch as ``if_false``."""
        self._add_point(tree, "branch", "if_false")

    def while_stmt(self, tree: Tree) -> None:
        """Track while loop body."""
        self._add_point(tree, "branch", "loop_body")

    def for_stmt(self, tree: Tree) -> None:
        """Track for loop body."""
        self._add_point(tree, "branch", "loop_body")

    def for_stmt_typed(self, tree: Tree) -> None:
        """Track typed for loop body."""
        self._add_point(tree, "branch", "loop_body")

    def match_branch(self, tree: Tree) -> None:
        """Track each match case as ``match_case``."""
        self._add_point(tree, "branch", "match_case")

    def guarded_match_branch(self, tree: Tree) -> None:
        """Track each guarded match case as ``match_case``."""
        self._add_point(tree, "branch", "match_case")

    def test_expr(self, tree: Tree) -> None:
        """Track ternary expression branches (true and false values).

        The ``test_expr`` AST node materializes exclusively for ternary
        expressions (``value_if_true if cond else value_if_false``). Both
        value-branches are tracked as separate branch points.

        Both points are anchored to the nearest enclosing node whose line is a
        legal tracker insertion point (see :data:`ANCHOR_NODES`), rather than
        the ternary's own line. A tracker call is injected *before* the planned
        line, so a ternary may only be planned on a line where a statement can
        begin. ``test_expr`` is the one tracked node whose first token is an
        arbitrary operand rather than a keyword, so its own line is only a
        statement boundary by coincidence. A ternary nested in a multi-line
        parenthesized expression would otherwise be planned on a continuation
        line and injected inside the open bracket.

        A ternary with no enclosing anchor node -- one inside a class-level
        ``const``/``var`` initializer, a ``@export`` initializer, or a default
        parameter value -- has no legal insertion point at all and is not
        tracked.
        """
        anchor = self._expression_anchors.get(id(tree))
        if anchor is None:
            return
        self._add_point(
            tree,
            "branch",
            "ternary_true",
            line=anchor,
            operand_span=_node_span(tree.children[0]),
        )
        self._add_point(
            tree,
            "branch",
            "ternary_false",
            line=anchor,
            operand_span=_node_span(tree.children[4]),
        )

    # --- Expression methods ---

    def and_test(self, tree: Tree) -> None:
        """Track ``and`` short-circuit branches."""
        self._add_boolop_points(tree, "and")

    def or_test(self, tree: Tree) -> None:
        """Track ``or`` short-circuit branches."""
        self._add_boolop_points(tree, "or")

    def asless_and_test(self, tree: Tree) -> None:
        """Track ``and`` short-circuit branches in ``asless`` position."""
        self._add_boolop_points(tree, "and")

    def asless_or_test(self, tree: Tree) -> None:
        """Track ``or`` short-circuit branches in ``asless`` position."""
        self._add_boolop_points(tree, "or")

    def standalone_call(self, tree: Tree) -> None:
        """Track ``assert(cond)`` pass/fail branches.

        gdtoolkit parses ``assert(cond)`` as a ``standalone_call`` whose
        first child is the ``assert`` token, followed by the condition and
        the optional message argument. Both arms share the condition's
        source span: the collector wraps the span once with a value-aware
        call that records exactly one arm per evaluation.

        The paren-less form ``assert cond`` is not handled -- gdtoolkit
        cannot parse it, so such files are skipped during plan generation
        with a warning before this visitor ever sees them.

        An assert is itself a statement, so its own line is a legal tracker
        insertion point and no anchor lookup is needed. An assert nested in
        a multi-line parenthesized expression is span-wrapped (never
        line-injected), so its recorded line only drives reporting.
        """
        children = tree.children
        if len(children) < 2:
            return
        first = children[0]
        if not isinstance(first, Token) or first.value != "assert":
            return
        span = _node_span(children[1])
        self._add_point(tree, "branch", "assert_true", operand_span=span)
        self._add_point(tree, "branch", "assert_false", operand_span=span)

    def _add_boolop_points(self, tree: Tree, operator: str) -> None:
        """Track one boolean operator node as site/right/short points.

        Short-circuit semantics mean the right operand may never evaluate:
        the ``<op>_right`` point carries the right operand's span so the
        collector can count actual evaluations with a value-preserving
        wrapper, while the ``<op>_site`` point carries the whole operator
        expression's span. The ``<op>_site`` point uses ``type="site"``
        (not ``"branch"``) so branch metrics measure conditional outcomes
        only; ``<op>_right`` and ``<op>_short`` remain ``"branch"`` points.
        The ``<op>_short`` point has no span -- the collector derives its
        hits as ``site - right`` for the first chain link, then
        ``right_{k-1} - right_k`` (never line-injected, since the
        short-circuit path executes no source text of its own).

        Points are anchored to the nearest enclosing node whose line is a
        legal tracker insertion point (see :data:`ANCHOR_NODES`), matching
        the ternary scheme; an operator with no enclosing anchor node --
        one inside a class-level initializer or a default parameter value
        -- is not tracked.

        Args:
            tree: The ``and``/``or`` operator AST node.
            operator: Either ``"and"`` or ``"or"``; prefixes the branch
                type of each emitted point.
        """
        anchor = self._expression_anchors.get(id(tree))
        if anchor is None:
            return
        self._add_point(
            tree,
            "site",
            f"{operator}_site",
            line=anchor,
            operand_span=_node_span(tree),
        )
        # gdtoolkit flattens operator chains into a single node whose
        # children alternate operand, operator token, operand, ... so the
        # right operands sit at even child indices >= 2.
        for index in range(2, len(tree.children), 2):
            operand = tree.children[index]
            self._add_point(
                tree,
                "branch",
                f"{operator}_right",
                line=anchor,
                operand_span=_node_span(operand),
            )
            self._add_point(tree, "branch", f"{operator}_short", line=anchor)


# --- Plan Generation (FR-4, FR-6) ---


def generate_plan(
    project_root: str,
    exclude_dirs: list[str] | None = None,
    test_dirs: list[str] | None = None,
    *,
    jobs: int | None = None,
) -> CoveragePlan:
    """Generate a coverage plan for a Godot project.

    Discovers all ``.gd`` files in ``project_root``, parses each one,
    runs :class:`CoverageVisitor` to identify trackable points, and
    assembles a :class:`CoveragePlan` with sequential ``file_id`` values.

    Args:
        project_root: Root directory of the Godot project.
        exclude_dirs: Directories to exclude from discovery.
            Defaults to :data:`~gd_tools.config.DEFAULT_EXCLUDES`.
        test_dirs: Directories whose files should be excluded from
            coverage targets. Defaults to ``["test", "tests"]``.
        jobs: Number of parallel workers. ``1`` runs serially; defaults
            to ``min(8, os.cpu_count())``. Must be at least 1.

    Returns:
        A :class:`CoveragePlan` with one :class:`FilePlan` per
        discovered file that has trackable points. Files that yield no
        points (declaration- or data-only modules) are skipped with a
        visible warning instead of becoming silent omissions.

    Raises:
        ValueError: If ``jobs`` is less than 1.
    """
    if jobs is None:
        jobs = _DEFAULT_JOBS
    if jobs < 1:
        raise ValueError("jobs must be at least 1")

    if exclude_dirs is None:
        from gd_tools.config import DEFAULT_EXCLUDES

        exclude_dirs = DEFAULT_EXCLUDES.copy()

    if test_dirs is None:
        test_dirs = ["test", "tests"]

    gd_files = _discover_files(project_root, exclude_dirs, test_dirs)
    parsed_files = _parse_files_in_order(gd_files, project_root, jobs)

    file_plans: list[FilePlan] = []
    console = Console()
    stderr_console = Console(file=sys.stderr, soft_wrap=True)
    for file_id, parsed in enumerate(parsed_files):
        _emit_plan_warnings(parsed, console, stderr_console)
        if parsed.file_plan is not None:
            parsed.file_plan.file_id = file_id
            file_plans.append(parsed.file_plan)

    return CoveragePlan(
        version=PLAN_VERSION,
        generated_by="gd-tools",
        files=file_plans,
    )


# --- Plan Caching (Track 37 / FR-1) ---

PLAN_META_VERSION = 1
"""Schema version of the ``plan.meta.json`` sidecar."""

_FILE_TRACKED = "tracked"
_FILE_SYNTAX_SKIP = "syntax_skip"
_FILE_EMPTY_SKIP = "empty_skip"
_FILE_SKIPPED = "skipped"


@dataclass
class _FileMetaEntry:
    """Cached verification state for one discovered ``.gd`` file.

    ``(mtime_ns, size)`` is the fast check; ``sha256`` is the
    authoritative verification used when the fast check differs (for
    example after ``touch`` or ``git checkout``). ``status`` records
    whether the file produced a tracked :class:`FilePlan` or was
    skipped, so skipped files are not re-parsed on later cache hits.
    """

    mtime_ns: int
    size: int
    sha256: str
    status: str

    def to_json(self) -> dict[str, object]:
        """Return the JSON-serializable representation of this entry."""
        return {
            "mtime_ns": self.mtime_ns,
            "size": self.size,
            "sha256": self.sha256,
            "status": self.status,
        }

    @classmethod
    def from_json(cls, data: object) -> _FileMetaEntry | None:
        """Parse a metadata entry, returning ``None`` when malformed."""
        if not isinstance(data, dict):
            return None
        mtime_ns = data.get("mtime_ns")
        size = data.get("size")
        sha256 = data.get("sha256")
        status = data.get("status")
        if (
            not isinstance(mtime_ns, int)
            or not isinstance(size, int)
            or not isinstance(sha256, str)
            or not isinstance(status, str)
        ):
            return None
        return cls(mtime_ns, size, sha256, status)


@lru_cache(maxsize=1)
def _tool_versions() -> tuple[str, str]:
    """Return the ``gd-tools`` and ``gdtoolkit`` versions for invalidation.

    The result is cached for the process so repeated file processing
    does not re-query distribution metadata. Call
    ``_tool_versions.cache_clear()`` to reset the process-local cache
    (used by tests).

    Returns:
        A ``(gd_tools_version, gdtoolkit_version)`` pair. The gdtoolkit
        version is ``"unknown"`` when the distribution metadata is
        unavailable, so the value is still a stable cache key.
    """
    try:
        gdtoolkit_version = importlib.metadata.version("gdtoolkit")
    except importlib.metadata.PackageNotFoundError:
        gdtoolkit_version = "unknown"
    return __version__, gdtoolkit_version


def _discover_files(
    project_root: str,
    exclude_dirs: list[str],
    test_dirs: list[str],
) -> list[str]:
    """Discover candidate ``.gd`` files, pruning test directories in-walk.

    Bare test-directory names are passed to discovery as excludes so
    ``os.walk`` prunes those subtrees instead of descending and
    filtering afterwards. The post-filter still runs to preserve the
    existing component-match semantics for every entry.
    """
    bare_test_dirs = [
        td for td in test_dirs if "/" not in td and "\\" not in td
    ]
    gd_files = discover_gd_files(
        project_root, excludes=[*exclude_dirs, *bare_test_dirs]
    )
    return [
        f
        for f in gd_files
        if not any(td in PurePath(f).parts for td in test_dirs)
    ]


def _res_path(gd_file: str, project_root: str) -> str:
    """Return the ``res://`` path of ``gd_file`` relative to the project."""
    rel = Path(gd_file).relative_to(project_root)
    return "res://" + str(rel).replace("\\", "/")


def _source_hash(source: str) -> str:
    """Return the ``sha256:``-prefixed hash of GDScript ``source``."""
    return "sha256:" + hashlib.sha256(source.encode("utf-8")).hexdigest()


def _file_state(path: str) -> tuple[int, int] | None:
    """Return ``(st_mtime_ns, st_size)`` for ``path``, or ``None`` on error."""
    try:
        stat = Path(path).stat()
    except OSError:
        return None
    return stat.st_mtime_ns, stat.st_size


def _meta_path_for(cache_path: str) -> Path:
    """Return the ``plan.meta.json`` sidecar path for ``cache_path``."""
    return Path(cache_path).with_name("plan.meta.json")


def _build_meta(
    exclude_dirs: list[str],
    test_dirs: list[str],
    files: dict[str, dict[str, object]],
) -> dict[str, object]:
    """Assemble the sidecar payload with current tool/config identity."""
    gd_version, gdtoolkit_version = _tool_versions()
    return {
        "meta_version": PLAN_META_VERSION,
        "plan_version": PLAN_VERSION,
        "gd_tools_version": gd_version,
        "gdtoolkit_version": gdtoolkit_version,
        "exclude_dirs": list(exclude_dirs),
        "test_dirs": list(test_dirs),
        "files": files,
    }


def _read_meta(path: Path | None) -> dict[str, object] | None:
    """Read the sidecar, returning ``None`` when missing or corrupt."""
    if path is None:
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if (
        not isinstance(data, dict)
        or data.get("meta_version") != PLAN_META_VERSION
        or not isinstance(data.get("files"), dict)
    ):
        return None
    return data


def _write_meta(path: Path | None, meta: dict[str, object]) -> None:
    """Atomically write the sidecar, failing open on write errors."""
    if path is None:
        return
    try:
        atomic_write_text(path, json.dumps(meta, indent=2, sort_keys=True))
    except OSError:
        pass


def _meta_is_valid(
    meta: dict[str, object],
    exclude_dirs: list[str],
    test_dirs: list[str],
) -> bool:
    """Check that the sidecar's tool/config identity still applies."""
    gd_version, gdtoolkit_version = _tool_versions()
    return (
        meta.get("plan_version") == PLAN_VERSION
        and meta.get("gd_tools_version") == gd_version
        and meta.get("gdtoolkit_version") == gdtoolkit_version
        and meta.get("exclude_dirs") == list(exclude_dirs)
        and meta.get("test_dirs") == list(test_dirs)
    )


_DEFAULT_JOBS = min(8, os.cpu_count() or 1)
"""Default worker count for coverage plan parsing."""

_PROCESS_POOL_MIN_FILES = 4
"""Minimum files needing parsing before dispatching to process workers."""

_PROCESS_POOL_MIN_TOTAL_BYTES = 32 * 1024
"""Minimum total source bytes needed to amortize process startup overhead."""


@dataclass
class _ParsedPlanFile:
    """Picklable parse result for one file, emitted by workers or serially."""

    file_plan: FilePlan | None
    mtime_ns: int
    size: int
    source_hash: str
    status: str
    console_warnings: list[str] = field(default_factory=list)
    stderr_warnings: list[str] = field(default_factory=list)


def _worker_init() -> None:
    """Import gdtoolkit once per worker process before tasks run."""
    import gdtoolkit.parser  # noqa: F401


def _create_process_executor(max_workers: int) -> ProcessPoolExecutor:
    """Create the plan process pool (patched by tests to avoid spawning)."""
    return ProcessPoolExecutor(
        max_workers=max_workers,
        initializer=_worker_init,
    )


def _chunk_files(files: list[str], chunks: int) -> list[list[str]]:
    """Split files into ``chunks`` contiguous, near-even groups."""
    if not files:
        return []
    chunks = max(1, min(chunks, len(files)))
    size, remainder = divmod(len(files), chunks)
    grouped: list[list[str]] = []
    start = 0
    for index in range(chunks):
        end = start + size + (1 if index < remainder else 0)
        grouped.append(files[start:end])
        start = end
    return grouped


def _parse_file_for_plan(gd_file: str, project_root: str) -> _ParsedPlanFile:
    """Parse one file and collect warnings without touching a console."""
    source = Path(gd_file).read_text(encoding="utf-8")
    sha256 = _source_hash(source)
    state = _file_state(gd_file)
    if state is None:
        mtime_ns, size = 0, len(source.encode("utf-8"))
    else:
        mtime_ns, size = state

    try:
        tree = parse_gdscript(source)
        excluded, warnings = find_excluded_lines(source)
        visitor = CoverageVisitor(excluded_lines=set(excluded), source=source)
        visitor.visit(tree)
    except LarkError:
        message = (
            f"[yellow]Warning: Skipping '{gd_file}' — "
            "syntax error prevents coverage parsing.[/yellow]"
        )
        return _ParsedPlanFile(
            None,
            mtime_ns,
            size,
            sha256,
            _FILE_SYNTAX_SKIP,
            [message],
            [],
        )

    stderr_warnings = [
        f"[yellow]Warning: '{gd_file}' {warning}[/yellow]"
        for warning in warnings
    ]
    if not visitor.points:
        message = (
            f"[yellow]Warning: Skipping '{gd_file}' — "
            "no trackable coverage points.[/yellow]"
        )
        return _ParsedPlanFile(
            None,
            mtime_ns,
            size,
            sha256,
            _FILE_EMPTY_SKIP,
            [message],
            stderr_warnings,
        )

    return _ParsedPlanFile(
        FilePlan(
            file_id=0,
            path=_res_path(gd_file, project_root),
            source_hash=sha256,
            lines=visitor.points,
            excluded_lines=excluded,
            warning_ignores=visitor.warning_ignores,
        ),
        mtime_ns,
        size,
        sha256,
        _FILE_TRACKED,
        [],
        stderr_warnings,
    )


def _emit_plan_warnings(
    parsed: _ParsedPlanFile,
    console: Console,
    stderr_console: Console,
) -> None:
    """Print a parsed file's warnings in the original serial order."""
    for warning in parsed.stderr_warnings:
        stderr_console.print(warning)
    for warning in parsed.console_warnings:
        console.print(warning)


def _parse_plan_chunk(args: tuple[str, list[str]]) -> list[_ParsedPlanFile]:
    """Parse one chunk of files inside a worker process."""
    project_root, files = args
    return [_parse_file_for_plan(gd_file, project_root) for gd_file in files]


def _total_file_bytes(gd_files: list[str]) -> int:
    """Return the total byte size of files, treating stat errors as zero."""
    total = 0
    for gd_file in gd_files:
        try:
            total += Path(gd_file).stat().st_size
        except OSError:
            continue
    return total


def _should_use_process_pool(gd_files: list[str], jobs: int) -> bool:
    """Return True when pending plan files justify process workers."""
    return (
        jobs > 1
        and len(gd_files) >= _PROCESS_POOL_MIN_FILES
        and _total_file_bytes(gd_files) >= _PROCESS_POOL_MIN_TOTAL_BYTES
    )


def _parse_files_in_order(
    gd_files: list[str], project_root: str, jobs: int
) -> list[_ParsedPlanFile]:
    """Parse files serially or across process chunks in discovery order."""
    if not gd_files:
        return []
    if _should_use_process_pool(gd_files, jobs):
        worker_count = min(jobs, len(gd_files))
        chunks = _chunk_files(gd_files, worker_count)
        tasks = [(project_root, chunk) for chunk in chunks]
        with _create_process_executor(worker_count) as executor:
            chunk_results = list(executor.map(_parse_plan_chunk, tasks))
        results: list[_ParsedPlanFile] = []
        for chunk_result in chunk_results:
            results.extend(chunk_result)
        return results
    return [_parse_file_for_plan(gd_file, project_root) for gd_file in gd_files]


def _process_file(
    gd_file: str,
    project_root: str,
    console: Console,
    stderr_console: Console,
) -> tuple[FilePlan | None, _FileMetaEntry]:
    """Parse one file into a :class:`FilePlan` and its metadata entry.

    Mirrors :func:`generate_plan` per-file semantics, including skipping
    files with syntax errors or no trackable points. The returned
    :class:`FilePlan` has ``file_id=0``; the caller assigns the real
    sequential id from discovery order.
    """
    parsed = _parse_file_for_plan(gd_file, project_root)
    _emit_plan_warnings(parsed, console, stderr_console)
    entry = _FileMetaEntry(
        parsed.mtime_ns, parsed.size, parsed.source_hash, parsed.status
    )
    return parsed.file_plan, entry


def generate_plan_cached(
    project_root: str,
    exclude_dirs: list[str] | None = None,
    test_dirs: list[str] | None = None,
    cache_path: str | None = None,
    use_cache: bool = True,
    *,
    jobs: int | None = None,
) -> tuple[CoveragePlan, CacheStatus]:
    """Generate a coverage plan, reusing a hash-verified cached plan.

    A ``plan.meta.json`` sidecar co-located with ``plan.json`` holds the
    tool/config identity and, for every discovered file, its
    ``(mtime_ns, size)`` fast key, SHA-256 hash and tracked/skipped
    status. On a warm run no file is parsed: matching fast keys are
    trusted, and a changed fast key is verified by hash so a ``touch``
    with unchanged content still hits. On a partial miss only changed
    or newly added files are parsed; unchanged :class:`FilePlan` values
    are reused with sequential ``file_id`` values reassigned from
    discovery order. Missing, corrupt or invalidated sidecars trigger
    one full rebuild that repopulates the sidecar.

    Args:
        project_root: Root directory of the Godot project.
        exclude_dirs: Directories to exclude from discovery.
            Defaults to :data:`~gd_tools.config.DEFAULT_EXCLUDES`.
        test_dirs: Directories whose files should be excluded from
            coverage targets. Defaults to ``["test", "tests"]``.
        cache_path: Path to the cached ``plan.json``. If ``None`` or
            the file does not exist, the cache is always missed.
        use_cache: If ``False``, force full regeneration regardless
            of cache state.
        jobs: Number of parallel workers. ``1`` runs serially; defaults
            to ``min(8, os.cpu_count())``. Must be at least 1.

    Returns:
        A tuple of ``(CoveragePlan, CacheStatus)``. ``CacheStatus.hit``
        is ``True`` when the cached plan was reused; ``reason`` explains
        the outcome (e.g. ``"3 files unchanged"`` or ``"1 changed"``).

    Raises:
        ValueError: If ``jobs`` is less than 1.
    """
    if jobs is None:
        jobs = _DEFAULT_JOBS
    if jobs < 1:
        raise ValueError("jobs must be at least 1")

    if exclude_dirs is None:
        from gd_tools.config import DEFAULT_EXCLUDES

        exclude_dirs = DEFAULT_EXCLUDES.copy()

    if test_dirs is None:
        test_dirs = ["test", "tests"]

    gd_files = _discover_files(project_root, exclude_dirs, test_dirs)
    meta_path = _meta_path_for(cache_path) if cache_path is not None else None

    def rebuild(reason: str) -> tuple[CoveragePlan, CacheStatus]:
        """Regenerate the plan fully and repopulate the sidecar.

        Parses and hashes each discovered source exactly once: the
        per-file parse results already carry the hash, stat data, and
        tracked/skipped status the rebuild needs for the sidecar.
        """
        parsed_files = _parse_files_in_order(gd_files, project_root, jobs)
        console = Console()
        stderr_console = Console(file=sys.stderr, soft_wrap=True)
        file_plans: list[FilePlan] = []
        entries: dict[str, dict[str, object]] = {}
        for file_id, (gd_file, parsed) in enumerate(
            zip(gd_files, parsed_files)
        ):
            _emit_plan_warnings(parsed, console, stderr_console)
            res_path = _res_path(gd_file, project_root)
            status = (
                _FILE_TRACKED if parsed.file_plan is not None else _FILE_SKIPPED
            )
            entries[res_path] = _FileMetaEntry(
                parsed.mtime_ns,
                parsed.size,
                parsed.source_hash,
                status,
            ).to_json()
            if parsed.file_plan is not None:
                parsed.file_plan.file_id = file_id
                file_plans.append(parsed.file_plan)
        plan = CoveragePlan(
            version=PLAN_VERSION,
            generated_by="gd-tools",
            files=file_plans,
        )
        _write_meta(meta_path, _build_meta(exclude_dirs, test_dirs, entries))
        return plan, CacheStatus(hit=False, reason=reason)

    if not use_cache:
        return rebuild("cache disabled")
    if cache_path is None:
        return rebuild("no cache path provided")
    if not Path(cache_path).exists():
        return rebuild("cache file missing")

    try:
        cached_payload = json.loads(
            Path(cache_path).read_text(encoding="utf-8")
        )
    except (OSError, json.JSONDecodeError):
        return rebuild("cache file corrupt or invalid")
    if isinstance(cached_payload, dict) and isinstance(
        cached_payload.get("version"), int
    ):
        cached_version = cached_payload["version"]
        if cached_version != PLAN_VERSION:
            return rebuild(
                "cache plan version outdated "
                f"(found {cached_version}, expected {PLAN_VERSION})"
            )

    try:
        cached_plan = parse_plan_payload(cached_payload)
    except CoveragePlanError:
        return rebuild("cache file corrupt or invalid")

    meta = _read_meta(meta_path)
    if meta is None:
        return rebuild("cache sidecar missing or invalid")
    if not _meta_is_valid(meta, exclude_dirs, test_dirs):
        return rebuild("cache metadata invalidated by version or config change")

    meta_files = meta.get("files")
    if not isinstance(meta_files, dict):
        return rebuild("cache sidecar missing or invalid")

    cached_by_path = {fp.path: fp for fp in cached_plan.files}
    console = Console()
    stderr_console = Console(file=sys.stderr, soft_wrap=True)

    def reusable_for(res_path: str, entry: _FileMetaEntry) -> FilePlan | None:
        """Return a cached plan only when the sidecar vouches for it.

        A stale ``plan.json`` may name a file the sidecar marks skipped, or
        carry a different source hash. Such an entry must not survive a
        fast/SHA hit; the caller re-parses the file instead.
        """
        file_plan = cached_by_path.get(res_path)
        if file_plan is None:
            return None
        if (
            entry.status != _FILE_TRACKED
            or entry.sha256 != file_plan.source_hash
        ):
            return None
        return file_plan

    new_entries: dict[str, dict[str, object]] = {}
    reusable: dict[str, FilePlan] = {}
    plan_changed = False
    meta_changed = False
    touched = False
    added = 0
    deleted = 0
    changed = 0

    pending: list[tuple[str, str]] = []

    current_paths: set[str] = set()
    for gd_file in gd_files:
        res_path = _res_path(gd_file, project_root)
        current_paths.add(res_path)
        state = _file_state(gd_file)
        entry = _FileMetaEntry.from_json(meta_files.get(res_path))

        if entry is None or state is None:
            if entry is None:
                added += 1
            pending.append((res_path, gd_file))
            continue

        mtime_ns, size = state
        if (mtime_ns, size) == (entry.mtime_ns, entry.size):
            # Fast path: no hash, no parse — but the plan entry must
            # still agree with what the sidecar says about this file.
            valid_plan = reusable_for(res_path, entry)
            if valid_plan is None and (
                entry.status == _FILE_TRACKED or res_path in cached_by_path
            ):
                if res_path in cached_by_path:
                    # The plan itself is stale: it must be rewritten
                    # without the unvouched-for entry.
                    plan_changed = True
                changed += 1
                pending.append((res_path, gd_file))
                continue
            new_entries[res_path] = entry.to_json()
            if valid_plan is not None:
                reusable[res_path] = valid_plan
            continue

        try:
            source = Path(gd_file).read_text(encoding="utf-8")
        except OSError:
            pending.append((res_path, gd_file))
            continue
        if _source_hash(source) == entry.sha256:
            # Touch / checkout: content matches, only stat data changed.
            touched = True
            updated = _FileMetaEntry(mtime_ns, size, entry.sha256, entry.status)
            valid_plan = reusable_for(res_path, updated)
            if valid_plan is None and (
                updated.status == _FILE_TRACKED or res_path in cached_by_path
            ):
                changed += 1
                pending.append((res_path, gd_file))
                continue
            new_entries[res_path] = updated.to_json()
            if valid_plan is not None:
                reusable[res_path] = valid_plan
        else:
            changed += 1
            pending.append((res_path, gd_file))

    if pending:
        parsed_pending = _parse_files_in_order(
            [gd_file for _res_path, gd_file in pending], project_root, jobs
        )
        for (res_path, _gd_file), parsed in zip(pending, parsed_pending):
            _emit_plan_warnings(parsed, console, stderr_console)
            entry = _FileMetaEntry(
                parsed.mtime_ns,
                parsed.size,
                parsed.source_hash,
                parsed.status,
            )
            new_entries[res_path] = entry.to_json()
            # A file that changed but remained skipped does not alter the
            # plan, yet its refreshed stat/hash must reach the sidecar.
            meta_changed = True
            if parsed.file_plan is not None:
                plan_changed = True
                reusable[res_path] = parsed.file_plan
            elif res_path in cached_by_path:
                plan_changed = True

    # Check the union: a stale cached plan may still name a file that the
    # sidecar already dropped (for example when a caller refreshed the
    # sidecar but did not write plan.json).
    for res_path in set(meta_files) | set(cached_by_path):
        if res_path not in current_paths:
            deleted += 1
            if res_path in cached_by_path:
                plan_changed = True

    if not plan_changed:
        if meta_changed or touched or set(new_entries) != set(meta_files):
            _write_meta(
                meta_path, _build_meta(exclude_dirs, test_dirs, new_entries)
            )
        return cached_plan, CacheStatus(
            hit=True, reason=f"{len(cached_plan.files)} files unchanged"
        )

    plan_files: list[FilePlan] = []
    for file_id, gd_file in enumerate(gd_files):
        file_plan = reusable.get(_res_path(gd_file, project_root))
        if file_plan is not None:
            file_plan.file_id = file_id
            plan_files.append(file_plan)

    _write_meta(meta_path, _build_meta(exclude_dirs, test_dirs, new_entries))
    parts: list[str] = []
    if added:
        parts.append(f"{added} added")
    if deleted:
        parts.append(f"{deleted} deleted")
    if changed:
        parts.append(f"{changed} changed")
    reason = ", ".join(parts) if parts else "file set changed"
    return (
        CoveragePlan(
            version=PLAN_VERSION, generated_by="gd-tools", files=plan_files
        ),
        CacheStatus(hit=False, reason=reason),
    )


# --- Instrumented-source cache (FR-7) ---


@dataclass
class InstrumentedCacheStatus:
    """Outcome of preparing the instrumented-source cache.

    Attributes:
        hit: ``True`` when a valid existing cache was reused.
        reason: Human-readable explanation of the outcome.
    """

    hit: bool
    reason: str


def instrumented_cache_path(plan_path: str | Path) -> Path:
    """Return the instrumented-source cache path beside a plan file."""
    return Path(plan_path).with_name(INSTRUMENT_CACHE_FILENAME)


def coverage_addon_version(project_root: str | Path) -> str:
    """Return the deployed coverage addon version for a project.

    Reads ``_version.txt`` from the project's coverage addon; falls back
    to the CLI package version when the file is missing or empty.
    """
    version_file = (
        Path(project_root) / "addons" / "gd-tools-coverage" / "_version.txt"
    )
    try:
        version = version_file.read_text(encoding="utf-8").strip()
    except OSError:
        return __version__
    return version or __version__


def _res_to_fs_path(project_root: Path, res_path: str) -> Path:
    """Map a ``res://`` path onto the project filesystem."""
    if res_path.startswith("res://"):
        return project_root / res_path[len("res://") :]
    return project_root / res_path


def _plan_digest(plan: CoveragePlan) -> str:
    """Hash the plan's instrumented surface for cache invalidation."""
    payload = {
        "version": plan.version,
        "files": [
            {
                "file_id": fp.file_id,
                "path": fp.path,
                "source_hash": fp.source_hash,
                "warning_ignores": fp.warning_ignores,
                "lines": [
                    [
                        lp.line,
                        lp.id,
                        lp.type,
                        lp.branch_type,
                        (
                            list(lp.operand_span)
                            if lp.operand_span is not None
                            else None
                        ),
                    ]
                    for lp in fp.lines
                ],
            }
            for fp in plan.files
        ],
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return _source_hash(raw)


# --- GDScript tracker injection port (mirrors coverage_core.gd) ---

_AFTER_LINE_BRANCH_TYPES = frozenset(
    {"match_case", "if_false", "elif_true", "if_true", "loop_body"}
)


def _gd_extract_indent(line: str) -> str:
    """Return leading spaces/tabs of a GDScript line."""
    index = 0
    while index < len(line) and line[index] in (" ", "\t"):
        index += 1
    return line[:index]


def _gd_detect_body_indent(source_lines: list[str], pattern_index: int) -> str:
    """Indent of the first non-empty line after a branch header."""
    index = pattern_index + 1
    while index < len(source_lines):
        line = source_lines[index]
        if line.strip():
            return _gd_extract_indent(line)
        index += 1
    return _gd_extract_indent(source_lines[pattern_index]) + "\t"


def _gd_find_header_end(source_lines: list[str], start_index: int) -> int:
    """Find the 0-based line index holding a header's trailing colon."""
    size = len(source_lines)
    if start_index < 0 or start_index >= size:
        return -1
    depth = 0
    in_single = ""
    in_triple = ""
    escaped = False
    i = start_index
    while i < size:
        line = source_lines[i]
        last_code = ""
        j = 0
        length = len(line)
        while j < length:
            if in_triple:
                if escaped:
                    escaped = False
                    j += 1
                    continue
                if line[j : j + 1] == "\\":
                    escaped = True
                    j += 1
                    continue
                if line[j : j + 3] == in_triple:
                    in_triple = ""
                    j += 3
                    continue
                j += 1
                continue
            if in_single:
                if escaped:
                    escaped = False
                    j += 1
                    continue
                if line[j : j + 1] == "\\":
                    escaped = True
                    j += 1
                    continue
                if line[j : j + 1] == in_single:
                    in_single = ""
                    j += 1
                    continue
                j += 1
                continue
            ch = line[j : j + 1]
            if ch == "#":
                break
            if ch == '"' or ch == "'":
                triple = ch + ch + ch
                if line[j : j + 3] == triple:
                    in_triple = triple
                    escaped = False
                    j += 3
                    continue
                in_single = ch
                escaped = False
                j += 1
                continue
            if ch in ("(", "[", "{"):
                depth += 1
                last_code = ch
                j += 1
                continue
            if ch in (")", "]", "}"):
                depth = max(0, depth - 1)
                last_code = ch
                j += 1
                continue
            if ch == ":":
                if depth == 0:
                    rest = line[j + 1 :].strip()
                    if not rest or rest.startswith("#"):
                        return i
                last_code = ch
                j += 1
                continue
            if ch in (" ", "\t", "\r"):
                j += 1
                continue
            if ch == "\\":
                last_code = ch
                j += 1
                continue
            last_code = ch
            j += 1
        if in_single:
            in_single = ""
            escaped = False
        else:
            escaped = False
        if depth > 0 or last_code == "\\":
            i += 1
            continue
        return -1
    return -1


def _gd_compute_line_offsets(source: str) -> list[int]:
    """Character offset of each source line start, computed once per source."""
    offsets = [0]
    for index, char in enumerate(source):
        if char == "\n":
            offsets.append(index + 1)
    return offsets


def _gd_offset_from_offsets(
    source_length: int,
    line_offsets: list[int],
    line: int,
    col: int,
) -> int:
    """Absolute offset from a precomputed line-offset table, in O(1)."""
    if line < 1 or line > len(line_offsets) or col < 1:
        return -1
    target = line_offsets[line - 1] + (col - 1)
    if target > source_length:
        return -1
    return target


def _gd_offset_of(source: str, line: int, col: int) -> int:
    """Absolute character offset of a 1-based line/column position, or -1."""
    return _gd_offset_from_offsets(
        len(source), _gd_compute_line_offsets(source), line, col
    )


def _gd_append_wrapped_spans(
    source: str,
    file_id: int,
    spans: list[dict[str, object]],
    index: int,
    start_from: int,
    to: int,
    tracker_name: str,
    parts: list[str],
) -> None:
    """Append ``source[start_from:to]`` with ``spans[index..]`` wrapped."""
    cursor = start_from
    i = index
    while i < len(spans):
        span = spans[i]
        start = int(span["start"])
        end = int(span["end"])
        if start >= to or end > to:
            break
        if start < cursor:
            i += 1
            continue
        children: list[dict[str, object]] = []
        j = i + 1
        while j < len(spans) and int(spans[j]["end"]) <= end:
            children.append(spans[j])
            j += 1
        parts.append(source[cursor:start])
        if str(span.get("kind", "ret")) == "bool":
            parts.append(
                f"{tracker_name}.hit_bool({file_id}, "
                f"{int(span['true_id'])}, {int(span['false_id'])}, "
            )
            _gd_append_wrapped_spans(
                source,
                file_id,
                children,
                0,
                start,
                end,
                tracker_name,
                parts,
            )
            parts.append(")")
        else:
            parts.append(
                f"{tracker_name}.hit_ret({file_id}, {int(span['id'])}, "
            )
            _gd_append_wrapped_spans(
                source,
                file_id,
                children,
                0,
                start,
                end,
                tracker_name,
                parts,
            )
            parts.append(")")
        cursor = end
        i = j
    parts.append(source[cursor:to])


def _gd_wrap_spans(
    source: str,
    file_id: int,
    spans: list[dict[str, object]],
    index: int,
    start_from: int,
    to: int,
    tracker_name: str,
) -> str:
    """Emit ``source[start_from:to]`` with ``spans[index..]`` wrapped."""
    parts: list[str] = []
    _gd_append_wrapped_spans(
        source,
        file_id,
        spans,
        index,
        start_from,
        to,
        tracker_name,
        parts,
    )
    return "".join(parts)


def _gd_wrap_expression_operands(
    source: str,
    file_id: int,
    lines: list[LinePlan],
    tracker_name: str,
) -> str:
    """Wrap tracked ternary/boolean-operator/assert operands in place."""
    spans: list[dict[str, object]] = []
    assert_pairs: dict[tuple[int, int, int, int], dict[str, object]] = {}
    line_offsets = _gd_compute_line_offsets(source)
    source_length = len(source)
    for entry in lines:
        branch_type = str(entry.branch_type or "")
        span = entry.operand_span
        if span is None:
            continue
        if branch_type in ("assert_true", "assert_false"):
            key = tuple(int(part) for part in span)
            pair = assert_pairs.setdefault(
                key,
                {"span": key, "assert_true": -1, "assert_false": -1},
            )
            pair[branch_type] = int(entry.id)
            continue
        start = _gd_offset_from_offsets(
            source_length, line_offsets, int(span[0]), int(span[1])
        )
        end = _gd_offset_from_offsets(
            source_length, line_offsets, int(span[2]), int(span[3])
        )
        if start < 0 or end < 0 or start >= end or end > source_length:
            continue
        spans.append(
            {"start": start, "end": end, "kind": "ret", "id": int(entry.id)}
        )
    for pair in assert_pairs.values():
        if int(pair["assert_true"]) < 0 or int(pair["assert_false"]) < 0:
            continue
        span = pair["span"]
        start = _gd_offset_from_offsets(
            source_length, line_offsets, int(span[0]), int(span[1])
        )
        end = _gd_offset_from_offsets(
            source_length, line_offsets, int(span[2]), int(span[3])
        )
        if start < 0 or end < 0 or start >= end or end > source_length:
            continue
        spans.append(
            {
                "start": start,
                "end": end,
                "kind": "bool",
                "true_id": int(pair["assert_true"]),
                "false_id": int(pair["assert_false"]),
            }
        )
    if not spans:
        return source
    spans.sort(key=lambda item: (int(item["start"]), -int(item["end"])))
    return _gd_wrap_spans(
        source, file_id, spans, 0, 0, source_length, tracker_name
    )


def _inject_trackers_py(
    source: str,
    file_id: int,
    lines: list[LinePlan],
    warning_ignores: list[dict[str, object]] | None = None,
    tracker_name: str = NATIVE_TRACKER_NAME,
) -> str:
    """Mirror ``coverage_core.gd::_inject_trackers`` for precomputation."""
    wrapped = _gd_wrap_expression_operands(source, file_id, lines, tracker_name)
    source_lines = wrapped.split("\n")
    for annotation in warning_ignores or []:
        target_index = int(annotation.get("line", 0)) - 1
        warning = str(annotation.get("warning", ""))
        if target_index < 0 or target_index >= len(source_lines):
            continue
        if not warning:
            continue
        indent = _gd_extract_indent(source_lines[target_index])
        line = source_lines[target_index]
        source_lines[target_index] = (
            indent + f'@warning_ignore("{warning}") ' + line[len(indent) :]
        )
    entries = sorted(lines, key=lambda entry: entry.line, reverse=True)
    # Linear builder: collect tracker lines per insertion index instead of
    # shifting source_lines with list.insert() on every point (O(lines^2)),
    # then assemble once in a forward pass. Entries are processed from the
    # last line upward; an insertion that arrives later at the same index
    # used to be placed before earlier ones by insert(), so each bucket is
    # emitted in reverse.
    insertions: list[list[str]] = [[] for _ in range(len(source_lines) + 1)]
    for entry in entries:
        if entry.operand_span is not None:
            continue
        if str(entry.branch_type or "").endswith("_short"):
            continue
        target_index = int(entry.line) - 1
        if target_index < 0 or target_index >= len(source_lines):
            continue
        branch_type = str(entry.branch_type or "")
        insert_index = target_index
        pattern_index = -1
        if branch_type in _AFTER_LINE_BRANCH_TYPES:
            header_end = _gd_find_header_end(source_lines, target_index)
            pattern_index = target_index
            if header_end >= 0:
                pattern_index = header_end
                insert_index = header_end + 1
            else:
                insert_index = target_index + 1
        indent = ""
        if pattern_index >= 0:
            indent = _gd_detect_body_indent(source_lines, pattern_index)
        elif 0 <= insert_index < len(source_lines):
            indent = _gd_extract_indent(source_lines[insert_index])
        if not indent:
            indent = _gd_extract_indent(source_lines[target_index])
        tracker = f"{indent}{tracker_name}.hit({file_id}, {int(entry.id)})"
        insertions[insert_index].append(tracker)
    output: list[str] = []
    line_count = len(source_lines)
    for index in range(line_count + 1):
        pending = insertions[index]
        for pending_index in range(len(pending) - 1, -1, -1):
            output.append(pending[pending_index])
        if index < line_count:
            output.append(source_lines[index])
    return "\n".join(output)


def instrument_source(
    source: str,
    file_plan: FilePlan,
    tracker_name: str = NATIVE_TRACKER_NAME,
) -> str:
    """Return instrumented GDScript source for one plan file.

    Args:
        source: Original GDScript source text.
        file_plan: Plan entry describing trackable points and suppressions.
        tracker_name: Tracker symbol to inject calls on.

    Returns:
        Instrumented source. Line numbers are preserved.
    """
    return _inject_trackers_py(
        source,
        file_plan.file_id,
        file_plan.lines,
        file_plan.warning_ignores,
        tracker_name,
    )


def build_instrumented_cache(
    plan: CoveragePlan,
    project_root: str | Path,
    *,
    addon_version: str,
    godot_version: str,
    tracker_name: str = NATIVE_TRACKER_NAME,
) -> dict[str, object]:
    """Build the instrumented-source cache payload for a plan."""
    root = Path(project_root)
    entries: list[dict[str, object]] = []
    for file_plan in plan.files:
        file_path = _res_to_fs_path(root, file_plan.path)
        try:
            raw_bytes = file_path.read_bytes()
            stat_result = file_path.stat()
        except OSError:
            continue
        try:
            source = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            continue
        source = source.replace("\r\n", "\n").replace("\r", "\n")
        if _source_hash(source) != file_plan.source_hash:
            continue
        raw_sha256 = "sha256:" + hashlib.sha256(raw_bytes).hexdigest()
        entries.append(
            {
                "file_id": file_plan.file_id,
                "path": file_plan.path,
                "source_hash": file_plan.source_hash,
                "raw_sha256": raw_sha256,
                "mtime_ns": stat_result.st_mtime_ns,
                "size": stat_result.st_size,
                "instrumented": instrument_source(
                    source, file_plan, tracker_name
                ),
            }
        )
    return {
        "cache_version": INSTRUMENT_CACHE_VERSION,
        "plan_version": plan.version,
        "addon_version": addon_version,
        "godot_version": godot_version,
        "tracker": tracker_name,
        "plan_digest": _plan_digest(plan),
        "files": entries,
    }


def _instrumented_cache_miss_reason(
    cache_path: Path,
    plan: CoveragePlan,
    project_root: Path,
    *,
    addon_version: str,
    godot_version: str,
    tracker_name: str,
) -> str | None:
    """Return ``None`` when the cache is valid, else the invalidation reason."""
    if not cache_path.exists():
        return "instrumentation cache missing"
    try:
        data = json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "instrumentation cache corrupt or unreadable"
    if not isinstance(data, dict):
        return "instrumentation cache corrupt or unreadable"
    if data.get("cache_version") != INSTRUMENT_CACHE_VERSION:
        return "instrumentation cache invalidated by cache_version"
    expected_header: dict[str, object] = {
        "plan_version": plan.version,
        "addon_version": addon_version,
        "godot_version": godot_version,
        "tracker": tracker_name,
        "plan_digest": _plan_digest(plan),
    }
    for key, expected in expected_header.items():
        if data.get(key) != expected:
            return f"instrumentation cache invalidated by {key}"
    entries = data.get("files")
    if not isinstance(entries, list) or len(entries) != len(plan.files):
        return "instrumentation cache incomplete"
    by_id = {
        entry.get("file_id"): entry
        for entry in entries
        if isinstance(entry, dict)
    }
    if len(by_id) != len(plan.files):
        return "instrumentation cache incomplete"
    for file_plan in plan.files:
        entry = by_id.get(file_plan.file_id)
        if not isinstance(entry, dict):
            return "instrumentation cache incomplete"
        if (
            entry.get("path") != file_plan.path
            or entry.get("source_hash") != file_plan.source_hash
        ):
            return "instrumentation cache stale for source"
        raw_sha256 = entry.get("raw_sha256")
        if not isinstance(raw_sha256, str) or not raw_sha256:
            return "instrumentation cache incomplete"
        instrumented = entry.get("instrumented")
        if not isinstance(instrumented, str) or not instrumented:
            return "instrumentation cache incomplete"
        file_path = _res_to_fs_path(project_root, file_plan.path)
        try:
            stat_result = file_path.stat()
        except OSError:
            return "instrumentation cache stale for source"
        if (
            entry.get("mtime_ns") != stat_result.st_mtime_ns
            or entry.get("size") != stat_result.st_size
        ):
            return "instrumentation cache stale for source"
    return None


def prepare_instrumented_cache(
    plan: CoveragePlan,
    project_root: str | Path,
    plan_path: str | Path,
    *,
    addon_version: str,
    godot_version: str,
    tracker_name: str = NATIVE_TRACKER_NAME,
    use_cache: bool = True,
) -> InstrumentedCacheStatus:
    """Ensure the instrumented-source cache beside ``plan.json`` is current.

    The cache records the plan schema/version, addon version, Godot
    version, tracker symbol, a digest of the plan's instrumentation
    points, and per-file source metadata plus precomputed instrumented
    source. Any mismatch, missing/corrupt/partial cache, or
    ``use_cache=False`` rebuilds it atomically. Errors fail open and
    never raise to the caller.

    Args:
        plan: Coverage plan to precompute instrumentation for.
        project_root: Root directory of the Godot project.
        plan_path: Path to ``plan.json``; the cache is written beside it.
        addon_version: Deployed coverage addon version.
        godot_version: Godot engine version the cache targets.
        tracker_name: Tracker symbol to inject calls on.
        use_cache: If ``False``, bypass the cache and rebuild it.

    Returns:
        An :class:`InstrumentedCacheStatus` describing hit/miss outcome.
    """
    cache_path = instrumented_cache_path(plan_path)
    reason: str | None = None
    try:
        if not use_cache:
            reason = "instrumentation cache disabled"
        else:
            reason = _instrumented_cache_miss_reason(
                cache_path,
                plan,
                Path(project_root),
                addon_version=addon_version,
                godot_version=godot_version,
                tracker_name=tracker_name,
            )
            if reason is None:
                return InstrumentedCacheStatus(
                    hit=True,
                    reason=f"{len(plan.files)} instrumented files cached",
                )
        payload = build_instrumented_cache(
            plan,
            project_root,
            addon_version=addon_version,
            godot_version=godot_version,
            tracker_name=tracker_name,
        )
        atomic_write_text(
            cache_path, json.dumps(payload, separators=(",", ":"))
        )
    except Exception as exc:  # noqa: BLE001 - cache failures fail open
        return InstrumentedCacheStatus(
            hit=False, reason=f"instrumentation cache failed open: {exc}"
        )
    return InstrumentedCacheStatus(
        hit=False, reason=reason or "instrumentation cache rebuilt"
    )
