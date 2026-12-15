"""Unit tests for watch-mode watched-scope resolution and event classification."""

import pytest

from gd_tools.watch.scope import (
    WatchAction,
    classify_event,
    is_watched_path,
    resolve_watched_files,
)

pytestmark = pytest.mark.unit


def _write(root, relative: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("extends Node\n", encoding="utf-8")


def test_resolves_gd_files_under_project_root(tmp_path):
    """Every .gd file under the project root is part of the watch scope."""
    _write(tmp_path, "src/enemy.gd")
    _write(tmp_path, "tests/test_enemy.gd")
    _write(tmp_path, "scripts/util/deep.gd")

    files = resolve_watched_files(tmp_path)

    names = sorted(f.replace("\\", "/") for f in files)
    assert names == [
        "scripts/util/deep.gd",
        "src/enemy.gd",
        "tests/test_enemy.gd",
    ]


def test_standard_directories_are_excluded(tmp_path):
    """Engine cache, tool state, and git internals are never watched."""
    _write(tmp_path, "src/keep.gd")
    _write(tmp_path, ".godot/imported/cached.gd")
    _write(tmp_path, ".gd-tools/artifacts/run-1/cover.gd")
    _write(tmp_path, ".git/hooks/hook.gd")

    files = resolve_watched_files(tmp_path)

    assert [f.replace("\\", "/") for f in files] == ["src/keep.gd"]


def test_gd_tools_addons_are_excluded_but_user_addons_watched(tmp_path):
    """Only the deployed gd-tools addons are excluded from the watch scope."""
    _write(tmp_path, "src/keep.gd")
    _write(tmp_path, "addons/gd-tools-coverage/coverage.gd")
    _write(tmp_path, "addons/gd-tools-test/gd_tools_test.gd")
    _write(tmp_path, "addons/my_addon/custom.gd")

    files = resolve_watched_files(tmp_path)

    names = sorted(f.replace("\\", "/") for f in files)
    assert names == ["addons/my_addon/custom.gd", "src/keep.gd"]


def test_newly_created_files_are_picked_up(tmp_path):
    """Re-resolving the scope sees files created after the first scan."""
    _write(tmp_path, "src/first.gd")
    assert len(resolve_watched_files(tmp_path)) == 1

    _write(tmp_path, "src/second.gd")

    files = resolve_watched_files(tmp_path)
    assert len(files) == 2


def test_is_watched_path_accepts_godot_files_and_config():
    """Scripts, scenes, resources, and project config are watched."""
    assert is_watched_path("src/enemy.gd") is True
    assert is_watched_path("scenes/enemy.tscn") is True
    assert is_watched_path("data/stats.tres") is True
    assert is_watched_path("project.godot") is True


def test_is_watched_path_ignores_non_runtime_files():
    """Docs, images, and other non-Godot files stay out of scope."""
    assert is_watched_path("README.md") is False
    assert is_watched_path("docs/guide.txt") is False
    assert is_watched_path("art/icon.png") is False
    assert is_watched_path("gd-tools.toml") is False


def test_is_watched_path_rejects_nested_project_config():
    """Only the root project.godot is watched; nested copies are ignored."""
    assert is_watched_path("project.godot") is True
    assert is_watched_path("sub/project.godot") is False
    assert is_watched_path("addons/my_addon/project.godot") is False


def test_resolves_scenes_resources_and_project_config(tmp_path):
    """Watch scope includes .tscn/.tres and the root project.godot only."""
    _write(tmp_path, "src/enemy.gd")
    (tmp_path / "scenes").mkdir()
    (tmp_path / "scenes" / "enemy.tscn").write_text("[gd_scene]\n")
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "stats.tres").write_text("[gd_resource]\n")
    (tmp_path / "project.godot").write_text("[application]\n")
    (tmp_path / "README.md").write_text("docs\n")

    files = resolve_watched_files(tmp_path)

    assert sorted(files) == [
        "data/stats.tres",
        "project.godot",
        "scenes/enemy.tscn",
        "src/enemy.gd",
    ]


@pytest.mark.parametrize(
    ("event_type", "expected"),
    [
        ("modified", WatchAction.RUN),
        ("created", WatchAction.RUN),
        ("deleted", WatchAction.IGNORE),
        ("moved", WatchAction.RUN),
        ("unknown-event", WatchAction.IGNORE),
    ],
)
def test_events_are_classified_into_actions(event_type, expected):
    """Modified and created events trigger runs; the rest are ignored."""
    assert classify_event(event_type) is expected
