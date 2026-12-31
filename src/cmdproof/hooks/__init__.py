"""Native pre-execution hook handlers for Claude Code and OpenAI Codex.

Both hosts send a JSON object on stdin for ``PreToolUse`` events. The handler:

1. reads the hook JSON from stdin,
2. extracts the proposed shell command (``tool_input.command``),
3. validates it with the CmdProof engine,
4. blocks only according to the configured policy, and
5. never approves execution on CmdProof's behalf.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Literal

from cmdproof.models import Finding, Severity, Status, ValidationResult
from cmdproof.registry import SpecStore
from cmdproof.validator import validate_command_text

Harness = Literal["claude-code", "codex"]
HOOK_POLICIES = ("off", "warn", "block-invalid", "block-unverified")
SHELL_TOOL_NAMES = {"Bash", "bash", "shell", "Shell", "exec_command", "local_shell"}


@dataclass
class HookDecision:
    """Result of handling a PreToolUse payload."""

    output: dict[str, Any] | None
    exit_code: int
    decision: Literal["deny", "none"]
    reason: str | None = None
    result: ValidationResult | None = None


def _error_findings(result: ValidationResult) -> list[Finding]:
    return [f for f in result.findings if f.severity == Severity.ERROR]


def _summarize(result: ValidationResult) -> str:
    parts: list[str] = []
    for f in result.findings[:5]:
        if f.severity == Severity.INFO:
            continue
        piece = f"{f.code.value}: {f.message}"
        if f.suggestion:
            piece += f" Suggested correction: {f.suggestion}."
        parts.append(piece)
    if len(result.findings) > 5:
        parts.append(f"... and {len(result.findings) - 5} more finding(s).")
    errors = _error_findings(result)
    if result.status == Status.INVALID:
        head = f"CmdProof: INVALID command ({len(errors)} error(s))."
    elif result.status == Status.UNVERIFIED:
        head = "CmdProof: UNVERIFIED command (not validated against a specification)."
    elif result.status == Status.UNSUPPORTED:
        head = "CmdProof: UNSUPPORTED shell syntax."
    else:
        head = f"CmdProof: {result.status.value}."
    body = " ".join(parts)
    tail = " The command was NOT executed. Fix it and validate again."
    return f"{head} {body}{tail}".strip()


def decide(result: ValidationResult, *, policy: str) -> tuple[bool, str]:
    """Return (should_block, reason) for a validation result under a policy."""
    if policy == "off" or policy == "warn":
        return False, ""
    if result.status == Status.INVALID and policy in ("block-invalid", "block-unverified"):
        return True, _summarize(result)
    if result.status in (Status.UNVERIFIED, Status.UNSUPPORTED) and policy == "block-unverified":
        return True, _summarize(result)
    return False, ""


def handle_hook_payload(
    payload: Any,
    *,
    harness: Harness = "claude-code",
    policy: str = "block-invalid",
    target_version: str | None = None,
    store: SpecStore | None = None,
) -> HookDecision:
    """Handle an already parsed PreToolUse hook payload."""
    if policy not in HOOK_POLICIES:
        raise ValueError(f"unknown hook policy {policy!r}; expected one of {', '.join(HOOK_POLICIES)}")
    if not isinstance(payload, dict):
        return HookDecision(output=None, exit_code=0, decision="none", reason="payload is not an object")
    tool_name = payload.get("tool_name")
    tool_input = payload.get("tool_input")
    if not isinstance(tool_name, str) or tool_name not in SHELL_TOOL_NAMES:
        return HookDecision(output=None, exit_code=0, decision="none", reason="not a shell tool call")
    if not isinstance(tool_input, dict):
        return HookDecision(output=None, exit_code=0, decision="none", reason="missing tool_input")
    command = tool_input.get("command")
    if not isinstance(command, str) or not command.strip():
        return HookDecision(output=None, exit_code=0, decision="none", reason="missing command")
    if policy == "off":
        return HookDecision(output=None, exit_code=0, decision="none", reason="policy is off")

    result = validate_command_text(command, target_version=target_version, store=store)
    should_block, reason = decide(result, policy=policy)
    if not should_block:
        return HookDecision(output=None, exit_code=0, decision="none", result=result, reason="allowed to proceed to normal permission flow")

    output = {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }
    return HookDecision(output=output, exit_code=0, decision="deny", reason=reason, result=result)


def handle_hook_stdin_text(
    text: str,
    *,
    harness: Harness = "claude-code",
    policy: str = "block-invalid",
    target_version: str | None = None,
    store: SpecStore | None = None,
) -> HookDecision:
    """Parse hook JSON from stdin text and decide. Malformed input fails open."""
    try:
        payload = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return HookDecision(output=None, exit_code=0, decision="none", reason="malformed hook JSON; no decision")
    return handle_hook_payload(payload, harness=harness, policy=policy, target_version=target_version, store=store)


def render_hook_output(decision: HookDecision) -> str:
    """Serialize a hook decision for stdout (empty string means no decision)."""
    if decision.output is None:
        return ""
    return json.dumps(decision.output, ensure_ascii=False)
