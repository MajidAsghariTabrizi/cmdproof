# LangChain and LangGraph integration

**Kind:** SDK integration — a `StructuredTool` wrapper. Verified with
`langchain-core 1.9.8` in CI and locally. Works as a LangGraph tool node
because LangGraph consumes LangChain tools.

## Install

```bash
pip install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof" langchain-core
```

Add `langgraph` if you build a graph.

## Minimal example (LangChain)

```python
from cmdproof.integrations.langchain import cmdproof_validate_tool

tools = [cmdproof_validate_tool()]
result = tools[0].invoke({"command": "pytest --verbsoe"})
print(result)  # JSON string: status INVALID, UNKNOWN_OPTION, suggestion --verbose
```

The tool validates the command only; it has no side effects and never executes
the command.

## LangGraph example

```python
from langchain_core.messages import HumanMessage
from langgraph.prebuilt import create_react_agent
from cmdproof.integrations.langchain import cmdproof_validate_tool

agent = create_react_agent(model, tools=[cmdproof_validate_tool()])
out = agent.invoke({"messages": [HumanMessage(content="Validate pytest --verbsoe")]})
```

(The exact `create_react_agent` import path depends on your LangGraph version.)

## Expected output

`tool.invoke({"command": "pytest --verbsoe"})` returns a JSON string:

```json
{
  "status": "INVALID",
  "findings": [{"code": "UNKNOWN_OPTION", "token": "--verbsoe", "suggestion": "--verbose"}],
  "original_command_executed": false
}
```

`pytest --verbose tests/` returns `"status": "VALID"`.

## Error behavior

- Missing `command` fails LangChain's argument validation.
- `UNVERIFIED`/`UNSUPPORTED` are returned as structured JSON, not exceptions.
- Validation failures never imply permission to execute.

## Compatibility and verification status

- Verified with `langchain-core 1.9.8` (`tests/integration/test_frameworks.py::test_langchain_tool`).
- LangGraph is supported through its LangChain tool compatibility; a dedicated
  LangGraph CI job is not included (the tool is a plain `StructuredTool`).

## Uninstall

Remove `cmdproof_validate_tool()` from your tools and uninstall `cmdproof`.
