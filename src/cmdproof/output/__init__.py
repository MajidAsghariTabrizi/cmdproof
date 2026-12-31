"""Renderers: human text, JSON and SARIF 2.1.0."""

from __future__ import annotations

import json
from typing import Any

from cmdproof.models import (
    EvidenceSource,
    Finding,
    FindingCode,
    ScanResult,
    Severity,
    Status,
    ValidationResult,
)

RESET = "\x1b[0m"
BOLD = "\x1b[1m"
DIM = "\x1b[2m"
RED = "\x1b[31m"
GREEN = "\x1b[32m"
YELLOW = "\x1b[33m"
BLUE = "\x1b[34m"
CYAN = "\x1b[36m"

STATUS_COLOR = {
    Status.VALID: GREEN,
    Status.INVALID: RED,
    Status.UNVERIFIED: YELLOW,
    Status.UNSUPPORTED: CYAN,
}

SOURCE_LABEL = {
    EvidenceSource.BUILTIN_SPEC: "Built-in command specification",
    EvidenceSource.CACHED_LOCAL_SPEC: "Cached local specification (explicit help probe)",
    EvidenceSource.TRUSTED_HELP_PROBE: "Trusted help probe",
    EvidenceSource.BUILTIN_WRAPPER: "Built-in wrapper specification",
    EvidenceSource.NONE: "No verified specification",
}


def _c(text: str, color: str, enabled: bool) -> str:
    return f"{color}{text}{RESET}" if enabled else text


def _evidence_line(finding: Finding) -> str:
    ev = finding.evidence
    label = SOURCE_LABEL.get(ev.source, ev.source.value)
    details = []
    if ev.spec_name:
        ver = ev.spec_version or "?"
        details.append(f"{ev.spec_name} {ver}")
    if ev.reference and ev.reference != "none":
        details.append(ev.reference)
    return f"{label} ({', '.join(details)})" if details else label


def _token_label(code: FindingCode) -> str:
    return {
        FindingCode.UNKNOWN_OPTION: "Invalid option",
        FindingCode.UNKNOWN_SUBCOMMAND: "Unknown subcommand",
        FindingCode.MISSING_OPTION_VALUE: "Option",
        FindingCode.INVALID_OPTION_VALUE: "Invalid value",
        FindingCode.INVALID_ARGUMENT_VALUE: "Invalid argument",
        FindingCode.UNEXPECTED_ARGUMENT: "Unexpected argument",
        FindingCode.MISSING_REQUIRED_ARGUMENT: "Missing argument",
        FindingCode.DUPLICATE_CONFLICT: "Conflicting option",
        FindingCode.DEPRECATED_OPTION: "Deprecated option",
        FindingCode.DEPRECATED_SUBCOMMAND: "Deprecated subcommand",
        FindingCode.VERSION_MISMATCH: "Target version",
        FindingCode.UNVERIFIED_COMMAND: "Unverified token",
        FindingCode.UNKNOWN_COMMAND: "Unknown command",
        FindingCode.UNSUPPORTED_SYNTAX: "Unsupported syntax",
    }.get(code, "Token")


def render_text(result: ValidationResult, *, color: bool = False) -> str:
    """Render a ValidationResult for humans (matches the documented CLI example)."""
    lines: list[str] = []
    lines.append(_c(f"CmdProof {result.tool_version}", BOLD, color))
    lines.append("")
    status_text = {
        Status.VALID: "VALID COMMAND",
        Status.INVALID: "INVALID COMMAND",
        Status.UNVERIFIED: "UNVERIFIED COMMAND",
        Status.UNSUPPORTED: "UNSUPPORTED COMMAND",
    }[result.status]
    lines.append(_c(status_text, BOLD + STATUS_COLOR[result.status], color))
    lines.append("")
    if result.original_command is not None:
        lines.append(f"Command: {result.original_command}")
    elif result.argv:
        lines.append("Argv: " + " ".join(result.argv))
    if result.executable:
        lines.append(f"Executable: {result.executable}")
    if result.wrapper_chain:
        lines.append(f"Wrapper: {' -> '.join(result.wrapper_chain)}")
    if result.subcommand:
        lines.append(f"Subcommand: {' '.join(result.subcommand)}")
    if result.spec:
        lines.append(
            f"Specification: {result.spec.name} {result.spec.version_tested} "
            f"(range {result.spec.version_range}, source: {result.spec.source}, "
            f"confidence: {result.spec.confidence.value})"
        )
    lines.append(f"Summary: {result.summary}")
    lines.append("")

    if not result.findings:
        lines.append("No findings.")
    for idx, f in enumerate(result.findings, start=1):
        lines.append(_c(f"Finding {idx}/{len(result.findings)}:", BOLD, color))
        lines.append(f"  {f.code.value}")
        lines.append(f"  {f.message}")
        if f.token:
            lines.append(f"  {_token_label(f.code)}:")
            lines.append(f"    {f.token}")
        if f.suggestion:
            conf = f" (confidence: {f.suggestion_confidence.value})" if f.suggestion_confidence else ""
            lines.append("  Suggested correction:")
            lines.append(f"    {f.suggestion}{conf}")
        lines.append("  Evidence:")
        lines.append(f"    {_evidence_line(f)}")
        lines.append("  Confidence:")
        lines.append(f"    {f.confidence.value.upper()} ({'definitive' if f.definitive else 'inferred'})")
        if f.doc_ref:
            lines.append(f"  Docs: {f.doc_ref}")
        lines.append("")

    lines.append("Original command was NOT executed.")
    return "\n".join(lines)


def render_json(result: ValidationResult | ScanResult) -> str:
    return json.dumps(result.model_dump(mode="json"), indent=2, ensure_ascii=False)


def _sarif_rule(code: FindingCode) -> dict[str, Any]:
    from cmdproof.evidence import CATALOG

    entry = CATALOG.get(code)
    return {
        "id": code.value,
        "name": code.value,
        "shortDescription": {"text": entry.title if entry else code.value},
        "fullDescription": {"text": entry.summary if entry else code.value},
        "help": {"text": entry.how_to_fix if entry else ""},
        "defaultConfiguration": {"level": "error" if code in _ERROR_CODES else "warning"},
    }


_ERROR_CODES = {
    FindingCode.UNKNOWN_COMMAND,
    FindingCode.UNKNOWN_SUBCOMMAND,
    FindingCode.UNKNOWN_OPTION,
    FindingCode.MISSING_OPTION_VALUE,
    FindingCode.INVALID_OPTION_VALUE,
    FindingCode.INVALID_ARGUMENT_VALUE,
    FindingCode.UNEXPECTED_ARGUMENT,
    FindingCode.MISSING_REQUIRED_ARGUMENT,
    FindingCode.UNSUPPORTED_SYNTAX,
}


def _sarif_result(
    finding: Finding,
    *,
    rule_index: dict[str, int],
    artifact: str | None = None,
    line: int | None = None,
) -> dict[str, Any]:
    level = "error" if finding.severity == Severity.ERROR else "warning" if finding.severity == Severity.WARNING else "note"
    message = finding.message
    if finding.suggestion:
        message += f" (suggested correction: {finding.suggestion})"
    res: dict[str, Any] = {
        "ruleId": finding.code.value,
        "ruleIndex": rule_index[finding.code.value],
        "level": level,
        "message": {"text": message},
        "properties": {
            "token": finding.token,
            "suggestion": finding.suggestion,
            "confidence": finding.confidence.value,
            "definitive": finding.definitive,
            "evidenceSource": finding.evidence.source.value,
            "evidenceReference": finding.evidence.reference,
        },
    }
    if artifact is not None:
        loc: dict[str, Any] = {"artifactLocation": {"uri": artifact}}
        if line is not None and line > 0:
            loc["region"] = {"startLine": line}
        res["locations"] = [{"physicalLocation": loc}]
    return res


def build_sarif(
    findings: list[Finding],
    *,
    tool_version: str,
    artifact: str | None = None,
    line: int | None = None,
) -> dict[str, Any]:
    codes = sorted({f.code.value for f in findings})
    rules = []
    rule_index: dict[str, int] = {}
    for i, code in enumerate(codes):
        rule_index[code] = i
        rules.append(_sarif_rule(FindingCode(code)))
    results = [_sarif_result(f, rule_index=rule_index, artifact=artifact, line=line) for f in findings]
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "CmdProof",
                        "informationUri": "https://github.com/MajidAsghariTabrizi/cmdproof",
                        "version": tool_version,
                        "rules": rules,
                    }
                },
                "results": results,
            }
        ],
    }


def render_sarif_result(result: ValidationResult) -> str:
    sarif = build_sarif(result.findings, tool_version=result.tool_version)
    return json.dumps(sarif, indent=2, ensure_ascii=False)


def render_sarif_scan(scan: ScanResult) -> str:
    findings: list[Finding] = []
    locations: list[tuple[str, int]] = []
    for occ in scan.occurrences:
        for f in occ.findings:
            findings.append(f)
            locations.append((occ.file, occ.line))
    rules_codes = sorted({f.code.value for f in findings})
    rule_index = {code: i for i, code in enumerate(rules_codes)}
    rules = [_sarif_rule(FindingCode(code)) for code in rules_codes]
    results = []
    for f, (artifact, line) in zip(findings, locations, strict=False):
        results.append(_sarif_result(f, rule_index=rule_index, artifact=artifact, line=line))
    sarif = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "CmdProof",
                        "informationUri": "https://github.com/MajidAsghariTabrizi/cmdproof",
                        "version": scan.tool_version,
                        "rules": rules,
                    }
                },
                "results": results,
            }
        ],
    }
    return json.dumps(sarif, indent=2, ensure_ascii=False)


def render_scan_text(scan: ScanResult, *, color: bool = False) -> str:
    lines: list[str] = []
    lines.append(_c(f"CmdProof {scan.tool_version} — repository scan", BOLD, color))
    lines.append(f"Root: {scan.root}")
    lines.append(f"Policy: {scan.policy}")
    status_line = f"{scan.status.value} ({scan.files_scanned} files scanned, {scan.counts.get('occurrences', 0)} candidate commands)"
    lines.append(_c(status_line, BOLD + STATUS_COLOR[scan.status], color))
    lines.append("")
    for occ in scan.occurrences:
        if occ.status is None:
            continue
        loc = f"{occ.file}:{occ.line}"
        if occ.status == Status.VALID:
            if occ.findings:
                lines.append(_c(f"  VALID (with notes)  {loc}  {occ.command}", YELLOW, color))
                for f in occ.findings:
                    lines.append(f"      {f.code.value}: {f.message}")
            continue
        color_code = STATUS_COLOR[occ.status]
        lines.append(_c(f"  {occ.status.value:11} {loc}  {occ.command}", color_code, color))
        for f in occ.findings:
            if f.severity == Severity.INFO:
                continue
            extra = f" -> {f.suggestion}" if f.suggestion else ""
            lines.append(f"      {f.code.value}: {f.message}{extra}")
    lines.append("")
    summary_bits = ", ".join(f"{k}={v}" for k, v in sorted(scan.counts.items()))
    lines.append(f"Counts: {summary_bits}")
    lines.append("Original commands were NOT executed.")
    return "\n".join(lines)
