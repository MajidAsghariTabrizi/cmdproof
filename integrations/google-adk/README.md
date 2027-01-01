# Google ADK integration (native FunctionTool + MCP toolset)

Two supported paths:

1. **Native function tool** — `cmdproof.integrations.google_adk.cmdproof_function_tool()`
   returns a `google.adk.tools.FunctionTool` wrapping
   `cmdproof_validate_command(command: str) -> dict`.
2. **MCP toolset** — `google.adk.tools.mcp_tool.McpToolset` with
   `StdioConnectionParams(server_params=mcp.StdioServerParameters(...))`.

Verified with **google-adk 2.17.1**:
- `FunctionTool` was accepted by `Agent(name=..., model="gemini-2.5-flash", tools=[...])`
  and registered as `cmdproof_validate_command`.
- `McpToolset(...).get_tools()` returned all five CmdProof tools available at verification time (the server now exposes six, including `plan_command`)
  (`validate_command`, `validate_argv`, `scan_script`,
  `list_supported_commands`, `get_validation_explanation`).

## Install

```bash
pip install "cmdproof[mcp]" google-adk
```

## Example

```python
from google.adk.agents import Agent
from cmdproof.integrations.google_adk import cmdproof_function_tool

root_agent = Agent(
    name="engineering_agent",
    model="gemini-2.5-flash",
    instruction="Validate proposed shell commands with CmdProof before executing them.",
    tools=[cmdproof_function_tool()],
)
```

MCP variant:

```python
from google.adk.tools.mcp_tool import McpToolset, StdioConnectionParams
from mcp import StdioServerParameters

toolset = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command="cmdproof",
            args=["mcp", "serve", "--transport", "stdio"],
        ),
        timeout=30,
    )
)
```

`example.py` runs the native tool headlessly; running the agent with Gemini
requires your own `GOOGLE_API_KEY`/Vertex configuration.

## Notes

- The native function returns a plain dict (JSON-serialisable); the MCP variant
  returns structured tool results.
- Tools are agent-invoked; no pre-execution hooks.
