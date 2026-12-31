"""LangChain tool wrapper.

Requires ``langchain-core`` (``pip install langchain-core``).

Example::

    from cmdproof.integrations.langchain import cmdproof_validate_tool

    tools = [cmdproof_validate_tool()]
    result = tools[0].invoke({"command": "pytest --verbsoe"})
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from cmdproof.api import validate_command

CMD_PROOF_TOOL_DESCRIPTION = (
    "Validate a proposed shell command (simple POSIX syntax only) against verified CLI "
    "specifications without executing it. Returns JSON with status VALID, INVALID, UNVERIFIED "
    "or UNSUPPORTED, structured findings with evidence and suggested corrections. "
    "VALID means the command matches the specification, NOT that it is safe or authorized."
)


class CmdProofValidateInput(BaseModel):
    """Arguments for the CmdProof LangChain tool."""

    command: str = Field(description="The shell command string to validate (simple POSIX syntax).")


def _validate(command: str) -> str:
    return validate_command(command).model_dump_json()


def cmdproof_validate_tool() -> Any:
    """Return a LangChain ``StructuredTool`` named ``cmdproof_validate_command``."""
    try:
        from langchain_core.tools import StructuredTool
    except ImportError as exc:  # pragma: no cover - depends on optional package
        raise ImportError(
            "The LangChain wrapper requires 'langchain-core'. Install it with: pip install langchain-core"
        ) from exc
    return StructuredTool.from_function(
        func=_validate,
        name="cmdproof_validate_command",
        description=CMD_PROOF_TOOL_DESCRIPTION,
        args_schema=CmdProofValidateInput,
    )


__all__ = ["CMD_PROOF_TOOL_DESCRIPTION", "CmdProofValidateInput", "cmdproof_validate_tool"]
