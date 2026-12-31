"""Small helpers shared by validator modules."""

from __future__ import annotations

from cmdproof.models import Evidence, EvidenceSource


def finding_evidence(source: EvidenceSource, reference: str, explanation: str | None = None) -> Evidence:
    return Evidence(source=source, reference=reference, explanation=explanation)
