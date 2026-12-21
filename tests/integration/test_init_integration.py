"""Integration tests for the init command.

Tests the full init flow end-to-end with only external dependencies
mocked (Godot binary detection). All file I/O, config generation, and
plugin enabling run against real files in tmp_path.
"""

import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest
from click.testing import CliRunner

from gd_tools.agent_scaffolding import bundled_skill_path
from gd_tools.cli import cli
from gd_tools.errors import ConfigError
from gd_tools.godot import GodotInfo
from gd_tools.init import run_init

pytestmark = pytest.mark.integration


def _setup_project(tmp_path: Path) -> Path:
    """Create a minimal Godot project in tmp_path."""
    (tmp_path / "project.godot").write_text("config_version=5\n")
    return tmp_path


def test_init_fresh_project(tmp_path):
    """Full init flow on a clean project."""
    _setup_project(tmp_path)

    with (
        patch("gd_tools.init.find_project_root", return_value=tmp_path),
        patch(
            "gd_tools.init.find_godot",
            return_value=GodotInfo(
                path="/fake/godot", version="4.5.1", is_valid=True
            ),
        ),
    ):
        run_init(non_interactive=True)

    # Coverage addon files
    assert (tmp_path / "addons" / "gd-tools-coverage" / "coverage.gd").exists()

    # Config files
    assert (tmp_path / "gd-tools.toml").exists()
    assert (tmp_path / "gdlintrc").exists()
    assert (tmp_path / "gdformatrc").exists()

    # Data directory + gitignore
    assert (tmp_path / ".gd-tools").is_dir()
    gitignore = (tmp_path / ".gitignore").read_text()
    assert ".gd-tools/" in gitignore


def test_init_idempotent(tmp_path):
    """Running init twice produces no duplicate entries."""
    _setup_project(tmp_path)

    with (
        patch("gd_tools.init.find_project_root", return_value=tmp_path),
        patch(
            "gd_tools.init.find_godot",
            return_value=GodotInfo(
                path="/fake/godot", version="4.5.1", is_valid=True
            ),
        ),
    ):
        run_init(non_interactive=True)
        run_init(non_interactive=True)

    # project.godot: no duplicate plugin entries
    project_godot = (tmp_path / "project.godot").read_text()
    assert project_godot.count("config_version=5") == 1

    # .gitignore: no duplicate .gd-tools/ entries
    gitignore_lines = (tmp_path / ".gitignore").read_text().splitlines()
    assert gitignore_lines.count(".gd-tools/") == 1

    # gd-tools.toml: exists and not duplicated
    assert (tmp_path / "gd-tools.toml").exists()


def test_init_identical_rerun_preserves_addon_mtimes(tmp_path):
    """Re-running init over identical addon files rewrites nothing."""
    _setup_project(tmp_path)
    _run_init(tmp_path)

    addon_dirs = {
        "gd-tools-coverage": [
            "coverage.gd",
            "coverage_core.gd",
            "_version.txt",
        ],
        "gd-tools-test": [
            "gd_tools_test.gd",
            "gd_tools_test_runner.gd",
            "gd_tools_native_coverage.gd",
            "_version.txt",
        ],
        "gd-tools-editor": [
            "plugin.cfg",
            "plugin.gd",
            "dock.gd",
            "coverage_overlay.gd",
            "_version.txt",
        ],
    }
    old_ns = 1_600_000_000_000_000_000
    for addon, names in addon_dirs.items():
        target_dir = tmp_path / "addons" / addon
        for name in names:
            os.utime(target_dir / name, ns=(old_ns, old_ns))

    _run_init(tmp_path)

    for addon, names in addon_dirs.items():
        target_dir = tmp_path / "addons" / addon
        for name in names:
            assert (target_dir / name).stat().st_mtime_ns == old_ns, (
                addon,
                name,
            )
        backups_dir = target_dir / ".backups"
        assert not backups_dir.exists() or not any(backups_dir.iterdir())


def test_init_native_project_does_not_install_gut(tmp_path):
    """Native initialization deploys the test addon without legacy GUT."""
    _setup_project(tmp_path)
    godot_info = GodotInfo(path="/fake/godot", version="4.5.1", is_valid=True)

    with (
        patch("gd_tools.init.find_project_root", return_value=tmp_path),
        patch("gd_tools.init.find_godot", return_value=godot_info),
    ):
        run_init(non_interactive=True)

    assert (tmp_path / "addons" / "gd-tools-test" / "gd_tools_test.gd").exists()
    assert not (tmp_path / "addons" / "gut").exists()
    assert not (tmp_path / ".gutconfig.json").exists()
    assert (tmp_path / "gd-tools.toml").exists()


def _mock_godot():
    return GodotInfo(path="/fake/godot", version="4.5.1", is_valid=True)


def _run_init(tmp_path, **kwargs):
    with (
        patch("gd_tools.init.find_project_root", return_value=tmp_path),
        patch("gd_tools.init.find_godot", return_value=_mock_godot()),
    ):
        return run_init(non_interactive=True, **kwargs)


def test_init_scaffolds_agent_onboarding_by_default(tmp_path):
    """Default init writes the managed AGENTS.md block and bundled skill."""
    _setup_project(tmp_path)

    result = _run_init(tmp_path)

    agents_md = tmp_path / "AGENTS.md"
    skill_path = tmp_path / ".agents" / "skills" / "gd-tools" / "SKILL.md"
    assert result == {"agents_md": agents_md, "skill_path": skill_path}
    content = agents_md.read_text(encoding="utf-8")
    assert content.count("<!-- gd-tools:start -->") == 1
    assert content.count("<!-- gd-tools:end -->") == 1
    assert "--json" in content
    assert skill_path.read_bytes() == bundled_skill_path().read_bytes()
    # Existing init behavior is unchanged.
    assert (tmp_path / "addons" / "gd-tools-coverage" / "coverage.gd").exists()
    assert (tmp_path / "gd-tools.toml").exists()


def test_init_no_agent_setup_skips_scaffolding(tmp_path):
    """``agent_setup=False`` creates no AGENTS.md and no skill directory."""
    _setup_project(tmp_path)

    result = _run_init(tmp_path, agent_setup=False)

    assert result == {"agents_md": None, "skill_path": None}
    assert not (tmp_path / "AGENTS.md").exists()
    assert not (tmp_path / ".agents" / "skills" / "gd-tools").exists()
    assert not (tmp_path / ".agents").exists()
    assert (tmp_path / "gd-tools.toml").exists()


def test_init_custom_skill_dir(tmp_path):
    """A custom ``skill_dir`` receives the skill instead of the default."""
    _setup_project(tmp_path)

    result = _run_init(tmp_path, skill_dir="skills/custom-skill")

    skill_path = tmp_path / "skills" / "custom-skill" / "SKILL.md"
    assert result["skill_path"] == skill_path
    assert result["agents_md"] == tmp_path / "AGENTS.md"
    assert skill_path.read_bytes() == bundled_skill_path().read_bytes()
    assert not (tmp_path / ".agents" / "skills" / "gd-tools").exists()


def test_init_agent_scaffolding_idempotent(tmp_path):
    """Re-running init leaves AGENTS.md and the skill byte-identical."""
    _setup_project(tmp_path)

    _run_init(tmp_path)
    agents_md = tmp_path / "AGENTS.md"
    skill_path = tmp_path / ".agents" / "skills" / "gd-tools" / "SKILL.md"
    first_agents = agents_md.read_bytes()
    first_skill = skill_path.read_bytes()

    result = _run_init(tmp_path)

    assert result == {"agents_md": agents_md, "skill_path": skill_path}
    assert agents_md.read_bytes() == first_agents
    assert skill_path.read_bytes() == first_skill
    content = agents_md.read_text(encoding="utf-8")
    assert content.count("<!-- gd-tools:start -->") == 1
    assert content.count("<!-- gd-tools:end -->") == 1


def test_init_invalid_skill_dir_raises_config_error_exit_2(tmp_path):
    """A traversing ``skill_dir`` fails with ConfigError and writes no AGENTS.md."""
    _setup_project(tmp_path)

    with (
        patch("gd_tools.init.find_project_root", return_value=tmp_path),
        patch("gd_tools.init.find_godot", return_value=_mock_godot()),
        pytest.raises(ConfigError) as exc_info,
    ):
        run_init(non_interactive=True, skill_dir="../outside")

    assert exc_info.value.exit_code == 2
    assert not (tmp_path / "AGENTS.md").exists()


def _invoke_cli_init(tmp_path, monkeypatch, *args):
    _setup_project(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GD_TOOLS_NO_UPDATE_CHECK", "1")
    runner = CliRunner()
    with (
        patch("gd_tools.init.find_godot", return_value=_mock_godot()),
        patch("gd_tools.cli.check_for_update", return_value=None),
    ):
        return runner.invoke(cli, ["--json", "init", *args])


def test_init_cli_json_payload_default(tmp_path, monkeypatch):
    """``init --json`` exposes agent_setup and project-relative paths."""
    result = _invoke_cli_init(tmp_path, monkeypatch, "--non-interactive")

    assert result.exit_code == 0, result.stdout + result.stderr
    envelope = json.loads(result.stdout.strip())
    assert envelope["ok"] is True
    data = envelope["data"]
    assert data["initialized"] is True
    assert data["agent_setup"] is True
    assert data["agents_md"] == "AGENTS.md"
    assert data["skill_path"] == ".agents/skills/gd-tools/SKILL.md"
    assert (tmp_path / "AGENTS.md").exists()
    assert (tmp_path / ".agents" / "skills" / "gd-tools" / "SKILL.md").exists()


def test_init_cli_json_payload_no_agent_setup(tmp_path, monkeypatch):
    """``init --no-agent-setup --json`` reports null paths and writes nothing."""
    result = _invoke_cli_init(
        tmp_path, monkeypatch, "--non-interactive", "--no-agent-setup"
    )

    assert result.exit_code == 0, result.stdout + result.stderr
    data = json.loads(result.stdout.strip())["data"]
    assert data["agent_setup"] is False
    assert data["agents_md"] is None
    assert data["skill_path"] is None
    assert not (tmp_path / "AGENTS.md").exists()
    assert not (tmp_path / ".agents").exists()


def test_init_cli_json_payload_custom_skill_dir(tmp_path, monkeypatch):
    """``init --skill-dir`` is reflected in the JSON payload."""
    result = _invoke_cli_init(
        tmp_path, monkeypatch, "--non-interactive", "--skill-dir", "skills/mine"
    )

    assert result.exit_code == 0, result.stdout + result.stderr
    data = json.loads(result.stdout.strip())["data"]
    assert data["agent_setup"] is True
    assert data["agents_md"] == "AGENTS.md"
    assert data["skill_path"] == "skills/mine/SKILL.md"
    assert (tmp_path / "skills" / "mine" / "SKILL.md").exists()
    assert not (tmp_path / ".agents").exists()


def test_init_cli_invalid_skill_dir_exit_2(tmp_path, monkeypatch):
    """CLI surfaces an invalid ``--skill-dir`` as exit code 2."""
    result = _invoke_cli_init(
        tmp_path, monkeypatch, "--non-interactive", "--skill-dir", "../outside"
    )

    assert result.exit_code == 2, result.stdout + result.stderr
    envelope = json.loads(result.stdout.strip())
    assert envelope["ok"] is False
    assert envelope["exit_code"] == 2
    assert not (tmp_path / "AGENTS.md").exists()


def test_init_cli_no_agent_setup_ignores_escaping_skill_dir(
    tmp_path, monkeypatch
):
    """R1/F4: with --no-agent-setup an escaping --skill-dir is ignored."""
    result = _invoke_cli_init(
        tmp_path,
        monkeypatch,
        "--non-interactive",
        "--no-agent-setup",
        "--skill-dir",
        "../outside",
    )

    assert result.exit_code == 0, result.stdout + result.stderr
    envelope = json.loads(result.stdout.strip())
    assert envelope["ok"] is True
    data = envelope["data"]
    assert data["agent_setup"] is False
    assert data["agents_md"] is None
    assert data["skill_path"] is None
    assert not (tmp_path / "AGENTS.md").exists()
    assert not (tmp_path / ".agents").exists()


def test_init_cli_non_utf8_agents_md_exit_2_json(tmp_path, monkeypatch):
    """R1/F2: non-UTF-8 AGENTS.md surfaces exit 2 envelope, bytes kept."""
    _setup_project(tmp_path)
    payload = b"\xff\xfe not utf-8 \x80\x81"
    (tmp_path / "AGENTS.md").write_bytes(payload)

    result = _invoke_cli_init(tmp_path, monkeypatch, "--non-interactive")

    assert result.exit_code == 2, result.stdout + result.stderr
    envelope = json.loads(result.stdout.strip())
    assert envelope["ok"] is False
    assert envelope["exit_code"] == 2
    assert (tmp_path / "AGENTS.md").read_bytes() == payload


def test_init_cli_skill_dir_existing_file_exit_2_no_agents(
    tmp_path, monkeypatch
):
    """R1/F2: --skill-dir naming a file fails before AGENTS.md creation."""
    _setup_project(tmp_path)
    (tmp_path / "skills").write_text("a file, not a dir\n", encoding="utf-8")

    result = _invoke_cli_init(
        tmp_path, monkeypatch, "--non-interactive", "--skill-dir", "skills"
    )

    assert result.exit_code == 2, result.stdout + result.stderr
    envelope = json.loads(result.stdout.strip())
    assert envelope["ok"] is False
    assert envelope["exit_code"] == 2
    assert not (tmp_path / "AGENTS.md").exists()


def test_init_cli_customized_skill_warns_json(tmp_path, monkeypatch):
    """R1/F3: customized SKILL.md backup warns in --json envelope."""
    _setup_project(tmp_path)
    skill_dir = tmp_path / ".agents" / "skills" / "gd-tools"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("my own skill\n", encoding="utf-8")

    result = _invoke_cli_init(tmp_path, monkeypatch, "--non-interactive")

    assert result.exit_code == 0, result.stdout + result.stderr
    envelope = json.loads(result.stdout.strip())
    assert envelope["ok"] is True
    warnings = envelope["warnings"]
    assert len(warnings) == 1
    assert "SKILL.md" in warnings[0]
    assert "SKILL.md.bak" in warnings[0]
    backup = skill_dir / ".backups" / "SKILL.md.bak"
    assert backup.read_text(encoding="utf-8") == "my own skill\n"
    assert (skill_dir / "SKILL.md").read_bytes() == (
        bundled_skill_path().read_bytes()
    )


def test_init_cli_customized_skill_warns_human_mode(tmp_path, monkeypatch):
    """R1/F3: customized SKILL.md backup warns on stderr in human mode."""
    _setup_project(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GD_TOOLS_NO_UPDATE_CHECK", "1")
    skill_dir = tmp_path / ".agents" / "skills" / "gd-tools"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("my own skill\n", encoding="utf-8")

    runner = CliRunner()
    with (
        patch("gd_tools.init.find_godot", return_value=_mock_godot()),
        patch("gd_tools.cli.check_for_update", return_value=None),
    ):
        result = runner.invoke(cli, ["init", "--non-interactive"])

    assert result.exit_code == 0, result.stdout + result.stderr
    combined = result.stdout + result.stderr
    assert "SKILL.md" in combined
    assert "SKILL.md.bak" in combined
    backup = skill_dir / ".backups" / "SKILL.md.bak"
    assert backup.read_text(encoding="utf-8") == "my own skill\n"
    assert (skill_dir / "SKILL.md").read_bytes() == (
        bundled_skill_path().read_bytes()
    )
