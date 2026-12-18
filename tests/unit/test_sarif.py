"""Unit tests for the shared SARIF 2.1.0 formatter."""

import json
from types import SimpleNamespace

import pytest

from gd_tools import __version__
from gd_tools.sarif import (
    SarifResult,
    SarifRule,
    format_sarif_report,
    normalize_sarif_uri,
    severity_to_sarif_level,
)

pytestmark = pytest.mark.unit


def test_top_level_structure():
    """Report carries $schema, version, and one run with a driver."""
    report = format_sarif_report(
        [
            SarifResult(
                rule_id="function-name",
                message="Bad name",
                level="error",
                uri="src/player.gd",
                line=3,
                column=6,
            )
        ]
    )
    assert report["$schema"].endswith("sarif-2.1.0.json")
    assert report["version"] == "2.1.0"
    assert len(report["runs"]) == 1
    driver = report["runs"][0]["tool"]["driver"]
    assert driver["name"] == "gd-tools"
    assert driver["version"] == __version__
    assert driver["semanticVersion"] == __version__


def test_empty_results_are_valid_sarif():
    """Empty findings still produce a valid run with ``results: []``."""
    report = format_sarif_report([])
    assert report["version"] == "2.1.0"
    run = report["runs"][0]
    assert run["results"] == []
    assert run["tool"]["driver"]["rules"] == []


def test_result_mapping_and_location():
    """A SarifResult maps to ruleId, level, message, and location."""
    report = format_sarif_report(
        [
            SarifResult(
                rule_id="function-name",
                message="Bad name",
                level="error",
                uri="src/player.gd",
                line=3,
                column=6,
            )
        ]
    )
    (result,) = report["runs"][0]["results"]
    assert result["ruleId"] == "function-name"
    assert result["level"] == "error"
    assert result["message"] == {"text": "Bad name"}
    location = result["locations"][0]["physicalLocation"]
    assert location["artifactLocation"] == {"uri": "src/player.gd"}
    assert location["region"] == {"startLine": 3, "startColumn": 6}


def test_dict_results_accepted():
    """Plain dict results with SARIF- or gd-style keys are accepted."""
    report = format_sarif_report(
        [
            {
                "ruleId": "max-line-length",
                "message": "Too long",
                "severity": "warning",
                "file": "res://src/a.gd",
                "line": 1,
                "column": 81,
            }
        ]
    )
    (result,) = report["runs"][0]["results"]
    assert result["ruleId"] == "max-line-length"
    assert result["level"] == "warning"
    uri = result["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
    assert uri == "src/a.gd"


def test_object_results_accepted():
    """LintIssue-shaped objects (rule/severity/file attrs) are accepted."""
    issue = SimpleNamespace(
        file="src\\player.gd",
        line=10,
        column=1,
        rule="function-name",
        message="Bad name",
        severity="error",
    )
    report = format_sarif_report([issue])
    (result,) = report["runs"][0]["results"]
    assert result["ruleId"] == "function-name"
    uri = result["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
    assert uri == "src/player.gd"


def test_invalid_result_type_rejected():
    """A result that is neither mapping nor object-like raises TypeError."""
    with pytest.raises(TypeError):
        format_sarif_report([42])


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("res://src/player.gd", "src/player.gd"),
        ("res://src\\player.gd", "src/player.gd"),
        ("src\\player.gd", "src/player.gd"),
        ("./src/player.gd", "src/player.gd"),
        ("src/player.gd", "src/player.gd"),
    ],
)
def test_uri_normalization(raw, expected):
    """URIs are POSIX-normalized with any ``res://`` prefix stripped."""
    assert normalize_sarif_uri(raw) == expected


@pytest.mark.parametrize(
    ("severity", "expected"),
    [
        ("error", "error"),
        ("ERROR", "error"),
        ("warning", "warning"),
        ("warn", "warning"),
        ("note", "note"),
        ("info", "note"),
        ("something-else", "warning"),
    ],
)
def test_severity_mapping(severity, expected):
    """gd severities map onto the SARIF level enum."""
    assert severity_to_sarif_level(severity) == expected


def test_rules_derived_from_results():
    """Rules are derived per distinct ruleId with a default level."""
    report = format_sarif_report(
        [
            SarifResult(
                rule_id="function-name",
                message="Bad",
                level="warning",
                uri="a.gd",
                line=1,
                column=1,
            ),
            SarifResult(
                rule_id="function-name",
                message="Bad again",
                level="error",
                uri="b.gd",
                line=2,
                column=1,
            ),
            SarifResult(
                rule_id="max-line-length",
                message="Long",
                level="warning",
                uri="a.gd",
                line=5,
                column=1,
            ),
        ]
    )
    rules = report["runs"][0]["tool"]["driver"]["rules"]
    by_id = {rule["id"]: rule for rule in rules}
    assert set(by_id) == {"function-name", "max-line-length"}
    assert by_id["function-name"]["defaultConfiguration"] == {"level": "error"}
    assert by_id["max-line-length"]["defaultConfiguration"] == {
        "level": "warning"
    }
    assert by_id["function-name"]["shortDescription"]["text"]


def test_explicit_rules_preserved_and_missing_derived():
    """Caller rules win; ruleIds without metadata are still derived."""
    report = format_sarif_report(
        [
            SarifResult(
                rule_id="custom-rule",
                message="Custom hit",
                level="note",
                uri="a.gd",
                line=1,
                column=1,
            ),
            SarifResult(
                rule_id="other-rule",
                message="Other hit",
                level="error",
                uri="a.gd",
                line=2,
                column=1,
            ),
        ],
        rules=[
            SarifRule(
                id="custom-rule",
                short_description="A custom rule",
                level="note",
            )
        ],
    )
    rules = report["runs"][0]["tool"]["driver"]["rules"]
    by_id = {rule["id"]: rule for rule in rules}
    assert by_id["custom-rule"]["shortDescription"] == {"text": "A custom rule"}
    assert by_id["custom-rule"]["defaultConfiguration"] == {"level": "note"}
    assert by_id["other-rule"]["defaultConfiguration"] == {"level": "error"}


def test_sarif_shaped_dict_rules_accepted():
    """Already-SARIF-shaped rule dicts are normalized, not mangled."""
    report = format_sarif_report(
        [],
        rules=[
            {
                "id": "r1",
                "shortDescription": {"text": "Short"},
                "defaultConfiguration": {"level": "error"},
            }
        ],
    )
    (rule,) = report["runs"][0]["tool"]["driver"]["rules"]
    assert rule["id"] == "r1"
    assert rule["shortDescription"] == {"text": "Short"}
    assert rule["defaultConfiguration"] == {"level": "error"}


def test_custom_tool_name_and_version():
    """Tool name/version are caller-controlled for reuse by ``check``."""
    report = format_sarif_report(
        [], tool_name="gd-tools check", tool_version="9.9.9"
    )
    driver = report["runs"][0]["tool"]["driver"]
    assert driver["name"] == "gd-tools check"
    assert driver["version"] == "9.9.9"
    assert driver["semanticVersion"] == "9.9.9"


def test_invalid_region_values_omitted():
    """Line/column below 1 are omitted rather than emitted as 0."""
    report = format_sarif_report(
        [
            SarifResult(
                rule_id="SYNTAX_ERROR",
                message="Broken",
                level="error",
                uri="a.gd",
                line=0,
                column=0,
            ),
            SarifResult(
                rule_id="r2",
                message="Line only",
                level="warning",
                uri="a.gd",
                line=3,
                column=0,
            ),
        ]
    )
    first, second = report["runs"][0]["results"]
    first_loc = first["locations"][0]["physicalLocation"]
    assert "region" not in first_loc
    second_loc = second["locations"][0]["physicalLocation"]
    assert second_loc["region"] == {"startLine": 3}


def test_result_without_uri_has_no_locations():
    """A result without a file omits locations instead of faking a URI."""
    report = format_sarif_report(
        [SarifResult(rule_id="r", message="No file", level="warning")]
    )
    (result,) = report["runs"][0]["results"]
    assert "locations" not in result


def test_report_is_json_serializable():
    """The builder output round-trips through json.dumps/loads."""
    report = format_sarif_report(
        [
            SarifResult(
                rule_id="r",
                message="Msg",
                level="error",
                uri="res://a.gd",
                line=1,
                column=1,
            )
        ]
    )
    assert json.loads(json.dumps(report)) == report
