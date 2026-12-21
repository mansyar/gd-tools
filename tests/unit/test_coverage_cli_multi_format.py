"""Unit tests for multi-format ``coverage report`` parsing/dispatch.

``--report-format`` on ``coverage report`` accepts repeatable flags and
comma-separated values, deduplicates case-insensitively preserving
first-seen order, and rejects invalid/empty tokens with exit 2. The
hidden ``--format`` alias stays single-value and mutually exclusive.
"""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import click
import pytest
from click.testing import CliRunner

from gd_tools.cli import cli
from gd_tools.commands.coverage import _parse_report_formats

pytestmark = pytest.mark.unit


def _mock_config(format="html", min_percent=0):
    config = MagicMock()
    config.coverage.format = format
    config.coverage.min_percent = min_percent
    return config


def _fake_report_factory():
    """Return a fake generate_coverage_report recording each format."""

    def _fake(config, report_format=None, output_dir=None, **_kwargs):
        return SimpleNamespace(
            output_path=Path(f"out/report-{report_format}.txt")
        )

    return _fake


def _invoke(args, fake=None, config=None):
    runner = CliRunner()
    with (
        patch(
            "gd_tools.commands.coverage.load_config",
            return_value=config or _mock_config(),
        ),
        patch(
            "gd_tools.commands.coverage.generate_coverage_report",
            side_effect=fake or _fake_report_factory(),
        ) as mock_report,
    ):
        result = runner.invoke(cli, args)
    return result, mock_report


def _called_formats(mock_report):
    return [
        call.kwargs.get("report_format", _positional_format(call))
        for call in mock_report.call_args_list
    ]


def _positional_format(call):
    # generate_coverage_report(config, report_format=..., ...) is called
    # with keyword arguments by the command; fall back to the second
    # positional argument if a future refactor changes that.
    if len(call.args) > 1:
        return call.args[1]
    return None


def test_comma_separated_generates_both_artifacts():
    """--report-format html,lcov generates both formats in one run."""
    result, mock_report = _invoke(
        ["coverage", "report", "--report-format", "html,lcov"]
    )
    assert result.exit_code == 0, result.output
    assert _called_formats(mock_report) == ["html", "lcov"]


def test_repeatable_generates_both_artifacts():
    """Repeated --report-format flags generate each requested format."""
    result, mock_report = _invoke(
        [
            "coverage",
            "report",
            "--report-format",
            "html",
            "--report-format",
            "cobertura",
        ]
    )
    assert result.exit_code == 0, result.output
    assert _called_formats(mock_report) == ["html", "cobertura"]


def test_mixed_repeatable_and_comma_combine_in_order():
    """Mixed repeatable + comma-separated values combine in order."""
    result, mock_report = _invoke(
        [
            "coverage",
            "report",
            "--report-format",
            "lcov,html",
            "--report-format",
            "cobertura,text",
        ]
    )
    assert result.exit_code == 0, result.output
    assert _called_formats(mock_report) == [
        "lcov",
        "html",
        "cobertura",
        "text",
    ]


def test_dedupe_case_insensitive_preserving_first_seen_order():
    """Duplicates are removed case-insensitively, first-seen order kept."""
    result, mock_report = _invoke(
        ["coverage", "report", "--report-format", "html,HTML,lcov"]
    )
    assert result.exit_code == 0, result.output
    assert _called_formats(mock_report) == ["html", "lcov"]
    assert mock_report.call_count == 2


def test_whitespace_around_tokens_is_stripped():
    """Whitespace around comma-separated tokens is ignored."""
    result, mock_report = _invoke(
        ["coverage", "report", "--report-format", " html , lcov "]
    )
    assert result.exit_code == 0, result.output
    assert _called_formats(mock_report) == ["html", "lcov"]


@pytest.mark.parametrize(
    "value",
    ["bogus", "html,bogus", "html,,lcov", "html,", ",html", ""],
)
def test_invalid_or_empty_token_exits_2(value):
    """Invalid and empty format tokens are usage errors (exit 2)."""
    result, mock_report = _invoke(
        ["coverage", "report", "--report-format", value]
    )
    assert result.exit_code == 2
    mock_report.assert_not_called()


def test_report_format_and_format_alias_conflict_exit_2():
    """--report-format together with --format exits 2."""
    result, mock_report = _invoke(
        [
            "coverage",
            "report",
            "--report-format",
            "html,lcov",
            "--format",
            "json",
        ]
    )
    assert result.exit_code == 2
    assert "both" in result.output
    mock_report.assert_not_called()


def test_format_alias_alone_still_works():
    """The hidden --format alias alone produces a single report."""
    result, mock_report = _invoke(["coverage", "report", "--format", "lcov"])
    assert result.exit_code == 0, result.output
    assert _called_formats(mock_report) == ["lcov"]


def test_no_flags_uses_configured_default_once():
    """No flags fall back to the configured coverage.format exactly once."""
    result, mock_report = _invoke(
        ["coverage", "report"], config=_mock_config(format="cobertura")
    )
    assert result.exit_code == 0, result.output
    assert _called_formats(mock_report) == ["cobertura"]
    assert mock_report.call_count == 1


def test_each_written_path_is_printed():
    """Report written to: is echoed once per generated format."""
    result, _mock_report = _invoke(
        ["coverage", "report", "--report-format", "html,lcov"]
    )
    assert result.exit_code == 0, result.output
    assert result.output.count("Report written to:") == 2
    assert "report-html.txt" in result.output
    assert "report-lcov.txt" in result.output


def test_github_actions_annotations_printed_when_included(tmp_path):
    """github-actions annotations echo alongside the other formats."""
    annotations = tmp_path / "coverage.github-actions.txt"
    annotations.write_text(
        "::warning file=src/enemy.gd::Coverage below minimum\n",
        encoding="utf-8",
    )

    def _fake(config, report_format=None, output_dir=None, **_kwargs):
        if report_format == "github-actions":
            return SimpleNamespace(output_path=annotations)
        return SimpleNamespace(
            output_path=Path(f"out/report-{report_format}.txt")
        )

    result, mock_report = _invoke(
        [
            "coverage",
            "report",
            "--report-format",
            "github-actions,html",
        ],
        fake=_fake,
    )
    assert result.exit_code == 0, result.output
    assert _called_formats(mock_report) == ["github-actions", "html"]
    assert "::warning file=src/enemy.gd" in result.output
    assert result.output.count("Report written to:") == 2


def test_html_open_opens_when_html_among_formats():
    """--html-open opens the HTML artifact when html is included."""
    runner = CliRunner()
    with (
        patch(
            "gd_tools.commands.coverage.load_config",
            return_value=_mock_config(),
        ),
        patch(
            "gd_tools.commands.coverage.generate_coverage_report",
            side_effect=_fake_report_factory(),
        ),
        patch("gd_tools.commands.coverage._is_interactive", return_value=True),
        patch("gd_tools.commands.coverage.webbrowser.open") as mock_open,
    ):
        result = runner.invoke(
            cli,
            [
                "coverage",
                "report",
                "--report-format",
                "lcov,html",
                "--html-open",
            ],
        )
    assert result.exit_code == 0, result.output
    mock_open.assert_called_once_with(str(Path("out/report-html.txt")))


def test_html_open_does_not_open_when_html_absent():
    """--html-open is a no-op when html is not among the formats."""
    runner = CliRunner()
    with (
        patch(
            "gd_tools.commands.coverage.load_config",
            return_value=_mock_config(),
        ),
        patch(
            "gd_tools.commands.coverage.generate_coverage_report",
            side_effect=_fake_report_factory(),
        ),
        patch("gd_tools.commands.coverage._is_interactive", return_value=True),
        patch("gd_tools.commands.coverage.webbrowser.open") as mock_open,
    ):
        result = runner.invoke(
            cli,
            [
                "coverage",
                "report",
                "--report-format",
                "lcov,cobertura",
                "--html-open",
            ],
        )
    assert result.exit_code == 0, result.output
    mock_open.assert_not_called()


def test_parse_report_formats_helper_dedupes_and_strips():
    """The parser helper strips, lowercases, and dedupes in order."""
    assert _parse_report_formats((" HTML ,lcov", "html", "JSON")) == [
        "html",
        "lcov",
        "json",
    ]


def test_multi_format_passes_one_shared_report_cache():
    """All formats in one report command receive the same cache dict."""
    result, mock_report = _invoke(
        ["coverage", "report", "--report-format", "html,lcov,json"]
    )
    assert result.exit_code == 0, result.output
    caches = [
        call.kwargs.get("report_cache") for call in mock_report.call_args_list
    ]
    assert len(caches) == 3
    assert caches[0] is not None
    assert all(cache is caches[0] for cache in caches)


def test_orchestrator_multi_format_reads_once_and_outputs_match(tmp_path):
    """Shared cache reads plan/coverage once and yields identical outputs."""
    from gd_tools.coverage import orchestrator

    fixtures = Path(__file__).parent.parent / "fixtures"
    coverage_dir = tmp_path / ".gd-tools" / "coverage"
    coverage_dir.mkdir(parents=True)
    plan_source = fixtures / "coverage_plans" / "test_plan.json"
    data_source = fixtures / "coverage_data" / "partial_coverage.json"
    (coverage_dir / "plan.json").write_text(
        plan_source.read_text(encoding="utf-8"), encoding="utf-8"
    )
    (coverage_dir / "coverage.json").write_text(
        data_source.read_text(encoding="utf-8"), encoding="utf-8"
    )
    config = SimpleNamespace(
        coverage=SimpleNamespace(format="html", min_percent=0)
    )
    formats = ["json", "lcov", "cobertura", "html", "text", "github-actions"]

    with (
        patch(
            "gd_tools.coverage.orchestrator.find_project_root",
            return_value=tmp_path,
        ),
        patch.object(
            orchestrator.plan_generator,
            "read_plan_json",
            wraps=orchestrator.plan_generator.read_plan_json,
        ) as read_plan,
        patch.object(
            orchestrator.reporter,
            "read_coverage_json",
            wraps=orchestrator.reporter.read_coverage_json,
        ) as read_data,
        patch.object(
            orchestrator.reporter,
            "compute_summary",
            wraps=orchestrator.reporter.compute_summary,
        ) as compute_summary,
    ):
        cache: dict[str, object] = {}
        for fmt in formats:
            orchestrator.generate_coverage_report(
                config,
                report_format=fmt,
                output_dir=".gd-tools/coverage",
                report_cache=cache,
            )
        assert read_plan.call_count == 1
        assert read_data.call_count == 1
        assert compute_summary.call_count == 1
        cached_files = {
            path.name: path.read_bytes()
            for path in coverage_dir.iterdir()
            if path.name not in {"plan.json", "coverage.json"}
        }
        for fmt in formats:
            orchestrator.generate_coverage_report(
                config,
                report_format=fmt,
                output_dir=".gd-tools/coverage",
            )
        fresh_files = {
            path.name: path.read_bytes()
            for path in coverage_dir.iterdir()
            if path.name not in {"plan.json", "coverage.json"}
        }

    assert fresh_files == cached_files
    assert read_plan.call_count == len(formats) + 1
    assert read_data.call_count == len(formats) + 1


@pytest.mark.parametrize("values", [("bogus",), ("html,,lcov",), ("",)])
def test_parse_report_formats_helper_rejects_bad_tokens(values):
    """The parser helper raises UsageError for invalid/empty tokens."""
    with pytest.raises(click.UsageError):
        _parse_report_formats(values)
