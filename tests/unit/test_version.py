"""Unit tests for the version detection module."""

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib  # type: ignore[no-redef]

from gd_tools.version import collect_versions

PYPROJECT = Path(__file__).resolve().parents[2] / "pyproject.toml"

pytestmark = pytest.mark.unit


def test_collect_versions_all_found():
    """Test collect_versions when all 4 components are found."""
    fake_godot_info = MagicMock()
    fake_godot_info.version = "4.5.1-stable"

    with (
        patch("gd_tools.version.__version__", "1.2.3"),
        patch("gd_tools.version.find_godot", return_value=fake_godot_info),
        patch("importlib.metadata.version", return_value="4.5.1"),
    ):
        result = collect_versions()

    assert result["gd-tools"] == "1.2.3"
    assert result["godot"] == "4.5.1-stable"
    assert result["gdtoolkit"] == "4.5.1"
    assert result["python"] == sys.version


def test_collect_versions_godot_not_found():
    """Test collect_versions when Godot is not detected."""
    from gd_tools.errors import GodotNotFoundError

    with (
        patch("gd_tools.version.__version__", "1.2.3"),
        patch(
            "gd_tools.version.find_godot",
            side_effect=GodotNotFoundError("not found"),
        ),
        patch("importlib.metadata.version", return_value="4.5.1"),
    ):
        result = collect_versions()

    assert result["gd-tools"] == "1.2.3"
    assert result["godot"] is None
    assert result["gdtoolkit"] == "4.5.1"
    assert result["python"] == sys.version


def test_collect_versions_gdtoolkit_not_installed():
    """Test collect_versions when gdtoolkit is not installed."""
    from importlib.metadata import PackageNotFoundError

    fake_godot_info = MagicMock()
    fake_godot_info.version = "4.5.1-stable"

    def mock_version(name):
        if name == "gdtoolkit":
            raise PackageNotFoundError("gdtoolkit")
        return "1.2.3"

    with (
        patch("gd_tools.version.__version__", "1.2.3"),
        patch("gd_tools.version.find_godot", return_value=fake_godot_info),
        patch("importlib.metadata.version", side_effect=mock_version),
    ):
        result = collect_versions()

    assert result["gd-tools"] == "1.2.3"
    assert result["godot"] == "4.5.1-stable"
    assert result["gdtoolkit"] is None
    assert result["python"] == sys.version


def test_collect_versions_return_structure():
    """Test that collect_versions returns a dict with exactly 4 keys."""
    fake_godot_info = MagicMock()
    fake_godot_info.version = "4.5.1-stable"

    with (
        patch("gd_tools.version.__version__", "1.2.3"),
        patch("gd_tools.version.find_godot", return_value=fake_godot_info),
        patch("importlib.metadata.version", return_value="4.5.1"),
    ):
        result = collect_versions()

    assert isinstance(result, dict)
    assert set(result.keys()) == {
        "gd-tools",
        "godot",
        "gdtoolkit",
        "python",
    }


def test_collect_versions_honors_configured_godot_binary(tmp_path, monkeypatch):
    """collect_versions passes [godot].binary from gd-tools.toml to find_godot."""
    (tmp_path / "project.godot").write_text("", encoding="utf-8")
    (tmp_path / "gd-tools.toml").write_text(
        '[godot]\nbinary = "/custom/godot"\n', encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)

    fake_godot_info = MagicMock()
    fake_godot_info.version = "4.5.1-stable"

    with (
        patch("gd_tools.version.__version__", "1.2.3"),
        patch(
            "gd_tools.version.find_godot", return_value=fake_godot_info
        ) as mock_find,
        patch("importlib.metadata.version", return_value="4.5.1"),
    ):
        result = collect_versions()

    mock_find.assert_called_once()
    assert mock_find.call_args.args[0].binary == "/custom/godot"
    assert result["godot"] == "4.5.1-stable"


def test_collect_versions_falls_back_to_default_config_on_config_error():
    """collect_versions uses GodotConfig() defaults when load_config fails."""
    from gd_tools.config import GodotConfig
    from gd_tools.errors import ConfigError

    fake_godot_info = MagicMock()
    fake_godot_info.version = "4.5.1-stable"

    with (
        patch("gd_tools.version.__version__", "1.2.3"),
        patch(
            "gd_tools.version.load_config",
            side_effect=ConfigError("invalid config"),
        ),
        patch(
            "gd_tools.version.find_godot", return_value=fake_godot_info
        ) as mock_find,
        patch("importlib.metadata.version", return_value="4.5.1"),
    ):
        result = collect_versions()

    mock_find.assert_called_once()
    passed_config = mock_find.call_args.args[0]
    assert isinstance(passed_config, GodotConfig)
    assert passed_config.binary is None
    assert result["godot"] == "4.5.1-stable"


def test_package_version_is_0_8_0():
    """The package version matches the v0.8.0 release being prepared."""
    with PYPROJECT.open("rb") as handle:
        data = tomllib.load(handle)
    assert data["project"]["version"] == "0.8.0"
