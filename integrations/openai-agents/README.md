# OpenAI Agents SDK integration (native wrapper)

`cmdproof.integrations.openai_agents.cmdproof_tool()` returns a native OpenAI
Agents SDK `FunctionTool` named `cmdproof_validate_command`.

Verified with **openai-agents 0.30.0** (Python 3.14, Windows): the tool's JSON
schema exposes `command`, and invocation via `FunctionTool.on_invoke_tool`
returned the `ValidationResult` JSON with `status: INVALID` and suggestion
`--verbose` for `pytest --verbsoe`.

> Dependency note: openai-agents pins `openai`; installing it together with
> `crewai` and `google-adk` in one environment resolved an incompatible `openai`
> version during testing. Use a dedicated virtual environment for the Agents
> SDK integration if you combine frameworks.

## Install

```bash
pip install "cmdproof @ git+https://github.com/MajidAsghariTabrizi/cmdproof" openai-agents
```

## Example

```python
from agents import Agent, Runner
from cmdproof.integrations.openai_agents import cmdproof_tool

agent = Agent(
    name="Engineering Agent",
    instructions=(
        "Before executing a proposed shell command, validate its CLI syntax "
        "with CmdProof. Never treat validation as execution approval."
    ),
    tools=[cmdproof_tool()],
)
```

See `example.py` for a runnable script (it only needs an API key when you
actually run the agent with an OpenAI model; the CmdProof tool itself is
local and offline).

## Notes

- The tool returns a JSON string; `VALID` is not authorization.
- Input must be a simple POSIX-style command; pipelines/lists return
  `UNSUPPORTED`.
- Importing `cmdproof.integrations.openai_agents` does not import `agents`
  until `cmdproof_tool()` is called (lazy optional dependency).
