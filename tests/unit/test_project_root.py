"""Unit tests for the zero-dependency project root helpers."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from gd_tools.errors import ConfigError
from gd_tools.project_root import (
    find_project_root,
    set_explicit_project_root,
)

pytestmark = pytest.mark.unit

_REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def _reset_explicit_root():
    yield
    set_explicit_project_root(None)


def test_find_project_root_finds_in_cwd(tmp_path):
    """find_project_root finds project.godot in the start path."""
    (tmp_path / "project.godot").write_text("", encoding="utf-8")
    assert find_project_root(start_path=tmp_path) == tmp_path


def test_find_project_root_walks_up(tmp_path):
    """find_project_root walks up directory tree."""
    (tmp_path / "project.godot").write_text("", encoding="utf-8")
    sub = tmp_path / "a" / "b"
    sub.mkdir(parents=True)
    assert find_project_root(start_path=sub) == tmp_path


def test_find_project_root_not_found_raises(tmp_path):
    """find_project_root raises ConfigError when not found."""
    with pytest.raises(ConfigError, match="project.godot not found"):
        find_project_root(start_path=tmp_path)


def test_explicit_root_overrides_discovery(tmp_path):
    """set_explicit_project_root anchors discovery to that directory."""
    explicit = tmp_path / "explicit"
    explicit.mkdir()
    (explicit / "project.godot").write_text("", encoding="utf-8")
    other = tmp_path / "other"
    other.mkdir()
    set_explicit_project_root(explicit)
    assert find_project_root(start_path=other) == explicit.resolve()


def test_explicit_root_missing_project_godot_raises(tmp_path):
    """An explicit root without project.godot raises ConfigError."""
    set_explicit_project_root(tmp_path)
    with pytest.raises(ConfigError, match="does not contain project.godot"):
        find_project_root()


def test_config_reexports_project_root_helpers():
    """Public imports from gd_tools.config still resolve to the helpers."""
    import gd_tools.config as config_module
    import gd_tools.project_root as project_root_module

    assert (
        config_module.find_project_root is project_root_module.find_project_root
    )
    assert (
        config_module.set_explicit_project_root
        is project_root_module.set_explicit_project_root
    )


def test_importing_project_root_loads_no_heavy_dependencies():
    """Importing gd_tools.project_root stays stdlib + gd_tools.errors only."""
    script = (
        "import sys\n"
        "import gd_tools.project_root\n"
        "forbidden = ('pydantic', 'rich', 'yaml', 'tomli_w')\n"
        "loaded = [m for m in sys.modules if "
        "any(m == f or m.startswith(f + '.') for f in forbidden)]\n"
        "assert not loaded, loaded\n"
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
