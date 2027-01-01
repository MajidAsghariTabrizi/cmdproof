# CrewAI integration (native tool + MCP)

Two supported paths:

1. **Native tool** — `cmdproof.integrations.crewai.cmdproof_validate_tool()`
   returns a CrewAI `BaseTool` named `cmdproof_validate_command`.
2. **MCP** — attach the CmdProof stdio MCP server to the agent with
   `crewai.mcp.MCPServerStdio` (current CrewAI MCP config) or consume it with
   `crewai.mcp.client.MCPClient(StdioTransport(...))`.

Verified with **crewai 1.15.56**:
- `tool.run(command="kubectl get pods --namespce prod")` returned INVALID with
  suggestion `--namespace`; a valid command returned VALID.
- `MCPClient(StdioTransport(command=..., args=["-m","cmdproof.mcp.server",...]))`
  listed all five CmdProof tools available at verification time (the server now exposes six, including `plan_command`) and `call_tool("validate_command", ...)`
  returned the structured INVALID result.

> Older CrewAI docs show an HTTP MCP example (`"url": "http://localhost:8000/mcp"`).
> CmdProof v0.1 is stdio-only, so use the `MCPServerStdio` command form below.

## Install

```bash
pip install "cmdproof[mcp]" crewai
```

## Example

```python
from crewai import Agent
from crewai.mcp import MCPServerStdio
from cmdproof.integrations.crewai import cmdproof_validate_tool

agent = Agent(
    role="Software Engineer",
    goal="Implement reliable software changes",
    backstory="An engineering agent that validates commands before running them.",
    tools=[cmdproof_validate_tool()],
    mcps=[
        MCPServerStdio(
            command="cmdproof",
            args=["mcp", "serve", "--transport", "stdio"],
            cache_tools_list=True,
        )
    ],
)
```

Run `example.py` locally without an LLM to see the native tool working; the
MCP client snippet connects to the real server.

## Notes

- `crewai` is imported lazily; `import cmdproof` never requires it.
- Tools are agent-invoked; no pre-execution enforcement.
- Keep `mcps` and `tools` in the same agent only if you want both surfaces; one
  is enough.
