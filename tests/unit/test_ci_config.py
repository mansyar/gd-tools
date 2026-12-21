"""Contract tests for CI workflow, action, and pytest defaults.

These tests parse the checked-in GitHub Actions YAML and ``pyproject.toml``
and assert the contracts that keep PR/nightly CI fast and correct:
cached Godot binaries, parallel xdist jobs, parallel E2E/integration
stages, uv-based installs, the trimmed unit matrix, and HTML coverage
opt-in.
"""

from pathlib import Path

import yaml

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python 3.10
    import tomli as tomllib

ROOT = Path(__file__).resolve().parents[2]
ACTION_PATH = ROOT / ".github" / "actions" / "install-godot" / "action.yml"
CI_PATH = ROOT / ".github" / "workflows" / "ci.yml"
NIGHTLY_PATH = ROOT / ".github" / "workflows" / "e2e-nightly.yml"
PYPROJECT_PATH = ROOT / "pyproject.toml"


def _load_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _step_by_id(steps: list[dict], step_id: str) -> dict:
    for step in steps:
        if step.get("id") == step_id:
            return step
    raise AssertionError(f"no step with id {step_id!r}")


def _step_by_uses(steps: list[dict], uses_prefix: str) -> dict:
    for step in steps:
        uses = step.get("uses", "")
        if uses.startswith(uses_prefix):
            return step
    raise AssertionError(f"no step using {uses_prefix!r}")


def _run_text(steps: list[dict]) -> str:
    return "\n".join(str(step.get("run", "")) for step in steps)


def _ci_jobs() -> dict:
    return _load_yaml(CI_PATH)["jobs"]


def _nightly_jobs() -> dict:
    return _load_yaml(NIGHTLY_PATH)["jobs"]


def test_install_godot_action_caches_installed_binary():
    """The shared action restores .godot-bin via actions/cache@v4."""
    steps = _load_yaml(ACTION_PATH)["runs"]["steps"]
    cache_step = _step_by_uses(steps, "actions/cache@v4")

    assert cache_step["with"]["path"] == ".godot-bin"
    assert cache_step["with"]["key"] == (
        "godot-${{ runner.os }}-${{ runner.arch }}-${{ inputs.version }}"
    )
    assert cache_step["id"] == "cache-godot"


def test_install_godot_download_skips_on_valid_cache_hit():
    """Download/extract/sign only runs on cache miss or missing binary."""
    steps = _load_yaml(ACTION_PATH)["runs"]["steps"]
    install_step = _step_by_id(steps, "install")

    condition = install_step["if"]
    assert "steps.cache-godot.outputs.cache-hit != 'true'" in condition
    assert "steps.check-godot.outputs.ready != 'true'" in condition
    assert "||" in condition

    check_step = _step_by_id(steps, "check-godot")
    check_run = check_step["run"]
    assert "GITHUB_WORKSPACE/.godot-bin" in check_run
    assert '-s "$GITHUB_WORKSPACE/.godot-bin/${target_name}"' in check_run
    assert '[ -x "$cached_bin" ]' in check_run
    assert '"$cached_bin" --version' in check_run
    assert check_run.index('"$cached_bin" --version') < check_run.index(
        'echo "ready=true" >> "$GITHUB_OUTPUT"'
    )
    assert 'echo "ready=true" >> "$GITHUB_OUTPUT"' in check_run
    assert 'echo "ready=false" >> "$GITHUB_OUTPUT"' in check_run


def test_install_godot_download_falls_back_for_all_platforms():
    """A miss still downloads, extracts, chmods/signs, and installs."""
    steps = _load_yaml(ACTION_PATH)["runs"]["steps"]
    install_run = _step_by_id(steps, "install")["run"]

    assert "curl -fsSL --retry 3" in install_run
    assert 'rm -f "${install_dir}/${target_name}"' in install_run
    assert install_run.index(
        'rm -f "${install_dir}/${target_name}"'
    ) < install_run.index('cp "$extracted" "${install_dir}/${target_name}"')
    assert "chmod +x" in install_run
    assert "codesign --force --sign -" in install_run
    assert "xattr -dr com.apple.quarantine" in install_run
    assert 'install_dir="$GITHUB_WORKSPACE/.godot-bin"' in install_run
    assert 'cp "$extracted" "${install_dir}/${target_name}"' in install_run


def test_install_godot_exports_and_verifies_on_cache_hit():
    """PATH/GODOT_BIN/godot-bin and version verify run regardless of hit."""
    steps = _load_yaml(ACTION_PATH)["runs"]["steps"]
    configure_step = _step_by_id(steps, "configure")

    assert "if" not in configure_step
    configure_run = configure_step["run"]
    assert 'echo "${install_dir}" >> "$GITHUB_PATH"' in configure_run
    assert 'echo "GODOT_BIN=${godot_bin}" >> "$GITHUB_ENV"' in configure_run
    assert 'echo "godot-bin=${godot_bin}" >> "$GITHUB_OUTPUT"' in configure_run
    assert "cygpath -w" in configure_run
    assert "godot.exe" in configure_run

    verify_steps = [
        step
        for step in steps
        if step.get("run", "").strip() == "godot --version"
    ]
    assert len(verify_steps) == 1
    assert "if" not in verify_steps[0]


def test_e2e_runs_in_parallel_with_integration():
    """E2E no longer waits on integration; both depend only on Stage 1."""
    jobs = _ci_jobs()

    assert jobs["integration"]["needs"] == "lint-format-unit"
    assert jobs["e2e"]["needs"] == "lint-format-unit"
    assert jobs["e2e"]["needs"] != "integration"
    assert "integration" not in str(jobs["e2e"]["needs"])


def test_matrix_unit_excludes_duplicate_ubuntu_python_312_cell():
    """Unit matrix has 8 cells after excluding ubuntu-latest + 3.12."""
    jobs = _ci_jobs()
    matrix = jobs["matrix-unit"]["strategy"]["matrix"]
    assert jobs["matrix-unit"]["strategy"]["fail-fast"] is False

    oses = matrix["os"]
    pythons = matrix["python-version"]
    excludes = matrix.get("exclude", [])

    assert oses == ["ubuntu-latest", "windows-latest", "macos-latest"]
    assert pythons == ["3.10", "3.11", "3.12"]
    assert {
        "os": "ubuntu-latest",
        "python-version": "3.12",
    } in excludes

    cells = [
        (os_name, python)
        for os_name in oses
        for python in pythons
        if not any(
            ex.get("os") == os_name and ex.get("python-version") == python
            for ex in excludes
        )
    ]
    assert len(cells) == 8
    assert ("ubuntu-latest", "3.12") not in cells


def test_every_ci_and_nightly_job_installs_with_uv():
    """All CI and nightly jobs use astral-sh/setup-uv and system uv pip."""
    jobs = list(_ci_jobs().items()) + list(_nightly_jobs().items())
    assert jobs

    for job_name, job in jobs:
        steps = job["steps"]
        uses = [str(step.get("uses", "")) for step in steps]
        assert any(
            item.startswith("astral-sh/setup-uv@") for item in uses
        ), f"{job_name} is missing astral-sh/setup-uv"

        run_text = _run_text(steps)
        assert (
            'uv pip install --system -e ".[dev]"' in run_text
        ), f"{job_name} is missing the uv system install"
        assert "pip install -e" not in run_text.replace("uv pip", "")
        assert job["timeout-minutes"] > 0

        for step in steps:
            if str(step.get("uses", "")).startswith("actions/setup-python@"):
                assert (
                    step.get("with", {}).get("cache") != "pip"
                ), f"{job_name} retains stale cache: pip"


def test_integration_and_e2e_jobs_enable_xdist():
    """Integration runs -n auto; PR smoke and nightly E2E run -n 2."""
    ci_jobs = _ci_jobs()
    integration_steps = ci_jobs["integration"]["steps"]
    integration_runs = [
        str(step.get("run", ""))
        for step in integration_steps
        if "pytest tests/integration/" in str(step.get("run", ""))
    ]
    assert len(integration_runs) == 2
    for command in integration_runs:
        assert "-n auto" in command
        assert command.count("-n auto") == 1

    e2e_runs = [
        str(step.get("run", ""))
        for step in ci_jobs["e2e"]["steps"]
        if "pytest tests/e2e/" in str(step.get("run", ""))
    ]
    assert len(e2e_runs) == 1
    assert "-n 2" in e2e_runs[0]
    assert e2e_runs[0].count("-n 2") == 1

    nightly_jobs = _nightly_jobs()
    nightly_runs = [
        str(step.get("run", ""))
        for step in nightly_jobs["e2e-full"]["steps"]
        if "pytest tests/e2e/" in str(step.get("run", ""))
    ]
    assert len(nightly_runs) == 1
    assert "-n 2" in nightly_runs[0]
    assert nightly_runs[0].count("-n 2") == 1


def test_pyproject_default_addopts_omit_html_coverage():
    """Default pytest addopts keep term-missing but not HTML output."""
    data = tomllib.loads(PYPROJECT_PATH.read_text(encoding="utf-8"))
    addopts = data["tool"]["pytest"]["ini_options"]["addopts"]

    assert "--cov=gd_tools" in addopts
    assert "--cov-branch" in addopts
    assert "--cov-report=term-missing" in addopts
    assert "--cov-report=html" not in addopts


def test_stage1_requests_xml_and_html_coverage_explicitly():
    """Stage 1 opts into HTML/XML reports and still uploads htmlcov/."""
    jobs = _ci_jobs()
    steps = jobs["lint-format-unit"]["steps"]

    unit_runs = [
        str(step.get("run", ""))
        for step in steps
        if "pytest tests/unit/" in str(step.get("run", ""))
    ]
    assert len(unit_runs) == 1
    unit_command = unit_runs[0]

    assert "--cov-report=xml" in unit_command
    assert "--cov-report=html" in unit_command
    assert "-n auto" in unit_command

    upload_steps = [
        step
        for step in steps
        if "actions/upload-artifact" in str(step.get("uses", ""))
        and step.get("with", {}).get("name") == "coverage-reports"
    ]
    assert len(upload_steps) == 1
    upload_path = upload_steps[0]["with"]["path"]
    assert "coverage.xml" in upload_path
    assert "htmlcov/" in upload_path


def test_workflows_retain_read_only_permissions_and_ci_env():
    """Least-privilege permissions and CI env stay set on both workflows."""
    for path in (CI_PATH, NIGHTLY_PATH):
        data = _load_yaml(path)
        assert data["permissions"] == {"contents": "read"}
        assert data["env"] == {"CI": "true"}


def test_godot_matrix_and_artifact_names_are_preserved():
    """Coverage gates and Godot/OS matrices keep their existing shape."""
    jobs = _ci_jobs()
    for job_name in ("integration", "e2e"):
        matrix = jobs[job_name]["strategy"]["matrix"]
        assert matrix["godot-version"] == ["4.5.2", "4.6.1", "4.7.1"]
        assert matrix["os"] == [
            "ubuntu-latest",
            "windows-latest",
            "macos-latest",
        ]
        assert jobs[job_name]["strategy"]["fail-fast"] is False

    nightly = _nightly_jobs()["e2e-full"]["strategy"]["matrix"]
    assert nightly["godot-version"] == ["4.5.2", "4.6.1", "4.7.1"]
    assert nightly["os"] == ["ubuntu-latest", "windows-latest"]

    def _artifact_names(job: dict) -> list[str]:
        return [
            str(step.get("with", {}).get("name", ""))
            for step in job["steps"]
            if str(step.get("uses", "")).startswith("actions/upload-artifact@")
        ]

    assert "junit-results-unit" in _artifact_names(jobs["lint-format-unit"])
    assert (
        "junit-results-${{ matrix.os }}-${{ matrix.python-version }}"
        in _artifact_names(jobs["matrix-unit"])
    )
    assert (
        "junit-results-integration-${{ matrix.godot-version }}-"
        "${{ matrix.os }}" in _artifact_names(jobs["integration"])
    )
    assert (
        "junit-results-e2e-${{ matrix.godot-version }}-${{ matrix.os }}"
        in _artifact_names(jobs["e2e"])
    )
    assert (
        "junit-results-e2e-full-${{ matrix.godot-version }}-${{ matrix.os }}"
        in _artifact_names(_nightly_jobs()["e2e-full"])
    )

    matrix_unit_runs = [
        str(step.get("run", ""))
        for step in jobs["matrix-unit"]["steps"]
        if "pytest tests/unit/" in str(step.get("run", ""))
    ]
    assert len(matrix_unit_runs) == 1
    assert "-n auto" in matrix_unit_runs[0]

    data = tomllib.loads(PYPROJECT_PATH.read_text(encoding="utf-8"))
    assert data["tool"]["coverage"]["report"]["fail_under"] >= 80
