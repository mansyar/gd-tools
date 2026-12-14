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


def test_e2e_harness_invokes_checkout_module(tmp_path, monkeypatch):
    """The checkout wins even when a console script sits next to the interpreter.

    A bare assertion against the real interpreter would still pass if the
    checkout-first branch were deleted, because the fallback is the same
    ``-m gd_tools`` command. A competing console script in ``tmp_path`` makes
    the two branches distinguishable and pins the installed-CLI fallback too.
    """
    harness = _load_harness()
    fake_executable = tmp_path / "python"
    (tmp_path / "gd-tools").write_text("", encoding="utf-8")
    (tmp_path / "gd-tools.exe").write_text("", encoding="utf-8")
    monkeypatch.setattr(harness.sys, "executable", str(fake_executable))

    assert (harness.SRC_DIR / "gd_tools").is_dir()
    assert harness._gd_tools_command() == [
        str(fake_executable),
        "-m",
        "gd_tools",
    ]

    # With the checkout absent, the installed console script is the fallback.
    monkeypatch.setattr(harness, "SRC_DIR", tmp_path / "missing-src")
    assert harness._gd_tools_command() == [str(tmp_path / "gd-tools.exe")]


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
