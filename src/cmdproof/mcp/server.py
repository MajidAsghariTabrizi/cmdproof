"""Model Context Protocol server for CmdProof.

Uses the official MCP Python SDK (``mcp`` package, server API ``MCPServer`` in
mcp >= 2.4). Local stdio transport is the primary and only transport in v0.1.
No tool ever executes the command it validates.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any

from cmdproof._version import __version__
from cmdproof.evidence import CATALOG
from cmdproof.models import SCHEMA_VERSION, FindingCode
from cmdproof.preflight import plan_command as preflight_plan_command
from cmdproof.registry import get_default_store
from cmdproof.scanner import scan_script_file
from cmdproof.validator import validate_argv_vector, validate_command_text

try:  # pragma: no cover - import guard tested through the CLI entry point
    from mcp.server.mcpserver import MCPServer
except Exception as exc:  # pragma: no cover
    raise SystemExit(
        "The MCP server requires the 'mcp' package (mcp>=2.4,<3). "
        "Install it with: uv tool install \"cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof\""
    ) from exc

DEFAULT_WORKSPACE_ROOT = os.environ.get("CMDPROOF_WORKSPACE_ROOT") or os.getcwd()

INSTRUCTIONS = (
    "CmdProof validates CLI commands against verified, version-aware command specifications. "
    "Use validate_command or validate_argv before executing a generated shell command. "
    "VALID means the command matches the specification, not that it is safe or authorized - "
    "continue to use the host's normal permission and approval flow. "
    "INVALID findings include evidence and usually a suggested correction. "
    "UNVERIFIED means CmdProof has no verified evidence and does not claim the command is valid. "
    "UNSUPPORTED means the input uses shell syntax outside the simple-command subset. "
    "Before starting a long-running, streaming or interactive command in an agent shell, call plan_command "
    "for a static execution preflight profile; guidance is advisory only and never authorizes or guarantees cleanup. "
    "No tool ever executes the validated command."
)


def _error(message: str) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "tool_version": __version__,
        "status": "UNVERIFIED",
        "error": message,
        "original_command_executed": False,
    }


def create_server(workspace_root: str | Path | None = None) -> MCPServer:
    """Create the CmdProof MCP server with the six v0.1 tools."""
    root_env = workspace_root or os.environ.get("CMDPROOF_WORKSPACE_ROOT") or os.getcwd()
    configured_root = Path(root_env).resolve()
    server = MCPServer(
        name="cmdproof",
        version=__version__,
        instructions=INSTRUCTIONS,
    )

    @server.tool(
        name="validate_command",
        description=(
            "Validate a simple POSIX-style shell command against verified CLI specifications "
            "WITHOUT executing it. Returns status VALID, INVALID, UNVERIFIED or UNSUPPORTED, "
            "structured findings with evidence, suggested corrections and confidences. "
            "Pipelines, lists, redirections, substitutions and expansions return UNSUPPORTED. "
            "VALID is not execution approval."
        ),
        structured_output=True,
    )
    def validate_command_tool(command: str, shell: str = "posix") -> dict[str, Any]:
        """Validate a proposed command string without executing it."""
        if not isinstance(command, str):
            return _error("command must be a string")
        result = validate_command_text(command, shell=shell, store=get_default_store())
        return result.model_dump(mode="json")

    @server.tool(
        name="validate_argv",
        description=(
            "Validate a structured argv array (e.g. ['docker','compose','up','--build']) against "
            "verified CLI specifications WITHOUT executing it. Prefer this over validate_command "
            "whenever the command is already tokenised: no shell parsing is involved. "
            "Returns the same structured result as validate_command."
        ),
        structured_output=True,
    )
    def validate_argv_tool(argv: list[str]) -> dict[str, Any]:
        """Validate a structured argument vector without executing it."""
        if not isinstance(argv, list) or not all(isinstance(item, str) for item in argv):
            return _error("argv must be a list of strings")
        result = validate_argv_vector(argv, store=get_default_store())
        return result.model_dump(mode="json")

    @server.tool(
        name="scan_script",
        description=(
            "Statically scan one script, README or CI file inside the configured workspace root "
            "and validate the commands found in it. Nothing is executed. Rejects path traversal, "
            "symlink escapes, sensitive files, oversized files and unsupported formats. "
            "Returns per-command results with file and line locations."
        ),
        structured_output=True,
    )
    def scan_script_tool(path: str, workspace_root: str | None = None) -> dict[str, Any]:
        """Scan a script-like file inside the configured workspace root."""
        if not isinstance(path, str) or not path.strip():
            return _error("path must be a non-empty string")
        if len(path) > 4096:
            return _error("path is too long")
        effective_root = configured_root
        if workspace_root is not None:
            candidate_root = Path(workspace_root)
            if not candidate_root.is_absolute():
                candidate_root = (configured_root / candidate_root)
            try:
                candidate_root = candidate_root.resolve()
                candidate_root.relative_to(configured_root)
            except Exception:
                return _error("workspace_root must be inside the server's configured workspace root")
            effective_root = candidate_root
        try:
            scan = scan_script_file(path, workspace_root=effective_root, store=get_default_store())
        except ValueError as exc:
            return _error(str(exc))
        return scan.model_dump(mode="json")

    @server.tool(
        name="list_supported_commands",
        description=(
            "List the executables covered by verified built-in specifications, including tested "
            "versions, version ranges, subcommands, option counts and provenance."
        ),
        structured_output=True,
    )
    def list_supported_commands_tool() -> dict[str, Any]:
        """Return the supported executable registry."""
        commands = [c.model_dump(mode="json") for c in get_default_store().list_supported()]
        return {
            "schema_version": SCHEMA_VERSION,
            "tool_version": __version__,
            "commands": commands,
        }

    @server.tool(
        name="get_validation_explanation",
        description=(
            "Explain finding codes and the evidence behind them without executing any command. "
            "Provide 'code' alone for the documentation of a finding code, or provide 'command' "
            "(or 'argv') to validate it and receive explanations for its findings. "
            "'code' can be combined with 'command' to filter to one finding code."
        ),
        structured_output=True,
    )
    def get_validation_explanation_tool(
        code: str | None = None,
        command: str | None = None,
        argv: list[str] | None = None,
    ) -> dict[str, Any]:
        """Explain finding codes and the evidence behind findings."""
        if code is None and command is None and argv is None:
            return _error("provide 'code', 'command' or 'argv'")
        if command is not None and argv is not None:
            return _error("provide either 'command' or 'argv', not both")
        codes: list[FindingCode] = []
        if code is not None:
            try:
                codes = [FindingCode(str(code).upper())]
            except ValueError:
                valid = ", ".join(c.value for c in FindingCode)
                return _error(f"unknown finding code {code!r}; valid codes: {valid}")

        findings: list[Any] = []
        validation_status: str | None = None
        if command is not None:
            if not isinstance(command, str):
                return _error("command must be a string")
            result = validate_command_text(command, store=get_default_store())
            findings = result.findings
            validation_status = result.status.value
        elif argv is not None:
            if not isinstance(argv, list) or not all(isinstance(i, str) for i in argv):
                return _error("argv must be a list of strings")
            result = validate_argv_vector(argv, store=get_default_store())
            findings = result.findings
            validation_status = result.status.value

        if codes:
            codes_to_explain = codes if (findings or command is None and argv is None) else [c for c in codes if any(f.code == c for f in findings)]
        else:
            codes_to_explain = []
            for f in findings:
                if f.code not in codes_to_explain:
                    codes_to_explain.append(f.code)
        explanations: list[dict[str, Any]] = []
        for c in codes_to_explain:
            entry = CATALOG[c]
            related = [f.model_dump(mode="json") for f in findings if f.code == c]
            explanations.append(
                {
                    "code": entry.code.value,
                    "title": entry.title,
                    "summary": entry.summary,
                    "how_to_fix": entry.how_to_fix,
                    "example_invalid": entry.example_invalid,
                    "example_valid": entry.example_valid,
                    "findings": related,
                }
            )
        out: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "tool_version": __version__,
            "validation_status": validation_status,
            "explanations": explanations,
            "original_command_executed": False,
        }
        return out

    @server.tool(
        name="plan_command",
        description=(
            "Static execution preflight for a proposed shell command before an agent harness runs it. "
            "Separates command validity (reusing validate_command) from execution compatibility: lifecycle, "
            "interaction, output, recommended mode, completion strategy and cleanup requirement, with risk "
            "findings, evidence and advisory harness guidance. Never executes commands or project scripts, "
            "never starts/kills processes, never approves execution; guidance is not enforcement. Optional "
            "context is a directory relative to the server's configured workspace root and only allowlisted "
            "files (package.json, pyproject.toml, compose files, Makefile) are read as data."
        ),
        structured_output=True,
    )
    def plan_command_tool(
        command: str,
        shell: str = "posix",
        harness: str | None = None,
        context: str | None = None,
    ) -> dict[str, Any]:
        """Return a deterministic static execution profile without executing anything."""
        if not isinstance(command, str):
            return _error("command must be a string")
        if harness is not None and not isinstance(harness, str):
            return _error("harness must be a string or omitted")
        context_root: Path | None = None
        if context is not None:
            if not isinstance(context, str) or not context.strip():
                return _error("context must be a non-empty path string relative to the workspace root")
            if len(context) > 4096:
                return _error("context path is too long")
            candidate = Path(context)
            if candidate.is_absolute():
                return _error("context must be relative to the server's configured workspace root")
            try:
                resolved = (configured_root / candidate).resolve()
                resolved.relative_to(configured_root)
            except Exception:
                return _error("context must resolve inside the server's configured workspace root")
            if not resolved.exists() or not resolved.is_dir():
                return _error("context directory was not found inside the workspace root")
            context_root = resolved
        try:
            result = preflight_plan_command(
                command,
                shell=shell,
                harness=harness,
                context=context_root,
                store=get_default_store(),
            )
        except ValueError as exc:
            return _error(str(exc))
        return result.model_dump(mode="json")

    return server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cmdproof mcp", description="CmdProof MCP server")
    parser.add_argument("--transport", default="stdio", choices=["stdio"], help="MCP transport (stdio only in v0.1)")
    parser.add_argument(
        "--workspace-root",
        default=os.environ.get("CMDPROOF_WORKSPACE_ROOT") or os.getcwd(),
        help="Root directory scan_script and plan_command context are confined to (default: CMDPROOF_WORKSPACE_ROOT or cwd)",
    )
    ns = parser.parse_args(argv)
    server = create_server(workspace_root=ns.workspace_root)
    server.run(transport=ns.transport)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
