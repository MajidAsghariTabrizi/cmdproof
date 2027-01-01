"""Human-readable renderer for execution preflight results."""

from __future__ import annotations

from .models import PreflightResult


def render_preflight_text(result: PreflightResult) -> str:
    """Render a PreflightResult deterministically for terminal output."""
    profile = result.execution_profile
    guidance = result.recommended_harness_behavior
    lines: list[str] = []
    lines.append(f"CmdProof {result.tool_version} — execution preflight (static; NOT execution approval)")
    lines.append("")
    lines.append(f"COMMAND: {result.command}")
    lines.append(f"COMMAND VALIDITY: {result.command_validity.status.value} — {result.command_validity.summary}")
    if result.context is not None:
        files = ", ".join(result.context.inspected_files) if result.context.inspected_files else "none"
        lines.append(f"CONTEXT: inspected {files}")
        if result.context.resolved_command:
            lines.append(f"RESOLVED COMMAND: {result.context.resolved_command}")
    lines.append("")
    lines.append("EXECUTION PROFILE")
    lines.append(f"  lifecycle: {profile.lifecycle.value}")
    lines.append(f"  interaction: {profile.interaction.value}")
    lines.append(f"  output: {profile.output.value}")
    lines.append(f"  recommended_mode: {profile.recommended_mode.value}")
    lines.append(f"  completion_strategy: {profile.completion_strategy.value}")
    lines.append(f"  cleanup_requirement: {profile.cleanup_requirement.value}")
    lines.append(f"  confidence: {profile.confidence.value}")
    lines.append("")
    lines.append("RISK FINDINGS")
    if result.risk_findings:
        for risk in result.risk_findings:
            lines.append(f"  [{risk.severity.value}] {risk.code.value}: {risk.message}")
    else:
        lines.append("  none")
    lines.append("")
    lines.append(f"RECOMMENDED HARNESS BEHAVIOR — {guidance.display_name} (guidance only; not enforced)")
    lines.append(f"  run_mode: {guidance.run_mode.value} (background_required={str(guidance.background_required).lower()}, interactive_terminal_required={str(guidance.interactive_terminal_required).lower()})")
    lines.append(f"  timeout_risk: {guidance.timeout_risk.value}")
    lines.append(f"  action: {guidance.action}")
    lines.append(f"  cancellation: {guidance.cancellation}")
    lines.append(f"  output_handling: {guidance.output_handling}")
    lines.append(f"  cleanup: {guidance.cleanup}")
    if guidance.source_refs:
        lines.append("  sources:")
        for ref in guidance.source_refs:
            lines.append(f"    - {ref}")
    lines.append("")
    lines.append("EVIDENCE")
    for item in result.evidence:
        lines.append(f"  - [{item.source}] {item.reference}: {item.detail}")
    if result.context is not None and result.context.resolution_chain:
        lines.append("  resolution chain:")
        for step in result.context.resolution_chain:
            lines.append(f"    - {step}")
    lines.append("")
    lines.append(f"EXECUTION AUTHORIZATION: {result.execution_authorization}")
    lines.append(f"original_command_executed: {str(result.original_command_executed).lower()}")
    return "\n".join(lines)
