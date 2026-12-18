"""Unit tests for agent onboarding scaffolding helpers."""

from pathlib import Path

import pytest

from gd_tools.agent_scaffolding import (
    DEFAULT_SKILL_DIR,
    MARKER_END,
    MARKER_START,
    install_agent_skill,
    resolve_skill_dir,
    scaffold_agent_onboarding,
    upsert_agents_md,
)
from gd_tools.errors import ConfigError

pytestmark = pytest.mark.unit

REPO_ROOT = Path(__file__).parent.parent.parent
BUNDLED_SKILL = (
    REPO_ROOT / "src" / "gd_tools" / "assets" / "agent_skill" / "SKILL.md"
)


# --- Bundled skill asset (FR-1, AC-1) ---


def test_bundled_skill_asset_exists_and_has_frontmatter():
    """SKILL.md carries standard YAML frontmatter name/description."""
    content = BUNDLED_SKILL.read_text(encoding="utf-8")

    assert content.startswith("---\n")
    frontmatter = content.split("---\n", 2)[1]
    assert "name: gd-tools" in frontmatter
    assert "description:" in frontmatter


def test_bundled_skill_documents_envelope_compact_and_exit_codes():
    """SKILL.md documents --json envelope, --compact, and exit codes."""
    content = BUNDLED_SKILL.read_text(encoding="utf-8")

    assert "--json" in content
    assert "--compact" in content
    for field in (
        "schema_version",
        "ok",
        "exit_code",
        "data",
        "warnings",
        "errors",
    ):
        assert field in content
    for code in ("`0`", "`1`", "`2`"):
        assert code in content


def test_bundled_skill_documents_cli_commands():
    """SKILL.md names the principal gd-tools subcommands."""
    content = BUNDLED_SKILL.read_text(encoding="utf-8")

    for command in (
        "gd-tools test",
        "gd-tools lint",
        "gd-tools format",
        "gd-tools coverage",
        "gd-tools init",
        "gd-tools doctor",
    ):
        assert command in content


def test_pyproject_declares_agent_skill_package_data():
    """pyproject.toml ships the bundled SKILL.md as package data."""
    import sys

    if sys.version_info >= (3, 11):
        import tomllib
    else:  # pragma: no cover
        import tomli as tomllib

    with open(REPO_ROOT / "pyproject.toml", "rb") as f:
        data = tomllib.load(f)

    package_data = data["tool"]["setuptools"]["package-data"]
    assert "agent_skill/SKILL.md" in package_data["gd_tools.assets"]


# --- AGENTS.md upsert (FR-2, NFR-1, AC-2) ---


def test_upsert_creates_agents_md_when_missing(tmp_path: Path):
    """A missing AGENTS.md is created with only the managed block."""
    path = upsert_agents_md(tmp_path)

    assert path == tmp_path / "AGENTS.md"
    content = path.read_text(encoding="utf-8")
    assert content.count(MARKER_START) == 1
    assert content.count(MARKER_END) == 1
    assert "--json" in content


def test_upsert_appends_to_file_without_markers(tmp_path: Path):
    """Existing prose is preserved and the block follows a blank line."""
    agents = tmp_path / "AGENTS.md"
    agents.write_text("# My project\n\nUser prose stays.\n", encoding="utf-8")

    upsert_agents_md(tmp_path)

    content = agents.read_text(encoding="utf-8")
    assert content.startswith("# My project\n\nUser prose stays.\n")
    assert "\n\n" + MARKER_START in content
    assert content.count(MARKER_START) == 1


def test_upsert_appends_when_file_lacks_trailing_newline(tmp_path: Path):
    """Appending to a file without a trailing newline adds a separator."""
    agents = tmp_path / "AGENTS.md"
    agents.write_text("# My project", encoding="utf-8")

    upsert_agents_md(tmp_path)

    content = agents.read_text(encoding="utf-8")
    assert content.startswith("# My project\n\n" + MARKER_START)
    assert content.endswith(MARKER_END + "\n")


def test_upsert_appends_to_empty_file(tmp_path: Path):
    """An empty AGENTS.md receives just the managed block."""
    agents = tmp_path / "AGENTS.md"
    agents.write_text("", encoding="utf-8")

    upsert_agents_md(tmp_path)

    content = agents.read_text(encoding="utf-8")
    assert content.startswith(MARKER_START)
    assert content.count(MARKER_END) == 1


def test_upsert_replaces_only_inside_markers(tmp_path: Path):
    """Updating replaces stale managed content, preserving surroundings."""
    agents = tmp_path / "AGENTS.md"
    agents.write_text(
        "before\n\n"
        f"{MARKER_START}\nold instructions\n{MARKER_END}\n"
        "\nafter\n",
        encoding="utf-8",
    )

    upsert_agents_md(tmp_path, snippet="fresh instructions")

    content = agents.read_text(encoding="utf-8")
    assert content.startswith("before\n\n" + MARKER_START)
    assert "fresh instructions" in content
    assert "old instructions" not in content
    assert content.endswith(MARKER_END + "\n\nafter\n")


def test_upsert_is_idempotent(tmp_path: Path):
    """A second run leaves AGENTS.md byte-identical with one block."""
    upsert_agents_md(tmp_path)
    first = (tmp_path / "AGENTS.md").read_bytes()

    upsert_agents_md(tmp_path)

    content = (tmp_path / "AGENTS.md").read_bytes()
    assert content == first
    text = content.decode("utf-8")
    assert text.count(MARKER_START) == 1
    assert text.count(MARKER_END) == 1


@pytest.mark.parametrize(
    "malformed",
    [
        f"prose\n{MARKER_START}\nunclosed\n",
        f"prose\n{MARKER_END}\nonly end\n",
        f"{MARKER_END}\nreversed\n{MARKER_START}\n",
        f"{MARKER_START}\na\n{MARKER_START}\nb\n{MARKER_END}\n",
        f"{MARKER_START}\na\n{MARKER_END}\nb\n{MARKER_END}\n",
    ],
)
def test_upsert_rejects_malformed_markers(tmp_path: Path, malformed: str):
    """Malformed markers raise ConfigError and leave the file untouched."""
    agents = tmp_path / "AGENTS.md"
    agents.write_text(malformed, encoding="utf-8")

    with pytest.raises(ConfigError) as excinfo:
        upsert_agents_md(tmp_path)

    assert excinfo.value.exit_code == 2
    assert agents.read_text(encoding="utf-8") == malformed


def test_upsert_preserves_crlf_outside_block(tmp_path: Path):
    """CRLF line endings outside the managed block are preserved."""
    agents = tmp_path / "AGENTS.md"
    agents.write_bytes(b"# Titre \xc3\xa9\r\n\r\nprose\r\n")

    upsert_agents_md(tmp_path)

    raw = agents.read_bytes()
    assert raw.startswith(b"# Titre \xc3\xa9\r\n\r\nprose\r\n")
    body = raw.decode("utf-8")
    assert MARKER_START in body
    # Managed block lines use the file's CRLF endings too.
    assert MARKER_START + "\r\n" in body


def test_upsert_preserves_utf8_user_content(tmp_path: Path):
    """Non-ASCII user prose survives an append unchanged."""
    agents = tmp_path / "AGENTS.md"
    prose = "# プロジェクト\n\n説明です。\n"
    agents.write_text(prose, encoding="utf-8")

    upsert_agents_md(tmp_path)

    content = agents.read_text(encoding="utf-8")
    assert content.startswith(prose)


# --- Skill deployment (FR-2/NFR-2, AC-3) ---


def test_install_agent_skill_deploys_to_default_dir(tmp_path: Path):
    """The bundled SKILL.md lands at .agents/skills/gd-tools/SKILL.md."""
    path = install_agent_skill(tmp_path)

    expected = tmp_path / DEFAULT_SKILL_DIR / "SKILL.md"
    assert path == expected
    assert path.read_bytes() == BUNDLED_SKILL.read_bytes()


def test_install_agent_skill_supports_custom_relative_dir(tmp_path: Path):
    """A custom relative --skill-dir is deployed under the root."""
    path = install_agent_skill(tmp_path, skill_dir="skills/custom")

    assert path == tmp_path / "skills" / "custom" / "SKILL.md"
    assert path.read_bytes() == BUNDLED_SKILL.read_bytes()


def test_install_agent_skill_supports_absolute_inside_dir(tmp_path: Path):
    """An absolute skill dir inside the project root is accepted."""
    custom = tmp_path / "elsewhere" / "skill"

    path = install_agent_skill(tmp_path, skill_dir=custom)

    assert path == custom / "SKILL.md"
    assert path.exists()


def test_install_agent_skill_is_idempotent_without_backup(tmp_path: Path):
    """Re-installing identical content writes nothing and backs up nothing."""
    first = install_agent_skill(tmp_path)

    again = install_agent_skill(tmp_path)

    assert again.read_bytes() == first.read_bytes()
    backups = first.parent / ".backups"
    assert not backups.exists() or not any(backups.iterdir())


def test_install_agent_skill_backs_up_customized_file(tmp_path: Path):
    """A customized SKILL.md is backed up to .backups/ before overwrite."""
    target_dir = tmp_path / DEFAULT_SKILL_DIR
    target_dir.mkdir(parents=True)
    customized = target_dir / "SKILL.md"
    customized.write_text("my own skill\n", encoding="utf-8")

    install_agent_skill(tmp_path)

    backup = target_dir / ".backups" / "SKILL.md.bak"
    assert backup.read_text(encoding="utf-8") == "my own skill\n"
    assert customized.read_bytes() == BUNDLED_SKILL.read_bytes()


@pytest.mark.parametrize(
    "bad_dir",
    [
        "",
        "   ",
        ".",
        "a/..",
        "../outside",
        "a/../../outside",
        "..\\outside",
    ],
)
def test_resolve_skill_dir_rejects_escaping_paths(tmp_path: Path, bad_dir: str):
    """Empty, root, and .. escaping skill dirs raise ConfigError (exit 2)."""
    with pytest.raises(ConfigError) as excinfo:
        resolve_skill_dir(tmp_path, bad_dir)

    assert excinfo.value.exit_code == 2


def test_resolve_skill_dir_rejects_absolute_outside(tmp_path: Path):
    """An absolute skill dir outside the project root is rejected."""
    outside = tmp_path.parent / "outside-skill"

    with pytest.raises(ConfigError) as excinfo:
        resolve_skill_dir(tmp_path, outside)

    assert excinfo.value.exit_code == 2


def test_install_agent_skill_rejects_traversal(tmp_path: Path):
    """install_agent_skill refuses a traversing dir and writes nothing."""
    with pytest.raises(ConfigError):
        install_agent_skill(tmp_path, skill_dir="../outside")

    assert not (tmp_path.parent / "outside").exists()


# --- Combined scaffolding ---


def test_scaffold_agent_onboarding_creates_both_files(tmp_path: Path):
    """scaffold_agent_onboarding returns the AGENTS.md and skill paths."""
    result = scaffold_agent_onboarding(tmp_path)

    assert result["agents_md"] == tmp_path / "AGENTS.md"
    assert result["skill_path"] == (tmp_path / DEFAULT_SKILL_DIR / "SKILL.md")
    assert result["agents_md"].exists()
    assert result["skill_path"].exists()


def test_scaffold_agent_onboarding_is_idempotent(tmp_path: Path):
    """Running the combined scaffolding twice is a no-op the second time."""
    first = scaffold_agent_onboarding(tmp_path)
    agents_bytes = first["agents_md"].read_bytes()
    skill_bytes = first["skill_path"].read_bytes()

    second = scaffold_agent_onboarding(tmp_path)

    assert second == first
    assert second["agents_md"].read_bytes() == agents_bytes
    assert second["skill_path"].read_bytes() == skill_bytes


def test_scaffold_agent_onboarding_rejects_traversal_before_writing(
    tmp_path: Path,
):
    """A bad --skill-dir aborts before AGENTS.md is created or modified."""
    with pytest.raises(ConfigError):
        scaffold_agent_onboarding(tmp_path, skill_dir="../outside")

    assert not (tmp_path / "AGENTS.md").exists()
