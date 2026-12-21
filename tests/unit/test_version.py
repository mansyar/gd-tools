"""Unit tests for the version detection module."""

import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from gd_tools.version import collect_versions

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    import tomli as tomllib  # type: ignore

pytestmark = pytest.mark.unit

_REPO_ROOT = Path(__file__).resolve().parents[2]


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


def _pyproject_data() -> dict:
    return tomllib.loads(
        (_REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    )


def test_package_version_matches_pyproject():
    """``gd_tools.__version__`` matches project and Commitizen versions."""
    from gd_tools import __version__

    data = _pyproject_data()
    assert __version__ == data["project"]["version"]
    assert __version__ == data["tool"]["commitizen"]["version"]


def test_commitizen_tracks_static_version_file():
    """Commitizen's version_files keeps ``_version.py`` in sync."""
    data = _pyproject_data()
    assert (
        "src/gd_tools/_version.py:__version__"
        in data["tool"]["commitizen"]["version_files"]
    )


def test_import_succeeds_when_metadata_version_raises():
    """Importing ``gd_tools`` never calls ``importlib.metadata.version``."""
    from gd_tools import __version__

    script = (
        "import importlib.metadata\n"
        "def _boom(*args, **kwargs):\n"
        "    raise AssertionError('metadata lookup should not run')\n"
        "importlib.metadata.version = _boom\n"
        "import gd_tools\n"
        "print(gd_tools.__version__)\n"
    )
    env = os.environ.copy()
    env["PYTHONPATH"] = str(_REPO_ROOT / "src")
    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        cwd=_REPO_ROOT,
        env=env,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == __version__
