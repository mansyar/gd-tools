"""Unit tests for the shared file discovery module.

Covers .gd file discovery, recursive directory walking,
exclude pattern filtering, and case-insensitive extension
matching.
"""

from pathlib import Path

from gd_tools.file_discovery import discover_gd_files

import pytest

pytestmark = pytest.mark.unit

# --- File discovery ---


def test_discover_gd_files_recursive(tmp_path):
    """Test that .gd files are collected from nested directories."""
    (tmp_path / "player.gd").write_text("extends Node\n")
    (tmp_path / "subdir").mkdir()
    (tmp_path / "subdir" / "enemy.gd").write_text("extends Node\n")
    (tmp_path / "subdir" / "nested").mkdir()
    (tmp_path / "subdir" / "nested" / "boss.gd").write_text("extends Node\n")

    result = discover_gd_files(str(tmp_path), excludes=[])
    assert len(result) == 3
    files = [Path(f).name for f in result]
    assert "player.gd" in files
    assert "enemy.gd" in files
    assert "boss.gd" in files


def test_discover_gd_files_case_insensitive(tmp_path):
    """Test that .GD and .Gd extensions are also collected."""
    (tmp_path / "lower.gd").write_text("extends Node\n")
    (tmp_path / "upper.GD").write_text("extends Node\n")
    (tmp_path / "mixed.Gd").write_text("extends Node\n")

    result = discover_gd_files(str(tmp_path), excludes=[])
    assert len(result) == 3
    files = [Path(f).name for f in result]
    assert "lower.gd" in files
    assert "upper.GD" in files
    assert "mixed.Gd" in files


def test_discover_gd_files_excludes(tmp_path):
    """Test that excluded directories are skipped by name."""
    (tmp_path / "player.gd").write_text("extends Node\n")
    (tmp_path / "addons").mkdir()
    (tmp_path / "addons" / "plugin.gd").write_text("extends Node\n")
    (tmp_path / ".godot").mkdir()
    (tmp_path / ".godot" / "imported.gd").write_text("extends Node\n")

    result = discover_gd_files(str(tmp_path), excludes=["addons", ".godot"])
    assert len(result) == 1
    assert Path(result[0]).name == "player.gd"


def test_discover_gd_files_excludes_nested(tmp_path):
    """Test that excluded directories are skipped at any nesting level."""
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.gd").write_text("extends Node\n")
    (tmp_path / "src" / "addons").mkdir()
    (tmp_path / "src" / "addons" / "plugin.gd").write_text("extends Node\n")

    result = discover_gd_files(str(tmp_path), excludes=["addons"])
    assert len(result) == 1
    assert Path(result[0]).name == "main.gd"


def test_discover_gd_files_no_files(tmp_path):
    """Test that a directory with no .gd files returns an empty list."""
    (tmp_path / "readme.txt").write_text("hello\n")
    (tmp_path / "config.json").write_text("{}\n")

    result = discover_gd_files(str(tmp_path), excludes=[])
    assert result == []


def test_discover_gd_files_default_excludes(tmp_path):
    """Test that DEFAULT_EXCLUDES are used when excludes is None."""
    (tmp_path / "player.gd").write_text("extends Node\n")
    (tmp_path / "addons").mkdir()
    (tmp_path / "addons" / "plugin.gd").write_text("extends Node\n")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "hook.gd").write_text("extends Node\n")

    result = discover_gd_files(str(tmp_path))
    assert len(result) == 1
    assert Path(result[0]).name == "player.gd"


def test_discover_gd_files_bare_exclude_multiple_depths(tmp_path):
    """Test that bare-name excludes match at any depth (backward compat)."""
    (tmp_path / "autoload").mkdir()
    (tmp_path / "autoload" / "a.gd").write_text("extends Node\n")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "autoload").mkdir()
    (tmp_path / "scripts" / "autoload" / "b.gd").write_text("extends Node\n")
    (tmp_path / "scripts" / "main.gd").write_text("extends Node\n")

    result = discover_gd_files(str(tmp_path), excludes=["autoload"])
    files = {Path(f).name for f in result}
    assert files == {"main.gd"}


def test_discover_gd_files_exclude_by_path_prefix(tmp_path):
    """Test that exclude entries with `/` match as path prefix relative to root."""
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "main.gd").write_text("extends Node\n")
    (tmp_path / "scripts" / "autoload").mkdir()
    (tmp_path / "scripts" / "autoload" / "autoload.gd").write_text(
        "extends Node\n"
    )
    (tmp_path / "other").mkdir()
    (tmp_path / "other" / "autoload").mkdir()
    (tmp_path / "other" / "autoload" / "plugin.gd").write_text("extends Node\n")

    result = discover_gd_files(str(tmp_path), excludes=["scripts/autoload"])
    files = {Path(f).name for f in result}
    assert "main.gd" in files
    assert "plugin.gd" in files  # other/autoload NOT excluded by path prefix
    assert "autoload.gd" not in files  # scripts/autoload IS excluded


def test_discover_single_gd_file_non_excluded(tmp_path):
    """A single non-excluded .gd file is returned as-is."""
    file = tmp_path / "player.gd"
    file.write_text("extends Node\n")

    result = discover_gd_files(str(file), excludes=[])

    assert result == [str(file)]


def test_discover_single_gd_file_uppercase_extension(tmp_path):
    """A single .GD file (uppercase extension) is discovered."""
    file = tmp_path / "player.GD"
    file.write_text("extends Node\n")

    result = discover_gd_files(str(file), excludes=[])

    assert result == [str(file)]


def test_discover_single_gd_file_bare_dir_excluded(tmp_path):
    """A single .gd file under a bare-name excluded directory is skipped."""
    addons = tmp_path / "addons" / "foo"
    addons.mkdir(parents=True)
    file = addons / "bar.gd"
    file.write_text("extends Node\n")

    result = discover_gd_files(str(file), excludes=["addons"])

    assert result == []


def test_discover_single_gd_file_bare_dir_excluded_at_depth(tmp_path):
    """A bare exclude matches a parent directory component at any depth."""
    nested = tmp_path / "src" / "addons" / "plugin.gd"
    nested.parent.mkdir(parents=True)
    nested.write_text("extends Node\n")

    result = discover_gd_files(str(nested), excludes=["addons"])

    assert result == []


def test_discover_single_gd_file_default_excludes(tmp_path):
    """A single .gd file under a default-excluded dir is skipped (None)."""
    addons = tmp_path / "addons"
    addons.mkdir()
    file = addons / "plugin.gd"
    file.write_text("extends Node\n")

    result = discover_gd_files(str(file))

    assert result == []


def test_discover_single_gd_file_path_prefix_excluded_relative(
    tmp_path, monkeypatch
):
    """A relative single file under a path-prefix exclude is skipped."""
    generated = tmp_path / "scripts" / "generated"
    generated.mkdir(parents=True)
    (generated / "gen.gd").write_text("extends Node\n")
    monkeypatch.chdir(tmp_path)

    result = discover_gd_files(
        "scripts/generated/gen.gd", excludes=["scripts/generated"]
    )

    assert result == []


def test_discover_single_gd_file_path_prefix_excluded_absolute(tmp_path):
    """An absolute single file under a path-prefix exclude is skipped."""
    generated = tmp_path / "scripts" / "generated"
    generated.mkdir(parents=True)
    file = generated / "gen.gd"
    file.write_text("extends Node\n")

    result = discover_gd_files(str(file), excludes=["scripts/generated"])

    assert result == []


def test_discover_single_gd_file_path_prefix_backslash_exclude(tmp_path):
    """Backslash path-prefix excludes match single files on any platform."""
    generated = tmp_path / "scripts" / "generated"
    generated.mkdir(parents=True)
    file = generated / "gen.gd"
    file.write_text("extends Node\n")

    result = discover_gd_files(str(file), excludes=["scripts\\generated"])

    assert result == []


def test_discover_single_gd_file_relative_bare_excluded(tmp_path, monkeypatch):
    """A relative single file under a bare excluded dir is skipped."""
    addons = tmp_path / "addons" / "foo"
    addons.mkdir(parents=True)
    (addons / "bar.gd").write_text("extends Node\n")
    monkeypatch.chdir(tmp_path)

    result = discover_gd_files("addons/foo/bar.gd", excludes=["addons"])

    assert result == []


def test_discover_single_gd_file_forward_slash_path(tmp_path):
    """A single file addressed with forward slashes is discovered."""
    subdir = tmp_path / "scripts"
    subdir.mkdir()
    file = subdir / "main.gd"
    file.write_text("extends Node\n")
    slash_path = str(tmp_path).replace("\\", "/") + "/scripts/main.gd"

    result = discover_gd_files(slash_path, excludes=[])

    assert result == [slash_path]


def test_discover_single_non_gd_file_returns_empty(tmp_path):
    """A single non-.gd file returns an empty list."""
    file = tmp_path / "readme.txt"
    file.write_text("hello\n")

    result = discover_gd_files(str(file), excludes=[])

    assert result == []


def test_discover_single_nonexistent_path_returns_empty(tmp_path):
    """A nonexistent .gd path returns an empty list."""
    result = discover_gd_files(str(tmp_path / "missing.gd"), excludes=[])

    assert result == []


def test_discover_single_gd_file_absolute_inside_cwd_prefix_not_matched(
    tmp_path, monkeypatch
):
    """An absolute path inside cwd only excludes when prefix anchors at cwd."""
    nested = tmp_path / "other" / "scripts" / "generated"
    nested.mkdir(parents=True)
    file = nested / "gen.gd"
    file.write_text("extends Node\n")
    monkeypatch.chdir(tmp_path)

    result = discover_gd_files(str(file), excludes=["scripts/generated"])

    assert result == [str(file)]


def test_discover_gd_files_exclude_path_prefix_cross_platform(tmp_path):
    """Test that `/` and `\\` separators normalize equivalently."""
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "autoload").mkdir()
    (tmp_path / "scripts" / "autoload" / "autoload.gd").write_text(
        "extends Node\n"
    )
    (tmp_path / "scripts" / "main.gd").write_text("extends Node\n")

    # Both forward slash and backslash should work
    for sep in ("/", "\\"):
        result = discover_gd_files(
            str(tmp_path), excludes=[f"scripts{sep}autoload"]
        )
        files = {Path(f).name for f in result}
        assert "main.gd" in files
        assert "autoload.gd" not in files
