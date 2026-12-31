"""OpenAI Agents SDK wrapper.

Requires the optional ``openai-agents`` package (``pip install openai-agents``).

Example::

    from agents import Agent, Runner
    from cmdproof.integrations.openai_agents import cmdproof_tool

    agent = Agent(
        name="Engineering Agent",
        instructions="Validate proposed shell commands with CmdProof before executing them.",
        tools=[cmdproof_tool()],
    )
"""

from __future__ import annotations

from typing import Any

from cmdproof.api import validate_command

CMD_PROOF_TOOL_DESCRIPTION = (
    "Validate a proposed shell command (simple POSIX syntax only) against verified CLI "
    "specifications without executing it. Returns JSON with status VALID, INVALID, UNVERIFIED "
    "or UNSUPPORTED, structured findings with evidence and suggested corrections. "
    "VALID means the command matches the specification, NOT that it is safe or authorized. "
    "Pipelines, lists, redirections, substitutions and expansions return UNSUPPORTED."
)


def cmdproof_tool() -> Any:
    """Return a native OpenAI Agents SDK ``FunctionTool`` named ``cmdproof_validate_command``."""
    try:
        from agents import function_tool
    except ImportError as exc:  # pragma: no cover - depends on optional package
        raise ImportError(
            "The OpenAI Agents SDK wrapper requires the 'openai-agents' package. "
            "Install it with: pip install openai-agents"
        ) from exc

    @function_tool(name_override="cmdproof_validate_command", description_override=CMD_PROOF_TOOL_DESCRIPTION)
    def cmdproof_validate_command(command: str) -> str:
        """Validate a proposed shell command without executing it.

        Args:
            command: The shell command string to validate (simple POSIX syntax).
        """
        return validate_command(command).model_dump_json()

    return cmdproof_validate_command


__all__ = ["CMD_PROOF_TOOL_DESCRIPTION", "cmdproof_tool"]
