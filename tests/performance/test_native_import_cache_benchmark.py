"""Opt-in import-cache benchmarks: stat hits and edit/test import stages.

Run with ``GD_TOOLS_RUN_BENCHMARK=1 pytest tests/performance``. The
benchmarks cover:

- cold vs warm CLI test runs that populate and hit the import cache (6-suite
  fixture, 3 warm iterations);
- synthetic key computation comparing full-content hashing with the
  persisted ``(mtime_ns, size)`` fast-stat hit path (``project.godot`` plus
  ``src/player.gd`` and 64 x 2 MiB assets = 66 files / 134,217,728 asset
  bytes, 3 cold samples and 6 warm samples, digest-call counts asserted); and
- the edit-test import stage: body/comment-only script edits keep the
  import cache hit, declaration edits invalidate it, and ``--no-cache``
  forces a fresh import while suites still run.

Like the other benchmarks it is excluded from the default suite because
process-spawn-heavy timings are noisy on shared CI workers. Only deterministic
invariants (cache-hit counts, digest-call counts, and hit/miss/bypass flags)
are asserted; wall-clock medians are reported as evidence only.
"""

import json
import os
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import patch

import pytest

from gd_tools.native_test import import_cache
from gd_tools.native_test.import_cache import compute_import_cache_key

pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(
        os.environ.get("GD_TOOLS_RUN_BENCHMARK") != "1",
        reason="set GD_TOOLS_RUN_BENCHMARK=1 to run the performance benchmark",
    ),
    pytest.mark.usefixtures("godot_bin"),
]

SUITE_COUNT = 6
SRC_DIR = Path(__file__).resolve().parents[2] / "src"
NATIVE_FIXTURE = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "projects"
    / "native_test_project"
)
NATIVE_ADDON = SRC_DIR / "gd_tools" / "addons" / "gd-tools-test"
COVERAGE_CORE = (
    SRC_DIR / "gd_tools" / "addons" / "gd-tools-coverage" / "coverage_core.gd"
)
_STAT_FILE_COUNT = int(os.environ.get("GD_TOOLS_IMPORT_STAT_FILES", "64"))
_STAT_FILE_BYTES = int(
    os.environ.get("GD_TOOLS_IMPORT_STAT_FILE_BYTES", "2097152")
)


def _cli_command() -> list[str]:
    """Run this checkout's package, falling back to an installed CLI."""
    if (SRC_DIR / "gd_tools").is_dir():
        return [sys.executable, "-m", "gd_tools"]
    bin_dir = Path(sys.executable).parent
    for name in ("gd-tools.exe", "gd-tools"):
        candidate = bin_dir / name
        if candidate.exists():
            return [str(candidate)]
    return [sys.executable, "-m", "gd_tools"]


def _environment(godot_bin: str) -> dict[str, str]:
    env = os.environ.copy()
    env.update(
        {
            "GODOT_BIN": godot_bin,
            "GD_TOOLS_NO_UPDATE_CHECK": "1",
            "PYTHONIOENCODING": "utf-8",
        }
    )
    inherited_pythonpath = env.get("PYTHONPATH")
    env["PYTHONPATH"] = (
        f"{SRC_DIR}{os.pathsep}{inherited_pythonpath}"
        if inherited_pythonpath
        else str(SRC_DIR)
    )
    return env


@pytest.fixture()
def benchmark_project(tmp_path, godot_bin) -> Path:
    """Prepare a native fixture project with several passing suites."""
    project = tmp_path / "native_test_project"
    shutil.copytree(NATIVE_FIXTURE, project)
    shutil.copytree(NATIVE_ADDON, project / "addons" / "gd-tools-test")
    coverage_addon = project / "addons" / "gd-tools-coverage"
    coverage_addon.mkdir(parents=True, exist_ok=True)
    shutil.copy2(COVERAGE_CORE, coverage_addon / "coverage_core.gd")
    shutil.rmtree(project / "test")
    (project / "test").mkdir()
    for index in range(SUITE_COUNT):
        (project / "test" / f"bench_{index}_suite.gd").write_text(
            "extends GdToolsTest\n\n\n"
            "func test_passes() -> void:\n"
            "    assert_true(true)\n",
            encoding="utf-8",
        )
    return project


def _run_test(
    project: Path, godot_bin: str, *extra_args: str
) -> tuple[float, str]:
    started = time.perf_counter()
    result = subprocess.run(
        [
            *_cli_command(),
            "--verbose",
            "test",
            "--no-exit-code",
            *extra_args,
        ],
        cwd=project,
        env=_environment(godot_bin),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=300,
    )
    elapsed = time.perf_counter() - started
    assert result.returncode == 0, result.stdout + result.stderr
    return elapsed, result.stdout


def _assert_suites_passed(stdout: str) -> None:
    assert "test(s) passed" in stdout, stdout


def _build_stat_project(root: Path) -> tuple[int, int]:
    """Create a synthetic project with many binary import assets.

    Returns:
        ``(expected_inputs, asset_bytes)`` where ``expected_inputs`` is
        every file the cache key digests (assets, scripts, project file).
    """
    (root / "src").mkdir(parents=True, exist_ok=True)
    (root / "assets").mkdir(parents=True, exist_ok=True)
    (root / "project.godot").write_text("[application]\n", encoding="utf-8")
    (root / "src" / "player.gd").write_text(
        "class_name StatPlayer\nextends Node\n"
        "func _ready() -> void:\n\tpass\n",
        encoding="utf-8",
    )
    block = b"import-payload\x00\x01\x02\x03" * 4096
    repeats = (_STAT_FILE_BYTES // len(block)) + 1
    payload = (block * repeats)[:_STAT_FILE_BYTES]
    asset_bytes = 0
    for index in range(_STAT_FILE_COUNT):
        asset = root / "assets" / f"texture_{index:04d}.png"
        asset.write_bytes(payload)
        asset_bytes += len(payload)
    return _STAT_FILE_COUNT + 2, asset_bytes


def test_import_cache_speedup(benchmark_project, godot_bin, record_property):
    """A warm run is faster and spawns no import process."""
    cold, _ = _run_test(benchmark_project, godot_bin)

    warm_times: list[float] = []
    cache_hits = 0
    iterations = int(os.environ.get("GD_TOOLS_BENCHMARK_ITERATIONS", "3"))
    for _ in range(iterations):
        elapsed, stdout = _run_test(benchmark_project, godot_bin)
        warm_times.append(elapsed)
        if "Import cache hit" in stdout:
            cache_hits += 1

    warm_median = statistics.median(warm_times)
    ratio = warm_median / cold if cold else float("inf")
    record_property("suite_count", SUITE_COUNT)
    record_property("cold_seconds", cold)
    record_property("warm_median_seconds", warm_median)
    record_property("warm_to_cold_ratio", ratio)
    print(
        "import cache benchmark:",
        json.dumps(
            {
                "suite_count": SUITE_COUNT,
                "cold_seconds": cold,
                "warm_seconds": warm_times,
                "warm_median_seconds": warm_median,
                "warm_to_cold_ratio": ratio,
            },
            sort_keys=True,
        ),
    )

    # Timing is reported as evidence only: the deterministic assertion is the
    # cache-hit count, so a loaded CI machine cannot turn a noisy timing
    # comparison into a false failure.
    assert cache_hits == iterations, (
        "not every warm run skipped the import via the cache; hits="
        f"{cache_hits}/{iterations}"
    )


def test_fast_stat_index_skips_hashing(tmp_path, record_property):
    """Warm key computation reuses stat hits instead of hashing files."""
    project = tmp_path / "stat_project"
    file_count, asset_bytes = _build_stat_project(project)
    iterations = max(
        int(os.environ.get("GD_TOOLS_BENCHMARK_ITERATIONS", "3")), 1
    )

    cold_times: list[float] = []
    cold_calls = 0
    keys: set[str] = set()
    for iteration in range(iterations):
        cache_dir = tmp_path / f"cold-cache-{iteration}"
        with patch.object(
            import_cache, "_digest_file", wraps=import_cache._digest_file
        ) as digest:
            started = time.perf_counter()
            key = compute_import_cache_key(
                project, godot_version="4.5.2", cache_dir=cache_dir
            )
            cold_times.append(time.perf_counter() - started)
        if iteration == 0:
            cold_calls = digest.call_count
        keys.add(key)

    warm_cache = tmp_path / "warm-cache"
    keys.add(
        compute_import_cache_key(
            project, godot_version="4.5.2", cache_dir=warm_cache
        )
    )
    warm_times: list[float] = []
    with patch.object(
        import_cache, "_digest_file", wraps=import_cache._digest_file
    ) as warm_digest:
        for _ in range(iterations * 2):
            started = time.perf_counter()
            keys.add(
                compute_import_cache_key(
                    project, godot_version="4.5.2", cache_dir=warm_cache
                )
            )
            warm_times.append(time.perf_counter() - started)
        warm_calls = warm_digest.call_count

    cold_median = statistics.median(cold_times)
    warm_median = statistics.median(warm_times)
    speedup = cold_median / warm_median if warm_median else float("inf")
    record_property("stat_file_count", file_count)
    record_property("stat_asset_bytes", asset_bytes)
    record_property("cold_full_hash_seconds", cold_median)
    record_property("warm_stat_hit_seconds", warm_median)
    record_property("stat_hit_speedup", speedup)
    record_property("warm_digest_calls", warm_calls)
    print(
        "fast-stat index benchmark:",
        json.dumps(
            {
                "file_count": file_count,
                "asset_bytes": asset_bytes,
                "cold_full_hash_seconds": cold_median,
                "cold_seconds": cold_times,
                "warm_stat_hit_seconds": warm_median,
                "warm_seconds": warm_times,
                "stat_hit_speedup": speedup,
                "cold_digest_calls": cold_calls,
                "warm_digest_calls": warm_calls,
            },
            sort_keys=True,
        ),
    )

    assert len(keys) == 1, "cold and warm keys diverged"
    assert cold_calls == file_count
    assert warm_calls == 0


def test_edit_test_import_stage_pipeline(
    benchmark_project, godot_bin, record_property
):
    """Import decisions across warm, body-edit, declaration-edit, no-cache."""
    cold_seconds, cold_stdout = _run_test(benchmark_project, godot_bin)
    assert "Import cache hit" not in cold_stdout
    assert "Import cache miss" in cold_stdout
    _assert_suites_passed(cold_stdout)

    warm_seconds, warm_stdout = _run_test(benchmark_project, godot_bin)
    assert "Import cache hit" in warm_stdout
    _assert_suites_passed(warm_stdout)

    suite_path = benchmark_project / "test" / "bench_0_suite.gd"
    original = suite_path.read_text(encoding="utf-8")
    suite_path.write_text(
        original
        + "# body/comment-only edit-test change\n"
        + "# second comment line\n",
        encoding="utf-8",
    )
    body_seconds, body_stdout = _run_test(benchmark_project, godot_bin)
    body_hit = "Import cache hit" in body_stdout
    assert body_hit, body_stdout
    _assert_suites_passed(body_stdout)

    suite_path.write_text(
        "class_name BenchEditSuite\n" + original, encoding="utf-8"
    )
    declaration_seconds, declaration_stdout = _run_test(
        benchmark_project, godot_bin
    )
    declaration_miss = (
        "Import cache miss" in declaration_stdout
        and "Import cache hit" not in declaration_stdout
    )
    assert declaration_miss, declaration_stdout
    _assert_suites_passed(declaration_stdout)

    settled_seconds, settled_stdout = _run_test(benchmark_project, godot_bin)
    assert "Import cache hit" in settled_stdout
    _assert_suites_passed(settled_stdout)

    no_cache_seconds, no_cache_stdout = _run_test(
        benchmark_project, godot_bin, "--no-cache"
    )
    no_cache_bypassed = (
        "Import cache hit" not in no_cache_stdout
        and "Import cache miss" not in no_cache_stdout
    )
    assert no_cache_bypassed, no_cache_stdout
    _assert_suites_passed(no_cache_stdout)

    metrics = {
        "suite_count": SUITE_COUNT,
        "cold_seconds": cold_seconds,
        "warm_seconds": warm_seconds,
        "body_edit_seconds": body_seconds,
        "body_edit_import_hit": body_hit,
        "declaration_edit_seconds": declaration_seconds,
        "declaration_edit_import_miss": declaration_miss,
        "settled_seconds": settled_seconds,
        "no_cache_seconds": no_cache_seconds,
        "no_cache_bypassed": no_cache_bypassed,
    }
    for name, value in metrics.items():
        record_property(name, value)
    print(
        "edit-test import stage benchmark:",
        json.dumps(metrics, sort_keys=True),
    )
