"""Typed public models for CmdProof static execution preflight.

The execution preflight contract is separate from the command validation
contract (`schema_version = "1"`). It describes *execution lifecycle
compatibility* for an AI coding harness, not whether a command is safe or
authorized. CmdProof never executes the inspected command.
"""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from cmdproof.models import ValidationResult

PREFLIGHT_SCHEMA_VERSION = "1.0"
PREFLIGHT_CONTRACT = "cmdproof-execution-preflight-v1"


class Lifecycle(str, Enum):
    """Expected duration/blocking behavior of the command process itself."""

    BOUNDED = "BOUNDED"
    PERSISTENT = "PERSISTENT"
    LONG_RUNNING = "LONG_RUNNING"
    UNKNOWN = "UNKNOWN"


class Interaction(str, Enum):
    """Whether the command needs terminal input."""

    NON_INTERACTIVE = "NON_INTERACTIVE"
    MAY_PROMPT = "MAY_PROMPT"
    TTY_REQUIRED = "TTY_REQUIRED"
    UNKNOWN = "UNKNOWN"


class OutputBehavior(str, Enum):
    """Expected output shape/volume."""

    BOUNDED = "BOUNDED"
    STREAMING = "STREAMING"
    HIGH_VOLUME = "HIGH_VOLUME"
    UNBOUNDED = "UNBOUNDED"
    UNKNOWN = "UNKNOWN"


class RecommendedMode(str, Enum):
    """How an agent harness should run the command."""

    FOREGROUND = "FOREGROUND"
    BACKGROUND = "BACKGROUND"
    INTERACTIVE = "INTERACTIVE"
    UNKNOWN = "UNKNOWN"


class CompletionStrategy(str, Enum):
    """How a harness can know the command is done (or must be stopped)."""

    EXIT_CODE = "EXIT_CODE"
    HEALTH_CHECK = "HEALTH_CHECK"
    OUTPUT_MARKER = "OUTPUT_MARKER"
    USER_STOP = "USER_STOP"
    UNKNOWN = "UNKNOWN"


class CleanupRequirement(str, Enum):
    """What a harness should expect to clean up."""

    PROCESS_TREE = "PROCESS_TREE"
    PROCESS_GROUP = "PROCESS_GROUP"
    HARNESS_MANAGED = "HARNESS_MANAGED"
    UNKNOWN = "UNKNOWN"


class ProfileConfidence(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    UNKNOWN = "UNKNOWN"


class RiskSeverity(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    INFO = "INFO"


class RiskCode(str, Enum):
    PERSISTENT_FOREGROUND = "PERSISTENT_FOREGROUND"
    TIMEOUT_AMBIGUITY = "TIMEOUT_AMBIGUITY"
    TTY_REQUIRED = "TTY_REQUIRED"
    MAY_PROMPT = "MAY_PROMPT"
    STREAMING_OUTPUT = "STREAMING_OUTPUT"
    INHERITED_OUTPUT_HANDLE = "INHERITED_OUTPUT_HANDLE"
    PROCESS_TREE_CLEANUP = "PROCESS_TREE_CLEANUP"
    HIGH_VOLUME_OUTPUT = "HIGH_VOLUME_OUTPUT"
    UNBOUNDED_OUTPUT = "UNBOUNDED_OUTPUT"
    UNBOUNDED_RECURSIVE_SEARCH = "UNBOUNDED_RECURSIVE_SEARCH"
    UNRESOLVED_SCRIPT = "UNRESOLVED_SCRIPT"
    DETACHED_SERVICE_LEFTOVER = "DETACHED_SERVICE_LEFTOVER"
    UNSUPPORTED_SHELL_SYNTAX = "UNSUPPORTED_SHELL_SYNTAX"
    UNKNOWN_BEHAVIOR = "UNKNOWN_BEHAVIOR"


class TimeoutRisk(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    UNKNOWN = "UNKNOWN"


class PreflightEvidence(BaseModel):
    """One static evidence item behind the execution profile."""

    model_config = ConfigDict(extra="forbid")

    source: str
    reference: str
    detail: str


class RiskFinding(BaseModel):
    """A static execution-compatibility risk observation (never a runtime guarantee)."""

    model_config = ConfigDict(extra="forbid")

    code: RiskCode
    severity: RiskSeverity
    message: str
    evidence_refs: list[str] = Field(default_factory=list)


class ExecutionProfile(BaseModel):
    """Six independent execution dimensions plus a deterministic confidence."""

    model_config = ConfigDict(extra="forbid")

    lifecycle: Lifecycle
    interaction: Interaction
    output: OutputBehavior
    recommended_mode: RecommendedMode
    completion_strategy: CompletionStrategy
    cleanup_requirement: CleanupRequirement
    confidence: ProfileConfidence


class ContextInspection(BaseModel):
    """Read-only summary of local context files inspected for the profile."""

    model_config = ConfigDict(extra="forbid")

    inspected_files: list[str] = Field(default_factory=list)
    resolved_command: str | None = None
    resolution_chain: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class HarnessGuidance(BaseModel):
    """Harness-specific guidance derived from the profile and verified docs.

    This is guidance only. CmdProof cannot enforce background execution,
    waiting, cancellation or process cleanup in a host harness.
    """

    model_config = ConfigDict(extra="forbid")

    harness: str
    display_name: str
    run_mode: RecommendedMode
    background_required: bool
    interactive_terminal_required: bool
    timeout_risk: TimeoutRisk
    action: str
    cancellation: str
    output_handling: str
    cleanup: str
    enforcement: Literal["guidance_only"] = "guidance_only"
    source_refs: list[str] = Field(default_factory=list)


class PreflightResult(BaseModel):
    """Public result of ``cmdproof preflight`` / ``plan_command``.

    ``command_validity`` contains the unchanged existing validation result.
    ``execution_profile`` is independent of validity: a VALID command can be
    PERSISTENT/INTERACTIVE/high-risk, and an INVALID command still has a profile.
    ``execution_authorization`` is always ``"NOT_EVALUATED"``.
    """

    model_config = ConfigDict(extra="forbid")

    schema_version: str = PREFLIGHT_SCHEMA_VERSION
    contract: Literal["cmdproof-execution-preflight-v1"] = PREFLIGHT_CONTRACT
    tool_version: str
    command: str
    shell: str = "posix"
    harness: str | None = None
    command_validity: ValidationResult
    execution_profile: ExecutionProfile
    risk_findings: list[RiskFinding] = Field(default_factory=list)
    recommended_harness_behavior: HarnessGuidance
    execution_authorization: Literal["NOT_EVALUATED"] = "NOT_EVALUATED"
    original_command_executed: Literal[False] = False
    evidence: list[PreflightEvidence] = Field(default_factory=list)
    context: ContextInspection | None = None
