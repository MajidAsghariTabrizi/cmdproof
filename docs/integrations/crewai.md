# CrewAI integration

**Kinds:** SDK tool wrapper + MCP client compatibility. Verified with
`crewai 1.15.56` (including a real `McpServerStdio`/MCP client connection to
`cmdproof mcp serve` listing and calling tools). Not an official CrewAI
integration.

## Install

```bash
pip install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof" crewai
```

## Minimal example

```python
from crewai import Agent
from crewai.mcp import MCPServerStdio
from cmdproof.integrations.crewai import cmdproof_validate_tool

agent = Agent(
    role="Software Engineer",
    goal="Implement reliable software changes",
    backstory="An engineering agent that validates CLI commands before running them.",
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

You can use the native tool wrapper alone (without MCP) or only the MCP server
entry. Keep `cmdproof` installed with the `[mcp]` extra on `PATH`.

## Expected output

Calling the tool with `pytest --verbsoe` returns JSON with `"status": "INVALID"`,
`UNKNOWN_OPTION` and suggestion `--verbose`. The MCP client lists five tools:
`validate_command`, `validate_argv`, `scan_script`, `list_supported_commands`,
`get_validation_explanation`.

## Error behavior

- Tool/MCP errors are reported to CrewAI; CmdProof never executes or approves
  the validated command.
- `UNVERIFIED`/`UNSUPPORTED` are normal structured results, not exceptions.

## Compatibility and verification status

- Tested with `crewai 1.15.56` in an isolated CI job
  (`tests/integration/test_frameworks.py::test_crewai_*`).
- CrewAI versions pin different MCP SDK versions; if you mix CrewAI, Google ADK
  and CmdProof in one environment, check `pip list | grep -i mcp`. CmdProof
  requires `mcp>=2.4,<3` for its own server.

## Uninstall

Remove `cmdproof_validate_tool()` from `tools`, remove the `MCPServerStdio` entry
from `mcps`, and uninstall `cmdproof`.
