"""Typed public models for CmdProof.

These models are the documented public output schema (``schema_version = "1"``).
Internal parser structures live in :mod:`cmdproof.parser` and are intentionally
not re-exported here.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SCHEMA_VERSION = "1"
ADAPTER_VERSION = "1"


class Status(str, Enum):
    """Top level validation status."""

    VALID = "VALID"
    INVALID = "INVALID"
    UNVERIFIED = "UNVERIFIED"
    UNSUPPORTED = "UNSUPPORTED"


class Confidence(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Severity(str, Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class FindingCode(str, Enum):
    UNKNOWN_COMMAND = "UNKNOWN_COMMAND"
    UNKNOWN_SUBCOMMAND = "UNKNOWN_SUBCOMMAND"
    UNKNOWN_OPTION = "UNKNOWN_OPTION"
    MISSING_OPTION_VALUE = "MISSING_OPTION_VALUE"
    INVALID_OPTION_VALUE = "INVALID_OPTION_VALUE"
    INVALID_ARGUMENT_VALUE = "INVALID_ARGUMENT_VALUE"
    UNEXPECTED_ARGUMENT = "UNEXPECTED_ARGUMENT"
    MISSING_REQUIRED_ARGUMENT = "MISSING_REQUIRED_ARGUMENT"
    DUPLICATE_CONFLICT = "DUPLICATE_CONFLICT"
    DEPRECATED_OPTION = "DEPRECATED_OPTION"
    DEPRECATED_SUBCOMMAND = "DEPRECATED_SUBCOMMAND"
    UNSUPPORTED_SYNTAX = "UNSUPPORTED_SYNTAX"
    VERSION_MISMATCH = "VERSION_MISMATCH"
    UNVERIFIED_COMMAND = "UNVERIFIED_COMMAND"


class EvidenceSource(str, Enum):
    BUILTIN_SPEC = "builtin-spec"
    CACHED_LOCAL_SPEC = "cached-local-spec"
    TRUSTED_HELP_PROBE = "trusted-help-probe"
    BUILTIN_WRAPPER = "builtin-wrapper"
    NONE = "none"


class Evidence(BaseModel):
    """Where the information behind a finding comes from."""

    model_config = ConfigDict(extra="forbid")

    source: EvidenceSource
    reference: str
    docs: list[str] = Field(default_factory=list)
    spec_name: str | None = None
    spec_version: str | None = None
    spec_confidence: Confidence | None = None
    explanation: str | None = None


class Finding(BaseModel):
    """A single, evidence-backed observation about a command."""

    model_config = ConfigDict(extra="forbid")

    code: FindingCode
    severity: Severity
    message: str
    token: str | None = None
    option: str | None = None
    suggestion: str | None = None
    suggestion_confidence: Confidence | None = None
    cli_version: str | None = None
    confidence: Confidence = Confidence.HIGH
    definitive: bool = True
    evidence: Evidence
    doc_ref: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class SpecInfo(BaseModel):
    """Summary of the specification used for a validation."""

    model_config = ConfigDict(extra="forbid")

    name: str
    version_tested: str
    version_range: str
    source: str
    confidence: Confidence
    adapter_version: str
    spec_path: str | None = None


class ValidationResult(BaseModel):
    """Public result of validating a command or argv."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = SCHEMA_VERSION
    tool_version: str
    status: Status
    summary: str
    original_command: str | None = None
    argv: list[str] | None = None
    shell: str = "posix"
    validation_mode: Literal["static", "help-probe"] = "static"
    executable: str | None = None
    executable_path: str | None = None
    wrapper_chain: list[str] = Field(default_factory=list)
    subcommand: list[str] = Field(default_factory=list)
    spec: SpecInfo | None = None
    findings: list[Finding] = Field(default_factory=list)
    confidence: Confidence = Confidence.HIGH
    original_command_executed: Literal[False] = False


# ---------------------------------------------------------------------------
# Command specification schema (input side)
# ---------------------------------------------------------------------------


class OptionSpec(BaseModel):
    """One CLI option (long and/or short form)."""

    model_config = ConfigDict(extra="forbid")

    long: str | None = None
    short: str | None = None
    aliases: list[str] = Field(default_factory=list)
    takes_value: bool = False
    value_optional: bool = False
    value_choices: list[str] | None = None
    value_name: str | None = None
    repeatable: bool = False
    deprecated: bool = False
    deprecated_message: str | None = None
    negatable: bool = False
    accepts_bool_literal: bool = False
    terminates_parsing: bool = False
    value_may_start_with_dash: bool = False
    description: str = ""
    version_range: str | None = None
    doc_ref: str | None = None

    @model_validator(mode="after")
    def _check_names(self) -> OptionSpec:
        if not self.long and not self.short and not self.aliases:
            raise ValueError("option must define a long name, a short name, or aliases")
        if self.long is not None and not self.long.startswith("--"):
            raise ValueError(f"long option must start with '--': {self.long!r}")
        if self.short is not None and not (self.short.startswith("-") and not self.short.startswith("--")):
            raise ValueError(f"short option must start with '-': {self.short!r}")
        if self.value_choices is not None and not self.takes_value:
            raise ValueError("value_choices requires takes_value=True")
        if self.terminates_parsing and not self.takes_value:
            raise ValueError("terminates_parsing requires takes_value=True")
        return self


class PositionalSpec(BaseModel):
    """A positional argument slot."""

    model_config = ConfigDict(extra="forbid")

    name: str
    min_count: int = 0
    max_count: int | None = None
    choices: list[str] | None = None
    pass_through_rest: bool = False
    description: str = ""


class SubcommandSpec(BaseModel):
    """A subcommand node. May itself contain nested subcommands."""

    model_config = ConfigDict(extra="forbid")

    name: str
    description: str = ""
    aliases: list[str] = Field(default_factory=list)
    options: list[OptionSpec] = Field(default_factory=list)
    subcommands: dict[str, SubcommandSpec] = Field(default_factory=dict)
    positionals: list[PositionalSpec] = Field(default_factory=list)
    version_range: str | None = None
    deprecated: bool = False
    deprecated_message: str | None = None
    unknown_option_policy: Literal["closed", "open"] | None = None
    unknown_subcommand_policy: Literal["closed", "open"] | None = None
    option_style: Literal["posix", "npm"] | None = None
    external_subcommands: bool = False
    opaque: bool = False
    doc_ref: str | None = None

    def option_by_name(self, name: str) -> OptionSpec | None:
        for opt in self.options:
            if _option_matches(opt, name):
                return opt
        return None


class SpecSource(BaseModel):
    """Provenance of a command specification."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["verified-adapter", "local-help-snapshot", "official-docs", "trusted-help-probe"]
    references: list[str] = Field(default_factory=list)
    snapshot: str | None = None
    verified_at: str | None = None
    verified_version: str | None = None
    notes: str | None = None


class CommandSpec(BaseModel):
    """Version-aware specification for one executable."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = SCHEMA_VERSION
    name: str
    executable: str
    aliases: list[str] = Field(default_factory=list)
    description: str = ""
    version_tested: str
    version_range: str = "*"
    platforms: list[str] = Field(default_factory=lambda: ["cross-platform"])
    source: SpecSource
    confidence: Confidence = Confidence.HIGH
    adapter_version: str = ADAPTER_VERSION
    global_options: list[OptionSpec] = Field(default_factory=list)
    subcommands: dict[str, SubcommandSpec] = Field(default_factory=dict)
    positionals: list[PositionalSpec] = Field(default_factory=list)
    unknown_option_policy: Literal["closed", "open"] = "closed"
    unknown_subcommand_policy: Literal["closed", "open"] = "closed"
    option_style: Literal["posix", "npm"] = "posix"
    external_subcommands: bool = False
    plugin_capable: bool = False
    opaque: bool = False
    notes: str | None = None

    @field_validator("name", "executable")
    @classmethod
    def _no_null_bytes(cls, v: str) -> str:
        if "\x00" in v:
            raise ValueError("spec identifiers must not contain null bytes")
        return v


class SupportedCommand(BaseModel):
    """Entry returned by ``list_supported_commands``."""

    model_config = ConfigDict(extra="forbid")

    name: str
    executable: str
    aliases: list[str] = Field(default_factory=list)
    description: str = ""
    version_tested: str
    version_range: str
    subcommands: list[str] = Field(default_factory=list)
    nested_subcommands: dict[str, list[str]] = Field(default_factory=dict)
    option_count: int = 0
    source: SpecSource
    confidence: Confidence
    adapter_version: str
    spec_path: str | None = None
    kind: Literal["builtin", "cached-local"] = "builtin"


class Explanation(BaseModel):
    """Documentation for a finding code, optionally contextualised."""

    model_config = ConfigDict(extra="forbid")

    code: FindingCode
    title: str
    summary: str
    how_to_fix: str
    example_invalid: str | None = None
    example_valid: str | None = None
    findings: list[Finding] = Field(default_factory=list)


class ScanOccurrence(BaseModel):
    """One candidate command discovered while scanning."""

    model_config = ConfigDict(extra="forbid")

    file: str
    line: int
    source: str
    command: str
    status: Status | None = None
    skipped_reason: str | None = None
    findings: list[Finding] = Field(default_factory=list)


class ScanResult(BaseModel):
    """Result of scanning a file or repository."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = SCHEMA_VERSION
    tool_version: str
    root: str
    policy: Literal["off", "warn", "block-invalid", "block-unverified"] = "block-invalid"
    status: Status = Status.VALID
    exit_code: int = 0
    files_scanned: int = 0
    occurrences: list[ScanOccurrence] = Field(default_factory=list)
    counts: dict[str, int] = Field(default_factory=dict)
    original_commands_executed: Literal[False] = False


def _option_matches(opt: OptionSpec, name: str) -> bool:
    if opt.long and opt.long == name:
        return True
    if opt.short and opt.short == name:
        return True
    return name in opt.aliases


class FindingCatalogEntry(BaseModel):
    """Static documentation entry for a finding code."""

    model_config = ConfigDict(extra="forbid")

    code: FindingCode
    title: str
    summary: str
    how_to_fix: str
    example_invalid: str | None = None
    example_valid: str | None = None
