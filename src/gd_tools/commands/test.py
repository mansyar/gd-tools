"""The ``test`` command: run GDScript tests with the native runtime."""

import os
from dataclasses import asdict

import click

from ..addon_check import check_coverage_addon_gate
from ..config import ConfigError, load_config
from ..coverage import reporter
from ..errors import (
    CoverageThresholdError,
    GdToolsError,
    TestFailureError,
)
from ..json_envelope import capture_error, set_data_payload
from ..native_test.command import run_native_test_command
from ..output import set_compact_mode
from ..test_results import build_compact_failures
from ..watch.session import run_watch_mode
from .test_validation import FlagState, RuleStage, validate_test_flags


def _result_payload(result, *, status: str | None = None) -> dict:
    """Build a JSON-safe payload from a :class:`TestResult`."""
    failed = getattr(result, "failed", 0)
    return {
        "status": status or ("failed" if failed else "passed"),
        "total": result.total,
        "passed": result.passed,
        "failed": failed,
        "skipped": result.skipped,
        "duration": result.duration,
        "junit_xml_path": (
            str(result.junit_xml_path) if result.junit_xml_path else None
        ),
        "coverage_data_path": (
            str(result.coverage_data_path)
            if result.coverage_data_path
            else None
        ),
        "artifact_index_path": (
            str(result.artifact_index_path)
            if result.artifact_index_path
            else None
        ),
        "failures": build_compact_failures(
            getattr(result, "test_details", None) or []
        ),
    }


def _threshold_payload(error: CoverageThresholdError) -> dict:
    """Build the payload for a coverage-threshold failure after a run.

    The error carries both the aggregated :class:`TestResult` and the
    :class:`ReportResult` computed before the threshold check failed, so a
    gated run still reports its totals and coverage details.

    Args:
        error: The threshold error re-raised by the native runner.

    Returns:
        A JSON-safe payload with the test breakdown and coverage details.
    """
    result = getattr(error, "result", None)
    payload = (
        _result_payload(result, status="failed")
        if result is not None
        else _error_payload("failed")
    )
    report = getattr(error, "report_result", None)
    summary = getattr(report, "summary", None)
    payload["coverage"] = {
        "status": "failed",
        "output_path": (
            str(report.output_path) if report is not None else None
        ),
        "summary": asdict(summary) if summary is not None else {},
        "uncovered": reporter.build_uncovered_summaries(
            getattr(report, "file_summaries", None) or []
        ),
    }
    return payload


def _error_payload(status: str) -> dict:
    """Build a payload for exits that happen before a run completes."""
    return {
        "status": status,
        "total": 0,
        "passed": 0,
        "failed": 0,
        "skipped": 0,
        "duration": 0.0,
        "failures": [],
    }


def _reject_legacy_runtime(source: str) -> None:
    """Reject the removed GUT runtime option with migration guidance."""
    click.echo(
        f"Error: GUT runtime support was removed in v0.6.0 ({source}). "
        "The native runtime is the default. Run `gd-tools migrate` or see "
        "docs/gut-migration.md.",
        err=True,
    )
    set_data_payload(_error_payload("error"))
    ctx = click.get_current_context()
    ctx.exit(2)


def _validate_parallel(
    ctx: click.Context,
    param: click.Parameter,
    value: int | None,
) -> int | None:
    """Validate the --parallel worker count range (1-32)."""
    if value is None:
        return None
    if not 1 <= value <= 32:
        raise click.BadParameter(
            "must be an integer between 1 and 32.",
            ctx=ctx,
            param=param,
        )
    return value


def _validate_durations(
    ctx: click.Context,
    param: click.Parameter,
    value: int | None,
) -> int | None:
    """Validate the --durations count (a non-negative integer)."""
    if value is None:
        return None
    if value < 0:
        raise click.BadParameter(
            "must be a non-negative integer (0 shows all tests).",
            ctx=ctx,
            param=param,
        )
    return value


def _validate_shard(
    ctx: click.Context,
    param: click.Parameter,
    value: str | None,
) -> tuple[int, int] | None:
    """Validate the --shard K/N flag (1-based, 1 <= K <= N)."""
    if value is None:
        return None
    parts = value.split("/")
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise click.BadParameter(
            "must be of the form K/N (e.g. --shard 2/4).",
            ctx=ctx,
            param=param,
        )
    try:
        k, n = int(parts[0]), int(parts[1])
    except ValueError:
        raise click.BadParameter(
            "must be of the form K/N with integer parts (e.g. --shard 2/4).",
            ctx=ctx,
            param=param,
        ) from None
    if n < 1 or k < 1 or k > n:
        raise click.BadParameter(
            "requires 1 <= K <= N (e.g. --shard 2/4).",
            ctx=ctx,
            param=param,
        )
    return (k, n)


@click.command()
@click.argument("paths", nargs=-1)
@click.option(
    "--runtime",
    type=click.Choice(["native", "gut"]),
    default=None,
    help="Select the test runtime (default: native). 'gut' was removed in "
    "v0.6.0; see docs/gut-migration.md.",
)
@click.option(
    "--parallel",
    type=click.INT,
    is_flag=False,
    flag_value="4",
    default=None,
    callback=_validate_parallel,
    help="Cap concurrent Godot worker processes at N (1-32). Compatible "
    "headless unit suites are batched by default; default workers are "
    "min(cpu_count, ceil(suites / batch_size)). Bare --parallel defaults to "
    "4 workers; --parallel 1 runs one worker that may still batch suites.",
)
@click.option(
    "--durations",
    type=click.INT,
    is_flag=False,
    flag_value="10",
    default=None,
    callback=_validate_durations,
    help="Report the N slowest tests after the run. Bare --durations "
    "defaults to 10; --durations 0 lists every test. Omit to disable.",
)
@click.option("--coverage", is_flag=True, help="Generate coverage report.")
@click.option("--min", type=int, help="Minimum coverage threshold.")
@click.option(
    "--min-branch",
    type=int,
    help="Minimum branch coverage threshold.",
)
@click.option("--suite", help="Specify which test suite to run.")
@click.option("--test", help="Specify which test to run.")
@click.option(
    "--tag",
    "tags",
    multiple=True,
    help="Run native suites matching this class tag (repeatable).",
)
@click.option(
    "--test-timeout",
    type=float,
    help="Per-test timeout in seconds for native tests.",
)
@click.option("--junit-xml", help="Path to write JUnit XML report.")
@click.option(
    "--no-exit-code",
    is_flag=True,
    help="Don't exit with non-zero on test failure.",
)
@click.option(
    "--timeout",
    type=int,
    help="Timeout in seconds for the test run.",
)
@click.option(
    "--show-uncovered",
    is_flag=True,
    help="Show uncovered lines and branches when coverage is below 100%.",
)
@click.option(
    "--no-cache",
    is_flag=True,
    help="Bypass caching: regenerate the coverage plan and re-run the "
    "integration preflight instead of serving cached results.",
)
@click.option(
    "--watch",
    is_flag=True,
    help="Watch .gd, .tscn, .tres and project.godot files (including "
    "atomic-save moves) and re-run the dependency-graph selected affected "
    "suites on change; interactive TTY keys: a=run all, f=rerun failed, "
    "r/Enter=rerun last, q=quit (native runtime only).",
)
@click.option(
    "--changed",
    is_flag=True,
    help="Run only suites selected from git-changed files (uncommitted vs "
    "HEAD) through the static GDScript/scene/resource dependency graph: "
    "editing a helper, scene, or .tres resource runs every transitively "
    "dependent suite. Root global config (project.godot, gd-tools.toml) "
    "runs all suites; non-runtime changes are ignored, and a genuinely "
    "unmapped runtime file falls back to the full suite.",
)
@click.option(
    "--base",
    help="With --changed: diff from merge-base of this ref and HEAD "
    "instead of the working tree (for CI on pull requests).",
)
@click.option(
    "--snapshot-check",
    is_flag=True,
    help="Fail missing snapshots instead of writing them on first sight. "
    "Implied by CI=true; mutually exclusive with --snapshot-update.",
)
@click.option(
    "--snapshot-update",
    is_flag=True,
    help="Rewrite mismatched and malformed snapshots with the rendered "
    "output instead of failing their tests.",
)
@click.option(
    "--exitfirst",
    "-x",
    is_flag=True,
    default=False,
    help="Stop dispatching new batches after the first failing suite "
    "result. In-flight batches finish; unstarted suites are skipped.",
)
@click.option(
    "--shard",
    default=None,
    callback=_validate_shard,
    help="Run only shard K of N suites: suite i of the plan order goes to "
    "shard (i %% N) + 1. For CI matrix splitting, e.g. --shard 2/4.",
)
@click.option(
    "--random-order/--no-random-order",
    is_flag=True,
    default=None,
    help="Shuffle the execution order of suites and of the test methods "
    "within each suite. Off unless [test] random_order enables it; "
    "--no-random-order restores the discovery order for one run.",
)
@click.option(
    "--seed",
    type=click.IntRange(min=0),
    default=None,
    help="Shuffle seed for --random-order; passing it implies the flag. "
    "Omit to generate a fresh seed per run. Replay a reported seed to "
    "reproduce its order.",
)
@click.option(
    "--strict-orphans/--no-strict-orphans",
    is_flag=True,
    default=None,
    help="Fail tests that leak orphan nodes instead of warning. Off "
    "unless [test] strict_orphans enables it; --no-strict-orphans "
    "restores warning-only mode for one run.",
)
@click.option(
    "--isolate",
    type=click.Choice(["suite"]),
    default=None,
    help="Run every suite in its own Godot worker process (--isolate=suite), "
    "disabling default batching of compatible headless unit suites.",
)
@click.option(
    "--compact",
    is_flag=True,
    help="Print one short line per failing test instead of the verbose "
    "failure dump and Godot process output.",
)
def test(
    paths,
    runtime,
    parallel,
    durations,
    coverage,
    min,
    min_branch,
    suite,
    test,
    tags,
    test_timeout,
    junit_xml,
    no_exit_code,
    timeout,
    show_uncovered,
    no_cache,
    watch,
    changed,
    base,
    snapshot_check,
    snapshot_update,
    exitfirst,
    shard,
    random_order,
    seed,
    strict_orphans,
    isolate,
    compact,
):
    """Run GDScript tests with the native runtime.

    The GUT compatibility bridge was removed in v0.6.0; ``--runtime gut``
    and ``test.runtime = "gut"`` are rejected (see docs/gut-migration.md).
    """
    set_compact_mode(compact)
    if runtime == "gut":
        _reject_legacy_runtime("--runtime gut")
    flags = FlagState(
        paths=tuple(paths),
        coverage=coverage,
        min=min,
        show_uncovered=show_uncovered,
        watch=watch,
        changed=changed,
        base=base,
        shard=shard,
        snapshot_check=snapshot_check,
        snapshot_update=snapshot_update,
    )
    validate_test_flags(flags, stage=RuleStage.PRE_CONFIG)
    try:
        config = load_config()
    except ConfigError as e:
        capture_error(e)
        click.echo(f"Error: {e}", err=True)
        set_data_payload(_error_payload("error"))
        ctx = click.get_current_context()
        ctx.exit(2)

    validate_test_flags(flags, stage=RuleStage.POST_CONFIG)

    selected_runtime = runtime
    if selected_runtime is None:
        selected_runtime = getattr(config.test, "runtime", "native")
    if selected_runtime == "gut":
        _reject_legacy_runtime('test.runtime = "gut" in gd-tools.toml')
    if selected_runtime not in {"native", "gut"}:
        selected_runtime = "native"

    effective_parallel = (
        parallel if parallel is not None else config.test.parallel
    )
    effective_durations = (
        durations if durations is not None else config.test.durations
    )
    effective_seed = seed if seed is not None else config.test.seed
    if random_order is None:
        # Opt-in either way: a flag, a configured random_order, or a
        # configured seed all turn ordering on. Neither turns it off.
        effective_random_order = bool(
            config.test.random_order or effective_seed is not None
        )
    else:
        effective_random_order = random_order
    effective_strict_orphans = (
        strict_orphans
        if strict_orphans is not None
        else config.test.strict_orphans
    )
    # Check mode is opt-in, but CI runs opt in automatically so a missing
    # snapshot fails instead of silently being written (FR-5). Update mode
    # always wins so --snapshot-update works unchanged in CI.
    effective_snapshot_check = bool(
        snapshot_check
        or config.test.snapshot_check
        or os.environ.get("CI", "").strip().lower() == "true"
    )
    if snapshot_update:
        effective_snapshot_check = False

    validate_test_flags(flags, stage=RuleStage.PRE_DISPATCH)

    if coverage:
        refusal = check_coverage_addon_gate()
        if refusal is not None:
            click.echo(refusal, err=True)
            set_data_payload(_error_payload("error"))
            ctx = click.get_current_context()
            ctx.exit(2)

    try:
        if watch:
            set_data_payload({**_error_payload("watch"), "watch": True})
            ctx = click.get_current_context()
            ctx.exit(
                run_watch_mode(
                    config=config,
                    coverage=coverage,
                    min_percent=min,
                    min_branch_percent=min_branch,
                    suite=suite,
                    test_name=test,
                    junit_xml=junit_xml,
                    timeout=timeout,
                    tags=tags,
                    test_timeout=test_timeout,
                    show_uncovered=show_uncovered,
                    no_cache=no_cache,
                    parallel=effective_parallel,
                    durations=effective_durations,
                    snapshot_check=effective_snapshot_check,
                    snapshot_update=snapshot_update,
                    exitfirst=exitfirst,
                    random_order=effective_random_order,
                    seed=effective_seed,
                    strict_orphans=effective_strict_orphans,
                    isolate=isolate,
                )
            )
        if selected_runtime == "native":
            test_result = run_native_test_command(
                config,
                coverage=coverage,
                min_percent=min,
                min_branch_percent=min_branch,
                suite=suite,
                test_name=test,
                junit_xml=junit_xml,
                no_exit_code=no_exit_code,
                timeout=timeout,
                tags=list(tags) if tags else None,
                test_timeout=test_timeout,
                paths=list(paths) if paths else None,
                show_uncovered=show_uncovered,
                no_cache=no_cache,
                parallel=effective_parallel,
                durations=effective_durations,
                changed=changed,
                base=base,
                snapshot_check=effective_snapshot_check,
                snapshot_update=snapshot_update,
                exitfirst=exitfirst,
                shard=shard,
                random_order=effective_random_order,
                seed=effective_seed,
                strict_orphans=effective_strict_orphans,
                isolate=isolate,
            )
            set_data_payload(_result_payload(test_result))
    except TestFailureError as e:
        capture_error(e)
        click.echo(f"Error: {e}", err=True)
        failed_result = getattr(e, "result", None)
        set_data_payload(
            _result_payload(failed_result, status="failed")
            if failed_result is not None
            else _error_payload("failed")
        )
        ctx = click.get_current_context()
        ctx.exit(1)
    except KeyboardInterrupt:
        # The command layer already reported the interrupted run; exit with
        # the conventional SIGINT code instead of a traceback.
        set_data_payload(_error_payload("interrupted"))
        ctx = click.get_current_context()
        ctx.exit(130)
    except CoverageThresholdError as e:
        capture_error(e)
        click.echo(f"Error: {e}", err=True)
        set_data_payload(_threshold_payload(e))
        ctx = click.get_current_context()
        ctx.exit(e.exit_code)
    except GdToolsError as e:
        capture_error(e)
        click.echo(f"Error: {e}", err=True)
        set_data_payload(_error_payload("error"))
        ctx = click.get_current_context()
        ctx.exit(e.exit_code)

    ctx = click.get_current_context()
    ctx.exit(0)
