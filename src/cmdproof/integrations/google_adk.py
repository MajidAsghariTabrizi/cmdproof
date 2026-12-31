"""Google Agent Development Kit (ADK) native function tool wrapper.

Requires ``google-adk`` (``pip install google-adk``). ADK can also consume
CmdProof over MCP (``McpToolset`` with ``StdioConnectionParams``); see
``integrations/google-adk/README.md``.

Example::

    from google.adk.agents import Agent
    from cmdproof.integrations.google_adk import cmdproof_function_tool

    root_agent = Agent(
        name="engineering_agent",
        model="gemini-2.5-flash",
        instruction="Validate proposed shell commands with CmdProof before executing them.",
        tools=[cmdproof_function_tool()],
    )
"""

from __future__ import annotations

from typing import Any, Dict

from cmdproof.api import validate_command

CMD_PROOF_TOOL_DESCRIPTION = (
    "Validate a proposed shell command (simple POSIX syntax only) against verified CLI "
    "specifications without executing it. Returns a JSON-serialisable dict with status VALID, "
    "INVALID, UNVERIFIED or UNSUPPORTED, structured findings with evidence and suggested "
    "corrections. VALID means the command matches the specification, NOT that it is safe."
)


def cmdproof_validate_command(command: str) -> Dict[str, Any]:
    """Validate a proposed shell command without executing it.

    Args:
        command: The shell command string to validate (simple POSIX syntax).

    Returns:
        A dict with validation status, findings, evidence and suggested corrections.
    """
    return validate_command(command).model_dump(mode="json")


def cmdproof_function_tool() -> Any:
    """Return a Google ADK ``FunctionTool`` wrapping ``cmdproof_validate_command``."""
    try:
        from google.adk.tools import FunctionTool
    except ImportError as exc:  # pragma: no cover - depends on optional package
        raise ImportError(
            "The Google ADK wrapper requires 'google-adk'. Install it with: pip install google-adk"
        ) from exc
    return FunctionTool(func=cmdproof_validate_command)


__all__ = ["CMD_PROOF_TOOL_DESCRIPTION", "cmdproof_function_tool", "cmdproof_validate_command"]
