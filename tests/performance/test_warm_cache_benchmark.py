"""Opt-in warm-cache benchmarks for the hash-first tool caches.

Run with ``GD_TOOLS_RUN_BENCHMARK=1 pytest tests/performance``. These
benchmarks populate each cache with a cold run and then measure repeated
warm runs that must serve cached results. No Godot binary is required:
the plan, lint, and format caches are pure Python and live under
``.gd-tools/`` (or an explicit cache root).
"""

import json
import os
import sqlite3
import statistics
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from gd_tools.config import GdToolsConfig
from gd_tools.coverage.plan_generator import (
    generate_plan_cached,
    write_plan_json,
)

pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(
        os.environ.get("GD_TOOLS_RUN_BENCHMARK") != "1",
        reason="set GD_TOOLS_RUN_BENCHMARK=1 to run warm-cache benchmarks",
    ),
]

FILE_COUNT = int(os.environ.get("GD_TOOLS_BENCHMARK_FILES", "100"))
ITERATIONS = int(os.environ.get("GD_TOOLS_BENCHMARK_ITERATIONS", "3"))


def _project(tmp_path: Path) -> Path:
    """Create a project with enough GDScript files to measure caching."""
    project = tmp_path / "project"
    scripts = project / "scripts"
    scripts.mkdir(parents=True)
    for index in range(FILE_COUNT):
        (scripts / f"script_{index:03d}.gd").write_text(
            "extends Node\n\n\n"
            "func compute(value: int) -> int:\n"
            f"    var result: int = {index}\n"
            "    for item in range(value):\n"
            "        result += item * 2\n"
            "    return result\n",
            encoding="utf-8",
        )
    return project


def _timed(call: Callable[[], Any]) -> tuple[float, Any]:
    """Return ``(elapsed_seconds, result)`` for ``call``."""
    started = time.perf_counter()
    result = call()
    return time.perf_counter() - started, result


def _assert_sqlite_cache_populated(cache_dir: Path) -> None:
    """Assert the store holds one row per file and no legacy JSON entries."""
    db_path = cache_dir / "cache.sqlite3"
    assert db_path.exists(), f"missing SQLite cache at {db_path}"
    assert list(cache_dir.glob("*.json")) == []
    with sqlite3.connect(db_path) as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM cache_entries"
        ).fetchone()[0]
    assert count == FILE_COUNT


def _report(
    label: str,
    record_property: Callable[[str, Any], None],
    cold: float,
    warm_times: list[float],
) -> float:
    """Record and print cold/warm timings; return the warm median."""
    warm_median = statistics.median(warm_times)
    ratio = warm_median / cold if cold else float("inf")
    record_property(f"{label}_cold_seconds", cold)
    record_property(f"{label}_warm_median_seconds", warm_median)
    record_property(f"{label}_warm_to_cold_ratio", ratio)
    print(
        f"{label} warm-cache benchmark:",
        json.dumps(
            {
                "file_count": FILE_COUNT,
                "cold_seconds": cold,
                "warm_seconds": warm_times,
                "warm_median_seconds": warm_median,
                "warm_to_cold_ratio": ratio,
            },
            sort_keys=True,
        ),
    )
    return warm_median


def test_plan_cache_warm_runs_are_faster(tmp_path, record_property) -> None:
    """A repeat coverage-plan run reuses the hash-verified sidecar."""
    project = _project(tmp_path)
    cache_path = project / ".gd-tools" / "coverage" / "plan.json"
    cache_path.parent.mkdir(parents=True)

    cold, (cold_plan, cold_status) = _timed(
        lambda: generate_plan_cached(
            str(project), cache_path=str(cache_path), use_cache=False
        )
    )
    assert not cold_status.hit
    # generate_plan_cached owns the sidecar; callers persist the plan JSON.
    write_plan_json(cold_plan, str(cache_path))

    warm_times: list[float] = []
    hits = 0
    # A cache hit must not parse any source file (NFR-3).
    with patch(
        "gd_tools.coverage.plan_generator.parse_gdscript",
        side_effect=AssertionError("plan cache miss: parse_gdscript called"),
    ):
        for _ in range(ITERATIONS):
            elapsed, (_, status) = _timed(
                lambda: generate_plan_cached(
                    str(project), cache_path=str(cache_path)
                )
            )
            warm_times.append(elapsed)
            hits += int(status.hit)

    warm_median = _report("plan_cache", record_property, cold, warm_times)
    assert (project / ".gd-tools" / "coverage" / "plan.meta.json").exists()
    assert (
        hits == ITERATIONS
    ), f"not every warm plan run hit the cache: {hits}/{ITERATIONS}"
    assert warm_median < cold, (
        f"warm plan run ({warm_median:.3f}s) was not faster than cold "
        f"({cold:.3f}s)"
    )


def test_lint_cache_warm_runs_serve_cached_results(
    tmp_path, record_property
) -> None:
    """A warm lint run serves every file from its per-file cache entry."""
    pytest.importorskip("gdtoolkit")
    from gd_tools.lint_runner import run_lint

    project = _project(tmp_path)
    cache_dir = project / ".gd-tools" / "cache" / "lint"
    config = GdToolsConfig()

    cold, _ = _timed(
        lambda: run_lint(
            config,
            [str(project)],
            jobs=1,
            use_cache=False,
            cache_dir=cache_dir,
        )
    )
    _assert_sqlite_cache_populated(cache_dir)

    warm_times: list[float] = []
    # A cache miss would call gdlint; the sentinel must never run.
    with patch(
        "gd_tools.lint_runner.lint_code",
        side_effect=AssertionError("lint cache miss"),
    ):
        for _ in range(ITERATIONS):
            elapsed, _ = _timed(
                lambda: run_lint(
                    config,
                    [str(project)],
                    jobs=1,
                    use_cache=True,
                    cache_dir=cache_dir,
                )
            )
            warm_times.append(elapsed)

    warm_median = _report("lint_cache", record_property, cold, warm_times)
    assert warm_median < cold, (
        f"warm lint run ({warm_median:.3f}s) was not faster than cold "
        f"({cold:.3f}s)"
    )


def test_format_cache_warm_runs_serve_cached_results(
    tmp_path, record_property
) -> None:
    """A warm format check serves clean verdicts from the cache."""
    pytest.importorskip("gdtoolkit")
    from gdtoolkit.formatter import format_code

    from gd_tools.format_runner import run_format

    project = _project(tmp_path)
    # Only already-clean files get a cache entry; canonicalize the fixture
    # with the same formatter settings the runner uses.
    for gd_file in project.rglob("*.gd"):
        code = gd_file.read_text(encoding="utf-8")
        gd_file.write_text(
            format_code(code, max_line_length=100), encoding="utf-8"
        )

    cache_dir = project / ".gd-tools" / "cache" / "format"
    config = GdToolsConfig()

    cold, _ = _timed(
        lambda: run_format(
            config,
            [str(project)],
            check=True,
            jobs=1,
            use_cache=False,
            cache_dir=cache_dir,
        )
    )
    _assert_sqlite_cache_populated(cache_dir)

    warm_times: list[float] = []
    # A cache miss would call gdformat; the sentinel must never run.
    with patch(
        "gd_tools.format_runner.format_code",
        side_effect=AssertionError("format cache miss"),
    ):
        for _ in range(ITERATIONS):
            elapsed, _ = _timed(
                lambda: run_format(
                    config,
                    [str(project)],
                    check=True,
                    jobs=1,
                    use_cache=True,
                    cache_dir=cache_dir,
                )
            )
            warm_times.append(elapsed)

    _report("format_cache", record_property, cold, warm_times)


def test_many_tiny_files_cold_skip_pool_and_warm_serve_cache(
    tmp_path, record_property
) -> None:
    """Many tiny files stay in-process cold; warm runs skip the pool too."""
    pytest.importorskip("gdtoolkit")
    from gdtoolkit.formatter import format_code

    from gd_tools.format_runner import run_format
    from gd_tools.lint_runner import run_lint

    project = _project(tmp_path)
    for gd_file in project.rglob("*.gd"):
        code = gd_file.read_text(encoding="utf-8")
        gd_file.write_text(
            format_code(code, max_line_length=100), encoding="utf-8"
        )

    config = GdToolsConfig()
    lint_cache = project / ".gd-tools" / "cache" / "lint"
    format_cache = project / ".gd-tools" / "cache" / "format"

    with patch(
        "gd_tools.lint_runner.ProcessPoolExecutor",
        side_effect=AssertionError("tiny lint cold spawned process workers"),
    ):
        lint_cold, _ = _timed(
            lambda: run_lint(
                config,
                [str(project)],
                jobs=4,
                use_cache=False,
                cache_dir=lint_cache,
            )
        )
    with patch(
        "gd_tools.format_runner.ProcessPoolExecutor",
        side_effect=AssertionError("tiny format cold spawned process workers"),
    ):
        format_cold, _ = _timed(
            lambda: run_format(
                config,
                [str(project)],
                check=True,
                jobs=4,
                use_cache=False,
                cache_dir=format_cache,
            )
        )
    _assert_sqlite_cache_populated(lint_cache)
    _assert_sqlite_cache_populated(format_cache)

    lint_warm_times: list[float] = []
    with patch(
        "gd_tools.lint_runner.ProcessPoolExecutor",
        side_effect=AssertionError("warm lint spawned process workers"),
    ):
        for _ in range(ITERATIONS):
            elapsed, _ = _timed(
                lambda: run_lint(
                    config,
                    [str(project)],
                    jobs=4,
                    use_cache=True,
                    cache_dir=lint_cache,
                )
            )
            lint_warm_times.append(elapsed)

    format_warm_times: list[float] = []
    with patch(
        "gd_tools.format_runner.ProcessPoolExecutor",
        side_effect=AssertionError("warm format spawned process workers"),
    ):
        for _ in range(ITERATIONS):
            elapsed, _ = _timed(
                lambda: run_format(
                    config,
                    [str(project)],
                    check=True,
                    jobs=4,
                    use_cache=True,
                    cache_dir=format_cache,
                )
            )
            format_warm_times.append(elapsed)

    lint_warm_median = _report(
        "tiny_lint_cache", record_property, lint_cold, lint_warm_times
    )
    format_warm_median = _report(
        "tiny_format_cache",
        record_property,
        format_cold,
        format_warm_times,
    )
    assert lint_warm_median < lint_cold, (
        f"warm lint ({lint_warm_median:.3f}s) was not faster than cold "
        f"({lint_cold:.3f}s)"
    )
    assert format_warm_median < format_cold, (
        f"warm format ({format_warm_median:.3f}s) was not faster than cold "
        f"({format_cold:.3f}s)"
    )
