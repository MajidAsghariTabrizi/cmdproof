"""Integration tests against the real agent SDKs (skipped when not installed).

Verified package versions at release time (Python 3.14, Windows):
- openai-agents 0.30.0 (tested in an isolated venv; conflicts with crewai/adk deps otherwise)
- langchain-core 1.9.8
- crewai 1.15.56
- google-adk 2.17.1
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.integration


def _mcp_env(tmp_path: Path) -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO / "src") + os.pathsep + env.get("PYTHONPATH", "")
    env["CMDPROOF_CACHE_DIR"] = str(tmp_path / "cache")
    env["PYTHONIOENCODING"] = "utf-8"
    return env


# ------------------------------------------------------------------ OpenAI Agents SDK


def test_openai_agents_function_tool(tmp_path) -> None:
    pytest.importorskip("mcp")  # not needed, but keeps optional test grouping clear
    try:
        from agents import FunctionTool  # noqa: F401
        from agents.run import RunConfig
        from agents.tool_context import ToolContext
    except Exception as exc:  # broken optional dependency tree -> skip, never fail
        pytest.skip(f"openai-agents not importable in this environment: {exc}")
    from cmdproof.integrations.openai_agents import cmdproof_tool

    tool = cmdproof_tool()
    assert isinstance(tool, FunctionTool)
    assert tool.name == "cmdproof_validate_command"
    assert "command" in (tool.params_json_schema or {}).get("properties", {})
    assert "NOT that it is safe" in (tool.description or "")
    args = json.dumps({"command": "pytest --verbsoe"})
    ctx = ToolContext(context=None, tool_name=tool.name, tool_call_id="call_1", tool_arguments=args, run_config=RunConfig())
    out = asyncio.run(tool.on_invoke_tool(ctx, args))
    data = json.loads(out)
    assert data["status"] == "INVALID"
    assert data["findings"][0]["suggestion"] == "--verbose"
    assert data["original_command_executed"] is False


# --------------------------------------------------------------------------- LangChain


def test_langchain_tool(tmp_path) -> None:
    pytest.importorskip("langchain_core")
    from cmdproof.integrations.langchain import cmdproof_validate_tool

    tool = cmdproof_validate_tool()
    assert tool.name == "cmdproof_validate_command"
    assert tool.args_schema is not None
    bad = json.loads(tool.invoke({"command": "docker compose up --invalid-flag"}))
    assert bad["status"] == "INVALID"
    assert bad["findings"][0]["code"] == "UNKNOWN_OPTION"
    good = json.loads(tool.invoke({"command": "docker compose up -d"}))
    assert good["status"] == "VALID"
    assert good["original_command_executed"] is False


# ------------------------------------------------------------------------------ CrewAI


def test_crewai_native_tool(tmp_path) -> None:
    pytest.importorskip("crewai")
    from cmdproof.integrations.crewai import cmdproof_validate_tool

    tool = cmdproof_validate_tool()
    assert tool.name == "cmdproof_validate_command"
    assert tool.args_schema is not None
    out = tool.run(command="kubectl get pods --namespce prod")
    data = json.loads(out)
    assert data["status"] == "INVALID"
    assert data["findings"][0]["suggestion"] == "--namespace"
    valid = json.loads(tool.run(command="kubectl get pods -n prod"))
    assert valid["status"] == "VALID"


def test_crewai_mcp_client_connects_to_cmdproof(tmp_path) -> None:
    pytest.importorskip("crewai")
    from crewai.mcp.client import MCPClient
    from crewai.mcp.transports.stdio import StdioTransport

    async def go():
        transport = StdioTransport(
            command=sys.executable,
            args=["-m", "cmdproof.mcp.server", "--workspace-root", str(REPO)],
            env=_mcp_env(tmp_path),
        )
        client = MCPClient(transport=transport)
        async with client:
            tools = await client.list_tools()
            result = await client.call_tool("validate_command", {"command": "pytest --verbsoe"})
            return tools, result

    tools, result = asyncio.run(go())
    names = {t["name"] if isinstance(t, dict) else getattr(t, "name", None) for t in tools}
    assert {"validate_command", "validate_argv", "scan_script", "list_supported_commands", "get_validation_explanation"} <= names
    payload = json.loads(result) if isinstance(result, str) else result
    assert payload["status"] == "INVALID"


# -------------------------------------------------------------------------- Google ADK


def test_google_adk_function_tool_and_agent(tmp_path) -> None:
    pytest.importorskip("google.adk")
    from google.adk.agents import Agent
    from google.adk.tools import FunctionTool

    from cmdproof.integrations.google_adk import cmdproof_function_tool, cmdproof_validate_command

    tool = cmdproof_function_tool()
    assert isinstance(tool, FunctionTool)
    assert tool.name == "cmdproof_validate_command"
    direct = cmdproof_validate_command("pytest --verbsoe")
    assert direct["status"] == "INVALID"
    assert direct["findings"][0]["suggestion"] == "--verbose"
    agent = Agent(name="engineering_agent", model="gemini-2.5-flash", tools=[tool])
    assert [getattr(t, "name", None) for t in agent.tools] == ["cmdproof_validate_command"]


def test_google_adk_mcp_toolset(tmp_path) -> None:
    pytest.importorskip("google.adk")
    from google.adk.tools.mcp_tool import McpToolset, StdioConnectionParams
    from mcp import StdioServerParameters

    async def go():
        params = StdioConnectionParams(
            server_params=StdioServerParameters(
                command=sys.executable,
                args=["-m", "cmdproof.mcp.server", "--workspace-root", str(REPO)],
                env=_mcp_env(tmp_path),
            ),
            timeout=30,
        )
        toolset = McpToolset(connection_params=params)
        try:
            tools = await toolset.get_tools()
            return [t.name for t in tools]
        finally:
            await toolset.close()

    names = asyncio.run(go())
    assert {"validate_command", "validate_argv", "scan_script", "list_supported_commands", "get_validation_explanation"} <= set(names)
