"""CrewAI native tool wrapper.

Requires ``crewai`` (``pip install crewai``). CrewAI can also consume CmdProof
through MCP (``MCPServerStdio`` pointing at ``cmdproof mcp serve --transport stdio``);
see ``integrations/crewai/README.md``.

Example::

    from crewai import Agent
    from cmdproof.integrations.crewai import cmdproof_validate_tool

    agent = Agent(
        role="Software Engineer",
        goal="Implement reliable software changes",
        backstory="An engineering agent that validates commands before running them.",
        tools=[cmdproof_validate_tool()],
    )
"""

from __future__ import annotations

from typing import Any, Type

from pydantic import BaseModel, Field

from cmdproof.api import validate_command

CMD_PROOF_TOOL_DESCRIPTION = (
    "Validate a proposed shell command (simple POSIX syntax only) against verified CLI "
    "specifications without executing it. Returns JSON with status VALID, INVALID, UNVERIFIED "
    "or UNSUPPORTED, structured findings with evidence and suggested corrections. "
    "VALID means the command matches the specification, NOT that it is safe or authorized."
)


class CmdProofValidateInput(BaseModel):
    """Arguments for the CmdProof CrewAI tool."""

    command: str = Field(description="The shell command string to validate (simple POSIX syntax).")


def cmdproof_validate_tool() -> Any:
    """Return a CrewAI ``BaseTool`` named ``cmdproof_validate_command``."""
    try:
        from crewai.tools import BaseTool
    except ImportError as exc:  # pragma: no cover - depends on optional package
        raise ImportError("The CrewAI wrapper requires 'crewai'. Install it with: pip install crewai") from exc

    class CmdProofValidateTool(BaseTool):
        name: str = "cmdproof_validate_command"
        description: str = CMD_PROOF_TOOL_DESCRIPTION
        args_schema: Type[BaseModel] = CmdProofValidateInput

        def _run(self, command: str) -> str:
            return validate_command(command).model_dump_json()

    return CmdProofValidateTool()


__all__ = ["CMD_PROOF_TOOL_DESCRIPTION", "CmdProofValidateInput", "cmdproof_validate_tool"]
