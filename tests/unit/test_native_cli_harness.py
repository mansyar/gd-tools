"""Regression coverage for the native CLI E2E harness itself."""

import importlib.util
import os
import sys
from pathlib import Path
from types import SimpleNamespace

E2E_MODULE = Path(__file__).resolve().parents[1] / "e2e" / "test_native_cli.py"
SRC_DIR = Path(__file__).resolve().parents[2] / "src"


def _load_harness():
    """Load the E2E harness by path without collecting its E2E tests."""
    spec = importlib.util.spec_from_file_location(
        "native_cli_harness_under_test", E2E_MODULE
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_e2e_harness_invokes_checkout_module():
    """The harness runs this checkout's package, not a global console script."""
    harness = _load_harness()

    assert harness._gd_tools_command() == [sys.executable, "-m", "gd_tools"]


def test_e2e_harness_prepends_checkout_src_to_pythonpath(monkeypatch):
    """Subprocesses resolve gd_tools from this checkout before inherited paths."""
    harness = _load_harness()
    captured = {}

    def fake_run(argv, **kwargs):
        captured["argv"] = argv
        captured["env"] = kwargs["env"]
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(harness, "subprocess", SimpleNamespace(run=fake_run))
    monkeypatch.setenv("PYTHONPATH", "inherited-entry")

    harness._run_cli(["--help"], Path("project"), "godot")

    assert captured["argv"][:3] == [sys.executable, "-m", "gd_tools"]
    assert captured["env"]["PYTHONPATH"].split(os.pathsep) == [
        str(SRC_DIR),
        "inherited-entry",
    ]
