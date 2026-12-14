"""Tests for the gd_tools package."""

import pytest

pytestmark = pytest.mark.unit


def test_native_test_addon_is_bundled():
    """The native Godot runtime ships with the Python package."""
    from pathlib import Path

    import gd_tools

    addon = Path(gd_tools.__file__).parent / "addons" / "gd-tools-test"
    assert (addon / "gd_tools_test.gd").is_file()
    assert (addon / "gd_tools_test_runner.gd").is_file()
    assert (addon / "gd_tools_native_coverage.gd").is_file()
    assert (addon / "gd_tools_test_preflight.gd").is_file()
    assert (addon / "gd_tools_test_context.gd").is_file()


def test_coverage_addon_is_bundled():
    """The coverage autoload and its shared core ship with the package."""
    from pathlib import Path

    import gd_tools

    addon = Path(gd_tools.__file__).parent / "addons" / "gd-tools-coverage"
    assert (addon / "coverage.gd").is_file()
    assert (addon / "coverage_core.gd").is_file()
    core_preload = 'preload("res://addons/gd-tools-coverage/coverage_core.gd")'
    assert core_preload in (addon / "coverage.gd").read_text(encoding="utf-8")
    native = (
        Path(gd_tools.__file__).parent
        / "addons"
        / "gd-tools-test"
        / "gd_tools_native_coverage.gd"
    )
    assert core_preload in native.read_text(encoding="utf-8")
