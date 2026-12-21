"""Unit tests for the lint runner module.

Covers data models (LintIssue, LintResult), lint execution
via gdtoolkit, output formatting, and syntax error handling.
"""

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest

from gd_tools.config import GdToolsConfig
from gd_tools.tool_cache_store import DB_FILENAME, SCHEMA_VERSION
from gd_tools.lint_runner import (
    LintIssue,
    LintResult,
    _config_hash,
    format_lint_github_actions,
    format_lint_json,
    format_lint_sarif,
    format_lint_text,
    load_gdlint_config,
    run_lint,
)
from gdtoolkit.linter import DEFAULT_CONFIG

pytestmark = pytest.mark.unit

# --- LintIssue dataclass ---


def test_lint_issue_construction():
    """Test LintIssue can be constructed with all fields."""
    issue = LintIssue(
        file="res://foo.gd",
        line=10,
        column=1,
        rule="SOME_RULE",
        message="Something is wrong",
        severity="error",
    )
    assert issue.file == "res://foo.gd"
    assert issue.line == 10
    assert issue.column == 1
    assert issue.rule == "SOME_RULE"
    assert issue.message == "Something is wrong"
    assert issue.severity == "error"


def test_lint_issue_severity_error():
    """Test LintIssue accepts severity='error'."""
    issue = LintIssue(
        file="a.gd",
        line=1,
        column=1,
        rule="RULE",
        message="msg",
        severity="error",
    )
    assert issue.severity == "error"


def test_lint_issue_severity_warning():
    """Test LintIssue accepts severity='warning'."""
    issue = LintIssue(
        file="a.gd",
        line=1,
        column=1,
        rule="RULE",
        message="msg",
        severity="warning",
    )
    assert issue.severity == "warning"


def test_lint_issue_field_types():
    """Test LintIssue fields have correct types."""
    issue = LintIssue(
        file="a.gd",
        line=5,
        column=3,
        rule="RULE",
        message="msg",
        severity="error",
    )
    assert isinstance(issue.file, str)
    assert isinstance(issue.line, int)
    assert isinstance(issue.column, int)
    assert isinstance(issue.rule, str)
    assert isinstance(issue.message, str)
    assert isinstance(issue.severity, str)


# --- LintResult dataclass ---


def test_lint_result_construction():
    """Test LintResult can be constructed with all fields."""
    errors = [
        LintIssue("a.gd", 1, 1, "R1", "msg1", "error"),
    ]
    warnings = [
        LintIssue("a.gd", 2, 1, "R2", "msg2", "warning"),
    ]
    result = LintResult(
        files_checked=1,
        errors=errors,
        warnings=warnings,
    )
    assert result.files_checked == 1
    assert len(result.errors) == 1
    assert len(result.warnings) == 1
    assert result.errors[0].rule == "R1"
    assert result.warnings[0].rule == "R2"


def test_lint_result_empty_lists():
    """Test LintResult can be constructed with empty lists."""
    result = LintResult(files_checked=0, errors=[], warnings=[])
    assert result.files_checked == 0
    assert result.errors == []
    assert result.warnings == []


def test_lint_result_files_checked_type():
    """Test LintResult files_checked is an int."""
    result = LintResult(files_checked=5, errors=[], warnings=[])
    assert isinstance(result.files_checked, int)


def test_lint_result_errors_is_list():
    """Test LintResult errors is a list."""
    result = LintResult(files_checked=0, errors=[], warnings=[])
    assert isinstance(result.errors, list)


def test_lint_result_warnings_is_list():
    """Test LintResult warnings is a list."""
    result = LintResult(files_checked=0, errors=[], warnings=[])
    assert isinstance(result.warnings, list)


# --- run_lint core logic ---


def test_run_lint_clean_files(tmp_path):
    """Test run_lint with clean .gd files (no errors, no warnings)."""
    (tmp_path / "clean.gd").write_text("extends Node\n")
    config = GdToolsConfig()
    result = run_lint(config, [str(tmp_path)])
    assert result.files_checked == 1
    assert result.errors == []
    assert result.warnings == []


def test_run_lint_with_errors(tmp_path):
    """Test run_lint with files that have lint errors."""
    (tmp_path / "bad.gd").write_text(
        "extends Node\n\nfunc BadFunctionName():\n    pass\n"
    )
    config = GdToolsConfig()
    result = run_lint(config, [str(tmp_path)])
    assert result.files_checked == 1
    assert len(result.errors) >= 1
    issue = result.errors[0]
    assert issue.rule == "function-name"
    assert issue.severity == "error"
    assert issue.line == 3
    assert issue.column == 6
    assert "BadFunctionName" in issue.message


def test_run_lint_warnings_empty(tmp_path):
    """Test that warnings list is empty (gdlint does not produce warnings)."""
    (tmp_path / "bad.gd").write_text(
        "extends Node\n\nfunc BadFunctionName():\n    pass\n"
    )
    config = GdToolsConfig()
    result = run_lint(config, [str(tmp_path)])
    assert result.warnings == []


def test_run_lint_respects_excludes(tmp_path):
    """Test that run_lint respects config excludes."""
    (tmp_path / "main.gd").write_text("extends Node\n")
    (tmp_path / "addons").mkdir()
    (tmp_path / "addons" / "plugin.gd").write_text(
        "extends Node\n\nfunc BadFunctionName():\n    pass\n"
    )
    config = GdToolsConfig()
    result = run_lint(config, [str(tmp_path)])
    assert result.files_checked == 1
    assert result.errors == []


def test_run_lint_no_gd_files(tmp_path):
    """Test run_lint with no .gd files in the path."""
    (tmp_path / "readme.txt").write_text("hello\n")
    config = GdToolsConfig()
    result = run_lint(config, [str(tmp_path)])
    assert result.files_checked == 0
    assert result.errors == []
    assert result.warnings == []


def test_run_lint_multiple_files(tmp_path):
    """Test run_lint with multiple files, some clean and some with errors."""
    (tmp_path / "clean.gd").write_text("extends Node\n")
    (tmp_path / "bad.gd").write_text(
        "extends Node\n\nfunc BadFunctionName():\n    pass\n"
    )
    config = GdToolsConfig()
    result = run_lint(config, [str(tmp_path)])
    assert result.files_checked == 2
    assert len(result.errors) >= 1
    # All errors should be from the bad file
    for issue in result.errors:
        assert "bad.gd" in issue.file


# --- Syntax error handling ---


def test_run_lint_syntax_error(tmp_path):
    """Test that a syntax error is reported as rule=SYNTAX_ERROR, severity=error."""
    (tmp_path / "broken.gd").write_text("extends Node\n\nfunc ():\n    pass\n")
    config = GdToolsConfig()
    result = run_lint(config, [str(tmp_path)])
    assert result.files_checked == 1
    assert len(result.errors) == 1
    issue = result.errors[0]
    assert issue.rule == "SYNTAX_ERROR"
    assert issue.severity == "error"
    assert issue.line == 3
    assert issue.column == 6
    assert "broken.gd" in issue.file


def test_run_lint_syntax_error_continues(tmp_path):
    """Test that a syntax error does not crash — other files are still linted."""
    (tmp_path / "broken.gd").write_text("extends Node\n\nfunc ():\n    pass\n")
    (tmp_path / "bad.gd").write_text(
        "extends Node\n\nfunc BadFunctionName():\n    pass\n"
    )
    (tmp_path / "clean.gd").write_text("extends Node\n")
    config = GdToolsConfig()
    result = run_lint(config, [str(tmp_path)])
    assert result.files_checked == 3
    # Should have the syntax error plus the function-name error
    assert len(result.errors) >= 2
    rules = [issue.rule for issue in result.errors]
    assert "SYNTAX_ERROR" in rules
    assert "function-name" in rules


def test_run_lint_syntax_error_counts_as_error(tmp_path):
    """Test that syntax errors are in the errors list (would cause exit code 1)."""
    (tmp_path / "broken.gd").write_text("extends Node\n\nfunc ():\n    pass\n")
    config = GdToolsConfig()
    result = run_lint(config, [str(tmp_path)])
    assert len(result.errors) >= 1
    assert len(result.warnings) == 0


# --- format_lint_text ---


def test_format_lint_text_with_violations(capsys):
    """Test text output with violations in flat file:line:col: format."""
    errors = [
        LintIssue("src/player.gd", 10, 1, "function-name", "Bad name", "error"),
    ]
    warnings = [
        LintIssue("src/enemy.gd", 5, 3, "some-rule", "Warning msg", "warning"),
    ]
    result = LintResult(files_checked=2, errors=errors, warnings=warnings)
    format_lint_text(result)
    captured = capsys.readouterr()
    # Flat line format: file:line:col: rule: message  [SEVERITY]
    assert "src/player.gd:10:1:" in captured.out
    assert "function-name" in captured.out
    assert "Bad name" in captured.out
    assert "[ERROR]" in captured.out
    assert "src/enemy.gd:5:3:" in captured.out
    assert "some-rule" in captured.out
    assert "Warning msg" in captured.out
    assert "[WARN]" in captured.out


def test_format_lint_text_summary(capsys):
    """Test that the summary line is present."""
    errors = [LintIssue("a.gd", 1, 1, "R", "msg", "error")]
    warnings = [LintIssue("b.gd", 2, 1, "R", "msg", "warning")]
    result = LintResult(files_checked=5, errors=errors, warnings=warnings)
    format_lint_text(result)
    captured = capsys.readouterr()
    assert "1 errors" in captured.out
    assert "1 warnings" in captured.out
    assert "5 files checked" in captured.out


def test_format_lint_text_clean(capsys):
    """Test clean files output (success message)."""
    result = LintResult(files_checked=3, errors=[], warnings=[])
    format_lint_text(result)
    captured = capsys.readouterr()
    assert "[OK]" in captured.out
    assert "No lint issues found." in captured.out


def test_format_lint_text_no_files(capsys):
    """Test no .gd files output (informational message)."""
    result = LintResult(files_checked=0, errors=[], warnings=[])
    format_lint_text(result)
    captured = capsys.readouterr()
    assert "No GDScript files found." in captured.out


def test_format_lint_text_long_paths_not_truncated(capsys):
    """Test that long file paths and rule names are not truncated."""
    long_path = (
        "src/very/deeply/nested/module/subsystem/components/"
        "PlayerCharacterController.gd"
    )
    long_rule = "class-name-underscore-prefix-violation-detailed-check"
    errors = [LintIssue(long_path, 10, 1, long_rule, "Some message", "error")]
    result = LintResult(files_checked=1, errors=errors, warnings=[])
    format_lint_text(result)
    captured = capsys.readouterr()
    assert long_path in captured.out
    assert long_rule in captured.out
    assert "…" not in captured.out  # No truncation


def test_format_lint_text_prints_directly(capsys):
    """Test that format_lint_text prints to stdout and returns None."""
    result = LintResult(files_checked=1, errors=[], warnings=[])
    ret = format_lint_text(result)
    assert ret is None
    captured = capsys.readouterr()
    assert len(captured.out) > 0


# --- format_lint_json ---


def test_format_lint_json_schema():
    """Test JSON output has files_checked, errors, warnings keys."""
    errors = [LintIssue("a.gd", 10, 1, "rule1", "msg1", "error")]
    warnings = [LintIssue("b.gd", 5, 3, "rule2", "msg2", "warning")]
    result = LintResult(files_checked=2, errors=errors, warnings=warnings)
    data = json.loads(format_lint_json(result))
    assert "files_checked" in data
    assert "errors" in data
    assert "warnings" in data
    assert data["files_checked"] == 2


def test_format_lint_json_issue_fields():
    """Test JSON serialization of LintIssue objects (all fields present)."""
    errors = [
        LintIssue("src/foo.gd", 10, 1, "function-name", "Bad name", "error")
    ]
    result = LintResult(files_checked=1, errors=errors, warnings=[])
    data = json.loads(format_lint_json(result))
    issue = data["errors"][0]
    assert issue["file"] == "src/foo.gd"
    assert issue["line"] == 10
    assert issue["column"] == 1
    assert issue["rule"] == "function-name"
    assert issue["message"] == "Bad name"
    assert issue["severity"] == "error"


def test_format_lint_json_no_violations():
    """Test JSON output with no violations (empty arrays, not null)."""
    result = LintResult(files_checked=0, errors=[], warnings=[])
    data = json.loads(format_lint_json(result))
    assert data["errors"] == []
    assert data["warnings"] == []
    assert data["files_checked"] == 0


# --- Multi-path support (FR-4) ---


def test_run_lint_multiple_paths_discovers_all(tmp_path):
    """Test run_lint discovers files across multiple paths."""
    dir_a = tmp_path / "a"
    dir_b = tmp_path / "b"
    dir_a.mkdir()
    dir_b.mkdir()
    (dir_a / "foo.gd").write_text("extends Node\n")
    (dir_b / "bar.gd").write_text("extends Node\n")

    config = GdToolsConfig()
    result = run_lint(config, [str(dir_a), str(dir_b)])
    assert result.files_checked == 2


def test_run_lint_multiple_paths_deduplicates(tmp_path):
    """Test run_lint deduplicates files discovered via overlapping paths."""
    (tmp_path / "foo.gd").write_text("extends Node\n")
    (tmp_path / "bar.gd").write_text("extends Node\n")

    config = GdToolsConfig()
    # Passing the same root twice should not double-count files
    result = run_lint(config, [str(tmp_path), str(tmp_path)])
    assert result.files_checked == 2


def test_run_lint_default_paths(tmp_path, monkeypatch):
    """Test run_lint with None paths defaults to current directory."""
    (tmp_path / "player.gd").write_text("extends Node\n")
    monkeypatch.chdir(tmp_path)
    config = GdToolsConfig()
    result = run_lint(config, None)
    assert isinstance(result, LintResult)
    # Exactly the one file in cwd was linted (proves the default scope is
    # the current directory, not some larger ambient path).
    assert result.files_checked == 1


# --- Verbose mode: command display ---


def test_run_lint_verbose_shows_file_being_linted(tmp_path, capsys):
    """In verbose mode, run_lint prints the file being linted."""
    from gd_tools.verbosity import Verbosity, set_verbosity

    set_verbosity(Verbosity.VERBOSE)
    (tmp_path / "player.gd").write_text("extends Node\n")
    config = GdToolsConfig()

    run_lint(config, [str(tmp_path)])

    captured = capsys.readouterr()
    # Rich soft-wraps long paths at the console width (80 on CI), which
    # under xdist's longer tmp dirs can split the basename across lines;
    # collapse soft-wraps before matching.
    assert "player.gd" in captured.out.replace("\n", "")


def test_run_lint_default_mode_no_file_info_shown(tmp_path, capsys):
    """In default mode, run_lint does not print the file being linted."""
    from gd_tools.verbosity import Verbosity, set_verbosity

    set_verbosity(Verbosity.DEFAULT)
    (tmp_path / "player.gd").write_text("extends Node\n")
    config = GdToolsConfig()

    run_lint(config, [str(tmp_path)])

    captured = capsys.readouterr()
    assert "Linting:" not in captured.out


# --- Verbose mode: timing display ---


def test_run_lint_verbose_shows_timing(tmp_path, capsys):
    """In verbose mode, run_lint prints elapsed time for the lint scan."""
    from gd_tools.verbosity import Verbosity, set_verbosity

    set_verbosity(Verbosity.VERBOSE)
    (tmp_path / "player.gd").write_text("extends Node\n")
    config = GdToolsConfig()

    run_lint(config, [str(tmp_path)])

    captured = capsys.readouterr()
    assert "Elapsed:" in captured.out


def test_run_lint_default_mode_no_timing_shown(tmp_path, capsys):
    """In default mode, run_lint does not print timing information."""
    from gd_tools.verbosity import Verbosity, set_verbosity

    set_verbosity(Verbosity.DEFAULT)
    (tmp_path / "player.gd").write_text("extends Node\n")
    config = GdToolsConfig()

    run_lint(config, [str(tmp_path)])

    captured = capsys.readouterr()
    assert "Elapsed:" not in captured.out


# --- Quiet mode: suppress info messages, keep results ---


def test_format_lint_text_no_files_quiet_suppressed(capsys):
    """In quiet mode, 'No GDScript files found.' info message is suppressed."""
    from gd_tools.verbosity import Verbosity, set_verbosity

    set_verbosity(Verbosity.QUIET)
    result = LintResult(files_checked=0, errors=[], warnings=[])
    format_lint_text(result)
    captured = capsys.readouterr()
    assert "No GDScript files found." not in captured.out


def test_format_lint_text_violations_render_when_quiet(capsys):
    """In quiet mode, lint violations still render (always shown)."""
    from gd_tools.verbosity import Verbosity, set_verbosity

    set_verbosity(Verbosity.QUIET)
    errors = [LintIssue("res://foo.gd", 10, 1, "RULE", "Some message", "error")]
    result = LintResult(files_checked=1, errors=errors, warnings=[])
    format_lint_text(result)
    captured = capsys.readouterr()
    assert "foo.gd" in captured.out
    assert "Some message" in captured.out


# --- format_lint_github_actions ---


def test_format_lint_github_actions_error_annotation():
    """Test error violations render as ::error workflow log commands."""
    errors = [
        LintIssue("src/foo.gd", 10, 1, "function-name", "Bad name", "error")
    ]
    result = LintResult(files_checked=1, errors=errors, warnings=[])
    out = format_lint_github_actions(result)
    assert out == (
        "::error file=src/foo.gd,line=10,col=1,"
        "title=function-name::Bad name\n"
    )


def test_format_lint_github_actions_warning_severity():
    """Test warning violations render as ::warning workflow log commands."""
    warnings = [
        LintIssue("src/foo.gd", 3, 7, "max-line-length", "Too long", "warning")
    ]
    result = LintResult(files_checked=1, errors=[], warnings=warnings)
    out = format_lint_github_actions(result)
    assert out == (
        "::warning file=src/foo.gd,line=3,col=7,"
        "title=max-line-length::Too long\n"
    )


def test_format_lint_github_actions_escapes_message():
    """Test message data escaping: %, CR, LF per the workflow log spec."""
    errors = [
        LintIssue("a.gd", 1, 1, "RULE", "50% done\r\nsecond line", "error")
    ]
    result = LintResult(files_checked=1, errors=errors, warnings=[])
    out = format_lint_github_actions(result)
    assert out == (
        "::error file=a.gd,line=1,col=1,title=RULE"
        "::50%25 done%0D%0Asecond line\n"
    )


def test_format_lint_github_actions_escapes_properties():
    """Test property-value escaping: % plus , and : in title and file."""
    errors = [
        LintIssue("src/a,b.gd", 2, 3, "rule, with: colon", "Message", "error")
    ]
    result = LintResult(files_checked=1, errors=errors, warnings=[])
    out = format_lint_github_actions(result)
    assert "file=src/a%2Cb.gd" in out
    assert "title=rule%2C with%3A colon" in out


def test_format_lint_github_actions_posix_paths():
    """Test file paths use POSIX separators in annotations."""
    errors = [LintIssue("src\\player.gd", 4, 1, "RULE", "Msg", "error")]
    result = LintResult(files_checked=1, errors=errors, warnings=[])
    out = format_lint_github_actions(result)
    assert "file=src/player.gd" in out
    assert "src\\player.gd" not in out


def test_format_lint_github_actions_sorted():
    """Test annotations are sorted by file, then line, then column."""
    errors = [
        LintIssue("b.gd", 1, 1, "R2", "msg2", "error"),
        LintIssue("a.gd", 5, 1, "R1", "msg1b", "error"),
        LintIssue("a.gd", 2, 1, "R0", "msg1a", "error"),
    ]
    result = LintResult(files_checked=3, errors=errors, warnings=[])
    out = format_lint_github_actions(result)
    lines = out.splitlines()
    assert len(lines) == 3
    assert "file=a.gd,line=2" in lines[0]
    assert "msg1a" in lines[0]
    assert "file=a.gd,line=5" in lines[1]
    assert "file=b.gd,line=1" in lines[2]


def test_format_lint_github_actions_no_issues():
    """Test no issues produces empty output (no annotations, no noise)."""
    result = LintResult(files_checked=3, errors=[], warnings=[])
    assert format_lint_github_actions(result) == ""


# --- format_lint_sarif ---


def test_format_lint_sarif_structure():
    """SARIF doc carries schema, version, driver, rules, and results."""
    result = LintResult(
        files_checked=2,
        errors=[
            LintIssue(
                file="res://src/b.gd",
                line=2,
                column=1,
                rule="max-line-length",
                message="Line too long",
                severity="error",
            )
        ],
        warnings=[
            LintIssue(
                file="res://src\\a.gd",
                line=5,
                column=3,
                rule="function-name",
                message="Bad name",
                severity="warning",
            )
        ],
    )
    data = json.loads(format_lint_sarif(result))
    assert data["$schema"].endswith("sarif-2.1.0.json")
    assert data["version"] == "2.1.0"
    driver = data["runs"][0]["tool"]["driver"]
    assert driver["name"] == "gd-tools"
    assert driver["version"]
    rules = {rule["id"]: rule for rule in driver["rules"]}
    assert set(rules) == {"max-line-length", "function-name"}
    assert rules["max-line-length"]["defaultConfiguration"] == {
        "level": "error"
    }
    assert rules["function-name"]["defaultConfiguration"] == {
        "level": "warning"
    }
    results = data["runs"][0]["results"]
    assert len(results) == 2
    by_rule = {item["ruleId"]: item for item in results}
    error = by_rule["max-line-length"]
    assert error["level"] == "error"
    assert error["message"] == {"text": "Line too long"}
    loc = error["locations"][0]["physicalLocation"]
    assert loc["artifactLocation"] == {"uri": "src/b.gd"}
    assert loc["region"] == {"startLine": 2, "startColumn": 1}
    warning = by_rule["function-name"]
    assert warning["level"] == "warning"
    warn_loc = warning["locations"][0]["physicalLocation"]
    assert warn_loc["artifactLocation"] == {"uri": "src/a.gd"}
    assert warn_loc["region"] == {"startLine": 5, "startColumn": 3}


def test_format_lint_sarif_sorted():
    """Results are sorted by file, then line, then column."""
    result = LintResult(
        files_checked=2,
        errors=[
            LintIssue(
                file="b.gd",
                line=5,
                column=1,
                rule="rule-b",
                message="msg b",
                severity="error",
            ),
            LintIssue(
                file="a.gd",
                line=9,
                column=1,
                rule="rule-a9",
                message="msg a9",
                severity="error",
            ),
        ],
        warnings=[
            LintIssue(
                file="a.gd",
                line=2,
                column=4,
                rule="rule-a2",
                message="msg a2",
                severity="warning",
            )
        ],
    )
    data = json.loads(format_lint_sarif(result))
    results = data["runs"][0]["results"]
    assert [item["ruleId"] for item in results] == [
        "rule-a2",
        "rule-a9",
        "rule-b",
    ]


def test_format_lint_sarif_no_issues():
    """Clean results produce a valid SARIF doc with empty results."""
    result = LintResult(files_checked=3, errors=[], warnings=[])
    data = json.loads(format_lint_sarif(result))
    assert data["version"] == "2.1.0"
    assert data["runs"][0]["results"] == []
    assert data["runs"][0]["tool"]["driver"]["rules"] == []

    empty = LintResult(files_checked=0, errors=[], warnings=[])
    data = json.loads(format_lint_sarif(empty))
    assert data["runs"][0]["results"] == []


# --- gdlintrc config loading (R6) ---


_ORDER_VIOLATION = "extends Node\n\nvar later = 1\nconst EARLIER = 1\n"


def _rules(result):
    return [issue.rule for issue in result.errors]


def test_run_lint_without_gdlintrc_reports_class_definitions_order(tmp_path):
    """Baseline: with no gdlintrc the rule fires (disable is not ambient)."""
    (tmp_path / "order.gd").write_text(_ORDER_VIOLATION)
    config = GdToolsConfig()
    result = run_lint(config, [str(tmp_path)])
    assert "class-definitions-order" in _rules(result)


def test_run_lint_honors_gdlintrc_disable(tmp_path, monkeypatch):
    """A gdlintrc disable list is honored, matching bare gdlint."""
    (tmp_path / "gdlintrc").write_text(
        "disable:\n  - class-definitions-order\n", encoding="utf-8"
    )
    (tmp_path / "order.gd").write_text(_ORDER_VIOLATION)
    monkeypatch.chdir(tmp_path)
    config = GdToolsConfig()
    result = run_lint(config, [str(tmp_path)])
    assert "class-definitions-order" not in _rules(result)


def test_run_lint_honors_dot_gdlintrc_disable(tmp_path, monkeypatch):
    """The dotted .gdlintrc variant is discovered like bare gdlint does."""
    (tmp_path / ".gdlintrc").write_text(
        "disable:\n  - class-definitions-order\n", encoding="utf-8"
    )
    (tmp_path / "order.gd").write_text(_ORDER_VIOLATION)
    monkeypatch.chdir(tmp_path)
    config = GdToolsConfig()
    result = run_lint(config, [str(tmp_path)])
    assert "class-definitions-order" not in _rules(result)


def test_run_lint_explicit_lint_config_path(tmp_path):
    """An explicit config path is used regardless of discovery."""
    rc = tmp_path / "custom-lint-config.yaml"
    rc.write_text("disable:\n  - class-definitions-order\n", encoding="utf-8")
    project = tmp_path / "proj"
    project.mkdir()
    (project / "order.gd").write_text(_ORDER_VIOLATION)
    config = GdToolsConfig()
    result = run_lint(config, [str(project)], lint_config_path=str(rc))
    assert "class-definitions-order" not in _rules(result)


def test_run_lint_explicit_lint_config_path_beats_gdlintrc(
    tmp_path, monkeypatch
):
    """The explicit config path wins over a discovered gdlintrc."""
    (tmp_path / "gdlintrc").write_text("disable: []\n", encoding="utf-8")
    rc = tmp_path / "strict.yaml"
    rc.write_text("disable:\n  - class-definitions-order\n", encoding="utf-8")
    (tmp_path / "order.gd").write_text(_ORDER_VIOLATION)
    monkeypatch.chdir(tmp_path)
    config = GdToolsConfig()
    result = run_lint(config, [str(tmp_path)], lint_config_path=str(rc))
    assert "class-definitions-order" not in _rules(result)


def test_load_gdlint_config_defaults_when_absent(tmp_path):
    """A clean project root without a config yields gdtoolkit defaults.

    The search is bounded at the project root, so an ambient gdlintrc
    above it (e.g. a stray file in the temp directory) cannot leak in.
    """
    config = load_gdlint_config(project_root=tmp_path)
    assert dict(config) == dict(DEFAULT_CONFIG)


def test_load_gdlint_config_walks_up_from_cwd(tmp_path, monkeypatch):
    """Outside a Godot project, discovery walks up from the cwd."""
    (tmp_path / "gdlintrc").write_text(
        "disable:\n  - class-definitions-order\n", encoding="utf-8"
    )
    sub = tmp_path / "scripts"
    sub.mkdir()
    monkeypatch.chdir(sub)
    config = load_gdlint_config()
    assert config["disable"] == ["class-definitions-order"]


def test_load_gdlint_config_does_not_escape_project_root(tmp_path):
    """A config outside the project root does not govern the project."""
    (tmp_path / "gdlintrc").write_text(
        "disable:\n  - class-definitions-order\n", encoding="utf-8"
    )
    project = tmp_path / "project"
    project.mkdir()
    config = load_gdlint_config(project_root=project)
    assert dict(config) == dict(DEFAULT_CONFIG)


def test_load_gdlint_config_reads_dotted_variant(tmp_path):
    """Both gdlintrc and .gdlintrc names are accepted."""
    (tmp_path / ".gdlintrc").write_text(
        "disable:\n  - max-line-length\n", encoding="utf-8"
    )
    config = load_gdlint_config(project_root=tmp_path)
    assert config["disable"] == ["max-line-length"]


def test_load_gdlint_config_merges_missing_defaults(tmp_path):
    """Entries absent from the file are filled in from gdtoolkit defaults."""
    (tmp_path / "gdlintrc").write_text(
        "disable:\n  - class-definitions-order\n", encoding="utf-8"
    )
    config = load_gdlint_config(project_root=tmp_path)
    assert config["disable"] == ["class-definitions-order"]
    assert config["max-line-length"] == DEFAULT_CONFIG["max-line-length"]


def test_load_gdlint_config_explicit_path_beats_discovery(tmp_path):
    """An explicit config path is loaded even when a gdlintrc exists."""
    (tmp_path / "gdlintrc").write_text("disable: []\n", encoding="utf-8")
    rc = tmp_path / "strict.yaml"
    rc.write_text("disable:\n  - class-definitions-order\n", encoding="utf-8")
    config = load_gdlint_config(config_path=str(rc), project_root=tmp_path)
    assert config["disable"] == ["class-definitions-order"]


# --- Default path resolution (FR-4) and stderr warnings (FR-5) ---


def test_run_lint_default_paths_uses_project_root(tmp_path, monkeypatch):
    """Empty paths discover from the project root, not the cwd."""
    project = tmp_path / "project"
    project.mkdir()
    (project / "project.godot").write_text("", encoding="utf-8")
    (project / "player.gd").write_text("extends Node\n", encoding="utf-8")
    subdir = project / "scripts"
    subdir.mkdir()
    monkeypatch.chdir(subdir)
    config = GdToolsConfig()
    result = run_lint(config, [])
    assert result.files_checked == 1


def test_run_lint_default_paths_falls_back_to_cwd_outside_project(
    tmp_path, monkeypatch
):
    """Outside a Godot project, empty paths fall back to '.'."""
    (tmp_path / "player.gd").write_text("extends Node\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    config = GdToolsConfig()
    result = run_lint(config, [])
    assert result.files_checked == 1


def test_run_lint_single_file_path(tmp_path):
    """A single .gd file path is linted (single-file discovery)."""
    target = tmp_path / "player.gd"
    target.write_text("extends Node\n", encoding="utf-8")
    config = GdToolsConfig()
    result = run_lint(config, [str(target)])
    assert result.files_checked == 1


def test_run_lint_unreadable_file_warning_goes_to_stderr(tmp_path, capsys):
    """Skip warnings go to stderr, keeping stdout clean."""
    (tmp_path / "clean.gd").write_text("extends Node\n", encoding="utf-8")
    (tmp_path / "unreadable.gd").write_bytes(b"\xff\xfe not utf-8 \x80")
    config = GdToolsConfig()
    result = run_lint(config, [str(tmp_path)])
    assert result.files_checked == 1
    captured = capsys.readouterr()
    assert "unreadable.gd" in captured.err
    assert "Skipping" in captured.err
    assert "Skipping" not in captured.out
    assert "unreadable.gd" not in captured.out


def test_run_lint_unreadable_file_long_path_not_wrapped_on_stderr(
    tmp_path, capsys, monkeypatch
):
    """Long file paths in stderr skip warnings are not wrapped at 80 columns."""
    monkeypatch.setenv("COLUMNS", "80")
    nested = tmp_path / ("a" * 30) / ("b" * 30) / ("c" * 30)
    nested.mkdir(parents=True)
    (nested / "unreadable.gd").write_bytes(b"\xff\xfe not utf-8 \x80")
    config = GdToolsConfig()
    result = run_lint(config, [str(nested)])
    assert result.files_checked == 0
    captured = capsys.readouterr()
    target = nested / "unreadable.gd"
    assert str(target) in captured.err
    assert "Skipping" in captured.err


# --- Parallel execution and content-hash cache (FR-2 / AC-2) ---

_BAD_SOURCE = "extends Node\n\nfunc BadFunctionName():\n    pass\n"
_ORDER_SOURCE = "extends Node\n\nvar later = 1\nconst EARLIER = 1\n"


def _cache_dir(tmp_path):
    """Return the lint cache directory a test project would use."""
    return tmp_path / ".gd-tools" / "cache" / "lint"


def _cache_keys(cache_dir):
    """Return cached file-path keys from the SQLite lint cache, if any."""
    db_path = cache_dir / DB_FILENAME
    if not db_path.exists():
        return []
    try:
        with sqlite3.connect(str(db_path)) as conn:
            return [
                row[0] for row in conn.execute("SELECT path FROM cache_entries")
            ]
    except sqlite3.Error:
        return []


def _count_lint_calls(monkeypatch):
    """Wrap ``lint_code`` with the real implementation and a call counter."""
    import gd_tools.lint_runner as runner

    real = runner.lint_code
    calls = []

    def counted(code, config):
        calls.append(code)
        return real(code, config)

    monkeypatch.setattr(runner, "lint_code", counted)
    return calls


def _record_process_executor(monkeypatch, seen_tasks=None):
    """Swap the lint process pool for an in-process executor."""
    import gd_tools.lint_runner as runner

    created: list[int] = []

    class _InProcessExecutor:
        def __init__(self, max_workers):
            self.max_workers = max_workers

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def map(self, function, tasks):
            tasks = list(tasks)
            if seen_tasks is not None:
                seen_tasks.extend(tasks)
            return [function(task) for task in tasks]

    def factory(max_workers):
        created.append(max_workers)
        return _InProcessExecutor(max_workers)

    monkeypatch.setattr(runner, "_create_process_executor", factory)
    return created


_PROCESS_POOL_PAD = ("# " + "x" * 197 + "\n") * 50


def _padded_source(source: str) -> str:
    """Pad source past the aggregate process-work threshold."""
    return source + _PROCESS_POOL_PAD


def _issues(result):
    """Return issues as comparable tuples in result order."""
    return [
        (i.file, i.line, i.column, i.rule, i.message, i.severity)
        for i in result.errors
    ]


def test_parallel_results_match_serial_discovery_order(tmp_path):
    """Parallel lint output matches serial output in discovery order."""
    (tmp_path / "a_clean.gd").write_text(
        _padded_source("extends Node\n"), encoding="utf-8"
    )
    (tmp_path / "b_bad.gd").write_text(
        _padded_source(_BAD_SOURCE), encoding="utf-8"
    )
    (tmp_path / "c_broken.gd").write_text(
        _padded_source("extends Node\n\nfunc ():\n    pass\n"),
        encoding="utf-8",
    )
    (tmp_path / "d_clean.gd").write_text(
        _padded_source("extends Node\n"), encoding="utf-8"
    )
    config = GdToolsConfig()
    cache = _cache_dir(tmp_path)

    serial = run_lint(
        config, [str(tmp_path)], jobs=1, use_cache=False, cache_dir=cache
    )
    parallel = run_lint(
        config, [str(tmp_path)], jobs=4, use_cache=False, cache_dir=cache
    )

    assert serial.files_checked == parallel.files_checked == 4
    assert _issues(parallel) == _issues(serial)


def test_process_pool_threshold_uses_serial_for_small_or_single_job_batches(
    tmp_path, monkeypatch
):
    """Process workers start only for large >=4-file batches with jobs > 1."""
    large = _padded_source("extends Node\n")
    project = tmp_path / "project"
    project.mkdir()
    for index in range(4):
        (project / f"f{index}.gd").write_text(large, encoding="utf-8")
    cache = _cache_dir(tmp_path)
    config = GdToolsConfig()
    created = _record_process_executor(monkeypatch)

    run_lint(config, [str(project)], jobs=1, use_cache=False, cache_dir=cache)
    assert created == []

    run_lint(config, [str(project)], jobs=4, use_cache=False, cache_dir=cache)
    assert created == [4]

    small = tmp_path / "small"
    small.mkdir()
    for index in range(3):
        (small / f"f{index}.gd").write_text(large, encoding="utf-8")
    run_lint(config, [str(small)], jobs=4, use_cache=False, cache_dir=cache)
    assert created == [4]

    warm_project = tmp_path / "warm"
    warm_project.mkdir()
    for index in range(4):
        (warm_project / f"f{index}.gd").write_text(large, encoding="utf-8")
    run_lint(config, [str(warm_project)], jobs=4, cache_dir=cache)
    assert created == [4, 4]
    created.clear()
    warm = run_lint(config, [str(warm_project)], jobs=4, cache_dir=cache)
    assert created == []
    assert warm.files_checked == 4


def test_process_pool_threshold_uses_serial_for_many_tiny_files(
    tmp_path, monkeypatch
):
    """Many tiny files stay in-process when total work cannot amortize spawn."""
    for index in range(40):
        (tmp_path / f"f{index:03d}.gd").write_text(
            "extends Node\n", encoding="utf-8"
        )
    cache = _cache_dir(tmp_path)
    created = _record_process_executor(monkeypatch)

    result = run_lint(
        GdToolsConfig(),
        [str(tmp_path)],
        jobs=4,
        use_cache=False,
        cache_dir=cache,
    )

    assert created == []
    assert result.files_checked == 40


def test_process_worker_chunks_preserve_discovery_order(tmp_path, monkeypatch):
    """Chunked worker results flatten back into deterministic discovery order."""
    from gd_tools.file_discovery import discover_gd_files

    sources = [
        "extends Node\n",
        _BAD_SOURCE,
        "extends Node\n\nfunc ():\n    pass\n",
        "extends Node\n",
        _BAD_SOURCE,
    ]
    for index, source in enumerate(sources):
        (tmp_path / f"f{index}.gd").write_text(
            _padded_source(source), encoding="utf-8"
        )
    config = GdToolsConfig()
    cache = _cache_dir(tmp_path)

    serial = run_lint(
        config, [str(tmp_path)], jobs=1, use_cache=False, cache_dir=cache
    )
    seen_tasks = []
    created = _record_process_executor(monkeypatch, seen_tasks)
    parallel = run_lint(
        config, [str(tmp_path)], jobs=2, use_cache=False, cache_dir=cache
    )

    assert created == [2]
    chunks = [chunk for _config, chunk in seen_tasks]
    assert [len(chunk) for chunk in chunks] == [3, 2]
    ordered_paths = [item.file_path for chunk in chunks for item in chunk]
    assert ordered_paths == discover_gd_files(str(tmp_path))
    assert _issues(parallel) == _issues(serial)


def test_process_worker_error_propagates_without_partial_cache_writes(
    tmp_path, monkeypatch
):
    """A worker exception aborts the run and leaves no partial cache entries."""
    import gd_tools.lint_runner as runner

    for index in range(4):
        (tmp_path / f"f{index}.gd").write_text(
            _padded_source("extends Node\n"), encoding="utf-8"
        )
    _record_process_executor(monkeypatch)
    real = runner.lint_code
    calls = []

    def boom(code, lint_config):
        calls.append(code)
        if len(calls) >= 2:
            raise RuntimeError("worker boom")
        return real(code, lint_config)

    monkeypatch.setattr(runner, "lint_code", boom)
    cache = _cache_dir(tmp_path)

    with pytest.raises(RuntimeError, match="worker boom"):
        run_lint(
            GdToolsConfig(),
            [str(tmp_path)],
            jobs=4,
            use_cache=False,
            cache_dir=cache,
        )

    assert _cache_keys(cache) == []


def test_warm_cache_hit_skips_lint_code(tmp_path, monkeypatch):
    """A warm cache hit returns identical issues without calling gdlint."""
    (tmp_path / "bad.gd").write_text(_BAD_SOURCE, encoding="utf-8")
    calls = _count_lint_calls(monkeypatch)
    cache = _cache_dir(tmp_path)
    config = GdToolsConfig()

    first = run_lint(config, [str(tmp_path)], cache_dir=cache)
    assert len(calls) == 1
    assert len(_cache_keys(cache)) == 1
    assert (cache / DB_FILENAME).is_file()

    second = run_lint(config, [str(tmp_path)], cache_dir=cache)
    assert len(calls) == 1
    assert _issues(second) == _issues(first)


def test_cache_invalidates_on_file_change(tmp_path, monkeypatch):
    """A changed file is re-linted and its new issues are returned."""
    target = tmp_path / "bad.gd"
    target.write_text("extends Node\n", encoding="utf-8")
    calls = _count_lint_calls(monkeypatch)
    cache = _cache_dir(tmp_path)
    config = GdToolsConfig()

    first = run_lint(config, [str(tmp_path)], cache_dir=cache)
    assert first.errors == []

    target.write_text(_BAD_SOURCE, encoding="utf-8")
    second = run_lint(config, [str(tmp_path)], cache_dir=cache)

    assert len(calls) == 2
    assert [i.rule for i in second.errors] == ["function-name"]


def test_touch_with_same_content_hits_cache(tmp_path, monkeypatch):
    """A changed mtime with unchanged content is still a cache hit."""
    target = tmp_path / "clean.gd"
    target.write_text("extends Node\n", encoding="utf-8")
    calls = _count_lint_calls(monkeypatch)
    cache = _cache_dir(tmp_path)
    config = GdToolsConfig()

    run_lint(config, [str(tmp_path)], cache_dir=cache)
    assert len(calls) == 1

    stat = target.stat()
    os.utime(
        target,
        ns=(
            stat.st_atime_ns + 1_000_000_000,
            stat.st_mtime_ns + 1_000_000_000,
        ),
    )
    run_lint(config, [str(tmp_path)], cache_dir=cache)
    assert len(calls) == 1


def test_cache_invalidates_on_config_change(tmp_path, monkeypatch):
    """Changing the gdlintrc-derived config hash misses the cache."""
    (tmp_path / "order.gd").write_text(_ORDER_SOURCE, encoding="utf-8")
    calls = _count_lint_calls(monkeypatch)
    cache = _cache_dir(tmp_path)
    config = GdToolsConfig()

    disabled = dict(DEFAULT_CONFIG)
    disabled["disable"] = ["class-definitions-order"]
    strict = dict(DEFAULT_CONFIG)
    strict["disable"] = []

    first = run_lint(
        config, [str(tmp_path)], cache_dir=cache, lint_config=disabled
    )
    assert "class-definitions-order" not in [i.rule for i in first.errors]

    second = run_lint(
        config, [str(tmp_path)], cache_dir=cache, lint_config=strict
    )
    assert "class-definitions-order" in [i.rule for i in second.errors]
    assert len(calls) == 2


def test_no_cache_forces_relint(tmp_path, monkeypatch):
    """``--no-cache`` ignores a warm cache and re-lints every file."""
    (tmp_path / "clean.gd").write_text("extends Node\n", encoding="utf-8")
    calls = _count_lint_calls(monkeypatch)
    cache = _cache_dir(tmp_path)
    config = GdToolsConfig()

    run_lint(config, [str(tmp_path)], cache_dir=cache)
    run_lint(config, [str(tmp_path)], cache_dir=cache)
    assert len(calls) == 1

    run_lint(config, [str(tmp_path)], use_cache=False, cache_dir=cache)
    assert len(calls) == 2


def test_parallel_warm_cache_hits(tmp_path, monkeypatch):
    """Concurrent cache writes on a cold run are safely readable on warm."""
    for index in range(6):
        source = "extends Node\n" if index % 2 == 0 else _BAD_SOURCE
        (tmp_path / f"f{index}.gd").write_text(
            _padded_source(source), encoding="utf-8"
        )
    calls = _count_lint_calls(monkeypatch)
    _record_process_executor(monkeypatch)
    cache = _cache_dir(tmp_path)
    config = GdToolsConfig()

    first = run_lint(config, [str(tmp_path)], jobs=4, cache_dir=cache)
    assert len(calls) == 6

    second = run_lint(config, [str(tmp_path)], jobs=4, cache_dir=cache)
    assert len(calls) == 6
    assert _issues(second) == _issues(first)


def test_corrupt_cache_entry_fails_open(tmp_path, monkeypatch):
    """A corrupt cache entry is ignored and the file is re-linted."""
    (tmp_path / "bad.gd").write_text(_BAD_SOURCE, encoding="utf-8")
    calls = _count_lint_calls(monkeypatch)
    cache = _cache_dir(tmp_path)
    config = GdToolsConfig()

    run_lint(config, [str(tmp_path)], cache_dir=cache)
    db_path = cache / DB_FILENAME
    assert db_path.is_file()
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute("UPDATE cache_entries SET payload = ?", ("{not json",))

    result = run_lint(config, [str(tmp_path)], cache_dir=cache)
    assert len(calls) == 2
    assert [i.rule for i in result.errors] == ["function-name"]


def test_unwritable_cache_dir_fails_open(tmp_path):
    """A cache store that cannot open never crashes the lint command."""
    blocked = tmp_path / "blocked-cache"
    blocked.write_text("not a directory", encoding="utf-8")
    (tmp_path / "bad.gd").write_text(_BAD_SOURCE, encoding="utf-8")

    result = run_lint(
        GdToolsConfig(),
        [str(tmp_path)],
        cache_dir=blocked,
    )
    assert [i.rule for i in result.errors] == ["function-name"]


def test_run_lint_rejects_nonpositive_jobs(tmp_path):
    """Direct callers get a clean error for invalid worker counts."""
    with pytest.raises(ValueError, match="jobs"):
        run_lint(
            GdToolsConfig(),
            [str(tmp_path)],
            jobs=0,
            use_cache=False,
        )


# --- R1 regression tests (review F1/F4/F5) ---


def test_config_hash_normalizes_nested_sets_frozensets_and_mappings():
    """Set-valued config entries hash by sorted contents, not iteration order."""
    first = {
        "rules": {
            "names": frozenset(["b", "a"]),
            "nested": [{"x"}, {"k": {"y", "z"}}],
        }
    }
    second = {
        "rules": {
            "nested": [{"x"}, {"k": frozenset(["z", "y"])}],
            "names": {"a", "b"},
        }
    }
    assert _config_hash(first) == _config_hash(second)
    assert isinstance(_config_hash(first), str)
    assert len(_config_hash(first)) == 64


def test_config_hash_stable_for_yaml_set_across_hash_seeds(tmp_path):
    """A YAML ``!!set`` config value yields one hash under any hash seed."""
    rc = tmp_path / "gdlintrc"
    rc.write_text(
        "max-class-variables: !!set\n  ? alpha\n  ? beta\n  ? gamma\n",
        encoding="utf-8",
    )
    src = Path(__file__).resolve().parents[2] / "src"
    script = (
        f"import sys; sys.path.insert(0, {str(src)!r})\n"
        "from gd_tools.lint_runner import _config_hash, load_gdlint_config\n"
        f"print(_config_hash(load_gdlint_config({str(rc)!r})))\n"
    )
    hashes = []
    for seed in ("1", "2", "12345"):
        env = dict(os.environ, PYTHONHASHSEED=seed)
        proc = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True,
            text=True,
            env=env,
            check=True,
        )
        hashes.append(proc.stdout.strip())
    assert len(set(hashes)) == 1


def test_warm_cache_hit_does_not_rewrite_entries(tmp_path, monkeypatch):
    """A true fast hit neither reads nor rewrites the cache entry."""
    from gd_tools.tool_cache_store import ToolCacheStore

    (tmp_path / "bad.gd").write_text(_BAD_SOURCE, encoding="utf-8")
    cache = _cache_dir(tmp_path)
    config = GdToolsConfig()
    run_lint(config, [str(tmp_path)], cache_dir=cache)

    real_set = ToolCacheStore.set
    writes: list[str] = []

    def counting_set(self, key, entry):
        writes.append(key)
        return real_set(self, key, entry)

    monkeypatch.setattr(ToolCacheStore, "set", counting_set)
    result = run_lint(config, [str(tmp_path)], cache_dir=cache)

    assert writes == []
    assert [i.rule for i in result.errors] == ["function-name"]


def test_warm_cache_hit_is_faster_than_cold(tmp_path):
    """Skipping gdlint and cache writes makes a warm run measurably faster."""
    import gc

    # Settle allocations around the timed region so a later GC cannot
    # land inside a different test's own timing budget.
    gc.collect()
    file_count = 100
    for index in range(file_count):
        (tmp_path / f"bad_{index:03}.gd").write_text(
            _BAD_SOURCE, encoding="utf-8"
        )
    config = GdToolsConfig()
    cache = _cache_dir(tmp_path)

    cold_start = time.perf_counter()
    run_lint(config, [str(tmp_path)], jobs=1, use_cache=False, cache_dir=cache)
    cold = time.perf_counter() - cold_start

    # Take the best of several warm runs: a single OS/GC pause should not
    # decide this assertion either way.
    warm_result = None
    warm = float("inf")
    for _ in range(3):
        warm_start = time.perf_counter()
        warm_result = run_lint(config, [str(tmp_path)], jobs=1, cache_dir=cache)
        warm = min(warm, time.perf_counter() - warm_start)

    assert len(warm_result.errors) == file_count
    assert warm < cold
    gc.collect()


def test_cache_issue_paths_use_current_invocation_spelling(
    tmp_path, monkeypatch
):
    """Cached issues are rebound to the current call's path spelling (F5)."""
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "bad.gd").write_text(_BAD_SOURCE, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    cache = _cache_dir(tmp_path)
    config = GdToolsConfig()

    relative = run_lint(config, ["scripts"], cache_dir=cache)
    absolute = run_lint(config, [str(scripts)], cache_dir=cache)

    assert len(relative.errors) == len(absolute.errors) == 1
    assert relative.errors[0].file == os.path.join("scripts", "bad.gd")
    assert absolute.errors[0].file == str(scripts / "bad.gd")


# --- Cached tool versions and SQLite WAL cache store ---


def test_tool_versions_cached_once_per_process(tmp_path, monkeypatch):
    """Repeated file processing performs at most one metadata lookup."""
    import importlib.metadata

    import gd_tools.lint_runner as runner

    runner._tool_versions.cache_clear()
    calls: list[str] = []

    def fake_version(name):
        calls.append(name)
        return "4.8.0"

    monkeypatch.setattr(importlib.metadata, "version", fake_version)
    try:
        for index in range(8):
            (tmp_path / f"f{index}.gd").write_text(
                _padded_source("extends Node\n"), encoding="utf-8"
            )
        cache = _cache_dir(tmp_path)
        config = GdToolsConfig()
        _record_process_executor(monkeypatch)
        run_lint(config, [str(tmp_path)], jobs=4, cache_dir=cache)
        assert len(calls) == 1
        run_lint(config, [str(tmp_path)], jobs=4, cache_dir=cache)
        assert len(calls) == 1
    finally:
        runner._tool_versions.cache_clear()


def test_missing_tool_metadata_uses_stable_unknown(tmp_path, monkeypatch):
    """Missing metadata yields a stable ``unknown`` key cached per process."""
    import importlib.metadata

    import gd_tools.lint_runner as runner

    runner._tool_versions.cache_clear()
    calls: list[str] = []

    def missing(name):
        calls.append(name)
        raise importlib.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(importlib.metadata, "version", missing)
    try:
        first = runner._tool_versions()
        second = runner._tool_versions()
        assert first == second
        assert first[1] == "unknown"
        assert len(calls) == 1

        lint_calls = _count_lint_calls(monkeypatch)
        (tmp_path / "bad.gd").write_text(_BAD_SOURCE, encoding="utf-8")
        cache = _cache_dir(tmp_path)
        config = GdToolsConfig()
        cold = run_lint(config, [str(tmp_path)], cache_dir=cache)
        warm = run_lint(config, [str(tmp_path)], cache_dir=cache)
        assert len(lint_calls) == 1
        assert _issues(cold) == _issues(warm)
    finally:
        runner._tool_versions.cache_clear()


def test_sqlite_cache_uses_wal_and_schema_version(tmp_path):
    """Lint entries persist in a WAL SQLite DB under the cache directory."""
    (tmp_path / "a.gd").write_text("extends Node\n", encoding="utf-8")
    (tmp_path / "b.gd").write_text(_BAD_SOURCE, encoding="utf-8")
    cache = _cache_dir(tmp_path)
    config = GdToolsConfig()

    run_lint(config, [str(tmp_path)], cache_dir=cache)

    db_path = cache / DB_FILENAME
    assert db_path.is_file()
    assert not list(cache.glob("*.json"))
    with sqlite3.connect(str(db_path)) as conn:
        mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        count = conn.execute("SELECT COUNT(*) FROM cache_entries").fetchone()[0]
    assert mode == "wal"
    assert version == SCHEMA_VERSION
    assert count == 2


def test_legacy_json_entries_are_ignored_and_removed(tmp_path, monkeypatch):
    """Old per-file JSON entries are not served and are deleted lazily."""
    import gd_tools.lint_runner as runner

    target = tmp_path / "bad.gd"
    target.write_text(_BAD_SOURCE, encoding="utf-8")
    stat = target.stat()
    content_hash = hashlib.sha256(target.read_bytes()).hexdigest()
    gd_version, gdtoolkit_version = runner._tool_versions()
    cache = _cache_dir(tmp_path)
    cache.mkdir(parents=True)
    legacy = cache / ("a" * 64 + ".json")
    legacy.write_text(
        json.dumps(
            {
                "schema": 1,
                "gd_tools_version": gd_version,
                "gdtoolkit_version": gdtoolkit_version,
                "config_hash": _config_hash(DEFAULT_CONFIG),
                "path": str(target.resolve()),
                "mtime_ns": stat.st_mtime_ns,
                "size": stat.st_size,
                "sha256": content_hash,
                "issues": [
                    {
                        "file": str(target),
                        "line": 1,
                        "column": 1,
                        "rule": "STALE_LEGACY_RULE",
                        "message": "stale",
                        "severity": "error",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    calls = _count_lint_calls(monkeypatch)
    config = GdToolsConfig()

    result = run_lint(config, [str(tmp_path)], cache_dir=cache)

    assert len(calls) == 1
    assert [i.rule for i in result.errors] == ["function-name"]
    assert not legacy.exists()
    assert (cache / DB_FILENAME).is_file()


def test_cache_invalidates_on_tool_version_change(tmp_path, monkeypatch):
    """A changed gdtoolkit version invalidates cached lint entries."""
    import importlib.metadata

    import gd_tools.lint_runner as runner

    runner._tool_versions.cache_clear()
    state = {"version": "4.8.0"}
    monkeypatch.setattr(
        importlib.metadata, "version", lambda name: state["version"]
    )
    try:
        (tmp_path / "bad.gd").write_text(_BAD_SOURCE, encoding="utf-8")
        calls = _count_lint_calls(monkeypatch)
        cache = _cache_dir(tmp_path)
        config = GdToolsConfig()
        run_lint(config, [str(tmp_path)], cache_dir=cache)
        assert len(calls) == 1

        runner._tool_versions.cache_clear()
        state["version"] = "4.9.0"
        result = run_lint(config, [str(tmp_path)], cache_dir=cache)
        assert len(calls) == 2
        assert [i.rule for i in result.errors] == ["function-name"]
    finally:
        runner._tool_versions.cache_clear()


def test_corrupt_database_fails_open(tmp_path):
    """A non-SQLite cache file is ignored and linting still succeeds."""
    (tmp_path / "bad.gd").write_text(_BAD_SOURCE, encoding="utf-8")
    cache = _cache_dir(tmp_path)
    cache.mkdir(parents=True)
    (cache / DB_FILENAME).write_bytes(b"not a sqlite database")

    result = run_lint(GdToolsConfig(), [str(tmp_path)], cache_dir=cache)

    assert [i.rule for i in result.errors] == ["function-name"]


def test_locked_database_write_fails_open(tmp_path):
    """A write blocked by another connection fails open without raising."""
    from gd_tools.tool_cache_store import ToolCacheStore

    cache = _cache_dir(tmp_path)
    store = ToolCacheStore(cache, busy_timeout_ms=50)
    assert store.set("k", {"a": 1}) is True
    blocker = sqlite3.connect(str(cache / DB_FILENAME))
    try:
        blocker.execute("BEGIN IMMEDIATE")
        assert store.set("k", {"a": 2}) is False
    finally:
        blocker.rollback()
        blocker.close()
        store.close()
    reopened = ToolCacheStore(cache)
    try:
        assert reopened.get("k") == {"a": 1}
    finally:
        reopened.close()


def test_locked_cache_connection_fails_open(tmp_path, monkeypatch):
    """A connection reporting 'database is locked' never crashes lint."""
    import gd_tools.tool_cache_store as store_module

    def locked(db_path, timeout_ms):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(store_module, "_connect_database", locked)
    (tmp_path / "bad.gd").write_text(_BAD_SOURCE, encoding="utf-8")

    result = run_lint(
        GdToolsConfig(),
        [str(tmp_path)],
        cache_dir=_cache_dir(tmp_path),
    )
    assert [i.rule for i in result.errors] == ["function-name"]


def test_schema_version_mismatch_resets_store(tmp_path):
    """An unsupported schema version recreates the cache table."""
    from gd_tools.tool_cache_store import ToolCacheStore

    cache = _cache_dir(tmp_path)
    store = ToolCacheStore(cache)
    assert store.set("k", {"a": 1}) is True
    store.close()
    with sqlite3.connect(str(cache / DB_FILENAME)) as conn:
        conn.execute("PRAGMA user_version = 99")

    reopened = ToolCacheStore(cache)
    try:
        assert reopened.get("k") is None
        assert reopened.set("k", {"a": 2}) is True
        assert reopened.get("k") == {"a": 2}
    finally:
        reopened.close()
    with sqlite3.connect(str(cache / DB_FILENAME)) as conn:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
    assert version == SCHEMA_VERSION


def test_concurrent_processes_share_cache(tmp_path, monkeypatch):
    """Two processes can populate the same SQLite cache safely."""
    for index in range(12):
        source = "extends Node\n" if index % 2 == 0 else _BAD_SOURCE
        (tmp_path / f"f{index}.gd").write_text(source, encoding="utf-8")
    cache = _cache_dir(tmp_path)
    src = Path(__file__).resolve().parents[2] / "src"
    script = (
        "import sys\n"
        f"sys.path.insert(0, {str(src)!r})\n"
        "from gd_tools.config import GdToolsConfig\n"
        "from gd_tools.lint_runner import run_lint\n"
        f"result = run_lint(GdToolsConfig(), [{str(tmp_path)!r}], "
        f"jobs=1, cache_dir={str(cache)!r})\n"
        "print(result.files_checked, len(result.errors))\n"
    )
    procs = [
        subprocess.Popen(
            [sys.executable, "-c", script],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        for _ in range(2)
    ]
    for proc in procs:
        out, err = proc.communicate(timeout=120)
        assert proc.returncode == 0, err
        assert out.strip() == "12 6"

    calls = _count_lint_calls(monkeypatch)
    result = run_lint(GdToolsConfig(), [str(tmp_path)], jobs=4, cache_dir=cache)
    assert calls == []
    assert len(result.errors) == 6
