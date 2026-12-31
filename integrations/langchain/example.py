"""Example: use CmdProof as a LangChain StructuredTool."""

import json

from cmdproof.integrations.langchain import cmdproof_validate_tool

tools = [cmdproof_validate_tool()]
tool = tools[0]

print("tool:", tool.name)
for cmd in ("pytest --verbsoe", "pytest --verbose tests/", "git status && git add ."):
    data = json.loads(tool.invoke({"command": cmd}))
    print(cmd, "->", data["status"], [f["code"] for f in data["findings"]])

# With an LLM bound to tools:
#   from langchain.agents import create_tool_calling_agent  # or langgraph create_react_agent
#   agent = create_react_agent(llm, tools)
