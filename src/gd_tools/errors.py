"""Exception hierarchy for gd-tools.

All gd-tools exceptions inherit from :class:`GdToolsError`, which carries an
``exit_code`` attribute.  The CLI entry point uses this code when the error
propagates to the top level, so every failure mode maps to a deterministic
process exit code.

Exit-code convention:
    - ``2`` — configuration / environment problems (missing Godot, bad
      config).  These are "fix your setup" errors.
    - ``1`` — tool failures (tests failed, lint found issues, coverage below
      threshold).  These are "your code has a problem" errors.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from gd_tools.coverage.reporter import ReportResult


class GdToolsError(Exception):
    """Base exception for all gd-tools errors.

    Attributes:
        exit_code: The exit code to use when this error causes the
            program to terminate. Defaults to 2 (config error).
    """

    exit_code: int = 2

    def __init__(
        self, message: str = "", *, exit_code: int | None = None
    ) -> None:
        """Initialize the error.

        Args:
            message: The error message.
            exit_code: Override the class default exit code. If None,
                the class-level ``exit_code`` is used. Defaults to None.
        """
        super().__init__(message)
        if exit_code is not None:
            self.exit_code = exit_code


class ConfigError(GdToolsError):
    """Raised when there is a configuration error."""


class GodotNotFoundError(GdToolsError):
    """Raised when the Godot binary cannot be found."""


class CoveragePlanError(GdToolsError):
    """Raised when there is an error generating the coverage plan."""


class CoveragePlaytestError(GdToolsError):
    """Raised when a playtest coverage session cannot run or produce data.

    Covers invalid scenes, missing projects, launch failures, and
    sessions that end without any coverage data on disk.  Exit code 2
    (environment/setup problem).
    """


class CoverageThresholdError(GdToolsError):
    """Raised when coverage falls below the required threshold.

    Attributes:
        exit_code: Process exit code (1 for threshold failures).
        report_result: The :class:`ReportResult` computed before the
            threshold check failed, if available.  Callers can use
            this to display coverage information without recomputation.
    """

    exit_code: int = 1

    def __init__(
        self,
        message: str = "",
        *,
        exit_code: int | None = None,
        report_result: ReportResult | None = None,
    ) -> None:
        """Initialize the error.

        Args:
            message: The error message.
            exit_code: Override the class default exit code. If None,
                the class-level ``exit_code`` is used.
            report_result: The :class:`ReportResult` containing the
                coverage summary computed before the threshold check.
        """
        super().__init__(message, exit_code=exit_code)
        self.report_result = report_result


class TestFailureError(GdToolsError):
    """Raised when tests fail."""

    __test__ = False
    exit_code: int = 1


class LintError(GdToolsError):
    """Raised when linting finds issues."""

    exit_code: int = 1


class FormatError(GdToolsError):
    """Raised when formatting issues are found."""

    exit_code: int = 1


class GitChangeError(GdToolsError):
    """Raised when the change set for ``test --changed`` cannot be collected.

    Covers running outside a git repository and unknown ``--base`` refs.
    Exit code 2 (environment/setup problem).
    """


class NativeInterruptError(GdToolsError):
    """Raised when the user interrupts a native test run.

    All in-flight Godot process trees are killed and the run's artifact index
    is marked incomplete before this is raised, so the CLI exits 130 while
    leaving a truthful record of what the run produced.
    """

    exit_code: int = 130


def structured_error(error: BaseException) -> dict[str, str | None]:
    """Convert an exception into a structured ``{code, message, hint}``.

    Used by the JSON envelope so machine consumers get a stable code
    (the exception class name) and an optional remediation hint instead
    of an unstructured stderr string.

    Args:
        error: The exception to describe.

    Returns:
        A mapping with the exception class name, its message, and any
        ``hint`` attribute the exception carries (``None`` otherwise).
    """
    return {
        "code": type(error).__name__,
        "message": str(error),
        "hint": getattr(error, "hint", None),
    }
