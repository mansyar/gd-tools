"""Integration coverage for ``--changed`` dependency-graph narrowing."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from gd_tools.native_test.command import run_native_test_command
from gd_tools.native_test.preflight import NativePreflightResult
from gd_tools.native_test.protocol import NativeRunResult, NativeSuite

pytestmark = pytest.mark.integration


def _write_project(tmp_path: Path) -> None:
    """Create a small graph: util -> enemy -> test_enemy."""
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
        "extends GdToolsTest\nconst Enemy = preload(" '"res://src/enemy.gd")\n',
        encoding="utf-8",
    )
    (tmp_path / "tests" / "test_player.gd").write_text(
        "extends GdToolsTest\n", encoding="utf-8"
    )


def _config() -> SimpleNamespace:
    return SimpleNamespace(
        godot=SimpleNamespace(),
        test=SimpleNamespace(
            test_dirs=["tests"],
            timeout_seconds=5.0,
            retries=0,
            tags=[],
        ),
        coverage=SimpleNamespace(
            output_dir=".gd-tools/coverage",
            exclude=[],
            test_dirs=["tests"],
            format="text",
        ),
    )


def test_changed_narrows_suites_via_dependency_graph(tmp_path):
    """A changed util script selects its transitive native test suite."""
    _write_project(tmp_path)
    suites = [
        NativeSuite(name="test_enemy", path="res://tests/test_enemy.gd"),
        NativeSuite(name="test_player", path="res://tests/test_player.gd"),
    ]

    def preflight(_root, manifest, **_kwargs):
        return NativePreflightResult(status="ok", suites=manifest.suites)

    with (
        patch(
            "gd_tools.native_test.command.find_project_root",
            return_value=tmp_path,
        ),
        patch(
            "gd_tools.native_test.command.find_godot",
            return_value=SimpleNamespace(
                path="godot", version="4.7", is_valid=True
            ),
        ),
        patch("gd_tools.native_test.command._ensure_project_imported"),
        patch(
            "gd_tools.native_test.command.discover_native_suites",
            return_value=suites,
        ),
        patch(
            "gd_tools.native_test.command.collect_changed_files",
            return_value=[Path("src/util.gd")],
        ),
        patch(
            "gd_tools.native_test.command.run_preflight_cached",
            side_effect=preflight,
        ),
        patch(
            "gd_tools.native_test.command._prepare_coverage",
            return_value=(None, None),
        ),
        patch(
            "gd_tools.native_test.command.run_native_tests",
            return_value=NativeRunResult(
                run_id="run-1", status="passed", tests=[]
            ),
        ) as run_native,
        patch("gd_tools.native_test.command._generate_native_report"),
        patch(
            "gd_tools.native_test.command.build_snapshot_summary",
            return_value=None,
        ),
    ):
        result = run_native_test_command(_config(), changed=True)

    assert result.failed == 0
    seen_suites = run_native.call_args.args[1]
    assert [suite.path for suite in seen_suites] == [
        "res://tests/test_enemy.gd"
    ]
