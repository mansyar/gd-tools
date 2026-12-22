"""Content-hash cache for the Godot import step.

Every ``gd-tools test`` invocation historically ran
``godot --headless --import`` unconditionally, but repeat runs on an
unchanged project resolve the same import result. The import freshness is
cached under ``.gd-tools/native/import-cache/`` keyed by a SHA-256 digest
of everything the import depends on: ``project.godot``, every
import-relevant project file (scripts, scenes, resources, imported asset
sources, bundled addon scripts), and the Godot binary version.

Repeat key computation is accelerated by a persisted ``(mtime_ns, size)``
fast-stat index (``stat-index.json``) beside the freshness entry. A file
whose stat signature is unchanged reuses its recorded digest instead of
re-reading and hashing it. Scripts (``.gd``) are digested through a
declaration projection covering the constructs that affect Godot's
``global_script_class_cache.cfg`` (``class_name``, ``extends``,
``@icon``, ``tool``/``@tool``); body and comment edits therefore do not
invalidate the import cache. Sources that cannot be projected tolerantly
fall back to a full-file hash.

Like the preflight cache, this is a pure optimization. Every read or write
error fails open and behaves exactly like a cache miss so a broken cache
can never fail a run.
"""

from __future__ import annotations

import hashlib
import os
from collections.abc import Iterator
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from gd_tools import output
from gd_tools.native_test.preflight_cache import _hash_file
from gd_tools.native_test.protocol import write_json_atomic

# v2 hashes ``.gd`` scripts through their declaration projection instead
# of the whole file, so v1 entries are incompatible and fail open.
IMPORT_CACHE_SCHEMA_VERSION = 2
STAT_INDEX_SCHEMA_VERSION = 1

_STATE_FILENAME = "state.json"
_STAT_INDEX_FILENAME = "stat-index.json"
_DEFAULT_CACHE_RELATIVE = Path(".gd-tools") / "native" / "import-cache"

# Bumping this prefix invalidates every recorded script digest.
_GD_DECLARATION_PREFIX = "gd-declarations:v1\n"

_EXCLUDED_DIR_NAMES = frozenset(
    {".git", ".godot", ".gd-tools", ".vscode", ".idea", "__pycache__"}
)

# Everything Godot's import step consumes: scripts, scenes, resources,
# ``.import`` sidecars, project/addon metadata, and the asset sources that
# get imported (textures, audio, fonts, models, translations, shaders).
_IMPORT_FILE_SUFFIXES = frozenset(
    {
        ".bmp",
        ".cfg",
        ".csv",
        ".fbx",
        ".gd",
        ".gdextension",
        ".gdshader",
        ".gdshaderinc",
        ".gltf",
        ".glb",
        ".import",
        ".jpeg",
        ".jpg",
        ".mp3",
        ".obj",
        ".ogg",
        ".otf",
        ".png",
        ".res",
        ".scn",
        ".svg",
        ".theme",
        ".tres",
        ".tscn",
        ".toml",
        ".ttf",
        ".wav",
        ".webp",
        ".woff",
        ".woff2",
    }
)

_IDENT_START = frozenset(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_"
)
_IDENT_CHARS = _IDENT_START | frozenset("0123456789")
_GD_DECLARATION_KEYWORDS = frozenset({"class_name", "extends", "tool"})
_OPEN_BRACKETS = frozenset("([{")
_CLOSE_BRACKETS = {")": "(", "]": "[", "}": "{"}

# (kind, text, line, column) tokens produced by the tolerant GDScript
# lexer used for declaration projection.
_Token = tuple[str, str, int, int]


class ImportCacheStatus(BaseModel):
    """Outcome of an import-freshness cache lookup."""

    hit: bool
    reason: str


class _CachedImportPayload(BaseModel):
    """Envelope persisted as the single import-freshness entry."""

    model_config = ConfigDict(extra="forbid")

    schema_version: int = IMPORT_CACHE_SCHEMA_VERSION
    cache_key: str


class _StatIndexEntry(BaseModel):
    """One file's fast-stat signature and the digest recorded for it."""

    model_config = ConfigDict(extra="forbid")

    mtime_ns: int
    size: int
    digest: str


class _StatIndexPayload(BaseModel):
    """Envelope persisted as the fast-stat index."""

    model_config = ConfigDict(extra="forbid")

    schema_version: int = STAT_INDEX_SCHEMA_VERSION
    files: dict[str, _StatIndexEntry] = Field(default_factory=dict)


def _lex_gd_string(
    source: str, index: int, line: int, col: int
) -> tuple[str | None, int, int, int]:
    """Scan one GDScript string literal starting at ``index``.

    Returns:
        ``(text, new_index, new_line, new_col)`` where ``text`` is
        ``None`` when the literal is unterminated (malformed source).
    """
    length = len(source)
    quote = source[index]
    triple = source.startswith(quote * 3, index)
    delimiter = quote * 3 if triple else quote
    start = index
    index += len(delimiter)
    col += len(delimiter)
    while index < length:
        char = source[index]
        if char == "\\":
            index += 1
            col += 1
            if index >= length:
                return None, index, line, col
            escaped = source[index]
            if escaped == "\r":
                if index + 1 < length and source[index + 1] == "\n":
                    index += 1
                index += 1
                line += 1
                col = 0
                continue
            if escaped == "\n":
                index += 1
                line += 1
                col = 0
                continue
            index += 1
            col += 1
            continue
        if source.startswith(delimiter, index):
            index += len(delimiter)
            col += len(delimiter)
            return source[start:index], index, line, col
        if char in "\r\n":
            if not triple:
                return None, index, line, col
            if char == "\r":
                if index + 1 < length and source[index + 1] == "\n":
                    index += 1
                index += 1
            else:
                index += 1
            line += 1
            col = 0
            continue
        index += 1
        col += 1
    return None, index, line, col


def _lex_gd(source: str) -> list[_Token] | None:
    """Tokenize GDScript source for declaration projection.

    Only the lexical detail needed to find top-level declarations and
    comments is preserved: identifiers, string literals, single-character
    punctuation, and newlines. Returns ``None`` when a string literal is
    unterminated.
    """
    tokens: list[_Token] = []
    index = 0
    line = 1
    col = 0
    length = len(source)
    while index < length:
        char = source[index]
        if char in "\r\n":
            if char == "\r" and index + 1 < length:
                if source[index + 1] == "\n":
                    index += 1
            tokens.append(("newline", "\n", line, col))
            index += 1
            line += 1
            col = 0
            continue
        if char in " \t":
            index += 1
            col += 1
            continue
        if char == "#":
            while index < length and source[index] not in "\r\n":
                index += 1
                col += 1
            continue
        if char in "\"'":
            start_line = line
            start_col = col
            text, index, line, col = _lex_gd_string(source, index, line, col)
            if text is None:
                return None
            tokens.append(("string", text, start_line, start_col))
            continue
        if char in _IDENT_START:
            start = index
            start_col = col
            while index < length and source[index] in _IDENT_CHARS:
                index += 1
                col += 1
            tokens.append(("ident", source[start:index], line, start_col))
            continue
        tokens.append(("other", char, line, col))
        index += 1
        col += 1
    return tokens


def _needs_space(previous: str, current: str) -> bool:
    """Decide whether two adjacent projection tokens need a separator."""
    if previous in "@([{.":
        return False
    if current in ")]}.,:([":
        return False
    return True


def _normalize_tokens(tokens: list[_Token]) -> str:
    """Join tokens into one canonical declaration string."""
    parts: list[str] = []
    for position, (_kind, text, _line, _col) in enumerate(tokens):
        if position:
            previous = tokens[position - 1][1]
            if _needs_space(previous, text):
                parts.append(" ")
        parts.append(text)
    return "".join(parts)


def _matching_bracket(tokens: list[_Token], start: int) -> int | None:
    """Return the index of the bracket closing the one at ``start``."""
    stack: list[str] = []
    for position in range(start, len(tokens)):
        kind, text, _line, _col = tokens[position]
        if kind != "other":
            continue
        if text in _OPEN_BRACKETS:
            stack.append(text)
        elif text in _CLOSE_BRACKETS:
            if not stack:
                return None
            if _CLOSE_BRACKETS[text] != stack.pop():
                return None
            if not stack:
                return position
    return None


def _project_annotation(
    tokens: list[_Token], index: int
) -> tuple[str | None, int]:
    """Project one ``@annotation`` at ``index``.

    Returns:
        ``(declaration_text, next_index)``; declaration text is empty for
        annotations that do not affect the script-class cache, and
        ``None`` marks malformed input that forces full hashing.
    """
    if index + 1 >= len(tokens):
        return None, index
    name_token = tokens[index + 1]
    if name_token[0] != "ident":
        return None, index
    name = name_token[1]
    cursor = index + 2
    has_arguments = cursor < len(tokens) and tokens[cursor][1] == "("
    end = cursor
    if has_arguments:
        closing = _matching_bracket(tokens, cursor)
        if closing is None or tokens[closing][1] != ")":
            return None, index
        end = closing + 1
    if name == "icon":
        if not has_arguments:
            return None, index
        return _normalize_tokens(tokens[index:end]), end
    if name == "tool":
        return _normalize_tokens(tokens[index:end]), end
    return "", end


def _project_statement(tokens: list[_Token], top_level: bool) -> str | None:
    """Project one top-level logical statement into declaration text.

    Returns ``None`` for malformed declarations so callers can fall back
    to full-file hashing.
    """
    if not top_level or not tokens:
        return ""
    index = 0
    parts: list[str] = []
    while index < len(tokens) and tokens[index][1] == "@":
        text, index = _project_annotation(tokens, index)
        if text is None:
            return None
        if text:
            parts.append(text)
    if index < len(tokens):
        keyword = tokens[index]
        if keyword[0] == "ident" and keyword[1] in _GD_DECLARATION_KEYWORDS:
            remainder = tokens[index:]
            if keyword[1] == "class_name":
                if (
                    len(remainder) < 2
                    or remainder[1][0] != "ident"
                    or remainder[1][1] in _GD_DECLARATION_KEYWORDS
                ):
                    return None
            elif keyword[1] == "extends":
                if len(remainder) < 2:
                    return None
            parts.append(_normalize_tokens(remainder))
    return "\n".join(part for part in parts if part)


def _gd_declaration_projection(source: str) -> str | None:
    """Extract declaration-affecting top-level constructs from GDScript.

    Covers ``class_name``, ``extends``, ``@icon``, ``tool`` and ``@tool``
    — the inputs that affect ``.godot/global_script_class_cache.cfg``.
    Comments, bodies, and indented inner classes are ignored.

    Returns:
        Canonical declaration text, or ``None`` when the source is
        malformed and must be hashed in full.
    """
    source = source.lstrip("\ufeff")
    tokens = _lex_gd(source)
    if tokens is None:
        return None
    declarations: list[str] = []
    statement: list[_Token] = []
    brackets: list[str] = []
    top_level = False
    for token in tokens:
        kind, text, _line, col = token
        if kind == "newline":
            if not statement:
                continue
            continued = statement[-1][1] == "\\"
            if not brackets and not continued:
                projection = _project_statement(statement, top_level)
                if projection is None:
                    return None
                if projection:
                    declarations.append(projection)
                statement = []
                top_level = False
            continue
        if not statement:
            top_level = col == 0
        statement.append(token)
        if kind == "other":
            if text in _OPEN_BRACKETS:
                brackets.append(text)
            elif text in _CLOSE_BRACKETS:
                if not brackets or _CLOSE_BRACKETS[text] != brackets.pop():
                    return None
    if brackets:
        return None
    if statement:
        if statement[-1][1] == "\\":
            return None
        projection = _project_statement(statement, top_level)
        if projection is None:
            return None
        if projection:
            declarations.append(projection)
    return "\n".join(declarations)


def _digest_file(path: Path) -> str:
    """Return the cache-key digest for one import-relevant file.

    ``.gd`` scripts are digested through their declaration projection
    (falling back to the full-file SHA-256 when the source cannot be
    parsed tolerantly); every other file is SHA-256 hashed in full.
    """
    if path.suffix.lower() == ".gd":
        try:
            source = path.read_text(encoding="utf-8")
        except OSError:
            return "absent"
        except UnicodeDecodeError:
            return _hash_file(path)
        projection = _gd_declaration_projection(source)
        if projection is None:
            return _hash_file(path)
        payload = f"{_GD_DECLARATION_PREFIX}{projection}"
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return _hash_file(path)


def _load_stat_index(cache_dir: Path) -> dict[str, _StatIndexEntry] | None:
    """Load the persisted fast-stat index, failing open to ``None``."""
    index_path = cache_dir / _STAT_INDEX_FILENAME
    try:
        payload = _StatIndexPayload.model_validate_json(
            index_path.read_text(encoding="utf-8")
        )
    except (OSError, ValueError):
        return None
    if payload.schema_version != STAT_INDEX_SCHEMA_VERSION:
        return None
    return payload.files


def _store_stat_index(
    cache_dir: Path, files: dict[str, _StatIndexEntry]
) -> bool:
    """Persist the fast-stat index atomically, failing open."""
    payload = _StatIndexPayload(files=files)
    try:
        write_json_atomic(cache_dir / _STAT_INDEX_FILENAME, payload)
    except OSError as error:
        output.print_verbose(f"Import stat index store failed: {error}")
        return False
    return True


def _stat_signature(path: Path) -> tuple[int, int] | None:
    """Return ``(mtime_ns, size)`` for ``path``, or ``None`` if absent."""
    try:
        stat = path.stat()
    except OSError:
        return None
    return stat.st_mtime_ns, stat.st_size


def _iter_import_inputs(project_root: Path) -> Iterator[Path]:
    """Yield import-relevant project files in deterministic order.

    Standard VCS/tooling/cache directories are pruned from the walk so
    their contents never participate in the cache key.
    """
    for dirpath, dirnames, filenames in os.walk(project_root):
        dirnames[:] = sorted(
            name for name in dirnames if name not in _EXCLUDED_DIR_NAMES
        )
        for filename in sorted(filenames):
            path = Path(dirpath) / filename
            # Lowercase: Windows projects routinely carry uppercase
            # extensions (``.PNG``, ``.GD``); a case-sensitive check
            # silently dropped them from the import key.
            if path.suffix.lower() in _IMPORT_FILE_SUFFIXES:
                yield path


def compute_import_cache_key(
    project_root: Path,
    *,
    godot_version: str,
    cache_dir: Path | None = None,
) -> str:
    """Build the cache key for the project's import inputs.

    Repeated calls reuse the persisted fast-stat index stored in
    ``cache_dir`` (defaulting to the import-cache directory under the
    project root): files whose ``(mtime_ns, size)`` signature is unchanged
    skip hashing and reuse their recorded digest. Missing, corrupt, or
    unwritable index state falls back to hashing every file and is
    rewritten atomically when possible.

    Args:
        project_root: Resolved Godot project root.
        godot_version: Version string of the resolved Godot binary.
        cache_dir: Directory holding the import cache; defaults to
            ``<project_root>/.gd-tools/native/import-cache``.

    Returns:
        The SHA-256 hex digest of the canonical key components. A file
        that cannot be read hashes as ``absent`` so the key stays
        deterministic for the same project state.
    """
    index_dir = (
        cache_dir
        if cache_dir is not None
        else project_root / _DEFAULT_CACHE_RELATIVE
    )
    loaded = _load_stat_index(index_dir)
    previous = loaded or {}
    current: dict[str, _StatIndexEntry] = {}

    def digest_for(path: Path, relative: str) -> str:
        signature = _stat_signature(path)
        if signature is not None:
            entry = previous.get(relative)
            if entry is not None and (entry.mtime_ns, entry.size) == signature:
                current[relative] = entry
                return entry.digest
        digest = _digest_file(path)
        if signature is not None:
            current[relative] = _StatIndexEntry(
                mtime_ns=signature[0],
                size=signature[1],
                digest=digest,
            )
        return digest

    components = [
        f"schema:{IMPORT_CACHE_SCHEMA_VERSION}",
        f"godot:{godot_version}",
        "project.godot:"
        + digest_for(project_root / "project.godot", "project.godot"),
    ]
    for path in _iter_import_inputs(project_root):
        relative = path.relative_to(project_root).as_posix()
        components.append(f"{relative}:{digest_for(path, relative)}")
    if loaded != current:
        _store_stat_index(index_dir, current)
    digest = hashlib.sha256("\n".join(components).encode("utf-8"))
    return digest.hexdigest()


def check_import_cache(
    cache_dir: Path, cache_key: str, project_root: Path | None = None
) -> ImportCacheStatus:
    """Check whether the last successful import matches the current key.

    Args:
        cache_dir: Directory holding the import-freshness entry.
        cache_key: Key returned by ``compute_import_cache_key``.
        project_root: Optional project root used to verify the imported
            outputs still exist. When given, a missing ``.godot/``
            directory is a miss even if the entry matches, because the
            import products themselves are gone.

    Returns:
        A hit when the recorded freshness matches ``cache_key`` and (when
        ``project_root`` is given) ``.godot/`` exists; any missing,
        unreadable, or mismatched entry is a miss with a human-readable
        reason.
    """
    if project_root is not None and not (project_root / ".godot").is_dir():
        reason = ".godot directory missing"
        output.print_verbose(f"Import cache miss: {reason}")
        return ImportCacheStatus(hit=False, reason=reason)
    entry_path = cache_dir / _STATE_FILENAME
    try:
        payload = _CachedImportPayload.model_validate_json(
            entry_path.read_text(encoding="utf-8")
        )
    except FileNotFoundError:
        reason = "no cached import entry"
    except (OSError, ValueError):
        reason = "cache entry unreadable"
    else:
        if payload.schema_version != IMPORT_CACHE_SCHEMA_VERSION:
            reason = "incompatible cache entry"
        elif payload.cache_key != cache_key:
            reason = "project changed since last import"
        else:
            output.print_verbose("Import cache hit: project unchanged")
            return ImportCacheStatus(
                hit=True, reason="project unchanged since last import"
            )
    output.print_verbose(f"Import cache miss: {reason}")
    return ImportCacheStatus(hit=False, reason=reason)


def store_import_freshness(cache_dir: Path, cache_key: str) -> bool:
    """Persist a successful import's freshness atomically, failing open.

    Args:
        cache_dir: Directory holding the import-freshness entry.
        cache_key: Key returned by ``compute_import_cache_key``.

    Returns:
        ``True`` when the entry was stored, ``False`` when storing failed.
    """
    payload = _CachedImportPayload(cache_key=cache_key)
    entry_path = cache_dir / _STATE_FILENAME
    try:
        write_json_atomic(entry_path, payload)
    except OSError as error:
        output.print_verbose(f"Import cache store failed: {error}")
        return False
    output.print_verbose("Import freshness stored in cache")
    return True
