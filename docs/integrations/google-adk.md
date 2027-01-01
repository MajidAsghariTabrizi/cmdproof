# Google ADK integration

**Kinds:** SDK function tool + MCP toolset (`McpToolset`). Verified with
`google-adk 2.17.1` in an isolated CI job. Not an official Google integration.

## Install

```bash
pip install "cmdproof[mcp]" google-adk
```

If `google-adk` pins `mcp<2`, install it in its own environment; CmdProof's MCP
server requires `mcp>=2.4,<3`. The native function-tool wrapper does not need
the `[mcp]` extra.

## Minimal example (function tool)

```python
from google.adk.agents import Agent
from cmdproof.integrations.google_adk import cmdproof_function_tool

root_agent = Agent(
    name="engineering_agent",
    model="gemini-2.5-flash",
    instruction="Validate proposed shell commands with CmdProof before executing them. Validation is not execution approval.",
    tools=[cmdproof_function_tool()],
)
```

## MCP variant

```python
from google.adk.tools.mcp_tool import McpToolset, StdioConnectionParams
from mcp import StdioServerParameters

toolset = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command="cmdproof", args=["mcp", "serve", "--transport", "stdio"]
        ),
        timeout=30,
    )
)
tools = await toolset.get_tools()
```

See [`integrations/google-adk/example.py`](../../integrations/google-adk/example.py)
for the exact imports verified against `google-adk 2.17.1`; ADK's MCP import
paths can change between versions.

## Expected output

`cmdproof_function_tool()` exposes a function that returns JSON from the
CmdProof engine. For `pytest --verbsoe`: `"status": "INVALID"`,
`UNKNOWN_OPTION`, suggestion `--verbose`. `McpToolset` lists all six CmdProof
MCP tools (five at the time of the original verification, plus `plan_command`).

## Error behavior

- Structured `INVALID`/`UNVERIFIED`/`UNSUPPORTED` results are returned to ADK;
  CmdProof never executes or approves commands.
- MCP server startup failure surfaces as an ADK tool error.

## Compatibility and verification status

- Tested with `google-adk 2.17.1`
  (`tests/integration/test_frameworks.py::test_google_adk_*`).
- ADK's transitive pins can conflict with `mcp>=2.4`; use an isolated
  environment if needed.

## Uninstall

Remove `cmdproof_function_tool()`/`McpToolset` from `tools` and uninstall
`cmdproof` (and `google-adk` if no longer used).
