"""Example: use CmdProof as a native OpenAI Agents SDK function tool."""

from cmdproof.integrations.openai_agents import cmdproof_tool

# Without an API key you can still inspect and invoke the tool locally:
tool = cmdproof_tool()
print("tool name:", tool.name)
print("parameters:", list((tool.params_json_schema or {}).get("properties", {})))


def build_agent():
    from agents import Agent

    return Agent(
        name="Engineering Agent",
        instructions=(
            "Before executing a proposed shell command, validate its CLI syntax "
            "with CmdProof. If INVALID, fix it and validate again. Never treat "
            "validation as execution approval."
        ),
        tools=[cmdproof_tool()],
    )


if __name__ == "__main__":
    print("Import build_agent() and run it with agents.Runner when you have an OpenAI API key.")
