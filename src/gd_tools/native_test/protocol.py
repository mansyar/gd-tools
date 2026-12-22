"""Versioned data contracts for the native Godot test runtime."""

from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from gd_tools.atomic_io import atomic_write_json

NATIVE_PROTOCOL_VERSION = 4


def _reject_relative_segments(value: str) -> str:
    """Reject a resource path that walks out of the project root.

    Args:
        value: A ``res://`` path declared by a suite.

    Returns:
        The unchanged path when every segment is a real project segment.

    Raises:
        ValueError: If a segment is ``.`` or ``..``.
    """
    segments = value.removeprefix("res://").split("/")
    if any(segment in {".", ".."} for segment in segments):
        raise ValueError("path segments must not be '.' or '..': " f"{value!r}")
    return value


_ResourcePath = Annotated[
    str,
    StringConstraints(pattern=r"^res://.+$"),
    AfterValidator(_reject_relative_segments),
]


class RuntimeMode(str, Enum):
    """Supported test execution runtimes."""

    NATIVE = "native"
    GUT = "gut"


class NativeExecutionMode(str, Enum):
    """Display modes supported by one isolated native suite process."""

    HEADLESS = "headless"
    WINDOWED = "windowed"


class NativeSuiteIntegration(BaseModel):
    """Suite-level scene, resource, and display defaults."""

    model_config = ConfigDict(extra="forbid")

    scene: _ResourcePath | None = None
    resources: dict[str, _ResourcePath] = Field(default_factory=dict)
    mode: NativeExecutionMode = NativeExecutionMode.HEADLESS


class NativeTestIntegration(BaseModel):
    """Effective scene and resource metadata for one native test attempt."""

    model_config = ConfigDict(extra="forbid")

    scene: _ResourcePath | None = None
    resources: dict[str, _ResourcePath] = Field(default_factory=dict)


class NativeCoverage(BaseModel):
    """Coverage settings passed to a native test run."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    plan_path: Path | None = None
    output_path: Path | None = None


class NativeTestParameters(BaseModel):
    """A parameterization declaration resolved by integration preflight.

    ``names`` lists the parameter names a test method receives per case and
    ``values`` holds one value set per expanded case. An empty ``values``
    list is a valid declaration: the runtime reports the test as skipped.

    ``indices`` optionally records, per value set, its position in the
    full declaration. Preflight sets it when a ``name[case]`` selector
    trims ``values`` so the runner can resolve the selected case's
    original index (e.g. for ``use_parameters``).
    """

    model_config = ConfigDict(extra="forbid")

    names: list[str] = Field(min_length=1)
    values: list[list[Any]] = Field(default_factory=list)
    indices: list[int] | None = None

    @model_validator(mode="after")
    def _validate_shape(self) -> NativeTestParameters:
        """Keep parameter names non-empty, unique, and row-consistent."""
        if any(not name.strip() for name in self.names):
            raise ValueError("parameter names must be non-empty strings")
        if len(set(self.names)) != len(self.names):
            raise ValueError("parameter names must be unique")
        for index, row in enumerate(self.values):
            if len(row) != len(self.names):
                raise ValueError(
                    "parameter value set "
                    f"{index} has {len(row)} values; expected {len(self.names)}"
                )
        if self.indices is not None:
            if len(self.indices) != len(self.values):
                raise ValueError(
                    "parameter indices must supply one original index per "
                    f"value set; got {len(self.indices)} indices for "
                    f"{len(self.values)} value sets"
                )
            if any(index < 0 for index in self.indices):
                raise ValueError("parameter indices must be non-negative")
        return self


class NativeTest(BaseModel):
    """A single native test method in a suite manifest."""

    model_config = ConfigDict(extra="forbid")

    name: str
    tags: list[str] = Field(default_factory=list)
    timeout_seconds: float = Field(default=5.0, gt=0)
    retries: int = Field(default=0, ge=0)
    integration: NativeTestIntegration | None = None
    parameters: NativeTestParameters | None = None


class NativeSuite(BaseModel):
    """A native test suite and its selected test methods."""

    model_config = ConfigDict(extra="forbid")

    name: str
    path: str
    tests: list[NativeTest] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    integration: NativeSuiteIntegration | None = None
    runtime: RuntimeMode = RuntimeMode.NATIVE
    # Declared by the suite source (``const ISOLATED = ...``) or set by the
    # CLI ``--isolate=suite`` gate. True means the suite must own a worker
    # process and must never be grouped into a multi-suite batch.
    isolated: bool = False
    # Discovery marks a source that declares ``const INTEGRATION``. Preflight
    # always writes a default ``integration`` object, even for plain unit
    # suites, so this flag preserves whether the suite actually declared
    # integration metadata and therefore needs an isolated process.
    integration_declared: bool = False

    @property
    def batch_eligible(self) -> bool:
        """Return whether default batching may group this suite with others."""
        if self.runtime != RuntimeMode.NATIVE:
            return False
        if self.isolated or self.integration_declared:
            return False
        integration = self.integration
        if integration is not None:
            if integration.mode == NativeExecutionMode.WINDOWED:
                return False
            if integration.scene is not None or integration.resources:
                return False
        return True


class NativeManifest(BaseModel):
    """The complete contract passed from Python to the Godot runner."""

    model_config = ConfigDict(extra="forbid")

    protocol_version: Literal[4] = NATIVE_PROTOCOL_VERSION
    project_root: Path
    runtime: RuntimeMode
    suites: list[NativeSuite] = Field(default_factory=list)
    coverage: NativeCoverage = Field(default_factory=NativeCoverage)


class NativePreflightResult(BaseModel):
    """Structured metadata resolved by the Godot integration preflight."""

    model_config = ConfigDict(extra="forbid")

    protocol_version: Literal[4] = NATIVE_PROTOCOL_VERSION
    status: Literal["ok", "error"]
    suites: list[NativeSuite] = Field(default_factory=list)
    error: str | None = None

    @model_validator(mode="after")
    def _validate_status_error(self) -> NativePreflightResult:
        """Keep preflight status and error text internally consistent."""
        if self.status == "ok" and self.error is not None:
            raise ValueError("successful preflight cannot include an error")
        if self.status == "error" and (
            self.error is None or not self.error.strip()
        ):
            raise ValueError("failed preflight requires actionable error text")
        return self


class NativeTestResult(BaseModel):
    """The result of one native test method."""

    model_config = ConfigDict(extra="forbid")

    suite: str
    name: str
    status: Literal[
        "passed",
        "failed",
        "skipped",
        "pending",
        "error",
        "timeout",
        "crashed",
    ]
    duration_seconds: float = Field(default=0.0, ge=0)
    attempts: int = Field(default=1, ge=1)
    message: str = ""
    first_failure_message: str = ""
    diagnostics: dict[str, Any] = Field(default_factory=dict)
    started_at: str | None = None
    finished_at: str | None = None
    engine_errors: list[str] = Field(default_factory=list)
    engine_warnings: list[str] = Field(default_factory=list)


class NativeRunResult(BaseModel):
    """The final native result for a test command."""

    model_config = ConfigDict(extra="forbid")

    protocol_version: Literal[4] = NATIVE_PROTOCOL_VERSION
    run_id: str
    status: Literal["passed", "failed", "error", "cancelled"]
    tests: list[NativeTestResult] = Field(default_factory=list)
    coverage_data_path: Path | None = None
    artifact_index_path: Path | None = None
    fail_fast: dict[str, Any] | None = None
    diagnostics: dict[str, Any] = Field(default_factory=dict)
    started_at: str | None = None
    finished_at: str | None = None
    engine_errors: list[str] = Field(default_factory=list)
    engine_warnings: list[str] = Field(default_factory=list)
    stdout: str = ""
    stderr: str = ""


def write_json_atomic(path: Path, value: BaseModel) -> Path:
    """Serialize a Pydantic model to JSON without leaving partial files.

    The temporary file is created beside the destination so the final
    ``os.replace`` is atomic on the supported local filesystems.

    Args:
        path: Destination JSON path.
        value: Pydantic model to serialize.

    Returns:
        The destination path.

    Raises:
        OSError: If the temporary file or final replacement cannot be written.
    """
    return atomic_write_json(path, value.model_dump(mode="json"))
