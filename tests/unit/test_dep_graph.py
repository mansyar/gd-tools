"""Unit tests for the static GDScript/scene dependency graph."""

from pathlib import Path

import pytest

from gd_tools.native_test.protocol import NativeSuite
from gd_tools.watch.dep_graph import (
    build_dependency_graph,
    normalize_res_path,
)

pytestmark = pytest.mark.unit


def _write_files(root: Path, files: dict[str, str]) -> None:
    """Write a mapping of project-relative paths to file contents."""
    for relative, content in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def _suite(relative: str) -> NativeSuite:
    """Build a minimal selected native suite for a ``res://`` path."""
    return NativeSuite(name=Path(relative).stem, path=relative)


def test_gd_to_gd_to_test_multi_hop(tmp_path):
    """A changed leaf helper impacts its script and that script's suite."""
    _write_files(
        tmp_path,
        {
            "src/helper.gd": "class_name Helper\n",
            "src/enemy.gd": "class_name Enemy\nextends Helper\n",
            "tests/test_enemy.gd": 'preload("res://src/enemy.gd")\n',
        },
    )

    impacted = build_dependency_graph(tmp_path).impacted_nodes(
        ["src/helper.gd"]
    )

    assert "res://src/enemy.gd" in impacted
    assert "res://tests/test_enemy.gd" in impacted


def test_gd_to_scene_to_test(tmp_path):
    """A script referenced by a scene impacts the suite using that scene."""
    _write_files(
        tmp_path,
        {
            "src/enemy.gd": "class_name Enemy\n",
            "scenes/enemy.tscn": (
                "[gd_scene load_steps=2 format=3]\n\n"
                '[ext_resource type="Script" '
                'path="res://src/enemy.gd" id="1_ab"]\n'
            ),
            "tests/test_enemy.gd": 'preload("res://scenes/enemy.tscn")\n',
        },
    )

    impacted = build_dependency_graph(tmp_path).impacted_nodes(["src/enemy.gd"])

    assert "res://scenes/enemy.tscn" in impacted
    assert "res://tests/test_enemy.gd" in impacted


def test_tres_to_scene_to_test(tmp_path):
    """A changed resource impacts the scene and suite that reference it."""
    _write_files(
        tmp_path,
        {
            "data/stats.tres": '[gd_resource type="Resource" format=3]\n',
            "scenes/enemy.tscn": (
                '[ext_resource type="Resource" '
                'path="res://data/stats.tres" id="1_xy"]\n'
            ),
            "tests/test_enemy.gd": 'preload("res://scenes/enemy.tscn")\n',
        },
    )

    impacted = build_dependency_graph(tmp_path).impacted_nodes(
        ["data/stats.tres"]
    )

    assert "res://scenes/enemy.tscn" in impacted
    assert "res://tests/test_enemy.gd" in impacted


def test_class_name_references_create_edges(tmp_path):
    """Extends/annotations/instantiation resolve through class_name."""
    _write_files(
        tmp_path,
        {
            "src/enemy.gd": "class_name Enemy\nextends Node\n",
            "src/player.gd": (
                "extends Enemy\nvar e: Enemy\nfunc f() -> Enemy:\n"
                "    return Enemy.new()\n"
            ),
            "tests/test_player.gd": 'preload("res://src/player.gd")\n',
        },
    )

    graph = build_dependency_graph(tmp_path)

    assert "res://src/enemy.gd" in graph.forward_dependencies(
        "res://src/player.gd"
    )
    impacted = graph.impacted_nodes(["src/enemy.gd"])
    assert "res://src/player.gd" in impacted
    assert "res://tests/test_player.gd" in impacted


def test_autoload_reference_from_project_godot(tmp_path):
    """A script using an autoload depends on the autoload's target script."""
    _write_files(
        tmp_path,
        {
            "project.godot": '[autoload]\n\nGlobal="*res://src/global.gd"\n',
            "src/global.gd": "extends Node\n",
            "tests/test_global.gd": "func test_it():\n    Global.reset()\n",
        },
    )

    graph = build_dependency_graph(tmp_path)

    assert graph.autoloads == {"Global": "res://src/global.gd"}
    impacted = graph.impacted_nodes(["src/global.gd"])
    assert "res://tests/test_global.gd" in impacted


def test_circular_references_terminate(tmp_path):
    """Cycles in scripts and scenes terminate under both traversals."""
    _write_files(
        tmp_path,
        {
            "src/a.gd": 'preload("res://src/b.gd")\n',
            "src/b.gd": 'preload("res://src/a.gd")\n',
            "scenes/a.tscn": (
                '[ext_resource path="res://scenes/b.tscn" id="1_x"]\n'
            ),
            "scenes/b.tscn": (
                '[ext_resource path="res://scenes/a.tscn" id="1_y"]\n'
            ),
        },
    )

    graph = build_dependency_graph(tmp_path)

    assert "res://src/b.gd" in graph.forward_dependencies("res://src/a.gd")
    assert "res://src/a.gd" in graph.reverse_dependents("res://src/b.gd")
    assert "res://src/b.gd" in graph.impacted_nodes(["src/a.gd"])


def test_malformed_files_are_tolerated(tmp_path):
    """Truncated/invalid files never crash a scan of neighbouring files."""
    _write_files(
        tmp_path,
        {
            "src/bad.gd": (
                'preload("res://src/ok.gd"\nextends "unterminated\n'
                "var x: = ???\n"
            ),
            "src/ok.gd": 'preload("res://src/leaf.gd")\n',
            "src/leaf.gd": "class_name Leaf\n",
            "scenes/bad.tscn": '[ext_resource path="res://src/leaf.gd"\n',
            "data/bad.tres": 'path="res://src/leaf.gd\n',
        },
    )

    graph = build_dependency_graph(tmp_path)

    assert "res://src/leaf.gd" in graph.forward_dependencies("res://src/ok.gd")
    assert "res://src/bad.gd" in graph.nodes


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("res://src/enemy.gd", "res://src/enemy.gd"),
        ("res://./src/enemy.gd", "res://src/enemy.gd"),
        ("./src/enemy.gd", "res://src/enemy.gd"),
        ("src\\enemy.gd", "res://src/enemy.gd"),
        ("res://src\\sub/../enemy.gd", "res://src/enemy.gd"),
        ("res://a//b/./c.gd", "res://a/b/c.gd"),
    ],
)
def test_normalize_res_path(raw, expected):
    """Res ids, relative paths, ``./`` and backslashes normalize alike."""
    assert normalize_res_path(raw) == expected


def test_normalize_absolute_path_uses_project_root(tmp_path):
    """Absolute paths map to res ids relative to the supplied root."""
    target = tmp_path / "src" / "enemy.gd"
    target.parent.mkdir(parents=True)

    assert normalize_res_path(str(target), tmp_path) == "res://src/enemy.gd"
    assert (
        normalize_res_path(target.as_posix(), tmp_path) == "res://src/enemy.gd"
    )


def test_impacted_nodes_handles_deleted_and_res_paths(tmp_path):
    """Path-only normalization keeps deleted files and res ids usable."""
    graph = build_dependency_graph(tmp_path)

    impacted = graph.impacted_nodes(
        ["src/deleted.gd", "res://scenes/gone.tscn"]
    )

    assert "res://src/deleted.gd" in impacted
    assert "res://scenes/gone.tscn" in impacted


def test_preload_load_quotes_and_extends_forms(tmp_path):
    """Both quote styles, whitespace, and extends forms are parsed."""
    _write_files(
        tmp_path,
        {
            "src/base.gd": "class_name Base\n",
            "src/a.gd": "extends Base\n",
            "src/b.gd": "extends 'res://src/base.gd'\n",
            "src/c.gd": (
                "var b = preload('res://src/base.gd')\n"
                'var d = load( "res://src/base.gd" )\n'
            ),
            "src/d.gd": 'preload("../src/base.gd")\n',
        },
    )

    graph = build_dependency_graph(tmp_path)

    for name in ("a", "b", "c", "d"):
        assert "res://src/base.gd" in graph.forward_dependencies(
            f"res://src/{name}.gd"
        )


def test_excluded_directories_are_skipped(tmp_path):
    """Engine/tool/git directories never contribute graph nodes."""
    _write_files(
        tmp_path,
        {
            "src/enemy.gd": "class_name Enemy\n",
            ".godot/imported/generated.gd": "class_name Generated\n",
            ".gd-tools/artifacts/x.gd": "class_name Tool\n",
            ".git/hooks/hook.gd": "class_name Hook\n",
        },
    )

    nodes = build_dependency_graph(tmp_path).nodes

    assert "res://src/enemy.gd" in nodes
    assert "res://.godot/imported/generated.gd" not in nodes
    assert "res://.gd-tools/artifacts/x.gd" not in nodes
    assert "res://.git/hooks/hook.gd" not in nodes


def test_affected_suites_filters_by_impacted_nodes(tmp_path):
    """The suite selection helper returns impacted suites in order."""
    _write_files(
        tmp_path,
        {
            "src/helper.gd": "class_name Helper\n",
            "src/enemy.gd": "extends Helper\n",
            "tests/test_enemy.gd": 'preload("res://src/enemy.gd")\n',
            "tests/test_other.gd": 'preload("res://src/helper.gd")\n',
            "tests/test_unrelated.gd": "extends Node\n",
        },
    )
    graph = build_dependency_graph(tmp_path)
    suites = [
        _suite("res://tests/test_enemy.gd"),
        _suite("res://tests/test_other.gd"),
        _suite("res://tests/test_unrelated.gd"),
    ]

    affected = graph.affected_suites(["src/helper.gd"], suites)

    assert [suite.path for suite in affected] == [
        "res://tests/test_enemy.gd",
        "res://tests/test_other.gd",
    ]


def test_build_uses_the_shared_watch_scope(monkeypatch, tmp_path):
    """Graph enumeration delegates to the shared watched-file resolver."""
    _write_files(tmp_path, {"src/enemy.gd": "class_name Enemy\n"})
    seen: list[Path] = []

    def fake_resolve(root: Path) -> list[str]:
        seen.append(root)
        return ["src/enemy.gd"]

    monkeypatch.setattr(
        "gd_tools.watch.dep_graph.resolve_watched_files", fake_resolve
    )

    graph = build_dependency_graph(tmp_path)

    assert seen == [tmp_path]
    assert "res://src/enemy.gd" in graph.nodes


def test_refresh_updates_changed_and_deleted_files(tmp_path):
    """Incremental refresh reparses edits and drops removed files."""
    _write_files(
        tmp_path,
        {
            "src/a.gd": 'preload("res://src/b.gd")\n',
            "src/b.gd": "class_name B\n",
        },
    )
    graph = build_dependency_graph(tmp_path)
    assert "res://src/b.gd" in graph.forward_dependencies("res://src/a.gd")

    (tmp_path / "src" / "b.gd").write_text(
        "class_name B\nfunc changed():\n    pass\n", encoding="utf-8"
    )
    graph.refresh(["src/b.gd"])
    assert "res://src/b.gd" in graph.nodes

    (tmp_path / "src" / "a.gd").unlink()
    graph.refresh(["src/a.gd"])
    assert "res://src/a.gd" not in graph.nodes
