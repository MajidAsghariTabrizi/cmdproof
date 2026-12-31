"""Example: CmdProof as a CrewAI BaseTool and as an MCP server config."""

import json

from cmdproof.integrations.crewai import cmdproof_validate_tool

tool = cmdproof_validate_tool()
print("tool:", tool.name)
data = json.loads(tool.run(command="kubectl get pods --namespce prod"))
print(data["status"], data["findings"][0]["suggestion"])

# CrewAI MCP configuration (current SDK):
#   from crewai.mcp import MCPServerStdio
#   agent = Agent(role=..., goal=..., backstory=..., mcps=[
#       MCPServerStdio(command="cmdproof", args=["mcp", "serve", "--transport", "stdio"], cache_tools_list=True)
#   ])
#
# Or connect directly (works headless, verified):
#   import asyncio, os, sys
#   from crewai.mcp.client import MCPClient
#   from crewai.mcp.transports.stdio import StdioTransport
#   async def main():
#       transport = StdioTransport(command=sys.executable, args=["-m", "cmdproof.mcp.server"])
#       async with MCPClient(transport=transport) as client:
#           print(await client.list_tools())
#           print(await client.call_tool("validate_command", {"command": "pytest --verbsoe"}))
#   asyncio.run(main())
