# OpenAI Agents SDK integration

**Kind:** SDK integration — a native `FunctionTool` wrapper. Verified with
`openai-agents 0.30.0` (isolated environment and CI job). Not an official
OpenAI integration or endorsement.

## Install

```bash
pip install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof" openai-agents
```

(`cmdproof` 0.2.0 is not on PyPI yet; install from GitHub or a release wheel.)

## Minimal example

```python
import asyncio
from agents import Agent, Runner
from cmdproof.integrations.openai_agents import cmdproof_tool

agent = Agent(
    name="Engineering Agent",
    instructions=(
        "Before executing a proposed shell command, validate it with CmdProof. "
        "Fix INVALID commands using the suggested correction. "
        "Never treat validation as execution approval."
    ),
    tools=[cmdproof_tool()],
)

async def main() -> None:
    result = await Runner.run(agent, "Check whether `pytest --verbsoe` is valid.")
    print(result.final_output)

asyncio.run(main())
```

Without an LLM/API key you can call the tool directly:

```python
import json
from cmdproof.integrations.openai_agents import cmdproof_tool

tool = cmdproof_tool()
print(tool.name)  # cmdproof_validate_command
print(tool.params_json_schema)
```

## Expected tool result

The tool returns JSON from the same engine as `cmdproof check`, e.g. for
`pytest --verbsoe`:

```json
{
  "status": "INVALID",
  "findings": [
    { "code": "UNKNOWN_OPTION", "token": "--verbsoe", "suggestion": "--verbose" }
  ],
  "original_command_executed": false
}
```

## Error behavior

- The wrapper never executes the validated command and never returns an
  execution approval.
- `UNVERIFIED` and `UNSUPPORTED` results are returned as structured JSON; the
  agent should check tool help or ask the user rather than assume validity.
- Invalid tool arguments (missing `command`) produce a validation error before
  the CmdProof engine runs.

## Compatibility and verification status

- Tested against `openai-agents 0.30.0` in an isolated environment and in CI
  (`tests/integration/test_frameworks.py::test_openai_agents_function_tool`).
- The OpenAI Agents SDK evolves quickly; pin versions in production.

## Uninstall

Remove `cmdproof_tool()` from the agent's `tools` list and uninstall the
packages (`pip uninstall cmdproof openai-agents`).
