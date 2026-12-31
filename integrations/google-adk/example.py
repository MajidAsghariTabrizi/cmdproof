"""Example: CmdProof as a Google ADK FunctionTool and McpToolset config."""

from cmdproof.integrations.google_adk import cmdproof_function_tool, cmdproof_validate_command

tool = cmdproof_function_tool()
print("tool:", tool.name)

result = cmdproof_validate_command("pytest --verbsoe")
print(result["status"], result["findings"][0]["suggestion"])

# Agent registration:
#   from google.adk.agents import Agent
#   root_agent = Agent(
#       name="engineering_agent",
#       model="gemini-2.5-flash",
#       instruction="Validate proposed shell commands with CmdProof before executing them.",
#       tools=[cmdproof_function_tool()],
#   )
#
# MCP toolset (verified with google-adk 2.17.1):
#   from google.adk.tools.mcp_tool import McpToolset, StdioConnectionParams
#   from mcp import StdioServerParameters
#   toolset = McpToolset(connection_params=StdioConnectionParams(
#       server_params=StdioServerParameters(command="cmdproof", args=["mcp", "serve", "--transport", "stdio"]),
#       timeout=30,
#   ))
#   tools = await toolset.get_tools()
