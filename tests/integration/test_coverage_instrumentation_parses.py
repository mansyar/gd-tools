"""Compile every instrumented fixture against a real Godot.

The unit tests for the plan generator assert *which line* a point is
recorded on. They cannot assert that the GDScript which results from
injecting a tracker before each recorded line actually compiles, because
nothing in a plan is aware of GDScript's grammar. This module closes
that gap: each fixture is planned, instrumented with a port of the
collector's insertion logic, and handed to a real Godot.

The suite covers two generations of the same defect: ternary branch
points recorded on continuation lines (anchored since PLAN_VERSION 3)
and statement points squashed onto class-member declaration or signature
lines by an inline lambda body (dropped since PLAN_VERSION 4).

Two harness constraints were learned the hard way and are load-bearing:

* ``GdToolsNativeCoverage`` must be declared with ``class_name``, not as an
  autoload. Godot rejects a script that both declares a ``class_name`` and is
  registered as an autoload of the same name (``Class ... hides an autoload
  singleton``), and script-mode Godot does not initialise autoloads.
* ``--import`` must run once per project before any check, or the global
  script class cache is empty and every fixture fails with ``Identifier not
  found``. A stale ``.godot`` directory silently reports broken fixtures as
  valid, which is what the canary below exists to catch.

All fixtures share one Godot project and one parse session (the
``batch`` fixture): ``--import`` runs once for the whole set, and a
single checker script loads every instrumented fixture, printing a
per-fixture ok/fail manifest. Each parametrized case still asserts its
own fixture's outcome, so a failure pinpoints its fixture.

The port in :func:`_inject` is guarded by
:func:`test_injection_port_tracks_the_collector`, so it cannot silently
diverge from the real collector.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import replace
from pathlib import Path

import pytest

import gd_tools
from gd_tools.coverage.plan_generator import (
    NATIVE_TRACKER_NAME,
    PLAYTEST_TRACKER_NAME,
    generate_plan,
    instrument_source,
    instrumented_cache_path,
    prepare_instrumented_cache,
    write_plan_json,
)
from gd_tools.godot import get_godot_version

pytestmark = pytest.mark.integration

STUB = (
    "extends RefCounted\n"
    "class_name GdToolsNativeCoverage\n"
    "\n"
    "\n"
    "static func hit(_file_id: int, _point_id: int) -> void:\n"
    "\tpass\n"
    "\n"
    "\n"
    "static func hit_ret(\n"
    "\t\t_file_id: int, _point_id: int, value: Variant\n"
    ") -> Variant:\n"
    "\treturn value\n"
)

PROJECT_FILE = (
    "[application]\n"
    'config/name="instrumentation-parse-check"\n'
    "\n"
    "[rendering]\n"
    'renderer/rendering_method="gl_compatibility"\n'
)

#: Branch types whose tracker is injected *after* the recorded line, into the
#: branch body, because the recorded line is a keyword or case label rather
#: than the body itself. Mirrors the collector; guarded against drift by
#: :func:`test_injection_port_tracks_the_collector`.
_AFTER_LINE_BRANCH_TYPES = frozenset(
    {"match_case", "if_false", "elif_true", "if_true", "loop_body"}
)

_COLLECTOR = (
    Path(__file__).resolve().parents[2]
    / "src"
    / "gd_tools"
    / "addons"
    / "gd-tools-test"
    / "gd_tools_native_coverage.gd"
)

#: The canonical shared instrumentation core both collectors delegate
#: to. The insertion rules this port mirrors live here now, not in
#: either collector.
_CORE_COLLECTOR = (
    Path(__file__).resolve().parents[2]
    / "src"
    / "gd_tools"
    / "addons"
    / "gd-tools-coverage"
    / "coverage_core.gd"
)

_PLAYTEST_COLLECTOR = (
    Path(__file__).resolve().parents[2]
    / "src"
    / "gd_tools"
    / "addons"
    / "gd-tools-coverage"
    / "coverage.gd"
)

#: ``name: (source, expected ternary lines, expected statement lines)``.
#: The expected lines are asserted because "it compiles" is satisfied by a
#: plan recording zero points -- which is exactly how ternaries in
#: control-flow headers were once dropped in silence. The third element
#: (``None`` when uninteresting) pins the *statement* lines the same way for
#: class-body cases, where the defect was a statement recorded on a
#: class-member declaration line.
CASES = {
    # --- previously produced uncompilable output ---
    "ml_stmt": (
        "extends Node\n\n\nfunc f(a: int) -> void:\n"
        "\tvar x = (\n\t\t1\n\t\tif a > 0\n\t\telse 2\n\t)\n\tprint(x)\n",
        [5, 5],
        None,
    ),
    "ml_call": (
        "extends Node\n\n\nfunc g(c: int) -> int:\n\treturn c\n\n\n"
        "func f(a: int) -> void:\n"
        "\tg(\n\t\t1 if a > 0\n\t\telse 2\n\t)\n",
        [9, 9],
        None,
    ),
    "const_orphan": (
        "extends Node\n\nconst C = 1 if true else 2\n\n\n"
        "func f() -> void:\n\tprint(C)\n",
        [],
        None,
    ),
    "const_ml_orphan": (
        "extends Node\n\nconst C = (\n\t1\n\tif true\n\telse 2\n)\n\n\n"
        "func f() -> void:\n\tprint(C)\n",
        [],
        None,
    ),
    "export_orphan": (
        "extends Node\n\n@export var v: int = 1 if true else 2\n\n\n"
        "func f() -> void:\n\tprint(v)\n",
        [],
        None,
    ),
    # Await inside a ternary operand: the operand span covers the await
    # expression, so wrapping produces ``hit_ret(id, await f())``. Verifies the
    # instrumented form still compiles (semantics: the wrapper is synchronous
    # and returns its argument, so await resolution order is unchanged).
    "ternary_await": (
        "extends Node\n\n\nfunc f(cond: bool) -> int:\n"
        "\tvar value = await truthy() if cond else 0\n\treturn value\n\n\n"
        "func truthy() -> int:\n\treturn 1\n",
        [5, 5],
        [5, 6, 10],
    ),
    # Evidence for the @export open question: a hand-instrumented @export
    # initializer (tracker call in the ternary operand) still compiles, so
    # excluding @export ternaries is a conservative choice, not a hard
    # technical blocker. They stay untracked (no anchor), like const and
    # default-parameter ternaries. The trailing function keeps the file a
    # plan target now that zero-point files are excluded from plans.
    "ternary_export_wrapped": (
        "extends Node\n\n@export var enabled := true\n\n\n"
        "@export var size: int = GdToolsNativeCoverage.hit_ret(0, 5, 2) "
        "if enabled else 4\n\n\n"
        "func f() -> void:\n\tprint(enabled)\n",
        [],
        [10],
    ),
    # A `:=` initializer holding a wrapped operand infers from Variant
    # (INFERENCE_ON_VARIANT is error-by-default in Godot 4.x), so the
    # annotation must ride the same line or the instrumented file cannot
    # reload at all.
    "inferred_wrapped": (
        "extends Node\n\n\nfunc f(a: int) -> void:\n"
        "\tvar x := 10 if a > 0 else 20\n\tprint(x)\n",
        [5, 5],
        [5, 6],
    ),
    # A statement that already carries a same-line annotation gets the
    # collector's annotation stacked in front of it; GDScript accepts
    # stacked annotations, and this case pins that the result still parses.
    "inferred_wrapped_preannotated": (
        "extends Node\n\n\nfunc f(a: int) -> void:\n"
        '\t@warning_ignore("inference_on_variant") var x := '
        "10 if a > 0 else 20\n\tprint(x)\n",
        [5, 5],
        [5, 6],
    ),
    "param_orphan": (
        "extends Node\n\n\nfunc f(a: int, x = 1 if a > 0 else 2) -> void:\n"
        "\tprint(x)\n",
        [],
        None,
    ),
    # --- header ternaries, dropped until the anchor set was widened ---
    "if_header": (
        "extends Node\n\n\nfunc f(a: int) -> void:\n"
        "\tif (1 if a > 0 else 2) > 0:\n\t\tprint(a)\n",
        [5, 5],
        None,
    ),
    "if_header_ml": (
        "extends Node\n\n\nfunc f(a: int) -> void:\n"
        "\tif (\n\t\t1 if a > 0 else 2\n\t) > 0:\n\t\tprint(a)\n",
        [5, 5],
        None,
    ),
    "for_header": (
        "extends Node\n\n\nfunc f(a: int) -> void:\n"
        "\tfor i in range(1 if a > 0 else 2):\n\t\tprint(i)\n",
        [5, 5],
        None,
    ),
    "for_header_ml": (
        "extends Node\n\n\nfunc f(a: int) -> void:\n"
        "\tfor i in range(\n\t\t1 if a > 0 else 2\n\t):\n\t\tprint(i)\n",
        [5, 5],
        None,
    ),
    # MED-1: the type-annotation colon in ``for x: int in [...]`` sits at
    # bracket depth 0 on the header's first line. The header scan must not
    # mistake it for the terminating colon; the loop_body tracker belongs
    # after the trailing ``]:`` line, inside the body.
    "for_stmt_typed_ml": (
        "extends Node\n\n\nfunc f() -> int:\n"
        "\tvar total: int = 0\n"
        "\tfor x: int in [\n"
        "\t\t1,\n"
        "\t\t2,\n"
        "\t]:\n"
        "\t\ttotal = total + x\n"
        "\treturn total\n",
        [],
        [5, 10, 11],
    ),
    # MED-2: a blank line immediately after the header colon must not
    # send the body tracker to the header indent; it takes the first
    # non-empty body line's indent (port of ``_detect_body_indent``).
    "blank_line_after_colon": (
        "extends Node\n\n\nfunc f(a: int) -> void:\n"
        "\tif a > 0:\n"
        "\n"
        "\t\tprint(a)\n"
        "\tfor i in range(2):\n"
        "\n"
        "\t\tprint(i)\n"
        "\twhile a > 0:\n"
        "\n"
        "\t\tprint(a)\n",
        [],
        [7, 10, 13],
    ),
    "while_header": (
        "extends Node\n\n\nfunc f(a: int) -> void:\n"
        "\twhile (a if a > 0 else 0) > 1:\n\t\tprint(a)\n",
        [5, 5],
        None,
    ),
    "match_header": (
        "extends Node\n\n\nfunc f(a: int) -> void:\n"
        "\tmatch (1 if a > 0 else 2):\n\t\t1:\n\t\t\tprint(a)\n",
        [5, 5],
        None,
    ),
    # --- already fine; must stay fine ---
    "control_stmt": (
        "extends Node\n\n\nfunc f(a: int) -> void:\n"
        "\tvar x = 1 if a > 0 else 2\n\tprint(x)\n",
        [5, 5],
        None,
    ),
    "nested_ternary": (
        "extends Node\n\n\nfunc f(a: int) -> void:\n"
        "\tvar x = 1 if a > 0 else 2 if a < 0 else 3\n\tprint(x)\n",
        [5, 5],
        None,
    ),
    "lambda_ternary": (
        "extends Node\n\n\nfunc f(a: int) -> void:\n"
        "\tvar c = func(p: int): return 1 if p > 0 else 2\n"
        "\tprint(c.call(1))\n",
        [5, 5],
        None,
    ),
    "ml_if": (
        "extends Node\n\n\nfunc f(a: int) -> void:\n"
        "\tif (\n\t\ta > 0\n\t\tand a < 10\n\t):\n\t\tprint(a)\n",
        [],
        None,
    ),
    "ternary_in_arr": (
        "extends Node\n\n\nfunc f(a: int) -> void:\n"
        "\tprint([1 if a > 0 else 2, 3])\n",
        [5, 5],
        None,
    ),
    "no_ternary": (
        "extends Node\n\n\nfunc f() -> void:\n\tvar x = 1\n\tprint(x)\n",
        [],
        None,
    ),
    # --- class-body statements, dropped since PLAN_VERSION 4 --- (plus @onready annotations)
    "class_lambda_var": (
        "extends Node\n\n\n"
        "class Inner:\n"
        "\tvar F = func(): return 2\n"
        "\tfunc m() -> void:\n"
        '\t\tprint("m")\n',
        [],
        [7],
    ),
    "class_lambda_print": (
        "extends Node\n\n\n"
        "class Inner:\n"
        "\tvar F = func(): print(1)\n"
        "\tfunc m() -> void:\n"
        '\t\tprint("m")\n',
        [],
        [7],
    ),
    "class_static_lambda": (
        "extends Node\n\n\n"
        "class Inner:\n"
        "\tstatic var S = func(): return 2\n"
        "\tfunc m() -> void:\n"
        '\t\tprint("m")\n',
        [],
        [7],
    ),
    "class_export_lambda": (
        "extends Node\n\n\n"
        "class Inner:\n"
        "\t@export var E = func(): return 2\n"
        "\tfunc m() -> void:\n"
        '\t\tprint("m")\n',
        [],
        [7],
    ),
    "class_lambda_multiline": (
        "extends Node\n\n\n"
        "class Inner:\n"
        "\tvar F = func():\n"
        "\t\treturn 2\n"
        "\tfunc m() -> void:\n"
        '\t\tprint("m")\n',
        [],
        [6, 8],
    ),
    "func_lambda": (
        "extends Node\n\n\n"
        "func f() -> void:\n"
        "\tvar c = func(): return 2\n"
        "\tprint(c.call())\n",
        [],
        [5, 5, 6],
    ),
    "signature_lambda": (
        "extends Node\n\n\n"
        "func f(a: int, x = func(): return 2) -> void:\n"
        "\tprint(a)\n",
        [],
        [5],
    ),
    "top_lambda_var": (
        "extends Node\n\n"
        "var F = func(): return 2\n\n\n"
        "func f() -> void:\n"
        "\tprint(F.call())\n",
        [],
        [7],
    ),
    # --- bracket-continuation statements, dropped since PLAN_VERSION 5 ---
    "cont_inline_dict": (
        'extends Node\n\nvar handlers = {\n\t"k": func(): print(1),\n}\n\n'
        "func m() -> void:\n\tprint(handlers)\n",
        [],
        [8],
    ),
    "cont_paren_lambda": (
        "extends Node\n\nvar f = (\n\tfunc(): print(1)\n)\n\n"
        "func m() -> void:\n\tprint(f)\n",
        [],
        [8],
    ),
    "cont_func_ml_expr": (
        "extends Node\n\nfunc m() -> void:\n"
        "\tvar F = [1].map(\n\t\tfunc(): return 2\n\t)\n\tprint(F)\n",
        [],
        [4, 7],
    ),
    "cont_backslash": (
        "extends Node\n\nfunc m() -> void:\n"
        "\tvar x = [1].map( \\\n\t\tfunc(): return 2\n\t)\n\tprint(x)\n",
        [],
        [4, 7],
    ),
    "cont_block_in_dict": (
        'extends Node\n\nvar h = {\n\t"k": func():\n\t\tprint(1),\n}\n\n'
        "func m() -> void:\n\tprint(h)\n",
        [],
        [9],
    ),
    "cont_block_lambda_kept": (
        "extends Node\n\nvar F = func():\n\treturn 2\n\n"
        "func m() -> void:\n\tprint(F)\n",
        [],
        [4, 7],
    ),
    "class_onready_lambda": (
        "extends Node\n\n\n"
        "class Inner extends Node:\n"
        "\t@onready var F = func(): return 2\n"
        "\tfunc m() -> void:\n"
        '\t\tprint("m")\n',
        [],
        [7],
    ),
}

#: Deliberately unparseable, used to prove the harness can still fail.
BROKEN_CONTROL = (
    "extends Node\n\n\nfunc f() -> void:\n" "\tvar x = (\n\t\t1\n\tprint(x)\n"
)


def _indent_of(line: str) -> str:
    """Return the leading whitespace of ``line``."""
    out = ""
    for ch in line:
        if ch not in (" ", "\t"):
            break
        out += ch
    return out


def _detect_body_indent(src_lines, pattern_index: int) -> str:
    """Port of the collector's ``_detect_body_indent``.

    Scan lines after ``pattern_index`` for the next non-empty line and
    use its indentation as the body indent. MED-2: a blank line right
    after the header colon must not fall back to the header indent,
    which would dedent the tracker out of the block.
    """
    for line in src_lines[pattern_index + 1 :]:
        if line.strip():
            return _indent_of(line)
    return _indent_of(src_lines[pattern_index]) + "\t"


def _find_header_end(src_lines, start_index: int) -> int:
    """Scan forward to the header-terminating colon.

    Port of the collector's ``_find_header_end``: return the 0-based
    line index holding the first ``:`` at bracket-depth 0 outside
    strings and comments, or -1 when it cannot be resolved. The
    caller fails open on -1 by keeping the historical insertion
    position rather than corrupting the source.
    """
    if start_index < 0 or start_index >= len(src_lines):
        return -1
    depth = 0
    in_single = ""
    in_triple = ""
    escaped = False
    i = start_index
    while i < len(src_lines):
        line = src_lines[i]
        last_code = ""
        j = 0
        n = len(line)
        while j < n:
            if in_triple:
                if escaped:
                    escaped = False
                    j += 1
                    continue
                if line[j] == "\\":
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
                if line[j] == "\\":
                    escaped = True
                    j += 1
                    continue
                if line[j] == in_single:
                    in_single = ""
                    j += 1
                    continue
                j += 1
                continue
            ch = line[j]
            if ch == "#":
                break
            if ch in ('"', "'"):
                triple = ch * 3
                if line[j : j + 3] == triple:
                    in_triple = triple
                    escaped = False
                    j += 3
                    continue
                in_single = ch
                escaped = False
                j += 1
                continue
            if ch in "([{":
                depth += 1
                last_code = ch
                j += 1
                continue
            if ch in ")]}":
                depth = max(0, depth - 1)
                last_code = ch
                j += 1
                continue
            if ch == ":":
                if depth == 0:
                    # MED-1: only a trailing header colon terminates the
                    # header. A colon with more code after it on the line
                    # is a type annotation (``for x: int in [...]``) or an
                    # inline block; keep scanning and fail open to -1 for
                    # single-line inline statements.
                    rest = line[j + 1 :].lstrip()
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


def _inject(source: str, lines, warning_ignores=()) -> str:
    """Port of ``_inject_trackers`` from the native coverage collector.

    Mirrors the collector's ordering: operand wrapping first, then
    same-line ``@warning_ignore`` prefixes (annotations never shift line
    counts), then entries sorted by line descending so that each insertion
    leaves earlier indices valid. Ternary arms are instrumented by
    wrapping their operand text with ``hit_ret`` instead of inserting a
    line-based ``hit()`` on the shared anchor line.
    """
    wrapped = _wrap_operands(source, lines)
    src_lines = wrapped.split("\n")
    for annotation in warning_ignores:
        target = annotation["line"] - 1
        if 0 <= target < len(src_lines) and annotation.get("warning"):
            indent = _indent_of(src_lines[target])
            src_lines[target] = (
                f'{indent}@warning_ignore("{annotation["warning"]}") '
                f"{src_lines[target][len(indent):]}"
            )
    for entry in sorted(lines, key=lambda e: e.line, reverse=True):
        if getattr(entry, "operand_span", None) is not None:
            continue
        if (entry.branch_type or "").endswith("_short"):
            continue
        target = entry.line - 1
        if target < 0 or target >= len(src_lines):
            continue
        pattern_index = None
        if entry.branch_type in _AFTER_LINE_BRANCH_TYPES:
            header_end = _find_header_end(src_lines, target)
            pattern_index = header_end if header_end >= 0 else target
            target = pattern_index + 1
        if target < 0 or target > len(src_lines):
            continue
        if pattern_index is not None:
            indent = _detect_body_indent(src_lines, pattern_index)
        else:
            indent = (
                _indent_of(src_lines[target]) if target < len(src_lines) else ""
            )
            if not indent:
                indent = _indent_of(src_lines[entry.line - 1])
        src_lines.insert(
            target, f"{indent}GdToolsNativeCoverage.hit(0, {entry.id})"
        )
    return "\n".join(src_lines)


def _offset_of(source: str, line: int, col: int) -> int:
    """Absolute character offset of a 1-based line/column position, or -1."""
    src_lines = source.split("\n")
    if line < 1 or line > len(src_lines) or col < 1:
        return -1
    offset = sum(len(src_lines[i]) + 1 for i in range(line - 1))
    target = offset + (col - 1)
    return target if target <= len(source) else -1


def _wrap_operands(source: str, lines) -> str:
    """Port of the collector's ternary operand wrapping.

    Replaces each operand span with a ``hit_ret`` wrapper. Wrappers never
    add or remove newline characters, so line numbers stay valid for the
    line-based insertion that follows.
    """
    spans = []
    for entry in lines:
        span = getattr(entry, "operand_span", None)
        if span is None:
            continue
        start = _offset_of(source, span[0], span[1])
        end = _offset_of(source, span[2], span[3])
        if start < 0 or end < 0 or start >= end or end > len(source):
            continue
        spans.append({"start": start, "end": end, "id": entry.id})
    if not spans:
        return source
    spans.sort(key=lambda s: (s["start"], -s["end"]))
    return _wrap_spans(source, spans, 0, 0, len(source))


def _wrap_spans(
    source: str, spans, index: int, start_from: int, to: int
) -> str:
    """Emit source[start_from:to] with spans[index..] wrapped in place."""
    result = ""
    cursor = start_from
    i = index
    while i < len(spans):
        span = spans[i]
        start, end = span["start"], span["end"]
        if start >= to or end > to:
            break
        if start < cursor:
            i += 1
            continue
        children = []
        j = i + 1
        while j < len(spans) and spans[j]["end"] <= end:
            children.append(spans[j])
            j += 1
        result += source[cursor:start]
        operand = _wrap_spans(source, children, 0, start, end)
        result += f"GdToolsNativeCoverage.hit_ret(0, {span['id']}, {operand})"
        cursor = end
        i = j
    return result + source[cursor:to]


def _run(godot_bin: str, project: Path, *args: str) -> str:
    """Invoke Godot and return its combined output."""
    result = subprocess.run(
        [godot_bin, "--headless", "--path", str(project), *args],
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    return result.stdout + result.stderr


#: The batch checker: one Godot process loads every fixture and prints a
#: per-fixture ok/fail manifest as JSON. ``load()`` compiles the script
#: (a superset of ``--check-only``'s parse), and ``can_instantiate()``
#: distinguishes a compiled script from one that merely loaded as a
#: resource despite parse errors -- which is what "the instrumented file
#: must be loadable by a real Godot" requires.
_CHECKER_TEMPLATE = (
    "extends SceneTree\n"
    "\n"
    "const FIXTURES: Array[String] = [\n{fixtures}\n]\n"
    "\n"
    "\n"
    "func _initialize() -> void:\n"
    "\tvar results := {{}}\n"
    "\tfor path in FIXTURES:\n"
    "\t\tvar script = load(path)\n"
    "\t\tresults[path] = script != null and script.can_instantiate()\n"
    '\tprint("{marker}" + JSON.stringify(results))\n'
    "\tquit(0)\n"
)

_RESULTS_MARKER = "PARSE_RESULTS_JSON:"


def _parse_results(output: str) -> dict[str, bool]:
    """Extract the checker's per-fixture manifest from Godot output.

    Parse errors from broken fixtures are printed *before* the manifest
    line, so the last marker occurrence is the authoritative one.
    """
    for line in reversed(output.splitlines()):
        if line.startswith(_RESULTS_MARKER):
            return json.loads(line[len(_RESULTS_MARKER) :])
    raise AssertionError(
        "The batch checker emitted no results manifest. "
        f"Raw Godot output:\n{output}"
    )


@pytest.fixture(scope="module")
def batch(tmp_path_factory, godot_bin):
    """Instrument and parse every fixture in ONE Godot project/session.

    Replaces the former per-case project (one ``--import`` plus one
    ``--check-only`` per fixture): a single project holds all raw
    fixtures, ``--import`` runs once, plans are generated for the whole
    project, every fixture is rewritten with its injected trackers, and
    one checker run loads them all, reporting per-fixture outcomes. The
    deliberately broken canary rides along to keep the harness honest.
    """
    root = tmp_path_factory.mktemp("instrumented-batch")
    project = root / "batch"
    project.mkdir()
    (project / "project.godot").write_text(PROJECT_FILE, encoding="utf-8")
    (project / "gdtools_stub.gd").write_text(STUB, encoding="utf-8")
    for case, (source, _, _) in CASES.items():
        (project / f"{case}.gd").write_text(source, encoding="utf-8")
    (project / "canary_broken.gd").write_text(BROKEN_CONTROL, encoding="utf-8")
    fixtures = "".join(f'\t"res://{case}.gd",\n' for case in sorted(CASES))
    fixtures += '\t"res://canary_broken.gd",\n'
    (project / "check_all.gd").write_text(
        _CHECKER_TEMPLATE.format(fixtures=fixtures, marker=_RESULTS_MARKER),
        encoding="utf-8",
    )
    _run(godot_bin, project, "--import")

    plan = generate_plan(str(project))
    lines_by_case: dict[str, list] = {}
    ignores_by_case: dict[str, list] = {}
    files_by_case: dict[str, object] = {}
    instrumented: dict[str, str] = {}
    for case, (source, _, _) in CASES.items():
        entry = next(f for f in plan.files if Path(f.path).name == f"{case}.gd")
        lines_by_case[case] = entry.lines
        ignores_by_case[case] = entry.warning_ignores
        files_by_case[case] = entry
        instrumented[case] = instrument_source(source, entry)
        (project / f"{case}.gd").write_text(
            instrumented[case], encoding="utf-8"
        )

    output = _run(godot_bin, project, "--script", "res://check_all.gd")
    return {
        "results": _parse_results(output),
        "lines_by_case": lines_by_case,
        "ignores_by_case": ignores_by_case,
        "files_by_case": files_by_case,
        "instrumented": instrumented,
        "output": output,
    }


def test_injection_port_tracks_the_collector():
    """The port must keep matching the collector it reimplements.

    If the collector's insertion rules change and this port does not, the
    suite keeps passing while no longer testing the real thing -- the exact
    failure mode its own canary exists to prevent.
    """
    source = _CORE_COLLECTOR.read_text(encoding="utf-8")
    native_source = _COLLECTOR.read_text(encoding="utf-8")
    playtest_source = _PLAYTEST_COLLECTOR.read_text(encoding="utf-8")

    shift_list = re.search(r"branch_type in \[(.*?)\]", source, re.DOTALL)
    assert shift_list, (
        "Collector no longer has a `branch_type in [...]` shift list; "
        "_inject must be updated to match."
    )
    collector_types = set(re.findall(r'"([a-z_]+)"', shift_list.group(1)))
    assert collector_types == set(_AFTER_LINE_BRANCH_TYPES), (
        "Collector's after-the-line branch types changed. "
        f"Collector: {sorted(collector_types)}; "
        f"port: {sorted(_AFTER_LINE_BRANCH_TYPES)}."
    )

    descending_sort = re.search(
        r'sort_custom\(func\(a, b\):\s*return\s+int\(a\["line"\]\)\s*>\s*'
        r'int\(b\["line"\]\)\)',
        source,
    )
    assert descending_sort, (
        "Collector no longer sorts insertions by line descending; "
        "_inject's ordering assumption is now wrong."
    )

    hit_ret = re.search(r"static func hit_ret\(", native_source)
    assert hit_ret, (
        "Collector no longer defines hit_ret; _inject's ternary operand "
        "wrapping has no runtime counterpart to record the hit."
    )

    operand_wrap = re.search(r"operand_span", source)
    assert operand_wrap, (
        "Collector no longer consults operand_span; ternary arms would be "
        "instrumented by line insertion again, which fires both arms in "
        "lockstep and cannot ever report an uncovered arm."
    )

    warning_annotation = re.search(r"@warning_ignore\(", source)
    assert warning_annotation, (
        "Collector no longer injects @warning_ignore for plan "
        "warning_ignores entries; wrapped operands inside inferred `:=` "
        "declarations would fail to reload (INFERENCE_ON_VARIANT is "
        "error-by-default) and the file would vanish from coverage."
    )

    header_finder = re.search(r"func _find_header_end\(", source)
    assert header_finder, (
        "Collector no longer defines _find_header_end; _inject's "
        "header-terminator scan has no collector counterpart to mirror."
    )

    header_use = re.search(r"_find_header_end\(source_lines", source)
    assert header_use, (
        "Collector no longer uses _find_header_end for after-line "
        "insertion; _inject's header-end rule is now wrong."
    )

    body_indent = re.search(r"func _detect_body_indent\(", source)
    assert body_indent, (
        "Collector no longer defines _detect_body_indent; the port's "
        "blank-line body-indent scan has no collector counterpart."
    )

    body_indent_use = re.search(r"_detect_body_indent\(source_lines", source)
    assert body_indent_use, (
        "Collector no longer uses _detect_body_indent for after-line "
        "insertion; _inject's indent rule is now wrong."
    )

    short_skip = re.search(r'ends_with\("_short"\)', source)
    assert short_skip, (
        "Collector no longer skips derived _short arms during line "
        "insertion; _inject's skip would diverge (this exact parity "
        "regressed once before)."
    )

    # Both collectors must delegate to the shared core; the port
    # mirrors the core, so a collector silently re-growing its own
    # insertion logic would diverge from what this suite compiles.
    core_preload = 'preload("res://addons/gd-tools-coverage/coverage_core.gd")'
    assert core_preload in native_source, (
        "Native collector no longer preloads coverage_core.gd; its "
        "instrumentation has diverged from the shared core this port "
        "mirrors."
    )
    assert core_preload in playtest_source, (
        "Playtest collector no longer preloads coverage_core.gd; its "
        "instrumentation has diverged from the shared core this port "
        "mirrors."
    )
    assert "class_name GdToolsCoverage" in playtest_source, (
        "Playtest collector lost its GdToolsCoverage class_name; "
        "instrumented static func bodies cannot reach the _GDTCoverage "
        "autoload singleton and need the static entrypoints."
    )
    assert "static func hit(" in playtest_source, (
        "Playtest collector no longer defines a static hit entrypoint; "
        "static func tracking would regress."
    )
    assert "static var _hits" in playtest_source, (
        "Playtest collector's _hits is no longer static storage shared "
        "with the GdToolsCoverage static entrypoints."
    )
    assert 'TRACKER_NAME = "GdToolsCoverage"' in playtest_source, (
        "Playtest collector no longer injects GdToolsCoverage tracker "
        "calls; instrumented static funcs would not compile."
    )
    assert (
        "KNOWN_BRANCH_TYPES" in source
    ), "Shared core no longer owns KNOWN_BRANCH_TYPES."
    assert (
        "rename_absolute" in source
    ), "Shared core no longer performs the atomic .tmp rename write."

    port_text = Path(__file__).read_text(encoding="utf-8")
    assert "def _find_header_end(" in port_text, (
        "Port no longer defines _find_header_end; it cannot mirror the "
        "collector's header-terminator scan."
    )
    inject_section = port_text.split("def _inject(")[1].split("\ndef ")[0]
    assert "_find_header_end" in inject_section, (
        "Port's _inject no longer calls _find_header_end for after-line "
        "branch types; it has diverged from the collector."
    )
    assert "def _detect_body_indent(" in port_text, (
        "Port no longer defines _detect_body_indent; it cannot mirror "
        "the collector's body-indent scan."
    )
    assert "_detect_body_indent" in inject_section, (
        "Port's _inject no longer calls _detect_body_indent for "
        "after-line branch types; it has diverged from the collector."
    )
    assert 'endswith("_short")' in inject_section, (
        "Port's _inject no longer skips derived _short arms; it has "
        "diverged from the collector."
    )


SIMPLE_TERNARY = (
    "extends Node\n\n\nfunc f(a: int) -> void:\n"
    "\tvar x = 10 if a > 0 else 20\n\tprint(x)\n"
)


def _plan_lines(tmp_path, source):
    """Generate the plan entries for a single-file project."""
    project = tmp_path
    (project / "fixture.gd").write_text(source, encoding="utf-8")
    plan = generate_plan(str(project))
    entry = next(f for f in plan.files if f.path.endswith("fixture.gd"))
    return entry.lines


def _ternary_ids(lines):
    return [
        p.id
        for p in lines
        if p.branch_type and p.branch_type.startswith("ternary")
    ]


def test_ternary_arms_are_wrapped_not_line_inserted(tmp_path):
    """Each ternary arm becomes a hit_ret wrapper around its operand text."""
    lines = _plan_lines(tmp_path, SIMPLE_TERNARY)
    true_id, false_id = _ternary_ids(lines)

    out = _inject(SIMPLE_TERNARY, lines)

    assert f"GdToolsNativeCoverage.hit_ret(0, {true_id}, 10)" in out, out
    assert f"GdToolsNativeCoverage.hit_ret(0, {false_id}, 20)" in out, out
    # The lockstep bug: dual hit() insertion on the shared anchor line.
    assert f"GdToolsNativeCoverage.hit(0, {true_id})" not in out
    assert f"GdToolsNativeCoverage.hit(0, {false_id})" not in out
    # Line insertion for other points must not disturb the wrapped line.
    assert "\tvar x = " in out


def test_multiline_operand_wrapper_preserves_line_count(tmp_path):
    """A wrapper never adds or removes newline characters."""
    source = (
        "extends Node\n\n\nfunc f(a: int) -> void:\n"
        "\tvar x = (\n\t\tfoo(\n\t\t\t1,\n\t\t\t2\n\t\t)\n"
        "\t\tif a > 0\n\t\telse 3\n\t)\n\tprint(x)\n"
    )
    lines = _plan_lines(tmp_path, source)

    # Wrapping alone must not change the line count.
    wrapped = _wrap_operands(source, lines)
    assert wrapped.count("\n") == source.count("\n"), wrapped

    out = _inject(source, lines)
    true_id, false_id = _ternary_ids(lines)
    true_arm = f"GdToolsNativeCoverage.hit_ret(0, {true_id}, foo(\n\t\t\t1,\n\t\t\t2\n\t\t))"
    assert true_arm in out, out
    assert f"GdToolsNativeCoverage.hit_ret(0, {false_id}, 3)" in out, out


def test_nested_ternary_outer_arms_wrap_inner_text_verbatim(tmp_path):
    """Nested ternaries track the outer arms; inner text passes through."""
    source = (
        "extends Node\n\n\nfunc f(a: int) -> void:\n"
        "\tvar x = 1 if a > 0 else 2 if a < 0 else 3\n"
    )
    lines = _plan_lines(tmp_path, source)
    true_id, false_id = _ternary_ids(lines)
    assert len(_ternary_ids(lines)) == 2

    out = _inject(source, lines)

    expected = (
        "\tvar x = "
        f"GdToolsNativeCoverage.hit_ret(0, {true_id}, 1) if a > 0 else "
        f"GdToolsNativeCoverage.hit_ret(0, {false_id}, 2 if a < 0 else 3)"
    )
    assert expected in out, out


def test_non_ternary_points_still_inject_line_trackers(tmp_path):
    """Statement and if-branch instrumentation is unchanged."""
    source = (
        "extends Node\n\n\nfunc f(a: int) -> void:\n"
        "\tvar x = 1\n\tif a > 0:\n\t\tprint(x)\n"
    )
    lines = _plan_lines(tmp_path, source)
    stmt_ids = [p.id for p in lines if p.type == "statement"]

    out = _inject(source, lines)

    for pid in stmt_ids:
        assert f"GdToolsNativeCoverage.hit(0, {pid})" in out, out


def _tracker_index(output: str, pid: int) -> int:
    """Return the 0-based output line holding the hit marker for ``pid``."""
    marker = f"GdToolsNativeCoverage.hit(0, {pid})"
    for index, line in enumerate(output.split("\n")):
        if marker in line:
            return index
    raise AssertionError(f"no tracker for point {pid} in:\n{output}")


def _branch_id(lines, branch_type: str, line: int) -> int:
    """Return the point id for one branch type recorded on one line."""
    ids = [
        p.id for p in lines if p.branch_type == branch_type and p.line == line
    ]
    assert (
        len(ids) == 1
    ), f"expected exactly one {branch_type} point on line {line}"
    return ids[0]


# --- Multi-line branch headers (FR-1, FR-2) ---
#
# The native collector inserts after-line branch trackers (elif_true,
# match_case, if_false) on the line after the recorded one. For a header
# that spans several lines the recorded line is the header *start*, so
# the tracker lands inside the open condition and the file no longer
# parses (Godot error 43). The fixed port must scan to the
# header-terminating colon first. These tests fail until then.


def test_multiline_elif_tracker_lands_after_header_terminator(tmp_path):
    """A tracker for a parenthesized elif must clear the whole header."""
    source = (
        "extends Node\n\n\n"
        "func classify(action: String, fast: bool) -> String:\n"
        '\tif action == "idle":\n'
        '\t\treturn "idle"\n'
        "\telif (\n"
        '\t\taction == "run"\n'
        "\t\tor fast\n"
        "\t):\n"
        '\t\treturn "moving"\n'
        "\telse:\n"
        '\t\treturn "other"\n'
    )
    lines = _plan_lines(tmp_path, source)
    elif_id = _branch_id(lines, "elif_true", 7)

    out = _inject(source, lines)

    out_lines = out.split("\n")
    assert out_lines[_tracker_index(out, elif_id) - 1] == "\t):", out
    head = out_lines.index("\telif (")
    term = out_lines.index("\t):")
    segment = "\n".join(out_lines[head : term + 1])
    # Line-inserted hit() trackers must not leak into the open condition.
    # Value-preserving hit_ret() operand wrappers inside the guard are
    # expected (or-chain arms) and parse fine, so only forbid hit(.
    assert "GdToolsNativeCoverage.hit(" not in segment, (
        "tracker leaked into the parenthesized condition:\n" f"{out}"
    )


def test_single_line_branch_headers_inject_exactly_as_before(tmp_path):
    """NFR-1 pin: single-line headers keep today's tracker placement."""
    source = (
        "extends Node\n\n\nfunc f(a: int) -> void:\n"
        '\tif a > 0:\n\t\tprint("big")\n'
        '\telif a < 0:\n\t\tprint("small")\n'
        '\telse:\n\t\tprint("zero")\n'
        '\tmatch a:\n\t\t1:\n\t\t\tprint("one")\n'
        '\t\t_:\n\t\t\tprint("other")\n'
    )
    lines = _plan_lines(tmp_path, source)

    out = _inject(source, lines)

    out_lines = out.split("\n")
    # Each after-line tracker sits immediately after its header line,
    # directly before whatever the body line became after wrapping.
    # Plan lines are hardcoded: the elif/else/match headers are on
    # lines 7, 9, and 12 of the source above.
    for branch_type, plan_line, header in (
        ("elif_true", 7, "\telif a < 0:"),
        ("if_false", 9, "\telse:"),
        ("match_case", 12, "\t\t1:"),
    ):
        pid = _branch_id(lines, branch_type, plan_line)
        line_no = out_lines.index(header)
        marker = f"GdToolsNativeCoverage.hit(0, {pid})"
        assert marker in out_lines[line_no + 1], out


def test_multiline_elif_fixture_injects_after_header_terminator(tmp_path):
    """The bug-report fixture instruments without breaking the parse."""
    fixture = (
        Path(__file__).resolve().parents[1]
        / "fixtures"
        / "gdscript"
        / "multiline_elif.gd"
    )
    source = fixture.read_text(encoding="utf-8")
    (tmp_path / "multiline_elif.gd").write_text(source, encoding="utf-8")
    plan = generate_plan(str(tmp_path))
    assert len(plan.files) == 1, "fixture must parse as GDScript"
    lines = plan.files[0].lines
    elif_id = _branch_id(lines, "elif_true", 6)

    out = _inject(source, lines)

    out_lines = out.split("\n")
    term = out_lines.index("\t):")
    assert _tracker_index(out, elif_id) == term + 1, out

    case_id = _branch_id(lines, "match_case", 18)
    case_term = out_lines.index("\t\t\t2]:")
    assert _tracker_index(out, case_id) == case_term + 1, out


def test_find_header_end_ignores_colon_inside_string():
    """A colon inside a string is not the header terminator."""
    src_lines = [
        '\telif mode == "a:b" \\',
        "\t\tor fast:",
        "\t\tpass",
    ]

    assert _find_header_end(src_lines, 0) == 1


def test_find_header_end_ignores_colon_inside_comment():
    """A colon inside a trailing comment is not the terminator."""
    src_lines = [
        "\telif a == 1 \\  # mode: fast",
        "\t\tor b == 2:",
        "\t\tpass",
    ]

    assert _find_header_end(src_lines, 0) == 1


def test_find_header_end_allows_trailing_comment_after_terminator():
    """A trailing comment after the terminator changes nothing."""
    src_lines = ["\telif a == 1:  # done: yes", "\t\tpass"]

    assert _find_header_end(src_lines, 0) == 0


def test_find_header_end_follows_backslash_continuation():
    """A backslash-continued elif header resolves past the break."""
    src_lines = ["\telif a == 1 \\", "\t\tor b == 2:", "\t\tpass"]

    assert _find_header_end(src_lines, 0) == 1


def test_find_header_end_skips_nested_brackets():
    """Colons at bracket depth > 0 do not terminate the header."""
    src_lines = [
        "\telif (data.get(0) == [1,",
        '\t\t{"a": 2}] or fast):',
        "\t\tpass",
    ]

    assert _find_header_end(src_lines, 0) == 1


def test_find_header_end_resolves_terminator_on_last_line():
    """A header ending on the final line still resolves (EOF edge)."""
    src_lines = ["\telif (", "\t\ta == 1", "\t):"]

    assert _find_header_end(src_lines, 0) == 2


def test_find_header_end_skips_typed_for_annotation_colon():
    """MED-1: ``for x: int in [...]`` must not stop on the type colon."""
    src_lines = [
        "\tfor x: int in [",
        "\t\t1,",
        "\t]:",
        "\t\tpass",
    ]

    assert _find_header_end(src_lines, 0) == 2


def test_find_header_end_fails_open_for_inline_single_line_block():
    """MED-1: ``if cond: return 1`` has no trailing header colon."""
    src_lines = ["\tif cond: return 1", "\tprint(cond)"]

    assert _find_header_end(src_lines, 0) == -1


def test_multiline_typed_for_tracker_lands_after_terminator(tmp_path):
    """MED-1: loop_body tracker clears the whole typed-for header."""
    source = (
        "extends Node\n\n\nfunc f() -> int:\n"
        "\tvar total: int = 0\n"
        "\tfor x: int in [\n"
        "\t\t1,\n"
        "\t\t2,\n"
        "\t]:\n"
        "\t\ttotal = total + x\n"
        "\treturn total\n"
    )
    lines = _plan_lines(tmp_path, source)
    loop_id = _branch_id(lines, "loop_body", 6)

    out = _inject(source, lines)

    out_lines = out.split("\n")
    term = out_lines.index("\t]:")
    assert _tracker_index(out, loop_id) == term + 1, out
    head = out_lines.index("\tfor x: int in [")
    segment = "\n".join(out_lines[head : term + 1])
    assert "GdToolsNativeCoverage.hit(" not in segment, (
        "tracker leaked into the typed-for iterable:\n" f"{out}"
    )


BLANK_AFTER_COLON = (
    "extends Node\n\n\nfunc f(a: int) -> void:\n"
    "\tif a > 0:\n"
    "\n"
    "\t\tprint(a)\n"
    "\tfor i in range(2):\n"
    "\n"
    "\t\tprint(i)\n"
    "\twhile a > 0:\n"
    "\n"
    "\t\tprint(a)\n"
)


def test_blank_line_after_colon_tracker_takes_body_indent(tmp_path):
    """MED-2: trackers skip blank lines to the body's indent."""
    lines = _plan_lines(tmp_path, BLANK_AFTER_COLON)

    out = _inject(BLANK_AFTER_COLON, lines)

    for branch_type, header_line in (
        ("if_true", 5),
        ("loop_body", 8),
    ):
        branch_id = _branch_id(lines, branch_type, header_line)
        tracker = f"\t\tGdToolsNativeCoverage.hit(0, {branch_id})"
        assert tracker in out.split(
            "\n"
        ), f"{branch_type} tracker at body indent missing:\n{out}"


def test_ternary_entry_without_span_falls_back_to_line_tracker(tmp_path):
    """A ternary point missing its span (stale/hand-built plan) still
    instruments by line insertion rather than being dropped silently."""
    from gd_tools.coverage.plan_generator import LinePlan

    lines = [
        LinePlan(line=5, id=99, type="branch", branch_type="ternary_true"),
    ]

    out = _inject(SIMPLE_TERNARY, lines)

    assert "GdToolsNativeCoverage.hit(0, 99)" in out, out


def test_harness_detects_a_deliberately_broken_script(batch):
    """The harness must flag broken input, or every other test is vacuous.

    A stale ``.godot`` cache or a missing stub once made broken scripts
    report as valid. The canary rides in the batch project itself, so
    the exact session whose results the parse tests consume is proven
    able to detect broken GDScript.
    """
    assert not batch["results"]["res://canary_broken.gd"], (
        "Harness reported a deliberately broken script as valid, so every "
        f"other assertion here is unreliable. Output:\n{batch['output']}"
    )


@pytest.mark.parametrize("case", sorted(CASES))
def test_instrumented_source_parses(case, batch):
    """Each instrumented fixture compiles and records the expected points."""
    _, expected_ternaries, expected_statements = CASES[case]
    lines = batch["lines_by_case"][case]

    planned = [
        p.line
        for p in lines
        if p.branch_type and p.branch_type.startswith("ternary")
    ]
    assert planned == expected_ternaries, (
        f"Case '{case}' recorded ternary lines {planned}, expected "
        f"{expected_ternaries}. A plan recording zero points compiles "
        f"trivially, so this is asserted separately from the parse."
    )

    if expected_statements is not None:
        stmt_lines = sorted(p.line for p in lines if p.type == "statement")
        assert stmt_lines == expected_statements, (
            f"Case '{case}' recorded statement lines {stmt_lines}, expected "
            f"{expected_statements}. A point on a class-body or signature "
            f"line makes the instrumented file unparseable."
        )

    instrumented = batch["instrumented"][case]
    for annotation in batch["ignores_by_case"][case]:
        assert f'@warning_ignore("{annotation["warning"]}")' in instrumented, (
            f"Case '{case}' lost its {annotation['warning']} annotation; "
            "the instrumented source would fail to reload with "
            f"INFERENCE_ON_VARIANT.\n{instrumented}"
        )
    assert batch["results"][f"res://{case}.gd"], (
        f"Instrumented '{case}' does not parse:\n"
        f"{instrumented}\n---\n{batch['output']}"
    )


@pytest.mark.parametrize("case", sorted(CASES))
def test_python_instrumentation_matches_reference_port(case, batch):
    """The precomputed Python instrumentation equals the reference port."""
    source, _, _ = CASES[case]
    entry = batch["files_by_case"][case]
    reference = _inject(source, entry.lines, entry.warning_ignores)

    assert instrument_source(source, replace(entry, file_id=0)) == reference


def test_precompute_port_tracks_the_collector():
    """The package port used for cache entries mirrors the collector too."""
    from gd_tools.coverage import plan_generator

    source = _CORE_COLLECTOR.read_text(encoding="utf-8")
    port_text = Path(plan_generator.__file__).read_text(encoding="utf-8")
    assert "def _gd_find_header_end(" in port_text
    assert "def _gd_detect_body_indent(" in port_text
    assert "def _gd_compute_line_offsets(" in port_text
    assert "def _gd_offset_from_offsets(" in port_text
    assert "def _gd_append_wrapped_spans(" in port_text
    assert "parts.append(" in port_text
    assert "insertions[insert_index].append(" in port_text
    assert "source_lines.insert(" not in port_text
    assert 'endswith("_short")' in port_text
    assert "@warning_ignore(" in port_text
    assert "_AFTER_LINE_BRANCH_TYPES" in port_text
    shift_list = re.search(r"branch_type in \[(.*?)\]", source, re.DOTALL)
    assert shift_list
    collector_types = set(re.findall(r'"([a-z_]+)"', shift_list.group(1)))
    assert collector_types == set(plan_generator._AFTER_LINE_BRANCH_TYPES)


#: Environment variable names shared with the probe scripts below.
_PLAN_ENV = "GD_TOOLS_PROBE_PLAN"
_OUTPUT_ENV = "GD_TOOLS_PROBE_OUTPUT"
_PLAYTEST_PLAN_ENV = "GD_TOOLS_COVERAGE_PLAN"

_ADDON_SOURCE = (
    Path(__file__).resolve().parents[2] / "src" / "gd_tools" / "addons"
)
_ADDON_VERSION = "0.9.0"

_CACHE_SUBJECT = (
    "extends RefCounted\n\n\n"
    "func classify(a: int, cond: bool) -> int:\n"
    "\tif a > 0:\n"
    "\t\treturn 10 if cond else 20\n"
    "\treturn 0\n"
)

_CACHE_HELPER = (
    "extends RefCounted\n\n\n"
    "func double_value(value: int) -> int:\n"
    "\tif value > 0:\n"
    "\t\treturn value * 2\n"
    "\treturn 0\n"
)

_NATIVE_PROBE = (
    "extends SceneTree\n"
    "\n"
    "\n"
    "func _initialize() -> void:\n"
    '\tvar plan_path := OS.get_environment("' + _PLAN_ENV + '")\n'
    '\tvar output_path := OS.get_environment("' + _OUTPUT_ENV + '")\n'
    "\tvar started := Time.get_ticks_usec()\n"
    "\tvar activated := GdToolsNativeCoverage.activate("
    "plan_path, output_path)\n"
    "\tvar activate_usec := Time.get_ticks_usec() - started\n"
    '\tvar subject = load("res://scripts/subject.gd").new()\n'
    "\tvar result: int = subject.classify(1, true)\n"
    "\tsubject.classify(0, false)\n"
    '\tvar helper = load("res://scripts/helper.gd").new()\n'
    "\tvar doubled: int = helper.double_value(3)\n"
    "\thelper.double_value(0)\n"
    "\tGdToolsNativeCoverage.write()\n"
    "\tvar stats: Dictionary = "
    "GdToolsNativeCoverage.get_instrumentation_stats()\n"
    "\tvar payload := {\n"
    '\t\t"activated": activated,\n'
    '\t\t"result": result,\n'
    '\t\t"doubled": doubled,\n'
    '\t\t"stats": stats,\n'
    '\t\t"activate_usec": activate_usec,\n'
    "\t}\n"
    '\tprint("NATIVE_PROBE_JSON:" + JSON.stringify(payload))\n'
    "\tquit(0)\n"
)

_PLAYTEST_PROBE = (
    "extends SceneTree\n"
    "\n"
    "\n"
    "func _initialize() -> void:\n"
    "\tvar coverage = load("
    '"res://addons/gd-tools-coverage/coverage.gd").new()\n'
    "\tcoverage._ready()\n"
    "\tcoverage.set_active(true)\n"
    '\tvar subject = load("res://scripts/subject.gd").new()\n'
    "\tvar result: int = subject.classify(1, true)\n"
    "\tsubject.classify(0, false)\n"
    '\tvar helper = load("res://scripts/helper.gd").new()\n'
    "\tvar doubled: int = helper.double_value(3)\n"
    "\thelper.double_value(0)\n"
    "\tvar flat_hits: Array = coverage.get_hits()\n"
    "\tvar hits: Dictionary = {}\n"
    "\tfor file_id in range(flat_hits.size()):\n"
    "\t\tvar packed: PackedInt64Array = flat_hits[file_id]\n"
    "\t\tif packed.is_empty():\n"
    "\t\t\tcontinue\n"
    "\t\tvar file_hits: Dictionary = {}\n"
    "\t\tfor line_id in range(packed.size()):\n"
    "\t\t\tif packed[line_id] > 0:\n"
    "\t\t\t\tfile_hits[str(line_id)] = packed[line_id]\n"
    "\t\thits[str(file_id)] = file_hits\n"
    "\tvar stats: Dictionary = "
    "coverage.get_instrumentation_stats()\n"
    "\tcoverage.set_active(false)\n"
    "\tcoverage.free()\n"
    "\tvar payload := {\n"
    '\t\t"result": result,\n'
    '\t\t"doubled": doubled,\n'
    '\t\t"hits": hits,\n'
    '\t\t"stats": stats,\n'
    "\t}\n"
    '\tprint("PLAYTEST_PROBE_JSON:" + JSON.stringify(payload))\n'
    "\tquit(0)\n"
)


def _copy_addon(project: Path) -> None:
    """Copy the real coverage addons into a probe project."""
    coverage_dir = project / "addons" / "gd-tools-coverage"
    coverage_dir.mkdir(parents=True)
    shutil.copy2(
        _ADDON_SOURCE / "gd-tools-coverage" / "coverage_core.gd",
        coverage_dir / "coverage_core.gd",
    )
    shutil.copy2(
        _ADDON_SOURCE / "gd-tools-coverage" / "coverage.gd",
        coverage_dir / "coverage.gd",
    )
    (coverage_dir / "_version.txt").write_text(
        _ADDON_VERSION + "\n", encoding="utf-8"
    )
    test_dir = project / "addons" / "gd-tools-test"
    test_dir.mkdir(parents=True)
    shutil.copy2(
        _ADDON_SOURCE / "gd-tools-test" / "gd_tools_native_coverage.gd",
        test_dir / "gd_tools_native_coverage.gd",
    )


def _write_cache_probes(project: Path) -> None:
    """Write both probe scripts under the excluded test directory."""
    test_dir = project / "test"
    test_dir.mkdir(parents=True)
    (test_dir / "probe_native.gd").write_text(_NATIVE_PROBE, encoding="utf-8")
    (test_dir / "probe_playtest.gd").write_text(
        _PLAYTEST_PROBE, encoding="utf-8"
    )


@pytest.fixture(scope="module")
def cache_project(tmp_path_factory, godot_bin):
    """Project with the real addons, two subjects and both probes."""
    project = tmp_path_factory.mktemp("cache-probe") / "project"
    (project / "scripts").mkdir(parents=True)
    (project / "project.godot").write_text(PROJECT_FILE, encoding="utf-8")
    (project / "scripts" / "subject.gd").write_text(
        _CACHE_SUBJECT, encoding="utf-8"
    )
    (project / "scripts" / "helper.gd").write_text(
        _CACHE_HELPER, encoding="utf-8"
    )
    _copy_addon(project)
    _write_cache_probes(project)
    _run(godot_bin, project, "--import")
    return {
        "project": project,
        "godot_version": get_godot_version(godot_bin),
        "godot_bin": godot_bin,
    }


def _prepare_cache(
    cache_project: dict,
    *,
    use_cache: bool = True,
    tracker_name: str = NATIVE_TRACKER_NAME,
) -> tuple[object, Path, Path]:
    """Generate the plan and its instrumentation cache for the probe."""
    project = cache_project["project"]
    plan_dir = project / ".gd-tools" / "coverage"
    plan_dir.mkdir(parents=True, exist_ok=True)
    plan_path = plan_dir / "plan.json"
    cache_path = instrumented_cache_path(plan_path)
    if cache_path.exists():
        cache_path.unlink()
    plan = generate_plan(str(project))
    write_plan_json(plan, str(plan_path))
    status = prepare_instrumented_cache(
        plan,
        project,
        plan_path,
        addon_version=_ADDON_VERSION,
        godot_version=cache_project["godot_version"],
        tracker_name=tracker_name,
        use_cache=use_cache,
    )
    assert status.hit is False
    return plan, plan_path, cache_path


def _run_probe(
    cache_project: dict,
    script: str,
    env_overrides: dict[str, str],
) -> tuple[dict, str]:
    """Run one probe script in a fresh Godot process."""
    env = os.environ.copy()
    env.update(env_overrides)
    result = subprocess.run(
        [
            cache_project["godot_bin"],
            "--headless",
            "--path",
            str(cache_project["project"]),
            "--script",
            script,
        ],
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
        env=env,
    )
    output = result.stdout + result.stderr
    marker = (
        "PLAYTEST_PROBE_JSON:" if "playtest" in script else "NATIVE_PROBE_JSON:"
    )
    for line in reversed(output.splitlines()):
        if line.startswith(marker):
            return json.loads(line[len(marker) :]), output
    raise AssertionError(f"probe emitted no payload:\n{output}")


def _native_probe(
    cache_project: dict, output_path: Path
) -> tuple[dict, str, dict]:
    """Run the native probe and return its payload and coverage output."""
    payload, output = _run_probe(
        cache_project,
        "res://test/probe_native.gd",
        {
            _PLAN_ENV: str(
                cache_project["project"]
                / ".gd-tools"
                / "coverage"
                / "plan.json"
            ),
            _OUTPUT_ENV: str(output_path),
        },
    )
    coverage = json.loads(output_path.read_text(encoding="utf-8"))
    return payload, output, coverage


def _comparable_coverage(data: dict) -> dict:
    """Drop the nondeterministic timestamp before comparing coverage."""
    return {key: value for key, value in data.items() if key != "generated_at"}


def _playtest_probe(
    cache_project: dict,
    plan_path: Path,
) -> tuple[dict, str]:
    """Run the playtest collector probe in a fresh Godot process."""
    return _run_probe(
        cache_project,
        "res://test/probe_playtest.gd",
        {_PLAYTEST_PLAN_ENV: str(plan_path)},
    )


def test_native_collector_reuses_cache_across_worker_processes(
    cache_project, tmp_path
):
    """Two worker processes instrument once, then reuse the cache."""
    plan, _, cache_path = _prepare_cache(cache_project)
    assert len(plan.files) == 2
    cache_bytes = cache_path.read_bytes()
    cache_mtime = cache_path.stat().st_mtime_ns

    first, _, first_coverage = _native_probe(
        cache_project, tmp_path / "first.json"
    )
    second, _, second_coverage = _native_probe(
        cache_project, tmp_path / "second.json"
    )

    for payload in (first, second):
        assert payload["activated"] is True
        assert payload["result"] == 10
        assert payload["doubled"] == 6
        assert payload["stats"] == {"cache_hits": 2, "live": 0}
    assert _comparable_coverage(first_coverage) == _comparable_coverage(
        second_coverage
    )
    assert any(entry.get("hits") for entry in first_coverage.get("files", []))
    assert cache_path.read_bytes() == cache_bytes
    assert cache_path.stat().st_mtime_ns == cache_mtime


def test_native_collector_falls_back_when_cache_missing_or_partial(
    cache_project, tmp_path
):
    """Missing, partial and corrupt caches fall back to live injection."""
    plan, plan_path, cache_path = _prepare_cache(cache_project)
    baseline_payload, _, baseline = _native_probe(
        cache_project, tmp_path / "baseline.json"
    )
    assert baseline_payload["stats"] == {"cache_hits": 2, "live": 0}
    baseline_data = _comparable_coverage(baseline)

    cache_path.unlink()
    missing_payload, _, missing = _native_probe(
        cache_project, tmp_path / "missing.json"
    )
    assert missing_payload["stats"] == {"cache_hits": 0, "live": 2}
    assert _comparable_coverage(missing) == baseline_data

    _prepare_cache(cache_project)
    cache_data = json.loads(cache_path.read_text(encoding="utf-8"))
    cache_data["files"] = cache_data["files"][:1]
    cache_path.write_text(json.dumps(cache_data), encoding="utf-8")
    partial_payload, _, partial = _native_probe(
        cache_project, tmp_path / "partial.json"
    )
    assert partial_payload["stats"] == {"cache_hits": 1, "live": 1}
    assert _comparable_coverage(partial) == baseline_data

    cache_path.write_text('{"cache_version": 1', encoding="utf-8")
    corrupt_payload, _, corrupt = _native_probe(
        cache_project, tmp_path / "corrupt.json"
    )
    assert corrupt_payload["stats"] == {"cache_hits": 0, "live": 2}
    assert _comparable_coverage(corrupt) == baseline_data
    assert plan_path.exists()


def test_native_cached_and_uncached_coverage_outputs_match(
    cache_project, tmp_path
):
    """Cached and live instrumentation produce identical coverage data."""
    _prepare_cache(cache_project)
    cached_payload, _, cached = _native_probe(
        cache_project, tmp_path / "cached.json"
    )
    cache_path = (
        cache_project["project"]
        / ".gd-tools"
        / "coverage"
        / "plan.instrumented.json"
    )
    cache_path.unlink()
    uncached_payload, _, uncached = _native_probe(
        cache_project, tmp_path / "uncached.json"
    )

    assert cached_payload["stats"] == {"cache_hits": 2, "live": 0}
    assert uncached_payload["stats"] == {"cache_hits": 0, "live": 2}
    assert cached_payload["result"] == uncached_payload["result"] == 10
    assert cached_payload["doubled"] == uncached_payload["doubled"] == 6
    assert _comparable_coverage(cached) == _comparable_coverage(uncached)
    assert any(
        entry.get("hits") for entry in cached.get("files", [])
    ), "expected recorded hits so parity is non-vacuous"


def test_playtest_collector_falls_back_unchanged_when_native_cache_present(
    cache_project,
):
    """Playtest ignores a native-tracker cache and records identical hits."""
    _, plan_path, _ = _prepare_cache(
        cache_project, tracker_name=NATIVE_TRACKER_NAME
    )
    cached_present, _ = _playtest_probe(cache_project, plan_path)
    assert cached_present["stats"] == {"cache_hits": 0, "live": 2}

    cache_path = instrumented_cache_path(plan_path)
    cache_path.unlink()
    no_cache, _ = _playtest_probe(cache_project, plan_path)
    assert no_cache["stats"] == {"cache_hits": 0, "live": 2}

    assert cached_present["result"] == no_cache["result"] == 10
    assert cached_present["doubled"] == no_cache["doubled"] == 6
    assert cached_present["hits"] == no_cache["hits"]
    assert cached_present["hits"]


def test_playtest_collector_consumes_cache_for_its_tracker(cache_project):
    """A playtest-tracker cache is reused, with hits matching live."""
    _, plan_path, _ = _prepare_cache(
        cache_project, tracker_name=PLAYTEST_TRACKER_NAME
    )
    cached, _ = _playtest_probe(cache_project, plan_path)
    assert cached["stats"] == {"cache_hits": 2, "live": 0}

    cache_path = instrumented_cache_path(plan_path)
    cache_path.unlink()
    live, _ = _playtest_probe(cache_project, plan_path)
    assert live["stats"] == {"cache_hits": 0, "live": 2}

    assert cached["result"] == live["result"] == 10
    assert cached["doubled"] == live["doubled"] == 6
    assert cached["hits"] == live["hits"]


_CORE_PARITY_RUNNER = (
    "extends SceneTree\n"
    "\n"
    "\n"
    "func _initialize() -> void:\n"
    '\tvar core = load("res://coverage_core.gd")\n'
    "\tvar input: Dictionary = JSON.parse_string(\n"
    '\t\tFileAccess.get_file_as_string("res://parity_cases.json")\n'
    "\t)\n"
    "\tvar results := {}\n"
    "\tfor case in input:\n"
    "\t\tvar item: Dictionary = input[case]\n"
    "\t\tresults[case] = core._inject_trackers(\n"
    '\t\t\tstr(item["source"]), 0, item["lines"], '
    '\t\t\titem["warning_ignores"], "GdToolsNativeCoverage"\n'
    "\t\t)\n"
    '\tprint("CORE_PARITY_JSON:" + JSON.stringify(results))\n'
    "\tquit(0)\n"
)


def _line_dict(line) -> dict:
    return {
        "line": line.line,
        "id": line.id,
        "type": line.type,
        "branch_type": line.branch_type,
        "operand_span": list(line.operand_span) if line.operand_span else None,
    }


def test_core_injection_matches_python_reference_and_exclusions(
    tmp_path, godot_bin
):
    """The real GDScript core matches instrument_source across fixtures."""
    sources = {case: source for case, (source, _, _) in CASES.items()}
    sources["boolop_assert"] = (
        "extends Node\n\n\nfunc check(a: bool, b: bool) -> void:\n"
        "\tassert(a and b)\n\tif a or b:\n\t\tprint(a)\n"
    )
    sources["exclusion_marker"] = (
        "extends Node\n\n\nfunc f(a: int) -> void:\n"
        "\tvar x = 1  # gd-tools: no cover\n\tif a > 0:\n\t\tprint(x)\n"
    )
    for case, source in sources.items():
        (tmp_path / f"{case}.gd").write_text(source, encoding="utf-8")
    plan = generate_plan(str(tmp_path))
    by_name = {Path(f.path).name: f for f in plan.files}

    cases_payload = {}
    expected = {}
    for case, source in sources.items():
        entry = by_name[f"{case}.gd"]
        cases_payload[case] = {
            "source": source,
            "lines": [_line_dict(line) for line in entry.lines],
            "warning_ignores": entry.warning_ignores,
        }
        expected[case] = instrument_source(source, replace(entry, file_id=0))
    assert by_name["exclusion_marker.gd"].excluded_lines == [5]

    (tmp_path / "project.godot").write_text(PROJECT_FILE, encoding="utf-8")
    (tmp_path / "coverage_core.gd").write_text(
        _CORE_COLLECTOR.read_text(encoding="utf-8"), encoding="utf-8"
    )
    (tmp_path / "parity_cases.json").write_text(
        json.dumps(cases_payload), encoding="utf-8"
    )
    (tmp_path / "runner.gd").write_text(_CORE_PARITY_RUNNER, encoding="utf-8")

    output = _run(godot_bin, tmp_path, "--script", "res://runner.gd")
    results = None
    for line in reversed(output.splitlines()):
        if line.startswith("CORE_PARITY_JSON:"):
            results = json.loads(line[len("CORE_PARITY_JSON:") :])
            break
    assert results is not None, f"core runner emitted no result:\n{output}"
    for case, expected_output in expected.items():
        assert results[case] == expected_output, (
            f"GDScript core diverged from instrument_source for '{case}':\n"
            f"--- core ---\n{results[case]}\n--- python ---\n{expected_output}"
        )
    assert "hit(" not in results["exclusion_marker"].split("\n")[4]


_HIT_PARITY_PROBE = (
    "extends SceneTree\n"
    "\n\n"
    'const CORE = preload("res://addons/gd-tools-coverage/coverage_core.gd")\n'
    "\n\n"
    "func _snapshot(hits: Array) -> Array:\n"
    "\tvar out: Array = []\n"
    "\tfor packed in hits:\n"
    "\t\tvar values: Array = []\n"
    "\t\tfor value in packed:\n"
    "\t\t\tvalues.append(int(value))\n"
    "\t\tout.append(values)\n"
    "\treturn out\n"
    "\n\n"
    "func _initialize() -> void:\n"
    "\tvar sequence: Array = [\n"
    "\t\t[-1, 0], [0, -1], [2, 4], [2, 4], [2, 1],\n"
    "\t\t[0, 0], [0, 0], [1, 0],\n"
    "\t]\n"
    "\tvar core_hits: Array[PackedInt64Array] = []\n"
    "\tfor pair in sequence:\n"
    "\t\tCORE.record_hit(core_hits, int(pair[0]), int(pair[1]))\n"
    "\tvar expected_files: Array = CORE.build_coverage_json(\n"
    "\t\tcore_hits, [], {}\n"
    '\t)["files"]\n'
    "\n"
    "\t# Native collector: inactive hits are ignored; active hits match core.\n"
    "\tGdToolsNativeCoverage.hit(9, 9)\n"
    "\tvar plan_path := ProjectSettings.globalize_path(\n"
    '\t\t"res://hit_plan.json"\n'
    "\t)\n"
    "\tvar output_path := ProjectSettings.globalize_path(\n"
    '\t\t"res://hit_parity_native.json"\n'
    "\t)\n"
    "\tvar activated := GdToolsNativeCoverage.activate(plan_path, output_path)\n"
    "\tfor pair in sequence:\n"
    "\t\tGdToolsNativeCoverage.hit(int(pair[0]), int(pair[1]))\n"
    "\tvar wrote := GdToolsNativeCoverage.write()\n"
    "\tvar native_payload: Dictionary = JSON.parse_string(\n"
    "\t\tFileAccess.get_file_as_string(output_path)\n"
    "\t)\n"
    "\n"
    "\t# Playtest collector: inactive hits ignored; active hits match core.\n"
    "\tvar coverage = load(\n"
    '\t\t"res://addons/gd-tools-coverage/coverage.gd"\n'
    "\t).new()\n"
    "\tcoverage.reset()\n"
    "\tcoverage.set_active(false)\n"
    "\tGdToolsCoverage.hit(9, 9)\n"
    "\tcoverage.set_active(true)\n"
    "\tfor pair in sequence:\n"
    "\t\tGdToolsCoverage.hit(int(pair[0]), int(pair[1]))\n"
    "\tvar playtest_hits: Array = coverage.get_hits()\n"
    "\tvar playtest_files: Array = CORE.build_coverage_json(\n"
    "\t\tplaytest_hits, [], {}\n"
    '\t)["files"]\n'
    "\tcoverage.set_active(false)\n"
    "\tcoverage.free()\n"
    "\n"
    "\tvar payload := {\n"
    '\t\t"activated": activated,\n'
    '\t\t"wrote": wrote,\n'
    '\t\t"expected_snapshot": _snapshot(core_hits),\n'
    '\t\t"expected_files": expected_files,\n'
    '\t\t"native_files": native_payload.get("files", []),\n'
    '\t\t"playtest_snapshot": _snapshot(playtest_hits),\n'
    '\t\t"playtest_files": playtest_files,\n'
    "\t}\n"
    '\tprint("HIT_PARITY_JSON:" + JSON.stringify(payload))\n'
    "\tquit(0)\n"
)


def test_collector_hit_matches_core_record_hit(tmp_path, godot_bin):
    """Both collectors' inline hit() behaves like CORE.record_hit()."""
    project = tmp_path / "project"
    project.mkdir()
    (project / "project.godot").write_text(PROJECT_FILE, encoding="utf-8")
    _copy_addon(project)
    (project / "hit_plan.json").write_text(
        json.dumps({"version": 1, "files": []}), encoding="utf-8"
    )
    (project / "hit_probe.gd").write_text(_HIT_PARITY_PROBE, encoding="utf-8")
    _run(godot_bin, project, "--import")

    output = _run(godot_bin, project, "--script", "res://hit_probe.gd")
    payload = None
    for line in reversed(output.splitlines()):
        if line.startswith("HIT_PARITY_JSON:"):
            payload = json.loads(line[len("HIT_PARITY_JSON:") :])
            break
    assert payload is not None, f"hit parity probe emitted nothing:\n{output}"
    assert payload["activated"] is True
    assert payload["wrote"] is True
    assert payload["native_files"] == payload["expected_files"]
    assert payload["playtest_files"] == payload["expected_files"]
    assert payload["playtest_snapshot"] == payload["expected_snapshot"]
    assert payload["expected_snapshot"][2][4] == 2
    assert 9 not in {item["file_id"] for item in payload["native_files"]}


def test_native_and_playtest_coverage_outputs_match(cache_project, tmp_path):
    """Native and playtest collectors report identical coverage JSON."""
    _prepare_cache(cache_project, tracker_name=NATIVE_TRACKER_NAME)
    _, _, native = _native_probe(cache_project, tmp_path / "native.json")
    _prepare_cache(cache_project, tracker_name=PLAYTEST_TRACKER_NAME)
    playtest, _ = _playtest_probe(
        cache_project,
        cache_project["project"] / ".gd-tools" / "coverage" / "plan.json",
    )
    native_hits = {
        str(entry["file_id"]): entry["hits"] for entry in native["files"]
    }
    assert native_hits == playtest["hits"]
    assert any(native_hits.values()), "parity must be non-vacuous"


@pytest.mark.skipif(
    os.environ.get("GD_TOOLS_RUN_BENCHMARK") != "1",
    reason="set GD_TOOLS_RUN_BENCHMARK=1 to run startup benchmarks",
)
def test_benchmark_native_activation_cached_vs_live(
    tmp_path_factory, godot_bin
):
    """Measure collector activation time cached vs live on 40 scripts."""
    project = tmp_path_factory.mktemp("cache-bench") / "project"
    (project / "scripts").mkdir(parents=True)
    (project / "project.godot").write_text(PROJECT_FILE, encoding="utf-8")
    block = [
        "extends RefCounted",
        "",
        "",
    ]
    for func_index in range(30):
        block += [
            f"func classify_{func_index}(a: int, cond: bool) -> int:",
            "\tif a > 0:",
            "\t\treturn 10 if cond else 20",
            "\treturn 0",
            "",
            "",
        ]
    subject = "\n".join(block)
    for index in range(40):
        (project / "scripts" / f"subject_{index:02d}.gd").write_text(
            subject, encoding="utf-8"
        )
    (project / "test").mkdir()
    (project / "test" / "bench_probe.gd").write_text(
        "extends SceneTree\n"
        "\n"
        "\n"
        "func _initialize() -> void:\n"
        '\tvar plan_path := OS.get_environment("' + _PLAN_ENV + '")\n'
        '\tvar output_path := OS.get_environment("' + _OUTPUT_ENV + '")\n'
        "\tvar started := Time.get_ticks_usec()\n"
        "\tvar activated := GdToolsNativeCoverage.activate("
        "plan_path, output_path)\n"
        "\tvar elapsed := Time.get_ticks_usec() - started\n"
        "\tvar stats: Dictionary = "
        "GdToolsNativeCoverage.get_instrumentation_stats()\n"
        '\tprint("BENCH_PROBE_JSON:" + JSON.stringify('
        '{"activated": activated, "usec": elapsed, "stats": stats}))\n'
        "\tquit(0)\n",
        encoding="utf-8",
    )
    _copy_addon(project)
    _run(godot_bin, project, "--import")
    benchmark = {
        "project": project,
        "godot_version": get_godot_version(godot_bin),
        "godot_bin": godot_bin,
    }
    _prepare_cache(benchmark)
    plan_path = project / ".gd-tools" / "coverage" / "plan.json"
    cache_path = instrumented_cache_path(plan_path)
    cache_bytes = cache_path.read_bytes()
    env_base = os.environ.copy()
    env_base[_PLAN_ENV] = str(plan_path)
    output_dir = tmp_path_factory.mktemp("bench-out")

    def _measure(label: str, run_index: int) -> dict:
        output_path = output_dir / f"{label}_{run_index}.json"
        env = env_base.copy()
        env[_OUTPUT_ENV] = str(output_path)
        start = time.perf_counter()
        result = subprocess.run(
            [
                godot_bin,
                "--headless",
                "--path",
                str(project),
                "--script",
                "res://test/bench_probe.gd",
            ],
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
            env=env,
        )
        wall = time.perf_counter() - start
        output = result.stdout + result.stderr
        payload = None
        for line in reversed(output.splitlines()):
            if line.startswith("BENCH_PROBE_JSON:"):
                payload = json.loads(line[len("BENCH_PROBE_JSON:") :])
                break
        assert payload is not None, output
        payload["wall_seconds"] = round(wall, 4)
        return payload

    # Warm the OS caches and the Godot process start before measuring.
    _measure("warmup", 0)
    runs: dict[str, list[dict]] = {"cached": [], "live": []}
    for run_index in range(3):
        order = ("live", "cached") if run_index % 2 == 0 else ("cached", "live")
        for label in order:
            if label == "live":
                cache_path.unlink(missing_ok=True)
            else:
                cache_path.write_bytes(cache_bytes)
            runs[label].append(_measure(label, run_index))

    def _median(values: list[float]) -> float:
        ordered = sorted(values)
        return ordered[len(ordered) // 2]

    summary: dict[str, object] = {}
    for label in ("cached", "live"):
        entries = runs[label]
        expected = (
            {"cache_hits": 40, "live": 0}
            if label == "cached"
            else {"cache_hits": 0, "live": 40}
        )
        for entry in entries:
            assert entry["activated"] is True
            assert entry["stats"] == expected
        summary[label] = {
            "median_usec": _median([e["usec"] for e in entries]),
            "median_wall_seconds": round(
                _median([e["wall_seconds"] for e in entries]), 4
            ),
            "runs": entries,
        }
    summary["files"] = 40
    print("NATIVE_ACTIVATION_BENCHMARK " + json.dumps(summary))
    # Cache-hit stats above are the deterministic gate; the median timing
    # comparison is evidence only and must not gate CI on wall-clock noise.


@pytest.mark.skipif(
    os.environ.get("GD_TOOLS_RUN_BENCHMARK") != "1",
    reason="set GD_TOOLS_RUN_BENCHMARK=1 to run startup benchmarks",
)
def test_benchmark_edit_test_coverage_stage(tmp_path_factory, godot_bin):
    """Measure the CLI edit-test coverage stage with and without cache."""
    fixture = (
        Path(__file__).resolve().parents[1]
        / "fixtures"
        / "projects"
        / "native_test_project"
    )
    project = tmp_path_factory.mktemp("coverage-cli-bench") / "project"
    shutil.copytree(fixture, project)
    shutil.copytree(
        _ADDON_SOURCE / "gd-tools-test",
        project / "addons" / "gd-tools-test",
    )
    shutil.copytree(
        _ADDON_SOURCE / "gd-tools-coverage",
        project / "addons" / "gd-tools-coverage",
    )
    for addon in ("gd-tools-test", "gd-tools-coverage"):
        (project / "addons" / addon / "_version.txt").write_text(
            f"{gd_tools.__version__}\n", encoding="utf-8"
        )
    shutil.rmtree(project / "test")
    (project / "test").mkdir()
    suite_source = (
        "extends GdToolsTest\n\n\n"
        "func test_passes() -> void:\n"
        "    assert_true(true)\n"
    )
    for index in range(14):
        (project / "test" / f"bench_{index:02d}_suite.gd").write_text(
            suite_source, encoding="utf-8"
        )

    src_dir = _ADDON_SOURCE.parents[1]
    env = os.environ.copy()
    env.update(
        {
            "GODOT_BIN": godot_bin,
            "GD_TOOLS_NO_UPDATE_CHECK": "1",
            "PYTHONIOENCODING": "utf-8",
        }
    )
    inherited_pythonpath = env.get("PYTHONPATH")
    env["PYTHONPATH"] = (
        f"{src_dir}{os.pathsep}{inherited_pythonpath}"
        if inherited_pythonpath
        else str(src_dir)
    )

    def _run(*extra_args: str) -> tuple[float, str]:
        started = time.perf_counter()
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "gd_tools",
                "--verbose",
                "test",
                "--no-exit-code",
                "--coverage",
                *extra_args,
            ],
            cwd=project,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=300,
        )
        elapsed = time.perf_counter() - started
        output = result.stdout + result.stderr
        assert result.returncode == 0, output
        assert "test(s) passed" in output, output
        return elapsed, output

    cold_seconds, cold_output = _run()
    warm_seconds, warm_output = _run()
    subject = project / "scripts" / "coverage_subject.gd"
    subject.write_text(
        subject.read_text(encoding="utf-8")
        + "\n\nfunc _benchmark_probe() -> int:\n\treturn 1\n",
        encoding="utf-8",
    )
    edit_seconds, edit_output = _run()
    settled_seconds, settled_output = _run()
    bypass_seconds, bypass_output = _run("--no-cache")

    cache_path = project / ".gd-tools" / "coverage" / "plan.instrumented.json"
    payload = {
        "suites": 14,
        "cold_seconds": round(cold_seconds, 4),
        "warm_seconds": round(warm_seconds, 4),
        "edit_seconds": round(edit_seconds, 4),
        "settled_seconds": round(settled_seconds, 4),
        "bypass_seconds": round(bypass_seconds, 4),
        "cold_cache_hit": "Coverage instrumentation cache hit" in cold_output,
        "warm_cache_hit": "Coverage instrumentation cache hit" in warm_output,
        "edit_cache_hit": "Coverage instrumentation cache hit" in edit_output,
        "settled_cache_hit": "Coverage instrumentation cache hit"
        in settled_output,
        "bypass_cache_hit": "Coverage instrumentation cache hit"
        in bypass_output,
        "bypass_cache_miss": "Coverage instrumentation cache miss"
        in bypass_output,
        "cache_present": cache_path.is_file(),
        "warm_speedup_vs_bypass": round(
            bypass_seconds / max(warm_seconds, 1e-9), 2
        ),
    }
    print("COVERAGE_EDIT_BENCHMARK " + json.dumps(payload))
    assert payload["cold_cache_hit"] is False
    assert payload["warm_cache_hit"] is True
    assert payload["settled_cache_hit"] is True
    assert payload["bypass_cache_hit"] is False
    assert payload["bypass_cache_miss"] is True
    assert payload["cache_present"] is True
