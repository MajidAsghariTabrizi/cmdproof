"""Deterministic, evidence-aware command correction plans.

CmdProof never executes commands. A :class:`CorrectionPlan` describes how an
invalid command could be corrected using only the high-confidence suggestions
that the validator derived from a verified specification, and what happens when
the corrected command is re-validated.

Design rules:
  * Only *high-confidence* suggestions are applied automatically to the
    ``corrected_command``. Medium/low-confidence suggestions are exposed as
    review options (``options`` with ``applied=False``) and never silently
    applied.
  * Token replacement is skipped when the token is ambiguous (occurs more than
    once and no single boundary-delimited occurrence can be identified).
  * Every applied step is re-validated with the same engine, so the caller knows
    whether the proposed correction actually resolves the problem.
  * The original command is preserved in full; nothing is executed.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from cmdproof._version import __version__
from cmdproof.models import (
    SCHEMA_VERSION,
    Confidence,
    Finding,
    FindingCode,
    Severity,
    SpecInfo,
    Status,
    ValidationResult,
)
from cmdproof.registry import SpecStore
from cmdproof.validator import validate_command_text

MAX_CORRECTION_STEPS = 4

_BOUNDARY_CHARS = set(" \t\n\"'=")


class CorrectionStep(BaseModel):
    """One applied, high-confidence token replacement followed by re-validation."""

    model_config = ConfigDict(extra="forbid")

    index: int
    finding_code: FindingCode
    token: str
    replacement: str
    confidence: Confidence
    reason: str
    evidence_reference: str | None = None
    corrected_command: str
    validation_status: Status
    remaining_issue_count: int


class CorrectionOption(BaseModel):
    """A candidate correction, applied or only proposed for human review."""

    model_config = ConfigDict(extra="forbid")

    finding_code: FindingCode
    token: str
    replacement: str | None = None
    confidence: Confidence | None = None
    applied: bool
    requires_review: bool
    reason: str
    evidence_reference: str | None = None
    preview_command: str | None = None
    preview_status: Status | None = None


class CorrectionPlan(BaseModel):
    """Structured Validate -> Explain -> Correct -> Revalidate representation."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = SCHEMA_VERSION
    tool_version: str = __version__
    correction_schema: Literal["cmdproof-correction-v1"] = "cmdproof-correction-v1"
    original_command: str
    original_status: Status
    original_summary: str
    corrected_command: str | None = None
    corrected_status: Status | None = None
    corrected_summary: str | None = None
    changed: bool = False
    confidence: Confidence | None = None
    requires_review: bool = False
    steps: list[CorrectionStep] = Field(default_factory=list)
    options: list[CorrectionOption] = Field(default_factory=list)
    remaining_findings: int = 0
    spec: SpecInfo | None = None
    original_command_executed: Literal[False] = False


def _is_boundary(command: str, index: int, length: int) -> bool:
    before = command[index - 1] if index > 0 else ""
    after = command[index + length] if index + length < len(command) else ""
    return (not before or before in _BOUNDARY_CHARS) and (not after or after in _BOUNDARY_CHARS)


def replace_token(command: str, token: str, replacement: str) -> str | None:
    """Replace ``token`` with ``replacement`` only when its position is unambiguous.

    Preference order:
      1. a single boundary-delimited occurrence (whitespace, quote or ``=`` on
         both sides),
      2. a single substring occurrence anywhere.

    Returns ``None`` when the token does not occur or the location is ambiguous.
    """
    if not token or not replacement or token == replacement:
        return None
    positions: list[int] = []
    start = 0
    while True:
        idx = command.find(token, start)
        if idx < 0:
            break
        positions.append(idx)
        start = idx + 1
    if not positions:
        return None
    bounded = [i for i in positions if _is_boundary(command, i, len(token))]
    if len(bounded) == 1:
        idx = bounded[0]
    elif len(positions) == 1:
        idx = positions[0]
    else:
        return None
    return command[:idx] + replacement + command[idx + len(token) :]


def _reason_for(finding: Finding, spec: SpecInfo | None) -> str:
    confidence = finding.suggestion_confidence.value if finding.suggestion_confidence else "unknown"
    target = f"{spec.name} {spec.version_tested}" if spec else "the verified specification"
    code = finding.code.value
    if code == FindingCode.UNKNOWN_OPTION.value:
        return f"closest known option in the {target} specification ({confidence} confidence)"
    if code == FindingCode.UNKNOWN_SUBCOMMAND.value:
        return f"closest known subcommand in the {target} specification ({confidence} confidence)"
    if code in (FindingCode.INVALID_OPTION_VALUE.value, FindingCode.INVALID_ARGUMENT_VALUE.value):
        return f"documented value in the {target} specification ({confidence} confidence)"
    return f"single-token suggestion from the {target} specification ({confidence} confidence)"


def _issue_count(result: ValidationResult) -> int:
    return sum(1 for f in result.findings if f.severity == Severity.ERROR)


def build_correction(
    command: str,
    *,
    target_version: str | None = None,
    store: SpecStore | None = None,
    extension_context: bool = False,
) -> CorrectionPlan:
    """Build a deterministic correction plan for ``command``.

    The command is validated statically, never executed. High-confidence
    single-token suggestions are applied one step at a time and re-validated;
    other suggestions are returned as review-only options.
    """
    result = validate_command_text(
        command,
        target_version=target_version,
        store=store,
        extension_context=extension_context,
    )
    original = result
    current = command
    steps: list[CorrectionStep] = []
    options: list[CorrectionOption] = []
    tried_tokens: set[tuple[int, str, str]] = set()
    requires_review = False

    for _ in range(MAX_CORRECTION_STEPS):
        candidate: tuple[Finding, str] | None = None
        for finding in result.findings:
            if not finding.token or not finding.suggestion:
                continue
            if finding.suggestion_confidence != Confidence.HIGH:
                continue
            key = (len(steps), finding.token, finding.suggestion)
            if key in tried_tokens:
                continue
            proposed = replace_token(current, finding.token, finding.suggestion)
            if proposed is None:
                continue
            tried_tokens.add(key)
            candidate = (finding, proposed)
            break
        if candidate is None:
            break
        finding, proposed = candidate
        revalidated = validate_command_text(
            proposed,
            target_version=target_version,
            store=store,
            extension_context=extension_context,
        )
        reason = _reason_for(finding, revalidated.spec)
        steps.append(
            CorrectionStep(
                index=len(steps) + 1,
                finding_code=finding.code,
                token=finding.token or "",
                replacement=finding.suggestion or "",
                confidence=finding.suggestion_confidence or Confidence.HIGH,
                reason=reason,
                evidence_reference=finding.evidence.reference if finding.evidence else None,
                corrected_command=proposed,
                validation_status=revalidated.status,
                remaining_issue_count=_issue_count(revalidated),
            )
        )
        options.append(
            CorrectionOption(
                finding_code=finding.code,
                token=finding.token or "",
                replacement=finding.suggestion,
                confidence=finding.suggestion_confidence,
                applied=True,
                requires_review=False,
                reason=reason,
                evidence_reference=finding.evidence.reference if finding.evidence else None,
                preview_command=proposed,
                preview_status=revalidated.status,
            )
        )
        current = proposed
        result = revalidated
        if _issue_count(result) == 0:
            break

    # Remaining suggestions after the automated passes: expose as review-only.
    for finding in result.findings:
        if not finding.token or not finding.suggestion:
            continue
        preview = replace_token(current, finding.token, finding.suggestion)
        if preview is not None and any(
            o.applied and o.token == finding.token and o.replacement == finding.suggestion for o in options
        ):
            # Already applied but still reported (should be rare); keep visible.
            pass
        requires_review = True
        options.append(
            CorrectionOption(
                finding_code=finding.code,
                token=finding.token,
                replacement=finding.suggestion,
                confidence=finding.suggestion_confidence,
                applied=False,
                requires_review=True,
                reason=_reason_for(finding, result.spec)
                + "; not applied automatically because it is not a high-confidence single-token fix"
                if finding.suggestion_confidence != Confidence.HIGH
                else _reason_for(finding, result.spec) + "; not applied automatically because the token position is ambiguous",
                evidence_reference=finding.evidence.reference if finding.evidence else None,
                preview_command=preview,
                preview_status=None,
            )
        )

    changed = bool(steps)
    if not changed:
        current = original.original_command or command
    remaining = _issue_count(result)
    if remaining > 0:
        requires_review = True
    confidence: Confidence | None = None
    if changed:
        confidence = Confidence.HIGH if remaining == 0 and result.status == Status.VALID else Confidence.MEDIUM
    return CorrectionPlan(
        original_command=original.original_command or command,
        original_status=original.status,
        original_summary=original.summary,
        corrected_command=current if changed else None,
        corrected_status=result.status if changed else None,
        corrected_summary=result.summary if changed else None,
        changed=changed,
        confidence=confidence,
        requires_review=requires_review,
        steps=steps,
        options=options,
        remaining_findings=remaining,
        spec=result.spec or original.spec,
    )


__all__ = [
    "CorrectionOption",
    "CorrectionPlan",
    "CorrectionStep",
    "build_correction",
    "replace_token",
]
