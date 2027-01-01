"""CmdProof static execution preflight.

``plan_command`` analyzes a proposed command *before* execution and returns a
deterministic, versioned execution profile for an AI coding harness. It runs the
existing CmdProof validator, inspects an optional read-only project context, and
never executes, starts, kills or approves anything.
"""

from __future__ import annotations

from pathlib import Path

from cmdproof._version import __version__
from cmdproof.models import ValidationResult
from cmdproof.registry import SpecStore, get_default_store
from cmdproof.validator import validate_command_text

from .context import ContextData, load_context
from .harness import HARNESS_IDS, KNOWN_HARNESS_IDS, normalize_harness, recommend_harness
from .models import (
    PREFLIGHT_CONTRACT,
    PREFLIGHT_SCHEMA_VERSION,
    CleanupRequirement,
    CompletionStrategy,
    ContextInspection,
    ExecutionProfile,
    HarnessGuidance,
    Interaction,
    Lifecycle,
    OutputBehavior,
    PreflightEvidence,
    PreflightResult,
    ProfileConfidence,
    RecommendedMode,
    RiskCode,
    RiskFinding,
    RiskSeverity,
    TimeoutRisk,
)
from .rules import SRC_VALIDATION, Classification, classify, derive_risks

__all__ = [
    "PREFLIGHT_CONTRACT",
    "PREFLIGHT_SCHEMA_VERSION",
    "HARNESS_IDS",
    "KNOWN_HARNESS_IDS",
    "plan_command",
    "normalize_harness",
    "recommend_harness",
    "Classification",
    "ContextInspection",
    "ExecutionProfile",
    "HarnessGuidance",
    "PreflightEvidence",
    "PreflightResult",
    "RiskFinding",
    "Lifecycle",
    "Interaction",
    "OutputBehavior",
    "RecommendedMode",
    "CompletionStrategy",
    "CleanupRequirement",
    "ProfileConfidence",
    "RiskSeverity",
    "RiskCode",
    "TimeoutRisk",
]


def _evidence_refs(classification: Classification) -> list[str]:
    refs: list[str] = []
    for source, reference, _detail in classification.evidence:
        if source == SRC_VALIDATION:
            continue
        if reference not in refs:
            refs.append(reference)
    return refs or [f"rule:{classification.rule_id}"]


def plan_command(
    command: str,
    *,
    shell: str = "posix",
    harness: str | None = None,
    context: str | Path | None = None,
    target_version: str | None = None,
    extension_context: bool = False,
    store: SpecStore | None = None,
) -> PreflightResult:
    """Return a deterministic static execution profile for *command*.

    Parameters
    ----------
    command:
        Simple POSIX-style command string (same input as ``validate_command``).
    shell:
        Passed through to the existing validator (``posix`` supported).
    harness:
        Optional harness id (``opencode``, ``claude-code``, ``codex``,
        ``cline``, ``vscode-copilot``) used only for documentation-based
        guidance. Guidance is never enforcement.
    context:
        Optional directory containing allowlisted read-only project files
        (``package.json``, ``pyproject.toml``, compose files, ``Makefile``).
        Files are treated as data and never executed/imported.
    """
    if not isinstance(command, str):
        raise ValueError("command must be a string")
    if harness is not None and not isinstance(harness, str):
        raise ValueError("harness must be a string or omitted")
    harness_key = normalize_harness(harness)
    context_data: ContextData | None = load_context(context)

    validation: ValidationResult = validate_command_text(
        command,
        shell=shell,
        target_version=target_version,
        store=store or get_default_store(),
        extension_context=extension_context,
    )
    classification = classify(validation, context_data)
    profile = classification.profile()

    evidence: list[PreflightEvidence] = [
        PreflightEvidence(
            source=SRC_VALIDATION,
            reference="command_validity.status",
            detail=f"{validation.status.value} (existing CmdProof validator; static; command not executed)",
        )
    ]
    for source, reference, detail in classification.evidence:
        evidence.append(PreflightEvidence(source=source, reference=reference, detail=detail))

    refs = _evidence_refs(classification)
    risks = [
        RiskFinding(
            code=RiskCode(code),
            severity=RiskSeverity(severity),
            message=message,
            evidence_refs=list(refs),
        )
        for code, severity, message in derive_risks(classification, validity_status=validation.status.value)
    ]

    context_summary: ContextInspection | None = None
    if context_data is not None:
        context_summary = ContextInspection(
            inspected_files=list(context_data.inspected_files),
            resolved_command=classification.resolved_command,
            resolution_chain=list(classification.resolution_chain),
            notes=list(context_data.notes),
        )

    requested_harness = None if harness_key == "generic" else harness_key
    return PreflightResult(
        schema_version=PREFLIGHT_SCHEMA_VERSION,
        contract=PREFLIGHT_CONTRACT,
        tool_version=__version__,
        command=command,
        shell=shell,
        harness=requested_harness,
        command_validity=validation,
        execution_profile=profile,
        risk_findings=risks,
        recommended_harness_behavior=recommend_harness(profile, requested_harness),
        execution_authorization="NOT_EVALUATED",
        original_command_executed=False,
        evidence=evidence,
        context=context_summary,
    )
