"""Unit tests for watch-mode file-to-suite convention mapping."""

from pathlib import Path

import pytest

from gd_tools.native_test.protocol import NativeSuite
from gd_tools.watch.mapping import (
    ChangeSelection,
    classify_changed_paths,
    map_changed_file,
    select_for_changes,
    select_suites_for_changes,
)

pytestmark = pytest.mark.unit


def _suite(relative_posix_path: str) -> NativeSuite:
    return NativeSuite(
        name=Path(relative_posix_path).stem, path=relative_posix_path
    )


def test_maps_source_file_to_test_prefix_suite(tmp_path):
    """foo.gd maps to a sibling test_foo.gd suite."""
    suites = [_suite("res://tests/test_enemy.gd")]

    result = map_changed_file(tmp_path / "src" / "enemy.gd", tmp_path, suites)

    assert result == "res://tests/test_enemy.gd"


def test_maps_source_file_to_suffix_suite(tmp_path):
    """foo.gd maps to a sibling foo_test.gd suite."""
    suites = [_suite("res://tests/enemy_test.gd")]

    result = map_changed_file(tmp_path / "src" / "enemy.gd", tmp_path, suites)

    assert result == "res://tests/enemy_test.gd"


def test_prefix_convention_wins_when_both_exist(tmp_path):
    """test_foo.gd takes precedence over foo_test.gd."""
    suites = [
        _suite("res://tests/foo_test.gd"),
        _suite("res://tests/test_foo.gd"),
    ]

    result = map_changed_file(tmp_path / "src" / "foo.gd", tmp_path, suites)

    assert result == "res://tests/test_foo.gd"


def test_changed_suite_file_maps_to_itself(tmp_path):
    """Editing a suite file re-runs that suite."""
    suites = [_suite("res://tests/test_enemy.gd")]

    result = map_changed_file(
        tmp_path / "tests" / "test_enemy.gd", tmp_path, suites
    )

    assert result == "res://tests/test_enemy.gd"


def test_same_directory_match_is_preferred_over_cross_directory(tmp_path):
    """A same-directory suite wins over a cross-directory stem match."""
    suites = [
        _suite("res://tests/test_enemy.gd"),
        _suite("res://src/test_enemy.gd"),
    ]

    result = map_changed_file(tmp_path / "src" / "enemy.gd", tmp_path, suites)

    assert result == "res://src/test_enemy.gd"


def test_no_match_returns_none(tmp_path):
    """A changed file with no convention sibling maps to nothing."""
    suites = [_suite("res://tests/test_enemy.gd")]

    result = map_changed_file(tmp_path / "src" / "player.gd", tmp_path, suites)

    assert result is None


def test_mapping_respects_active_suite_filter(tmp_path):
    """A sibling suite present on disk but absent from the selected set does not match."""
    suites: list[NativeSuite] = []

    result = map_changed_file(tmp_path / "src" / "enemy.gd", tmp_path, suites)

    assert result is None


def test_file_outside_project_root_maps_to_none(tmp_path):
    """A changed path outside the project root maps to nothing."""
    suites = [_suite("res://tests/test_enemy.gd")]

    result = map_changed_file(
        tmp_path.parent / "elsewhere" / "enemy.gd", tmp_path, suites
    )

    assert result is None


class TestSelectSuitesForChanges:
    """select_suites_for_changes partitions changed files into selected
    suites and unmapped paths (shared by watch mode and test --changed)."""

    def test_selects_only_mapped_suites(self, tmp_path):
        """Changed sources narrow the suite list to their mapped suites."""
        suites = [
            _suite("res://tests/test_enemy.gd"),
            _suite("res://tests/test_player.gd"),
        ]

        selected, unmapped = select_suites_for_changes(
            ["src/enemy.gd"], tmp_path, suites
        )

        assert [suite.path for suite in selected] == [
            "res://tests/test_enemy.gd"
        ]
        assert unmapped == []

    def test_preserves_discovery_order(self, tmp_path):
        """Selected suites keep discovery order regardless of change order."""
        suites = [
            _suite("res://tests/test_enemy.gd"),
            _suite("res://tests/test_player.gd"),
        ]

        selected, _ = select_suites_for_changes(
            ["src/player.gd", "src/enemy.gd"], tmp_path, suites
        )

        assert [suite.path for suite in selected] == [
            "res://tests/test_enemy.gd",
            "res://tests/test_player.gd",
        ]

    def test_unmapped_paths_are_partitioned_for_fallback(self, tmp_path):
        """Unmapped changed paths are returned so callers can fall back."""
        suites = [_suite("res://tests/test_enemy.gd")]

        selected, unmapped = select_suites_for_changes(
            ["src/enemy.gd", "src/unknown.gd"], tmp_path, suites
        )

        assert [suite.path for suite in selected] == [
            "res://tests/test_enemy.gd"
        ]
        assert unmapped == ["src/unknown.gd"]

    def test_deleted_path_maps_by_name(self, tmp_path):
        """A deleted source file still maps via the naming convention."""
        suites = [_suite("res://tests/test_enemy.gd")]

        selected, unmapped = select_suites_for_changes(
            ["src/enemy.gd"], tmp_path, suites
        )

        assert [suite.path for suite in selected] == [
            "res://tests/test_enemy.gd"
        ]
        assert unmapped == []

    def test_respects_already_filtered_suites(self, tmp_path):
        """Mapping only considers the suites passed in (active filters)."""
        suites = [_suite("res://tests/test_player.gd")]

        selected, unmapped = select_suites_for_changes(
            ["src/enemy.gd"], tmp_path, suites
        )

        assert selected == []
        assert unmapped == ["src/enemy.gd"]

    def test_changed_suite_maps_to_itself(self, tmp_path):
        """A changed path that is itself a selected suite maps to itself."""
        suites = [_suite("res://tests/test_enemy.gd")]

        selected, unmapped = select_suites_for_changes(
            ["tests/test_enemy.gd"], tmp_path, suites
        )

        assert [suite.path for suite in selected] == [
            "res://tests/test_enemy.gd"
        ]
        assert unmapped == []

    def test_duplicate_mappings_are_deduplicated(self, tmp_path):
        """Two changed paths mapping to the same suite select it once."""
        suites = [
            _suite("res://tests/test_enemy.gd"),
            _suite("res://tests/test_player.gd"),
        ]

        selected, unmapped = select_suites_for_changes(
            ["src/enemy.gd", "src/other/enemy.gd"], tmp_path, suites
        )

        assert [suite.path for suite in selected] == [
            "res://tests/test_enemy.gd"
        ]
        assert unmapped == []


def _graph_project(tmp_path):
    """Create a small graph with a transitive source-to-suite edge."""
    (tmp_path / "project.godot").write_text("", encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "src" / "util.gd").write_text(
        "extends Node\n", encoding="utf-8"
    )
    (tmp_path / "src" / "enemy.gd").write_text(
        'extends Node\nconst Util = preload("res://src/util.gd")\n',
        encoding="utf-8",
    )
    (tmp_path / "tests" / "test_enemy.gd").write_text(
        'extends Node\nconst Enemy = preload("res://src/enemy.gd")\n',
        encoding="utf-8",
    )
    (tmp_path / "tests" / "test_player.gd").write_text(
        "extends Node\n", encoding="utf-8"
    )
    return [
        _suite("res://tests/test_enemy.gd"),
        _suite("res://tests/test_player.gd"),
    ]


class TestChangeSelectionPolicy:
    """AC-2/3/4: full change-selection policy for ``--changed`` and watch."""

    def test_transitive_dependency_widens_selection(self, tmp_path):
        """A leaf source selects the suite that transitively depends on it."""
        suites = _graph_project(tmp_path)

        selection = select_for_changes(["src/util.gd"], tmp_path, suites)

        assert selection.selected == [suites[0]]
        assert selection.unmapped == []
        assert selection.should_run is True
        assert selection.run_all is False

    def test_naming_stem_is_kept_as_fallback(self, tmp_path):
        """Convention matches still apply when the graph has no edges."""
        _graph_project(tmp_path)
        suites = [_suite("res://tests/test_player.gd")]

        selection = select_for_changes(["src/player.gd"], tmp_path, suites)

        assert selection.selected == suites

    def test_global_config_selects_every_suite(self, tmp_path):
        """project.godot and gd-tools.toml always force a full run."""
        suites = _graph_project(tmp_path)

        selection = select_for_changes(["project.godot"], tmp_path, suites)

        assert selection.selected == suites
        assert selection.global_change is True
        assert selection.run_all is True

        selection = select_for_changes(["gd-tools.toml"], tmp_path, suites)
        assert selection.global_change is True

    def test_non_runtime_changes_are_ignored_cleanly(self, tmp_path):
        """Docs/other formats never trigger a suite run."""
        suites = _graph_project(tmp_path)

        selection = select_for_changes(
            ["README.md", "docs/guide.txt", "art/icon.png"], tmp_path, suites
        )

        assert selection.selected == []
        assert selection.should_run is False
        assert selection.ignored == [
            "README.md",
            "art/icon.png",
            "docs/guide.txt",
        ]

    def test_ignored_paths_do_not_block_runtime_matches(self, tmp_path):
        """Non-runtime edits are dropped alongside real runtime matches."""
        suites = _graph_project(tmp_path)

        selection = select_for_changes(
            ["README.md", "src/util.gd"], tmp_path, suites
        )

        assert selection.selected == [suites[0]]
        assert selection.ignored == ["README.md"]

    def test_unmapped_runtime_path_triggers_full_fallback(self, tmp_path):
        """An unmapped runtime file is reported so callers run everything."""
        suites = _graph_project(tmp_path)

        selection = select_for_changes(["src/other.gd"], tmp_path, suites)

        assert selection.selected == []
        assert selection.unmapped == ["src/other.gd"]
        assert selection.run_all is True
        assert selection.should_run is True

    def test_classify_normalizes_res_and_windows_paths(self):
        """Mixed path forms normalize before classification."""
        runtime, global_config, ignored = classify_changed_paths(
            [
                "res://src/a.gd",
                "src\\b.tscn",
                "./project.godot",
                "docs/readme.md",
            ]
        )

        assert runtime == ["src/a.gd", "src/b.tscn"]
        assert global_config == ["project.godot"]
        assert ignored == ["docs/readme.md"]

    def test_nested_config_paths_are_not_global(self):
        """Only root config forces a full run; nested configs are ignored."""
        runtime, global_config, ignored = classify_changed_paths(
            ["sub/project.godot", "sub/gd-tools.toml"]
        )

        assert runtime == []
        assert global_config == []
        assert ignored == ["sub/gd-tools.toml", "sub/project.godot"]

        runtime, global_config, ignored = classify_changed_paths(
            ["project.godot", "sub/project.godot", "src/enemy.gd"]
        )
        assert global_config == ["project.godot"]
        assert runtime == ["src/enemy.gd"]
        assert ignored == ["sub/project.godot"]

    def test_nested_config_does_not_force_full_run(self, tmp_path):
        """A nested config edit is ignored rather than selecting every suite."""
        suites = _graph_project(tmp_path)

        selection = select_for_changes(["sub/project.godot"], tmp_path, suites)

        assert selection.selected == []
        assert selection.global_change is False
        assert selection.should_run is False

    def test_change_selection_properties(self):
        """Selection properties express run/fallback decisions."""
        suite = _suite("res://tests/test_enemy.gd")
        assert ChangeSelection(selected=[suite]).should_run is True
        assert ChangeSelection(selected=[suite]).run_all is False
        assert ChangeSelection().should_run is False
        assert ChangeSelection(unmapped=["src/x.gd"]).run_all is True
