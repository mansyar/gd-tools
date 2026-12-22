"""Unit tests for the native import-freshness content-hash cache."""

import json
import os
import shutil
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest

from gd_tools.native_test import import_cache
from gd_tools.native_test.import_cache import (
    IMPORT_CACHE_SCHEMA_VERSION,
    STAT_INDEX_SCHEMA_VERSION,
    check_import_cache,
    compute_import_cache_key,
    store_import_freshness,
)

pytestmark = pytest.mark.unit


def _write_project(
    root, *, godot_content="[application]\n", script_content="# player\n"
):
    """Create a minimal Godot project with import-relevant files."""
    (root / "src").mkdir(parents=True, exist_ok=True)
    (root / "scenes").mkdir(exist_ok=True)
    (root / "addons" / "gd-tools-test").mkdir(parents=True, exist_ok=True)
    (root / "project.godot").write_text(godot_content, encoding="utf-8")
    (root / "src" / "player.gd").write_text(script_content, encoding="utf-8")
    (root / "scenes" / "arena.tscn").write_text("[node]\n", encoding="utf-8")
    (root / "scenes" / "arena.tscn.import").write_text(
        "[remap]\n", encoding="utf-8"
    )
    (root / "addons" / "gd-tools-test" / "gd_tools_test.gd").write_text(
        "# addon\n", encoding="utf-8"
    )


def _default_cache_dir(root):
    """Return the project-local import-cache directory."""
    return root / ".gd-tools" / "native" / "import-cache"


def test_import_cache_key_is_deterministic_for_identical_inputs(tmp_path):
    """The same project state produces the same cache key across calls."""
    _write_project(tmp_path)
    first = compute_import_cache_key(tmp_path, godot_version="4.5.2")
    second = compute_import_cache_key(tmp_path, godot_version="4.5.2")
    assert first == second
    assert len(first) == 64


@pytest.mark.parametrize(
    "mutate",
    [
        lambda root: (root / "src" / "player.gd").write_text(
            "class_name Player\n", encoding="utf-8"
        ),
        lambda root: (root / "scenes" / "arena.tscn").write_text(
            "[node]\n# changed\n", encoding="utf-8"
        ),
        lambda root: (root / "scenes" / "arena.tscn.import").write_text(
            "[remap]\nuid=1\n", encoding="utf-8"
        ),
        lambda root: (root / "project.godot").write_text(
            "[application]\nconfig_version=6\n", encoding="utf-8"
        ),
        lambda root: (
            root / "addons" / "gd-tools-test" / "gd_tools_test.gd"
        ).write_text("class_name GdToolsTest\n", encoding="utf-8"),
        lambda root: (root / "src" / "new_scene.tscn").write_text(
            "[node]\n", encoding="utf-8"
        ),
    ],
    ids=[
        "script-declaration",
        "scene-file",
        "import-file",
        "project-godot",
        "addon-declaration",
        "added-file",
    ],
)
def test_import_cache_key_changes_when_project_inputs_change(tmp_path, mutate):
    """Declaration or asset changes invalidate the key."""
    _write_project(tmp_path)
    before = compute_import_cache_key(tmp_path, godot_version="4.5.2")
    mutate(tmp_path)
    after = compute_import_cache_key(tmp_path, godot_version="4.5.2")
    assert before != after


def test_import_cache_key_ignores_excluded_directories(tmp_path):
    """Files under cache/VCS/tooling directories do not affect the key."""
    _write_project(tmp_path)
    baseline = compute_import_cache_key(tmp_path, godot_version="4.5.2")

    godot_dir = tmp_path / ".godot"
    godot_dir.mkdir()
    (godot_dir / "imported.dat").write_text("x", encoding="utf-8")
    tools_dir = tmp_path / ".gd-tools"
    tools_dir.mkdir(exist_ok=True)
    (tools_dir / "artifacts.json").write_text("{}", encoding="utf-8")
    git_dir = tmp_path / ".git"
    git_dir.mkdir()
    (git_dir / "config").write_text("[core]\n", encoding="utf-8")

    assert compute_import_cache_key(tmp_path, godot_version="4.5.2") == (
        baseline
    )


def test_import_cache_key_ignores_irrelevant_extensions(tmp_path):
    """Files with no bearing on the import step do not affect the key."""
    _write_project(tmp_path)
    baseline = compute_import_cache_key(tmp_path, godot_version="4.5.2")
    (tmp_path / "notes.md").write_text("readme", encoding="utf-8")
    assert compute_import_cache_key(tmp_path, godot_version="4.5.2") == (
        baseline
    )


def test_import_cache_key_tracks_uppercase_extensions(tmp_path):
    """Import inputs with uppercase extensions participate in the key.

    Windows projects routinely carry ``.PNG`` textures or ``.GD`` scripts;
    a case-sensitive suffix check silently dropped them from the hash, so
    editing one never invalidated the import cache (FR-10).
    """
    _write_project(tmp_path)
    texture = tmp_path / "scenes" / "BANNER.PNG"
    texture.write_text("png-bytes", encoding="utf-8")
    script = tmp_path / "src" / "ENEMY.GD"
    script.write_text("class_name Enemy\n", encoding="utf-8")
    baseline = compute_import_cache_key(tmp_path, godot_version="4.5.2")

    texture.write_text("png-bytes-v2", encoding="utf-8")
    assert compute_import_cache_key(tmp_path, godot_version="4.5.2") != baseline

    texture.write_text("png-bytes", encoding="utf-8")
    script.write_text("class_name EnemyTwo\n", encoding="utf-8")
    assert compute_import_cache_key(tmp_path, godot_version="4.5.2") != baseline


def test_import_cache_key_changes_with_godot_version(tmp_path):
    """A different resolved Godot binary invalidates the key."""
    _write_project(tmp_path)
    baseline = compute_import_cache_key(tmp_path, godot_version="4.5.2")
    assert compute_import_cache_key(tmp_path, godot_version="4.6.1") != baseline


def test_import_cache_key_is_stable_when_a_file_disappears(tmp_path):
    """A deleted input hashes deterministically instead of raising."""
    _write_project(tmp_path)
    (tmp_path / "src" / "player.gd").unlink()
    first = compute_import_cache_key(tmp_path, godot_version="4.5.2")
    second = compute_import_cache_key(tmp_path, godot_version="4.5.2")
    assert first == second


def test_check_reports_miss_with_reason_on_missing_cache(tmp_path):
    """A fresh project is a miss explaining there is no cached entry."""
    _write_project(tmp_path)
    key = compute_import_cache_key(tmp_path, godot_version="4.5.2")
    status = check_import_cache(_default_cache_dir(tmp_path), key)
    assert status.hit is False
    assert status.reason


def test_store_then_check_roundtrips_to_hit(tmp_path):
    """A stored import freshness reads back as a hit for the same key."""
    _write_project(tmp_path)
    cache_dir = _default_cache_dir(tmp_path)
    key = compute_import_cache_key(tmp_path, godot_version="4.5.2")
    assert store_import_freshness(cache_dir, key) is True
    status = check_import_cache(cache_dir, key)
    assert status.hit is True


def test_check_reports_miss_when_godot_directory_is_missing(tmp_path):
    """A matching entry cannot certify freshness without ``.godot/``.

    Deleting the imported-output directory (or checking out a fresh clone
    that shares the cache) must miss even when the stored key matches,
    because the import products themselves are gone (FR-10). Callers that
    pass no project root keep the legacy entry-only behavior.
    """
    _write_project(tmp_path)
    cache_dir = _default_cache_dir(tmp_path)
    key = compute_import_cache_key(tmp_path, godot_version="4.5.2")
    assert store_import_freshness(cache_dir, key) is True

    assert check_import_cache(cache_dir, key, project_root=tmp_path).hit is (
        False
    )

    (tmp_path / ".godot").mkdir()
    assert check_import_cache(cache_dir, key, project_root=tmp_path).hit is True

    shutil.rmtree(tmp_path / ".godot")
    assert check_import_cache(cache_dir, key, project_root=tmp_path).hit is (
        False
    )
    # Legacy entry-only callers are unaffected by the optional root.
    assert check_import_cache(cache_dir, key).hit is True


def test_check_reports_miss_after_project_change(tmp_path):
    """A project change after a stored import yields a miss with a reason."""
    _write_project(tmp_path)
    cache_dir = _default_cache_dir(tmp_path)
    key = compute_import_cache_key(tmp_path, godot_version="4.5.2")
    assert store_import_freshness(cache_dir, key) is True
    (tmp_path / "src" / "player.gd").write_text(
        "class_name Player\n", encoding="utf-8"
    )
    new_key = compute_import_cache_key(tmp_path, godot_version="4.5.2")
    status = check_import_cache(cache_dir, new_key)
    assert status.hit is False


def test_check_fails_open_on_corrupt_cache_file(tmp_path):
    """A corrupt cache file is a miss, never an error."""
    cache_dir = tmp_path / "import-cache"
    cache_dir.mkdir(parents=True)
    (cache_dir / "state.json").write_text("not json", encoding="utf-8")
    status = check_import_cache(cache_dir, "ab" * 32)
    assert status.hit is False


def test_check_rejects_wrong_schema_version(tmp_path):
    """A cache payload from an older schema version is treated as a miss."""
    cache_dir = tmp_path / "import-cache"
    cache_dir.mkdir(parents=True)
    payload = {
        "schema_version": IMPORT_CACHE_SCHEMA_VERSION - 1,
        "cache_key": "ab" * 32,
    }
    (cache_dir / "state.json").write_text(json.dumps(payload), encoding="utf-8")
    status = check_import_cache(cache_dir, "ab" * 32)
    assert status.hit is False


def test_check_rejects_key_mismatch(tmp_path):
    """Freshness stored under a different key is never served as a hit."""
    cache_dir = tmp_path / "import-cache"
    key = "ab" * 32
    assert store_import_freshness(cache_dir, key) is True
    status = check_import_cache(cache_dir, "cd" * 32)
    assert status.hit is False


def test_store_fails_open_on_unwritable_cache(tmp_path):
    """An unwritable cache location returns False instead of raising."""
    cache_dir = tmp_path / "import-cache"
    key = "ab" * 32
    with patch(
        "gd_tools.native_test.import_cache.write_json_atomic",
        side_effect=OSError("disk full"),
    ):
        assert store_import_freshness(cache_dir, key) is False


def test_store_leaves_no_temporary_files(tmp_path):
    """Cache writes are atomic: only the final payload file remains."""
    cache_dir = tmp_path / "import-cache"
    key = "ab" * 32
    assert store_import_freshness(cache_dir, key) is True
    assert [p.name for p in cache_dir.iterdir()] == ["state.json"]


def test_stat_hit_skips_file_reads_and_hashing(tmp_path):
    """A second key computation reuses the fast-stat digest without hashing."""
    _write_project(tmp_path)
    cache_dir = _default_cache_dir(tmp_path)
    baseline = compute_import_cache_key(tmp_path, godot_version="4.5.2")
    index = json.loads(
        (cache_dir / "stat-index.json").read_text(encoding="utf-8")
    )
    assert index["schema_version"] == STAT_INDEX_SCHEMA_VERSION
    assert "src/player.gd" in index["files"]
    assert "project.godot" in index["files"]

    with patch.object(
        import_cache, "_digest_file", side_effect=AssertionError("hashed")
    ) as digest:
        warm = compute_import_cache_key(tmp_path, godot_version="4.5.2")
    digest.assert_not_called()
    assert warm == baseline


def test_mtime_only_change_refreshes_index_without_changing_key(tmp_path):
    """A touched file is re-hashed, yields the same digest, and refreshes."""
    _write_project(tmp_path)
    cache_dir = _default_cache_dir(tmp_path)
    script = tmp_path / "src" / "player.gd"
    baseline = compute_import_cache_key(tmp_path, godot_version="4.5.2")
    old = script.stat()
    os.utime(script, ns=(old.st_atime_ns, old.st_mtime_ns + 5_000_000_000))

    with patch.object(
        import_cache, "_digest_file", wraps=import_cache._digest_file
    ) as digest:
        after = compute_import_cache_key(tmp_path, godot_version="4.5.2")

    assert after == baseline
    assert digest.call_count == 1
    entry = json.loads(
        (cache_dir / "stat-index.json").read_text(encoding="utf-8")
    )["files"]["src/player.gd"]
    assert entry["mtime_ns"] == script.stat().st_mtime_ns


def test_size_change_with_same_mtime_invalidates_key(tmp_path):
    """A size change is detected even when the mtime is restored."""
    _write_project(tmp_path)
    scene = tmp_path / "scenes" / "arena.tscn"
    baseline = compute_import_cache_key(tmp_path, godot_version="4.5.2")
    old = scene.stat()
    scene.write_text("[node]\n# changed\n", encoding="utf-8")
    os.utime(scene, ns=(old.st_atime_ns, old.st_mtime_ns))

    assert compute_import_cache_key(tmp_path, godot_version="4.5.2") != baseline


@pytest.mark.parametrize(
    "index_content",
    [
        "not json",
        json.dumps(
            {"schema_version": STAT_INDEX_SCHEMA_VERSION - 1, "files": {}}
        ),
        json.dumps({"schema_version": STAT_INDEX_SCHEMA_VERSION, "files": {}}),
    ],
    ids=["corrupt-json", "wrong-schema", "missing-entries"],
)
def test_invalid_stat_index_falls_back_to_full_hash(tmp_path, index_content):
    """Corrupt, stale, or incomplete index state re-hashes and rebuilds."""
    _write_project(tmp_path)
    cache_dir = _default_cache_dir(tmp_path)
    expected = compute_import_cache_key(tmp_path, godot_version="4.5.2")
    (cache_dir / "stat-index.json").write_text(index_content, encoding="utf-8")
    expected_calls = 1 + len(list(import_cache._iter_import_inputs(tmp_path)))

    with patch.object(
        import_cache, "_digest_file", wraps=import_cache._digest_file
    ) as digest:
        rebuilt = compute_import_cache_key(tmp_path, godot_version="4.5.2")

    assert rebuilt == expected
    assert digest.call_count == expected_calls
    index = json.loads(
        (cache_dir / "stat-index.json").read_text(encoding="utf-8")
    )
    assert index["schema_version"] == STAT_INDEX_SCHEMA_VERSION
    assert "src/player.gd" in index["files"]


def test_missing_stat_index_hashes_all_files_and_creates_index(tmp_path):
    """A missing index falls back to full hashing and is then persisted."""
    _write_project(tmp_path)
    cache_dir = tmp_path / "other-cache"
    expected_calls = 1 + len(list(import_cache._iter_import_inputs(tmp_path)))

    with patch.object(
        import_cache, "_digest_file", wraps=import_cache._digest_file
    ) as digest:
        key = compute_import_cache_key(
            tmp_path, godot_version="4.5.2", cache_dir=cache_dir
        )

    assert digest.call_count == expected_calls
    assert (cache_dir / "stat-index.json").exists()
    assert isinstance(key, str) and len(key) == 64


def test_unwritable_stat_index_fails_open(tmp_path):
    """An index write failure still returns the computed key."""
    _write_project(tmp_path)
    cache_dir = tmp_path / "other-cache"
    with patch.object(
        import_cache, "write_json_atomic", side_effect=OSError("disk full")
    ):
        key = compute_import_cache_key(
            tmp_path, godot_version="4.5.2", cache_dir=cache_dir
        )
    fresh = compute_import_cache_key(
        tmp_path, godot_version="4.5.2", cache_dir=tmp_path / "fresh-cache"
    )
    assert key == fresh
    assert not (cache_dir / "stat-index.json").exists()


def test_failed_index_refresh_preserves_previous_index_atomically(tmp_path):
    """A failed refresh leaves the previous valid index and no temp files."""
    _write_project(tmp_path)
    cache_dir = _default_cache_dir(tmp_path)
    baseline = compute_import_cache_key(tmp_path, godot_version="4.5.2")
    (tmp_path / "scenes" / "arena.tscn").write_text(
        "[node]\n# changed\n", encoding="utf-8"
    )
    with patch.object(
        import_cache, "write_json_atomic", side_effect=OSError("disk full")
    ):
        changed = compute_import_cache_key(tmp_path, godot_version="4.5.2")
    assert changed != baseline
    index = json.loads(
        (cache_dir / "stat-index.json").read_text(encoding="utf-8")
    )
    assert "src/player.gd" in index["files"]
    assert [p.name for p in cache_dir.iterdir()] == ["stat-index.json"]

    assert compute_import_cache_key(tmp_path, godot_version="4.5.2") == changed


def test_stat_index_writes_leave_no_temporary_files(tmp_path):
    """Atomic stat-index writes leave only the final file behind."""
    _write_project(tmp_path)
    cache_dir = _default_cache_dir(tmp_path)
    compute_import_cache_key(tmp_path, godot_version="4.5.2")
    assert [p.name for p in cache_dir.iterdir()] == ["stat-index.json"]

    (cache_dir / "stat-index.json").write_text("corrupt", encoding="utf-8")
    compute_import_cache_key(tmp_path, godot_version="4.5.2")
    assert [p.name for p in cache_dir.iterdir()] == ["stat-index.json"]


def test_concurrent_stat_index_updates_stay_consistent(tmp_path):
    """Concurrent key computations leave a valid, complete index."""
    _write_project(tmp_path)
    cache_dir = _default_cache_dir(tmp_path)
    baseline = compute_import_cache_key(tmp_path, godot_version="4.5.2")

    def compute_key(_index):
        return compute_import_cache_key(tmp_path, godot_version="4.5.2")

    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(compute_key, range(8)))

    assert set(results) == {baseline}
    index = json.loads(
        (cache_dir / "stat-index.json").read_text(encoding="utf-8")
    )
    assert index["schema_version"] == STAT_INDEX_SCHEMA_VERSION
    assert "src/player.gd" in index["files"]
    leftovers = [
        path.name for path in cache_dir.iterdir() if path.suffix == ".tmp"
    ]
    assert leftovers == []


_DECLARATION_EDIT_PAIRS = [
    (
        "class_name Player\nextends Node\n",
        "class_name Enemy\nextends Node\n",
    ),
    (
        "class_name Player\nextends Node\n",
        "class_name Player\nextends Node2D\n",
    ),
    (
        '@icon("res://icon_a.svg")\nclass_name Player\n',
        '@icon("res://icons/icon_b_long.svg")\nclass_name Player\n',
    ),
    ("@tool\nclass_name Player\n", "class_name Player\n"),
    ("tool\nclass_name Player\n", "class_name Player\n"),
    (
        "class_name Player extends Node\n",
        "class_name Player extends Node2D\n",
    ),
]


@pytest.mark.parametrize(
    ("before", "after"),
    _DECLARATION_EDIT_PAIRS,
    ids=[
        "class-name",
        "extends",
        "icon",
        "at-tool",
        "legacy-tool",
        "combined-class-name-extends",
    ],
)
def test_gd_declaration_changes_invalidate_key(tmp_path, before, after):
    """Class-cache-affecting declaration edits change the cache key."""
    _write_project(tmp_path)
    script = tmp_path / "src" / "player.gd"
    script.write_text(before + "func test():\n\tpass\n", encoding="utf-8")
    baseline = compute_import_cache_key(tmp_path, godot_version="4.5.2")
    script.write_text(after + "func test():\n\tpass\n", encoding="utf-8")
    assert compute_import_cache_key(tmp_path, godot_version="4.5.2") != baseline


def test_body_and_comment_edits_do_not_invalidate_gd_key(tmp_path):
    """Body and comment edits keep the key stable for unchanged headers."""
    _write_project(tmp_path)
    script = tmp_path / "src" / "player.gd"
    header = (
        "@tool\n"
        '@icon("res://icon.svg")\n'
        "class_name Player\n"
        "extends Node\n"
    )
    script.write_text(
        header + 'func _ready() -> void:\n\tprint("v1")\n',
        encoding="utf-8",
    )
    baseline = compute_import_cache_key(tmp_path, godot_version="4.5.2")
    script.write_text(
        header
        + "# body and comment edit\n"
        + 'func _ready() -> void:\n\tprint("v2")\n\t# extra comment\n',
        encoding="utf-8",
    )
    assert compute_import_cache_key(tmp_path, godot_version="4.5.2") == baseline


def test_gd_strings_and_comments_do_not_change_declaration_projection(tmp_path):
    """Keywords inside comments or strings are not declarations."""
    _write_project(tmp_path)
    script = tmp_path / "src" / "player.gd"
    source = (
        "class_name Player\n"
        "extends Node\n"
        'const TEXT = """\nclass_name Fake\nextends Fake\n"""\n'
        "# class_name CommentedOut\n"
        "func test():\n\tpass\n"
    )
    script.write_text(source, encoding="utf-8")
    baseline = compute_import_cache_key(tmp_path, godot_version="4.5.2")
    edited = (
        source.replace("class_name Fake", "class_name StillFake")
        .replace("# class_name CommentedOut", "# class_name CommentedAgain")
        .replace("\tpass", "\tvar value := 1")
        + "# trailing comment\n"
    )
    script.write_text(edited, encoding="utf-8")
    assert compute_import_cache_key(tmp_path, godot_version="4.5.2") == baseline

    script.write_text(
        source.replace("class_name Player", "class_name PlayerTwo"),
        encoding="utf-8",
    )
    assert compute_import_cache_key(tmp_path, godot_version="4.5.2") != baseline


_MALFORMED_SOURCES = [
    'class_name Player\nvar text = "unterminated\n',
    "class_name Player\nfunc broken(\n",
    "class_name Player\nfunc broken())\n",
    "class_name\nfunc test():\n\tpass\n",
    "@icon\nclass_name Player\n",
]


@pytest.mark.parametrize(
    "source",
    _MALFORMED_SOURCES,
    ids=[
        "unterminated-string",
        "unclosed-paren",
        "unbalanced-close",
        "missing-class-name",
        "icon-without-args",
    ],
)
def test_malformed_gd_falls_back_to_full_hash(tmp_path, source):
    """Malformed scripts hash in full so any edit invalidates the key."""
    _write_project(tmp_path)
    script = tmp_path / "src" / "player.gd"
    script.write_text(source, encoding="utf-8")
    assert import_cache._gd_declaration_projection(source) is None
    baseline = compute_import_cache_key(tmp_path, godot_version="4.5.2")
    script.write_text(source + "# trailing comment\n", encoding="utf-8")
    assert compute_import_cache_key(tmp_path, godot_version="4.5.2") != baseline


def test_tres_and_binary_asset_changes_invalidate_key(tmp_path):
    """Resource and binary asset changes still invalidate the key."""
    _write_project(tmp_path)
    resource = tmp_path / "src" / "stats.tres"
    resource.write_text("[resource]\nvalue = 1\n", encoding="utf-8")
    asset = tmp_path / "scenes" / "sprite.png"
    asset.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00")
    baseline = compute_import_cache_key(tmp_path, godot_version="4.5.2")

    resource.write_text("[resource]\nvalue = 2\n", encoding="utf-8")
    after_resource = compute_import_cache_key(tmp_path, godot_version="4.5.2")
    assert after_resource != baseline

    resource.write_text("[resource]\nvalue = 1\n", encoding="utf-8")
    asset.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x01extra")
    assert compute_import_cache_key(tmp_path, godot_version="4.5.2") != baseline
